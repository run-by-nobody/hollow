-- Hand-written by Cleo, 24 Nov. Subqueries in FROM: names, stars, joins, nesting, aggregates, affinity, errors.
CREATE TABLE p (id INTEGER PRIMARY KEY, name TEXT, cat TEXT, price INTEGER)
INSERT INTO p VALUES (1, 'nail', 'hw', 2), (2, 'screw', 'hw', 3), (3, 'saw', 'tool', 25), (4, 'drill', 'tool', 90), (5, 'glue', NULL, 4), (6, 'tape', 'misc', NULL)
CREATE TABLE o (id INTEGER PRIMARY KEY, pid INTEGER, qty INTEGER, note TEXT)
INSERT INTO o VALUES (1, 1, 100, '1'), (2, 1, 50, '2'), (3, 3, 1, 'x'), (4, 4, 2, '4'), (5, 9, 7, NULL), (6, NULL, 1, '6')
SELECT * FROM (SELECT 1)
SELECT * FROM (SELECT 1, 2)
SELECT * FROM (SELECT 1 AS a, 'x' AS b)
SELECT a, b FROM (SELECT 1 AS a, 'x' AS b)
SELECT b, a FROM (SELECT 1 AS a, 'x' AS b) AS s
SELECT s.a, s.b FROM (SELECT 1 AS a, 'x' AS b) AS s
SELECT s.* FROM (SELECT 1 AS a, 'x' AS b) s
SELECT t.a FROM (SELECT 1 AS a) s
SELECT a FROM (SELECT 1 AS b)
SELECT * FROM (SELECT id, name FROM p) ORDER BY id DESC
SELECT name FROM (SELECT * FROM p) WHERE price > 3 ORDER BY id
SELECT name FROM (SELECT * FROM p WHERE price > 3) ORDER BY name
SELECT id FROM (SELECT * FROM p ORDER BY price DESC LIMIT 2) ORDER BY id
SELECT id FROM (SELECT id FROM p ORDER BY id LIMIT 3 OFFSET 1) ORDER BY id DESC
SELECT count(*) FROM (SELECT * FROM p)
SELECT count(*) FROM (SELECT * FROM p WHERE 0)
SELECT count(*), sum(price), max(name) FROM (SELECT * FROM p WHERE cat IS NOT NULL)
SELECT max(n), min(n), sum(n) FROM (SELECT cat, count(*) AS n FROM p GROUP BY cat)
SELECT cat, n FROM (SELECT cat, count(*) AS n FROM p GROUP BY cat) WHERE n > 1 ORDER BY cat
SELECT cat, total FROM (SELECT cat, sum(price) AS total FROM p GROUP BY cat) ORDER BY total DESC
SELECT avg(total) FROM (SELECT cat, sum(price) AS total FROM p GROUP BY cat)
SELECT s.cat, count(*) FROM (SELECT cat FROM p WHERE price < 50) s GROUP BY s.cat ORDER BY 1
SELECT "count(*)" FROM (SELECT count(*) FROM p)
SELECT "price + 1" FROM (SELECT price + 1 FROM p WHERE id = 1)
SELECT * FROM (SELECT price + 1 FROM p WHERE id = 1)
SELECT x FROM (SELECT price * 2 AS x FROM p) WHERE x > 5 ORDER BY x
SELECT x + 1 FROM (SELECT max(price) AS x FROM p)
SELECT * FROM (SELECT * FROM (SELECT id, price FROM p WHERE price IS NOT NULL) WHERE price > 2) WHERE id < 5 ORDER BY id
SELECT z FROM (SELECT y + 1 AS z FROM (SELECT x + 1 AS y FROM (SELECT 1 AS x)))
SELECT s.name, o.qty FROM (SELECT * FROM p WHERE cat = 'tool') s JOIN o ON o.pid = s.id ORDER BY o.id
SELECT s.name, o.qty FROM o JOIN (SELECT * FROM p WHERE cat = 'tool') s ON o.pid = s.id ORDER BY o.id
SELECT p.name, t.total FROM p LEFT JOIN (SELECT pid, sum(qty) AS total FROM o GROUP BY pid) t ON t.pid = p.id ORDER BY p.id
SELECT p.name, t.total FROM (SELECT pid, sum(qty) AS total FROM o GROUP BY pid) t LEFT JOIN p ON t.pid = p.id ORDER BY t.pid
SELECT x.id, y.id FROM (SELECT id FROM p WHERE id < 3) x, (SELECT id FROM p WHERE id > 4) y ORDER BY 1, 2
SELECT x.id, y.id FROM (SELECT id FROM p WHERE id < 3) x CROSS JOIN (SELECT id FROM p WHERE id > 4) y ORDER BY 1, 2
SELECT count(*) FROM (SELECT 1), (SELECT 2), (SELECT 3)
SELECT * FROM (SELECT 1 AS a), (SELECT 2 AS b)
SELECT * FROM (SELECT 1 AS a), (SELECT 2 AS a)
SELECT a FROM (SELECT 1 AS a), (SELECT 2 AS a)
SELECT x.a, y.a FROM (SELECT 1 AS a) x, (SELECT 2 AS a) y
SELECT * FROM (SELECT 1 AS a) x, (SELECT 2 AS a) x
SELECT a.id, b.id FROM (SELECT id FROM p) a JOIN (SELECT id FROM p) b ON a.id = b.id + 4 ORDER BY 1
SELECT id FROM (SELECT id, id FROM p) ORDER BY 1 LIMIT 2
SELECT * FROM (SELECT id, id FROM p) ORDER BY 1 LIMIT 2
SELECT * FROM (SELECT p.id, o.id FROM p JOIN o ON o.pid = p.id) ORDER BY 2
SELECT * FROM (SELECT * FROM p JOIN o ON o.pid = p.id) ORDER BY qty LIMIT 1
SELECT name FROM (SELECT * FROM p JOIN o ON o.pid = p.id) ORDER BY qty LIMIT 1
SELECT DISTINCT cat FROM (SELECT cat FROM p UNION ALL SELECT cat FROM p) ORDER BY cat
SELECT cat FROM (SELECT DISTINCT cat FROM p) ORDER BY cat DESC
SELECT * FROM (SELECT DISTINCT cat FROM p) WHERE cat IS NULL
SELECT id FROM (SELECT * FROM o) WHERE pid = '1' ORDER BY id
SELECT id FROM (SELECT * FROM o) WHERE note = 1 ORDER BY id
SELECT id FROM (SELECT id, pid AS k FROM o) WHERE k = '1' ORDER BY id
SELECT id FROM (SELECT id, pid + 0 AS k FROM o) WHERE k = '1' ORDER BY id
SELECT id FROM (SELECT id, note AS k FROM o) WHERE k = 4 ORDER BY id
SELECT id FROM (SELECT id, note || '' AS k FROM o) WHERE k = 4 ORDER BY id
SELECT id FROM (SELECT id, note FROM o UNION ALL SELECT id, note FROM o) WHERE note = 2
SELECT typeof(k) FROM (SELECT '5' AS k)
SELECT k + 1, typeof(k + 1) FROM (SELECT '5' AS k)
SELECT name FROM p WHERE id IN (SELECT pid FROM (SELECT pid, sum(qty) AS s FROM o GROUP BY pid) WHERE s > 5) ORDER BY id
SELECT name, (SELECT total FROM (SELECT pid, sum(qty) AS total FROM o GROUP BY pid) t WHERE t.pid = p.id) FROM p ORDER BY id
SELECT name, (SELECT count(*) FROM (SELECT * FROM o WHERE o.pid = p.id)) FROM p ORDER BY id
SELECT name FROM p WHERE EXISTS (SELECT 1 FROM (SELECT pid FROM o WHERE qty > 10) x WHERE x.pid = p.id) ORDER BY id
SELECT s.id, s.id2 FROM p, (SELECT id AS id2, id FROM o WHERE id = 1) s WHERE p.id = 1
SELECT p.id, s.pid FROM p, (SELECT pid FROM o WHERE o.pid = p.id) s
SELECT * FROM (SELECT * FROM nope)
SELECT * FROM (SELECT zz FROM p)
SELECT * FROM ()
SELECT * FROM (SELECT 1
SELECT * FROM (p)
SELECT * FROM (SELECT 1) AS
SELECT * FROM (SELECT 1) s t
SELECT s.rowid FROM (SELECT 1 AS a) s
SELECT * FROM (SELECT 1 AS a) WHERE a = 1
SELECT * FROM (SELECT 1 AS a) WHERE a = 2
SELECT * FROM (SELECT NULL AS a) WHERE a IS NULL
SELECT a FROM (SELECT 1 AS a UNION SELECT 2 UNION SELECT 3) ORDER BY a DESC LIMIT 2
SELECT sum(a) FROM (SELECT 1 AS a UNION ALL SELECT 2 UNION ALL SELECT 3)
SELECT a, count(*) FROM (SELECT 1 AS a UNION ALL SELECT 1 UNION ALL SELECT 2) GROUP BY a ORDER BY a
CREATE TABLE top2 (id INTEGER, price INTEGER)
INSERT INTO top2 SELECT id, price FROM (SELECT * FROM p WHERE price IS NOT NULL ORDER BY price DESC LIMIT 2)
SELECT * FROM top2 ORDER BY id
UPDATE p SET price = 0 WHERE id IN (SELECT id FROM (SELECT id FROM top2))
SELECT id, price FROM p ORDER BY id
DELETE FROM p WHERE id IN (SELECT id FROM (SELECT id, count(*) AS c FROM p GROUP BY cat) WHERE c > 1)
SELECT id FROM p ORDER BY id
