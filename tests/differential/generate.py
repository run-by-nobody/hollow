"""Writes the generated half of the corpus: tests/corpus/NN_feature.gen.sql

    python tests/differential/generate.py

Fixed seed: the same files come out every time, on every machine, so the scoreboard number
can be reproduced. Change SEED or PER_FEATURE and the number is a different number: say so.

Every generated query has a fully determined answer on SQLite: ORDER BY always ends with the
primary key, LIMIT never comes without ORDER BY.
"""
import os
import random

SEED = 20261119
PER_FEATURE = 30
HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(os.path.dirname(HERE), 'corpus')

WORDS = ['ash', 'birch', 'cedar', 'elm', 'fir', 'oak', 'pine', 'yew', 'Ash', 'OAK']
INT_COLS = ['a', 'b']
ALL_COLS = ['id', 'a', 'b', 's', 'f']


def lit(v):
    if v is None:
        return 'NULL'
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return repr(v)


def setup(r, rows=14):
    """Table t (ints with NULLs and repeats, text, real) and table u (for joins)."""
    out = ['CREATE TABLE t (id INTEGER PRIMARY KEY, a INTEGER, b INTEGER, s TEXT, f REAL)']
    for i in range(1, rows + 1):
        a = None if r.random() < 0.15 else r.randint(-5, 12)
        b = None if r.random() < 0.15 else r.randint(0, 4)
        s = None if r.random() < 0.12 else r.choice(WORDS)
        f = None if r.random() < 0.15 else r.choice([0.5, 1.25, 2.0, -3.75, 10.0, 0.0])
        out.append('INSERT INTO t VALUES (%d, %s, %s, %s, %s)' % (i, lit(a), lit(b), lit(s), lit(f)))
    out.append('CREATE TABLE u (k INTEGER PRIMARY KEY, b INTEGER, label TEXT)')
    for k in range(1, 8):
        b = None if k == 7 else r.randint(0, 5)
        out.append('INSERT INTO u VALUES (%d, %s, %s)' % (k, lit(b), lit('L%d' % r.randint(1, 4))))
    return out


def num_expr(r, depth=0):
    if depth > 1 or r.random() < 0.4:
        return r.choice(['a', 'b', 'id', str(r.randint(-3, 9)), 'f', lit(r.choice([0.5, 2.0, 1.5]))])
    op = r.choice(['+', '-', '*', '/', '%'])
    left, right = num_expr(r, depth + 1), num_expr(r, depth + 1)
    if op in '/%' and r.random() < 0.7:
        right = str(r.randint(1, 5))
    return '(%s %s %s)' % (left, op, right)


def pred(r, depth=0):
    if depth < 2 and r.random() < 0.35:
        return '(%s %s %s)' % (pred(r, depth + 1), r.choice(['AND', 'OR']), pred(r, depth + 1))
    if depth < 2 and r.random() < 0.12:
        return 'NOT (%s)' % pred(r, depth + 1)
    c = r.choice(INT_COLS + ['id'])
    k = r.random()
    if k < 0.40:
        return '%s %s %d' % (c, r.choice(['=', '<>', '<', '<=', '>', '>=']), r.randint(-2, 10))
    if k < 0.50:
        return '%s %s' % (r.choice(INT_COLS + ['s', 'f']), r.choice(['IS NULL', 'IS NOT NULL']))
    if k < 0.60:
        lo = r.randint(-2, 6)
        return '%s %sBETWEEN %d AND %d' % (c, r.choice(['', 'NOT ']), lo, lo + r.randint(0, 5))
    if k < 0.72:
        items = ', '.join(str(r.randint(-2, 8)) for _ in range(r.randint(1, 4)))
        return '%s %sIN (%s)' % (c, r.choice(['', 'NOT ']), items)
    if k < 0.82:
        return 's %sLIKE %s' % (r.choice(['', 'NOT ']), lit(r.choice(['%a%', 'o%', '%r', '_i%', 'ash', '%E%', '___'])))
    if k < 0.90:
        return 's %s %s' % (r.choice(['=', '<', '>', '<>']), lit(r.choice(WORDS)))
    if k < 0.95:
        return 'f %s %s' % (r.choice(['<', '>', '=']), lit(r.choice([0.5, 1.0, 2.0, 0.0])))
    return 'a %s b' % r.choice(['=', '<', '>', '<>'])


def gen_create_insert_select(r):
    out = []
    for n in range(PER_FEATURE // 3):
        cols = ['c%d' % i for i in range(r.randint(1, 4))]
        types = [r.choice(['INTEGER', 'TEXT', 'REAL']) for _ in cols]
        out.append('CREATE TABLE g%d (%s)' % (n, ', '.join('%s %s' % ct for ct in zip(cols, types))))
        rows = []
        for _ in range(r.randint(1, 4)):
            vals = []
            for t in types:
                if r.random() < 0.15:
                    vals.append(None)
                elif t == 'INTEGER':
                    vals.append(r.randint(-100, 100))
                elif t == 'TEXT':
                    vals.append(r.choice(WORDS + ["o'k", '', ' x ']))
                else:
                    vals.append(r.choice([0.5, -1.25, 3.0, 100.125]))
            rows.append('(%s)' % ', '.join(lit(v) for v in vals))
        out.append('INSERT INTO g%d VALUES %s' % (n, ', '.join(rows)))
        pick = r.sample(cols, r.randint(1, len(cols)))
        out.append(r.choice(['SELECT * FROM g%d' % n, 'SELECT %s FROM g%d' % (', '.join(pick), n)]))
    return out


def gen_where(r):
    return setup(r) + ['SELECT id FROM t WHERE %s' % pred(r) for _ in range(PER_FEATURE)]


def gen_null_logic(r):
    out = setup(r)
    vals = ['NULL', '0', '1', '2', "'x'"]
    for _ in range(PER_FEATURE // 2):
        x, y, z = r.choice(vals), r.choice(vals), r.choice(vals)
        out.append(r.choice([
            'SELECT %s AND %s, %s OR %s, NOT %s' % (x, y, x, y, z),
            'SELECT %s = %s, %s <> %s, %s < %s' % (x, y, y, z, x, z),
            'SELECT %s IS NULL, %s IS NOT NULL, coalesce(%s, %s)' % (x, y, x, z),
            'SELECT %s IN (%s, %s), %s NOT IN (%s, %s)' % (x, y, z, z, x, y),
            'SELECT CASE WHEN %s THEN 1 WHEN %s THEN 2 ELSE 3 END' % (x, y),
            'SELECT nullif(%s, %s), ifnull(%s, %s), %s + %s' % (x, y, z, x, y, z),
        ]))
    for _ in range(PER_FEATURE - PER_FEATURE // 2):
        c, d = r.choice(INT_COLS + ['s', 'f']), r.choice(INT_COLS)
        out.append(r.choice([
            'SELECT id, %s IS NULL, %s = %s, %s + %s FROM t ORDER BY id' % (c, d, d, d, d),
            'SELECT id FROM t WHERE %s IS NULL OR %s > %d' % (c, d, r.randint(0, 5)),
            'SELECT id FROM t WHERE NOT (%s = %d)' % (d, r.randint(0, 4)),
            'SELECT id, coalesce(%s, %s, -1) FROM t ORDER BY id' % (r.choice(INT_COLS), r.choice(INT_COLS)),
            'SELECT id FROM t WHERE %s NOT IN (%d, NULL)' % (d, r.randint(0, 4)),
            'SELECT id FROM t WHERE (%s > %d) IS NULL' % (d, r.randint(0, 4)),
        ]))
    return out


def gen_arithmetic(r):
    out = setup(r)
    for _ in range(PER_FEATURE // 2):
        x, y, z = r.randint(-20, 20), r.randint(1, 9), r.choice([0.5, 2.0, 3, 7, -4])
        out.append(r.choice([
            'SELECT %d + %d * %s' % (x, y, lit(z)),
            'SELECT (%d - %d) / %d, %d %% %d' % (x, y, y, x, y),
            'SELECT %d / %s, %d * %s - %d' % (x, lit(z), y, lit(z), x),
            'SELECT -%d + abs(%d), typeof(%d / %s)' % (y, x, x, lit(z)),
            'SELECT %d < %d, %d = %s, %d >= %d' % (x, y, y, lit(z), x, x),
            'SELECT round(%d / %s, 2), CAST(%s AS INTEGER)' % (x, lit(float(y)), lit(z)),
        ]))
    for _ in range(PER_FEATURE - PER_FEATURE // 2):
        out.append('SELECT id, %s FROM t ORDER BY id' % num_expr(r))
    return out


def order_items(r):
    cols = r.sample(['a', 'b', 's', 'f'], r.randint(1, 2))
    return ', '.join('%s%s' % (c, r.choice(['', ' DESC', ' ASC'])) for c in cols) + ', id' + r.choice(['', ' DESC'])


def gen_order_by(r):
    out = setup(r)
    for _ in range(PER_FEATURE):
        where = ' WHERE %s' % pred(r) if r.random() < 0.3 else ''
        out.append('SELECT id, a, b, s FROM t%s ORDER BY %s' % (where, order_items(r)))
    return out


def gen_limit(r):
    out = setup(r)
    for _ in range(PER_FEATURE):
        lim = 'LIMIT %d' % r.randint(0, 16)
        if r.random() < 0.5:
            lim += ' OFFSET %d' % r.randint(0, 15)
        out.append('SELECT id, a FROM t ORDER BY %s %s' % (order_items(r), lim))
    return out


def gen_distinct(r):
    out = setup(r)
    for _ in range(PER_FEATURE):
        cols = r.sample(['a', 'b', 's', 'f'], r.randint(1, 2))
        where = ' WHERE %s' % pred(r) if r.random() < 0.3 else ''
        k = r.random()
        if k < 0.6:
            out.append('SELECT DISTINCT %s FROM t%s' % (', '.join(cols), where))
        elif k < 0.8:
            out.append('SELECT DISTINCT %s FROM t%s ORDER BY %s' % (', '.join(cols), where, ', '.join(cols)))
        else:
            out.append('SELECT count(DISTINCT %s) FROM t%s' % (cols[0], where))
    return out


def agg(r):
    f = r.choice(['count', 'sum', 'min', 'max', 'avg', 'total'])
    if f == 'count' and r.random() < 0.4:
        return 'count(*)'
    c = r.choice(['a', 'b', 'f', 'id']) if f not in ('min', 'max', 'count') else r.choice(['a', 'b', 'f', 's', 'id'])
    return '%s(%s)' % (f, c)


def gen_aggregates(r):
    out = setup(r)
    for _ in range(PER_FEATURE):
        where = ' WHERE %s' % pred(r) if r.random() < 0.5 else ''
        out.append('SELECT %s FROM t%s' % (', '.join(agg(r) for _ in range(r.randint(1, 3))), where))
    return out


def gen_group_by(r):
    out = setup(r)
    for _ in range(PER_FEATURE):
        g = r.choice(['b', 's', 'a', 'a % 3', 'b, s'])
        where = ' WHERE %s' % pred(r) if r.random() < 0.3 else ''
        having = ' HAVING count(*) %s %d' % (r.choice(['>', '>=', '=']), r.randint(1, 3)) if r.random() < 0.3 else ''
        order = ' ORDER BY %s' % g if r.random() < 0.5 else ''
        out.append('SELECT %s, %s FROM t%s GROUP BY %s%s%s' % (g, ', '.join(agg(r) for _ in range(r.randint(1, 2))), where, g, having, order))
    return out


def gen_joins(r):
    out = setup(r)
    for _ in range(PER_FEATURE):
        kind = r.choice(['JOIN', 'INNER JOIN', 'LEFT JOIN', 'LEFT JOIN'])
        on = r.choice(['t.b = u.b', 't.b = u.k', 't.a = u.k', 't.b = u.b AND t.a > %d' % r.randint(0, 5), 't.id = u.k + %d' % r.randint(0, 3)])
        k = r.random()
        if k < 0.5:
            out.append('SELECT t.id, u.k, u.label FROM t %s u ON %s ORDER BY t.id, u.k' % (kind, on))
        elif k < 0.7:
            out.append('SELECT t.id, u.k FROM t %s u ON %s WHERE %s' % (kind, on, r.choice(['u.k IS NULL', 't.a > 2', 'u.label = %s' % lit('L%d' % r.randint(1, 4)), 't.s IS NOT NULL'])))
        elif k < 0.85:
            out.append('SELECT u.label, count(*), sum(t.a) FROM t %s u ON %s GROUP BY u.label ORDER BY u.label' % (kind, on))
        else:
            out.append('SELECT x.id, y.id FROM t x JOIN t y ON x.a = y.b AND x.id <> y.id ORDER BY x.id, y.id LIMIT %d' % r.randint(1, 12))
    return out


def gen_update_delete(r):
    out = setup(r, rows=20)
    show = 'SELECT id, a, b, s FROM t ORDER BY id'
    for _ in range(PER_FEATURE // 2):
        k = r.random()
        if k < 0.45:
            c = r.choice(INT_COLS)
            out.append('UPDATE t SET %s = %s WHERE %s' % (c, r.choice(['%s + %d' % (c, r.randint(1, 3)), str(r.randint(0, 9)), 'NULL', 'id * 2', 'coalesce(%s, 0)' % c]), pred(r)))
        elif k < 0.6:
            out.append('UPDATE t SET s = %s, b = %d WHERE %s' % (lit(r.choice(WORDS)), r.randint(0, 4), pred(r)))
        elif k < 0.9:
            out.append('DELETE FROM t WHERE %s' % r.choice(['id = %d' % r.randint(1, 20), 'a = %d' % r.randint(-5, 12), 'b IS NULL AND id > %d' % r.randint(5, 15), 's = %s AND a < %d' % (lit(r.choice(WORDS)), r.randint(0, 6))]))
        else:
            out.append('INSERT INTO t (a, b, s) VALUES (%d, %d, %s)' % (r.randint(0, 9), r.randint(0, 4), lit(r.choice(WORDS))))
        out.append(show)
    return out


FEATURES = [('01', 'create_insert_select', gen_create_insert_select), ('02', 'where', gen_where),
            ('03', 'null_logic', gen_null_logic), ('04', 'arithmetic', gen_arithmetic),
            ('05', 'order_by', gen_order_by), ('06', 'limit', gen_limit), ('07', 'distinct', gen_distinct),
            ('08', 'aggregates', gen_aggregates), ('09', 'group_by', gen_group_by), ('10', 'joins', gen_joins),
            ('11', 'update_delete', gen_update_delete)]


def main():
    os.makedirs(CORPUS, exist_ok=True)
    total = 0
    for i, (num, name, fn) in enumerate(FEATURES):
        r = random.Random(SEED * 100 + i)
        lines = fn(r)
        total += len(lines)
        with open(os.path.join(CORPUS, '%s_%s.gen.sql' % (num, name)), 'w', encoding='utf-8', newline='\n') as f:
            f.write('-- Generated by tests/differential/generate.py, seed %d. Do not edit: change the generator.\n' % SEED)
            f.write('\n'.join(lines) + '\n')
    print('%d generated statements in %d files (seed %d)' % (total, len(FEATURES), SEED))


if __name__ == '__main__':
    main()
