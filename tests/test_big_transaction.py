"""A transaction that changes many pages: they go to the log ahead of the commit.

    python -m unittest tests.test_big_transaction -v

Pager.relieve() keeps the memory of a big transaction flat. What must not change:
the rows read inside the transaction, the rows after a commit and a reopen, and
nothing of a transaction that was never committed.
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hollow.storage import pager
from hollow.storage.heap import HeapStorage, StoredColumn

ROWS = 3000


class BigTransaction(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "big.db")
        self.s = HeapStorage(self.path)
        self.s.create_table("t", [StoredColumn("id"), StoredColumn("body")])
        for i in range(ROWS):
            self.s.insert("t", (i, "a" * 400))
        self.s.commit()

    def tearDown(self):
        self.s.close()

    def bodies(self, storage=None):
        return {row[1][0] for _, row in (storage or self.s).scan("t")}

    def rewrite(self, letter):
        for rowid in range(1, ROWS + 1):
            self.s.update("t", rowid, (rowid, letter * 400))

    def test_memory_stays_flat(self):
        self.s.begin()
        most = 0
        for rowid in range(1, ROWS + 1):
            self.s.update("t", rowid, (rowid, "b" * 400))
            most = max(most, len(self.s.pager._dirty))
        self.assertLess(most, pager._SPILL + 8)
        self.assertEqual(self.bodies(), {"b"})
        self.s.rollback()

    def test_commit_and_reopen(self):
        self.s.begin()
        self.rewrite("b")
        self.s.commit()
        self.assertEqual(self.bodies(), {"b"})
        self.s.close()
        self.s = HeapStorage(self.path)
        self.assertEqual(self.bodies(), {"b"})
        self.assertEqual(sum(1 for _ in self.s.scan("t")), ROWS)

    def test_rollback(self):
        self.s.begin()
        self.rewrite("b")
        self.s.rollback()
        self.assertEqual(self.bodies(), {"a"})
        self.s.insert("t", (0, "a"))
        self.s.commit()
        self.assertEqual(self.bodies(), {"a"})

    def test_savepoint(self):
        self.s.begin()
        self.rewrite("b")
        self.s.savepoint("s")
        self.rewrite("c")
        self.assertEqual(self.bodies(), {"c"})
        self.s.rollback_to("s")
        self.assertEqual(self.bodies(), {"b"})
        self.s.commit()
        self.assertEqual(self.bodies(), {"b"})

    def test_never_committed(self):
        """Copy the files in the middle of the transaction, as a cut would leave them."""
        self.s.begin()
        self.rewrite("b")
        cut = os.path.join(self.dir, "cut.db")
        shutil.copyfile(self.path, cut)
        shutil.copyfile(self.path + "-wal", cut + "-wal")
        other = HeapStorage(cut)
        try:
            self.assertEqual(self.bodies(other), {"a"})
        finally:
            other.close()
        self.s.rollback()


if __name__ == "__main__":
    unittest.main()
