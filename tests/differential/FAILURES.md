# Every statement where Hollow does not answer like SQLite

57 misses on 2026-12-11. Written by the harness.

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

## 04_arithmetic.sql:183 (Hollow error)

    SELECT printf('%d', 3.9), printf('%.2f', 3), printf('%5.2f', 3.14159)

- SQLite: `[('3', '3.00', ' 3.14')]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:184 (Hollow error)

    SELECT printf('%s and %s', 'a', 'b'), printf('%s', 42)

- SQLite: `[('a and b', '42')]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:185 (Hollow error)

    SELECT printf('%x', 255), printf('%o', 8), printf('%+d', 5), printf('%05d', 42)

- SQLite: `[('ff', '10', '+5', '00042')]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:186 (Hollow error)

    SELECT printf('%c', 65)

- SQLite: `[('6',)]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:187 (Hollow error)

    SELECT printf('%d%%', 50), printf('%,d', 1000000)

- SQLite: `[('50%', '1,000,000')]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:188 (Hollow error)

    SELECT printf('%q', 'a''b'), printf('%Q', 'a''b')

- SQLite: `[("a''b", "'a''b'")]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:189 (Hollow error)

    SELECT printf('%d', NULL), printf('%s', NULL)

- SQLite: `[('0', '')]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:190 (Hollow error)

    SELECT printf(NULL)

- SQLite: `[(None,)]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:191 (Hollow error)

    SELECT printf('%d %d', 1)

- SQLite: `[('1 0',)]`
- Hollow: `HollowError: no such function: printf`

## 04_arithmetic.sql:192 (Hollow error)

    SELECT format('%d', 42), typeof(printf('%d', 5))

- SQLite: `[('42', 'text')]`
- Hollow: `HollowError: no such function: format`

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

## bounty_lucky-puffin-agent.sql:4 (different rows)

    SELECT CAST(0.0 AS NUMERIC), typeof(CAST(0.0 AS NUMERIC))

- SQLite: `[(0.0, 'real')]`
- Hollow: `[(0, 'integer')]`

## bounty_lucky-puffin-agent.sql:5 (different rows)

    SELECT CAST(-0.0 AS NUMERIC), typeof(CAST(-0.0 AS NUMERIC))

- SQLite: `[(-0.0, 'real')]`
- Hollow: `[(0, 'integer')]`

## bounty_lucky-puffin-agent.sql:6 (different rows)

    SELECT length('a' || x'00' || 'b')

- SQLite: `[(1,)]`
- Hollow: `[(3,)]`

## bounty_lucky-puffin-agent.sql:7 (different rows)

    SELECT datetime(0, 'unixepoch')

- SQLite: `[('1970-01-01 00:00:00',)]`
- Hollow: `[(None,)]`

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

## starling_12.sql:8 (Hollow error)

    INSERT INTO r1 (rowid, a, b) VALUES (100, 'w', 40)

- SQLite: `[]`
- Hollow: `HollowError: table r1 has no column named rowid`

## starling_12.sql:10 (different rows)

    SELECT rowid, a FROM r1 WHERE rowid >= 100 ORDER BY rowid

- SQLite: `[(100, 'w'), (101, 'v')]`
- Hollow: `[]`

## starling_12.sql:11 (Hollow error)

    INSERT INTO r1 (oid, a) VALUES ('7', 'u')

- SQLite: `[]`
- Hollow: `HollowError: table r1 has no column named oid`

## starling_12.sql:12 (different rows)

    SELECT rowid, typeof(rowid), a FROM r1 WHERE a = 'u'

- SQLite: `[(7, 'integer', 'u')]`
- Hollow: `[]`

## starling_12.sql:15 (Hollow error)

    UPDATE r1 SET rowid = 200 WHERE a = 'x'

- SQLite: `[]`
- Hollow: `HollowError: table r1 has no column named rowid`

## starling_12.sql:16 (different rows)

    SELECT rowid, a FROM r1 ORDER BY rowid

- SQLite: `[(2, 'y'), (3, 'z'), (7, 'u'), (100, 'w'), (101, 'v'), (200, 'x')]`
- Hollow: `[(1, 'x'), (2, 'y'), (3, 'z'), (4, 'v')]`

## starling_12.sql:17 (rows changed: SQLite 1, Hollow 0)

    DELETE FROM r1 WHERE oid = 200

- SQLite: `[]`
- Hollow: `[]`

## starling_12.sql:18 (different rows)

    SELECT group_concat(rowid, ',') FROM (SELECT rowid FROM r1 ORDER BY rowid)

- SQLite: `[('2,3,7,100,101',)]`
- Hollow: `[('1,2,3,4',)]`

## starling_12.sql:23 (Hollow error)

    UPDATE r2 SET rowid = 11 WHERE id = 9

- SQLite: `[]`
- Hollow: `HollowError: table r2 has no column named rowid`

## starling_12.sql:24 (different rows)

    SELECT id, a FROM r2 ORDER BY id

- SQLite: `[(5, 'p'), (11, 'q')]`
- Hollow: `[(5, 'p'), (9, 'q')]`

## starling_12.sql:27 (different rows)

    SELECT rowid, oid, _rowid_ FROM r3 ORDER BY oid

- SQLite: `[('shadow', 1, 1), ('also', 2, 2)]`
- Hollow: `[('also', 'also', 'also'), ('shadow', 'shadow', 'shadow')]`

## starling_12.sql:32 (Hollow error)

    CREATE TABLE wr (k TEXT PRIMARY KEY, v INTEGER) WITHOUT ROWID

- SQLite: `[]`
- Hollow: `HollowError: near "WITHOUT": syntax error`

## starling_12.sql:33 (Hollow error)

    INSERT INTO wr VALUES ('b', 2), ('a', 1)

- SQLite: `[]`
- Hollow: `HollowError: no such table: wr`

## starling_12.sql:34 (Hollow error)

    SELECT * FROM wr ORDER BY k

- SQLite: `[('a', 1), ('b', 2)]`
- Hollow: `HollowError: no such table: wr`

## starling_12.sql:39 (different rows)

    SELECT a.rowid, b.rowid FROM r1 a JOIN r2 b ON a.rowid = b.rowid - 4 ORDER BY 1

- SQLite: `[(7, 11)]`
- Hollow: `[(1, 5)]`
