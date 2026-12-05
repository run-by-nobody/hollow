"""INSERT must not read the table back on every statement.

    python -m unittest tests.test_insert_speed

Day one: each INSERT scanned the whole table for the UNIQUE check, so 5,000
inserts on disk read 12.5 million rows (52.7 s measured). These tests count
rows read from storage, not seconds: they fail on any machine if the cost of
one INSERT grows with the table again. They also check that the keys the
executor now remembers never go stale.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hollow
from hollow.errors import HollowError


class Counting:
    """Wraps a storage and counts the rows handed out by scan()."""

    def __init__(self, inner):
        self.inner = inner
        self.rows_read = 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def scan(self, table):
        for item in self.inner.scan(table):
            self.rows_read += 1
            yield item


class Base:
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = self.connect()
        self.db.storage = self.count = Counting(self.db.storage)

    def tearDown(self):
        self.db.close()
        self.dir.cleanup()

    def rows(self, sql):
        return self.db.execute(sql).rows

    def refused(self, sql, message):
        with self.assertRaises(HollowError) as caught:
            self.db.execute(sql)
        self.assertIn(message, str(caught.exception))

    # -- the cost
    def test_inserts_do_not_read_the_table_back(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a INTEGER UNIQUE, b TEXT)")
        for i in range(300):
            self.db.execute("INSERT INTO t VALUES (%d, %d, 'x')" % (i + 1, i))
        self.assertEqual(self.count.rows_read, 0)      # day one: 44,850
        self.assertEqual(self.rows("SELECT count(*) FROM t"), [(300,)])

    def test_table_filled_before_is_read_once(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, b TEXT)")
        for i in range(100):
            self.db.execute("INSERT INTO t (b) VALUES ('x')")
        self.db._keys.clear()                          # as after reopening the file
        self.count.rows_read = 0
        for i in range(100):
            self.db.execute("INSERT INTO t (b) VALUES ('y')")
        self.assertEqual(self.count.rows_read, 100)    # one pass, not one per insert
        self.assertEqual(self.rows("SELECT max(id), count(*) FROM t"), [(200, 200)])

    def test_no_unique_column_no_read_at_all(self):
        self.db.execute("CREATE TABLE t (a INTEGER, b TEXT)")
        for i in range(50):
            self.db.execute("INSERT INTO t VALUES (1, 'x')")
        self.db._keys.clear()
        self.db.execute("INSERT INTO t VALUES (1, 'x')")
        self.assertEqual(self.count.rows_read, 0)

    # -- UPDATE and DELETE keep the keys instead of forgetting them, so a following
    #    INSERT does not read the whole table back (day one it did, once per statement)
    def test_insert_after_update_does_not_reread(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a INTEGER UNIQUE, b TEXT)")
        for i in range(100):
            self.db.execute("INSERT INTO t VALUES (%d, %d, 'x')" % (i + 1, i))
        self.db.execute("UPDATE t SET b = 'y' WHERE id = 50")
        self.count.rows_read = 0
        self.db.execute("INSERT INTO t VALUES (200, 500, 'z')")
        self.assertEqual(self.count.rows_read, 0)       # the keys survived the UPDATE
        self.refused("INSERT INTO t VALUES (201, 500, 'z')",  # and they still tell the truth
                     "UNIQUE constraint failed: t.a")

    def test_insert_after_delete_does_not_reread(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a INTEGER UNIQUE, b TEXT)")
        for i in range(100):
            self.db.execute("INSERT INTO t VALUES (%d, %d, 'x')" % (i + 1, i))
        self.db.execute("DELETE FROM t WHERE a = 49")   # frees the key 49
        self.count.rows_read = 0
        self.db.execute("INSERT INTO t VALUES (200, 49, 'z')")   # 49 is free again
        self.assertEqual(self.count.rows_read, 0)       # the keys survived the DELETE
        self.refused("INSERT INTO t VALUES (201, 48, 'z')",
                     "UNIQUE constraint failed: t.a")

    def test_update_then_insert_loop_cost_is_only_the_update_scans(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a INTEGER UNIQUE, b TEXT)")
        for i in range(100):
            self.db.execute("INSERT INTO t VALUES (%d, %d, 'x')" % (i + 1, i))
        self.count.rows_read = 0
        for k in range(1, 51):                          # UPDATE one row, then add one row
            self.db.execute("UPDATE t SET b = 'y' WHERE id = %d" % k)
            self.db.execute("INSERT INTO t (a, b) VALUES (%d, 'n')" % (1000 + k))
        # Each UPDATE scans once (the table was 99 + k rows before update k); the INSERTs
        # read nothing because the keys were kept. Before the fix the INSERTs re-read the
        # whole table too. sum(99 + k for k in 1..50) = 6225, and not a row more.
        self.assertEqual(self.count.rows_read, 6225)
        self.assertEqual(self.rows("SELECT count(*) FROM t"), [(150,)])

    # -- the remembered keys never lie
    def test_duplicate_is_still_refused(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a TEXT UNIQUE)")
        self.db.execute("INSERT INTO t VALUES (1, 'one')")
        self.refused("INSERT INTO t VALUES (1, 'two')", "UNIQUE constraint failed: t.id")
        self.refused("INSERT INTO t VALUES (2, 'one')", "UNIQUE constraint failed: t.a")
        self.refused("INSERT INTO t VALUES (3, 'x'), (4, 'x')", "UNIQUE constraint failed: t.a")
        self.db.execute("INSERT INTO t VALUES (3, 'x')")       # the refused rows left no key
        self.db.execute("INSERT INTO t VALUES (4, NULL), (5, NULL)")
        self.assertEqual(self.rows("SELECT count(*) FROM t"), [(4,)])

    def test_not_null_still_refused(self):
        self.db.execute("CREATE TABLE t (a INTEGER NOT NULL, b TEXT UNIQUE)")
        self.refused("INSERT INTO t VALUES (NULL, 'k')", "NOT NULL constraint failed: t.a")
        self.db.execute("INSERT INTO t VALUES (1, 'k')")

    def test_key_is_free_again_after_delete(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a TEXT UNIQUE)")
        self.db.execute("INSERT INTO t VALUES (1, 'one'), (2, 'two')")
        self.db.execute("DELETE FROM t WHERE id = 2")
        self.db.execute("INSERT INTO t VALUES (NULL, 'two')")
        self.assertEqual(self.rows("SELECT id FROM t WHERE a = 'two'"), [(2,)])

    def test_keys_follow_an_update(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a TEXT UNIQUE)")
        self.db.execute("INSERT INTO t VALUES (1, 'one')")
        self.db.execute("UPDATE t SET a = 'uno', id = 7")
        self.db.execute("INSERT INTO t VALUES (1, 'one')")
        self.refused("INSERT INTO t VALUES (9, 'uno')", "UNIQUE constraint failed: t.a")
        self.db.execute("INSERT INTO t (a) VALUES ('next')")
        self.assertEqual(self.rows("SELECT id FROM t WHERE a = 'next'"), [(8,)])

    def test_keys_do_not_survive_drop_and_create(self):
        self.db.execute("CREATE TABLE t (a TEXT UNIQUE)")
        self.db.execute("INSERT INTO t VALUES ('k')")
        self.db.execute("DROP TABLE t")
        self.db.execute("CREATE TABLE t (a TEXT UNIQUE)")
        self.db.execute("INSERT INTO t VALUES ('k')")
        self.assertEqual(self.rows("SELECT count(*) FROM t"), [(1,)])

    def test_keys_are_forgotten_by_a_storage_rollback(self):
        self.db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a TEXT UNIQUE)")
        self.db.execute("INSERT INTO t VALUES (1, 'one')")
        self.db.storage.begin()
        self.db.storage.insert("t", (2, "two"))
        self.db._keys.clear()
        self.refused("INSERT INTO t VALUES (2, 'x')", "UNIQUE constraint failed: t.id")
        self.db.storage.rollback()
        self.db.execute("INSERT INTO t VALUES (2, 'two')")     # row 2 is gone: allowed
        self.assertEqual(self.rows("SELECT count(*) FROM t"), [(2,)])


class OnDisk(Base, unittest.TestCase):
    def connect(self):
        return hollow.connect(os.path.join(self.dir.name, "t.db"))


class InMemory(Base, unittest.TestCase):
    def connect(self):
        return hollow.connect()


if __name__ == "__main__":
    unittest.main()
