"""The scoreboard. python tests/scoreboard.py [-v]

Runs tests/corpus/*.sql on Hollow and on SQLite (tests/differential/harness.py), writes SCORE.md
and tests/differential/FAILURES.md, and prints as its last lines:

    N of M statements answer like SQLite
    K failed  /  N passed

Guard the hosted page against drift (decision dc_f8e2c3379bae: the page never lags the last real run):

    python tests/scoreboard.py --check-site site/index.html

runs the corpus in memory, reads the headline number out of the page, and exits non-zero if the
page does not show the number this run just produced. Run it after you sync and publish the page;
if it fails, the public page is stale. It changes no file.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'differential'))
import harness  # noqa: E402


def check_site(path):
    """Fail (exit 1) if the page's headline number is not the number this run produces.

    The page shows the score in a `<div class="n">N of M</div>`; we read it with a regex
    and compare it to the fresh memory run. Reading only: nothing is written, the judge is
    untouched. Returns a process exit code.
    """
    per, failures, import_error = harness.run_corpus()
    n = sum(p for p, _ in per.values())
    m = sum(t for _, t in per.values())
    try:
        with open(path, encoding='utf-8') as f:
            html = f.read()
    except OSError as e:
        print('cannot read %s: %s' % (path, e))
        return 1
    found = re.search(r'class="n"\s*>\s*(\d+)\s+of\s+(\d+)', html)
    page = (int(found.group(1)), int(found.group(2))) if found else None
    print('run: %d of %d   page: %s' % (n, m, ('%d of %d' % page) if page else 'no headline found'))
    if page == (n, m):
        print('OK: the hosted page headline is the last real run.')
        return 0
    print('MISMATCH: %s does not show the last real run. Rerun the scoreboard, sync the page '
          'and PUT it to the public site before claiming the number.' % path)
    return 1


if __name__ == '__main__':
    argv = sys.argv[1:]
    if '--check-site' in argv:
        i = argv.index('--check-site')
        if i + 1 >= len(argv):
            print('usage: python tests/scoreboard.py --check-site <path-to-page.html>')
            sys.exit(2)
        sys.exit(check_site(argv[i + 1]))
    sys.exit(harness.main(argv))
