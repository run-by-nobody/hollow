# Every statement where Hollow does not answer like SQLite

50 misses on 2026-12-04. Written by the harness.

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

## 30_upsert.sql:7 (Hollow error)

    INSERT INTO u (k, n, p) VALUES ('a', 10, 5.0) ON CONFLICT(k) DO UPDATE SET n = n + excluded.n

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## 30_upsert.sql:8 (different rows)

    SELECT k, n, p FROM u ORDER BY k

- SQLite: `[('a', 11, 1.0), ('b', 2, None)]`
- Hollow: `[('a', 1, 1.0), ('b', 2, None)]`

## 30_upsert.sql:10 (Hollow error)

    INSERT INTO u (k, n) VALUES ('a', 999) ON CONFLICT(k) DO NOTHING

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## 30_upsert.sql:11 (different rows)

    SELECT n FROM u WHERE k = 'a'

- SQLite: `[(11,)]`
- Hollow: `[(1,)]`

## 30_upsert.sql:13 (Hollow error)

    INSERT INTO u (k, n) VALUES ('b', 100) ON CONFLICT(k) DO UPDATE SET n = excluded.n WHERE excluded.n > n

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## 30_upsert.sql:14 (Hollow error)

    INSERT INTO u (k, n) VALUES ('b', 1) ON CONFLICT(k) DO UPDATE SET n = excluded.n WHERE excluded.n > n

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## 30_upsert.sql:15 (different rows)

    SELECT k, n FROM u ORDER BY k

- SQLite: `[('a', 11), ('b', 100)]`
- Hollow: `[('a', 1), ('b', 2)]`

## 30_upsert.sql:17 (Hollow error)

    INSERT INTO u (k, n) VALUES ('a', 7) ON CONFLICT DO NOTHING

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## 30_upsert.sql:18 (different rows)

    SELECT n FROM u WHERE k = 'a'

- SQLite: `[(11,)]`
- Hollow: `[(1,)]`

## 30_upsert.sql:20 (Hollow error)

    INSERT INTO u (k, p) VALUES ('b', 3.5) ON CONFLICT(k) DO UPDATE SET p = coalesce(p, excluded.p)

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## 30_upsert.sql:21 (different rows)

    SELECT k, p FROM u ORDER BY k

- SQLite: `[('a', 1.0), ('b', 3.5)]`
- Hollow: `[('a', 1.0), ('b', None)]`

## 30_upsert.sql:23 (Hollow error)

    INSERT INTO u (k, n) VALUES ('c', 5) ON CONFLICT(k) DO UPDATE SET n = excluded.n

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## 30_upsert.sql:24 (different rows)

    SELECT count(*) FROM u

- SQLite: `[(3,)]`
- Hollow: `[(2,)]`

## 30_upsert.sql:29 (Hollow error)

    INSERT OR REPLACE INTO u (k, n, p) VALUES ('c', NULL, 2.0)

- SQLite: `[]`
- Hollow: `HollowError: NOT NULL constraint failed: u.n`

## 30_upsert.sql:30 (different rows)

    SELECT k, n, p, typeof(n) FROM u WHERE k = 'c'

- SQLite: `[('c', 0, 2.0, 'integer')]`
- Hollow: `[]`

## starling_04.sql:6 (Hollow error)

    INSERT INTO inv (sku, qty, price) VALUES ('b2', 7, 3.0) ON CONFLICT(sku) DO UPDATE SET qty = qty + excluded.qty, price = coalesce(price, excluded.price)

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## starling_04.sql:7 (Hollow error)

    INSERT INTO inv (sku, qty) VALUES ('c3', 99) ON CONFLICT DO NOTHING

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## starling_04.sql:8 (different rows)

    SELECT sku, qty, price, cat FROM inv ORDER BY sku

- SQLite: `[('a1', 50, None, None), ('b2', 7, 3.0, 'x'), ('c3', 12, 1.0, 'y'), ('d4', 3, 4.0, None), ('e5', 1, 9.0, 'y')]`
- Hollow: `[('a1', 50, None, None), ('b2', 0, None, 'x'), ('c3', 12, 1.0, 'y'), ('d4', 3, 4.0, None), ('e5', 1, 9.0, 'y')]`

## starling_04.sql:11 (rows changed: SQLite 5, Hollow 4)

    UPDATE inv SET qty = qty - 1 WHERE qty > 0

- SQLite: `[]`
- Hollow: `[]`

## starling_04.sql:13 (different rows)

    SELECT sum(qty) FROM inv

- SQLite: `[(68,)]`
- Hollow: `[(62,)]`

## starling_04.sql:15 (different rows)

    SELECT sum(qty), count(*) FROM inv

- SQLite: `[(73, 5)]`
- Hollow: `[(66, 5)]`

## starling_04.sql:17 (different rows)

    SELECT cat FROM inv GROUP BY cat HAVING sum(price) IS NULL ORDER BY cat

- SQLite: `[]`
- Hollow: `[('x',)]`

## starling_04.sql:18 (different rows)

    SELECT cat, max(qty) FROM inv GROUP BY cat HAVING min(qty) >= 4 ORDER BY cat

- SQLite: `[('x', 7)]`
- Hollow: `[]`

## starling_04.sql:19 (different rows)

    SELECT cat, avg(qty) AS a FROM inv GROUP BY cat HAVING a > 5 ORDER BY a DESC

- SQLite: `[(None, 26.5), ('x', 7.0), ('y', 6.5)]`
- Hollow: `[(None, 26.5), ('y', 6.5)]`

## starling_04.sql:22 (Hollow error)

    INSERT OR REPLACE INTO inv (sku, qty, price) VALUES ('f6', NULL, 0.5)

- SQLite: `[]`
- Hollow: `HollowError: NOT NULL constraint failed: inv.qty`

## starling_04.sql:23 (different rows)

    SELECT sku, qty, price, typeof(qty) FROM inv WHERE sku = 'f6'

- SQLite: `[('f6', 0, 0.5, 'integer')]`
- Hollow: `[]`

## starling_04.sql:24 (Hollow error)

    INSERT INTO inv (sku, qty) VALUES ('g7', 5) ON CONFLICT(sku) DO UPDATE SET qty = excluded.qty * 10 WHERE excluded.qty > qty

- SQLite: `[]`
- Hollow: `HollowError: near "ON": syntax error`

## starling_04.sql:25 (different rows)

    SELECT sku, qty FROM inv WHERE sku = 'g7'

- SQLite: `[('g7', 50)]`
- Hollow: `[('g7', 2)]`
