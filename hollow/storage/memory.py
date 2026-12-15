"""The reference storage backend: everything in dictionaries, nothing on disk.
Written by Ada. Every other backend must behave exactly like this one.
"""
from .btree import entry_key, sort_key
from .errors import StorageError


class MemoryStorage:
    def __init__(self):
        self._tables = {}               # name -> {'columns': [...], 'rows': {rowid: row}}
        self._indexes = {}              # lower name -> (name, table, [column names], unique, [collations])
        self._saved = None              # tables and indexes as they were at begin()
        self._savepoints = []           # [name, (tables, indexes) copy]: a named stack
        self.in_transaction = False
        self.rollbacks = 0              # how many times the content went back in time

    def create_table(self, name, columns):
        self._tables[name] = {'columns': list(columns), 'rows': {}}

    def drop_table(self, name):
        del self._tables[name]
        self._indexes = {k: v for k, v in self._indexes.items() if v[1] != name}

    def alter_table(self, name, new_name, columns, convert=None):
        """New name and/or new columns for a table. convert(row) -> row is applied to every
        row when given (ADD COLUMN). Rowids do not move."""
        t = self._tables.pop(name)
        old_names = [c.name.lower() for c in t['columns']]
        kept = {c.name.lower(): c.name for c in columns}
        for k, (iname, table, cols, unique, colls) in list(self._indexes.items()):
            if table == name:
                # an index column keeps its name if it survives; a renamed column (same
                # count and order) follows by position. DROP COLUMN never drops one in use.
                remapped = [kept.get(c.lower()) or columns[old_names.index(c.lower())].name
                            for c in cols]
                self._indexes[k] = (iname, new_name, remapped, unique, list(colls))
        t['columns'] = list(columns)
        if convert is not None:
            t['rows'] = {rowid: tuple(convert(row)) for rowid, row in t['rows'].items()}
        self._tables[new_name] = t

    def schema(self):
        return {name: t['columns'] for name, t in self._tables.items()}

    def insert(self, table, row, rowid=None):
        t = self._tables[table]
        if rowid is None:
            rowid = max(t['rows'], default=0) + 1  # like SQLite: one more than the highest
        elif rowid in t['rows']:
            raise StorageError("rowid %d already exists" % rowid)
        t['rows'][rowid] = tuple(row)
        return rowid

    def has_rowid(self, table, rowid):
        return rowid in self._tables[table]['rows']

    def scan(self, table):
        """(rowid, row) in rowid order. A snapshot: the caller may write while reading."""
        return iter(list(self._tables[table]['rows'].items()))

    def update(self, table, rowid, row):
        self._tables[table]['rows'][rowid] = tuple(row)

    def delete(self, table, rowid):
        del self._tables[table]['rows'][rowid]

    # -- indexes: the reference is a sort of the rows, done on every call ------
    def create_index(self, name, table, columns, unique=False, collations=None):
        if name.lower() in self._indexes:
            raise StorageError("index %s already exists" % name)
        if name.lower() in self._tables:
            raise StorageError("there is already a table named %s" % name)
        self._positions(table, columns)
        columns = list(columns)
        colls = list(collations) if collations is not None else [None] * len(columns)
        self._indexes[name.lower()] = (name, table, columns, bool(unique), colls)

    def drop_index(self, name):
        if name.lower() not in self._indexes:
            raise StorageError("no such index: %s" % name)
        del self._indexes[name.lower()]

    def indexes(self):
        return {k: (n, t, list(c), u, list(cl))
                for k, (n, t, c, u, cl) in self._indexes.items()}

    def _positions(self, table, columns):
        names = [c.name.lower() for c in self._tables[table]['columns']]
        try:
            return [names.index(c.lower()) for c in columns]
        except ValueError:
            raise StorageError("no such column in %s(%s)" % (table, ", ".join(columns)))

    def _entries(self, index):
        try:
            _, table, columns, _, _ = self._indexes[index.lower()]
        except KeyError:
            raise StorageError("no such index: %s" % index)
        at = self._positions(table, columns)
        return sorted(entry_key([row[p] if p < len(row) else None for p in at], rowid)
                      for rowid, row in self._tables[table]['rows'].items())

    def range(self, index, low=None, high=None, low_open=False, high_open=False):
        out = []
        for skey in self._entries(index):
            if low is not None:
                head, lk = skey[:len(low)], tuple(sort_key(v) for v in low)
                if head < lk or (low_open and head == lk):
                    continue
            if high is not None:
                head, hk = skey[:len(high)], tuple(sort_key(v) for v in high)
                if head > hk or (high_open and head == hk):
                    continue
            out.append(skey[-1])
        return out

    def seek(self, index, key):
        return self.range(index, tuple(key), tuple(key))

    def read(self, table, rowid):
        return self._tables[table]['rows'][rowid]

    def _copy(self):
        return ({name: {'columns': list(t['columns']), 'rows': dict(t['rows'])}
                 for name, t in self._tables.items()}, dict(self._indexes))

    def begin(self):
        if self.in_transaction:
            raise StorageError("cannot start a transaction within a transaction")
        self._saved = self._copy()
        self._savepoints = []
        self.in_transaction = True

    def commit(self):
        self._saved = None
        self._savepoints = []
        self.in_transaction = False

    def rollback(self):
        # Full ROLLBACK: back to the state before the transaction began, whether it
        # was opened by BEGIN (_saved) or by a bare SAVEPOINT (its first snapshot).
        if self._saved is not None:
            self._tables, self._indexes = self._saved
        elif self._savepoints:
            self._tables, self._indexes = self._savepoints[0][1]
        self._saved = None
        self._savepoints = []
        self.in_transaction = False
        self.rollbacks += 1

    # -- savepoints: a named stack of snapshots inside a transaction ----------
    def savepoint(self, name):
        """Mark a point to roll back to. A SAVEPOINT outside a transaction opens
        one; RELEASE of that same savepoint then commits it."""
        if not self.in_transaction:
            self.in_transaction = True       # opened by savepoint; _saved stays None
        self._savepoints.append([name, self._copy()])

    def _find_savepoint(self, name):
        key = name.lower()                   # savepoint names are case-blind, like SQLite
        for i in range(len(self._savepoints) - 1, -1, -1):   # the most recent match
            if self._savepoints[i][0].lower() == key:
                return i
        raise StorageError("no such savepoint: %s" % name)

    def rollback_to(self, name):
        i = self._find_savepoint(name)
        tables, indexes = self._savepoints[i][1]
        # a fresh copy: the live content must not share objects with the kept
        # snapshot, which may be rolled back to again before it is released.
        self._tables = {n: {'columns': list(t['columns']), 'rows': dict(t['rows'])}
                        for n, t in tables.items()}
        self._indexes = dict(indexes)
        del self._savepoints[i + 1:]         # savepoints above it are cancelled; it stays
        self.rollbacks += 1

    def release(self, name):
        i = self._find_savepoint(name)
        del self._savepoints[i:]             # pop it and all above; the changes are kept
        if not self._savepoints and self._saved is None:
            self.in_transaction = False      # the bottom of a savepoint-opened transaction

    def close(self):
        pass
