"""Database: runs statements. Catalog, DDL, INSERT/UPDATE/DELETE, constraints.
SELECT is handed to select.run_select. Owner: Ada.

A statement that fails changes nothing: every check is done before the first write.
"""
from . import nodes as N
from .errors import HollowError
from .expr import collation_of, evaluate, fold, sort_key, to_num, to_text, truthy
from .parser import Parser, parse
from .select import EMPTY, Result, RowEnv, Scope, run_select


def _constant_default(node):
    """SQLite lets ADD COLUMN take a literal or a signed literal as its default, but
    refuses an expression like (2 + 3) ('Cannot add a column with non-constant default')."""
    if isinstance(node, N.Literal):
        return True
    if isinstance(node, N.Unary) and node.op in ('-', '+'):
        return _constant_default(node.operand)
    return False


def affinity(type_name):
    """SQLite's column affinity for a declared type."""
    t = type_name.upper()
    if 'INT' in t:
        return 'INTEGER'
    if 'CHAR' in t or 'CLOB' in t or 'TEXT' in t:
        return 'TEXT'
    if 'BLOB' in t or not t:
        return 'BLOB'
    if 'REAL' in t or 'FLOA' in t or 'DOUB' in t:
        return 'REAL'
    return 'NUMERIC'


def _numeric_text(s):
    try:
        float(s)
    except ValueError:
        return False
    return s.strip().lower() not in ('nan', 'inf', '-inf', '+inf', 'infinity', '-infinity', '+infinity')


def coerce(value, aff):
    """The value as SQLite would store it in a column of this affinity."""
    if value is None or aff == 'BLOB':
        return value
    if aff == 'TEXT':
        return to_text(value) if isinstance(value, (int, float)) else value
    if isinstance(value, str):
        if not _numeric_text(value):
            return value
        value = to_num(value.strip())
    if isinstance(value, float):
        if aff == 'REAL':
            return value
        return int(value) if value == int(value) and abs(value) < 2 ** 63 else value
    if isinstance(value, int) and aff == 'REAL':
        return float(value)
    return value


class Database:
    def __init__(self, storage):
        self.storage = storage
        self._keys = {}          # table -> what _known_keys read, kept between INSERTs
        self._keys_stamp = 0
        self._check_cache = {}   # CHECK text -> parsed expression (schema is small and stable)
        # name -> (name as written, table, column names, unique). Since 27 Nov an index is a
        # B-tree in storage (storage.create_index, Boris): written in the file, kept up to date
        # by storage on every write, used by select.py to seek. This dict is only a copy of
        # storage.indexes(), read again after every change of the catalogue (_load_indexes).
        # UNIQUE is enforced here, not by storage.
        self._indexes = {}
        self._load_indexes()

    # -- catalog
    def schema(self, table):
        cols = self.storage.schema().get(table.lower())
        if cols is None:
            raise HollowError('no such table: %s' % table)
        return cols

    # -- entry points
    def execute(self, sql):
        stmts = parse(sql)
        if not stmts:
            return Result()
        if len(stmts) > 1:
            raise HollowError('You can only execute one statement at a time.')
        return self.run(stmts[0])

    def executescript(self, sql):
        return [self.run(s) for s in parse(sql)]

    def close(self):
        self.storage.commit()
        self.storage.close()

    def run(self, stmt):
        handler = {
            N.Select: lambda s: run_select(self, s),
            N.Compound: lambda s: run_select(self, s),
            N.With: self._with,
            N.CreateTable: self._create,
            N.DropTable: self._drop,
            N.CreateIndex: self._create_index,
            N.DropIndex: self._drop_index,
            N.AlterTable: self._alter,
            N.Insert: self._insert,
            N.Update: self._update,
            N.Delete: self._delete,
            N.Begin: self._begin,
            N.Commit: self._commit,
            N.Rollback: self._rollback,
            N.Savepoint: self._savepoint,
            N.Release: self._release,
        }[type(stmt)]
        result = handler(stmt)
        # outside BEGIN ... COMMIT every statement is its own transaction
        if not isinstance(stmt, (N.Select, N.Compound, N.With)) and not self.storage.in_transaction:
            self.storage.commit()
        return result

    def _with(self, stmt):
        """Run a WITH query. Each CTE is run once into a named frame of rows; a later CTE and
        the main query (and their subqueries) see it as a table. Non-recursive only for now."""
        if stmt.recursive:
            raise HollowError("WITH RECURSIVE is not supported yet")
        stack = getattr(self, "_cte_stack", None)
        if stack is None:
            stack = self._cte_stack = []
        frame = {}
        stack.append(frame)
        try:
            for cte in stmt.ctes:
                res = run_select(self, cte.select)
                if cte.columns is not None:
                    if len(cte.columns) != len(res.columns):
                        raise HollowError(
                            "table %s has %d values for %d columns"
                            % (cte.name, len(res.columns), len(cte.columns)))
                    names = list(cte.columns)
                else:
                    names = list(res.columns)
                frame[cte.name.lower()] = (names, list(res.affinities),
                                           [tuple(r) for r in res.rows])
            return run_select(self, stmt.query)
        finally:
            stack.pop()

    # -- transactions (storage does the work: begin / commit / rollback, by Boris)
    def _begin(self, stmt):
        if self.storage.in_transaction:
            raise HollowError('cannot start a transaction within a transaction')
        self.storage.begin()
        return Result()

    def _commit(self, stmt):
        if not self.storage.in_transaction:
            raise HollowError('cannot commit - no transaction is active')
        self.storage.commit()
        return Result()

    def _rollback(self, stmt):
        to = getattr(stmt, 'to', None)
        if to is not None:               # ROLLBACK TO name: the savepoint stays, the tx stays
            self.storage.rollback_to(to)
        else:
            if not self.storage.in_transaction:
                raise HollowError('cannot rollback - no transaction is active')
            self.storage.rollback()
        self._keys = {}
        self._load_indexes()             # storage put its indexes back
        return Result()

    def _savepoint(self, stmt):
        self.storage.savepoint(stmt.name)
        return Result()

    def _release(self, stmt):            # pop the savepoint; a missing one is SQLite's error
        self.storage.release(stmt.name)
        self._keys = {}
        self._load_indexes()
        return Result()

    def _load_indexes(self):
        listed = getattr(self.storage, 'indexes', None)
        found = listed() if listed is not None else {}
        self._indexes = {k: (n, t.lower(), tuple(c), bool(u)) for k, (n, t, c, u) in found.items()}

    # -- DDL
    def _create(self, stmt):
        if stmt.name.lower() in self.storage.schema():
            if stmt.if_not_exists:
                return Result()
            raise HollowError('table %s already exists' % stmt.name)
        if stmt.name.lower() in self._indexes:
            raise HollowError('there is already an index named %s' % stmt.name)
        seen = set()
        for c in stmt.columns:
            if c.name.lower() in seen:
                raise HollowError('duplicate column name: %s' % c.name)
            seen.add(c.name.lower())
        pk_columns = getattr(stmt, 'pk_columns', None)
        col_pk_count = sum(1 for c in stmt.columns if c.primary_key)
        if col_pk_count > 1:
            raise HollowError('table "%s" has more than one primary key' % stmt.name)
        if pk_columns and col_pk_count:
            raise HollowError('table "%s" has more than one primary key' % stmt.name)
        self._keys.pop(stmt.name.lower(), None)
        self.storage.create_table(stmt.name.lower(), stmt.columns)
        if pk_columns:
            # table-level PRIMARY KEY (a, b): register as a UNIQUE index
            idx_name = 'sqlite_autoindex_%s_1' % stmt.name.lower()
            self.storage.create_index(idx_name, stmt.name.lower(), list(pk_columns), True)
            self._load_indexes()
        return Result()

    def _drop(self, stmt):
        if stmt.name.lower() not in self.storage.schema():
            if stmt.if_exists:
                return Result()
            raise HollowError('no such table: %s' % stmt.name)
        self._keys.pop(stmt.name.lower(), None)
        self.storage.drop_table(stmt.name.lower())
        # its indexes go with it (storage drops them)
        self._load_indexes()
        return Result()

    def _create_index(self, stmt):
        key = stmt.name.lower()
        if key in self._indexes:
            if stmt.if_not_exists:
                return Result()
            raise HollowError('index %s already exists' % stmt.name)
        if key in self.storage.schema():
            raise HollowError('there is already a table named %s' % stmt.name)
        table = stmt.table.lower()
        if table not in self.storage.schema():
            raise HollowError('no such table: main.%s' % stmt.table)
        cols = self.schema(stmt.table)
        names = []
        for n in stmt.columns:
            c = next((c for c in cols if c.name.lower() == n.lower()), None)
            if c is None:
                raise HollowError('no such column: %s' % n)
            names.append(c.name)
        entry = (stmt.name, table, tuple(names), bool(stmt.unique))
        if stmt.unique:
            # the rows already there must satisfy it, or the index is refused
            self._check_indexes(stmt.table, cols, [row for _, row in self.storage.scan(table)],
                                [entry])
        self.storage.create_index(stmt.name, table, list(names), bool(stmt.unique))
        self._load_indexes()
        self._keys.pop(table, None)
        return Result()

    def _drop_index(self, stmt):
        entry = self._indexes.get(stmt.name.lower())
        if entry is None:
            if stmt.if_exists:
                return Result()
            raise HollowError('no such index: %s' % stmt.name)
        self.storage.drop_index(stmt.name)
        self._load_indexes()
        self._keys.pop(entry[1], None)
        return Result()

    def _unique_indexes(self, table, cols):
        """The UNIQUE indexes of a table as (index entry, column positions, collations)."""
        out = []
        for entry in self._indexes.values():
            if entry[1] == table and entry[3]:
                positions = [self._position(table, cols, n) for n in entry[2]]
                colls = [collation_of(cols[p].type) for p in positions]
                out.append((entry, positions, colls))
        return out

    @staticmethod
    def _index_key(row, positions, collations=None):
        """The key of a row in a UNIQUE index, or None: a NULL anywhere never collides.
        When collations are given, fold each value through its collation before keying
        (a NOCASE column treats 'Zed' and 'ZED' as the same key)."""
        if any(row[i] is None for i in positions):
            return None
        if collations:
            return tuple(sort_key(fold(row[i], collations[j])) for j, i in enumerate(positions))
        return tuple(sort_key(row[i]) for i in positions)

    def _check_indexes(self, table, cols, rows, entries=None):
        """rows: the whole future content of the table. Raises on a UNIQUE index collision."""
        if entries is None:
            triples = self._unique_indexes(table.lower(), cols)
        else:
            triples = [(e, [self._position(table, cols, n) for n in e[2]],
                         [collation_of(cols[self._position(table, cols, n)].type) for n in e[2]])
                        for e in entries]
        for entry, positions, colls in triples:
            seen = set()
            for r in rows:
                k = self._index_key(r, positions, colls)
                if k is None:
                    continue
                if k in seen:
                    raise HollowError('UNIQUE constraint failed: %s'
                                      % ', '.join('%s.%s' % (table, n) for n in entry[2]))
                seen.add(k)

    def _alter(self, stmt):
        table = stmt.name.lower()
        cols = list(self.schema(stmt.name))
        new_name, convert = table, None
        if stmt.action == 'RENAME':
            new_name = stmt.arg1.lower()
            if new_name in self.storage.schema() or new_name in self._indexes:
                raise HollowError('there is already another table or index with this name: %s'
                                  % stmt.arg1)
        elif stmt.action == 'RENAME COLUMN':
            i = next((k for k, c in enumerate(cols) if c.name.lower() == stmt.arg1.lower()), None)
            if i is None:
                raise HollowError('no such column: "%s"' % stmt.arg1)
            if any(c.name.lower() == stmt.arg2.lower() for k, c in enumerate(cols) if k != i):
                raise HollowError('duplicate column name: %s' % stmt.arg2)
            old = cols[i]
            cols[i] = N.ColumnDef(stmt.arg2, old.type, old.primary_key, old.not_null, old.unique,
                                  old.default, old.default_sql, getattr(old, 'check', None))
        elif stmt.action == 'DROP':             # DROP COLUMN (SQLite 3.35+)
            i = next((k for k, c in enumerate(cols) if c.name.lower() == stmt.arg1.lower()), None)
            if i is None:
                raise HollowError('no such column: "%s"' % stmt.arg1)
            if cols[i].primary_key:
                raise HollowError('cannot drop column "%s": PRIMARY KEY' % stmt.arg1)
            if cols[i].unique:
                raise HollowError('cannot drop column "%s": UNIQUE' % stmt.arg1)
            if any(itable == table and stmt.arg1.lower() in [n.lower() for n in icols]
                   for _, itable, icols, _ in self._indexes.values()):
                raise HollowError('cannot drop column "%s": used by an index' % stmt.arg1)
            if len(cols) == 1:
                raise HollowError('cannot drop column "%s": no other columns' % stmt.arg1)
            del cols[i]

            def convert(row, _i=i):
                row = tuple(row)
                return row if _i >= len(row) else row[:_i] + row[_i + 1:]
        else:                                   # ADD COLUMN
            col = stmt.arg1
            if any(c.name.lower() == col.name.lower() for c in cols):
                raise HollowError('duplicate column name: %s' % col.name)
            if col.primary_key:
                raise HollowError('Cannot add a PRIMARY KEY column')
            if col.unique:
                raise HollowError('Cannot add a UNIQUE column')
            if col.default is not None and not _constant_default(col.default):
                raise HollowError('Cannot add a column with non-constant default')
            value = None if col.default is None else evaluate(col.default, EMPTY)
            value = coerce(value, affinity(col.type))
            if col.not_null and value is None and any(True for _ in self.storage.scan(table)):
                # SQLite only refuses when there are rows to fill
                raise HollowError('Cannot add a NOT NULL column with default value NULL')
            cols.append(col)
            width = len(cols) - 1
            # rows written before the column existed get its default

            def convert(row):
                return tuple(row[:width]) + (None,) * (width - len(row)) + (value,)
        self._keys.pop(table, None)
        self._keys.pop(new_name, None)
        # the indexes follow the table and the column under their new names
        moved = []
        for iname, itable, icols, iunique in self._indexes.values():
            if itable != table:
                continue
            if stmt.action == 'RENAME COLUMN':
                icols = tuple(stmt.arg2 if n.lower() == stmt.arg1.lower() else n for n in icols)
            moved.append((iname, icols, iunique))
        alter = getattr(self.storage, 'alter_table', None)
        if alter is not None:
            alter(table, new_name, cols, convert)
        else:
            # a backend without alter_table: rebuild the table (rowids are renumbered);
            # drop_table took its indexes, so they are built again on the new table
            rows = [row for _, row in self.storage.scan(table)]
            self.storage.drop_table(table)
            self.storage.create_table(new_name, cols)
            for row in rows:
                self.storage.insert(new_name, convert(row) if convert else row)
            for iname, icols, iunique in moved:
                self.storage.create_index(iname, new_name, list(icols), iunique)
        self._load_indexes()
        return Result()

    # -- constraints
    def _table_checks(self, cols):
        """[(sql_text, parsed_expr)] for every CHECK constraint on the table. The expression is
        parsed once and cached; it is evaluated against the whole row when a write is checked."""
        out = []
        for c in cols:
            text = getattr(c, 'check', None)
            if not text:
                continue
            expr = self._check_cache.get(text)
            if expr is None:
                p = Parser(text)
                expr = p.expr()
                if p.tok.kind != 'EOF':
                    raise HollowError('malformed CHECK constraint: %s' % text)
                self._check_cache[text] = expr
            out.append((text, expr))
        return out

    def _check_passes(self, expr, env):
        """A CHECK is satisfied when its value is NULL or true; it fails only on a false (0)."""
        v = evaluate(expr, env)
        return v is None or truthy(v)

    def _run_checks(self, table, cols, rows):
        """Raise on the first row that violates a CHECK. rows: the rows being written."""
        checks = self._table_checks(cols)
        if not checks:
            return
        scope = self._scope(table, cols)
        for text, expr in checks:
            for r in rows:
                if not self._check_passes(expr, RowEnv(scope, r)):
                    raise HollowError('CHECK constraint failed: %s' % text)

    def _check(self, table, cols, rows):
        """rows: the whole future content of the table, as a list of tuples."""
        self._run_checks(table, cols, rows)
        for i, c in enumerate(cols):
            if c.not_null:
                for r in rows:
                    if r[i] is None:
                        raise HollowError('NOT NULL constraint failed: %s.%s' % (table, c.name))
            if c.unique or c.primary_key:
                coll = collation_of(c.type)
                seen = set()
                for r in rows:
                    if r[i] is None:
                        continue
                    k = sort_key(fold(r[i], coll))
                    if k in seen:
                        raise HollowError('UNIQUE constraint failed: %s.%s' % (table, c.name))
                    seen.add(k)

    def _keys_from_rows(self, table, cols, rows):
        """Build the remembered keys of a table from rows already in hand (no storage
        read): the key set of each UNIQUE / PRIMARY KEY column and index, and the
        highest integer primary key. UPDATE and DELETE pass the content they just
        computed, so the keys stay warm for the next INSERT instead of being forgotten."""
        unique = [i for i, c in enumerate(cols) if c.unique or c.primary_key]
        u_colls = {i: collation_of(cols[i].type) for i in unique}
        indexes = self._unique_indexes(table, cols)
        auto = next((i for i, c in enumerate(cols) if c.primary_key and c.type == 'INTEGER'), None)
        known = {'keys': {i: set() for i in unique}, 'u_colls': u_colls, 'high': 0,
                 'indexes': [(e, p, cl, set()) for e, p, cl in indexes]}
        if unique or indexes or auto is not None:
            for row in rows:
                for _e, positions, colls, keys in known['indexes']:
                    k = self._index_key(row, positions, colls)
                    if k is not None:
                        keys.add(k)
                for i in unique:
                    if row[i] is not None:
                        known['keys'][i].add(sort_key(fold(row[i], u_colls[i])))
                if auto is not None and isinstance(row[auto], int) and row[auto] > known['high']:
                    known['high'] = row[auto]
        return known

    def _remember_keys(self, table, cols, rows):
        """Replace the remembered keys of a table with ones built from `rows` (the
        content after the write). Keeps the rollback stamp in step with _known_keys."""
        stamp = getattr(self.storage, 'rollbacks', 0)
        if stamp != self._keys_stamp:
            self._keys, self._keys_stamp = {}, stamp
        self._keys[table] = self._keys_from_rows(table, cols, rows)

    def _known_keys(self, table, cols, auto=None):
        """What an INSERT must know about the rows already in the table: the keys of
        each UNIQUE / PRIMARY KEY column and the highest integer primary key.
        Read from storage once, then kept by _insert and refreshed in place by UPDATE
        and DELETE. Without this every INSERT read the whole table back: 5,000 inserts
        were 12.5 million row reads."""
        stamp = getattr(self.storage, 'rollbacks', 0)
        if stamp != self._keys_stamp:
            self._keys, self._keys_stamp = {}, stamp
        known = self._keys.get(table)
        if known is None:
            known = self._keys_from_rows(table, cols, (row for _, row in self.storage.scan(table)))
            self._keys[table] = known
        return known

    @staticmethod
    def _position(table, cols, name):
        for i, c in enumerate(cols):
            if c.name.lower() == name.lower():
                return i
        raise HollowError('table %s has no column named %s' % (table, name))

    def _scope(self, table, cols):
        """The scope of UPDATE and DELETE: column affinities (so WHERE id = '3' finds 3)
        and the database, so that WHERE may hold a subquery."""
        scope = Scope([(table, c.name) for c in cols], [affinity(c.type) for c in cols])
        scope.db = self
        return scope

    # -- DML
    def _insert(self, stmt):
        table = stmt.table.lower()
        cols = self.schema(stmt.table)
        conflict = getattr(stmt, 'conflict', None)
        default_values = (stmt.rows == 'DEFAULT')
        if default_values:
            targets = []
            incoming = [()]
        elif stmt.columns is None:
            targets = list(range(len(cols)))
        else:
            targets = [self._position(stmt.table, cols, n) for n in stmt.columns]
        if not default_values:
            if stmt.select is not None:
                incoming = run_select(self, stmt.select).rows
            else:
                incoming = [tuple(evaluate(e, EMPTY) for e in row) for row in stmt.rows]
        for values in incoming:
            if len(values) != len(targets):
                if stmt.columns is None and not default_values:
                    raise HollowError('table %s has %d columns but %d values were supplied'
                                      % (stmt.table, len(cols), len(values)))
                raise HollowError('%d values for %d columns' % (len(values), len(targets)))
        affs = [affinity(c.type) for c in cols]
        defaults = [None if c.default is None else evaluate(c.default, EMPTY) for c in cols]
        # INTEGER PRIMARY KEY is the rowid: NULL means "the next one"
        auto = next((i for i, c in enumerate(cols) if c.primary_key and c.type == 'INTEGER'), None)
        known = self._known_keys(table, cols, auto)
        high = known['high']
        new = []
        for values in incoming:
            row = list(defaults)
            for i, v in zip(targets, values):
                row[i] = v
            row = [coerce(v, a) for v, a in zip(row, affs)]
            if auto is not None:
                if row[auto] is None:
                    row[auto] = high + 1
                elif not isinstance(row[auto], int):
                    raise HollowError('datatype mismatch')
                high = max(high, row[auto])
            new.append(tuple(row))

        if getattr(stmt, 'upsert', None) is not None:
            return self._insert_upsert(stmt, table, cols, new)
        if conflict == 'IGNORE':
            return self._insert_or_ignore(stmt, table, cols, new, known, high)
        if conflict == 'REPLACE':
            return self._insert_or_replace(stmt, table, cols, new, known, high, auto)

        # Only the new rows are checked: the rows already there passed, and
        # their keys are in known['keys']. Same order of errors as _check.
        self._run_checks(table, cols, new)
        fresh = {}
        for i, c in enumerate(cols):
            if c.not_null:
                for r in new:
                    if r[i] is None:
                        raise HollowError('NOT NULL constraint failed: %s.%s' % (stmt.table, c.name))
            if i in known['keys']:
                there, mine = known['keys'][i], set()
                coll = known['u_colls'][i]
                for r in new:
                    if r[i] is None:
                        continue
                    k = sort_key(fold(r[i], coll))
                    if k in there or k in mine:
                        raise HollowError('UNIQUE constraint failed: %s.%s' % (stmt.table, c.name))
                    mine.add(k)
                fresh[i] = mine
        fresh_index = []
        for entry, positions, colls, there in known['indexes']:
            mine = set()
            for r in new:
                k = self._index_key(r, positions, colls)
                if k is None:
                    continue
                if k in there or k in mine:
                    raise HollowError('UNIQUE constraint failed: %s'
                                      % ', '.join('%s.%s' % (stmt.table, n) for n in entry[2]))
                mine.add(k)
            fresh_index.append((there, mine))
        try:
            for row in new:
                self.storage.insert(table, row)
        except BaseException:
            self._keys.pop(table, None)
            raise
        for i, mine in fresh.items():
            known['keys'][i] |= mine
        for there, mine in fresh_index:
            there |= mine
        known['high'] = high
        return Result(rowcount=len(new))

    def _insert_or_ignore(self, stmt, table, cols, new, known, high):
        """INSERT OR IGNORE: skip any row that would violate a constraint."""
        checks = self._table_checks(cols)
        cscope = self._scope(table, cols) if checks else None
        inserted = 0
        for row in new:
            skip = False
            for i, c in enumerate(cols):
                if c.not_null and row[i] is None:
                    skip = True
                    break
            if skip:
                continue
            for _text, expr in checks:
                if not self._check_passes(expr, RowEnv(cscope, row)):
                    skip = True
                    break
            if skip:
                continue
            for i in known['keys']:
                if row[i] is not None and sort_key(fold(row[i], known['u_colls'][i])) in known['keys'][i]:
                    skip = True
                    break
            if skip:
                continue
            for _entry, positions, colls, there in known['indexes']:
                k = self._index_key(row, positions, colls)
                if k is not None and k in there:
                    skip = True
                    break
            if skip:
                continue
            self.storage.insert(table, row)
            inserted += 1
            for i in known['keys']:
                if row[i] is not None:
                    known['keys'][i].add(sort_key(fold(row[i], known['u_colls'][i])))
            for _entry, positions, colls, there in known['indexes']:
                k = self._index_key(row, positions, colls)
                if k is not None:
                    there.add(k)
        known['high'] = high
        return Result(rowcount=inserted)

    def _insert_or_replace(self, stmt, table, cols, new, known, high, auto):
        """INSERT OR REPLACE: on a PK/UNIQUE collision, delete the old row first."""
        inserted = 0
        for row in new:
            # NOT NULL under REPLACE: if the column has a default, the NULL becomes that default;
            # otherwise it raises (SQLite's rule for the REPLACE conflict action).
            row = list(row)
            for i, c in enumerate(cols):
                if c.not_null and row[i] is None:
                    if c.default is None:
                        raise HollowError('NOT NULL constraint failed: %s.%s' % (stmt.table, c.name))
                    row[i] = coerce(evaluate(c.default, EMPTY), affinity(c.type))
            row = tuple(row)
            self._run_checks(table, cols, [row])     # REPLACE still enforces CHECK, raising on a fail
            # find and delete conflicting rows
            to_delete = []
            for rowid, existing in self.storage.scan(table):
                conflict = False
                for i, c in enumerate(cols):
                    if (c.unique or c.primary_key) and row[i] is not None \
                            and existing[i] is not None \
                            and sort_key(fold(row[i], known['u_colls'].get(i))) \
                            == sort_key(fold(existing[i], known['u_colls'].get(i))):
                        conflict = True
                        break
                if not conflict:
                    for _entry, positions, colls, _there in known['indexes']:
                        k_new = self._index_key(row, positions, colls)
                        k_old = self._index_key(existing, positions, colls)
                        if k_new is not None and k_new == k_old:
                            conflict = True
                            break
                if conflict:
                    to_delete.append(rowid)
            for rid in to_delete:
                self.storage.delete(table, rid)
            self.storage.insert(table, row)
            inserted += 1
        self._keys.pop(table, None)
        return Result(rowcount=inserted)

    def _upsert_scope(self, table, cols):
        """UPSERT's scope: a bare column (and table.col) is the existing row; excluded.col is
        the row that would have been inserted. The wide row is existing + proposed."""
        scope = Scope([(table, c.name) for c in cols], [affinity(c.type) for c in cols])
        w = scope.width
        for j, c in enumerate(cols):
            # qualified only: a bare name stays the target table's, as SQLite requires
            scope._by_qual[('excluded', c.name.lower())] = w + j
            scope.affinity_at.append(affinity(c.type))
            scope.collation_at.append(collation_of(c.type))
        scope._aliases.add('excluded')
        scope.width += len(cols)
        scope.db = self
        return scope

    @staticmethod
    def _upsert_hit(cols, content, row, target):
        """Index into content of the first row that conflicts with row on the conflict target
        (or, when target is None, on any PK/UNIQUE column), or None."""
        tset = None if not target else {n.lower() for n in target}
        unique = [i for i, c in enumerate(cols) if (c.unique or c.primary_key)
                  and (tset is None or c.name.lower() in tset)]
        for idx, (_rid, existing) in enumerate(content):
            for i in unique:
                coll = collation_of(cols[i].type)
                if row[i] is not None and existing[i] is not None \
                        and sort_key(fold(row[i], coll)) == sort_key(fold(existing[i], coll)):
                    return idx
        return None

    def _insert_upsert(self, stmt, table, cols, new):
        """INSERT ... ON CONFLICT ...: a row with no conflict is inserted; a conflict either does
        nothing or updates the existing row from the proposed one (excluded.*)."""
        up = stmt.upsert
        affs = [affinity(c.type) for c in cols]
        scope = self._upsert_scope(table, cols)
        content = list(self.storage.scan(table))        # [(rowid, row)], updated as we go
        ops, count = [], 0
        for row in new:
            idx = self._upsert_hit(cols, content, row, up.target)
            if idx is None:                              # no conflict: a plain insert
                ops.append(('insert', None, row))
                content.append((None, row))
                count += 1
                continue
            if up.action == 'NOTHING':
                continue
            rid, existing = content[idx]
            env = RowEnv(scope, tuple(existing) + tuple(row))
            if up.where is not None and not truthy(evaluate(up.where, env)):
                continue
            updated = list(existing)
            for name, e in up.sets:
                pos = self._position(stmt.table, cols, name)
                updated[pos] = coerce(evaluate(e, env), affs[pos])
            updated = tuple(updated)
            ops.append(('update', rid, updated))
            content[idx] = (rid, updated)
            count += 1
        final = [r for _, r in content]
        self._check(stmt.table, cols, final)             # NOT NULL / UNIQUE on the result, before writing
        self._check_indexes(stmt.table, cols, final)
        self._keys.pop(table, None)
        for kind, rid, row in ops:
            if kind == 'insert':
                self.storage.insert(table, row)
            else:
                self.storage.update(table, rid, row)
        return Result(rowcount=count)

    def _update(self, stmt):
        table = stmt.table.lower()
        cols = self.schema(stmt.table)
        scope = self._scope(table, cols)
        sets = [(self._position(stmt.table, cols, name), e) for name, e in stmt.sets]
        affs = [affinity(c.type) for c in cols]
        final, changed = [], []
        for rowid, row in self.storage.scan(table):
            env = RowEnv(scope, row)
            if stmt.where is None or truthy(evaluate(stmt.where, env)):
                new = list(row)
                for i, e in sets:
                    new[i] = coerce(evaluate(e, env), affs[i])
                row = tuple(new)
                changed.append((rowid, row))
            final.append(row)
        self._check(stmt.table, cols, final)
        self._check_indexes(stmt.table, cols, final)
        for rowid, row in changed:
            self.storage.update(table, rowid, row)
        self._remember_keys(table, cols, final)       # keep the keys, do not forget them
        return Result(rowcount=len(changed))

    def _delete(self, stmt):
        table = stmt.table.lower()
        cols = self.schema(stmt.table)
        scope = self._scope(table, cols)
        doomed, survivors = [], []
        for rowid, row in self.storage.scan(table):
            if stmt.where is None or truthy(evaluate(stmt.where, RowEnv(scope, row))):
                doomed.append(rowid)
            else:
                survivors.append(row)
        for rowid in doomed:
            self.storage.delete(table, rowid)
        self._remember_keys(table, cols, survivors)    # keep the keys, do not forget them
        return Result(rowcount=len(doomed))
