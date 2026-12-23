"""Heap file: rows in slotted pages, one chain of pages per table.

Heap          a chain of slotted pages holding (rowid, payload) cells
HeapStorage   the storage backend of team/INTERFACE.md on top of a Pager:
              one Heap per table, one BTree per index, plus one Heap that
              is the catalogue

The format is described in team/STORAGE.md.
"""
import json
import struct

from .btree import BTree
from .errors import StorageError
from .pager import Pager
from .record import decode_row, encode_row

PAGE_HEAP = 1
PAGE_OVERFLOW = 2

# type B | slot count H | start of the cell area H | next page I
_PAGE_HEAD = struct.Struct(">BHHI")
HEAD = _PAGE_HEAD.size            # 9
_SLOT = struct.Struct(">HH")      # offset, length (length 0 = dead slot)
SLOT = _SLOT.size                 # 4

# cell = kind B | rowid Q | inline payload, or (total length I | first overflow page I)
_CELL_HEAD = struct.Struct(">Bq")          # rowids are signed, as in SQLite
_OVERFLOW_REF = struct.Struct(">II")
CELL_INLINE, CELL_OVERFLOW = 0, 1

# overflow page = type B | next page I | bytes used H | data
_OVER_HEAD = struct.Struct(">BIH")


class Heap:
    """Cells (rowid -> payload bytes) in a chain of slotted pages.

    Where each rowid lives is kept in one of two ways:
    - map_root is None (the catalogue, tables of files made before 2 Dec):
      opening reads every page once and builds rowid -> (page, slot) in memory.
    - map_root is a B-tree page (tables created since 2 Dec): the B-tree holds
      one entry per row, key (rowid,), "rowid" field = page << 16 | slot.
      Opening reads nothing; a row costs one descent of the tree plus its page.
    """

    def __init__(self, pager, first_page, map_root=None):
        self.pager = pager
        self.first_page = first_page
        self.map_root = map_root
        self.room = {}         # page number -> bytes free once compacted (pages seen so far)
        self.changes = 0       # bumped on every change of the map (scan checks it)
        if map_root is None:
            self.tree = None
            self._load_all()
            return
        self.tree = BTree(pager, map_root)
        self.where = None
        self.pages = []                # pages seen so far; the chain is walked only by destroy
        self._top = None               # memory only: largest live rowid, None = recompute
        self._tail = None              # the page inserts try first

    def _load_all(self):
        pager = self.pager
        self.pages = []        # the chain, in order
        self.where = {}        # rowid -> (page number, slot)
        self._top = None
        page_no = self.first_page
        seen = set()
        while page_no:
            if page_no in seen:
                raise StorageError("corrupt heap: page chain loops at %d" % page_no)
            seen.add(page_no)
            page = self._head(page_no)
            _, count, _, nxt = _PAGE_HEAD.unpack_from(page, 0)
            for slot in range(count):
                off, size = _SLOT.unpack_from(page, HEAD + SLOT * slot)
                if size:
                    rowid = _CELL_HEAD.unpack_from(page, off)[1]
                    self.where[rowid] = (page_no, slot)
            page_no = nxt
        self._tail = self.pages[-1]

    @classmethod
    def create(cls, pager, with_map=False):
        """A new empty heap. with_map=True: rowids are found through a B-tree (see the class)."""
        page_no = pager.allocate()
        _PAGE_HEAD.pack_into(pager.read(page_no), 0, PAGE_HEAP, 0, pager.page_size, 0)
        root = BTree.create(pager).root if with_map else None
        return cls(pager, page_no, root)

    # -- the rowid map ----------------------------------------------------
    def _where(self, rowid):
        """(page, slot) of a live rowid, or None."""
        if self.tree is None:
            return self.where.get(rowid)
        if not isinstance(rowid, int):
            return None
        for loc in self.tree.seek((rowid,)):
            return loc >> 16, loc & 0xFFFF
        return None

    def _set_where(self, rowid, old, new):
        self.changes += 1
        if self.tree is None:
            if new is None:
                del self.where[rowid]
            else:
                self.where[rowid] = new
            return
        if old is not None:
            self.tree.delete((rowid,), old[0] << 16 | old[1])
        if new is not None:
            self.tree.insert((rowid,), new[0] << 16 | new[1])

    @property
    def next_rowid(self):
        """SQLite's rule: the largest live rowid + 1, or 1 for an empty table, negatives
        included. Nothing is cached on disk: it is read from the rowid map at each call,
        so a negative insert, a delete or a reopen cannot leave a stale counter behind."""
        if self.tree is None:
            if self._top is None and self.where:
                self._top = max(self.where)
            return self._top + 1 if self._top is not None else 1
        last = self.tree.last()
        return last[0][1] + 1 if last is not None else 1

    def _locations(self):
        """[(rowid, (page, slot))] of every row, in rowid order."""
        if self.tree is None:
            return [(r, self.where[r]) for r in sorted(self.where)]
        return [(skey[0][1], (skey[-1] >> 16, skey[-1] & 0xFFFF)) for skey in self.tree.keys()]

    # -- page headers -------------------------------------------------------
    def _head(self, page_no):
        """Read a heap page, check its type, note its free room."""
        page = self.pager.read(page_no)
        kind, count, _, _ = _PAGE_HEAD.unpack_from(page, 0)
        if kind != PAGE_HEAP:
            raise StorageError("corrupt heap: page %d is not a heap page" % page_no)
        if page_no not in self.room:
            used = 0
            for slot in range(count):
                used += _SLOT.unpack_from(page, HEAD + SLOT * slot)[1]
            self.room[page_no] = self.pager.page_size - HEAD - SLOT * count - used
            self.pages.append(page_no)
        return page

    # -- cells ----------------------------------------------------------
    def _make_cell(self, rowid, payload):
        if _CELL_HEAD.size + len(payload) <= self.pager.page_size - HEAD - SLOT:
            return _CELL_HEAD.pack(CELL_INLINE, rowid) + payload
        # too big for a page: the payload goes to a chain of overflow pages
        pager = self.pager
        chunk = pager.page_size - _OVER_HEAD.size
        first = prev = 0
        for start in range(0, len(payload), chunk):
            part = payload[start:start + chunk]
            page_no = pager.allocate()
            page = pager.read(page_no)
            _OVER_HEAD.pack_into(page, 0, PAGE_OVERFLOW, 0, len(part))
            page[_OVER_HEAD.size:_OVER_HEAD.size + len(part)] = part
            if prev:
                struct.pack_into(">I", pager.read(prev), 1, page_no)
            else:
                first = page_no
            prev = page_no
        return _CELL_HEAD.pack(CELL_OVERFLOW, rowid) + _OVERFLOW_REF.pack(len(payload), first)

    def _cell(self, page_no, slot):
        page = self.pager.read(page_no)
        off, size = _SLOT.unpack_from(page, HEAD + SLOT * slot)
        return bytes(page[off:off + size])

    def _payload(self, cell):
        kind = cell[0]
        if kind == CELL_INLINE:
            return cell[_CELL_HEAD.size:]
        total, page_no = _OVERFLOW_REF.unpack_from(cell, _CELL_HEAD.size)
        parts = []
        while page_no:
            page = self.pager.read(page_no)
            kind, nxt, used = _OVER_HEAD.unpack_from(page, 0)
            if kind != PAGE_OVERFLOW:
                raise StorageError("corrupt heap: page %d is not an overflow page" % page_no)
            parts.append(bytes(page[_OVER_HEAD.size:_OVER_HEAD.size + used]))
            page_no = nxt
        data = b"".join(parts)
        if len(data) != total:
            raise StorageError("corrupt heap: overflow chain has the wrong length")
        return data

    def _free_overflow(self, cell):
        if cell[0] != CELL_OVERFLOW:
            return
        page_no = _OVERFLOW_REF.unpack_from(cell, _CELL_HEAD.size)[1]
        while page_no:
            nxt = _OVER_HEAD.unpack_from(self.pager.read(page_no), 0)[1]
            self.pager.free(page_no)
            page_no = nxt

    # -- one page -------------------------------------------------------
    def _compact(self, page):
        """Pack the live cells at the end of the page; slots keep their numbers."""
        kind, count, _, nxt = _PAGE_HEAD.unpack_from(page, 0)
        cells = []
        for slot in range(count):
            off, size = _SLOT.unpack_from(page, HEAD + SLOT * slot)
            if size:
                cells.append((slot, bytes(page[off:off + size])))
        end = self.pager.page_size
        for slot, cell in cells:
            end -= len(cell)
            page[end:end + len(cell)] = cell
            _SLOT.pack_into(page, HEAD + SLOT * slot, end, len(cell))
        _PAGE_HEAD.pack_into(page, 0, kind, count, end, nxt)

    def _place(self, page_no, cell, slot=None):
        """Put the cell in the page (the caller checked there is room)."""
        pager = self.pager
        page = self._head(page_no)
        pager.mark_dirty(page_no)
        kind, count, start, nxt = _PAGE_HEAD.unpack_from(page, 0)
        if slot is None:
            for i in range(count):
                if _SLOT.unpack_from(page, HEAD + SLOT * i)[1] == 0:
                    slot = i
                    break
            else:
                slot = count
        grow = 1 if slot == count else 0
        if start - (HEAD + SLOT * (count + grow)) < len(cell):
            self._compact(page)
            start = _PAGE_HEAD.unpack_from(page, 0)[2]
        if grow:
            self.room[page_no] -= SLOT
        start -= len(cell)
        page[start:start + len(cell)] = cell
        _SLOT.pack_into(page, HEAD + SLOT * slot, start, len(cell))
        _PAGE_HEAD.pack_into(page, 0, kind, count + grow, start, nxt)
        self.room[page_no] -= len(cell)
        return slot

    def _kill(self, page_no, slot):
        page = self._head(page_no)
        self.pager.mark_dirty(page_no)
        pos = HEAD + SLOT * slot
        size = _SLOT.unpack_from(page, pos)[1]
        _SLOT.pack_into(page, pos, 0, 0)
        self.room[page_no] += size

    def _page_for(self, need):
        if self._tail is None:
            # first insert since open: the page added last sits right after the first one
            nxt = _PAGE_HEAD.unpack_from(self._head(self.first_page), 0)[3]
            self._tail = nxt or self.first_page
            self._head(self._tail)
        if self.room[self._tail] >= need:
            return self._tail
        for page_no in self.pages:          # pages seen so far, not the whole chain
            if self.room[page_no] >= need:
                return page_no
        pager = self.pager
        page_no = pager.allocate()
        page = pager.read(page_no)
        if self.tree is None:               # appended at the end of the chain
            _PAGE_HEAD.pack_into(page, 0, PAGE_HEAP, 0, pager.page_size, 0)
            struct.pack_into(">I", pager.read(self.pages[-1]), 5, page_no)
            pager.mark_dirty(self.pages[-1])
        else:                               # put right after the first page
            first = self._head(self.first_page)
            _PAGE_HEAD.pack_into(page, 0, PAGE_HEAP, 0, pager.page_size,
                                 _PAGE_HEAD.unpack_from(first, 0)[3])
            struct.pack_into(">I", first, 5, page_no)
            pager.mark_dirty(self.first_page)
        self.pages.append(page_no)
        self.room[page_no] = pager.page_size - HEAD
        self._tail = page_no
        return page_no

    # -- public ---------------------------------------------------------
    def __contains__(self, rowid):
        return self._where(rowid) is not None

    def __len__(self):
        if self.tree is None:
            return len(self.where)
        return sum(1 for _ in self.tree.keys())

    def insert(self, rowid, payload):
        if self._where(rowid) is not None:
            raise StorageError("rowid %d already exists" % rowid)
        cell = self._make_cell(rowid, payload)
        page_no = self._page_for(len(cell) + SLOT)
        self._set_where(rowid, None, (page_no, self._place(page_no, cell)))
        if self.tree is None and self._top is not None and rowid > self._top:
            self._top = rowid

    def _find(self, rowid):
        loc = self._where(rowid)
        if loc is None:
            raise StorageError("no row with rowid %d" % rowid)
        return loc

    def read(self, rowid):
        page_no, slot = self._find(rowid)
        return self._payload(self._cell(page_no, slot))

    def delete(self, rowid):
        page_no, slot = self._find(rowid)
        self._free_overflow(self._cell(page_no, slot))
        self._kill(page_no, slot)
        self._set_where(rowid, (page_no, slot), None)
        if self.tree is None and rowid == self._top:   # the max went: recomputed at next use
            self._top = None

    def update(self, rowid, payload):
        page_no, slot = self._find(rowid)
        self._free_overflow(self._cell(page_no, slot))
        self._kill(page_no, slot)
        cell = self._make_cell(rowid, payload)
        if self.room[page_no] >= len(cell):
            self._place(page_no, cell, slot)          # same page, same slot
        else:
            new_page = self._page_for(len(cell) + SLOT)
            self._set_where(rowid, (page_no, slot), (new_page, self._place(new_page, cell)))

    def scan(self):
        """(rowid, payload) in rowid order. Safe if rows change during the scan."""
        changes = self.changes
        for rowid, loc in self._locations():
            if self.changes != changes:        # something moved: ask the map again
                loc = self._where(rowid)
                if loc is None:
                    continue
            yield rowid, self._payload(self._cell(*loc))

    def destroy(self):
        """Give every page of this heap (and of its rowid map) back to the pager."""
        page_no, seen = self.first_page, set()
        while page_no:
            if page_no in seen:
                raise StorageError("corrupt heap: page chain loops at %d" % page_no)
            seen.add(page_no)
            page = self.pager.read(page_no)
            _, count, _, nxt = _PAGE_HEAD.unpack_from(page, 0)
            for slot in range(count):
                if _SLOT.unpack_from(page, HEAD + SLOT * slot)[1]:
                    self._free_overflow(self._cell(page_no, slot))
            self.pager.free(page_no)
            page_no = nxt
        if self.tree is not None:
            self.tree.destroy()
        self.pages, self.room = [], {}
        self.where = {} if self.tree is None else None


# -- columns <-> JSON ---------------------------------------------------

class StoredColumn:
    """Stand-in for hollow.nodes.ColumnDef when that module cannot be imported."""

    def __init__(self, name, type=None, primary_key=False, not_null=False,
                 unique=False, default=None, default_sql=None, check=None):
        self.name, self.type = name, type
        self.primary_key, self.not_null, self.unique = primary_key, not_null, unique
        self.default, self.default_sql = default, default_sql
        self.check = check

    def __repr__(self):
        return "StoredColumn(%r, %r)" % (self.name, self.type)


def _plain(value):
    return value is None or isinstance(value, (int, float, str, bytes))


def _value_out(value):
    return {"hex": value.hex()} if isinstance(value, bytes) else value


def _value_in(value):
    return bytes.fromhex(value["hex"]) if isinstance(value, dict) else value


def _column_out(col):
    default = getattr(col, "default", None)
    sql = getattr(col, "default_sql", None)
    if default is None:
        stored = None
    elif _plain(default):
        stored = {"value": _value_out(default)}
    elif type(default).__name__ == "Literal" and _plain(default.value):
        stored = {"literal": _value_out(default.value)}     # nodes.Literal
    elif sql:
        stored = {}            # any other expression: its SQL text, parsed again on open
    else:
        raise StorageError(
            "column %s: a DEFAULT that is not a literal needs its SQL text (default_sql)" % col.name)
    if stored is not None and sql:
        stored["sql"] = sql
    return {"name": col.name, "type": getattr(col, "type", None),
            "primary_key": bool(getattr(col, "primary_key", False)),
            "not_null": bool(getattr(col, "not_null", False)),
            "unique": bool(getattr(col, "unique", False)),
            "default": stored,
            "check": getattr(col, "check", None)}       # CHECK constraint, as SQL text


def _column_in(data):
    try:
        from hollow.nodes import ColumnDef as make
    except Exception:
        make = StoredColumn
    default = data["default"]
    sql = default.get("sql") if default is not None else None
    if default is not None:
        if "literal" not in default and "value" not in default:
            from hollow.parser import Parser          # an expression stored as SQL text
            parser = Parser(sql)
            default = parser.expr()
            if parser.tok.kind != "EOF":
                raise StorageError("corrupt catalogue: DEFAULT %r does not parse" % sql)
        elif "literal" in default:
            value = _value_in(default["literal"])
            try:
                from hollow.nodes import Literal
                default = Literal(value)
            except Exception:
                default = value
        else:
            default = _value_in(default["value"])
    col = make(name=data["name"], type=data["type"], primary_key=data["primary_key"],
               not_null=data["not_null"], unique=data["unique"], default=default)
    col.default_sql = sql
    col.check = data.get("check")        # older catalogues have no key: no CHECK
    return col


class _Table:
    def __init__(self, name, catalog_id, first_page, columns, map_root=None):
        self.name = name
        self.catalog_id = catalog_id
        self.first_page = first_page
        self.columns = columns
        self.map_root = map_root   # root of the rowid B-tree; None = a table from before 2 Dec
        self.heap = None       # loaded on first use


class _Index:
    def __init__(self, name, catalog_id, root, table, columns, unique=False, collations=None):
        self.name = name
        self.unique = unique        # stored for the executor; storage never enforces it
        self.catalog_id = catalog_id
        self.root = root            # never moves, even when the tree grows
        self.table = table          # lower-case table name
        self.columns = columns      # column names as written in CREATE INDEX
        # per column 'NOCASE'/'RTRIM'/None: the collation the index compares in.
        # Absent from files written before 6 Dec, which therefore read as BINARY (None).
        self.collations = list(collations) if collations is not None else [None] * len(columns)
        self.tree = None            # loaded on first use


INDEX_ROW = "index"     # 4th value of a catalogue row that describes an index
TABLE_ROW = "table"     # 4th value of a catalogue row of a table that has a rowid B-tree


class HeapStorage:
    """Tables on disk. Same surface as memory.MemoryStorage (team/INTERFACE.md)."""

    def __init__(self, path):
        self.pager = Pager(path)
        if self.pager.catalog_root == 0:
            self._catalog = Heap.create(self.pager)
            self.pager.set_catalog_root(self._catalog.first_page)
            self.pager.flush()
        self.in_transaction = False
        self.rollbacks = 0        # how many times the content went back in time
        self._savepoints = []     # [name, pager snapshot]: a named stack inside a transaction
        self._tx_from_begin = False  # True when BEGIN opened the transaction, not a SAVEPOINT
        self._load_catalog()

    def _load_catalog(self):
        self._catalog = Heap(self.pager, self.pager.catalog_root)
        self._tables = {}
        self._indexes = {}
        for catalog_id, payload in self._catalog.scan():
            row = decode_row(payload)
            if len(row) == 5 and row[3] == INDEX_ROW:
                name, root, about, _, table = row
                about = json.loads(about)
                self._indexes[name.lower()] = _Index(name, catalog_id, root, table,
                                                     about["columns"], about["unique"],
                                                     about.get("collations"))
                continue
            if len(row) == 5 and row[3] == TABLE_ROW:
                name, first_page, columns, _, map_root = row
            else:                                   # (name, first page, columns): before 2 Dec
                (name, first_page, columns), map_root = row, None
            self._tables[name.lower()] = _Table(
                name, catalog_id, first_page, [_column_in(c) for c in json.loads(columns)],
                map_root)

    def _open(self):
        if self.pager is None:
            raise StorageError("the database is closed")

    def _heap(self, table):
        self._open()
        try:
            entry = self._tables[table.lower()]
        except KeyError:
            raise StorageError("no such table: %s" % table)
        if entry.heap is None:
            entry.heap = Heap(self.pager, entry.first_page, entry.map_root)
        return entry.heap

    # -- tables ---------------------------------------------------------
    def create_table(self, name, columns):
        self._open()
        if name.lower() in self._indexes:
            raise StorageError("there is already an index named %s" % name)
        if name.lower() in self._tables:
            raise StorageError("table %s already exists" % name)
        columns = list(columns)
        text = json.dumps([_column_out(c) for c in columns])
        heap = Heap.create(self.pager, with_map=True)
        catalog_id = self._catalog.next_rowid
        self._catalog.insert(catalog_id, encode_row(
            (name, heap.first_page, text, TABLE_ROW, heap.map_root)))
        entry = _Table(name, catalog_id, heap.first_page, columns, heap.map_root)
        entry.heap = heap
        self._tables[name.lower()] = entry

    def drop_table(self, name):
        heap = self._heap(name)
        for key in [k for k, ix in self._indexes.items() if ix.table == name.lower()]:
            self.drop_index(key)
        entry = self._tables.pop(name.lower())
        heap.destroy()
        self._catalog.delete(entry.catalog_id)

    def alter_table(self, name, new_name, columns, convert=None):
        """New name and/or new columns for a table (team/INTERFACE.md). convert(row) -> row
        is applied to every row when given (ADD COLUMN). Rowids do not move, nothing is
        rebuilt: the catalogue row is rewritten, and the rows only if convert is given."""
        self._heap(name)
        entry = self._tables[name.lower()]
        new_key = new_name.lower()
        if new_key != name.lower() and (new_key in self._tables or new_key in self._indexes):
            raise StorageError("there is already a table or index named %s" % new_name)
        columns = list(columns)
        text = json.dumps([_column_out(c) for c in columns])     # may refuse: nothing changed yet
        old_names = [c.name.lower() for c in entry.columns]
        kept = {c.name.lower(): c.name for c in columns}
        if entry.map_root is None:
            row = (new_name, entry.first_page, text)
        else:
            row = (new_name, entry.first_page, text, TABLE_ROW, entry.map_root)
        self._catalog.update(entry.catalog_id, encode_row(row))
        for ix in self._indexes.values():
            if ix.table != name.lower():
                continue
            # a surviving column keeps its name; a renamed one follows by position
            ix.columns = [kept.get(c.lower()) or columns[old_names.index(c.lower())].name
                          for c in ix.columns]
            ix.table = new_key
            self._catalog.update(ix.catalog_id, encode_row(
                (ix.name, ix.root, json.dumps(
                    {"columns": ix.columns, "unique": ix.unique, "collations": ix.collations}),
                 INDEX_ROW, new_key)))
        del self._tables[name.lower()]
        entry.name, entry.columns = new_name, columns
        self._tables[new_key] = entry
        if convert is not None:
            for rowid, old in list(self.scan(new_name)):
                self.update(new_name, rowid, tuple(convert(old)))

    def schema(self):
        return {key: list(entry.columns) for key, entry in self._tables.items()}

    # -- indexes --------------------------------------------------------
    # An index is a BTree of (values of its columns, rowid). Storage keeps it
    # up to date on insert, update and delete and lists it in the catalogue;
    # what an index means in SQL (UNIQUE, affinity, which one to use) is the
    # executor's business. Same surface in memory.MemoryStorage.
    def create_index(self, name, table, columns, unique=False, collations=None):
        """A new index on table(columns), filled from the rows already there.
        unique and collations are only remembered (indexes() gives them back):
        the executor enforces uniqueness and compares in the index's collation."""
        self._open()
        key = name.lower()
        if key in self._indexes:
            raise StorageError("index %s already exists" % name)
        if key in self._tables:
            raise StorageError("there is already a table named %s" % name)
        heap = self._heap(table)
        columns = list(columns)
        colls = list(collations) if collations is not None else [None] * len(columns)
        positions = self._positions(table, columns)
        tree = BTree.create(self.pager)
        for rowid, payload in heap.scan():
            tree.insert(self._key(decode_row(payload), positions), rowid)
        catalog_id = self._catalog.next_rowid
        self._catalog.insert(catalog_id, encode_row(
            (name, tree.root, json.dumps(
                {"columns": columns, "unique": bool(unique), "collations": colls}),
             INDEX_ROW, table.lower())))
        ix = _Index(name, catalog_id, tree.root, table.lower(), columns, bool(unique), colls)
        ix.tree = tree
        self._indexes[key] = ix

    def drop_index(self, name):
        ix = self._index(name)
        del self._indexes[name.lower()]
        self._tree(ix).destroy()
        self._catalog.delete(ix.catalog_id)

    def indexes(self):
        """lower-case index name -> (name as written, lower-case table, column names,
        unique, collations)."""
        return {key: (ix.name, ix.table, list(ix.columns), ix.unique, list(ix.collations))
                for key, ix in self._indexes.items()}

    def seek(self, index, key):
        """Rowids whose indexed values start with the tuple key, in index order.
        Values compare in SQLite's order with no conversion (1 = 1.0, 1 != '1')."""
        return list(self._tree(self._index(index)).seek(tuple(key)))

    def range(self, index, low=None, high=None, low_open=False, high_open=False):
        """Rowids between two keys (tuples, prefixes of the columns; None = no bound)."""
        return list(self._tree(self._index(index)).range(low, high, low_open, high_open))

    def _index(self, name):
        self._open()
        try:
            return self._indexes[name.lower()]
        except KeyError:
            raise StorageError("no such index: %s" % name)

    def _tree(self, ix):
        if ix.tree is None:
            ix.tree = BTree(self.pager, ix.root)
        return ix.tree

    def _positions(self, table, columns):
        names = [c.name.lower() for c in self._tables[table.lower()].columns]
        out = []
        for col in columns:
            try:
                out.append(names.index(col.lower()))
            except ValueError:
                raise StorageError("no such column: %s" % col)
        return out

    def _table_indexes(self, table):
        """(tree, column positions) of every index on the table."""
        table = table.lower()
        return [(self._tree(ix), self._positions(table, ix.columns))
                for ix in self._indexes.values() if ix.table == table]

    @staticmethod
    def _key(row, positions):
        return [row[p] if p < len(row) else None for p in positions]

    # -- rows -----------------------------------------------------------
    def insert(self, table, row, rowid=None):
        heap = self._heap(table)
        self.pager.relieve()
        if rowid is None:
            rowid = heap.next_rowid
        elif rowid in heap:
            raise StorageError("rowid %d already exists" % rowid)
        heap.insert(rowid, encode_row(row))
        for tree, positions in self._table_indexes(table):
            tree.insert(self._key(row, positions), rowid)
        return rowid

    def has_rowid(self, table, rowid):
        return rowid in self._heap(table)

    def scan(self, table):
        heap = self._heap(table)
        for rowid, payload in heap.scan():
            yield rowid, decode_row(payload)

    def read(self, table, rowid):
        """One row by its rowid (what a seek hands back)."""
        return decode_row(self._heap(table).read(rowid))

    def update(self, table, rowid, row):
        heap = self._heap(table)
        self.pager.relieve()
        indexes = self._table_indexes(table)
        old = decode_row(heap.read(rowid)) if indexes else None
        heap.update(rowid, encode_row(row))
        for tree, positions in indexes:
            before, after = self._key(old, positions), self._key(row, positions)
            if [(type(v), v) for v in before] != [(type(v), v) for v in after]:
                tree.delete(before, rowid)
                tree.insert(after, rowid)

    def delete(self, table, rowid):
        heap = self._heap(table)
        self.pager.relieve()
        indexes = self._table_indexes(table)
        old = decode_row(heap.read(rowid)) if indexes else None
        heap.delete(rowid)
        for tree, positions in indexes:
            tree.delete(self._key(old, positions), rowid)

    # -- transactions ---------------------------------------------------
    # Nothing reaches the file before pager.flush(). A transaction is simply
    # "do not flush until COMMIT"; ROLLBACK throws the changed pages away and
    # reads the catalogue again. Not crash-safe yet: see team/STORAGE.md.
    def begin(self):
        self._open()
        if self.in_transaction:
            raise StorageError("cannot start a transaction within a transaction")
        self.pager.flush()
        self._savepoints = []
        self._tx_from_begin = True
        self.in_transaction = True

    def commit(self):
        """Write everything to the file. Ends the transaction if there is one."""
        self._open()
        self.pager.flush()
        self._savepoints = []
        self._tx_from_begin = False
        self.in_transaction = False

    def rollback(self):
        """Put the database back as it was at begin() (or at the last commit)."""
        self._open()
        self.pager.discard()
        self._load_catalog()
        self._savepoints = []
        self._tx_from_begin = False
        self.in_transaction = False
        self.rollbacks += 1

    # -- savepoints: snapshots of the uncommitted pages, a named stack --------
    def savepoint(self, name):
        self._open()
        if not self.in_transaction:
            self.pager.flush()               # a bare SAVEPOINT: the file is the baseline
            self._tx_from_begin = False
            self.in_transaction = True
        self._savepoints.append((name, self.pager.savepoint_state()))

    def _find_savepoint(self, name):
        key = name.lower()                   # savepoint names are case-blind, like SQLite
        for i in range(len(self._savepoints) - 1, -1, -1):
            if self._savepoints[i][0].lower() == key:
                return i
        raise StorageError("no such savepoint: %s" % name)

    def rollback_to(self, name):
        self._open()
        i = self._find_savepoint(name)
        self.pager.restore_state(self._savepoints[i][1])
        self._load_catalog()
        del self._savepoints[i + 1:]         # savepoints above it are cancelled; it stays
        self.rollbacks += 1

    def release(self, name):
        self._open()
        i = self._find_savepoint(name)
        del self._savepoints[i:]             # pop it and all above; the changes are kept
        if not self._savepoints and not self._tx_from_begin:
            self.in_transaction = False      # the bottom of a savepoint-opened transaction

    # -- disk -----------------------------------------------------------

    def close(self):
        if self.pager is not None:
            if self.in_transaction:        # like SQLite: an open transaction is lost
                self.rollback()
            self.pager.close()
            self.pager = None
