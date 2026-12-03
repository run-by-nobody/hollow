-- Hand-written by Dmitri, 24 Nov, reviewing ALTER TABLE shipped today. Not by the author of the code.
CREATE TABLE p (id INTEGER PRIMARY KEY, name TEXT)
INSERT INTO p VALUES (1, 'ann'), (2, 'bob'), (3, NULL)
-- defaults seen by the rows that were already there
ALTER TABLE p ADD COLUMN age INTEGER DEFAULT 18
ALTER TABLE p ADD COLUMN note TEXT DEFAULT 'none'
ALTER TABLE p ADD COLUMN ratio REAL DEFAULT -1.5
ALTER TABLE p ADD COLUMN free
ALTER TABLE p ADD w NUMERIC DEFAULT '7'
SELECT * FROM p ORDER BY id
SELECT typeof(age), typeof(note), typeof(ratio), typeof(free), typeof(w) FROM p WHERE id = 1
SELECT sum(age), count(free), count(note), min(ratio) FROM p
-- the new column has the affinity it declares
INSERT INTO p (id, name, age, ratio, w) VALUES (4, 'dan', '41', '2', '8.0')
SELECT typeof(age), typeof(ratio), typeof(w), age, ratio, w FROM p WHERE id = 4
INSERT INTO p VALUES (5, 'eve', 30, 'n', 1.0, 'f', 3)
INSERT INTO p VALUES (6, 'fay')
INSERT INTO p (id) VALUES (7)
SELECT id, age, note, ratio, free, w FROM p WHERE id >= 5 ORDER BY id
UPDATE p SET age = age + 1 WHERE note = 'none'
SELECT id, age FROM p ORDER BY age DESC, id
SELECT age, count(*) FROM p GROUP BY age ORDER BY age
-- what SQLite refuses to add
ALTER TABLE p ADD COLUMN must INTEGER NOT NULL
ALTER TABLE p ADD COLUMN must INTEGER NOT NULL DEFAULT 0
ALTER TABLE p ADD COLUMN uq TEXT UNIQUE
ALTER TABLE p ADD COLUMN AGE TEXT
ALTER TABLE p ADD COLUMN "name" TEXT
ALTER TABLE p ADD COLUMN nn INTEGER NOT NULL DEFAULT NULL
ALTER TABLE p ADD COLUMN ex INTEGER DEFAULT (2 + 3)
SELECT must, ex FROM p WHERE id <= 2 ORDER BY id
INSERT INTO p (id, must) VALUES (8, NULL)
ALTER TABLE nope ADD COLUMN x
-- rename a column: every later statement uses the new name, in any letter case
ALTER TABLE p RENAME COLUMN name TO label
SELECT label FROM p WHERE id = 1
SELECT name FROM p WHERE id = 1
SELECT p.label, P.LABEL FROM p WHERE Label = 'bob'
ALTER TABLE p RENAME COLUMN LABEL TO Title
SELECT title FROM p WHERE id = 2
ALTER TABLE p RENAME COLUMN title TO age
ALTER TABLE p RENAME COLUMN nope TO other
ALTER TABLE p RENAME COLUMN id TO pk
INSERT INTO p (pk, title) VALUES (2, 'dup')
INSERT INTO p (title) VALUES ('auto')
SELECT pk FROM p WHERE title = 'auto'
ALTER TABLE p RENAME title TO name
UPDATE p SET name = upper(name) WHERE pk = 1
SELECT name FROM p WHERE pk = 1
-- a UNIQUE column stays UNIQUE under its new name
CREATE TABLE u (a TEXT UNIQUE, b INTEGER NOT NULL)
INSERT INTO u VALUES ('k', 1)
ALTER TABLE u RENAME COLUMN a TO code
ALTER TABLE u RENAME COLUMN b TO qty
INSERT INTO u VALUES ('k', 2)
INSERT INTO u (code) VALUES ('m')
INSERT INTO u (code, qty) VALUES ('m', 2)
SELECT code, qty FROM u ORDER BY code
-- rename a table
ALTER TABLE u RENAME TO stock
INSERT INTO stock VALUES ('k', 3)
INSERT INTO u VALUES ('z', 1)
SELECT count(*) FROM stock
ALTER TABLE stock RENAME TO p
ALTER TABLE stock RENAME TO STOCK
SELECT count(*) FROM stock
ALTER TABLE stock RENAME TO "big stock"
SELECT code FROM "big stock" ORDER BY code
CREATE TABLE u (z INTEGER)
SELECT count(*) FROM u
-- drop a column: SQLite 3.35 and later
ALTER TABLE p DROP COLUMN free
SELECT * FROM p WHERE pk = 1
ALTER TABLE p DROP COLUMN pk
ALTER TABLE p DROP COLUMN nope
ALTER TABLE p DROP note
SELECT note FROM p
