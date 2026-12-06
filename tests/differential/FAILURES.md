# Every statement where Hollow does not answer like SQLite

54 misses on 2026-12-06. Written by the harness.

## 04_arithmetic.sql:117 (Hollow error)

    SELECT typeof(CURRENT_DATE), length(CURRENT_DATE)

- SQLite: `[('text', 10)]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 04_arithmetic.sql:118 (Hollow error)

    SELECT typeof(CURRENT_TIME), length(CURRENT_TIME)

- SQLite: `[('text', 8)]`
- Hollow: `HollowError: no such column: CURRENT_TIME`

## 04_arithmetic.sql:119 (Hollow error)

    SELECT typeof(CURRENT_TIMESTAMP), length(CURRENT_TIMESTAMP)

- SQLite: `[('text', 19)]`
- Hollow: `HollowError: no such column: CURRENT_TIMESTAMP`

## 04_arithmetic.sql:120 (Hollow error)

    SELECT substr(CURRENT_DATE, 5, 1), substr(CURRENT_DATE, 8, 1)

- SQLite: `[('-', '-')]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 04_arithmetic.sql:121 (Hollow error)

    SELECT substr(CURRENT_TIME, 3, 1), substr(CURRENT_TIME, 6, 1)

- SQLite: `[(':', ':')]`
- Hollow: `HollowError: no such column: CURRENT_TIME`

## 04_arithmetic.sql:122 (Hollow error)

    SELECT substr(CURRENT_TIMESTAMP, 11, 1), substr(CURRENT_TIMESTAMP, 14, 1), substr(CURRENT_TIMESTAMP, 17, 1)

- SQLite: `[(' ', ':', ':')]`
- Hollow: `HollowError: no such column: CURRENT_TIMESTAMP`

## 04_arithmetic.sql:123 (Hollow error)

    SELECT CURRENT_DATE = substr(CURRENT_TIMESTAMP, 1, 10)

- SQLite: `[(1,)]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 04_arithmetic.sql:127 (different rows)

    SELECT length(CURRENT_DATE) FROM curcol

- SQLite: `[(10,)]`
- Hollow: `[(7,)]`

## 04_arithmetic.sql:128 (Hollow error)

    SELECT CURRENT_DATE = substr(CURRENT_TIMESTAMP, 1, 10) FROM curcol

- SQLite: `[(1,)]`
- Hollow: `HollowError: no such column: CURRENT_TIMESTAMP`

## 04_arithmetic.sql:132 (Hollow error)

    SELECT typeof("CURRENT_DATE")

- SQLite: `[('text',)]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 04_arithmetic.sql:133 (Hollow error)

    SELECT "CURRENT_DATE"

- SQLite: `[('CURRENT_DATE',)]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 04_arithmetic.sql:134 (Hollow error)

    SELECT "CURRENT_DATE" = 'CURRENT_DATE'

- SQLite: `[(1,)]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 04_arithmetic.sql:137 (Hollow error)

    INSERT INTO curdef DEFAULT VALUES

- SQLite: `[]`
- Hollow: `HollowError: no such column: CURRENT_DATE`

## 04_arithmetic.sql:138 (different rows)

    SELECT typeof(d), length(d), typeof(t), length(t), typeof(s), length(s) FROM curdef

- SQLite: `[('text', 10, 'text', 8, 'text', 19)]`
- Hollow: `[]`

## 04_arithmetic.sql:139 (different rows)

    SELECT d = substr(s, 1, 10), t = substr(s, 12, 8) FROM curdef

- SQLite: `[(1, 1)]`
- Hollow: `[]`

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

## 29_review_collate_expr.sql:122 (rows changed: SQLite 1, Hollow 2)

    INSERT OR IGNORE INTO uc (s) VALUES ('ONE'), ('three')

- SQLite: `[]`
- Hollow: `[]`

## 29_review_collate_expr.sql:123 (different rows)

    SELECT id, s FROM uc ORDER BY id

- SQLite: `[(1, 'One'), (2, 'two'), (3, 'three')]`
- Hollow: `[(1, 'One'), (2, 'two'), (3, 'ONE'), (4, 'three')]`

## 29_review_collate_expr.sql:125 (different rows)

    SELECT id, s FROM uc ORDER BY id

- SQLite: `[(1, 'One'), (3, 'three'), (4, 'TWO')]`
- Hollow: `[(1, 'One'), (2, 'two'), (3, 'ONE'), (4, 'three'), (5, 'TWO')]`

## 29_review_collate_expr.sql:127 (different rows)

    SELECT id, s FROM uc ORDER BY id

- SQLite: `[(1, 'upd'), (3, 'three'), (4, 'TWO')]`
- Hollow: `[(1, 'One'), (2, 'two'), (3, 'ONE'), (4, 'three'), (5, 'TWO'), (6, 'one')]`

## 29_review_collate_expr.sql:128 (SQLite refuses it, Hollow answers)

    INSERT INTO uc (s) VALUES ('four'), ('THREE')

- SQLite: `IntegrityError: UNIQUE constraint failed: uc.s`
- Hollow: `[]`

## 29_review_collate_expr.sql:129 (different rows)

    SELECT id, s FROM uc ORDER BY id

- SQLite: `[(1, 'upd'), (3, 'three'), (4, 'TWO')]`
- Hollow: `[(1, 'One'), (2, 'two'), (3, 'ONE'), (4, 'three'), (5, 'TWO'), (6, 'one'), ... 8 rows]`

## 29_review_collate_expr.sql:133 (rows changed: SQLite 1, Hollow 2)

    INSERT OR IGNORE INTO ur (s) VALUES ('pad  '), ('other')

- SQLite: `[]`
- Hollow: `[]`

## 29_review_collate_expr.sql:134 (different rows)

    SELECT id, s FROM ur ORDER BY id

- SQLite: `[(1, 'pad'), (2, 'other')]`
- Hollow: `[(1, 'pad'), (2, 'pad  '), (3, 'other')]`

## 29_review_collate_expr.sql:135 (different rows)

    SELECT max('B', 'a' COLLATE NOCASE), min('B', 'a' COLLATE NOCASE), max('a', 'A' COLLATE NOCASE), min('a', 'A' COLLATE NOCASE)

- SQLite: `[('B', 'a', 'a', 'A')]`
- Hollow: `[('a', 'B', 'a', 'A')]`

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

## starling_09.sql:27 (Hollow error)

    SELECT g, sum(v), row_number() OVER (ORDER BY sum(v) DESC) FROM s GROUP BY g ORDER BY g

- SQLite: `[(None, 15, 3), ('x', 50, 1), ('y', 35, 2)]`
- Hollow: `HollowError: no such function: row_number`
