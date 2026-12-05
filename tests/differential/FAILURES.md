# Every statement where Hollow does not answer like SQLite

41 misses on 2026-12-05. Written by the harness.

## 12_type_affinity.sql:49 (different rows)

    SELECT round(2.675, 2), round(1.005, 2), round(-0.5), round(0.5)

- SQLite: `[(2.67, 1.0, -1.0, 1.0)]`
- Hollow: `[(2.68, 1.01, -1.0, 1.0)]`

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

## 28_review_disk.sql:23 (Hollow error)

    UPDATE ov SET b = zeroblob(20000) WHERE id = 1

- SQLite: `[]`
- Hollow: `HollowError: no such function: zeroblob`

## 28_review_disk.sql:24 (different rows)

    SELECT id, length(b), typeof(b) FROM ov ORDER BY id

- SQLite: `[(1, 20000, 'blob'), (2, None, 'null')]`
- Hollow: `[(1, 1, 'blob'), (2, None, 'null')]`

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

## starling_08.sql:16 (Hollow error)

    WITH t AS (SELECT dept, sum(pay) AS s FROM emp GROUP BY dept) SELECT dept, s FROM t ORDER BY s DESC

- SQLite: `[('eng', 700), ('ops', 300), (None, 100)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:17 (Hollow error)

    WITH x(n) AS (SELECT 1 UNION ALL SELECT 2), y(m) AS (SELECT n * 10 FROM x) SELECT n, m FROM x, y ORDER BY n, m

- SQLite: `[(1, 10), (1, 20), (2, 10), (2, 20)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:18 (Hollow error)

    WITH t AS (SELECT id FROM emp WHERE dept = 'ops') SELECT name FROM emp WHERE id IN t ORDER BY id

- SQLite: `[('Di',), ('Ed',), ('Fay',)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:19 (Hollow error)

    WITH t AS (SELECT 5 AS v) SELECT (SELECT v FROM t) + 1

- SQLite: `[(6,)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:20 (Hollow error)

    WITH RECURSIVE c(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM c WHERE n < 5) SELECT group_concat(n, ',') FROM c

- SQLite: `[('1,2,3,4,5',)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:21 (Hollow error)

    WITH RECURSIVE c(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM c) SELECT n FROM c LIMIT 3

- SQLite: `[(1,), (2,), (3,)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:22 (Hollow error)

    WITH RECURSIVE f(n, x) AS (SELECT 1, 1 UNION ALL SELECT n + 1, x * (n + 1) FROM f WHERE n < 10) SELECT x FROM f WHERE n = 10

- SQLite: `[(3628800,)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:23 (Hollow error)

    WITH RECURSIVE u(v) AS (SELECT 1 UNION SELECT (v + 1) % 3 FROM u) SELECT v FROM u ORDER BY v

- SQLite: `[(0,), (1,), (2,)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_08.sql:24 (Hollow error)

    WITH RECURSIVE ch(id, name, lvl) AS (SELECT id, name, 0 FROM emp WHERE boss IS NULL UNION ALL SELECT e.id, e.name, ch.lvl + 1 FROM emp e JOIN ch ON e.boss = ch.id) SELECT name, lvl FROM ch ORDER BY lvl, id

- SQLite: `[('Ann', 0), ('Bo', 1), ('Cy', 1), ('Di', 1), ('Ed', 2), ('Fay', 2), ... 7 rows]`
- Hollow: `HollowError: near "WITH": syntax error`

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
