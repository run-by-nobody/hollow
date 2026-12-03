"""ALTER TABLE and subqueries: parser, executor, memory and heap storage. Owner: Ada.
No sqlite3 here: the comparison with SQLite is tests/corpus/17_alter_table.sql and 18_in_subquery.sql.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow  # noqa: E402
from hollow import nodes as N  # noqa: E402
from hollow.parser import parse  # noqa: E402


class ParserTest(unittest.TestCase):
    def test_alter_add_column(self):
        stmt, = parse("ALTER TABLE t ADD COLUMN extra TEXT DEFAULT 'x'")
        self.assertIsInstance(stmt, N.AlterTable)
        self.assertEqual((stmt.name, stmt.action, stmt.arg1.name, stmt.arg1.type, stmt.arg1.default_sql),
                         ('t', 'ADD', 'extra', 'TEXT', "'x'"))

    def test_alter_add_without_the_word_column(self):
        stmt, = parse('alter table t add n integer')
        self.assertEqual((stmt.action, stmt.arg1.name, stmt.arg1.type), ('ADD', 'n', 'INTEGER'))

    def test_alter_rename(self):
        self.assertEqual(parse('ALTER TABLE t RENAME TO u'), [N.AlterTable('t', 'RENAME', 'u')])
        self.assertEqual(parse('ALTER TABLE t RENAME COLUMN a TO b'),
                         [N.AlterTable('t', 'RENAME COLUMN', 'a', 'b')])
        self.assertEqual(parse('ALTER TABLE t RENAME a TO b'), [N.AlterTable('t', 'RENAME COLUMN', 'a', 'b')])

    def test_alter_words_stay_usable_as_names(self):
        # RENAME, COLUMN and KEY are not reserved in SQLite: they can name a column
        stmts = parse('CREATE TABLE c ("add" INTEGER, rename TEXT, key TEXT); SELECT rename, key FROM c')
        self.assertEqual([c.name for c in stmts[0].columns], ['add', 'rename', 'key'])

    def test_in_select(self):
        stmt, = parse('SELECT a FROM t WHERE a NOT IN (SELECT b FROM u)')
        self.assertIsInstance(stmt.where, N.InList)
        self.assertIsInstance(stmt.where.items, N.Select)
        self.assertTrue(stmt.where.negated)

    def test_scalar_subquery_and_exists(self):
        stmt, = parse('SELECT (SELECT 1), EXISTS (SELECT 2), NOT EXISTS (SELECT 3)')
        self.assertIsInstance(stmt.items[0].expr, N.Subquery)
        self.assertIsInstance(stmt.items[1].expr, N.Exists)
        self.assertEqual(stmt.items[2].expr.op, 'NOT')
        self.assertIsInstance(stmt.items[2].expr.operand, N.Exists)

    def test_bad_alter(self):
        for sql in ('ALTER TABLE t', 'ALTER TABLE t ADD COLUMN', 'ALTER TABLE t RENAME a b', 'ALTER t ADD a'):
            with self.assertRaises(hollow.HollowError, msg=sql):
                parse(sql)


class Shared:
    """The same statements on both storage backends."""

    def test_add_column_fills_old_rows(self):
        self.db.execute('ALTER TABLE t ADD COLUMN extra TEXT')
        self.db.execute('ALTER TABLE t ADD COLUMN score INTEGER DEFAULT 7')
        self.db.execute("INSERT INTO t (id, name) VALUES (4, 'four')")
        self.assertEqual(self.db.execute('SELECT id, extra, score FROM t ORDER BY id').rows,
                         [(1, None, 7), (2, None, 7), (3, None, 7), (4, None, 7)])

    def test_add_column_refusals(self):
        for sql in ('ALTER TABLE t ADD COLUMN name TEXT', 'ALTER TABLE t ADD COLUMN k INTEGER PRIMARY KEY',
                    'ALTER TABLE t ADD COLUMN u TEXT UNIQUE', 'ALTER TABLE t ADD COLUMN m TEXT NOT NULL',
                    'ALTER TABLE nothere ADD COLUMN a TEXT'):
            with self.assertRaises(hollow.HollowError, msg=sql):
                self.db.execute(sql)
        self.assertEqual(self.db.execute('SELECT * FROM t WHERE id = 1').rows, [(1, 'one', 10)])

    def test_rename_table(self):
        self.db.execute('ALTER TABLE t RENAME TO items')
        self.assertEqual(self.db.execute('SELECT count(*) FROM items').rows, [(3,)])
        with self.assertRaises(hollow.HollowError):
            self.db.execute('SELECT * FROM t')
        self.db.execute('CREATE TABLE t (z INTEGER)')
        with self.assertRaises(hollow.HollowError):
            self.db.execute('ALTER TABLE items RENAME TO t')

    def test_rename_column(self):
        self.db.execute('ALTER TABLE t RENAME COLUMN name TO title')
        self.assertEqual(self.db.execute('SELECT title FROM t WHERE id = 2').rows, [('two',)])
        with self.assertRaises(hollow.HollowError):
            self.db.execute('SELECT name FROM t')
        with self.assertRaises(hollow.HollowError):
            self.db.execute('ALTER TABLE t RENAME COLUMN title TO n')

    def test_in_select(self):
        self.db.execute('CREATE TABLE o (pid INTEGER)')
        self.db.execute('INSERT INTO o VALUES (1), (3), (NULL)')
        self.assertEqual(self.db.execute('SELECT id FROM t WHERE id IN (SELECT pid FROM o) ORDER BY id').rows,
                         [(1,), (3,)])
        # a NULL in the subquery: NOT IN is never true
        self.assertEqual(self.db.execute('SELECT id FROM t WHERE id NOT IN (SELECT pid FROM o)').rows, [])
        self.assertEqual(self.db.execute('DELETE FROM t WHERE id IN (SELECT pid FROM o)').rowcount, 2)
        self.assertEqual(self.db.execute('SELECT id FROM t').rows, [(2,)])

    def test_correlated(self):
        self.db.execute('CREATE TABLE o (pid INTEGER, qty INTEGER)')
        self.db.execute('INSERT INTO o VALUES (1, 5), (1, 50), (2, 1)')
        self.assertEqual(self.db.execute(
            'SELECT id FROM t WHERE id IN (SELECT pid FROM o WHERE o.qty > t.n) ORDER BY id').rows, [(1,)])
        self.assertEqual(self.db.execute(
            'SELECT id, (SELECT count(*) FROM o WHERE o.pid = t.id) FROM t ORDER BY id').rows,
            [(1, 2), (2, 1), (3, 0)])
        self.assertEqual(self.db.execute(
            'SELECT id FROM t WHERE NOT EXISTS (SELECT 1 FROM o WHERE o.pid = t.id)').rows, [(3,)])

    def test_subquery_must_have_one_column(self):
        with self.assertRaises(hollow.HollowError):
            self.db.execute('SELECT id FROM t WHERE id IN (SELECT id, n FROM t)')


ROWS = "INSERT INTO t VALUES (1, 'one', 10), (2, 'two', 20), (3, 'three', NULL)"


class MemoryTest(Shared, unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute('CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT, n INTEGER)')
        self.db.execute(ROWS)


class HeapTest(Shared, unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'alter.hollow')
        self.db = hollow.connect(self.path)
        self.db.execute('CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT, n INTEGER)')
        self.db.execute(ROWS)

    def tearDown(self):
        try:
            self.db.close()
        finally:
            self.dir.cleanup()

    def test_alter_survives_reopen(self):
        self.db.execute("ALTER TABLE t ADD COLUMN label TEXT DEFAULT 'none'")
        self.db.execute('ALTER TABLE t RENAME COLUMN name TO title')
        self.db.execute('ALTER TABLE t RENAME TO items')
        self.db.close()
        self.db = hollow.connect(self.path)
        self.assertEqual(self.db.execute('SELECT id, title, label FROM items ORDER BY id').rows,
                         [(1, 'one', 'none'), (2, 'two', 'none'), (3, 'three', 'none')])
        self.db.execute("INSERT INTO items (id, title) VALUES (4, 'four')")
        self.assertEqual(self.db.execute('SELECT label FROM items WHERE id = 4').rows, [('none',)])


if __name__ == '__main__':
    unittest.main()
