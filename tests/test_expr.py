"""Unit tests of hollow/expr.py. Owner: Cleo.

Every expected value below was checked on SQLite 3. Where SQLite does
something people do not expect, the comment says what it does.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hollow.expr import HollowError, compare, evaluate, sort_key, truthy  # noqa: E402
from ast_stub import (  # noqa: E402
    B, Between, C, Case, Cast, Func, InList, IsNull, L, Like, Unary, lit,
)


class Row:
    """A minimal env: a dict of column values, optional affinities."""

    def __init__(self, values=None, affinities=None):
        self.values = values or {}
        self.affinities = affinities or {}

    def lookup(self, table, name):
        return self.values[name]

    def affinity(self, table, name):
        return self.affinities.get(name)


def ev(node, **cols):
    return evaluate(node, Row(cols))


def op(a, o, b):
    return ev(B(lit(a), o, lit(b)))


def fn(name, *args):
    return ev(Func(name, [lit(a) for a in args]))


class Typed(unittest.TestCase):
    def same(self, got, want):
        """Equal value AND equal type: 3 and 3.0 are different answers."""
        self.assertEqual(got, want)
        self.assertIs(type(got), type(want))


class NullLogic(Typed):
    def test_and_false_beats_null(self):
        # SQLite: NULL AND 0 is 0, because the answer is false whatever NULL is
        self.same(op(None, "AND", 0), 0)
        self.same(op(0, "AND", None), 0)

    def test_and_null_with_true_is_null(self):
        self.assertIsNone(op(None, "AND", 1))
        self.assertIsNone(op(None, "AND", None))

    def test_or_true_beats_null(self):
        # SQLite: NULL OR 1 is 1
        self.same(op(None, "OR", 1), 1)
        self.same(op(1, "OR", None), 1)

    def test_or_null_with_false_is_null(self):
        self.assertIsNone(op(None, "OR", 0))

    def test_not_null_is_null(self):
        self.assertIsNone(ev(Unary("NOT", L(None))))
        self.same(ev(Unary("NOT", L(0))), 1)
        self.same(ev(Unary("NOT", L(5))), 0)

    def test_null_equals_null_is_null(self):
        # SQLite: NULL = NULL is NULL, not 1. A WHERE on it keeps no row.
        self.assertIsNone(op(None, "=", None))
        self.assertIsNone(op(None, "!=", None))
        self.assertIsNone(op(1, "<", None))

    def test_is_never_answers_null(self):
        # SQLite: IS is the comparison that treats NULL as a value
        self.same(op(None, "IS", None), 1)
        self.same(op(1, "IS", None), 0)
        self.same(op(1, "IS NOT", None), 1)
        self.same(op(2, "IS", 2), 1)

    def test_is_null_node(self):
        self.same(ev(IsNull(L(None))), 1)
        self.same(ev(IsNull(L(0))), 0)
        self.same(ev(IsNull(L(None), negated=True)), 0)
        self.same(ev(IsNull(L(""), negated=True)), 1)  # '' is not NULL in SQLite

    def test_arithmetic_with_null_is_null(self):
        for o in ("+", "-", "*", "/", "%", "||"):
            self.assertIsNone(op(1, o, None), o)
            self.assertIsNone(op(None, o, 1), o)

    def test_truthy(self):
        self.assertFalse(truthy(None))
        self.assertFalse(truthy(0))
        self.assertFalse(truthy(0.0))
        self.assertTrue(truthy(-1))
        self.assertTrue(truthy(0.5))
        # SQLite: text in a condition is read as a number. 'abc' is 0: false.
        self.assertFalse(truthy("abc"))
        self.assertTrue(truthy("1"))
        self.assertTrue(truthy("2 apples"))


class Arithmetic(Typed):
    def test_integer_stays_integer(self):
        self.same(op(2, "+", 3), 5)
        self.same(op(2, "*", 3), 6)
        self.same(op(2, "-", 3), -1)

    def test_real_is_contagious(self):
        self.same(op(2, "+", 3.0), 5.0)
        self.same(op(2.0, "*", 3), 6.0)

    def test_integer_division_truncates(self):
        # SQLite: 7 / 2 is 3, not 3.5
        self.same(op(7, "/", 2), 3)
        self.same(op(7, "/", 2.0), 3.5)

    def test_integer_division_truncates_toward_zero(self):
        # SQLite: -7 / 2 is -3 (C truncation); Python's // would say -4
        self.same(op(-7, "/", 2), -3)
        self.same(op(7, "/", -2), -3)

    def test_division_by_zero_is_null(self):
        # SQLite: no error, the answer is NULL
        self.assertIsNone(op(1, "/", 0))
        self.assertIsNone(op(1.0, "/", 0))
        self.assertIsNone(op(1, "%", 0))

    def test_modulo_sign_follows_left_operand(self):
        # SQLite: -7 % 3 is -1; Python's % would say 2
        self.same(op(-7, "%", 3), -1)
        self.same(op(7, "%", -3), 1)

    def test_modulo_of_reals_truncates_first(self):
        # SQLite: 5.5 % 2 is 1.0: both sides become integers, the answer is real
        self.same(op(5.5, "%", 2), 1.0)

    def test_text_in_arithmetic_uses_numeric_prefix(self):
        # SQLite: '1' + '1' is 2; '12abc' + 1 is 13; 'abc' + 1 is 1
        self.same(op("1", "+", "1"), 2)
        self.same(op("12abc", "+", 1), 13)
        self.same(op("abc", "+", 1), 1)
        self.same(op("1.5", "+", 1), 2.5)

    def test_integer_overflow_becomes_real(self):
        # SQLite: 9223372036854775807 + 1 is 9.22337203685478e+18, no error
        self.same(op(9223372036854775807, "+", 1), 9.223372036854775807e18)
        self.same(op(9223372036854775807, "*", 2), 1.8446744073709552e19)

    def test_float_is_ieee(self):
        self.same(op(0.1, "+", 0.2), 0.30000000000000004)

    def test_unary_minus_and_plus(self):
        self.same(ev(Unary("-", L(5))), -5)
        self.same(ev(Unary("-", L("3"))), -3)
        self.assertIsNone(ev(Unary("-", L(None))))
        # SQLite: unary plus does nothing at all: +'abc' is still 'abc'
        self.same(ev(Unary("+", L("abc"))), "abc")


class Concat(Typed):
    def test_concat_text(self):
        self.same(op("a", "||", "b"), "ab")

    def test_concat_converts_numbers(self):
        # SQLite: 1 || 2 is the text '12'
        self.same(op(1, "||", 2), "12")

    def test_concat_real_keeps_a_decimal_point(self):
        # SQLite: 1.0 || '' is '1.0', and 1e20 || '' is '1.0e+20'
        self.same(op(1.0, "||", ""), "1.0")
        self.same(op(1e20, "||", ""), "1.0e+20")
        self.same(op(3.5, "||", "x"), "3.5x")


class Comparison(Typed):
    def test_numbers(self):
        self.same(op(1, "<", 2), 1)
        self.same(op(2, "<=", 2), 1)
        self.same(op(3, ">", 4), 0)
        self.same(op(1, "<>", 2), 1)
        self.same(op(1, "==", 1), 1)

    def test_integer_equals_real(self):
        self.same(op(1, "=", 1.0), 1)

    def test_number_is_never_equal_to_text(self):
        # SQLite: 1 = '1' is 0 between two literals (no column affinity)
        self.same(op(1, "=", "1"), 0)

    def test_any_number_is_less_than_any_text(self):
        # SQLite: storage classes are ordered NULL < number < text < blob
        self.same(op(999, "<", "1"), 1)
        self.same(op("a", "<", b"a"), 1)
        self.same(op(1e300, "<", ""), 1)

    def test_text_is_compared_byte_by_byte(self):
        # SQLite (BINARY collation): 'B' < 'a', upper case sorts first
        self.same(op("B", "<", "a"), 1)
        self.same(op("a", "=", "A"), 0)
        self.same(op("abc", "<", "abd"), 1)
        self.same(op("ab", "<", "abc"), 1)

    def test_numeric_column_converts_text(self):
        # SQLite: an INTEGER column compared with '5' converts the text
        env = Row({"n": 5}, {"n": "INTEGER"})
        self.same(evaluate(B(C("n"), "=", L("5")), env), 1)
        self.same(evaluate(B(L("5"), "=", C("n")), env), 1)
        self.same(evaluate(B(C("n"), "<", L("10")), env), 1)

    def test_text_column_converts_number(self):
        # SQLite: a TEXT column compared with 5 compares '5' as text
        env = Row({"s": "5"}, {"s": "TEXT"})
        self.same(evaluate(B(C("s"), "=", L(5)), env), 1)

    def test_affinity_reaches_in_and_between(self):
        # SQLite: i IN ('42') and i BETWEEN '3' AND '50' convert the text too
        env = Row({"i": 42, "t": "42"}, {"i": "INTEGER", "t": "TEXT"})
        self.same(evaluate(InList(C("i"), [L("42"), L("3")]), env), 1)
        self.same(evaluate(InList(C("t"), [L(42), L(3)]), env), 1)
        self.same(evaluate(Between(C("i"), L("3"), L("50")), env), 1)

    def test_compare_total_order(self):
        self.assertEqual(compare(None, None), 0)
        self.assertEqual(compare(None, 0), -1)
        self.assertEqual(compare(1, "a"), -1)
        self.assertEqual(compare("a", b""), -1)
        self.assertEqual(compare(2, 1.5), 1)

    def test_sort_key_orders_mixed_values(self):
        values = ["b", 2, None, b"x", 1.5, "a", None, -1]
        self.assertEqual(sorted(values, key=sort_key), [None, None, -1, 1.5, 2, "a", "b", b"x"])


class LikeRule(Typed):
    def like(self, v, p, negated=False):
        return ev(Like(lit(v), lit(p), negated))

    def test_percent_and_underscore(self):
        self.same(self.like("hello", "h%"), 1)
        self.same(self.like("hello", "%ll%"), 1)
        self.same(self.like("hello", "h_llo"), 1)
        self.same(self.like("hello", "h_lo"), 0)
        self.same(self.like("", "%"), 1)

    def test_case_insensitive_for_ascii(self):
        # SQLite: LIKE ignores case, although = does not
        self.same(self.like("HELLO", "hello"), 1)

    def test_case_sensitive_outside_ascii(self):
        # SQLite: only the 26 ASCII letters are folded: 'É' LIKE 'é' is 0
        self.same(self.like("É", "é"), 0)

    def test_null(self):
        self.assertIsNone(self.like(None, "%"))
        self.assertIsNone(self.like("a", None))
        self.assertIsNone(self.like(None, "%", negated=True))

    def test_numbers_are_matched_as_text(self):
        # SQLite: 123 LIKE '1%' is 1
        self.same(self.like(123, "1%"), 1)

    def test_not_like(self):
        self.same(self.like("abc", "a%", negated=True), 0)
        self.same(self.like("abc", "b%", negated=True), 1)

    def test_regex_characters_are_plain(self):
        self.same(self.like("a.c", "a.c"), 1)
        self.same(self.like("abc", "a.c"), 0)
        self.same(self.like("a(b", "a(_"), 1)


class GlobRule(Typed):
    def test_star_and_question(self):
        self.same(op("abc", "GLOB", "a*"), 1)
        self.same(op("abc", "GLOB", "a?c"), 1)
        self.same(op("ab", "GLOB", "a?c"), 0)

    def test_case_sensitive(self):
        # SQLite: GLOB is case sensitive, unlike LIKE
        self.same(op("abc", "GLOB", "ABC"), 0)
        self.same(op("abc", "GLOB", "abc"), 1)

    def test_set_and_negated_set(self):
        self.same(op("abc", "GLOB", "[aA]bc"), 1)
        self.same(op("1", "GLOB", "[^a-z]"), 1)
        self.same(op("x", "GLOB", "[^a-z]"), 0)

    def test_set_with_literal_bracket(self):
        self.same(op("[x]", "GLOB", "[[]x]"), 1)

    def test_null(self):
        self.assertIsNone(op(None, "GLOB", "*"))
        self.assertIsNone(op("a", "GLOB", None))

    def test_not_glob(self):
        self.same(op("abc", "NOT GLOB", "a*"), 0)
        self.same(op("xbc", "NOT GLOB", "a*"), 1)

    def test_glob_function_takes_pattern_first(self):
        # SQLite: glob(P, X) is X GLOB P, so the pattern is the first argument
        self.same(fn("glob", "a*", "abc"), 1)
        self.same(fn("glob", "a*", "xbc"), 0)
        self.assertIsNone(fn("glob", None, "abc"))


class InRule(Typed):
    def in_(self, x, items, negated=False):
        return ev(InList(lit(x), [lit(i) for i in items], negated))

    def test_found(self):
        self.same(self.in_(2, [1, 2, 3]), 1)
        self.same(self.in_(4, [1, 2, 3]), 0)

    def test_not_found_with_null_in_list_is_null(self):
        # SQLite: 4 IN (1, NULL) is NULL: the NULL might have been a 4
        self.assertIsNone(self.in_(4, [1, None]))

    def test_found_wins_over_null(self):
        self.same(self.in_(1, [1, None]), 1)

    def test_not_in_with_null_is_null(self):
        # SQLite: 1 NOT IN (2, NULL) is NULL, so WHERE x NOT IN (..NULL..) keeps nothing
        self.assertIsNone(self.in_(1, [2, None], negated=True))
        self.same(self.in_(2, [2, None], negated=True), 0)

    def test_null_in_list_is_null(self):
        self.assertIsNone(self.in_(None, [1, 2]))

    def test_empty_list(self):
        # SQLite: NULL IN () is 0 and NULL NOT IN () is 1, the only NULL-proof case
        self.same(self.in_(None, []), 0)
        self.same(self.in_(None, [], negated=True), 1)

    def test_no_conversion_between_number_and_text(self):
        self.same(self.in_(1, ["1"]), 0)


class BetweenRule(Typed):
    def bt(self, x, lo, hi, negated=False):
        return ev(Between(lit(x), lit(lo), lit(hi), negated))

    def test_inclusive(self):
        self.same(self.bt(1, 1, 3), 1)
        self.same(self.bt(3, 1, 3), 1)
        self.same(self.bt(4, 1, 3), 0)

    def test_reversed_bounds_match_nothing(self):
        # SQLite: BETWEEN 3 AND 1 is never true; the bounds are not swapped
        self.same(self.bt(2, 3, 1), 0)

    def test_null_bound(self):
        # SQLite: 5 BETWEEN 1 AND NULL is NULL, but 0 BETWEEN 1 AND NULL is 0
        self.assertIsNone(self.bt(5, 1, None))
        self.same(self.bt(0, 1, None), 0)
        self.assertIsNone(self.bt(None, 1, 3))

    def test_not_between(self):
        self.same(self.bt(4, 1, 3, negated=True), 1)
        self.same(self.bt(0, 1, None, negated=True), 1)
        self.assertIsNone(self.bt(5, 1, None, negated=True))


class CaseRule(Typed):
    def test_searched(self):
        node = Case(None, [(B(C("x"), ">", L(0)), L("pos")), (B(C("x"), "<", L(0)), L("neg"))], L("zero"))
        self.same(ev(node, x=5), "pos")
        self.same(ev(node, x=-5), "neg")
        self.same(ev(node, x=0), "zero")

    def test_null_condition_is_not_true(self):
        # a NULL condition falls through to ELSE
        node = Case(None, [(B(C("x"), ">", L(0)), L("pos"))], L("else"))
        self.same(ev(node, x=None), "else")

    def test_no_else_is_null(self):
        self.assertIsNone(ev(Case(None, [(L(0), L("a"))], None)))

    def test_simple(self):
        node = Case(C("x"), [(L(1), L("one")), (L(2), L("two"))], L("many"))
        self.same(ev(node, x=2), "two")
        self.same(ev(node, x=9), "many")

    def test_simple_case_never_matches_null(self):
        # SQLite: CASE NULL WHEN NULL THEN 'a' ELSE 'b' END is 'b'
        node = Case(C("x"), [(L(None), L("a"))], L("b"))
        self.same(ev(node, x=None), "b")

    def test_only_the_chosen_branch_is_evaluated(self):
        node = Case(None, [(L(1), L("ok"))], Func("no_such_function", [L(1)]))
        self.same(ev(node), "ok")


class CastRule(Typed):
    def cast(self, v, t):
        return ev(Cast(lit(v), t))

    def test_text_to_integer_reads_the_prefix(self):
        # SQLite: CAST('12abc' AS INTEGER) is 12, CAST('abc' AS INTEGER) is 0
        self.same(self.cast("12abc", "INTEGER"), 12)
        self.same(self.cast("abc", "INTEGER"), 0)

    def test_real_to_integer_truncates(self):
        self.same(self.cast(3.9, "INTEGER"), 3)
        self.same(self.cast(-3.9, "INT"), -3)

    def test_to_real_and_text(self):
        self.same(self.cast(3, "REAL"), 3.0)
        self.same(self.cast(3, "TEXT"), "3")
        self.same(self.cast(3.0, "TEXT"), "3.0")
        self.same(self.cast("x", "BLOB"), b"x")

    def test_numeric_prefers_integer(self):
        # SQLite: CAST('3.0' AS NUMERIC) is the integer 3
        self.same(self.cast("3.0", "NUMERIC"), 3)
        self.same(self.cast("3.5", "NUMERIC"), 3.5)

    def test_null(self):
        self.assertIsNone(self.cast(None, "INTEGER"))


class Functions(Typed):
    def test_abs_length(self):
        self.same(fn("abs", -3), 3)
        self.same(fn("ABS", -3.5), 3.5)
        self.assertIsNone(fn("abs", None))
        self.same(fn("length", "héllo"), 5)
        self.same(fn("length", 1234), 4)
        self.assertIsNone(fn("length", None))

    def test_upper_lower_are_ascii_only(self):
        # SQLite: upper('é') stays 'é'
        self.same(fn("upper", "café"), "CAFé")
        self.same(fn("lower", "ABC"), "abc")

    def test_coalesce_ifnull_nullif(self):
        self.same(fn("coalesce", None, None, 3), 3)
        self.assertIsNone(fn("coalesce", None, None))
        self.same(fn("ifnull", None, "x"), "x")
        self.assertIsNone(fn("nullif", 1, 1))
        self.same(fn("nullif", 1, 2), 1)

    def test_typeof(self):
        self.assertEqual([fn("typeof", v) for v in (None, 1, 1.0, "a", b"a")],
                         ["null", "integer", "real", "text", "blob"])

    def test_round_returns_real_and_rounds_half_away(self):
        # SQLite: round(2.5) is 3.0 and round(-2.5) is -3.0 (Python says 2 and -2)
        self.same(fn("round", 2.5), 3.0)
        self.same(fn("round", -2.5), -3.0)
        self.same(fn("round", 5), 5.0)
        # SQLite 3.46.1 rounds the true double: 2.675 is 2.67499..., so
        # round(2.675, 2) is 2.67, NOT 2.68. (Earlier this line asserted 2.68,
        # which no SQLite build produces; the corpus run against 3.46.1 is 2.67.)
        self.same(fn("round", 2.675, 2), 2.67)

    def test_round_edges_match_sqlite_3_46_1(self):
        # Checked on SQLite 3.46.1 (Starling confirmed, Cleo reran on Hollow).
        # d=0 adds 0.5 to the DOUBLE and truncates, so the half-below ties round
        # OUT, not in: round(0.49999999999999994) is 1.0 because that sum is 1.0.
        self.same(fn("round", 0.49999999999999994), 1.0)
        self.same(fn("round", -0.49999999999999994), -1.0)
        # a zero result is +0.0, never -0.0: round(-0.4) is 0.0
        self.same(fn("round", -0.4), 0.0)
        # a huge d does not overflow and does not raise: SQLite returns x
        self.same(fn("round", 2.675, 28), 2.675)
        self.same(fn("round", 123456.789, 23), 123456.789)

    def test_zeroblob_null_is_empty_blob(self):
        # SQLite reads int64(NULL)=0, so zeroblob(NULL) is a zero-byte blob,
        # not NULL; quote() shows it as X''.
        self.same(fn("zeroblob", None), b"")
        self.same(fn("quote", fn("zeroblob", None)), "X''")
        self.same(fn("zeroblob", 0), b"")
        self.same(fn("zeroblob", 3), b"\x00\x00\x00")

    def test_substr(self):
        self.same(fn("substr", "hello", 2, 3), "ell")
        self.same(fn("substr", "hello", 2), "ello")
        # SQLite: a negative start counts from the end; start 0 eats one character
        self.same(fn("substr", "hello", -3, 2), "ll")
        self.same(fn("substr", "hello", 0, 2), "h")
        self.same(fn("substr", "hello", 2, -1), "h")

    def test_trim_replace_instr(self):
        self.same(fn("trim", "  a "), "a")
        self.same(fn("ltrim", "xxa", "x"), "a")
        self.same(fn("rtrim", "a  "), "a")
        self.same(fn("replace", "aXbX", "X", "-"), "a-b-")
        self.same(fn("instr", "hello", "ll"), 3)
        self.same(fn("instr", "hello", "z"), 0)

    def test_char_unicode(self):
        self.same(fn("char", 72, 105), "Hi")
        self.same(fn("char"), "")
        # SQLite reads each argument as an integer: a float truncates, a NULL is 0
        self.same(fn("char", 72.9), "H")
        self.same(fn("char", None), "\x00")
        self.same(fn("unicode", "A"), 65)
        self.same(fn("unicode", "Àb"), 192)
        # SQLite: unicode('') and unicode(NULL) are both NULL
        self.assertIsNone(fn("unicode", ""))
        self.assertIsNone(fn("unicode", None))
        # a number is read as its text first: unicode(65) is ord('6') = 54
        self.same(fn("unicode", 65), 54)
        # SQLite reads the text as a C string: a leading NUL ends it, so
        # unicode(char(0)) and unicode(char(0,97)) are NULL, not 0
        self.assertIsNone(fn("unicode", fn("char", 0)))
        self.assertIsNone(fn("unicode", fn("char", 0, 97)))
        # a NUL after the first character does not matter: unicode(char(97,0)) is 97
        self.same(fn("unicode", fn("char", 97, 0)), 97)

    def test_scalar_min_max(self):
        self.same(fn("max", 1, 3, 2), 3)
        self.same(fn("min", 1, "a"), 1)
        # SQLite: scalar min/max answer NULL as soon as one argument is NULL
        self.assertIsNone(fn("min", 1, None))

    def test_round_uses_the_true_double(self):
        # The double for 2.675 is 2.67499999..., so SQLite rounds to 2.67,
        # not 2.68; likewise round(1.005, 2) is 1.0. Checked on SQLite 3.46.1.
        self.same(fn("round", 2.675, 2), 2.67)
        self.same(fn("round", 1.005, 2), 1.0)

    def test_round_half_away_from_zero_on_exact_halves(self):
        # 0.5 and -0.5 are exact doubles: SQLite rounds the tie away from zero.
        self.same(fn("round", 0.5), 1.0)
        self.same(fn("round", -0.5), -1.0)
        self.same(fn("round", 2.5), 3.0)

    def test_zeroblob(self):
        # zeroblob(N) is a BLOB of N zero bytes; N<=0 is empty; NULL reads as 0,
        # so zeroblob(NULL) is an empty blob too (see test_zeroblob_null_...).
        self.same(fn("zeroblob", 4), b"\x00\x00\x00\x00")
        self.same(fn("zeroblob", 0), b"")
        self.same(fn("zeroblob", -3), b"")
        self.same(fn("zeroblob", None), b"")

    def test_unknown_function(self):
        with self.assertRaises(HollowError):
            fn("no_such_function", 1)

    def test_wrong_argument_count(self):
        with self.assertRaises(HollowError):
            fn("abs", 1, 2)

    def test_aggregate_outside_a_query_is_an_error(self):
        with self.assertRaises(HollowError):
            fn("sum", 1)


if __name__ == "__main__":
    unittest.main()
