"""The implicit rowid column in SQL (SELECT, WHERE, ORDER BY, DELETE, UPDATE).

Expected answers were read from SQLite 3.46.1 (Cleo, 10 Dec). An INTEGER PRIMARY KEY
column is the rowid itself, as in SQLite. Writing rowid (INSERT ... (rowid, ...),
UPDATE ... SET rowid) is not covered here: it needs an explicit rowid in storage.
"""
import unittest

import hollow


SETUP = [
    "CREATE TABLE t(a, b)",
    "INSERT INTO t VALUES (10, 'x'), (20, 'y'), (30, NULL)",
    "CREATE TABLE p(id INTEGER PRIMARY KEY, v)",
    "INSERT INTO p(v) VALUES ('a'), ('b')",
]


class RowidSql(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        for stmt in SETUP:
            self.db.execute(stmt)

    def rows(self, sql):
        return self.db.execute(sql).rows

    def test_select_and_order(self):
        self.assertEqual(self.rows("SELECT rowid, a FROM t ORDER BY rowid"),
                         [(1, 10), (2, 20), (3, 30)])
        self.assertEqual(self.rows("SELECT oid, a FROM t ORDER BY 1 DESC"),
                         [(3, 30), (2, 20), (1, 10)])
        self.assertEqual(self.rows("SELECT _rowid_, a FROM t WHERE rowid > 1"),
                         [(2, 20), (3, 30)])
        self.assertEqual(self.rows("SELECT max(rowid) FROM t"), [(3,)])
        self.assertEqual(self.rows("SELECT rowid + 1 FROM t WHERE rowid = 1"), [(2,)])

    def test_star_does_not_show_rowid(self):
        self.assertEqual(self.rows("SELECT * FROM t WHERE rowid = 3"), [(30, None)])
        self.assertEqual(self.rows("SELECT t.* FROM t NATURAL JOIN t AS t2"),
                         [(10, "x"), (20, "y")])

    def test_join_and_subquery(self):
        self.assertEqual(self.rows("SELECT rowid FROM t WHERE rowid IN "
                                   "(SELECT rowid FROM t WHERE a > 10)"), [(2,), (3,)])
        self.assertEqual(self.rows("SELECT t.rowid FROM t, t AS t2 "
                                   "WHERE t.rowid = t2.rowid AND t.a = 30"), [(3,)])

    def test_integer_primary_key_is_the_rowid(self):
        self.assertEqual(self.rows("SELECT rowid, id, v FROM p ORDER BY rowid"),
                         [(1, 1, "a"), (2, 2, "b")])

    def test_delete_and_update_where_rowid(self):
        self.db.execute("DELETE FROM t WHERE rowid = 2")
        self.assertEqual(self.rows("SELECT a, rowid FROM t"), [(10, 1), (30, 3)])
        self.db.execute("UPDATE t SET a = a + 1 WHERE rowid = 3")
        self.assertEqual(self.rows("SELECT a, rowid FROM t"), [(10, 1), (31, 3)])
        self.db.execute("UPDATE p SET v = 'z' WHERE rowid = 2")
        self.assertEqual(self.rows("SELECT id, v FROM p"), [(1, "a"), (2, "z")])

    def test_a_real_column_named_rowid_wins(self):
        self.db.execute("CREATE TABLE u(rowid, z)")
        self.db.execute("INSERT INTO u VALUES (7, 'p'), (8, 'q')")
        self.assertEqual(self.rows("SELECT rowid, z FROM u ORDER BY rowid"),
                         [(7, "p"), (8, "q")])

    def test_oid_and_rowid_name_the_hidden_rowid_beside_a_real_column(self):
        # starling_12.sql: a real column called rowid does not take oid or _rowid_ (SQLite 3.46.1)
        self.db.execute("CREATE TABLE r3 (rowid TEXT, a INTEGER)")
        self.db.execute("INSERT INTO r3 VALUES ('shadow', 1), ('also', 2)")
        self.assertEqual(self.rows("SELECT rowid, oid, _rowid_ FROM r3 ORDER BY oid"),
                         [("shadow", 1, 1), ("also", 2, 2)])
        self.assertEqual(self.rows("SELECT r3.oid, r3._rowid_, r3.rowid FROM r3 WHERE a = 2"),
                         [(2, 2, "also")])
        self.db.execute("DELETE FROM r3 WHERE oid = 1")
        self.assertEqual(self.rows("SELECT rowid, a FROM r3"), [("also", 2)])


if __name__ == "__main__":
    unittest.main()
