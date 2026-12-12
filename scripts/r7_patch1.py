#!/usr/bin/env python3
# Round 7 disposition patches, part 1: docs 15, 20, 25, 30, 40
import sys
D = "/home/z/my-project/keystone-os/doc/"

def patch(path, old, new, tag):
    with open(D+path) as f: c = f.read()
    if old not in c:
        print(f"MISS {tag} in {path}"); return False
    if c.count(old) != 1:
        print(f"AMBIG {tag} ({c.count(old)}x) in {path}"); return False
    with open(D+path, "w") as f: f.write(c.replace(old, new))
    print(f"ok {tag} {path}"); return True

ok = True

# --- 15: R7-R2-5 anon single-lookup fast path
ok &= patch("15-virtual-memory.md",
"""1. Under the AS lock, look up the region in the interval tree. No region, or access above perm: return KErr::Fault; the handler terminates the task (termination only in R1; there is no registered fault-event mechanism, a recorded limitation).""",
"""1. Under the AS lock, look up the region in the interval tree. No region, or access above perm: return KErr::Fault; the handler terminates the task (termination only in R1; there is no registered fault-event mechanism, a recorded limitation). Anon fast path: for an Anon fault the AS lock is held across the lookup, allocation, fill, and install in one section; order-0 alloc is O(1) and non-blocking, so the bounded-section rule holds, and one lookup suffices: every region-record mutation takes the same AS lock, so the install inside the lock is atomic against unmap and mprotect, and the step-4 revalidation does not apply to Anon faults (R7-R2-5).""",
"R7-R2-5a")

ok &= patch("15-virtual-memory.md",
"""4. Install and revalidate (R2-R2-2, R4-R2-6): under the AS lock, re-lookup the region covering the faulting vaddr;""",
"""4. Install and revalidate, File and Shared faults only (the Anon fast path installs inside its single lock section; R7-R2-5): under the AS lock, re-lookup the region covering the faulting vaddr;""",
"R7-R2-5b")

ok &= patch("15-virtual-memory.md",
"Fault cost: O(log n) region lookup and revalidation, O(1) PTE work;",
"Fault cost: O(log n) single lookup for Anon; lookup plus revalidation for File and Shared; O(1) PTE work;",
"R7-R2-5c")

# --- 15: R7-R2-8 PCID LRU stamp
ok &= patch("15-virtual-memory.md",
"""    flush_pending: AtomicBool,   // set by initiators under the AS lock; checked under
                                 // the AS lock inside the switch (05)
}""",
"""    flush_pending: AtomicBool,   // set by initiators under the AS lock; checked under
                                 // the AS lock inside the switch (05)
    switch_seq: AtomicU32,       // per-AS LRU stamp for PCID stealing, written under
                                 // the AS lock already taken inside context_switch_core
                                 // (05): one extra store per switch, no extra lock; the
                                 // steal takes the victim's AS lock (bounded section:
                                 // read cpus, send batch, wait for acks holding no
                                 // other lock) (R7-R2-8)
    mapped_pages: AtomicU64,     // per-AS mapped-page count, maintained under the AS
                                 // lock at map and unmap; the AS_FLUSH_SHARE input
                                 // (R7-R2-9)
}""",
"R7-R2-8")

# --- 15: R7-R2-9 two-threshold flush policy
ok &= patch("15-virtual-memory.md",
"For both operations, build one BatchDesc for the range (full_as when the range exceeds 64 pages); set flush_pending under the AS lock; drop the AS lock.",
"For both operations, build one BatchDesc for the range; the flush policy is two-threshold (R7-R2-9): per-page pipelined INVPCID below FULL_AS_THRESHOLD (64 pages, a design parameter with the stated cost model: pipelined per-page INVPCID vs a full-PCID flush that discards every translation in the PCID and forces refaults at DTLB fill cost), and a single full_as flush only when the range also exceeds AS_FLUSH_SHARE (25 percent of the AS's mapped_pages counter, above); a 65-page unmap inside a 4 GiB AS therefore issues 65 pipelined INVPCIDs, not a full flush. Lazy epoch-based deferral is rejected: it would add a generation check to every as_switch NOFLUSH decision and violate the O(1) switch contract (05). Set flush_pending under the AS lock; drop the AS lock.",
"R7-R2-9")

# --- 15: R7-R2-14 huge alignment rejection
ok &= patch("15-virtual-memory.md",
"1. Regions in one AS are pairwise disjoint at every published point (enforcement: error, insert rejects overlaps with KErr::Invalid).",
"""1. Regions in one AS are pairwise disjoint at every published point (enforcement: error, insert rejects overlaps with KErr::Invalid). map rejects a huge region whose vaddr is not 2 MiB-aligned or whose page count is not a multiple of 512 with KErr::Invalid, at the same validation point (R7-R2-14).""",
"R7-R2-14")

# --- 15: R7-R2-6 locked RMW w-bit clear
ok &= patch("15-virtual-memory.md",
"narrowing may clear the w bit in place for every kind (the PTE stays present, so no fault window opens);",
"narrowing may clear the w bit in place for every kind (the PTE stays present, so no fault window opens; the in-place clear is a locked RMW on the PTE preserving A and D bits, and stale writable translations on other CPUs are bounded by invariant 5's ack-gated return; R7-R2-6);",
"R7-R2-6")

# --- 20: R7-R4-9 kworker/idle guard pages
ok &= patch("20-scheduler.md",
"Deferred work handoff (permitted cycle 20/40): the ISR's bucket enqueue advances the tail and sets the per-Cpu pending dwork bit.",
"Deferred work handoff (permitted cycle 20/40): the kworker and idle-task stacks are 16 KiB with a guard page below, allocated from 10 at bring-up, so every stack class named in 80 item 4 has an owner here (R7-R4-9). The ISR's bucket enqueue advances the tail and sets the per-Cpu pending dwork bit.",
"R7-R4-9")

# --- 20: R7-R1-16 interrupt-return WCET parameter
ok &= patch("20-scheduler.md",
"| SAFE_POINT_INTERVAL | 10 ms maximum between safe points |",
"""| SAFE_POINT_INTERVAL | 10 ms maximum between safe points |
| INTERRUPT_RETURN_WCET | 2000 ns bound for the interrupt-return safe-point consumption: accounting delta commit O(1); eligibility maintenance bounded by k_max flips, O(k log n); kworker activation O(log n) enqueue. The interrupt-return path is task-context-equivalent work, excluded from the 40 ISR_WCET budget; measured by row PC-20-4 (R7-R1-16) |""",
"R7-R1-16")

# --- 20: R7-R1-21 task-context-only wake
ok &= patch("20-scheduler.md",
"3. An idle target receives the enqueue plus a reschedule IPI.",
"3. An idle target receives the enqueue plus a reschedule IPI. The rq lock is task-context only: an interrupt-context wake is not permitted in R1 (every wake producer, 50, 52, 60, and the kworker's timer callbacks, executes in task context); an ISR-side wake path publishes only per-Cpu bits, and the interrupt-return safe point performs the wake in the interrupted task's context (R7-R1-21).",
"R7-R1-21")

# --- 20: R7-R1-24 kworker completion bound
ok &= patch("20-scheduler.md",
"The kworker drains its bucket with KWORKER_BUDGET per activation and a per-item time check; timer callbacks run as DeferredWork items carrying the TimerEvent, in the kworker (never in the ISR).",
"""The kworker drains its bucket with KWORKER_BUDGET per activation and a per-item time check; timer callbacks run as DeferredWork items carrying the TimerEvent, in the kworker (never in the ISR). Saturation bound (declared, not a guarantee): a bucket item enqueued on CPU c drains within ceil(bucket_backlog * KWORKER_BUDGET / slice_share); at the declared caps (256 items, 2 ms budget, a weight-1024 kworker among at least 2 runnable) the worst per-item latency bound is 512 ms, recorded so the degradation is explicit (THPCS 9.3; R7-R1-24).""",
"R7-R1-24")

# --- 20: R7-R5-9 RT latency row pointer
ok &= patch("20-scheduler.md",
"no hard real-time claim is made in R1, so THPCS 43.1 does not yet apply; the contract is measured if a row is added at qualification.",
"no hard real-time claim is made in R1, so THPCS 43.1 does not yet apply; the bound is qualified by row PC-20-5 (R7-R5-9).",
"R7-R5-9")

# --- 25: R7-R2-10 demand-copy image load
ok &= patch("25-process.md",
"""3. Copy every verified Bytes section into private anonymous frames charged to the process quota, map with the declared perms (validated at load: rx or rw, never wx; R3-R3-10); ZeroFill sections are mapped zero-filled; BSS needs no separate step (R2-R3-7).""",
"""3. Map Bytes sections demand-copied against the image record's verified frame set (R7-R2-10): the image record retains one reference per page of every Bytes section (the frames were read once for signature and digest verification); the loader maps each section read-only against the image frames with the declared r and x perms, writable pages marked for COW at first write (validated at load: rx or rw, never wx; R3-R3-10). A read fault maps the verified image frame itself read-only (no copy; x is preserved because the source frames are verified and never writable through any mapping); a write fault takes the 15 COW path (copy through the direct map, drop the image reference after the private copy installs). ZeroFill sections are mapped zero-filled; BSS needs no separate step (R2-R3-7).""",
"R7-R2-10a")

ok &= patch("25-process.md",
"4. Every executable mapping traces to a verified image record held by this process; image sections are private copies, never page-cache aliases (enforcement: audit; 80 restates).",
"4. Every executable mapping traces to a verified image record held by this process; image sections are demand-copied private frames or read-only mappings of verified image frames, never page-cache aliases (enforcement: audit; 80 restates; R7-R2-10).",
"R7-R2-10b")

ok &= patch("25-process.md",
"Handle lookup O(1); spawn O(image size) for the copy; teardown O(slots + mappings). Space: O(table capacity + image size + quota).",
"Handle lookup O(1); spawn O(validation) plus the digest pass (copies are demand-paged per fault); teardown O(slots + mappings). Space: O(table capacity + image size + quota).",
"R7-R2-10c")

ok &= patch("25-process.md",
"The private-copy image load costs one copy per load, charged to the quota; this is the accepted price of removing the page-cache alias for code.",
"The image load is demand-copied (R7-R2-10): only touched pages are ever copied, so spawn cost is O(validation) and the boot and composite objectives are not charged for never-executed text; eager copy would win only under a touch-all-then-exit workload profile, which is not the declared one. The image record's frame set is released at teardown after the last mapping drops.",
"R7-R2-10d")

# --- 25: image record holds verified frames (R7-R2-10 support)
ok &= patch("25-process.md",
"""ImageId      = struct {
    alg:       enum { Ed25519 },
    key:       SigningKeyRef,      // the embedded root, or a delegated key whose usage
                                  // scope covers this image class (80's DelegatedKey
                                  // scoping, R2-R4-1)
    digest:    [u8; 32],
}""",
"""ImageId      = struct {
    alg:       enum { Ed25519 },
    key:       SigningKeyRef,      // the embedded root, or a delegated key whose usage
                                  // scope covers this image class (80's DelegatedKey
                                  // scoping, R2-R4-1)
    digest:    [u8; 32],
    frames:    Vec<FrameId>,      // the verified image frame set, one reference per
                                  // Bytes page, retained until teardown; the demand-copy
                                  // mapping source (R7-R2-10)
}""",
"R7-R2-10e")

# --- 30: R7-R3-1 sysret canonicality failure branch
ok &= patch("30-syscall-abi.md",
"check the restored RIP for canonicality, execute sysret.",
"check the restored RIP for canonicality and execute sysret; a non-canonical restored RIP does not execute sysret: the stub routes to the 40 task-termination path (KErr::Fault plus audit event) with GS state restored per the two-interval rule (05 invariant 5) before termination, the only sanctioned failure branch on the exit path; the check itself is mandatory for soundness, since sysret with a non-canonical RCX raises #GP in ring 0, the CVE-2014-8139 class (R7-R3-1).",
"R7-R3-1")

# --- 30: R7-R3-2 batch STAC/CLAC brackets
ok &= patch("30-syscall-abi.md",
"the kernel brackets every accessor with STAC and CLAC within the bounds of the single access;",
"the kernel brackets every accessor with STAC and CLAC within the bounds of the single access; batch accessors (copy_in_batch, copy_out_batch, owned by 15) bracket one contiguous validated batch with a single STAC/CLAC pair while per-entry #PF fixup granularity is retained (FixupTbl recovery is per entry, independent of bracket width); single-word accessors keep the per-access bracket; the residual wider AC window is recorded in the 80 speculative-execution exception record (R7-R3-2).",
"R7-R3-2")

# --- 30: R7-R3-3 user-mode clock readout + R7-R3-7 data-page wording
ok &= patch("30-syscall-abi.md",
"""    tsc_hz:      SeqLock<u64>,   // calibrated at boot; invariant TSC is mandatory (01)
    cpu_online:  SeqLock<Bitmap>,
}""",
"""    tsc_hz:      SeqLock<u64>,   // calibrated at boot; invariant TSC is mandatory (01)
    tsc_readout: SeqLock<TscReadout>, // {tsc_base: u64, mono_base: u64, mult: u64}, one
                                 // reciprocal pair (shift 32) per timekeeper pass; the
                                 // user-mode fast path computes mono = mono_base +
                                 // (rdtscp() - tsc_base) * mult >> 32 inline in the 65
                                 // runtime: one acquire-load of the sequence, one
                                 // RDTSCP, re-check, retry on change or odd (R7-R3-3);
                                 // monotonicity is preserved because per-CPU TSC is
                                 // non-decreasing and resync is forward-only (40), and
                                 // multiplication by a positive constant is monotone
    cpu_online:  SeqLock<Bitmap>,
}""",
"R7-R3-3a")

ok &= patch("30-syscall-abi.md",
"User readers on the code page acquire-load the sequence, read fields, re-check, retry on change or odd.",
"User readers of the data page fields acquire-load the sequence, read fields, re-check, retry on change or odd; the entry_clock_read code-page entry point remains as a compatibility veneer for one ABI version, with the inline readout sequence as the documented fast path (R7-R3-3, R7-R3-7).",
"R7-R3-3b")

# --- 30: batch accessor mention in cost line
ok &= patch("30-syscall-abi.md",
"Cost: trivial non-blocking call O(1); validation O(1) per pointer with copy cost O(len).",
"Cost: trivial non-blocking call O(1); validation O(1) per pointer with copy cost O(len); batch accessors amortize the STAC/CLAC pair over the batch (R7-R3-2).",
"R7-R3-2b")

# --- 40: R7-R1b-3 Vyukov MPMC bucket
ok &= patch("40-interrupt-time.md",
"""WorkBucket  = struct {
    ring:     [DeferredWork; 256],
    head:     AtomicU32,          // consumer
    tail:     AtomicU32,          // producer, release-published
}""",
"""WorkBucket  = struct {           // bounded Vyukov MPMC ring (R7-R1b-3): a slot claims
    ring:     [DeferredWork; 256], // by CAS on seq == 2i, the producer writes the slot,
    seq:      [AtomicU32; 256],   // release-stores seq = 2i+1, then advances tail as a
                                   // hint; the consumer validates seq == 2j+1 with an
                                   // acquire load, consumes, release-stores seq = 2j+2,
                                   // advances head; two producers (local ISR plus one
                                   // defer_to) and nested-ISRs-over-ISRs on the same CPU
                                   // cannot lose an increment or expose a half-written
                                   // slot; one extra CAS and one release store per item,
                                   // absorbed in the ISR_WCET bound, no lock taken
    head:     AtomicU32,          // consumer
    tail:     AtomicU32,          // producer hint; the per-slot seq store is the
                                  // visibility authority (R7-R1b-3)
}""",
"R7-R1b-3a")

ok &= patch("40-interrupt-time.md",
"4. WorkBucket items are visible to the consumer only after the release store of tail (enforcement: Construct, verified by 92 row VP-40-2).",
"4. WorkBucket items are visible to the consumer only after the per-slot release store of seq; the tail advance is a hint (enforcement: Construct, verified by 92 row VP-40-2).",
"R7-R1b-3b")

# --- 40: R7-R1-19 ISR never holds the heap lock
ok &= patch("40-interrupt-time.md",
"Interrupt context performs only lock-free per-CPU publication (the bucket tail advance with a release store, the accounting delta into per-Cpu fields, the expired-event list) and then returns.",
"Interrupt context performs only lock-free per-CPU publication (the bucket per-slot seq publication, the accounting delta into per-Cpu fields, the expired TimerId list) and then returns; the ISR never takes the timer heap's interrupt-disabling local lock: it compares the armed deadline against the current TSC and appends expired TimerIds to a per-CPU lock-free expired list with a release store; the kworker holds the heap lock once, extracts the expired events O(k log n), and enqueues the DeferredWork items (R7-R1-19).",
"R7-R1-19")

# --- 40: R7-R1-18 TSC-to-ns conversion
ok &= patch("40-interrupt-time.md",
"Clock: invariant TSC mandatory, calibrated at boot against HPET; cross-CPU synchronization uses a boot-time handshake and a SKEW_CHECK periodic skew check.",
"Clock: invariant TSC mandatory, calibrated at boot against HPET; the TSC-to-ns conversion uses a per-CPU precomputed reciprocal pair (shift 32, exact for all hz below 4 GHz) computed at bring-up, and the 64-bit rollover horizon (2^64 / hz, about 195 years at a 3 GHz class invariant TSC) is recorded here; the ABI data page publication uses the housekeeping CPU's converted TSC under the seqlock (30) (R7-R1-18). Cross-CPU synchronization uses a boot-time handshake and a SKEW_CHECK periodic skew check.",
"R7-R1-18")

print("PART1", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
