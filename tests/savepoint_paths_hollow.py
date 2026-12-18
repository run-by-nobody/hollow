"""SAVEPOINT / RELEASE / ROLLBACK TO / COMMIT paths against SQLite, on a file db.
Ten shapes beyond tests/savepoint_close_cases.py: nested savepoints, COMMIT or RELEASE
of the outer one, a failing statement inside a savepoint, RELEASE of a missing name.
Each shape is run twice: db.close() and a plain drop. The expected rows come from sqlite3 at run time.
Run from the project root: python -I tests/savepoint_paths_hollow.py   (exit 1 on any miss)"""
import os, sys, tempfile, sqlite3, platform
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import hollow

CASES = [
 ('BEGIN; SAVEPOINT a; INSERT; COMMIT', ['BEGIN', 'SAVEPOINT a', 'INSERT INTO t VALUES (1)', 'COMMIT']),
 ('SAVEPOINT a; SAVEPOINT b; INSERT; RELEASE a', ['SAVEPOINT a', 'SAVEPOINT b', 'INSERT INTO t VALUES (1)', 'RELEASE a']),
 ('BEGIN; INSERT; SAVEPOINT a; INSERT; ROLLBACK', ['BEGIN', 'INSERT INTO t VALUES (1)', 'SAVEPOINT a', 'INSERT INTO t VALUES (2)', 'ROLLBACK']),
 ('BEGIN; SAVEPOINT a; INSERT; ROLLBACK TO a; RELEASE a', ['BEGIN', 'SAVEPOINT a', 'INSERT INTO t VALUES (1)', 'ROLLBACK TO a', 'RELEASE a']),
 ('SAVEPOINT a; INSERT; ROLLBACK TO a; RELEASE a', ['SAVEPOINT a', 'INSERT INTO t VALUES (1)', 'ROLLBACK TO a', 'RELEASE a']),
 ('SAVEPOINT a; INSERT; RELEASE a', ['SAVEPOINT a', 'INSERT INTO t VALUES (1)', 'RELEASE a']),
 ('SAVEPOINT a; INSERT into missing table; INSERT; RELEASE a', ['SAVEPOINT a', 'INSERT INTO nosuch VALUES (1)', 'INSERT INTO t VALUES (1)', 'RELEASE a']),
 ('RELEASE zz (missing); INSERT', ['RELEASE zz', 'INSERT INTO t VALUES (1)']),
 ('SAVEPOINT a; INSERT; COMMIT (no BEGIN)', ['SAVEPOINT a', 'INSERT INTO t VALUES (1)', 'COMMIT']),
 ('BEGIN; SAVEPOINT a; RELEASE a; INSERT', ['BEGIN', 'SAVEPOINT a', 'RELEASE a', 'INSERT INTO t VALUES (1)']),
]

def run_sqlite(path, stmts):
    c = sqlite3.connect(path, isolation_level=None)
    c.execute('CREATE TABLE t(x)'); c.execute('INSERT INTO t VALUES (0)')
    for s in stmts:
        try: c.execute(s)
        except sqlite3.Error: pass
    c.close()                       # an open transaction is rolled back here
    c = sqlite3.connect(path)
    rows = [r[0] for r in c.execute('SELECT x FROM t ORDER BY x')]
    c.close()
    return rows

def run_hollow(path, stmts, close):
    db = hollow.connect(path)
    db.execute('CREATE TABLE t(x)'); db.execute('INSERT INTO t VALUES (0)')
    for s in stmts:
        try: db.execute(s)
        except Exception: pass      # SQLite refuses the same statement; the shape goes on
    if close: db.close()
    db2 = hollow.connect(path)
    return [r[0] for r in db2.execute('SELECT x FROM t ORDER BY x').rows]

def main():
    print('platform %s, Python %s' % (platform.machine(), platform.python_version()))
    misses = 0
    with tempfile.TemporaryDirectory() as folder:
        for mode in ('close', 'drop'):
            ok = 0
            for i, (name, stmts) in enumerate(CASES, 1):
                want = run_sqlite(os.path.join(folder, 'sq_%s_%02d.db' % (mode, i)), stmts)
                try:
                    got = run_hollow(os.path.join(folder, 'h_%s_%02d.db' % (mode, i)), stmts, mode == 'close')
                except Exception as e:
                    got = 'ERR %s' % e
                same = got == want
                ok += same
                print('%s %-5s %2d. %s: hollow %s, sqlite %s' % ('OK  ' if same else 'DIFF', mode, i, name, got, want))
            print('%s: %d of %d match SQLite' % (mode, ok, len(CASES)))
            misses += len(CASES) - ok
    return 1 if misses else 0

if __name__ == '__main__':
    sys.exit(main())
