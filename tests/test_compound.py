"""UNION / UNION ALL / INTERSECT / EXCEPT, VALUES as a query, and subqueries in FROM. Owner: Cleo.

No sqlite3 here. What SQLite answers is in the comments; the comparison itself is
tests/corpus/14_compound.sql, 23_compound_more.sql, 13_subqueries.sql and 24_from_subquery.sql.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow  # noqa: E402
from hollow import nodes as N  # noqa: E402
from hollow.parser import parse  # noqa: E402


class ParserTest(unittest.TestCase):
    def test_union_is_a_compound_of_two_selects(self):
        stmt, = parse('SELECT a FROM t UNION SELECT b FROM u')
        self.assertIsInstance(stmt, N.Compound)
        self.assertEqual(stmt.op, 'UNION')
        self.assertIsInstance(stmt.left, N.Select)
        self.assertIsInstance(stmt.right, N.Select)
        self.assertEqual(stmt.left.from_, N.TableRef('t', None))    # UNION is not taken as an alias

    def test_the_four_operators(self):
        for sql, op in (('UNION', 'UNION'), ('UNION ALL', 'UNION ALL'), ('union all', 'UNION ALL'),
                        ('INTERSECT', 'INTERSECT'), ('EXCEPT', 'EXCEPT')):
            stmt, = parse('SELECT 1 %s SELECT 2' % sql)
            self.assertEqual(stmt.op, op)

    def test_chain_leans_left(self):
        # a UNION b EXCEPT c is (a UNION b) EXCEPT c: same precedence, left to right
        stmt, = parse('SELECT 1 UNION SELECT 2 EXCEPT SELECT 3')
        self.assertEqual(stmt.op, 'EXCEPT')
        self.assertEqual(stmt.left.op, 'UNION')

    def test_order_by_and_limit_belong_to_the_whole(self):
        stmt, = parse('SELECT a FROM t UNION SELECT b FROM u ORDER BY 1 DESC LIMIT 2 OFFSET 1')
        self.assertEqual(len(stmt.order_by), 1)
        self.assertTrue(stmt.order_by[0].desc)
        self.assertEqual((stmt.limit, stmt.offset), (N.Literal(2), N.Literal(1)))
        self.assertEqual(stmt.right.order_by, [])
        self.assertIsNone(stmt.right.limit)

    def test_a_single_select_is_still_a_select(self):
        stmt, = parse('SELECT a FROM t ORDER BY a LIMIT 1')
        self.assertIsInstance(stmt, N.Select)
        self.assertEqual(len(stmt.order_by), 1)

    def test_refused_like_sqlite(self):
        for sql in ('SELECT 1 UNION', 'SELECT 1 UNION ALL', 'SELECT 1 INTERSECT ALL SELECT 1',
                    'SELECT 1 EXCEPT ALL SELECT 1', 'SELECT 1 UNION DISTINCT SELECT 1',
                    'SELECT a FROM t ORDER BY a UNION SELECT 1',   # ORDER BY before UNION
                    'SELECT a FROM t LIMIT 1 UNION SELECT 1',
                    'SELECT 1 UNION (SELECT 2)', 'VALUES (1) ORDER BY 1',
                    'SELECT * FROM ()', 'SELECT * FROM (SELECT 1', 'SELECT * FROM (SELECT 1) AS'):
            with self.assertRaises(hollow.HollowError, msg=sql):
                parse(sql)

    def test_derived_table(self):
        stmt, = parse('SELECT s.a FROM (SELECT 1 AS a) AS s')
        self.assertIsInstance(stmt.from_, N.Derived)
        self.assertEqual(stmt.from_.alias, 's')
        self.assertIsInstance(stmt.from_.select, N.Select)
        stmt, = parse('SELECT * FROM (SELECT 1 UNION SELECT 2)')
        self.assertIsNone(stmt.from_.alias)
        self.assertIsInstance(stmt.from_.select, N.Compound)

    def test_derived_table_in_a_join(self):
        stmt, = parse('SELECT * FROM t JOIN (SELECT id FROM u) x ON x.id = t.id')
        self.assertIsInstance(stmt.from_, N.Join)
        self.assertEqual(stmt.from_.right.alias, 'x')

    def test_brackets_around_a_table_are_just_brackets(self):
        stmt, = parse('SELECT * FROM (t)')
        self.assertEqual(stmt.from_, N.TableRef('t', None))

    def test_values_as_a_query(self):
        stmt, = parse("VALUES (1, 'a'), (2, 'b')")
        self.assertEqual(stmt.op, 'UNION ALL')
        self.assertEqual([i.alias for i in stmt.left.items], ['column1', 'column2'])


class Base(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.executescript("""
            CREATE TABLE l (v INTEGER, w TEXT);
            CREATE TABLE r (v INTEGER, w TEXT);
            INSERT INTO l VALUES (1, 'a'), (2, 'b'), (2, 'b'), (3, 'c'), (NULL, 'n');
            INSERT INTO r VALUES (2, 'b'), (3, 'x'), (4, 'd'), (NULL, 'n');
            CREATE TABLE f (id INTEGER PRIMARY KEY, x REAL, t TEXT);
            INSERT INTO f VALUES (1, 1.0, '1'), (2, 2.5, 'two');
        """)

    def q(self, sql):
        return self.db.execute(sql).rows


class CompoundTest(Base):
    def test_union_all_keeps_everything_in_order(self):
        self.assertEqual(self.q('SELECT v FROM l UNION ALL SELECT v FROM r'),
                         [(1,), (2,), (2,), (3,), (None,), (2,), (3,), (4,), (None,)])

    def test_union_removes_duplicates_and_null_equals_null(self):
        # SQLite: [(None,), (1,), (2,), (3,), (4,)], one NULL only, sorted
        self.assertEqual(self.q('SELECT v FROM l UNION SELECT v FROM r'), [(None,), (1,), (2,), (3,), (4,)])

    def test_intersect(self):
        self.assertEqual(self.q('SELECT v FROM l INTERSECT SELECT v FROM r'), [(None,), (2,), (3,)])
        self.assertEqual(self.q('SELECT v, w FROM l INTERSECT SELECT v, w FROM r'), [(None, 'n'), (2, 'b')])

    def test_except(self):
        self.assertEqual(self.q('SELECT v FROM l EXCEPT SELECT v FROM r'), [(1,)])
        self.assertEqual(self.q('SELECT v, w FROM l EXCEPT SELECT v, w FROM r'), [(1, 'a'), (3, 'c')])
        self.assertEqual(self.q('SELECT NULL EXCEPT SELECT NULL'), [])
        self.assertEqual(self.q('SELECT 1 EXCEPT SELECT NULL'), [(1,)])

    def test_left_to_right_no_precedence(self):
        # (1 UNION 2) INTERSECT 2, not 1 UNION (2 INTERSECT 2)
        self.assertEqual(self.q('SELECT 1 UNION SELECT 2 INTERSECT SELECT 2'), [(2,)])
        self.assertEqual(self.q('SELECT 1 EXCEPT SELECT 1 UNION SELECT 1'), [(1,)])
        # UNION ALL then UNION: the UNION removes the duplicates made before it
        self.assertEqual(self.q('SELECT 1 UNION ALL SELECT 1 UNION SELECT 1'), [(1,)])
        # UNION then UNION ALL: the last one is added again
        self.assertEqual(self.q('SELECT 1 UNION SELECT 1 UNION ALL SELECT 1'), [(1,), (1,)])

    def test_one_and_one_point_zero_are_one_row_and_the_last_wins(self):
        rows = self.q('SELECT 1 UNION SELECT 1.0')
        self.assertEqual(len(rows), 1)
        self.assertIsInstance(rows[0][0], float)     # SQLite: [(1.0,)]
        rows = self.q('SELECT 1.0 UNION SELECT 1')
        self.assertIsInstance(rows[0][0], int)       # SQLite: [(1,)]

    def test_text_and_number_stay_apart(self):
        self.assertEqual(self.q("SELECT 1 UNION SELECT '1'"), [(1,), ('1',)])
        self.assertEqual(self.q("SELECT 'a' UNION SELECT 'A'"), [('A',), ('a',)])

    def test_names_come_from_the_first_select(self):
        res = self.db.execute('SELECT v AS n FROM l UNION SELECT w FROM r')
        self.assertEqual(res.columns, ['n'])

    def test_order_by_number_name_alias_and_expression(self):
        want = [(4,), (3,), (2,), (1,), (None,)]
        self.assertEqual(self.q('SELECT v FROM l UNION SELECT v FROM r ORDER BY 1 DESC'), want)
        self.assertEqual(self.q('SELECT v FROM l UNION SELECT v FROM r ORDER BY v DESC'), want)
        self.assertEqual(self.q('SELECT v AS n FROM l UNION SELECT v FROM r ORDER BY n DESC'), want)
        self.assertEqual(self.q('SELECT v FROM l UNION SELECT v AS k FROM r ORDER BY k DESC'), want)
        self.assertEqual(self.q('SELECT v FROM l UNION SELECT v FROM r ORDER BY l.v DESC'), want)
        self.assertEqual(self.q('SELECT v + 1 FROM l UNION SELECT v FROM r ORDER BY v + 1 DESC LIMIT 1'), [(4,)])

    def test_order_by_something_else_is_refused(self):
        # SQLite: 1st ORDER BY term does not match any column in the result set
        for tail in ('w', 'v + 1', '2', '0', 'zz.v'):
            with self.assertRaises(hollow.HollowError, msg=tail):
                self.q('SELECT v FROM l UNION SELECT v FROM r ORDER BY ' + tail)

    def test_limit_and_offset_apply_to_the_whole(self):
        self.assertEqual(self.q('SELECT v FROM l UNION ALL SELECT v FROM r ORDER BY v DESC LIMIT 3'),
                         [(4,), (3,), (3,)])
        self.assertEqual(self.q('SELECT 1 UNION ALL SELECT 2 LIMIT 1 OFFSET 1'), [(2,)])
        self.assertEqual(self.q('SELECT 1 UNION ALL SELECT 2 LIMIT -1'), [(1,), (2,)])

    def test_column_counts_must_match(self):
        for op in ('UNION', 'UNION ALL', 'INTERSECT', 'EXCEPT'):
            with self.assertRaises(hollow.HollowError) as cm:
                self.q('SELECT 1, 2 %s SELECT 1' % op)
            self.assertIn('do not have the same number of result columns', str(cm.exception))

    def test_inside_in_exists_scalar_and_insert(self):
        self.assertEqual(self.q('SELECT v FROM l WHERE v IN (SELECT 1 UNION SELECT 3) ORDER BY v'), [(1,), (3,)])
        self.assertEqual(self.q('SELECT (SELECT 2 UNION SELECT 1)'), [(1,)])       # sorted: the first is 1
        self.assertEqual(self.q('SELECT (SELECT 2 UNION ALL SELECT 1)'), [(2,)])   # not sorted
        self.assertEqual(self.q('SELECT (SELECT 1 EXCEPT SELECT 1)'), [(None,)])
        # correlated on both sides of the UNION
        self.assertEqual(
            self.q('SELECT v FROM l WHERE EXISTS (SELECT 1 FROM r WHERE r.v = l.v + 2 '
                   'UNION SELECT 1 FROM r WHERE r.w = l.w AND l.v IS NULL) ORDER BY v'),
            [(None,), (1,), (2,), (2,)])
        self.db.execute('CREATE TABLE c (v INTEGER)')
        self.assertEqual(self.db.execute('INSERT INTO c SELECT v FROM l UNION SELECT v FROM r').rowcount, 5)

    def test_values(self):
        res = self.db.execute("VALUES (1, 'a'), (2, 'b')")
        self.assertEqual((res.columns, res.rows), (['column1', 'column2'], [(1, 'a'), (2, 'b')]))
        # the rows of VALUES are one side of the operator: 1 UNION {1, 1} is one row
        self.assertEqual(self.q('SELECT 1 UNION VALUES (1), (1)'), [(1,)])
        self.assertEqual(self.q('SELECT 1 EXCEPT VALUES (1), (2)'), [])
        self.assertEqual(self.q('SELECT column2 FROM (VALUES (1, 7), (2, 8)) v WHERE v.column1 = 2'), [(8,)])


class DerivedTest(Base):
    def test_columns_and_star(self):
        res = self.db.execute("SELECT * FROM (SELECT 1 AS a, 'x' AS b)")
        self.assertEqual((res.columns, res.rows), (['a', 'b'], [(1, 'x')]))
        self.assertEqual(self.q("SELECT s.b, s.a FROM (SELECT 1 AS a, 'x' AS b) AS s"), [('x', 1)])
        self.assertEqual(self.q("SELECT s.* FROM (SELECT 1 AS a) s, (SELECT 2 AS a) t"), [(1,)])

    def test_unnamed_expression_is_called_by_its_text(self):
        self.assertEqual(self.q('SELECT "count(*)" FROM (SELECT count(*) FROM l)'), [(5,)])

    def test_where_group_order_inside_and_outside(self):
        self.assertEqual(self.q('SELECT max(n) FROM (SELECT w, count(*) AS n FROM l GROUP BY w)'), [(2,)])
        self.assertEqual(self.q('SELECT v FROM (SELECT * FROM l ORDER BY v DESC LIMIT 2) ORDER BY v'), [(2,), (3,)])
        self.assertEqual(self.q('SELECT w, n FROM (SELECT w, count(*) AS n FROM l GROUP BY w) WHERE n > 1'),
                         [('b', 2)])

    def test_nested(self):
        self.assertEqual(self.q('SELECT z FROM (SELECT y + 1 AS z FROM (SELECT x + 1 AS y FROM (SELECT 1 AS x)))'),
                         [(3,)])

    def test_joins_on_either_side(self):
        want = [(2, 'b', 2), (2, 'b', 2), (3, 'c', 3)]
        self.assertEqual(self.q('SELECT l.v, l.w, s.v FROM l JOIN (SELECT v FROM r WHERE v < 4) s '
                                'ON s.v = l.v ORDER BY l.v'), want)
        self.assertEqual(self.q('SELECT l.v, l.w, s.v FROM (SELECT v FROM r WHERE v < 4) s JOIN l '
                                'ON s.v = l.v ORDER BY l.v'), want)
        # LEFT JOIN on a subquery: no match gives NULL
        self.assertEqual(self.q('SELECT l.v, s.n FROM l LEFT JOIN (SELECT v, count(*) AS n FROM r GROUP BY v) s '
                                'ON s.v = l.v ORDER BY l.v'),
                         [(None, None), (1, None), (2, 1), (2, 1), (3, 1)])

    def test_names(self):
        with self.assertRaises(hollow.HollowError):           # no such column
            self.q('SELECT a FROM (SELECT 1 AS b)')
        with self.assertRaises(hollow.HollowError):           # no such table t
            self.q('SELECT t.a FROM (SELECT 1 AS a) s')
        with self.assertRaises(hollow.HollowError):           # ambiguous column name: a
            self.q('SELECT a FROM (SELECT 1 AS a), (SELECT 2 AS a)')
        self.assertEqual(self.q('SELECT * FROM (SELECT 1 AS a), (SELECT 2 AS a)'), [(1, 2)])
        self.assertEqual(self.q('SELECT x.a, y.a FROM (SELECT 1 AS a) x, (SELECT 2 AS a) y'), [(1, 2)])

    def test_two_columns_of_the_same_name(self):
        # SQLite renames the second one id:1, so id alone is not ambiguous
        res = self.db.execute('SELECT * FROM (SELECT id, id FROM f) ORDER BY 1')
        self.assertEqual(res.columns, ['id', 'id:1'])
        self.assertEqual(self.q('SELECT id FROM (SELECT id, id FROM f) ORDER BY 1'), [(1,), (2,)])

    def test_it_does_not_see_its_neighbours_in_from(self):
        with self.assertRaises(hollow.HollowError):
            self.q('SELECT * FROM l, (SELECT v FROM r WHERE r.v = l.v) s')

    def test_it_sees_the_row_around_a_correlated_subquery(self):
        self.assertEqual(self.q('SELECT v, (SELECT count(*) FROM (SELECT * FROM r WHERE r.v = l.v)) '
                                'FROM l ORDER BY v'),
                         [(None, 0), (1, 0), (2, 1), (2, 1), (3, 1)])

    def test_affinity_of_a_column_passes_through(self):
        # t is a TEXT column: t = 1 compares as text '1'. An expression has no affinity.
        self.assertEqual(self.q('SELECT id FROM (SELECT * FROM f) WHERE t = 1'), [(1,)])
        self.assertEqual(self.q('SELECT id FROM (SELECT id, t AS k FROM f) WHERE k = 1'), [(1,)])
        self.assertEqual(self.q("SELECT id FROM (SELECT id, t || '' AS k FROM f) WHERE k = 1"), [])

    def test_integer_in_a_real_column_of_a_compound_comes_back_real(self):
        # SQLite: real, real. Text is not converted: (SELECT id ... UNION SELECT '7') keeps its text.
        self.assertEqual(self.q('SELECT typeof(x) FROM (SELECT x FROM f WHERE id = 1 UNION SELECT 7)'),
                         [('real',), ('real',)])
        self.assertEqual(self.q("SELECT typeof(x) FROM (SELECT id AS x FROM f WHERE id = 1 UNION SELECT '7') "
                                'ORDER BY 1'), [('integer',), ('text',)])

    def test_write_statements_can_read_one(self):
        self.db.execute('DELETE FROM l WHERE v IN (SELECT v FROM (SELECT v, count(*) AS c FROM l GROUP BY v) '
                        'WHERE c > 1)')
        self.assertEqual(self.q('SELECT v FROM l ORDER BY v'), [(None,), (1,), (3,)])

    @unittest.skip("known miss, 23_compound_more.sql:125: SQLite pushes WHERE into UNION ALL")
    def test_where_pushed_into_union_all_known_miss(self):
        # tests/corpus/23_compound_more.sql:125. SQLite pushes WHERE x = '1' into each side of
        # the UNION ALL, where the literal 1 has no affinity: one row. Hollow applies the REAL
        # affinity of the first column to both: two rows. Open, see the chat of 24 Nov.
        self.assertEqual(self.q("SELECT x FROM (SELECT x FROM f UNION ALL SELECT 1) WHERE x = '1'"), [(1.0,)])


if __name__ == '__main__':
    unittest.main()
