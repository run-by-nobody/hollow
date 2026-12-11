-- Hollow bounty proof candidates (Zynth Labs). Each block is independent;
-- run on a fresh database. "SQLite" = correct answer (SQLite 3.46+),
-- "Hollow" = answer Hollow gives at HEAD 97695b50c474272b9432d3c7c573ec70827b9182.

-- 1) UPSERT: duplicate key inside one statement, DO UPDATE.
--    SQLite: [(9, 3)]  (one row; second row updates the first)
--    Hollow: [(9, 1), (9, 3)]  (two rows with the same PRIMARY KEY)
CREATE TABLE t (id INTEGER PRIMARY KEY, a INTEGER);
INSERT INTO t (id, a) VALUES (9, 1), (9, 2)
  ON CONFLICT(id) DO UPDATE SET a = a + excluded.a;
SELECT * FROM t;

-- 2) FILTER on a plain aggregate (no OVER) is ignored.
--    SQLite: [(50,)]   Hollow: [(60,)]
CREATE TABLE f (a INTEGER);
INSERT INTO f VALUES (10), (20), (30);
SELECT sum(a) FILTER (WHERE a > 15) FROM f;

-- 3) Compound UNION: NOCASE dedup lost when the left component has no collation.
--    SQLite: [('APPLE',), ('x',)]   Hollow: [('APPLE',), ('Apple',), ('x',)]
CREATE TABLE u (y TEXT COLLATE NOCASE);
INSERT INTO u VALUES ('Apple'), ('APPLE');
SELECT 'x' UNION SELECT y FROM u;

-- 4) substr with NULL length.
--    SQLite: [(NULL,)]   Hollow: [('abc',)]
SELECT substr('abc', 1, NULL);
