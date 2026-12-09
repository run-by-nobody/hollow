import sys, time, tempfile, os
# run from the project folder: python tests/bench_open.py [rows]
PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)
from hollow.storage.heap import HeapStorage
from tests.test_rowid_map import make_old_table, cols

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
d = tempfile.mkdtemp()
res = {}
for kind in ("old", "new"):
    path = os.path.join(d, kind + ".db")
    s = HeapStorage(path)
    if kind == "old":
        make_old_table(s, "t", cols("a", "b"))
    else:
        s.create_table("t", cols("a", "b"))
    for i in range(N):
        s.insert("t", (i, "x" * 40))
    s.close()
    size = os.path.getsize(path)
    t0 = time.perf_counter()
    s = HeapStorage(path)
    t1 = time.perf_counter()
    row = s.read("t", N // 2)
    t2 = time.perf_counter()
    s.close()
    res[kind] = (t1 - t0, t2 - t1, size, row is not None)
    print("%s table: open %.4f s, first read %.5f s, file %d bytes, read ok=%s"
          % (kind, t1 - t0, t2 - t1, size, res[kind][3]))
print("rows", N)
