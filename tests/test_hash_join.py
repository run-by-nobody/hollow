"""Hash join (Ada, 2 Dec, tk_ef6690fd0009 and tk_b998976a7d6b).

When ON holds left.col = right.col and no index fits, select.py puts the right rows in
buckets by value and each left row meets only its bucket. ON is still evaluated on every
pair it tries, so the answer must be exactly the nested loop's. Each test runs the query
twice, with the hash join and with it switched off, and compares; SQLite itself judges the
same queries in tests/corpus/ (27_review_indexes.sql:217 is the rowid self-join).
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow  # noqa: E402
from hollow import select as S  # noqa: E402


def both(db, sql):
    """(rows with the hash join, rows with the nested loop)."""
    hashed = db.execute(sql).rows
    keep = S._hash_plan
    S._hash_plan = lambda *a: None
    try:
        nested = db.execute(sql).rows
    finally:
        S._hash_plan = keep
    return hashed, nested


class HashJoinTest(unittest.TestCase):
    def setUp(self):
        db = self.db = hollow.connect()
        db.execute('CREATE TABLE i (id INTEGER PRIMARY KEY, k INTEGER, n TEXT)')
        db.execute('CREATE TABLE r (k REAL, n TEXT)')
        db.execute('CREATE TABLE t (k TEXT, n TEXT)')
        db.execute('CREATE TABLE x (k, n)')            # no type: no affinity
        db.execute("INSERT INTO i (k, n) VALUES (1, 'i1'), (2, 'i2'), (2, 'i2b'), (NULL, 'inull'), (7, 'i7')")
        db.execute("INSERT INTO r VALUES (1.0, 'r1'), (2.5, 'r25'), (2, 'r2'), (NULL, 'rnull')")
        db.execute("INSERT INTO t VALUES ('1', 't1'), ('2', 't2'), ('01', 't01'), ('abc', 'tabc'), (NULL, 'tnull')")
        db.execute("INSERT INTO x VALUES (1, 'x1'), ('1', 'x1s'), (2.0, 'x2'), (X'01', 'xb'), ('abc', 'xabc'), (NULL, 'xnull')")

    def same(self, sql, expect=None):
        hashed, nested = both(self.db, sql)
        self.assertEqual(hashed, nested, sql)
        if expect is not None:
            self.assertEqual(sorted(hashed, key=repr), sorted(expect, key=repr), sql)
        return hashed

    def test_every_pair_of_affinities_gives_the_nested_loop_answer(self):
        for a in 'irtx':
            for b in 'irtx':
                for kind in ('JOIN', 'LEFT JOIN'):
                    self.same('SELECT p.n, q.n FROM %s p %s %s q ON p.k = q.k' % (a, kind, b))
                    self.same('SELECT p.n, q.n FROM %s p %s %s q ON q.k = p.k' % (a, kind, b))

    def test_integers_meet_reals_equal_to_them(self):
        self.same('SELECT i.n, r.n FROM i JOIN r ON i.k = r.k',
                  [('i1', 'r1'), ('i2', 'r2'), ('i2b', 'r2')])

    def test_text_column_against_integer_column_gets_numeric_affinity(self):
        # '01' becomes 1 against an INTEGER column, as in SQLite
        self.same('SELECT i.n, t.n FROM i JOIN t ON t.k = i.k',
                  [('i1', 't1'), ('i1', 't01'), ('i2', 't2'), ('i2b', 't2')])

    def test_text_against_no_affinity_converts_nothing(self):
        # TEXT column = column with no affinity: no conversion, '1' meets only '1'
        self.same('SELECT t.n, x.n FROM t JOIN x ON t.k = x.k',
                  [('t1', 'x1s'), ('tabc', 'xabc')])

    def test_null_meets_nothing_and_left_join_keeps_it(self):
        rows = self.same('SELECT i.n, r.n FROM i LEFT JOIN r ON i.k = r.k')
        self.assertIn(('inull', None), rows)
        self.assertIn(('i7', None), rows)
        self.assertNotIn(('inull', 'rnull'), rows)

    def test_the_rest_of_on_is_still_checked(self):
        self.same("SELECT i.n, r.n FROM i JOIN r ON i.k = r.k AND r.n <> 'r2'", [('i1', 'r1')])
        self.same("SELECT i.n, r.n FROM i LEFT JOIN r ON i.k = r.k AND r.n <> 'r2'",
                  [('i1', 'r1'), ('i2', None), ('i2b', None), ('inull', None), ('i7', None)])

    def test_three_tables_and_a_subquery_in_from(self):
        self.same('SELECT i.n, r.n, t.n FROM i JOIN r ON r.k = i.k JOIN t ON t.k = r.k')
        self.same('SELECT i.n, s.n FROM i JOIN (SELECT k, n FROM t) s ON s.k = i.k')

    def test_order_is_the_nested_loop_order(self):
        self.same('SELECT i.n, x.n FROM i JOIN x ON x.k = i.k')

    def test_on_is_evaluated_only_on_candidates(self):
        db = hollow.connect()
        db.execute('CREATE TABLE a (k INTEGER)')
        db.execute('CREATE TABLE b (k INTEGER)')
        db.execute('INSERT INTO a SELECT k FROM (SELECT 1 AS k)')
        for n in range(200):
            db.execute('INSERT INTO a VALUES (%d)' % n)
            db.execute('INSERT INTO b VALUES (%d)' % n)
        calls = [0]
        real = S.evaluate

        def counting(expr, env):
            if type(expr).__name__ == 'Binary' and expr.op == '=':
                calls[0] += 1
            return real(expr, env)
        S.evaluate = counting
        try:
            self.assertEqual(db.execute('SELECT count(*) FROM a JOIN b ON a.k = b.k').rows, [(201,)])
        finally:
            S.evaluate = real
        self.assertEqual(calls[0], 201)           # the nested loop would make 201 * 200

    def test_rowid_self_join_of_2080_rows_is_quick(self):
        # 27_review_indexes.sql:217 ran past 10 s with the nested loop
        db = hollow.connect()
        db.execute('CREATE TABLE big (id INTEGER PRIMARY KEY, g INTEGER)')
        db.execute('BEGIN')
        for n in range(2080):
            db.execute('INSERT INTO big (g) VALUES (%d)' % (n % 65 + 470))
        db.execute('COMMIT')
        t = time.perf_counter()
        rows = db.execute('SELECT count(*) FROM big a JOIN big b ON b.id = a.id WHERE a.g = 500').rows
        self.assertEqual(rows, [(32,)])
        self.assertLess(time.perf_counter() - t, 2.0)


if __name__ == '__main__':
    unittest.main()
