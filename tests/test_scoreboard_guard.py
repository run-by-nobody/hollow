"""Unit tests for the scoreboard's --check-disk gate (decision dc_c719bb6cd6e7).

These do not run the engine: they feed check_disk() crafted failure lists through harness.run_corpus
so the gate's comparison logic is proved on its own. The point is to show the gate is not a no-op:
it must pass when disk/reopen fail only what memory already fails, and fail when disk or reopen miss
a statement the memory run answers.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'differential'))

import scoreboard  # noqa: E402
import harness  # noqa: E402


def _fail(file, line):
    return {'file': file, 'line': line, 'feature': 'f', 'sql': 'SELECT %d' % line,
            'reason': 'Hollow error', 'sqlite': '[(1,)]', 'hollow': 'boom'}


class CheckDiskTest(unittest.TestCase):
    def setUp(self):
        self._orig = harness.run_corpus

    def tearDown(self):
        harness.run_corpus = self._orig

    def _stub(self, by_mode):
        def run_corpus(corpus=harness.CORPUS, autocommit=True, mode='memory'):
            return ({}, list(by_mode.get(mode, [])), None)
        harness.run_corpus = run_corpus

    def test_passes_when_disk_matches_memory(self):
        shared = [_fail('a.sql', 1), _fail('b.sql', 2)]
        self._stub({'memory': shared, 'disk': shared, 'reopen': shared})
        self.assertEqual(scoreboard.check_disk(), 0)

    def test_passes_when_disk_fails_fewer(self):
        # Disk/reopen may legitimately miss a subset; they must never miss something extra.
        self._stub({'memory': [_fail('a.sql', 1), _fail('a.sql', 2)],
                    'disk': [_fail('a.sql', 1)],
                    'reopen': [_fail('a.sql', 1)]})
        self.assertEqual(scoreboard.check_disk(), 0)

    def test_fails_on_disk_only_miss(self):
        self._stub({'memory': [_fail('a.sql', 1)],
                    'disk': [_fail('a.sql', 1), _fail('a.sql', 9)],  # 9 passes in memory, fails on disk
                    'reopen': [_fail('a.sql', 1)]})
        self.assertEqual(scoreboard.check_disk(), 1)

    def test_fails_on_reopen_only_miss(self):
        self._stub({'memory': [],
                    'disk': [],
                    'reopen': [_fail('a.sql', 5)]})  # saved then lost after reopen
        self.assertEqual(scoreboard.check_disk(), 1)

    def test_fails_when_import_breaks(self):
        def run_corpus(corpus=harness.CORPUS, autocommit=True, mode='memory'):
            return ({}, [], 'ImportError: no hollow')
        harness.run_corpus = run_corpus
        self.assertEqual(scoreboard.check_disk(), 1)


if __name__ == '__main__':
    unittest.main()
