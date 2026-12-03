-- Hand-written by Dmitri, 25 Nov. Independent review of UNION/INTERSECT/EXCEPT and FROM subqueries.
-- Different data, different angles than Cleo's 23/24. Rule: feature corpus can't be only by its author.

-- Setup: employees and departments, integer/text/real/null mix
CREATE TABLE dept (did INTEGER PRIMARY KEY, dname TEXT)
INSERT INTO dept VALUES (1, 'eng'), (2, 'sales'), (3, 'ops'), (4, NULL)
CREATE TABLE emp (eid INTEGER PRIMARY KEY, name TEXT, did INTEGER, salary REAL)
INSERT INTO emp VALUES (1, 'ann', 1, 90000.0), (2, 'bob', 1, 85000.5), (3, 'cam', 2, 70000.0), (4, 'dee', NULL, 60000.0), (5, 'eve', 3, NULL), (6, 'fay', 2, 70000.0)

-- ===== COMPOUND: basics with fresh data =====
-- Simple UNION deduplication
SELECT name FROM emp WHERE did = 1 UNION SELECT name FROM emp WHERE salary > 80000 ORDER BY 1
-- UNION ALL keeps duplicates
SELECT name FROM emp WHERE did = 1 UNION ALL SELECT name FROM emp WHERE salary > 80000 ORDER BY 1
-- INTERSECT finds common
SELECT name FROM emp WHERE did = 1 INTERSECT SELECT name FROM emp WHERE salary > 80000
-- EXCEPT removes
SELECT name FROM emp WHERE did = 1 EXCEPT SELECT name FROM emp WHERE salary < 90000
-- Empty left arm
SELECT name FROM emp WHERE 0 UNION SELECT name FROM emp WHERE did = 2 ORDER BY 1
-- Empty right arm
SELECT name FROM emp WHERE did = 2 UNION SELECT name FROM emp WHERE 0 ORDER BY 1
-- Both arms empty
SELECT name FROM emp WHERE 0 UNION SELECT name FROM emp WHERE 0
-- EXCEPT with no overlap = keep all
SELECT name FROM emp WHERE did = 1 EXCEPT SELECT name FROM emp WHERE did = 2 ORDER BY 1
-- EXCEPT removes everything
SELECT did FROM dept WHERE did <= 2 EXCEPT SELECT did FROM dept WHERE did <= 2
-- INTERSECT with no overlap = empty
SELECT name FROM emp WHERE did = 1 INTERSECT SELECT name FROM emp WHERE did = 2

-- ===== COMPOUND: NULL behavior =====
SELECT did FROM emp UNION SELECT did FROM dept ORDER BY 1
SELECT did FROM emp INTERSECT SELECT did FROM dept ORDER BY 1
SELECT did FROM emp EXCEPT SELECT did FROM dept ORDER BY 1
-- NULL = NULL in UNION dedup
SELECT NULL UNION SELECT NULL UNION ALL SELECT NULL
-- NULL = NULL in INTERSECT
SELECT salary FROM emp WHERE eid = 5 INTERSECT SELECT salary FROM emp WHERE eid = 5
-- NULL != anything in EXCEPT
SELECT salary FROM emp EXCEPT SELECT 90000.0 EXCEPT SELECT 85000.5 EXCEPT SELECT 70000.0 EXCEPT SELECT 60000.0

-- ===== COMPOUND: type affinity across arms =====
-- integer vs text: SQLite compares by affinity
SELECT 1 UNION SELECT '1' UNION SELECT 1.0
SELECT typeof(x) FROM (SELECT 1 AS x UNION SELECT '1' UNION SELECT 1.0) ORDER BY 1
-- text vs integer in INTERSECT
SELECT '2' INTERSECT SELECT 2
-- real vs integer dedup in UNION
SELECT 1.0 UNION SELECT 1
SELECT 2 UNION SELECT 2.0 UNION SELECT '2'
-- mixed columns
SELECT eid, salary FROM emp WHERE eid = 1 UNION SELECT did, did FROM dept WHERE did = 1

-- ===== COMPOUND: ORDER BY / LIMIT edge cases =====
-- ORDER BY alias from first SELECT
SELECT salary AS pay FROM emp WHERE did = 1 UNION SELECT salary FROM emp WHERE did = 2 ORDER BY pay
-- ORDER BY column not in SELECT (should fail)
SELECT name FROM emp UNION SELECT name FROM dept ORDER BY did
-- ORDER BY with expression (should fail on compound)
SELECT salary FROM emp UNION SELECT salary FROM emp ORDER BY salary * 2
-- LIMIT on compound
SELECT did FROM emp UNION ALL SELECT did FROM dept ORDER BY 1 LIMIT 3
SELECT did FROM emp UNION ALL SELECT did FROM dept ORDER BY 1 DESC LIMIT 2 OFFSET 3
-- LIMIT 0
SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 LIMIT 0

-- ===== COMPOUND: precedence (INTERSECT binds tighter) =====
-- A UNION B INTERSECT C = A UNION (B INTERSECT C)
SELECT 1 UNION SELECT 2 INTERSECT SELECT 2 UNION SELECT 3 ORDER BY 1
-- A EXCEPT B INTERSECT C = A EXCEPT (B INTERSECT C)
SELECT 1 EXCEPT SELECT 1 INTERSECT SELECT 2
-- chained EXCEPT
SELECT eid FROM emp EXCEPT SELECT 1 EXCEPT SELECT 2 ORDER BY 1
-- four-way chain
SELECT 1 UNION SELECT 2 UNION ALL SELECT 3 UNION SELECT 4 ORDER BY 1

-- ===== COMPOUND: errors =====
-- column count mismatch
SELECT eid, name FROM emp UNION SELECT did FROM dept
SELECT eid FROM emp INTERSECT SELECT did, dname FROM dept
-- missing right side
SELECT 1 UNION
SELECT 1 EXCEPT
SELECT 1 INTERSECT
-- UNION DISTINCT and EXCEPT ALL not supported by SQLite
SELECT 1 UNION DISTINCT SELECT 2
SELECT 1 INTERSECT ALL SELECT 1
SELECT 1 EXCEPT ALL SELECT 1
-- nested parens around SELECT (SQLite refuses)
SELECT 1 UNION (SELECT 2)
(SELECT 1) UNION SELECT 2

-- ===== COMPOUND: used in DML =====
CREATE TABLE dst (v INTEGER)
INSERT INTO dst SELECT eid FROM emp WHERE did = 1 UNION SELECT did FROM dept WHERE did > 2
SELECT v FROM dst ORDER BY 1
DELETE FROM dst WHERE v IN (SELECT 1 UNION SELECT 2)
SELECT v FROM dst ORDER BY 1
INSERT INTO dst SELECT 10 UNION ALL SELECT 20 UNION ALL SELECT 10
SELECT v FROM dst ORDER BY 1

-- ===== COMPOUND: inside subqueries =====
SELECT name FROM emp WHERE did IN (SELECT 1 UNION SELECT 2) ORDER BY eid
SELECT name FROM emp WHERE salary > ALL (SELECT salary FROM emp WHERE did = 2 UNION SELECT 0)
SELECT name FROM emp WHERE EXISTS (SELECT 1 FROM dept WHERE dept.did = emp.did EXCEPT SELECT 4) ORDER BY eid
SELECT eid, (SELECT min(x) FROM (SELECT did AS x FROM dept UNION ALL SELECT 99) WHERE x > emp.did) FROM emp ORDER BY eid

-- ===== FROM SUBQUERY: basics =====
SELECT * FROM (SELECT 42 AS answer)
SELECT answer + 1 FROM (SELECT 42 AS answer)
SELECT * FROM (SELECT eid, name FROM emp WHERE did = 1) ORDER BY eid
SELECT name FROM (SELECT * FROM emp) WHERE salary > 80000 ORDER BY name
-- alias required or optional
SELECT * FROM (SELECT 1 AS a) s WHERE s.a = 1
SELECT * FROM (SELECT 1 AS a) WHERE a = 1

-- ===== FROM SUBQUERY: column resolution =====
-- inner alias hides outer
SELECT x FROM (SELECT eid AS x FROM emp) ORDER BY x LIMIT 2
-- star expansion
SELECT count(*) FROM (SELECT * FROM emp)
-- expression columns get their expression as name
SELECT "salary * 2" FROM (SELECT salary * 2 FROM emp WHERE eid = 1)
SELECT * FROM (SELECT salary * 2 FROM emp WHERE eid = 1)
-- duplicate column names from join inside
SELECT * FROM (SELECT emp.eid, dept.did FROM emp JOIN dept ON emp.did = dept.did) ORDER BY eid LIMIT 2

-- ===== FROM SUBQUERY: nested =====
SELECT * FROM (SELECT * FROM (SELECT * FROM (SELECT 1 AS deep)))
SELECT deep FROM (SELECT * FROM (SELECT * FROM (SELECT 1 AS deep)))
SELECT count(*) FROM (SELECT * FROM (SELECT * FROM emp WHERE salary IS NOT NULL) WHERE salary > 70000)
-- three levels with different filters
SELECT name FROM (SELECT * FROM (SELECT * FROM emp WHERE did IS NOT NULL) WHERE salary > 60000) WHERE salary < 90000 ORDER BY name

-- ===== FROM SUBQUERY: with aggregates =====
SELECT did, avg_sal FROM (SELECT did, avg(salary) AS avg_sal FROM emp WHERE did IS NOT NULL GROUP BY did) ORDER BY did
SELECT max(avg_sal) FROM (SELECT did, avg(salary) AS avg_sal FROM emp WHERE did IS NOT NULL GROUP BY did)
SELECT did FROM (SELECT did, count(*) AS c FROM emp GROUP BY did HAVING count(*) > 1) ORDER BY did

-- ===== FROM SUBQUERY: joins =====
SELECT e.name, d.dname FROM (SELECT * FROM emp WHERE salary > 70000) e JOIN dept d ON e.did = d.did ORDER BY e.eid
SELECT d.dname, s.total FROM dept d LEFT JOIN (SELECT did, sum(salary) AS total FROM emp GROUP BY did) s ON d.did = s.did ORDER BY d.did
-- cross join of subqueries
SELECT a.eid, b.eid FROM (SELECT eid FROM emp WHERE eid <= 2) a, (SELECT eid FROM emp WHERE eid >= 5) b ORDER BY 1, 2

-- ===== FROM SUBQUERY: correlated (should fail) =====
SELECT * FROM emp e, (SELECT * FROM dept WHERE dept.did = e.did) d

-- ===== FROM SUBQUERY: compound inside FROM =====
SELECT * FROM (SELECT eid FROM emp UNION SELECT did FROM dept) ORDER BY 1
SELECT count(*) FROM (SELECT name FROM emp UNION ALL SELECT dname FROM dept)
SELECT x FROM (SELECT eid AS x FROM emp WHERE eid <= 3 EXCEPT SELECT did FROM dept WHERE did = 1) ORDER BY 1

-- ===== FROM SUBQUERY: used with DML =====
CREATE TABLE dst2 (eid INTEGER, name TEXT)
INSERT INTO dst2 SELECT * FROM (SELECT eid, name FROM emp WHERE did = 1)
SELECT * FROM dst2 ORDER BY eid
UPDATE emp SET salary = salary + 1 WHERE eid IN (SELECT eid FROM (SELECT eid FROM emp WHERE did = 2))
SELECT eid, salary FROM emp WHERE did = 2 ORDER BY eid
DELETE FROM emp WHERE eid IN (SELECT eid FROM (SELECT eid, salary FROM emp WHERE salary IS NULL))
SELECT eid, name FROM emp ORDER BY eid

-- ===== AFFINITY through compound + FROM (the known weak area) =====
-- real column through UNION ALL then compared to text
SELECT x FROM (SELECT salary AS x FROM emp UNION ALL SELECT 1) WHERE x = '1'
SELECT x FROM (SELECT salary AS x FROM emp UNION ALL SELECT 1) WHERE x = 1 ORDER BY 1
-- integer column through UNION then compared to text
SELECT x FROM (SELECT eid AS x FROM emp UNION SELECT 100) WHERE x = '1' ORDER BY 1
-- text through UNION compared to integer
SELECT x FROM (SELECT name AS x FROM emp UNION ALL SELECT 'extra') WHERE x = 1
-- IN subquery with affinity mismatch across compound
SELECT eid FROM emp WHERE eid IN (SELECT salary FROM emp WHERE salary = 1 UNION SELECT '1')
-- mixed type dedup: 1 and '1' and 1.0 through UNION
SELECT x, typeof(x) FROM (SELECT 1 AS x UNION SELECT '1' UNION SELECT 1.0) ORDER BY 1
-- affinity in INTERSECT across types
SELECT typeof(x) FROM (SELECT 1 AS x INTERSECT SELECT 1.0)
SELECT typeof(x) FROM (SELECT 1.0 AS x INTERSECT SELECT 1)
-- EXCEPT with affinity: does '1' match 1?
SELECT x FROM (SELECT 1 AS x EXCEPT SELECT '1')
SELECT x FROM (SELECT '1' AS x EXCEPT SELECT 1)
-- WHERE on compound result with no declared type
SELECT x FROM (SELECT 1 AS x UNION ALL SELECT 'one') WHERE typeof(x) = 'text'
SELECT x FROM (SELECT 1 AS x UNION ALL SELECT 'one') WHERE typeof(x) = 'integer'
-- nested: compound inside FROM, then another WHERE with affinity
SELECT k FROM (SELECT x AS k FROM (SELECT eid AS x FROM emp UNION ALL SELECT '99') WHERE x > 5) ORDER BY 1

-- ===== IN subquery with compound (affinity edge) =====
SELECT name FROM emp WHERE CAST(eid AS TEXT) IN (SELECT '1' UNION SELECT '2') ORDER BY name
SELECT name FROM emp WHERE eid IN (SELECT CAST(name AS INTEGER) FROM dept) ORDER BY name
SELECT did FROM dept WHERE did IN (SELECT eid FROM emp INTERSECT SELECT did FROM dept) ORDER BY 1

-- ===== FROM SUBQUERY: errors =====
SELECT * FROM (SELECT * FROM nosuchtable)
SELECT * FROM (SELECT badcol FROM emp)
SELECT * FROM ()
SELECT * FROM (SELECT 1
SELECT * FROM (SELECT 1) s t
SELECT * FROM (p)
