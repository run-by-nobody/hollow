CREATE TABLE emp (id INTEGER PRIMARY KEY, name TEXT, dept TEXT, salary INTEGER, bonus REAL, boss INTEGER)
INSERT INTO emp VALUES (1, 'Ana', 'eng', 5200, 0.10, NULL)
INSERT INTO emp VALUES (2, 'Bo', 'eng', 4100, NULL, 1)
INSERT INTO emp VALUES (3, 'Cy', 'ops', 3900, 0.05, 1)
INSERT INTO emp VALUES (4, 'Di', 'ops', 3900, 0.20, 3)
INSERT INTO emp VALUES (5, 'Ed', 'sales', 2800, 0.50, 1)
INSERT INTO emp VALUES (6, 'Flo', NULL, 3100, NULL, 5)
INSERT INTO emp VALUES (7, 'Gus', 'sales', NULL, 0.25, 5)
INSERT INTO emp VALUES (8, 'hal', 'eng', 6100, 0.0, 1)
-- Hand-written. ORDER BY. Ties are always broken, so the order is fully determined.
SELECT name FROM emp ORDER BY id
SELECT name FROM emp ORDER BY id DESC
SELECT name FROM emp ORDER BY id ASC
SELECT name FROM emp ORDER BY name
SELECT name FROM emp ORDER BY name DESC
SELECT name, salary FROM emp ORDER BY salary, id
SELECT name, salary FROM emp ORDER BY salary DESC, id
SELECT name, salary FROM emp ORDER BY salary DESC, id DESC
SELECT name, dept FROM emp ORDER BY dept, name
SELECT name, dept FROM emp ORDER BY dept DESC, name DESC
SELECT name, bonus FROM emp ORDER BY bonus, id
SELECT name, bonus FROM emp ORDER BY bonus DESC, id
SELECT name FROM emp ORDER BY dept, salary DESC, id
SELECT name, salary FROM emp ORDER BY 2, 1
SELECT name, salary FROM emp ORDER BY 2 DESC, 1
SELECT name AS n FROM emp ORDER BY n
SELECT name, salary * 2 AS double FROM emp ORDER BY double, name
SELECT name FROM emp ORDER BY salary * -1, id
SELECT name FROM emp ORDER BY length(name), name
SELECT name FROM emp ORDER BY length(name) DESC, name DESC
SELECT name FROM emp ORDER BY lower(name)
SELECT name FROM emp ORDER BY upper(name) DESC
SELECT name FROM emp WHERE dept = 'eng' ORDER BY salary
SELECT name FROM emp WHERE salary IS NOT NULL ORDER BY salary % 1000, id
SELECT id FROM emp ORDER BY boss, id
SELECT id FROM emp ORDER BY boss DESC, id DESC
SELECT id FROM emp ORDER BY coalesce(boss, 0), id
SELECT id, dept FROM emp ORDER BY dept IS NULL, dept, id
SELECT emp.name FROM emp ORDER BY emp.id DESC
SELECT e.name FROM emp e ORDER BY e.salary, e.id
SELECT name FROM emp ORDER BY missing
SELECT name FROM emp ORDER BY 9
SELECT * FROM emp ORDER BY id DESC
SELECT id FROM emp ORDER BY CASE WHEN dept = 'ops' THEN 0 ELSE 1 END, id
SELECT id FROM emp ORDER BY -id
CREATE TABLE mix (id INTEGER, v)
INSERT INTO mix VALUES (1, 10), (2, 'ten'), (3, NULL), (4, 2.5), (5, 'Ten'), (6, -1), (7, '')
SELECT id FROM mix ORDER BY v
SELECT id FROM mix ORDER BY v DESC
SELECT id, typeof(v) FROM mix ORDER BY id
