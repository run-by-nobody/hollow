"""SQL text -> tokens. Owner: Ada."""
from collections import namedtuple

from .errors import HollowError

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
            out.append(Token('IDENT', sql[i + 1:j], i))
            i = j + 1
        elif c.isdigit() or (c == '.' and i + 1 < n and sql[i + 1].isdigit()):
            j, is_float = i, False
            while j < n and sql[j].isdigit():
                j += 1
            if j < n and sql[j] == '.':
                is_float = True
                j += 1
                while j < n and sql[j].isdigit():
                    j += 1
            if j < n and sql[j] in 'eE':
                k = j + 1
                if k < n and sql[k] in '+-':
                    k += 1
                if k < n and sql[k].isdigit():
                    is_float = True
                    j = k
                    while j < n and sql[j].isdigit():
                        j += 1
            text = sql[i:j]
            out.append(Token('FLOAT', float(text), i) if is_float else Token('INT', int(text), i))
            i = j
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
