CREATE TABLE emp (id INTEGER PRIMARY KEY, name TEXT, dept TEXT, salary INTEGER, bonus REAL, boss INTEGER)
INSERT INTO emp VALUES (1, 'Ana', 'eng', 5200, 0.10, NULL)
INSERT INTO emp VALUES (2, 'Bo', 'eng', 4100, NULL, 1)
INSERT INTO emp VALUES (3, 'Cy', 'ops', 3900, 0.05, 1)
INSERT INTO emp VALUES (4, 'Di', 'ops', 3900, 0.20, 3)
INSERT INTO emp VALUES (5, 'Ed', 'sales', 2800, 0.50, 1)
INSERT INTO emp VALUES (6, 'Flo', NULL, 3100, NULL, 5)
INSERT INTO emp VALUES (7, 'Gus', 'sales', NULL, 0.25, 5)
INSERT INTO emp VALUES (8, 'hal', 'eng', 6100, 0.0, 1)
-- Hand-written. WHERE.
SELECT name FROM emp WHERE id = 3
SELECT name FROM emp WHERE salary > 4000
SELECT name FROM emp WHERE salary >= 3900
SELECT name FROM emp WHERE salary < 3900
SELECT name FROM emp WHERE salary <= 3900
SELECT name FROM emp WHERE salary <> 3900
SELECT name FROM emp WHERE salary != 3900
SELECT name FROM emp WHERE dept = 'eng'
SELECT name FROM emp WHERE dept = 'ENG'
SELECT name FROM emp WHERE dept = 'eng' AND salary > 5000
SELECT name FROM emp WHERE dept = 'eng' OR dept = 'ops'
SELECT name FROM emp WHERE NOT dept = 'eng'
SELECT name FROM emp WHERE dept = 'eng' OR dept = 'ops' AND salary > 4000
SELECT name FROM emp WHERE (dept = 'eng' OR dept = 'ops') AND salary > 4000
SELECT name FROM emp WHERE salary BETWEEN 3000 AND 4100
SELECT name FROM emp WHERE salary NOT BETWEEN 3000 AND 4100
SELECT name FROM emp WHERE dept IN ('eng', 'sales')
SELECT name FROM emp WHERE dept NOT IN ('eng', 'sales')
SELECT name FROM emp WHERE id IN (1, 3, 5, 99)
SELECT name FROM emp WHERE name LIKE 'A%'
SELECT name FROM emp WHERE name LIKE '%o'
SELECT name FROM emp WHERE name LIKE '_o'
SELECT name FROM emp WHERE name LIKE 'h%'
SELECT name FROM emp WHERE name LIKE 'H%'
SELECT name FROM emp WHERE name NOT LIKE '%a%'
SELECT name FROM emp WHERE name LIKE '%'
SELECT name FROM emp WHERE 1
SELECT name FROM emp WHERE 0
SELECT name FROM emp WHERE 1 = 1
SELECT name FROM emp WHERE id
SELECT name FROM emp WHERE id - 1
SELECT name FROM emp WHERE salary / 1000 = 3
SELECT name FROM emp WHERE id = boss
SELECT name FROM emp WHERE id > boss
SELECT name FROM emp WHERE name > 'Di'
SELECT name FROM emp WHERE name < 'a'
SELECT name FROM emp WHERE bonus > 0.1
SELECT name FROM emp WHERE bonus = 0
SELECT name FROM emp WHERE salary = 3900.0
SELECT name FROM emp WHERE id = '3'
SELECT name FROM emp WHERE name = 3
SELECT name FROM emp WHERE emp.id = 2
SELECT e.name FROM emp e WHERE e.dept = 'ops'
SELECT name FROM emp WHERE missing = 1
SELECT id, name FROM emp WHERE id % 2 = 0 AND NOT (salary < 4000)
SELECT name FROM emp WHERE length(name) = 2
SELECT name FROM emp WHERE upper(name) = 'HAL'
SELECT name FROM emp WHERE CASE WHEN salary > 4000 THEN 1 ELSE 0 END
