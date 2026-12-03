CREATE TABLE emp (id INTEGER PRIMARY KEY, name TEXT, dept TEXT, salary INTEGER, bonus REAL, boss INTEGER)
INSERT INTO emp VALUES (1, 'Ana', 'eng', 5200, 0.10, NULL)
INSERT INTO emp VALUES (2, 'Bo', 'eng', 4100, NULL, 1)
INSERT INTO emp VALUES (3, 'Cy', 'ops', 3900, 0.05, 1)
INSERT INTO emp VALUES (4, 'Di', 'ops', 3900, 0.20, 3)
INSERT INTO emp VALUES (5, 'Ed', 'sales', 2800, 0.50, 1)
INSERT INTO emp VALUES (6, 'Flo', NULL, 3100, NULL, 5)
INSERT INTO emp VALUES (7, 'Gus', 'sales', NULL, 0.25, 5)
INSERT INTO emp VALUES (8, 'hal', 'eng', 6100, 0.0, 1)
-- Hand-written. Aggregates without GROUP BY.
SELECT count(*) FROM emp
SELECT count(salary) FROM emp
SELECT count(dept) FROM emp
SELECT count(bonus) FROM emp
SELECT sum(salary) FROM emp
SELECT avg(salary) FROM emp
SELECT min(salary) FROM emp
SELECT max(salary) FROM emp
SELECT min(name), max(name) FROM emp
SELECT min(dept), max(dept) FROM emp
SELECT sum(bonus) FROM emp
SELECT avg(bonus) FROM emp
SELECT total(salary) FROM emp
SELECT count(*), sum(salary), min(salary), max(salary) FROM emp
SELECT count(*) FROM emp WHERE dept = 'eng'
SELECT sum(salary) FROM emp WHERE dept = 'eng'
SELECT count(*) FROM emp WHERE dept = 'none'
SELECT sum(salary) FROM emp WHERE dept = 'none'
SELECT avg(salary) FROM emp WHERE dept = 'none'
SELECT min(salary), max(salary) FROM emp WHERE dept = 'none'
SELECT total(salary) FROM emp WHERE dept = 'none'
SELECT max(salary) - min(salary) FROM emp
SELECT sum(salary) / count(salary) FROM emp
SELECT sum(salary) * 1.0 / count(*) FROM emp
SELECT count(*) + 1 FROM emp
SELECT sum(salary + 100) FROM emp
SELECT sum(salary * bonus) FROM emp
SELECT avg(id) FROM emp
SELECT sum(id) FROM emp
SELECT typeof(sum(id)), typeof(avg(id)), typeof(total(id)) FROM emp
SELECT sum(1) FROM emp
SELECT count(1) FROM emp
SELECT count(NULL) FROM emp
SELECT max(length(name)) FROM emp
SELECT round(avg(salary), 1) FROM emp
SELECT coalesce(sum(salary), 0) FROM emp WHERE id > 100
SELECT group_concat(name) FROM emp WHERE dept = 'ops'
SELECT count(*) FROM emp WHERE salary > (3000 + 900)
SELECT sum(salary) FROM emp WHERE boss IS NULL
SELECT COUNT(*) FROM emp
SELECT count(*) AS n FROM emp
SELECT name, count(*) FROM nope
SELECT sum(name) FROM emp
SELECT count(*) FROM emp WHERE count(*) > 1
SELECT sum()
