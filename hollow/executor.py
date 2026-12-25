"""Database: runs statements. Catalog, DDL, INSERT/UPDATE/DELETE, constraints.
SELECT is handed to select.run_select. Owner: Ada.

A statement that fails changes nothing: every check is done before the first write.
"""
from . import nodes as N
from .errors import HollowError
from .expr import collation_of, evaluate, fold, is_aggregate, sort_key, to_num, to_text, truthy
from .parser import Parser, parse
from .select import EMPTY, Result, RowEnv, Scope, _int_pk, _with_rowid, run_select


def _constant_default(node):
    """SQLite lets ADD COLUMN take a literal or a signed literal as its default, but
    refuses an expression like (2 + 3) ('Cannot add a column with non-constant default')."""
    if isinstance(node, N.Literal):
        return True
    if isinstance(node, N.Unary) and node.op in ('-', '+'):
        return _constant_default(node.operand)
    return False


ROWID = -1                                  # INSERT target: the rowid itself
ROWID_NAMES = ('rowid', 'oid', '_rowid_')


def _explicit_rowid(value):
    """The rowid written in an INSERT: NULL means the next one, text like '7' is 7."""
    if value is None:
        return None
    n = coerce(value, 'INTEGER')
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    if not isinstance(n, int) or isinstance(n, bool):
        raise HollowError('datatype mismatch')
    return n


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
        # No commit here: like SQLite, an open transaction is rolled back at close().
        # storage.close() does that for a file; a bare SAVEPOINT;RELEASE already committed.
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
        the main query (and their subqueries) see it as a table. A CTE whose body references
        its own name is run iteratively (see _run_recursive_cte), with or without the RECURSIVE
        keyword, since SQLite recurses whenever the name appears in its own definition."""
        stack = getattr(self, "_cte_stack", None)
        if stack is None:
            stack = self._cte_stack = []
        frame = {}
        stack.append(frame)
        try:
            for cte in stmt.ctes:
                key = cte.name.lower()
                if self._cte_is_recursive(cte.select, key):
                    cap = self._outer_row_cap(stmt, key) if len(stmt.ctes) == 1 else None
                    names, affs, rows = self._run_recursive_cte(cte, key, frame, cap)
                else:
                    res = run_select(self, cte.select)
                    if cte.columns is not None:
                        if len(cte.columns) != len(res.columns):
                            raise HollowError(
                                "table %s has %d values for %d columns"
                                % (cte.name, len(res.columns), len(cte.columns)))
                        names = list(cte.columns)
                    else:
                        names = list(res.columns)
                    affs = list(res.affinities)
                    rows = [tuple(r) for r in res.rows]
                frame[key] = (names, affs, rows)
            return run_select(self, stmt.query)
        finally:
            stack.pop()

    @staticmethod
    def _cte_is_recursive(select, key):
        """True when the select's body names `key` as a table anywhere (its own name): then
        the CTE is recursive. A plain CTE under WITH RECURSIVE never hits this."""
        found = []

        def walk(node):
            if found or node is None:
                return
            if isinstance(node, N.TableRef):
                if node.name.lower() == key:
                    found.append(True)
                return
            if isinstance(node, N.Node):
                for f in node.fields:
                    walk(getattr(node, f, None))
            elif isinstance(node, (list, tuple)):
                for x in node:
                    walk(x)

        walk(select)
        return bool(found)

    @staticmethod
    def _lit_int(node):
        """An integer literal's value, or None if the node is not a non-negative int literal."""
        return node.value if isinstance(node, N.Literal) and isinstance(node.value, int) else None

    @classmethod
    def _count_self_refs(cls, select, key):
        """How many times `key` appears as a table name in the select's body."""
        n = [0]

        def walk(node):
            if node is None:
                return
            if isinstance(node, N.TableRef):
                if node.name.lower() == key:
                    n[0] += 1
                return
            if isinstance(node, N.Node):
                for f in node.fields:
                    walk(getattr(node, f, None))
            elif isinstance(node, (list, tuple)):
                for x in node:
                    walk(x)

        walk(select)
        return n[0]

    @classmethod
    def _flatten_compound(cls, node):
        """A compound body as [(op, select), ...], left to right; the first op is None."""
        if isinstance(node, N.Compound):
            return cls._flatten_compound(node.left) + [(node.op, node.right)]
        return [(None, node)]

    @staticmethod
    def _build_compound(terms):
        """Rebuild a left-chained Compound (or a single Select) from flattened terms."""
        node = terms[0][1]
        for op, sel in terms[1:]:
            node = N.Compound(op, node, sel, None, None, None)
        return node

    @classmethod
    def _outer_row_cap(cls, stmt, key):
        """When the whole WITH query is just SELECT <cols> FROM <this recursive cte> LIMIT k
        (no WHERE/ORDER BY/GROUP BY/HAVING/DISTINCT/window/aggregate), the recursion only
        needs the first k (+offset) rows: return that count. This answers like SQLite's lazy
        LIMIT for an otherwise-unbounded body (SELECT n+1 FROM c read by LIMIT 3). Else None."""
        q = stmt.query
        if not isinstance(q, N.Select):
            return None
        if not isinstance(q.from_, N.TableRef) or q.from_.name.lower() != key:
            return None
        if getattr(q, "where", None) is not None:
            return None
        if q.group_by or q.having or q.order_by or q.distinct or q.window:
            return None
        if q.limit is None:
            return None

        found_agg = []

        def walk(node):
            if found_agg or node is None:
                return
            if is_aggregate(node):
                found_agg.append(True)
                return
            if isinstance(node, N.Node):
                for f in node.fields:
                    walk(getattr(node, f, None))
            elif isinstance(node, (list, tuple)):
                for x in node:
                    walk(x)

        for item in q.items:
            walk(getattr(item, "expr", None))
        if found_agg:
            return None

        def lit_int(node):
            return node.value if isinstance(node, N.Literal) and isinstance(node.value, int) else None

        lim = lit_int(q.limit)
        if lim is None or lim < 0:
            return None
        off = 0
        if q.offset is not None:
            off = lit_int(q.offset)
            if off is None or off < 0:
                return None
        return lim + off

    def _run_recursive_cte(self, cte, key, frame, cap=None):
        """Run a recursive CTE. The body is a compound: the terms that do not name the CTE
        are the anchor (run once to seed the table); the rest are the recursive part, run
        over and over against only the rows added in the previous round, until no new row
        appears. UNION dedups against every row seen so far; UNION ALL keeps them all.
        `cap` (from _outer_row_cap) stops once that many rows exist, for a lazy outer LIMIT.
        An unbounded recursion with no cap is cut after a hard limit and reported, not hung."""
        body = cte.select
        # LIMIT/OFFSET on the body caps the whole recursion: produce body_off+body_lim rows,
        # then keep the [body_off : body_off+body_lim] slice (SQLite's LIMIT on a recursive
        # body). ORDER BY on the body reorders the recursion queue - a different feature we do
        # not model yet, so refuse it rather than answer wrongly.
        body_lim = body_off = None
        if isinstance(body, N.Compound):
            if body.order_by:
                raise HollowError("WITH RECURSIVE with ORDER BY on the body is not supported")
            if body.limit is not None:
                body_lim = self._lit_int(body.limit)
                if body_lim is None or body_lim < 0:
                    raise HollowError(
                        "WITH RECURSIVE with a non-constant LIMIT on the body is not supported")
                body_off = 0
                if body.offset is not None:
                    body_off = self._lit_int(body.offset)
                    if body_off is None or body_off < 0:
                        raise HollowError(
                            "WITH RECURSIVE with a non-constant OFFSET on the body is not supported")
        terms = self._flatten_compound(body)
        split = None
        for i, (_op, sel) in enumerate(terms):
            if self._cte_is_recursive(sel, key):
                split = i
                break
        if not split:            # no anchor, or the whole body self-references
            raise HollowError("recursive reference in a CTE must have a non-recursive anchor")
        anchor_terms, recursive_terms = terms[:split], terms[split:]
        for _op, sel in recursive_terms:
            if self._count_self_refs(sel, key) > 1:
                # SQLite refuses more than one reference to the recursive table in one term.
                raise HollowError("multiple references to recursive table: %s" % cte.name)
        dedup = (recursive_terms[0][0] or "").upper() != "UNION ALL"   # UNION dedups
        # A body LIMIT fixes how many rows to produce; the outer-LIMIT cap is then redundant
        # (the outer query still applies its own LIMIT to the finished table).
        final_slice = None
        if body_lim is not None:
            cap = body_off + body_lim
            final_slice = (body_off, body_off + body_lim)

        res = run_select(self, self._build_compound(anchor_terms))
        if cte.columns is not None:
            if len(cte.columns) != len(res.columns):
                raise HollowError("table %s has %d values for %d columns"
                                  % (cte.name, len(res.columns), len(cte.columns)))
            names = list(cte.columns)
        else:
            names = list(res.columns)
        affs = list(res.affinities)

        seen = set()
        all_rows = []

        def add(r):
            r = tuple(r)
            if dedup:
                k = tuple(sort_key(fold(v, None)) for v in r)
                if k in seen:
                    return None
                seen.add(k)
            all_rows.append(r)
            return r

        prev = [r for r in (add(row) for row in res.rows) if r is not None]
        # A cap from the outer LIMIT answers like SQLite's lazy LIMIT; with no cap, a hard
        # ceiling keeps a runaway recursion to one miss (under the harness timeout), not a hang.
        MAX_ROWS = 100000
        while prev and (cap is None or len(all_rows) < cap):
            frame[key] = (names, affs, prev)
            nxt = []
            for _op, sel in recursive_terms:
                rres = run_select(self, sel)
                for row in rres.rows:
                    if cap is not None and len(all_rows) >= cap:
                        break
                    if len(all_rows) >= MAX_ROWS:
                        raise HollowError("recursive CTE %s did not terminate" % cte.name)
                    r = add(row)
                    if r is not None:
                        nxt.append(r)
                if cap is not None and len(all_rows) >= cap:
                    break
            prev = nxt
        if final_slice is not None:
            all_rows = all_rows[final_slice[0]:final_slice[1]]
        elif cap is not None:
            all_rows = all_rows[:cap]
        return names, affs, all_rows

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
        self._indexes = {}
        for k, entry in found.items():
            n, t, c, u = entry[0], entry[1], entry[2], entry[3]
            colls = entry[4] if len(entry) > 4 else None   # older backends: no collations
            colls = tuple(colls) if colls is not None else (None,) * len(c)
            self._indexes[k] = (n, t.lower(), tuple(c), bool(u), colls)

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
        stmt_colls = getattr(stmt, 'collations', None) or [None] * len(names)
        collations = tuple(stmt_colls)
        entry = (stmt.name, table, tuple(names), bool(stmt.unique), collations)
        if stmt.unique:
            # the rows already there must satisfy it, or the index is refused
            self._check_indexes(stmt.table, cols, [row for _, row in self.storage.scan(table)],
                                [entry])
        self.storage.create_index(stmt.name, table, list(names), bool(stmt.unique),
                                  list(collations))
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
        """The UNIQUE indexes of a table as (index entry, column positions, collations).
        An explicit COLLATE on the index column wins; otherwise the column's declared
        collation is used (CREATE UNIQUE INDEX ... (s COLLATE NOCASE) folds case even
        when s itself is BINARY)."""
        out = []
        for entry in self._indexes.values():
            if entry[1] == table and entry[3]:
                positions = [self._position(table, cols, n) for n in entry[2]]
                idx_colls = entry[4]
                colls = [idx_colls[j] or collation_of(cols[p].type)
                         for j, p in enumerate(positions)]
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
            triples = []
            for e in entries:
                positions = [self._position(table, cols, n) for n in e[2]]
                idx_colls = e[4] if len(e) > 4 else [None] * len(positions)
                colls = [idx_colls[j] or collation_of(cols[p].type)
                         for j, p in enumerate(positions)]
                triples.append((e, positions, colls))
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
            if any(e[1] == table and stmt.arg1.lower() in [n.lower() for n in e[2]]
                   for e in self._indexes.values()):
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
        for iname, itable, icols, iunique, icolls in self._indexes.values():
            if itable != table:
                continue
            if stmt.action == 'RENAME COLUMN':
                icols = tuple(stmt.arg2 if n.lower() == stmt.arg1.lower() else n for n in icols)
            moved.append((iname, icols, iunique, icolls))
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
            for iname, icols, iunique, icolls in moved:
                self.storage.create_index(iname, new_name, list(icols), iunique, list(icolls))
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
        known = {'keys': {i: set() for i in unique}, 'u_colls': u_colls, 'high': None,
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
                if auto is not None and isinstance(row[auto], int) and (known['high'] is None or row[auto] > known['high']):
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

    def _target(self, table, cols, name, auto):
        """Where an INSERT column goes: a real column; for rowid, oid or _rowid_ the
        INTEGER PRIMARY KEY if there is one (it is the rowid), else the rowid itself."""
        if name.lower() not in ROWID_NAMES or any(c.name.lower() == name.lower() for c in cols):
            return self._position(table, cols, name)
        return auto if auto is not None else ROWID

    def _scope(self, table, cols):
        """The scope of UPDATE and DELETE: column affinities (so WHERE id = '3' finds 3)
        and the database, so that WHERE may hold a subquery."""
        # the hidden rowid comes last, so WHERE rowid = 2 works as in SELECT
        scope = Scope([(table, c.name) for c in cols] + [(table, "rowid")],
                      [affinity(c.type) for c in cols] + ["INTEGER"])
        scope.hidden.add(len(cols))
        scope.db = self
        return scope

    # -- DML
    def _insert(self, stmt):
        table = stmt.table.lower()
        cols = self.schema(stmt.table)
        conflict = getattr(stmt, 'conflict', None)
        default_values = (stmt.rows == 'DEFAULT')
        # INTEGER PRIMARY KEY is the rowid: NULL means "the next one"
        auto = next((i for i, c in enumerate(cols) if c.primary_key and c.type == 'INTEGER'), None)
        if default_values:
            targets = []
            incoming = [()]
        elif stmt.columns is None:
            targets = list(range(len(cols)))
        else:
            targets = [self._target(stmt.table, cols, n, auto) for n in stmt.columns]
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
        known = self._known_keys(table, cols, auto)
        high = known['high']
        new = []
        rids = []          # the rowid given in the statement, per row; None = the next one
        auto_null = []     # which rows had their rowid auto-assigned (NULL), per row
        for values in incoming:
            row = list(defaults)
            rid = None
            for i, v in zip(targets, values):
                if i == ROWID:
                    rid = _explicit_rowid(v)
                else:
                    row[i] = v
            rids.append(rid)
            row = [coerce(v, a) for v, a in zip(row, affs)]
            is_auto = False
            if auto is not None:
                if row[auto] is None:
                    row[auto] = 1 if high is None else high + 1
                    is_auto = True
                elif not isinstance(row[auto], int):
                    raise HollowError('datatype mismatch')
                high = row[auto] if high is None else max(high, row[auto])
            auto_null.append(is_auto)
            new.append(tuple(row))

        given = any(r is not None for r in rids)
        if getattr(stmt, 'upsert', None) is not None:
            return self._insert_upsert(stmt, table, cols, new, rids)
        if conflict == 'IGNORE':
            return self._insert_or_ignore(stmt, table, cols, new, known, high, auto, auto_null, rids)
        if conflict == 'REPLACE':
            return self._insert_or_replace(stmt, table, cols, new, known, high, auto, rids)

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
        if given:
            seen = set()
            for rid in rids:
                if rid is None:
                    continue
                if rid in seen or self.storage.has_rowid(table, rid):
                    raise HollowError('UNIQUE constraint failed: %s.rowid' % stmt.table)
                seen.add(rid)
        try:
            for row, rid in zip(new, rids):
                if rid is None:
                    self.storage.insert(table, row)
                else:
                    self.storage.insert(table, row, rid)
        except BaseException:
            self._keys.pop(table, None)
            raise
        for i, mine in fresh.items():
            known['keys'][i] |= mine
        for there, mine in fresh_index:
            there |= mine
        known['high'] = high
        return Result(rowcount=len(new))

    def _insert_or_ignore(self, stmt, table, cols, new, known, high, auto, auto_null, rids):
        """INSERT OR IGNORE: skip any row that would violate a constraint. A skipped row
        consumes no rowid, so an auto-assigned id is only fixed when the row survives
        (SQLite gives the next row max(rowid)+1, not a value burned by the skipped one)."""
        checks = self._table_checks(cols)
        cscope = self._scope(table, cols) if checks else None
        inserted = 0
        cur_high = known['high']
        for pos, row in enumerate(new):
            given_rid = rids[pos]
            if auto is not None and auto_null and auto_null[pos]:
                row = tuple((1 if cur_high is None else cur_high + 1) if i == auto else v for i, v in enumerate(row))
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
            if given_rid is not None and self.storage.has_rowid(table, given_rid):
                continue                      # OR IGNORE: a taken rowid is a conflict, the row is skipped
            self.storage.insert(table, row, given_rid)
            inserted += 1
            if auto is not None and isinstance(row[auto], int):
                cur_high = row[auto] if cur_high is None else max(cur_high, row[auto])
            for i in known['keys']:
                if row[i] is not None:
                    known['keys'][i].add(sort_key(fold(row[i], known['u_colls'][i])))
            for _entry, positions, colls, there in known['indexes']:
                k = self._index_key(row, positions, colls)
                if k is not None:
                    there.add(k)
        known['high'] = cur_high
        return Result(rowcount=inserted)

    def _insert_or_replace(self, stmt, table, cols, new, known, high, auto, rids):
        """INSERT OR REPLACE: on a PK/UNIQUE collision, or a taken explicit rowid, delete the old row first."""
        inserted = 0
        for pos, row in enumerate(new):
            given_rid = rids[pos]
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
            if given_rid is not None and given_rid not in to_delete and self.storage.has_rowid(table, given_rid):
                to_delete.append(given_rid)   # the row that owns the explicit rowid is replaced too
            for rid in to_delete:
                self.storage.delete(table, rid)
            self.storage.insert(table, row, given_rid)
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

    def _upsert_hit(self, table, cols, content, row, target, given_rid=None):
        """Index into content of the first row that conflicts with row on the conflict target
        (or, when target is None, on any PK/UNIQUE constraint), or None. A conflict target
        names the columns of a UNIQUE column, PRIMARY KEY, or standalone UNIQUE INDEX; the
        match folds through that constraint's collation, so ON CONFLICT(s) meets a NOCASE
        index on s."""
        # groups: (set of column names, positions, collations)
        groups = []
        for i, c in enumerate(cols):
            if c.unique or c.primary_key:
                groups.append(({c.name.lower()}, [i], [collation_of(c.type)]))
        for _entry, positions, colls in self._unique_indexes(table.lower(), cols):
            groups.append(({cols[p].name.lower() for p in positions}, positions, colls))
        tset = None if not target else {n.lower() for n in target}
        rowid_target = tset is None or tset <= set(ROWID_NAMES)
        for idx, (crid, existing) in enumerate(content):
            if given_rid is not None and rowid_target and crid == given_rid:
                return idx                    # the explicit rowid is taken: a conflict on the rowid
            for names, positions, colls in groups:
                if tset is not None and names != tset:
                    continue
                if all(row[p] is not None and existing[p] is not None
                       and sort_key(fold(row[p], colls[j])) == sort_key(fold(existing[p], colls[j]))
                       for j, p in enumerate(positions)):
                    return idx
        return None

    def _insert_upsert(self, stmt, table, cols, new, rids):
        """INSERT ... ON CONFLICT ...: a row with no conflict is inserted; a conflict either does
        nothing or updates the existing row from the proposed one (excluded.*)."""
        up = stmt.upsert
        affs = [affinity(c.type) for c in cols]
        scope = self._upsert_scope(table, cols)
        content = list(self.storage.scan(table))        # [(rowid, row)], updated as we go
        ops, count = [], 0
        for pos, row in enumerate(new):
            given_rid = rids[pos]
            idx = self._upsert_hit(table, cols, content, row, up.target, given_rid)
            if idx is None:                              # no conflict: a plain insert
                ops.append(('insert', given_rid, row))
                content.append((given_rid, row))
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
                self.storage.insert(table, row, rid)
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
        width, pk = len(cols) + 1, _int_pk(cols)
        for rowid, row in self.storage.scan(table):
            env = RowEnv(scope, _with_rowid(row, rowid, width, pk))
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
        width, pk = len(cols) + 1, _int_pk(cols)
        for rowid, row in self.storage.scan(table):
            if stmt.where is None or truthy(evaluate(stmt.where, RowEnv(scope, _with_rowid(row, rowid, width, pk)))):
                doomed.append(rowid)
            else:
                survivors.append(row)
        for rowid in doomed:
            self.storage.delete(table, rowid)
        self._remember_keys(table, cols, survivors)    # keep the keys, do not forget them
        return Result(rowcount=len(doomed))
