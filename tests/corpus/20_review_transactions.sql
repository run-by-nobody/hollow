-- Hand-written by Dmitri, 24 Nov, reviewing the transactions shipped today. Not by the author of the code.
-- What a ROLLBACK must undo: rows, schema, key caches. And what a failed statement must not leave behind.
CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT UNIQUE, n INTEGER NOT NULL DEFAULT 0)
INSERT INTO t VALUES (1, 'a', 10), (2, 'b', 20), (3, 'c', 30)
-- a statement that fails half way leaves nothing, in or out of a transaction
INSERT INTO t VALUES (10, 'x', 1), (11, 'a', 2)
SELECT id FROM t ORDER BY id
INSERT INTO t (id, name) VALUES (12, 'y'), (2, 'z')
SELECT count(*) FROM t
UPDATE t SET name = 'same'
SELECT name FROM t ORDER BY id
UPDATE t SET n = NULL WHERE id >= 2
SELECT id, n FROM t ORDER BY id
BEGIN
INSERT INTO t VALUES (4, 'd', 40)
INSERT INTO t VALUES (5, 'e', 50), (6, 'd', 60)
SELECT id FROM t ORDER BY id
COMMIT
SELECT id FROM t ORDER BY id
-- the unique-key cache must forget what a rollback undid, and remember what it restored
BEGIN
INSERT INTO t VALUES (7, 'g', 70)
DELETE FROM t WHERE id = 1
UPDATE t SET name = 'bb' WHERE id = 2
ROLLBACK
INSERT INTO t VALUES (7, 'g', 70)
INSERT INTO t VALUES (1, 'q', 0)
INSERT INTO t VALUES (8, 'a', 0)
INSERT INTO t VALUES (9, 'b', 0)
INSERT INTO t VALUES (9, 'bb', 0)
SELECT id, name FROM t ORDER BY id
-- rowid after a rollback: highest + 1 of what is left
BEGIN
INSERT INTO t (name) VALUES ('tmp1'), ('tmp2')
SELECT max(id) FROM t
ROLLBACK
INSERT INTO t (name) VALUES ('after')
SELECT id FROM t WHERE name = 'after'
-- schema changes inside a transaction
BEGIN
CREATE TABLE made (x INTEGER)
INSERT INTO made VALUES (1), (2)
SELECT count(*) FROM made
ROLLBACK
SELECT count(*) FROM made
CREATE TABLE made (x TEXT, y TEXT)
INSERT INTO made VALUES ('p', 'q')
BEGIN
DROP TABLE made
SELECT * FROM made
ROLLBACK
SELECT x, y FROM made
BEGIN
ALTER TABLE made ADD COLUMN z INTEGER DEFAULT 5
SELECT x, y, z FROM made
ROLLBACK
SELECT * FROM made
SELECT z FROM made
BEGIN
ALTER TABLE made RENAME TO renamed
ALTER TABLE renamed RENAME COLUMN x TO xx
SELECT xx FROM renamed
ROLLBACK
SELECT x FROM made
SELECT xx FROM renamed
BEGIN
DELETE FROM t
DROP TABLE t
ROLLBACK
SELECT count(*), sum(n) FROM t
-- spellings of the same three statements
BEGIN DEFERRED
UPDATE t SET n = n + 1
ROLLBACK TRANSACTION
BEGIN IMMEDIATE TRANSACTION
UPDATE t SET n = n + 100 WHERE id = 1
COMMIT TRANSACTION
BEGIN EXCLUSIVE
UPDATE t SET n = n + 1000 WHERE id = 1
END TRANSACTION
SELECT n FROM t WHERE id = 1
begin
delete from t where id = 9
rollback
SELECT count(*) FROM t WHERE id = 9
-- an error inside a transaction does not end it
BEGIN
INSERT INTO t VALUES (20, 'twenty', 1)
INSERT INTO t VALUES (20, 'again', 1)
SELECT nope FROM t
INSERT INTO t VALUES (21, 'twentyone', 1)
COMMIT
SELECT id FROM t WHERE id >= 20 ORDER BY id
COMMIT
-- savepoints: what a SQLite user types next
BEGIN
INSERT INTO t VALUES (30, 's1', 1)
SAVEPOINT sp
INSERT INTO t VALUES (31, 's2', 1)
ROLLBACK TO sp
COMMIT
SELECT id FROM t WHERE id >= 30 ORDER BY id
SAVEPOINT outer_sp
DELETE FROM t WHERE id = 30
RELEASE outer_sp
SELECT count(*) FROM t WHERE id = 30
-- SQLite checks the key row by row: 1 -> 2 meets the old 2 and the whole statement is refused. On its own table, last, so a wrong answer here spoils nothing above.
CREATE TABLE shift (id INTEGER PRIMARY KEY, name TEXT)
INSERT INTO shift VALUES (1, 'a'), (2, 'b'), (3, 'c')
UPDATE shift SET id = id + 1
SELECT id, name FROM shift ORDER BY id
