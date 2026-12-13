"""Read MSI Afterburner shared-memory sensors (MAHMSharedMemory): programmatic GPU telemetry."""
import mmap, struct, sys
TAG = "MAHMSharedMemory"
try:
    mm = mmap.mmap(-1, 4096, TAG, access=mmap.ACCESS_READ)
except Exception as e:
    print(f"  cannot open {TAG}: {e} -> is Afterburner running w/ monitoring?"); sys.exit(1)
sig, ver, hsize, nEntries, eSize = struct.unpack_from("<IIIII", mm, 0)
print(f"  sig={sig:#x} ver={ver:#x} headerSize={hsize} nEntries={nEntries} entrySize={eSize}")
if not (10 < hsize < 200 and 0 < nEntries < 2000 and 100 < eSize < 4000):
    print("  header looks wrong -> layout mismatch; aborting"); sys.exit(1)
total = hsize + nEntries * eSize
mm.close(); mm = mmap.mmap(-1, total, TAG, access=mmap.ACCESS_READ)
def cstr(off, n=260): return mm[off:off+n].split(b"\x00",1)[0].decode("latin-1","replace")
print(f"  {'sensor':<32}{'value':>11}  units")
print("  " + "-"*54)
for i in range(nEntries):
    base = hsize + i*eSize
    name, units = cstr(base), cstr(base+260)
    data, = struct.unpack_from("<f", mm, base + 260*5)
    print(f"  {name:<32}{data:>11.1f}  {units}")
mm.close()
