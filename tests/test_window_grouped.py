"""Window functions over the groups of a GROUP BY query (starling_09:27, task tk_511667).

Expected answers were read from SQLite 3.46.1 (Cleo, 13 Dec), not from Hollow.
"""
import unittest

import hollow


class WindowOverGroups(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute("CREATE TABLE s(g, v)")
        self.db.execute("INSERT INTO s VALUES ('a',1),('a',5),('b',2),('b',9),('c',4)")

    def rows(self, sql):
        return self.db.execute(sql).rows

    def test_row_number_ordered_by_aggregate(self):
        self.assertEqual(
            self.rows("SELECT g, sum(v), row_number() OVER (ORDER BY sum(v) DESC) FROM s GROUP BY g ORDER BY g"),
            [("a", 6, 2), ("b", 11, 1), ("c", 4, 3)])

    def test_rank_ordered_by_aggregate(self):
        self.assertEqual(
            self.rows("SELECT g, sum(v), rank() OVER (ORDER BY sum(v)) FROM s GROUP BY g ORDER BY g"),
            [("a", 6, 2), ("b", 11, 3), ("c", 4, 1)])

    def test_dense_rank_on_count_then_key(self):
        self.assertEqual(
            self.rows("SELECT g, count(*), dense_rank() OVER (ORDER BY count(*) DESC, g) FROM s GROUP BY g ORDER BY g"),
            [("a", 2, 1), ("b", 2, 2), ("c", 1, 3)])

    def test_window_runs_after_having(self):
        self.assertEqual(
            self.rows("SELECT g, sum(v), row_number() OVER () FROM s GROUP BY g HAVING sum(v) > 3 ORDER BY g"),
            [("a", 6, 1), ("b", 11, 2), ("c", 4, 3)])

    def test_aggregate_only_inside_over_makes_one_group(self):
        self.assertEqual(self.rows("SELECT row_number() OVER (ORDER BY max(v)) FROM s"), [(1,)])


if __name__ == "__main__":
    unittest.main()
