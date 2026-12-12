# Interrupts, Time, and Entropy

**Abstract**
This component owns the interrupt controllers, interrupt delivery, deferred work buckets, the clock source, timers, the timekeeper, and the entropy pool that supplies the DRBG. Inputs are device interrupts, timer deadlines, clock read requests, and entropy samples. Outputs are delivered ISRs, deferred work executed by the per-CPU kernel workers (20), fired timers, published clock values, and random bytes.

**Formal Definitions**
```text
IrqVector   = u8                 // usable range 32..=254; vectors 16..=31 are
                                 // architecturally reserved for exceptions
IsrWcet     = 2_000 ns           // justified worst-case bound per registered ISR,
                                 // verified at qualification (row PC-40-1); the p99.9
                                 // distribution is supporting evidence (row PC-40-2)

WorkBucket  = struct {           // bounded Vyukov MPMC ring (R7-R1b-3): a slot claims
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
}
DeferredWork = struct { fn_ptr: fn(ctx: &WorkCtx), ctx: WorkCtx }
WorkCtx      = struct {           // the fixed-size context record carried with every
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
}
IrqId        = u16                // the registration-table index assigned at
                                  // registration (owner: here); the entry resolves to
                                  // (vector, device) for MSI-X or the mapped IOAPIC GSI
                                  // for the platform path, so the two id spaces are
                                  // disambiguated by the table, never by the scalar
WcetBound    = u64                // ns; the declared worst-case execution-time bound of
                                  // a registered ISR, verified at qualification (90 rows
                                  // PC-40-1/PC-40-2; owner: here, mirrored in 90)
TimerKind    = enum { OneShot, OnIdle }  // the TimerEvent.kind domain (owner: here)
ClockKind    = enum { Tsc { hz: u64 } }  // the ClockSource.kind domain (owner: here; payload per the ClockSource declaration; R8-R5-11); KS-B
                                  // will add Gtimer, unimplemented
TimerTarget  = enum { Task(TaskId), Flow(SockId), Kernel }  // the TimerEvent.target
                                  // domain (owner: here)
CsprngState  = struct {           // the ChaCha20 DRBG state: key and counter block,
                                  // 512-bit seed material, reseed counter and deadline
                                  // (owner: 80; the 40 pool is an instance; R7-R5-5)
    key:       [u8; 32],
    counter:   u64,
    reseed_at: u64,               // monotonic ns deadline
}
HealthTests  = struct {           // RDRAND startup and continuous health tests per 01:
                                  // repetition count test and adaptive proportion test
                                  // state (NIST SP 800-90B 2.5.4 class), owner: here
    rct_state: u32,
    apt_state: u32,
    apt_wins:  [u8; 512],
}

TimerEvent  = struct {
    id:        TimerId,
    deadline:  u64,               // monotonic ns
    kind:      enum { OneShot, OnIdle },  // OnIdle fires at the next idle entry
    target:    enum { Task(TaskId), Flow(SockId), Kernel },
}
ClockSource = struct { kind: enum { Tsc { hz: u64 } } }   // invariant TSC mandatory (01);
                                                          // HPET is the boot calibration
                                                          // reference, not a source; KS-B
                                                          // will use the architectural
                                                          // generic timer, unimplemented

EntropyPool  = struct {           // executed by this component per 80's policy
    state:   CsprngState,         // ChaCha20-based DRBG
    estimate: AtomicU64,          // bits of entropy mixed, per 80's credit table
    health:  HealthTests,         // RDRAND startup and continuous tests (01)
}
```
Per-CPU state: x2APIC base (MSR access; no MMIO window under x2APIC), one timer min-heap (capacity 4096) under an interrupt-disabling local lock (THPCS 17.4), one WorkBucket, one kworker (20), the per-CPU interrupt stack 8 KiB (no IST selector; software depth-test switch, R4-R3-2), the NMI stack 4 KiB (IST2), the double-fault stack 4 KiB (IST3).

Ordering claims in this document follow the 05 per-profile rule (R2-R3-12, R4-R3-8).

Design parameters (recorded here, per the 90 boundary rule):

| Parameter | Value |
|---|---|
| ISR_WCET | 2000 ns |
| SKEW_TOLERANCE | 200 ns cross-CPU, checked every SKEW_CHECK |
| SKEW_CHECK | 60 s |
| TIMEKEEPER_INTERVAL | 1 ms |
| WATCHDOG_PERIOD | 3 x SAFE_POINT_INTERVAL = 30 ms: the LVT NMI period; stall detection is the second consecutive no-advance read, so worst-case detection is 2 x WATCHDOG_PERIOD = 60 ms (R10-R1-5) |
| CLOCK_ADJUST_MAX | 500 ms step magnitude: sys_clock_ops values outside [-CLOCK_ADJUST_MAX, +CLOCK_ADJUST_MAX] are rejected with KErr::Invalid; negative steps are rejected in the same check (an in-range negative value cannot be applied forward-only, 40 invariant 1); the sys_clock_ops handler (30) applies the bound at entry so rejection surfaces to the caller before the timekeeper consumes the value; accepted steps are applied forward-only at the next timekeeper pass (the step-monotonic rule; the network time service is an untrusted input source, 80 entry-point list; R8-R4-2, R9-R4-3) |
| RESEED_INTERVAL | 300 s after first seed |
| FIRST_SEED | 256 bits |

**Algorithm**
Exception table (R3-R3-8, R5-R3-1): #PF is split by ring and fixup (R4-R3-1): ring-3 origin routes to 15's fault path (15 handles ring-3 faults only); ring-0 origin inside a registered accessor fixup region returns through the fixup to the accessor's error path, yielding KErr::Fault; ring-0 origin elsewhere is a kernel panic. Ring-3 #GP, #UD, #NM, #XM, #MF, #SS, #DE, #BP, #OF, #AC, and #DB (user TF) terminate the task with KErr::Fault and an audit event; the same vectors from ring 0 are a kernel panic under the no-unwind policy (no debugger exists in R1, so ring-0 #DB panics). #MC (vector 18) halts with a declared message on the current stack; no IST is assigned (R6-R3-1). 05's bring-up sets CR4.MCE and clears CR0.AM so #AC cannot arise from user AC (R6-R3-1). No IST is assigned to #PF: ring-3 faults enter on the current task's stack via TSS.rsp0 (05).

Platform device drivers owned here (R3-R3-4, R3-R4-2): the PS/2 keyboard controller (initialization and ISR through the 05 pio abstraction at ports 0x60 and 0x64, IRQ1 via the IOAPIC platform path) exposing a bounded key-event queue; the serial console (init and write). The framebuffer is mapped by the kernel at spawn as a Device region (15) for the console service; this component owns no framebuffer registers.

Interrupt entry (all PCIe devices use MSI-X; IOAPIC serves the ACPI SCI, the platform path, and PS/2):
1. The entry stub saves scratch registers; if nesting depth is 0 it switches to the per-CPU interrupt stack; higher-priority vectors may nest, handled by the stack switch. Same-vector re-entry on the same CPU is prevented by local APIC in-service blocking; source masking, when needed, uses the device's MSI-X per-vector mask bit (R1-R1-16, restored by R4-R3-2). Ring discipline (R2-R3-3): the stub tests the interrupted ring from the saved frame; if ring 3, swapgs; on return to ring 3, swapgs before iretq; kernel-origin interrupts perform no swapgs. The NMI path uses the 05 discovery mechanism, which is GS-free end to end, so the NMI interval performs no swapgs in either state (R3-R3-3).
2. The ISR runs within its registered WCET bound: no allocation, no blocking, no lock that a task context can hold. Interrupt context performs only lock-free per-CPU publication (the bucket per-slot seq publication, the accounting delta into per-Cpu fields, the expired TimerId list) and then returns; the ISR never takes the timer heap's interrupt-disabling local lock: it compares the armed deadline against the current TSC and appends expired TimerIds to a per-CPU lock-free expired list with a release store; the kworker holds the heap lock once, extracts the expired events O(k log n), and enqueues the DeferredWork items (R7-R1-19). The publication is consumed at the interrupt return only when the interrupted context is task context with preempt_count zero; a nested ISR return never consumes, leaving the bits for the outer return; while preempt_count is nonzero the consumption defers to the next safe point, bounded by the declared bounded critical sections rather than SAFE_POINT_INTERVAL (R2-R1-1, R4-R1-1). Work that does not fit is enqueued as DeferredWork; a full bucket is logged once per source with a coalescing counter and the ISR falls back to polling the device at the next timer tick (declared degradation).
3. Bucket enqueue sets the per-Cpu dwork_pending bit; the safe point activates the kworker (20). Deferred work, including timer callbacks, executes in the kworker's task context only, never in interrupt context; a firing timer removes its event from the heap and its callback runs as a DeferredWork item carrying the TimerEvent (R2-R1-1, invariant 8 of 20).

NMI context: NMI handlers take no locks, allocate nothing, are bounded, write only to NMI-safe per-CPU ring buffers drained by the local kworker, and read quiesce_gen, never incrementing it (R2-R1-6). NMI uses in R1: the watchdog only (R5-R1-6). Watchdog policy (design parameters, R6-R1-6, R6-R3-2): the NMI source is the LVT timer in NMI mode, period 3 times SAFE_POINT_INTERVAL; the stall test is two successive reads of quiesce_gen, one per NMI, with no generation advance between them; idle exemption (R8-R1b-1): the idle loop publishes a per-CPU in-idle flag in the NMI-readable per-CPU table scoped to the hlt window only (plain store immediately before the hlt instruction; NMI reads it lock-free), and a CPU observed in-idle is exempt from the stall test only for that window; the clear rule is RIP-distinguished (R10-R1-1): the interrupt-return path clears the flag only when the interrupted RIP is past the hlt (the CPU was actually halted); an interrupt landing between the flag store and the hlt leaves the flag set, because the iret-to-hlt path is bounded straight-line code with no safe point after the iret (the return itself is a safe point: 20) — a tickless halted CPU taking no further interrupt stays in-idle and exempt, and the flag is cleared on every schedule() taken from the idle task (a scheduled CPU is by definition not halted; R11-R1-1), while a stall in interrupt processing (flag clear) is still detected; a healthy hlt-idle CPU advances quiesce_gen only on interrupt return; the exemption is bounded by the interrupt return being a safe point, so a CPU that never takes an interrupt for 30 ms while not in-idle is the actual stall signal; the 30 ms threshold exceeds every declared bounded critical section (20). On a stalled CPU the handler writes the record only (CPU id, the quiesce_gen reads, a TSC timestamp) to its NMI buffer; it mutates no shared scheduler state. The housekeeping CPU's kworker drains all NMI buffers in task context, applies the removal of the stalled CPU from the online set under the 30 publication seqlock, publishes cpu_online, and excludes the CPU from wake targeting and balancing; 70 records this as the one sanctioned post-boot change to the online set. When the drain path itself is stalled, the record waits for the next successful drain. NMI-reentrant facilities: the NMI buffers and read-only quiesce_gen access; everything else is prohibited.

Clock: invariant TSC mandatory, calibrated at boot against HPET; the TSC-to-ns conversion uses a per-CPU precomputed reciprocal pair (shift 32, exact for all hz below 4 GHz) computed at bring-up, and the 64-bit rollover horizon (2^64 / hz, about 195 years at a 3 GHz class invariant TSC) is recorded here; the ABI data page publication uses the housekeeping CPU's converted TSC under the seqlock (30) (R7-R1-18); the tsc_readout triple (tsc_base, mono_base, mult) is republished every TIMEKEEPER_INTERVAL with tsc_base rebased at every publication, and on timekeeper restart after a stall or a housekeeping-CPU removal the first act is a fresh publication with a new tsc_base (a forward-only step), so a readout ages at most one interval plus bounded scheduling delay (R9-R3-2): the restart bound is declared as 2 x WATCHDOG_PERIOD (2 x 3 x SAFE_POINT_INTERVAL = 60 ms, the two-NMI no-advance confirmation; R10-R3-1) for detection plus the kworker drain bound — 1024 ms at the declared caps (R8-R5-13; R10-R3-2) — for the restart publication, 1084 ms total, a factor of about 4 below the 2^32 ns (4.29 s) product bound of 30's inline readout (R10-R5-3); a total gap approaching the bound is impossible while the watchdog itself runs, because the watchdog fires at 30 ms and either restarts the timekeeper or removes the CPU from the online set (which drops the ABI page's cpu_online bit and stops the readout's use on that path; R8-R3-1). Cross-CPU synchronization uses a boot-time handshake and a SKEW_CHECK periodic skew check. The monotonic contract: per-CPU non-decreasing at all times; cross-CPU reads monotonic within SKEW_TOLERANCE. Resync is forward-only: rate adjustment or forward steps, never backwards. The timekeeper runs on the housekeeping CPU set, publishes to the ABI data page seqlocks (30) every TIMEKEEPER_INTERVAL, and accepts bounded step-monotonic realtime adjustments from the time service (65).

Timer programming: on each event completion or enqueue, if the new earliest deadline is earlier than the armed deadline, reprogram by calling timer_reprogram (05) with a release store. timer_arm and timer_cancel are local-only: events are armed on the calling CPU's heap, and no remote reprogram exists in R1; 52 hands socket timer operations to the flow CPU's kworker as deferred work, which also places the send path's TCP state on the flow CPU (R3-R1-4). An idle CPU keeps its own heap and arms its local deadline to the earliest event; there is no migration in R1. OnIdle events fire at the next idle entry. Overflow beyond 4096 pending events returns KErr::Busy to the arming caller and is not retried implicitly; clients declare their own fallback (52 declares the retransmission scan).

Entropy (executed by this component per 80's policy): sources are RDRAND (mandatory, 01; credited 1:1 after startup and continuous health tests) and aperiodic interrupt timing (device completions, keyboard, network; fixed-period timer interrupts excluded; the sampled quantity is the TSC read at interrupt entry; credit 1 bit per 1000 aperiodic interrupts; the per-sample bound and exclusion of periodic sources are recorded assumptions, 80). Mixing: concatenation and SHA-256 into the DRBG seed. getrandom returns KErr::Again before the first seed (FIRST_SEED); reseed every RESEED_INTERVAL after first seed. Runtime health-test failure (R3-R4-6): on a continuous failure the source is quarantined (no further credit, samples discarded), an audit event is written through the LogRing, the DRBG serves only until its declared reseed bound and then returns KErr::Busy with that documented meaning, and the estimate resets to zero at each successful reseed.

Heap operations: insert and extract O(log n); drain of k events O(k log n). Bucket operations O(1) amortized. Space: O(4096) per CPU for the heap, O(256) for the bucket, fixed for the DRBG state.

**Invariants**
1. The monotonic clock is per-CPU non-decreasing at all times; cross-CPU reads are monotonic within SKEW_TOLERANCE (enforcement: audit; the SKEW_CHECK observes it).
2. An armed LAPIC deadline is never later than the earliest pending event deadline (enforcement: Construct, verified by 92 row VP-40-1).
3. An ISR never allocates, never blocks, and never acquires a lock that a task context can hold; interrupt context performs only lock-free per-CPU publication (enforcement: audit, checked by the Tether source audit, THPCS 49; R2-R1-13).
4. WorkBucket items are visible to the consumer only after the per-slot release store of seq; the tail advance is a hint (enforcement: Construct, verified by 92 row VP-40-2).
5. Every timer event fires at most once; firing removes it from the heap before the callback runs, and the callback runs in the kworker, never in the ISR (enforcement: Construct, verified by 92 row VP-40-1).
6. Deferred work executes in task context only (enforcement: panic).
7. NMI handlers take no locks, allocate nothing, and read quiesce_gen without incrementing it (enforcement: panic).
8. Entropy is never served before the DRBG is seeded (enforcement: error KErr::Again).

**Integration Points**
Depends on: 05 (per-Cpu areas, IST stacks, vectors, timer_reprogram, fences), 01 (mandatory features via handoff data from 70; handoff-data class, 00), 20 (kworkers, safe-point publication). Permitted cycle (00): 40 and 20 (40 owns the WorkBucket and registers its drain entry point; 20 owns the kworker executor).
Depended on by: 20 (preemption timer, tick accounting), 30 (ABI data values, getrandom), 50 (MSI-X, deferred completions), 52 (flow timers, retransmission), 65 (console input platform path, time adjustments). Shootdown vectors are 05's, 70 (init, bring-up call)
Signatures at the boundary:
```text
fn irq_register(dev: PciAddr, vec: IrqVector, isr: fn(&IrqCtx),
                wcet: WcetBound) -> Result<IrqId, KErr>
fn timer_arm(deadline: u64, k: TimerKind, t: TimerTarget) -> Result<TimerId, KErr>
fn timer_cancel(id: TimerId) -> Result<(), KErr>
fn clock_read(kind: ClockKind) -> Result<u64, KErr>
fn getrandom(out: &mut [u8]) -> Result<(), KErr>
fn defer(w: DeferredWork) -> Result<(), KErr>          // local enqueue
fn defer_to(cpu: CpuId, w: DeferredWork) -> Result<(), KErr>
// defer_to (R6-R3-4, R6-R4-4): advance the target bucket's tail with a
// release store (multi-producer), set the target's dwork_pending bit, and
// send ipi_resched when the target is idle or tickless; 20's consumption
// rule applies unchanged to remotely set bits; VP-40-2's domain includes
// one remote producer
```

**Known Limitations**
The SKEW_CHECK is polling, not continuous. Timer heap capacity 4096 per CPU. Legacy PIC is not supported; IOAPIC serves the ACPI SCI, the platform path, and PS/2 only. NMI serves the watchdog only in R1 (R6-R1-7, R6-R3-3, R6-R5-5). The ISR_WCET figure is a bound verified at qualification (PC-40-1), not a percentile claim (THPCS 42.2). The aperiodic-interrupt credit rate is a recorded assumption (80) with no RDRAND-absent fallback: RDRAND is mandatory (01).
