-- Hand-written by Ada, the author of the index planner (27 Nov): read with suspicion, Dmitri.
-- An index must never change an answer. Every lookup below is asked with and without an index;
-- the traps are SQLite's comparison affinity, NULL, mixed types in one column, and joins.
CREATE TABLE k (id INTEGER PRIMARY KEY, i INTEGER, r REAL, t TEXT, n NUMERIC, b BLOB)
INSERT INTO k VALUES (1, 42, 42.0, '42', 42, 42)
INSERT INTO k VALUES (2, '42', '42', 42, '42', '42')
INSERT INTO k VALUES (3, 'abc', 'abc', 'abc', 'abc', 'abc')
INSERT INTO k VALUES (4, NULL, NULL, NULL, NULL, NULL)
INSERT INTO k VALUES (5, 7, 7.5, '7', 7.5, x'07')
INSERT INTO k VALUES (6, -3, -3.0, '-3', -3, -3)
INSERT INTO k VALUES (7, ' 42', ' 42', ' 42', ' 42', ' 42')
INSERT INTO k VALUES (8, 42.0, 42, '42.0', '42.0', 42.0)
SELECT id FROM k WHERE i = 42
SELECT id FROM k WHERE i = '42'
SELECT id FROM k WHERE i = 42.0
SELECT id FROM k WHERE r = '42'
SELECT id FROM k WHERE t = 42
SELECT id FROM k WHERE t = '42'
SELECT id FROM k WHERE n = '42'
SELECT id FROM k WHERE b = 42
SELECT id FROM k WHERE b = '42'
SELECT id FROM k WHERE i = 'abc'
SELECT id FROM k WHERE i = -3
SELECT id FROM k WHERE i = NULL
SELECT id FROM k WHERE i > 7
SELECT id FROM k WHERE i >= 7
SELECT id FROM k WHERE i < 7
SELECT id FROM k WHERE 7 < i
SELECT id FROM k WHERE t > '4'
SELECT id FROM k WHERE t < 5
SELECT id FROM k WHERE b > 0
SELECT id FROM k WHERE b < 'a'
SELECT id FROM k WHERE i > '7'
SELECT id FROM k WHERE i = 42 AND t = '42'
CREATE INDEX k_i ON k (i)
CREATE INDEX k_r ON k (r)
CREATE INDEX k_t ON k (t)
CREATE INDEX k_n ON k (n)
CREATE INDEX k_b ON k (b)
SELECT id FROM k WHERE i = 42
SELECT id FROM k WHERE i = '42'
SELECT id FROM k WHERE i = 42.0
SELECT id FROM k WHERE r = '42'
SELECT id FROM k WHERE t = 42
SELECT id FROM k WHERE t = '42'
SELECT id FROM k WHERE n = '42'
SELECT id FROM k WHERE b = 42
SELECT id FROM k WHERE b = '42'
SELECT id FROM k WHERE i = 'abc'
SELECT id FROM k WHERE i = -3
SELECT id FROM k WHERE i = NULL
SELECT id FROM k WHERE i > 7
SELECT id FROM k WHERE i >= 7
SELECT id FROM k WHERE i < 7
SELECT id FROM k WHERE 7 < i
SELECT id FROM k WHERE t > '4'
SELECT id FROM k WHERE t < 5
SELECT id FROM k WHERE b > 0
SELECT id FROM k WHERE b < 'a'
SELECT id FROM k WHERE i > '7'
SELECT id FROM k WHERE i = 42 AND t = '42'
SELECT id FROM k WHERE i = 42 OR t = 'abc'
SELECT count(*) FROM k WHERE i = 42
SELECT id, t FROM k WHERE t = '42' ORDER BY id DESC
UPDATE k SET i = 43 WHERE id = 1
SELECT id FROM k WHERE i = 42
SELECT id FROM k WHERE i = 43
DELETE FROM k WHERE id = 2
SELECT id FROM k WHERE i = 42
INSERT INTO k VALUES (9, '42', 1, 'z', 1, 1)
SELECT id FROM k WHERE i = 42
CREATE TABLE p (id INTEGER PRIMARY KEY, name TEXT, boss INTEGER, code TEXT)
INSERT INTO p VALUES (1, 'ann', NULL, '1'), (2, 'bob', 1, '2'), (3, 'cat', 1, '3'), (4, 'dan', 2, 'x'), (5, 'eve', 9, '01')
CREATE TABLE q (pid TEXT, note TEXT)
INSERT INTO q VALUES ('1', 'a'), ('2', 'b'), (2, 'c'), ('01', 'd'), (NULL, 'e')
SELECT a.name, b.name FROM p a JOIN p b ON b.id = a.boss
SELECT a.name, b.name FROM p a LEFT JOIN p b ON b.id = a.boss
SELECT p.name, q.note FROM p JOIN q ON q.pid = p.id
SELECT p.name, q.note FROM p JOIN q ON p.id = q.pid
SELECT p.name, q.note FROM p LEFT JOIN q ON q.pid = p.code
SELECT p.name, q.note FROM q JOIN p ON p.code = q.pid
CREATE INDEX p_boss ON p (boss)
CREATE INDEX p_code ON p (code)
CREATE INDEX q_pid ON q (pid)
SELECT a.name, b.name FROM p a JOIN p b ON b.id = a.boss
SELECT a.name, b.name FROM p a LEFT JOIN p b ON b.id = a.boss
SELECT a.name, b.name FROM p a JOIN p b ON b.boss = a.id
SELECT a.name, b.name FROM p a LEFT JOIN p b ON b.boss = a.id AND b.name > 'b'
SELECT p.name, q.note FROM p JOIN q ON q.pid = p.id
SELECT p.name, q.note FROM p JOIN q ON p.id = q.pid
SELECT p.name, q.note FROM p LEFT JOIN q ON q.pid = p.code
SELECT p.name, q.note FROM q JOIN p ON p.code = q.pid
SELECT p.name, q.note FROM q LEFT JOIN p ON p.boss = q.pid
SELECT count(*) FROM p a JOIN p b ON b.boss = a.id JOIN p c ON c.boss = b.id
CREATE TABLE w (k TEXT, v INTEGER)
CREATE INDEX w_kv ON w (k, v)
INSERT INTO w VALUES ('a', 1), ('a', 2), ('b', 1), ('A', 1), (NULL, 3)
SELECT v FROM w WHERE k = 'a'
SELECT k FROM w WHERE k > 'a'
SELECT k, v FROM w WHERE k = 'a' AND v = 2
SELECT k FROM w WHERE v = 1
BEGIN
DROP INDEX w_kv
SELECT v FROM w WHERE k = 'a'
ROLLBACK
SELECT v FROM w WHERE k = 'a'
DROP INDEX w_kv
SELECT v FROM w WHERE k = 'a'
ALTER TABLE p RENAME COLUMN code TO c2
SELECT name FROM p WHERE c2 = '2'
ALTER TABLE p RENAME TO pp
SELECT name FROM pp WHERE c2 = '2'
SELECT name FROM pp WHERE boss = 1
