"""AST nodes. Owner: Ada. Plain classes; the fields are listed in team/INTERFACE.md."""


class Node:
    fields = ()

    def __init__(self, *args, **kw):
        for name, value in zip(self.fields, args):
            setattr(self, name, value)
        for name in self.fields[len(args):]:
            setattr(self, name, kw.pop(name, None))
        if kw:
            raise TypeError('unknown fields: %s' % ', '.join(kw))

    def __repr__(self):
        return '%s(%s)' % (type(self).__name__,
                           ', '.join('%s=%r' % (f, getattr(self, f)) for f in self.fields))

    def __eq__(self, other):
        return type(self) is type(other) and all(
            getattr(self, f) == getattr(other, f) for f in self.fields)

    __hash__ = None


def _node(name, fields):
    return type(name, (Node,), {'fields': tuple(fields.split())})


# statements
CreateTable = _node('CreateTable', 'name columns if_not_exists pk_columns')
DropTable = _node('DropTable', 'name if_exists')
CreateIndex = _node('CreateIndex', 'name table columns unique if_not_exists collations')   # columns: names; collations: per column 'NOCASE'/'RTRIM'/None
DropIndex = _node('DropIndex', 'name if_exists')
Begin = _node('Begin', '')
Commit = _node('Commit', '')
Rollback = _node('Rollback', 'to')          # to: a savepoint name, or None for a full rollback
Savepoint = _node('Savepoint', 'name')
Release = _node('Release', 'name')
AlterTable = _node('AlterTable', 'name action arg1 arg2')
# action: 'ADD' (arg1: ColumnDef), 'RENAME' (arg1: new table name),
#         'RENAME COLUMN' (arg1: old name, arg2: new name)
Insert = _node('Insert', 'table columns rows select conflict upsert')
# upsert: an Upsert node for INSERT ... ON CONFLICT ..., else None
Upsert = _node('Upsert', 'target action sets where')
# target: the conflict-target column names (or None for a bare ON CONFLICT);
# action: 'NOTHING' or 'UPDATE'; sets: [(column, expr)]; where: the DO UPDATE ... WHERE expr, or None.
# In the SET and WHERE expressions, a bare column is the existing row, 'excluded.col' the row that would insert.
Update = _node('Update', 'table sets where')
Delete = _node('Delete', 'table where')
Select = _node('Select', 'items from_ where group_by having order_by limit offset distinct window')
# window: [(name, Window)] from a trailing WINDOW clause, or None
Compound = _node('Compound', 'op left right order_by limit offset')
With = _node('With', 'recursive ctes query')
# recursive: True for WITH RECURSIVE; ctes: [CTE] in written order (a later one may use an earlier);
# query: the Select or Compound the WITH prefixes. A CTE name resolves as a table everywhere the
# query (and its subqueries) can see a table.
CTE = _node('CTE', 'name columns select')     # columns: [name, ...] renaming the output, or None
# op: 'UNION', 'UNION ALL', 'INTERSECT', 'EXCEPT'; left: Select or Compound (they chain to the left),
# right: Select. order_by / limit / offset are set on the outermost Compound only.

ColumnDef = _node('ColumnDef', 'name type primary_key not_null unique default default_sql check')
# default: the parsed expression; default_sql: the same as written, for storage to persist.
# check: the SQL text of a CHECK constraint on the row (or None). A table-level CHECK is folded
# onto a column too; every check is evaluated against the whole row, so which column holds it
# does not matter. Several checks on one column are joined with AND.
SelectItem = _node('SelectItem', 'expr alias text')      # text: the expression as written
Star = _node('Star', 'table')
TableRef = _node('TableRef', 'name alias')
Derived = _node('Derived', 'select alias')               # FROM (SELECT ...) [AS] alias; alias may be None
Join = _node('Join', 'left right kind on using')          # kind: INNER, LEFT, RIGHT, FULL, CROSS; using: [col, ...] shared by USING, else None
OrderItem = _node('OrderItem', 'expr desc nulls')   # nulls: 'first', 'last', or None (SQLite default)

# expressions
Literal = _node('Literal', 'value')
Column = _node('Column', 'table name')
Unary = _node('Unary', 'op operand')                      # op: '-', 'NOT'
Binary = _node('Binary', 'op left right')
Func = _node('Func', 'name args star distinct filter over')   # name is lower case
# filter: a FILTER (WHERE e) predicate on an aggregate, or None.
# over: a Window node for a window function (func(...) OVER ...), or None.
Window = _node('Window', 'base partition order frame')
# base: a named-window this one extends (OVER w / OVER (w ...)), or None.
# partition: [expr] of PARTITION BY, or None; order: [OrderItem] of ORDER BY, or None;
# frame: a Frame node, or None (then the default frame applies).
Frame = _node('Frame', 'kind start end exclude')
# kind: 'ROWS' | 'RANGE' | 'GROUPS'; start/end: (bound, expr) with bound in
# UNBOUNDED_PRECEDING, PRECEDING, CURRENT, FOLLOWING, UNBOUNDED_FOLLOWING (expr only for PRECEDING/FOLLOWING).
# exclude: None | 'NO OTHERS' | 'CURRENT ROW' | 'GROUP' | 'TIES'.
IsNull = _node('IsNull', 'expr negated')
InList = _node('InList', 'expr items negated')         # items: a list, or a Select for IN (SELECT ...)
Subquery = _node('Subquery', 'select')                    # (SELECT ...) used as a value
Exists = _node('Exists', 'select')
Between = _node('Between', 'expr low high negated')
Like = _node('Like', 'expr pattern negated escape')   # escape: the ESCAPE expr, or None
Case = _node('Case', 'operand whens else_')               # whens: list of (cond, result)
Cast = _node('Cast', 'expr type')
Collate = _node('Collate', 'expr name')                  # expr COLLATE name; name: BINARY, NOCASE, RTRIM
