-- Hollow bounty candidate: % must cast TEXT operands to INTEGER by integer
-- prefix (like CAST AS INTEGER), not via full numeric conversion first.
-- SQLite: '1e2' % 2 = 1.0  (integer prefix of '1e2' is 1; 1 % 2 = 1, real)
-- Hollow: '1e2' % 2 = 0.0  (converts '1e2' to 100.0 first; 100 % 2 = 0)
-- Also: '1.5e1' % 4 : SQLite 1.0, Hollow 3.0
SELECT '1e2' % 2;
SELECT '1.5e1' % 4;
