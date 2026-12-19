"""Rowid write probe (Starling): nine cases tk_535cd8fb63a5 still has open (six, plus the three next-rowid traps Starling sent).

Negative rowids, and an explicit rowid with INSERT OR IGNORE, OR REPLACE,
ON CONFLICT(rowid) DO UPDATE and ON CONFLICT DO NOTHING. Each case runs on a
fresh database in SQLite (the reference) and in Hollow, and compares the result
of every statement: rows, or both refuse. Not a unittest (name does not start
with test_), so it does not change the unit-suite count.

Run from the project folder:
    python tests/rowid_cases.py          # Hollow in memory
    python tests/rowid_cases.py --disk   # Hollow on a file
Prints the SQLite version, SAME/DIFF per case, and "N of M match".
Exit code 0 when all match, 1 otherwise.
"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow  # noqa: E402

BASE = ["CREATE TABLE r (a TEXT)"]
CASES = [
    ("negative rowid",
     BASE + ["INSERT INTO r (rowid, a) VALUES (-5, 'neg')",
             "SELECT rowid, a FROM r"]),
    ("next auto rowid after a negative one",
     BASE + ["INSERT INTO r (rowid, a) VALUES (-5, 'neg')",
             "INSERT INTO r (a) VALUES ('nx')",
             "SELECT rowid, a FROM r ORDER BY rowid"]),
    ("INSERT OR IGNORE on a taken rowid",
     BASE + ["INSERT INTO r (rowid, a) VALUES (1, 'x')",
             "INSERT OR IGNORE INTO r (rowid, a) VALUES (1, 'y')",
             "SELECT rowid, a FROM r"]),
    ("INSERT OR REPLACE on a taken rowid",
     BASE + ["INSERT INTO r (rowid, a) VALUES (1, 'x')",
             "INSERT OR REPLACE INTO r (rowid, a) VALUES (1, 'y')",
             "SELECT rowid, a FROM r"]),
    ("ON CONFLICT(rowid) DO UPDATE",
     BASE + ["INSERT INTO r (rowid, a) VALUES (1, 'x')",
             "INSERT INTO r (rowid, a) VALUES (1, 'y') ON CONFLICT(rowid) DO UPDATE SET a = 'up'",
             "SELECT rowid, a FROM r"]),
    ("ON CONFLICT DO NOTHING",
     BASE + ["INSERT INTO r (rowid, a) VALUES (1, 'x')",
             "INSERT INTO r (rowid, a) VALUES (1, 'y') ON CONFLICT DO NOTHING",
             "SELECT rowid, a FROM r"]),
    ("auto rowid goes back down after a delete (1,2,3, delete 3, auto)",
     BASE + ["INSERT INTO r (rowid, a) VALUES (1, 'a')",
             "INSERT INTO r (rowid, a) VALUES (2, 'b')",
             "INSERT INTO r (rowid, a) VALUES (3, 'c')",
             "DELETE FROM r WHERE rowid = 3",
             "INSERT INTO r (a) VALUES ('d')",
             "SELECT rowid, a FROM r ORDER BY rowid"]),
    ("auto rowid after a negative and a positive (-5, 3, auto)",
     BASE + ["INSERT INTO r (rowid, a) VALUES (-5, 'neg')",
             "INSERT INTO r (rowid, a) VALUES (3, 'p')",
             "INSERT INTO r (a) VALUES ('nx')",
             "SELECT rowid, a FROM r ORDER BY rowid"]),
    ("auto rowid after two negatives, one deleted (-5, -2, delete -2, auto)",
     BASE + ["INSERT INTO r (rowid, a) VALUES (-5, 'neg')",
             "INSERT INTO r (rowid, a) VALUES (-2, 'neg2')",
             "DELETE FROM r WHERE rowid = -2",
             "INSERT INTO r (a) VALUES ('nx')",
             "SELECT rowid, a FROM r ORDER BY rowid"]),
]


def run(execute, stmts):
    """One result per statement: its rows, or 'ERR' if it was refused."""
    out = []
    for s in stmts:
        try:
            out.append(execute(s))
        except Exception as e:  # both sides refusing counts as the same
            out.append(("ERR", type(e).__name__, str(e)[:60]))
    return out


def refused(x):
    return isinstance(x, tuple) and x[:1] == ("ERR",)


def same(a, b):
    if refused(a) or refused(b):
        return refused(a) and refused(b)
    return [tuple(r) for r in a] == [tuple(r) for r in b]


def main():
    disk = "--disk" in sys.argv
    print("SQLite", sqlite3.sqlite_version, "| Hollow", "on disk" if disk else "in memory")
    ok = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, stmts) in enumerate(CASES, 1):
            sq = sqlite3.connect(":memory:")
            s = run(lambda q: sq.execute(q).fetchall(), stmts)
            sq.close()
            h = hollow.connect(os.path.join(tmp, "c%d.db" % i) if disk else None)
            hv = run(lambda q: list(h.execute(q).rows), stmts)
            try:
                h.close()
            except Exception:
                pass
            match = all(same(x, y) for x, y in zip(s, hv))
            ok += match
            print("%d %s  %s" % (i, "SAME" if match else "DIFF", name))
            print("    sqlite", s[-2:])
            print("    hollow", hv[-2:])
    print("%d of %d match" % (ok, len(CASES)))
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
