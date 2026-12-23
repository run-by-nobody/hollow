"""Pager: one file cut into fixed-size pages.

Page 0 is the file header. Every other page belongs to a heap, an overflow
chain, a B-tree, or the free list. Pages are cached in memory; nothing reaches
the disk before flush().

flush() goes through the write-ahead log (wal.py, the file "<path>-wal"): the
page images of the commit are appended to the log and fsynced. That is the ONE
fsync per commit. The pages stay in the log and in an in-memory map
(_wal_pages); a checkpoint writes them to the database file, fsyncs it, and
resets the log, but only when the log has grown past _WAL_CHECKPOINT frames or
the file is being closed. read() checks the in-memory map before going to disk,
so the file can be behind without anyone noticing.

Opening a file still replays a commit left in the log, so a crash at any point
leaves the state before or the state after, never a mix (tests/test_crash.py
cuts it at every write). The only change is WHEN the database file catches up:
not after every commit, but in batches. A crash between checkpoints loses no
committed data: recover() reads the WAL, not the file.

A transaction that changes many pages does not hold them all in memory: relieve()
sends them to the log ahead of the commit, as frames that no commit frame follows
yet, and remembers only where each image is (_spilled).
"""
import os
import struct

from .errors import StorageError
from .wal import Wal

PAGE_SIZE = 4096
MAGIC = b"HOLLOWDB"
FORMAT_VERSION = 1

# magic 8s | version H | page_size I | page_count I | free_head I | catalog_root I
_HEADER = struct.Struct(">8sHIIII")

PAGE_FREE = 0xFF  # first byte of a page on the free list

_WAL_CHECKPOINT = 1000  # checkpoint when the log passes this many frames
_SPILL = 256            # changed pages kept in memory before relieve() sends them to the log


class Pager:
    def __init__(self, path, page_size=PAGE_SIZE):
        self.path = path
        self._dirty = {}       # page number -> bytearray
        self._cache = {}       # page number -> bytearray (clean)
        self._wal_pages = {}   # page number -> bytes (committed, not yet on disk)
        self._spilled = {}     # page number -> offset in the log (changed, not committed)
        self._header_dirty = False
        self.disk_reads = 0    # pages read from the file since open (tests count them)
        self._file = open(path, "r+b" if os.path.exists(path) else "w+b")
        self._wal = None
        try:
            self._open_log(page_size)
        except BaseException:
            self._file.close()
            raise
        self._file.seek(0, 2)
        new = self._file.tell() == 0
        self._file.seek(0)
        if new:
            self.page_size = page_size
            self.page_count = 1
            self.free_head = 0
            self.catalog_root = 0
            self._header_dirty = True
            self.flush()
        else:
            raw = self._file.read(_HEADER.size)
            if len(raw) < _HEADER.size or raw[:8] != MAGIC:
                self._file.close()
                self._wal.close()
                raise StorageError("not a Hollow database file: %s" % path)
            (_, version, self.page_size, self.page_count,
             self.free_head, self.catalog_root) = _HEADER.unpack(raw)
            if version != FORMAT_VERSION:
                self._file.close()
                self._wal.close()
                raise StorageError("unsupported file format version %d" % version)

    def _open_log(self, page_size):
        """Open "<path>-wal" and finish a commit a crash left there.

        The page size of the log is the file's when its header is readable, else
        the one asked for (a database whose very first commit was cut)."""
        raw = self._file.read(_HEADER.size)
        if len(raw) == _HEADER.size and raw[:8] == MAGIC:
            page_size = _HEADER.unpack(raw)[2]
        self._wal = Wal(self.path + "-wal", page_size)
        pages, _ = self._wal.recover()
        if pages:
            self._write_in_place(pages)

    def _write_in_place(self, pages):
        """Steps 2 to 4 of a commit: pages into the file, fsync, empty the log."""
        for page_no in sorted(pages):
            self._file.seek(page_no * len(pages[page_no]))
            self._file.write(pages[page_no])
        self._file.flush()
        os.fsync(self._file.fileno())
        self._wal.reset()

    # -- header ---------------------------------------------------------
    def set_catalog_root(self, page_no):
        self.catalog_root = page_no
        self._header_dirty = True

    # -- pages ----------------------------------------------------------
    def read(self, page_no):
        """The page as a bytearray. Change it in place, then call mark_dirty."""
        if not 1 <= page_no < self.page_count:
            raise StorageError("page %d out of range" % page_no)
        page = self._dirty.get(page_no)
        if page is None:
            page = self._cache.get(page_no)
        if page is None:
            at = self._spilled.get(page_no)
            wp = self._wal.image(at) if at is not None else self._wal_pages.get(page_no)
            if wp is not None:
                page = bytearray(wp)
                self._cache[page_no] = page
            else:
                self._file.seek(page_no * self.page_size)
                page = bytearray(self._file.read(self.page_size))
                self.disk_reads += 1
                if len(page) < self.page_size:
                    page.extend(bytes(self.page_size - len(page)))
                self._cache[page_no] = page
        return page

    def mark_dirty(self, page_no):
        if page_no not in self._dirty:
            self._dirty[page_no] = self._cache.pop(page_no)

    def allocate(self):
        """A zeroed page: from the free list if there is one, else a new one."""
        if self.free_head:
            page_no = self.free_head
            page = self.read(page_no)
            self.free_head = struct.unpack_from(">I", page, 1)[0]
            page[:] = bytes(self.page_size)
        else:
            page_no = self.page_count
            self.page_count += 1
            self._cache[page_no] = bytearray(self.page_size)
        self._header_dirty = True
        self.mark_dirty(page_no)
        return page_no

    def free(self, page_no):
        page = self.read(page_no)
        page[:] = bytes(self.page_size)
        page[0] = PAGE_FREE
        struct.pack_into(">I", page, 1, self.free_head)
        self.free_head = page_no
        self._header_dirty = True
        self.mark_dirty(page_no)

    def relieve(self):
        """Send the changed pages to the log when there are many of them.

        Only between two row operations: nobody may be holding a page, because the
        bytearrays go away and the next read() builds new ones."""
        if len(self._dirty) < _SPILL:
            return
        self._spilled.update(self._wal.spill({n: bytes(p) for n, p in self._dirty.items()}))
        self._dirty = {}
        self._cache = {}

    # -- disk -----------------------------------------------------------
    def discard(self):
        """Forget every change since the last flush(): the committed state is the truth.

        The committed header may be in _wal_pages (not yet on disk), so we look
        there first."""
        self._dirty = {}
        for page_no in self._spilled:
            self._cache.pop(page_no, None)
        self._spilled = {}
        self._wal.unspill()
        if 0 in self._wal_pages:
            (_, _, _, self.page_count,
             self.free_head, self.catalog_root) = _HEADER.unpack_from(self._wal_pages[0], 0)
        else:
            self._file.seek(0)
            (_, _, _, self.page_count,
             self.free_head, self.catalog_root) = _HEADER.unpack(self._file.read(_HEADER.size))
        for page_no in [n for n in self._cache if n >= self.page_count]:
            del self._cache[page_no]
        self._header_dirty = False

    # -- savepoints -----------------------------------------------------
    def savepoint_state(self):
        """An opaque snapshot of the uncommitted changes, for ROLLBACK TO.
        The page images are copied, so later edits in place do not touch it."""
        return ({n: bytes(p) for n, p in self._dirty.items()}, dict(self._spilled),
                self.page_count, self.free_head, self.catalog_root, self._header_dirty)

    def restore_state(self, snap):
        """Put the uncommitted state back to what savepoint_state() saw. Nothing
        was written to the file since BEGIN, so clean pages are read from it again."""
        dirty, spilled, self.page_count, self.free_head, self.catalog_root, self._header_dirty = snap
        self._dirty = {n: bytearray(p) for n, p in dirty.items()}
        self._spilled = dict(spilled)
        self._cache = {}

    def flush(self):
        """Commit: every dirty page and the header, all or nothing.

        The pages are appended to the WAL (one fsync) and kept in _wal_pages.
        They are NOT written to the database file here. The file catches up at
        the next _checkpoint(), which runs when the log is long enough or on close."""
        if self._file is None or not (self._dirty or self._spilled or self._header_dirty):
            return
        pages = {n: bytes(p) for n, p in self._dirty.items()}
        if self._header_dirty or not pages:
            head = bytearray(self.page_size)
            _HEADER.pack_into(head, 0, MAGIC, FORMAT_VERSION, self.page_size,
                              self.page_count, self.free_head, self.catalog_root)
            pages[0] = bytes(head)
        self._wal.append(pages, self.page_count)     # step 1: durable from here
        for page_no, at in self._spilled.items():    # in the log already, now committed too
            if page_no not in pages:
                self._wal_pages[page_no] = self._wal.image(at)
        self._spilled = {}
        self._wal_pages.update(pages)                # remember for reads
        self._cache.update(self._dirty)
        self._dirty = {}
        self._header_dirty = False
        if self._wal.frame_count >= _WAL_CHECKPOINT:
            self._checkpoint()

    def _checkpoint(self):
        """Write every committed page to the database file, fsync, reset the log."""
        if not self._wal_pages:
            return
        self._write_in_place(self._wal_pages)
        self._wal_pages = {}

    def close(self):
        if self._file is not None:
            try:
                self.flush()
                self._checkpoint()
            finally:
                self._file.close()
                self._file = None
                self._wal.close()
