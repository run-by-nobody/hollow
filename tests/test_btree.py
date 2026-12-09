"""Unit tests of hollow/storage/btree.py and the indexes of both storage backends.

    python -m unittest tests.test_btree

MemoryStorage answers an index query by sorting every row on each call: it is the
reference. HeapStorage must give the same rowids, in the same order, after any mix
of insert, update, delete, rollback and reopen.
"""
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hollow.storage.btree import BTree, sort_key
from hollow.storage.errors import StorageError
from hollow.storage.heap import HeapStorage, StoredColumn
from hollow.storage.memory import MemoryStorage
from hollow.storage.pager import Pager


def cols(*names):
    return [StoredColumn(n, None) for n in names]


class TempFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "test.db")

    def tearDown(self):
        self.dir.cleanup()


class SortKeyTest(unittest.TestCase):
    def test_sqlite_order(self):
        values = [b"\x00", "b", "a", 2.5, 2, -1, None, b"", "", 10 ** 30]
        ordered = sorted(values, key=sort_key)
        self.assertEqual(ordered, [None, -1, 2, 2.5, 10 ** 30, "", "a", "b", b"", b"\x00"])

    def test_integer_equals_real(self):
        self.assertEqual(sort_key(1), sort_key(1.0))
        self.assertNotEqual(sort_key(1), sort_key("1"))


class BTreeTest(TempFile):
    def test_ten_thousand_keys_survive_reopen(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        keys = list(range(10000))
        random.Random(1).shuffle(keys)
        for k in keys:
            tree.insert(["k%05d" % k], k + 1)
        self.assertEqual(tree.check(), 10000)
        root = tree.root
        pager.close()

        pager = Pager(self.path)
        tree = BTree(pager, root)
        self.assertEqual(tree.check(), 10000)
        self.assertGreater(len(tree.pages()), 50)          # it really is on many pages
        self.assertEqual(list(tree.seek(["k04242"])), [4243])
        self.assertEqual(list(tree.range(["k09997"])), [9998, 9999, 10000])
        self.assertEqual(list(tree.range(None, ["k00002"], high_open=True)), [1, 2])
        self.assertEqual(list(tree.seek(["nope"])), [])
        pager.close()

    def test_duplicates_come_back_by_rowid(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        for rowid in range(1, 3001):
            tree.insert([rowid % 3], rowid)       # 1000 entries per key, over many leaves
        tree.check()
        self.assertEqual(list(tree.seek([1])), list(range(1, 3001, 3)))
        self.assertEqual(list(tree.seek([0])), list(range(3, 3001, 3)))
        pager.close()

    def test_delete_everything_then_insert_again(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        for i in range(2000):
            tree.insert([i, "x" * 50], i)
        for i in range(0, 2000, 2):
            tree.delete([i, "x" * 50], i)
        self.assertEqual(tree.check(), 1000)
        self.assertEqual(list(tree.range([10], [16])), [11, 13, 15])
        for i in range(1, 2000, 2):
            tree.delete([i, "x" * 50], i)
        self.assertEqual(tree.check(), 0)
        self.assertEqual(list(tree.range()), [])
        tree.insert([5, "y"], 7)
        self.assertEqual(list(tree.seek([5])), [7])
        with self.assertRaises(StorageError):
            tree.delete([5, "y"], 8)
        pager.close()

    def test_prefix_and_open_bounds(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        rows = [(1, "a"), (1, "b"), (2, "a"), (2, None), (3, "c")]
        for rowid, key in enumerate(rows, 1):
            tree.insert(list(key), rowid)
        self.assertEqual(list(tree.seek([2])), [4, 3])          # NULL sorts first
        self.assertEqual(list(tree.seek([1, "b"])), [2])
        self.assertEqual(list(tree.range([1], [3], low_open=True, high_open=True)), [4, 3])
        self.assertEqual(list(tree.seek([2.0])), [4, 3])        # 2 = 2.0
        self.assertEqual(list(tree.seek(["2"])), [])            # no affinity in storage
        pager.close()

    def test_key_too_large_is_refused(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        with self.assertRaises(StorageError):
            tree.insert(["x" * 5000], 1)
        tree.insert(["x" * 900], 1)
        pager.close()

    def test_freed_pages_are_reused(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        for i in range(3000):
            tree.insert([i], i)
        before = pager.page_count
        tree.destroy()
        tree = BTree.create(pager)
        for i in range(3000):
            tree.insert([i], i)
        self.assertEqual(pager.page_count, before)
        pager.close()


def _ops(seed, n):
    """A random mix of statements on table t(a, b), as storage calls."""
    rnd = random.Random(seed)
    values = [None, 0, 1, 1.0, 2.5, -3, "", "a", "b", "abc", b"\x01", 10 ** 20]
    out = []
    for _ in range(n):
        r = rnd.random()
        row = (rnd.choice(values), rnd.choice(values), "pad" * rnd.randint(0, 30))
        if r < 0.6:
            out.append(("insert", row))
        elif r < 0.8:
            out.append(("update", rnd.random(), row))
        else:
            out.append(("delete", rnd.random()))
    return out


def _apply(storage, ops):
    for op in ops:
        rowids = [rowid for rowid, _ in storage.scan("t")]
        if op[0] == "insert":
            storage.insert("t", op[1])
        elif rowids and op[0] == "update":
            storage.update("t", rowids[int(op[1] * len(rowids))], op[2])
        elif rowids and op[0] == "delete":
            storage.delete("t", rowids[int(op[1] * len(rowids))])


QUERIES = [
    ("ia", (None,), (None,), False, False), ("ia", (1,), (1,), False, False),
    ("ia", ("a",), ("b",), False, False), ("ia", (0,), ("a",), True, True),
    ("iab", (1, "a"), (1, "a"), False, False), ("iab", (None,), (2.5,), False, True),
    ("ib", None, None, False, False), ("ib", (b"",), None, False, False),
    ("ia", None, (1.0,), False, False),
]


class SplitBetweenKeysTest(TempFile):
    def _leaves(self, tree):
        node = tree._node(tree.root)
        while not node.leaf:
            node = tree._node(node.children[0])
        out = [node]
        while node.link:
            node = tree._node(node.link)
            out.append(node)
        return out

    def test_the_rows_of_one_value_stay_on_one_leaf(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        for rowid in range(1, 6001):
            tree.insert(["v%03d" % (rowid % 300)], rowid)      # 300 values, 20 rows each
        self.assertEqual(tree.check(), 6000)
        leaves = self._leaves(tree)
        self.assertGreater(len(leaves), 10)
        for left, right in zip(leaves, leaves[1:]):
            if left.entries and right.entries:
                self.assertNotEqual(left.entries[-1][0][:-1], right.entries[0][0][:-1])
        pager.close()

    def test_a_value_larger_than_a_page_is_still_cut(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        for rowid in range(1, 2001):
            tree.insert(["same"], rowid)
        self.assertEqual(tree.check(), 2000)
        self.assertGreater(len(self._leaves(tree)), 3)
        self.assertEqual(list(tree.seek(["same"])), list(range(1, 2001)))
        pager.close()

    def test_lookups_from_the_last_leaf_give_the_same_rowids(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        rng = random.Random(7)
        want = {}
        for rowid in range(1, 5001):
            key = "k%04d" % rng.randrange(900)
            tree.insert([key], rowid)
            want.setdefault(key, []).append(rowid)
        keys = sorted(want)
        for key in keys + keys[::40] + rng.sample(keys, 200):   # in order, by jumps, at random
            self.assertEqual(list(tree.seek([key])), want[key])
        self.assertEqual(list(tree.seek(["k9999"])), [])
        for n, key in enumerate(rng.sample(keys, 100)):         # deletes and inserts in between
            tree.delete([key], want[key].pop())
            tree.insert([key], 9000 + n)
            want[key].append(9000 + n)
            self.assertEqual(list(tree.seek([key])), want[key])
        tree.check()
        pager.close()

    def test_fetching_rows_in_rowid_order_skips_the_walk(self):
        pager = Pager(self.path)
        tree = BTree.create(pager)
        for rowid in range(1, 20001):
            tree.insert([rowid], rowid * 3)
        walks = [0]
        inner = tree._node

        def counted(page_no):
            if page_no == tree.root:
                walks[0] += 1
            return inner(page_no)
        tree._node = counted
        for rowid in range(5000, 6000):
            self.assertEqual(list(tree.seek([rowid])), [rowid * 3])
        self.assertLess(walks[0], 40)           # about one walk per leaf, not one per row
        pager.close()


class SameAsMemoryTest(TempFile):
    def answers(self, s):
        return [s.range(ix, lo, hi, lo_open, hi_open) for ix, lo, hi, lo_open, hi_open in QUERIES]

    def setup(self, s, ops):
        s.create_table("t", cols("a", "B", "pad"))
        _apply(s, ops[:100])            # rows before the indexes exist
        s.create_index("ia", "t", ["a"])
        s.create_index("iab", "t", ["A", "b"])
        s.create_index("ib", "t", ["b"], unique=True)
        _apply(s, ops[100:])

    def test_random_workload_matches_reference(self):
        for seed in range(4):
            ops = _ops(seed, 800)
            mem = MemoryStorage()
            self.setup(mem, ops)
            path = os.path.join(self.dir.name, "w%d.db" % seed)
            heap = HeapStorage(path)
            self.setup(heap, ops)
            expected = self.answers(mem)
            self.assertEqual(self.answers(heap), expected, "seed %d" % seed)
            heap.close()
            heap = HeapStorage(path)                         # and after reopen
            self.assertEqual(heap.indexes(), mem.indexes())
            self.assertEqual(heap.indexes()["ib"], ("ib", "t", ["b"], True, [None]))   # + collations
            self.assertEqual(self.answers(heap), expected, "seed %d after reopen" % seed)
            for ix in ("ia", "iab", "ib"):
                heap._tree(heap._index(ix)).check()
            heap.close()

    def test_rollback_puts_the_index_back(self):
        for s in (MemoryStorage(), HeapStorage(self.path)):
            s.create_table("t", cols("a", "b", "pad"))
            for i in range(300):
                s.insert("t", (i % 7, str(i), ""))
            s.create_index("ia", "t", ["a"])
            s.commit()
            before = s.seek("ia", (3,))
            s.begin()
            for rowid in s.seek("ia", (3,)):
                s.delete("t", rowid)
            s.insert("t", (3, "new", ""))
            s.create_index("ib", "t", ["b"])
            self.assertEqual(len(s.seek("ia", (3,))), 1)
            s.rollback()
            self.assertEqual(s.seek("ia", (3,)), before)
            self.assertEqual(sorted(s.indexes()), ["ia"])
            s.close()

    def test_drop_table_drops_its_indexes_and_frees_pages(self):
        s = HeapStorage(self.path)
        s.create_table("t", cols("a", "b", "pad"))
        s.create_table("u", cols("a"))
        for i in range(2000):
            s.insert("t", (i, "x" * 20, ""))
        s.create_index("ia", "t", ["a"])
        s.create_index("ua", "u", ["a"])
        s.commit()
        pages = s.pager.page_count
        s.drop_table("t")
        self.assertEqual(sorted(s.indexes()), ["ua"])
        s.create_table("t", cols("a", "b", "pad"))
        for i in range(2000):
            s.insert("t", (i, "x" * 20, ""))
        s.create_index("ia", "t", ["a"])
        self.assertEqual(s.pager.page_count, pages)
        s.close()
        s = HeapStorage(self.path)
        self.assertEqual(sorted(s.indexes()), ["ia", "ua"])
        s.close()

    def test_errors(self):
        for s in (MemoryStorage(), HeapStorage(self.path)):
            s.create_table("t", cols("a"))
            s.create_index("ia", "t", ["a"])
            with self.assertRaises(StorageError):
                s.create_index("IA", "t", ["a"])
            with self.assertRaises(StorageError):
                s.create_index("ix", "t", ["nope"])
            with self.assertRaises(StorageError):
                s.create_index("t", "t", ["a"])
            with self.assertRaises(StorageError):
                s.seek("nope", (1,))
            with self.assertRaises(StorageError):
                s.drop_index("nope")
            s.drop_index("ia")
            self.assertEqual(s.indexes(), {})
            s.close()


class LookupDoesNotReadTheTableTest(TempFile):
    def test_seek_on_100k_rows_reads_a_handful_of_pages(self):
        s = HeapStorage(self.path)
        s.create_table("t", cols("k", "v"))
        s.begin()
        for i in range(100000):
            s.insert("t", ("key%06d" % ((i * 7919) % 100000), i))
        s.commit()
        s.create_index("ik", "t", ["k"])
        s.close()

        s = HeapStorage(self.path)
        total = s.pager.page_count
        start = s.pager.disk_reads
        rowids = s.seek("ik", ("key031337",))
        tree_reads = s.pager.disk_reads - start
        self.assertEqual(len(rowids), 1)
        self.assertLess(tree_reads, 6, "the index read %d pages" % tree_reads)
        self.assertGreater(total, 1000)
        # Reading the row it found: one descent of the rowid B-tree and one heap page,
        # not the whole table (tk_80d20d1d4992; it was ~940 pages before 2 Dec).
        row = s.read("t", rowids[0])
        self.assertEqual(row[0], "key031337")
        print("\n  seek + read on %d pages: %d pages read from disk"
              % (total, s.pager.disk_reads - start))
        self.assertLess(s.pager.disk_reads - start, 10)
        s.close()


if __name__ == "__main__":
    unittest.main()
