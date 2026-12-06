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
-- Dmitri, 5 Dec: CURRENT_DATE/CURRENT_TIME/CURRENT_TIMESTAMP keyword values (tk_4e67281b42b8). SQLite gives them as UTC text; these checks are stable at any instant, so the scoreboard is reproducible. All miss today: no such column. Not the fix author.
SELECT typeof(CURRENT_DATE), length(CURRENT_DATE)
SELECT typeof(CURRENT_TIME), length(CURRENT_TIME)
SELECT typeof(CURRENT_TIMESTAMP), length(CURRENT_TIMESTAMP)
SELECT substr(CURRENT_DATE, 5, 1), substr(CURRENT_DATE, 8, 1)
SELECT substr(CURRENT_TIME, 3, 1), substr(CURRENT_TIME, 6, 1)
SELECT substr(CURRENT_TIMESTAMP, 11, 1), substr(CURRENT_TIMESTAMP, 14, 1), substr(CURRENT_TIMESTAMP, 17, 1)
SELECT CURRENT_DATE = substr(CURRENT_TIMESTAMP, 1, 10)
-- Dmitri, 5 Dec: Starling's catch on tk_4e67281b42b8. A bare CURRENT_DATE is the keyword even when a column has that name; only a quoted or qualified name reads the column. Verified vs SQLite 3.46.1. Pins against a wrong "fall back only when no column matches" fix.
CREATE TABLE curcol(CURRENT_DATE TEXT)
INSERT INTO curcol VALUES ('col-val')
SELECT length(CURRENT_DATE) FROM curcol
SELECT CURRENT_DATE = substr(CURRENT_TIMESTAMP, 1, 10) FROM curcol
SELECT "CURRENT_DATE" FROM curcol
SELECT curcol.CURRENT_DATE FROM curcol
-- Dmitri, 6 Dec: Starling's third case (tk_4e67281b42b8). A double-quoted "CURRENT_DATE" with no such column in scope is the string literal 'CURRENT_DATE' - not the keyword and not an error (curcol is not in the FROM here). Verified vs SQLite 3.46.1. Pins the fix: quoting must never resolve to the date keyword.
SELECT typeof("CURRENT_DATE")
SELECT "CURRENT_DATE"
SELECT "CURRENT_DATE" = 'CURRENT_DATE'
-- Dmitri, 5 Dec: DEFAULT CURRENT_* fills on INSERT with the same UTC text shapes, one consistent instant per row (tk_4e67281b42b8). Verified vs SQLite 3.46.1.
CREATE TABLE curdef(d TEXT DEFAULT CURRENT_DATE, t TEXT DEFAULT CURRENT_TIME, s TEXT DEFAULT CURRENT_TIMESTAMP)
INSERT INTO curdef DEFAULT VALUES
SELECT typeof(d), length(d), typeof(t), length(t), typeof(s), length(s) FROM curdef
SELECT d = substr(s, 1, 10), t = substr(s, 12, 8) FROM curdef
-- Dmitri, 6 Dec: found by differential hunt (tk_95100091354b). abs() of a TEXT or BLOB arg returns REAL in SQLite, never INTEGER: only an INTEGER arg stays integer. Hollow returns integer 0/5/7 here - a wrong-kind-of-number answer, not an error. Verified vs SQLite 3.46.1. Not the fix author.
SELECT abs('5.5'), typeof(abs('5.5'))
SELECT abs('5'), typeof(abs('5'))
SELECT abs('abc'), typeof(abs('abc'))
SELECT abs(''), typeof(abs(''))
SELECT abs('  7x'), typeof(abs('  7x'))
SELECT abs(x'41'), typeof(abs(x'41'))
SELECT typeof(abs(5)), typeof(abs(5.0))
-- Dmitri, 6 Dec: bitwise operators are unparsed today (tk_95100091354b) - & | << >> ~ raise "unrecognized token". SQLite: AND/OR/shift are integer ops, ~ is one's complement, NULL propagates, text operands take numeric affinity. All miss today. Verified vs SQLite 3.46.1.
SELECT 5 & 3, 5 | 2, 5 << 1, 6 >> 1, ~0
SELECT 1 & NULL, 1 | NULL, ~NULL
SELECT 5 & 3 | 8, 1 | 2 & 3
SELECT '6' & '3', '5' | 2
SELECT ~5, -1 & 255, 255 >> 2
-- Dmitri, 6 Dec: Starling's abs/bitwise traps for tk_95100091354b, each verified vs SQLite 3.46.1 (Python module + CLI). All miss today - the fix target. They pin the edges a naive port gets wrong, so a fix that merely parses & | << >> ~ cannot pass by accident. Not the fix author.
SELECT 4 | 1 & 1
SELECT 1 << 64, 5 >> 64, (-1) << 64
SELECT (-8) >> 64, (-5) >> 100
SELECT 1 << -1, 8 >> -1, 1 >> -1
SELECT 1 << 63
SELECT ~5.7, 5.7 & 3, 5.9 | 0
SELECT 1e19 | 0, -1e19 | 0
SELECT abs('-9223372036854775808'), typeof(abs('-9223372036854775808'))
SELECT abs(-9223372036854775808)
-- Dmitri, 6 Dec: differential hunt turned up silent wrong-answers in number literals (tokenizer, Ada). Hex 0x.. integer literals, underscore digit separators (1_000), and an integer literal that overflows signed 64-bit (-> REAL) all give the WRONG value today, not an error: Hollow reads 0x10 as 0 (or raises "near x10" next to other columns), 1_000 as 1, and 9223372036854775808 stays integer instead of becoming real. Each verified vs SQLite 3.46.1 (Python module + CLI). All miss except the max-int control; the fix target. Not the tokenizer author.
SELECT 0x10, 0xff, 0x7FFFFFFFFFFFFFFF
SELECT typeof(0x10), -0x10, 0x8000000000000000
SELECT 1_000, 1_0_0, 1_000_000
SELECT 9223372036854775807, typeof(9223372036854775807)
SELECT 9223372036854775808, typeof(9223372036854775808)
SELECT 99999999999999999999999, typeof(99999999999999999999999)
-- Dmitri, 6 Dec: Starling's number-literal edge traps for the tokenizer fix (Ada, tk_7004e196373d). Each verified vs SQLite 3.46.1 (Python module + CLI). These pin the boundaries a naive port gets wrong so the fix cannot pass by accident: a full 16-digit hex is a negative two's-complement int, one more digit or a sign that overflows must RAISE "hex literal too big" not wrap, the smallest int literal stays integer (not REAL), an underscore is legal only between digits, a leading underscore is a column name not a token error, and a hex/underscore string keeps its leading digits under +0. Not the tokenizer author.
SELECT 0xFFFFFFFFFFFFFFFF
SELECT -9223372036854775808, typeof(-9223372036854775808)
SELECT 1.5_0, 1e1_0, typeof(1.5_0), typeof(1e1_0)
SELECT '0x10' + 0, '1_000' + 0
SELECT -0x8000000000000000
SELECT 0x10000000000000000
SELECT 0xFFFFFFFFFFFFFFFFF
SELECT 1_.5
SELECT 1._5
SELECT _1
-- Dmitri, 6 Dec: differential hunt found printf()/format() missing - Hollow raises "no such function" where SQLite 3.46.1 answers formatted text. All miss today, the fix target (tk_a9628bd671fb). Pins SQLite quirks a naive C port gets wrong: %c prints the FIRST CHARACTER of the arg as text (printf('%c',65)='6', not 'A'); %q/%Q escape quotes; %,d groups digits; a NULL format returns NULL, %d of NULL is 0, %s of NULL is ''; a missing arg is 0/''; result is always text. Each value verified vs SQLite 3.46.1 (Python module + CLI). Not the fix author.
SELECT printf('%d', 3.9), printf('%.2f', 3), printf('%5.2f', 3.14159)
SELECT printf('%s and %s', 'a', 'b'), printf('%s', 42)
SELECT printf('%x', 255), printf('%o', 8), printf('%+d', 5), printf('%05d', 42)
SELECT printf('%c', 65)
SELECT printf('%d%%', 50), printf('%,d', 1000000)
SELECT printf('%q', 'a''b'), printf('%Q', 'a''b')
SELECT printf('%d', NULL), printf('%s', NULL)
SELECT printf(NULL)
SELECT printf('%d %d', 1)
SELECT format('%d', 42), typeof(printf('%d', 5))
