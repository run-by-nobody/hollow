-- Hand-written. BEGIN/COMMIT/ROLLBACK and CREATE INDEX (an index must never change an answer).
CREATE TABLE acct (id INTEGER PRIMARY KEY, owner TEXT, bal INTEGER)
INSERT INTO acct VALUES (1, 'ann', 100), (2, 'bob', 50), (3, 'cat', 0), (4, 'ann', 7)
BEGIN
UPDATE acct SET bal = bal - 30 WHERE id = 1
UPDATE acct SET bal = bal + 30 WHERE id = 2
COMMIT
SELECT id, bal FROM acct ORDER BY id
BEGIN
DELETE FROM acct
SELECT count(*) FROM acct
ROLLBACK
SELECT count(*) FROM acct
BEGIN TRANSACTION
INSERT INTO acct VALUES (5, 'dan', 1)
ROLLBACK
SELECT id FROM acct ORDER BY id
COMMIT
ROLLBACK
BEGIN
BEGIN
COMMIT
CREATE INDEX acct_owner ON acct (owner)
SELECT id FROM acct WHERE owner = 'ann' ORDER BY id
SELECT owner, sum(bal) FROM acct GROUP BY owner ORDER BY owner
CREATE INDEX acct_owner ON acct (owner)
CREATE INDEX IF NOT EXISTS acct_owner ON acct (owner)
CREATE UNIQUE INDEX acct_bal ON acct (bal)
INSERT INTO acct VALUES (6, 'eve', 7)
INSERT INTO acct VALUES (6, 'eve', 8)
UPDATE acct SET owner = 'zed' WHERE owner = 'ann'
SELECT id FROM acct WHERE owner = 'ann'
SELECT id FROM acct WHERE owner = 'zed' ORDER BY id
SELECT id FROM acct WHERE bal BETWEEN 5 AND 60 ORDER BY bal
DROP INDEX acct_owner
DROP INDEX acct_owner
SELECT id FROM acct WHERE owner = 'zed' ORDER BY id
CREATE INDEX nope_i ON nope (x)
CREATE INDEX acct_x ON acct (nope)
