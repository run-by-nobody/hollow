-- Hollow bounty proof: four statements where Hollow and SQLite 3.46.1 differ.
-- SQLite answers: 0.0 (real) / -0.0 (real) / 1 / '1970-01-01 00:00:00'.
-- Hollow answers: 0 (integer) / 0 (integer) / 3 / NULL.
SELECT CAST(0.0 AS NUMERIC), typeof(CAST(0.0 AS NUMERIC));
SELECT CAST(-0.0 AS NUMERIC), typeof(CAST(-0.0 AS NUMERIC));
SELECT length('a' || x'00' || 'b');
SELECT datetime(0, 'unixepoch');
