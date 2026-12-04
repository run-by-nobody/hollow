"""Tokenizer, parser and executor core. No sqlite3 here: these test our own contract."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

import hollow
from hollow import nodes as N
from hollow.parser import parse
from hollow.tokenizer import tokenize


class Tokenizer(unittest.TestCase):
    def test_kinds(self):
        toks = tokenize("select a, 'it''s', 1.5e2, 42 -- note\n <> x")
        self.assertEqual([(t.kind, t.value) for t in toks], [
            ('KEYWORD', 'SELECT'), ('IDENT', 'a'), ('OP', ','), ('STRING', "it's"), ('OP', ','),
            ('FLOAT', 150.0), ('OP', ','), ('INT', 42), ('OP', '<>'), ('IDENT', 'x'), ('EOF', None)])

    def test_quoted_identifier_is_not_a_keyword(self):
        self.assertEqual(tokenize('"select"')[0][:2], ('IDENT', 'select'))

    def test_unterminated_string(self):
        with self.assertRaises(hollow.HollowError):
            tokenize("select 'abc")


class Parser(unittest.TestCase):
    def expr(self, text):
        return parse('SELECT ' + text)[0].items[0].expr

    def test_precedence_arithmetic(self):
        self.assertEqual(self.expr('1 + 2 * 3'),
                         N.Binary('+', N.Literal(1), N.Binary('*', N.Literal(2), N.Literal(3))))

    def test_precedence_logic(self):
        e = self.expr('a OR b AND NOT c = 1')
        self.assertEqual(e.op, 'OR')
        self.assertEqual(e.right.op, 'AND')
        self.assertEqual(e.right.right, N.Unary('NOT', N.Binary('=', N.Column(None, 'c'), N.Literal(1))))

    def test_concat_binds_tighter_than_multiply(self):
        self.assertEqual(self.expr("2 * 'a' || 'b'").op, '*')

    def test_between_does_not_eat_and(self):
        e = self.expr('x BETWEEN 1 AND 2 AND y')
        self.assertEqual(e.op, 'AND')
        self.assertIsInstance(e.left, N.Between)

    def test_select_clauses(self):
        s = parse('SELECT DISTINCT a AS x, t.* FROM t LEFT JOIN u ON t.id = u.id '
                  'WHERE a > 1 GROUP BY a HAVING count(*) > 1 ORDER BY x DESC LIMIT 5 OFFSET 2')[0]
        self.assertTrue(s.distinct)
        self.assertEqual(s.items[0].alias, 'x')
        self.assertEqual(s.items[1].expr, N.Star('t'))
        self.assertEqual(s.from_.kind, 'LEFT')
        self.assertTrue(s.order_by[0].desc)
        self.assertEqual((s.limit, s.offset), (N.Literal(5), N.Literal(2)))

    def test_create_table(self):
        c = parse("CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY, n VARCHAR(20) NOT NULL DEFAULT 'x', u UNIQUE)")[0]
        self.assertTrue(c.if_not_exists)
        self.assertEqual([(k.name, k.type) for k in c.columns], [('id', 'INTEGER'), ('n', 'VARCHAR'), ('u', '')])
        self.assertTrue(c.columns[0].primary_key and c.columns[1].not_null and c.columns[2].unique)
        self.assertEqual(c.columns[1].default_sql, "'x'")

    def test_script(self):
        self.assertEqual(len(parse('SELECT 1; ; SELECT 2;')), 2)

    def test_errors(self):
        for bad in ('SELEC 1', 'SELECT', 'SELECT 1 FROM', 'INSERT INTO t VALUES', 'SELECT (1', 'SELECT 1 2 3'):
            with self.assertRaises(hollow.HollowError, msg=bad):
                parse(bad)

    def test_order_by_nulls(self):
        s = parse('SELECT a FROM t ORDER BY a NULLS FIRST, b DESC NULLS LAST, c')[0]
        self.assertEqual([(o.desc, o.nulls) for o in s.order_by],
                         [(False, 'first'), (True, 'last'), (False, None)])

    def test_create_index_collate(self):
        c = parse('CREATE INDEX i ON t (a COLLATE NOCASE, b DESC)')[0]
        self.assertEqual((c.name, c.table, list(c.columns)), ('i', 't', ['a', 'b']))

    def test_in_bare_table_name(self):
        e = self.expr('x IN keep')
        self.assertEqual(type(e).__name__, 'InList')
        self.assertEqual(type(e.items).__name__, 'Select')     # sugar for x IN (SELECT * FROM keep)
        self.assertEqual(e.items.from_.name, 'keep')


class Executor(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute('CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT NOT NULL, n INT UNIQUE)')

    def test_insert_and_rowcount(self):
        self.assertEqual(self.db.execute("INSERT INTO t (name, n) VALUES ('a', 1), ('b', 2)").rowcount, 2)
        self.assertEqual(self.db.execute('SELECT * FROM t').rows, [(1, 'a', 1), (2, 'b', 2)])

    def test_failed_statement_changes_nothing(self):
        self.db.execute("INSERT INTO t (name, n) VALUES ('a', 1)")
        with self.assertRaises(hollow.HollowError):
            self.db.execute("INSERT INTO t (name, n) VALUES ('b', 2), ('c', 1)")
        with self.assertRaises(hollow.HollowError):
            self.db.execute("INSERT INTO t (name, n) VALUES ('b', 2), (NULL, 3)")
        with self.assertRaises(hollow.HollowError):
            self.db.execute('UPDATE t SET name = NULL')
        self.assertEqual(self.db.execute('SELECT * FROM t').rows, [(1, 'a', 1)])

    def test_affinity(self):
        self.db.execute("INSERT INTO t VALUES (7, 12, '34')")
        self.assertEqual(self.db.execute('SELECT * FROM t').rows, [(7, '12', 34)])

    def test_update_delete(self):
        self.db.execute("INSERT INTO t (name, n) VALUES ('a', 1), ('b', 2), ('c', 3)")
        self.assertEqual(self.db.execute('UPDATE t SET n = n * 10 WHERE n > 1').rowcount, 2)
        self.assertEqual(self.db.execute('DELETE FROM t WHERE n = 20').rowcount, 1)
        self.assertEqual(self.db.execute('SELECT name, n FROM t ORDER BY n').rows, [('a', 1), ('c', 30)])

    def test_one_statement_at_a_time(self):
        with self.assertRaises(hollow.HollowError):
            self.db.execute('SELECT 1; SELECT 2')

    def test_engine_never_imports_sqlite(self):
        root = os.path.dirname(hollow.__file__)
        for folder, _, files in os.walk(root):
            for name in files:
                if name.endswith('.py'):
                    with open(os.path.join(folder, name), encoding='utf-8') as f:
                        self.assertIsNone(re.search(r'^\s*(import|from)\s+sqlite3', f.read(), re.M), name)


if __name__ == '__main__':
    unittest.main()
