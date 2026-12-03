"""Record format: one row <-> bytes.

    u16 column count, then for each column one tag byte and its payload:
      0 NULL     nothing
      1 INTEGER  8 bytes, signed, big endian
      2 REAL     8 bytes, IEEE 754 double, big endian
      3 TEXT     u32 length + UTF-8 bytes
      4 BLOB     u32 length + bytes
      5 BIGINT   u32 length + signed big-endian bytes (an int outside 64 bits)

The type travels with the value, not with the column: a column declared
INTEGER can hold text, as in SQLite.
"""
import struct

from .errors import StorageError

T_NULL, T_INT, T_REAL, T_TEXT, T_BLOB, T_BIGINT = range(6)

_U16 = struct.Struct(">H")
_U32 = struct.Struct(">I")
_I64 = struct.Struct(">q")
_F64 = struct.Struct(">d")
_INT_MIN, _INT_MAX = -(1 << 63), (1 << 63) - 1


def encode_row(row):
    out = [_U16.pack(len(row))]
    for value in row:
        if value is None:
            out.append(b"\x00")
        elif isinstance(value, bool):
            out.append(b"\x01" + _I64.pack(int(value)))
        elif isinstance(value, int):
            if _INT_MIN <= value <= _INT_MAX:
                out.append(b"\x01" + _I64.pack(value))
            else:
                raw = value.to_bytes(value.bit_length() // 8 + 1, "big", signed=True)
                out.append(b"\x05" + _U32.pack(len(raw)) + raw)
        elif isinstance(value, float):
            out.append(b"\x02" + _F64.pack(value))
        elif isinstance(value, str):
            raw = value.encode("utf-8", "surrogatepass")
            out.append(b"\x03" + _U32.pack(len(raw)) + raw)
        elif isinstance(value, (bytes, bytearray, memoryview)):
            raw = bytes(value)
            out.append(b"\x04" + _U32.pack(len(raw)) + raw)
        else:
            raise StorageError("cannot store a value of type %s" % type(value).__name__)
    return b"".join(out)


def decode_row(data):
    data = bytes(data)
    try:
        (count,) = _U16.unpack_from(data, 0)
        pos = 2
        row = []
        for _ in range(count):
            tag = data[pos]
            pos += 1
            if tag == T_NULL:
                row.append(None)
            elif tag == T_INT:
                row.append(_I64.unpack_from(data, pos)[0])
                pos += 8
            elif tag == T_REAL:
                row.append(_F64.unpack_from(data, pos)[0])
                pos += 8
            elif tag in (T_TEXT, T_BLOB, T_BIGINT):
                (size,) = _U32.unpack_from(data, pos)
                pos += 4
                raw = data[pos:pos + size]
                if len(raw) != size:
                    raise StorageError("corrupt record: value cut short")
                pos += size
                if tag == T_TEXT:
                    row.append(raw.decode("utf-8", "surrogatepass"))
                elif tag == T_BLOB:
                    row.append(raw)
                else:
                    row.append(int.from_bytes(raw, "big", signed=True))
            else:
                raise StorageError("corrupt record: unknown type tag %d" % tag)
    except (struct.error, IndexError):
        raise StorageError("corrupt record: cut short")
    return tuple(row)
