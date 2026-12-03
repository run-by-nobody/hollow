"""A small shell:  python -m hollow.shell [file.db]
Type SQL ending with ';'.  .quit leaves. Rows print like the sqlite3 shell: a|b|c
"""
import sys

from . import HollowError, connect


def show(value):
    if value is None:
        return ''
    if isinstance(value, bytes):
        return value.decode('utf-8', 'replace')
    return str(value)


def main(argv):
    db = connect(argv[0] if argv else None)
    interactive = sys.stdin.isatty()
    buf = ''
    while True:
        if interactive:
            sys.stdout.write('hollow> ' if not buf else '   ...> ')
            sys.stdout.flush()
        line = sys.stdin.readline()
        if not line:
            break
        if not buf and line.strip() in ('.quit', '.exit'):
            break
        buf += line
        if not buf.rstrip().endswith(';'):
            continue
        sql, buf = buf, ''
        try:
            for result in db.executescript(sql):
                for row in result.rows:
                    print('|'.join(show(v) for v in row))
        except HollowError as e:
            print('Error: %s' % e)
    db.close()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
