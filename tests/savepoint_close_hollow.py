"""Hollow twin of tests/savepoint_close_cases.py: same 9 shapes, same expectations (SQLite's).
Run from the project root: python -I tests/savepoint_close_hollow.py
Two closes per shape: db.close() (Hollow's own close) and no close (process drop)."""
import os, sys, tempfile, platform
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import hollow
sys.path.insert(0, os.path.join(ROOT, 'tests'))  # the SQLite expectations file
from savepoint_close_cases import CASES  # SQLite expectations, data only

def run(folder, i, stmts, mode):
    path = os.path.join(folder, 'h%02d_%s.db' % (i, mode))
    db = hollow.connect(path)
    err = None
    try:
        db.execute('CREATE TABLE t(x)')
        db.execute('INSERT INTO t VALUES (0)')
        for s in stmts:
            try:
                db.execute(s)
            except Exception as e:
                err = err or ('%s -> %s' % (s, e))
        tx = db.storage.in_transaction
        if mode == 'close':
            db.close()
        db2 = hollow.connect(path)
        rows = [r[0] for r in db2.execute('SELECT x FROM t ORDER BY x').rows]
        return tx, rows, err
    except Exception as e:
        return None, 'ERR %s' % e, err

print('platform %s, Python %s' % (platform.machine(), platform.python_version()))
scores = {}
for mode in ('close', 'drop'):
    ok = 0
    with tempfile.TemporaryDirectory() as folder:
        for i, (name, stmts, want_tx, want_rows) in enumerate(CASES, 1):
            tx, rows, err = run(folder, i, stmts, mode)
            same = rows == want_rows
            ok += same
            print('%s %-6s %d. %s: reopen rows=%s (sqlite %s)%s' % (
                'OK  ' if same else 'DIFF', mode, i, name, rows, want_rows,
                '  [stmt error: %s]' % err if err else ''))
    scores[mode] = ok
    print('%s: %d of %d match SQLite' % (mode, ok, len(CASES)))
print('savepoint close: %d of %d match SQLite after db.close(), %d of %d after a plain drop'
      % (scores['close'], len(CASES), scores['drop'], len(CASES)))
sys.exit(0)  # a mismatch is the measured result, not a crash: exit 0 so it is recorded
