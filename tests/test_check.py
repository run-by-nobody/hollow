"""CHECK constraints: enforced on INSERT and UPDATE, persisted across reopen. Owner: Ada."""
import os
import tempfile
import unittest

import hollow
from hollow import HollowError


class CheckConstraints(unittest.TestCase):
    def table(self, db):
        db.execute("CREATE TABLE emp (id INTEGER PRIMARY KEY, pay INTEGER CHECK (pay >= 0))")

    def test_insert_violation_raises_and_writes_nothing(self):
        db = hollow.connect()
        self.table(db)
        db.execute("INSERT INTO emp VALUES (1, 100)")
        with self.assertRaises(HollowError):
            db.execute("INSERT INTO emp VALUES (2, -1)")
        self.assertEqual(db.execute("SELECT count(*) FROM emp").rows, [(1,)])

    def test_multi_row_insert_is_all_or_nothing(self):
        db = hollow.connect()
        self.table(db)
        with self.assertRaises(HollowError):
            db.execute("INSERT INTO emp VALUES (1, 10), (2, -5), (3, 20)")
        self.assertEqual(db.execute("SELECT count(*) FROM emp").rows, [(0,)])

    def test_update_violation_raises_and_keeps_old_value(self):
        db = hollow.connect()
        self.table(db)
        db.execute("INSERT INTO emp VALUES (1, 100)")
        with self.assertRaises(HollowError):
            db.execute("UPDATE emp SET pay = pay - 500 WHERE id = 1")
        self.assertEqual(db.execute("SELECT pay FROM emp").rows, [(100,)])

    def test_null_passes_check(self):
        db = hollow.connect()
        db.execute("CREATE TABLE t (n INTEGER CHECK (n > 0))")
        db.execute("INSERT INTO t VALUES (NULL)")   # NULL is not false: it passes
        self.assertEqual(db.execute("SELECT n FROM t").rows, [(None,)])

    def test_function_and_collate_in_check(self):
        db = hollow.connect()
        db.execute("CREATE TABLE tag (t TEXT CHECK (t = lower(t)))")
        db.execute("INSERT INTO tag VALUES ('red')")
        with self.assertRaises(HollowError):
            db.execute("INSERT INTO tag VALUES ('Red')")
        db.execute("CREATE TABLE d (s TEXT CHECK (s COLLATE NOCASE <> 'bad'))")
        with self.assertRaises(HollowError):
            db.execute("INSERT INTO d VALUES ('BAD')")

    def test_table_level_check(self):
        db = hollow.connect()
        db.execute("CREATE TABLE r (a INT, b INT, CHECK (a < b))")
        db.execute("INSERT INTO r VALUES (1, 2)")
        with self.assertRaises(HollowError):
            db.execute("INSERT INTO r VALUES (5, 2)")

    def test_or_ignore_skips_failing_row(self):
        db = hollow.connect()
        self.table(db)
        db.execute("INSERT OR IGNORE INTO emp VALUES (1, 10), (2, -1), (3, 30)")
        self.assertEqual(db.execute("SELECT id FROM emp ORDER BY id").rows, [(1,), (3,)])

    def test_check_survives_reopen(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            db = hollow.connect(path=path)
            self.table(db)
            db.execute("INSERT INTO emp VALUES (1, 100)")
            db.close()
            db = hollow.connect(path=path)
            with self.assertRaises(HollowError):     # the CHECK is still enforced after reopen
                db.execute("INSERT INTO emp VALUES (2, -1)")
            db.close()
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
