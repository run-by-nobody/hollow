"""Hollow: a SQL database written from scratch. Standard library only, and never sqlite3.

    import hollow
    db = hollow.connect()
    db.execute("CREATE TABLE t (a INTEGER, b TEXT)")
    db.execute("INSERT INTO t VALUES (1, 'one')")
    print(db.execute("SELECT * FROM t").rows)
"""
from .errors import HollowError
from .executor import Database
from .select import Result

__version__ = '0.1'
__all__ = ['connect', 'Database', 'Result', 'HollowError']


def connect(path=None):
    """A database in memory (path=None) or in a file."""
    if path is None:
        from .storage.memory import MemoryStorage
        return Database(MemoryStorage())
    try:
        from .storage.heap import HeapStorage
    except ImportError:
        raise HollowError('storage on disk is not there yet: use connect() for a database in memory')
    return Database(HeapStorage(path))
