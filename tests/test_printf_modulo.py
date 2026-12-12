"""printf()/format(), % on text operands, substr() with a NULL length, and FILTER on an aggregate.

Expected answers were read from SQLite 3.46.1 (Cleo, 12 Dec), not from Hollow.
"""
import unittest

import hollow


class PrintfModuloFilter(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute("CREATE TABLE f(a)")
        self.db.execute("INSERT INTO f VALUES (10), (20), (30)")

    def rows(self, sql):
        return self.db.execute(sql).rows

    def test_printf_numbers(self):
        self.assertEqual(self.rows("SELECT printf('%d', 3.9), printf('%.2f', 3), printf('%5.2f', 3.14159)"),
                         [("3", "3.00", " 3.14")])
        self.assertEqual(self.rows("SELECT printf('%x', 255), printf('%o', 8), printf('%+d', 5), printf('%05d', 42)"),
                         [("ff", "10", "+5", "00042")])
        self.assertEqual(self.rows("SELECT printf('%,d', 1000000), printf('%d%%', 50)"),
                         [("1,000,000", "50%")])

    def test_printf_text_and_nulls(self):
        self.assertEqual(self.rows("SELECT printf('%c', 65), printf('%s and %s', 'a', 'b')"), [("6", "a and b")])
        self.assertEqual(self.rows("SELECT printf('%q', 'a''b'), printf('%Q', 'a''b')"), [("a''b", "'a''b'")])
        self.assertEqual(self.rows("SELECT printf('%d', NULL), printf('%s', NULL), printf(NULL)"),
                         [("0", "", None)])
        self.assertEqual(self.rows("SELECT printf('%d %d', 1), format('%d', 42), typeof(printf('%d', 5))"),
                         [("1 0", "42", "text")])

    def test_modulo_reads_text_by_its_leading_integer(self):
        self.assertEqual(self.rows("SELECT '1e2' % 2, '1.5e1' % 4"), [(1.0, 1.0)])

    def test_substr_with_null_length_is_null(self):
        self.assertEqual(self.rows("SELECT substr('abc', 1, NULL), substr('abc', 2)"), [(None, "bc")])

    def test_filter_on_aggregate(self):
        self.assertEqual(self.rows("SELECT sum(a) FILTER (WHERE a > 15) FROM f"), [(50,)])
        self.assertEqual(self.rows("SELECT count(*) FILTER (WHERE a > 100) FROM f"), [(0,)])


if __name__ == "__main__":
    unittest.main()
