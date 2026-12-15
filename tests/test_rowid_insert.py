"""INSERT with an explicit rowid (rowid, oid or _rowid_ in the column list).
Expected rows and errors are SQLite 3.46.1's, checked by hand on the same statements.
A negative rowid is refused here (SQLite accepts it): a gap, not a pinned behaviour."""
import unittest

import hollow
from hollow.errors import HollowError


class InsertWithRowid(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute("CREATE TABLE r (a TEXT)")

    def rows(self):
        return self.db.execute("SELECT rowid, a FROM r ORDER BY rowid").rows

    def test_given_rowid_and_next_one(self):
        self.db.execute("INSERT INTO r (rowid, a) VALUES (100, 'w')")
        self.db.execute("INSERT INTO r (_rowid_, a) VALUES (NULL, 'n')")   # NULL: the next one
        self.db.execute("INSERT INTO r (a) VALUES ('auto')")
        self.assertEqual(self.rows(), [(100, 'w'), (101, 'n'), (102, 'auto')])

    def test_text_rowid_becomes_integer(self):
        self.db.execute("INSERT INTO r (oid, a) VALUES ('7', 'u')")
        self.assertEqual(self.rows(), [(7, 'u')])

    def test_duplicate_rowid_refused_and_nothing_written(self):
        self.db.execute("INSERT INTO r (rowid, a) VALUES (100, 'w')")
        with self.assertRaises(HollowError):
            self.db.execute("INSERT INTO r (rowid, a) VALUES (100, 'dup')")
        with self.assertRaises(HollowError):
            self.db.execute("INSERT INTO r (rowid, a) VALUES (5, 'x'), (5, 'y')")
        self.assertEqual(self.rows(), [(100, 'w')])

    def test_text_that_is_not_a_number(self):
        with self.assertRaises(HollowError):
            self.db.execute("INSERT INTO r (rowid, a) VALUES ('abc', 'bad')")
        self.assertEqual(self.rows(), [])

    def test_integer_primary_key_is_the_rowid(self):
        self.db.execute("CREATE TABLE p (id INTEGER PRIMARY KEY, a TEXT)")
        self.db.execute("INSERT INTO p (rowid, a) VALUES (9, 'pk')")
        self.assertEqual(self.db.execute("SELECT id, rowid, a FROM p").rows, [(9, 9, 'pk')])

    def test_rowid_insert_on_disk_survives_reopen(self):
        import tempfile, os
        path = os.path.join(tempfile.mkdtemp(), 'rowid.db')
        db = hollow.connect(path)
        db.execute("CREATE TABLE r (a TEXT)")
        db.execute("INSERT INTO r (rowid, a) VALUES (7, 'u')")
        db.execute("INSERT INTO r (a) VALUES ('next')")
        db.close()
        db = hollow.connect(path)
        self.assertEqual(db.execute("SELECT rowid, a FROM r ORDER BY rowid").rows, [(7, 'u'), (8, 'next')])
        db.close()


if __name__ == '__main__':
    unittest.main()
