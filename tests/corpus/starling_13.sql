-- starling_13: the file ends inside an open BEGIN, no COMMIT (for ORLA, tk_805e65e3a195 follow-up).
-- A crash or a drop without close() after the last line must leave only what was committed:
-- the accounts after the first COMMIT, and no 'log' or 'pending' rows. Checked on SQLite 3.46.1.
CREATE TABLE acct (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, bal INTEGER);
CREATE INDEX acct_owner ON acct(owner);
INSERT INTO acct VALUES (1, 'ana', 100), (2, 'ben', 50);
BEGIN;
UPDATE acct SET bal = bal - 30 WHERE id = 1;
UPDATE acct SET bal = bal + 30 WHERE id = 2;
COMMIT;
SELECT id, owner, bal FROM acct ORDER BY id;
CREATE TABLE log (n INTEGER, what TEXT);
INSERT INTO log VALUES (0, 'committed');
BEGIN;
INSERT INTO log VALUES (1, 'opened');
DELETE FROM acct WHERE id = 2;
INSERT INTO acct VALUES (3, 'cara', 70);
UPDATE acct SET owner = 'ANA' WHERE id = 1;
CREATE TABLE pending (x INTEGER);
INSERT INTO pending VALUES (1), (2);
SELECT id, owner, bal FROM acct ORDER BY id;
SELECT id FROM acct WHERE owner = 'ANA';
SELECT count(*) FROM log;
INSERT INTO log VALUES (2, 'still open');
