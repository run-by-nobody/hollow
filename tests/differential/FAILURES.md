# Every statement where Hollow does not answer like SQLite

42 misses on 2026-12-04. Written by the harness.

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

## 22_review_in_exists.sql:31 (Hollow error)

    SELECT id FROM c WHERE id IN e

- SQLite: `[]`
- Hollow: `HollowError: near "e": syntax error`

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

## 29_review_collate_expr.sql:62 (Hollow error)

    SELECT id, s FROM w ORDER BY s COLLATE NOCASE NULLS LAST, id

- SQLite: `[(1, 'apple'), (2, 'Apple'), (6, 'apple '), (3, 'banana'), (4, 'Banana'), (7, 'cherry'), ... 8 rows]`
- Hollow: `HollowError: near "NULLS": syntax error`

## 29_review_collate_expr.sql:92 (different rows)

    SELECT max('a', 'B' COLLATE NOCASE), min('a' COLLATE NOCASE, 'B'), max('a', 'B'), min('a', 'B'), max(s, n), min(n, s) FROM w WHERE id = 3

- SQLite: `[('B', 'a', 'a', 'B', 'banana', 'banana')]`
- Hollow: `[('a', 'B', 'a', 'B', 'banana', 'BANANA')]`

## 29_review_collate_expr.sql:95 (Hollow error)

    CREATE INDEX w_s_nc ON w (s COLLATE NOCASE)

- SQLite: `[]`
- Hollow: `HollowError: near "COLLATE": syntax error`

## 29_review_collate_expr.sql:102 (Hollow error)

    CREATE UNIQUE INDEX u_s ON u (s COLLATE NOCASE)

- SQLite: `[]`
- Hollow: `HollowError: near "COLLATE": syntax error`

## 29_review_collate_expr.sql:104 (SQLite refuses it, Hollow answers)

    INSERT INTO u (s) VALUES ('ONE')

- SQLite: `IntegrityError: UNIQUE constraint failed: u.s`
- Hollow: `[]`

## 29_review_collate_expr.sql:106 (SQLite refuses it, Hollow answers)

    UPDATE u SET s = 'TWO' WHERE id = 1

- SQLite: `IntegrityError: UNIQUE constraint failed: u.s`
- Hollow: `[]`

## 29_review_collate_expr.sql:108 (different rows)

    SELECT id, s FROM u ORDER BY id

- SQLite: `[(1, 'ONE'), (2, 'two'), (3, 'Two ')]`
- Hollow: `[(1, 'ONE'), (2, 'two'), (3, 'ONE'), (4, 'Two ')]`

## 29_review_collate_expr.sql:109 (different rows)

    SELECT id FROM u WHERE s = 'one' COLLATE NOCASE

- SQLite: `[(1,)]`
- Hollow: `[(1,), (3,)]`

## 29_review_collate_expr.sql:116 (SQLite refuses it, Hollow answers)

    INSERT INTO d (s) VALUES ('BAD')

- SQLite: `IntegrityError: CHECK constraint failed: s COLLATE NOCASE <> 'bad'`
- Hollow: `[]`

## 29_review_collate_expr.sql:117 (different rows)

    SELECT id, s, t FROM d ORDER BY id

- SQLite: `[(1, 'good', 'x')]`
- Hollow: `[(1, 'good', 'x'), (2, 'BAD', 'x')]`

## 31_review_correlated.sql:25 (SQLite refuses it, Hollow answers)

    INSERT INTO acct VALUES (2, -5)

- SQLite: `IntegrityError: CHECK constraint failed: bal >= 0`
- Hollow: `[]`

## 31_review_correlated.sql:26 (different rows)

    SELECT count(*) FROM acct

- SQLite: `[(1,)]`
- Hollow: `[(2,)]`

## 31_review_correlated.sql:27 (SQLite refuses it, Hollow answers)

    UPDATE acct SET bal = -1 WHERE id = 1

- SQLite: `IntegrityError: CHECK constraint failed: bal >= 0`
- Hollow: `[]`

## 31_review_correlated.sql:28 (different rows)

    SELECT bal FROM acct WHERE id = 1

- SQLite: `[(100,)]`
- Hollow: `[(-1,)]`

## 31_review_correlated.sql:30 (Hollow error)

    CREATE TABLE rng (lo INTEGER, hi INTEGER, CHECK (lo <= hi))

- SQLite: `[]`
- Hollow: `HollowError: near "(": syntax error`

## 31_review_correlated.sql:31 (Hollow error)

    INSERT INTO rng VALUES (1, 5)

- SQLite: `[]`
- Hollow: `HollowError: no such table: rng`

## 31_review_correlated.sql:33 (Hollow error)

    SELECT count(*) FROM rng

- SQLite: `[(1,)]`
- Hollow: `HollowError: no such table: rng`

## 31_review_correlated.sql:35 (Hollow error)

    CREATE TABLE nm (s TEXT CHECK (length(s) <= 3))

- SQLite: `[]`
- Hollow: `HollowError: near "<=": syntax error`

## 31_review_correlated.sql:36 (Hollow error)

    INSERT INTO nm VALUES ('ab')

- SQLite: `[]`
- Hollow: `HollowError: no such table: nm`

## 31_review_correlated.sql:38 (Hollow error)

    SELECT s FROM nm ORDER BY s

- SQLite: `[('ab',)]`
- Hollow: `HollowError: no such table: nm`

## starling_05.sql:9 (SQLite refuses it, Hollow answers)

    INSERT INTO emp (id, name, dept, pay) VALUES (6, 'fay', 'qa', -1)

- SQLite: `IntegrityError: CHECK constraint failed: pay >= 0`
- Hollow: `[]`

## starling_05.sql:10 (SQLite refuses it, Hollow answers)

    UPDATE emp SET pay = pay - 500 WHERE id = 1

- SQLite: `IntegrityError: CHECK constraint failed: pay >= 0`
- Hollow: `[]`

## starling_05.sql:11 (different rows)

    SELECT count(*), sum(pay) FROM emp

- SQLite: `[(5, 510)]`
- Hollow: `[(6, 9)]`

## starling_05.sql:12 (Hollow error)

    SELECT name FROM emp ORDER BY dept NULLS FIRST, id

- SQLite: `[('cy',), ('Dee',), ('Bob',), ('ed',), ('ann',)]`
- Hollow: `HollowError: near "NULLS": syntax error`

## starling_05.sql:13 (Hollow error)

    SELECT name FROM emp ORDER BY pay DESC NULLS LAST, id

- SQLite: `[('Bob',), ('cy',), ('ann',), ('ed',), ('Dee',)]`
- Hollow: `HollowError: near "NULLS": syntax error`

## starling_05.sql:14 (Hollow error)

    CREATE INDEX emp_dept_nc ON emp (dept COLLATE NOCASE)

- SQLite: `[]`
- Hollow: `HollowError: near "COLLATE": syntax error`

## starling_05.sql:17 (Hollow error)

    CREATE TABLE tag (t TEXT CHECK (t = lower(t)))

- SQLite: `[]`
- Hollow: `HollowError: near ")": syntax error`

## starling_05.sql:19 (Hollow error)

    SELECT count(*) FROM tag

- SQLite: `[(0,)]`
- Hollow: `HollowError: no such table: tag`

## starling_05.sql:22 (Hollow error)

    SELECT id FROM emp WHERE dept IN keep ORDER BY id

- SQLite: `[(2,), (5,)]`
- Hollow: `HollowError: near "keep": syntax error`

## starling_05.sql:29 (different rows)

    SELECT id, name, dept, pay FROM emp ORDER BY name

- SQLite: `[(1, 'ann', 'ops', 100), (2, 'Bob', 'DEV', 200), (3, 'cy', None, 150), (5, 'ed', 'DEV', 60), (7, 'gus', 'qa', 70)]`
- Hollow: `[(1, 'ann', 'ops', -400), (2, 'Bob', 'DEV', 200), (3, 'cy', None, 150), (5, 'ed', 'DEV', 60), (6, 'fay', 'qa', -1), (7, 'gus', 'qa', 70)]`
