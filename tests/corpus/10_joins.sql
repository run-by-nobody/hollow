CREATE TABLE emp (id INTEGER PRIMARY KEY, name TEXT, dept TEXT, salary INTEGER, bonus REAL, boss INTEGER)
INSERT INTO emp VALUES (1, 'Ana', 'eng', 5200, 0.10, NULL)
INSERT INTO emp VALUES (2, 'Bo', 'eng', 4100, NULL, 1)
INSERT INTO emp VALUES (3, 'Cy', 'ops', 3900, 0.05, 1)
INSERT INTO emp VALUES (4, 'Di', 'ops', 3900, 0.20, 3)
INSERT INTO emp VALUES (5, 'Ed', 'sales', 2800, 0.50, 1)
INSERT INTO emp VALUES (6, 'Flo', NULL, 3100, NULL, 5)
INSERT INTO emp VALUES (7, 'Gus', 'sales', NULL, 0.25, 5)
INSERT INTO emp VALUES (8, 'hal', 'eng', 6100, 0.0, 1)
CREATE TABLE dept (code TEXT, title TEXT, floor INTEGER)
INSERT INTO dept VALUES ('eng', 'Engineering', 3), ('ops', 'Operations', 1), ('hr', 'People', 2)
-- Hand-written. Joins.
SELECT emp.name, dept.title FROM emp JOIN dept ON emp.dept = dept.code
SELECT emp.name, dept.title FROM emp INNER JOIN dept ON emp.dept = dept.code
SELECT e.name, d.title FROM emp e JOIN dept d ON e.dept = d.code ORDER BY e.id
SELECT e.name, d.title FROM emp AS e JOIN dept AS d ON e.dept = d.code WHERE d.floor > 1
SELECT name, title FROM emp JOIN dept ON dept = code
SELECT emp.name, dept.title FROM emp LEFT JOIN dept ON emp.dept = dept.code
SELECT emp.name, dept.title FROM emp LEFT OUTER JOIN dept ON emp.dept = dept.code ORDER BY emp.id
SELECT emp.name FROM emp LEFT JOIN dept ON emp.dept = dept.code WHERE dept.code IS NULL
SELECT dept.title, emp.name FROM dept LEFT JOIN emp ON emp.dept = dept.code
SELECT dept.title FROM dept LEFT JOIN emp ON emp.dept = dept.code WHERE emp.id IS NULL
SELECT d.title, count(e.id) FROM dept d LEFT JOIN emp e ON e.dept = d.code GROUP BY d.title ORDER BY d.title
SELECT d.title, count(*) FROM dept d JOIN emp e ON e.dept = d.code GROUP BY d.title ORDER BY d.title
SELECT d.title, sum(e.salary) FROM dept d JOIN emp e ON e.dept = d.code GROUP BY d.title ORDER BY 2 DESC
SELECT count(*) FROM emp, dept
SELECT count(*) FROM emp CROSS JOIN dept
SELECT emp.name, dept.code FROM emp, dept WHERE emp.dept = dept.code
SELECT e.name, d.code FROM emp e, dept d WHERE e.dept = d.code AND d.floor = 3 ORDER BY e.name
SELECT e.name, b.name FROM emp e JOIN emp b ON e.boss = b.id
SELECT e.name, b.name FROM emp e JOIN emp b ON e.boss = b.id ORDER BY e.id
SELECT e.name, b.name FROM emp e LEFT JOIN emp b ON e.boss = b.id ORDER BY e.id
SELECT b.name, count(*) FROM emp e JOIN emp b ON e.boss = b.id GROUP BY b.name ORDER BY b.name
SELECT e.name, b.name, bb.name FROM emp e JOIN emp b ON e.boss = b.id JOIN emp bb ON b.boss = bb.id ORDER BY e.id
SELECT e.name, b.name, bb.name FROM emp e LEFT JOIN emp b ON e.boss = b.id LEFT JOIN emp bb ON b.boss = bb.id ORDER BY e.id
SELECT e.name, d.title FROM emp e JOIN dept d ON e.dept = d.code AND e.salary > 4000
SELECT e.name, d.title FROM emp e LEFT JOIN dept d ON e.dept = d.code AND e.salary > 4000 ORDER BY e.id
SELECT e.name, d.title FROM emp e LEFT JOIN dept d ON e.dept = d.code AND d.floor = 1 ORDER BY e.id
SELECT e.name, d.title FROM emp e JOIN dept d ON e.salary > d.floor * 1500 ORDER BY e.id, d.code
SELECT e.name, d.title FROM emp e JOIN dept d ON 1 = 1 WHERE e.id = 1 ORDER BY d.code
SELECT e.name, d.title FROM emp e JOIN dept d ON 0
SELECT * FROM emp e JOIN dept d ON e.dept = d.code WHERE e.id = 3
SELECT e.*, d.title FROM emp e JOIN dept d ON e.dept = d.code WHERE e.id = 3
SELECT d.* FROM emp e JOIN dept d ON e.dept = d.code WHERE e.id = 3
SELECT DISTINCT d.title FROM emp e JOIN dept d ON e.dept = d.code ORDER BY d.title
SELECT e.name FROM emp e JOIN dept d ON e.dept = d.code ORDER BY d.floor, e.salary DESC, e.id
SELECT e.name FROM emp e JOIN dept d ON e.dept = d.code ORDER BY e.id LIMIT 2
SELECT id FROM emp JOIN dept ON emp.dept = dept.code WHERE code = 'ops'
SELECT name FROM emp e JOIN emp b ON e.boss = b.id
SELECT e.name FROM emp e JOIN nope n ON e.id = n.id
SELECT e.name FROM emp e JOIN dept d ON e.dept = d.nope
SELECT e.name, d.title FROM emp e JOIN dept d USING (dept)
SELECT a.id, b.id FROM emp a JOIN emp b ON a.salary = b.salary AND a.id < b.id
SELECT a.id, b.id FROM emp a, emp b WHERE a.id + 1 = b.id AND a.dept = b.dept ORDER BY a.id
SELECT d.code, e.name FROM dept d LEFT JOIN emp e ON e.dept = d.code AND e.name LIKE '%y' ORDER BY d.code
