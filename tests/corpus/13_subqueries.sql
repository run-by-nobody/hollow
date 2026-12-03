-- Hand-written. Subqueries: scalar, IN, EXISTS, in FROM.
CREATE TABLE p (id INTEGER PRIMARY KEY, name TEXT, cat TEXT, price INTEGER)
INSERT INTO p VALUES (1, 'nail', 'hw', 2), (2, 'screw', 'hw', 3), (3, 'saw', 'tool', 25), (4, 'drill', 'tool', 90), (5, 'glue', NULL, 4), (6, 'tape', 'misc', NULL)
CREATE TABLE o (id INTEGER PRIMARY KEY, pid INTEGER, qty INTEGER)
INSERT INTO o VALUES (1, 1, 100), (2, 1, 50), (3, 3, 1), (4, 4, 2), (5, 9, 7), (6, NULL, 1)
SELECT (SELECT 1)
SELECT (SELECT max(price) FROM p)
SELECT name FROM p WHERE price = (SELECT max(price) FROM p)
SELECT name FROM p WHERE price > (SELECT avg(price) FROM p) ORDER BY id
SELECT name FROM p WHERE id IN (SELECT pid FROM o) ORDER BY id
SELECT name FROM p WHERE id NOT IN (SELECT pid FROM o) ORDER BY id
SELECT name FROM p WHERE id NOT IN (SELECT pid FROM o WHERE pid IS NOT NULL) ORDER BY id
SELECT name FROM p WHERE EXISTS (SELECT 1 FROM o WHERE o.pid = p.id) ORDER BY id
SELECT name FROM p WHERE NOT EXISTS (SELECT 1 FROM o WHERE o.pid = p.id) ORDER BY id
SELECT name, (SELECT sum(qty) FROM o WHERE o.pid = p.id) FROM p ORDER BY id
SELECT name, (SELECT count(*) FROM o WHERE o.pid = p.id) FROM p ORDER BY id
SELECT name FROM p WHERE (SELECT count(*) FROM o WHERE o.pid = p.id) > 1
SELECT s.cat, s.n FROM (SELECT cat, count(*) AS n FROM p GROUP BY cat) s ORDER BY s.cat
SELECT max(n) FROM (SELECT cat, count(*) AS n FROM p GROUP BY cat)
SELECT * FROM (SELECT id, name FROM p WHERE price < 10) ORDER BY id
SELECT x.name, o.qty FROM (SELECT * FROM p WHERE cat = 'hw') x JOIN o ON o.pid = x.id ORDER BY o.id
SELECT (SELECT name FROM p WHERE id = 99)
SELECT (SELECT name FROM p ORDER BY id LIMIT 1)
SELECT name FROM p WHERE price IN (SELECT price FROM p WHERE cat = 'hw') ORDER BY id
SELECT name FROM p WHERE cat = (SELECT cat FROM p WHERE id = 5)
SELECT EXISTS (SELECT 1 FROM p WHERE price > 50), EXISTS (SELECT 1 FROM p WHERE price > 500)
SELECT id FROM o WHERE pid IN (SELECT id FROM p WHERE price > (SELECT min(price) FROM p)) ORDER BY id
SELECT cat, sum(price) FROM p GROUP BY cat HAVING sum(price) > (SELECT avg(price) FROM p) ORDER BY cat
SELECT name FROM p p1 WHERE price = (SELECT max(price) FROM p p2 WHERE p2.cat = p1.cat) ORDER BY id
UPDATE p SET price = (SELECT max(price) FROM p) WHERE price IS NULL
SELECT id, price FROM p ORDER BY id
DELETE FROM o WHERE pid NOT IN (SELECT id FROM p)
SELECT id FROM o ORDER BY id
INSERT INTO o (pid, qty) SELECT id, 1 FROM p WHERE cat = 'tool'
SELECT pid, qty FROM o ORDER BY id
