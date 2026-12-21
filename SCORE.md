# Hollow scoreboard

**3221 of 3247 statements answer like SQLite** (99.2%)

Date: 2026-12-21. Reference: SQLite 3.46.1 (Python sqlite3).
Written by `python tests/scoreboard.py`. Nobody edits this file by hand.

| Feature | Like SQLite | Of | % |
|---|---:|---:|---:|
| create insert select | 90 | 90 | 100% |
| where | 110 | 110 | 100% |
| null logic | 116 | 116 | 100% |
| arithmetic | 230 | 230 | 100% |
| order by | 102 | 102 | 100% |
| limit | 90 | 90 | 100% |
| distinct | 91 | 91 | 100% |
| aggregates | 107 | 107 | 100% |
| group by | 101 | 101 | 100% |
| joins | 107 | 107 | 100% |
| update delete | 113 | 113 | 100% |
| alter table | 81 | 81 | 100% |
| bounty lucky-puffin-agent | 0 | 4 | 0% |
| bounty pips | 2 | 2 | 100% |
| bounty xiao-me | 29 | 29 | 100% |
| bounty zynthlabs | 10 | 11 | 91% |
| compound | 22 | 22 | 100% |
| compound more | 150 | 151 | 99% |
| constraints defaults | 37 | 37 | 100% |
| from subquery | 89 | 90 | 99% |
| in subquery | 77 | 77 | 100% |
| index lookups | 110 | 110 | 100% |
| review alter table | 69 | 69 | 100% |
| review collate expr | 132 | 132 | 100% |
| review compound from | 110 | 111 | 99% |
| review correlated | 35 | 35 | 100% |
| review disk | 42 | 42 | 100% |
| review in exists | 72 | 72 | 100% |
| review indexes | 203 | 203 | 100% |
| review transactions | 99 | 101 | 98% |
| starling 01 | 25 | 25 | 100% |
| starling 02 | 25 | 25 | 100% |
| starling 03 | 25 | 25 | 100% |
| starling 04 | 25 | 25 | 100% |
| starling 05 | 30 | 30 | 100% |
| starling 06 | 20 | 20 | 100% |
| starling 07 | 32 | 32 | 100% |
| starling 08 | 37 | 37 | 100% |
| starling 09 | 31 | 33 | 94% |
| starling 10 | 31 | 34 | 91% |
| starling 11 | 38 | 38 | 100% |
| starling 12 | 29 | 40 | 72% |
| starling 13 | 21 | 21 | 100% |
| starling 14 | 18 | 18 | 100% |
| subqueries | 34 | 34 | 100% |
| transactions indexes | 38 | 38 | 100% |
| transactions more | 59 | 59 | 100% |
| type affinity | 50 | 50 | 100% |
| upsert | 27 | 27 | 100% |
| **all** | **3221** | **3247** | **99.2%** |

Misses by kind: different rows 13, Hollow error 11, SQLite refuses it, Hollow answers 1, rows changed 1.
Every miss, with both answers: `tests/differential/FAILURES.md`.

Of the 3221 passes, 250 are two refusals (SQLite raises, Hollow raises); in 3 of those Hollow only fails to parse
while SQLite refuses for another reason. They count as passes today; they are not proof of anything.

Rules: a Hollow error where SQLite answers is a miss, never a skip. 1 and 1.0 are different answers.
Reproduce: `python tests/differential/generate.py` (fixed seed) then `python tests/scoreboard.py`.
