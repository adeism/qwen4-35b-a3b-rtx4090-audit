"""Minimal GGUF metadata reader (read-only).

Parses the header + KV pairs of a GGUF file without loading tensor data.
Used to obtain the true architecture geometry needed for KV-cache math.
"""
import struct
import sys
import json

GGUF_MAGIC = b"GGUF"

# GGUF metadata value type ids
T_UINT8, T_INT8, T_UINT16, T_INT16 = 0, 1, 2, 3
T_UINT32, T_INT32, T_FLOAT32, T_BOOL = 4, 5, 6, 7
T_STRING, T_ARRAY, T_UINT64, T_INT64, T_FLOAT64 = 8, 9, 10, 11, 12

_FMT = {
    T_UINT8: ("<B", 1), T_INT8: ("<b", 1),
    T_UINT16: ("<H", 2), T_INT16: ("<h", 2),
    T_UINT32: ("<I", 4), T_INT32: ("<i", 4),
    T_FLOAT32: ("<f", 4), T_BOOL: ("<?", 1),
    T_UINT64: ("<Q", 8), T_INT64: ("<q", 8),
    T_FLOAT64: ("<d", 8),
}


class Reader:
    def __init__(self, fh):
        self.fh = fh

    def raw(self, n):
        b = self.fh.read(n)
        if len(b) != n:
            raise EOFError("unexpected end of file")
        return b

    def scalar(self, t):
        fmt, size = _FMT[t]
        return struct.unpack(fmt, self.raw(size))[0]

    def string(self):
        n = struct.unpack("<Q", self.raw(8))[0]
        return self.raw(n).decode("utf-8", errors="replace")

    def value(self, t):
        if t == T_STRING:
            return self.string()
        if t == T_ARRAY:
            et = struct.unpack("<I", self.raw(4))[0]
            n = struct.unpack("<Q", self.raw(8))[0]
            # Avoid materialising giant tokenizer arrays
            if n > 64:
                # still need to skip them correctly
                for _ in range(n):
                    self.value(et)
                return f"<array[{n}] skipped>"
            return [self.value(et) for _ in range(n)]
        return self.scalar(t)


def read_meta(path, max_kv=None):
    with open(path, "rb") as fh:
        if fh.read(4) != GGUF_MAGIC:
            raise ValueError("not a GGUF file")
        version = struct.unpack("<I", fh.read(4))[0]
        n_tensors = struct.unpack("<Q", fh.read(8))[0]
        n_kv = struct.unpack("<Q", fh.read(8))[0]
        r = Reader(fh)
        meta = {}
        for i in range(n_kv):
            if max_kv is not None and i >= max_kv:
                break
            klen = struct.unpack("<Q", r.raw(8))[0]
            key = r.raw(klen).decode("utf-8", errors="replace")
            vtype = struct.unpack("<I", r.raw(4))[0]
            meta[key] = r.value(vtype)
    return {"__version__": version, "__n_tensors__": n_tensors, "__n_kv__": n_kv, **meta}


if __name__ == "__main__":
    path = sys.argv[1]
    filt = sys.argv[2] if len(sys.argv) > 2 else None
    m = read_meta(path)
    if filt:
        out = {k: v for k, v in m.items() if filt.lower() in k.lower()}
    else:
        out = m
    print(json.dumps(out, indent=2, default=str)[:8000])
