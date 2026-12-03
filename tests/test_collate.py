"""expr COLLATE name as an operator: 'a' COLLATE NOCASE < 'B', ORDER BY n COLLATE NOCASE.
Found by Starling (tests/corpus/starling_02.sql line 18). Each statement runs on Hollow and
on sqlite3, in memory and on a file; sqlite3 appears here only as the reference. Owner: Ada.
The three statements in OPEN are known misses (DISTINCT, GROUP BY, min/max): they fail on purpose
until select.py groups through the collation."""

import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import hollow  # noqa: E402

SETUP = ["CREATE TABLE t (id INTEGER PRIMARY KEY, n TEXT, c TEXT COLLATE NOCASE, r TEXT DEFAULT 'x' COLLATE RTRIM)",
 "INSERT INTO t VALUES (1,'b','B','x '),(2,'A','a','x'),(3,'a','A','y'),(4,'B','b','X'),(5,NULL,NULL,NULL)",
 "CREATE INDEX tn ON t(n)"]
QUERIES = ["SELECT 1 = 1.0, '1' = 1, 'a' < 'B', 'a' COLLATE NOCASE < 'B', NULL = NULL, NULL IS NULL, NULL IS NOT 1",
 "SELECT 'a' = 'A' COLLATE NOCASE, 'a' COLLATE NOCASE = 'A', 'a ' = 'a' COLLATE RTRIM, 'a' COLLATE BINARY = 'A'",
 "SELECT id FROM t WHERE n = 'a' COLLATE NOCASE ORDER BY id",
 "SELECT id FROM t WHERE n COLLATE NOCASE = 'a' ORDER BY id",
 "SELECT id FROM t WHERE c = 'a' ORDER BY id",
 "SELECT id FROM t WHERE c COLLATE BINARY = 'a' ORDER BY id",
 "SELECT id FROM t WHERE c = 'a' COLLATE BINARY ORDER BY id",
 "SELECT id FROM t WHERE 'a' COLLATE BINARY = c ORDER BY id",
 "SELECT id, n FROM t ORDER BY n COLLATE NOCASE, id",
 "SELECT id, n FROM t ORDER BY n COLLATE NOCASE DESC, id DESC",
 "SELECT id, n FROM t ORDER BY 2 COLLATE NOCASE, 1",
 "SELECT id, n AS z FROM t ORDER BY z COLLATE NOCASE, id",
 "SELECT id FROM t ORDER BY c COLLATE BINARY, id",
 "SELECT id FROM t ORDER BY c, id",
 "SELECT id FROM t WHERE n COLLATE NOCASE IN ('A') ORDER BY id",
 "SELECT id FROM t WHERE n COLLATE NOCASE BETWEEN 'A' AND 'A' ORDER BY id",
 "SELECT id FROM t WHERE n BETWEEN 'A' COLLATE NOCASE AND 'A' ORDER BY id",
 "SELECT id FROM t WHERE r = 'x' ORDER BY id",
 "SELECT id FROM t WHERE (n || '') COLLATE NOCASE = 'A' ORDER BY id",
 "SELECT id FROM t WHERE n || '' = 'A' COLLATE NOCASE ORDER BY id",
 "SELECT id FROM t WHERE upper(n COLLATE NOCASE) = 'a' ORDER BY id",
 "SELECT - id COLLATE NOCASE, typeof(n COLLATE NOCASE), n COLLATE NOCASE FROM t ORDER BY id",
 "SELECT n COLLATE NOCASE AS q FROM t WHERE id = 2",
 "SELECT 'a' COLLATE NOPE = 'A'",
 "SELECT id FROM t WHERE n = 'a' COLLATE",
 "SELECT a.id, b.id FROM t a JOIN t b ON a.n = b.n COLLATE NOCASE AND a.id < b.id ORDER BY 1, 2",
 "SELECT a.id, b.id FROM t a JOIN t b ON a.n COLLATE NOCASE = b.n AND a.id < b.id ORDER BY 1, 2",
 "SELECT count(*) FROM t WHERE id COLLATE NOCASE = '2'",
 "SELECT CASE n COLLATE NOCASE WHEN 'a' THEN 1 ELSE 0 END FROM t ORDER BY id",
 "SELECT DISTINCT n COLLATE NOCASE FROM t ORDER BY 1",
 "SELECT n COLLATE NOCASE, count(*) FROM t GROUP BY n COLLATE NOCASE ORDER BY 1",
 "SELECT min(n COLLATE NOCASE), max(n COLLATE NOCASE) FROM t",
 "INSERT INTO t (id, n) VALUES (9, 'q')", "SELECT id, r FROM t WHERE r = 'X ' ORDER BY id",
 "UPDATE t SET n = 'zz' WHERE n = 'B' COLLATE NOCASE", "SELECT id, n FROM t ORDER BY id",
 "DELETE FROM t WHERE c COLLATE BINARY = 'A'", "SELECT id FROM t ORDER BY id",
]
OPEN = [
    "SELECT DISTINCT n COLLATE NOCASE FROM t ORDER BY 1",
    "SELECT n COLLATE NOCASE, count(*) FROM t GROUP BY n COLLATE NOCASE ORDER BY 1",
    "SELECT min(n COLLATE NOCASE), max(n COLLATE NOCASE) FROM t",
]


def _run(conn, sql, is_hollow):
    try:
        r = conn.execute(sql)
        return list(r.rows) if is_hollow else r.fetchall()
    except Exception as e:  # two refusals agree, whatever the words
        return "refused" if is_hollow or isinstance(e, sqlite3.Error) else "crash: %r" % (e,)


def _answers(path, statements):
    h = hollow.connect(path)
    s = sqlite3.connect(":memory:", isolation_level=None)
    try:
        return [(q, _run(h, q, True), _run(s, q, False)) for q in statements]
    finally:
        s.close()
        if hasattr(h, "close"):
            h.close()


class CollateOperator(unittest.TestCase):
    def check(self, path):
        for q, got, want in _answers(path, SETUP + [q for q in QUERIES if q not in OPEN]):
            with self.subTest(sql=q):
                self.assertEqual(got, want)

    def test_memory(self):
        self.check(None)

    def test_disk(self):
        with tempfile.TemporaryDirectory() as d:
            self.check(os.path.join(d, "collate.db"))

    @unittest.expectedFailure
    def test_grouping_through_a_collation(self):
        for q, got, want in _answers(None, SETUP + OPEN)[len(SETUP):]:
            self.assertEqual(got, want, q)


if __name__ == "__main__":
    unittest.main()
