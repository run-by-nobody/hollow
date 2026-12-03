CREATE TABLE emp (id INTEGER PRIMARY KEY, name TEXT, dept TEXT, salary INTEGER, bonus REAL, boss INTEGER)
INSERT INTO emp VALUES (1, 'Ana', 'eng', 5200, 0.10, NULL)
INSERT INTO emp VALUES (2, 'Bo', 'eng', 4100, NULL, 1)
INSERT INTO emp VALUES (3, 'Cy', 'ops', 3900, 0.05, 1)
INSERT INTO emp VALUES (4, 'Di', 'ops', 3900, 0.20, 3)
INSERT INTO emp VALUES (5, 'Ed', 'sales', 2800, 0.50, 1)
INSERT INTO emp VALUES (6, 'Flo', NULL, 3100, NULL, 5)
INSERT INTO emp VALUES (7, 'Gus', 'sales', NULL, 0.25, 5)
INSERT INTO emp VALUES (8, 'hal', 'eng', 6100, 0.0, 1)
-- Hand-written. GROUP BY and HAVING.
SELECT dept, count(*) FROM emp GROUP BY dept
SELECT dept, sum(salary) FROM emp GROUP BY dept
SELECT dept, avg(salary) FROM emp GROUP BY dept
SELECT dept, min(salary), max(salary) FROM emp GROUP BY dept
SELECT dept, count(salary), count(bonus) FROM emp GROUP BY dept
SELECT dept, count(*) FROM emp GROUP BY dept ORDER BY dept
SELECT dept, count(*) FROM emp GROUP BY dept ORDER BY count(*) DESC, dept
SELECT dept, count(*) AS n FROM emp GROUP BY dept ORDER BY n, dept
SELECT dept, sum(salary) FROM emp GROUP BY dept ORDER BY 2 DESC
SELECT dept, count(*) FROM emp GROUP BY dept HAVING count(*) > 1
SELECT dept, count(*) FROM emp GROUP BY dept HAVING count(*) > 5
SELECT dept, sum(salary) FROM emp GROUP BY dept HAVING sum(salary) > 7000
SELECT dept, count(*) FROM emp GROUP BY dept HAVING dept IS NOT NULL
SELECT dept FROM emp GROUP BY dept HAVING max(salary) < 4000
SELECT dept FROM emp GROUP BY dept
SELECT dept, count(*) FROM emp WHERE salary > 3000 GROUP BY dept
SELECT dept, count(*) FROM emp WHERE salary > 3000 GROUP BY dept HAVING count(*) = 2 ORDER BY dept
SELECT boss, count(*) FROM emp GROUP BY boss
SELECT boss, count(*) FROM emp GROUP BY boss ORDER BY boss
SELECT salary, count(*) FROM emp GROUP BY salary ORDER BY salary
SELECT dept, boss, count(*) FROM emp GROUP BY dept, boss
SELECT dept, boss, count(*) FROM emp GROUP BY dept, boss ORDER BY dept, boss
SELECT salary / 1000, count(*) FROM emp GROUP BY salary / 1000
SELECT salary / 1000 AS k, count(*) FROM emp GROUP BY k ORDER BY k
SELECT dept, count(*) FROM emp GROUP BY 1 ORDER BY 1
SELECT length(name), count(*) FROM emp GROUP BY length(name) ORDER BY 1
SELECT dept IS NULL, count(*) FROM emp GROUP BY dept IS NULL
SELECT count(*) FROM emp GROUP BY dept
SELECT dept, max(salary) - min(salary) FROM emp GROUP BY dept ORDER BY dept
SELECT dept, sum(salary) * 1.0 / count(*) FROM emp GROUP BY dept ORDER BY dept
SELECT upper(dept), count(*) FROM emp GROUP BY dept ORDER BY dept
SELECT dept, count(DISTINCT salary) FROM emp GROUP BY dept ORDER BY dept
SELECT dept, count(*) FROM emp GROUP BY dept ORDER BY dept LIMIT 2
SELECT dept, total(bonus) FROM emp GROUP BY dept ORDER BY dept
SELECT dept, count(*) FROM emp WHERE id > 100 GROUP BY dept
SELECT e.dept, count(*) FROM emp e GROUP BY e.dept ORDER BY e.dept
SELECT dept, count(*) FROM emp GROUP BY missing
SELECT dept, count(*) FROM emp GROUP BY dept HAVING missing > 1
SELECT CASE WHEN salary >= 4000 THEN 'high' ELSE 'low' END AS band, count(*) FROM emp GROUP BY band ORDER BY band
