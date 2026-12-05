# Every statement where Hollow does not answer like SQLite

59 misses on 2026-12-05. Written by the harness.

## 15_constraints_defaults.sql:20 (Hollow error)

    SELECT rowid, code FROM c ORDER BY rowid

- SQLite: `[(2, 'b'), (3, None), (4, None), (10, 'ten'), (11, 'after ten'), (12, 'null id'), ... 7 rows]`
- Hollow: `HollowError: no such column: rowid`

## 20_review_transactions.sql:110 (SQLite refuses it, Hollow answers)

    UPDATE shift SET id = id + 1

- SQLite: `IntegrityError: UNIQUE constraint failed: shift.id`
- Hollow: `[]`

## 20_review_transactions.sql:111 (different rows)

    SELECT id, name FROM shift ORDER BY id

- SQLite: `[(1, 'a'), (2, 'b'), (3, 'c')]`
- Hollow: `[(2, 'a'), (3, 'b'), (4, 'c')]`

## 23_compound_more.sql:125 (different rows)

    SELECT x FROM (SELECT r AS x FROM a UNION ALL SELECT 1) WHERE x = '1'

- SQLite: `[(1.0,)]`
- Hollow: `[(1.0,), (1.0,)]`

## 24_from_subquery.sql:78 (Hollow error)

    SELECT s.rowid FROM (SELECT 1 AS a) s

- SQLite: `[(None,)]`
- Hollow: `HollowError: no such column: s.rowid`

## 25_review_compound_from.sql:166 (different rows)

    SELECT x FROM (SELECT salary AS x FROM emp UNION ALL SELECT 1) WHERE x = '1'

- SQLite: `[]`
- Hollow: `[(1.0,)]`

## 28_review_disk.sql:13 (Hollow error)

    INSERT INTO f (id) VALUES (1)

- SQLite: `[]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 28_review_disk.sql:14 (different rows)

    SELECT typeof(day), length(day) FROM f

- SQLite: `[('text', 10)]`
- Hollow: `[]`

## 29_review_collate_expr.sql:92 (different rows)

    SELECT max('a', 'B' COLLATE NOCASE), min('a' COLLATE NOCASE, 'B'), max('a', 'B'), min('a', 'B'), max(s, n), min(n, s) FROM w WHERE id = 3

- SQLite: `[('B', 'a', 'a', 'B', 'banana', 'banana')]`
- Hollow: `[('a', 'B', 'a', 'B', 'banana', 'BANANA')]`

## 29_review_collate_expr.sql:99 (SQLite refuses it, Hollow answers)

    CREATE UNIQUE INDEX w_s_u ON w (s COLLATE NOCASE)

- SQLite: `IntegrityError: UNIQUE constraint failed: w.s`
- Hollow: `[]`

## 29_review_collate_expr.sql:100 (SQLite refuses it, Hollow answers)

    CREATE UNIQUE INDEX w_s_rt ON w (s COLLATE RTRIM)

- SQLite: `IntegrityError: UNIQUE constraint failed: w.s`
- Hollow: `[]`

## 29_review_collate_expr.sql:104 (SQLite refuses it, Hollow answers)

    INSERT INTO u (s) VALUES ('ONE')

- SQLite: `IntegrityError: UNIQUE constraint failed: u.s`
- Hollow: `[]`

## 29_review_collate_expr.sql:106 (SQLite refuses it, Hollow answers)

    UPDATE u SET s = 'TWO' WHERE id = 1

- SQLite: `IntegrityError: UNIQUE constraint failed: u.s`
- Hollow: `[]`

## 29_review_collate_expr.sql:107 (Hollow error)

    UPDATE u SET s = 'ONE' WHERE id = 1

- SQLite: `[]`
- Hollow: `HollowError: UNIQUE constraint failed: u.s`

## 29_review_collate_expr.sql:108 (different rows)

    SELECT id, s FROM u ORDER BY id

- SQLite: `[(1, 'ONE'), (2, 'two'), (3, 'Two ')]`
- Hollow: `[(1, 'TWO'), (2, 'two'), (3, 'ONE'), (4, 'Two ')]`

## 29_review_collate_expr.sql:109 (different rows)

    SELECT id FROM u WHERE s = 'one' COLLATE NOCASE

- SQLite: `[(1,)]`
- Hollow: `[(3,)]`

## starling_08.sql:20 (Hollow error)

    WITH RECURSIVE c(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM c WHERE n < 5) SELECT group_concat(n, ',') FROM c

- SQLite: `[('1,2,3,4,5',)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_08.sql:21 (Hollow error)

    WITH RECURSIVE c(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM c) SELECT n FROM c LIMIT 3

- SQLite: `[(1,), (2,), (3,)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_08.sql:22 (Hollow error)

    WITH RECURSIVE f(n, x) AS (SELECT 1, 1 UNION ALL SELECT n + 1, x * (n + 1) FROM f WHERE n < 10) SELECT x FROM f WHERE n = 10

- SQLite: `[(3628800,)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_08.sql:23 (Hollow error)

    WITH RECURSIVE u(v) AS (SELECT 1 UNION SELECT (v + 1) % 3 FROM u) SELECT v FROM u ORDER BY v

- SQLite: `[(0,), (1,), (2,)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_08.sql:24 (Hollow error)

    WITH RECURSIVE ch(id, name, lvl) AS (SELECT id, name, 0 FROM emp WHERE boss IS NULL UNION ALL SELECT e.id, e.name, ch.lvl + 1 FROM emp e JOIN ch ON e.boss = ch.id) SELECT name, lvl FROM ch ORDER BY lvl, id

- SQLite: `[('Ann', 0), ('Bo', 1), ('Cy', 1), ('Di', 1), ('Ed', 2), ('Fay', 2), ... 7 rows]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_08.sql:25 (Hollow error)

    SELECT name, row_number() OVER (ORDER BY id DESC) FROM emp ORDER BY id

- SQLite: `[('Ann', 7), ('Bo', 6), ('Cy', 5), ('Di', 4), ('Ed', 3), ('Fay', 2), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:26 (Hollow error)

    SELECT name, rank() OVER (ORDER BY pay DESC), dense_rank() OVER (ORDER BY pay DESC) FROM emp ORDER BY id

- SQLite: `[('Ann', 1, 1), ('Bo', 2, 2), ('Cy', 2, 2), ('Di', 4, 3), ('Ed', 7, 5), ('Fay', 4, 3), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:27 (Hollow error)

    SELECT name, row_number() OVER (PARTITION BY dept ORDER BY pay DESC, id) FROM emp ORDER BY id

- SQLite: `[('Ann', 1), ('Bo', 2), ('Cy', 3), ('Di', 1), ('Ed', 3), ('Fay', 2), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:28 (Hollow error)

    SELECT name, sum(pay) OVER (ORDER BY id) FROM emp ORDER BY id

- SQLite: `[('Ann', 300), ('Bo', 500), ('Cy', 700), ('Di', 850), ('Ed', 850), ('Fay', 1000), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:29 (Hollow error)

    SELECT name, sum(pay) OVER (PARTITION BY dept) FROM emp ORDER BY id

- SQLite: `[('Ann', 700), ('Bo', 700), ('Cy', 700), ('Di', 300), ('Ed', 300), ('Fay', 300), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:30 (Hollow error)

    SELECT name, count(*) OVER (), count(pay) OVER (PARTITION BY dept) FROM emp ORDER BY id

- SQLite: `[('Ann', 7, 3), ('Bo', 7, 3), ('Cy', 7, 3), ('Di', 7, 2), ('Ed', 7, 2), ('Fay', 7, 2), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:31 (Hollow error)

    SELECT name, sum(pay) OVER (ORDER BY pay) FROM emp ORDER BY id

- SQLite: `[('Ann', 1100), ('Bo', 800), ('Cy', 800), ('Di', 400), ('Ed', None), ('Fay', 400), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:32 (Hollow error)

    SELECT name, lag(pay) OVER (ORDER BY id), lead(pay, 2, -1) OVER (ORDER BY id) FROM emp ORDER BY id

- SQLite: `[('Ann', None, 200), ('Bo', 300, 150), ('Cy', 200, None), ('Di', 200, 150), ('Ed', 150, 100), ('Fay', None, -1), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:33 (Hollow error)

    SELECT name, first_value(name) OVER (PARTITION BY dept ORDER BY id), last_value(name) OVER (PARTITION BY dept ORDER BY id) FROM emp ORDER BY id

- SQLite: `[('Ann', 'Ann', 'Ann'), ('Bo', 'Ann', 'Bo'), ('Cy', 'Ann', 'Cy'), ('Di', 'Di', 'Di'), ('Ed', 'Di', 'Ed'), ('Fay', 'Di', 'Fay'), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:34 (Hollow error)

    SELECT name, ntile(3) OVER (ORDER BY id) FROM emp ORDER BY id

- SQLite: `[('Ann', 1), ('Bo', 1), ('Cy', 1), ('Di', 2), ('Ed', 2), ('Fay', 3), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:35 (Hollow error)

    SELECT name, sum(pay) OVER (ORDER BY id ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING) FROM emp ORDER BY id

- SQLite: `[('Ann', 500), ('Bo', 700), ('Cy', 550), ('Di', 350), ('Ed', 300), ('Fay', 250), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:36 (Hollow error)

    SELECT dept, name FROM (SELECT dept, name, row_number() OVER (PARTITION BY dept ORDER BY pay DESC, id) AS rn FROM emp) WHERE rn = 1 ORDER BY dept

- SQLite: `[(None, 'Gus'), ('eng', 'Ann'), ('ops', 'Di')]`
- Hollow: `HollowError: near "(": syntax error`

## starling_08.sql:37 (Hollow error)

    SELECT name, round(percent_rank() OVER (ORDER BY id), 4), round(cume_dist() OVER (ORDER BY id), 4) FROM emp ORDER BY id

- SQLite: `[('Ann', 0.0, 0.1429), ('Bo', 0.1667, 0.2857), ('Cy', 0.3333, 0.4286), ('Di', 0.5, 0.5714), ('Ed', 0.6667, 0.7143), ('Fay', 0.8333, 0.8571), ... 7 rows]`
- Hollow: `HollowError: near "OVER": syntax error`

## starling_09.sql:5 (Hollow error)

    WITH t AS (SELECT id, v FROM s WHERE v > 10) SELECT a.id, b.id FROM t a JOIN t b ON a.v = b.v AND a.id < b.id ORDER BY a.id

- SQLite: `[(2, 3)]`
- Hollow: `HollowError: no such table: t`

## starling_09.sql:10 (Hollow error)

    SELECT (WITH t AS (SELECT max(v) AS m FROM s) SELECT m FROM t)

- SQLite: `[(30,)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_09.sql:11 (Hollow error)

    WITH RECURSIVE r(n) AS (SELECT 1 UNION SELECT n FROM r) SELECT count(*) FROM r

- SQLite: `[(1,)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_09.sql:12 (Hollow error)

    WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT 1 UNION SELECT n + 1 FROM r WHERE n < 3) SELECT n FROM r ORDER BY n

- SQLite: `[(1,), (2,), (3,)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_09.sql:13 (Hollow error)

    WITH RECURSIVE reach(node) AS (SELECT 1 UNION SELECT dst FROM edge JOIN reach ON src = node) SELECT group_concat(node, ',') FROM (SELECT node FROM reach ORDER BY node)

- SQLite: `[('1,2,3,4',)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_09.sql:14 (Hollow error)

    WITH RECURSIVE path(node, depth) AS (SELECT 1, 0 UNION ALL SELECT dst, depth + 1 FROM edge JOIN path ON src = node WHERE depth < 4) SELECT depth, count(*) FROM path GROUP BY depth ORDER BY depth

- SQLite: `[(0, 1), (1, 1), (2, 1), (3, 2), (4, 2)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_09.sql:15 (Hollow error)

    WITH RECURSIVE fib(a, b) AS (SELECT 0, 1 UNION ALL SELECT b, a + b FROM fib WHERE b < 50) SELECT group_concat(a, ' ') FROM fib

- SQLite: `[('0 1 1 2 3 5 8 13 21 34',)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_09.sql:16 (Hollow error)

    WITH RECURSIVE r(n) AS (SELECT 10 UNION ALL SELECT n - 3 FROM r WHERE n > 0 ORDER BY 1 LIMIT 3) SELECT n FROM r

- SQLite: `[(10,), (7,), (4,)]`
- Hollow: `HollowError: WITH RECURSIVE is not supported yet`

## starling_09.sql:17 (Hollow error)

    SELECT id, sum(v) OVER (ORDER BY v, id ROWS UNBOUNDED PRECEDING), sum(v) OVER (ORDER BY v RANGE UNBOUNDED PRECEDING) FROM s ORDER BY v, id

- SQLite: `[(4, None, None), (5, 5, 5), (1, 15, 15), (7, 30, 30), (2, 50, 70), (3, 70, 70), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:18 (Hollow error)

    SELECT id, count(*) OVER (ORDER BY v RANGE BETWEEN 5 PRECEDING AND 5 FOLLOWING) FROM s ORDER BY id

- SQLite: `[(1, 3), (2, 3), (3, 3), (4, 1), (5, 2), (6, 1), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:19 (Hollow error)

    SELECT id, sum(v) OVER (ORDER BY v GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW) FROM s ORDER BY id

- SQLite: `[(1, 15), (2, 55), (3, 55), (4, None), (5, 5), (6, 70), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:20 (Hollow error)

    SELECT id, sum(v) OVER (ORDER BY id ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING EXCLUDE CURRENT ROW) FROM s ORDER BY id

- SQLite: `[(1, 90), (2, 80), (3, 80), (4, 100), (5, 95), (6, 70), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:21 (Hollow error)

    SELECT id, count(*) OVER (ORDER BY v RANGE BETWEEN CURRENT ROW AND CURRENT ROW EXCLUDE TIES) FROM s ORDER BY id

- SQLite: `[(1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 1), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:22 (Hollow error)

    SELECT id, sum(v) OVER w, max(v) OVER w FROM s WINDOW w AS (PARTITION BY g ORDER BY id) ORDER BY id

- SQLite: `[(1, 10, 10), (2, 30, 20), (3, 50, 20), (4, None, None), (5, 5, 5), (6, 35, 30), ... 7 rows]`
- Hollow: `HollowError: near "w": syntax error`

## starling_09.sql:23 (Hollow error)

    SELECT id, sum(v) OVER (w ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) FROM s WINDOW w AS (ORDER BY id) ORDER BY id

- SQLite: `[(1, 10), (2, 30), (3, 40), (4, 20), (5, 5), (6, 35), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:24 (Hollow error)

    SELECT id, last_value(v) OVER (ORDER BY v), last_value(v) OVER (ORDER BY v ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) FROM s ORDER BY id

- SQLite: `[(1, 10, 30), (2, 20, 30), (3, 20, 30), (4, None, 30), (5, 5, 30), (6, 30, 30), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:25 (Hollow error)

    SELECT id, nth_value(v, 2) OVER (ORDER BY id) FROM s ORDER BY id

- SQLite: `[(1, None), (2, 20), (3, 20), (4, 20), (5, 20), (6, 20), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:26 (Hollow error)

    SELECT id, count(*) FILTER (WHERE v > 10) OVER (ORDER BY id) FROM s ORDER BY id

- SQLite: `[(1, 0), (2, 1), (3, 2), (4, 2), (5, 2), (6, 3), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:27 (Hollow error)

    SELECT g, sum(v), row_number() OVER (ORDER BY sum(v) DESC) FROM s GROUP BY g ORDER BY g

- SQLite: `[(None, 15, 3), ('x', 50, 1), ('y', 35, 2)]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:28 (Hollow error)

    SELECT id, rank() OVER (PARTITION BY g ORDER BY v DESC NULLS LAST) FROM s ORDER BY id

- SQLite: `[(1, 3), (2, 1), (3, 1), (4, 3), (5, 2), (6, 1), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:29 (Hollow error)

    SELECT id, lag(v, 1, 0) OVER (PARTITION BY g ORDER BY id), lead(v) OVER (PARTITION BY g ORDER BY id) FROM s ORDER BY id

- SQLite: `[(1, 0, 20), (2, 10, 20), (3, 20, None), (4, 0, 5), (5, None, 30), (6, 5, None), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:30 (Hollow error)

    SELECT id, avg(v) OVER (PARTITION BY g) FROM s ORDER BY id

- SQLite: `[(1, 16.666666666666668), (2, 16.666666666666668), (3, 16.666666666666668), (4, 17.5), (5, 17.5), (6, 17.5), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:31 (Hollow error)

    WITH ranked AS (SELECT id, g, v, dense_rank() OVER (PARTITION BY g ORDER BY v DESC) AS dr FROM s) SELECT id FROM ranked WHERE dr = 1 ORDER BY id

- SQLite: `[(2,), (3,), (6,), (7,)]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:32 (Hollow error)

    SELECT id, ntile(4) OVER (ORDER BY id) FROM s ORDER BY id

- SQLite: `[(1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (6, 3), ... 7 rows]`
- Hollow: `HollowError: near "(": syntax error`

## starling_09.sql:33 (Hollow error)

    SELECT id, v FROM s ORDER BY row_number() OVER (ORDER BY v DESC, id) LIMIT 3

- SQLite: `[(6, 30), (2, 20), (3, 20)]`
- Hollow: `HollowError: near "OVER": syntax error`
