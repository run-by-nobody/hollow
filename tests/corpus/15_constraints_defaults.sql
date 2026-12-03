-- Hand-written. PRIMARY KEY, NOT NULL, UNIQUE, DEFAULT, rowid.
CREATE TABLE c (id INTEGER PRIMARY KEY, code TEXT UNIQUE, qty INTEGER NOT NULL DEFAULT 1, note TEXT DEFAULT 'n/a', at REAL DEFAULT 1.5)
INSERT INTO c (code) VALUES ('a')
INSERT INTO c (code, qty) VALUES ('b', 5)
INSERT INTO c (code) VALUES ('a')
INSERT INTO c (code, qty) VALUES ('z', NULL)
INSERT INTO c (id, code) VALUES (2, 'dup id')
INSERT INTO c (code) VALUES (NULL)
INSERT INTO c (code) VALUES (NULL)
SELECT * FROM c ORDER BY id
INSERT INTO c (id, code) VALUES (10, 'ten')
INSERT INTO c (code) VALUES ('after ten')
SELECT id, code FROM c ORDER BY id
INSERT INTO c (id, code) VALUES (NULL, 'null id')
SELECT id, code FROM c ORDER BY id
UPDATE c SET code = 'b' WHERE code = 'a'
UPDATE c SET qty = NULL WHERE id = 1
UPDATE c SET id = id + 100 WHERE id = 1
SELECT id, code, qty FROM c ORDER BY id
SELECT rowid, code FROM c ORDER BY rowid
INSERT INTO c DEFAULT VALUES
SELECT count(*), max(id) FROM c
DELETE FROM c WHERE id = (SELECT max(id) FROM c)
INSERT INTO c (code) VALUES ('reuse')
SELECT id FROM c WHERE code = 'reuse'
INSERT INTO c (id, code) VALUES ('7', 'text id')
INSERT INTO c (id, code) VALUES ('x', 'bad id')
SELECT id, typeof(id) FROM c WHERE code = 'text id'
CREATE TABLE k (a INTEGER, b INTEGER, PRIMARY KEY (a, b))
INSERT INTO k VALUES (1, 1), (1, 2)
INSERT INTO k VALUES (1, 1)
SELECT * FROM k ORDER BY a, b
CREATE TABLE n (id INTEGER PRIMARY KEY, v TEXT NOT NULL)
INSERT INTO n (v) VALUES ('x'), (NULL)
SELECT count(*) FROM n
INSERT OR IGNORE INTO n (id, v) VALUES (1, 'again')
INSERT OR REPLACE INTO n (id, v) VALUES (1, 'replaced')
SELECT * FROM n ORDER BY id
