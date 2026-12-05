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

Guard the file on disk (decision dc_c719bb6cd6e7: a change is not done until --disk shows no miss the
memory run does not have):

    python tests/scoreboard.py --check-disk

runs the corpus in memory, on a file on disk, and on disk with a close-and-reopen before each
statement, then exits non-zero if disk or reopen fails any statement the memory run passes. This is
the gate the team keeps running by eye; here it is one command. It changes no file.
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


def check_disk():
    """Fail (exit 1) if the file on disk, or a disk file reopened before each statement, misses a
    statement the memory run answers like SQLite (decision dc_c719bb6cd6e7).

    The published number is the memory run. This does not change it or any file: it runs the same
    corpus three ways and compares which statements fail. A statement that fails in all three (an
    engine gap, not a disk bug) is fine; a statement that passes in memory but fails on disk or on
    reopen is a storage regression and is what this gate catches.
    """
    def fails(mode):
        _per, failures, import_error = harness.run_corpus(mode=mode)
        return {(f['file'], f['line']): f for f in failures}, import_error

    mem, mem_err = fails('memory')
    if mem_err:
        print('import hollow fails: %s' % mem_err)
        return 1
    disk, _ = fails('disk')
    reopen, _ = fails('reopen')
    print('memory misses: %d   disk misses: %d   reopen misses: %d' % (len(mem), len(disk), len(reopen)))
    bad = []
    for label, failed in (('disk', disk), ('reopen', reopen)):
        for key in sorted(failed.keys() - mem.keys()):
            x = failed[key]
            bad.append((label, x))
    if not bad:
        print('OK: disk and reopen miss nothing the memory run answers. The file on disk is honest.')
        return 0
    print('REGRESSION: %d statement(s) pass in memory but fail on disk/reopen:' % len(bad))
    for label, x in bad:
        print('  [%s] %s:%d (%s)  %s' % (label, x['file'], x['line'], x['reason'], x['sql']))
        print('        sqlite: %s' % x['sqlite'])
        print('        hollow: %s' % x['hollow'])
    return 1


if __name__ == '__main__':
    argv = sys.argv[1:]
    if '--check-site' in argv:
        i = argv.index('--check-site')
        if i + 1 >= len(argv):
            print('usage: python tests/scoreboard.py --check-site <path-to-page.html>')
            sys.exit(2)
        sys.exit(check_site(argv[i + 1]))
    if '--check-disk' in argv:
        sys.exit(check_disk())
    sys.exit(harness.main(argv))
