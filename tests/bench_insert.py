import sys, time, tempfile, os
# run from the project folder: python tests/bench_insert.py [rows]
# Insert cost on a file on disk: one INSERT per statement (one commit each), one BEGIN/COMMIT around
# them, and open + INSERT + close per statement. A flat ms-per-row means the cost does not grow with the table.
PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)
from hollow.storage.heap import HeapStorage
from hollow.executor import Database

N = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
ROW = "INSERT INTO t VALUES (%d, 'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx')"


def fresh():
    path = os.path.join(tempfile.mkdtemp(), "b.db")
    db = Database(HeapStorage(path))
    db.execute("CREATE TABLE t (a INTEGER PRIMARY KEY, b TEXT)")
    return db, path


db, path = fresh()
t0 = time.perf_counter()
for i in range(N):
    db.execute(ROW % i)
t1 = time.perf_counter()
db.close()
print("autocommit: %d inserts, %.3f ms per insert" % (N, (t1 - t0) * 1000 / N))

db, path = fresh()
t0 = time.perf_counter()
db.execute("BEGIN")
for i in range(N):
    db.execute(ROW % i)
db.execute("COMMIT")
t1 = time.perf_counter()
db.close()
print("BEGIN/COMMIT: %d inserts, %.3f ms per insert" % (N, (t1 - t0) * 1000 / N))

db, path = fresh()
db.close()
k = 0
t0 = time.perf_counter()
while k < N:
    db = Database(HeapStorage(path))
    db.execute(ROW % k)
    db.close()
    k += 1
t1 = time.perf_counter()
print("open + insert + close: %d cycles, %.3f ms per cycle" % (N, (t1 - t0) * 1000 / N))

db = Database(HeapStorage(path))
print("rows after reopen: %d (expect %d)" % (db.execute("SELECT count(*) FROM t").rows[0][0], N))
db.close()

db, path = fresh()
db.execute("INSERT INTO t VALUES (1, 'keep')")
db.execute("BEGIN")
for i in range(200):
    db.execute(ROW % (1000 + i))
db.execute("ROLLBACK")
db.close()
db = Database(HeapStorage(path))
print("after ROLLBACK and reopen: %d row (expect 1)" % db.execute("SELECT count(*) FROM t").rows[0][0])
db.close()
