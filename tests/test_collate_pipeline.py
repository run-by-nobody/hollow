"""COLLATE flowing through GROUP BY, DISTINCT, aggregates, set ops and nullif.

Owner of the code: Cleo (hollow/select.py, hollow/expr.py). A column declared
COLLATE NOCASE/RTRIM, or a value written COLLATE NOCASE, must stay case-blind when
it is grouped, listed distinct, counted distinct, min/max'd, merged by UNION/EXCEPT,
sorted through an alias, or compared by nullif. SQLite is the reference.
"""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hollow  # noqa: E402

SETUP = [
    "CREATE TABLE w (id INTEGER PRIMARY KEY, s TEXT, n TEXT COLLATE NOCASE, "
    "r TEXT COLLATE RTRIM, k INTEGER)",
    "INSERT INTO w VALUES (1,'apple','Apple','pad  ',1),(2,'Apple','apple','pad',2),"
    "(3,'banana','BANANA','pad ',1),(4,'Banana','cherry','Pad',2),(5,NULL,NULL,NULL,1),"
    "(6,'apple ','APPLE ','x',2),(7,'cherry','Banana','',1),(8,'ECOLE','ecole',' ',2)",
]

QUERIES = [
    "SELECT id, s COLLATE NOCASE AS t FROM w ORDER BY t, id",
    "SELECT count(*), count(DISTINCT s), count(DISTINCT s COLLATE NOCASE), "
    "count(DISTINCT n), count(DISTINCT n COLLATE BINARY), count(DISTINCT r) FROM w",
    "SELECT count(*) FROM w GROUP BY s COLLATE NOCASE ORDER BY 1",
    "SELECT count(*), min(id) FROM w GROUP BY n ORDER BY 2",
    "SELECT count(*), min(id) FROM w GROUP BY r ORDER BY 2",
    "SELECT count(*), min(id) FROM w GROUP BY s COLLATE RTRIM ORDER BY 2",
    "SELECT count(*) FROM (SELECT DISTINCT s COLLATE NOCASE FROM w)",
    "SELECT count(*) FROM (SELECT DISTINCT n FROM w)",
    "SELECT count(*) FROM (SELECT DISTINCT r FROM w)",
    "SELECT count(*) FROM (SELECT s COLLATE NOCASE FROM w UNION SELECT 'APPLE')",
    "SELECT count(*) FROM (SELECT n FROM w WHERE id < 5 UNION SELECT s FROM w WHERE id < 5)",
    "SELECT count(*) FROM (SELECT n FROM w WHERE id < 5 EXCEPT SELECT s FROM w WHERE id < 5)",
    "SELECT s FROM w WHERE id IN (1, 4) UNION SELECT n FROM w WHERE id = 4 ORDER BY 1 COLLATE NOCASE",
    "SELECT min(s), max(s), min(s COLLATE NOCASE), max(s COLLATE NOCASE), "
    "min(n), max(n), min(n COLLATE BINARY), max(n COLLATE BINARY) FROM w WHERE id < 5",
    "SELECT nullif(s, 'APPLE' COLLATE NOCASE), nullif(s COLLATE NOCASE, 'APPLE'), "
    "nullif(n, 'APPLE') FROM w WHERE id < 3 ORDER BY id",
]


def _rows(con, q):
    return [tuple(r) for r in con.execute(q).fetchall()]


def _hrows(db, q):
    return [tuple(r) for r in db.execute(q).rows]


class CollateThroughThePipeline(unittest.TestCase):
    def test_matches_sqlite(self):
        ref = sqlite3.connect(":memory:")
        db = hollow.Database(hollow.select.MemoryStorage()) if hasattr(hollow.select, "MemoryStorage") \
            else hollow.Database(_mem())
        for s in SETUP:
            ref.execute(s)
            db.execute(s)
        bad = []
        for q in QUERIES:
            want = _rows(ref, q)
            got = _hrows(db, q)
            if got != want:
                bad.append((q, got, want))
        self.assertEqual(bad, [], "\n".join("%s\n  got  %r\n  want %r" % b for b in bad))


def _mem():
    from hollow.storage.memory import MemoryStorage
    return MemoryStorage()


if __name__ == "__main__":
    unittest.main()
