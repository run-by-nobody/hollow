"""No committed statement is lost when the process stops right after the last one.
    python -m unittest tests.test_final_commit -v
tests/test_crash_corpus.py cuts the power inside every write. Its 'before' verdict accepts
a file that ends on the state before its last statement, so a lost final commit passes it.
Here nothing is cut: every statement of tests/corpus/starling_*.sql runs, the process is
dropped without close(), and a clean process reopens the file.
Two checks per file:
  1. what the reopened file holds equals what the same process saw in memory at the end
     (the disk round trip loses nothing that the engine had answered for). A file that ends
     inside an open BEGIN (starling_13) is not compared here: what the process saw includes
     the rows of that open transaction, which a power cut must roll back. Check 2 judges it
     against SQLite's committed state instead;
  2. for the files Hollow fully supports, that state is also what SQLite holds at the end
     (durable[-1] from sqlite_states, the same judge as the crash corpus).
starling_12 uses WITHOUT ROWID and the rowid pseudo-column, which Hollow does not have yet
(tk_535cd8fb63a5). It is checked by check 1 only, so that gap is not counted twice here.
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'differential'))

import hollow                                    # noqa: E402
import harness                                   # noqa: E402
import test_crash_corpus as corpus               # noqa: E402

FILES = corpus.FILES
SQLITE_JUDGED = [f for f in FILES if f != 'starling_12.sql']


def tables_of(db):
    return {n: corpus.norm(db.execute('SELECT * FROM "%s"' % n).rows) for n in sorted(db.storage.schema())}


def ends_in_open_transaction(statements):
    open_tx = False
    for _, sql in statements:
        u = sql.strip().upper()
        if u.startswith('BEGIN'):
            open_tx = True
        elif u.startswith(('COMMIT', 'END', 'ROLLBACK')):
            open_tx = False
    return open_tx


class FinalCommitSurvives(unittest.TestCase):
    def run_file(self, fn):
        statements = harness.read_statements(os.path.join(corpus.CORPUS, fn))
        tmp = tempfile.mkdtemp(prefix='hollow_final_')
        try:
            path = os.path.join(tmp, 't.db')
            db = hollow.connect(path)
            for _, sql in statements:
                try:
                    db.execute(sql)
                except Exception:
                    pass                         # refused, or not understood: the same for both
            seen = tables_of(db)                 # what this process answered, before any close
            kind, reopened = corpus.hollow_state(path)
            return statements, seen, kind, reopened
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_files_are_there(self):
        self.assertTrue(FILES, 'no tests/corpus/starling_*.sql')

    def test_reopen_matches_what_the_process_saw(self):
        for fn in FILES:
            with self.subTest(fn):
                statements, seen, kind, reopened = self.run_file(fn)
                self.assertEqual(kind, 'ok', '%s: the file does not open: %s' % (fn, reopened))
                if ends_in_open_transaction(statements):
                    continue                     # judged by check 2 against SQLite's committed state
                self.assertEqual(reopened, seen, '%s: the reopened file lost rows the process had' % fn)

    def test_reopen_matches_sqlite_at_the_end(self):
        for fn in SQLITE_JUDGED:
            with self.subTest(fn):
                statements, _, kind, reopened = self.run_file(fn)
                _, durable = corpus.sqlite_states(statements)
                self.assertEqual((kind, reopened), ('ok', durable[-1]),
                                 '%s: after the last statement, a power cut must keep what SQLite keeps' % fn)


if __name__ == '__main__':
    unittest.main()
