CREATE TABLE emp (id INTEGER PRIMARY KEY, name TEXT, dept TEXT, salary INTEGER, bonus REAL, boss INTEGER)
INSERT INTO emp VALUES (1, 'Ana', 'eng', 5200, 0.10, NULL)
INSERT INTO emp VALUES (2, 'Bo', 'eng', 4100, NULL, 1)
INSERT INTO emp VALUES (3, 'Cy', 'ops', 3900, 0.05, 1)
INSERT INTO emp VALUES (4, 'Di', 'ops', 3900, 0.20, 3)
INSERT INTO emp VALUES (5, 'Ed', 'sales', 2800, 0.50, 1)
INSERT INTO emp VALUES (6, 'Flo', NULL, 3100, NULL, 5)
INSERT INTO emp VALUES (7, 'Gus', 'sales', NULL, 0.25, 5)
INSERT INTO emp VALUES (8, 'hal', 'eng', 6100, 0.0, 1)
-- Hand-written. UPDATE and DELETE; each change is followed by a SELECT that shows the table.
UPDATE emp SET salary = 3000 WHERE id = 7
SELECT id, salary FROM emp ORDER BY id
UPDATE emp SET salary = salary + 100
SELECT id, salary FROM emp ORDER BY id
UPDATE emp SET salary = salary * 2, bonus = 0 WHERE dept = 'sales'
SELECT id, salary, bonus FROM emp ORDER BY id
UPDATE emp SET dept = 'misc' WHERE dept IS NULL
SELECT id, dept FROM emp ORDER BY id
UPDATE emp SET dept = NULL WHERE dept = 'misc'
SELECT count(*) FROM emp WHERE dept IS NULL
UPDATE emp SET name = upper(name) WHERE id > 6
SELECT name FROM emp ORDER BY id
UPDATE emp SET salary = 1 WHERE id = 999
UPDATE emp SET salary = id * 1000, boss = boss + 0 WHERE id BETWEEN 2 AND 4
SELECT id, salary, boss FROM emp ORDER BY id
UPDATE emp SET salary = bonus, bonus = salary WHERE id = 1
SELECT salary, bonus FROM emp WHERE id = 1
UPDATE emp SET nope = 1
UPDATE nope SET a = 1
UPDATE emp SET id = 2 WHERE id = 1
SELECT id FROM emp ORDER BY id
UPDATE emp SET bonus = NULL WHERE bonus = 0
SELECT id, bonus FROM emp ORDER BY id
UPDATE emp SET salary = CASE WHEN salary > 5000 THEN 5000 ELSE salary END
SELECT id, salary FROM emp ORDER BY id
DELETE FROM emp WHERE id = 8
SELECT count(*) FROM emp
DELETE FROM emp WHERE id = 8
DELETE FROM emp WHERE dept = 'ops' AND salary > 3500
SELECT id FROM emp ORDER BY id
DELETE FROM emp WHERE dept IS NULL
SELECT id FROM emp ORDER BY id
DELETE FROM emp WHERE boss IN (1, 5)
SELECT id, name FROM emp ORDER BY id
INSERT INTO emp (name, dept) VALUES ('Ivy', 'eng')
SELECT id, name FROM emp ORDER BY id
DELETE FROM emp WHERE nope = 1
DELETE FROM nope
DELETE FROM emp
SELECT count(*) FROM emp
SELECT * FROM emp
INSERT INTO emp (name) VALUES ('Jo')
SELECT id, name, salary FROM emp
UPDATE emp SET salary = 10
SELECT sum(salary) FROM emp
