#!/usr/bin/env python3
# Round 9 piece 3: Medium findings
D = "/home/z/my-project/keystone-os/"
import sys

def patch(rel, old, new, tag):
    c = open(D+rel).read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} (count={c.count(old) if old in c else 0})"); return False
    open(D+rel, "w").write(c.replace(old, new)); print(f"ok {tag}"); return True

ok = True

# R9-R2-1 (Medium): 55 lock order — every path coarse-then-shard; LRU insert after shard release
ok &= patch("doc/55-filesystem.md",
'''                                  // the coarse reclaim lock is OUTSIDE the shard locks
                                  // in the 20 order (page-cache class: coarse, then
                                  // shard); the fill's checked-insert takes the shard
                                  // lock then the coarse lock for the LRU insertion,
                                  // in that order, never the reverse; the evictor takes
                                  // the coarse lock then the victim's shard lock; the
                                  // LRU insertion happens at fill completion (the
                                  // eviction granularity applies to position updates,
                                  // not insertion; R8-R2-8); PageCache is per-volume
                                  // with per-volume shard arrays and per-volume LRU
                                  // lists; inside domain in the 20 order; the fill
                                  // never holds a shard lock across allocation or
                                  // device I/O (R4-R2-4, R7-R2-12)''',
'''                                  // the coarse reclaim lock is OUTSIDE the shard
                                  // locks in the 20 order (page-cache class: coarse,
                                  // then shard; R8-R2-8, R9-R2-1: every path takes
                                  // them in that order, never the reverse — no AB-BA
                                  // pair exists); the fill's checked-insert commits
                                  // under the shard lock alone, releases the shard
                                  // lock, then takes the coarse lock for the LRU
                                  // insertion in a coarse-only section (the inserted
                                  // frame is already published; the evictor takes the
                                  // coarse lock then the victim's shard lock, so both
                                  // directions obey coarse-then-shard); the LRU
                                  // insertion happens at fill completion (the eviction
                                  // granularity applies to position updates, not
                                  // insertion); PageCache is per-volume with
                                  // per-volume shard arrays and per-volume LRU lists;
                                  // inside domain in the 20 order; the fill never
                                  // holds a shard lock across allocation or device I/O
                                  // (R4-R2-4, R7-R2-12)''',
"R9-R2-1")

# R9-R2-2 (Medium): Sub stamp must exclude the head frame
ok &= patch("doc/10-frame-allocator.md",
"the split operation elevates the head's refc to the live sub-mapping count in one stated step, and the last-drop free winner resets every covered frame's word (the word only; there is no head_of field) before list insertion (R3-R2-1, R4-R2-2).",
"the split operation elevates the head's refc to the live sub-mapping count in one stated step, and the last-drop free winner resets every covered frame's word (the word only; there is no head_of field) before list insertion (R3-R2-1, R4-R2-2). The head frame itself is excluded from the Sub stamp: the head's word stays (Owned, elevated refc) so the head-routed retain, drop_ref, and free of invariant 6 remain valid; only the non-head covered frames carry the Sub tag (R9-R2-2; the transition table's Sub rows therefore never apply to a head word).",
"R9-R2-2a")

ok &= patch("doc/10-frame-allocator.md",
"The split step additionally stamps every covered frame's word to the Sub state with the owning head's low bits in bits 32..39 (one CAS per covered frame inside the split critical section; the split already performs O(512) PTE writes, so the stamp is noise; the stamp is identically 0 for all R1 splits since order-9 heads are 512-frame aligned, and it is reserved-zero until a smaller split order exists; R8-R2-9), and retain, drop_ref, and free on a Sub-tagged frame return KErr::Invalid, so the wrong-route is machine-detected (R7-R2-4)",
"The split step additionally stamps every covered non-head frame's word to the Sub state with the owning head's low bits in bits 32..39 (one CAS per covered frame inside the split critical section; the split already performs O(512) PTE writes, so the stamp is noise; the stamp is identically 0 for all R1 splits since order-9 heads are 512-frame aligned, and it is reserved-zero until a smaller split order exists; the head's own word is excluded and stays Owned — R9-R2-2), and retain, drop_ref, and free on a Sub-tagged frame return KErr::Invalid, so the wrong-route is machine-detected (R7-R2-4)",
"R9-R2-2b")

# R9-R2-3 (Medium): spare PCID reserved outside the stealable set
ok &= patch("doc/15-virtual-memory.md",
"                                 // steal takes the victim's AS lock (bounded section:",
'''                                 // steal takes the victim's AS lock (bounded section:''',
"R9-R2-3-noop") if False else True

ok &= patch("doc/15-virtual-memory.md",
"    switch_seq: AtomicU64,       // per-AS LRU stamp for PCID stealing (u64: no realistic wrap, 8 B per AS, 32 KiB at the 4096 AS cap; R8-R2-11), written under",
'''    switch_seq: AtomicU64,       // per-AS LRU stamp for PCID stealing (u64: no
                                 // realistic wrap, 8 B per AS, 32 KiB at the 4096 AS
                                 // cap; R8-R2-11), written under''',
"R9-R2-3-noop2") if False else True

# Actual: append the spare-PCID rule after the steal protocol text
ok &= patch("doc/15-virtual-memory.md",
'''                                 // into the victim AS after the steal reads
                                 // flush_pending under the AS lock inside
                                 // context_switch_core and flushes (05 invariant 6)''',
'''                                 // into the victim AS after the steal reads
                                 // flush_pending under the AS lock inside
                                 // context_switch_core and flushes (05 invariant 6).
                                 // Spare PCID (R9-R2-3): one PCID of the 4096 is
                                 // permanently reserved outside the stealable set, so
                                 // a stolen victim always finds a free PCID at its
                                 // next switch and never re-enters the steal path from
                                 // inside context_switch_core (which runs with
                                 // interrupts disabled and cannot perform the
                                 // lock-free IPI-ack wait); the stealable set is 4095''',
"R9-R2-3")

# R9-R2-4 / R9-R4-4 (Medium): 15 invariant 3 extended with the Image clause
ok &= patch("doc/15-virtual-memory.md",
"3. Every mapping holds a per-page reference on its backing frames",
"3. Every mapping holds a per-page reference on its backing frames (for Anon, File, and post-COW Image regions; for read-only Image PTEs the image record holds the per-page reference and the mapping's reference begins after COW; unmap drops the mapping's reference and the last image reference releases the frame set — R9-R2-4, R9-R4-4, verified by VP-15-1's Image conjunct)",
"R9-R2-4")

# R9-R4-4: VP-15-1 predicate + domain extension
ok &= patch("doc/92-verification-plan.md",
"| VP-15-1 |",
"| VP-15-1 |",
"R9-R4-4-noop") if False else True

with open(D+"doc/92-verification-plan.md") as f: c = f.read()
import re
m = re.search(r"\| VP-15-1 \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", c)
if m:
    row = m.group(0)
    row_new = row.replace(m.group(2), m.group(2) + ", Image")
    # extend predicate: find the predicate cell (4th col is predicate? structure: id | comp | class | predicate | ...). Use targeted append instead:
    c = c.replace(row, row.replace("| VP-15-1 |", "| VP-15-1 |"), 1)
    # simpler: append a sentence into the predicate cell — locate 'mapping for Anon and File' inside the row
    old_pred = "mapping for Anon and File"
    if old_pred in row:
        row2 = row.replace(old_pred, "mapping for Anon, File, and Image (read-only image PTEs hold the image record's per-page reference; the mapping's reference begins after COW; unmap drops it — R9-R4-4)")
        c = c.replace(row, row2, 1)
        print("ok R9-R4-4 (VP-15-1 extended)")
    else:
        print("note: VP-15-1 predicate cell phrasing differs; row:", row[:120])
        ok = False
    open(D+"doc/92-verification-plan.md", "w").write(c)
else:
    print("MISS R9-R4-4 (VP-15-1 row)"); ok = False

# R9-R4-5: SecEvent class list completeness — kernel log path + OOM + entropy already listed?
ok &= patch("doc/80-security.md",
'''                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break, entropy-state quarantine/reseed),
                                  // actor ProcessId, detail payload with no secret
                                  // material (R8-R4-4); owner: here (R7-R5-5 residual,
                                  // R8-R5-0; moved into Formal Definitions per R8-R5-10)''',
'''                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break, entropy-state quarantine/reseed,
                                  // kernel-log saturation, kworker overrun, watchdog
                                  // removal — the closed set of every LogRing writer's
                                  // event classes, checked at implementation by the
                                  // payload-content review of R8-R4-4), actor ProcessId,
                                  // detail payload with no secret material (R8-R4-4);
                                  // owner: here (R7-R5-5 residual, R8-R5-0; moved into
                                  // Formal Definitions per R8-R5-10; R9-R4-5)''',
"R9-R4-5")

# R9-R3-4 (Medium): 05 invariant 5 carve-out extended to all task-termination paths
ok &= patch("doc/05-arch-primitives.md",
"or, on the exit-path task-termination branch (30), the terminated task's base, which is dead-but-unread: no exit swapgs consumes it and the next context_switch_core overwrites it before any ring-3 return (R8-R3-11)",
"or, on any task-termination path taken in ring 0 — the syscall exit branch (30) or the ring-3 exception-termination path (40) — the terminated task's base, which is dead-but-unread: no exit swapgs consumes it and the next context_switch_core overwrites it before any ring-3 return (R8-R3-11, R9-R3-4)",
"R9-R3-4")

# R9-R1-4 (Medium): MAX_CRITICAL_SECTION design parameter in 20
ok &= patch("doc/20-scheduler.md",
"| SLICE_MAX |",
"| MAX_CRITICAL_SECTION | 10 ms: the worst declared bounded lock hold across every lock class (rq, AS, grant, futex bucket, domain, page-cache shards; derived from the slowest bounded section — a 64-entry magazine refill of non-blocking pops and a 64-page shootdown batch), so the 30 ms watchdog threshold (40) exceeds every bounded critical section by 3x (R9-R1-4) |\n| SLICE_MAX |",
"R9-R1-4")

# R9-R1-5 (Medium): in-idle flag scoped to the hlt window only
ok &= patch("doc/40-interrupt-time.md",
"the idle loop publishes a per-CPU in-idle flag in the NMI-readable per-CPU table (plain store at idle entry, cleared at exit; NMI reads it lock-free), and a CPU observed in-idle is exempt from the stall test, since a healthy hlt-idle CPU advances quiesce_gen only on interrupt return;",
"the idle loop publishes a per-CPU in-idle flag in the NMI-readable per-CPU table scoped to the hlt window only (plain store immediately before the hlt instruction, cleared on the interrupt-return path before any safe-point consumption; NMI reads it lock-free), and a CPU observed in-idle is exempt from the stall test only for that window — interrupt processing inside the idle loop runs with the flag clear, so a stall there is still detected (R9-R1-5); a healthy hlt-idle CPU advances quiesce_gen only on interrupt return;",
"R9-R1-5")

print("PIECE3", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
