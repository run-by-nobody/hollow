# Every statement where Hollow does not answer like SQLite

49 misses on 2026-12-03. Written by the harness.

## 15_constraints_defaults.sql:20 (Hollow error)

    SELECT rowid, code FROM c ORDER BY rowid

- SQLite: `[(2, 'b'), (3, None), (4, None), (10, 'ten'), (11, 'after ten'), (12, 'null id'), ... 7 rows]`
- Hollow: `HollowError: no such column: rowid`

## 20_review_transactions.sql:98 (Hollow error)

    SAVEPOINT sp

- SQLite: `[]`
- Hollow: `HollowError: near "SAVEPOINT": syntax error`

## 20_review_transactions.sql:100 (Hollow error)

    ROLLBACK TO sp

- SQLite: `[]`
- Hollow: `HollowError: near "TO": syntax error`

## 20_review_transactions.sql:102 (different rows)

    SELECT id FROM t WHERE id >= 30 ORDER BY id

- SQLite: `[(30,)]`
- Hollow: `[(30,), (31,)]`

## 20_review_transactions.sql:103 (Hollow error)

    SAVEPOINT outer_sp

- SQLite: `[]`
- Hollow: `HollowError: near "SAVEPOINT": syntax error`

## 20_review_transactions.sql:105 (Hollow error)

    RELEASE outer_sp

- SQLite: `[]`
- Hollow: `HollowError: near "RELEASE": syntax error`

## 20_review_transactions.sql:110 (SQLite refuses it, Hollow answers)

    UPDATE shift SET id = id + 1

- SQLite: `IntegrityError: UNIQUE constraint failed: shift.id`
- Hollow: `[]`

## 20_review_transactions.sql:111 (different rows)

    SELECT id, name FROM shift ORDER BY id

- SQLite: `[(1, 'a'), (2, 'b'), (3, 'c')]`
- Hollow: `[(2, 'a'), (3, 'b'), (4, 'c')]`

## 21_review_alter_table.sql:30 (SQLite refuses it, Hollow answers)

    ALTER TABLE p ADD COLUMN ex INTEGER DEFAULT (2 + 3)

- SQLite: `OperationalError: Cannot add a column with non-constant default`
- Hollow: `[]`

## 21_review_alter_table.sql:31 (SQLite refuses it, Hollow answers)

    SELECT must, ex FROM p WHERE id <= 2 ORDER BY id

- SQLite: `OperationalError: no such column: ex`
- Hollow: `[(0, 5), (0, 5)]`

## 21_review_alter_table.sql:72 (Hollow error)

    ALTER TABLE p DROP COLUMN free

- SQLite: `[]`
- Hollow: `HollowError: near "DROP": syntax error`

## 21_review_alter_table.sql:73 (different rows)

    SELECT * FROM p WHERE pk = 1

- SQLite: `[(1, 'ANN', 19, 'none', -1.5, 7, 0)]`
- Hollow: `[(1, 'ANN', 19, 'none', -1.5, None, 7, 0, 5)]`

## 21_review_alter_table.sql:76 (Hollow error)

    ALTER TABLE p DROP note

- SQLite: `[]`
- Hollow: `HollowError: near "DROP": syntax error`

## 21_review_alter_table.sql:77 (SQLite refuses it, Hollow answers)

    SELECT note FROM p

- SQLite: `OperationalError: no such column: note`
- Hollow: `[('none',), ('none',), ('none',), ('none',), ('n',), ('none',), ... 7 rows]`

## 22_review_in_exists.sql:31 (Hollow error)

    SELECT id FROM c WHERE id IN e

- SQLite: `[]`
- Hollow: `HollowError: near "e": syntax error`

## 23_compound_more.sql:125 (different rows)

    SELECT x FROM (SELECT r AS x FROM a UNION ALL SELECT 1) WHERE x = '1'

- SQLite: `[(1.0,)]`
- Hollow: `[(1.0,), (1.0,)]`

## 25_review_compound_from.sql:166 (different rows)

    SELECT x FROM (SELECT salary AS x FROM emp UNION ALL SELECT 1) WHERE x = '1'

- SQLite: `[]`
- Hollow: `[(1.0,)]`

## 27_review_indexes.sql:129 (SQLite refuses it, Hollow answers)

    CREATE UNIQUE INDEX nc_u ON nc (name)

- SQLite: `IntegrityError: UNIQUE constraint failed: nc.name`
- Hollow: `[]`

## 27_review_indexes.sql:133 (SQLite refuses it, Hollow answers)

    INSERT INTO ncu VALUES ('ZED')

- SQLite: `IntegrityError: UNIQUE constraint failed: ncu.name`
- Hollow: `[]`

## 27_review_indexes.sql:134 (different rows)

    SELECT count(*) FROM ncu

- SQLite: `[(1,)]`
- Hollow: `[(2,)]`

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

## 29_review_collate_expr.sql:60 (same rows, wrong order)

    SELECT id, s COLLATE NOCASE AS t FROM w ORDER BY t, id

- SQLite: `[(5, None), (1, 'apple'), (2, 'Apple'), (6, 'apple '), (3, 'banana'), (4, 'Banana'), ... 8 rows]`
- Hollow: `[(5, None), (2, 'Apple'), (4, 'Banana'), (1, 'apple'), (6, 'apple '), (3, 'banana'), ... 8 rows]`

## 29_review_collate_expr.sql:62 (Hollow error)

    SELECT id, s FROM w ORDER BY s COLLATE NOCASE NULLS LAST, id

- SQLite: `[(1, 'apple'), (2, 'Apple'), (6, 'apple '), (3, 'banana'), (4, 'Banana'), (7, 'cherry'), ... 8 rows]`
- Hollow: `HollowError: near "NULLS": syntax error`

## 29_review_collate_expr.sql:63 (different rows)

    SELECT count(*), count(DISTINCT s), count(DISTINCT s COLLATE NOCASE), count(DISTINCT n), count(DISTINCT n COLLATE BINARY), count(DISTINCT r) FROM w

- SQLite: `[(8, 7, 5, 5, 7, 4)]`
- Hollow: `[(8, 7, 7, 7, 7, 7)]`

## 29_review_collate_expr.sql:64 (different rows)

    SELECT min(s), max(s), min(s COLLATE NOCASE), max(s COLLATE NOCASE), min(n), max(n), min(n COLLATE BINARY), max(n COLLATE BINARY) FROM w WHERE id < 5

- SQLite: `[('Apple', 'banana', 'apple', 'banana', 'Apple', 'cherry', 'Apple', 'cherry')]`
- Hollow: `[('Apple', 'banana', 'Apple', 'banana', 'Apple', 'cherry', 'Apple', 'cherry')]`

## 29_review_collate_expr.sql:65 (different rows)

    SELECT count(*) FROM w GROUP BY s COLLATE NOCASE ORDER BY 1

- SQLite: `[(1,), (1,), (1,), (1,), (2,), (2,)]`
- Hollow: `[(1,), (1,), (1,), (1,), (1,), (1,), ... 8 rows]`

## 29_review_collate_expr.sql:66 (different rows)

    SELECT count(*), min(id) FROM w GROUP BY n ORDER BY 2

- SQLite: `[(2, 1), (2, 3), (1, 4), (1, 5), (1, 6), (1, 8)]`
- Hollow: `[(1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6), ... 8 rows]`

## 29_review_collate_expr.sql:68 (different rows)

    SELECT count(*), min(id) FROM w GROUP BY r ORDER BY 2

- SQLite: `[(3, 1), (1, 4), (1, 5), (1, 6), (2, 7)]`
- Hollow: `[(1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6), ... 8 rows]`

## 29_review_collate_expr.sql:69 (different rows)

    SELECT count(*), min(id) FROM w GROUP BY s COLLATE RTRIM ORDER BY 2

- SQLite: `[(2, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 7), ... 7 rows]`
- Hollow: `[(1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6), ... 8 rows]`

## 29_review_collate_expr.sql:71 (different rows)

    SELECT count(*) FROM (SELECT DISTINCT s COLLATE NOCASE FROM w)

- SQLite: `[(6,)]`
- Hollow: `[(8,)]`

## 29_review_collate_expr.sql:72 (different rows)

    SELECT count(*) FROM (SELECT DISTINCT n FROM w)

- SQLite: `[(6,)]`
- Hollow: `[(8,)]`

## 29_review_collate_expr.sql:73 (different rows)

    SELECT count(*) FROM (SELECT DISTINCT r FROM w)

- SQLite: `[(5,)]`
- Hollow: `[(8,)]`

## 29_review_collate_expr.sql:74 (different rows)

    SELECT count(*) FROM (SELECT s COLLATE NOCASE FROM w UNION SELECT 'APPLE')

- SQLite: `[(6,)]`
- Hollow: `[(9,)]`

## 29_review_collate_expr.sql:76 (different rows)

    SELECT count(*) FROM (SELECT n FROM w WHERE id < 5 UNION SELECT s FROM w WHERE id < 5)

- SQLite: `[(3,)]`
- Hollow: `[(6,)]`

## 29_review_collate_expr.sql:79 (different rows)

    SELECT count(*) FROM (SELECT n FROM w WHERE id < 5 EXCEPT SELECT s FROM w WHERE id < 5)

- SQLite: `[(1,)]`
- Hollow: `[(2,)]`

## 29_review_collate_expr.sql:80 (Hollow error)

    SELECT s FROM w WHERE id IN (1, 4) UNION SELECT n FROM w WHERE id = 4 ORDER BY 1 COLLATE NOCASE

- SQLite: `[('apple',), ('Banana',), ('cherry',)]`
- Hollow: `HollowError: 1st ORDER BY term does not match any column in the result set`

## 29_review_collate_expr.sql:91 (different rows)

    SELECT nullif(s, 'APPLE' COLLATE NOCASE), nullif(s COLLATE NOCASE, 'APPLE'), nullif(n, 'APPLE') FROM w WHERE id < 3 ORDER BY id

- SQLite: `[('apple', None, None), ('Apple', None, None)]`
- Hollow: `[('apple', 'apple', 'Apple'), ('Apple', 'Apple', 'apple')]`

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
