#!/usr/bin/env python3
# Round 8 disposition patches — clean rewrite. All multi-line strings triple-quoted.
import sys
D = "/home/z/my-project/keystone-os/"

def patch(rel, old, new, tag):
    with open(D+rel) as f: c = f.read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} in {rel}"); return False
    with open(D+rel, "w") as f: f.write(c.replace(old, new))
    print(f"ok {tag}"); return True

ok = True

# R8-R1b-1 (High): idle watchdog false positive
ok &= patch("doc/40-interrupt-time.md",
"the stall test is two successive reads of quiesce_gen, one per NMI, with no generation advance between them.",
"the stall test is two successive reads of quiesce_gen, one per NMI, with no generation advance between them; idle exemption (R8-R1b-1): the idle loop publishes a per-CPU in-idle flag in the NMI-readable per-CPU table (plain store at idle entry, cleared at exit; NMI reads it lock-free), and a CPU observed in-idle is exempt from the stall test, since a healthy hlt-idle CPU advances quiesce_gen only on interrupt return; the exemption is bounded by the interrupt return being a safe point, so a CPU that never takes an interrupt for 30 ms while not in-idle is the actual stall signal; the 30 ms threshold exceeds every declared bounded critical section (20).",
"R8-R1b-1")

# R8-R1b-2: clamp carried ve
ok &= patch("doc/20-scheduler.md",
"carried unchanged across sleeps; initialized to the target runqueue's vtime",
"clamped at wake rebase: the rebase applies ve = max(ve_carried, vtime_dst - 2*SLICE_MAX) so unclamped negative lag cannot accumulate with sleep duration (a long-sleeping task wakes with bounded credit, preventing back-to-back SLICE_MAX monopolization; R8-R1b-2); initialized to the target runqueue's vtime",
"R8-R1b-2")

# R8-R1b-3: set_param on queued task
ok &= patch("doc/20-scheduler.md",
"SetWeight does not change it (R2-R1-10)",
"SetWeight does not change it (R2-R1-10). set_param on a queued task (R8-R1b-3): SetWeight and SetClass recompute vd from ve with the new weight and reinsert under the rq lock; SetClass RT->Fair reinitializes ve to the target runqueue's vtime (zero initial lag, the first-enqueue rule reapplied) and records ve_base at that enqueue",
"R8-R1b-3")

# R8-R1b-4: RT latency contract qualification
ok &= patch("doc/20-scheduler.md",
"no hard real-time claim is made in R1, so THPCS 43.1 does not yet apply; the bound is qualified by row PC-20-5 (R7-R5-9).",
"no hard real-time claim is made in R1, so THPCS 43.1 does not yet apply; the bound is qualified: unthrottled, strictly-outranking wakes only; a throttled RT wake waits for the window to decay (order 100 ms), and a same-priority FIFO peer is not preempted (unbounded within its queue) (R8-R1b-4); the bound is qualified by row PC-20-5 (R7-R5-9).",
"R8-R1b-4")

# R8-R1b-5 / R8-R5-5: WorkCtx payload types
ok &= patch("doc/40-interrupt-time.md",
'''WorkCtx      = struct {           // the fixed-size context record carried with every
                                  // deferred item: one tagged union of { DmaC { ring,
                                  // cid }, Timer { ev: TimerEvent }, NetRx { frame },
                                  // Klog { rec } } with a declared size budget of 64 B,
                                  // no allocation at enqueue (owner: here; R7-R5-5
                                  // residual, R8-R5-0)
    tag:       u8,
    payload:   [u8; 56],
}''',
'''WorkCtx      = struct {           // the fixed-size context record carried with every
                                  // deferred item, a tagged union with declared variant
                                  // payload types and a 64 B size budget, no allocation
                                  // at enqueue (owner: here; R7-R5-5 residual, R8-R5-0;
                                  // payload types per R8-R1b-5):
                                  // DmaC { ring: RingId (50), cid: u32 }
                                  // Timer { ev: TimerEvent } (this document)
                                  // NetRx { frame: FrameId } (10)
                                  // Klog { idx: u32 } — an index into the pre-allocated
                                  // 65 LogRing, never an inline record
    tag:       u8,
    payload:   [u8; 56],
}''',
"R8-R1b-5")

# R8-R1b-6: vtime domain
ok &= patch("doc/20-scheduler.md",
"    vtime:     u64,               // per-rq virtual clock; advanced at the safe point by",
"    vtime:     u64,               // per-rq virtual clock, domain [0, 2^62): the advance rate is at most 1024/88 of real time and the uptime bound of 2^63 ns of real time keeps vtime below 2^62 with margin; the rollover horizon is recorded here as with the TSC in 40 (R8-R1b-6); advanced at the safe point by",
"R8-R1b-6")

# R8-R1b-7: load metric definition
ok &= patch("doc/20-scheduler.md",
"    load:      AtomicU64,         // weighted runnable sum: the balancing metric",
"    load:      AtomicU64,         // balancing metric: the weight sum of queued plus running tasks; a pull is authorized when (remote - local) * 100 >= BALANCE_THRESHOLD * remote, and an idle CPU (local load 0) always authorizes an idle pull (R8-R1b-7)",
"R8-R1b-7")

# R8-R2-1: Sub rows in transition table
ok &= patch("doc/10-frame-allocator.md",
"| (Boot, any) | any | never; boot frames are not allocatable | none |",
"""| (Owned, 0) | (Sub, stamp=head low 8 bits) | split critical section, domain lock held | Acquire on the CAS |
| (Sub, any) | (Free or Magazine, 0) | last-drop free winner, before list insertion | release on list insert |
| (Sub, any) | any other | never; retain, drop_ref, and free on a Sub-tagged frame return KErr::Invalid | none |
| (Boot, any) | any | never; boot frames are not allocatable | none |""",
"R8-R2-1")

# R8-R2-2: live semantics + OOM stage-0 formula
ok &= patch("doc/10-frame-allocator.md",
"    live:     AtomicI64,           // owned frames, line-padded; updated once per refill",
"    live:     AtomicI64,           // frames not on the free lists or edge pools (owned plus magazine-resident), line-padded; updated once per refill",
"R8-R2-2a")

ok &= patch("doc/10-frame-allocator.md",
"batch (increment by the batch size under the domain lock) and once per batch drain, never per pop (R7-R2-1)",
"batch (increment by the batch size under the domain lock) and once per batch drain, never per pop (R7-R2-1); a drain is frames leaving magazine space to the buddy or edge pools under the domain lock (decrement by the drained count); the quiescent identity of invariant 5 is the state classification, not this counter (R8-R2-2); global free memory for 80's stage-0 OOM trigger is the sum over domains of (buddy free_count + edge pool count + the sum of magazine len), the formula named as the 80 stage-0 input",
"R8-R2-2b")

# R8-R2-3: AS-into-domain exception + huge Anon carve-out
ok &= patch("doc/15-virtual-memory.md",
"Anon fast path: for an Anon fault the AS lock is held across the lookup, allocation, fill, and install in one section; order-0 alloc is O(1) and non-blocking, so the bounded-section rule holds, and one lookup suffices: every region-record mutation takes the same AS lock, so the install inside the lock is atomic against unmap and mprotect, and the step-4 revalidation does not apply to Anon faults (R7-R2-5).",
"Anon fast path, 4 KiB only (R7-R2-5, R8-R2-3): for an order-0 Anon fault the AS lock is held across the lookup, allocation, fill, and install in one section; the order-0 magazine pop is O(1) lock-free, and the worst case is one magazine refill: the domain lock nested inside the AS lock for O(REFILL_BATCH) <= 64 bounded non-blocking list pops — the AS-into-domain nesting is the sanctioned exception to the 20 global order, sound because the domain lock is a leaf (10 acquires nothing above itself), recorded in 20's order text; one lookup suffices: every region-record mutation takes the same AS lock, so the install inside the lock is atomic against unmap and mprotect, and the step-4 revalidation does not apply to order-0 Anon faults. A huge Anon fault (order-9 alloc, 2 MiB fill) drops the AS lock before allocation and the fill and revalidates at install per the step-4 discipline; the 2 MiB fill does not run under the AS lock (R8-R2-3).",
"R8-R2-3")

# R8-R2-4 (FASTER-DESIGN-PROPOSED): PCID steal lock release
ok &= patch("doc/15-virtual-memory.md",
'''                                 // steal takes the victim's AS lock (bounded section:
                                 // read cpus, send batch, wait for acks holding no
                                 // other lock)''',
'''                                 // steal takes the victim's AS lock (bounded section:
                                 // read cpus, mark the victim PCID-less with the
                                 // sentinel, set flush_pending, bump switch_seq), then
                                 // releases the AS lock before building the
                                 // BatchDesc, applying the self-flush, sending
                                 // ipi_shootdown, and waiting for acks holding no
                                 // lock at all (R8-R2-4); a CPU concurrently switching
                                 // into the victim AS after the steal reads
                                 // flush_pending under the AS lock inside
                                 // context_switch_core and flushes (05 invariant 6)''',
"R8-R2-4")

# R8-R2-5a: 05 full_as comment
ok &= patch("doc/05-arch-primitives.md",
"    full_as:  bool,               // above the 64-page threshold: single PCID flush",
"    full_as:  bool,               // set by the initiator per 15's two-threshold policy: range above 64 pages AND above 25 percent of the AS's mapped_pages; single PCID flush (R8-R2-5)",
"R8-R2-5a")

# R8-R2-5b: 15 design-parameter table
ok &= patch("doc/15-virtual-memory.md",
"```text\nVAddr       = usize               // canonical 48-bit; kernel higher half at 0xFFFF_8000_0000_0000",
"""Design parameters (recorded here per the 90 boundary rule; R8-R2-5, R8-R5-12):

| Parameter | Value |
|---|---|
| FULL_AS_THRESHOLD | 64 pages: pipelined per-page INVPCID below, full-PCID flush above (cost model: per-page INVPCID is pipelined; a full flush discards every translation in the PCID and forces refaults at DTLB fill cost) |
| AS_FLUSH_SHARE | 25 percent of the AS's mapped_pages: full_as additionally requires the range to exceed this share, so a 65-page unmap inside a 4 GiB AS issues 65 pipelined INVPCIDs, not a full flush |

```text
VAddr       = usize               // canonical 48-bit; kernel higher half at 0xFFFF_8000_0000_0000""",
"R8-R2-5b")

# R8-R2-6a: Image region kind
ok &= patch("doc/15-virtual-memory.md",
"    Kernel,\n}",
"""    Kernel,
    Image(ImageId),               // a region backing a verified image section (25's
                                  // demand-copy load; R7-R2-10, R8-R2-6): read faults
                                  // install the verified image frame read-only with
                                  // no allocation and no page-cache fill (the image
                                  // record holds the per-page reference for read-only
                                  // PTEs; the mapping's reference begins after COW);
                                  // write faults (rw sections only) take the COW path
                                  // and drop the image record's per-page reference
                                  // after the private copy installs; x is possible only
                                  // on regions carrying an image record (this kind or
                                  // the Region.image flag on Anon); never a page-cache
                                  // alias
}""",
"R8-R2-6a")

ok &= patch("doc/15-virtual-memory.md",
"    image:   Option<ImageId>,     // set when the region backs a verified image section;",
"    image:   Option<ImageId>,     // set when the region backs a verified image section (the Image kind carries it; Anon regions with this flag follow the Image fault rules; R8-R2-6);",
"R8-R2-6b")

ok &= patch("doc/15-virtual-memory.md",
"4. Install and revalidate, File and Shared faults only (the Anon fast path installs inside its single lock section; R7-R2-5):",
"4. Install and revalidate, File, Shared, and Image write faults only (the order-0 Anon and Image read faults install inside their single lock section, O(1) work with no allocation; R7-R2-5, R8-R2-6):",
"R8-R2-6c")

# R8-R2-7: image charge transfer
ok &= patch("doc/25-process.md",
"Any failure aborts before any mapping is created (transactionality; 92 row VP-25-1).",
"Any failure aborts before any mapping is created (transactionality; 92 row VP-25-1). At step-3 completion the image frame set's charge transfers from the spawner's charged counter to the child's in one step (spawner decremented, child incremented by the frame count), checked against the child's quota; KErr::NoMem aborts the spawn before the first task enqueue, and the rollback releases the record; per-page COW drops release the child's charge incrementally as references drop (R8-R2-7).",
"R8-R2-7")

# R8-R2-8: 55 lock order + LRU insertion + per-volume scoping
ok &= patch("doc/55-filesystem.md",
'''                                  // fill protocol identical to the
                                  // per-volume form (lookup, release, allocate and read,
                                  // re-take, checked insert with retain, one retry);
                                  // LRU updated at eviction granularity under a coarse
                                  // reclaim lock; inside domain in the 20
                                  // order; the fill never holds a shard lock across allocation
                                  // or device I/O (R4-R2-4, R7-R2-12)''',
'''                                  // fill protocol identical to the per-volume form
                                  // (lookup, release, allocate and read, re-take,
                                  // checked insert with retain, one retry); the coarse
                                  // reclaim lock is OUTSIDE the shard locks in the 20
                                  // order (page-cache class: coarse, then shard); the
                                  // fill's checked-insert takes the shard lock then the
                                  // coarse lock for the LRU insertion, in that order,
                                  // never the reverse; the evictor takes the coarse
                                  // lock then the victim's shard lock; the LRU
                                  // insertion happens at fill completion (the eviction
                                  // granularity applies to position updates, not
                                  // insertion; R8-R2-8); PageCache is per-volume with
                                  // per-volume shard arrays and per-volume LRU lists;
                                  // inside domain in the 20 order; the fill never holds
                                  // a shard lock across allocation or device I/O
                                  // (R4-R2-4, R7-R2-12)''',
"R8-R2-8")

# R8-R2-9: Sub stamp is zero in R1
ok &= patch("doc/10-frame-allocator.md",
"the split step additionally stamps every covered frame's word to the Sub state with the owning head's low bits in bits 32..39",
"the split step additionally stamps every covered frame's word to the Sub state with the owning head's low bits in bits 32..39 (the stamp is identically 0 for all R1 splits: order-9 heads are 512-frame aligned, so the low 8 bits are zero; the stamp is reserved-zero until a smaller split order exists; R8-R2-9)",
"R8-R2-9")

# R8-R2-10: x-preservation scope
ok &= patch("doc/25-process.md",
"x is preserved because the source frames are verified and never writable through any mapping",
"x is preserved because the source frames are verified and never writable through any user mapping; the kernel direct-map alias is RW NX kernel-only (15, registered unsafe operation U2) and outside the ring-3 attacker model of 80 (R8-R2-10)",
"R8-R2-10")

# R8-R2-11: switch_seq wrap
ok &= patch("doc/15-virtual-memory.md",
"    switch_seq: AtomicU32,       // per-AS LRU stamp for PCID stealing, written under",
"    switch_seq: AtomicU64,       // per-AS LRU stamp for PCID stealing (u64: no realistic wrap, 8 B per AS, 32 KiB at the 4096 AS cap; R8-R2-11), written under",
"R8-R2-11")

# R8-R3-1 (High): tsc_readout product bound
ok &= patch("doc/30-syscall-abi.md",
'''                                 // monotonicity is preserved because per-CPU TSC is
                                 // non-decreasing and resync is forward-only (40), and
                                 // multiplication by a positive constant is monotone''',
'''                                 // monotonicity is preserved because per-CPU TSC is
                                 // non-decreasing and resync is forward-only (40), and
                                 // multiplication by a positive constant is monotone
                                 // below the product bound: the u64 product
                                 // (rdtscp()-tsc_base)*mult fits only when the elapsed
                                 // time since tsc_base is below 2^32 ns; the readout is
                                 // republished every TIMEKEEPER_INTERVAL (1 ms, three
                                 // orders inside the bound) and the timekeeper rebases
                                 // tsc_base at every publication, so a readout ages
                                 // at most one interval on a live system (R8-R3-1)''',
"R8-R3-1a")

ok &= patch("doc/40-interrupt-time.md",
"the ABI data page publication uses the housekeeping CPU's converted TSC under the seqlock (30) (R7-R1-18).",
"the ABI data page publication uses the housekeeping CPU's converted TSC under the seqlock (30) (R7-R1-18); the tsc_readout triple (tsc_base, mono_base, mult) is republished every TIMEKEEPER_INTERVAL with tsc_base rebased at every publication, and on timekeeper restart after a stall or a housekeeping-CPU removal the first act is a fresh publication with a new tsc_base (a forward-only step), so a readout can never age past the 2^32 ns product bound of 30's inline readout (R8-R3-1).",
"R8-R3-1b")

# R8-R3-2: 80 exception record for the AC window
ok &= patch("doc/80-security.md",
"| Compensating controls | source-level no-secret-index and no-secret-branch rule already stated | mount validation (55), single-operator scope, audit events on every verify, the ksboot version floor (70; R7-R4-11) |",
"""| Compensating controls | source-level no-secret-index and no-secret-branch rule already stated | mount validation (55), single-operator scope, audit events on every verify, the ksboot version floor (70; R7-R4-11) |
| Scope | the wider AC window of batch accessor brackets (30) during which ring-0 code including nested interrupt handlers runs with EFLAGS.AC=1 (R8-R3-2) | — |
| Reason | per-entry brackets relaxed to one bracket per contiguous validated batch for batch throughput (R7-R3-2) | — |
| Risk | kernel accesses to user memory inside the window are not SMAP-checked; nested ISR code inherits AC=1 | — |
| Compensating controls | per-entry FixupTbl recovery independent of bracket width, ISRs perform no user-memory access (40), CR0.AM cleared so #AC cannot arise (R6-R3-1), single-operator deployment; expiration at R1 close, approving authority the spec owner, approval in the round-8 round record | — |""",
"R8-R3-2")

# R8-R3-3: 50 step 5 inline/deferred consistency
ok &= patch("doc/50-io-completion.md",
"5. Submit per op class (R5-R3-2): storage ops (Read, Write, Sync) are submitted to the device queue within the syscall; NetSend and NetRecv are enqueued as deferred items to the flow CPU's kworker per 52, which performs the device submission.",
"5. Submit per op class (R5-R3-2): storage ops (Read, Write, Sync) are submitted to the device queue within the syscall; NetRecv and cross-CPU NetSend are enqueued as deferred items to the flow CPU's kworker per 52, which performs the device submission; a NetSend whose submitting CPU equals the flow CPU executes inline in the caller's task context per 52 (same validation, pinning, quota, and error-CQE rules), eliminating the deferral hop (R8-R3-3).",
"R8-R3-3")

# R8-R3-4: inline send quota accounting
ok &= patch("doc/52-network-stack.md",
"Either way all socket state manipulation is flow-CPU only (invariant 5 holds: inline execution runs on the flow CPU);",
"Both paths perform identical accounting (R8-R3-4): the pinned set is enqueued in tx_q and charged against the socket's ByteQuota before the doorbell store; a quota- or queue-exceeded entry produces an error CQE (KErr::NoMem) for that entry before the head advance, exactly as a per-entry failure at either hop does (50 invariant 6); completion dequeues the tx_q entry and drops the pins identically, so accounting is path-independent. Either way all socket state manipulation is flow-CPU only (invariant 5 holds: inline execution runs on the flow CPU);",
"R8-R3-4")

# R8-R3-5 + R8-R3-7: scratch reentrancy + barrier tag on inline path
ok &= patch("doc/52-network-stack.md",
"(validate, pin, build headers in the per-CPU scratch, offload bits, release-store doorbell)",
"(validate, pin, build headers in the per-CPU scratch, offload bits, release-store doorbell; the scratch use interval, header build through the doorbell store, bounded O(1), runs with preemption disabled — mirroring 10's magazine rule — so no safe point or kworker activation can interleave; the kworker holds the same rule, making the two contexts mutually exclusive by construction (R8-R3-5); a barrier precedes the doorbell on KS-B, 05)",
"R8-R3-5")

# R8-R3-6: 30 alignment phrasing
ok &= patch("doc/30-syscall-abi.md",
"from the GS base (the instruction itself does not switch stacks), aligns RSP to 16 bytes, publishes per-CPU current-task state,",
"from the GS base (the instruction itself does not switch stacks; RSP is 16-aligned by construction — 05 cur_kstack — so the stub performs no alignment arithmetic, R8-R3-6), publishes per-CPU current-task state,",
"R8-R3-6")

# R8-R3-8: 65 runtime clock fast path
ok &= patch("doc/65-user-space.md",
"    wrappers: [SysWrapper; 13],   // SysWrapper = struct { id: SyscallId, entry: fn",
"""    clock:    ClockFastPath,     // the runtime hosts the clock fast path (30): the
                                  // inline tsc_readout sequence (acquire-load of the
                                  // seqlock, RDTSCP, field reads, re-check, retry per
                                  // 30) as the documented fast path; the ABI code
                                  // page's entry_clock_read veneer is retained for one
                                  // ABI version; entry_getcpu uses RDTSCP's TSC_AUX
                                  // per 05 (R8-R3-8)
    wrappers: [SysWrapper; 13],   // SysWrapper = struct { id: SyscallId, entry: fn""",
"R8-R3-8")

# R8-R3-9: 70 4b overlap list
ok &= patch("doc/70-boot.md",
"then perform the remaining BSP-local bring-up work that needs no other CPU (x2APIC setup, topology and NUMA detection, per-CPU area and GDT/TSS construction) during the 10 ms INIT wait, overlapping rather than idling it (R7-R3-6)",
"then perform the remaining BSP-local bring-up work that needs no other CPU and postdates step a's x2APIC setup and topology/NUMA detection (per-CPU area, GDT/TSS, and trampoline construction for all CPUs) during the 10 ms INIT wait, overlapping rather than idling it (R7-R3-6, R8-R3-9)",
"R8-R3-9")

# R8-R3-10 / R8-R5-9: duplicated sentences in 52
ok &= patch("doc/52-network-stack.md",
"Link delivery in R1 uses a statically configured next-hop gateway MAC recorded in the boot config, and the network time service is configured by IP address; ARP/NDP, ICMP, DHCP, and DNS are deferred to R2 with the deferral recorded in 01 (R7-R5-2). Link delivery in R1 uses a statically configured next-hop gateway MAC recorded in the boot config, and the network time service is configured by IP address; ARP/NDP, ICMP, DHCP, and DNS are deferred to R2 with the deferral recorded in 01 (R7-R5-2). Cost:",
"Link delivery in R1 uses a statically configured next-hop gateway MAC recorded in the boot config, and the network time service is configured by IP address; ARP/NDP, ICMP, DHCP, and DNS are deferred to R2 with the deferral recorded in 01 (R7-R5-2). Cost:",
"R8-R3-10")

# R8-R3-11: 05 invariant 5 termination carve-out
ok &= patch("doc/05-arch-primitives.md",
"while the CPU is in ring 0, KGSB holds the user GS base of the context that will next run in ring 3",
"while the CPU is in ring 0, KGSB holds the user GS base of the context that will next run in ring 3, or, on the exit-path task-termination branch (30), the terminated task's base, which is dead-but-unread: no exit swapgs consumes it and the next context_switch_core overwrites it before any ring-3 return (R8-R3-11)",
"R8-R3-11")

# R8-R3-12: renumber 80 hardening item 12 -> 8
ok &= patch("doc/80-security.md",
"12. ABI page contents are declared non-secret (clock values, the cpu_online bitmap):",
"8. ABI page contents are declared non-secret (clock values, the cpu_online bitmap):",
"R8-R3-12")

# R8-R4-2: clock-adjustment entry point + bound
ok &= patch("doc/80-security.md",
"the UEFI boot-services interfaces consumed by ksboot (GOP mode, memory map, variable services; 70) (R7-R4-3, R7-R4-8, R7-R4-18).",
"the UEFI boot-services interfaces consumed by ksboot (GOP mode, memory map, variable services; 70), and the clock-adjustment values supplied by the network time service through sys_clock_ops (30/40/65), validated against the declared step bound and the forward-only step-monotonic rule (R7-R4-3, R7-R4-8, R7-R4-18, R8-R4-2).",
"R8-R4-2a")

ok &= patch("doc/40-interrupt-time.md",
"| TIMEKEEPER_INTERVAL | 1 ms |",
"""| TIMEKEEPER_INTERVAL | 1 ms |
| CLOCK_ADJUST_MAX | 500 ms step magnitude: sys_clock_ops values outside [-CLOCK_ADJUST_MAX, +CLOCK_ADJUST_MAX] are rejected with KErr::Invalid; accepted steps are applied forward-only at the next timekeeper pass (the step-monotonic rule; the network time service is an untrusted input source, 80 entry-point list; R8-R4-2) |""",
"R8-R4-2b")

# R8-R4-3: eIBRS-class gating
ok &= patch("doc/70-boot.md",
"read IA32_ARCH_CAPABILITIES and record the mitigation-presence bits (RDCL_NO or equivalent) that select 80 item 10's no-software-thunking branch, with the branch taken recorded in the BootRecord (R7-R4-13).",
"read IA32_ARCH_CAPABILITIES and record the mitigation-presence bits that select 80 item 10's no-software-thunking branch: RDCL_NO (rogue-data-cache-load immunity) AND branch-injection mitigation presence (the eIBRS/IBRS_ALL-class bits), since RDCL_NO alone does not cover the cross-address-space scope of 80's exception record; both bit classes and the taken branch are recorded in the BootRecord, and the retpoline-class fallback applies otherwise (R7-R4-13, R8-R4-3).",
"R8-R4-3")

# R8-R4-4: no secrets in logs
ok &= patch("doc/80-security.md",
"Audit: security events (image verification failures, grant revocations, OOM kills with dampening counters, entropy state, IOMMU violations, log chain breaks) go to the structured log (65) with bounded formatting",
"Audit: security events (image verification failures, grant revocations, OOM kills with dampening counters, entropy state (counters and health-test status only), IOMMU violations, log chain breaks) go to the structured log (65) with bounded formatting; detail payloads and log records carry no secret material — no keys, no DRBG key or counter, no entropy samples, no raw memory contents (THPCS 34.10; enforcement: audit, payload-content review at implementation; R8-R4-4)",
"R8-R4-4")

# R8-R4-5 / R8-R5-7: 80 invariant 2 rewording
ok &= patch("doc/80-security.md",
"2. No unsigned image is ever mapped executable; verification precedes mapping; image sections are private copies (enforcement: audit; 25 invariant 4).",
"2. No unsigned image is ever mapped executable; verification precedes mapping; image sections are demand-copied private frames or read-only mappings of verified image frames owned by the process, never page-cache aliases (enforcement: audit; 25 invariant 4; R8-R4-5).",
"R8-R4-5")

# R8-R4-6: fold VP-60-1c into VP-60-1a
ok &= patch("doc/92-verification-plan.md",
"| VP-60-1a | 60 grant_revoke epoch vs. grant_map | OWNERSHIP | no publish ever occurs for an unvalidated epoch: a racing map either records before the epoch advance and is torn down by the revoke, or fails | one revoke racing one grant_map | 60 steps, 60 paths, 10 loops, 30 s |",
"| VP-60-1a | 60 grant_revoke epoch vs. grant_map (with 15's failed-map fault path as environment) | OWNERSHIP | no publish ever occurs for an unvalidated epoch: a racing map either records before the epoch advance and is torn down by the revoke, or fails; a fault during a failed map never resolves a dead grant | one revoke racing one grant_map, one fault during the failed map | 60 steps, 60 paths, 10 loops, 30 s (R8-R4-6: the former VP-60-1c conjunct folded here; VP-60-4 holds the Shared-fault obligation) |",
"R8-R4-6")
with open(D+"doc/92-verification-plan.md") as f: c = f.read()
old_row = "| VP-60-1c | 15 Shared fault path (with 60 grant liveness check) | OWNERSHIP | a fault during a failed map never resolves a dead grant; a Shared-region fault never installs a PTE for a frame whose references are already dropped (R5-R4-1) | one dead grant, one faulting task, frames freed and reallocated | 50 steps, 50 paths, 10 loops, 30 s |\n"
if old_row in c:
    c = c.replace(old_row, "")
    with open(D+"doc/92-verification-plan.md", "w") as f: f.write(c)
    print("ok R8-R4-6b (removed VP-60-1c row)")
else:
    print("MISS R8-R4-6b"); ok = False

# R8-R4-7: VP-60-0 grant_create transactionality
ok &= patch("doc/92-verification-plan.md",
"| VP-60-1a | 60 grant_revoke epoch vs. grant_map",
"| VP-60-0 | 60 grant_create | TRANSACTIONALITY | validation failure at any check (range, kind, perm, the 32-page cap boundary) mutates no state: no retains, no grant object, no charge change | ranges within the user half, perm r and w, the 32-page cap boundary, mixed region kinds | 50 steps, 50 paths, 10 loops, 30 s (R8-R4-7) |\n| VP-60-1a | 60 grant_revoke epoch vs. grant_map",
"R8-R4-7")

# R8-R4-8: DRBG risk wording
ok &= patch("doc/80-security.md",
"| Risk | timing side channel on the DRBG state, bounded by RDRAND-sourced entropy and single-operator scope | substitution of an older still-validly-signed image pair; attacker needs volume write access |",
"| Risk | a timing side channel on the DRBG state could let a local process predict its own and other processes' random outputs; bounded by single-operator scope, the source-level no-secret-index and no-secret-branch rule, and the evidence deadline at R1 close (R8-R4-8) | substitution of an older still-validly-signed image pair; attacker needs volume write access |",
"R8-R4-8")

# R8-R4-10: CFI/ASI deferral exception-record fields
with open(D+"doc/80-security.md") as f: c = f.read()
old_cfi = "Kernel CFI: deferred pending target hardware; review tied to target matrix population."
new_cfi = "Kernel CFI: deferred pending target hardware (exception record per THPCS 52.3: reason, risk, compensating controls, expiration at 01 target-matrix population, approving authority the spec owner, approval in the round-8 round record; R8-R4-10)."
old_asi = "Address-space isolation above single AS: deferred with accounts to R2 (01)."
new_asi = "Address-space isolation above single AS: deferred with accounts to R2 (01; exception record per THPCS 52.3 with the same field set, expiration at R2 start; R8-R4-10)."
if old_cfi in c and old_asi in c:
    c = c.replace(old_cfi, new_cfi).replace(old_asi, new_asi)
    with open(D+"doc/80-security.md", "w") as f: f.write(c)
    print("ok R8-R4-10")
else:
    print("MISS R8-R4-10"); ok = False

# R8-R5-1 (High): 70 mirror rule — add 70 to every Depended-on-by
import re
for doc in ["doc/05-arch-primitives.md", "doc/10-frame-allocator.md", "doc/15-virtual-memory.md",
            "doc/20-scheduler.md", "doc/25-process.md", "doc/30-syscall-abi.md",
            "doc/40-interrupt-time.md", "doc/50-io-completion.md", "doc/52-network-stack.md",
            "doc/55-filesystem.md", "doc/60-ipc-sync.md", "doc/65-user-space.md"]:
    with open(D+doc) as f: c = f.read()
    m = re.search(r"Depended on by: ([^\n]*)", c)
    if not m:
        print(f"MISS 'Depended on by' in {doc}"); ok = False; continue
    if "70" in m.group(1):
        print(f"skip {doc} (already lists 70)"); continue
    old = "Depended on by: " + m.group(1)
    new = old + ", 70 (init, bring-up call)"
    with open(D+doc, "w") as f: f.write(c.replace(old, new, 1))
    print(f"ok R8-R5-1 {doc}")

# R8-R5-2: stale duplicate defs in 10
with open(D+"doc/10-frame-allocator.md") as f: c = f.read()
old_dup = "FrameState  = enum { Free, Owned, Magazine(u8 /*cpu*/), Reclaim, Boot }\n\nFrameWord   = u64"
if old_dup in c:
    c = c.replace(old_dup, "FrameWord   = u64")
    print("ok R8-R5-2a")
else:
    print("MISS R8-R5-2a"); ok = False
old_mag = """Buddy       = struct {
    free:     [FreeList; 11],
    free_count: [AtomicI64; 11],
}
PerCpuMag   = struct {
    frames:   [FrameId; 32],       // LIFO, local to one CPU
    len:      u8,
}"""
new_mag = """Buddy       = struct {
    free:     [FreeList; 11],
    free_count: [AtomicI64; 11],
}"""
if old_mag in c and c.count(old_mag) == 1:
    c = c.replace(old_mag, new_mag)
    print("ok R8-R5-2b")
else:
    print("MISS R8-R5-2b"); ok = False
with open(D+"doc/10-frame-allocator.md", "w") as f: f.write(c)

# R8-R5-3: remaining undefined types
ok &= patch("doc/00-architecture.md",
"Bitmap   = u64                    // bit per CPU, 0..63 (owner: 05; AtomicBitmap in 15 is the",
"DocId       = u8                 // 0..=95 over the component document numbers (owner: here; used by the registers and 65's log records; R8-R5-3)\nBitmap   = u64                    // bit per CPU, 0..63 (owner: 05; AtomicBitmap in 15 is the",
"R8-R5-3a")

ok &= patch("doc/15-virtual-memory.md",
"    cpus:    AtomicBitmap,        // superset of CPUs holding this AS in a TLB;",
"    cpus:    AtomicBitmap,        // AtomicBitmap = u64, bits 0..63 set atomically (the atomic form of 05's Bitmap, defined here per 00; R8-R5-3); superset of CPUs holding this AS in a TLB;",
"R8-R5-3b")

ok &= patch("doc/10-frame-allocator.md",
"    mags:     [PerCpuMag; NCPUS],  // per-CPU frame cache, capacity 32, each line-padded",
"    mags:     [PerCpuMag; NCPUS],  // NCPUS = 64 maximum, the CpuId domain bound (00; R8-R5-3); per-CPU frame cache, capacity 32, each line-padded",
"R8-R5-3c")

ok &= patch("doc/50-io-completion.md",
"    arena:   IovaArena,           // IovaArena = struct { base: u64, end: u64,",
"    arena:   IovaArena,           // FrameSet = struct { base: FrameId, count: u64 } (owner: here; R8-R5-3); IovaArena = struct { base: u64, end: u64,",
"R8-R5-3d")

ok &= patch("doc/65-user-space.md",
"LogRing      = struct {           // pre-allocated at boot, 256 KiB",
"LogRec     = LogEvent             // the ring element type is the LogEvent record (defined above); N = 2048 = 256 KiB / 128 B (R8-R5-3)\nLogRing      = struct {           // pre-allocated at boot, 256 KiB",
"R8-R5-3e")

# R8-R5-4: candidate matrix fixes
ok &= patch("doc/90-performance-contracts.md",
"PC-60-1, PC-05-2, PC-80-1 (R3-R5-2). Other rows carry a per-row technical reason (R3-R5-2): PC-05-1 and PC-15-2, dominated by IPI delivery and invalidation hardware latency rather than instruction selection; PC-50-2, the device ceiling bounds the result; PC-52-1, the receive path is dominated by NIC DMA latency while PC-52-2 covers the same path's instruction cost; PC-70-1, PC-55-2, PC-40-1, PC-40-2, PC-C-1 to PC-C-3, and PC-15-3, single-implementation components and diagnostics.",
"PC-60-1, PC-05-2, PC-80-1a, PC-80-1b (R3-R5-2, R8-R5-4: the Ed25519 and SHA-256 paths are the instruction-selection-sensitive class). Other rows carry a per-row technical reason (R3-R5-2, R8-R5-4): PC-05-1 and PC-15-2, dominated by IPI delivery and invalidation hardware latency rather than instruction selection; PC-50-2, the device ceiling bounds the result; PC-52-1, the receive path is dominated by NIC DMA latency while PC-52-2 covers the same path's instruction cost (PC-52-2's workload is the cross-CPU send; the inline same-CPU path is strictly faster, R8-R3-13); PC-70-1, PC-55-2, PC-40-1, PC-40-2, PC-C-1 to PC-C-3, and PC-15-3, single-implementation components and diagnostics; PC-80-2, a policy-window diagnostic; PC-20-4, ISR-context consumption measured within registered bounds; PC-20-5, a bound-acceptance row.",
"R8-R5-4")

# R8-R5-6: 20 lock-order granularity
ok &= patch("doc/20-scheduler.md",
"Global lock order (THPCS 16.6), outermost first: domain (10) and page cache (55, per-volume; R4-R2-4),",
"Global lock order (THPCS 16.6), outermost first: domain (10) and page cache (55, 16 shard locks per volume plus a coarse reclaim lock outside them; R4-R2-4, R7-R2-12, R8-R2-8),",
"R8-R5-6")

# R8-R5-13: kworker bound arithmetic
ok &= patch("doc/20-scheduler.md",
"at the declared caps (256 items, 2 ms budget, a weight-1024 kworker among at least 2 runnable) the worst per-item latency bound is 512 ms",
"at the declared caps (256 items, 2 ms budget, a weight-1024 kworker among at least 2 equal-weight runnable tasks, slice_share = 1/2) the worst per-item drain latency bound is 1024 ms (R8-R5-13: 256 x 2 ms / 0.5)",
"R8-R5-13")

# R8-R5-14: 80 OOM table outside the fence
with open(D+"doc/80-security.md") as f: c = f.read()
old_tbl = """OOM parameters (design parameters per the 90 boundary rule; R7-R5-12):
| Parameter | Value |
|---|---|
| OOM_RESERVE | 64 MiB global free-memory reserve, reclaim entry trigger |
| KILL_ENTRY_WINDOW | 500 ms of sustained stage-1/2 activity before kill entry |
| KILL_DAMPEN_INTERVAL | 500 ms minimum interval between kills |"""
if old_tbl in c:
    import re as _re
    m = _re.search(r"```text\n(.*?)\n" + _re.escape("OOM parameters (design parameters per the 90 boundary rule; R7-R5-12):") + r"\n(\| Parameter \| Value \|\n\|---\|---\|\n(?:\|.*\n)+?)```", c, _re.S)
    if m:
        body_before, table = m.group(1), m.group(2).rstrip("\n")
        c2 = c[:m.start()] + "```text\n" + body_before + "\n```\n\nOOM parameters (design parameters per the 90 boundary rule; R7-R5-12, R8-R5-14):\n\n" + table + "\n\n```text" + c[m.end():].lstrip("`")
        with open(D+"doc/80-security.md", "w") as f: f.write(c2)
        print("ok R8-R5-14a")
    else:
        print("MISS R8-R5-14a (regex)"); ok = False
else:
    print("note: R8-R5-14a pattern not found (may already be outside fence)")

# R8-R5-14b: 60 Grant struct fix
ok &= patch("doc/60-ipc-sync.md",
"""Grant       = struct {
GrantMap     = struct {           // defined here (R6-R1-8)
    target:   ProcessId,
    range:    VRange,
    // per-page mapping references tracked in the region records
}
    id:       GrantId,            // owned here (00)""",
"""GrantMap     = struct {           // defined here (R6-R1-8, R8-R5-14)
    target:   ProcessId,
    range:    VRange,
    // per-page mapping references tracked in the region records
}
Grant       = struct {
    id:       GrantId,            // owned here (00)""",
"R8-R5-14b")

# R8-R5-10: move PioWidth into Formal Definitions of 05
with open(D+"doc/05-arch-primitives.md") as f: c = f.read()
old_def = """PioWidth    = enum { W8, W16, W32 }   // one of the three architecturally supported port
                                  // I/O widths (owner: here); every pio call declares its
                                  // width; a width mismatch with the device contract is
                                  // a review-checked defect (R7-R5-5 residual, R8-R5-0)
`pio(port, width, val)`: typed port-I/O abstraction"""
new_def = "`pio(port, width, val)`: typed port-I/O abstraction"
if old_def in c:
    c = c.replace(old_def, new_def)
    anchor = "BatchDesc = struct {"
    add = """PioWidth    = enum { W8, W16, W32 }   // one of the three architecturally supported port
                                  // I/O widths (owner: here); every pio call declares its
                                  // width; a width mismatch with the device contract is
                                  // a review-checked defect (R7-R5-5 residual, R8-R5-0;
                                  // moved into Formal Definitions per R8-R5-10)

"""
    c = c.replace(anchor, add + anchor, 1)
    with open(D+"doc/05-arch-primitives.md", "w") as f: f.write(c)
    print("ok R8-R5-10a")
else:
    print("MISS R8-R5-10a"); ok = False

# R8-R5-10b: move SecEvent into Formal Definitions of 80
with open(D+"doc/80-security.md") as f: c = f.read()
old_sec = """SecEvent    = struct {           // one audit record bound for the 65 structured log:
                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break), actor ProcessId, detail payload
                                  // (owner: here; R7-R5-5 residual, R8-R5-0)
Audit: security events (image verification failures,"""
new_sec = "Audit: security events (image verification failures,"
if old_sec in c:
    c = c.replace(old_sec, new_sec)
    anchor = "EntropyPool  = struct {"
    idx = c.find(anchor); brace_idx = c.find("}", idx)
    add = """

SecEvent    = struct {           // one audit record bound for the 65 structured log:
                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break, entropy-state quarantine/reseed),
                                  // actor ProcessId, detail payload with no secret
                                  // material (R8-R4-4); owner: here (R7-R5-5 residual,
                                  // R8-R5-0; moved into Formal Definitions per R8-R5-10)"""
    c = c[:brace_idx+1] + add + c[brace_idx+1:]
    with open(D+"doc/80-security.md", "w") as f: f.write(c)
    print("ok R8-R5-10b")
else:
    print("MISS R8-R5-10b (SecEvent may already be moved)"); ok = False

# R8-R5-10c: move WaitOutcome into Formal Definitions of 60
with open(D+"doc/60-ipc-sync.md") as f: c = f.read()
old_wo = """WaitOutcome  = enum { Woken, TimedOut, ValueChanged }  // wait_compare result before
                                  // KErr mapping: ValueChanged returns KErr::Again,
                                  // TimedOut maps KErr::TimeOut (owner: here; R7-R5-5
                                  // residual, R8-R5-0)
fn wait_compare(addr: UserPtr, expected: u64, timeout: u64) -> Result<WaitOutcome, KErr>"""
new_wo = "fn wait_compare(addr: UserPtr, expected: u64, timeout: u64) -> Result<WaitOutcome, KErr>"
if old_wo in c:
    c = c.replace(old_wo, new_wo)
    anchor = "Waiter      = struct {"
    idx = c.find(anchor); brace_idx = c.find("}", idx)
    add = """
WaitOutcome  = enum { Woken, TimedOut, ValueChanged }  // wait_compare result before
                                  // KErr mapping: ValueChanged returns KErr::Again,
                                  // TimedOut maps KErr::TimeOut (owner: here; R7-R5-5
                                  // residual, R8-R5-0; moved into Formal Definitions
                                  // per R8-R5-10)"""
    c = c[:brace_idx+1] + add + c[brace_idx+1:]
    with open(D+"doc/60-ipc-sync.md", "w") as f: f.write(c)
    print("ok R8-R5-10c")
else:
    print("MISS R8-R5-10c"); ok = False

# R8-R5-11: IrqId / ClockKind cleanup
ok &= patch("doc/40-interrupt-time.md",
"""IrqId        = u8                 // registered interrupt line identity: the tuple
                                  // (vector, device) recorded at registration; the IrqId
                                  // is the vector for MSI-X and the mapped IOAPIC GSI for
                                  // the platform path (owner: here)""",
"""IrqId        = u16                // the registration-table index assigned at
                                  // registration (owner: here); the entry resolves to
                                  // (vector, device) for MSI-X or the mapped IOAPIC GSI
                                  // for the platform path, so the two id spaces are
                                  // disambiguated by the table, never by the scalar""",
"R8-R5-11a")

ok &= patch("doc/40-interrupt-time.md",
"ClockKind    = enum { Tsc }        // the ClockSource.kind domain (owner: here); KS-B",
"ClockKind    = enum { Tsc { hz: u64 } }  // the ClockSource.kind domain (owner: here; payload per the ClockSource declaration; R8-R5-11); KS-B",
"R8-R5-11b")

print("ROUND8", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
