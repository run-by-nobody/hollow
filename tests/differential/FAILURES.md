# Every statement where Hollow does not answer like SQLite

48 misses on 2026-12-06. Written by the harness.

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

## 04_arithmetic.sql:142 (different rows)

    SELECT abs('5'), typeof(abs('5'))

- SQLite: `[(5.0, 'real')]`
- Hollow: `[(5, 'integer')]`

## 04_arithmetic.sql:143 (different rows)

    SELECT abs('abc'), typeof(abs('abc'))

- SQLite: `[(0.0, 'real')]`
- Hollow: `[(0, 'integer')]`

## 04_arithmetic.sql:144 (different rows)

    SELECT abs(''), typeof(abs(''))

- SQLite: `[(0.0, 'real')]`
- Hollow: `[(0, 'integer')]`

## 04_arithmetic.sql:145 (different rows)

    SELECT abs('  7x'), typeof(abs('  7x'))

- SQLite: `[(7.0, 'real')]`
- Hollow: `[(7, 'integer')]`

## 04_arithmetic.sql:146 (different rows)

    SELECT abs(x'41'), typeof(abs(x'41'))

- SQLite: `[(0.0, 'real')]`
- Hollow: `[(0, 'integer')]`

## 04_arithmetic.sql:149 (Hollow error)

    SELECT 5 & 3, 5 | 2, 5 << 1, 6 >> 1, ~0

- SQLite: `[(1, 7, 10, 3, -1)]`
- Hollow: `HollowError: unrecognized token: "&"`

## 04_arithmetic.sql:150 (Hollow error)

    SELECT 1 & NULL, 1 | NULL, ~NULL

- SQLite: `[(None, None, None)]`
- Hollow: `HollowError: unrecognized token: "&"`

## 04_arithmetic.sql:151 (Hollow error)

    SELECT 5 & 3 | 8, 1 | 2 & 3

- SQLite: `[(9, 3)]`
- Hollow: `HollowError: unrecognized token: "&"`

## 04_arithmetic.sql:152 (Hollow error)

    SELECT '6' & '3', '5' | 2

- SQLite: `[(2, 7)]`
- Hollow: `HollowError: unrecognized token: "&"`

## 04_arithmetic.sql:153 (Hollow error)

    SELECT ~5, -1 & 255, 255 >> 2

- SQLite: `[(-6, 255, 63)]`
- Hollow: `HollowError: unrecognized token: "~"`

## 04_arithmetic.sql:155 (Hollow error)

    SELECT 4 | 1 & 1

- SQLite: `[(1,)]`
- Hollow: `HollowError: unrecognized token: "|"`

## 04_arithmetic.sql:156 (Hollow error)

    SELECT 1 << 64, 5 >> 64, (-1) << 64

- SQLite: `[(0, 0, 0)]`
- Hollow: `HollowError: near "<": syntax error`

## 04_arithmetic.sql:157 (Hollow error)

    SELECT (-8) >> 64, (-5) >> 100

- SQLite: `[(-1, -1)]`
- Hollow: `HollowError: near ">": syntax error`

## 04_arithmetic.sql:158 (Hollow error)

    SELECT 1 << -1, 8 >> -1, 1 >> -1

- SQLite: `[(0, 16, 2)]`
- Hollow: `HollowError: near "<": syntax error`

## 04_arithmetic.sql:159 (Hollow error)

    SELECT 1 << 63

- SQLite: `[(-9223372036854775808,)]`
- Hollow: `HollowError: near "<": syntax error`

## 04_arithmetic.sql:160 (Hollow error)

    SELECT ~5.7, 5.7 & 3, 5.9 | 0

- SQLite: `[(-6, 1, 5)]`
- Hollow: `HollowError: unrecognized token: "~"`

## 04_arithmetic.sql:161 (Hollow error)

    SELECT 1e19 | 0, -1e19 | 0

- SQLite: `[(9223372036854775807, -9223372036854775808)]`
- Hollow: `HollowError: unrecognized token: "|"`

## 04_arithmetic.sql:162 (different rows)

    SELECT abs('-9223372036854775808'), typeof(abs('-9223372036854775808'))

- SQLite: `[(9.223372036854776e+18, 'real')]`
- Hollow: `[(9223372036854775808, 'integer')]`

## 04_arithmetic.sql:163 (SQLite refuses it, Hollow answers)

    SELECT abs(-9223372036854775808)

- SQLite: `OperationalError: integer overflow`
- Hollow: `[(9223372036854775808,)]`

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

## starling_09.sql:10 (Hollow error)

    SELECT (WITH t AS (SELECT max(v) AS m FROM s) SELECT m FROM t)

- SQLite: `[(30,)]`
- Hollow: `HollowError: near "WITH": syntax error`

## starling_09.sql:16 (Hollow error)

    WITH RECURSIVE r(n) AS (SELECT 10 UNION ALL SELECT n - 3 FROM r WHERE n > 0 ORDER BY 1 LIMIT 3) SELECT n FROM r

- SQLite: `[(10,), (7,), (4,)]`
- Hollow: `HollowError: WITH RECURSIVE with ORDER BY on the body is not supported`

## starling_09.sql:27 (Hollow error)

    SELECT g, sum(v), row_number() OVER (ORDER BY sum(v) DESC) FROM s GROUP BY g ORDER BY g

- SQLite: `[(None, 15, 3), ('x', 50, 1), ('y', 35, 2)]`
- Hollow: `HollowError: no such function: row_number`

## starling_10.sql:23 (Hollow error)

    WITH RECURSIVE t(id, name, lvl) AS (SELECT id, name, 0 FROM emp WHERE boss IS NULL UNION ALL SELECT emp.id, emp.name, lvl + 1 FROM emp JOIN t ON emp.boss = t.id ORDER BY 3 DESC, 2) SELECT group_concat(name, ',') FROM t

- SQLite: `[('ann,bob,dan,eve,cat,fay',)]`
- Hollow: `HollowError: WITH RECURSIVE with ORDER BY on the body is not supported`

## starling_10.sql:24 (Hollow error)

    WITH RECURSIVE t(id, name, lvl) AS (SELECT id, name, 0 FROM emp WHERE boss IS NULL UNION ALL SELECT emp.id, emp.name, lvl + 1 FROM emp JOIN t ON emp.boss = t.id ORDER BY 3, 2) SELECT group_concat(name, ',') FROM t

- SQLite: `[('ann,bob,cat,dan,fay,eve',)]`
- Hollow: `HollowError: WITH RECURSIVE with ORDER BY on the body is not supported`

## starling_10.sql:26 (Hollow error)

    SELECT name FROM emp WHERE id IN (WITH RECURSIVE d(x) AS (SELECT 2 UNION SELECT emp.id FROM emp JOIN d ON emp.boss = x) SELECT x FROM d) ORDER BY id

- SQLite: `[('bob',), ('dan',), ('eve',)]`
- Hollow: `HollowError: near "WITH": syntax error`
