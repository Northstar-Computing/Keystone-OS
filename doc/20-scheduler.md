# Scheduler

**Abstract**
The scheduler owns runnable tasks, per-CPU runqueues, class policy, load balancing, and the context switch. Inputs are task spawn, wake, yield, cancel, and timer events. Outputs are the next task to run on each CPU and completed context switches.

**Formal Definitions**
```text
SchedClass  = enum {
    Fair,
    Rt { prio: u8 },              // 0..=31, 0 highest
}

Task         = struct {
    id:        TaskId,
    class:     SchedClass,
    weight:    u32,               // Fair only; nice maps weight, range 88..=1024
    vruntime:  u64,               // ns of weighted service received (Fair)
    slice:     u64,               // ns granted for the current turn, min 750_000
    vd:        u64,               // Fair virtual deadline = eligibility + slice/weight
    cpu:       CpuId,             // last CPU, used by wake placement
    as:        AddressSpace,
    ctx:       TaskCtx,           // callee-saved regs, XSAVE area sized at boot
}

RunQueue     = struct {
    lock:      RawSpin,           // bounded critical sections only
    fair:      RbTree<TaskId>,    // ordered by vd, eligible flag per node
    rt:        [FifoList; 32],    // Rt prio lists, FIFO or RR per task flag
    nr_running: u64,
    load:      AtomicU64,         // weighted runnable load for balancing
}

TopologyDomain = struct {         // built from ACPI SRAT and CPUID leaf 0xB
    level:     enum { Smt, Llc, Package, Numa },
    cpus:      Bitmap,
}
```
Per-CPU state: one `RunQueue` per CPU, a per-CPU timer heap (see `40-interrupt-time.md`), and a per-CPU idle task.

**Algorithm**
Fair class policy is EEVDF: each task receives a virtual deadline `vd = now + slice / weight`; on each scheduling decision pick the eligible task with the minimum `vd` from the rbtree leftmost eligible node. Eligibility uses the standard lag rule; a task is eligible when its lag is non-negative. Enqueue and dequeue are O(log n) tree operations.

`schedule()` on CPU c:
1. With the local rq lock held: pick RT first (highest non-empty prio list), else the leftmost eligible Fair node, else idle.
2. If the picked task is on another CPU's queue, this is a balancing pull; trylock the remote rq in ascending CPU-id order (global lock order for any multi-rq operation, THPCS 16.6), dequeue remotely, enqueue locally, drop the trylock on failure.
3. Context switch: save current `ctx` (XSAVEOPT for vector state, callee-saved GPRs), switch CR3 only when AS differs (PCID reuse), restore next `ctx`, return through the trampoline.

Wake path `wake(task)`:
1. Target selection: `task.cpu` if that CPU is idle within the same LLC domain; otherwise the least-recently-used idle CPU in the same LLC domain; if no idle CPU in LLC, enqueue on the waker's CPU.
2. If the target differs and is idle, enqueue remotely under its rq lock and send a reschedule IPI; otherwise enqueue locally.
3. Preemption check: if the woken task outranks the running task by class or by `vd`, preempt at the next safe point.

Balancing: on `schedule()` finding an empty local queue, and on a decaying periodic tick for busy CPUs (period 64 ms at full imbalance, backing off to 512 ms at equilibrium). Pull from the busiest queue found in the topology order Smt, Llc, Package, Numa, migrating at most one task per attempt with the migrating task's cache affinity preserved when the source domain equals the destination domain.

Tickless operation: each CPU arms the LAPIC deadline to the earliest of (next timer heap event, next Fair preemption point). A CPU with exactly one runnable task, no pending timers, and no balancing work stops programming periodic ticks entirely; housekeeping duties (deferred buckets, timer migration target) default to CPU 0 and are declared in the boot config.

RT throttle: each CPU tracks RT runtime in a 1 s window; when RT consumption exceeds 950 ms of any 1 s window, RT tasks on that CPU are denied enqueue until the window slides, and the Fair class runs. This bounds Fair starvation.

**Invariants**
1. Every runnable task is on exactly one runqueue; a blocked or exited task is on none.
2. All runqueue mutations happen under that runqueue's lock; the lock is a bounded spinlock never held across blocking operations, allocation, or I/O (THPCS 17.2).
3. Multi-queue operations acquire rq locks in ascending CPU-id order.
4. Every Fair task's granted turn is at least `slice` unless it blocks, yields, or is preempted by an RT task.
5. The RT throttle guarantees that in any 1 s window, at least 50 ms of CPU time is available to Fair tasks per CPU when Fair tasks are runnable.
6. A context switch never occurs with a spinlock held or interrupts disabled other than during the switch itself.

**Integration Points**
Depends on: `15-virtual-memory.md` (AS switch), `10-frame-allocator.md` (kernel stacks), `40-interrupt-time.md` (preemption timer, reschedule IPIs).
Depended on by: `25-process.md` (spawn, cancel), `30-syscall-abi.md` (blocking calls park the task), `50-io-completion.md` (completion wakes), `60-ipc-sync.md` (futex wakes).
Signatures at the boundary:
```text
fn spawn(t: TaskConfig) -> Result<TaskId, KErr>
fn wake(id: TaskId, flags: WakeFlags) -> Result<(), KErr>
fn yield_now() -> Result<(), KErr>
fn cancel(id: TaskId) -> Result<(), KErr>       // cooperative cancellation at safe points
fn set_param(id: TaskId, p: TaskParam) -> Result<(), KErr>
```

**Known Limitations**
No CPU affinity API at runtime in R1; spawn-time affinity in `TaskConfig` is honored. No cgroups or hierarchical policy. No core scheduling. The balancing policy is pull-only; a push path is not implemented. `slice` and the nice-to-weight table are fixed at boot; runtime tuning is deferred. The maximum task count is bounded by handle-table capacity in `25-process.md`, not by the scheduler.
