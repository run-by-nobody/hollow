-- Hand-written by Dmitri, 2 Dec. Things that are easy in memory and hard in a file: defaults written as
-- expressions, rows bigger than a page, and a refused change in the middle of a transaction.
-- Worth most under python tests/scoreboard.py --disk and --reopen.
CREATE TABLE c (id INTEGER PRIMARY KEY, a INTEGER DEFAULT -3, b REAL DEFAULT +2.5, t TEXT DEFAULT ('x'), n NUMERIC DEFAULT -0.5, z DEFAULT NULL)
INSERT INTO c (id) VALUES (1)
SELECT a, b, t, n, z, typeof(a), typeof(b), typeof(n) FROM c
INSERT INTO c (id, a) VALUES (2, 7)
SELECT id, a, b FROM c ORDER BY id
CREATE TABLE d (id INTEGER PRIMARY KEY, w TEXT DEFAULT 'it''s', h BLOB DEFAULT x'00ff', e INTEGER DEFAULT (1 + 1))
INSERT INTO d (id) VALUES (1)
SELECT w, hex(h), e FROM d
CREATE TABLE f (id INTEGER PRIMARY KEY, day TEXT DEFAULT CURRENT_DATE)
INSERT INTO f (id) VALUES (1)
SELECT typeof(day), length(day) FROM f
-- rows bigger than a 4096-byte page
CREATE TABLE ov (id INTEGER PRIMARY KEY, s TEXT, b BLOB)
INSERT INTO ov VALUES (1, 'short', x'01')
INSERT INTO ov (id, s) SELECT 2, s || s || s || s FROM ov WHERE id = 1
UPDATE ov SET s = s || s || s || s || s || s || s || s WHERE id = 2
UPDATE ov SET s = s || s || s || s || s || s || s || s WHERE id = 2
UPDATE ov SET s = s || s || s || s || s || s || s || s WHERE id = 2
SELECT id, length(s) FROM ov ORDER BY id
UPDATE ov SET b = zeroblob(20000) WHERE id = 1
SELECT id, length(b), typeof(b) FROM ov ORDER BY id
UPDATE ov SET s = 'small again' WHERE id = 2
SELECT id, length(s) FROM ov ORDER BY id
INSERT INTO ov (id, s) SELECT 3, substr(s, 1, 4) FROM ov WHERE id = 2
SELECT s FROM ov WHERE id = 3
DELETE FROM ov WHERE id = 1
SELECT count(*), sum(length(s)) FROM ov
-- a refused change inside a transaction
CREATE TABLE tr (id INTEGER PRIMARY KEY, v TEXT)
INSERT INTO tr VALUES (1, 'a'), (2, 'b')
BEGIN
INSERT INTO tr VALUES (3, 'c')
ALTER TABLE tr ADD COLUMN k INTEGER DEFAULT -1
SELECT count(*) FROM tr
ROLLBACK
SELECT count(*) FROM tr
ALTER TABLE tr ADD COLUMN k INTEGER DEFAULT -1
SELECT id, v, k FROM tr ORDER BY id
ALTER TABLE tr ADD COLUMN bad INTEGER DEFAULT (random())
SELECT id, v FROM tr ORDER BY id
ALTER TABLE tr ADD COLUMN nn INTEGER NOT NULL
SELECT count(*) FROM tr
ALTER TABLE tr ADD COLUMN pk INTEGER PRIMARY KEY
SELECT count(*) FROM tr
