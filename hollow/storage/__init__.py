"""Storage backends. HeapStorage keeps tables in one file; see team/STORAGE.md."""
from .errors import StorageError
from .heap import HeapStorage

__all__ = ["HeapStorage", "StorageError"]
