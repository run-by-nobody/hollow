-- Hand-written. Column affinity and mixed-type comparison: where SQLite is strange, and exact.
CREATE TABLE a (id INTEGER PRIMARY KEY, i INTEGER, r REAL, t TEXT, n NUMERIC, x)
INSERT INTO a VALUES (1, '42', '42', 42, '42', '42')
INSERT INTO a VALUES (2, 3.0, 3, 3.0, 3.0, 3.0)
INSERT INTO a VALUES (3, 3.5, '3.5', 3.5, '3.50', 3.5)
INSERT INTO a VALUES (4, 'abc', 'abc', 'abc', 'abc', 'abc')
INSERT INTO a VALUES (5, ' 7 ', '1e2', 1e2, '1e2', 1e2)
INSERT INTO a VALUES (6, NULL, NULL, NULL, NULL, NULL)
SELECT id, i, typeof(i) FROM a ORDER BY id
SELECT id, r, typeof(r) FROM a ORDER BY id
SELECT id, t, typeof(t) FROM a ORDER BY id
SELECT id, n, typeof(n) FROM a ORDER BY id
SELECT id, x, typeof(x) FROM a ORDER BY id
SELECT id FROM a WHERE i = 42
SELECT id FROM a WHERE i = '42'
SELECT id FROM a WHERE t = 42
SELECT id FROM a WHERE t = '42'
SELECT id FROM a WHERE x = 42
SELECT id FROM a WHERE x = '42'
SELECT id FROM a WHERE r = 3
SELECT id FROM a WHERE r = '3'
SELECT id FROM a WHERE i = 3.0
SELECT id FROM a WHERE i > 'a'
SELECT id FROM a WHERE t > 5
SELECT id FROM a WHERE i < t
SELECT id FROM a WHERE i = r
SELECT id FROM a WHERE i IN ('42', '3')
SELECT id FROM a WHERE t IN (42, 3)
SELECT id FROM a WHERE i BETWEEN '3' AND '50'
SELECT id FROM a ORDER BY i, id
SELECT id FROM a ORDER BY t, id
SELECT id FROM a ORDER BY x, id
SELECT id FROM a ORDER BY r DESC, id
SELECT i + 1, r + 1, t + 1 FROM a ORDER BY id
SELECT i || '', r || '', t || '' FROM a ORDER BY id
SELECT sum(i), sum(r), sum(t) FROM a
SELECT min(i), max(i), min(x), max(x) FROM a
SELECT count(DISTINCT x) FROM a
SELECT DISTINCT typeof(i), typeof(r) FROM a ORDER BY 1, 2
SELECT '10' < '9', 10 < 9, '10' < 9, 10 < '9'
SELECT 1 = '1', 1 = 1.0, '1' = '1.0', 1.0 = '1.0'
SELECT CAST('42' AS INTEGER) = 42, CAST(42 AS TEXT) = '42'
SELECT 5 / 2, 5.0 / 2, 5 / 2.0, '5' / 2, 5 / '2'
SELECT typeof(5 + '2'), typeof('5' || 2), typeof(5 * 1.0), typeof('a' + 0)
SELECT 1e400, -1e400
SELECT 9223372036854775807 * 2, -9223372036854775807 - 2
SELECT 0.1 + 0.2 = 0.3, 1.0 = 1, 2 / 3 * 3, 2.0 / 3 * 3
SELECT 3 % 2.5, -3 % 2, 3 % -2, 3.9 % 2
SELECT round(2.675, 2), round(1.005, 2), round(-0.5), round(0.5)
SELECT 1000000 * 1000000, 1000000 * 1000000 * 1000000 * 10
SELECT x'41', typeof(x'41'), length(x'4142')
