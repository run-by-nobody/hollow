"""The SELECT pipeline.

Owner: Cleo.

    run_select(db, stmt) -> Result

Order of work, the same as SQLite's logical order:

    FROM and joins -> WHERE -> GROUP BY and aggregates -> HAVING
    -> result columns -> DISTINCT -> ORDER BY -> OFFSET / LIMIT

Tables are read through db.storage.scan(table) and db.schema(table), or, when an index
fits a WHERE or ON term, through db.storage.seek / range / read (see "indexes" below).
Every rule that differs from "what one would guess" is tested in
tests/test_select.py with a comment saying what SQLite does.
"""

from functools import cmp_to_key

from . import nodes as N
from .errors import HollowError
from .tokenizer import DQName
from .expr import (
    affinity_of, apply_affinity, collation_of, explicit_collation, fold, apply_numeric_affinity, compare, evaluate, is_aggregate,
    sort_key, to_number, to_text, truthy,
)


class Result:
    def __init__(self, columns=(), rows=(), rowcount=0, affinities=None):
        self.columns = list(columns)
        self.rows = list(rows)
        self.rowcount = rowcount
        # per column: the affinity of the table column it comes from, or None for an
        # expression. Used when this result is itself a table: FROM (SELECT ...).
        self.affinities = list(affinities) if affinities is not None else [None] * len(self.columns)
        self.collations = [None] * len(self.columns)  # per column: 'NOCASE' / 'RTRIM' / None

    def __repr__(self):
        return 'Result(columns=%r, rows=%r, rowcount=%r)' % (self.columns, self.rows, self.rowcount)


# --------------------------------------------------------------------------
# sources: the tables of the FROM clause, flattened into one wide row
# --------------------------------------------------------------------------

class _Source:
    __slots__ = ("table", "alias", "names", "affinities", "offset")

    def __init__(self, table, alias, names, affinities, offset):
        self.table = table          # real table name
        self.alias = alias.lower()  # the name the query uses for it
        self.names = names          # column names, as declared
        self.affinities = affinities
        self.offset = offset        # where its columns start in the wide row


class Scope:
    """Which name means which position of the wide row.

    Scope([(alias, column), ...], affinities=None) is the short form the
    executor uses for UPDATE and DELETE; run_select builds it with add().
    """

    def __init__(self, cols=(), affinities=None, collations=None):
        self._init()
        for i, (alias, name) in enumerate(cols):
            idx = self.width
            self._by_name.setdefault(name.lower(), []).append(idx)
            if name.lower() == "rowid" and i == len(cols) - 1:
                # UPDATE and DELETE add the table's rowid last: it is the hidden rowid, as in add()
                self.hidden.add(idx)
                self.rowid_of[(alias or "").lower()] = idx
                self._by_qual.setdefault(((alias or "").lower(), name.lower()), idx)
            else:
                self._by_qual[((alias or "").lower(), name.lower())] = idx
            self._aliases.add((alias or "").lower())
            self.affinity_at.append(affinities[i] if affinities else None)
            self.collation_at.append(collations[i] if collations else None)
            self.width += 1

    def _init(self):
        self._aliases = set()
        self.sources = []
        self.width = 0
        self._by_name = {}      # column -> [index, ...]
        self._by_qual = {}      # (alias, column) -> index
        self.affinity_at = []   # index -> affinity
        self.collation_at = []  # index -> 'NOCASE' / 'RTRIM' / None (BINARY)
        # the hidden rowid of each base table: a wide-row position that SELECT * does not
        # show and that a real column of the same name always beats (SQLite's rowid)
        self.hidden = set()
        self.rowid_of = {}      # alias -> position of that table's hidden rowid (oid and _rowid_ name it even when a real column is called rowid)
        # a JOIN ... USING (col) column: name -> [index, ...] in FROM order. Referenced
        # unqualified it is the coalesce of those, and it is not an ambiguous name.
        self.coalesce = {}
        # subqueries (added by Ada): who runs them, the row of the query around
        # this one, how often a subquery reached out to us, and answers kept
        self.db = None
        self.outer = None
        self.touched = 0
        self.subcache = {}
        self.subaff = {}        # id(select) -> affinity of its first result column

    def add(self, table, alias, columns, affinities=None, rowid=False):
        """Add a table (columns: ColumnDefs) or, with affinities given, a subquery in
        FROM (columns: its result column names). rowid=True (a base table) adds the
        hidden rowid column after the declared ones."""
        if affinities is not None:
            names, affs = list(columns), list(affinities)
            colls = [None] * len(names)
        else:
            names = [c.name for c in columns]
            affs = [affinity_of(getattr(c, "type", None)) for c in columns]
            colls = [collation_of(getattr(c, "type", None)) for c in columns]
        if rowid:
            names.append("rowid")
            affs.append("INTEGER")
            colls.append(None)
        if any(s.alias == alias.lower() for s in self.sources):
            raise HollowError("ambiguous table name: %s" % alias)
        src = _Source(table, alias, names, affs, self.width)
        self.sources.append(src)
        self._aliases.add(src.alias)
        for i, name in enumerate(names):
            idx = self.width + i
            if rowid and i == len(names) - 1:
                self.hidden.add(idx)
                self.rowid_of[src.alias] = idx
            self._by_name.setdefault(name.lower(), []).append(idx)
            # a real column keeps its qualified name; the hidden rowid only fills a gap
            if idx in self.hidden:
                self._by_qual.setdefault((src.alias, name.lower()), idx)
            else:
                self._by_qual[(src.alias, name.lower())] = idx
        self.affinity_at.extend(affs)
        self.collation_at.extend(colls)
        self.width += len(names)
        return src

    def index(self, table, name):
        """Position of a column, or None when the name is unknown here."""
        key = name.lower()
        if key in ("oid", "_rowid_") and key not in self._by_name and self.rowid_of:
            # SQLite: oid and _rowid_ are the rowid even when a real column is called rowid
            if table is None:
                hits = [self.rowid_of[a] for a in self.rowid_of]
                if len(hits) > 1:
                    raise HollowError("ambiguous column name: %s" % name)
                return hits[0] if hits else None
            t = table.lower()
            idx = self.rowid_of.get(t)
            if idx is None and t not in self._aliases:
                raise HollowError("no such table: %s" % table)
            return idx
        if key in ("oid", "_rowid_") and key not in self._by_name:
            key = "rowid"           # a scope built without add() (UPDATE, DELETE): its rowid column
        if table is not None:
            t = table.lower()
            idx = self._by_qual.get((t, key))
            if idx is None and t not in self._aliases:
                raise HollowError("no such table: %s" % table)
            return idx
        hits = self._by_name.get(key)
        if not hits:
            return None
        visible = [h for h in hits if h not in self.hidden]
        if visible:
            hits = visible
        if len(hits) > 1:
            if key in self.coalesce:
                return self.coalesce[key][0]   # a USING column: first index carries its affinity/name
            raise HollowError("ambiguous column name: %s" % name)
        return hits[0]


class RowEnv:
    """One row seen by evaluate(). Falls back on result aliases, like SQLite."""

    __slots__ = ("scope", "row", "aliases", "aggregates", "_busy")

    def __init__(self, scope, row=(), aliases=None, aggregates=None):
        self.scope = scope
        self.row = row
        self.aliases = aliases or {}
        self.aggregates = aggregates
        self._busy = None

    def lookup(self, table, name):
        outer = self.scope.outer
        try:
            idx = self.scope.index(table, name)
        except HollowError:
            if outer is None:
                raise
            idx = None      # not a table of this query: maybe one of the query around it
        if idx is not None:
            if table is None:
                merged = self.scope.coalesce.get(name.lower())
                if merged is not None:     # a USING column: coalesce of the joined copies, FROM order
                    for i in merged:
                        if self.row[i] is not None:
                            return self.row[i]
                    return None
            return self.row[idx]
        if outer is not None and (table is not None or name.lower() not in self.aliases):
            # a correlated subquery: the name belongs to the query around this one
            outer.scope.touched += 1
            return outer.lookup(table, name)
        if table is None:
            # WHERE, GROUP BY and HAVING may use a result alias when no
            # column has that name: SELECT a+1 AS n ... WHERE n > 2
            key = name.lower()
            expr = self.aliases.get(key)
            if expr is not None and self._busy != key:
                self._busy = key
                try:
                    return evaluate(expr, self)
                finally:
                    self._busy = None
        if table is None and isinstance(name, DQName):
            return str(name)        # "CURRENT_DATE" with no such column: a text literal, as in SQLite
        raise HollowError("no such column: %s" % (name if table is None else table + "." + name))

    def affinity(self, table, name):
        try:
            idx = self.scope.index(table, name)
        except HollowError:
            idx = None
        if idx is None and self.scope.outer is not None:
            return self.scope.outer.affinity(table, name)
        return None if idx is None else self.scope.affinity_at[idx]

    def collation(self, table, name):
        try:
            idx = self.scope.index(table, name)
        except HollowError:
            idx = None
        if idx is None and self.scope.outer is not None:
            return self.scope.outer.collation(table, name)
        return None if idx is None else self.scope.collation_at[idx]

    # -- subqueries. A subquery that never reads the row around it is run once.
    def _subquery_rows(self, select, any_width=False):
        scope = self.scope
        if scope.db is None:
            raise HollowError("a subquery is not allowed here")
        hit = scope.subcache.get(id(select))
        if hit is not None:
            return hit
        before = scope.touched
        if type(select).__name__ == "With":   # a WITH query as a subquery: the executor runs it
            result = scope.db._with(select)
            scope.touched += 1                # its CTEs do not see the outer row: never cache a miss
        else:
            result = run_select(scope.db, select, self)
        # x IN (SELECT y ...) compares with the affinity of y; for a compound, SQLite
        # reads it from the last SELECT (its Select struct points at the rightmost arm)
        scope.subaff[id(select)] = (getattr(result, "in_affinities", None) or result.affinities or [None])[0]
        if len(result.columns) != 1 and not any_width:
            raise HollowError("sub-select returns %d columns - expected 1" % len(result.columns))
        if scope.touched == before:
            scope.subcache[id(select)] = result.rows
        elif scope.outer is not None:
            scope.outer.scope.touched += 1   # maybe correlated further out: stay safe
        return result.rows

    def subquery_values(self, select):
        """The values of x IN (SELECT ...), called by expr.py."""
        return [r[0] for r in self._subquery_rows(select)]

    def subquery_affinity(self, select):
        """The affinity of the result column of x IN (SELECT y ...): that of y, or None.
        Call after subquery_values."""
        return self.scope.subaff.get(id(select))

    def evaluate_other(self, expr):
        kind = type(expr).__name__
        if kind == "Subquery":          # the first row, or NULL when there is none
            rows = self._subquery_rows(expr.select)
            return rows[0][0] if rows else None
        if kind == "Exists":
            return 1 if self._subquery_rows(expr.select, True) else 0
        raise HollowError("cannot evaluate %s" % kind)


EMPTY = RowEnv(Scope(), ())  # for expressions that may not name a column


def _schema(db, table):
    try:
        cols = db.schema(table)
    except HollowError:
        raise
    except (KeyError, LookupError):
        cols = None
    if cols is None:
        raise HollowError("no such table: %s" % table)
    if isinstance(cols, dict):  # db.schema() returning the whole catalog
        cols = cols.get(table.lower())
        if cols is None:
            raise HollowError("no such table: %s" % table)
    return cols


def _int_pk(cols):
    """Position of the INTEGER PRIMARY KEY column: SQLite makes it the rowid itself."""
    return next((i for i, c in enumerate(cols) if c.primary_key and c.type == "INTEGER"), None)


def _with_rowid(row, rowid, width, pk):
    """A stored row padded to its declared columns, then its rowid: width = columns + 1.
    With an INTEGER PRIMARY KEY, that column's value is the rowid, as in SQLite."""
    r = tuple(row)
    if len(r) < width - 1:
        r = r + (None,) * (width - 1 - len(r))
    if pk is not None and r[pk] is not None:
        rowid = r[pk]
    return r + (rowid,)


def _scan(db, table, width, pk=None):
    return [_with_rowid(row, rowid, width, pk) for rowid, row in db.storage.scan(table.lower())]


def _cte_lookup(db, name):
    """A WITH clause makes a name a table for the duration of its query. The executor keeps a
    stack of frames; the innermost that has the name wins. Returns (names, affinities, rows)
    or None when the name is not a CTE here."""
    stack = getattr(db, "_cte_stack", None)
    if not stack:
        return None
    key = name.lower()
    for frame in reversed(stack):
        hit = frame.get(key)
        if hit is not None:
            return hit
    return None


# --------------------------------------------------------------------------
# indexes (Ada, 27 Nov). An index only chooses WHICH rows are read: WHERE and ON are
# still evaluated on every row it returns, so it can never add a row. It must never
# miss one either, so a term is used only when the value sought is exactly what the
# comparison would compare with (SQLite's comparison affinity, as in expr.py), and
# the rows come back in rowid order, the order of a full scan.
# --------------------------------------------------------------------------

_NUMERIC = ("INTEGER", "REAL", "NUMERIC")
_FLIP = {"=": "=", "==": "=", "<": ">", "<=": ">=", ">": "<", ">=": "<="}


def _conjuncts(expr, out):
    if type(expr).__name__ == "Binary" and str(expr.op).upper() == "AND":
        _conjuncts(expr.left, out)
        _conjuncts(expr.right, out)
    elif expr is not None:
        out.append(expr)
    return out


def _literal(expr):
    """(True, value) for a literal, or minus a numeric literal; (False, None) otherwise."""
    kind = type(expr).__name__
    if kind == "Literal":
        return True, expr.value
    if kind == "Unary" and expr.op == "-" and type(expr.operand).__name__ == "Literal":
        v = expr.operand.value
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return True, -v
    return False, None


def _sought(value, column_aff, other_aff):
    """The value to look up in an index on a column of affinity column_aff, compared
    with a value of affinity other_aff (None: a literal). (False, None) when the
    comparison would convert the column's own values: the index cannot answer it."""
    if column_aff in _NUMERIC:
        return True, (value if other_aff in _NUMERIC else apply_numeric_affinity(value))
    if other_aff in _NUMERIC:
        return False, None
    if column_aff == "TEXT":
        if other_aff is None and isinstance(value, (int, float)):
            return True, to_text(value)
        return True, value
    # BLOB (no affinity): only a literal or another BLOB column is compared as it is
    if other_aff == "TEXT":
        return False, None
    return True, value


def _index_on(db, table, column):
    """Name of an index whose first column is table.column, or None."""
    t, c = table.lower(), column.lower()
    for _key, entry in sorted(getattr(db, "_indexes", {}).items()):
        if entry[1] == t and entry[2] and entry[2][0].lower() == c:
            return entry[0]
    return None


def _own_column(expr, scope, src):
    """Position (inside src) of a column of src, or None."""
    if type(expr).__name__ != "Column":
        return None
    try:
        at = scope.index(expr.table, expr.name)
    except HollowError:
        return None
    if at is None or not (src.offset <= at < src.offset + len(src.names)):
        return None
    return at - src.offset


def _where_plan(db, src, scope, where):
    """(index, how, value) for the best term of WHERE on this table, or None.
    how: '=' or one of < <= > >=, with the column on the left."""
    best = None
    for term in _conjuncts(where, []):
        if type(term).__name__ != "Binary" or term.op not in _FLIP:
            continue
        for col, other, op in ((term.left, term.right, term.op),
                               (term.right, term.left, _FLIP[term.op])):
            at = _own_column(col, scope, src)
            ok, value = _literal(other)
            if at is None or not ok:
                continue
            index = _index_on(db, src.table, src.names[at])
            if index is None or scope.collation_at[src.offset + at] is not None:
                continue        # the B-tree compares bytes: no seek on a NOCASE column
            ok, value = _sought(value, src.affinities[at], None)
            if not ok:
                continue
            op = "=" if op in ("=", "==") else op
            if best is None or (op == "=" and best[1] != "="):
                best = (index, op, value)
    return best


def _rowids(db, index, op, value):
    if value is None:                  # a comparison with NULL is never true
        return []
    key = (value,)
    if op == "=":
        found = db.storage.seek(index, key)
    elif op in (">", ">="):
        found = db.storage.range(index, low=key, low_open=(op == ">"))
    else:
        found = db.storage.range(index, high=key, high_open=(op == "<"))
    return sorted(set(found))          # rowid order, as a full scan gives them


def _read(db, table, rowids, width, pk=None):
    return [_with_rowid(db.storage.read(table.lower(), rowid), rowid, width, pk) for rowid in rowids]


def _join_plan(db, src, scope, before, on):
    """(index, left position, value converter) when ON has right.col = left_col and an
    index on right.col can answer it, else None."""
    for term in _conjuncts(on, []):
        if type(term).__name__ != "Binary" or term.op not in ("=", "=="):
            continue
        for col, other in ((term.left, term.right), (term.right, term.left)):
            at = _own_column(col, scope, src)
            if at is None or type(other).__name__ != "Column":
                continue
            try:
                left_at = scope.index(other.table, other.name)
            except HollowError:
                continue
            if left_at is None or left_at >= before:
                continue
            index = _index_on(db, src.table, src.names[at])
            if index is None or scope.collation_at[src.offset + at] or scope.collation_at[left_at]:
                continue
            caff, oaff = src.affinities[at], scope.affinity_at[left_at]
            if not _sought(1, caff, oaff)[0]:
                continue
            return index, left_at, (lambda v, c=caff, o=oaff: _sought(v, c, o)[1])
    return None


def _resolve_using(scope, before, cols):
    """A JOIN ... USING (cols): the ON condition it stands for (left.col = right.col, ANDed),
    and the record that each col is a coalesced column so it reads once, unqualified."""
    left_srcs = [s for s in scope.sources if s.offset < before]
    right_srcs = [s for s in scope.sources if s.offset >= before]
    terms = []
    for col in cols:
        key = col.lower()
        left_alias, left_idxs = None, []
        for s in left_srcs:
            lowered = [n.lower() for n in s.names]
            if key in lowered:
                left_idxs.append(s.offset + lowered.index(key))
                if left_alias is None:
                    left_alias = s.alias
        right_alias, right_idx = None, None
        for s in right_srcs:
            lowered = [n.lower() for n in s.names]
            if key in lowered:
                right_alias = s.alias
                right_idx = s.offset + lowered.index(key)
                break
        if left_alias is None or right_alias is None:
            raise HollowError("cannot join USING (%s): column not on both sides" % col)
        terms.append(N.Binary("=", N.Column(left_alias, col), N.Column(right_alias, col)))
        scope.coalesce[key] = left_idxs + [right_idx]
    expr = terms[0]
    for t in terms[1:]:
        expr = N.Binary("AND", expr, t)
    return expr


def _from_rows(db, node, scope, where=None):
    """Rows of a FROM tree, left to right, with nested loops (an index when one fits)."""
    kind = type(node).__name__
    if kind == "TableRef":
        cte = _cte_lookup(db, node.name)
        if cte is not None:
            names, affs, cte_rows = cte
            scope.add(None, node.alias or node.name, names, affs)
            return [tuple(r) for r in cte_rows]
        cols = _schema(db, node.name)
        src = scope.add(node.name, node.alias or node.name, cols, rowid=True)
        width = len(src.names)                      # declared columns + the hidden rowid
        pk = _int_pk(cols)
        plan = _where_plan(db, src, scope, where) if where is not None else None
        if plan is not None:
            return _read(db, node.name, _rowids(db, *plan), width, pk)
        return _scan(db, node.name, width, pk)
    if kind == "Derived":
        # FROM (SELECT ...) alias: run it once, its result is the table. It sees the row
        # around the whole query (scope.outer) but never its neighbours in FROM, as in SQLite.
        result = run_select(db, node.select, scope.outer)
        names, seen = [], set()
        for name in result.columns:
            # two result columns of the same name: SQLite calls the later ones a:1, a:2
            base, n = name, 0
            while name.lower() in seen:
                n += 1
                name = "%s:%d" % (base, n)
            seen.add(name.lower())
            names.append(name)
        alias = node.alias or "(subquery-%d)" % (len(scope.sources) + 1)
        scope.add(None, alias, names, result.affinities)
        if type(node.select).__name__ == "Compound" and "REAL" in result.affinities:
            # The columns take their affinity from the first SELECT. Nothing is converted,
            # with one exception SQLite has: an integer read back from a REAL column of the
            # compound comes out as a real (2 -> 2.0). Text stays text, checked in corpus 23.
            real = [a == "REAL" for a in result.affinities]
            return [tuple(float(v) if is_real and type(v) is int else v for v, is_real in zip(r, real))
                    for r in result.rows]
        return [tuple(r) for r in result.rows]
    if kind == "Join":
        left = _from_rows(db, node.left, scope)
        before = scope.width
        on = node.on
        join_kind = (node.kind or "INNER").upper()
        if getattr(node, "using", None):
            right = _from_rows(db, node.right, scope)
            using = node.using
            if using == "NATURAL":
                # the columns common to both sides, in left-to-right order; no match = cross join
                left_names = [n for s in scope.sources if s.offset < before
                              for i, n in enumerate(s.names) if s.offset + i not in scope.hidden]
                right_lower = {n.lower() for s in scope.sources if s.offset >= before
                               for i, n in enumerate(s.names) if s.offset + i not in scope.hidden}
                seen, using = set(), []
                for n in left_names:
                    if n.lower() in right_lower and n.lower() not in seen:
                        seen.add(n.lower())
                        using.append(n)
            on = _resolve_using(scope, before, using) if using else None
        elif (type(node.right).__name__ == "TableRef" and on is not None and join_kind in ("INNER", "LEFT")
              and _cte_lookup(db, node.right.name) is None):
            cols = _schema(db, node.right.name)
            src = scope.add(node.right.name, node.right.alias or node.right.name, cols, rowid=True)
            width = len(src.names)
            pk = _int_pk(cols)
            plan = _join_plan(db, src, scope, before, on)
            if plan is not None:
                return _index_join(db, node.right.name, width, left, plan, on, scope,
                                   join_kind, pk)
            right = _scan(db, node.right.name, width, pk)
        else:
            right = _from_rows(db, node.right, scope)
        right_width = scope.width - before
        out = []
        if on is None:
            if join_kind == "LEFT" and not right:
                nulls = (None,) * right_width
                return [l + nulls for l in left]
            return [l + r for l in left for r in right]
        env = RowEnv(scope, None)
        nulls = (None,) * right_width
        left_nulls = (None,) * before
        plan = _hash_plan(scope, before, on)
        if plan is not None:
            return _hash_join(left, right, before, plan, on, env, join_kind, nulls)
        right_matched = [False] * len(right)
        for l in left:
            matched = False
            for i, r in enumerate(right):
                env.row = l + r
                if truthy(evaluate(on, env)):
                    out.append(env.row)
                    matched = True
                    right_matched[i] = True
            if not matched and join_kind in ("LEFT", "FULL"):
                # LEFT/FULL JOIN keeps the left row; the right side is all NULL
                out.append(l + nulls)
        if join_kind in ("RIGHT", "FULL"):
            # RIGHT/FULL JOIN keeps every unmatched right row; the left side is all NULL
            for i, r in enumerate(right):
                if not right_matched[i]:
                    out.append(left_nulls + r)
        return out
    if isinstance(node, (list, tuple)):  # FROM a, b
        rows = None
        for part in node:
            part_rows = _from_rows(db, part, scope)
            rows = part_rows if rows is None else [l + r for l in rows for r in part_rows]
        return rows if rows is not None else [()]
    raise HollowError("cannot read FROM %s" % kind)


# --------------------------------------------------------------------------
# hash join (Ada, 2 Dec). ON holds left.col = right.col and no index fits: the right
# rows are put in buckets by the value of their column, and each left row meets only
# the rows of its bucket. Like an index, a bucket only chooses WHICH pairs are tried:
# ON is still evaluated on each of them, so it can never add a row. It must never
# miss one, so the key of a value is the value after the conversion SQLite's '='
# makes (expr._compare_operands): numeric affinity when one side is numeric. Two
# values that compare equal there are equal Python keys (1 and 1.0 included); NULL
# is never equal to anything and gets no bucket. If a collation (NOCASE) is ever
# honoured by '=', _hash_plan must refuse those columns or fold the key the same way.
# --------------------------------------------------------------------------

def _hash_plan(scope, before, on):
    """(left position, right position, left key, right key) for an equality of ON
    between a column of the left rows and one of the right rows, or None."""
    for term in _conjuncts(on, []):
        if type(term).__name__ != "Binary" or term.op not in ("=", "=="):
            continue
        if type(term.left).__name__ != "Column" or type(term.right).__name__ != "Column":
            continue
        try:
            a = scope.index(term.left.table, term.left.name)
            b = scope.index(term.right.table, term.right.name)
        except HollowError:
            continue
        if a is None or b is None:
            continue
        if a < before <= b < scope.width:
            lpos, rpos = a, b
        elif b < before <= a < scope.width:
            lpos, rpos = b, a
        else:
            continue
        if scope.collation_at[lpos] or scope.collation_at[rpos]:
            continue            # '=' folds case there: buckets by exact value would miss pairs
        laff, raff = scope.affinity_at[lpos], scope.affinity_at[rpos]
        lkey, rkey = _key_maker(laff, raff), _key_maker(raff, laff)
        if lkey is None or rkey is None:
            continue
        return lpos, rpos, lkey, rkey
    return None


def _same(v):
    return v


def _key_maker(own, other):
    """How a value of affinity own is converted when compared with '=' to one of
    affinity other, as _compare_operands does; None when it is not a plain rule."""
    numeric = ("INTEGER", "REAL", "NUMERIC")
    if own in numeric:
        return _same
    if other in numeric:
        return apply_numeric_affinity
    if own == "TEXT" and other is None:
        return _same
    if other == "TEXT" and own is None:
        return lambda v: apply_affinity(v, "TEXT")
    return _same


def _hash_join(left, right, before, plan, on, env, join_kind, nulls):
    lpos, rpos, lkey, rkey = plan
    buckets = {}
    right_matched = [False] * len(right)
    for i, r in enumerate(right):
        v = r[rpos - before]
        if v is None:
            continue            # a NULL key joins nothing: it stays an unmatched right row
        buckets.setdefault(rkey(v), []).append(i)
    out = []
    left_nulls = (None,) * before
    for l in left:
        matched = False
        v = l[lpos]
        for i in (buckets.get(lkey(v), ()) if v is not None else ()):
            r = right[i]
            env.row = l + r
            if truthy(evaluate(on, env)):
                out.append(env.row)
                matched = True
                right_matched[i] = True
        if not matched and join_kind in ("LEFT", "FULL"):
            out.append(l + nulls)
    if join_kind in ("RIGHT", "FULL"):
        for i, r in enumerate(right):
            if not right_matched[i]:
                out.append(left_nulls + r)
    return out


def _index_join(db, table, width, left, plan, on, scope, join_kind, pk=None):
    """Nested loop where the inner side is read through an index: for each left row,
    only the right rows whose key equals the left value. ON is still evaluated."""
    index, left_at, convert = plan
    env = RowEnv(scope, None)
    nulls = (None,) * width
    rows = {}                          # rowid -> row, each right row read once
    out = []
    for l in left:
        matched = False
        for rowid in _rowids(db, index, "=", convert(l[left_at])):
            r = rows.get(rowid)
            if r is None:
                r = rows[rowid] = _read(db, table, [rowid], width, pk)[0]
            env.row = l + r
            if truthy(evaluate(on, env)):
                out.append(env.row)
                matched = True
        if not matched and join_kind == "LEFT":
            out.append(l + nulls)
    return out


# --------------------------------------------------------------------------
# walking expressions
# --------------------------------------------------------------------------

def _is_node(v):
    return type(v).__module__.rsplit(".", 1)[-1] == "nodes" or hasattr(v, "__dataclass_fields__")


def _children(node):
    try:
        values = list(vars(node).values())
    except TypeError:
        values = [getattr(node, s, None) for s in getattr(type(node), "__slots__", ())]
    stack = values
    while stack:
        v = stack.pop()
        if isinstance(v, (list, tuple)):
            stack.extend(v)
        elif v is not None and not isinstance(v, (str, int, float, bytes)) and _is_node(v):
            yield v


def _collect_aggregates(expr, out):
    if expr is None:
        return
    if getattr(expr, "over", None) is not None:
        # a window function is computed per row, not as a group aggregate; but an
        # aggregate inside its arguments or OVER clause (OVER (ORDER BY sum(v))) is one
        for child in list(expr.args or ()) + list(_children(expr.over)):
            _collect_aggregates(child, out)
        return
    if is_aggregate(expr):
        for a in expr.args or ():
            inner = []
            _collect_aggregates(a, inner)
            if inner:
                raise HollowError("misuse of aggregate function %s()" % expr.name.lower())
        out.append(expr)
        return
    if type(expr).__name__ in ("Select", "Compound"):
        return
    for child in _children(expr):
        _collect_aggregates(child, out)


# --------------------------------------------------------------------------
# aggregates
# --------------------------------------------------------------------------

def _expr_collation(scope, expr, idx=None):
    """The collation an expression carries as a GROUP BY / DISTINCT / set-op key:
    an explicit COLLATE wins (BINARY means none), else a bare column's declared
    collation, else None (binary). Mirrors how SQLite resolves a key's collation."""
    if expr is not None:
        c = explicit_collation(expr)
        if c is not None:
            return None if c == "BINARY" else c
    if idx is not None:
        return scope.collation_at[idx]
    if expr is not None and type(expr).__name__ == "Column":
        try:
            at = scope.index(expr.table, expr.name)
        except HollowError:
            return None
        return scope.collation_at[at] if at is not None else None
    return None


def _distinct_values(values, coll=None):
    seen = set()
    out = []
    for v in values:
        k = sort_key(fold(v, coll))  # a case-blind (NOCASE) or RTRIM key folds first
        if k not in seen:
            seen.add(k)
            out.append(v)
    return out


def _aggregate(func, scope, rows, aliases):
    """Value of one aggregate over the rows of a group.

    Returns (value, index of the row that gave it or None).
    """
    name = func.name.lower()
    if getattr(func, "filter", None) is not None:
        # agg(...) FILTER (WHERE e): only the rows where e is true reach the aggregate
        fenv = RowEnv(scope, None, aliases)
        kept = []
        for row in rows:
            fenv.row = row
            if truthy(evaluate(func.filter, fenv)):
                kept.append(row)
        rows = kept
    if getattr(func, "star", False):
        if name != "count":
            raise HollowError("wrong number of arguments to function %s()" % name)
        return len(rows), None
    args = func.args or []
    if name == "group_concat":
        if len(args) not in (1, 2):
            raise HollowError("wrong number of arguments to function group_concat()")
    elif len(args) != 1:
        raise HollowError("wrong number of arguments to function %s()" % name)
    env = RowEnv(scope, None, aliases)
    values = []
    for row in rows:
        env.row = row
        values.append(evaluate(args[0], env))

    coll = _expr_collation(scope, args[0])  # collation of the aggregated expression

    if name in ("min", "max"):
        best, bk, best_i = None, None, None
        for i, v in enumerate(values):
            if v is None:
                continue  # aggregates skip NULL
            vk = fold(v, coll)
            if best_i is None or (compare(vk, bk) < 0 if name == "min" else compare(vk, bk) > 0):
                best, bk, best_i = v, vk, i
        return best, best_i

    present = [v for v in values if v is not None]
    if getattr(func, "distinct", False):
        present = _distinct_values(present, coll)
    if name == "count":
        return len(present), None
    if name == "group_concat":
        if not present:
            return None, None
        sep = ","
        if len(args) == 2:
            env.row = rows[0] if rows else (None,) * scope.width
            sep = to_text(evaluate(args[1], env))
            if sep is None:
                sep = ""
        return sep.join(to_text(v) for v in present), None
    # text that is entirely a number counts as that number; any other text is 0.0
    nums = [n if isinstance(n, (int, float)) else float(to_number(n))
            for n in (apply_numeric_affinity(v) for v in present)]
    if name == "sum":
        if not nums:
            return None, None  # SUM of no rows is NULL, not 0
        if all(isinstance(n, int) for n in nums):
            total = sum(nums)
            if not (-2 ** 63 <= total < 2 ** 63):
                raise HollowError("integer overflow")
            return total, None
        return float(sum(float(n) for n in nums)), None
    if name == "total":
        return float(sum(float(n) for n in nums)), None  # TOTAL of no rows is 0.0
    if name == "avg":
        if not nums:
            return None, None
        return sum(float(n) for n in nums) / len(nums), None  # always a real
    raise HollowError("no such function: %s" % func.name)


# --------------------------------------------------------------------------
# window functions: func(...) [FILTER (WHERE e)] OVER (PARTITION BY/ORDER BY/frame)
# --------------------------------------------------------------------------

_RANKING = {"row_number", "rank", "dense_rank", "ntile", "percent_rank", "cume_dist",
            "lag", "lead", "first_value", "last_value", "nth_value"}


def _collect_windows(expr, out, seen):
    if expr is None:
        return
    if getattr(expr, "over", None) is not None:
        if id(expr) not in seen:
            seen.add(id(expr))
            out.append(expr)
        return
    if type(expr).__name__ in ("Select", "Compound"):
        return
    for child in _children(expr):
        _collect_windows(child, out, seen)


def _resolve_window(over, named):
    partition, order, frame = over.partition, over.order, over.frame
    if over.base is not None:
        base = named.get(over.base.lower())
        if base is None:
            raise HollowError("no such window: %s" % over.base)
        if partition is None:
            partition = base.partition
        if order is None:
            order = base.order
        if frame is None:
            frame = base.frame
    return partition, order, frame


def _win_const(expr, env):
    v = evaluate(expr, env)
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if not isinstance(v, int):
        raise HollowError("window argument must be an integer")
    return v


def _same_key(ka, kb):
    for xv, yv in zip(ka, kb):
        if xv is None and yv is None:
            continue
        if xv is None or yv is None:
            return False
        if compare(xv, yv) != 0:
            return False
    return True


def _frame_span(frame, pos, P, keys, order, starts, ends, peer, scope, rows, aliases):
    """Inclusive [lo, hi] P-index span of the frame, before EXCLUDE. None/None default handled by caller."""
    n = len(P)
    g = peer[pos]
    kind = frame.kind
    # offsets (N PRECEDING / N FOLLOWING) are evaluated against the current row
    env = RowEnv(scope, rows[P[pos]], aliases)

    def bound_index(bound, is_start):
        tag, expr = bound
        if tag == 'UNBOUNDED_PRECEDING':
            return 0
        if tag == 'UNBOUNDED_FOLLOWING':
            return n - 1
        if tag == 'CURRENT':
            if kind == 'ROWS':
                return pos
            return starts[g] if is_start else ends[g]
        off = _win_const(expr, env)
        if off < 0:
            raise HollowError("frame offset must not be negative")
        if kind == 'ROWS':
            return (pos - off) if tag == 'PRECEDING' else (pos + off)
        if kind == 'GROUPS':
            tg = (g - off) if tag == 'PRECEDING' else (g + off)
            if is_start:
                return starts.get(tg, 0 if tg < 0 else n)
            return ends.get(tg, -1 if tg < 0 else n - 1)
        # RANGE with an offset: needs exactly one numeric ORDER BY key
        if not order or len(order) != 1:
            raise HollowError("RANGE with offset needs one ORDER BY term")
        desc = bool(order[0].desc)
        cur = keys[P[pos]][0]
        if cur is None:
            return pos
        if not isinstance(cur, (int, float)):
            raise HollowError("RANGE offset over non-numeric order key")
        signed = -off if (tag == 'PRECEDING') != desc else off
        target = cur + signed
        # keys are sorted ascending unless desc; find span whose key is within [cur-off, cur+off]
        lo_val, hi_val = (cur - off, cur + off)
        idxs = [q for q in range(n) if keys[P[q]][0] is not None and lo_val <= keys[P[q]][0] <= hi_val]
        if not idxs:
            return pos
        return min(idxs) if is_start else max(idxs)

    lo = bound_index(frame.start, True)
    hi = bound_index(frame.end, False)
    lo = max(0, min(lo, n))
    hi = max(-1, min(hi, n - 1))
    return lo, hi


def _window_values(db, scope, aliases, rows, winfuncs, named, envs=None):
    # envs: one RowEnv per row when the rows are groups of a GROUP BY (they carry the
    # group's aggregate values); None for plain rows
    n = len(rows)
    env = RowEnv(scope, None, aliases)
    results = {}
    for func in winfuncs:
        partition, order, frame = _resolve_window(func.over, named)
        # partition the rows, keeping input order within each partition
        groups, seen_order = {}, []
        if partition:
            for i in range(n):
                ev = envs[i] if envs is not None else env
                ev.row = rows[i]
                key = tuple(sort_key(evaluate(e, ev)) for e in partition)
                if key not in groups:
                    groups[key] = []
                    seen_order.append(key)
                groups[key].append(i)
        else:
            groups[None] = list(range(n))
            seen_order = [None]
        valmap = [None] * n
        for key in seen_order:
            _window_partition(scope, aliases, rows, groups[key], order, frame, func, valmap, envs)
        results[id(func)] = valmap
    return results


def _window_partition(scope, aliases, rows, idxs, order, frame, func, valmap, envs=None):
    env = RowEnv(scope, None, aliases)
    # order keys and sorted positions
    if order:
        keys = {}
        for i in idxs:
            ev = envs[i] if envs is not None else env
            ev.row = rows[i]
            keys[i] = tuple(evaluate(oi.expr, ev) for oi in order)
        descs = [bool(oi.desc) for oi in order]
        nulls = [oi.nulls for oi in order]

        def cmp(a, b):
            ka, kb = keys[a], keys[b]
            for j in range(len(order)):
                xv, yv = ka[j], kb[j]
                if xv is None or yv is None:
                    if xv is None and yv is None:
                        continue
                    place = nulls[j] or ('last' if descs[j] else 'first')
                    if place == 'first':
                        return -1 if xv is None else 1
                    return 1 if xv is None else -1
                c = compare(xv, yv)
                if c:
                    return -c if descs[j] else c
            return 0
        P = sorted(idxs, key=cmp_to_key(cmp))
    else:
        keys = {i: () for i in idxs}
        P = list(idxs)

    nump = len(P)
    # peer groups (equal on all ORDER BY keys); no ORDER BY -> one peer group
    peer = [0] * nump
    if order:
        g = 0
        for pos in range(1, nump):
            if not _same_key(keys[P[pos]], keys[P[pos - 1]]):
                g += 1
            peer[pos] = g
    starts, ends = {}, {}
    for pos in range(nump):
        gid = peer[pos]
        starts.setdefault(gid, pos)
        ends[gid] = pos

    name = func.name.lower()

    def rank_of(pos):
        return starts[peer[pos]] + 1

    for pos in range(nump):
        orig = P[pos]
        if envs is not None:
            env = envs[orig]
        env.row = rows[orig]
        if name == "row_number":
            valmap[orig] = pos + 1
        elif name == "rank":
            valmap[orig] = rank_of(pos)
        elif name == "dense_rank":
            valmap[orig] = peer[pos] + 1
        elif name == "percent_rank":
            valmap[orig] = 0.0 if nump <= 1 else float(rank_of(pos) - 1) / (nump - 1)
        elif name == "cume_dist":
            valmap[orig] = float(ends[peer[pos]] + 1) / nump
        elif name == "ntile":
            k = _win_const((func.args or [None])[0], env)
            if k is None or k < 1:
                raise HollowError("ntile argument must be positive")
            base, extra = divmod(nump, k)
            # buckets 1..extra have base+1 rows, the rest base rows
            if pos < extra * (base + 1):
                valmap[orig] = pos // (base + 1) + 1
            else:
                valmap[orig] = extra + (pos - extra * (base + 1)) // base + 1 if base else extra
        elif name in ("lag", "lead"):
            args = func.args or []
            off = _win_const(args[1], env) if len(args) >= 2 else 1
            src = pos - off if name == "lag" else pos + off
            if 0 <= src < nump:
                env.row = rows[P[src]]
                valmap[orig] = evaluate(args[0], env)
                env.row = rows[orig]
            else:
                valmap[orig] = evaluate(args[2], env) if len(args) >= 3 else None
        else:
            # frame-based: first_value / last_value / nth_value and aggregates
            if frame is None:
                if order:
                    lo, hi = 0, ends[peer[pos]]      # default RANGE UNBOUNDED PRECEDING .. CURRENT ROW
                else:
                    lo, hi = 0, nump - 1              # whole partition
                exclude = None
            else:
                lo, hi = _frame_span(frame, pos, P, keys, order, starts, ends, peer, scope, rows, aliases)
                exclude = frame.exclude
            span = list(range(lo, hi + 1)) if hi >= lo else []
            if exclude == 'CURRENT ROW':
                span = [q for q in span if q != pos]
            elif exclude == 'GROUP':
                span = [q for q in span if peer[q] != peer[pos]]
            elif exclude == 'TIES':
                span = [q for q in span if q == pos or peer[q] != peer[pos]]
            frame_rows = [rows[P[q]] for q in span]
            valmap[orig] = _window_frame_value(func, scope, aliases, frame_rows, env, rows, P, span)
    return


def _window_frame_value(func, scope, aliases, frame_rows, env, rows, P, span):
    name = func.name.lower()
    args = func.args or []
    if func.filter is not None:
        kept = []
        fenv = RowEnv(scope, None, aliases)
        for r in frame_rows:
            fenv.row = r
            if truthy(evaluate(func.filter, fenv)):
                kept.append(r)
        frame_rows = kept
    if name in ("first_value", "last_value", "nth_value"):
        if name == "nth_value":
            k = _win_const(args[1], env)
            if k is None or k < 1 or k > len(frame_rows):
                return None
            target = frame_rows[k - 1]
        elif not frame_rows:
            return None
        else:
            target = frame_rows[0] if name == "first_value" else frame_rows[-1]
        fenv = RowEnv(scope, target, aliases)
        return evaluate(args[0], fenv)
    # an aggregate over the frame rows
    value, _at = _aggregate(func, scope, frame_rows, aliases)
    return value


# --------------------------------------------------------------------------
# names of result columns
# --------------------------------------------------------------------------

def _render(expr):
    """A readable name for an unnamed result column."""
    kind = type(expr).__name__
    if kind == "Column":
        return expr.name
    if kind == "Literal":
        v = expr.value
        if v is None:
            return "NULL"
        if isinstance(v, str):
            return "'" + v.replace("'", "''") + "'"
        if isinstance(v, bytes):
            return "X'" + v.hex() + "'"
        return to_text(v)
    if kind == "Func":
        if getattr(expr, "star", False):
            return "%s(*)" % expr.name
        inner = ", ".join(_render(a) for a in (expr.args or ()))
        if getattr(expr, "distinct", False):
            inner = "DISTINCT " + inner
        return "%s(%s)" % (expr.name, inner)
    if kind == "Binary":
        return "%s %s %s" % (_render(expr.left), expr.op, _render(expr.right))
    if kind == "Unary":
        op = str(expr.op)
        return (op + " " if op.isalpha() else op) + _render(expr.operand)
    if kind == "Cast":
        return "CAST(%s AS %s)" % (_render(expr.expr), expr.type)
    if kind == "IsNull":
        return "%s IS %sNULL" % (_render(expr.expr), "NOT " if expr.negated else "")
    return kind.lower()


# --------------------------------------------------------------------------
# run_select
# --------------------------------------------------------------------------

def _constant(expr, what):
    if expr is None:
        return None
    v = evaluate(expr, RowEnv(Scope(), ()))
    if v is None:
        return None
    if isinstance(v, float) and v == int(v):
        v = int(v)
    if not isinstance(v, int):
        raise HollowError("datatype mismatch: %s must be an integer" % what)
    return v


def _ordinal(expr, n_columns, clause):
    """ORDER BY 2 / GROUP BY 2: a bare integer is a result column position."""
    if type(expr).__name__ == "Literal" and isinstance(expr.value, int) and not isinstance(expr.value, bool):
        n = expr.value
        if not 1 <= n <= n_columns:
            raise HollowError("%s term out of range - should be between 1 and %d" % (clause, n_columns))
        return n - 1
    return None


def _compound_parts(stmt):
    """A chain a UNION b EXCEPT c ... as [(None, a), ('UNION', b), ('EXCEPT', c)]."""
    parts = []
    while type(stmt).__name__ == "Compound":
        parts.append((stmt.op.upper(), stmt.right))
        stmt = stmt.left
    parts.append((None, stmt))
    parts.reverse()
    return parts


def _from_names(node, out):
    kind = type(node).__name__
    if kind == "TableRef":
        out.add((node.alias or node.name).lower())
    elif kind == "Derived" and node.alias:
        out.add(node.alias.lower())
    elif kind == "Join":
        _from_names(node.left, out)
        _from_names(node.right, out)
    return out


def _same_item(select, expr):
    """Position of the result column of select that is written like expr, or None."""
    items = getattr(select, "items", None) or []
    if any(type(i.expr).__name__ == "Star" for i in items):
        return None     # positions are not known before * is expanded
    is_col = type(expr).__name__ == "Column"
    for pos, item in enumerate(items):
        if item.expr == expr:
            return pos
        if is_col and type(item.expr).__name__ == "Column" and item.expr.name.lower() == expr.name.lower():
            a, b = item.expr.table, expr.table
            if a is None or b is None:
                # t.n and n are the same column when t is a table of that SELECT
                named = (a or b).lower()
                if named in _from_names(select.from_, set()):
                    return pos
            elif a.lower() == b.lower():
                return pos
    return None


def _run_compound(db, stmt, outer):
    """UNION, UNION ALL, INTERSECT, EXCEPT. All four have the same precedence and are
    applied left to right. Rows are compared like DISTINCT does: NULL equals NULL and
    1 equals 1.0. Column names (and affinities) are those of the first SELECT."""
    parts = _compound_parts(stmt)
    first = run_select(db, parts[0][1], outer)
    columns, affinities = first.columns, first.affinities
    # a set op compares by the collation of the matching column of the FIRST SELECT
    colls = getattr(first, "collations", None) or [None] * len(columns)
    rows = list(first.rows)
    names = [[c.lower() for c in columns]]

    def key(row):
        return tuple(sort_key(fold(v, c)) for v, c in zip(row, colls))

    def unique(seq):
        # of two rows that compare equal (1 and 1.0) SQLite keeps the one that came last
        kept = {}
        for row in seq:
            kept[key(row)] = row
        return list(kept.values())

    last_affinities = affinities
    for op, part in parts[1:]:
        right = run_select(db, part, outer)
        last_affinities = getattr(right, "in_affinities", None) or right.affinities
        if len(right.columns) != len(columns):
            raise HollowError("SELECTs to the left and right of %s do not have the same number "
                              "of result columns" % op)
        names.append([c.lower() for c in right.columns])
        if op == "UNION ALL":
            rows = rows + list(right.rows)
            continue
        keys = set(key(r) for r in right.rows)
        if op == "UNION":
            rows = unique(rows + list(right.rows))
        elif op == "INTERSECT":
            rows = unique(r for r in rows if key(r) in keys)
        elif op == "EXCEPT":
            rows = unique(r for r in rows if key(r) not in keys)
        else:
            raise HollowError("unknown compound operator: %s" % op)
        # SQLite gives the rows of these three in sorted order when nothing else is asked
        rows.sort(key=key)

    # ORDER BY of a compound: a column number, or the name of a result column
    # (of the first SELECT, else of a later one). Any other expression is refused.
    order_by = list(stmt.order_by or [])
    plan = []
    for n, term in enumerate(order_by, 1):
        written = explicit_collation(term.expr)   # ORDER BY 1 COLLATE NOCASE
        texpr = term.expr
        while type(texpr).__name__ == "Collate":
            texpr = texpr.expr
        pos = _ordinal(texpr, len(columns), "ORDER BY")
        if pos is None and type(texpr).__name__ == "Column" and texpr.table is None:
            want = texpr.name.lower()
            for part_names in names:
                if want in part_names:
                    pos = part_names.index(want)
                    break
        if pos is None:
            # or the very expression of a result column: ... ORDER BY n + 1, ORDER BY a.n
            for _op, part in parts:
                pos = _same_item(part, texpr)
                if pos is not None:
                    break
        if pos is None:
            ordinal = "%d%s" % (n, "st" if n % 10 == 1 and n != 11 else "nd" if n % 10 == 2 and n != 12
                                else "rd" if n % 10 == 3 and n != 13 else "th")
            raise HollowError("%s ORDER BY term does not match any column in the result set" % ordinal)
        tcoll = (None if written == "BINARY" else written) if written else colls[pos]
        plan.append((pos, bool(term.desc), tcoll, getattr(term, "nulls", None)))
    if plan:
        def cmp_rows(x, y):
            for pos, desc, tcoll, nulls in plan:
                xv, yv = fold(x[pos], tcoll), fold(y[pos], tcoll)
                if xv is None or yv is None:
                    if xv is None and yv is None:
                        continue
                    place = nulls or ('last' if desc else 'first')
                    if place == 'first':
                        return -1 if xv is None else 1
                    return 1 if xv is None else -1
                c = compare(xv, yv)
                if c:
                    return -c if desc else c
            return 0
        rows.sort(key=cmp_to_key(cmp_rows))     # stable

    limit = _constant(stmt.limit, "LIMIT")
    offset = _constant(stmt.offset, "OFFSET")
    if offset is not None and offset > 0:
        rows = rows[offset:]
    if limit is not None and limit >= 0:
        rows = rows[:limit]
    result = Result(columns, rows, affinities=affinities)
    result.in_affinities = last_affinities
    result.collations = colls
    return result


def run_select(db, stmt, outer=None):
    if type(stmt).__name__ == "Compound":
        return _run_compound(db, stmt, outer)
    scope = Scope()
    scope.db = db
    scope.outer = outer     # the RowEnv of the query around this one, for a subquery
    from_ = getattr(stmt, "from_", None)
    rows = (_from_rows(db, from_, scope, getattr(stmt, "where", None))
            if from_ is not None and from_ != [] else [()])

    # result columns, with * expanded
    items = []  # (expr, name, wide-row index or None)
    for item in stmt.items:
        expr = item.expr
        if type(expr).__name__ == "Star":
            if not scope.sources:
                raise HollowError("no tables specified")
            want = expr.table.lower() if getattr(expr, "table", None) else None
            # a JOIN ... USING (col) column shows once in SELECT *: the first copy
            # carries the coalesced value, the later copies are suppressed.
            using_first = {idxs[0]: key for key, idxs in scope.coalesce.items()}
            using_dup = {i for idxs in scope.coalesce.values() for i in idxs[1:]}
            hit = False
            for src in scope.sources:
                if want is None or src.alias == want:
                    hit = True
                    for i, name in enumerate(src.names):
                        widx = src.offset + i
                        if widx in scope.hidden:
                            continue
                        if want is None and widx in using_dup:
                            continue
                        if want is None and widx in using_first:
                            col = using_first[widx]
                            items.append((N.Column(None, col), col, None))
                        else:
                            items.append((None, name, widx))
            if not hit:
                raise HollowError("no such table: %s" % expr.table)
        else:
            name = item.alias
            if not name:
                # an unnamed column is called by its text, as it was written
                name = expr.name if type(expr).__name__ == "Column" else (getattr(item, "text", None) or _render(expr))
            items.append((expr, name, None))
    columns = [name for _e, name, _i in items]
    # the affinity a result column carries when this query is a table in FROM
    affinities = []
    for expr, _n, idx in items:
        if idx is not None:
            affinities.append(scope.affinity_at[idx])
        elif type(expr).__name__ == "Column":
            try:
                at = scope.index(expr.table, expr.name)
            except HollowError:
                at = None
            affinities.append(scope.affinity_at[at] if at is not None else None)
        elif type(expr).__name__ == "Cast":
            affinities.append(affinity_of(expr.type))
        else:
            affinities.append(None)
    # the collation each result column carries, for DISTINCT and for a compound set op
    out_collations = [_expr_collation(scope, expr, idx) for expr, _n, idx in items]

    aliases = {}
    for item in stmt.items:
        if getattr(item, "alias", None) and type(item.expr).__name__ != "Star":
            aliases.setdefault(item.alias.lower(), item.expr)

    # WHERE
    where = getattr(stmt, "where", None)
    if where is not None:
        probe = []
        _collect_aggregates(where, probe)
        if probe:
            raise HollowError("misuse of aggregate: %s()" % probe[0].name.lower())
        env = RowEnv(scope, None, aliases)
        kept = []
        for row in rows:
            env.row = row
            if truthy(evaluate(where, env)):  # NULL is not true: the row is dropped
                kept.append(row)
        rows = kept

    order_by = list(getattr(stmt, "order_by", None) or [])
    group_by = list(getattr(stmt, "group_by", None) or [])
    having = getattr(stmt, "having", None)

    # how each ORDER BY term is found: a result position, or an expression
    order_plan = []
    order_explicit = []     # ORDER BY x COLLATE NOCASE: the collation written on the term, or None
    for term in order_by:
        texpr = term.expr
        order_explicit.append(explicit_collation(texpr))
        while type(texpr).__name__ == "Collate":
            texpr = texpr.expr
        pos = _ordinal(texpr, len(items), "ORDER BY")
        if pos is None and type(texpr).__name__ == "Column" and texpr.table is None:
            # a result alias wins over a table column of the same name
            key = texpr.name.lower()
            for i, item_name in enumerate(columns):
                if items[i][0] is not None and item_name.lower() == key and key in aliases:
                    pos = i
                    break
        order_plan.append((pos, texpr, bool(getattr(term, "desc", False))))
    order_nulls = [getattr(t, "nulls", None) for t in order_by]   # 'first', 'last', or None

    aggs = []
    for expr, _n, _i in items:
        _collect_aggregates(expr, aggs)
    _collect_aggregates(having, aggs)
    for pos, expr, _d in order_plan:
        if pos is None:
            _collect_aggregates(expr, aggs)

    winfuncs = []
    _wseen = set()
    for expr, _n, _i in items:
        _collect_windows(expr, winfuncs, _wseen)
    for pos, expr, _d in order_plan:
        if pos is None:
            _collect_windows(expr, winfuncs, _wseen)
    named_windows = {nm: w for nm, w in (getattr(stmt, "window", None) or [])}

    produced = []  # (result row, order keys)

    # ORDER BY a NOCASE column sorts case-blind: the key is folded, the value shown is not
    def _term_collation(pos, expr):
        # ORDER BY an alias takes the collation of the expression behind it,
        # including an explicit COLLATE: ... s COLLATE NOCASE AS t ... ORDER BY t
        if pos is not None:
            return _expr_collation(scope, items[pos][0], items[pos][2])
        return _expr_collation(scope, expr)
    order_colls = [(None if written == "BINARY" else written) if written else _term_collation(pos, expr)
                   for (pos, expr, _d), written in zip(order_plan, order_explicit)]

    def emit(env):
        out = tuple(env.row[idx] if expr is None else evaluate(expr, env) for expr, _n, idx in items)
        keys = tuple(fold(out[pos] if pos is not None else evaluate(expr, env), coll)
                     for (pos, expr, _d), coll in zip(order_plan, order_colls))
        produced.append((out, keys))

    if group_by or aggs or having is not None:
        if having is not None and not group_by and not aggs:
            raise HollowError("a GROUP BY clause is required before HAVING")
        # GROUP BY 1 and GROUP BY alias mean the result column
        group_exprs = []
        group_colls = []
        for g in group_by:
            pos = _ordinal(g, len(items), "GROUP BY")
            if pos is not None:
                if items[pos][0] is None:
                    idx = items[pos][2]
                    group_exprs.append(idx)
                else:
                    group_exprs.append(items[pos][0])
                group_colls.append(out_collations[pos])
            else:
                group_exprs.append(g)
                group_colls.append(_expr_collation(scope, g))
        for g in group_exprs:
            if not isinstance(g, int):
                probe = []
                _collect_aggregates(g, probe)
                if probe:
                    raise HollowError("aggregate functions are not allowed in the GROUP BY clause")
        groups = {}
        if group_exprs:
            env = RowEnv(scope, None, aliases)
            for row in rows:
                env.row = row
                # sort_key makes 1 and 1.0 one group, and all NULLs one group;
                # fold() makes a NOCASE / RTRIM key group the way that collation sees it
                key = tuple(sort_key(fold(row[g] if isinstance(g, int) else evaluate(g, env), c))
                            for g, c in zip(group_exprs, group_colls))
                groups.setdefault(key, []).append(row)
            ordered = [groups[k] for k in sorted(groups)]
        else:
            ordered = [rows]  # no GROUP BY: one group, even over zero rows
        kept_envs = []
        for group in ordered:
            values = {}
            bare_row = None
            minmax = 0
            for func in aggs:
                value, at = _aggregate(func, scope, group, aliases)
                values[id(func)] = value
                if func.name.lower() in ("min", "max"):
                    minmax += 1
                    if at is not None:
                        bare_row = group[at]
            # A column outside any aggregate: with exactly one MIN or MAX,
            # SQLite takes it from the row that holds that minimum or maximum.
            if minmax != 1 or bare_row is None:
                bare_row = group[0] if group else (None,) * scope.width
            env = RowEnv(scope, bare_row, aliases, values)
            if having is not None and not truthy(evaluate(having, env)):
                continue
            kept_envs.append(env)
        if winfuncs:
            # window functions run after GROUP BY and HAVING, over the groups that are left:
            # each group's aggregates are visible inside OVER (ORDER BY sum(v))
            kept_rows = [e.row for e in kept_envs]
            winvals = _window_values(db, scope, aliases, kept_rows, winfuncs, named_windows, kept_envs)
            for i, env in enumerate(kept_envs):
                for fid, col in winvals.items():
                    env.aggregates[fid] = col[i]
        for env in kept_envs:
            emit(env)
    elif winfuncs:
        winvals = _window_values(db, scope, aliases, rows, winfuncs, named_windows)
        env = RowEnv(scope, None, aliases)
        for i, row in enumerate(rows):
            env.row = row
            env.aggregates = {fid: col[i] for fid, col in winvals.items()}
            emit(env)
    else:
        env = RowEnv(scope, None, aliases)
        for row in rows:
            env.row = row
            emit(env)

    # DISTINCT: NULLs count as equal to each other, 1 equals 1.0; first one kept
    if getattr(stmt, "distinct", False):
        seen = set()
        unique = []
        for out, keys in produced:
            k = tuple(sort_key(fold(v, c)) for v, c in zip(out, out_collations))
            if k not in seen:
                seen.add(k)
                unique.append((out, keys))
        produced = unique

    # ORDER BY: NULL first, then numbers, then text, then blobs; DESC reverses all
    if order_plan:
        def cmp_rows(x, y):
            for i, (_pos, _expr, desc) in enumerate(order_plan):
                xv, yv = x[1][i], y[1][i]
                if xv is None or yv is None:
                    if xv is None and yv is None:
                        continue
                    # NULLS FIRST/LAST is absolute; the default is FIRST for ASC, LAST for DESC
                    place = order_nulls[i] or ('last' if desc else 'first')
                    if place == 'first':
                        return -1 if xv is None else 1
                    return 1 if xv is None else -1
                c = compare(xv, yv)
                if c:
                    return -c if desc else c
            return 0
        produced.sort(key=cmp_to_key(cmp_rows))  # stable

    result = [out for out, _k in produced]

    limit = _constant(getattr(stmt, "limit", None), "LIMIT")
    offset = _constant(getattr(stmt, "offset", None), "OFFSET")
    if offset is not None and offset > 0:
        result = result[offset:]
    if limit is not None and limit >= 0:  # a negative LIMIT means no limit
        result = result[:limit]

    out = Result(columns, result, affinities=affinities)
    out.collations = out_collations
    return out
