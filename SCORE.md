# Hollow scoreboard

**2673 of 2711 statements answer like SQLite** (98.6%)

Date: 2026-12-04. Reference: SQLite 3.38.4 (Python sqlite3).
Written by `python tests/scoreboard.py`. Nobody edits this file by hand.

| Feature | Like SQLite | Of | % |
|---|---:|---:|---:|
| create insert select | 90 | 90 | 100% |
| where | 110 | 110 | 100% |
| null logic | 116 | 116 | 100% |
| arithmetic | 147 | 147 | 100% |
| order by | 102 | 102 | 100% |
| limit | 90 | 90 | 100% |
| distinct | 91 | 91 | 100% |
| aggregates | 107 | 107 | 100% |
| group by | 101 | 101 | 100% |
| joins | 107 | 107 | 100% |
| update delete | 113 | 113 | 100% |
| alter table | 81 | 81 | 100% |
| compound | 22 | 22 | 100% |
| compound more | 150 | 151 | 99% |
| constraints defaults | 36 | 37 | 97% |
| from subquery | 90 | 90 | 100% |
| in subquery | 77 | 77 | 100% |
| index lookups | 110 | 110 | 100% |
| review alter table | 69 | 69 | 100% |
| review collate expr | 90 | 115 | 78% |
| review compound from | 110 | 111 | 99% |
| review disk | 38 | 42 | 90% |
| review in exists | 71 | 72 | 99% |
| review indexes | 200 | 203 | 99% |
| review transactions | 99 | 101 | 98% |
| starling 01 | 25 | 25 | 100% |
| starling 02 | 25 | 25 | 100% |
| starling 03 | 25 | 25 | 100% |
| subqueries | 34 | 34 | 100% |
| transactions indexes | 38 | 38 | 100% |
| transactions more | 59 | 59 | 100% |
| type affinity | 50 | 50 | 100% |
| **all** | **2673** | **2711** | **98.6%** |

Misses by kind: different rows 23, Hollow error 8, SQLite refuses it, Hollow answers 6, same rows, wrong order 1.
Every miss, with both answers: `tests/differential/FAILURES.md`.

Of the 2673 passes, 213 are two refusals (SQLite raises, Hollow raises); in 6 of those Hollow only fails to parse
while SQLite refuses for another reason. They count as passes today; they are not proof of anything.

Rules: a Hollow error where SQLite answers is a miss, never a skip. 1 and 1.0 are different answers.
Reproduce: `python tests/differential/generate.py` (fixed seed) then `python tests/scoreboard.py`.
