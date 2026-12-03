-- Hand-written (Ada, 24 Nov). ALTER TABLE: ADD COLUMN, RENAME TO, RENAME COLUMN. The Nobody Times found it missing.
CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT, n INTEGER)
INSERT INTO t VALUES (1, 'one', 10), (2, 'two', 20), (3, 'three', NULL)
ALTER TABLE t ADD COLUMN extra TEXT
SELECT * FROM t ORDER BY id
SELECT id, extra FROM t WHERE extra IS NULL ORDER BY id
SELECT count(extra), count(*) FROM t
INSERT INTO t VALUES (4, 'four', 40, 'x')
INSERT INTO t (id, name) VALUES (5, 'five')
INSERT INTO t VALUES (6, 'six', 60)
SELECT id, extra FROM t ORDER BY id
UPDATE t SET extra = 'set' WHERE id = 1
SELECT id, name, extra FROM t WHERE extra IS NOT NULL ORDER BY id
ALTER TABLE t ADD COLUMN score INTEGER DEFAULT 7
SELECT id, score FROM t ORDER BY id
SELECT sum(score), typeof(score) FROM t GROUP BY typeof(score)
INSERT INTO t (id, name) VALUES (7, 'seven')
INSERT INTO t (id, name, score) VALUES (8, 'eight', NULL)
SELECT id, score FROM t WHERE id >= 7 ORDER BY id
ALTER TABLE t ADD label TEXT NOT NULL DEFAULT 'none'
SELECT id, label FROM t ORDER BY id
INSERT INTO t (id, label) VALUES (9, NULL)
ALTER TABLE t ADD COLUMN ratio REAL DEFAULT 1
SELECT ratio, typeof(ratio) FROM t WHERE id = 1
ALTER TABLE t ADD COLUMN code TEXT DEFAULT 12
SELECT code, typeof(code) FROM t WHERE id = 2
ALTER TABLE t ADD COLUMN neg INTEGER DEFAULT -3
SELECT neg FROM t WHERE id = 3
ALTER TABLE t ADD COLUMN untyped
SELECT untyped, typeof(untyped) FROM t WHERE id = 1
SELECT * FROM t WHERE id = 1
-- what SQLite refuses, Hollow must refuse
ALTER TABLE t ADD COLUMN name TEXT
ALTER TABLE t ADD COLUMN NAME INTEGER
ALTER TABLE t ADD COLUMN pk INTEGER PRIMARY KEY
ALTER TABLE t ADD COLUMN u TEXT UNIQUE
ALTER TABLE t ADD COLUMN must TEXT NOT NULL
ALTER TABLE t ADD COLUMN must2 TEXT NOT NULL DEFAULT NULL
ALTER TABLE nothere ADD COLUMN a TEXT
ALTER TABLE t ADD COLUMN
ALTER TABLE t
ALTER t ADD COLUMN z TEXT
SELECT count(*) FROM t
-- on an empty table NOT NULL without a default is still refused
CREATE TABLE e (a INTEGER)
ALTER TABLE e ADD COLUMN b TEXT NOT NULL
ALTER TABLE e ADD COLUMN c TEXT NOT NULL DEFAULT ''
INSERT INTO e (a) VALUES (1)
SELECT a, c, length(c) FROM e
-- RENAME TO
ALTER TABLE t RENAME TO items
SELECT count(*) FROM items
SELECT count(*) FROM t
SELECT items.id, items.name FROM items WHERE items.id < 3 ORDER BY items.id
INSERT INTO items (id, name) VALUES (10, 'ten')
SELECT id, score, label FROM items WHERE id = 10
ALTER TABLE items RENAME TO e
ALTER TABLE items RENAME TO items
ALTER TABLE nothere RENAME TO other
ALTER TABLE items RENAME other
CREATE TABLE t (z INTEGER)
INSERT INTO t VALUES (1)
SELECT * FROM t
SELECT i.id FROM items i JOIN t ON t.z = i.id
ALTER TABLE e RENAME TO E2
SELECT a FROM e2
-- RENAME COLUMN
ALTER TABLE items RENAME COLUMN name TO title
SELECT id, title FROM items WHERE id <= 2 ORDER BY id
SELECT name FROM items
ALTER TABLE items RENAME n TO amount
SELECT id, amount FROM items WHERE amount > 15 ORDER BY id
UPDATE items SET amount = amount + 1 WHERE title = 'one'
SELECT amount FROM items WHERE id = 1
ALTER TABLE items RENAME COLUMN title TO amount
ALTER TABLE items RENAME COLUMN nothere TO x
ALTER TABLE items RENAME COLUMN title x
ALTER TABLE items RENAME COLUMN TITLE TO Title
SELECT title FROM items WHERE id = 2
ALTER TABLE items RENAME COLUMN id TO key
INSERT INTO items (title) VALUES ('auto')
SELECT key, title FROM items WHERE title = 'auto'
INSERT INTO items (key, title) VALUES (1, 'dup')
DROP TABLE items
SELECT * FROM items
ALTER TABLE items ADD COLUMN late TEXT
