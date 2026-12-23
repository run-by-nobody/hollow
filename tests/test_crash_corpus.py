"""Power cut in the middle of the outside reviewer's questions.

    python -m unittest tests.test_crash_corpus -v

tests/test_crash.py cuts one commit that the storage team wrote for itself.
Here the statements are not ours: tests/corpus/starling_*.sql, written by
Starling outside the team, run through SQL (hollow.connect(path)), each
statement its own commit as in the sqlite3 shell.

For every write the storage makes while it runs a file, the power is cut at
that write (nothing of it kept, then half of it kept). For every fsync, the
power is cut inside it and whatever was not synced is lost. The process is
dropped without close(), a clean process reopens the file and reads every table.

The rule: if the cut fell inside statement i, the tables must be exactly what
SQLite holds before statement i, or exactly what SQLite holds after it.
Anything else is 'mix'; a file that does not open is 'broken'. SQLite (in
memory, autocommit) is the judge of both states, not Hollow.

Not looked at here: indexes after the cut (only the rows of each table are
compared), and a cut during the replay itself (tests/test_crash.py does that).
"""
import os
import shutil
import sqlite3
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
from test_crash import Crash, CrashDisk          # noqa: E402

CORPUS = os.path.join(HERE, 'corpus')
FILES = sorted(f for f in os.listdir(CORPUS) if f.startswith('starling_') and f.endswith('.sql'))


def norm(rows):
    return harness.norm_rows([tuple(r) for r in rows], False)


def sqlite_states(statements):
    """states[i] = every table after the first i statements, as SQLite shows them (a SELECT
    inside an open transaction sees its own uncommitted rows). durable[i] = what a crash would
    leave on disk after statement i: the same, except that a statement run inside an explicit
    BEGIN..COMMIT (or a SAVEPOINT that opened one) has not reached the disk, so its durable
    state is still the one from before the transaction. A torn commit lands on durable[i-1]
    (the whole transaction undone) or durable[i] (it went through), never on the mid-tx view."""
    con = sqlite3.connect(':memory:', isolation_level=None)

    def snap():
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {n: norm(con.execute('SELECT * FROM "%s"' % n).fetchall()) for n in names}

    states = [snap()]
    durable = [snap()]
    for _, sql in statements:
        try:
            con.execute(sql).fetchall()
        except sqlite3.Error:
            pass                                 # refused: the state does not move
        s = snap()
        states.append(s)
        durable.append(durable[-1] if con.in_transaction else s)
    con.close()
    return states, durable


def hollow_state(path):
    """What a clean process finds: ('ok', tables) or ('broken', why)."""
    try:
        db = hollow.connect(path)
        try:
            return 'ok', {n: norm(db.execute('SELECT * FROM "%s"' % n).rows) for n in sorted(db.storage.schema())}
        finally:
            try:
                db.close()
            except Exception:
                pass
    except Exception as exc:
        return 'broken', '%s: %s' % (type(exc).__name__, exc)


def run_until_cut(path, statements, disk):
    """Run the file under `disk`. Returns (index of the statement the cut fell in, or
    None when nothing was cut; writes counted after each statement)."""
    marks = []
    db = None
    try:
        db = hollow.connect(path)
    except Crash:
        return 0, marks
    marks.append(disk.writes)
    for i, (_, sql) in enumerate(statements, 1):
        try:
            db.execute(sql)
        except Crash:
            return i, marks
        except Exception:
            pass                                 # refused, or not understood: no change expected
        marks.append(disk.writes)
    try:
        db.close()                               # a checkpoint runs here: a cut may fall in it
    except Crash:
        return len(statements), marks            # every statement ran; the cut is in its aftermath
    return None, marks


class CutDuringOutsideCorpus(unittest.TestCase):
    def sweep(self, fn, **cut):
        statements = harness.read_statements(os.path.join(CORPUS, fn))
        states, durable = sqlite_states(statements)
        tmp = tempfile.mkdtemp(prefix='hollow_cut_')
        try:
            clean = os.path.join(tmp, 'clean.db')
            with CrashDisk(crash_at_fsync=10 ** 9 if 'fsync' in cut else None) as disk:
                where, _ = run_until_cut(clean, statements, disk)
                total = disk.fsyncs if 'fsync' in cut else disk.writes
            self.assertIsNone(where)
            kind, end = hollow_state(clean)
            # A clean close on a file rolls back an open BEGIN (SQLite does too), so the expected
            # end is durable[-1], not states[-1] (which still shows that transaction's rows).
            self.assertEqual((kind, end), ('ok', durable[-1]), '%s: the clean run on a file must end like SQLite' % fn)
            tally = {'before': 0, 'after': 0, 'mix': 0, 'broken': 0}
            bad = []
            for k in range(1, total + 1):
                d = os.path.join(tmp, 'k%d' % k)
                os.mkdir(d)
                path = os.path.join(d, 't.db')
                if 'fsync' in cut:
                    disk = CrashDisk(crash_at_fsync=k)
                else:
                    disk = CrashDisk(crash_at=k, keep=cut['keep'])
                with disk:
                    i, _ = run_until_cut(path, statements, disk)
                self.assertIsNotNone(i, 'cut %d of %d never fell' % (k, total))
                # a database whose committed rows still sit in the log has no main file yet
                exists = os.path.exists(path) or os.path.exists(path + '-wal')
                kind, got = hollow_state(path) if exists else ('ok', {})
                before, after = durable[max(i - 1, 0)], durable[i]
                if kind == 'broken':
                    verdict = 'broken'
                elif got == after and after != before:
                    verdict = 'after'
                elif got == before:
                    verdict = 'before'
                else:
                    verdict = 'mix'
                tally[verdict] += 1
                if verdict in ('mix', 'broken'):
                    line, sql = statements[i - 1] if i else (0, 'connect')
                    bad.append((k, '%s:%d' % (fn, line), verdict, sql[:70], got if kind == 'broken' else ''))
                shutil.rmtree(d, ignore_errors=True)
            print('\n  %s, %d statements, cut at each of %d %s: %s'
                  % (fn, len(statements), total, 'fsyncs' if 'fsync' in cut else 'writes (%d bytes kept)' % cut['keep'], tally))
            self.assertEqual(bad, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_files_are_there(self):
        self.assertTrue(FILES, 'no tests/corpus/starling_*.sql')

    def test_cut_between_two_writes(self):
        for fn in FILES:
            with self.subTest(fn):
                self.sweep(fn, keep=0)

    def test_cut_in_the_middle_of_a_write(self):
        for fn in FILES:
            with self.subTest(fn):
                self.sweep(fn, keep=2048)

    def test_cut_inside_an_fsync(self):
        for fn in FILES:
            with self.subTest(fn):
                self.sweep(fn, fsync=True)


if __name__ == '__main__':
    unittest.main()
