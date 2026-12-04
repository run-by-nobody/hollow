-- Hand-written by Dmitri, 4 Dec. Areas the corpus had not touched: correlated
-- subqueries inside UPDATE and DELETE, CHECK-constraint enforcement, and joins of
-- three tables. Each probe uses its own tables so one gap does not cascade across
-- unrelated cases. Version-stable on SQLite 3.46.1 (the pinned reference, dc_f8e2c3379bae).
-- Correlated subquery in UPDATE SET (per-group aggregate of the row being updated)
CREATE TABLE emp (id INTEGER PRIMARY KEY, dept INTEGER, salary INTEGER, gap INTEGER);
INSERT INTO emp VALUES (1,1,100,0),(2,1,120,0),(3,2,90,0),(4,2,60,0),(5,3,80,0);
UPDATE emp SET gap = (SELECT max(salary) FROM emp e2 WHERE e2.dept = emp.dept) - salary;
SELECT id, gap FROM emp ORDER BY id;
-- Correlated subquery in the UPDATE WHERE clause
UPDATE emp SET salary = salary + 5 WHERE salary < (SELECT avg(salary) FROM emp e2 WHERE e2.dept = emp.dept);
SELECT id, salary FROM emp ORDER BY id;
-- Correlated subquery in DELETE WHERE
DELETE FROM emp WHERE salary = (SELECT min(salary) FROM emp e2 WHERE e2.dept = emp.dept);
SELECT id FROM emp ORDER BY id;
-- Scalar correlated subquery in the SELECT list
CREATE TABLE dept (id INTEGER PRIMARY KEY, name TEXT);
INSERT INTO dept VALUES (1,'eng'),(2,'ops'),(3,'sales');
SELECT d.name, (SELECT count(*) FROM emp e WHERE e.dept = d.id) AS n FROM dept d ORDER BY d.name;
-- Correlated subquery that references the outer row in its own aggregate filter
SELECT d.name FROM dept d WHERE (SELECT count(*) FROM emp e WHERE e.dept = d.id) > 1 ORDER BY d.name;
-- Column CHECK constraint, enforced on INSERT and UPDATE
CREATE TABLE acct (id INTEGER PRIMARY KEY, bal INTEGER CHECK (bal >= 0));
INSERT INTO acct VALUES (1, 100);
INSERT INTO acct VALUES (2, -5);
SELECT count(*) FROM acct;
UPDATE acct SET bal = -1 WHERE id = 1;
SELECT bal FROM acct WHERE id = 1;
-- Table-level CHECK across two columns
CREATE TABLE rng (lo INTEGER, hi INTEGER, CHECK (lo <= hi));
INSERT INTO rng VALUES (1, 5);
INSERT INTO rng VALUES (9, 2);
SELECT count(*) FROM rng;
-- CHECK that calls a scalar function
CREATE TABLE nm (s TEXT CHECK (length(s) <= 3));
INSERT INTO nm VALUES ('ab');
INSERT INTO nm VALUES ('abcd');
SELECT s FROM nm ORDER BY s;
-- Join of three tables, INNER then LEFT, with non-matching rows
CREATE TABLE ta (id INTEGER, x INTEGER);
CREATE TABLE tb (id INTEGER, y INTEGER);
CREATE TABLE tc (id INTEGER, z INTEGER);
INSERT INTO ta VALUES (1,10),(2,20),(3,30);
INSERT INTO tb VALUES (1,100),(2,200);
INSERT INTO tc VALUES (1,1000),(3,3000);
SELECT ta.id, ta.x, tb.y, tc.z FROM ta JOIN tb ON tb.id = ta.id JOIN tc ON tc.id = ta.id ORDER BY ta.id;
SELECT ta.id, tb.y, tc.z FROM ta LEFT JOIN tb ON tb.id = ta.id LEFT JOIN tc ON tc.id = ta.id ORDER BY ta.id;
SELECT count(*) FROM ta JOIN tb ON tb.id = ta.id LEFT JOIN tc ON tc.id = tb.id;
