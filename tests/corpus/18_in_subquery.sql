-- Hand-written (Ada, 24 Nov). IN (SELECT ...): NULLs, affinity, nesting, correlation, in UPDATE and DELETE.
CREATE TABLE p (id INTEGER PRIMARY KEY, name TEXT, cat TEXT, price INTEGER)
INSERT INTO p VALUES (1, 'nail', 'hw', 2), (2, 'screw', 'hw', 3), (3, 'saw', 'tool', 25), (4, 'drill', 'tool', 90), (5, 'glue', NULL, 4), (6, 'tape', 'misc', NULL)
CREATE TABLE o (id INTEGER PRIMARY KEY, pid INTEGER, qty INTEGER, note TEXT)
INSERT INTO o VALUES (1, 1, 100, '1'), (2, 1, 50, '3'), (3, 3, 1, 'x'), (4, 4, 2, NULL), (5, 9, 7, '4'), (6, NULL, 1, '2.0')
CREATE TABLE z (v INTEGER)
SELECT id FROM p WHERE id IN (SELECT pid FROM o WHERE qty = 1) LIMIT 2
SELECT id FROM p WHERE id IN (SELECT pid FROM o) ORDER BY id
SELECT id FROM p WHERE id IN (SELECT pid FROM o WHERE qty > 5) ORDER BY id DESC
SELECT id FROM p WHERE id NOT IN (SELECT pid FROM o) ORDER BY id
SELECT id FROM p WHERE id NOT IN (SELECT pid FROM o WHERE pid IS NOT NULL) ORDER BY id
SELECT id, id IN (SELECT pid FROM o) FROM p ORDER BY id
SELECT id, id NOT IN (SELECT pid FROM o) FROM p ORDER BY id
SELECT id, id IN (SELECT pid FROM o WHERE pid IS NOT NULL) FROM p ORDER BY id
-- an empty subquery: IN is false and NOT IN is true, even for NULL
SELECT id FROM p WHERE id IN (SELECT v FROM z) ORDER BY id
SELECT id FROM p WHERE id NOT IN (SELECT v FROM z) ORDER BY id
SELECT NULL IN (SELECT v FROM z), NULL NOT IN (SELECT v FROM z)
SELECT price IN (SELECT v FROM z), price NOT IN (SELECT v FROM z) FROM p WHERE id = 6
SELECT NULL IN (SELECT pid FROM o), 1 IN (SELECT pid FROM o), 2 IN (SELECT pid FROM o)
SELECT id FROM p WHERE price IN (SELECT price FROM p WHERE cat = 'hw') ORDER BY id
SELECT id FROM p WHERE price IN (SELECT price FROM p) ORDER BY id
SELECT id FROM p WHERE cat IN (SELECT cat FROM p WHERE price > 20) ORDER BY id
SELECT id FROM p WHERE cat NOT IN (SELECT cat FROM p WHERE price > 20) ORDER BY id
SELECT name FROM p WHERE name IN (SELECT name FROM p WHERE id < 3) ORDER BY name
-- constants and expressions on both sides
SELECT 3 IN (SELECT 3), 3 IN (SELECT 4), 3 NOT IN (SELECT 4), 3 IN (SELECT NULL)
SELECT 'a' IN (SELECT 'a'), 'a' IN (SELECT 'A'), 1 IN (SELECT 1.0), 1 IN (SELECT '1')
SELECT id FROM p WHERE id + 1 IN (SELECT pid FROM o) ORDER BY id
SELECT id FROM p WHERE id IN (SELECT pid + 1 FROM o) ORDER BY id
SELECT id FROM p WHERE id IN (SELECT max(pid) FROM o)
SELECT id FROM p WHERE id IN (SELECT count(*) FROM o)
SELECT id FROM p WHERE id IN (SELECT pid FROM o GROUP BY pid HAVING count(*) > 1)
SELECT id FROM p WHERE id IN (SELECT DISTINCT pid FROM o ORDER BY pid LIMIT 2) ORDER BY id
SELECT id FROM p WHERE id IN (SELECT pid FROM o ORDER BY qty DESC, id LIMIT 1)
-- affinity: an integer column against a text column of the subquery
SELECT id FROM p WHERE id IN (SELECT note FROM o) ORDER BY id
SELECT id FROM o WHERE note IN (SELECT id FROM p) ORDER BY id
SELECT id FROM p WHERE price IN (SELECT qty FROM o) ORDER BY id
-- combined with the rest of WHERE
SELECT id FROM p WHERE id IN (SELECT pid FROM o) AND price > 10 ORDER BY id
SELECT id FROM p WHERE id IN (SELECT pid FROM o) OR cat IS NULL ORDER BY id
SELECT id FROM p WHERE NOT (id IN (SELECT pid FROM o)) ORDER BY id
SELECT id FROM p WHERE id IN (SELECT pid FROM o) AND id NOT IN (SELECT pid FROM o WHERE qty > 60) ORDER BY id
SELECT id FROM p WHERE id IN (1, 2, 3) AND id IN (SELECT pid FROM o) ORDER BY id
SELECT CASE WHEN id IN (SELECT pid FROM o) THEN 'sold' ELSE 'never' END FROM p ORDER BY id
SELECT cat, count(*) FROM p WHERE id IN (SELECT pid FROM o) GROUP BY cat ORDER BY cat
SELECT cat FROM p GROUP BY cat HAVING max(id) IN (SELECT pid FROM o) ORDER BY cat
SELECT count(*) FROM p WHERE id IN (SELECT pid FROM o)
-- nested
SELECT id FROM p WHERE id IN (SELECT pid FROM o WHERE pid IN (SELECT id FROM p WHERE cat = 'tool')) ORDER BY id
SELECT id FROM p WHERE id IN (SELECT pid FROM o WHERE qty IN (SELECT max(qty) FROM o))
SELECT id FROM p WHERE id NOT IN (SELECT pid FROM o WHERE pid NOT IN (SELECT id FROM p WHERE cat = 'hw')) ORDER BY id
-- correlated: the subquery reads the row around it
SELECT id FROM p WHERE id IN (SELECT pid FROM o WHERE o.qty > p.price) ORDER BY id
SELECT id FROM p WHERE price IN (SELECT qty FROM o WHERE o.pid = p.id) ORDER BY id
SELECT id FROM p WHERE 1 IN (SELECT 1 FROM o WHERE o.pid = p.id) ORDER BY id
SELECT a.id FROM p a WHERE a.cat IN (SELECT b.cat FROM p b WHERE b.id <> a.id) ORDER BY a.id
SELECT id FROM p WHERE id IN (SELECT pid FROM o WHERE qty > price) ORDER BY id
-- in a join
SELECT p.id, o.id FROM p JOIN o ON o.pid = p.id WHERE p.id IN (SELECT pid FROM o WHERE qty >= 50) ORDER BY o.id
SELECT a.id, b.id FROM p a JOIN p b ON a.id = b.id WHERE a.id IN (SELECT pid FROM o) ORDER BY a.id
-- what SQLite refuses
SELECT id FROM p WHERE id IN (SELECT pid, qty FROM o)
SELECT id FROM p WHERE id IN (SELECT * FROM o)
SELECT id FROM p WHERE id IN (SELECT nothere FROM o)
SELECT id FROM p WHERE id IN (SELECT pid FROM nothere)
SELECT id FROM p WHERE id IN (SELECT pid FROM o
SELECT id FROM p WHERE id IN SELECT pid FROM o
SELECT id FROM p WHERE id IN (SELECT)
-- in UPDATE and DELETE
UPDATE p SET price = price + 1 WHERE id IN (SELECT pid FROM o WHERE qty >= 50)
SELECT id, price FROM p ORDER BY id
UPDATE p SET cat = 'sold' WHERE id IN (SELECT pid FROM o)
SELECT id, cat FROM p ORDER BY id
UPDATE p SET cat = 'big' WHERE id IN (SELECT pid FROM o WHERE o.qty > p.price)
SELECT id, cat FROM p ORDER BY id
DELETE FROM o WHERE pid NOT IN (SELECT id FROM p)
SELECT id FROM o ORDER BY id
DELETE FROM p WHERE id IN (SELECT pid FROM o WHERE qty = 1)
SELECT id FROM p ORDER BY id
DELETE FROM p WHERE id NOT IN (SELECT pid FROM o)
SELECT id FROM p ORDER BY id
INSERT INTO z SELECT id FROM p WHERE id IN (SELECT pid FROM o)
SELECT v FROM z ORDER BY v
DELETE FROM z WHERE v IN (SELECT v FROM z)
SELECT count(*) FROM z
