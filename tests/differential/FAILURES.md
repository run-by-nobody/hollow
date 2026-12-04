# Every statement where Hollow does not answer like SQLite

22 misses on 2026-12-04. Written by the harness.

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

## starling_06.sql:8 (Hollow error)

    SELECT a.id, b.id FROM a RIGHT JOIN b ON a.k = b.k ORDER BY b.id, a.id

- SQLite: `[(1, 1), (1, 2), (None, 3), (None, 4)]`
- Hollow: `HollowError: no such table: a`

## starling_06.sql:9 (Hollow error)

    SELECT a.id, b.id FROM a FULL OUTER JOIN b ON a.k = b.k ORDER BY coalesce(a.id, 99), coalesce(b.id, 99)

- SQLite: `[(1, 1), (1, 2), (2, None), (3, None), (4, None), (None, 3), ... 7 rows]`
- Hollow: `HollowError: near "OUTER": syntax error`

## starling_06.sql:20 (Hollow error)

    SELECT k, w FROM b WHERE w LIKE 'b_' ESCAPE '\' AND k IS NOT NULL ORDER BY id

- SQLite: `[('x', 'bx'), ('w', 'bw')]`
- Hollow: `HollowError: near "ESCAPE": syntax error`
