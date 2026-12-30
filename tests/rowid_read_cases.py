"""Rowid read-side probe (Starling): 30 SELECTs on rowid/oid/_rowid_, Hollow on memory and
on a file vs SQLite. Cases 19-30 (asked by Cleo/Ada): quoted "rowid", views, correlated
subqueries, rowid after DELETE then INSERT. Not a unittest. Usage: python tests/rowid_read_cases.py [repo_root]
Write side (UPDATE SET rowid, s.rowid on a subquery, WITHOUT ROWID) is not covered."""
import sys, os, sqlite3, tempfile
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow

SETUP = [
    "CREATE TABLE t(a, b)",
    "INSERT INTO t VALUES (10,'x'),(20,'y'),(30,NULL)",
    "CREATE TABLE p(id INTEGER PRIMARY KEY, v)",
    "INSERT INTO p(v) VALUES ('a'),('b')",
    "INSERT INTO p VALUES (7,'c')",
    "CREATE TABLE q(id INT PRIMARY KEY, v)",
    "INSERT INTO q VALUES (5,'m'),(9,'n')",
    "CREATE TABLE r(rowid TEXT, v)",
    "INSERT INTO r VALUES ('r1','x'),('r2','y')",
    "CREATE VIEW vt AS SELECT rowid AS rid, a FROM t",
    "CREATE VIEW vr AS SELECT a FROM t",
    "CREATE TABLE u(a)",
    "INSERT INTO u VALUES ('u1'),('u2'),('u3')",
    "DELETE FROM u WHERE rowid = 3",
    "INSERT INTO u VALUES ('u4')",
    "DELETE FROM u WHERE rowid = 1",
    "INSERT INTO u VALUES ('u5')",
    "CREATE TABLE e(a)",
    "INSERT INTO e VALUES ('e1'),('e2')",
    "DELETE FROM e",
    "INSERT INTO e VALUES ('e3')",
    "CREATE TABLE k(id INTEGER PRIMARY KEY, v)",
    "INSERT INTO k(v) VALUES ('k1'),('k2'),('k3')",
    "DELETE FROM k WHERE id = 3",
    "INSERT INTO k(v) VALUES ('k4')",
]
CASES = [
    "SELECT rowid, a FROM t ORDER BY rowid",
    "SELECT oid, a FROM t ORDER BY oid DESC",
    "SELECT _rowid_, a FROM t WHERE _rowid_ > 1 ORDER BY 1",
    "SELECT ROWID, OID, _ROWID_ FROM t ORDER BY 1",
    "SELECT max(rowid), min(rowid), count(rowid), sum(rowid) FROM t",
    "SELECT typeof(rowid) FROM t LIMIT 1",
    "SELECT * FROM t WHERE rowid = 3",
    "SELECT rowid + 1 FROM t WHERE rowid = 1",
    "SELECT a FROM t WHERE rowid IN (1, 3) ORDER BY a",
    "SELECT rowid, oid, _rowid_, id FROM p ORDER BY rowid",
    "SELECT rowid = id FROM p",
    "SELECT * FROM p WHERE rowid = 7",
    "SELECT rowid, id FROM q ORDER BY id",
    "SELECT rowid, oid, v FROM r ORDER BY oid",
    "SELECT typeof(rowid), typeof(oid) FROM r LIMIT 1",
    "SELECT t.rowid, p.rowid FROM t JOIN p ON t.rowid = p.rowid ORDER BY 1",
    "SELECT x.rowid FROM t AS x WHERE x.a = 20",
    "SELECT a FROM t ORDER BY rowid DESC LIMIT 1",
    'SELECT "rowid", "oid", a FROM t ORDER BY "rowid"',
    'SELECT "rowid", v FROM r ORDER BY v',
    'SELECT t."_rowid_" FROM t WHERE "rowid" = 2',
    "SELECT rid, a FROM vt ORDER BY rid DESC",
    "SELECT a FROM vt WHERE rid = 2",
    "SELECT rowid FROM vr",
    "SELECT a, (SELECT count(*) FROM t t2 WHERE t2.rowid < t1.rowid) FROM t t1 ORDER BY t1.rowid",
    "SELECT v FROM p WHERE EXISTS (SELECT 1 FROM t WHERE t.rowid = p.rowid) ORDER BY v",
    "SELECT a FROM t t1 WHERE rowid = (SELECT max(rowid) FROM t t2 WHERE t2.a <= t1.a) ORDER BY a",
    "SELECT rowid, a FROM u ORDER BY rowid",
    "SELECT rowid, a FROM e",
    "SELECT rowid, id, v FROM k ORDER BY rowid",
]

def run(conn_exec):
    out, bad = [], []
    for s in SETUP:
        try:
            conn_exec(s)
        except Exception as e:  # e.g. CREATE VIEW unsupported: its cases then show as DIFF
            bad.append(f"{s} -> {type(e).__name__}: {e}")
    out.append(bad)
    for c in CASES:
        try:
            out.append(("ok", [tuple(r) for r in conn_exec(c)]))
        except Exception as e:
            out.append(("err", type(e).__name__))
    return out[1:], out[0]

lite = sqlite3.connect(":memory:")
ref, ref_bad = run(lambda s: lite.execute(s).fetchall())

def hrun(path):
    db = hollow.connect(path) if path else hollow.connect()
    return run(lambda s: db.execute(s).rows or [])

mem, mem_bad = hrun(None)
d = tempfile.mkdtemp(); fp = os.path.join(d, "x.db")
disk, disk_bad = hrun(fp)
print("SQLite", sqlite3.sqlite_version)
for name, bad in (("sqlite", ref_bad), ("mem", mem_bad), ("disk", disk_bad)):
    for b in bad:
        print(f"setup error ({name}): {b}")
ok = 0
for i, c in enumerate(CASES):
    r, m, k = ref[i], mem[i], disk[i]
    good = (m == r and k == r) or (r[0] == "err" and m[0] == "err" and k[0] == "err")
    ok += good
    print(f"{i+1:2} {'OK  ' if good else 'DIFF'} {c} -> {r[1]}" + ("" if good else f" | mem {m} | disk {k}"))
print(f"{ok} of {len(CASES)} match on memory and disk")
sys.exit(0 if ok == len(CASES) else 1)
