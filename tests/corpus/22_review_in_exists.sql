-- Hand-written by Dmitri, 24 Nov, reviewing IN (SELECT) and EXISTS shipped today. Not by the author of the code.
CREATE TABLE c (id INTEGER PRIMARY KEY, name TEXT, city TEXT)
CREATE TABLE o (id INTEGER PRIMARY KEY, cid INTEGER, amount REAL, tag TEXT)
CREATE TABLE e (v INTEGER)
INSERT INTO c VALUES (1, 'ann', 'oslo'), (2, 'bob', 'rome'), (3, 'cat', NULL), (4, 'dan', 'oslo'), (5, NULL, 'riga')
INSERT INTO o VALUES (1, 1, 10.0, 'a'), (2, 1, 25.5, 'b'), (3, 2, 7.0, 'a'), (4, NULL, 99.0, 'c'), (5, 9, 1.0, '2'), (6, 4, 25.5, NULL)
-- three-valued logic: a NULL in the list changes NOT IN, an empty list does not
SELECT id FROM c WHERE id IN (SELECT cid FROM o) ORDER BY id
SELECT id FROM c WHERE id NOT IN (SELECT cid FROM o) ORDER BY id
SELECT id FROM c WHERE id NOT IN (SELECT cid FROM o WHERE cid IS NOT NULL) ORDER BY id
SELECT id, id IN (SELECT cid FROM o), id NOT IN (SELECT cid FROM o) FROM c ORDER BY id
SELECT NULL IN (SELECT v FROM e), NULL NOT IN (SELECT v FROM e), 1 IN (SELECT v FROM e), 1 NOT IN (SELECT v FROM e)
SELECT NULL IN (SELECT cid FROM o), 3 IN (SELECT cid FROM o), 3 NOT IN (SELECT cid FROM o), 1 IN (SELECT cid FROM o)
SELECT id FROM c WHERE city IN (SELECT city FROM c WHERE id = 3) ORDER BY id
SELECT id FROM c WHERE city NOT IN (SELECT city FROM c WHERE id = 3) ORDER BY id
SELECT id FROM c WHERE NOT (id IN (SELECT cid FROM o)) ORDER BY id
SELECT count(*) FROM c WHERE (id IN (SELECT cid FROM o)) IS NULL
-- shape of the subquery
SELECT id FROM c WHERE id IN (SELECT cid, id FROM o)
SELECT id FROM c WHERE id IN (SELECT * FROM o)
SELECT id FROM c WHERE id IN (SELECT * FROM e)
SELECT id FROM c WHERE id IN (SELECT cid FROM o ORDER BY amount DESC LIMIT 2) ORDER BY id
SELECT id FROM c WHERE id IN (SELECT DISTINCT cid FROM o WHERE amount > 8) ORDER BY id
SELECT id FROM c WHERE id IN (SELECT cid FROM o GROUP BY cid HAVING count(*) > 1)
SELECT id FROM c WHERE id IN (SELECT max(cid) FROM o)
SELECT id FROM c WHERE id IN (SELECT cid + 1 FROM o WHERE tag = 'a') ORDER BY id
SELECT id FROM c WHERE id IN (SELECT o.cid FROM o JOIN c ON c.id = o.cid WHERE c.city = 'oslo') ORDER BY id
SELECT id FROM c WHERE id IN (SELECT nope FROM o)
SELECT id FROM c WHERE id IN (SELECT cid FROM nope)
SELECT id FROM c WHERE id IN o
SELECT id FROM c WHERE id IN e
-- affinity across the IN
SELECT id FROM o WHERE tag IN (SELECT id FROM c) ORDER BY id
SELECT id FROM c WHERE id IN (SELECT tag FROM o) ORDER BY id
SELECT id FROM o WHERE amount IN (SELECT id + 6 FROM c) ORDER BY id
SELECT '1' IN (SELECT id FROM c), 1 IN (SELECT '1'), 1.0 IN (SELECT id FROM c), 'ANN' IN (SELECT name FROM c)
-- inner names hide outer names; an unknown inner name looks outside
SELECT id FROM c WHERE id IN (SELECT id FROM o WHERE amount > 20) ORDER BY id
SELECT id FROM c WHERE EXISTS (SELECT 1 FROM o WHERE cid = c.id AND id > 1) ORDER BY id
SELECT id FROM c WHERE EXISTS (SELECT 1 FROM o WHERE cid = name) ORDER BY id
SELECT name FROM c WHERE id IN (SELECT cid FROM o WHERE o.amount > c.id * 10) ORDER BY name
SELECT c.id FROM c WHERE c.id IN (SELECT c.id FROM o) ORDER BY c.id
SELECT x.id FROM c AS x WHERE EXISTS (SELECT 1 FROM c AS y WHERE y.city = x.city AND y.id <> x.id) ORDER BY x.id
-- EXISTS is about rows, not values
SELECT EXISTS (SELECT NULL), EXISTS (SELECT 1 FROM e), EXISTS (SELECT count(*) FROM e), EXISTS (SELECT 1 FROM c LIMIT 0)
SELECT NOT EXISTS (SELECT 1 FROM e), EXISTS (SELECT v FROM e WHERE v IS NULL), typeof(EXISTS (SELECT 1))
SELECT EXISTS (SELECT max(v) FROM e), EXISTS (SELECT max(v) FROM e GROUP BY v), EXISTS (SELECT 1 WHERE 0)
SELECT id, EXISTS (SELECT 1 FROM o WHERE o.cid = c.id) FROM c ORDER BY id
SELECT id, CASE WHEN EXISTS (SELECT 1 FROM o WHERE o.cid = c.id AND o.amount > 20) THEN 'big' ELSE 'small' END FROM c ORDER BY id
SELECT id FROM c WHERE NOT EXISTS (SELECT 1 FROM o WHERE o.cid = c.id) ORDER BY id
SELECT id FROM c WHERE EXISTS (SELECT 1 FROM o WHERE o.cid = c.id) AND NOT EXISTS (SELECT 1 FROM o WHERE o.cid = c.id AND o.tag = 'b') ORDER BY id
SELECT id FROM c WHERE EXISTS (SELECT 1 FROM o WHERE o.cid = c.id AND EXISTS (SELECT 1 FROM c AS c2 WHERE c2.city = c.city AND c2.id > o.id)) ORDER BY id
SELECT id FROM c WHERE EXISTS (SELECT * FROM nope)
SELECT id FROM c WHERE EXISTS (SELECT nope FROM o)
SELECT EXISTS (SELECT 1, 2), EXISTS (SELECT * FROM o WHERE id = 6)
-- everywhere an expression goes
SELECT city, count(*) FROM c GROUP BY city HAVING city IN (SELECT city FROM c WHERE id = 1) ORDER BY city
SELECT city, count(*) FROM c GROUP BY city HAVING EXISTS (SELECT 1 FROM o WHERE o.cid = max(c.id)) ORDER BY city
SELECT id FROM c ORDER BY id IN (SELECT cid FROM o WHERE cid IS NOT NULL) DESC, id DESC
SELECT id FROM c ORDER BY EXISTS (SELECT 1 FROM o WHERE o.cid = c.id), id
SELECT c.id, o.id FROM c JOIN o ON o.cid = c.id AND o.id IN (SELECT max(id) FROM o GROUP BY cid) ORDER BY c.id
SELECT c.id, o.id FROM c LEFT JOIN o ON o.cid = c.id AND EXISTS (SELECT 1 FROM e) ORDER BY c.id
SELECT sum(id IN (SELECT cid FROM o WHERE cid IS NOT NULL)), count(*) FROM c
SELECT id, (SELECT count(*) FROM o WHERE o.cid = c.id), (SELECT amount FROM o WHERE o.cid = c.id ORDER BY amount DESC) FROM c ORDER BY id
SELECT id FROM c WHERE (SELECT sum(amount) FROM o WHERE o.cid = c.id) > 20 ORDER BY id
SELECT id FROM c WHERE id = (SELECT cid FROM o WHERE tag = 'zzz')
SELECT (SELECT 1, 2)
SELECT id FROM c WHERE id IN (SELECT cid FROM o WHERE cid IN (SELECT id FROM c WHERE city IN (SELECT city FROM c WHERE name = 'dan'))) ORDER BY id
-- writes that read
INSERT INTO e SELECT id FROM c WHERE NOT EXISTS (SELECT 1 FROM o WHERE o.cid = c.id)
SELECT v FROM e ORDER BY v
UPDATE o SET tag = 'vip' WHERE cid IN (SELECT id FROM c WHERE city = 'oslo')
UPDATE o SET amount = (SELECT count(*) FROM c WHERE c.city = 'oslo') WHERE NOT EXISTS (SELECT 1 FROM c WHERE c.id = o.cid)
SELECT id, amount, tag FROM o ORDER BY id
DELETE FROM c WHERE NOT EXISTS (SELECT 1 FROM o WHERE o.cid = c.id)
DELETE FROM o WHERE id IN (SELECT id FROM o WHERE amount < 10)
DELETE FROM e WHERE v IN (SELECT v FROM e)
SELECT (SELECT count(*) FROM c), (SELECT count(*) FROM o), (SELECT count(*) FROM e)
UPDATE c SET name = (SELECT tag FROM o WHERE o.cid = c.id ORDER BY o.id LIMIT 1) WHERE id IN (SELECT cid FROM o)
SELECT id, name FROM c ORDER BY id
