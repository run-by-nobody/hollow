-- Hand-written by Dmitri, 2 Dec, reviewing the indexes Ada shipped on 27 Nov. Not by the author of the code.
-- 26_index_lookups.sql checks affinity on 8 rows. This file checks what 8 rows cannot reach:
-- tables of thousands of rows (an index of many pages), UNIQUE indexes, NOCASE, IN lists, IS NULL,
-- ranges that cross from numbers to text, huge integers, the name rules of indexes, and an index
-- living through UPDATE, DELETE and ROLLBACK. Run it with --disk too: that is where the B-tree is.
-- a table of 4096 rows built by doubling
CREATE TABLE big (id INTEGER PRIMARY KEY, g INTEGER, s TEXT, r REAL)
INSERT INTO big VALUES (1, 1, 'k1', 0.5)
INSERT INTO big (g, s, r) SELECT g + 1, 'k' || (g + 1), r + 1 FROM big
INSERT INTO big (g, s, r) SELECT g + 2, 'k' || (g + 2), r + 2 FROM big
INSERT INTO big (g, s, r) SELECT g + 4, 'k' || (g + 4), r + 4 FROM big
INSERT INTO big (g, s, r) SELECT g + 8, 'k' || (g + 8), r + 8 FROM big
INSERT INTO big (g, s, r) SELECT g + 16, 'k' || (g + 16), r + 16 FROM big
INSERT INTO big (g, s, r) SELECT g + 32, 'k' || (g + 32), r + 32 FROM big
INSERT INTO big (g, s, r) SELECT g + 64, 'k' || (g + 64), r + 64 FROM big
INSERT INTO big (g, s, r) SELECT g, s || 'x', r FROM big
INSERT INTO big (g, s, r) SELECT g, s, r FROM big
INSERT INTO big (g, s, r) SELECT g, s, r FROM big
INSERT INTO big (g, s, r) SELECT g, s, r FROM big
INSERT INTO big (g, s, r) SELECT g, s, r FROM big
SELECT count(*), count(DISTINCT g), count(DISTINCT s), min(g), max(g) FROM big
SELECT count(*) FROM big WHERE g = 77
SELECT count(*) FROM big WHERE g BETWEEN 10 AND 20
SELECT count(*) FROM big WHERE s = 'k100x'
SELECT count(*) FROM big WHERE s > 'k9'
SELECT count(*) FROM big WHERE r = 64.5
SELECT count(*) FROM big WHERE r = 64
CREATE INDEX big_g ON big (g)
CREATE INDEX big_s ON big (s)
CREATE INDEX big_r ON big (r)
SELECT count(*) FROM big WHERE g = 77
SELECT count(*) FROM big WHERE g = '77'
SELECT count(*) FROM big WHERE g = 77.0
SELECT count(*) FROM big WHERE g BETWEEN 10 AND 20
SELECT count(*) FROM big WHERE g > 120
SELECT count(*) FROM big WHERE g >= 128
SELECT count(*) FROM big WHERE g > 128
SELECT count(*) FROM big WHERE g < 1
SELECT count(*) FROM big WHERE g <= 1
SELECT count(*) FROM big WHERE g > 'a'
SELECT count(*) FROM big WHERE g < 'a'
SELECT count(*) FROM big WHERE g IN (1, 2, '3', 4.0, 999)
SELECT count(*) FROM big WHERE g NOT IN (1, 2)
SELECT count(*) FROM big WHERE s = 'k100x'
SELECT count(*) FROM big WHERE s = 'K100X'
SELECT count(*) FROM big WHERE s > 'k9'
SELECT count(*) FROM big WHERE s BETWEEN 'k10' AND 'k11'
SELECT count(*) FROM big WHERE s LIKE 'K12%'
SELECT count(*) FROM big WHERE s = 100
SELECT count(*) FROM big WHERE r = 64.5
SELECT count(*) FROM big WHERE r = 64
SELECT count(*) FROM big WHERE r = '64.5'
SELECT count(*) FROM big WHERE r > 126.5
SELECT g, s FROM big WHERE g = 128 ORDER BY s LIMIT 3
SELECT DISTINCT g FROM big WHERE g < 5 ORDER BY g DESC
SELECT g, count(*) FROM big WHERE g BETWEEN 3 AND 5 GROUP BY g ORDER BY g
SELECT count(*) FROM big WHERE g + 0 = 77
SELECT count(*) FROM big WHERE g = 77 AND s = 'k77'
SELECT count(*) FROM big WHERE g = 77 OR g = 78
-- the index has to follow the rows
UPDATE big SET g = 500 WHERE g = 77
SELECT count(*) FROM big WHERE g = 77
SELECT count(*) FROM big WHERE g = 500
SELECT count(*) FROM big WHERE g > 128
DELETE FROM big WHERE g < 64
SELECT count(*) FROM big
SELECT count(*) FROM big WHERE g = 1
SELECT count(*) FROM big WHERE g BETWEEN 60 AND 70
SELECT min(g), max(g) FROM big
UPDATE big SET s = NULL WHERE g = 100
SELECT count(*) FROM big WHERE s IS NULL
SELECT count(*) FROM big WHERE s IS NOT NULL
SELECT count(*) FROM big WHERE s = 'k100'
BEGIN
DELETE FROM big WHERE g > 100
INSERT INTO big (g, s, r) VALUES (7, 'seven', 7)
SELECT count(*) FROM big WHERE g = 7
SELECT count(*) FROM big WHERE g > 100
ROLLBACK
SELECT count(*) FROM big WHERE g = 7
SELECT count(*) FROM big WHERE g > 100
SELECT count(*) FROM big WHERE g = 500
-- UNIQUE indexes
CREATE TABLE u (id INTEGER PRIMARY KEY, e TEXT, n INTEGER)
INSERT INTO u VALUES (1, 'a@x', 1), (2, 'b@x', 2), (3, NULL, 3), (4, NULL, 4)
CREATE UNIQUE INDEX u_e ON u (e)
INSERT INTO u VALUES (5, 'a@x', 5)
SELECT count(*) FROM u
INSERT INTO u VALUES (6, NULL, 6)
SELECT count(*) FROM u WHERE e IS NULL
INSERT INTO u VALUES (7, 'A@x', 7)
UPDATE u SET e = 'b@x' WHERE id = 1
SELECT id, e FROM u WHERE id <= 2 ORDER BY id
UPDATE u SET e = 'z@x' WHERE id = 1
SELECT id FROM u WHERE e = 'z@x'
SELECT id FROM u WHERE e = 'a@x'
INSERT INTO u VALUES (8, 'a@x', 8)
SELECT id FROM u WHERE e = 'a@x'
INSERT INTO u (id, e, n) VALUES (9, 'c@x', 1), (10, 'c@x', 2)
SELECT count(*) FROM u WHERE e = 'c@x'
CREATE UNIQUE INDEX u_n ON u (n)
INSERT INTO u VALUES (11, 'd@x', 1)
CREATE UNIQUE INDEX u_n2 ON u (n)
SELECT count(*) FROM u
CREATE TABLE dup (v INTEGER)
INSERT INTO dup VALUES (1), (2), (2)
CREATE UNIQUE INDEX dup_v ON dup (v)
INSERT INTO dup VALUES (2)
SELECT count(*) FROM dup
CREATE TABLE mu (a INTEGER, b TEXT)
CREATE UNIQUE INDEX mu_ab ON mu (a, b)
INSERT INTO mu VALUES (1, 'x'), (1, 'y'), (2, 'x')
INSERT INTO mu VALUES (1, 'x')
INSERT INTO mu VALUES (1, NULL), (1, NULL)
SELECT count(*) FROM mu
SELECT b FROM mu WHERE a = 1 ORDER BY b
-- NOCASE and the index
CREATE TABLE nc (id INTEGER PRIMARY KEY, name TEXT COLLATE NOCASE)
INSERT INTO nc VALUES (1, 'Ann'), (2, 'ANN'), (3, 'bob'), (4, 'Bobby'), (5, 'ann ')
SELECT id FROM nc WHERE name = 'ann'
SELECT id FROM nc WHERE name > 'B'
CREATE INDEX nc_name ON nc (name)
SELECT id FROM nc WHERE name = 'ann'
SELECT id FROM nc WHERE name = 'ANN'
SELECT id FROM nc WHERE name > 'B'
SELECT id FROM nc WHERE name BETWEEN 'a' AND 'B'
SELECT id FROM nc WHERE name IN ('ANN', 'BOB')
SELECT name FROM nc ORDER BY name, id
CREATE UNIQUE INDEX nc_u ON nc (name)
CREATE TABLE ncu (name TEXT COLLATE NOCASE)
CREATE UNIQUE INDEX ncu_name ON ncu (name)
INSERT INTO ncu VALUES ('Zed')
INSERT INTO ncu VALUES ('ZED')
SELECT count(*) FROM ncu
-- huge integers, zero, mixed numbers and text in one indexed column
CREATE TABLE h (id INTEGER PRIMARY KEY, v)
INSERT INTO h VALUES (1, 9007199254740993), (2, 9007199254740992), (3, 9007199254740992.0), (4, 0), (5, -0.0), (6, 0.0)
INSERT INTO h VALUES (7, 'a'), (8, ''), (9, x'00'), (10, NULL), (11, -9223372036854775808), (12, 9223372036854775807)
SELECT id FROM h WHERE v = 9007199254740993
SELECT id FROM h WHERE v = 9007199254740992
SELECT id FROM h WHERE v = 0
SELECT id FROM h WHERE v > 9007199254740992
SELECT id FROM h WHERE v > 'a'
SELECT id FROM h WHERE v < ''
CREATE INDEX h_v ON h (v)
SELECT id FROM h WHERE v = 9007199254740993
SELECT id FROM h WHERE v = 9007199254740992
SELECT id FROM h WHERE v = 9007199254740992.0
SELECT id FROM h WHERE v = 0
SELECT id FROM h WHERE v = -0.0
SELECT id FROM h WHERE v > 9007199254740992
SELECT id FROM h WHERE v >= 9223372036854775807
SELECT id FROM h WHERE v <= -9223372036854775808
SELECT id FROM h WHERE v > 'a'
SELECT id FROM h WHERE v >= ''
SELECT id FROM h WHERE v < ''
SELECT id FROM h WHERE v > x'00'
SELECT id FROM h WHERE v IS NULL
SELECT id FROM h WHERE v IN (0, 'a', x'00', NULL)
SELECT id FROM h ORDER BY v, id
SELECT id FROM h ORDER BY v DESC, id LIMIT 4
-- joins whose two sides have different affinities, both sides indexed
CREATE TABLE ja (id INTEGER PRIMARY KEY, code TEXT)
CREATE TABLE jb (ref INTEGER, label TEXT)
INSERT INTO ja VALUES (1, '1'), (2, '02'), (3, '3'), (4, 'x'), (5, NULL)
INSERT INTO jb VALUES (1, 'one'), (2, 'two'), (3, 'three'), (NULL, 'none'), ('x', 'ex')
SELECT ja.id, jb.label FROM ja JOIN jb ON jb.ref = ja.code
SELECT ja.id, jb.label FROM ja JOIN jb ON ja.code = jb.ref
CREATE INDEX ja_code ON ja (code)
CREATE INDEX jb_ref ON jb (ref)
SELECT ja.id, jb.label FROM ja JOIN jb ON jb.ref = ja.code
SELECT ja.id, jb.label FROM ja JOIN jb ON ja.code = jb.ref
SELECT ja.id, jb.label FROM jb JOIN ja ON ja.code = jb.ref
SELECT ja.id, jb.label FROM ja LEFT JOIN jb ON jb.ref = ja.code ORDER BY ja.id
SELECT ja.id, jb.label FROM jb LEFT JOIN ja ON ja.code = jb.ref ORDER BY jb.label
-- the names of indexes
CREATE TABLE nm (a INTEGER, b TEXT)
CREATE INDEX nm_a ON nm (a)
CREATE INDEX nm_a ON nm (b)
CREATE INDEX IF NOT EXISTS nm_a ON nm (b)
CREATE INDEX NM_A ON nm (b)
CREATE INDEX nm ON nm (a)
CREATE TABLE nm_a (z)
CREATE INDEX nm_z ON nm (z)
CREATE INDEX nm_q ON nowhere (a)
CREATE INDEX nm_ab ON nm (a, a)
DROP INDEX nowhere
DROP INDEX IF EXISTS nowhere
DROP INDEX NM_A
INSERT INTO nm VALUES (1, 'a'), (2, 'b')
SELECT b FROM nm WHERE a = 2
CREATE INDEX nm_b ON nm (b)
DROP TABLE nm
SELECT * FROM nm
CREATE TABLE nm (a INTEGER, b TEXT)
CREATE INDEX nm_b ON nm (b)
INSERT INTO nm VALUES (3, 'c')
SELECT a FROM nm WHERE b = 'c'
-- an index created, used and dropped inside one transaction
CREATE TABLE tx (k INTEGER, v TEXT)
INSERT INTO tx VALUES (1, 'a'), (2, 'b'), (3, 'c')
BEGIN
CREATE INDEX tx_k ON tx (k)
INSERT INTO tx VALUES (4, 'd')
SELECT v FROM tx WHERE k = 4
ROLLBACK
SELECT v FROM tx WHERE k = 4
CREATE INDEX tx_k ON tx (k)
SELECT v FROM tx WHERE k = 3
BEGIN
UPDATE tx SET k = k * 10
SELECT v FROM tx WHERE k = 30
ROLLBACK
SELECT v FROM tx WHERE k = 30
SELECT v FROM tx WHERE k = 3
-- last on purpose: a hang here must not hide the lines above. A join on the rowid of 2080 rows.
SELECT count(*) FROM big a JOIN big b ON b.id = a.id WHERE a.g = 500
