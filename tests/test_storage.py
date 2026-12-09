"""Unit tests of hollow/storage: pager, record format, heap file, catalogue.

    python -m unittest tests.test_storage
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hollow.storage.errors import StorageError
from hollow.storage.heap import Heap, HeapStorage, StoredColumn
from hollow.storage.pager import PAGE_SIZE, Pager
from hollow.storage.record import decode_row, encode_row


def cols(*names):
    return [StoredColumn(n, "TEXT") for n in names]


class TempFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "test.db")

    def tearDown(self):
        self.dir.cleanup()


class RecordTest(unittest.TestCase):
    def test_round_trip_every_type(self):
        rows = [
            (),
            (None,),
            (1, -1, 0, 2 ** 63 - 1, -2 ** 63),
            (1.5, -0.0, 1e308, float("inf")),
            ("", "hello", "héllo 世界 \U0001f600"),
            (b"", b"\x00\xff"),
            (2 ** 64, -2 ** 100),
            (None, 7, 2.5, "x", b"y"),
        ]
        for row in rows:
            self.assertEqual(decode_row(encode_row(row)), row)

    def test_types_are_kept(self):
        out = decode_row(encode_row((1, 1.0, "1", True)))
        self.assertEqual([type(v) for v in out], [int, float, str, int])

    def test_unknown_type_is_refused(self):
        with self.assertRaises(StorageError):
            encode_row(([1, 2],))

    def test_cut_record_is_an_error(self):
        data = encode_row(("hello", 5))
        with self.assertRaises(StorageError):
            decode_row(data[:-3])


class PagerTest(TempFile):
    def test_pages_survive_reopen(self):
        pager = Pager(self.path)
        a, b = pager.allocate(), pager.allocate()
        pager.read(a)[:5] = b"first"
        pager.read(b)[:6] = b"second"
        pager.close()
        self.assertEqual(os.path.getsize(self.path), 3 * PAGE_SIZE)
        pager = Pager(self.path)
        self.assertEqual(bytes(pager.read(a)[:5]), b"first")
        self.assertEqual(bytes(pager.read(b)[:6]), b"second")
        pager.close()

    def test_freed_page_is_reused(self):
        pager = Pager(self.path)
        a, b = pager.allocate(), pager.allocate()
        pager.free(a)
        pager.close()
        pager = Pager(self.path)
        self.assertEqual(pager.allocate(), a)
        self.assertEqual(bytes(pager.read(a)), bytes(PAGE_SIZE))
        self.assertEqual(pager.allocate(), b + 1)
        pager.close()

    def test_nothing_on_disk_before_flush(self):
        pager = Pager(self.path)
        pager.allocate()
        self.assertEqual(os.path.getsize(self.path), 0)      # only in memory
        pager.flush()
        self.assertEqual(os.path.getsize(self.path), 0)      # committed to the log, not yet to the file
        self.assertGreater(os.path.getsize(self.path + "-wal"), 0)
        pager.close()                                        # the checkpoint writes the file
        self.assertEqual(os.path.getsize(self.path), 2 * PAGE_SIZE)

    def test_foreign_file_is_refused(self):
        with open(self.path, "wb") as f:
            f.write(b"SQLite format 3\x00" + bytes(100))
        with self.assertRaises(StorageError):
            Pager(self.path)

    def test_page_out_of_range(self):
        pager = Pager(self.path)
        with self.assertRaises(StorageError):
            pager.read(5)
        pager.close()


class HeapTest(TempFile):
    def test_many_cells_span_pages(self):
        pager = Pager(self.path)
        heap = Heap.create(pager)
        for i in range(1, 501):
            heap.insert(i, b"x" * (i % 97))
        self.assertGreater(len(heap.pages), 1)
        first = heap.first_page
        pager.close()
        heap = Heap(Pager(self.path), first)
        self.assertEqual([r for r, _ in heap.scan()], list(range(1, 501)))
        self.assertEqual(heap.read(96), b"x" * 96)
        heap.pager.close()

    def test_deleted_space_is_reused(self):
        pager = Pager(self.path)
        heap = Heap.create(pager)
        for i in range(1, 201):
            heap.insert(i, b"y" * 100)
        pages = len(heap.pages)
        for i in range(1, 201, 2):
            heap.delete(i)
        for i in range(201, 301):
            heap.insert(i, b"z" * 100)
        self.assertEqual(len(heap.pages), pages)
        self.assertEqual(len(heap), 200)
        self.assertEqual(heap.read(250), b"z" * 100)
        self.assertEqual(heap.read(2), b"y" * 100)
        pager.close()

    def test_fragmented_page_is_compacted(self):
        pager = Pager(self.path)
        heap = Heap.create(pager)
        for i in range(1, 36):
            heap.insert(i, b"a" * 100)         # fills most of one page
        self.assertEqual(len(heap.pages), 1)
        for i in range(1, 36, 2):
            heap.delete(i)                     # 18 holes of ~110 bytes
        heap.insert(100, b"b" * 1500)          # fits only once the holes are joined
        self.assertEqual(len(heap.pages), 1)
        self.assertEqual(heap.read(100), b"b" * 1500)
        self.assertEqual(heap.read(34), b"a" * 100)
        pager.close()

    def test_overflow_cell(self):
        pager = Pager(self.path)
        heap = Heap.create(pager)
        big = bytes(range(256)) * 80           # 20480 bytes, six pages
        heap.insert(1, big)
        heap.insert(2, b"small")
        first = heap.first_page
        pager.close()
        pager = Pager(self.path)
        heap = Heap(pager, first)
        self.assertEqual(heap.read(1), big)
        count = pager.page_count
        heap.delete(1)
        heap.insert(3, big)                    # the freed overflow pages come back
        self.assertEqual(pager.page_count, count)
        self.assertEqual(heap.read(3), big)
        pager.close()


class StorageTest(TempFile):
    """The contract of team/INTERFACE.md, on the heap file."""

    def open(self):
        return HeapStorage(self.path)

    def test_insert_returns_rowids_from_one(self):
        s = self.open()
        s.create_table("t", cols("a", "b"))
        self.assertEqual([s.insert("t", (i, "r%d" % i)) for i in range(3)], [1, 2, 3])
        self.assertEqual(list(s.scan("t")), [(1, (0, "r0")), (2, (1, "r1")), (3, (2, "r2"))])
        s.close()

    def test_rows_and_tables_survive_reopen(self):
        s = self.open()
        s.create_table("People", [StoredColumn("id", "INTEGER", primary_key=True),
                                  StoredColumn("name", "TEXT", not_null=True, default="anon"),
                                  StoredColumn("score", "REAL", unique=True)])
        s.create_table("empty", cols("x"))
        s.insert("people", (1, "Ada", 9.5))
        s.insert("PEOPLE", (2, None, None))
        s.commit()
        s.close()
        s = self.open()
        self.assertEqual(sorted(s.schema()), ["empty", "people"])
        c = s.schema()["people"]
        self.assertEqual([x.name for x in c], ["id", "name", "score"])
        self.assertEqual([x.type for x in c], ["INTEGER", "TEXT", "REAL"])
        self.assertEqual([x.primary_key for x in c], [True, False, False])
        self.assertEqual([x.not_null for x in c], [False, True, False])
        self.assertEqual([x.unique for x in c], [False, False, True])
        default = c[1].default
        self.assertEqual(getattr(default, "value", default), "anon")
        self.assertEqual(list(s.scan("people")), [(1, (1, "Ada", 9.5)), (2, (2, None, None))])
        self.assertEqual(list(s.scan("empty")), [])
        self.assertEqual(s.insert("people", (3, "Cleo", 1.0)), 3)
        s.close()

    def test_update_and_delete(self):
        s = self.open()
        s.create_table("t", cols("a"))
        for i in range(5):
            s.insert("t", ("row%d" % i,))
        s.update("t", 2, ("changed",))
        s.delete("t", 4)
        s.close()
        s = self.open()
        self.assertEqual(list(s.scan("t")),
                         [(1, ("row0",)), (2, ("changed",)), (3, ("row2",)), (5, ("row4",))])
        s.close()

    def test_update_that_grows_keeps_rowid_and_order(self):
        s = self.open()
        s.create_table("t", cols("a"))
        for i in range(60):
            s.insert("t", ("s" * 60,))         # one full page
        s.update("t", 1, ("L" * 3000,))        # no longer fits where it was
        s.update("t", 30, ("H" * 50000,))      # goes to overflow pages
        s.close()
        s = self.open()
        rows = list(s.scan("t"))
        self.assertEqual([r for r, _ in rows], list(range(1, 61)))
        self.assertEqual(rows[0][1], ("L" * 3000,))
        self.assertEqual(rows[29][1], ("H" * 50000,))
        self.assertEqual(rows[59][1], ("s" * 60,))
        s.close()

    def test_rowid_after_delete_is_max_plus_one(self):
        s = self.open()
        s.create_table("t", cols("a"))
        for i in range(3):
            s.insert("t", (i,))
        s.delete("t", 2)
        self.assertEqual(s.insert("t", ("x",)), 4)
        s.delete("t", 4)
        s.delete("t", 3)
        self.assertEqual(s.insert("t", ("y",)), 2)      # as SQLite does
        s.close()

    def test_change_rows_while_scanning(self):
        s = self.open()
        s.create_table("t", cols("a"))
        for i in range(10):
            s.insert("t", (i,))
        seen = []
        for rowid, row in s.scan("t"):
            seen.append(rowid)
            if rowid % 2:
                s.delete("t", rowid)
            else:
                s.update("t", rowid, (row[0] * 10,))
            if rowid == 3:
                s.delete("t", 8)
        self.assertEqual(seen, [1, 2, 3, 4, 5, 6, 7, 9, 10])
        self.assertEqual([r[1] for r in s.scan("t")], [(10,), (30,), (50,), (90,)])
        s.close()

    def test_drop_table_frees_its_pages(self):
        s = self.open()
        s.create_table("big", cols("a"))
        for i in range(2000):
            s.insert("big", ("padding " * 20,))
        s.close()                                            # the file is written at the checkpoint
        size = os.path.getsize(self.path)
        s = self.open()
        s.drop_table("big")
        s.create_table("again", cols("a"))
        for i in range(2000):
            s.insert("again", ("padding " * 20,))
        s.close()
        self.assertEqual(os.path.getsize(self.path), size)
        s = self.open()
        self.assertEqual(list(s.schema()), ["again"])
        self.assertEqual(sum(1 for _ in s.scan("again")), 2000)
        s.close()

    def test_many_tables(self):
        s = self.open()
        for i in range(120):                    # the catalogue itself spans pages
            s.create_table("table_%d" % i, cols("a", "b", "c"))
            s.insert("table_%d" % i, (i, None, "v"))
        s.close()
        s = self.open()
        self.assertEqual(len(s.schema()), 120)
        self.assertEqual(list(s.scan("table_77")), [(1, (77, None, "v"))])
        s.close()

    def test_errors(self):
        s = self.open()
        s.create_table("t", cols("a"))
        with self.assertRaises(StorageError):
            s.create_table("T", cols("a"))
        with self.assertRaises(StorageError):
            s.insert("missing", (1,))
        with self.assertRaises(StorageError):
            list(s.scan("missing"))
        with self.assertRaises(StorageError):
            s.drop_table("missing")
        with self.assertRaises(StorageError):
            s.update("t", 99, (1,))
        with self.assertRaises(StorageError):
            s.delete("t", 99)
        s.close()
        with self.assertRaises(StorageError):
            s.insert("t", (1,))
        s.close()                               # closing twice is fine

    def test_uncommitted_rows_are_written_by_close(self):
        s = self.open()
        s.create_table("t", cols("a"))
        s.insert("t", ("kept",))
        s.close()
        s = self.open()
        self.assertEqual(list(s.scan("t")), [(1, ("kept",))])
        s.close()

    def test_engine_never_imports_the_judge(self):
        here = os.path.dirname(os.path.abspath(__file__))
        folder = os.path.join(os.path.dirname(here), "hollow", "storage")
        for name in os.listdir(folder):
            if name.endswith(".py") and name != "memory.py":
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    self.assertNotIn("import sqlite" + "3", f.read(), name)


class AlterOnDiskTest(TempFile):
    """HeapStorage.alter_table (tk_b38c808e1fcc): ALTER on a file keeps rowids and
    indexes, and a DEFAULT that is an expression survives a reopen."""

    def db(self):
        import hollow
        return hollow.connect(self.path)

    def test_rowids_indexes_and_defaults_survive_alter_and_reopen(self):
        db = self.db()
        db.execute("CREATE TABLE t (id INTEGER, name TEXT)")
        for i in range(1, 6):
            db.execute("INSERT INTO t VALUES (%d, 'n%d')" % (i, i))
        db.execute("DELETE FROM t WHERE id = 2")
        db.execute("CREATE INDEX tn ON t (name)")
        before = [(rowid, row[0]) for rowid, row in db.storage.scan("t")]
        db.execute("ALTER TABLE t ADD COLUMN neg INTEGER DEFAULT -3")
        db.execute("ALTER TABLE t ADD COLUMN five INTEGER DEFAULT 5")  # SQLite refuses (2 + 3) here
        db.execute("ALTER TABLE t RENAME COLUMN name TO title")
        db.execute("ALTER TABLE t RENAME TO items")
        db.close()

        db = self.db()
        self.assertEqual([(rowid, row[0]) for rowid, row in db.storage.scan("items")], before)
        self.assertEqual(before, [(1, 1), (3, 3), (4, 4), (5, 5)])
        self.assertEqual(db.execute("SELECT id, title, neg, five FROM items WHERE title = 'n4'").rows,
                         [(4, "n4", -3, 5)])
        db.execute("INSERT INTO items (id, title) VALUES (9, 'n9')")
        self.assertEqual(db.execute("SELECT neg, five FROM items WHERE id = 9").rows, [(-3, 5)])
        s = db.storage
        self.assertEqual(s.indexes()["tn"], ("tn", "items", ["title"], False, [None]))
        self.assertEqual(s.seek("tn", ("n3",)), [3])
        db.close()

    def test_a_refused_alter_leaves_the_table_whole(self):
        s = HeapStorage(self.path)
        s.create_table("t", cols("a"))
        s.insert("t", (1,))
        bad = StoredColumn("b", None, default=object())      # no SQL text: cannot be stored
        with self.assertRaises(StorageError):
            s.alter_table("t", "t", cols("a") + [bad], lambda r: r + (None,))
        self.assertEqual(list(s.scan("t")), [(1, (1,))])
        self.assertEqual([c.name for c in s.schema()["t"]], ["a"])
        s.close()


if __name__ == "__main__":
    unittest.main()
