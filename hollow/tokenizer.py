"""SQL text -> tokens. Owner: Ada."""
from collections import namedtuple

from .errors import HollowError


class DQName(str):
    """A name in double quotes. If no column has it, SQLite reads it as a text literal."""

Token = namedtuple('Token', 'kind value pos')

KEYWORDS = set("""
SELECT FROM WHERE GROUP BY HAVING ORDER LIMIT OFFSET AS DISTINCT ALL ASC DESC
INSERT INTO VALUES UPDATE SET DELETE CREATE TABLE DROP IF NOT EXISTS
PRIMARY UNIQUE DEFAULT NULL AND OR IS IN BETWEEN LIKE CASE WHEN THEN ELSE END
JOIN INNER LEFT RIGHT FULL OUTER CROSS ON USING CAST UNION INTERSECT EXCEPT
WITH RECURSIVE
""".split())

OPS2 = ('<=', '>=', '<>', '!=', '==', '||', '<<', '>>')
OPS1 = '+-*/%=<>(),.;&|~'


INT_MAX = 2 ** 63 - 1
DEC = '0123456789'
HEX = '0123456789abcdefABCDEF'


def _digit_run(sql, j, n, digits):
    """Scan digits; a single '_' is legal only between two digits."""
    start = j
    while j < n:
        if sql[j] in digits:
            j += 1
        elif sql[j] == '_' and j > start and j + 1 < n and sql[j + 1] in digits:
            j += 1
        else:
            break
    return j


def _is_operand(tok):
    return tok.kind in ('INT', 'FLOAT', 'STRING', 'BLOB', 'IDENT') or \
        (tok.kind == 'KEYWORD' and tok.value == 'NULL') or (tok.kind == 'OP' and tok.value == ')')


def _number(sql, i, n, out):
    """Scan one numeric literal starting at i, append its token, return the end index."""
    if sql[i] == '0' and i + 1 < n and sql[i + 1] in 'xX':
        j = _digit_run(sql, i + 2, n, HEX)
        if j == i + 2:
            raise HollowError('unrecognized token: "0x"')
        value = int(sql[i + 2:j].replace('_', ''), 16)
        if value >= 2 ** 64:
            raise HollowError('hex literal too big')
        if value >= 2 ** 63:
            value -= 2 ** 64
            if value == -2 ** 63 and _negated(out):
                raise HollowError('hex literal too big')
        kind, val = 'INT', value
    else:
        j, is_float = _digit_run(sql, i, n, DEC), False
        if j < n and sql[j] == '.':
            is_float = True
            j = _digit_run(sql, j + 1, n, DEC)
        if j < n and sql[j] in 'eE':
            k = j + 1
            if k < n and sql[k] in '+-':
                k += 1
            if k < n and sql[k] in DEC:
                is_float = True
                j = _digit_run(sql, k, n, DEC)
        text = sql[i:j].replace('_', '')
        if is_float:
            kind, val = 'FLOAT', float(text)
        elif int(text) <= INT_MAX:
            kind, val = 'INT', int(text)
        elif int(text) == 2 ** 63 and _negated(out):
            # -9223372036854775808 is the one integer literal that stays INTEGER
            out.pop()
            kind, val = 'INT', -2 ** 63
        else:
            kind, val = 'FLOAT', float(text)
    if j < n and (sql[j].isalnum() or sql[j] == '_'):
        raise HollowError('unrecognized token: "%s"' % sql[i:j + 1])
    out.append(Token(kind, val, i))
    return j


def _negated(out):
    """True when the token just before a literal is a unary minus (not a binary one)."""
    if not out or out[-1].kind != 'OP' or out[-1].value != '-':
        return False
    return len(out) < 2 or not _is_operand(out[-2])


def tokenize(sql):
    """Return the tokens of sql, ending with an EOF token. Keywords are upper case."""
    out, i, n = [], 0, len(sql)
    while i < n:
        c = sql[i]
        if c.isspace():
            i += 1
        elif sql.startswith('--', i):
            j = sql.find('\n', i)
            i = n if j < 0 else j
        elif sql.startswith('/*', i):
            j = sql.find('*/', i + 2)
            if j < 0:
                raise HollowError('unterminated comment')
            i = j + 2
        elif c == "'":
            j, buf = i + 1, []
            while True:
                if j >= n:
                    raise HollowError('unterminated string')
                if sql[j] == "'":
                    if j + 1 < n and sql[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    break
                buf.append(sql[j])
                j += 1
            out.append(Token('STRING', ''.join(buf), i))
            i = j + 1
        elif c in '"`[':
            close = ']' if c == '[' else c
            j = sql.find(close, i + 1)
            if j < 0:
                raise HollowError('unterminated identifier')
            name = sql[i + 1:j]
            out.append(Token('IDENT', DQName(name) if c == '"' else name, i))
            i = j + 1
        elif c.isdigit() or (c == '.' and i + 1 < n and sql[i + 1].isdigit()):
            i = _number(sql, i, n, out)
        elif c.isalpha() or c == '_':
            j = i
            while j < n and (sql[j].isalnum() or sql[j] == '_'):
                j += 1
            word = sql[i:j]
            # blob literal: x'4142' or X'4142'
            if word.lower() == 'x' and j < n and sql[j] == "'":
                k = sql.find("'", j + 1)
                if k < 0:
                    raise HollowError('unterminated blob literal')
                hexstr = sql[j + 1:k]
                if len(hexstr) % 2 != 0 or not all(c in '0123456789abcdefABCDEF' for c in hexstr):
                    raise HollowError('invalid blob literal')
                out.append(Token('BLOB', bytes.fromhex(hexstr), i))
                i = k + 1
            elif word.upper() in KEYWORDS:
                out.append(Token('KEYWORD', word.upper(), i))
                i = j
            elif word.upper() in ('CURRENT_DATE', 'CURRENT_TIME', 'CURRENT_TIMESTAMP'):
                # a bare keyword wins over a column of that name; quoted "CURRENT_DATE" stays IDENT
                out.append(Token('DTKW', word, i))
                i = j
            else:
                out.append(Token('IDENT', word, i))
                i = j
        elif sql[i:i + 2] in OPS2:
            out.append(Token('OP', sql[i:i + 2], i))
            i += 2
        elif c in OPS1:
            out.append(Token('OP', c, i))
            i += 1
        else:
            raise HollowError('unrecognized token: "%s"' % c)
    out.append(Token('EOF', None, n))
    return out
