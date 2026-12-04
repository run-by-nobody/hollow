"""Crash tests: die in the middle of a commit, reopen, and look at the file.

    python -m unittest tests.test_crash -v

The one rule a commit must keep: after a crash at ANY point, the database
you reopen is exactly the state before the commit or exactly the state after
it. Never a mix, never a file that will not open.

How the crash is made
  CrashDisk stands between hollow/storage/ and the real file. It counts every
  write() the storage makes. At write number k it lets through only the first
  `keep` bytes of that write (0 = nothing, half = a torn page), then raises
  Crash; from then on the "process" is dead and nothing more reaches the file.
  The test then throws the storage object away WITHOUT close() (close would
  flush), reopens the file with a clean HeapStorage, and compares.

  This is the kind model: bytes that were written before the crash all
  survive, in order. A real disk may also lose or reorder writes that were not
  fsynced; that model comes with the write-ahead log (it needs fsync points
  to mean anything).

  A second model, for the fsync itself: the crash happens INSIDE fsync number
  j, and every write made since the last finished fsync is lost (each file goes
  back to what it held at ITS last fsync: syncing the log does not sync the
  database file). A storage that reports a commit before its
  fsync, or that needs unsynced bytes to recover, fails here.

  KillTest does the same with a real child process ended by os._exit in the
  middle of the commit: no cleanup, no flush, no finally.

Contract for storage code: open files with the builtin open(), so the shim
sees every write. A module of hollow/storage/ that writes through os.write
would escape these tests.

Since tk_5e07f62575b7 (27 Nov) the Pager commits through hollow/storage/wal.py
and every sweep here must pass. The log is a sidecar "<file>-wal": copy_database
copies it with the file, as a real backup must.
"""
import importlib
import os
import pkgutil
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import hollow.storage as storage_package
from hollow.storage.heap import HeapStorage, StoredColumn

WAL_TASK = "tk_5e07f62575b7"


class Crash(BaseException):
    """The process died. BaseException: no `except Exception` may survive it."""


class _CrashFile:
    def __init__(self, disk, real):
        self._disk = disk
        self._real = real

    def write(self, data):
        disk = self._disk
        if disk.dead:
            raise Crash()
        disk.writes += 1
        if disk.crash_at is not None and disk.writes == disk.crash_at:
            keep = min(disk.keep, len(data))
            if keep:
                self._real.write(bytes(data[:keep]))
            self._real.flush()
            disk.dead = True
            if disk.kill:
                os._exit(9)
            raise Crash()
        n = self._real.write(data)
        self._real.flush()          # what was written is in the file: the kind model
        return n

    def close(self):
        self._real.close()

    def __getattr__(self, name):
        return getattr(self._real, name)


class _Os:
    """The os module as hollow/storage/ sees it: fsync goes through the disk."""

    def __init__(self, disk):
        self._disk = disk

    def fsync(self, fd):
        self._disk.fsync(fd)

    def __getattr__(self, name):
        return getattr(os, name)


class CrashDisk:
    """Counts the writes and fsyncs of hollow/storage/ and cuts the power at one."""

    def __init__(self, crash_at=None, keep=0, kill=False, crash_at_fsync=None):
        self.crash_at = crash_at
        self.crash_at_fsync = crash_at_fsync
        self.fsyncs = 0
        self._synced = {}           # path -> bytes on the platter (None: no file)
        self._paths = {}            # file descriptor -> path
        self.keep = keep
        self.kill = kill
        self.writes = 0
        self.dead = False
        self._files = []
        self._modules = []

    def open(self, path, mode="r", *args, **kwargs):
        real = open(path, mode, *args, **kwargs)
        if "b" not in mode:
            return real
        wrapped = _CrashFile(self, real)
        self._files.append(real)
        self._paths[real.fileno()] = path
        if self.crash_at_fsync is not None and path not in self._synced:
            self._synced[path] = self._bytes(path) if "w" not in mode else None
        return wrapped

    @staticmethod
    def _bytes(path):
        with open(path, "rb") as f:
            return f.read()

    def fsync(self, fd):
        if self.dead:
            raise Crash()
        self.fsyncs += 1
        if self.crash_at_fsync is not None and self.fsyncs == self.crash_at_fsync:
            self.dead = True
            for real in self._files:
                real.close()
            for path, data in self._synced.items():     # unsynced writes are lost
                if data is None:
                    os.remove(path)
                else:
                    with open(path, "wb") as f:
                        f.write(data)
            raise Crash()
        os.fsync(fd)
        if self.crash_at_fsync is not None:        # only THIS file reached the platter
            path = self._paths[fd]
            self._synced[path] = self._bytes(path)

    def __enter__(self):
        for info in pkgutil.iter_modules(storage_package.__path__):
            module = importlib.import_module("hollow.storage." + info.name)
            module.open = self.open
            if hasattr(module, "os"):
                module.os = _Os(self)
            self._modules.append(module)
        return self

    def __exit__(self, *exc):
        for module in self._modules:
            del module.open
            if hasattr(module, "os"):
                module.os = os
        for real in self._files:        # drop the handles, write nothing more
            try:
                real.close()
            except Exception:
                pass
        return False


# -- the scenario ---------------------------------------------------------
def cols(*names):
    return [StoredColumn(n, "TEXT") for n in names]


def content(storage):
    return {name: ([c.name for c in columns], list(storage.scan(name)))
            for name, columns in sorted(storage.schema().items())}


def build_base(path):
    """A small committed database: the state BEFORE."""
    s = HeapStorage(path)
    s.create_table("t", cols("a", "b"))
    for i in range(40):
        s.insert("t", (i, "row %d" % i))
    s.create_table("gone", cols("x"))
    s.insert("gone", ("dropped by the transaction",))
    s.commit()
    before = content(s)
    s.close()
    return before


def transaction(s):
    """One commit that touches everything: old pages, new pages, the free list,
    an overflow chain, the catalogue and the header."""
    s.begin()
    for i in range(300):                         # grows the heap of t by several pages
        s.insert("t", (1000 + i, "new row %d " % i + "x" * 40))
    s.update("t", 3, (3, "changed"))
    s.delete("t", 7)
    s.insert("t", (5000, "big " + "y" * 9000))   # an overflow chain
    s.drop_table("gone")                         # pages to the free list, catalogue row removed
    s.create_table("u", cols("k", "v"))
    for i in range(20):
        s.insert("u", (i, "u%d" % i))
    s.commit()


def look(path):
    """What a clean process sees in the file: ('ok', content) or ('broken', why)."""
    try:
        s = HeapStorage(path)
        try:
            return "ok", content(s)
        finally:
            try:
                s.close()
            except Exception:
                pass
    except Exception as exc:                     # any error on reopen is a lost database
        return "broken", "%s: %s" % (type(exc).__name__, exc)


def copy_database(src_dir, dst_dir):
    for name in os.listdir(src_dir):             # the file and any sidecar (a log)
        shutil.copy(os.path.join(src_dir, name), os.path.join(dst_dir, name))


class CrashSweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base_dir = os.path.join(cls.tmp.name, "base")
        os.mkdir(cls.base_dir)
        cls.before = build_base(os.path.join(cls.base_dir, "t.db"))
        # a clean run: the state AFTER, and how many writes the commit makes
        clean_dir = os.path.join(cls.tmp.name, "clean")
        os.mkdir(clean_dir)
        copy_database(cls.base_dir, clean_dir)
        with CrashDisk() as disk:
            s = HeapStorage(os.path.join(clean_dir, "t.db"))
            opened = disk.writes
            disk.fsyncs = 0
            transaction(s)
            cls.first_write = opened + 1
            cls.last_write = disk.writes
            cls.fsyncs = disk.fsyncs
            s.close()
        kind, cls.after = look(os.path.join(clean_dir, "t.db"))
        assert kind == "ok" and cls.after != cls.before

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def crash(self, at, keep, at_fsync=None):
        work = tempfile.mkdtemp(dir=self.tmp.name)
        copy_database(self.base_dir, work)
        path = os.path.join(work, "t.db")
        with CrashDisk(crash_at=at, keep=keep, crash_at_fsync=at_fsync) as disk:
            try:
                transaction(HeapStorage(path))
            except Crash:
                pass
            self.assertTrue(disk.dead, "the crash point was never reached")
        kind, seen = look(path)
        shutil.rmtree(work, ignore_errors=True)
        if kind == "broken":
            return "broken"
        if seen == self.before:
            return "before"
        if seen == self.after:
            return "after"
        return "mix"

    def sweep(self, keep):
        outcome = {"before": 0, "after": 0, "mix": 0, "broken": 0}
        first_bad = None
        for at in range(self.first_write, self.last_write + 1):
            result = self.crash(at, keep)
            outcome[result] += 1
            if result in ("mix", "broken") and first_bad is None:
                first_bad = at
        points = self.last_write - self.first_write + 1
        bad = outcome["mix"] + outcome["broken"]
        sys.stderr.write("\n  %d crash points, %d bytes of the cut write kept: %s\n"
                         % (points, keep, outcome))
        self.assertEqual(bad, 0, "%d of %d crash points lose the database (first: write %s): %s"
                         % (bad, points, first_bad, outcome))

    def test_the_clean_commit_is_seen_after_reopen(self):
        self.assertIn("u", self.after)
        self.assertNotIn("gone", self.after)

    def test_crash_inside_fsync_loses_the_unsynced_writes(self):
        # With the log a commit makes 2 fsyncs (log, then file; emptying the log
        # is not synced, see Wal.reset): a crash inside the first loses the
        # commit, inside the second it is replayed on open.
        self.assertGreaterEqual(self.fsyncs, 1, "a commit that never fsyncs is not a commit")
        results = [self.crash(None, 0, at_fsync=j) for j in range(1, self.fsyncs + 1)]
        sys.stderr.write("\n  %d fsync(s) in the commit, crash inside each: %s\n"
                         % (self.fsyncs, results))
        self.assertEqual([r for r in results if r in ("mix", "broken")], [])

    def test_crash_between_two_writes(self):
        self.sweep(keep=0)

    def test_crash_in_the_middle_of_a_write(self):
        self.sweep(keep=2048)        # half a page: a torn page

    def test_crash_during_the_replay_itself(self):
        # Die in the commit after the log is whole, then die again at every
        # write of the recovery on the next open. A third, clean open must
        # still see the state after: replaying twice is harmless.
        # first_write is the WAL write; at first_write+1 and beyond the
        # commit is recoverable.  With a deferred checkpoint last_write can
        # equal first_write (only the WAL write happens during commit), so
        # we cap it to avoid crashing the WAL write itself.
        results = {}
        crash_points = sorted({self.first_write + 1,
                               max(self.first_write + 1, self.last_write)})
        for at in crash_points:
            work = tempfile.mkdtemp(dir=self.tmp.name)
            copy_database(self.base_dir, work)
            path = os.path.join(work, "t.db")
            with CrashDisk(crash_at=at, keep=0):
                try:
                    transaction(HeapStorage(path))
                except Crash:
                    pass
            saved = tempfile.mkdtemp(dir=self.tmp.name)
            copy_database(work, saved)
            k = 1
            while True:
                copy_database(saved, work)
                with CrashDisk(crash_at=k, keep=2048) as disk:
                    try:
                        HeapStorage(path)
                    except Crash:
                        pass
                    reached = disk.dead
                kind, seen = look(path)
                results[(at, k)] = "after" if kind == "ok" and seen == self.after else kind
                if not reached:
                    break
                k += 1
        sys.stderr.write("\n  %d (commit cut, replay cut) pairs: %s\n"
                         % (len(results), sorted(set(results.values()))))
        self.assertGreater(len(results), 4)
        self.assertEqual({k: v for k, v in results.items() if v != "after"}, {})

    def test_the_very_first_commit_of_a_new_file(self):
        # A new database is created and its first commit is cut at each write:
        # it must reopen (empty or whole), never refuse to open.
        bad = []
        k = 1
        while True:
            work = tempfile.mkdtemp(dir=self.tmp.name)
            path = os.path.join(work, "new.db")
            with CrashDisk(crash_at=k, keep=10) as disk:
                try:
                    s = HeapStorage(path)
                    s.create_table("t", cols("a"))
                    s.insert("t", ("one",))
                    s.commit()
                except Crash:
                    pass
                reached = disk.dead
            kind, seen = look(path)
            if kind != "ok" or seen not in ({}, {"t": (["a"], [(1, ("one",))])},
                                             {"t": (["a"], [])}):
                bad.append((k, kind, seen))
            if not reached:
                break
            k += 1
        sys.stderr.write("\n  first commit of a new file cut at %d writes, bad: %s\n" % (k - 1, bad))
        self.assertEqual(bad, [])


# -- a real process, really killed ----------------------------------------
CHILD = """
import sys
sys.path.insert(0, %r)
from tests.test_crash import CrashDisk, transaction
from hollow.storage.heap import HeapStorage
with CrashDisk(crash_at=int(sys.argv[2]), keep=int(sys.argv[3]), kill=True):
    transaction(HeapStorage(sys.argv[1]))
"""


class KillTest(CrashSweep):
    """The same rule, with a child process ended by os._exit(9) inside write k."""

    test_crash_between_two_writes = None
    test_crash_in_the_middle_of_a_write = None
    test_the_clean_commit_is_seen_after_reopen = None
    test_crash_inside_fsync_loses_the_unsynced_writes = None
    test_crash_during_the_replay_itself = None
    test_the_very_first_commit_of_a_new_file = None

    def kill(self, at, keep):
        work = tempfile.mkdtemp(dir=self.tmp.name)
        copy_database(self.base_dir, work)
        path = os.path.join(work, "t.db")
        done = subprocess.run([sys.executable, "-c", CHILD % ROOT, path, str(at), str(keep)],
                              capture_output=True, timeout=120)
        self.assertEqual(done.returncode, 9, done.stderr.decode(errors="replace")[-400:])
        kind, seen = look(path)
        shutil.rmtree(work, ignore_errors=True)
        if kind == "broken":
            return "broken"
        return "before" if seen == self.before else "after" if seen == self.after else "mix"

    def test_killed_process(self):
        span = self.last_write - self.first_write
        points = sorted({self.first_write + span * i // 5 for i in range(6)})
        results = [(at, self.kill(at, 2048)) for at in points]
        sys.stderr.write("\n  killed at writes %s\n" % results)
        bad = [r for r in results if r[1] in ("mix", "broken")]
        self.assertEqual(bad, [], "a killed commit lost the database: %s" % bad)


if __name__ == "__main__":
    unittest.main()
