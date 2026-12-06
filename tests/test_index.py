"""CREATE INDEX / DROP INDEX. Owner: Ada.
An index is a B-tree in storage (Boris, tk_9124db90fb83), in the file, used by SELECT for
col = value, ranges and the inner side of a join (tk_8f86616fff04); UNIQUE is enforced by
the executor.
No sqlite3 here: the comparison with SQLite is tests/corpus/16_transactions_indexes.sql.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow  # noqa: E402
from hollow import nodes as N  # noqa: E402
from hollow.errors import HollowError  # noqa: E402
from hollow.parser import parse  # noqa: E402


class ParserTest(unittest.TestCase):
    def test_create_index(self):
        self.assertEqual(parse('CREATE INDEX i ON t (a)'),
                         [N.CreateIndex('i', 't', ['a'], False, False, [None])])

    def test_unique_if_not_exists_several_columns_and_order(self):
        self.assertEqual(parse('create unique index if not exists i on t (a ASC, b DESC)'),
                         [N.CreateIndex('i', 't', ['a', 'b'], True, True, [None, None])])

    def test_index_column_collation_is_parsed(self):
        # COLLATE on an index column is captured per column, BINARY/absent is None
        self.assertEqual(parse('CREATE UNIQUE INDEX i ON t (a COLLATE NOCASE, b)'),
                         [N.CreateIndex('i', 't', ['a', 'b'], True, False, ['NOCASE', None])])

    def test_drop_index(self):
        self.assertEqual(parse('DROP INDEX i'), [N.DropIndex('i', False)])
        self.assertEqual(parse('DROP INDEX IF EXISTS i'), [N.DropIndex('i', True)])

    def test_index_is_still_a_name(self):
        # INDEX is not reserved here: a column may be called index
        parse('CREATE TABLE t (index INTEGER)')

    def test_what_is_not_parsed(self):
        for sql in ('CREATE INDEX i ON t', 'CREATE INDEX i ON t ()', 'CREATE INDEX ON t (a)',
                    'CREATE INDEX i ON t (a + 1)', 'CREATE INDEX i ON t (a) WHERE a > 0',
                    'DROP INDEX'):
            with self.assertRaises(HollowError, msg=sql):
                parse(sql)


class IndexTest(unittest.TestCase):
    def setUp(self):
        self.db = hollow.connect()
        self.db.execute('CREATE TABLE t (id INTEGER PRIMARY KEY, a TEXT, b INTEGER)')
        self.db.execute("INSERT INTO t VALUES (1, 'x', 10), (2, 'y', 20), (3, 'x', NULL)")

    def fails(self, sql, text):
        with self.assertRaises(HollowError) as cm:
            self.db.execute(sql)
        self.assertIn(text, str(cm.exception))

    def test_a_plain_index_changes_no_answer(self):
        before = self.db.execute("SELECT id FROM t WHERE a = 'x' ORDER BY id").rows
        self.db.execute('CREATE INDEX t_a ON t (a)')
        self.assertEqual(self.db.execute("SELECT id FROM t WHERE a = 'x' ORDER BY id").rows, before)
        self.db.execute("INSERT INTO t VALUES (4, 'x', 10)")       # duplicates are fine
        self.assertEqual(self.db.execute('SELECT count(*) FROM t').rows, [(4,)])

    def test_same_refusals_as_sqlite(self):
        self.db.execute('CREATE INDEX t_a ON t (a)')
        self.fails('CREATE INDEX t_a ON t (b)', 'index t_a already exists')
        self.db.execute('CREATE INDEX IF NOT EXISTS t_a ON t (b)')
        self.fails('CREATE INDEX t ON t (a)', 'there is already a table named t')
        self.fails('CREATE INDEX i ON nope (a)', 'no such table: main.nope')
        self.fails('CREATE INDEX i ON t (nope)', 'no such column: nope')
        self.fails('CREATE TABLE t_a (x)', 'there is already an index named t_a')
        self.fails('ALTER TABLE t RENAME TO t_a', 'there is already another table or index')
        self.db.execute('DROP INDEX t_a')
        self.fails('DROP INDEX t_a', 'no such index: t_a')
        self.db.execute('DROP INDEX IF EXISTS t_a')
        self.db.execute('CREATE TABLE t_a (x)')

    def test_unique_index_is_enforced_on_insert(self):
        self.db.execute('CREATE UNIQUE INDEX t_b ON t (b)')
        self.fails("INSERT INTO t VALUES (4, 'z', 10)", 'UNIQUE constraint failed: t.b')
        self.fails("INSERT INTO t VALUES (4, 'z', 30), (5, 'z', 30)", 'UNIQUE constraint failed: t.b')
        self.assertEqual(self.db.execute('SELECT count(*) FROM t').rows, [(3,)])
        self.db.execute("INSERT INTO t VALUES (4, 'z', 30)")
        self.fails("INSERT INTO t VALUES (5, 'z', 30)", 'UNIQUE constraint failed: t.b')
        # NULL never collides
        self.db.execute("INSERT INTO t VALUES (6, 'z', NULL)")

    def test_unique_index_is_enforced_on_update(self):
        self.db.execute('CREATE UNIQUE INDEX t_b ON t (b)')
        self.fails('UPDATE t SET b = 10 WHERE id = 2', 'UNIQUE constraint failed: t.b')
        self.assertEqual(self.db.execute('SELECT b FROM t WHERE id = 2').rows, [(20,)])
        self.db.execute('UPDATE t SET b = 11 WHERE id = 2')

    def test_unique_index_refused_when_rows_already_collide(self):
        self.fails('CREATE UNIQUE INDEX t_a ON t (a)', 'UNIQUE constraint failed: t.a')
        self.db.execute("INSERT INTO t VALUES (4, 'x', 99)")      # so no constraint was left behind

    def test_unique_on_two_columns(self):
        self.db.execute('CREATE UNIQUE INDEX t_ab ON t (a, b)')
        self.db.execute("INSERT INTO t VALUES (4, 'x', 20)")
        self.fails("INSERT INTO t VALUES (5, 'x', 10)", 'UNIQUE constraint failed: t.a, t.b')
        self.db.execute("INSERT INTO t VALUES (5, 'x', NULL)")    # (x, NULL) twice is allowed

    def test_drop_index_lifts_the_constraint(self):
        self.db.execute('CREATE UNIQUE INDEX t_b ON t (b)')
        self.db.execute("INSERT INTO t VALUES (4, 'z', 30)")
        self.db.execute('DROP INDEX t_b')
        self.db.execute("INSERT INTO t VALUES (5, 'z', 30)")

    def test_drop_table_drops_its_indexes(self):
        self.db.execute('CREATE INDEX t_a ON t (a)')
        self.db.execute('DROP TABLE t')
        self.fails('DROP INDEX t_a', 'no such index')

    def test_rename_keeps_the_constraint(self):
        self.db.execute('CREATE UNIQUE INDEX t_b ON t (b)')
        self.db.execute('ALTER TABLE t RENAME COLUMN b TO c')
        self.fails("INSERT INTO t VALUES (4, 'z', 10)", 'UNIQUE constraint failed: t.c')
        self.db.execute('ALTER TABLE t RENAME TO u')
        self.fails("INSERT INTO u VALUES (4, 'z', 10)", 'UNIQUE constraint failed: u.c')

    def test_rollback_undoes_create_and_drop(self):
        self.db.execute('CREATE UNIQUE INDEX t_b ON t (b)')
        self.db.execute('BEGIN')
        self.db.execute('DROP INDEX t_b')
        self.db.execute('CREATE INDEX t_a ON t (a)')
        self.db.execute('ROLLBACK')
        self.fails('DROP INDEX t_a', 'no such index')
        self.fails("INSERT INTO t VALUES (4, 'z', 10)", 'UNIQUE constraint failed: t.b')


class IndexInStorageTest(unittest.TestCase):
    """Since 27 Nov (tk_8f86616fff04) CREATE INDEX is a B-tree in storage: in the file,
    and used by SELECT. The two pins that said otherwise were turned around here."""

    def test_create_index_goes_to_storage(self):
        db = hollow.connect()
        db.execute('CREATE TABLE t (a INTEGER)')
        db.execute('CREATE INDEX t_a ON t (a)')
        self.assertEqual(db.storage.indexes(), {'t_a': ('t_a', 't', ['a'], False, [None])})
        db.execute('DROP INDEX t_a')
        self.assertEqual(db.storage.indexes(), {})

    def test_a_reopened_file_remembers_its_indexes(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'x.db')
            db = hollow.connect(path)
            db.execute('CREATE TABLE t (a INTEGER, b TEXT, PRIMARY KEY (a, b))')
            db.execute('CREATE UNIQUE INDEX t_a ON t (a)')
            db.execute("INSERT INTO t VALUES (1, 'x')")
            db.close()
            db = hollow.connect(path)
            with self.assertRaises(HollowError) as cm:
                db.execute("INSERT INTO t VALUES (1, 'y')")
            self.assertIn('UNIQUE constraint failed: t.a', str(cm.exception))
            self.assertEqual(sorted(db.storage.indexes()), ['sqlite_autoindex_t_1', 't_a'])
            self.assertEqual(db.execute('SELECT count(*) FROM t').rows, [(1,)])
            db.close()

    def test_rename_on_disk_keeps_the_index(self):
        # HeapStorage has no alter_table yet: the executor rebuilds the table, then its indexes
        with tempfile.TemporaryDirectory() as d:
            db = hollow.connect(os.path.join(d, 'x.db'))
            db.execute('CREATE TABLE t (a INTEGER, b INTEGER)')
            db.execute('CREATE UNIQUE INDEX t_b ON t (b)')
            db.execute('INSERT INTO t VALUES (1, 10)')
            db.execute('ALTER TABLE t RENAME COLUMN b TO c')
            db.execute('ALTER TABLE t RENAME TO u')
            self.assertEqual(db.storage.indexes(), {'t_b': ('t_b', 'u', ['c'], True, [None])})
            self.assertEqual(db.execute('SELECT a FROM u WHERE c = 10').rows, [(1,)])
            with self.assertRaises(HollowError):
                db.execute('INSERT INTO u VALUES (2, 10)')
            db.close()


class Spy:
    """Wraps a storage; counts full scans and index lookups."""

    def __init__(self, inner):
        self.inner, self.scans, self.seeks = inner, [], []

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def scan(self, table):
        self.scans.append(table)
        return self.inner.scan(table)

    def seek(self, index, key):
        self.seeks.append((index, key))
        return self.inner.seek(index, key)

    def range(self, index, *a, **kw):
        self.seeks.append((index, a, kw))
        return self.inner.range(index, *a, **kw)


class PlannerTest(unittest.TestCase):
    """SELECT reads through an index when one fits, and only then. The answers are
    compared with SQLite in tests/corpus/26_index_lookups.sql."""

    def setUp(self):
        from hollow.executor import Database
        from hollow.storage.memory import MemoryStorage
        self.spy = Spy(MemoryStorage())
        self.db = Database(self.spy)
        self.db.execute('CREATE TABLE t (id INTEGER, a TEXT, b INTEGER)')
        self.db.execute("INSERT INTO t VALUES (1, 'x', 10), (2, 'y', 20), (3, 'x', NULL), (4, '10', 10)")
        self.db.execute('CREATE INDEX t_b ON t (b)')
        self.db.execute('CREATE INDEX t_a ON t (a)')

    def q(self, sql):
        self.spy.scans.clear()
        self.spy.seeks.clear()
        return self.db.execute(sql).rows

    def test_equality_uses_the_index_and_no_scan(self):
        self.assertEqual(self.q('SELECT id FROM t WHERE b = 10'), [(1,), (4,)])
        self.assertEqual(self.spy.scans, [])
        self.assertEqual(self.spy.seeks, [('t_b', (10,))])

    def test_the_value_sought_takes_the_column_affinity(self):
        self.assertEqual(self.q("SELECT id FROM t WHERE b = '10'"), [(1,), (4,)])
        self.assertEqual(self.spy.seeks, [('t_b', (10,))])
        self.assertEqual(self.q('SELECT id FROM t WHERE a = 10'), [(4,)])
        self.assertEqual(self.spy.seeks, [('t_a', ('10',))])

    def test_rest_of_where_is_still_checked(self):
        self.assertEqual(self.q("SELECT id FROM t WHERE b = 10 AND a = 'x'"), [(1,)])
        self.assertEqual(self.spy.scans, [])

    def test_range_and_reversed_operands(self):
        self.assertEqual(self.q('SELECT id FROM t WHERE b > 10'), [(2,)])
        self.assertEqual(self.q('SELECT id FROM t WHERE 15 > b'), [(1,), (4,)])
        self.assertEqual(self.spy.scans, [])

    def test_no_index_no_seek(self):
        self.assertEqual(self.q('SELECT b FROM t WHERE id = 2'), [(20,)])
        self.assertEqual(self.spy.seeks, [])
        self.assertEqual(self.spy.scans, ['t'])
        self.q('SELECT id FROM t WHERE b = 10 OR id = 2')
        self.assertEqual(self.spy.seeks, [])

    def test_null_finds_nothing(self):
        self.assertEqual(self.q('SELECT id FROM t WHERE b = NULL'), [])

    def test_join_reads_the_inner_table_through_its_index(self):
        self.db.execute('CREATE TABLE s (b INTEGER, label TEXT)')
        self.db.execute("INSERT INTO s VALUES (10, 'ten'), (30, 'thirty')")
        rows = self.q('SELECT s.label, t.id FROM s JOIN t ON t.b = s.b')
        self.assertEqual(sorted(rows), [('ten', 1), ('ten', 4)])
        self.assertEqual(self.spy.scans, ['s'])        # t is never scanned
        rows = self.q('SELECT s.label, t.id FROM s LEFT JOIN t ON t.b = s.b')
        self.assertEqual(sorted(rows, key=repr), sorted([('ten', 1), ('ten', 4), ('thirty', None)], key=repr))

    def test_text_column_against_integer_column_is_not_seeked(self):
        # t.a = s.b converts the values of t.a ('10' -> 10): an index on a cannot answer it
        self.db.execute('CREATE TABLE s (b INTEGER)')
        self.db.execute('INSERT INTO s VALUES (10)')
        self.assertEqual(self.q('SELECT t.id FROM s JOIN t ON t.a = s.b'), [(4,)])
        self.assertIn('t', self.spy.scans)


class LookupOnDiskTest(unittest.TestCase):
    def test_lookup_reads_a_few_pages_once_the_table_is_open(self):
        # 20,000 rows on disk. The first statement after opening still loads the rowid map
        # of the table (every heap page once: tk_80d20d1d4992, Boris); after that a lookup
        # through the index reads a handful of pages, where a scan would read them all.
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'x.db')
            db = hollow.connect(path)
            db.execute('CREATE TABLE t (id INTEGER, v TEXT)')
            db.execute('BEGIN')
            for n in range(20000):
                db.execute("INSERT INTO t VALUES (%d, 'row %d')" % (n, n))
            db.execute('COMMIT')
            db.execute('CREATE INDEX t_id ON t (id)')
            db.close()
            db = hollow.connect(path)
            db.execute('SELECT v FROM t WHERE id = 1')
            pager = db.storage.pager
            start = pager.disk_reads
            self.assertEqual(db.execute('SELECT v FROM t WHERE id = 12345').rows, [('row 12345',)])
            self.assertLess(pager.disk_reads - start, 10)
            db.close()


if __name__ == '__main__':
    unittest.main()
