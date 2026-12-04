"""Pager: one file cut into fixed-size pages.

Page 0 is the file header. Every other page belongs to a heap, an overflow
chain, a B-tree, or the free list. Pages are cached in memory; nothing reaches
the disk before flush().

flush() goes through the write-ahead log (wal.py, the file "<path>-wal"): the
page images of the commit, page 0 included, are appended to the log and
fsynced FIRST; only then are they written in place and the database file
fsynced; then the log is emptied. Opening a file replays a whole commit left in
the log, so a crash at any point of flush() leaves the state before or the
state after, never a mix (tests/test_crash.py cuts it at every write).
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


class Pager:
    def __init__(self, path, page_size=PAGE_SIZE):
        self.path = path
        self._dirty = {}       # page number -> bytearray
        self._cache = {}       # page number -> bytearray (clean)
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

    # -- disk -----------------------------------------------------------
    def discard(self):
        """Forget every change since the last flush(): the file is the truth again."""
        self._dirty = {}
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
        return ({n: bytes(p) for n, p in self._dirty.items()},
                self.page_count, self.free_head, self.catalog_root, self._header_dirty)

    def restore_state(self, snap):
        """Put the uncommitted state back to what savepoint_state() saw. Nothing
        was written to the file since BEGIN, so clean pages are read from it again."""
        dirty, self.page_count, self.free_head, self.catalog_root, self._header_dirty = snap
        self._dirty = {n: bytearray(p) for n, p in dirty.items()}
        self._cache = {}

    def flush(self):
        """Commit: every dirty page and the header, all or nothing."""
        if self._file is None or not (self._dirty or self._header_dirty):
            return
        pages = {n: bytes(p) for n, p in self._dirty.items()}
        if self._header_dirty:
            head = bytearray(self.page_size)
            _HEADER.pack_into(head, 0, MAGIC, FORMAT_VERSION, self.page_size,
                              self.page_count, self.free_head, self.catalog_root)
            pages[0] = bytes(head)
        self._wal.append(pages, self.page_count)     # step 1: durable from here
        self._write_in_place(pages)                  # steps 2, 3, 4
        self._cache.update(self._dirty)
        self._dirty = {}
        self._header_dirty = False

    def close(self):
        if self._file is not None:
            try:
                self.flush()
            finally:
                self._file.close()
                self._file = None
                self._wal.close()
