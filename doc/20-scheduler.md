# Scheduler

**Abstract**
The scheduler owns runnable tasks, per-CPU runqueues, class policy (EEVDF fair and real-time), load balancing, the context switch, kernel worker tasks, and the safe-point, cancellation, and quiescence mechanism. Inputs are task spawn, wake, yield, cancel, and timer events. Outputs are the next task to run on each CPU and completed context switches.

**Formal Definitions**
```text
SchedClass  = enum {
    Fair,
    Rt { prio: u8 },              // 0..=31, 0 highest
}

Task         = struct {
    id:        TaskId,
    class:     SchedClass,
    weight:    u32,               // Fair only; nice -20..+19 maps to 88..=1024
    ve:        u64,               // virtual eligibility time, ns; carried unchanged across
                                  // sleeps (lag carry); advanced by s * 1024 / weight
                                  // after service of s ns (R1-R1-3)
    slice:     u64,               // ns granted for the current turn, minimum 750_000
    vd:        u64,               // recomputed at each enqueue: ve + slice / weight
    cpu:       CpuId,             // last CPU, used by wake placement
    as:        AddressSpace,
    ctx:       TaskCtx,           // callee-saved regs, XSAVE area sized at boot (05)
    on_cpu:    AtomicBool,        // true while running or being switched out; wake on an
                                  // on_cpu task defers the enqueue to the switching CPU
                                  // (R1-R1-7); set false only after the ctx save completes
}

RunQueue     = struct {
    lock:      RawSpin,           // task-context only: ISRs never acquire it; the tick
                                  // handler only accounts and arms, and runs no
                                  // balancing (R1-R1-1)
    fair:      AugRbTree,         // keyed by vd; each subtree stores the minimum vd among
                                  // eligible nodes (ve <= rq.vtime), so the eligible pick
                                  // is O(log n) after an O(log n) eligibility maintenance
                                  // pass when vtime advances
    rt:        [FifoList; 32],
    nr_running: u64,
    load:      AtomicU64,         // weighted runnable sum: the balancing metric
    vtime:     u64,               // per-rq virtual clock; advanced at every accounting
                                  // update by delta_ns * 1024 / total_weight, min 1 when
                                  // total_weight > 0
}

KWorker      = struct {           // one per CPU: the deferred-work execution entity
    task:      TaskId,            // Fair class, weight 1024
    bucket:    *WorkBucket,       // owned by 40
    budget:    u64,               // 2 ms per activation, per-item check
}

TopologyDomain = struct {         // from ACPI SRAT and CPUID leaf 0xB
    level:     enum { Smt, Llc, Package, Numa },
    cpus:      Bitmap,
}
```
TaskConfig, TaskParam, and WakeFlags are owned here:
```text
TaskConfig = struct { as: AddressSpace, entry: VAddr, stack: VRange, affinity: Option<CpuId>,
                      class: SchedClass, weight: u32 }
TaskParam  = enum { SetWeight(u32), SetClass(SchedClass) }
WakeFlags  = struct { preempt_if_outranks: bool }
```

**Algorithm**
Fair class policy (complete EEVDF):
1. The per-rq virtual clock `vtime` advances as execution is accounted (tick or context switch): `vtime += delta_ns * 1024 / total_weight`.
2. A task is eligible when `ve <= rq.vtime` (it has received no more virtual service than the CPU has offered in virtual time). `ve` is carried unchanged across sleeps, preserving lag.
3. At each enqueue after service, `vd = ve + slice / weight`. The pick selects the eligible task with minimum vd.
4. After service of s ns, `ve += s * 1024 / weight`.

`schedule()` on CPU c, with explicit lock states (R1-R1-12):
1. Preemption disabled. Take the local rq lock.
2. Pick local: highest non-empty RT list first, else the eligible Fair minimum-vd node.
3. If local is empty: attempt a pull. For each candidate remote rq in topology order (Smt, Llc, Package, Numa), trylock the remote rq; on trylock failure, skip to the next candidate (no blocking on a second rq lock: deadlock-free by construction, R1-R1-13). Under both locks, check candidacy: remote load exceeds local load by the threshold at that level, and the busiest queue is selected excluding the local queue (R1-R1-19). Dequeue remotely, enqueue locally (atomic under both locks, so invariant 1 holds at every lock release), release the remote lock, and stop after one migrated task.
4. Release the local rq lock before the register-switch portion; the switch itself runs with interrupts disabled (invariant 6); re-enable after.

Wake path: target selection prefers `task.cpu` if idle within the same LLC domain, then the least-recently-used idle CPU in the LLC domain, else local enqueue. An idle target receives the enqueue under its rq lock plus a reschedule IPI (05). A wake on an on_cpu task defers the enqueue to the switching CPU (R1-R1-7).

Balancing: pull attempts run at schedule() when local is empty, and periodically in task context (kworker or the local task itself; never in the tick interrupt) with the period decaying 64 ms to 512 ms as load converges on the metric. Intra-LLC migration preserves cache affinity; cross-LLC migration accepts the cost; at most one task per attempt.

RT throttle (sliding token bucket, R1-R1-4): per CPU, RT runtime is drawn from a bucket replenished continuously at 950 ms per 1000 ms. When tokens are exhausted, RT tasks are not dispatched at schedule() and not woken preemptively until tokens recover; the running RT task is evicted at the next preemption point and requeued. Whenever an RT task runs while any Fair task is runnable on that CPU, the preemption deadline is armed to the token-exhaustion instant (computable from tokens and rate), so tickless operation cannot bypass accounting. Invariant 5 below holds for every 1 s window.

Deferred work execution (R1-R1-5): bucket enqueue (40) makes the local kworker runnable; if the CPU is idle, the enqueue path sends a reschedule IPI. The kworker drains its bucket with a 2 ms budget per activation and a per-item time check; leftovers re-arm on the next activation. The return-to-user path performs no drain.

Safe points, cancellation, quiescence (R1-R1-9), owned here and referenced by 25, 30, 60:
1. Safe points: syscall entry, syscall exit, interrupt return to user, park entry and exit, and explicit checks in long kernel loops (every loop without a bound must carry one; the maximum interval between safe points on any CPU is 10 ms, a design parameter enforced by review of the loop inventory).
2. Cancellation: `cancel` sets a flag on the task; at the next safe point in kernel mode the current kernel operation unwinds with its documented per-handler rollback and the task terminates with a Cancelled outcome; in user mode the flag is delivered at interrupt return as a task-kill event.
3. Quiescence: `quiesce_gen` (05) increments at every safe point and every schedule; a revocation or teardown waiter records the observed generation and waits for a delta of one. A CPU entering tickless idle with pending quiescence waiters declines tickless and arms a 10 ms timer.
4. Preemption: the kernel is preemptible at safe points; `preempt_count` is nonzero while any spinlock is held.

Tickless: a CPU with exactly one runnable task, no pending timers, no balancing work, and no quiescence waiters stops programming periodic ticks; the timekeeper runs on the housekeeping CPU set (default CPU 0, boot config). The housekeeping duty is the timekeeper only; buckets are per-CPU and drained by each CPU's kworker (R1-R1-5).

Complexity: enqueue, dequeue, pick O(log n); pull attempt O(k) in candidates; context switch O(1) plus XSAVE cost. Space O(runnable) per rq plus one kworker per CPU.

**Invariants**
1. Every runnable task is on exactly one runqueue; migration is atomic under both rq locks (enforcement: construction-enforced).
2. All runqueue mutations happen under that runqueue's lock; the lock is task-context only, bounded, never held across blocking, allocation, or I/O (enforcement: audit, checked by the assembly audit checklist).
3. No path blocks while holding one rq lock waiting for a second; every secondary rq acquisition is a trylock that aborts the operation on failure (enforcement: audit).
4. A Fair task holds the CPU for at least slice unless it blocks, yields, is preempted by an RT task, or is preempted by a Fair task with a strictly earlier vd (enforcement: construction-enforced by the pick rule).
5. The RT throttle guarantees that in any 1 s window, at least 50 ms of CPU time is available to Fair tasks per CPU when Fair tasks are runnable (enforcement: audit; the token bucket is the mechanism).
6. A context switch never occurs with a spinlock held; the switch itself runs with interrupts disabled only (enforcement: panic).
7. An on_cpu task is not wakeable and not on any runqueue until its ctx save completes; the publication point is the subsequent enqueue or rq lock handoff (enforcement: construction-enforced, THPCS 16.4).

**Integration Points**
Depends on: 05 (context_switch_core, ipi_resched, per-CPU areas, quiesce_gen), 15 (AS switch, PCID), 10 (kernel and worker stacks), 40 (preemption timer, tick accounting).
Depended on by: 25 (spawn, cancel, teardown stop), 30 (parks at safe points), 50 (completion wakes), 52 (socket readable events), 60 (futex wakes), 40 (kworkers execute buckets).
Signatures at the boundary:
```text
fn spawn(t: TaskConfig) -> Result<TaskId, KErr>
fn wake(id: TaskId, flags: WakeFlags) -> Result<(), KErr>
fn yield_now() -> Result<(), KErr>
fn cancel(id: TaskId) -> Result<(), KErr>       // cooperative, at safe points
fn set_param(id: TaskId, p: TaskParam) -> Result<(), KErr>
fn quiescence_wait(cpus: CpuBitmap) -> Result<(), KErr>
```

**Known Limitations**
Spawn-time affinity only; no runtime affinity API. No cgroups or hierarchical policy. No core scheduling. Balancing is pull-only. slice and the nice table are fixed at boot. The 10 ms safe-point interval is a design parameter recorded here and reviewed with the loop inventory at implementation. The kworker is Fair class weight 1024; under sustained saturation, completion latency is governed by the Fair pick, measured by the composite rows in 90.
