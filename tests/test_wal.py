"""The write-ahead log alone (hollow/storage/wal.py), before it is wired into the Pager.

    python -m unittest tests.test_wal -v

Two parts.
  WalFile    the log as a file: what recover() gives back when the file is cut at
             every length, when a bit rots, when an old log lies after a new one.
  Protocol   the four steps of a commit (log + fsync, pages, fsync, reset) on a
             bare file of pages, under the CrashDisk of tests/test_crash.py: a cut
             at every write, a torn write, a crash inside every fsync. After each,
             reopen = recover, and the pages must be all old or all new.
             Protocol is what pager.py has to do; when it does, tests/test_crash.py
             says the same thing about the real database.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hollow.storage.wal import HEADER_SIZE, Wal
from tests.test_crash import Crash, CrashDisk

PAGE = 64           # tiny pages: the cuts are cheap, the logic is the same
FRAME = 12 + PAGE


def page(fill):
    return bytes([fill]) * PAGE


class WalFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "t.db-wal")

    def tearDown(self):
        self.dir.cleanup()

    def recovered(self, path=None):
        wal = Wal(path or self.path, PAGE)
        try:
            return wal.recover()
        finally:
            wal.close()

    def two_commits(self):
        wal = Wal(self.path, PAGE)
        wal.append({0: page(1), 3: page(2), 4: page(3)}, 5)
        wal.append({0: page(4), 3: page(5), 5: page(6)}, 6)
        wal.close()
        self.first = ({0: page(1), 3: page(2), 4: page(3)}, 5)
        self.both = ({0: page(4), 3: page(5), 4: page(3), 5: page(6)}, 6)

    def test_an_empty_or_missing_log_replays_nothing(self):
        self.assertEqual(self.recovered(), ({}, None))

    def test_commits_come_back_latest_image_wins(self):
        self.two_commits()
        self.assertEqual(self.recovered(), self.both)

    def test_cut_at_every_length(self):
        """Truncate the log at each byte count: nothing, the first commit, or both."""
        self.two_commits()
        with open(self.path, "rb") as f:
            whole = f.read()
        self.assertEqual(len(whole), HEADER_SIZE + 6 * FRAME)
        end_first = HEADER_SIZE + 3 * FRAME
        seen = {"nothing": 0, "first": 0, "both": 0}
        cut_path = os.path.join(self.dir.name, "cut-wal")
        for size in range(len(whole) + 1):
            with open(cut_path, "wb") as f:
                f.write(whole[:size])
            got = self.recovered(cut_path)
            if size < end_first:
                want, name = ({}, None), "nothing"
            elif size < len(whole):
                want, name = self.first, "first"
            else:
                want, name = self.both, "both"
            self.assertEqual(got, want, "log cut at %d bytes of %d" % (size, len(whole)))
            seen[name] += 1
        sys.stderr.write("\n  log cut at %d lengths: %s\n" % (len(whole) + 1, seen))

    def test_one_flipped_bit_ends_the_log_there(self):
        self.two_commits()
        with open(self.path, "rb") as f:
            whole = bytearray(f.read())
        spots = range(HEADER_SIZE, len(whole), 7)
        for spot in spots:
            rotten = bytearray(whole)
            rotten[spot] ^= 0x10
            with open(self.path, "wb") as f:
                f.write(rotten)
            want = ({}, None) if spot < HEADER_SIZE + 3 * FRAME else self.first
            self.assertEqual(self.recovered(), want, "bit flipped at byte %d" % spot)

    def test_frames_of_an_older_log_are_not_replayed(self):
        """reset() then a shorter commit: the old frames still lie behind it on disk."""
        self.two_commits()
        with open(self.path, "rb") as f:
            old = f.read()
        wal = Wal(self.path, PAGE)
        wal.recover()
        wal.reset()
        wal.append({1: page(9)}, 6)
        wal.close()
        with open(self.path, "rb") as f:
            new = f.read()
        with open(self.path, "wb") as f:          # the truncate "did not happen"
            f.write(new + old[len(new):])
        self.assertEqual(self.recovered(), ({1: page(9)}, 6))

    def test_append_after_a_torn_tail(self):
        self.two_commits()
        with open(self.path, "r+b") as f:
            f.truncate(HEADER_SIZE + 4 * FRAME + 100)     # the second commit is cut
        wal = Wal(self.path, PAGE)
        self.assertEqual(wal.recover(), self.first)
        wal.append({7: page(7)}, 8)
        wal.close()
        pages, count = self.recovered()
        self.assertEqual((pages[7], pages[3], count), (page(7), page(2), 8))


# -- the protocol, on a bare file of pages --------------------------------
class Pages:
    """The smallest thing that commits through a log. This is the shape pager.py takes."""

    def __init__(self, path, opener, fsync):
        self.path, self._fsync = path, fsync
        self._file = opener(path, "r+b" if os.path.exists(path) else "w+b")
        self.wal = Wal(path + "-wal", PAGE)
        pages, _ = self.wal.recover()
        if pages:                                 # a commit was logged but maybe not applied
            self._apply(pages)

    def _apply(self, pages):
        for page_no in sorted(pages):             # step 2
            self._file.seek(page_no * PAGE)
            self._file.write(pages[page_no])
        self._file.flush()
        self._fsync(self._file.fileno())          # step 3
        self.wal.reset()                          # step 4

    def commit(self, pages, page_count):
        self.wal.append(pages, page_count)        # step 1: durable here
        self._apply(pages)

    def read_all(self):
        self._file.seek(0)
        return self._file.read()

    def close(self):
        self._file.close()
        self.wal.close()


OLD = {n: page(0x10 + n) for n in range(4)}
NEW = {0: page(0xA0), 2: page(0xA2), 4: page(0xA4), 5: page(0xA5)}      # grows the file by 2 pages
BEFORE = b"".join(OLD[n] for n in range(4))
AFTER = b"".join({**OLD, **NEW}[n] for n in range(6))


class Protocol(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "p.db")

    def tearDown(self):
        self.dir.cleanup()

    def fresh(self):
        for name in os.listdir(self.dir.name):
            os.remove(os.path.join(self.dir.name, name))
        store = Pages(self.path, open, os.fsync)
        store.commit(OLD, 4)
        store.close()

    def run_with(self, **crash):
        """One commit under a CrashDisk. Returns (what a clean reopen reads, did commit() return)."""
        self.fresh()
        returned = False
        with CrashDisk(**crash) as disk:
            try:
                store = Pages(self.path, disk.open, disk.fsync)
                store.commit(NEW, 6)
                returned = True
            except Crash:
                pass
            counts = disk.writes, disk.fsyncs
        store = Pages(self.path, open, os.fsync)          # reopen: recovery runs here
        try:
            return store.read_all(), returned, counts
        finally:
            store.close()

    def check(self, seen, returned, where):
        self.assertIn(seen, (BEFORE, AFTER), "a mix of old and new pages after %s" % where)
        if returned:
            self.assertEqual(seen, AFTER, "commit() returned, then the commit was lost: %s" % where)
        return "after" if seen == AFTER else "before"

    def test_the_commit_without_a_crash(self):
        seen, returned, (writes, fsyncs) = self.run_with()
        self.assertEqual((seen, returned), (AFTER, True))
        self.writes, self.fsyncs = writes, fsyncs

    def test_cut_at_every_write_whole_and_torn(self):
        _, _, (writes, _) = self.run_with()
        seen_at = {"before": 0, "after": 0}
        points = 0
        for at in range(1, writes + 1):
            for keep in (0, 1, 13, PAGE // 2, FRAME, FRAME + 5, 3 * FRAME + 7):
                seen, returned, _ = self.run_with(crash_at=at, keep=keep)
                seen_at[self.check(seen, returned, "write %d cut at %d bytes" % (at, keep))] += 1
                points += 1
        sys.stderr.write("\n  %d writes in a logged commit, %d cuts: %s\n" % (writes, points, seen_at))

    def test_crash_inside_every_fsync(self):
        _, _, (_, fsyncs) = self.run_with()
        results = []
        for at in range(1, fsyncs + 1):
            seen, returned, _ = self.run_with(crash_at_fsync=at)
            results.append(self.check(seen, returned, "fsync %d" % at))
        sys.stderr.write("\n  %d fsyncs in a logged commit, crash inside each: %s\n" % (fsyncs, results))
        self.assertEqual(results[0], "before")     # the log was not durable yet
        self.assertIn("after", results)            # once it is, the commit survives


if __name__ == "__main__":
    unittest.main()
