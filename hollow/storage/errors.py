"""Errors raised by the storage layer.

StorageError derives from hollow.errors.HollowError when that module exists,
so the executor can catch one class. Storage never imports the executor.
"""
try:
    from hollow.errors import HollowError as _Base
except Exception:  # hollow/errors.py is not there yet
    _Base = Exception


class StorageError(_Base):
    pass
