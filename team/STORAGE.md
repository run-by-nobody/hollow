# Hollow storage: the file format (version 1)

Owner: Boris. Code: `hollow/storage/`. Tests: `tests/test_storage.py`.
All integers are big endian. One database = one file = N pages of 4096 bytes.

## How to use it

    from hollow.storage import HeapStorage, StorageError
    s = HeapStorage("file.db")      # creates the file if it is missing
    # then exactly the surface of team/INTERFACE.md:
    # create_table, drop_table, schema, insert, scan, update, delete, commit, close
    # transactions: begin, commit, rollback; savepoints: savepoint(name), rollback_to(name), release(name)

`close()` commits. Errors are `StorageError` (a `HollowError` as soon as `hollow/errors.py` exists).

## Page 0: file header

| bytes | what |
|---|---|
| 0-7 | magic `HOLLOWDB` |
| 8-9 | format version (1) |
| 10-13 | page size (4096) |
| 14-17 | page count, header included |
| 18-21 | first page of the free list, 0 = none |
| 22-25 | first page of the catalogue heap |

## Heap page (type 1)

    0      type = 1
    1-2    slot count
    3-4    start of the cell area (cells fill the page from its end, downwards)
    5-8    next page of this heap, 0 = last
    9..    slots, 4 bytes each: offset u16, length u16. Length 0 = dead slot, reused by the next insert.

A cell: `kind u8 | rowid u64 | body`.
- kind 0, inline: the body is the record.
- kind 1, overflow: the body is `record length u32 | first overflow page u32`. Used when the cell would not fit in an empty page (record over 4074 bytes).

A page with holes is compacted when an insert needs the room; slot numbers do not move.

## Overflow page (type 2)

    0 type = 2 | 1-4 next overflow page | 5-6 bytes used | 7.. data

## B-tree pages (type 3 leaf, type 4 interior): `btree.py`

An index is a B+tree of entries `(values of the indexed columns..., rowid)`, each stored as a record (`record.py`).

    0      type: 3 = leaf, 4 = interior
    1-2    entry count
    3-6    leaf: next leaf to the right, 0 = last. interior: the rightmost child
    7..    leaf: per entry, u16 length + record
           interior: per entry, child page u32 + u16 length + record (the separator)

Child i of an interior page holds the entries below separator i; the rightmost child holds the rest. A leaf
split copies the first key of the new right leaf up as the separator. **The root page never moves**: when it
splits, its content goes to two new pages and the root becomes their parent, so the catalogue does not change on
INSERT. No rebalancing on delete: a leaf may go empty and stays in the chain. An entry over about 1 KB is refused
(`index key too large`) so that a page always holds 4.

Order is SQLite's: NULL < INTEGER and REAL by value (1 = 1.0) < TEXT by code point < BLOB by bytes; ties by
rowid, so each entry is unique. No type conversion: `seek(ix, ('1',))` does not find the integer 1. Affinity is the
executor's business.

## Free page (type 0xFF)

    0 type | 1-4 next free page

Dropping a table and deleting a big row put pages here; `allocate` takes from here first. The file never shrinks.

## Record (`record.py`)

    u16 column count, then per column: tag u8 + payload
    0 NULL | 1 INTEGER i64 | 2 REAL f64 | 3 TEXT u32 len + UTF-8 | 4 BLOB u32 len + bytes
    5 BIGINT u32 len + signed bytes (a Python int outside 64 bits; SQLite would turn it into a REAL, that is the executor's call)

The type is stored with each value, not taken from the column.

## Catalogue

A heap like any other; its first page is in the header. One row per table:
`(name as created, first page of the table's heap, columns as JSON, 'table', root page of its rowid B-tree)`.
A table row of only 3 values (no rowid B-tree) is a table of a file made before 2 Dec: it still opens and works,
the old way (see Rowids).
An index is a row of 5 values: `(name as created, root page, JSON {"columns": [names], "unique": bool}, 'index',
table name in lower case)`. `unique` is only remembered: storage never refuses a duplicate.
The catalogue changes only on CREATE and DROP, never on INSERT.

Storage surface for indexes (same in MemoryStorage, which answers by sorting the rows on each call: the reference):
`create_index(name, table, columns, unique=False)`, `drop_index(name)`, `indexes()` -> `{lower name: (name, table,
columns, unique)}`, `seek(index, key_prefix)` and `range(index, low, high, low_open, high_open)` -> rowids in
index order, `read(table, rowid)` -> row. insert / update / delete keep every index of the table up to date;
drop_table drops them; rollback puts them back. `pager.disk_reads` counts pages read from the file.

Columns JSON: `name, type, primary_key, not_null, unique, default`. `default` is `null`, `{"literal": v}` (a `nodes.Literal`), `{"value": v}`, or since 2 Dec `{"sql": "-3"}` for any other expression: its text as written (`ColumnDef.default_sql`), parsed again on open; the first two also keep `"sql"` when given. Bytes are `{"hex": "..."}`.

`alter_table(name, new_name, columns, convert=None)` (2 Dec, tk_b38c808e1fcc): rewrites the catalogue row of the table and of its indexes (renamed by column position), and the rows only when `convert` is given. Rowids do not move. Columns are encoded before anything is written, so a refused ALTER changes nothing (before, the executor dropped the table, then failed to create it again: `--disk` 2415 of 2521, now 2482, the memory number).

## Rowids

Per table, the next rowid is the highest live rowid + 1 (1 for an empty table), as in SQLite without AUTOINCREMENT. Nothing is persisted for it: it is the last entry of the rowid B-tree. A row keeps its rowid when an update moves it to another page.

Since 2 Dec (tk_80d20d1d4992) a table has a **rowid B-tree** (the same `btree.py` as indexes): one entry per row,
values `(rowid,)`, and in the place of the rowid field `page << 16 | slot`. Opening a table reads nothing; a row
costs one descent of that tree and its heap page: on a 100,000-row file, open + seek an index + read the row = 7
pages read (`tests/test_btree.py`), insert + delete + update right after open on 20,000 rows = 10
(`tests/test_rowid_map.py`). A new heap page is linked right after the first page of the table, so the page an
insert tries first is found without walking the chain; free room is only reused in pages already read since open.
`scan` takes the list of `(rowid, place)` from the tree first and asks the tree again for a row only if something
moved meanwhile, so it is safe to update or delete while scanning.

Tables of older files (3-value catalogue row) and the catalogue itself keep the old way: their pages are read once
on open to build `rowid -> (page, slot)` in memory. Nothing converts an old table yet.

Price, measured 2 Dec on one machine (`bench/rowid_bench.py`, old code vs new, twice each): 100,000 rows through
storage in one commit 1.73-2.27 s before, 2.74-3.27 s now (each row is also a B-tree entry). Through SQL the cost
is lost in the noise: 5,000 INSERT one by one 7.27-8.44 s before, 7.47-7.90 s now; in one BEGIN 0.70-0.85 s before,
0.64 s now. Leaf inserts and deletes now edit the page in place instead of rewriting it, which also makes every
index cheaper to keep up to date.

## Not done

1. **The log costs one fsync more per commit.** Since 27 Nov (tk_5e07f62575b7, ORLA) `Pager.flush()` appends the page images (page 0 included) to `<file>-wal` and fsyncs it, then writes them in place and fsyncs the file, then empties the log (not synced: an old log replayed is harmless). Opening a file replays a whole commit left in the log. `tests/test_crash.py`: 0 of 15 cut commits torn, replay itself cut 0 of 16, killed process 0 of 6. Price, measured 27 Nov: 5,000 one-row commits 5.5-6.3 s against 2.9-3.3 s before; inside one BEGIN unchanged (0.32-0.35 s). Next: checkpoint lazily (reads from the log), one fsync per commit. Backups must copy the `-wal` file too. Rollback is still `pager.discard()`, in memory.
2. **Old tables are still read whole on open.** New tables have a rowid B-tree (see Rowids); a table created
   before 2 Dec does not get one until something rebuilds it. The rows themselves still live in a heap, not in the
   leaves of the tree as in SQLite: a row is two lookups (tree, then heap page), and `scan` reads in rowid order,
   not page order.
3. The page cache has no limit: every page read stays in memory.
4. `INTEGER PRIMARY KEY` as an alias of the rowid: storage accepts no rowid from the caller yet (`Heap.insert(rowid, ...)` can, `HeapStorage.insert` does not expose it).
5. One process, one connection. No file lock.
