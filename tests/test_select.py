"""Unit tests of hollow/select.py. Owner: Cleo.

The queries are built by hand (tests/ast_stub.py) and run on a fake storage,
so nothing here depends on the parser or on the heap file. Each test names
the SQL it stands for; every expected answer was checked on SQLite 3.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hollow.expr import HollowError  # noqa: E402
from hollow.select import run_select  # noqa: E402
from ast_stub import (  # noqa: E402
    B, C, FakeDB, Func, InList, IsNull, Join, L, OrderItem, Select, SelectItem,
    Star, TableRef,
)


def db():
    return FakeDB(
        t=("a INTEGER, b TEXT, c REAL", [
            (1, "x", 1.5),
            (2, "y", None),
            (3, None, 2.5),
            (None, "x", 0.5),
            (2, "z", 4.0),
        ]),
        mixed=("v", [("b",), (2,), (None,), (b"z",), (1.5,), ("a",), (10,), ("B",)]),
        emp=("id INTEGER, name TEXT, dept INTEGER", [
            (1, "ann", 10), (2, "bob", 20), (3, "cy", None), (4, "di", 10),
        ]),
        dept=("id INTEGER, title TEXT", [(10, "eng"), (20, "ops"), (30, "empty")]),
        nothing=("a INTEGER", []),
    )


def sel(items, **kw):
    its = []
    for it in items:
        if isinstance(it, tuple):
            its.append(SelectItem(it[0], it[1]))
        else:
            its.append(SelectItem(it))
    return Select(items=its, **kw)


def run(stmt):
    return run_select(db(), stmt).rows


T = TableRef("t")
count_star = Func("count", [], star=True)


class Projection(unittest.TestCase):
    def test_no_from(self):
        # SELECT 1 + 1
        self.assertEqual(run(sel([B(L(1), "+", L(1))])), [(2,)])

    def test_star_and_columns(self):
        # SELECT * FROM dept
        res = run_select(db(), sel([Star()], from_=TableRef("dept")))
        self.assertEqual(res.columns, ["id", "title"])
        self.assertEqual(res.rows, [(10, "eng"), (20, "ops"), (30, "empty")])

    def test_alias_names_the_column(self):
        res = run_select(db(), sel([(C("id"), "n"), C("title")], from_=TableRef("dept")))
        self.assertEqual(res.columns, ["n", "title"])

    def test_qualified_star(self):
        # SELECT d.* FROM emp e JOIN dept d ON e.dept = d.id
        j = Join(TableRef("emp", "e"), TableRef("dept", "d"), "INNER", B(C("dept", "e"), "=", C("id", "d")))
        self.assertEqual(run(sel([Star("d")], from_=j)), [(10, "eng"), (20, "ops"), (10, "eng")])

    def test_unknown_column_and_table(self):
        with self.assertRaises(HollowError):
            run(sel([C("nope")], from_=T))
        with self.assertRaises(HollowError):
            run(sel([Star()], from_=TableRef("nope")))

    def test_ambiguous_column(self):
        # SELECT id FROM emp JOIN dept: SQLite refuses, "ambiguous column name: id"
        j = Join(TableRef("emp"), TableRef("dept"), "CROSS", None)
        with self.assertRaises(HollowError):
            run(sel([C("id")], from_=j))

    def test_names_ignore_case(self):
        self.assertEqual(run(sel([C("TITLE")], from_=TableRef("DEPT")))[0], ("eng",))


class Where(unittest.TestCase):
    def test_filter(self):
        # SELECT a FROM t WHERE a >= 2
        self.assertEqual(run(sel([C("a")], from_=T, where=B(C("a"), ">=", L(2)))), [(2,), (3,), (2,)])

    def test_null_comparison_drops_the_row(self):
        # SELECT b FROM t WHERE a <> 2: the row where a IS NULL is NOT returned
        self.assertEqual(run(sel([C("b")], from_=T, where=B(C("a"), "<>", L(2)))), [("x",), (None,)])

    def test_equals_null_matches_nothing(self):
        # SELECT * FROM t WHERE a = NULL: zero rows in SQLite. Use IS NULL.
        self.assertEqual(run(sel([C("a")], from_=T, where=B(C("a"), "=", L(None)))), [])
        self.assertEqual(run(sel([C("b")], from_=T, where=IsNull(C("a")))), [("x",)])

    def test_not_in_with_null_keeps_nothing(self):
        # SELECT a FROM t WHERE a NOT IN (1, NULL): zero rows
        w = InList(C("a"), [L(1), L(None)], negated=True)
        self.assertEqual(run(sel([C("a")], from_=T, where=w)), [])

    def test_integer_column_against_text_literal(self):
        # SELECT b FROM t WHERE a = '3': the INTEGER column converts the text
        self.assertEqual(run(sel([C("b")], from_=T, where=B(C("a"), "=", L("3")))), [(None,)])

    def test_alias_usable_in_where(self):
        # SELECT a * 10 AS big FROM t WHERE big > 20: SQLite accepts the alias
        s = sel([(B(C("a"), "*", L(10)), "big")], from_=T, where=B(C("big"), ">", L(20)))
        self.assertEqual(run(s), [(30,)])

    def test_aggregate_in_where_is_an_error(self):
        with self.assertRaises(HollowError):
            run(sel([C("a")], from_=T, where=B(count_star, ">", L(1))))


class OrderBy(unittest.TestCase):
    def test_nulls_come_first(self):
        # SELECT a FROM t ORDER BY a: SQLite puts NULL first (PostgreSQL puts it last)
        self.assertEqual(run(sel([C("a")], from_=T, order_by=[OrderItem(C("a"))])),
                         [(None,), (1,), (2,), (2,), (3,)])

    def test_desc_puts_nulls_last(self):
        self.assertEqual(run(sel([C("a")], from_=T, order_by=[OrderItem(C("a"), True)])),
                         [(3,), (2,), (2,), (1,), (None,)])

    def test_mixed_types(self):
        # SELECT v FROM mixed ORDER BY v: NULL, then numbers, then text, then blobs.
        # 10 sorts after 2 (numbers, not text) and 'B' before 'a' (bytes).
        got = [r[0] for r in run(sel([C("v")], from_=TableRef("mixed"), order_by=[OrderItem(C("v"))]))]
        self.assertEqual(got, [None, 1.5, 2, 10, "B", "a", "b", b"z"])

    def test_two_keys_with_different_directions(self):
        # SELECT a, b FROM t ORDER BY a DESC, b ASC
        got = run(sel([C("a"), C("b")], from_=T, order_by=[OrderItem(C("a"), True), OrderItem(C("b"))]))
        self.assertEqual(got, [(3, None), (2, "y"), (2, "z"), (1, "x"), (None, "x")])

    def test_ties_keep_table_order(self):
        got = run(sel([C("a"), C("b")], from_=T, order_by=[OrderItem(C("a"))]))
        self.assertEqual(got[2:4], [(2, "y"), (2, "z")])

    def test_by_position(self):
        # SELECT b, a FROM t ORDER BY 2: an integer is a result column number
        got = run(sel([C("b"), C("a")], from_=T, order_by=[OrderItem(L(2))]))
        self.assertEqual([r[1] for r in got], [None, 1, 2, 2, 3])

    def test_position_out_of_range(self):
        with self.assertRaises(HollowError):
            run(sel([C("a")], from_=T, order_by=[OrderItem(L(2))]))

    def test_by_alias(self):
        # SELECT -a AS a FROM t ORDER BY a: the alias wins over the column
        from ast_stub import Unary
        got = run(sel([(Unary("-", C("a")), "a")], from_=T, order_by=[OrderItem(C("a"))]))
        self.assertEqual(got, [(None,), (-3,), (-2,), (-2,), (-1,)])

    def test_by_expression_not_selected(self):
        # SELECT b FROM t ORDER BY c
        got = run(sel([C("b")], from_=T, order_by=[OrderItem(C("c"))]))
        self.assertEqual(got, [("y",), ("x",), ("x",), (None,), ("z",)])


class LimitOffset(unittest.TestCase):
    def q(self, limit=None, offset=None):
        return [r[0] for r in run(sel([C("id")], from_=TableRef("emp"), order_by=[OrderItem(C("id"))],
                                      limit=None if limit is None else L(limit),
                                      offset=None if offset is None else L(offset)))]

    def test_limit(self):
        self.assertEqual(self.q(2), [1, 2])
        self.assertEqual(self.q(0), [])
        self.assertEqual(self.q(99), [1, 2, 3, 4])

    def test_offset(self):
        self.assertEqual(self.q(2, 1), [2, 3])
        self.assertEqual(self.q(2, 3), [4])
        self.assertEqual(self.q(2, 9), [])

    def test_negative_limit_means_no_limit(self):
        # SQLite: LIMIT -1 returns everything; it is how one writes "OFFSET only"
        self.assertEqual(self.q(-1), [1, 2, 3, 4])
        self.assertEqual(self.q(-1, 2), [3, 4])

    def test_negative_offset_is_zero(self):
        self.assertEqual(self.q(2, -5), [1, 2])

    def test_limit_applies_after_order(self):
        got = run(sel([C("id")], from_=TableRef("emp"), order_by=[OrderItem(C("id"), True)], limit=L(1)))
        self.assertEqual(got, [(4,)])

    def test_text_limit_is_an_error(self):
        with self.assertRaises(HollowError):
            self.q("abc")


class Distinct(unittest.TestCase):
    def test_distinct(self):
        # SELECT DISTINCT b FROM t
        got = run(sel([C("b")], from_=T, distinct=True))
        self.assertEqual(got, [("x",), ("y",), (None,), ("z",)])

    def test_nulls_are_one_value_for_distinct(self):
        # SQLite: NULL = NULL is NULL, yet DISTINCT keeps a single NULL
        d = FakeDB(n=("a", [(None,), (None,), (1,)]))
        self.assertEqual(run_select(d, sel([C("a")], from_=TableRef("n"), distinct=True)).rows, [(None,), (1,)])

    def test_integer_and_real_are_one_value(self):
        # SQLite: DISTINCT sees 1 and 1.0 as the same, and '1' as another
        d = FakeDB(n=("a", [(1,), (1.0,), ("1",)]))
        self.assertEqual(run_select(d, sel([C("a")], from_=TableRef("n"), distinct=True)).rows, [(1,), ("1",)])

    def test_distinct_on_whole_row(self):
        got = run(sel([C("a"), C("b")], from_=T, distinct=True))
        self.assertEqual(len(got), 5)

    def test_distinct_then_order_then_limit(self):
        got = run(sel([C("a")], from_=T, distinct=True, order_by=[OrderItem(C("a"), True)], limit=L(2)))
        self.assertEqual(got, [(3,), (2,)])


def agg(name, col, distinct=False):
    return Func(name, [C(col)], distinct=distinct)


class Aggregates(unittest.TestCase):
    def one(self, *funcs, table=T, **kw):
        rows = run(sel(list(funcs), from_=table, **kw))
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_count_star_counts_rows_count_column_skips_null(self):
        # SELECT count(*), count(a), count(b) FROM t
        self.assertEqual(self.one(count_star, agg("count", "a"), agg("count", "b")), (5, 4, 4))

    def test_count_distinct(self):
        self.assertEqual(self.one(agg("count", "a", True), agg("count", "b", True)), (3, 3))

    def test_sum_avg_skip_null(self):
        # SELECT sum(a), avg(a) FROM t: NULL is ignored, avg divides by 4, not 5
        self.assertEqual(self.one(agg("sum", "a"), agg("avg", "a")), (8, 2.0))

    def test_sum_of_integers_is_integer_avg_is_always_real(self):
        s, a = self.one(agg("sum", "a"), agg("avg", "a"))
        self.assertIs(type(s), int)
        self.assertIs(type(a), float)
        self.assertIs(type(self.one(agg("sum", "c"))[0]), float)

    def test_min_max(self):
        self.assertEqual(self.one(agg("min", "a"), agg("max", "a"), agg("min", "b"), agg("max", "b")),
                         (1, 3, "x", "z"))

    def test_min_max_on_mixed_types(self):
        # SELECT min(v), max(v) FROM mixed: a blob is the greatest, NULL is ignored
        self.assertEqual(self.one(agg("min", "v"), agg("max", "v"), table=TableRef("mixed")), (1.5, b"z"))

    def test_empty_table_gives_one_row(self):
        # SELECT count(*), sum(a), avg(a), min(a), max(a), total(a) FROM nothing
        # SQLite: one row; COUNT is 0, SUM is NULL (not 0), TOTAL is 0.0
        got = self.one(count_star, agg("sum", "a"), agg("avg", "a"), agg("min", "a"), agg("max", "a"),
                       agg("total", "a"), table=TableRef("nothing"))
        self.assertEqual(got, (0, None, None, None, None, 0.0))

    def test_where_that_keeps_nothing_still_gives_one_row(self):
        self.assertEqual(self.one(count_star, agg("sum", "a"), where=B(C("a"), ">", L(100))), (0, None))

    def test_sum_of_text_uses_numeric_prefix(self):
        # SELECT sum(b) FROM t: text that is not a number counts as 0, and makes
        # the sum a REAL: SQLite answers 0.0, not 0
        got = self.one(agg("sum", "b"))
        self.assertEqual(got, (0.0,))
        self.assertIs(type(got[0]), float)

    def test_sum_of_numeric_text_stays_integer(self):
        d = FakeDB(g=("v", [("2",), ("3",)]))
        got = run_select(d, sel([agg("sum", "v")], from_=TableRef("g"))).rows
        self.assertEqual(got, [(5,)])
        self.assertIs(type(got[0][0]), int)

    def test_sum_without_argument_is_an_error(self):
        # SELECT sum(): "wrong number of arguments to function sum()"
        with self.assertRaises(HollowError):
            run(sel([Func("sum", [])]))

    def test_sum_distinct(self):
        self.assertEqual(self.one(agg("sum", "a", True)), (6,))

    def test_expression_over_aggregates(self):
        # SELECT max(a) - min(a), count(*) * 2 FROM t
        self.assertEqual(self.one(B(agg("max", "a"), "-", agg("min", "a")), B(count_star, "*", L(2))), (2, 10))

    def test_group_concat(self):
        self.assertEqual(self.one(Func("group_concat", [C("b")])), ("x,y,x,z",))
        self.assertEqual(self.one(Func("group_concat", [C("b"), L("-")])), ("x-y-x-z",))

    def test_nested_aggregate_is_an_error(self):
        with self.assertRaises(HollowError):
            run(sel([Func("sum", [agg("count", "a")])], from_=T))

    def test_bare_column_follows_max(self):
        # SELECT b, max(c) FROM t: SQLite takes b from the row that holds the maximum
        self.assertEqual(self.one(C("b"), agg("max", "c")), ("z", 4.0))
        self.assertEqual(self.one(C("b"), agg("min", "c")), ("x", 0.5))


class GroupBy(unittest.TestCase):
    def test_group_and_count(self):
        # SELECT b, count(*) FROM t GROUP BY b: NULL is a group of its own
        got = run(sel([C("b"), count_star], from_=T, group_by=[C("b")]))
        self.assertEqual(sorted(got, key=repr), sorted([(None, 1), ("x", 2), ("y", 1), ("z", 1)], key=repr))

    def test_groups_come_out_sorted_null_first(self):
        # SQLite sorts to group, so without ORDER BY the groups are in key order
        got = run(sel([C("a"), agg("sum", "c")], from_=T, group_by=[C("a")]))
        self.assertEqual(got, [(None, 0.5), (1, 1.5), (2, 4.0), (3, 2.5)])

    def test_sum_of_only_nulls_in_a_group_is_null(self):
        d = FakeDB(g=("k, v", [(1, None), (1, None), (2, 5)]))
        got = run_select(d, sel([C("k"), agg("sum", "v"), agg("count", "v")], from_=TableRef("g"),
                                group_by=[C("k")])).rows
        self.assertEqual(got, [(1, None, 0), (2, 5, 1)])

    def test_group_by_empty_table_gives_no_row(self):
        # with GROUP BY, no rows in means no rows out (without it: one row)
        self.assertEqual(run(sel([count_star], from_=TableRef("nothing"), group_by=[C("a")])), [])

    def test_group_by_expression(self):
        # SELECT a % 2, count(*) FROM t WHERE a IS NOT NULL GROUP BY a % 2
        e = B(C("a"), "%", L(2))
        got = run(sel([e, count_star], from_=T, where=IsNull(C("a"), True), group_by=[e]))
        self.assertEqual(got, [(0, 2), (1, 2)])

    def test_group_by_position_and_alias(self):
        e = B(C("a"), "%", L(2))
        w = IsNull(C("a"), True)
        self.assertEqual(run(sel([(e, "k"), count_star], from_=T, where=w, group_by=[L(1)])), [(0, 2), (1, 2)])
        self.assertEqual(run(sel([(e, "k"), count_star], from_=T, where=w, group_by=[C("k")])), [(0, 2), (1, 2)])

    def test_two_keys(self):
        got = run(sel([C("a"), C("b"), count_star], from_=T, group_by=[C("a"), C("b")]))
        self.assertEqual(len(got), 5)

    def test_integer_and_real_keys_are_one_group(self):
        d = FakeDB(g=("k", [(1,), (1.0,), ("1",)]))
        got = run_select(d, sel([count_star], from_=TableRef("g"), group_by=[C("k")])).rows
        self.assertEqual(got, [(2,), (1,)])

    def test_having(self):
        # SELECT b, count(*) FROM t GROUP BY b HAVING count(*) > 1
        got = run(sel([C("b"), count_star], from_=T, group_by=[C("b")], having=B(count_star, ">", L(1))))
        self.assertEqual(got, [("x", 2)])

    def test_having_with_an_aggregate_not_selected(self):
        got = run(sel([C("a")], from_=T, group_by=[C("a")], having=B(agg("sum", "c"), ">", L(2))))
        self.assertEqual(got, [(2,), (3,)])

    def test_having_null_drops_the_group(self):
        # HAVING sum(c) > 1 on a group whose sum is NULL: dropped, like WHERE
        d = FakeDB(g=("k, v", [(1, None), (2, 5)]))
        got = run_select(d, sel([C("k")], from_=TableRef("g"), group_by=[C("k")],
                                having=B(agg("sum", "v"), ">", L(1)))).rows
        self.assertEqual(got, [(2,)])

    def test_having_without_group_or_aggregate_is_an_error(self):
        with self.assertRaises(HollowError):
            run(sel([C("a")], from_=T, having=B(C("a"), ">", L(1))))

    def test_order_by_aggregate(self):
        # SELECT b FROM t GROUP BY b ORDER BY count(*) DESC, b
        got = run(sel([C("b")], from_=T, group_by=[C("b")],
                      order_by=[OrderItem(count_star, True), OrderItem(C("b"))]))
        self.assertEqual(got, [("x",), (None,), ("y",), ("z",)])

    def test_order_by_alias_of_aggregate_with_limit(self):
        got = run(sel([C("b"), (count_star, "n")], from_=T, group_by=[C("b")],
                      order_by=[OrderItem(C("n"), True)], limit=L(1)))
        self.assertEqual(got, [("x", 2)])


class Joins(unittest.TestCase):
    on = B(C("dept", "e"), "=", C("id", "d"))
    e, d = TableRef("emp", "e"), TableRef("dept", "d")
    cols = [C("name", "e"), C("title", "d")]

    def test_inner(self):
        # SELECT e.name, d.title FROM emp e JOIN dept d ON e.dept = d.id
        # cy has dept NULL: NULL = anything is not true, so cy is not there
        got = run(sel(self.cols, from_=Join(self.e, self.d, "INNER", self.on)))
        self.assertEqual(got, [("ann", "eng"), ("bob", "ops"), ("di", "eng")])

    def test_left_keeps_unmatched_left_rows_with_nulls(self):
        got = run(sel(self.cols, from_=Join(self.e, self.d, "LEFT", self.on)))
        self.assertEqual(got, [("ann", "eng"), ("bob", "ops"), ("cy", None), ("di", "eng")])

    def test_left_other_way_shows_empty_departments(self):
        on = B(C("dept", "e"), "=", C("id", "d"))
        got = run(sel([C("title", "d"), C("name", "e")], from_=Join(self.d, self.e, "LEFT", on)))
        self.assertEqual(got, [("eng", "ann"), ("eng", "di"), ("ops", "bob"), ("empty", None)])

    def test_where_after_left_join_can_undo_it(self):
        # ... LEFT JOIN dept d ON ... WHERE d.title = 'eng': the NULL rows fail
        # the WHERE, so the result is the inner join. A classic surprise.
        got = run(sel(self.cols, from_=Join(self.e, self.d, "LEFT", self.on),
                      where=B(C("title", "d"), "=", L("eng"))))
        self.assertEqual(got, [("ann", "eng"), ("di", "eng")])

    def test_anti_join_with_is_null(self):
        got = run(sel([C("title", "d")], from_=Join(self.d, self.e, "LEFT", self.on),
                      where=IsNull(C("id", "e"))))
        self.assertEqual(got, [("empty",)])

    def test_cross(self):
        got = run(sel([count_star], from_=Join(self.e, self.d, "CROSS", None)))
        self.assertEqual(got, [(12,)])

    def test_count_on_left_join_counts_matches_only(self):
        # SELECT d.title, count(e.id) FROM dept d LEFT JOIN emp e ... GROUP BY d.title
        # count(e.id) is 0 for the empty department; count(*) would say 1
        got = run(sel([C("title", "d"), Func("count", [C("id", "e")]), count_star],
                      from_=Join(self.d, self.e, "LEFT", self.on), group_by=[C("title", "d")]))
        self.assertEqual(got, [("empty", 0, 1), ("eng", 2, 2), ("ops", 1, 1)])

    def test_self_join_needs_aliases(self):
        j = Join(TableRef("emp", "x"), TableRef("emp", "y"), "INNER",
                 B(C("dept", "x"), "=", C("dept", "y")))
        got = run(sel([count_star], from_=j))
        self.assertEqual(got, [(5,)])  # ann and di: 4 pairs, bob: 1, cy (dept NULL): none
        with self.assertRaises(HollowError):
            run(sel([count_star], from_=Join(TableRef("emp"), TableRef("emp"), "CROSS", None)))

    def test_three_tables(self):
        j = Join(Join(self.e, self.d, "INNER", self.on), TableRef("t"), "INNER",
                 B(C("a", "t"), "=", C("id", "e")))
        got = run(sel([C("name", "e"), C("title", "d"), C("b", "t")], from_=j))
        self.assertEqual(got, [("ann", "eng", "x"), ("bob", "ops", "y"), ("bob", "ops", "z")])


if __name__ == "__main__":
    unittest.main()
