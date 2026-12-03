"""x IN (SELECT y ...) and x = (SELECT y ...) compare with the types SQLite uses.
Every pair of declared types, eight values each side, checked against sqlite3.
Owner: Cleo. sqlite3 appears here only as the reference."""

import itertools
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import hollow  # noqa: E402

TYPES = ["INTEGER", "REAL", "TEXT", "BLOB", "NUMERIC", ""]
VALUES = ["1", "'1'", "1.0", "'1.0'", "'abc'", "NULL", "' 1'", "x'31'"]
QUERIES = [
    "SELECT k, a IN (SELECT b FROM r) FROM l ORDER BY k",
    "SELECT k, b IN (SELECT a FROM l) FROM r ORDER BY k",
    "SELECT a, '1' IN (SELECT a FROM l), 1 IN (SELECT CAST(b AS TEXT) FROM r) FROM l ORDER BY k",
    "SELECT k FROM l WHERE a NOT IN (SELECT b FROM r WHERE b IS NOT NULL) ORDER BY k",
    # a compound takes the affinity of its LAST select, as SQLite does
    "SELECT k, a IN (SELECT b FROM r WHERE k < 3 UNION SELECT 1) FROM l ORDER BY k",
    "SELECT k, a IN (SELECT 1 UNION ALL SELECT b FROM r) FROM l ORDER BY k",
    # a scalar subquery carries the affinity of its column
    "SELECT k, a = (SELECT b FROM r WHERE k = 2), (SELECT b FROM r WHERE k = 1) = a FROM l ORDER BY k",
    "SELECT k FROM l WHERE a IN (SELECT b FROM (SELECT b FROM r)) ORDER BY k",
]


def _run(conn, q, rows):
    try:
        return [tuple(r) for r in rows(conn, q)]
    except Exception:
        return "error"


class SubqueryAffinity(unittest.TestCase):
    def test_every_pair_of_types_like_sqlite(self):
        misses = []
        for lt, rt in itertools.product(TYPES, TYPES):
            setup = ["CREATE TABLE l (k INTEGER PRIMARY KEY, a %s)" % lt,
                     "CREATE TABLE r (k INTEGER PRIMARY KEY, b %s)" % rt]
            setup += ["INSERT INTO l (a) VALUES (%s)" % v for v in VALUES]
            setup += ["INSERT INTO r (b) VALUES (%s)" % v for v in VALUES]
            ref = sqlite3.connect(":memory:")
            us = hollow.connect()
            for q in setup:
                ref.execute(q)
                us.execute(q)
            for q in QUERIES:
                want = _run(ref, q, lambda c, s: c.execute(s).fetchall())
                got = _run(us, q, lambda c, s: c.execute(s).rows)
                if want != got:
                    misses.append((lt, rt, q, want, got))
        self.assertEqual(misses, [], "%d of %d differ, first: %r"
                         % (len(misses), len(TYPES) ** 2 * len(QUERIES), misses[:1]))


class ColumnCollation(unittest.TestCase):
    """A column declared COLLATE NOCASE or RTRIM compares and sorts through it,
    with or without an index; the index is then not used for a seek."""

    QUERIES = [
        "SELECT id FROM nc WHERE name = 'ann' ORDER BY id",
        "SELECT id FROM nc WHERE 'ANN' = name ORDER BY id",
        "SELECT id FROM nc WHERE name > 'B' ORDER BY id",
        "SELECT id FROM nc WHERE name BETWEEN 'a' AND 'B' ORDER BY id",
        "SELECT id FROM nc WHERE name IN ('ANN', 'BOB') ORDER BY id",
        "SELECT name FROM nc ORDER BY name, id",
        "SELECT id FROM rt WHERE v = 'x' ORDER BY id",
        "SELECT a.id, b.id FROM nc a JOIN nc b ON a.name = b.name ORDER BY 1, 2",
        "SELECT id FROM nc WHERE plain = 'ann' ORDER BY id",
        "SELECT id FROM nc WHERE name = 'Été' OR name = 'été' ORDER BY id",
    ]

    def test_like_sqlite_with_and_without_index(self):
        setup = ["CREATE TABLE nc (id INTEGER PRIMARY KEY, name TEXT COLLATE NOCASE, plain TEXT)",
                 "INSERT INTO nc VALUES (1, 'Ann', 'Ann'), (2, 'ANN', 'ANN'), (3, 'bob', 'bob'), "
                 "(4, 'Bobby', 'Bobby'), (5, 'ann ', 'ann '), (6, NULL, NULL), (7, 'Été', 'x')",
                 "CREATE TABLE rt (id INTEGER PRIMARY KEY, v TEXT COLLATE RTRIM)",
                 "INSERT INTO rt VALUES (1, 'x'), (2, 'x  '), (3, ' x'), (4, 'X')"]
        for with_index in (False, True):
            ref = sqlite3.connect(":memory:")
            us = hollow.connect()
            extra = ["CREATE INDEX nc_name ON nc (name)", "CREATE INDEX rt_v ON rt (v)"] if with_index else []
            for q in setup + extra:
                ref.execute(q)
                us.execute(q)
            for q in self.QUERIES:
                self.assertEqual(_run(us, q, lambda c, s: c.execute(s).rows),
                                 _run(ref, q, lambda c, s: c.execute(s).fetchall()),
                                 "%s (index: %s)" % (q, with_index))


if __name__ == "__main__":
    unittest.main()
