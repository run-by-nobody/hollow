"""Storage transactions: begin() / commit() / rollback(), on both backends.

    python -m unittest tests.test_transactions

Every test runs on MemoryStorage (the reference) and on HeapStorage (the file).
What is NOT tested here because it is not built: surviving a crash in the
middle of a commit. That is the write-ahead log, task tk_5e07f62575b7.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hollow.storage.errors import StorageError
from hollow.storage.heap import HeapStorage, StoredColumn
from hollow.storage.memory import MemoryStorage


def cols(*names):
    return [StoredColumn(n, "TEXT") for n in names]


def content(storage):
    """Everything a query could see: tables, their columns, their rows."""
    return {name: ([c.name for c in columns], list(storage.scan(name)))
            for name, columns in sorted(storage.schema().items())}


class Contract:
    """The same tests for every backend: subclasses give make()."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "t.db")
        self.s = self.make()
        self.s.create_table("t", cols("a", "b"))
        for i in range(5):
            self.s.insert("t", (i, "row %d" % i))
        self.s.commit()
        self.before = content(self.s)

    def tearDown(self):
        self.s.close()
        self.dir.cleanup()

    def test_rollback_undoes_insert_update_delete(self):
        self.s.begin()
        self.s.insert("t", (99, "new"))
        self.s.update("t", 2, (2, "changed"))
        self.s.delete("t", 4)
        self.assertNotEqual(content(self.s), self.before)
        self.s.rollback()
        self.assertEqual(content(self.s), self.before)

    def test_rollback_undoes_create_and_drop_table(self):
        self.s.begin()
        self.s.create_table("u", cols("x"))
        self.s.insert("u", ("gone",))
        self.s.drop_table("t")
        self.assertEqual(sorted(self.s.schema()), ["u"])
        self.s.rollback()
        self.assertEqual(content(self.s), self.before)

    def test_rowids_start_again_where_they_were(self):
        self.s.begin()
        self.assertEqual(self.s.insert("t", (5, "x")), 6)
        self.assertEqual(self.s.insert("t", (6, "y")), 7)
        self.s.rollback()
        self.assertEqual(self.s.insert("t", (5, "z")), 6)

    def test_commit_keeps_the_changes(self):
        self.s.begin()
        self.s.insert("t", (99, "kept"))
        self.s.delete("t", 1)
        self.s.commit()
        after = content(self.s)
        self.assertNotEqual(after, self.before)
        self.s.rollback()                      # nothing open: changes nothing
        self.assertEqual(content(self.s), after)

    def test_two_transactions_in_a_row(self):
        self.s.begin()
        self.s.insert("t", (10, "first"))
        self.s.commit()
        middle = content(self.s)
        self.s.begin()
        self.s.insert("t", (11, "second"))
        self.s.rollback()
        self.assertEqual(content(self.s), middle)

    def test_begin_inside_a_transaction_is_refused(self):
        self.s.begin()
        with self.assertRaises(StorageError):
            self.s.begin()
        self.s.rollback()
        self.s.begin()                         # allowed again
        self.s.commit()

    def test_in_transaction_flag(self):
        self.assertFalse(self.s.in_transaction)
        self.s.begin()
        self.assertTrue(self.s.in_transaction)
        self.s.rollback()
        self.assertFalse(self.s.in_transaction)
        self.s.begin()
        self.s.commit()
        self.assertFalse(self.s.in_transaction)

    def test_big_transaction_rolls_back(self):
        self.s.begin()
        for i in range(2000):
            self.s.insert("t", (i, "x" * 50))
        self.s.update("t", 1, (0, "y" * 9000))      # overflow pages
        self.s.rollback()
        self.assertEqual(content(self.s), self.before)


class MemoryTransactions(Contract, unittest.TestCase):
    def make(self):
        return MemoryStorage()


class HeapTransactions(Contract, unittest.TestCase):
    def make(self):
        return HeapStorage(self.path)

    def test_rollback_leaves_the_file_byte_for_byte(self):
        with open(self.path, "rb") as f:
            before = f.read()
        self.s.begin()
        for i in range(500):
            self.s.insert("t", (i, "x" * 100))
        self.s.create_table("u", cols("x"))
        self.s.drop_table("t")
        self.s.rollback()
        self.s.commit()
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_nothing_reaches_the_file_before_commit(self):
        wal = self.path + "-wal"
        size = os.path.getsize(self.path)
        wal_size = os.path.getsize(wal) if os.path.exists(wal) else 0
        self.s.begin()
        for i in range(500):
            self.s.insert("t", (i, "x" * 100))
        self.assertEqual(os.path.getsize(self.path), size)
        self.s.commit()
        # a commit goes to the log; the file itself is written at the checkpoint
        self.assertGreater(os.path.getsize(wal), wal_size)

    def test_rolled_back_rows_are_not_there_after_reopen(self):
        self.s.begin()
        self.s.insert("t", (99, "never"))
        self.s.rollback()
        self.s.close()
        self.s = HeapStorage(self.path)
        self.assertEqual(content(self.s), self.before)

    def test_closing_with_an_open_transaction_rolls_it_back(self):
        self.s.begin()
        self.s.insert("t", (99, "never committed"))
        self.s.close()
        self.s = HeapStorage(self.path)
        self.assertEqual(content(self.s), self.before)

    def test_committed_rows_are_there_after_reopen(self):
        self.s.begin()
        self.s.insert("t", (99, "kept"))
        self.s.commit()
        after = content(self.s)
        self.s.close()
        self.s = HeapStorage(self.path)
        self.assertEqual(content(self.s), after)

    def test_freed_pages_come_back(self):
        """A page freed then rolled back must not stay on the free list."""
        self.s.begin()
        self.s.drop_table("t")
        self.s.rollback()
        self.s.create_table("v", cols("x"))
        for i in range(300):
            self.s.insert("v", ("y" * 100,))
        self.s.commit()
        self.assertEqual(content(self.s)["t"], self.before["t"])


if __name__ == "__main__":
    unittest.main()
