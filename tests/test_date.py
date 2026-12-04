"""date/time functions in expr.py, checked against SQLite.

Owner of the code: Cleo (hollow/expr.py). SQLite is the reference, as everywhere
in tests/: the engine never imports sqlite3; this test does, to confirm Hollow's
date(), time(), datetime(), julianday(), unixepoch() and strftime() land on the
same value SQLite lands on, overflow and all (Jan 31 + 1 month -> Mar 2).
"""
import itertools
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hollow import expr  # noqa: E402

FN = {
    "date": expr._f_date,
    "time": expr._f_time,
    "datetime": expr._f_datetime,
    "julianday": expr._f_julianday,
    "unixepoch": expr._f_unixepoch,
}

DATES = [
    "2024-01-31", "2024-02-29", "2023-12-31", "2020-02-29", "2021-03-01",
    "2000-01-01", "2024-12-31", "2019-11-30", "2023-02-28", "1999-07-15",
    "2048-05-05", "2024-01-01 10:30:45", "2024-06-15 23:59:59",
]
MODS = [
    "+1 day", "-1 day", "+1 month", "-1 month", "+1 year", "-1 year",
    "-3 months", "+45 days", "start of month", "start of year", "start of day",
    "+13 months", "-400 days", "+2 months", "+1 hour", "+90 minutes",
    "-5 months", "+24 months", "-13 months", "+100 days", "+30 seconds",
]
FORMATS = [
    "%Y", "%m", "%d", "%H", "%M", "%S", "%f", "%j", "%w", "%W", "%s",
    "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y/%W", "%%", "%Y-%m-%d %H:%M:%S.%f",
]


def _same(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) < 1e-9
    return a == b


class DateVsSQLite(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")

    def tearDown(self):
        self.con.close()

    def _sqlite(self, fn, args):
        q = "SELECT %s(%s)" % (fn, ",".join("?" for _ in args))
        return self.con.execute(q, args).fetchone()[0]

    def test_time_value_and_modifiers(self):
        bad = []
        for d in DATES:
            for n in (0, 1, 2):
                for combo in itertools.combinations(MODS, n):
                    args = [d] + list(combo)
                    for fn in ("date", "time", "datetime", "julianday", "unixepoch"):
                        got = FN[fn](*args)
                        want = self._sqlite(fn, args)
                        if not _same(got, want):
                            bad.append((fn, args, got, want))
        self.assertEqual(bad, [], "%d mismatches, first few: %s" % (len(bad), bad[:5]))

    def test_strftime(self):
        bad = []
        for fmt in FORMATS:
            for d in DATES:
                for combo in ([], ["+1 day"], ["+1 month"], ["-3 months"]):
                    args = [fmt, d] + combo
                    got = expr._f_strftime(*args)
                    want = self._sqlite("strftime", args)
                    if not _same(got, want):
                        bad.append((args, got, want))
        self.assertEqual(bad, [], "%d mismatches, first few: %s" % (len(bad), bad[:5]))

    def test_null_and_invalid(self):
        # NULL anywhere -> NULL; an unparseable time value -> NULL; a bad modifier -> NULL.
        self.assertIsNone(expr._f_date(None))
        self.assertIsNone(expr._f_date("2024-01-01", None))
        self.assertIsNone(expr._f_date("not a date"))
        self.assertIsNone(expr._f_date("2024-01-01", "+1 fortnight"))
        self.assertIsNone(expr._f_strftime(None, "2024-01-01"))
        self.assertIsNone(expr._f_strftime("%Q", "2024-01-01"))
        # out-of-range fields do not parse
        self.assertIsNone(expr._f_date("2024-13-01"))
        self.assertIsNone(expr._f_date("2024-01-32"))

    def test_julian_day_number_as_input(self):
        # a raw number is a Julian day number, as in SQLite
        self.assertEqual(expr._f_date(2451545.0), self._sqlite("date", [2451545.0]))
        self.assertEqual(expr._f_datetime(2451545.5), self._sqlite("datetime", [2451545.5]))


if __name__ == "__main__":
    unittest.main()
