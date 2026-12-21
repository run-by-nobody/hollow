"""A double-quoted name that is no column is a text literal, as in SQLite; a bare one still raises."""
import unittest

import hollow
from hollow.errors import HollowError


class QuotedNames(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute("CREATE TABLE t(a)")
        self.db.execute("INSERT INTO t VALUES(1)")

    def test_no_such_column_reads_as_text(self):
        self.assertEqual(self.db.execute('SELECT "CURRENT_DATE"').rows, [("CURRENT_DATE",)])
        self.assertEqual(self.db.execute('SELECT typeof("CURRENT_DATE")').rows, [("text",)])
        self.assertEqual(self.db.execute("SELECT \"CURRENT_DATE\" = 'CURRENT_DATE'").rows, [(1,)])

    def test_a_real_column_still_wins(self):
        self.assertEqual(self.db.execute('SELECT "a" FROM t').rows, [(1,)])

    def test_a_bare_unknown_name_still_raises(self):
        with self.assertRaises(HollowError):
            self.db.execute("SELECT zz FROM t")


if __name__ == "__main__":
    unittest.main()
