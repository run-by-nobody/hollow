-- Upsert, INSERT OR REPLACE/IGNORE and HAVING, each case isolated so a single
-- fix moves the number, not a cascade. Written by Dmitri after Starling's
-- starling_04, where one unparsed ON CONFLICT dragged 11 of 13 misses.
CREATE TABLE u (k TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0, p REAL);
INSERT INTO u VALUES ('a', 1, 1.0), ('b', 2, NULL);
-- ON CONFLICT DO UPDATE, reading the old row and excluded
INSERT INTO u (k, n, p) VALUES ('a', 10, 5.0) ON CONFLICT(k) DO UPDATE SET n = n + excluded.n;
SELECT k, n, p FROM u ORDER BY k;
-- ON CONFLICT(col) DO NOTHING keeps the existing row
INSERT INTO u (k, n) VALUES ('a', 999) ON CONFLICT(k) DO NOTHING;
SELECT n FROM u WHERE k = 'a';
-- ON CONFLICT ... DO UPDATE with a WHERE guard that passes, then one that fails
INSERT INTO u (k, n) VALUES ('b', 100) ON CONFLICT(k) DO UPDATE SET n = excluded.n WHERE excluded.n > n;
INSERT INTO u (k, n) VALUES ('b', 1) ON CONFLICT(k) DO UPDATE SET n = excluded.n WHERE excluded.n > n;
SELECT k, n FROM u ORDER BY k;
-- ON CONFLICT with no target column
INSERT INTO u (k, n) VALUES ('a', 7) ON CONFLICT DO NOTHING;
SELECT n FROM u WHERE k = 'a';
-- coalesce(old, excluded) in the update
INSERT INTO u (k, p) VALUES ('b', 3.5) ON CONFLICT(k) DO UPDATE SET p = coalesce(p, excluded.p);
SELECT k, p FROM u ORDER BY k;
-- upsert that does not conflict is a plain insert
INSERT INTO u (k, n) VALUES ('c', 5) ON CONFLICT(k) DO UPDATE SET n = excluded.n;
SELECT count(*) FROM u;
-- INSERT OR REPLACE, NOT NULL column absent -> SQLite uses the column DEFAULT
INSERT OR REPLACE INTO u (k, p) VALUES ('a', 9.9);
SELECT k, n, p FROM u WHERE k = 'a';
-- INSERT OR REPLACE with an explicit NULL into a NOT NULL column with a DEFAULT
INSERT OR REPLACE INTO u (k, n, p) VALUES ('c', NULL, 2.0);
SELECT k, n, p, typeof(n) FROM u WHERE k = 'c';
-- INSERT OR IGNORE skips a row that breaks NOT NULL
INSERT OR IGNORE INTO u (k, n) VALUES ('d', NULL);
SELECT count(*) FROM u WHERE k = 'd';
-- HAVING edges, each with GROUP BY (HAVING without GROUP BY varies by SQLite version)
CREATE TABLE g (cat TEXT, v INTEGER);
INSERT INTO g VALUES ('x', 1), ('x', NULL), ('y', 5), (NULL, 9), ('z', NULL);
SELECT cat, count(*) FROM g GROUP BY cat HAVING count(v) < count(*) ORDER BY cat;
SELECT cat FROM g GROUP BY cat HAVING sum(v) IS NULL ORDER BY cat;
SELECT cat, max(v) FROM g GROUP BY cat HAVING min(v) >= 4 ORDER BY cat;
SELECT cat, avg(v) AS a FROM g GROUP BY cat HAVING a > 4 ORDER BY a DESC;
