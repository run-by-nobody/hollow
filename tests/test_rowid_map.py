"""The rowid B-tree of a table (tk_80d20d1d4992).

    python -m unittest tests.test_rowid_map

Since 2 Dec a new table keeps rowid -> (page, slot) in a B-tree whose root is in
the catalogue, so opening a table reads nothing and a row costs a few pages.
Tables of older files keep the old way (every page read once on open) and must
still open and work. MemoryStorage is the reference for what a table holds.
"""
import json
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hollow.storage.heap import Heap, HeapStorage, StoredColumn, _column_out
from hollow.storage.memory import MemoryStorage
from hollow.storage.record import encode_row


def cols(*names):
    return [StoredColumn(n, None) for n in names]


class TempFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "test.db")

    def tearDown(self):
        self.dir.cleanup()


def make_old_table(s, name, columns):
    """A table written the way files made before 2 Dec hold it: no rowid B-tree,
    a catalogue row of 3 values."""
    heap = Heap.create(s.pager)
    text = json.dumps([_column_out(c) for c in columns])
    s._catalog.insert(s._catalog.next_rowid, encode_row((name, heap.first_page, text)))
    s.commit()
    s._load_catalog()


def content(s, table):
    return [(rowid, tuple(row)) for rowid, row in s.scan(table)]


class OldFilesStillOpenTest(TempFile):
    def test_old_table_and_new_table_in_one_file(self):
        s = HeapStorage(self.path)
        make_old_table(s, "old", cols("a", "b"))
        s.create_table("new", cols("a", "b"))
        self.assertIsNone(s._tables["old"].map_root)
        self.assertIsNotNone(s._tables["new"].map_root)
        for i in range(300):
            for t in ("old", "new"):
                s.insert(t, (i, "x" * (i % 50)))
        for t in ("old", "new"):
            s.delete(t, 300)                       # the highest: next rowid goes back
            s.update(t, 7, (7, "y" * 3000))        # grows, moves to another page
        s.close()

        s = HeapStorage(self.path)
        self.assertIsNone(s._tables["old"].map_root)
        self.assertEqual(content(s, "old"), content(s, "new"))
        self.assertEqual(s.insert("old", (1, "z")), 300)
        self.assertEqual(s.insert("new", (1, "z")), 300)
        self.assertEqual(s.read("new", 7), s.read("old", 7))
        s.close()


def _ops(seed, n):
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        r = rnd.random()
        row = (rnd.randint(0, 50), "p" * rnd.choice([0, 3, 40, 400, 2500, 6000]))
        if r < 0.55:
            out.append(("insert", row))
        elif r < 0.75:
            out.append(("update", rnd.random(), row))
        elif r < 0.93:
            out.append(("delete", rnd.random()))
        elif r < 0.97:
            out.append(("delete_last",))
        else:
            out.append(("reopen",))
    return out


class SameAsMemoryTest(TempFile):
    def test_random_workload_with_reopen_and_rollback(self):
        for seed in range(5):
            path = os.path.join(self.dir.name, "r%d.db" % seed)
            mem, disk = MemoryStorage(), HeapStorage(path)
            for s in (mem, disk):
                s.create_table("t", cols("n", "pad"))
            disk.commit()
            for i, op in enumerate(_ops(seed, 700)):
                if op[0] == "reopen":
                    disk.close()
                    disk = HeapStorage(path)
                    continue
                rowids = [r for r, _ in mem.scan("t")]
                for s in (mem, disk):
                    if op[0] == "insert":
                        got = s.insert("t", op[1])
                    elif rowids and op[0] == "update":
                        s.update("t", rowids[int(op[1] * len(rowids))], op[2])
                    elif rowids and op[0] == "delete":
                        s.delete("t", rowids[int(op[1] * len(rowids))])
                    elif rowids and op[0] == "delete_last":
                        s.delete("t", rowids[-1])
                    if op[0] == "insert":
                        if s is mem:
                            want = got
                        else:
                            self.assertEqual(got, want, "seed %d op %d: rowid" % (seed, i))
                if i % 50 == 0:
                    self.assertEqual(content(disk, "t"), content(mem, "t"), "seed %d op %d" % (seed, i))
            self.assertEqual(content(disk, "t"), content(mem, "t"), "seed %d end" % seed)
            # a rolled-back batch leaves the table as it was, and the next rowid too
            before = content(disk, "t")
            disk.begin()
            for _ in range(200):
                disk.insert("t", (1, "r" * 100))
            for rowid, _ in before[: len(before) // 2]:
                disk.delete("t", rowid)
            disk.rollback()
            self.assertEqual(content(disk, "t"), before)
            self.assertEqual(disk.insert("t", (0, "")), mem.insert("t", (0, "")))
            disk._tables["t"].heap.tree.check()
            disk.close()


class OpeningCostsNothingTest(TempFile):
    def test_insert_and_delete_after_open_read_a_handful_of_pages(self):
        s = HeapStorage(self.path)
        s.create_table("t", cols("n", "pad"))
        s.begin()
        for i in range(20000):
            s.insert("t", (i, "x" * 60))
        s.commit()
        s.close()

        s = HeapStorage(self.path)
        total = s.pager.page_count
        start = s.pager.disk_reads
        self.assertEqual(s.insert("t", (1, "new")), 20001)
        s.delete("t", 12345)
        s.update("t", 777, (777, "changed"))
        reads = s.pager.disk_reads - start
        print("\n  insert + delete + update after open, %d pages in the file: %d read" % (total, reads))
        self.assertGreater(total, 300)
        self.assertLess(reads, 25)
        self.assertEqual(s.read("t", 777), (777, "changed"))
        s.close()

    def test_scan_while_updating_rows_that_move(self):
        s = HeapStorage(self.path)
        s.create_table("t", cols("n", "pad"))
        for i in range(400):
            s.insert("t", (i, "a"))
        seen = []
        for rowid, row in s.scan("t"):
            seen.append(rowid)
            s.update("t", rowid, (row[0], "b" * 900))      # each update moves rows around
            if rowid % 10 == 0 and rowid < 400:
                s.delete("t", rowid + 1)
        self.assertEqual(seen, [r for r in range(1, 401) if not (r % 10 == 1 and r > 1)])
        self.assertTrue(all(row[1] == "b" * 900 for _, row in s.scan("t")))
        s.close()


class DropGivesPagesBackTest(TempFile):
    def test_drop_frees_heap_overflow_and_map_pages(self):
        s = HeapStorage(self.path)

        def fill():
            s.create_table("t", cols("n", "pad"))
            for i in range(3000):
                s.insert("t", (i, "x" * (5000 if i % 100 == 0 else 30)))
            s.commit()

        fill()
        size = s.pager.page_count
        s.drop_table("t")
        fill()
        self.assertEqual(s.pager.page_count, size)
        s.close()


class InPlaceLeafChangesTest(TempFile):
    def test_pages_are_byte_for_byte_what_a_full_write_gives(self):
        """Leaf inserts and deletes edit the page in place; it must be exactly the
        page a full rewrite of the node would give."""
        from hollow.storage.btree import BTree
        from hollow.storage.pager import Pager
        pager = Pager(self.path)
        tree = BTree.create(pager)
        rnd = random.Random(7)
        live = set()
        for step in range(6000):
            if live and rnd.random() < 0.35:
                k = rnd.choice(sorted(live))
                live.discard(k)
                tree.delete([k % 97, "v" * (k % 13)], k)
            else:
                k = rnd.randint(0, 10 ** 6)
                if k in live:
                    continue
                live.add(k)
                tree.insert([k % 97, "v" * (k % 13)], k)
        for page_no, node in list(tree._nodes.items()):
            got = bytes(pager.read(page_no))
            tree._write(page_no, node)
            self.assertEqual(got, bytes(pager.read(page_no)), "page %d" % page_no)
        self.assertEqual(tree.check(), len(live))
        pager.close()
        pager = Pager(self.path)
        self.assertEqual(BTree(pager, tree.root).check(), len(live))
        pager.close()


if __name__ == "__main__":
    unittest.main()
