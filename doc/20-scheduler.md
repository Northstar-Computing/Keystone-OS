# Scheduler

**Abstract**
The scheduler owns runnable tasks, per-CPU runqueues, class policy (EEVDF fair and real-time), load balancing, the context switch, kernel worker tasks, and the safe-point, cancellation, and quiescence mechanism. Inputs are task spawn, wake, yield, cancel, and timer events. Outputs are the next task to run on each CPU and completed context switches.

**Formal Definitions**
```text
SchedClass  = enum { Fair, Rt { prio: u8 } }   // prio 0..=31, 0 highest

Task         = struct {
    id:        TaskId,
    class:     SchedClass,
    weight:    u32,               // Fair only; nice -20..+19 maps to 88..=1024
    rr:        bool,              // RT within-priority round robin flag (R2-R1-8);
                                  // RR quantum equals the slice floor
    ve:        i64,               // signed virtual eligibility time, ns; negative while
                                  // the task holds credit; carried unchanged across
                                  // sleeps; initialized to the target runqueue's vtime
                                  // at first enqueue (zero initial lag); rebased in
                                  // signed arithmetic at every enqueue onto a
                                  // different runqueue (R4-R1-7, R5-R1-2);
                                  // SetWeight does not change it (R2-R1-10). set_param on a queued task (R8-R1b-3): SetWeight and SetClass recompute vd from ve with the new weight and reinsert under the rq lock; SetClass RT->Fair reinitializes ve to the target runqueue's vtime (zero initial lag, the first-enqueue rule reapplied) and records ve_base at that enqueue (R8-R1b-3).
    ve_base:   u64,               // the vtime of the runqueue the task was last
                                  // accounted on; initialized to the target runqueue's
                                  // vtime at the task's first enqueue (with ve, zero
                                  // initial lag); recorded at every sleep dequeue and
                                  // every migration; every rebase updates it to
                                  // vtime_dst atomically with the enqueue
                                  // (R5-R1-2, R6-R1-4)
    wake_pending: AtomicBool,    // set by wake when the task is observed queued;
                                  // the park sequence rechecks it after self-dequeue
                                  // (R5-R1-3)
    slice:     u64,               // ns granted for the current turn, minimum SLICE_FLOOR
    vd:        i64,               // recomputed at each enqueue: ve + slice * 1024 / weight,
                                  // signed like ve so a credited task never wraps
                                  // (R2-R1-4, R5-R1-4); the tree and all comparisons
                                  // use signed ordering
    cpu:       CpuId,
    as:        AddressSpace,
    ctx:       TaskCtx,           // callee-saved regs, XSAVE area, user GS base (05)
    on_cpu:    AtomicBool,        // true while running or being switched out; set false
                                  // only after the ctx save completes; wake on an on_cpu
                                  // task defers the enqueue to the switching CPU
}

RunQueue     = struct {
    lock:      RawSpin,           // task-context only: ISRs never acquire it; the tick
                                  // handler publishes accounting into per-Cpu fields and
                                  // the interrupt-return safe point performs all runqueue
                                  // mutations (R2-R1-1)
    fair:      AugRbTree,         // keyed by vd; per-subtree minimum vd among eligible
                                  // nodes (ve <= rq.vtime)
    rt:        [RtList; 32],      // FIFO or RR per task flag (R2-R1-8)
    nr_running: u64,
    load:      AtomicU64,         // balancing metric: the weight sum of queued plus running tasks; a pull is gated on remote > local and authorized when the signed delta (remote - local, computed in i128 to forbid u64 wraparound) satisfies the integer-scaled comparison delta * 1000 >= 125 * remote for the Smt level (equivalently delta * 8 >= remote; R10-R1-4) and delta * 100 >= T * remote for the integer levels; an idle CPU (local load 0, delta = remote) always authorizes an idle pull (R8-R1b-7)
    vtime:     u64,               // per-rq virtual clock, domain [0, 2^62): at the worst advance rate 1024/88 the horizon is 2^62 x 88/1024 ns ~ 12.6 years, so the platform obligation is a recorded uptime horizon of 10 years per boot (reboot cycle), keeping vtime below 2^62 with margin and the signed ve/vd comparisons well-defined (R8-R1b-6, R9-R1-1); advanced at the safe point by
                                  // delta_ns * 1024 / total_weight, min 1 when
                                  // total_weight > 0; not advanced while only the idle
                                  // task runs (R2-R1-11)
}

IdleTask     = struct {           // one per CPU; not on any runqueue; not counted in
    ctx:       TaskCtx,           // nr_running, load, or total_weight; picked only when
}                                 // the local queue is empty after the pull attempt

KWorker      = struct {           // one per CPU; the deferred-work execution entity
    task:      TaskId,            // Fair class, weight 1024
    bucket:    *WorkBucket,       // owned by 40 (permitted cycle, 00)
    budget:    u64,               // KWORKER_BUDGET per activation, per-item check
}

RtWindow     = struct {           // trailing 1000 ms RT accounting, 8 slots of 125 ms
    slots:    [AtomicI64; 8],     // RT ns consumed per slot
    cur:      AtomicU32,          // current slot index, rotating
}
```
Design parameters (recorded here, per the 90 boundary rule; R2-R1-14):

| Parameter | Value |
|---|---|
| SLICE_FLOOR | 750_000 ns |
| RT_WINDOW | 1000 ms, 8 x 125 ms slots |
| RT_LIMIT | 948 ms of RT per trailing 1000 ms, prorated by covered length: deny dispatch when the sum is at or above RT_LIMIT x L/1000, L the covered length (875 to 1000 ms); the worst true 1000 ms window then holds at most 954.5 ms of RT, delivering Fair at least 45.5 ms (R4-R1-3) |
| RT_FAIR_GUARANTEE | 45 ms Fair per 1000 ms window (target 50; 5 ms allowance for projection and delivery) |
| MAX_CRITICAL_SECTION | 10 ms: the worst declared bounded lock hold across every lock class (rq, AS, grant, futex bucket, domain, page-cache shards; derived from the slowest bounded section — a 64-entry magazine refill of non-blocking pops and a 64-page shootdown batch), so the 30 ms watchdog threshold (40) exceeds every bounded critical section by 3x (R9-R1-4) |
| SLICE_MAX | 4_000_000 ns |
| SLICE_RULE | slice = clamp(SLICE_FLOOR * 1024 / weight, SLICE_FLOOR, SLICE_MAX): 750 us at weight 1024, SLICE_MAX at weight 192 and below; lower-weight tasks get longer turns, heavier tasks keep the floor (R3-R1-10, R4-R1-9, R4-R5-3) |
| KWORKER_BUDGET | 2_000_000 ns |
| SAFE_POINT_INTERVAL | 10 ms maximum between safe points |
| INTERRUPT_RETURN_WCET | 2000 ns bound for the interrupt-return safe-point consumption: accounting delta commit O(1); eligibility maintenance bounded by k_max flips, O(k log n); kworker activation O(log n) enqueue. The interrupt-return path is task-context-equivalent work, excluded from the 40 ISR_WCET budget; measured by row PC-20-4 (R7-R1-16) |
| BALANCE_THRESHOLDS | Smt 12.5 percent, Llc 25, Package 25, Numa 50 (load delta ratio to authorize a pull) |
| BALANCE_PERIOD | 64 ms at full imbalance decaying to 512 ms at equilibrium |

TaskConfig, TaskParam, WakeFlags owned here:
```text
TaskConfig = struct { as: AddressSpace, entry: VAddr, stack: VRange, affinity: Option<CpuId>,
                      class: SchedClass, weight: u32, rr: bool }
TaskParam  = enum { SetWeight(u32), SetClass(SchedClass) }
WakeFlags  = struct { preempt_if_outranks: bool }   // evaluated on the wake path (below)
```

**Algorithm**
Fair class policy (complete EEVDF):
1. vtime advances at every interrupt return from the per-CPU accounting delta; eligibility: a task is eligible when ve <= rq.vtime under signed comparison; ve is clamped at every wake enqueue, same or different runqueue (R8-R1b-2, R9-R1-2): at wake placement the carried ve is first rebased (ve_old - ve_base + vtime_dst on the target runqueue) and then clamped, ve_new = max(rebased ve, vtime_dst - 2*SLICE_MAX), so unclamped negative lag cannot accumulate with sleep duration regardless of the wake target (a long-sleeping task wakes with bounded credit, preventing back-to-back SLICE_MAX monopolization). A sleeping task's ve is otherwise carried (lag carry); ve is rebased in signed arithmetic at every enqueue onto a different runqueue, whether by pull migration or by wake placement: ve_new = ve_old - ve_base + vtime_dst (R3-R1-1, R4-R1-7, R5-R1-2); ve may go negative under credit.
2. At each enqueue after service: vd = ve + slice * 1024 / weight. The pick selects the eligible task with minimum vd; when the local queue is non-empty and no node is eligible, pick the node with minimum ve and run it; while it is the only runnable task its ve and vtime advance at equal rates, so eligibility may not restore until another task arrives: the fallback rule, not eligibility restoration, is what guarantees progress (R3-R1-1, R4-R1-8).
3. After service of s ns: ve += s * 1024 / weight.
4. Maintenance cost: O(k log n) per vtime advance for k eligibility flips; O(log n) amortized per pick. The tree stores per-subtree minimum vd among eligible nodes and per-subtree minimum ve among ineligible nodes, so the maintenance pass descends to the flipping nodes without scanning (R3-R1-12).

RT class: 32 priority lists, FIFO or RR per task flag; the RR quantum equals SLICE_FLOOR, after which the task is requeued at the tail of its list (R2-R1-8).

RT throttle (trailing window): each CPU tracks RT consumption in an RtWindow. Dispatch of an RT task is denied while the prorated threshold is reached (sum at or above RT_LIMIT x L/1000 with L the covered length; R4-R1-3); while an RT task runs and any Fair task is runnable on the CPU, the preemption deadline is armed to the projected exhaustion instant minus SAFE_POINT_INTERVAL (clamped at now), so eviction is requested one safe-point interval before true exhaustion and RT_FAIR_GUARANTEE holds (R3-R1-2); the deadline is rechecked every 125 ms; at exhaustion the running RT task is evicted at that preemption point and requeued. Invariant 5 below holds with the RT_FAIR_GUARANTEE allowance.

`schedule()` on CPU c, with explicit lock states:
1. Preemption disabled. Take the local rq lock.
2. Pick local: highest non-empty RT list first, else the eligible Fair minimum-vd node; if the local queue is empty after a pull attempt, run the idle task.
3. Pull attempt when local is empty: for each candidate remote rq in topology order, trylock the remote rq; on trylock failure skip to the next candidate (no blocking on a second rq lock: deadlock-free by construction). Under both locks, check candidacy: remote load exceeds local load by the level threshold, busiest excluding the local queue. Dequeue remotely, enqueue locally (atomic under both locks), release the remote lock, stop after one migrated task.
4. Release the local rq lock before the register-switch portion; the switch itself runs with interrupts disabled (invariant 6); re-enable after.

Wake path:
1. Target selection: task.cpu if idle within the same LLC domain, then the least-recently-used idle CPU in the LLC domain, else local enqueue.
2. Preemption delivery on the target: outranking is the strict order over (class, priority) (R3-R1-7): RT over Fair unconditionally; RT over RT when the woken task's priority number is lower; Fair over Fair only when preempt_if_outranks is set and the vd is strictly earlier. When preemption applies, set need_resched under the target's rq lock and send ipi_resched; the IPI is mandatory for tickless targets, since no tick will deliver it.
3. An idle target receives the enqueue plus a reschedule IPI. The rq lock is task-context only: an interrupt-context wake is not permitted in R1 (every wake producer, 50, 52, 60, and the kworker's timer callbacks, executes in task context); an ISR-side wake path publishes only per-Cpu bits, and the interrupt-return safe point performs the wake in the interrupted task's context (R7-R1-21). Wake observation is unified on one bit (R6-R1-1): a wake that finds the task either queued or on_cpu sets wake_pending under the target rq lock and sends ipi_resched; a queued observation additionally proceeds through the enqueue. The switching CPU clears on_cpu and, if wake_pending is set, enqueues the outgoing task (a parking task with wake_pending set aborts the park and is enqueued) in a single rq-lock critical section, so no double enqueue and no lost wake can occur (R3-R1-5, R5-R1-3, R6-R1-1).

Deadline arming: the LAPIC deadline is armed to the earliest of the next timer heap event (40), the running task's slice end, and the RT throttle exhaustion instant. Evaluation points (R4-R1-6): every local runqueue state change performed under the rq lock re-evaluates both the armed deadline and the tickless condition; a tickless CPU whose runnable count exceeds one exits tickless and arms the earliest deadline immediately; the wake path's local-enqueue branch performs this re-evaluation before returning.

Balancing: pull attempts at schedule() when local is empty and periodically in task context with BALANCE_PERIOD decay; intra-LLC migration preserves cache affinity; cross-LLC migration accepts the cost; at most one task per attempt.

Deferred work handoff (permitted cycle 20/40): the kworker and idle-task stacks are 16 KiB with a guard page below, allocated from 10 at bring-up, so every stack class named in 80 item 4 has an owner here (R7-R4-9). The ISR's bucket enqueue advances the tail and sets the per-Cpu pending dwork bit. The publication is consumed at an interrupt return only when the interrupted context is task context with preempt_count zero: the accounting delta is committed, the eligibility maintenance runs, and the kworker is activated under the rq lock in the interrupted task's context. A nested ISR return never consumes, leaving the bits for the outer return; while preempt_count is nonzero the consumption defers to the next safe point, bounded by the declared bounded critical sections rather than SAFE_POINT_INTERVAL (R3-R1-6, R4-R1-1). The preemption decision (need_resched) still waits for a safe point, so the preemption model is unchanged. The kworker drains its bucket with KWORKER_BUDGET per activation and a per-item time check; timer callbacks run as DeferredWork items carrying the TimerEvent, in the kworker (never in the ISR). Saturation bound (declared, not a guarantee): a bucket item enqueued on CPU c drains within ceil(bucket_backlog * KWORKER_BUDGET / slice_share); at the declared caps (256 items, 2 ms budget, a weight-1024 kworker among at least 2 equal-weight runnable tasks, slice_share = 1/2) the worst per-item drain latency bound is 1024 ms (R8-R5-13: 256 x 2 ms / 0.5), recorded so the degradation is explicit (THPCS 9.3; R7-R1-24).

Global lock order (THPCS 16.6), outermost first: the 55 transaction sleeping lock (outermost, task context, held across I/O), domain (10) and page cache (55, 16 shard locks per volume plus a coarse reclaim lock outside them; R4-R2-4, R7-R2-12, R8-R2-8; R10-R5-5), timer heap (40, interrupt-disabling local), rq (20, task-context only), AS (15), grant (60), futex bucket (60). The rq-rq trylock rule and the heap's local-disable rule are per-class additions. Sanctioned nesting exception (R10-R1-3, R10-R5-4): the order-0 Anon fast path (15) nests the domain lock inside the AS lock, sound because the domain lock is a leaf — 10 acquires nothing above itself — and the section is O(REFILL_BATCH) <= 64 non-blocking pops; no other AS-inner nesting exists. The order forbids acquiring an AS lock while holding a grant lock; 60's grant paths are structured accordingly (R4-R1-2). `wake` collects the woken task list under the bucket lock and performs the wakes after dropping it (R4-R1-5).

Safe points, cancellation, quiescence (R2-R1-6):
1. Safe points: syscall entry, syscall exit, interrupt return to user, park entry and exit, and explicit checks in long kernel loops; maximum interval SAFE_POINT_INTERVAL.
2. Cancellation: cancel sets a flag; at the next safe point in kernel mode the operation unwinds with its documented rollback and the task terminates with a Cancelled outcome; in user mode the flag is delivered at interrupt return as a task-kill event. Park sequence (R4-R1-10): arm the timeout timer under the heap lock first, then take the rq lock and dequeue; a timer firing before the park completes observes an on_cpu or queued task, handled by the on_cpu deferral and the idempotent enqueue. Post-dequeue recheck (R5-R1-3): the park's self-dequeue and the wake_pending recheck are one rq-lock critical section (R6-R1-1); if wake_pending is set, the park aborts, the task re-enqueues itself, and the waiter protocol proceeds through its wake branch. The wake_pending bit is cleared atomically by the consuming recheck (R6-R1-5). The idle body rechecks the runqueue and need_resched before every hlt (R6-R1-1).
3. Quiescence: quiesce_gen (05) increments at every safe point and every schedule; interrupt return to task context — user or kernel, including the idle task (R10-R1-2, required by 40's watchdog idle exemption) — is a safe point; NMI returns are not safe points (they neither advance quiesce_gen nor consume per-Cpu bits; the watchdog's own NMI return must not refresh the generation between the two reads, R11-R1-2); NMI handlers read it, never increment it. quiescence_wait and cancel send ipi_resched to each target CPU; the delivery and return path is itself a safe point. The tickless entry condition checks a global waiter count that these paths raise before recording generations; a CPU entering tickless with waiters above zero declines tickless and arms a SAFE_POINT_INTERVAL timer.
4. Preemption: the kernel is preemptible at safe points; preempt_count is nonzero while any spinlock is held.

RT latency contract (R2-R1-9): worst-case RT wake-to-run equals SAFE_POINT_INTERVAL plus the context switch; no hard real-time claim is made in R1, so THPCS 43.1 does not yet apply; the bound is qualified: unthrottled, strictly-outranking wakes only; a throttled RT wake waits for the window to decay (order 100 ms), and a same-priority FIFO peer is not preempted (unbounded within its queue) (R8-R1b-4); the bound is qualified by row PC-20-5 (R7-R5-9).

Tickless: a CPU with exactly one runnable task, no pending timers, no balancing work, and a zero waiter count stops programming periodic ticks; the timekeeper runs on the housekeeping CPU set (boot config). Housekeeping is the timekeeper only; buckets are per-CPU and drained by each CPU's kworker.

Complexity: enqueue, dequeue, pick O(log n); pull attempt O(k) in candidates; switch O(1) plus XSAVE. Space O(runnable) per rq plus one kworker and one idle task per CPU.

**Invariants**
1. Every runnable task is on exactly one runqueue; migration is atomic under both rq locks; the idle task is on no runqueue (enforcement: Construct, verified by 92 row VP-20-1).
2. All runqueue mutations happen under that runqueue's lock, in task context; interrupt context only publishes into per-Cpu fields (enforcement: audit, checked by the Tether source audit, THPCS 49; R2-R1-13).
3. No path blocks while holding one rq lock waiting for a second; every secondary rq acquisition is a trylock that aborts on failure (enforcement: audit).
4. A Fair task holds the CPU for at least slice unless it blocks, yields, is preempted by an RT task, or by a Fair task with a strictly earlier vd (enforcement: Construct, verified by 92 row VP-20-2).
5. The RT throttle guarantees RT_FAIR_GUARANTEE of CPU time to Fair tasks per CPU in any 1000 ms window when Fair tasks are runnable (enforcement: audit; the trailing window is the mechanism).
6. A context switch never occurs with a spinlock held; the switch itself runs with interrupts disabled only (enforcement: panic).
7. An on_cpu task is not wakeable and not on any runqueue until its ctx save completes (enforcement: Construct, verified by 92 row VP-05-3).
8. Timer callbacks and kworker activations execute in task context only (enforcement: panic).

**Integration Points**
Depends on: 05 (context_switch_core, ipi_resched, per-Cpu, quiesce_gen), 10 (kernel, worker, and idle stacks). Permitted cycle (00): 20 and 40 (40 owns the WorkBucket and registers its drain entry point; this component owns the kworker executor and calls the drain).
Depended on by: 25 (spawn, cancel, teardown stop), 30 (parks at safe points), 40 (kworkers execute buckets), 50 (completion wakes), 60 (futex wakes), 70 (init, bring-up call)
Signatures at the boundary:
```text
fn spawn(t: TaskConfig) -> Result<TaskId, KErr>
fn wake(id: TaskId, flags: WakeFlags) -> Result<(), KErr>
fn yield_now() -> Result<(), KErr>
fn cancel(id: TaskId) -> Result<(), KErr>
fn set_param(id: TaskId, p: TaskParam) -> Result<(), KErr>
fn quiescence_wait(cpus: CpuBitmap) -> Result<(), KErr>
```

**Known Limitations**
Spawn-time affinity only; no runtime affinity API. No cgroups or hierarchical policy. No core scheduling. Balancing is pull-only. slice and the nice table are fixed at boot. The RT latency contract is a design parameter, not a WCET claim (THPCS 43.1 not yet applicable). The kworker is Fair class weight 1024; under sustained saturation, completion latency is governed by the Fair pick and measured by the composite rows (90).
