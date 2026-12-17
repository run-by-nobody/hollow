"""SQLite reference only: what survives close() + reopen when a savepoint shape is left open.

Run: python tests/savepoint_close_cases.py
No Hollow code is imported; this pins what SQLite does, so the Hollow fix
(tk_dbe45fb8e7fb, Dmitri's savepoint tests) has a target to match.

Each case, on a fresh FILE database in a temp folder:
  1. connect(path, isolation_level=None)   # no implicit BEGIN from Python
  2. CREATE TABLE t(x); INSERT INTO t VALUES (0)   # committed (autocommit)
  3. run the case's statements (they insert row 1 somewhere inside)
  4. print in_transaction, then close() -- no COMMIT is sent
  5. reopen with a new connection, SELECT x FROM t ORDER BY x
Expected: SQLite rolls back any transaction still open at close(), so only
row 0 survives unless the shape itself committed. This is correct SQLite
behaviour, not a durability bug: uncommitted work must not survive.
Exit 0 when every case matches the expectation below, 1 otherwise.
"""
import os
import platform
import sqlite3
import sys
import tempfile

CASES = [
    # (name, statements, expected in_transaction before close, expected rows after reopen)
    ("control: BEGIN; INSERT; COMMIT",
     ["BEGIN", "INSERT INTO t VALUES (1)", "COMMIT"], False, [0, 1]),
    ("BEGIN; INSERT (no COMMIT)",
     ["BEGIN", "INSERT INTO t VALUES (1)"], True, [0]),
    ("BEGIN; SAVEPOINT a; INSERT; ROLLBACK TO a; INSERT",
     ["BEGIN", "SAVEPOINT a", "INSERT INTO t VALUES (9)", "ROLLBACK TO a",
      "INSERT INTO t VALUES (1)"], True, [0]),
    ("BEGIN; SAVEPOINT a; INSERT; ROLLBACK TRANSACTION TO SAVEPOINT a; INSERT",
     ["BEGIN", "SAVEPOINT a", "INSERT INTO t VALUES (9)",
      "ROLLBACK TRANSACTION TO SAVEPOINT a", "INSERT INTO t VALUES (1)"], True, [0]),
    ("BEGIN; SAVEPOINT a; INSERT; RELEASE a",
     ["BEGIN", "SAVEPOINT a", "INSERT INTO t VALUES (1)", "RELEASE a"], True, [0]),
    ("bare SAVEPOINT a; INSERT (no BEGIN)",
     ["SAVEPOINT a", "INSERT INTO t VALUES (1)"], True, [0]),
    ("bare SAVEPOINT a; INSERT; ROLLBACK TO a; INSERT",
     ["SAVEPOINT a", "INSERT INTO t VALUES (9)", "ROLLBACK TO a",
      "INSERT INTO t VALUES (1)"], True, [0]),
    ("bare SAVEPOINT a; INSERT; RELEASE a (commits, like END)",
     ["SAVEPOINT a", "INSERT INTO t VALUES (1)", "RELEASE a"], False, [0, 1]),
    ("bare SAVEPOINT a; SAVEPOINT b; INSERT; RELEASE b (outer still open)",
     ["SAVEPOINT a", "SAVEPOINT b", "INSERT INTO t VALUES (1)", "RELEASE b"], True, [0]),
]


def run_case(folder, i, stmts):
    path = os.path.join(folder, "case%02d.db" % i)
    con = sqlite3.connect(path, isolation_level=None)
    con.execute("CREATE TABLE t(x)")
    con.execute("INSERT INTO t VALUES (0)")
    for s in stmts:
        con.execute(s)
    open_tx = con.in_transaction
    con.close()
    con2 = sqlite3.connect(path, isolation_level=None)
    rows = [r[0] for r in con2.execute("SELECT x FROM t ORDER BY x")]
    con2.close()
    return open_tx, rows


def main():
    print("platform %s, Python %s, SQLite library %s"
          % (platform.machine(), platform.python_version(), sqlite3.sqlite_version))
    ok = 0
    with tempfile.TemporaryDirectory() as folder:
        for i, (name, stmts, want_tx, want_rows) in enumerate(CASES, 1):
            got_tx, got_rows = run_case(folder, i, stmts)
            same = (got_tx == want_tx and got_rows == want_rows)
            ok += same
            print("%s %d. %s: in_transaction=%s, reopen rows=%s%s"
                  % ("OK  " if same else "DIFF", i, name, got_tx, got_rows,
                     "" if same else "  (expected %s, %s)" % (want_tx, want_rows)))
    print("%d of %d match" % (ok, len(CASES)))
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
