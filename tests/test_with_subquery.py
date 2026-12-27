"""A WITH query used as a value: (WITH ... SELECT ...) and x IN (WITH ... SELECT ...).
The answers are checked against sqlite3, the reference (SQLite 3.46.1).
Owner: Cleo."""

import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import hollow  # noqa: E402

SETUP = [
    "CREATE TABLE s (v INTEGER)",
    "INSERT INTO s VALUES (10), (30), (20)",
    "CREATE TABLE emp (id INTEGER, name TEXT, boss INTEGER)",
    "INSERT INTO emp VALUES (1,'ann',NULL), (2,'bob',1), (3,'cat',2), (4,'dan',1)",
]
QUERIES = [
    "SELECT (WITH t AS (SELECT max(v) AS m FROM s) SELECT m FROM t)",
    "SELECT (WITH t AS (SELECT min(v) AS m FROM s) SELECT m FROM t) + 1",
    "SELECT name FROM emp WHERE id IN (WITH t AS (SELECT 2 AS x UNION SELECT 4) SELECT x FROM t) ORDER BY id",
    "SELECT name FROM emp WHERE id IN (WITH RECURSIVE d(x) AS (SELECT 2 UNION SELECT emp.id FROM emp JOIN d ON emp.boss = x) SELECT x FROM d) ORDER BY id",
    "SELECT 5 IN (WITH t AS (SELECT v FROM s) SELECT v FROM t)",
]


class WithSubquery(unittest.TestCase):
    def test_answers_like_sqlite(self):
        ref = sqlite3.connect(":memory:")
        us = hollow.connect()
        for q in SETUP:
            ref.execute(q)
            us.execute(q)
        for q in QUERIES:
            want = ref.execute(q).fetchall()
            got = us.execute(q).rows
            self.assertEqual(got, want, q)


if __name__ == "__main__":
    unittest.main()
