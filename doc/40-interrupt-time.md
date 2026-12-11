# Interrupts and Time

**Abstract**
This component owns the interrupt controllers, interrupt delivery, deferred work buckets, the clock source, timers, and the timekeeper that publishes clock data. Inputs are device interrupts, timer deadlines, and clock read requests. Outputs are delivered ISRs, queued deferred work executed by the per-CPU kernel workers (20), fired timers, and published clock values.

**Formal Definitions**
```text
IrqVector   = u8                 // usable range 32..=254; vectors 16..=31 are
                                 // architecturally reserved for exceptions (R1-R1-16)
IsrWcet     = 2_000 ns           // justified worst-case bound per registered ISR,
                                 // verified at qualification (row PC-40-1); the p99.9
                                 // distribution is supporting evidence (row PC-40-2)

WorkBucket  = struct {
    ring:     [DeferredWork; 256],
    head:     AtomicU32,          // consumer
    tail:     AtomicU32,          // producer, release-published
}

DeferredWork = struct { fn_ptr: fn(ctx: &WorkCtx), ctx: WorkCtx }

TimerEvent  = struct {
    id:        TimerId,           // monotonic; cancellation uses it (R1-R1-15)
    deadline:  u64,               // monotonic ns
    kind:      enum { OneShot, OnIdle },  // OnIdle fires at the next idle entry
    target:    enum { Task(TaskId), Flow(SockId), Kernel },  // generalizes beyond tasks
}

ClockSource = struct {
    kind:     enum { Tsc { hz: u64 } },  // invariant TSC is mandatory (01); HPET is the
                                         // boot calibration reference, not a source;
                                         // the AArch64 port (KS-B) will use the
                                         // architectural generic timer, unimplemented
}
```
Per-CPU state: x2APIC base (MSR access; no MMIO window under x2APIC, R1-R3-12), one timer min-heap (capacity 4096) under an interrupt-disabling local lock (THPCS 17.4: local disable handles same-CPU task-versus-interrupt exclusion; the heap is per-CPU), one WorkBucket, one kworker (20), interrupt stack 8 KiB (IST1), NMI stack 4 KiB (IST2), double-fault stack 4 KiB (IST3) (R1-R5-18).

**Algorithm**
Interrupt entry (all PCIe devices use MSI-X; IOAPIC is supported only for the ACPI SCI, the platform path in 01, and PS/2):
1. The entry stub saves scratch registers; if nesting depth is 0 it switches to the IST1 interrupt stack; higher-priority vectors may nest, handled by the stack switch. Same-vector re-entry on the same CPU is prevented by local APIC in-service blocking; source masking, when needed, uses the device's MSI-X per-vector mask bit; the local APIC has no per-vector mask for MSI (R1-R1-16).
2. The ISR runs within its registered WCET bound: no allocation, no blocking, no lock that a task context can hold (THPCS 15.3). Work that does not fit is enqueued as DeferredWork; a full bucket is logged once per source with a coalescing counter and the ISR falls back to polling the device at the next timer tick (declared degradation).
3. Bucket enqueue advances tail with a release store and makes the local kworker runnable (20); if the CPU is idle, the enqueue path sends a reschedule IPI. Deferred work executes in the kworker's task context only, never in interrupt context (R1-R1-5). The kworker drains with a 2 ms budget per activation and a per-item time check.

NMI context (R1-R1-11): NMI handlers take no locks, allocate nothing, are bounded, and write only to NMI-safe per-CPU ring buffers drained by the local kworker. The watchdog records scheduler heartbeats through such a buffer; perf overflow handlers follow the same discipline. The entry-depth flag (05) makes the NMI handler correct in either GS state. Facilities that are NMI-reentrant: the NMI buffers and the quiesce counter only; everything else is prohibited.

Clock: invariant TSC is mandatory and calibrated at boot against HPET (both present per ACPI); cross-CPU synchronization uses a boot-time handshake and a 60 s periodic skew check. The monotonic contract is: per-CPU non-decreasing at all times; cross-CPU reads are monotonic within the declared 200 ns tolerance, checked every 60 s (R1-R1-6). Resync is forward-only: corrections apply by rate adjustment or forward steps, never backwards. The timekeeper runs on the housekeeping CPU set, publishes to the ABI data page seqlocks (30) every 1 ms (a design parameter), and accepts bounded step-monotonic realtime adjustments from the network service.

Timer programming: on each event completion or enqueue, if the new earliest deadline is earlier than the armed deadline, reprogram with a release store to the LAPIC timer register (MSR access under x2APIC). An idle CPU keeps its own heap and arms its local deadline to the earliest event; there is no migration in R1 (idle is shallow: no power management, so the local timer always runs; the overflow path and the CPU 0 concentration are removed) (R1-R1-15). OnIdle events fire at the next idle entry. Overflow beyond 4096 pending events returns `KErr::Busy` to the arming caller and is not retried implicitly; clients declare their own fallback (52 declares the retransmission scan).

Heap operations: insert and extract O(log n); the drain of k events is O(k log n). Bucket operations are O(1) amortized. Space: O(4096) per CPU for the heap, O(256) for the bucket.

**Invariants**
1. The monotonic clock is per-CPU non-decreasing at all times; cross-CPU reads are monotonic within the declared 200 ns tolerance (enforcement: audit; the 60 s check observes it).
2. An armed LAPIC deadline is never later than the earliest pending event deadline (enforcement: construction-enforced).
3. An ISR never allocates, never blocks, and never acquires a lock that a task context can hold; the tick handler only accounts and arms and runs no balancing (enforcement: audit, checked by the assembly audit checklist).
4. WorkBucket items are visible to the consumer only after the release store of tail (enforcement: construction-enforced).
5. Every timer event fires at most once; firing removes it from the heap before the callback runs (enforcement: construction-enforced).
6. Deferred work executes in task context only (enforcement: panic).
7. NMI handlers take no locks and allocate nothing (enforcement: panic).

**Integration Points**
Depends on: 05 (per-CPU areas, IST stacks, entry_depth, vectors), 70 (MADT, HPET, bring-up), 01 (mandatory features), 20 (kworkers, tick accounting).
Depended on by: 20 (preemption timer, reschedule IPIs), 50 (device completions), 15 (shootdown vectors), 30 (ABI data), 52 (flow timers, retransmission).
Signatures at the boundary:
```text
fn irq_register(dev: PciAddr, vec: IrqVector, isr: fn(&IrqCtx),
                wcet: WcetBound) -> Result<IrqId, KErr>      // wcet declared at
                                                             // registration (R1-R5-3)
fn timer_arm(deadline: u64, k: TimerKind, t: TimerTarget) -> Result<TimerId, KErr>
fn timer_cancel(id: TimerId) -> Result<(), KErr>
fn clock_read(kind: ClockKind) -> Result<u64, KErr>
fn defer(w: DeferredWork) -> Result<(), KErr>
```

**Known Limitations**
The 60 s skew check is polling, not continuous. Timer heap capacity is 4096 per CPU. Legacy PIC is not supported; IOAPIC serves the ACPI SCI, the platform path, and PS/2 only. NMI serves the watchdog and perf counters only. The 1 ms timekeeper interval is a design parameter. The 2 us ISR figure is a bound verified at qualification (row PC-40-1), not a percentile claim (THPCS 42.2).
