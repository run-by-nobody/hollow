"""Write-ahead log: the page images of a commit, on disk before the database file is touched.

Not wired into the Pager yet (pager.py is Boris's; the change is small and is
described at the end of this text). This module stands alone and is tested alone:
tests/test_wal.py.

The file, "<database>-wal". All integers big endian.

    header, 26 bytes
        magic 8s "HOLLOWAL" | version H | page size I | salt Q | crc I (of the 22 bytes before)
    then frames, each 12 bytes + one page
        page number I | commit I | crc I | page image
        commit = 0 for an ordinary frame; on the LAST frame of a commit it is the
        page count of the database after that commit (never 0: page 0 always exists).
        crc = crc32(page number, commit, page image), started from the crc of the
        frame before (the header's crc for the first frame). The chain is why a frame
        left over from an older log, or a frame after a hole, can never be replayed.

What is promised
    append(pages, page_count) returns only after the frames are written AND fsynced.
    spill(pages) writes frames of a commit that is not finished; unspill() takes them back.
    recover() returns the page images of every commit whose last frame is whole,
    in order, the latest image of each page winning; it stops at the first frame
    that is short, has a wrong crc, or follows a wrong crc. A commit cut in the
    middle is as if it never started.
    reset() empties the log under a new salt. Call it only after the database file
    has the pages AND has been fsynced.

How a commit goes (the order is the whole point)
    1. wal.append(dirty pages including page 0, page_count)     -> the commit is durable HERE
    2. write the same pages into the database file
    3. fsync the database file
    4. wal.reset()                                            -> not fsynced, see reset()
On open: pages, count = wal.recover(); if pages: do 2, 3, 4 with them. Doing it
twice is harmless: the images are whole pages, not differences.

What fsync does not give us: on a new log file, the directory entry is not
fsynced (os.fsync of a directory does not exist on Windows). If the machine
loses power right after the first commit ever, the log file itself may be
missing. The database file is then untouched: that commit is lost, nothing is torn.
"""
import os
import struct
import zlib

from .errors import StorageError

MAGIC = b"HOLLOWAL"
VERSION = 1

_HEAD = struct.Struct(">8sHIQ")       # magic, version, page size, salt
_CRC = struct.Struct(">I")
_FRAME = struct.Struct(">III")        # page number, commit, crc
HEADER_SIZE = _HEAD.size + _CRC.size  # 26


class Wal:
    def __init__(self, path, page_size):
        self.path = path
        self.page_size = page_size
        self._crc = 0              # crc of the last frame written (or of the header)
        self._file = open(path, "r+b" if os.path.exists(path) else "w+b")
        self._ready = False        # is there a whole header we can append after?
        self.frame_count = 0       # frames since the last reset (for checkpoint threshold)
        self._mark = None          # (end, crc, frame_count) where the open commit began, after a spill

    # -- reading ----------------------------------------------------------
    def recover(self):
        """(pages, page_count): {page number: bytes} of the whole commits, and the
        page count of the last one. ({}, None) when there is nothing to replay.
        After it, the log is positioned to append after the last whole commit."""
        f = self._file
        f.seek(0)
        raw = f.read(HEADER_SIZE)
        self._ready = False
        if len(raw) < HEADER_SIZE:
            return {}, None                      # empty, or cut inside its header
        crc = zlib.crc32(raw[:_HEAD.size])
        if _CRC.unpack_from(raw, _HEAD.size)[0] != crc:
            return {}, None
        magic, version, page_size, _ = _HEAD.unpack_from(raw, 0)
        if magic != MAGIC:
            return {}, None
        if version != VERSION or page_size != self.page_size:
            raise StorageError("write-ahead log %s: version %d, page size %d, not ours"
                               % (self.path, version, page_size))
        pages, count = {}, None
        pending = {}
        end = HEADER_SIZE                        # where the last whole commit ends
        end_crc = crc
        while True:
            head = f.read(_FRAME.size)
            image = f.read(self.page_size)
            if len(head) < _FRAME.size or len(image) < self.page_size:
                break                            # a torn tail
            page_no, commit, stored = _FRAME.unpack(head)
            crc = zlib.crc32(image, zlib.crc32(head[:8], crc))
            if crc != stored:
                break                            # torn, rotten, or from an older log
            pending[page_no] = image
            if commit:
                pages.update(pending)
                pending = {}
                count = commit
                end = f.tell()
                end_crc = crc
        self._crc = end_crc
        self._end = end
        self._ready = True
        return pages, count

    # -- writing ----------------------------------------------------------
    def _start(self, sync=True):
        """A new, empty log: truncate, write a header with a new salt (fsync if sync)."""
        f = self._file
        f.seek(0)
        f.truncate()
        head = _HEAD.pack(MAGIC, VERSION, self.page_size,
                          int.from_bytes(os.urandom(8), "big"))
        self._crc = zlib.crc32(head)
        f.write(head + _CRC.pack(self._crc))
        f.flush()
        if sync:
            os.fsync(f.fileno())
        self._end = HEADER_SIZE
        self._ready = True
        self.frame_count = 0

    def append(self, pages, page_count):
        """One commit. pages: {page number: page image}. Durable when this returns.
        Frames spilled since the last commit are part of it."""
        if not pages:
            return
        if page_count < 1:
            raise StorageError("a commit needs the page count of the database")
        self._frames(pages, page_count)
        os.fsync(self._file.fileno())
        self._mark = None

    def spill(self, pages):
        """Pages of a commit that is still open: ordinary frames, no fsync.

        They count only once append() closes the commit: recover() drops frames that
        no commit frame follows. Returns {page number: offset of its image}."""
        if self._mark is None:
            if not self._ready:
                self.recover()
                if not self._ready:
                    self._start()
            self._mark = (self._end, self._crc, self.frame_count)
        start = self._end
        self._frames(pages, 0)
        step = _FRAME.size + self.page_size
        return {n: start + step * i + _FRAME.size for i, n in enumerate(sorted(pages))}

    def unspill(self):
        """Give up the open commit: the next frame goes where its first one went."""
        if self._mark is not None:
            self._end, self._crc, self.frame_count = self._mark
            self._mark = None

    def image(self, offset):
        """One spilled page image, by the offset spill() gave."""
        self._file.seek(offset)
        return self._file.read(self.page_size)

    def _frames(self, pages, page_count):
        """Write frames after the last one; the last carries page_count (0: no commit yet)."""
        if not self._ready:
            self.recover()
            if not self._ready:
                self._start()
        f = self._file
        f.seek(self._end)
        f.truncate()                             # drop a torn tail before writing after it
        crc = self._crc
        numbers = sorted(pages)
        out = []
        for page_no in numbers:
            image = bytes(pages[page_no])
            if len(image) != self.page_size:
                raise StorageError("page %d is %d bytes, not %d"
                                   % (page_no, len(image), self.page_size))
            commit = page_count if page_no == numbers[-1] else 0
            head = struct.pack(">II", page_no, commit)
            crc = zlib.crc32(image, zlib.crc32(head, crc))
            out.append(head + _CRC.pack(crc) + image)
        f.write(b"".join(out))                   # one write: frames are never interleaved
        f.flush()
        self._crc = crc
        self._end = f.tell()
        self.frame_count += len(pages)

    def reset(self):
        """Empty the log. ONLY after the database file holds the pages and is fsynced.

        Not fsynced, on purpose (it made 5,000 one-row commits 3x slower). If the
        power goes before the emptied log reaches the disk, the old frames come
        back on open and are replayed: they are the pages the file already holds,
        so nothing changes. The next append() fsyncs this file anyway, so no
        commit is ever reported on top of an unsynced reset."""
        self._start(sync=False)

    def close(self):
        if self._file is not None:
            self._file.close()
            self._file = None
