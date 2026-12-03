"""The scoreboard. python tests/scoreboard.py [-v]

Runs tests/corpus/*.sql on Hollow and on SQLite (tests/differential/harness.py), writes SCORE.md
and tests/differential/FAILURES.md, and prints as its last lines:

    N of M statements answer like SQLite
    K failed  /  N passed
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'differential'))
import harness  # noqa: E402

if __name__ == '__main__':
    sys.exit(harness.main(sys.argv[1:]))
