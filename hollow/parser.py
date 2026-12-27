"""Tokens -> AST. Recursive descent; one method per precedence level. Owner: Ada."""
from . import nodes as N
from .errors import HollowError
from .tokenizer import tokenize


class Parser:
    def __init__(self, sql):
        self.sql = sql
        self.toks = tokenize(sql)
        self.i = 0

    # -- helpers
    @property
    def tok(self):
        return self.toks[self.i]

    def peek(self, k):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def error(self):
        tok = self.tok
        if tok.kind == 'EOF':
            return HollowError('incomplete input')
        return HollowError('near "%s": syntax error' % (tok.value,))

    def kw(self, *words):
        """If the next tokens are these keywords, consume them and say True."""
        for k, w in enumerate(words):
            t = self.peek(k)
            if t.kind != 'KEYWORD' or t.value != w:
                return False
        self.i += len(words)
        return True

    def op(self, value):
        if self.tok.kind == 'OP' and self.tok.value == value:
            self.i += 1
            return True
        return False

    def at_op(self, value):
        return self.tok.kind == 'OP' and self.tok.value == value

    def expect_kw(self, *words):
        if not self.kw(*words):
            raise self.error()

    def expect_op(self, value):
        if not self.op(value):
            raise self.error()

    def word(self, *words):
        """Like kw(), for words that are not reserved here (ALTER, ADD, COLUMN, RENAME, TO):
        they stay usable as names, so they are matched as bare identifiers, any case."""
        for k, w in enumerate(words):
            t = self.peek(k)
            if t.kind not in ('IDENT', 'KEYWORD') or str(t.value).upper() != w \
                    or self.sql[t.pos] in '"`[':
                return False
        self.i += len(words)
        return True

    def ident(self):
        t = self.tok
        if t.kind not in ('IDENT', 'DTKW'):
            raise self.error()
        self.i += 1
        return t.value

    # -- statements
    def statements(self):
        out = []
        while True:
            while self.op(';'):
                pass
            if self.tok.kind == 'EOF':
                return out
            out.append(self.statement())
            if self.tok.kind != 'EOF' and not self.op(';'):
                raise self.error()

    def statement(self):
        if self.kw('WITH'):
            return self.with_statement()
        if self.kw('SELECT'):
            return self.select()
        if self.kw('VALUES'):
            return self.select(values=True)
        if self.kw('INSERT'):
            conflict = None
            if self.kw('OR'):
                if self.word('IGNORE'):
                    conflict = 'IGNORE'
                elif self.word('REPLACE'):
                    conflict = 'REPLACE'
                else:
                    raise self.error()
            self.expect_kw('INTO')
            return self.insert(conflict)
        if self.kw('UPDATE'):
            return self.update()
        if self.kw('DELETE', 'FROM'):
            table = self.ident()
            return N.Delete(table, self.expr() if self.kw('WHERE') else None)
        if self.kw('CREATE', 'TABLE'):
            return self.create_table()
        if self.kw('DROP', 'TABLE'):
            if_exists = self.kw('IF', 'EXISTS')
            return N.DropTable(self.ident(), if_exists)
        if self.kw('CREATE', 'UNIQUE') and self.word('INDEX'):
            return self.create_index(True)
        if self.kw('CREATE') and self.word('INDEX'):
            return self.create_index(False)
        if self.kw('DROP') and self.word('INDEX'):
            if_exists = self.kw('IF', 'EXISTS')
            return N.DropIndex(self.ident(), if_exists)
        if self.word('BEGIN'):
            self.word('DEFERRED') or self.word('IMMEDIATE') or self.word('EXCLUSIVE')
            self.word('TRANSACTION')
            return N.Begin()
        if self.word('COMMIT') or self.word('END'):
            self.word('TRANSACTION')
            return N.Commit()
        if self.word('ROLLBACK'):
            self.word('TRANSACTION')
            if self.word('TO'):
                self.word('SAVEPOINT')
                return N.Rollback(self.ident())
            return N.Rollback()
        if self.word('SAVEPOINT'):
            return N.Savepoint(self.ident())
        if self.word('RELEASE'):
            self.word('SAVEPOINT')
            return N.Release(self.ident())
        if self.word('ALTER') and self.kw('TABLE'):
            return self.alter_table()
        raise self.error()

    def with_statement(self):
        """WITH [RECURSIVE] name [(cols)] AS (select) [, ...] <SELECT|VALUES ...>. The word
        WITH is already read. The CTE body is a full query (one SELECT/VALUES or a compound)."""
        recursive = bool(self.kw('RECURSIVE'))
        ctes = []
        while True:
            name = self.ident()
            columns = None
            if self.op('('):
                columns = []
                while True:
                    columns.append(self.ident())
                    if not self.op(','):
                        break
                self.expect_op(')')
            self.expect_kw('AS')
            self.expect_op('(')
            if self.kw('VALUES'):
                body = self.select(values=True)
            else:
                self.expect_kw('SELECT')
                body = self.select()
            self.expect_op(')')
            ctes.append(N.CTE(name, columns, body))
            if not self.op(','):
                break
        if self.kw('VALUES'):
            query = self.select(values=True)
        else:
            self.expect_kw('SELECT')
            query = self.select()
        return N.With(recursive, ctes, query)

    def alter_table(self):
        name = self.ident()
        if self.word('RENAME', 'TO'):
            return N.AlterTable(name, 'RENAME', self.ident())
        if self.word('RENAME'):
            self.word('COLUMN')
            old = self.ident()
            if not self.word('TO'):
                raise self.error()
            return N.AlterTable(name, 'RENAME COLUMN', old, self.ident())
        if self.word('ADD'):
            self.word('COLUMN')
            return N.AlterTable(name, 'ADD', self.column_def())
        if self.word('DROP'):
            self.word('COLUMN')
            return N.AlterTable(name, 'DROP', self.ident())
        raise self.error()

    def create_index(self, unique):
        """CREATE [UNIQUE] INDEX [IF NOT EXISTS] name ON table (column [ASC|DESC], ...).
        Only plain columns: an index on an expression, or a partial one, is a syntax error here."""
        ine = self.kw('IF', 'NOT', 'EXISTS')
        name = self.ident()
        self.expect_kw('ON')
        table = self.ident()
        self.expect_op('(')
        cols = []
        collations = []
        while True:
            cols.append(self.ident())
            if self.at_collate():               # CREATE INDEX ... (col COLLATE NOCASE)
                c = self.collation_name().upper()  # the index column compares in this collation
                collations.append(c if c in ('NOCASE', 'RTRIM') else None)
            else:
                collations.append(None)
            self.kw('ASC') or self.kw('DESC')
            if not self.op(','):
                break
        self.expect_op(')')
        return N.CreateIndex(name, table, cols, unique, ine, collations)

    def create_table(self):
        ine = self.kw('IF', 'NOT', 'EXISTS')
        name = self.ident()
        self.expect_op('(')
        cols = []
        pk_columns = None
        table_checks = []
        while True:
            # table-level PRIMARY KEY (a, b)
            if self.tok[:2] == ('KEYWORD', 'PRIMARY') and self.peek(1).kind in ('IDENT', 'KEYWORD') \
                    and str(self.peek(1).value).upper() == 'KEY':
                self.word('PRIMARY', 'KEY')
                self.expect_op('(')
                pk_columns = [self.ident()]
                while self.op(','):
                    pk_columns.append(self.ident())
                self.expect_op(')')
            elif self._at_check():                       # table-level CHECK ( expr )
                table_checks.append(self.check_expr())
            else:
                cols.append(self.column_def())
            if not self.op(','):
                break
        self.expect_op(')')
        # A table-level CHECK is evaluated against the whole row like a column one, so fold it
        # onto the first column: storage persists it per column and the executor runs them all.
        for text in table_checks:
            if cols:
                cols[0].check = text if cols[0].check is None else '(%s) AND (%s)' % (cols[0].check, text)
        return N.CreateTable(name, cols, ine, pk_columns)

    def _at_check(self):
        return self.tok.kind == 'IDENT' and str(self.tok.value).upper() == 'CHECK'

    def check_expr(self):
        """CHECK ( expr ): returns the SQL text of the expression (parsed again when enforced)."""
        self.ident()                      # consume CHECK
        self.expect_op('(')
        start = self.tok.pos
        self.expr()
        text = self.sql[start:self.tok.pos].strip()
        self.expect_op(')')
        return text

    def column_def(self):
        col = N.ColumnDef(self.ident(), '', False, False, False, None)
        words = []
        while self.tok.kind == 'IDENT' and not self._at_check():
            words.append(self.ident())
        if words and self.op('('):          # VARCHAR(20), DECIMAL(10, 2)
            while not self.op(')'):
                if self.tok.kind == 'EOF':
                    raise self.error()
                self.i += 1
        col.type = ' '.join(words).upper()
        while True:
            if self.tok[:2] == ('KEYWORD', 'PRIMARY') and self.word('PRIMARY', 'KEY'):
                col.primary_key = True
            elif self.kw('NOT', 'NULL'):
                col.not_null = True
            elif self.kw('UNIQUE'):
                col.unique = True
            elif self.kw('DEFAULT'):
                start = self.tok.pos
                col.default = self.unary(collate=False)
                col.default_sql = self.sql[start:self.tok.pos].strip()
            elif self.at_collate():         # COLLATE after another constraint: kept in the type text
                col.type = (col.type + ' COLLATE ' + self.collation_name()).strip()
            elif self._at_check():
                text = self.check_expr()
                col.check = text if col.check is None else '(%s) AND (%s)' % (col.check, text)
            else:
                break
        return col

    def insert(self, conflict=None):
        table = self.ident()
        columns = None
        if self.op('('):
            columns = [self.ident()]
            while self.op(','):
                columns.append(self.ident())
            self.expect_op(')')
        rows, select = None, None
        if self.kw('DEFAULT', 'VALUES'):
            rows = 'DEFAULT'
        elif self.kw('SELECT'):
            select = self.select()
        else:
            self.expect_kw('VALUES')
            rows = []
            while True:
                self.expect_op('(')
                rows.append(self.expr_list())
                self.expect_op(')')
                if not self.op(','):
                    break
        upsert = self.upsert() if self.kw('ON') else None
        return N.Insert(table, columns, rows, select, conflict, upsert)

    def upsert(self):
        """ON CONFLICT [ (col, ...) [WHERE expr] ] DO { NOTHING | UPDATE SET a = e, ... [WHERE expr] }.
        The 'ON' keyword is already consumed."""
        if not self.word('CONFLICT'):
            raise self.error()
        target = None
        if self.op('('):
            target = [self.ident()]
            while self.op(','):
                target.append(self.ident())
            self.expect_op(')')
            if self.kw('WHERE'):      # partial-index predicate: parsed, not used
                self.expr()
        if not self.word('DO'):
            raise self.error()
        if self.word('NOTHING'):
            return N.Upsert(target, 'NOTHING', None, None)
        self.expect_kw('UPDATE')
        self.expect_kw('SET')
        sets = []
        while True:
            col = self.ident()
            self.expect_op('=')
            sets.append((col, self.expr()))
            if not self.op(','):
                break
        where = self.expr() if self.kw('WHERE') else None
        return N.Upsert(target, 'UPDATE', sets, where)

    def update(self):
        table = self.ident()
        self.expect_kw('SET')
        sets = []
        while True:
            col = self.ident()
            self.expect_op('=')
            sets.append((col, self.expr()))
            if not self.op(','):
                break
        return N.Update(table, sets, self.expr() if self.kw('WHERE') else None)

    def values_core(self):
        """VALUES (..), (..) used as a query, the word VALUES already read: each row is a
        SELECT without FROM, the rows are joined by UNION ALL, the columns are column1, column2..."""
        q = None
        while True:
            self.expect_op('(')
            exprs = self.expr_list()
            self.expect_op(')')
            row = N.Select([N.SelectItem(e, 'column%d' % (i + 1), None) for i, e in enumerate(exprs)],
                           None, None, [], None, [], None, None, False)
            q = row if q is None else N.Compound('UNION ALL', q, row, [], None, None)
            if not self.op(','):
                return q

    def select(self, values=False):
        """A whole query, the word SELECT (or VALUES) already read: one SELECT, or several
        joined by UNION / UNION ALL / INTERSECT / EXCEPT. ORDER BY and LIMIT come once, at the
        end, and belong to the whole."""
        q = self.values_core() if values else self.select_core()
        while True:
            if self.kw('UNION'):
                op = 'UNION ALL' if self.kw('ALL') else 'UNION'
            elif self.kw('INTERSECT'):
                op = 'INTERSECT'
            elif self.kw('EXCEPT'):
                op = 'EXCEPT'
            else:
                break
            values = self.kw('VALUES')          # a UNION VALUES (1), (2): its rows are one side
            if not values:
                self.expect_kw('SELECT')
            q = N.Compound(op, q, self.values_core() if values else self.select_core(), [], None, None)
        if values:
            return q                            # SQLite takes no ORDER BY or LIMIT after VALUES
        if self.kw('ORDER', 'BY'):
            while True:
                e = self.expr()
                desc = self.kw('DESC')
                if not desc:
                    self.kw('ASC')
                nulls = None
                if self.word('NULLS', 'FIRST'):
                    nulls = 'first'
                elif self.word('NULLS', 'LAST'):
                    nulls = 'last'
                q.order_by.append(N.OrderItem(e, desc, nulls))
                if not self.op(','):
                    break
        if self.kw('LIMIT'):
            q.limit = self.expr()
            if self.kw('OFFSET'):
                q.offset = self.expr()
            elif self.op(','):                  # LIMIT offset, count
                q.offset, q.limit = q.limit, self.expr()
        return q

    def select_core(self):
        s = N.Select([], None, None, [], None, [], None, None, False)
        if self.kw('DISTINCT'):
            s.distinct = True
        else:
            self.kw('ALL')
        while True:
            s.items.append(self.select_item())
            if not self.op(','):
                break
        if self.kw('FROM'):
            s.from_ = self.from_clause()
        if self.kw('WHERE'):
            s.where = self.expr()
        if self.kw('GROUP', 'BY'):
            s.group_by = self.expr_list()
        if self.kw('HAVING'):
            s.having = self.expr()
        if self.word('WINDOW'):
            s.window = []
            while True:
                wname = self.ident()
                self.expect_kw('AS')
                self.expect_op('(')
                s.window.append((wname.lower(), self._window_body()))
                if not self.op(','):
                    break
        return s

    def select_item(self):
        if self.op('*'):
            return N.SelectItem(N.Star(None), None, '*')
        if (self.tok.kind == 'IDENT' and self.peek(1)[:2] == ('OP', '.')
                and self.peek(2)[:2] == ('OP', '*')):
            table = self.ident()
            self.i += 2
            return N.SelectItem(N.Star(table), None, table + '.*')
        start = self.tok.pos
        e = self.expr()
        text = self.sql[start:self.tok.pos].strip()
        alias = None
        if self.kw('AS'):
            if self.tok.kind == 'STRING':
                alias = self.tok.value
                self.i += 1
            else:
                alias = self.ident()
        elif self.tok.kind == 'IDENT':
            alias = self.ident()
        return N.SelectItem(e, alias, text)

    def table_ref(self):
        if self.op('('):
            if self.kw('VALUES'):               # FROM (VALUES (1, 'a'), (2, 'b')) [AS] alias
                sub = self.select(values=True)
            elif self.kw('SELECT'):             # FROM (SELECT ...) [AS] alias
                sub = self.select()
            else:                               # FROM (t) or FROM (a JOIN b ...): plain brackets
                inner = self.from_clause()
                self.expect_op(')')
                return inner
            self.expect_op(')')
            alias = None
            if self.kw('AS'):
                alias = self.ident()
            elif self.tok.kind == 'IDENT' and str(self.tok.value).upper() not in ('NATURAL', 'WINDOW'):
                alias = self.ident()
            return N.Derived(sub, alias)
        name = self.ident()
        alias = None
        if self.kw('AS'):
            alias = self.ident()
        elif self.tok.kind == 'IDENT' and str(self.tok.value).upper() not in ('NATURAL', 'WINDOW'):
            alias = self.ident()
        return N.TableRef(name, alias)

    def from_clause(self):
        left = self.table_ref()
        while True:
            if self.op(','):
                left = N.Join(left, self.table_ref(), 'CROSS', None)
                continue
            natural = self.word('NATURAL')
            if self.kw('CROSS', 'JOIN'):
                kind = 'CROSS'
            elif self.kw('LEFT', 'OUTER', 'JOIN') or self.kw('LEFT', 'JOIN'):
                kind = 'LEFT'
            elif self.kw('RIGHT', 'OUTER', 'JOIN') or self.kw('RIGHT', 'JOIN'):
                kind = 'RIGHT'
            elif self.kw('FULL', 'OUTER', 'JOIN') or self.kw('FULL', 'JOIN'):
                kind = 'FULL'
            elif self.kw('INNER', 'JOIN') or self.kw('JOIN'):
                kind = 'INNER'
            elif natural:
                raise HollowError('near "%s": syntax error' % (self.tok.value,))
            else:
                return left
            right = self.table_ref()
            on, using = None, None
            if natural:
                # NATURAL: join on every column name common to both sides, like USING(those)
                using = 'NATURAL'
            elif self.kw('ON'):
                on = self.expr()
            elif self.kw('USING'):
                self.expect_op('(')
                using = [self.ident()]
                while self.op(','):
                    using.append(self.ident())
                self.expect_op(')')
            left = N.Join(left, right, kind, on, using)

    # -- expressions, loosest to tightest (the precedence of SQLite)
    def expr_list(self):
        out = [self.expr()]
        while self.op(','):
            out.append(self.expr())
        return out

    def expr(self):
        left = self.and_()
        while self.kw('OR'):
            left = N.Binary('OR', left, self.and_())
        return left

    def and_(self):
        left = self.not_()
        while self.kw('AND'):
            left = N.Binary('AND', left, self.not_())
        return left

    def not_(self):
        if self.tok[:2] == ('KEYWORD', 'NOT') and self.peek(1)[:2] == ('KEYWORD', 'EXISTS'):
            self.i += 1
            return N.Unary('NOT', self.not_())
        if self.kw('NOT'):
            return N.Unary('NOT', self.not_())
        return self.equality()

    def equality(self):
        left = self.comparison()
        while True:
            t = self.tok
            if t.kind == 'OP' and t.value in ('=', '==', '!=', '<>'):
                self.i += 1
                left = N.Binary('=' if t.value in ('=', '==') else '!=', left, self.comparison())
            elif self.kw('IS', 'NOT', 'NULL'):
                left = N.IsNull(left, True)
            elif self.kw('IS', 'NULL'):
                left = N.IsNull(left, False)
            elif self.kw('IS', 'NOT'):
                left = N.Binary('IS NOT', left, self.comparison())
            elif self.kw('IS'):
                left = N.Binary('IS', left, self.comparison())
            elif self.kw('NOT', 'IN'):
                left = self.in_list(left, True)
            elif self.kw('IN'):
                left = self.in_list(left, False)
            elif self.kw('NOT', 'BETWEEN'):
                left = self.between(left, True)
            elif self.kw('BETWEEN'):
                left = self.between(left, False)
            elif self.kw('NOT', 'LIKE'):
                pat = self.comparison()
                esc = self.comparison() if self.word('ESCAPE') else None
                left = N.Like(left, pat, True, esc)
            elif self.kw('LIKE'):
                pat = self.comparison()
                esc = self.comparison() if self.word('ESCAPE') else None
                left = N.Like(left, pat, False, esc)
            elif self.word('NOT', 'GLOB'):
                left = N.Binary('NOT GLOB', left, self.comparison())
            elif self.word('GLOB'):
                left = N.Binary('GLOB', left, self.comparison())
            else:
                return left

    def in_list(self, left, negated):
        if not self.at_op('('):
            # x IN tablename: sugar for x IN (SELECT * FROM tablename) (SQLite picks the first column)
            table = self.ident()
            sub = N.Select([N.SelectItem(N.Star(None), None, '*')], N.TableRef(table, None),
                           None, [], None, [], None, None, False)
            return N.InList(left, sub, negated)
        self.expect_op('(')
        if self.kw('SELECT'):                   # x IN (SELECT ...): items is the Select
            items = self.select()
        elif self.kw('WITH'):                   # x IN (WITH ... SELECT ...): items is the With
            items = self.with_statement()
        else:
            items = [] if self.at_op(')') else self.expr_list()
        self.expect_op(')')
        return N.InList(left, items, negated)

    def between(self, left, negated):
        low = self.comparison()
        self.expect_kw('AND')
        return N.Between(left, low, self.comparison(), negated)

    def comparison(self):
        left = self.bitwise()
        while self.tok.kind == 'OP' and self.tok.value in ('<', '<=', '>', '>='):
            op = self.tok.value
            self.i += 1
            left = N.Binary(op, left, self.bitwise())
        return left

    def bitwise(self):
        # & | << >> share one precedence level, left to right (SQLite), tighter
        # than comparison and looser than + -. So 4|1&1 is (4|1)&1 = 1, not 5.
        left = self.additive()
        while self.tok.kind == 'OP' and self.tok.value in ('&', '|', '<<', '>>'):
            op = self.tok.value
            self.i += 1
            left = N.Binary(op, left, self.additive())
        return left

    def additive(self):
        left = self.multiplicative()
        while self.tok.kind == 'OP' and self.tok.value in ('+', '-'):
            op = self.tok.value
            self.i += 1
            left = N.Binary(op, left, self.multiplicative())
        return left

    def multiplicative(self):
        left = self.concat()
        while self.tok.kind == 'OP' and self.tok.value in ('*', '/', '%'):
            op = self.tok.value
            self.i += 1
            left = N.Binary(op, left, self.concat())
        return left

    def concat(self):
        left = self.unary()
        while self.op('||'):
            left = N.Binary('||', left, self.unary())
        return left

    def at_collate(self):
        t = self.tok
        return t.kind == 'IDENT' and t.value.upper() == 'COLLATE'

    def collation_name(self):
        """The name after COLLATE. SQLite knows BINARY, NOCASE and RTRIM."""
        self.i += 1
        name = self.ident()
        if name.upper() not in ('BINARY', 'NOCASE', 'RTRIM'):
            raise HollowError('no such collation sequence: %s' % name)
        return name.upper()

    def unary(self, collate=True):
        if self.op('-'):
            return N.Unary('-', self.unary(collate))
        if self.op('+'):
            return self.unary(collate)
        if self.op('~'):                             # bitwise NOT, binds like unary minus
            return N.Unary('~', self.unary(collate))
        e = self.primary()
        while collate and self.at_collate():        # postfix: binds tighter than any binary operator
            e = N.Collate(e, self.collation_name())
        return e

    # -- window functions: func(...) [FILTER (WHERE e)] OVER (spec | name)
    def _order_items(self):
        items = []
        while True:
            e = self.expr()
            desc = self.kw('DESC')
            if not desc:
                self.kw('ASC')
            nulls = None
            if self.word('NULLS', 'FIRST'):
                nulls = 'first'
            elif self.word('NULLS', 'LAST'):
                nulls = 'last'
            items.append(N.OrderItem(e, desc, nulls))
            if not self.op(','):
                break
        return items

    def _at_frame(self):
        return self.tok.kind in ('IDENT', 'KEYWORD') and str(self.tok.value).upper() in ('ROWS', 'RANGE', 'GROUPS')

    def _frame_bound(self):
        if self.word('UNBOUNDED'):
            if self.word('PRECEDING'):
                return ('UNBOUNDED_PRECEDING', None)
            if self.word('FOLLOWING'):
                return ('UNBOUNDED_FOLLOWING', None)
            raise self.error()
        if self.word('CURRENT'):
            self.word('ROW')
            return ('CURRENT', None)
        e = self.expr()
        if self.word('PRECEDING'):
            return ('PRECEDING', e)
        if self.word('FOLLOWING'):
            return ('FOLLOWING', e)
        raise self.error()

    def _frame(self):
        kind = str(self.tok.value).upper()
        self.i += 1
        if self.kw('BETWEEN'):
            start = self._frame_bound()
            self.expect_kw('AND')
            end = self._frame_bound()
        else:
            start = self._frame_bound()
            end = ('CURRENT', None)
        exclude = None
        if self.word('EXCLUDE'):
            if self.word('NO'):
                self.word('OTHERS')
                exclude = 'NO OTHERS'
            elif self.word('CURRENT'):
                self.word('ROW')
                exclude = 'CURRENT ROW'
            elif self.word('GROUP'):
                exclude = 'GROUP'
            elif self.word('TIES'):
                exclude = 'TIES'
            else:
                raise self.error()
        return N.Frame(kind, start, end, exclude)

    def _window_body(self):
        """A window spec with the opening '(' already consumed."""
        base = None
        if self.tok.kind == 'IDENT' and str(self.tok.value).upper() not in ('PARTITION', 'ROWS', 'RANGE', 'GROUPS'):
            base = self.ident()
        partition = None
        if self.word('PARTITION'):
            self.expect_kw('BY')
            partition = self.expr_list()
        order = None
        if self.kw('ORDER', 'BY'):
            order = self._order_items()
        frame = self._frame() if self._at_frame() else None
        self.expect_op(')')
        return N.Window(base, partition, order, frame)

    def _window_suffix(self, func):
        if self.word('FILTER'):
            self.expect_op('(')
            self.expect_kw('WHERE')
            func.filter = self.expr()
            self.expect_op(')')
        if self.word('OVER'):
            if self.op('('):
                func.over = self._window_body()
            else:
                func.over = N.Window(self.ident(), None, None, None)
        return func

    def primary(self):
        t = self.tok
        if t.kind in ('INT', 'FLOAT', 'STRING', 'BLOB'):
            self.i += 1
            return N.Literal(t.value)
        if self.kw('NULL'):
            return N.Literal(None)
        if self.op('('):
            if self.kw('SELECT'):
                e = N.Subquery(self.select())
            elif self.kw('WITH'):           # (WITH ... SELECT ...) used as a value
                e = N.Subquery(self.with_statement())
            else:
                e = self.expr()
            self.expect_op(')')
            return e
        if self.kw('EXISTS'):
            self.expect_op('(')
            self.expect_kw('SELECT')
            e = N.Exists(self.select())
            self.expect_op(')')
            return e
        if self.kw('CASE'):
            operand = None if self.tok[:2] == ('KEYWORD', 'WHEN') else self.expr()
            whens = []
            while self.kw('WHEN'):
                cond = self.expr()
                self.expect_kw('THEN')
                whens.append((cond, self.expr()))
            if not whens:
                raise self.error()
            else_ = self.expr() if self.kw('ELSE') else None
            self.expect_kw('END')
            return N.Case(operand, whens, else_)
        if self.kw('CAST'):
            self.expect_op('(')
            e = self.expr()
            self.expect_kw('AS')
            words = [self.ident()]
            while self.tok.kind == 'IDENT':
                words.append(self.ident())
            self.expect_op(')')
            return N.Cast(e, ' '.join(words).upper())
        if t.kind == 'KEYWORD' and t.value in ('LIKE', 'GLOB') \
                and self.peek(1)[:2] == ('OP', '('):
            # like(pattern, str[, escape]) / glob(pattern, str) used as a function
            self.i += 1
            self.expect_op('(')
            args = [] if self.at_op(')') else self.expr_list()
            self.expect_op(')')
            return self._window_suffix(N.Func(t.value.lower(), args, False, False))
        if t.kind == 'DTKW':
            # CURRENT_DATE / CURRENT_TIME / CURRENT_TIMESTAMP: UTC text, as SQLite gives them
            self.i += 1
            fn = {'CURRENT_DATE': 'date', 'CURRENT_TIME': 'time'}.get(t.value.upper(), 'datetime')
            return N.Func(fn, [N.Literal('now')], False, False)
        if t.kind == 'IDENT':
            self.i += 1
            if self.op('('):
                if self.op('*'):
                    self.expect_op(')')
                    return self._window_suffix(N.Func(t.value.lower(), [], True, False))
                distinct = self.kw('DISTINCT')
                args = [] if self.at_op(')') else self.expr_list()
                self.expect_op(')')
                return self._window_suffix(N.Func(t.value.lower(), args, False, distinct))
            if self.op('.'):
                return N.Column(t.value, self.ident())
            return N.Column(None, t.value)
        raise self.error()


def parse(sql):
    """Parse a script: returns the list of its statements."""
    return Parser(sql).statements()
