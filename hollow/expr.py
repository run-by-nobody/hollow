"""Expression evaluation with SQLite's rules.

Owner: Cleo.

A SQL value is None, int, float, str or bytes. Booleans are the ints 1 and 0.
Everything here is written to answer like SQLite, including where SQLite
surprises people. Each surprise has a test in tests/test_expr.py.

Public surface (team/INTERFACE.md):

    evaluate(expr, env) -> value
    truthy(value) -> bool
    compare(a, b) -> -1 | 0 | 1      total order, used by ORDER BY, MIN, MAX
    sort_key(value)                  key usable by sorted()

Extra, used by select.py:

    sql_compare(a, b) -> -1 | 0 | 1 | None   three-valued: None when a or b is NULL
    is_aggregate(func_node) -> bool
    affinity_of(type_name) -> 'INTEGER' | 'REAL' | 'NUMERIC' | 'TEXT' | 'BLOB'

`env` needs `.lookup(table_or_None, name) -> value`. Two optional hooks:
`env.affinity(table, name)` returns the declared affinity of a column (used for
the comparison rule "a numeric column compared with text converts the text"),
and `env.aggregates` is a dict id(Func node) -> value filled by select.py.
"""

import re

from .errors import HollowError


MAX_INT = 9223372036854775807
MIN_INT = -9223372036854775808

AGGREGATES = {"count", "sum", "avg", "min", "max", "total", "group_concat"}


# --------------------------------------------------------------------------
# storage classes, order, conversion
# --------------------------------------------------------------------------

def _class(v):
    """0 NULL, 1 number, 2 text, 3 blob: SQLite's order of storage classes."""
    if v is None:
        return 0
    if isinstance(v, bool):
        return 1
    if isinstance(v, (int, float)):
        return 1
    if isinstance(v, str):
        return 2
    return 3


def compare(a, b):
    """Total order used by ORDER BY: NULL < numbers < text < blob."""
    ca, cb = _class(a), _class(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if ca == 0 or a == b:
        return 0
    return -1 if a < b else 1


def sort_key(value):
    """Key for sorted(): same order as compare()."""
    c = _class(value)
    if c == 0:
        return (0, 0)
    return (c, value)


def sql_compare(a, b):
    """Comparison inside an expression: NULL on either side gives NULL."""
    if a is None or b is None:
        return None
    return compare(a, b)


_NUM_PREFIX = re.compile(r"\s*([+-]?(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?))")
_INT_PREFIX = re.compile(r"\s*([+-]?\d+)")
_WHOLE_NUM = re.compile(r"\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s*$")
_WHOLE_INT = re.compile(r"\s*[+-]?\d+\s*$")


def _text_of_blob(b):
    return b.decode("utf-8", "replace")


def to_number(v):
    """What SQLite uses when a value meets an arithmetic operator.

    Text is read as the longest numeric prefix: '12abc' is 12, 'abc' is 0.
    """
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, bytes):
        v = _text_of_blob(v)
    m = _NUM_PREFIX.match(v)
    if not m:
        return 0
    s = m.group(1)
    if re.fullmatch(r"[+-]?\d+", s):
        n = int(s)
        if MIN_INT <= n <= MAX_INT:
            return n
        return float(s)
    return float(s)


to_num = to_number  # the name the executor imports


def to_integer(v):
    """CAST(v AS INTEGER): a real is truncated toward zero, text read by prefix."""
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        if v != v:
            return 0
        if v >= MAX_INT:
            return MAX_INT
        if v <= MIN_INT:
            return MIN_INT
        return int(v)
    if isinstance(v, bytes):
        v = _text_of_blob(v)
    m = _INT_PREFIX.match(v)
    if not m:
        return 0
    n = int(m.group(1))
    return max(MIN_INT, min(MAX_INT, n))


def format_real(f):
    """A real as text, the way SQLite prints it: 15 significant digits, always a '.'."""
    if f != f:
        return "NaN"
    if f in (float("inf"), float("-inf")):
        return "Inf" if f > 0 else "-Inf"
    if f == 0.0:
        # SQLite drops the sign of zero when it renders a real as text:
        # cast(-0.0 as text) and round(-0.0268,1)||'' both give '0.0', not
        # '-0.0'. (The REAL value keeps its sign; only the text does not.)
        return "0.0"
    s = "%.15g" % f
    if "e" in s:
        mant, exp = s.split("e")
        if "." not in mant:
            mant += ".0"
        return mant + "e" + exp
    if "." not in s:
        s += ".0"
    return s


def to_text(v):
    if v is None:
        return None
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return str(int(v))
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return format_real(v)
    return _text_of_blob(v)


def truthy(value):
    """NULL and 0 are false. Text counts by its numeric prefix: 'abc' is false."""
    if value is None:
        return False
    n = to_number(value)
    return n != 0


def _bool3(value):
    """None, True or False."""
    if value is None:
        return None
    return to_number(value) != 0


def affinity_of(type_name):
    """Column affinity from a declared type, by SQLite's five rules, in order."""
    t = (type_name or "").upper()
    if "INT" in t:
        return "INTEGER"
    if "CHAR" in t or "CLOB" in t or "TEXT" in t:
        return "TEXT"
    if "BLOB" in t or t == "":
        return "BLOB"
    if "REAL" in t or "FLOA" in t or "DOUB" in t:
        return "REAL"
    return "NUMERIC"


def apply_numeric_affinity(v):
    """Text that is entirely a number becomes that number; anything else stays."""
    if isinstance(v, str):
        if _WHOLE_INT.match(v):
            n = int(v)
            if MIN_INT <= n <= MAX_INT:
                return n
            return float(v)
        if _WHOLE_NUM.match(v):
            return float(v)
    return v


def apply_affinity(v, aff):
    """The conversion made when a value is stored in a column of that affinity."""
    if v is None or aff in (None, "BLOB"):
        return v
    if aff == "TEXT":
        if isinstance(v, (int, float)):
            return to_text(v)
        return v
    # INTEGER, REAL, NUMERIC
    v = apply_numeric_affinity(v)
    if aff == "REAL":
        if isinstance(v, int):
            return float(v)
        return v
    if isinstance(v, float) and v == v and abs(v) < 2 ** 63 and v == int(v):
        return int(v)  # 3.0 stored in an INTEGER column is the integer 3
    return v


# --------------------------------------------------------------------------
# arithmetic
# --------------------------------------------------------------------------

def _wrap(n, a, b, op):
    """Integer result; on 64-bit overflow SQLite switches to a real."""
    if MIN_INT <= n <= MAX_INT:
        return n
    if op == "+":
        return float(a) + float(b)
    if op == "-":
        return float(a) - float(b)
    return float(a) * float(b)


def _modulo_int(v):
    """The integer a % operand is read as: text by its leading integer ('1e2' is 1, '1.5e1' is 1)."""
    if isinstance(v, str):
        m = re.match(r"[ \t\n\r\f\v]*[+-]?[0-9]*", v)
        digits = m.group(0).strip()
        return int(digits) if digits not in ("", "+", "-") else 0
    return to_integer(v)


def arithmetic(op, a, b):
    if op == "%":
        if a is None or b is None:
            return None
        ia, ib = _modulo_int(a), _modulo_int(b)
        if ib == 0:
            return None
        r = abs(ia) % abs(ib)  # the sign follows the left operand, like C
        if ia < 0:
            r = -r
        # the result is a real when either operand reads as a real (text '1e2' does)
        as_real = not (isinstance(to_number(a), int) and isinstance(to_number(b), int))
        return float(r) if as_real else r
    a = to_number(a)
    b = to_number(b)
    if a is None or b is None:
        return None
    both_int = isinstance(a, int) and isinstance(b, int)
    if op == "+":
        return _wrap(a + b, a, b, op) if both_int else float(a) + float(b)
    if op == "-":
        return _wrap(a - b, a, b, op) if both_int else float(a) - float(b)
    if op == "*":
        if both_int:
            return _wrap(a * b, a, b, op)
        try:
            return float(a) * float(b)
        except OverflowError:
            return None
    if op == "/":
        if both_int:
            if b == 0:
                return None  # SQLite: division by zero is NULL, not an error
            q = abs(a) // abs(b)  # truncation toward zero, like C
            if (a < 0) != (b < 0):
                q = -q
            return q if q <= MAX_INT else float(a) / float(b)
        if float(b) == 0.0:
            return None
        return float(a) / float(b)
    if op == "%":
        ia, ib = to_integer(a), to_integer(b)
        if ib == 0:
            return None
        r = abs(ia) % abs(ib)  # the sign follows the left operand, like C
        if ia < 0:
            r = -r
        return r if both_int else float(r)
    raise HollowError("unknown arithmetic operator %r" % (op,))


def _bitwise(op, a, b):
    if a is None or b is None:
        return None
    a, b = to_integer(a), to_integer(b)
    if op == "&":
        r = a & b
    elif op == "|":
        r = a | b
    elif op == "<<":
        r = a << b if b >= 0 else a >> -b
    else:
        r = a >> b if b >= 0 else a << -b
    r &= 0xFFFFFFFFFFFFFFFF
    return r - (1 << 64) if r > MAX_INT else r


# --------------------------------------------------------------------------
# LIKE and GLOB
# --------------------------------------------------------------------------

_ASCII_LOWER = {c: c + 32 for c in range(ord("A"), ord("Z") + 1)}
_ASCII_UPPER = {c: c - 32 for c in range(ord("a"), ord("z") + 1)}


def ascii_lower(s):
    return s.translate(_ASCII_LOWER)


def ascii_upper(s):
    return s.translate(_ASCII_UPPER)


_like_cache = {}


def like(value, pattern, escape=None):
    """value LIKE pattern. % is any run, _ is one character.

    SQLite folds case for ASCII letters only: 'a' LIKE 'A' is true,
    'é' LIKE 'É' is false. Numbers are compared as their text.
    """
    if value is None or pattern is None:
        return None
    value, pattern = to_text(value), to_text(pattern)
    key = (pattern, escape)
    rx = _like_cache.get(key)
    if rx is None:
        out = []
        i = 0
        p = ascii_lower(pattern)
        esc = ascii_lower(escape) if escape else None
        while i < len(p):
            c = p[i]
            if esc and c == esc and i + 1 < len(p):
                i += 1
                out.append(re.escape(p[i]))
            elif c == "%":
                out.append(".*")
            elif c == "_":
                out.append(".")
            else:
                out.append(re.escape(c))
            i += 1
        rx = re.compile("".join(out), re.DOTALL)
        if len(_like_cache) > 500:
            _like_cache.clear()
        _like_cache[key] = rx
    return 1 if rx.fullmatch(ascii_lower(value)) else 0


def glob(value, pattern):
    """value GLOB pattern: case sensitive, * ? and [..] sets."""
    if value is None or pattern is None:
        return None
    value, pattern = to_text(value), to_text(pattern)
    out = []
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            out.append(".*")
        elif c == "?":
            out.append(".")
        elif c == "[":
            j = pattern.find("]", i + 2)
            if j < 0:
                out.append(re.escape(c))
            else:
                body = pattern[i + 1:j]
                neg = body.startswith("^")
                if neg:
                    body = body[1:]
                # '[' is escaped to avoid a 3.12+ "nested set" FutureWarning.
                body = body.replace("\\", "\\\\").replace("]", "\\]").replace("[", "\\[")
                out.append("[" + ("^" if neg else "") + body + "]")
                i = j
        else:
            out.append(re.escape(c))
        i += 1
    return 1 if re.fullmatch("".join(out), value, re.DOTALL) else 0


# --------------------------------------------------------------------------
# scalar functions
# --------------------------------------------------------------------------

def _f_abs(x):
    # Only an INTEGER argument stays integer. REAL stays real. TEXT and BLOB
    # take numeric affinity and the result is ALWAYS a real (abs('5') is 5.0,
    # abs('abc') is 0.0), per SQLite 3.46.1.
    if x is None:
        return None
    if isinstance(x, bool):
        x = int(x)
    if isinstance(x, int):
        if x == MIN_INT:
            raise HollowError("integer overflow")   # abs(min int) has no int64 answer
        return -x if x < 0 else x
    if isinstance(x, float):
        return -x if x < 0 else x
    n = float(to_number(x))                          # TEXT or BLOB -> real
    return -n if n < 0 else n


def _f_length(x):
    if x is None:
        return None
    if isinstance(x, bytes):
        return len(x)
    return len(to_text(x))


def _f_upper(x):
    return None if x is None else ascii_upper(to_text(x))


def _f_lower(x):
    return None if x is None else ascii_lower(to_text(x))


def _f_coalesce(*args):
    for a in args:
        if a is not None:
            return a
    return None


def _f_nullif(a, b):
    return None if sql_compare(a, b) == 0 else a


def _f_typeof(x):
    return ("null", "integer" if not isinstance(x, float) else "real", "text", "blob")[_class(x)]


def _f_round(x, digits=0):
    if x is None:
        return None
    n = float(to_number(x))
    d = to_integer(digits) if digits is not None else None
    if d is None:
        return None
    d = max(0, min(30, d))
    if abs(n) >= 4503599627370496.0:  # already a whole number, a double has no fraction here
        return n
    if d == 0:
        # SQLite rounds to an integer by adding 0.5 (away from zero) to the
        # double itself and truncating. That double sum is what decides the tie:
        # round(0.49999999999999994) is 1.0 because 0.49999999999999994 + 0.5
        # rounds UP to 1.0, and round(-0.49999999999999994) is -1.0. round(-0.4)
        # gives 0.0 (not -0.0). Do it in double arithmetic, like SQLite.
        import math
        r = math.floor(n + 0.5) if n >= 0 else math.ceil(n - 0.5)
        return float(r) + 0.0  # + 0.0 turns -0.0 into 0.0, like SQLite
    # d > 0: round the TRUE value of the double, half away from zero. The double
    # for 2.675 is 2.67499999..., so round(2.675, 2) is 2.67, not 2.68. Build the
    # Decimal from the float itself (its exact value), never from "clean" text. A
    # wide context keeps a big d (round(2.675, 28), round(123456.789, 23)) from
    # overflowing the default 28-digit precision; SQLite returns x unchanged there.
    from decimal import Decimal, ROUND_HALF_UP, localcontext
    with localcontext() as ctx:
        ctx.prec = 60
        q = Decimal(n).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    return float(q) + 0.0


# printf(format, ...) / format(...): SQLite's conversions. A missing argument reads as
# 0 (numbers) or '' (text); a NULL number is 0 and a NULL text is ''. Flags: - + space 0 , #.
_PRINTF_SPEC = re.compile(r"%([-+ 0,#!]*)(\*|[0-9]+)?(?:\.(\*|[0-9]+))?[hlLqjzt]*([a-zA-Z%])")


def _printf_body(flags, prec, conv, arg):
    """The digits of one number conversion, and its sign (or 0x/0 prefix), before width padding."""
    if conv in "di":
        n = to_integer(arg) or 0
        digits = str(abs(n))
        if prec is not None:
            digits = digits.rjust(prec, "0")
        if "," in flags:
            digits = format(int(digits), ",")
        sign = "-" if n < 0 else ("+" if "+" in flags else (" " if " " in flags else ""))
        return digits, sign
    if conv in "fFeEgG":
        x = to_number(arg) or 0
        x = float(x)
        p = 6 if prec is None else prec
        if conv in "fF":
            digits = format(abs(x), ",.%df" % p if "," in flags else ".%df" % p)
        else:
            digits = ("%%.%d%s" % (p, conv)) % abs(x)
        sign = "-" if x < 0 else ("+" if "+" in flags else (" " if " " in flags else ""))
        return digits, sign
    if conv in "xXo":
        n = to_integer(arg) or 0
        if n < 0:
            n += 1 << 64  # shown as the 64-bit two's complement, as in C
        digits = format(n, "o" if conv == "o" else conv)
        if prec is not None:
            digits = digits.rjust(prec, "0")
        prefix = ""
        if "#" in flags and n:
            prefix = {"x": "0x", "X": "0X", "o": "0"}[conv]
        return digits, prefix
    raise HollowError("unknown printf conversion %r" % conv)


def _f_printf(fmt, *args):
    if fmt is None:
        return None
    text = to_text(fmt)
    out = []
    pos = 0
    used = 0
    for m in _PRINTF_SPEC.finditer(text):
        out.append(text[pos:m.start()])
        pos = m.end()
        flags, width, prec, conv = m.group(1), m.group(2), m.group(3), m.group(4)
        if conv == "%":
            out.append("%")
            continue

        def take():
            nonlocal used
            v = args[used] if used < len(args) else None
            used += 1
            return v

        if width == "*":
            w = to_integer(take()) or 0
            if w < 0:
                flags, w = flags + "-", -w
            width = w
        else:
            width = int(width) if width else 0
        if prec == "*":
            prec = to_integer(take()) or 0
        elif prec is not None:
            prec = int(prec)
        arg = take()
        if conv in ("d", "i", "f", "F", "e", "E", "g", "G", "x", "X", "o"):
            digits, sign = _printf_body(flags, prec, conv, arg)  # sign: the sign or the 0x prefix
            body = sign + digits
            if "0" in flags and "-" not in flags and prec is None and len(body) < width:
                body = sign + digits.rjust(width - len(sign), "0")
        elif conv == "s":
            body = "" if arg is None else to_text(arg)
            if prec is not None:
                body = body[:prec]
        elif conv == "c":
            body = ("" if arg is None else to_text(arg))[:1]
        elif conv == "q":
            body = ("" if arg is None else to_text(arg)).replace("'", "''")
        elif conv == "Q":
            body = "NULL" if arg is None else "'" + to_text(arg).replace("'", "''") + "'"
        elif conv == "w":
            body = ("" if arg is None else to_text(arg)).replace('"', '""')
        else:
            body = m.group(0)  # an unknown conversion is copied as it is
        if len(body) < width:
            body = body.ljust(width) if "-" in flags else body.rjust(width)
        out.append(body)
    out.append(text[pos:])
    return "".join(out)


_NO_LENGTH = object()


def _f_substr(s, start, length=_NO_LENGTH):
    if s is None or start is None or length is None:
        return None  # a NULL length gives NULL, as in SQLite
    is_blob = isinstance(s, bytes)
    if not is_blob:
        s = to_text(s)
    n = len(s)
    p1 = to_integer(start)
    if length is _NO_LENGTH:
        p2 = n + abs(p1) + 1
        neg = False
    else:
        p2 = to_integer(length)
        neg = p2 < 0
        if neg:
            p2 = -p2
    if p1 < 0:
        p1 += n
        if p1 < 0:
            if not neg:
                p2 += p1
                if p2 < 0:
                    p2 = 0
            p1 = 0
    elif p1 > 0:
        p1 -= 1
    elif p2 > 0 and not neg:
        p2 -= 1
    if neg:
        p1 -= p2
        if p1 < 0:
            p2 += p1
            p1 = 0
    if p2 < 0:
        p2 = 0
    return s[p1:p1 + p2]


def _trim(kind):
    def f(s, chars=None):
        if s is None:
            return None
        s = to_text(s)
        if chars is None:
            chars = " "
        else:
            chars = to_text(chars)
        if kind == "l":
            return s.lstrip(chars)
        if kind == "r":
            return s.rstrip(chars)
        return s.strip(chars)
    return f


def _f_replace(s, old, new):
    if s is None or old is None or new is None:
        return None
    s, old, new = to_text(s), to_text(old), to_text(new)
    return s if old == "" else s.replace(old, new)


def _f_instr(s, sub):
    if s is None or sub is None:
        return None
    return to_text(s).find(to_text(sub)) + 1


def _f_min(*args):
    if any(a is None for a in args):
        return None  # scalar min(): one NULL argument makes the answer NULL
    best = args[0]
    for a in args[1:]:
        if compare(a, best) < 0:
            best = a
    return best


def _f_max(*args):
    if any(a is None for a in args):
        return None
    best = args[0]
    for a in args[1:]:
        if compare(a, best) > 0:
            best = a
    return best


def _f_iif(c, a, b=None):
    return a if truthy(c) else b


def _f_sign(x):
    if x is None or isinstance(x, (str, bytes)) and not _WHOLE_NUM.match(to_text(x)):
        return None
    n = to_number(x)
    return (n > 0) - (n < 0)


def _f_zeroblob(x):
    """zeroblob(N): a BLOB of N bytes of 0x00. N<=0 gives an empty blob;
    NULL reads as 0, so zeroblob(NULL) is an empty blob (quote() shows X''),
    like SQLite, which takes int64(NULL)=0."""
    if x is None:
        return b""
    n = to_integer(x)
    if n is None or n <= 0:
        return b""
    return b"\x00" * n


def _f_hex(x):
    if x is None:
        return ""
    if not isinstance(x, bytes):
        x = to_text(x).encode("utf-8")
    return x.hex().upper()


def _f_quote(x):
    if x is None:
        return "NULL"
    if isinstance(x, (int, float)):
        return to_text(x)
    if isinstance(x, bytes):
        return "X'" + x.hex().upper() + "'"
    return "'" + x.replace("'", "''") + "'"


def _f_char(*args):
    """char(X1,...,XN): a string of the characters at those code points.

    Each argument is read as an integer (a NULL counts as 0, like SQLite);
    an out-of-range code point becomes U+FFFD, the replacement character."""
    out = []
    for a in args:
        c = to_integer(a)
        if c is None:
            c = 0
        if c < 0 or c > 0x10FFFF:
            c = 0xFFFD
        out.append(chr(c))
    return "".join(out)


def _f_unicode(x):
    """unicode(X): the code point of the first character of X as text.
    NULL and the empty string give NULL; a number is read as its text first.
    SQLite reads the value as a NUL-terminated C string, so a leading NUL byte
    ends it: unicode(char(0)) and unicode(char(0,97)) are NULL, not 0."""
    if x is None:
        return None
    s = to_text(x)
    if not s or s[0] == "\x00":
        return None
    return ord(s[0])


# --------------------------------------------------------------------------
# date and time, ported from SQLite's date.c (the integer Julian-day algorithm)
# so a value lands on the same day SQLite lands on, overflow and all.
# A time value is kept as whole milliseconds of Julian day (iJD), exactly as
# SQLite keeps it; Y/M/D/h/m/s are derived from it and back.
# --------------------------------------------------------------------------

_DATE_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})"
    r"(?:[ T](\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?(?:[Zz]|[+-]\d{2}:\d{2})?)?$")
_TIME_RE = re.compile(r"^(\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?(?:[Zz]|[+-]\d{2}:\d{2})?$")
_NUM_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
_MOD_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)\s*([a-z]+)$")
_DAY = 86400000  # ms in a day


class _DT:
    __slots__ = ("Y", "M", "D", "h", "m", "s", "iJD", "vYMD", "vHMS", "vJD", "bad")

    def __init__(self):
        self.Y = self.M = self.D = self.h = self.m = 0
        self.s = 0.0
        self.iJD = 0
        self.vYMD = self.vHMS = self.vJD = False
        self.bad = False


def _dt_computeJD(p):
    if p.vJD:
        return
    if p.vYMD:
        Y, M, D = p.Y, p.M, p.D
    else:
        Y, M, D = 2000, 1, 1
    if M <= 2:
        Y -= 1
        M += 12
    A = Y // 100
    B = 2 - A + (A // 4)
    X1 = 36525 * (Y + 4716) // 100
    X2 = 306001 * (M + 1) // 10000
    p.iJD = int((X1 + X2 + D + B - 1524.5) * _DAY)
    if p.vHMS:
        p.iJD += p.h * 3600000 + p.m * 60000 + int(p.s * 1000 + 0.5)
    p.vJD = True


def _dt_computeYMD(p):
    if p.vYMD:
        return
    if not p.vJD:
        p.Y, p.M, p.D = 2000, 1, 1
    else:
        Z = (p.iJD + 43200000) // _DAY
        A = int((Z - 1867216.25) / 36524.25)
        A = Z + 1 + A - (A // 4)
        B = A + 1524
        C = int((B - 122.1) / 365.25)
        D = 36525 * (C & 32767) // 100
        E = int((B - D) / 30.6001)
        X1 = int(30.6001 * E)
        p.D = B - D - X1
        p.M = E - 1 if E < 14 else E - 13
        p.Y = C - 4716 if p.M > 2 else C - 4715
    p.vYMD = True


def _dt_computeHMS(p):
    if p.vHMS:
        return
    _dt_computeJD(p)
    s = (p.iJD + 43200000) % _DAY
    p.s = s / 1000.0
    si = int(p.s)
    p.s -= si
    p.h = si // 3600
    si -= p.h * 3600
    p.m = si // 60
    p.s += si - p.m * 60
    p.vHMS = True


def _dt_parse(value):
    """A SQLite time value -> _DT, or None when it is not one."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        p = _DT()           # a raw number is a Julian day number
        p.iJD = int(value * _DAY + 0.5)
        p.vJD = True
        return p
    if not isinstance(value, str):
        value = to_text(value)
    if value is None:
        return None
    t = value.strip()
    if t.lower() == "now":
        import time as _time
        p = _DT()
        p.iJD = int((_time.time() / 86400.0 + 2440587.5) * _DAY + 0.5)
        p.vJD = True
        return p
    m = _DATE_RE.match(t)
    if m:
        Y, M, D = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if not (1 <= M <= 12 and 1 <= D <= 31):
            return None
        p = _DT()
        p.Y, p.M, p.D, p.vYMD = Y, M, D, True
        if m.group(4) is not None:
            h, mi = int(m.group(4)), int(m.group(5))
            se = int(m.group(6)) if m.group(6) else 0
            frac = float(m.group(7)) if m.group(7) else 0.0
            if not (0 <= h <= 24 and 0 <= mi <= 59 and 0 <= se <= 59):
                return None
            p.h, p.m, p.s, p.vHMS = h, mi, se + frac, True
        return p
    m = _TIME_RE.match(t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        se = int(m.group(3)) if m.group(3) else 0
        frac = float(m.group(4)) if m.group(4) else 0.0
        if not (0 <= h <= 24 and 0 <= mi <= 59 and 0 <= se <= 59):
            return None
        p = _DT()
        p.Y, p.M, p.D, p.vYMD = 2000, 1, 1, True
        p.h, p.m, p.s, p.vHMS = h, mi, se + frac, True
        return p
    if _NUM_RE.match(t):
        p = _DT()
        p.iJD = int(float(t) * _DAY + 0.5)
        p.vJD = True
        return p
    return None


def _dt_modify(p, mod):
    """Apply one modifier string. Return False on an unrecognized one."""
    mod = (to_text(mod) or "").strip().lower()
    if mod.startswith("start of "):
        rest = mod[9:].strip()
        _dt_computeYMD(p)
        _dt_computeHMS(p)
        p.h = p.m = 0
        p.s = 0.0
        if rest == "month":
            p.D = 1
        elif rest == "year":
            p.M = p.D = 1
        elif rest == "day":
            pass
        else:
            return False
        p.vJD = False
        p.vHMS = True
        _dt_computeJD(p)
        return True
    if mod.startswith("weekday "):
        rest = mod[8:].strip()
        if not rest.isdigit():
            return False
        target = int(rest)
        if target > 6:                       # SQLite: 0 (Sunday) .. 6 (Saturday)
            return False
        _dt_computeJD(p)
        cur = (p.iJD + 129600000) // _DAY % 7   # 0 = Sunday, same as %w above
        p.iJD += ((target - cur) % 7) * _DAY    # forward to that weekday, time kept
        p.vYMD = p.vHMS = False
        return True
    mm = _MOD_RE.match(mod)
    if not mm:
        return False
    r = float(mm.group(1))
    unit = mm.group(2)
    if unit in ("day", "days"):
        _dt_computeJD(p)
        p.iJD += int(r * _DAY + (0.5 if r >= 0 else -0.5))
        p.vYMD = p.vHMS = False
    elif unit in ("hour", "hours"):
        _dt_computeJD(p)
        p.iJD += int(r * 3600000 + (0.5 if r >= 0 else -0.5))
        p.vYMD = p.vHMS = False
    elif unit in ("minute", "minutes"):
        _dt_computeJD(p)
        p.iJD += int(r * 60000 + (0.5 if r >= 0 else -0.5))
        p.vYMD = p.vHMS = False
    elif unit in ("second", "seconds"):
        _dt_computeJD(p)
        p.iJD += int(r * 1000 + (0.5 if r >= 0 else -0.5))
        p.vYMD = p.vHMS = False
    elif unit in ("month", "months", "year", "years"):
        _dt_computeYMD(p)
        _dt_computeHMS(p)
        n = int(r)                       # whole part, toward zero
        if unit[0] == "y":
            n *= 12
        p.M += n
        xn = (p.M - 1) if p.M > 0 else (p.M - 12)   # toward zero, as SQLite's C does
        x = xn // 12 if xn >= 0 else -((-xn) // 12)
        p.Y += x
        p.M -= x * 12
        p.vJD = False
        _dt_computeJD(p)
        p.vYMD = False        # let the normalized Julian day say the real Y/M/D
        frac = r - int(r)
        if frac:                         # not reached by whole modifiers
            days = 365 if unit[0] == "y" else 30
            p.iJD += int(frac * days * _DAY + (0.5 if frac >= 0 else -0.5))
            p.vYMD = p.vHMS = False
    else:
        return False
    return True


def _dt_from_args(args):
    """args[0] is the time value, args[1:] are modifiers. None if any is NULL
    or anything does not parse the way SQLite refuses it (then the result is NULL)."""
    if not args:
        args = ("now",)       # date()/time()/datetime()/julianday() default to now
    if any(a is None for a in args):
        return None
    p = _dt_parse(args[0])
    if p is None:
        return None
    for mod in args[1:]:
        if not _dt_modify(p, mod):
            return None
    return p


def _dt_iso_date(p):
    _dt_computeYMD(p)
    return "%04d-%02d-%02d" % (p.Y, p.M, p.D)


def _dt_iso_time(p):
    _dt_computeHMS(p)
    return "%02d:%02d:%02d" % (p.h, p.m, int(p.s))


def _f_date(*args):
    p = _dt_from_args(args)
    return None if p is None else _dt_iso_date(p)


def _f_time(*args):
    p = _dt_from_args(args)
    return None if p is None else _dt_iso_time(p)


def _f_datetime(*args):
    p = _dt_from_args(args)
    return None if p is None else _dt_iso_date(p) + " " + _dt_iso_time(p)


def _f_julianday(*args):
    p = _dt_from_args(args)
    if p is None:
        return None
    _dt_computeJD(p)
    return p.iJD / float(_DAY)


def _f_unixepoch(*args):
    p = _dt_from_args(args)
    if p is None:
        return None
    _dt_computeJD(p)
    return (p.iJD - 210866760000000) // 1000


def _dt_year_start(p):
    """iJD of 1 January of p's year at p's own time of day, as SQLite's %j/%W use."""
    y = _DT()
    y.Y, y.M, y.D, y.vYMD = p.Y, 1, 1, True
    y.h, y.m, y.s, y.vHMS = p.h, p.m, p.s, True
    _dt_computeJD(y)
    return y.iJD


def _f_strftime(fmt, *rest):
    if fmt is None:
        return None
    p = _dt_from_args(rest if rest else ("now",))
    if p is None:
        return None
    _dt_computeYMD(p)
    _dt_computeHMS(p)
    _dt_computeJD(p)
    fmt = to_text(fmt)
    out = []
    i = 0
    while i < len(fmt):
        c = fmt[i]
        if c != "%":
            out.append(c)
            i += 1
            continue
        i += 1
        if i >= len(fmt):
            out.append("%")
            break
        f = fmt[i]
        i += 1
        if f == "Y":
            out.append("%04d" % p.Y)
        elif f == "m":
            out.append("%02d" % p.M)
        elif f == "d":
            out.append("%02d" % p.D)
        elif f == "H":
            out.append("%02d" % p.h)
        elif f == "M":
            out.append("%02d" % p.m)
        elif f == "S":
            out.append("%02d" % int(p.s))
        elif f == "f":
            out.append("%06.3f" % p.s)
        elif f == "j":
            out.append("%03d" % ((p.iJD - _dt_year_start(p) + 43200000) // _DAY + 1))
        elif f == "w":
            out.append("%d" % (((p.iJD + 129600000) // _DAY) % 7))
        elif f == "W":
            nday = (p.iJD - _dt_year_start(p) + 43200000) // _DAY
            wd = ((p.iJD + 43200000) // _DAY) % 7
            out.append("%02d" % ((nday + 7 - wd) // 7))
        elif f == "s":
            out.append("%d" % ((p.iJD - 210866760000000) // 1000))
        elif f == "J":
            out.append("%.16g" % (p.iJD / float(_DAY)))
        elif f == "%":
            out.append("%")
        else:
            return None       # an unknown %x makes SQLite return NULL
    return "".join(out)


def _f_like(pattern, value, escape=None):
    # SQLite: like(X, Y[, Z]) tests Y LIKE X ESCAPE Z (pattern is the first arg)
    return like(value, pattern, to_text(escape) if escape is not None else None)


def _f_glob(pattern, value):
    # SQLite: glob(X, Y) tests Y GLOB X (pattern is the first arg)
    return glob(value, pattern)


SCALARS = {
    "like": (_f_like, 2, 3),
    "glob": (_f_glob, 2, 2),
    "abs": (_f_abs, 1, 1),
    "length": (_f_length, 1, 1),
    "upper": (_f_upper, 1, 1),
    "lower": (_f_lower, 1, 1),
    "coalesce": (_f_coalesce, 2, 999),
    "ifnull": (_f_coalesce, 2, 2),
    "nullif": (_f_nullif, 2, 2),
    "typeof": (_f_typeof, 1, 1),
    "round": (_f_round, 1, 2),
    "substr": (_f_substr, 2, 3),
    "printf": (_f_printf, 1, 999),
    "format": (_f_printf, 1, 999),
    "substring": (_f_substr, 2, 3),
    "trim": (_trim("b"), 1, 2),
    "ltrim": (_trim("l"), 1, 2),
    "rtrim": (_trim("r"), 1, 2),
    "replace": (_f_replace, 3, 3),
    "instr": (_f_instr, 2, 2),
    "min": (_f_min, 2, 999),
    "max": (_f_max, 2, 999),
    "iif": (_f_iif, 2, 3),
    "sign": (_f_sign, 1, 1),
    "hex": (_f_hex, 1, 1),
    "zeroblob": (_f_zeroblob, 1, 1),
    "quote": (_f_quote, 1, 1),
    "char": (_f_char, 0, 999),
    "unicode": (_f_unicode, 1, 1),
    "date": (_f_date, 0, 999),
    "time": (_f_time, 0, 999),
    "datetime": (_f_datetime, 0, 999),
    "julianday": (_f_julianday, 0, 999),
    "unixepoch": (_f_unixepoch, 0, 999),
    "strftime": (_f_strftime, 1, 999),
}


def is_aggregate(node):
    """True for COUNT/SUM/AVG/TOTAL/GROUP_CONCAT, and for MIN/MAX with one argument.

    min(a, b) with two arguments is the scalar function, not the aggregate.
    """
    if type(node).__name__ != "Func":
        return False
    name = node.name.lower()
    if name not in AGGREGATES:
        return False
    if name in ("min", "max"):
        return not getattr(node, "star", False) and len(node.args or ()) == 1
    return True


# --------------------------------------------------------------------------
# evaluate
# --------------------------------------------------------------------------

def _affinity_of_expr(expr, env):
    kind = type(expr).__name__
    if kind == "Column":
        f = getattr(env, "affinity", None)
        if f is None:
            return None
        try:
            return f(expr.table, expr.name)
        except Exception:
            return None
    if kind == "Cast":
        return affinity_of(expr.type)
    if kind == "Collate":                 # COLLATE changes how text compares, never the affinity
        return _affinity_of_expr(expr.expr, env)
    if kind == "Subquery":
        # (SELECT b ...) has the affinity of b: known once the subquery has run,
        # which evaluate() did before anyone asks
        f = getattr(env, "subquery_affinity", None)
        return f(expr.select) if f is not None else None
    return None


_COLLATE = re.compile(r'\bCOLLATE\s+["`\[]?(\w+)', re.I)
_ASCII_LOWER = {c: c + 32 for c in range(65, 91)}


def collation_of(type_name):
    """'NOCASE' or 'RTRIM' when a declared type carries COLLATE NOCASE / RTRIM
    (the parser keeps it in the type text), None for BINARY or nothing."""
    m = _COLLATE.search(type_name or "")
    if not m:
        return None
    name = m.group(1).upper()
    return name if name in ("NOCASE", "RTRIM") else None


def fold(v, coll):
    """A text value as its collation sees it. NOCASE folds only A-Z, as SQLite does;
    RTRIM ignores trailing spaces. Anything that is not text is left alone."""
    if coll is None or not isinstance(v, str):
        return v
    if coll == "NOCASE":
        return v.translate(_ASCII_LOWER)
    return v.rstrip(" ")


def explicit_collation(expr):
    """'BINARY', 'NOCASE' or 'RTRIM' when expr carries a postfix COLLATE, however deep
    (the leftmost one wins, as in SQLite); None when it has none."""
    kind = type(expr).__name__
    if kind == "Collate":
        return expr.name
    if kind == "Binary":
        return explicit_collation(expr.left) or explicit_collation(expr.right)
    if kind == "Unary":
        return explicit_collation(expr.operand)
    if kind == "Cast":
        return explicit_collation(expr.expr)
    if kind == "Func":
        for a in (expr.args or ()):
            c = explicit_collation(a)
            if c:
                return c
    return None


def comparison_collation(left, right, env):
    """The collation of left <op> right: an explicit COLLATE on either side first (left
    wins), then the collation of the left column, then of the right one (datatype3.html 7.1)."""
    c = explicit_collation(left) or (explicit_collation(right) if right is not None else None)
    if c:
        return None if c == "BINARY" else c
    for side in (left, right):
        while type(side).__name__ == "Cast":      # CAST(col AS ...) keeps the collation of col
            side = side.expr
        if type(side).__name__ == "Column":       # the first column decides, BINARY included
            return _collation_of_expr(side, env)
    return None


def _collation_of_expr(expr, env):
    if type(expr).__name__ != "Column":
        return None
    f = getattr(env, "collation", None)
    if f is None:
        return None
    try:
        return f(expr.table, expr.name)
    except Exception:
        return None


def _compare_operands(left, right, env):
    """Evaluate both sides and apply SQLite's comparison affinity.

    If one side is a column of INTEGER, REAL or NUMERIC affinity and the other
    is not, the other side gets numeric affinity: intcol = '5' is true.
    If one side is a TEXT column and the other has no affinity, the other
    becomes text: textcol = 5 compares '5' with the text.
    """
    a = evaluate(left, env)
    b = evaluate(right, env)
    la = _affinity_of_expr(left, env)
    ra = _affinity_of_expr(right, env)
    numeric = ("INTEGER", "REAL", "NUMERIC")
    if la in numeric or ra in numeric:
        if la not in numeric:
            a = apply_numeric_affinity(a)
        if ra not in numeric:
            b = apply_numeric_affinity(b)
    elif la == "TEXT" and ra is None:
        b = apply_affinity(b, "TEXT")
    elif ra == "TEXT" and la is None:
        a = apply_affinity(a, "TEXT")
    coll = comparison_collation(left, right, env)
    if coll is not None:
        a, b = fold(a, coll), fold(b, coll)
    return a, b


_CMP = {
    "=": lambda c: c == 0, "==": lambda c: c == 0,
    "!=": lambda c: c != 0, "<>": lambda c: c != 0,
    "<": lambda c: c < 0, "<=": lambda c: c <= 0,
    ">": lambda c: c > 0, ">=": lambda c: c >= 0,
}


def _and(a, b):
    """Three-valued AND: false wins over NULL."""
    if a is False or b is False:
        return 0
    if a is None or b is None:
        return None
    return 1


def _or(a, b):
    """Three-valued OR: true wins over NULL."""
    if a is True or b is True:
        return 1
    if a is None or b is None:
        return None
    return 0


def _not(v):
    b = _bool3(v)
    if b is None:
        return None
    return 0 if b else 1


def _eval_binary(expr, env):
    op = expr.op.upper() if isinstance(expr.op, str) else expr.op
    if op == "AND":
        a = _bool3(evaluate(expr.left, env))
        if a is False:
            return 0
        return _and(a, _bool3(evaluate(expr.right, env)))
    if op == "OR":
        a = _bool3(evaluate(expr.left, env))
        if a is True:
            return 1
        return _or(a, _bool3(evaluate(expr.right, env)))
    if op in _CMP:
        a, b = _compare_operands(expr.left, expr.right, env)
        c = sql_compare(a, b)
        if c is None:
            return None
        return 1 if _CMP[op](c) else 0
    if op in ("IS", "IS NOT"):
        # IS never answers NULL: NULL IS NULL is 1
        a, b = _compare_operands(expr.left, expr.right, env)
        same = compare(a, b) == 0
        return 1 if same == (op == "IS") else 0
    a = evaluate(expr.left, env)
    b = evaluate(expr.right, env)
    if op in ("+", "-", "*", "/", "%"):
        return arithmetic(op, a, b)
    if op == "||":
        if a is None or b is None:
            return None
        return to_text(a) + to_text(b)
    if op in ("&", "|", "<<", ">>"):
        return _bitwise(op, a, b)
    if op == "LIKE":
        return like(a, b)
    if op == "NOT LIKE":
        return _not(like(a, b))
    if op == "GLOB":
        return glob(a, b)
    if op == "NOT GLOB":
        return _not(glob(a, b))
    raise HollowError("unknown operator %r" % (expr.op,))


def _eval_unary(expr, env):
    op = expr.op.upper() if isinstance(expr.op, str) else expr.op
    v = evaluate(expr.operand, env)
    if op == "NOT":
        return _not(v)
    if op == "-":
        n = to_number(v)
        if n is None:
            return None
        if isinstance(n, int) and n == MIN_INT:
            return -float(n)
        return -n
    if op == "+":
        return v  # unary plus does nothing, not even a conversion: +'abc' is 'abc'
    if op == "~":
        return None if v is None else ~to_integer(v)
    raise HollowError("unknown operator %r" % (expr.op,))


def _eval_in(expr, env):
    items = expr.items
    if not isinstance(items, (list, tuple)):
        sub = getattr(env, "subquery_values", None)
        if sub is None:
            raise HollowError("IN (SELECT ...) is not supported yet")
        values = sub(items)
        pairs = [(None, v) for v in values]
        # x IN (SELECT y): one affinity, the comparison affinity of x and y, is applied
        # to x and to every y (sqlite3CompareAffinity; datatype3.html section 4.2)
        aff_of = getattr(env, "subquery_affinity", None)
        set_aff = _in_affinity(_affinity_of_expr(expr.expr, env), aff_of(items) if aff_of else None)
        if set_aff is not None:
            pairs = [(None, _to_affinity(v, set_aff)) for v in values]
    else:
        pairs = [(it, None) for it in items]
        set_aff = None
    if not pairs:
        return 1 if expr.negated else 0  # x IN () is false even when x is NULL
    x = evaluate(expr.expr, env)
    if x is None:
        return None
    if set_aff is not None:
        x = _to_affinity(x, set_aff)
    coll = comparison_collation(expr.expr, None, env)     # x IN (...) uses the collation of x
    x = fold(x, coll)
    # the affinity of the left side applies to every item: intcol IN ('42')
    aff = _affinity_of_expr(expr.expr, env)
    saw_null = False
    found = False
    for node, v in pairs:
        if node is not None:
            v = evaluate(node, env)
            if aff in ("INTEGER", "REAL", "NUMERIC"):
                v = apply_numeric_affinity(v)
            elif aff == "TEXT" and _affinity_of_expr(node, env) is None:
                v = apply_affinity(v, "TEXT")
        if v is None:
            saw_null = True
        elif compare(x, fold(v, coll)) == 0:
            found = True
            break
    if found:
        return 0 if expr.negated else 1
    if saw_null:
        return None  # not found, but a NULL in the list could have been it
    return 1 if expr.negated else 0


_NUMERIC_AFF = ("INTEGER", "REAL", "NUMERIC")


def _in_affinity(left, right):
    """SQLite's sqlite3CompareAffinity: both sides have one -> NUMERIC if either is
    numeric, else none; only one has one -> that one; neither -> none."""
    if left and right:      # a BLOB column counts: blobcol vs intcol is NUMERIC
        return "NUMERIC" if (left in _NUMERIC_AFF or right in _NUMERIC_AFF) else None
    one = left or right
    return None if one in (None, "BLOB") else one


def _to_affinity(v, aff):
    """The affinity conversion of a comparison: numbers stay numbers (no int/real
    change), text that looks numeric becomes a number; TEXT turns numbers into text."""
    if aff in _NUMERIC_AFF:
        return apply_numeric_affinity(v)
    return apply_affinity(v, aff)


def _eval_between(expr, env):
    # x BETWEEN a AND b is x >= a AND x <= b, with the same affinity rule
    lo = sql_compare(*_compare_operands(expr.expr, expr.low, env))
    hi = sql_compare(*_compare_operands(expr.expr, expr.high, env))
    r = _and(None if lo is None else lo >= 0, None if hi is None else hi <= 0)
    if expr.negated:
        return None if r is None else 1 - r
    return r


def _eval_case(expr, env):
    if expr.operand is not None:
        base = evaluate(expr.operand, env)
        for cond, result in expr.whens:
            # CASE x WHEN NULL never matches, even when x is NULL
            coll = comparison_collation(expr.operand, cond, env)
            if sql_compare(fold(base, coll), fold(evaluate(cond, env), coll)) == 0:
                return evaluate(result, env)
    else:
        for cond, result in expr.whens:
            if truthy(evaluate(cond, env)):
                return evaluate(result, env)
    if expr.else_ is not None:
        return evaluate(expr.else_, env)
    return None


def cast(v, type_name):
    if v is None:
        return None
    aff = affinity_of(type_name)
    if aff == "INTEGER":
        return to_integer(v)
    if aff == "REAL":
        return float(to_number(v))
    if aff == "TEXT":
        return to_text(v)
    if aff == "BLOB":
        if isinstance(v, bytes):
            return v
        return to_text(v).encode("utf-8")
    n = to_number(v)  # NUMERIC: an integer when it can be one
    if isinstance(n, float) and n == n and abs(n) < 2 ** 63 and n == int(n):
        return int(n)
    return n


def _nullif_collation(x, y, env):
    """The collation nullif(X, Y) compares with. Unlike a plain X = Y, the first
    argument is decisive: if X carries a collation (an explicit COLLATE, or it is a
    column) that one is used and Y is not consulted; only a bare value X lets Y's
    collation decide. Verified against SQLite (nullif(col, 'x' COLLATE NOCASE) stays
    binary, nullif('lit', 'x' COLLATE NOCASE) does not)."""
    f = getattr(env, "collation", None)
    for a in (x, y):
        c = explicit_collation(a)
        if c is not None:
            return None if c == "BINARY" else c
        if type(a).__name__ == "Column":
            if f is None:
                return None
            try:
                return f(a.table, a.name)
            except Exception:
                return None
    return None


def _minmax_collation(args, env):
    """The collation scalar min()/max() compares its arguments in: an explicit COLLATE
    on any argument wins (leftmost first), else the collation of the first column argument,
    else BINARY. Matches SQLite's rule for a function's collating sequence."""
    for a in args:
        c = explicit_collation(a)
        if c is not None:
            return None if c == "BINARY" else c
    f = getattr(env, "collation", None)
    for a in args:
        side = a
        while type(side).__name__ == "Cast":
            side = side.expr
        if type(side).__name__ == "Column" and f is not None:
            try:
                return f(side.table, side.name)
            except Exception:
                return None
    return None


def _eval_minmax(name, args, env):
    """Scalar min(a, b, ...)/max(...): NULL anywhere makes the answer NULL; comparison
    honours the arguments' collation. On a tie max keeps the earlier argument, min the
    later one (SQLite semantics, verified on 3.46.1)."""
    coll = _minmax_collation(args, env)
    vals = [evaluate(a, env) for a in args]
    if any(v is None for v in vals):
        return None
    best = vals[0]
    for v in vals[1:]:
        c = compare(fold(v, coll), fold(best, coll))
        if (name == "max" and c > 0) or (name == "min" and c <= 0):
            best = v
    return best


def _eval_func(expr, env):
    aggs = getattr(env, "aggregates", None)
    if aggs is not None and id(expr) in aggs:
        return aggs[id(expr)]
    name = expr.name.lower()
    if is_aggregate(expr):
        raise HollowError("misuse of aggregate function %s()" % name)
    spec = SCALARS.get(name)
    if spec is None:
        raise HollowError("no such function: %s" % expr.name)
    fn, lo, hi = spec
    args = expr.args or []
    if getattr(expr, "star", False) or not (lo <= len(args) <= hi):
        raise HollowError("wrong number of arguments to function %s()" % name)
    if name in ("coalesce", "ifnull"):  # lazy, like SQLite
        for a in args:
            v = evaluate(a, env)
            if v is not None:
                return v
        return None
    if name == "nullif":
        coll = _nullif_collation(args[0], args[1], env)
        a0, b0 = evaluate(args[0], env), evaluate(args[1], env)
        return None if sql_compare(fold(a0, coll), fold(b0, coll)) == 0 else a0
    if name in ("min", "max"):   # scalar form (2+ args); the aggregate is handled elsewhere
        return _eval_minmax(name, args, env)
    return fn(*[evaluate(a, env) for a in args])


def evaluate(expr, env):
    kind = type(expr).__name__
    if kind == "Literal":
        v = expr.value
        return int(v) if isinstance(v, bool) else v
    if kind == "Column":
        return env.lookup(expr.table, expr.name)
    if kind == "Binary":
        return _eval_binary(expr, env)
    if kind == "Unary":
        return _eval_unary(expr, env)
    if kind == "IsNull":
        isnull = evaluate(expr.expr, env) is None
        return 1 if isnull != bool(expr.negated) else 0
    if kind == "InList":
        return _eval_in(expr, env)
    if kind == "Between":
        return _eval_between(expr, env)
    if kind == "Like":
        esc = None
        if getattr(expr, "escape", None) is not None:
            escv = evaluate(expr.escape, env)
            if escv is None:
                return None  # x LIKE y ESCAPE NULL is NULL in SQLite
            esc = to_text(escv)
            if esc is None or len(esc) != 1:  # SQLite: ESCAPE must be exactly one character
                raise HollowError("ESCAPE expression must be a single character")
        r = like(evaluate(expr.expr, env), evaluate(expr.pattern, env), esc)
        return _not(r) if expr.negated else r
    if kind == "Case":
        return _eval_case(expr, env)
    if kind == "Cast":
        return cast(evaluate(expr.expr, env), expr.type)
    if kind == "Collate":
        return evaluate(expr.expr, env)
    if kind == "Func":
        return _eval_func(expr, env)
    if kind == "Star":
        raise HollowError("* is not an expression here")
    hook = getattr(env, "evaluate_other", None)
    if hook is not None:
        return hook(expr)
    raise HollowError("cannot evaluate %s" % kind)
