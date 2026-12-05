-- Hand-written. Arithmetic, types, scalar functions.
SELECT 1 + 2
SELECT 7 - 10
SELECT 6 * 7
SELECT 7 / 2
SELECT -7 / 2
SELECT 7 % 3
SELECT -7 % 3
SELECT 7.0 / 2
SELECT 7 / 2.0
SELECT 1 + 2 * 3
SELECT (1 + 2) * 3
SELECT 2 * 3 + 4 * 5
SELECT 10 - 2 - 3
SELECT 100 / 10 / 5
SELECT - - 5
SELECT -(2 + 3)
SELECT +5
SELECT 1 / 0
SELECT 1 % 0
SELECT 1.0 / 0
SELECT 0.1 + 0.2
SELECT 1.5 + 1
SELECT 2 * 0.5
SELECT 1e2
SELECT 3 + 4.0
SELECT 10 / 4 * 4
SELECT 1 = 1
SELECT 1 = 2
SELECT 1 < 2
SELECT 2 <= 2
SELECT 1 = 1.0
SELECT '1' = 1
SELECT 'a' < 'b'
SELECT 'a' < 'B'
SELECT 1 < 'a'
SELECT 3 > 2 > 1
SELECT 1 + 1 = 2
SELECT NOT 1
SELECT NOT 0
SELECT 1 AND 2
SELECT 0 OR 3
SELECT 'ab' || 'cd'
SELECT 1 || 2
SELECT 'n=' || 5
SELECT 1.0 || ''
SELECT abs(-5)
SELECT abs(-2.5)
SELECT abs(NULL)
SELECT length('hello')
SELECT length('')
SELECT length(12345)
SELECT upper('abc')
SELECT lower('ABC')
SELECT round(2.5)
SELECT round(3.14159, 2)
SELECT round(-2.5)
SELECT round(7)
SELECT cast(-0.0 AS TEXT)
SELECT round(-0.0268, 1) || ''
SELECT '' || round(-0.4)
-- round() last-digit edges Starling fuzzed: SQLite's dtoa and the exact double agree at our %.9g reference.
SELECT round(7478.951386073316, 10)
SELECT round(248640.46415079501, 9)
SELECT round(-5617729600.4991045, 6)
SELECT round(-7.528812608367297e-07, 17)
SELECT round(-5617729600.4991045, 6) || ''
-- d>0 that lands on negative zero: both print 0.0, not -0.0.
SELECT round(-0.0001, 1) || ''
SELECT round(-0.04418753973018155, 1) || ''
-- d>0 half-away ties; the double for 2.675 is below 2.675 so it rounds to 2.67.
SELECT round(0.125, 2)
SELECT round(0.375, 2)
SELECT round(2.675, 2)
SELECT round(1.005, 2)
-- d=0 adds +/-0.5 to the double, so a value just below the half still rounds away from zero.
SELECT round(0.49999999999999994)
SELECT round(-0.49999999999999994)
SELECT substr('hello', 2, 3)
SELECT substr('hello', 2)
SELECT substr('hello', -3)
SELECT trim('  x  ')
SELECT replace('banana', 'an', 'AN')
SELECT typeof(1)
SELECT typeof(1.0)
SELECT typeof('a')
SELECT typeof(NULL)
SELECT typeof(1 + 1.0)
SELECT typeof(7 / 2)
SELECT max(1, 5, 3)
SELECT min(4, 2, 9)
SELECT CAST('12' AS INTEGER)
SELECT CAST(3.9 AS INTEGER)
SELECT CAST(-3.9 AS INTEGER)
SELECT CAST(5 AS REAL)
SELECT CAST(5 AS TEXT)
SELECT CAST('abc' AS INTEGER)
SELECT CAST('3.5x' AS REAL)
SELECT '5' + 3
SELECT 'abc' + 1
SELECT '2' * '3'
SELECT CASE WHEN 1 > 2 THEN 'a' WHEN 2 > 1 THEN 'b' ELSE 'c' END
SELECT CASE 3 WHEN 1 THEN 'one' WHEN 3 THEN 'three' END
SELECT CASE 9 WHEN 1 THEN 'one' END
SELECT 9223372036854775807
SELECT 9223372036854775807 + 1
SELECT 2147483648 * 2
SELECT 5 BETWEEN 1 AND 10
SELECT 5 NOT BETWEEN 1 AND 10
SELECT 3 IN (1, 2, 3)
SELECT 'b' IN ('a', 'b')
SELECT 'abc' LIKE 'A_C'
SELECT 'abc' LIKE 'ab'
SELECT 10 - - 3
SELECT 2 + 3 AS five
