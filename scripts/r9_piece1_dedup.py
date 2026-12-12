#!/usr/bin/env python3
# Round 9 piece 1: dedup pass (5 confirmed double-application sites)
D = "/home/z/my-project/keystone-os/"
import sys

def patch(rel, old, new, tag):
    c = open(D+rel).read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} (count={c.count(old) if old in c else 0})"); return False
    open(D+rel, "w").write(c.replace(old, new)); print(f"ok {tag}"); return True

ok = True

# 1) 15: duplicated design-parameter table (remove second copy)
tbl = """Design parameters (recorded here per the 90 boundary rule; R8-R2-5, R8-R5-12):

| Parameter | Value |
|---|---|
| FULL_AS_THRESHOLD | 64 pages: pipelined per-page INVPCID below, full-PCID flush above (cost model: per-page INVPCID is pipelined; a full flush discards every translation in the PCID and forces refaults at DTLB fill cost) |
| AS_FLUSH_SHARE | 25 percent of the AS's mapped_pages: full_as additionally requires the range to exceed this share, so a 65-page unmap inside a 4 GiB AS issues 65 pipelined INVPCIDs, not a full flush |
"""
c = open(D+"doc/15-virtual-memory.md").read()
n = c.count(tbl)
if n == 2:
    # remove the second occurrence
    first = c.find(tbl); second = c.find(tbl, first+len(tbl))
    c = c[:second] + c[second+len(tbl):]
    open(D+"doc/15-virtual-memory.md", "w").write(c); print("ok dedup-15-table")
elif n == 1:
    print("skip dedup-15-table (already single)")
else:
    print(f"MISS dedup-15-table count={n}"); ok = False

# 2) 65: duplicated LogRec line
ok &= patch("doc/65-user-space.md",
"LogRec     = LogEvent             // the ring element type is the LogEvent record (defined above); N = 2048 = 256 KiB / 128 B (R8-R5-3)\nLogRec     = LogEvent             // the ring element type is the LogEvent record (defined above); N = 2048 = 256 KiB / 128 B (R8-R5-3)",
"LogRec     = LogEvent             // the ring element type is the LogEvent record (defined above); N = 2048 = 256 KiB / 128 B (R8-R5-3)",
"dedup-65-LogRec")

# 3) 65: duplicated clock field
ok &= patch("doc/65-user-space.md",
"""    clock:    ClockFastPath,     // the runtime hosts the clock fast path (30): the
                                  // inline tsc_readout sequence (acquire-load of the
                                  // seqlock, RDTSCP, field reads, re-check, retry per
                                  // 30) as the documented fast path; the ABI code
                                  // page's entry_clock_read veneer is retained for one
                                  // ABI version; entry_getcpu uses RDTSCP's TSC_AUX
                                  // per 05 (R8-R3-8)
    clock:    ClockFastPath,     // the runtime hosts the clock fast path (30): the
                                  // inline tsc_readout sequence (acquire-load of the
                                  // seqlock, RDTSCP, field reads, re-check, retry per
                                  // 30) as the documented fast path; the ABI code
                                  // page's entry_clock_read veneer is retained for one
                                  // ABI version; entry_getcpu uses RDTSCP's TSC_AUX
                                  // per 05 (R8-R3-8)""",
"""    clock:    ClockFastPath,     // the runtime hosts the clock fast path (30): the
                                  // inline tsc_readout sequence (acquire-load of the
                                  // seqlock, RDTSCP, field reads, re-check, retry per
                                  // 30) as the documented fast path; the ABI code
                                  // page's entry_clock_read veneer is retained for one
                                  // ABI version; entry_getcpu uses RDTSCP's TSC_AUX
                                  // per 05 (R8-R3-8)""",
"dedup-65-clock")

# 4) 40: duplicated CLOCK_ADJUST_MAX row
ok &= patch("doc/40-interrupt-time.md",
"""| CLOCK_ADJUST_MAX | 500 ms step magnitude: sys_clock_ops values outside [-CLOCK_ADJUST_MAX, +CLOCK_ADJUST_MAX] are rejected with KErr::Invalid; accepted steps are applied forward-only at the next timekeeper pass (the step-monotonic rule; the network time service is an untrusted input source, 80 entry-point list; R8-R4-2) |
| CLOCK_ADJUST_MAX | 500 ms step magnitude: sys_clock_ops values outside [-CLOCK_ADJUST_MAX, +CLOCK_ADJUST_MAX] are rejected with KErr::Invalid; accepted steps are applied forward-only at the next timekeeper pass (the step-monotonic rule; the network time service is an untrusted input source, 80 entry-point list; R8-R4-2) |""",
"""| CLOCK_ADJUST_MAX | 500 ms step magnitude: sys_clock_ops values outside [-CLOCK_ADJUST_MAX, +CLOCK_ADJUST_MAX] are rejected with KErr::Invalid; negative steps are rejected in the same check (an in-range negative value cannot be applied forward-only, 40 invariant 1); the sys_clock_ops handler (30) applies the bound at entry so rejection surfaces to the caller before the timekeeper consumes the value; accepted steps are applied forward-only at the next timekeeper pass (the step-monotonic rule; the network time service is an untrusted input source, 80 entry-point list; R8-R4-2, R9-R4-3) |""",
"dedup-40-adjust")

# 5) 30: duplicated product-bound clause
ok &= patch("doc/30-syscall-abi.md",
"""                                 // below the product bound: the u64 product
                                 // (rdtscp()-tsc_base)*mult fits only when the elapsed
                                 // time since tsc_base is below 2^32 ns; the readout is
                                 // republished every TIMEKEEPER_INTERVAL (1 ms, three
                                 // orders inside the bound) and the timekeeper rebases
                                 // tsc_base at every publication, so a readout ages
                                 // at most one interval on a live system (R8-R3-1)
                                 // below the product bound: the u64 product
                                 // (rdtscp()-tsc_base)*mult fits only when the elapsed
                                 // time since tsc_base is below 2^32 ns; the readout is
                                 // republished every TIMEKEEPER_INTERVAL (1 ms, three
                                 // orders inside the bound) and the timekeeper rebases
                                 // tsc_base at every publication, so a readout ages
                                 // at most one interval on a live system (R8-R3-1)""",
"""                                 // below the product bound: the u64 product
                                 // (rdtscp()-tsc_base)*mult fits only when the elapsed
                                 // time since tsc_base is below 2^32 ns; the readout is
                                 // republished every TIMEKEEPER_INTERVAL (1 ms, three
                                 // orders inside the bound) and the timekeeper rebases
                                 // tsc_base at every publication, so a readout ages
                                 // at most one interval plus bounded scheduling delay
                                 // on a live system (R8-R3-1, R9-R3-2)""",
"dedup-30-bound")

# 6) 92: duplicated VP-60-0 row
ok &= patch("doc/92-verification-plan.md",
"""| VP-60-0 | 60 grant_create | TRANSACTIONALITY | validation failure at any check (range, kind, perm, the 32-page cap boundary) mutates no state: no retains, no grant object, no charge change | ranges within the user half, perm r and w, the 32-page cap boundary, mixed region kinds | 50 steps, 50 paths, 10 loops, 30 s (R8-R4-7) |
| VP-60-0 | 60 grant_create | TRANSACTIONALITY | validation failure at any check (range, kind, perm, the 32-page cap boundary) mutates no state: no retains, no grant object, no charge change | ranges within the user half, perm r and w, the 32-page cap boundary, mixed region kinds | 50 steps, 50 paths, 10 loops, 30 s (R8-R4-7) |""",
"| VP-60-0 | 60 grant_create | TRANSACTIONALITY | validation failure at any check (range, kind, perm, the 32-page cap boundary) mutates no state: no retains, no grant object, no charge change | ranges within the user half, perm r and w, the 32-page cap boundary, mixed region kinds | 50 steps, 50 paths, 10 loops, 30 s (R8-R4-7) |",
"dedup-92-vp60-0")

print("PIECE1", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
