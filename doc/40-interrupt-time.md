# Interrupts and Time

**Abstract**
This component owns the interrupt controllers, interrupt delivery, deferred work buckets, the clock sources, timers, and the timekeeper that publishes clock data. Inputs are device interrupts, timer deadlines, and clock read requests. Outputs are delivered ISRs, queued deferred work, fired timers, and published clock values.

**Formal Definitions**
```text
IrqVector   = u8                 // x2APIC ID space, 16..=254 usable
IsrBudget   = 2_000 ns           // per THPCS 43.4; measured per ISR at qualification

WorkBucket  = struct {
    ring:     [DeferredWork; 256],  // power-of-2 ring, bounded capacity
    head:     AtomicU32,            // consumer
    tail:     AtomicU32,            // producer
}

DeferredWork = struct { fn_ptr: fn(ctx: &WorkCtx), ctx: WorkCtx }

TimerEvent  = struct {
    deadline: u64,                 // monotonic ns
    kind:     enum { OneShot, OnIdle },
    target:   TaskId,
}

ClockSource = struct {
    kind:     enum { Tsc { hz: u64 }, Hpet { mmio: MmioBase } },
    quality:  enum { Preferred, Fallback },
}
```
Per-CPU state: x2APIC base, one timer min-heap (capacity 4096), one WorkBucket, one idle task reference. The timekeeper runs on the housekeeping CPU set (default CPU 0, declared in boot config).

**Algorithm**
Interrupt entry (all PCI devices use MSI-X; IOAPIC is supported only for the ACPI SCI and platform devices):
1. Entry stub saves scratch registers, switches to the interrupt stack if nesting depth is 0, disables further nesting for this vector by masking it in the LAPIC.
2. The ISR runs with a 2 us budget, performs no allocation, no blocking, and no lock that can be held by a task (THPCS 15.3, 15.4). The ISR either completes the work or enqueues `DeferredWork`.
3. Bucket enqueue: producer advances `tail` with a release store; a full bucket is an error condition logged once per source with a coalescing counter, and the ISR falls back to polling the device at the next timer tick (a declared degradation, not silent loss).
4. On return-to-user path, the CPU drains its bucket with a 2 ms budget per drain; leftovers are re-armed at the next tick or IPI. This bounds live-lock (THPCS 43).

Clock: invariant TSC is mandatory on declared targets (CPUID invariant + nonstop check). TSC is calibrated at boot against HPET (both present per ACPI); cross-CPU synchronization uses a boot-time handshake and a 60 s periodic skew check; skew above 200 ns triggers resync and logs a warning. Systems without invariant TSC refuse to boot with a declared message; HPET-only operation is not supported in R1 (the fallback `ClockSource` row exists for the AArch64 port and is unimplemented).

Timer programming: on each event completion or enqueue, if the new earliest deadline is earlier than the armed LAPIC deadline, reprogram with a release store to the LAPIC MMIO register (THPCS 13.4 ordering). A CPU going idle with a non-empty heap migrates all events to a housekeeping CPU in one bulk operation (bounded by the 4096 cap; overflow returns `KErr::Busy` to the enqueuer and is not retried implicitly).

Timekeeper publication: on the housekeeping CPU, a 1 ms interval reads the clock, applies NTP-style corrections from the network service (accepted only as bounded step-monotonic adjustments), and publishes to the ABI page seqlocks with release stores. The monotonic clock never steps backwards; realtime jumps only via declared `clock_set` with audit.

**Invariants**
1. The monotonic clock is non-decreasing across all CPUs at all times.
2. An armed LAPIC deadline is always less than or equal to the earliest pending event deadline; it is never later than the earliest event.
3. An ISR never allocates, never blocks, and never acquires a lock that a task context can hold.
4. The WorkBucket ring respects producer-consumer ordering: items are visible to the consumer only after the release store of `tail`.
5. Every timer event fires at most once; firing removes it from the heap before the callback runs (no double fire on exception).
6. Deferred work executes in task context only, never in interrupt context.

**Integration Points**
Depends on: `00-architecture.md` (L0 primitives: IPI, per-CPU areas).
Depended on by: `20-scheduler.md` (preemption timer, reschedule IPIs), `50-io-completion.md` (device completions), `15-virtual-memory.md` (shootdown IPIs), `30-syscall-abi.md` (ABI page data), `70-boot.md` (controller bring-up).
Signatures at the boundary:
```text
fn irq_register(dev: PciAddr, vec: IrqVector, isr: fn(&IrqCtx)) -> Result<(), KErr>
fn timer_arm(deadline: u64, t: TimerKind) -> Result<TimerId, KErr>
fn timer_cancel(id: TimerId) -> Result<(), KErr>
fn clock_read(source: ClockKind) -> Result<u64, KErr>
fn defer(w: DeferredWork) -> Result<(), KErr>
```

**Known Limitations**
Timer heap capacity is 4096 per CPU; the 60 s skew check is a polling design, not continuous. Legacy PIC and IOAPIC routing beyond the ACPI SCI and platform devices are not supported. NMI is used by the watchdog and perf counters only. Timer migration happens at idle entry only; a CPU that never idles never migrates. The 1 ms timekeeper interval is fixed; there is no adaptive publication rate in R1.
