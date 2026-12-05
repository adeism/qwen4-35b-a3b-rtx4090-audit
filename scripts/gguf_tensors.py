"""List tensor names of a GGUF (read-only) to see what a file actually contains."""
import struct
import sys

path = sys.argv[1]
fh = open(path, "rb")
assert fh.read(4) == b"GGUF", "not GGUF"
version = struct.unpack("<I", fh.read(4))[0]
n_tensors = struct.unpack("<Q", fh.read(8))[0]
n_kv = struct.unpack("<Q", fh.read(8))[0]

T_SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1,
           10: 8, 11: 8, 12: 8}


def read_str():
    n = struct.unpack("<Q", fh.read(8))[0]
    return fh.read(n).decode("utf-8", "replace")


def skip_value(t):
    if t == 8:
        read_str(); return
    if t == 9:
        et = struct.unpack("<I", fh.read(4))[0]
        n = struct.unpack("<Q", fh.read(8))[0]
        for _ in range(n):
            skip_value(et)
        return
    fh.read(T_SIZES[t])


for _ in range(n_kv):
    read_str()
    t = struct.unpack("<I", fh.read(4))[0]
    skip_value(t)

names = []
for _ in range(n_tensors):
    name = read_str()
    nd = struct.unpack("<I", fh.read(4))[0]
    fh.read(8 * nd)
    fh.read(4)      # type
    fh.read(8)      # offset
    names.append(name)

print("version", version, "tensors", n_tensors)
ple = [n for n in names if "ple" in n.lower() or "per_layer" in n.lower()]
print("PLE-like tensors:", len(ple))
for n in ple[:8]:
    print("  ", n)
print("first 6 tensors:")
for n in names[:6]:
    print("  ", n)
print("last 6 tensors:")
for n in names[-6:]:
    print("  ", n)
