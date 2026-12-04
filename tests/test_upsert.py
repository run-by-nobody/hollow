"""INSERT ... ON CONFLICT (UPSERT) and the REPLACE NOT-NULL fallback. Owner: Ada.

The query-by-query comparison with SQLite is tests/corpus/starling_04.sql; this file
locks the parser shape and the row-level behaviour so a later change cannot drift silently.
Every expected answer was checked on SQLite 3.46.1.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow  # noqa: E402
from hollow import nodes as N  # noqa: E402
from hollow.errors import HollowError  # noqa: E402
from hollow.parser import parse  # noqa: E402


class ParserTest(unittest.TestCase):
    def test_do_nothing_bare(self):
        stmt = parse("INSERT INTO t (a) VALUES (1) ON CONFLICT DO NOTHING")[0]
        self.assertEqual(stmt.upsert, N.Upsert(None, 'NOTHING', None, None))

    def test_do_update_with_target_and_where(self):
        stmt = parse("INSERT INTO t (a, b) VALUES (1, 2) "
                     "ON CONFLICT(a) DO UPDATE SET b = b + excluded.b WHERE excluded.b > b")[0]
        self.assertEqual(stmt.upsert.target, ['a'])
        self.assertEqual(stmt.upsert.action, 'UPDATE')
        self.assertEqual([c for c, _ in stmt.upsert.sets], ['b'])
        self.assertIsNotNone(stmt.upsert.where)

    def test_plain_insert_has_no_upsert(self):
        self.assertIsNone(parse("INSERT INTO t (a) VALUES (1)")[0].upsert)

    def test_what_is_not_parsed(self):
        for sql in ("INSERT INTO t (a) VALUES (1) ON CONFLICT",
                    "INSERT INTO t (a) VALUES (1) ON CONFLICT DO",
                    "INSERT INTO t (a) VALUES (1) ON CONFLICT DO UPDATE",
                    "INSERT INTO t (a) VALUES (1) ON CONFLICT DO UPDATE SET"):
            with self.assertRaises(HollowError, msg=sql):
                parse(sql)


class UpsertTest(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute("CREATE TABLE inv (sku TEXT PRIMARY KEY, qty INTEGER NOT NULL DEFAULT 0, price REAL)")
        self.db.execute("INSERT INTO inv VALUES ('a1', 5, 2.5), ('b2', 0, NULL)")

    def rows(self, sql):
        return self.db.execute(sql).rows

    def test_do_update_uses_existing_and_excluded(self):
        r = self.db.execute("INSERT INTO inv (sku, qty, price) VALUES ('b2', 7, 3.0) "
                            "ON CONFLICT(sku) DO UPDATE SET qty = qty + excluded.qty, "
                            "price = coalesce(price, excluded.price)")
        self.assertEqual(r.rowcount, 1)
        self.assertEqual(self.rows("SELECT qty, price FROM inv WHERE sku = 'b2'"), [(7, 3.0)])

    def test_do_nothing_on_conflict_changes_nothing(self):
        r = self.db.execute("INSERT INTO inv (sku, qty) VALUES ('a1', 99) ON CONFLICT DO NOTHING")
        self.assertEqual(r.rowcount, 0)
        self.assertEqual(self.rows("SELECT qty FROM inv WHERE sku = 'a1'"), [(5,)])

    def test_no_conflict_is_a_plain_insert(self):
        r = self.db.execute("INSERT INTO inv (sku, qty) VALUES ('c3', 1) ON CONFLICT(sku) DO UPDATE SET qty = 0")
        self.assertEqual(r.rowcount, 1)
        self.assertEqual(self.rows("SELECT qty FROM inv WHERE sku = 'c3'"), [(1,)])

    def test_do_update_where_false_skips(self):
        self.db.execute("INSERT INTO inv (sku, qty) VALUES ('g7', 2)")
        r = self.db.execute("INSERT INTO inv (sku, qty) VALUES ('g7', 5) "
                            "ON CONFLICT(sku) DO UPDATE SET qty = excluded.qty * 10 WHERE excluded.qty > qty")
        self.assertEqual(r.rowcount, 1)
        self.assertEqual(self.rows("SELECT qty FROM inv WHERE sku = 'g7'"), [(50,)])
        r = self.db.execute("INSERT INTO inv (sku, qty) VALUES ('g7', 1) "
                            "ON CONFLICT(sku) DO UPDATE SET qty = excluded.qty WHERE excluded.qty > qty")
        self.assertEqual(r.rowcount, 0)
        self.assertEqual(self.rows("SELECT qty FROM inv WHERE sku = 'g7'"), [(50,)])

    def test_replace_notnull_falls_back_to_default(self):
        r = self.db.execute("INSERT OR REPLACE INTO inv (sku, qty, price) VALUES ('f6', NULL, 0.5)")
        self.assertEqual(r.rowcount, 1)
        self.assertEqual(self.rows("SELECT qty, typeof(qty) FROM inv WHERE sku = 'f6'"), [(0, 'integer')])

    def test_replace_notnull_without_default_still_raises(self):
        self.db.execute("CREATE TABLE t (a INTEGER PRIMARY KEY, b INTEGER NOT NULL)")
        with self.assertRaises(HollowError):
            self.db.execute("INSERT OR REPLACE INTO t (a, b) VALUES (1, NULL)")


if __name__ == '__main__':
    unittest.main()
