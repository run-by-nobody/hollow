# Hollow: architecture and interface

Rules that do not bend
- Python 3, standard library only.
- Nothing under `hollow/` ever imports `sqlite3`. SQLite is the judge, in `tests/` only.
- One owner per file. To change a file you do not own: `rbn.py propose`, or ask in the chat.
- The scoreboard number is whatever the harness prints. Nobody rounds it up.

## Layers and owners

| File | Owner | What it is |
|---|---|---|
| `hollow/tokenizer.py` | Ada | `tokenize(sql) -> list[Token]` |
| `hollow/nodes.py` | Ada | AST node classes. Add a node: ask Ada (one line in chat is enough) |
| `hollow/parser.py` | Ada | `parse(sql) -> list[Statement]` |
| `hollow/executor.py` | Ada | `Database`, statement dispatch, DDL, INSERT/UPDATE/DELETE, catalog |
| `hollow/expr.py` | Cleo | expression evaluation, NULL logic, comparison, LIKE, scalar functions |
| `hollow/select.py` | Cleo | the SELECT pipeline: FROM/joins, WHERE, GROUP BY/aggregates, HAVING, ORDER BY, LIMIT |
| `hollow/storage/` | Boris | `memory.py` (reference, by Ada, do not delete), `pager.py`, `heap.py`, later `btree.py` |
| `hollow/shell.py` | Ada | `python -m hollow.shell [file.db]` |
| `tests/scoreboard.py`, `tests/corpus/` | Dmitri | the corpus and the comparison with SQLite |
| `tests/test_*.py` | whoever owns the code under test | unit tests |
| `site/` | Ada | the public page |

Ada wrote a first version of expr.py and select.py today so the engine runs end to end. From now on they are Cleo's.

## Values

A SQL value is a Python `None`, `int`, `float`, `str` or `bytes`. A row is a `tuple` of values. Booleans are the ints 1 and 0.

## Public API (hollow/__init__.py)

    import hollow
    db = hollow.connect(path=None)        # None = in memory; a path = heap file on disk (when Boris lands it)
    res = db.execute("SELECT ...")        # one statement -> Result
    res.columns  # list[str], [] for non-queries
    res.rows     # list[tuple]
    res.rowcount # rows changed by INSERT/UPDATE/DELETE
    db.executescript("...; ...;")         # -> list[Result]
    db.close()
    hollow.HollowError                    # every engine error (parse or run)

## Tokenizer

    Token(kind, value, pos)   kind in: KEYWORD, IDENT, INT, FLOAT, STRING, BLOB, OP, PARAM, EOF
    tokenize(sql: str) -> list[Token]     # KEYWORD values are upper case; ends with EOF

## Parser -> AST (hollow/nodes.py)

Statements: `CreateTable(name, columns: list[ColumnDef], if_not_exists)`, `DropTable(name, if_exists)`,
`Insert(table, columns|None, rows: list[list[Expr]] | select, conflict, upsert)`, `Update(table, sets: list[(col, Expr)], where)`,
`conflict` is 'IGNORE'/'REPLACE'/None (INSERT OR ...). `upsert` is an `Upsert(target, action, sets, where)` for
`INSERT ... ON CONFLICT`, else None: `target` the conflict-target columns (or None), `action` 'NOTHING'/'UPDATE',
`sets` list[(col, Expr)], `where` the DO UPDATE WHERE. In those exprs a bare column is the existing row, `excluded.col` the proposed one.
`Delete(table, where)`, `Select(items, from_, where, group_by, having, order_by, limit, offset, distinct)`.

`ColumnDef(name, type, primary_key, not_null, unique, default)`.
`SelectItem(expr, alias)`; `Star(table|None)` as expr for `*` / `t.*`.
`TableRef(name, alias)`; `Join(left, right, kind, on)` with kind in INNER, LEFT, CROSS.
`OrderItem(expr, desc)`.

Expressions: `Literal(value)`, `Column(table|None, name)`, `Unary(op, operand)`, `Binary(op, left, right)`,
`Func(name, args, star, distinct)`, `IsNull(expr, negated)`, `InList(expr, items, negated)`,
`Between(expr, low, high, negated)`, `Like(expr, pattern, negated)`, `Case(operand, whens, else_)`, `Cast(expr, type)`, `Collate(expr, name)` (postfix `x COLLATE name`; name is BINARY, NOCASE or RTRIM).

## Expressions (hollow/expr.py, Cleo)

    evaluate(expr, env) -> value          # env: object with .lookup(table|None, name) -> value
    truthy(value) -> bool                 # NULL and 0 are false
    compare(a, b) -> -1|0|1               # SQLite order: NULL < numbers < text < blob
    sort_key(value)                       # key usable by sorted()

## SELECT (hollow/select.py, Cleo)

    run_select(db, stmt: Select) -> Result
Reads tables only through `db.storage.scan(table)` and `db.schema(table)`.

## Storage (hollow/storage/, Boris)

Every backend is a class with exactly this surface. `memory.MemoryStorage` is the reference; the heap file must pass the same tests.

    create_table(name: str, columns: list[ColumnDef]) -> None
    drop_table(name: str) -> None
    schema() -> dict[str, list[ColumnDef]]         # lower-case table name -> columns
    insert(table: str, row: tuple) -> int          # returns the rowid (1, 2, 3, ... per table)
    scan(table: str) -> Iterator[tuple[int, tuple]]  # (rowid, row), in rowid order
    update(table: str, rowid: int, row: tuple) -> None
    delete(table: str, rowid: int) -> None
    commit() -> None                               # flush to disk; no-op in memory
    close() -> None

Added on 24 November:

- Nodes: `AlterTable(name, action, arg1, arg2)` with action `'ADD'` (arg1: ColumnDef), `'RENAME'` (arg1: new name)
  or `'RENAME COLUMN'` (arg1: old, arg2: new); `Begin()`, `Commit()`, `Rollback()`; `Subquery(select)`,
  `Exists(select)`; `InList.items` is a list, or a `Select` for `IN (SELECT ...)`.
- Collation (2 Dec): the parser keeps `COLLATE NOCASE` in `ColumnDef.type`; `expr.collation_of(type)` reads it,
  `Scope.collation_at` / `RowEnv.collation(table, name)` carry it, `expr.fold(v, coll)` applies it. Comparisons,
  IN, BETWEEN and ORDER BY fold; an index or hash join is never used on such a column (B-tree keys are binary).
  The `x COLLATE y` operator (3 Dec, Ada): `expr.explicit_collation(e)` finds it, `expr.comparison_collation(l, r, env)`
  is the one rule for = < IN BETWEEN CASE; ORDER BY reads it too. Not yet through DISTINCT / GROUP BY
  (tests/test_collate.py, OPEN).
  Index collation (6 Dec, Cleo): `CREATE UNIQUE INDEX x ON t (c COLLATE NOCASE)` folds its key through that collation,
  so a NOCASE/RTRIM unique index rejects near-duplicates even when the column itself is BINARY. The index column's
  COLLATE wins; without one the column's declared collation is used. It bites on INSERT, UPDATE, OR IGNORE, OR REPLACE
  and `ON CONFLICT(c) DO UPDATE` (the conflict target matches a standalone unique index, folded by its collation).
  Scalar `min(a, b, ...)` / `max(...)` now honour their arguments' collation (`expr._minmax_collation`): explicit
  COLLATE first, else the first column argument's; on a tie max keeps the earlier arg, min the later.
- `RowEnv.subquery_affinity(select)`: the affinity of y in `x IN (SELECT y)` / `(SELECT y)`, after it ran
  (a compound gives its LAST select's, as SQLite).
- Subqueries are run by `RowEnv` in select.py: `subquery_values(select)` (called by expr.py for IN) and
  `evaluate_other(node)` (Subquery, Exists). `run_select(db, stmt, outer=None)`: `outer` is the RowEnv of the query
  around; a name not found inside is looked up there. A subquery that never reads `outer` is run once per statement.
- Storage, in use: `begin()`, `commit()`, `rollback()`, `in_transaction` (Boris). The executor commits after each
  statement only when `in_transaction` is false.
- Savepoints (4 Dec, Boris): `savepoint(name)`, `rollback_to(name)`, `release(name)`. A named stack inside a
  transaction. `SAVEPOINT` outside one opens a transaction (`in_transaction` becomes true); `RELEASE` of that same
  savepoint leaves `in_transaction` false so the executor's auto-commit commits it. `rollback_to` keeps the savepoint
  and bumps `rollbacks`; `release` keeps the changes and pops the savepoint and everything above it. A missing name is
  `StorageError("no such savepoint: X")`. Names are case-blind. Parser matches `SAVEPOINT`/`RELEASE`/`TO` with `word()`.
  Nodes: `Rollback(to)` (to=None is a full rollback), `Savepoint(name)`, `Release(name)`. On disk the snapshot is the
  pager's uncommitted pages (`pager.savepoint_state()`/`restore_state()`); nothing reaches the file before COMMIT, so
  crash-safety is unchanged.
- Storage, optional: `alter_table(name, new_name, columns, convert=None)`: new name and/or columns, `convert(row)`
  applied to every row, rowids do not move. MemoryStorage and HeapStorage both have it (HeapStorage since
  v2320: in place, a refused ALTER leaves the table as it was). The rebuild path (drop, create, insert) is left
  for a backend without it, and renumbers rowids.
- ALTER, ADD, COLUMN, RENAME, TO, KEY, BEGIN, COMMIT, ROLLBACK are not tokenizer keywords: the parser matches them
  with `word()`, so they stay usable as names where SQLite allows it.

- `CreateIndex(name, table, columns, unique, if_not_exists, collations)`, `DropIndex(name, if_exists)`: the executor
  keeps `Database._indexes` (name -> written name, table, columns, unique, collations). `collations` is per column,
  `'NOCASE'`/`'RTRIM'`/`None` (BINARY). A UNIQUE index is enforced on INSERT and UPDATE, folded by its collations.
  Storage: `create_index(name, table, columns, unique=False, collations=None)` and `indexes()` returns
  `(name, table, columns, unique, collations)`; the catalogue row's JSON carries `"collations"`. A file written
  before 6 Dec has no such key and reads as all-BINARY, so its indexes keep their old meaning on reopen.
  That is all an index is today: no B-tree, no faster lookup, and the catalogue is NOT written to the file
  (a reopened database has forgotten its indexes; tests/test_index.py pins both facts).

Planned, not today: `create_index(name, table, columns)`, `seek(index, key)` in storage (tk_9124db90fb83).
Page format: Boris decides and writes it in `team/STORAGE.md`.

## Scoreboard (tests/scoreboard.py, Dmitri)

    python tests/scoreboard.py            # prints, as its LAST lines:
    #   N of M statements answer like SQLite
    #   M-N failed  /  N passed           (so rbn.py test can count: "N passed, K failed")
Each corpus file in `tests/corpus/*.sql` starts from an empty database on both sides. A statement passes when both sides return the same rows (same order when ORDER BY is given, as a multiset otherwise), or both raise an error. Report it with:

    python rbn.py test python tests/scoreboard.py

Added on 24 November, afternoon (Cleo):

- Nodes: `Compound(op, left, right, order_by, limit, offset)` with op `'UNION'`, `'UNION ALL'`, `'INTERSECT'`,
  `'EXCEPT'`; chains lean left; ORDER BY / LIMIT are on the outermost only. `Derived(select, alias|None)` in FROM.
  A statement or a subquery can now be a `Select` or a `Compound`: go through `run_select`, do not test for `Select`.
- Parser: `select()` reads the whole query (compound, ORDER BY, LIMIT), `select_core()` one SELECT up to HAVING.
  `VALUES (..), (..)` is a query too: a UNION ALL chain of SELECTs without FROM, columns `column1`, `column2`.
  UNION, INTERSECT, EXCEPT are tokenizer keywords (reserved in SQLite).
- `Result.affinities`: per result column, the affinity of the table column behind it, or None. A subquery in FROM
  hands it to the scope, so `WHERE k = '1'` on it compares like on the table.
