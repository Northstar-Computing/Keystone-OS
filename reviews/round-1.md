# Round 1 Review Record

Revision reviewed: a7548f0 (design revision 1)
Method: five independent domain reviews per `doc/95-review-protocol.md`. Each reviewer read the four project standards and all fifteen design documents in full before reviewing. Reviewer text below is verbatim; only formatting was normalized.
Dispositions by the spec owner follow the reviewer sections.

## Reviewer R1: Scheduling and Execution Contexts

### R1-R1-1: Runqueue and timer heap locks lack an interrupt-context discipline

- ID: R1-R1-1
- Severity: Critical
- Target: 20-scheduler (Formal Definitions; Invariants 2, 6); 40-interrupt-time (Per-CPU state; Algorithm)
- Requirement: THPCS 17.4
- Evidence: 20 defines `lock: RawSpin, // bounded critical sections only` and invariant 2: "the lock is a bounded spinlock never held across blocking operations, allocation, or I/O (THPCS 17.2)". Invariant 6 states "A context switch never occurs with a spinlock held or interrupts disabled other than during the switch itself", which implies rq critical sections run with interrupts enabled. 40 declares "Depended on by: `20-scheduler.md` (preemption timer, reschedule IPIs)" and 20 runs balancing "on a decaying periodic tick for busy CPUs", and timer firing "removes it from the heap before the callback runs". No document states whether `RunQueue.lock` or the per-CPU timer heap lock disables local interrupts.
- Impact: A task on CPU c holds the rq lock with interrupts enabled; the tick fires on c, the tick handler enters balancing or preemption processing and tries to acquire the same rq lock; it spins on a lock held by the interrupted task and the CPU deadlocks against itself. The identical hazard exists between a task holding a timer heap lock and that CPU's own LAPIC timer interrupt. THPCS 17.4 makes the interrupt handling of task and interrupt shared locks a MUST; the design is not implementable without inventing this discipline.
- Correction: Declare both lock classes interrupt-disabling (local IRQ state saved on acquire, restored on release), and state per THPCS 17.4 that local interrupt disabling handles same-CPU exclusion only while the spin handles cross-CPU exclusion. Alternatively, forbid rq and heap lock acquisition in interrupt context entirely: tick and IPI handlers only set need_resched or post deferred work, and all queue and heap mutations run in task context. Pick one option per lock and write it into both documents.

### R1-R1-2: Concurrent page fault resolution is unserialized and loses COW writes

- ID: R1-R1-2
- Severity: Critical
- Target: 15-virtual-memory (Algorithm steps 3 and 4; Invariant 4)
- Requirement: THPCS 16.2, 16.4
- Evidence: Fault step 3: "For a write fault on a `refc > 0` frame (COW): copy the 4 KiB frame, drop the shared reference, install the private copy." Step 4: "Install the PTE with a release store so a concurrently faulting CPU on another core observes the mapping only when complete (THPCS 16.4 publication)." Invariant 4: "region tree mutations happen under the AS lock, PTE installs are release stores", which deliberately places installs outside the AS lock.
- Impact: Two CPUs faulting the same non-present PTE in one address space both perform resolution. For COW, both copy the source frame and both install; the second store overwrites the first, the first CPU's writes are silently discarded, and its copy frame leaks. For anonymous first touch, two frames are zero-filled, one PTE wins, and the loser frame is allocated and owned but unreachable. The release store orders publication of one PTE but provides no mutual exclusion or single-writer election. This is a concurrency defect in a core path; it is cross-domain with R2 and filed here because the memory model is Part IV.
- Correction: Add per-page resolution serialization: install with a compare-and-swap from the non-present encoding; the losing CPU drops its newly allocated or copied frame and re-reads the winning PTE. State that the winning release store is the THPCS 16.4 publication point and define the loser's cleanup path. Alternatively hold the AS lock across fault resolution and accept the serialization cost, in which case invariant 4's wording must change and PC-15-1 must be re-examined.

### R1-R1-3: The EEVDF description is internally inconsistent and incomplete

- ID: R1-R1-3
- Severity: High
- Target: 20-scheduler (Formal Definitions; Algorithm; Invariant 4)
- Requirement: internal consistency; documentation standard section 3.4 (state algorithm assumptions)
- Evidence: The struct comment defines `vd: u64, // Fair virtual deadline = eligibility + slice/weight` while the algorithm defines "each task receives a virtual deadline `vd = now + slice / weight`". The two formulas differ (eligible time versus wall-clock now). `vruntime` is declared as "ns of weighted service received (Fair)" and then used by no rule. Eligibility "uses the standard lag rule; a task is eligible when its lag is non-negative", but lag, its computation, its initialization on wake, and the virtual-time clock it is measured against are defined nowhere. The runqueue is "ordered by vd, eligible flag per node", so finding "the rbtree leftmost eligible node" is an O(n) scan in the worst case, while only "Enqueue and dequeue are O(log n) tree operations" is stated.
- Impact: The claim "Fair class policy is EEVDF" is not defensible from this text. Without a per-runqueue virtual time base, deadlines computed from wall-clock now are not comparable across tasks of different weights and proportional fairness does not follow. An implementer cannot build the policy, and the pick path that PC-20-3 budgets at 150 ns has no stated bound.
- Correction: Specify EEVDF completely: a per-runqueue virtual clock advanced by execution time scaled by weight; per-task lag against that clock, zeroed at arrival and carried across sleeps; vd recomputed in virtual time as ve plus slice divided by weight at each enqueue after the task has received service; an augmented red-black tree storing the minimum eligible deadline per subtree so the pick is O(log n); and the eligibility maintenance rules. Connect vruntime to this machinery or delete the field.

### R1-R1-4: The RT throttle does not deliver the stated Fair availability guarantee

- ID: R1-R1-4
- Severity: High
- Target: 20-scheduler (Algorithm, RT throttle; Invariant 5)
- Requirement: internal consistency; THPCS 43.5
- Evidence: "when RT consumption exceeds 950 ms of any 1 s window, RT tasks on that CPU are denied enqueue until the window slides, and the Fair class runs. This bounds Fair starvation." Invariant 5: "The RT throttle guarantees that in any 1 s window, at least 50 ms of CPU time is available to Fair tasks per CPU when Fair tasks are runnable." The throttle text governs only enqueue; nothing evicts the currently running RT task.
- Impact: Under the plain reading of a window that "slides" at its boundary, an RT task may consume its final 950 ms allowance ending at the boundary and immediately consume another 950 ms in the next window; a 1 s interval spanning the boundary then contains 1000 ms of RT and zero Fair, so invariant 5 is false. If the running RT task is not descheduled when the budget is exhausted, the overshoot extends by one unbounded RT timeslice. Separately, the throttle requires periodic evaluation, but a tickless CPU ("A CPU with exactly one runnable task, no pending timers, and no balancing work stops programming periodic ticks entirely") running one RT task with a Fair task enqueued behind it arms no timer and never evaluates the window, so the Fair task starves indefinitely.
- Correction: Specify a sliding window: deny RT dispatch when trailing 1 s RT usage exceeds 950 ms and re-admit as usage exits the window; evict the running RT task at exhaustion and requeue it; arm the LAPIC deadline to the window boundary whenever an RT task runs with Fair tasks runnable so tickless operation cannot bypass accounting. With those rules invariant 5 holds for every 1 s interval.

### R1-R1-5: Deferred work has no scheduler-visible execution context; completions stall on idle tickless CPUs

- ID: R1-R1-5
- Severity: High
- Target: 40-interrupt-time (Algorithm items 3 and 4; Invariant 6); 50-io-completion (Algorithm item 4); 20-scheduler (Tickless paragraph)
- Requirement: internal consistency; THPCS 15.3, 16.10
- Evidence: 40: "On return-to-user path, the CPU drains its bucket with a 2 ms budget per drain; leftovers are re-armed at the next tick or IPI." and "Deferred work executes in task context only, never in interrupt context." 50 places the wake in the "Completion interrupt path ... and wake waiters via the ring's event handle" without stating whether that path is the ISR or deferred work. 20 states "housekeeping duties (deferred buckets, timer migration target) default to CPU 0", contradicting 40's per-CPU buckets drained by their own CPU.
- Impact: An idle CPU has no return-to-user path, and in tickless idle it has no tick; an ISR that runs on an idle CPU (the interrupt returns to the idle loop, not to user mode) enqueues deferred work that no specified mechanism ever drains. A task blocked in io_wait then times out although its I/O completed, which defeats PC-50-1. If instead the 50 wake runs inside the ISR, it takes a runqueue lock, violating 40 invariant 3 ("An ISR never ... acquires a lock that a task context can hold"). The 2 ms drain on the return-to-user path also adds up to 2 ms to every syscall and interrupt return.
- Correction: Give deferred work a real scheduling entity: a per-CPU kernel worker task. Bucket enqueue makes the worker runnable and sends a reschedule IPI if the CPU is idle; the worker drains with a per-item time check. Remove the drain from the return-to-user critical path, or reduce it to a small opportunistic budget. State in 50 that CQE publication and waiter wake run in the deferred worker, never in the ISR. Correct the 20 housekeeping sentence to name only the timekeeper and timer migration.

### R1-R1-6: The monotonic clock invariant contradicts the tolerated TSC skew

- ID: R1-R1-6
- Severity: High
- Target: 40-interrupt-time (Algorithm, Clock; Invariant 1)
- Requirement: internal consistency; THPCS 44.5
- Evidence: Invariant 1: "The monotonic clock is non-decreasing across all CPUs at all times." The clock section: "cross-CPU synchronization uses a boot-time handshake and a 60 s periodic skew check; skew above 200 ns triggers resync and logs a warning."
- Impact: The design tolerates up to 200 ns of cross-CPU skew by construction and only detects drift every 60 s, so a read on one CPU followed later by a read on another can return a smaller value; the absolute invariant is false. The resync direction is unspecified: correcting a CPU whose offset is ahead by stepping it backwards produces a local backwards step. Timers and scheduler accounting built on this clock inherit the inversions.
- Correction: Either weaken invariant 1 to what the mechanism provides (per-CPU non-decreasing; cross-CPU reads monotonic within the declared 200 ns tolerance checked every 60 s), or derive all monotonic reads from the timekeeper's single-writer publication with local interpolation and a global monotonic floor that every read clamps to. Require resync to be forward-only: apply corrections by rate adjustment or forward steps, never backwards.

### R1-R1-7: TaskCtx and XSAVE publication ordering is unspecified

- ID: R1-R1-7
- Severity: High
- Target: 20-scheduler (Algorithm step 3; Invariant 6)
- Requirement: THPCS 16.4
- Evidence: Step 3: "Context switch: save current `ctx` (XSAVEOPT for vector state, callee-saved GPRs), switch CR3 only when AS differs (PCID reuse), restore next `ctx`, return through the trampoline." No rule states when the outgoing task becomes visible to other CPUs relative to completion of its ctx save, or which operation establishes the happens-before for the saved context.
- Impact: If the preempted task is enqueued or wakeable before its context is fully saved, a remote CPU can pull or wake it, switch to it, and restore a partially written TaskCtx; register and vector state are corrupted. A wake racing the switch on the outgoing task has the same effect, since wake enqueues a task that is still current on the switching CPU. THPCS 16.4 requires the publication to establish happens-before; the design does not identify the publication point.
- Correction: State the protocol: the outgoing task is not on any runqueue and is not wakeable from the moment it is selected for descheduling until its ctx save completes; the subsequent enqueue or the runqueue lock handoff is the release publication, and the acquiring CPU's access to ctx is ordered by the corresponding acquire. Handle the wake race with an on-CPU flag that makes wake defer the enqueue to the switching CPU. State that the XSAVE area is sized from the boot CPU and that heterogeneous XSAVE component sets are out of scope for the declared target.

### R1-R1-8: Grant revocation cannot use the local-invlpg shootdown path

- ID: R1-R1-8
- Severity: High
- Target: 15-virtual-memory (Algorithm, unmap steps 1 and 2); 60-ipc-sync (grant_revoke)
- Requirement: THPCS 11.3; internal consistency with 15 invariant 3 and 60 invariant 3
- Evidence: 15: "for each affected page, clear the PTE with a release store, then queue the page on this CPU's local invalidation list. Perform all `invlpg` operations for the local CPU before acquiring any other lock." 60: "revocation removes the mapping before the frames lose their reference", executed by the granting process whose CR3 is its own address space, not the target's.
- Impact: invlpg invalidates translations only in the invoking CPU's current PCID context. When the unmapping CPU is not executing in the target address space, which is exactly the grant revocation case, its local invlpg does not invalidate the target's translations and the local invalidation list step is meaningless. Implemented as written, revoked grant pages can remain translated in target address spaces after revoke returns, so frames can be freed and reallocated while a stale translation still grants access; this breaks the revocation security claim and the frame-reuse rule.
- Correction: Extend the shootdown protocol for cross-address-space operations: the initiator clears PTEs under the AS lock and performs no local invlpg; each CPU in AS.cpus applies the batch to the target AS with PCID-targeted invalidation (invpcid with the AS's PCID, or a CR3 load with that PCID) inside the IPI handler, and acknowledges per batch. Local invlpg applies only when the initiator's current AS is the target.

### R1-R1-9: Safe points, cancellation, preemption points, and quiescence are used everywhere and defined nowhere

- ID: R1-R1-9
- Severity: High
- Target: 20-scheduler (cancel, wake step 3); 25-process (Teardown); 30-syscall-abi (step 4); 60-ipc-sync (grant_revoke)
- Requirement: THPCS 15.1, 16.9
- Evidence: 20: "fn cancel(id: TaskId) -> Result<(), KErr> // cooperative cancellation at safe points" and "preempt at the next safe point". 25: "stop remaining tasks at safe points ... No step can fail; teardown is idempotent per process." 30: "blocking handlers park the task at a cancellation safe point". 60: "each CPU declares quiescent when it passes a safe point or schedules" and "no grace period is unbounded". No document defines what constitutes a safe point, where they occur, what cancellation does at one, or how quiescence is observed. Kernel preemption policy is likewise never stated.
- Impact: Four components depend on an undefined mechanism. A CPU running one task ticklessly produces no tick, no IPI, and no scheduling event, so it never passes a safe point or schedules: 60's "no grace period is unbounded" and 25's "No step can fail" are not defensible, because revocation and teardown can wait forever on a non-cooperating or simply untimed CPU. "Preempt at the next safe point" has no defined meaning, so RT latency through kernel sections is unbounded and invariant 6 of doc 20 is unenforceable.
- Correction: Define safe points explicitly: syscall entry and exit, interrupt return to user, park, and checks in long kernel loops. Define cancellation as a flag observed at safe points that unwinds the current kernel operation and terminates the task with a recorded outcome. Define quiescence observation with a per-CPU counter incremented at each safe point and each schedule, and require a CPU entering the tickless state with pending quiescence or revocation waiters to arm a timer or decline the tickless state. Declare the kernel preemptible at safe points with a preempt counter that is nonzero while any spinlock is held.

### R1-R1-10: ISR budget compliance is defined as a percentile

- ID: R1-R1-10
- Severity: High
- Target: 90-performance-contracts (PC-40-1); 40-interrupt-time (IsrBudget)
- Requirement: THPCS 42.2, 43.1, 43.4
- Evidence: 40: "IsrBudget = 2_000 ns // per THPCS 43.4; measured per ISR at qualification" and "The ISR runs with a 2 us budget". PC-40-1: "ISR budget compliance: p99.9 < 2 us per registered ISR".
- Impact: The 2 us figure is an architectural bound: the deferred drain model and the livelock argument rest on it. Defining compliance as a p99.9 measurement substitutes a percentile for a bound; an ISR with an unbounded tail passes 99.9 percent of samples while the drain and interference bounds on which docs 40 and 20 rely fail silently. THPCS 42.2 forbids describing observed percentiles as worst-case guarantees.
- Correction: Split the row: keep a distribution row (p99.9) as a regression indicator, and add a WCET row requiring a justified bound per registered ISR (bounded loops, no unbounded work, instruction and path basis per THPCS 43.6) as the compliance gate. Qualification then verifies the bound by analysis and monitors the distribution by measurement.

### R1-R1-11: NMI context is declared in use but has no defined rules

- ID: R1-R1-11
- Severity: High
- Target: 40-interrupt-time (Known Limitations)
- Requirement: THPCS 15.1, 15.4
- Evidence: "NMI is used by the watchdog and perf counters only." No document defines NMI context capabilities, permitted facilities, lock rules, or the NMI to task context communication mechanism.
- Impact: THPCS 15.1 requires the project to define the semantics and restrictions of every context it uses, and 15.4 forbids NMI handlers from acquiring locks that interrupted code may hold. The watchdog is the mechanism that detects a stalled system; without NMI-safe buffers and a defined handoff, the watchdog itself can deadlock or corrupt state, defeating its purpose precisely when the system is broken.
- Correction: Add an NMI subsection to doc 40: NMI handlers take no locks, allocate nothing, are bounded, and write only to NMI-safe per-CPU ring buffers drained by the housekeeping worker; the watchdog records scheduler heartbeats through such a buffer; perf overflow handlers follow the same discipline. Enumerate which facilities are NMI-reentrant and prohibit the rest.

### R1-R1-12: schedule() steps contradict each other and the invariants

- ID: R1-R1-12
- Severity: Medium
- Target: 20-scheduler (Algorithm steps 1 to 3; Invariants 1, 6)
- Requirement: internal consistency
- Evidence: Step 1 picks "With the local rq lock held" from the local queues. Step 2: "If the picked task is on another CPU's queue, this is a balancing pull". Invariant 1: "Every runnable task is on exactly one runqueue", so a task picked from the local tree cannot be on another CPU's queue. Step 3 performs the switch immediately after; no step releases the rq lock, and invariant 6 forbids switching "with a spinlock held". The pull sequence "dequeue remotely, enqueue locally" leaves the task on no queue between the two operations unless both locks are held, and the text releases the remote trylock only "on failure".
- Impact: The core function of the component cannot be implemented from the text. The pull trigger is also stated differently in the Balancing paragraph ("on `schedule()` finding an empty local queue"), and the lock state at the context switch is undefined, which compounds R1-R1-1 and R1-R1-7.
- Correction: Rewrite the sequence: pick from the local queue under the local lock; if local is empty, attempt a pull by trylocking one remote queue at a time, evaluating candidacy, dequeueing under both locks, enqueueing locally, then releasing the remote lock and the local lock; release the rq lock before the register-switch portion, keeping the switch itself interrupt-disabled per invariant 6; state that migration is atomic under both locks so invariant 1 holds at every lock release point.

### R1-R1-13: The global runqueue lock order conflicts with the trylock pull path

- ID: R1-R1-13
- Severity: Medium
- Target: 20-scheduler (Algorithm step 2; Invariant 3)
- Requirement: THPCS 16.6
- Evidence: Invariant 3: "Multi-queue operations acquire rq locks in ascending CPU-id order." Step 2 holds the local rq lock from step 1 and then "trylock the remote rq in ascending CPU-id order (global lock order for any multi-rq operation, THPCS 16.6)".
- Impact: A high-id CPU pulling from a low-id CPU acquires the high-id lock first, which violates the ascending order as written. If every secondary acquisition is a non-blocking trylock, the order is irrelevant and the invariant is misleading; if any path blocks on a second rq lock, the design has not identified it and its deadlock-freedom argument is incomplete. THPCS 16.6 requires a stated discipline, and the text states one that its own operation does not follow.
- Correction: State the actual discipline: no path blocks while holding one rq lock waiting for a second; every secondary rq acquisition is a trylock that aborts the operation on failure, which is deadlock-free by construction. Rewrite invariant 3 accordingly and delete the ascending-order wording for the pull path.

### R1-R1-14: The TLB shootdown protocol is internally inconsistent and its acknowledgment rules are missing

- ID: R1-R1-14
- Severity: Medium
- Target: 15-virtual-memory (Algorithm, unmap and mprotect steps 1 to 4)
- Requirement: internal consistency; THPCS 16.7
- Evidence: Step 1: "queue the page on this CPU's local invalidation list". Step 3: "send one reschedule-shootdown IPI carrying the batch; each target CPU drains its own pending list at the IPI" (the targets' lists were never populated; the batch travels in the IPI). Step 4: "unmap and mprotect return only after every target CPU has acknowledged invalidation", but the acknowledgment mechanism and whether the AS lock is held while waiting are unspecified.
- Impact: Steps 1 and 3 disagree about where the invalidation work lives, so the protocol cannot be implemented as described. If the AS lock is held while the initiator waits for remote acknowledgments, a target whose IPI handler needs the AS lock deadlocks; THPCS 16.7 requires the design to prove lock-held waits safe. For large ranges (PC-15-2 budgets a 1 GiB unmap, 262144 pages), neither an IPI-carried batch nor per-page invlpg is viable and no full-AS flush path or threshold is defined.
- Correction: Rewrite the protocol: the initiator builds a shared reference-counted batch descriptor (virtual range plus a full-AS flag), clears PTEs under the AS lock, drops the AS lock, then sends the IPI to each CPU in AS.cpus; each target applies the batch and acknowledges through a per-batch atomic counter; the initiator waits without holding the AS lock; batches above a threshold (for example 64 pages) switch to a single PCID flush. Define the IPI vector, payload, and acknowledgment API.

### R1-R1-15: Timer migration overflow, TimerId, and OnIdle semantics are undefined

- ID: R1-R1-15
- Severity: Medium
- Target: 40-interrupt-time (Formal Definitions; Algorithm; Integration Points)
- Requirement: internal consistency; THPCS 9.3, 17.6
- Evidence: "A CPU going idle with a non-empty heap migrates all events to a housekeeping CPU in one bulk operation (bounded by the 4096 cap; overflow returns `KErr::Busy` to the enqueuer and is not retried implicitly)." The migration is initiated by the idle-entering CPU itself, so the enqueuer is the migrating CPU and the fate of events that do not fit is undefined. `timer_arm` returns `Result<TimerId, KErr>` and `timer_cancel` takes a `TimerId`, but `TimerEvent` has no id field and TimerId is defined nowhere. The kind `OnIdle` is never specified, and `TimerEvent.target: TaskId` cannot represent non-task timers such as the TCP retransmission timers that doc 52 places on the flow CPU's heap.
- Impact: On migration failure the design does not say whether the idle CPU keeps its events and arms its local LAPIC (correct) or idles without them (missed deadlines, hung waits, lost wakeups). Cancellation cannot be implemented because events carry no identity. The heap's clients in doc 52 have no representable event.
- Correction: Prefer the simpler and faster design: an idle-entering CPU keeps its own heap and arms its LAPIC deadline to the earliest event; in R1 idle is shallow (no power management) so the local timer runs and migration to the housekeeping CPU is unnecessary, removing the overflow path and the CPU 0 concentration. Additionally: add an id field to TimerEvent, define TimerId, define OnIdle (fire at the next idle entry), and generalize target to an enum covering task, flow, and kernel timers.

### R1-R1-16: The vector range and per-vector LAPIC masking statements are technically wrong

- ID: R1-R1-16
- Severity: Medium
- Target: 40-interrupt-time (Formal Definitions; Algorithm item 1)
- Requirement: THPCS 21.2 (correct ISA legality for the x86-64 profile)
- Evidence: "IrqVector = u8 // x2APIC ID space, 16..=254 usable". Entry item 1: "disables further nesting for this vector by masking it in the LAPIC."
- Impact: Vectors 16 through 31 are architecturally reserved for CPU exceptions, so allocating MSI-X vectors from that range collides with exception delivery. The local APIC has no per-vector mask for MSI-delivered interrupts; masking is possible only by priority class (TPR) or at the source in the device's MSI-X table, so the entry protocol as written programs a nonexistent register. For edge-triggered MSI, same-vector re-entry on the same CPU is already prevented by in-service semantics, making the masking both impossible and unnecessary.
- Correction: Change the usable range to 32..=254 (255 is also usable if desired) and correct the terminology to vector space. Replace the masking sentence with: same-vector nesting is prevented by local APIC in-service blocking; source masking, when needed, uses the device's MSI-X per-vector mask bit; higher-priority vectors may still nest, handled by the interrupt stack switch at nesting depth 0.

### R1-R1-17: The Fair slice guarantee contradicts the wake preemption rule

- ID: R1-R1-17
- Severity: Medium
- Target: 20-scheduler (Invariant 4; Wake path step 3)
- Requirement: internal consistency
- Evidence: Invariant 4: "Every Fair task's granted turn is at least `slice` unless it blocks, yields, or is preempted by an RT task." Wake step 3: "if the woken task outranks the running task by class or by `vd`, preempt at the next safe point."
- Impact: A woken Fair task with an earlier vd preempts a running Fair task mid-slice, which the invariant's exception list does not permit. The invariant is false under the design's own preemption rule and cannot be enforced by any assertion, because the violating event is normal operation.
- Correction: Reword invariant 4 to match EEVDF: the running Fair task holds the CPU for at least slice unless it blocks, yields, or is preempted by an RT task or by a Fair task with a strictly earlier virtual deadline; or replace it with the actual EEVDF service guarantee in terms of lag bounds.

### R1-R1-18: The PCID space has no reclamation path

- ID: R1-R1-18
- Severity: Medium
- Target: 15-virtual-memory (Formal Definitions, AddressSpace.pcid)
- Requirement: THPCS 9.3 (capacity exhaustion behavior)
- Evidence: "pcid: u16, // 12-bit ASID, allocated at creation". No document defines release, recycling, or exhaustion behavior for the 4096-entry PCID space.
- Impact: Every process spawn creates an address space and consumes a PCID. After 4096 creations in a boot session, allocation fails or wraps. Wrapping without flushing the previous owner's translations makes one PCID alias two address spaces in the TLB, a correctness and security failure; failing without recycling makes process spawn impossible system-wide.
- Correction: Define the PCID lifecycle: freed at address-space teardown only after a flush of that PCID on every CPU in AS.cpus, integrated with the shootdown path; plus lazy reclaim on exhaustion (steal the least-recently-used PCID, mark its address space for a full flush on next switch, reassign). State the exhaustion behavior per THPCS 9.3.

### R1-R1-19: Load balancing lacks its trigger condition and load metric

- ID: R1-R1-19
- Severity: Medium
- Target: 20-scheduler (Algorithm, Balancing)
- Requirement: THPCS 2.4; implementation-blocking gap
- Evidence: "Balancing: on `schedule()` finding an empty local queue, and on a decaying periodic tick for busy CPUs (period 64 ms at full imbalance, backing off to 512 ms at equilibrium). Pull from the busiest queue found in the topology order Smt, Llc, Package, Numa, migrating at most one task per attempt with the migrating task's cache affinity preserved when the source domain equals the destination domain."
- Impact: The imbalance metric behind "at full imbalance" and "at equilibrium", the threshold that authorizes a pull, and whether the busiest queue excludes the local queue are all unstated. A busy CPU that pulls from a less loaded queue increases imbalance, and nothing in the text prevents it. The cache affinity clause is vacuous when source and destination domains are equal and undefined otherwise.
- Correction: Define load as the weighted runnable sum (RunQueue.load) with a per-topology-level threshold; pull only when the busiest queue excluding the local queue exceeds local load by the threshold at that level; state that intra-LLC migration preserves cache affinity and cross-LLC migration accepts the cost; keep the one-task-per-attempt bound.

### R1-R1-20: The parked-task address space stability claim in doc 30 is false

- ID: R1-R1-20
- Severity: Medium
- Target: 30-syscall-abi (Algorithm step 4); 60-ipc-sync (grant_revoke)
- Requirement: internal consistency
- Evidence: 30: "a park can be long; the address space does not change under the task, but grants may have been revoked, so post-park revalidation is mandatory". 60: revocation "waits for per-CPU quiescence (each CPU declares quiescent when it passes a safe point or schedules)" and "revocation removes the mapping before the frames lose their reference"; a parked task is quiescent, so revocation proceeds while it is parked.
- Impact: Grant mappings live in the target's address space; removing them changes the address space under the parked task. The sentence is internally contradictory and false. An implementer following it would treat non-grant user pointers as stable across parks, which is the same class of hazard the revalidation rule exists to prevent.
- Correction: Reword: "a park can be long; the task's address space can change under it through grant revocation while it is parked, so all user pointers are revalidated after any park". Keep the mandatory revalidation as stated.

### R1-R1-21: Handle table lookup claims reader-epoch operation but takes the table lock

- ID: R1-R1-21
- Severity: Low
- Target: 25-process (Formal Definitions, HandleTable; Algorithm, handle lookup)
- Requirement: internal consistency; THPCS 16.10
- Evidence: Struct: "lock: RawSpin, // writers; readers use the epoch below". Algorithm: "Read the slot under the epoch counter; if `gen` matches and the slot is live, take a reference by incrementing the object's refcount under the table lock, then return." and "Lookup is bounded and non-blocking (THPCS 16.12)."
- Impact: Readers take the lock, contradicting the struct comment, and a spinlock-protected lookup is a blocking operation in the THPCS 16.10 classification, so "non-blocking" is the wrong claim; bounded waiting is the defensible one.
- Correction: Either make the refcount increment lock-free (atomic increment plus a generation recheck to close the revocation race) or correct the comment and the claim. Filed as a cross-domain observation for R2.

### R1-R1-22: The IPI boundary signatures are missing from doc 40

- ID: R1-R1-22
- Severity: Low
- Target: 40-interrupt-time (Integration Points); documentation standard section 3.6
- Requirement: doc standards section 3.6 (exact signatures at cross-module boundaries)
- Evidence: 40 declares "Depended on by: `20-scheduler.md` (preemption timer, reschedule IPIs), `50-io-completion.md` (device completions), `15-virtual-memory.md` (shootdown IPIs)" but the signature list contains only irq_register, timer_arm, timer_cancel, clock_read, and defer.
- Impact: The reschedule and shootdown IPI operations (vector allocation, target selection, payload capacity for shootdown batches, send and acknowledgment semantics) have no declared boundary, so the wake path in doc 20 and the shootdown protocol in doc 15 have no contract to implement against.
- Correction: Add the signatures, for example `fn ipi_resched(cpu: CpuId) -> Result<(), KErr>` and `fn ipi_shootdown(cpus: CpuBitmap, batch: &BatchDesc) -> Result<AckState, KErr>`, and document vector allocation and payload limits.

## Reviewer R2: Memory and Allocation

### R1-R2-1: Anonymous frames are promised zero-filled by the allocator path, but the allocator has no zero-fill step

- ID: R1-R2-1
- Severity: Critical
- Target: doc/10-frame-allocator.md (Algorithm); doc/15-virtual-memory.md (Algorithm, fault step 2)
- Requirement: THPCS 34.4 (uninitialized reads); internal consistency between 10 and 15
- Evidence: 15 states: "`Anon` maps a zeroed frame on first touch (frame contents are zero-filled by the allocator path before the PTE is installed)". The alloc algorithm in 10 (magazine pop, refill, buddy split, "Mark the returned frame `Owned`, set `refc = 0`") contains no fill operation anywhere, and the Known Limitations of 10 say nothing about clearing. A frame popped from a magazine is a recycled frame with the previous owner's contents.
- Impact: If implemented per 10, the first touch of an anonymous page exposes the prior owner's data across processes, an information disclosure that breaks the isolation claim. The claim is also internally inconsistent: PC-10-1 (order-0 alloc p50 < 50 ns) cannot hold if a 4 KiB fill were part of the alloc path, so the two documents cannot both be satisfied as written.
- Correction: Remove the allocator-path attribution. Specify that 15's fault handler fills the frame (full-page write) before the PTE release store, on the same ordering chain as the PTE publication. Keep 10 fill-free and PC-10-1 unchanged; account for the fill cost inside PC-15-1 (p50 < 2 us already admits a 4 KiB fill). State that a frame is never exposed to a new owner through any path (magazine, buddy, COW destination is a full-page copy) without either a full fill or a full-page copy. 25 already zero-fills BSS at load, so the pattern exists; 15 must do the same for anonymous faults.

### R1-R2-2: Buddy coalescing has no domain-bounds or alignment requirement and is unsound on realistic memory maps

- ID: R1-R2-2
- Severity: Critical
- Target: doc/10-frame-allocator.md (Algorithm, free step 3; Formal Definitions, Domain)
- Requirement: THPCS 9.6; internal consistency (invariant 2 vs the XOR rule)
- Evidence: free step 3: "a buddy is the free block of identical order with XOR of the block address by `(1 << order) << 12` bits; coalesce while the buddy is free and order < 10". The XOR is computed on absolute frame numbers. `Domain = { base, count }` carries no alignment requirement, and 70 builds domains from UEFI free conventional regions, which are arbitrary 4 KiB-granular ranges. Invariant 2 says merging happens "within a domain", but nothing checks that the computed buddy lies inside the domain.
- Impact: With an unaligned base or a count that is not a multiple of the block size, the XOR of a block near a domain edge yields a FrameId outside the domain. If that frame belongs to an adjacent domain and is Free, the coalesce path merges it into this domain's free list, putting one frame in two free lists, which later yields the same frame to two owners. If it lands in a hole, order growth stops silently. The buddy cannot be implemented correctly from the current text.
- Correction: State the construction requirement: each buddy-managed span must be 4 MiB aligned and a multiple of 1024 frames; at handoff, split every UEFI region into a 4 MiB-aligned 2^k-sized core per domain plus edge remainders that are managed by a separate per-domain order-0 pool and never coalesced. Add the explicit in-domain check to the coalesce step (buddy must satisfy base <= buddy < base+count and FrameMeta[buddy].domain == this domain; otherwise do not coalesce). Verify with the CEP-SMT-01 BOUNDS profile.

### R1-R2-3: FrameMeta state and refc atomicity are unspecified, and the design carries two inconsistent refcount declarations

- ID: R1-R2-3
- Severity: Critical
- Target: doc/10-frame-allocator.md (Formal Definitions, Algorithm, boundary signatures); doc/15-virtual-memory.md (Formal Definitions, SharedFrame)
- Requirement: THPCS 16.2 (data races prohibited); THPCS 16.3 (atomic ordering); THPCS 9.6 (double-free prevention)
- Evidence: 10 declares `refc: u32` (non-atomic) inside FrameMeta with the comment "shared owners, 0 for exclusive; see SharedFrame". 15 declares `SharedFrame = { frame, refc: AtomicU32 }` "mediated by 10-frame-allocator retain/drop_ref". Two documents declare two different counters for the same references with no rule relating them. The free guard, "If `state != Owned` or `order != meta.order`, return `Err(KErr::Invalid)`", and the refc decrement are check-then-act sequences with no lock on the magazine path and no atomic transition specified. 10's invariant 3 further compares counters "at every quiescent point" without defining quiescence.
- Impact: Concurrent retain (another CPU, fault or pin path) racing with free (this CPU, magazine insert without the domain lock) is a data race on shared metadata, which THPCS 16.2 prohibits. The double-free guard only catches sequential double frees; two concurrent frees of the same exclusive frame both read state Owned and both insert into their own magazines, so the frame is handed out twice. No ordering is specified for the "metadata write before the pointer is returned" claim.
- Correction: Define exactly one refcount, in FrameMeta, declared atomic (AtomicU32) with a per-operation ordering table: retain is a fetch_add with the state check Acquire; drop_ref is fetch_sub and the CPU that observes the zero performs the release under the domain lock; the free guard becomes a compare-and-swap from Owned to a transient reclaim state so concurrent duplicate frees fail atomically. Delete SharedFrame's separate counter or redefine SharedFrame as a typed handle whose operations are the allocator calls. Add the state-machine transition table (Free to Magazine under the domain lock at refill, Magazine to Owned on pop with preemption disabled, Owned to Magazine or Free in free) with the ordering for each. Cover the transition protocol with the CEP-SMT-01 OWNERSHIP profile.

### R1-R2-4: The concurrent copy-on-write write fault on one address has no specified resolution

- ID: R1-R2-4
- Severity: Critical
- Target: doc/15-virtual-memory.md (Algorithm, fault steps 3 and 4; Invariants 3 and 4)
- Requirement: THPCS 16.4; THPCS 16.11 (linearization point)
- Evidence: Fault step 3: "For a write fault on a `refc > 0` frame (COW): copy the 4 KiB frame, drop the shared reference, install the private copy." Step 4: "Install the PTE with a release store so a concurrently faulting CPU on another core observes the mapping only when complete". `handle_fault` takes `&AddressSpace` with no serialization of resolution; invariant 4 puts only region tree mutations under the AS lock. Nothing specifies what happens when two CPUs in the same address space fault the same vaddr simultaneously.
- Impact: Both CPUs read the PTE as not present, both allocate a private copy, both drop the shared reference, and both install. The second install overwrites the first. The losing CPU has allocated a frame it no longer needs (leak, since nothing frees it) and has dropped a shared reference for a mapping that the winner replaced, so the reference accounting no longer matches the live PTEs. The release store publishes completed mappings but does not resolve the lost race.
- Correction: Specify the race resolution. Either serialize fault resolution per address space under the AS lock, or make installation atomic and re-checking: after the copy, the fault handler re-reads the PTE and installs with a locked compare-and-swap; if the PTE is present on re-check, the handler discards its private copy (frees it) and skips the shared-reference drop, then retries the instruction. State the linearization point (the successful PTE installation) per THPCS 16.11, and the ordering of the "retained first" source pin relative to the copy.

### R1-R2-5: The TLB shootdown mechanism is internally contradictory and the AS.cpus protocol is not synchronized

- ID: R1-R2-5
- Severity: Critical
- Target: doc/15-virtual-memory.md (Algorithm, unmap/mprotect steps 1 to 5; Invariants 5 and 6); doc/20-scheduler.md (context switch); doc/40-interrupt-time.md (IPI)
- Requirement: THPCS 11.3; THPCS 16.5
- Evidence: Step 1 queues pages "on this CPU's local invalidation list", but step 3 says "each target CPU drains its own pending list at the IPI": the targets have no list, the pages are on the initiator's list, and the IPI cannot carry a 256k-entry batch. Invariant 6: "`AS.cpus` is updated on every context switch that installs the AS; it is a superset of CPUs holding stale translations, never a subset", but `cpus: Bitmap` is not declared atomic, no ordering is given between a context switch setting a bit and an initiator reading the bitmap, and 20's context switch step 3 ("switch CR3 only when AS differs") performs no bitmap update at all. 40 defines no shootdown IPI kind. No text says whether the AS lock is held across the acknowledgement wait, and no INVPCID or cross-PCID invalidation method is named.
- Impact: A CPU that installs the address space concurrently with an unmap in progress can be absent from the initiator's bitmap snapshot, receive no IPI, and retain a stale translation after unmap returns. The design then drops the frame reference after the acknowledgements it did receive, the frame is freed and reallocated, and the missed CPU reads and writes the new owner's frame through the stale translation. The POSIX-style visibility promise (invariant 5) and THPCS 11.3 are not established by the specified mechanism.
- Correction: Rewrite the protocol. The initiator allocates a shootdown record carrying the address range; the IPI carries a pointer to it. Targets invalidate with INVPCID by PCID (the translations being invalidated belong to a PCID that is not the target's current one), or perform a full flush for batches above a measured threshold. Declare AS.cpus as an atomic bitmap; the context switch sets the incoming AS bit before returning to user mode, and the initiator closes the install race either by re-reading the bitmap after sending IPIs and repeating for newly appeared bits, or by having the installing CPU check a per-AS flush-pending flag before user return and flush if set. Amend 20 to perform the bitmap update, and add the shootdown IPI to 40. Specify that the AS lock is not held during the acknowledgement wait, with a documented bound on the wait and a full-flush fallback.

### R1-R2-6: mprotect and mmap widening is not clamped to the backing right

- ID: R1-R2-6
- Severity: Critical
- Target: doc/15-virtual-memory.md (Algorithm, mprotect; Formal Definitions, RegionKind); doc/60-ipc-sync.md (grants); doc/55-filesystem.md (file handles)
- Requirement: THPCS 34.8; internal consistency with 60 invariant 3
- Evidence: `mprotect(as, range, p: Perm)` accepts an arbitrary Perm. 60 invariant 3 bounds a grant's perm only "at grant time". 55's file handles carry read and write rights, but `RegionKind::File(FileId, off)` records no right and no maximum perm. 15's invariant 2 checks only the w and x pair. Nothing in 15, 30, or 55 states that a mapping's perm is intersected with the grant perm or the file write right.
- Impact: A process can map a read-only grant or a file opened read-only, then call mprotect to add w and write the granter's frames or the page cache frames of a file it cannot write. This is a privilege escalation through the mapping interface that breaks the handle rights model and the grant isolation claim.
- Correction: Store the maximum perm in the region record at map time: grant perm for Shared, file-handle write right for File, read and write for Anon, the driver-declared perm for Device. mprotect and the initial mmap intersect the requested perm with this maximum and reject a wider request with KErr::Perm. State the rule in 15 and the validation in 30's handler contracts.

### R1-R2-7: Frame ownership at unmap is unspecified per region kind, so file and grant mappings double-drop or leak

- ID: R1-R2-7
- Severity: Critical
- Target: doc/15-virtual-memory.md (fault step 2; Invariant 3); doc/55-filesystem.md (page cache); doc/60-ipc-sync.md (grants); doc/25-process.md (teardown)
- Requirement: THPCS 11.4; internal consistency
- Evidence: 25 teardown says "unmap the AS (which drops frame references)" uniformly. 15 invariant 3 says "Every present PTE points to a frame that the owner (anon set, page cache, or grant table) still holds a reference for", which implies the mapping itself holds no separate reference, but nothing states who retains at fault time for a File page, who drops at unmap, or what the page cache holds. 60's revoke text says "revocation removes the mapping" (singular) and "drops the granter's references", with nothing about a granter exiting while grants are outstanding, and nothing about a target that mapped one grant at two vaddrs.
- Impact: If unmap drops a reference for a file page, it drops the page cache's own reference, freeing a frame still on the cache list, a use-after-free that corrupts the allocator state when the cache later evicts it. If unmap drops a reference for a grant mapping, it frees the granter's frames while the grant and the granter still use them. If unmap never drops for these kinds, a file page can never be reclaimed while mapped with no rule saying so, and a granter that exits without revoking leaks its granted frames permanently.
- Correction: Define the reference ownership per kind. Anon: the mapping retains one refc at fault, unmap drops it. File: the mapping retains one refc at fault, unmap drops it; the page cache holds its own reference until eviction; eviction removes the frame from the cache list and drops the cache reference, and a frame with live mapping references stays allocated until they drain. Grant: the mapping holds no reference; the grant object holds it; unmap removes PTEs only; grant_revoke removes all target mappings (plural, fix 60), waits for quiescence, then drops. Add to 25's teardown: a process must revoke grants it created before unmapping its address space, in the fixed order.

### R1-R2-8: There is no private file-mapping mode and image data sections are shared through the page cache

- ID: R1-R2-8
- Severity: Critical
- Target: doc/15-virtual-memory.md (Formal Definitions, RegionKind); doc/25-process.md (spawn step 3); doc/55-filesystem.md (page cache, writeback)
- Requirement: THPCS 34.4; internal consistency
- Evidence: `RegionKind = enum { Anon, File(FileId, off), Shared(GrantId), Device(PciAddr), Kernel }` has no private or shared flag for file regions. 25 spawn step 3: "Map sections with their declared perms (exec sections mapped RX, data RW); zero-fill BSS", mapping data sections directly from the image file. 55 writeback flushes dirty page cache frames to the device.
- Impact: All processes running the same image share the page cache frames of its writable data sections: the second process sees the first process's runtime values, and writeback writes those values into the executable image file on disk, corrupting it and failing later signature verification. Process isolation via the image loader is broken for data sections. The same absence prevents any private file mapping for user files.
- Correction: Add a private flag to file regions. The loader maps data sections private: PTEs are installed read-only regardless of the declared perm, and the existing COW path (write fault on a refc > 0 frame; the page cache's own reference keeps refc above zero) produces the private copy on first write. Alternatively copy data sections into anonymous frames at load. State the MAP_SHARED-like behavior for writable file mappings if R1 keeps any, and declare that exec sections remain file-backed read-only.

### R1-R2-9: Ring state published in user-writable double-mapped pages is treated as an invariant instead of validated input

- ID: R1-R2-9
- Severity: Critical
- Target: doc/50-io-completion.md (Formal Definitions, RingHalf and IoRing; Algorithm, io_submit; Invariants 1 and 2)
- Requirement: THPCS 34.3
- Evidence: The alias contract: "both mappings are RW never X". RingHalf's head and tail are AtomicU32 fields living in the double-mapped frames, and the kernel both reads and writes them there (io_submit step 2 advances the SQ head with a release store; the completion path publishes the CQ tail). Invariants 1 and 2 assert "Ring indices are monotonic; the difference between tail and head never exceeds capacity" and "A slot is reused only after the consumer published its head", but io_submit step 1 validates SQE entries only; no step validates the user-published indices (sq.tail, cq.head) that the kernel reads.
- Impact: User mode can write any value into the indices: a non-monotonic tail resubmits consumed slots, a fabricated tail difference makes the kernel process stale or uninitialized ring memory as SQEs, and a tampered cq.head makes the kernel overwrite unconsumed completions. The design states kernel guarantees over attacker-writable memory.
- Correction: Specify the trust split: the kernel keeps authoritative private copies of the indices; every read of a user-published index is validated against the private copy (monotonic non-decreasing, difference bounded by capacity, masked at use) and a violation returns KErr::Invalid or is clamped with a logged counter. State which fields are kernel-written only and that user tampering with kernel-written fields is either harmless to the kernel or detected. Add the validation step to io_submit's algorithm and cover it with the CEP-SMT-01 BOUNDS profile.

### R1-R2-10: Image verification is not bound to the mapping lifetime

- ID: R1-R2-10
- Severity: High
- Target: doc/25-process.md (spawn step 1; Invariant 4); doc/55-filesystem.md (page cache)
- Requirement: THPCS 34.4; internal consistency (25 invariant 4)
- Evidence: 25 invariant 4: "Every executable section of every mapping chain traces to a verified signature record; unsigned code never executes". Verification runs once at spawn over the file bytes through the page cache. The mapped exec pages are file-backed through the page cache with no pin, no per-page digest re-check at fault, and (once any reclamation exists, see R1-R2-15) no protection against a refill reading different bytes from the device.
- Impact: If a page cache frame backing an exec section is ever evicted and refilled, the refill reads current on-disk content, which need not match the digest verified at load. The claim that no unsigned code executes does not hold for the lifetime of the mapping. The gap becomes live the moment page cache reclamation is added.
- Correction: Bind verification to the mapping lifetime: at spawn, retain (pin) the image's page cache frames for the process's lifetime, counted against its frame quota and dropped at teardown; or copy exec and data sections into private anonymous frames at load after verification. State the choice and its quota accounting in 25.

### R1-R2-11: PCID lifecycle is unspecified: reclamation, reuse safety, and exhaustion

- ID: R1-R2-11
- Severity: High
- Target: doc/15-virtual-memory.md (Formal Definitions, AddressSpace; Known Limitations; Invariant 6)
- Requirement: THPCS 11.3; internal consistency
- Evidence: "pcid: u16, // 12-bit ASID, allocated at creation". No text frees a PCID, states when it may be reused, or defines behavior when the 4096 ASID space is exhausted.
- Impact: If a destroyed address space's PCID is handed to a new address space while any CPU still holds TLB entries tagged with that PCID, the new address space inherits the old translations, which is cross-process memory corruption. Without an exhaustion policy, address space creation fails nondeterministically on long-running multi-user systems.
- Correction: Free the PCID at teardown only after the teardown shootdown completes across every CPU in AS.cpus (INVPCID by PCID or a full flush). Define the exhaustion policy: either fail AS creation with KErr::NoMem, or recycle the least recently used PCID after a global invalidation of that PCID, with the cost registered as a contract row. State the choice in 15.

### R1-R2-12: PCID and INVPCID are not in the declared ISA baseline and no fallback exists

- ID: R1-R2-12
- Severity: High
- Target: doc/00-architecture.md (target matrix); doc/15-virtual-memory.md (context switch); doc/80-security.md (hardening item 1)
- Requirement: THPCS 21.3; internal consistency
- Evidence: The target matrix declares baseline x86-64-v2 with extensions "AVX2, BMI2 (runtime dispatch)". x86-64-v2 does not guarantee PCID or INVPCID. 15 and 20 unconditionally use PCID ("load CR3 with the PCID", "PCID reuse"), and the shootdown correction in R1-R2-5 requires INVPCID for cross-PCID invalidation. 80's mandatory boot-refusal list contains only SMEP and SMAP.
- Impact: On a v2-conformant processor without PCID, the design as written executes a code path requiring an unsupported extension, which THPCS 21.3 forbids. Either the boot must refuse, which the refusal list does not say, or the design needs a no-PCID path it does not have.
- Correction: Add PCID and INVPCID to the mandatory feature set in 80's refusal list and the target matrix, which is the recommended option since the project selects its own hardware, and note the requirement in 00's matrix. Alternatively specify the fallback: full TLB flush on every address space switch and always-broadcast shootdowns, with the performance consequence registered in 90.

### R1-R2-13: The huge-page lifecycle is underspecified end to end

- ID: R1-R2-13
- Severity: High
- Target: doc/15-virtual-memory.md (Formal Definitions, Region.huge; Algorithm, fault path; Known Limitations)
- Requirement: THPCS 11.6; internal consistency
- Evidence: The fault path only describes 4 KiB resolution ("Anon maps a zeroed frame"; COW "copy the 4 KiB frame"). The Known Limitations say "R1 uses 4 KiB and 2 MiB pages only" and that mprotect splitting is implemented, but no text specifies how a huge region obtains order-9 backing on first touch, how a write fault on a huge COW mapping is resolved (copy 4 KiB of a 2 MiB frame is not a coherent operation), or how a DMA pin retains a 4 KiB FrameId inside an order-9 block whose FrameMeta exists only for the head frame. No working-set or TLB measurement justifies huge-page use, and the register has no row for it.
- Impact: The claim that R1 supports 2 MiB pages is not defensible: the fault, COW, and pin paths cannot be implemented from the current text, and THPCS 11.6's justification obligation is unmet.
- Correction: Specify the huge fault path (on first touch of a huge anonymous region, allocate order 9, fill 2 MiB, install the 2 MiB PTE; or demote to 4 KiB and never promote in R1, which is the simpler choice). COW on a huge mapping splits the range to 4 KiB first using the existing mprotect split, then resolves per page. Pinning within a huge mapping either maintains FrameMeta entries for all 512 sub-frames of an owned block or splits the mapping before pinning. Add the THPCS 11.6 measurement obligation (TLB miss counts with and without huge pages on the declared workload) as a register row before huge pages are enabled by default.

### R1-R2-14: DMA pin teardown ordering omits the IOMMU unmap, and device failure paths are undefined

- ID: R1-R2-14
- Severity: High
- Target: doc/50-io-completion.md (Algorithm, completion path; Invariant 4; IOMMU paragraph)
- Requirement: THPCS 14.2; THPCS 14.4; THPCS 14.6
- Evidence: Invariant 4: "pins drop after completion acknowledgement, never before". The IOMMU paragraph builds DmaRegion mappings from pinned frames and claims "devices cannot address any other memory", but no step anywhere unmaps a DmaRegion, and nothing defines the behavior when a process with in-flight requests is torn down or when a device never completes a request. THPCS 14.4 requires identifying whether the DMA path is coherent; 50 does not state it.
- Impact: If the pin drops while the IOMMU still maps the frame's addresses, the device can reach a freed and reallocated frame after refc reaches zero, so the invariant's own words ("for the entire duration the device can address it") are violated and the isolation claim of the per-device domain is lost. A killed process's in-flight pins are unreclaimable by the OOM path in 80, and a hung device pins frames indefinitely.
- Correction: Specify the teardown sequence: device completion acknowledgement (acquire), IOMMU unmap of the request's mappings, IOTLB invalidation and its completion, then pin drop. State the DmaRegion granularity (per-request map and unmap, or an amortized per-device IOVA arena removed at ring teardown). For teardown of a process with in-flight I/O: cancel, wait for completions, and on timeout perform the device reset path per THPCS 14.6 before unmapping. State that R1 x86-64 DMA paths are cache coherent and that the AArch64 port must define its cache maintenance.

### R1-R2-15: Memory pressure has no reclamation stage; the page cache is unclaimable before the OOM kill

- ID: R1-R2-15
- Severity: High
- Target: doc/80-security.md (OOM policy); doc/55-filesystem.md (page cache); doc/15-virtual-memory.md (Known Limitations)
- Requirement: THPCS 11.7
- Evidence: 80: "when global free memory falls below the 64 MiB reserve, the kernel kills the process with the largest `quota` overshoot ratio, records an audit event, and reclaims". 55's page cache has no eviction policy, no limit, and no reclamation path. 15 declares no swap and defers pressure to the OOM policy. 00's coverage table claims product inventory section 4 (which includes working-set management and memory pressure response) as designed.
- Impact: Clean page cache frames, the dominant reclaimable resource, can never be reclaimed, so the kernel kills processes while reclaimable memory sits in the cache. Under any sustained I/O load the cache grows until the reserve is hit. The THPCS 11.7 reclamation priorities requirement is not satisfied, and the coverage table entry for section 4 is not defensible.
- Correction: Add reclamation stages before the kill: first drop clean page cache frames (no I/O, immediate, composability with R1-R2-7's reference rule: evict from the list, mappings keep the frames alive through their own references); second, writeback dirty page cache within a bounded per-device budget; third, the existing OOM kill. Update 80, add the eviction policy to 55, and state that frames pinned for in-flight DMA are excluded from reclamation until the device completes.

### R1-R2-16: The kernel's access path to arbitrary physical frames is unspecified

- ID: R1-R2-16
- Severity: Medium
- Target: doc/15-virtual-memory.md (memory layout); doc/70-boot.md (step 2); doc/10-frame-allocator.md (FrameMeta placement)
- Requirement: THPCS 11.1; internal consistency
- Evidence: 70 maps only "an identity mapping plus a higher-half mapping for the kernel image". 15 says "The kernel is globally mapped in every PML4 (higher half)" without saying whether the higher half contains a direct map of all physical memory. Meanwhile the kernel must touch FrameMeta, page tables, page cache frames (55's copies), COW source and destination frames, and network receive frames in place (52), none of which has a stated mapping.
- Impact: Every memory component assumes the kernel can address any frame it owns, but the layout that provides this is absent, so implementers must invent it, and the invented aliasing interacts with the aliasing policy and W^X without a contract.
- Correction: Declare a higher-half direct map of all physical memory up to MAX_PHYS, created at KernelInit after the frame allocator handoff: RW, NX, kernel-only, present in every PML4. Register it in the unsafe operation register with the contract that no user PTE ever points into it and that COW fills and copies go through it. Note its interaction with invariant 2 of 15 (the map is never executable).

### R1-R2-17: Page-table frame lifecycle is unspecified

- ID: R1-R2-17
- Severity: Medium
- Target: doc/15-virtual-memory.md (Algorithm, map and unmap; Integration Points)
- Requirement: THPCS 11.4
- Evidence: map installs PTEs and unmap clears them, but no text allocates or frees intermediate page-table frames (PT, PD, PDPT): not at map time, not on unmap of a range whose tables become empty, not at teardown.
- Impact: If empty tables are never freed on unmap, memory leaks proportionally to mapping churn within a live address space. If they are freed naively, a CPU whose walk reaches a freed and reallocated table can read foreign PTEs, since the walk reads table memory, not cached translations.
- Correction: Specify the policy. The simplest sound choice for R1: allocate tables at map, free the whole tree at AS teardown only, never on partial unmap; no mid-life table freeing means no parent-entry clearing hazard. If partial freeing is wanted, require clearing the parent entry with a release store and completing the shootdown before the table frame is released. State which frames count against the process quota.

### R1-R2-18: Magazine specification defects: synchronization condition, state transition, and undefined flag

- ID: R1-R2-18
- Severity: Medium
- Target: doc/10-frame-allocator.md (Algorithm, alloc steps 1 and 3; Invariant 4; Formal Definitions)
- Requirement: THPCS 15.6; internal consistency
- Evidence: Alloc step 1 says the pop runs with "interrupts disabled on this CPU only" while invariant 4 says "Access requires preemption disabled on that CPU": two different conditions for the same operation. Step 3 (buddy path) says "Mark the returned frame `Owned`, set `refc = 0` ... before the pointer is returned" but step 1 (magazine pop) specifies no Owned transition, so a frame returned from the magazine keeps state Magazine and the free guard then rejects it forever. The Domain comment says "per-CPU single-frame cache, capacity 32" while PerCpuMag holds 32 frames. `AllocFlags.dma` is defined nowhere. Where `live` is updated on the lock-free fast path, and how the FrameMeta array is initialized at handoff, are unstated.
- Impact: The state machine cannot be implemented consistently from the text; a literal reading of step 1 produces frames that can never be freed.
- Correction: Pick one condition, preemption disabled (matching invariant 4, THPCS 15.6, and the fact that ISR and deferred contexts never allocate), and state that ISRs do not allocate. State that the magazine pop performs the same Owned transition and refc=0 write as the buddy path before returning. Fix the comment to "per-CPU frame cache, capacity 32". Define the dma flag or remove it. State that live is updated with an atomic increment outside the domain lock on the fast path, and that the handoff initializes FrameMeta (Free for handed-over spans, Boot for retained) before the allocator is published.

### R1-R2-19: CEP-SMT-01 coverage for the allocator is incomplete and the accounting invariant is unfalsifiable

- ID: R1-R2-19
- Severity: Medium
- Target: doc/10-frame-allocator.md (Invariants 3 and 5; Algorithm step 4)
- Requirement: CEP-SMT-01 sections 2, 4, and 5
- Evidence: 10 cites only PROFILE:TRANSACTIONALITY and PROFILE:ACCOUNTING. CEP-SMT-01 section 4 also defines OWNERSHIP (duplicate allocation, double free, freeing unallocated resources, overlapping reservations), BOUNDS, and ARITHMETIC, and section 5's allocator example requires separate properties for allocation uniqueness and exhaustion; none are listed. Invariant 3 compares counters "at every quiescent point" with quiescence undefined, and the identity omits magazine populations: up to 8 domains times 64 CPUs times 32 frames, about 64 MiB, is in neither the free lists nor the owned count.
- Impact: The verification plan does not cover the allocator's core safety properties, and the accounting property cannot be checked because no observation point is defined and the magazine population is excluded from the identity.
- Correction: Extend the plan with OWNERSHIP (no duplicate allocation, no double free, no freeing of unallocated frames), BOUNDS (buddy index inside the domain, list and magazine indexing), and ARITHMETIC (the XOR and shift computations, counter updates), plus the section 5 properties (allocation uniqueness, exhaustion). Define quiescence (for example: all CPUs of the domain at a safe point, or the domain lock held) and include magazine counts in the identity: total frames = free lists + magazines + owned. Assign target evidence classes in the qualification flow of 90.

### R1-R2-20: FrameMeta false sharing is uninvestigated

- ID: R1-R2-20
- Severity: Low
- Target: doc/10-frame-allocator.md (Formal Definitions, FrameMeta)
- Requirement: THPCS 12.2
- Evidence: FrameMeta is a global array indexed by FrameId with adjacent frames' metadata on shared cache lines. Alloc, free, and the lock-free magazine path write state and refc on every operation, including across domain boundaries in contiguous FrameId space. No investigation is recorded in 10 or in the register of 90.
- Impact: Cross-CPU cache line ping-pong on the metadata array in the allocation fast path; the magnitude is unknown because the measurement required by THPCS 12.2 was not performed.
- Correction: Record the investigation: measure contention on the metadata array, and if it is material, split hot fields (state, refc) from cold fields (order, domain) or accept the packed layout with the measurement recorded. The decision belongs in the qualification record, not in prose.

### R1-R2-21: Fragmentation measurement is undefined

- ID: R1-R2-21
- Severity: Low
- Target: doc/10-frame-allocator.md (Known Limitations; boundary signature stats)
- Requirement: THPCS 10.5
- Evidence: The Known Limitations state "No compaction or migration: long-lived systems can fragment" without defining how fragmentation is measured, and DomainStats fields are unspecified. THPCS 10.5 requires defining how fragmentation is measured and controlled.
- Impact: Fragmentation cannot be observed or reported, so the degradation declared in the limitations is invisible to operators and to the OOM policy's inputs.
- Correction: Define DomainStats: largest free block per order, free block count per order, and an external fragmentation ratio per domain, updated under the domain lock. Declare the R1 control policy explicitly: none, bounded by the 4 MiB maximum order and the absence of compaction.

## Reviewer R3: ABI, Assembly, and Target

### R1-R3-1: RetWord bit 63 tag collides with legitimate 64-bit values
- ID: R1-R3-1
- Severity: Critical
- Target: doc/30-syscall-abi.md, Formal Definitions (RetWord); doc/00-architecture.md (Handle); doc/25-process.md (HandleEntry.gen)
- Requirement: THPCS 20.2; THPCS 22.1; internal soundness
- Evidence: 30 declares `RetWord = u64 // bit 63 clear: value; bit 63 set: KErr code in bits 0..=15`. No document states that all successful return values are constrained below 2^63. `Handle = u64 // (index:u32, generation:u32)` with `gen: u32, // generation, monotonic per slot, starts at 1` and no cap or slot-retirement rule; a slot whose generation reaches 2^31 produces a handle with bit 63 set, which the ABI decodes as a KErr. `io_wait` returns `ReadySet`, whose representation is undefined anywhere in the design; if it is a bitmask over the wait set, the 64th entry sets bit 63 on first use. Bits 16..62 of the error word are unspecified (zero, subcode, or garbage is undefined), so user-mode decoding is not deterministic.
- Impact: A successful handle-issuing syscall is misread as an error by user mode once a slot generation crosses 2^31 (reachable through sustained handle churn on the order of days at the register's own PC-30-1 objective; immediate for any wait set of 64 or more rings if ReadySet is a mask). Additive future syscalls returning 64-bit masks have no representable channel. The syscall ABI is the stable boundary of the whole system; an encoding that silently converts valid results into errors is technically unsound.
- Correction: Declare the value space explicitly (all successful values are below 2^63) and enforce it: retire a handle slot when its generation would reach 2^31 (table exhaustion then returns `KErr::NoMem` with the existing declared behavior); specify ReadySet as at most a 63-bit mask and reject wait sets larger than 63 with `KErr::Invalid`; define bits 16..62 of the error word as zero or as a versioned subcode space. Alternatively, and better if the disposition prefers it: move the error tag to a second register (one additional store on the exit path, which does not threaten the PC-30-1 objective), which removes the constraint on the value space entirely.

### R1-R3-2: Syscall entry and exit path is not specified to implementable precision and contains a false mechanism claim
- ID: R1-R3-2
- Severity: Critical
- Target: doc/30-syscall-abi.md, Algorithm steps 1 and 5; doc/00-architecture.md target matrix ("SysV-like")
- Requirement: THPCS 22.1 (MUST identify caller-saved and callee-saved registers, stack alignment, unwind requirements); THPCS 15.7 (documented entry and exit contract per transition); THPCS 19.2
- Evidence: 30 states: "`syscall` instruction swaps to the per-CPU kernel stack via the MSR trampoline; `swapgs` sequence per the ABI; interrupts re-enabled after the entry sequence completes." The `syscall` instruction does not modify RSP; the stack switch must be performed by software in the entry stub reached through LSTAR, and there is no MSR mechanism that swaps stacks. Beyond that false sentence, the following are absent from every document: the preserved-register set across the user boundary (other than the argument list and rax); vector argument registers and vector state across the boundary; stack alignment at the boundary and after the stack switch; the FMASK value and the treatment of IF, DF, and AC (the SMAP interaction: with SMAP mandatory per 80, kernel access to user memory in `copy_in` requires a STAC/CLAC protocol or a kernel alias, and none is declared); the exact point and mechanism at which interrupts are re-enabled ("after the entry sequence completes" is undefined against steps 2 through 4); the swapgs ordering relative to the stack switch and the NMI-in-entry-window hazard (NMI is in use per 40, so the window is real); the protocol for more than six arguments; the sysret contract (RCX and R11 restoration, canonical RIP check before sysret, the #GP-in-ring-0 hazard); and unwind behavior for the boundary.
- Impact: The single most executed privileged transition in the system cannot be implemented from the specification. An implementer following the text literally would expect hardware to switch stacks. The interrupt-state and NMI windows are the classic sources of entry-path corruption; leaving them unspecified blocks implementation and review (THPCS 18.5, 50 inline assembly audit).
- Correction: Rewrite step 1 as a normative entry contract: the stub at LSTAR performs swapgs first, loads the per-CPU kernel stack pointer from the GS base, aligns RSP to 16 bytes, and publishes per-CPU current-task state before enabling interrupts (state the exact instruction boundary and the sti point); declare FMASK (including AC and DF), the preserved-register set (all GPRs except rax, rcx, r11; vector state per the volatile rules of the declared convention), the SMAP access protocol for copy_in and copy_out (STAC/CLAC bounds), the over-six-argument rule (reject with KErr::Invalid or read from the saved user RSP through the fault-safe accessor), the sysret restoration of RCX and R11 with a canonicality check on the restored RIP, the NMI-window rule (the NMI handler must tolerate either GS state, for example via an entry-depth flag), and the no-unwind-across-boundary panic policy.

### R1-R3-3: ABI page mixes mutable data with executable code on one RX page; the kernel write channel and the published vaddr are unspecified
- ID: R1-R3-3
- Severity: High
- Target: doc/30-syscall-abi.md, Formal Definitions (AbiPage) and Algorithm (ABI page publication); doc/40-interrupt-time.md (timekeeper publication); doc/80-security.md items 2 and 3
- Requirement: internal consistency; THPCS 11.2; THPCS 34.11
- Evidence: 30 declares `AbiPage = struct { ... } // read-only mapping at a fixed published vaddr, RX` containing `clock_mono`, `clock_real`, `tsc_hz`, `cpu_online` (mutable seqlock data rewritten every 1 ms by the timekeeper per 40: "publishes to the ABI page seqlocks with release stores") plus "code entry points for user-mode reads". Invariant 4: "The ABI page is never writable from user mode; its code is measured and signed at boot." A supervisor write to a read-only page faults, so the timekeeper must write through a kernel-side RW alias of the same frames; no document declares that alias or its permissions. The fixed vaddr value is not published in any document ("its vaddr is fixed and published in the ABI document", but 30 contains no number). The seqlock protocol is summarized as "user readers retry on sequence change" without the writer odd/even sequence or the reader re-check rule.
- Impact: As written, the page is not implementable (no write channel). If the natural kernel RW alias is added later without specification, the system holds a frame that is executable in user mode and writable in kernel mode through one alias, so a single stray write through the data alias corrupts executable code; the "measured and signed" claim holds only at boot and is stale within 1 ms for the data bytes on the same page. The unpublished vaddr blocks both user-mode toolchain work and the review of the ASLR exception.
- Correction: Split the ABI page into two pages: a data page (user mapping R, kernel RW alias, never executable; register the alias in the unsafe operation register with the same contract style as 50's ring double mapping) and a code page (user mapping RX, content covered by the kernel image signature, never writable through any mapping after boot). Publish the exact vaddr constant in 30. Write out the seqlock protocol: writer stores odd, writes fields, stores even with release; reader acquire-loads the sequence, reads fields, re-checks, and retries on change or on odd.

### R1-R3-4: KIF and KEF image formats lack entry point, relocation, and alignment specification; the KASLR and user ASLR claims are unimplementable as specified
- ID: R1-R3-4
- Severity: High
- Target: doc/70-boot.md, Algorithm steps 2 and 5; doc/25-process.md, Formal Definitions and Algorithm; doc/80-security.md item 3
- Requirement: internal consistency; THPCS 34.11; THPCS 21.1
- Evidence: 70 says the kernel image is "a signed KIF container" and 25 says "The KEF executable format carries a signature manifest over section records; each section has base, length, permissions, and content digest." Neither format defines an entry point field (25 references "entry from the manifest" without defining it; kmain's "higher-half entry" is never derived from a declared KIF field), a relocation table, or section alignment (permission-class boundaries must be 4 KiB aligned or two sections share a page and W^X cannot be honored per page). 80 claims "KASLR for the kernel base and for user ASLR for all regions except the fixed ABI page." 70 step 5 lists "enable KASLR re-randomization of the kernel base (done in `ksboot` before jump; the kernel records the final layout)" under KernelInit while stating it is done in ksboot, which is a placement contradiction; randomizing the base requires relocation records in KIF (or a load-time address choice with relocations), none of which exist in the specification. 25's spawn algorithm maps sections "with their declared perms" at image-declared bases with a manifest entry and contains no load-bias randomization step, so user code addresses are fixed per image and the user ASLR claim in 80 is contradicted.
- Impact: Two security claims in 80 (KASLR of the kernel base, user ASLR) are not defensible from the specification. The loaders cannot be implemented: no entry point, no relocations, no alignment rules. The misplaced KASLR step in 70 invites an impossible runtime relocation of a running kernel.
- Correction: Specify KIF and KEF completely: magic and version, entry point field, section table with vaddr, length, alignment (4 KiB at every permission-class boundary), permissions, digest coverage, and a relocation table (or position-independent images plus a loader-applied bias). Move the kernel-base randomization description to the ksboot phase in 70 (step 2, before the jump; reword step 5 to "record the layout applied by ksboot"). Add a randomized load-bias step to 25's spawn algorithm and enumerate which regions are randomized (code, data, stack, heap) versus the fixed ABI page.

### R1-R3-5: The park-time address-space stability premise in 30 is false for multi-task processes
- ID: R1-R3-5
- Severity: High
- Target: doc/30-syscall-abi.md, Algorithm step 4 (cross-domain: doc/25-process.md, doc/50-io-completion.md)
- Requirement: internal consistency; THPCS 34.3
- Evidence: 30 states: "a park can be long; the address space does not change under the task, but grants may have been revoked, so post-park revalidation is mandatory." 25 defines processes with `tasks: List<TaskId>` under an SMP scheduler, so sibling tasks of the same process can issue `sys_unmap` and `sys_mprotect` (15) while a handler is parked. The address space does change under the task. The mandated revalidation covers grant revocation only, not sibling unmaps, mprotects, or region splits. 50 compounds this: `io_submit` validates buffer bounds in step 1 and pins pages in step 3 with no stated exclusion against a concurrent unmap by a sibling task.
- Impact: Handlers that trust the premise (validation results cached across a park, or pins assumed to correspond to live mappings) operate on stale address-space state. The pin-during-flight case (sibling unmaps a buffer mid-DMA) has no defined outcome anywhere: the pin holds the frame, the device writes to a page the process no longer maps, and the frame is released at completion with device-written content.
- Correction: Delete the premise. Require per-access validation: every user-memory access goes through the fault-safe accessor at the point of use, and no validation result survives past the accessor call or a park. Specify in 50 the concurrent-unmap outcome: pins own the frame for the device's benefit, the device owns the content until completion acknowledgement, and the frame is released only after the pin drops (this is consistent with existing invariants 3 and 4 in 50; it needs to be stated as the defined behavior for the sibling-unmap race).

### R1-R3-6: The NVMe PRP and SGL statement is technically wrong and leaves a class of valid requests undefined
- ID: R1-R3-6
- Severity: High
- Target: doc/50-io-completion.md, Algorithm (NVMe specifics); Formal Definitions (Sqe.buf)
- Requirement: THPCS 34.3; internal consistency; technical soundness
- Evidence: 50 states: "PRP construction requires 4 KiB-aligned, physically contiguous pairs; SGL is used when the device reports support and the buffer spans more than two pages." Under NVMe, PRP entries after the first must be page aligned but no contiguity exists anywhere; PRP1 may carry an arbitrary offset; a PRP list describes an arbitrary number of pages. "Physically contiguous pairs" is false. The same paragraph contradicts the SQE definition: `buf: UserPtr, // validated, page-aligned not required`, while the PRP rule demands 4 KiB alignment. A non-SGL device receiving a buffer spanning more than two pages has no defined path (SGL is conditioned on device support, and the supported-device list in 50 nowhere requires SGL).
- Impact: The storage data path is unimplementable from the text: unaligned first pages and multi-page buffers on non-SGL controllers are undefined, and an implementer following "physically contiguous" would reject or corrupt transfers that the hardware supports.
- Correction: Describe the PRP model correctly: PRP1 carries the buffer start (arbitrary offset), PRP2 is either the second page or a pointer to a PRP list of 4 KiB-aligned pages, and no contiguity is required at any point. Implement PRP lists for arbitrary page counts, which removes the two-page limit entirely and makes SGL an optimization rather than a correctness dependency. Alternatively require SGL support on the supported-device list; the PRP list approach is the stronger design and is what the hardware requires anyway.

### R1-R3-7: io_submit has no defined behavior for failures after the SQ head is advanced
- ID: R1-R3-7
- Severity: Medium
- Target: doc/50-io-completion.md, Algorithm steps 2 and 3; Invariant 6
- Requirement: THPCS 34.3; CEP-SMT-01 PROFILE:TRANSACTIONALITY scope
- Evidence: Step 2 advances the SQ head for the whole batch before step 3 pins pages and submits to the device. Invariant 6 covers only "a failed `io_submit` batch validation". Step 3 can fail per entry after the head advance (pin failure under quota, IOMMU map failure, device queue full); no document defines whether the remaining entries receive error CQEs, are retried, or are dropped.
- Impact: A user that waits for one CQE per consumed tag (the natural protocol over `user_tag`) can block forever on entries the kernel consumed but never serviced. The completion count invariant of the ring is undefined.
- Correction: Reorder to validate, pre-pin all entries, then advance the head, then submit; any pre-head failure then falls under invariant 6 and aborts atomically. If reordering is rejected, define the alternative: every unserviced entry receives an error CQE before the syscall returns, so the CQE count always equals the consumed count.

### R1-R3-8: The IOMMU device-addressable memory model is undefined for queues, header scratch, and posted receive frames
- ID: R1-R3-8
- Severity: Medium
- Target: doc/50-io-completion.md, Algorithm (IOMMU, NVMe specifics); doc/52-network-stack.md, Receive and Send paths
- Requirement: internal consistency; THPCS 14.3; THPCS 13.5
- Evidence: 50 states: "Every device is placed in its own DMA domain. `DmaRegion` mapping is built from pinned frames only; devices cannot address any other memory." The same document requires NVMe admin and I/O queues (driver structures), and 52 requires the NIC to DMA the per-CPU header scratch ("builds the segment headers in a per-CPU header scratch") and posted receive frames ("The NIC DMAs into a posted receive frame"). None of these are stated to be registered in the device's domain, and the DmaRegion definition in 50 covers only pinned I/O buffers.
- Impact: Either the strict claim is false (devices address memory outside any declared DmaRegion) or the drivers cannot function (queues and scratch are not domain-registered). Both readings block implementation, and under the strict reading every unregistered DMA is an IOMMU violation fault.
- Correction: State the rule generally: all device-visible memory (driver queue rings, descriptor scratch, posted receive frames, pinned user buffers) is registered in the owning device's IOMMU domain before the device can reference it, and specify which component pins and registers each class (queues at controller init, receive frames at posting, header scratch at ring creation).

### R1-R3-9: The checksum offload architecture is underspecified for protocol coverage, direction, loopback, and the fallback bound
- ID: R1-R3-9
- Severity: Medium
- Target: doc/52-network-stack.md, Algorithm step 3 and Send path; Known Limitations
- Requirement: THPCS 34.3; THPCS 43.2 (bounded claim without a stated bound)
- Evidence: 52 states: "Checksum: devices on the supported list must offload IPv4 and TCP checksums; the stack verifies offloaded checksum status and computes a software fallback with a bounded routine when the device did not offload." The coverage list omits UDP over IPv4 and IPv6, and TCP over IPv6 (IPv6 has no header checksum, so only L4 matters there). The send path never states who computes or requests checksums (no TX descriptor offload fields are specified). Loopback is "a virtual device on the same submission path" with no offload statement, so its TX and RX checksum responsibility is undefined. "Bounded routine" is asserted without a stated bound.
- Impact: The receive verification and transmit computation responsibilities cannot be assigned; a NIC that does not offload UDP or a loopback transfer has no defined producer of a valid checksum, and packets can be validated or dropped inconsistently.
- Correction: Enumerate the offload matrix per protocol and direction (IPv4 header, IPv4 TCP, IPv4 UDP, IPv6 TCP, IPv6 UDP; RX verify versus TX compute), specify the TX descriptor fields that request offload, define loopback as reporting checksum-not-offloaded so the RX fallback verifies and TX requires the stack to compute before posting, and state the fallback bound explicitly (one pass over the frame, O(frame length), fixed work per byte).

### R1-R3-10: SMP bring-up omits the real-mode trampoline, the long-mode transition, and the page-table handoff
- ID: R1-R3-10
- Severity: Medium
- Target: doc/70-boot.md, Algorithm steps 2 and 4
- Requirement: THPCS 44.2; THPCS 15.5; internal completeness
- Evidence: 70 states: "broadcast INIT-SIPI-SIPI to application processors per the MADT; each AP builds its per-CPU area, sets its stack from the boot allocator, and parks in the scheduler waiting for the init release." A SIPI starts an AP in real mode at a low physical address; the design nowhere describes the 16-bit trampoline, the GDT and paging setup, the transition to 64-bit, the jump to the higher-half `ap_entry`, the INIT/SIPI timing per the architecture manual, the AP online timeout behind invariant 4, or when ksboot's identity mapping is removed and CR3 is handed from the ksboot tables to the kernel's own PML4 ("installs an identity mapping plus a higher-half mapping ... and jumps to `kmain`" is the last statement about page tables).
- Impact: Application processor bring-up cannot be implemented from the document; the identity mapping's lifetime is undefined, which also leaves the lower-half virtual layout ambiguous for the user AS and for the KASLR claim.
- Correction: Specify the trampoline as a normative part of the boot component: real-mode entry at the SIPI vector, 16-bit stub at a declared low physical address, page-table and GDT setup, transition to long mode, jump to the higher-half `ap_entry`; the INIT and SIPI timing, the AP online timeout, and the declared-failure path for invariant 4; the CR3 handoff point from ksboot's tables; and the removal of the identity mapping.

### R1-R3-11: The mandatory hardware feature set is incomplete and is not a step in the boot algorithm
- ID: R1-R3-11
- Severity: Medium
- Target: doc/70-boot.md, Algorithm step 3; doc/80-security.md item 1; doc/50-io-completion.md (IOMMU); doc/00-architecture.md target matrix
- Requirement: THPCS 21.1; THPCS 21.4; THPCS 21.3
- Evidence: Refusal paths exist for SMEP and SMAP (80 item 1: "SMEP and SMAP are mandatory; boot refuses CPUs without them") and invariant TSC (40: "Systems without invariant TSC refuse to boot with a declared message"). No refusal or fallback exists for x2APIC (70 assumes "bring up the LAPIC in x2APIC mode"), for VT-d (50: "IOMMU: mandatory (Intel VT-d)" with no boot-time check or refusal), or for the x86-64-v2 baseline (the matrix declares v2; 55 relies on SSE4.2 for crc32c with no software fallback; the v2 floor is enforced only through the unstated implication that SMEP implies a post-2012 CPU). 70's Early phase step list contains no CPU feature check step; the check lives only in 80's prose.
- Impact: The minimum supported processor requirement (THPCS 21.1) is not declarable from one place, and an implementer can ship a boot that proceeds on hardware outside the declared envelope (pre-v2 CPU without SMEP would be caught only accidentally, a non-x2APIC CPU or a machine without VT-d not at all).
- Correction: Add one consolidated mandatory-hardware table (x86-64-v2, SMEP, SMAP, invariant TSC, x2APIC, VT-d, plus device requirements MSI-X and checksum offload), each row with a boot-time check and a declared refusal message, and insert the check as an explicit step in 70's Early phase algorithm.

### R1-R3-12: x86-64-only mechanisms and TSO-only ordering reasoning are embedded in component contracts; no per-profile separation exists for the declared AArch64 target
- ID: R1-R3-12
- Severity: Medium
- Target: cross-domain: doc/15-virtual-memory.md Algorithm; doc/40-interrupt-time.md (LAPIC access, clock); doc/30-syscall-abi.md, doc/50-io-completion.md, doc/52-network-stack.md (ordering claims); doc/00-architecture.md (KS-B)
- Requirement: THPCS 21.2; THPCS 23.2; THPCS 13.4
- Evidence: 15 specifies "Perform all `invlpg` operations for the local CPU" inside an L1 component algorithm. 40 writes "reprogram with a release store to the LAPIC MMIO register" while 70 brings the LAPIC up in x2APIC mode, where LAPIC registers are MSRs and no MMIO window exists. 30, 50, and 52 state ordering exclusively as release stores (producer side); the consumer-side ordering (acquire loads of ring indices, the doorbell barrier) is never stated and is carried only by x86-64 TSO; 60 is the one document that names an acquire. THPCS 21.2 requires separate memory-ordering and instruction legality profiles per architecture; 00 declares KS-B (AArch64 v8.4) as deferred with "THPCS section 21.2 applies when it is started", but the ISA detail is baked into L1 and L2 component contracts, which is where the 00 layering places L0 arch primitives ("paging entry, context switch, atomic and barrier primitives").
- Impact: On a weakly ordered profile, the ring protocols in 50 and the doorbell ordering in 50 and 52 are incorrect as written (the consumer can observe the index without the payload; the doorbell can be observed before the descriptor). The AArch64 port would require rewriting component algorithms rather than swapping an L0 implementation, which defeats the declared layering.
- Correction: Route all ISA mechanisms through L0 primitive names in component documents (tlb_invalidate_local, tlb_shootdown_batch, syscall_entry and syscall_exit, fence_release and fence_acquire, timer_reprogram) and keep ISA sequences in a per-target L0 profile document. Make every ordering claim name its target profile: on KS-A (TSO) release stores suffice and plain loads are ordered; on KS-B the ring consumers need acquire loads and a barrier is required before every device doorbell store. Fix the 40 wording (x2APIC access is via MSRs).

### R1-R3-13: 25's spawn algorithm omits the ABI page remap step that 30 depends on
- ID: R1-R3-13
- Severity: Medium
- Target: doc/25-process.md, Algorithm; doc/30-syscall-abi.md (ABI page publication)
- Requirement: internal consistency; doc standards.md section 3.6 (integration points with exact boundaries)
- Evidence: 30 states: "The page is remapped into every AS at spawn time by `25-process.md`." 25's `process_spawn` algorithm (steps 1 through 6: validate, create, map sections, create task, transfer handles, enqueue) contains no ABI page remap step, and 25's Depended on by list does not mention 30.
- Impact: The owning document's normative algorithm does not perform a step that another document assigns to it; either the ABI page is absent from new processes (every clock fast path faults or falls back to syscalls) or the step is implemented ad hoc outside the specified algorithm.
- Correction: Add the ABI page remap step to 25's spawn algorithm (after AS creation, before the initial task runs) and add 30 to 25's Depended on by list.

### R1-R3-14: The ClockSource fallback row is self-contradictory and mislabeled for the AArch64 port
- ID: R1-R3-14
- Severity: Low
- Target: cross-domain: doc/40-interrupt-time.md, Algorithm (Clock) and Formal Definitions (ClockSource)
- Requirement: internal consistency
- Evidence: 40 defines `ClockSource` with a `Fallback` quality and an `Hpet` variant, then states: "Systems without invariant TSC refuse to boot with a declared message; HPET-only operation is not supported in R1 (the fallback `ClockSource` row exists for the AArch64 port and is unimplemented)." A fallback that is simultaneously unsupported and assigned to the AArch64 port is contradictory: the AArch64 timebase is the architectural generic timer, not HPET, and invariant TSC is x86-only, so the AArch64 port needs a different clock source entirely rather than an HPET fallback row.
- Impact: The clock architecture for the deferred target is described by a row that cannot implement it; readers may assume an HPET fallback exists on AArch64.
- Correction: Remove the Fallback/Hpet row from the R1 definitions or restate it as unsupported in R1 with the note that the AArch64 port will use the architectural generic timer as its clock source.

### R1-R3-15: The tsc_hz field comment is dead text against 40's mandatory invariant TSC
- ID: R1-R3-15
- Severity: Low
- Target: doc/30-syscall-abi.md, Formal Definitions (AbiPage)
- Requirement: internal consistency
- Evidence: 30 comments `tsc_hz: SeqLock<u64>, // calibrated, invariant-TSC systems only`, implying a class of supported systems without invariant TSC. 40 makes invariant TSC mandatory and refuses to boot otherwise, so the conditional is dead text.
- Impact: Minor reader confusion about a supported hardware class that does not exist.
- Correction: Drop the conditional or align it with 40 ("calibrated at boot; invariant TSC is mandatory on declared targets").

### R1-R3-16: TCP retransmission has no defined behavior when timer arming fails
- ID: R1-R3-16
- Severity: Medium
- Target: cross-domain: doc/52-network-stack.md (Send path); doc/40-interrupt-time.md (timer programming)
- Requirement: internal consistency; THPCS 17.6
- Evidence: 52 states "Retransmission timers ride the per-CPU timer heap of the flow CPU." 40 states the heap capacity is 4096 per CPU and "overflow returns `KErr::Busy` to the enqueuer and is not retried implicitly." No document defines what the TCP stack does when arming a retransmission timer fails.
- Impact: A busy timer heap drops a retransmission arming; TCP reliability then depends on an undefined path, and a flow CPU at capacity can stall connections.
- Correction: Define the behavior: on `KErr::Busy`, the flow CPU falls back to a bounded periodic retransmission scan (for example once per RTT estimate), which degrades timing but preserves reliability; declare the degradation in 52's Known Limitations.

## Reviewer R4: Security and Verification Evidence

### R1-R4-1: Page-cache aliasing bypasses image verification and W^X

- ID: R1-R4-1
- Severity: Critical
- Target: 80-security, Algorithm item 2 and item 6; 15-virtual-memory, Algorithm step 2; 55-filesystem, Page cache integration; 25-process, Algorithm step 3
- Requirement: THPCS 34.4, 34.11; internal consistency with 80 invariant 2 and 25 invariant 4
- Evidence: 80 item 6: "All executable images are Ed25519-verified against the trust store before mapping; unsigned code never executes." 15 step 2: "`File` resolves through the page cache (request to `55-filesystem.md`, then map)". 55: "file data is cached as page cache frames (`15-virtual-memory.md` maps them on fault)" and "Write path copies into the page cache and marks dirty". 25 step 3 maps sections "with their declared perms (exec sections mapped RX, data RW)". KS-FS defines no share modes, no file locking, and no deny-write rule (55 Known Limitations and Inode definition: no owner, no mode, no ACL fields).
- Impact: Executable sections are page-cache-backed file regions. Any process holding a write-capable handle to the same file, or to the volume, can modify the page-cache frames after verification while a victim process executes them through its RX mapping. The digest was checked once at load; faults after modification map unverified bytes. This executes code that was never verified, defeating 80 invariant 2 and the W^X claim, and it is squarely inside the declared threat model ("the attacker controls ... file contents"). The threat model explicitly includes attacker-controlled file contents, so this path is in scope.
- Correction: In R1, map image sections from a private copy: at spawn, copy each verified section into anonymous frames (bounded by image size, one copy per load) and map those. This removes the executable page-cache alias entirely and is sound with no shared-library support in R1. Alternatively, implement deny-write semantics: KS-FS refuses write opens and write grants on files that back executable mappings until the last RX mapping is torn down. Record the chosen rule as an invariant in 80 and 15 and note the per-mapping W^X claim in 15 invariant 2 is insufficient as a system-wide control.

### R1-R4-2: mprotect and grant_map are missing from the W^X enforcement points

- ID: R1-R4-2
- Severity: Critical
- Target: 80-security, Algorithm item 2 and Invariant 1; 15-virtual-memory, `unmap/mprotect` algorithm
- Requirement: THPCS 11.2, 34.8; internal consistency between 80 item 2 and 80 invariant 1
- Evidence: 80 item 2: "W^X system-wide: no writable executable mapping exists at any point (`15-virtual-memory.md` invariant 2, enforced at mmap and at image load)." 80 invariant 1: "No mapping is both writable and executable (system-wide, checked at every mapping path)." The mprotect signature accepts an arbitrary `Perm`, the 15 algorithm for mprotect specifies no permission restriction, and 60 specifies that grant_map applies "the grant perm" where `Perm` permits `x` with `!w`.
- Impact: A process can write code into an anonymous RW region, then mprotect it to RX and execute it. No mapping is ever simultaneously writable and executable, so the per-mapping invariant holds, but unsigned, unverified code executes, violating 80 invariant 2 ("No unsigned image is ever mapped executable") and item 6. The two statements in 80 conflict: invariant 1 requires checking at every mapping path, item 2 names only two paths. grant_map with an executable grant perm is a second unlisted path.
- Correction: Amend 80 item 2 to name all mapping paths: mmap, mprotect, image load, and grant_map. Add a rule to 15: mprotect may set `x` only on regions whose content is a verified image section; anonymous regions and regions that were ever writable-anonymous can never gain `x`. Restrict grant perm to `r` and `w` in R1 (grants are data sharing; executable sharing follows images under the R1-R4-1 fix).

### R1-R4-3: Grant revocation does not remove grantee mappings and is racy against grant_map

- ID: R1-R4-3
- Severity: Critical
- Target: 60-ipc-sync, Shared memory grants algorithm and Invariant 3; 80-security, Invariant 4
- Requirement: internal consistency (60 Invariant 3 vs the revocation algorithm); THPCS 16.12
- Evidence: 60 algorithm: "Revocation (`grant_revoke`) advances the epoch, waits for per-CPU quiescence (each CPU declares quiescent when it passes a safe point or schedules), then drops the granter's references." 60 Invariant 3: "revocation removes the mapping before the frames lose their reference." The algorithm contains no unmap step. Per 15 invariant 3, every live PTE is backed by a held reference, so a grantee mapping retains its own reference and survives the drop of the granter's references.
- Impact: Revocation as specified does not revoke. A grantee keeps read and write access to the granted frames indefinitely after `grant_revoke` returns, until it voluntarily unmaps. Additionally, `grant_map` executing concurrently with `grant_revoke` can validate the epoch before the advance, install the mapping, and complete before the CPU is declared quiescent; the revoke then drops the granter references and the mapping persists. Any process holding a MemGrant handle can race the owner's revocation. 60 Invariant 3 is asserted but not implemented by the stated protocol.
- Correction: Redefine revocation as: (1) under the grant lock, advance the epoch and mark the grant dead; (2) enumerate grantee mappings, which grant_map must record (AS and range) under the same lock, validating the epoch at installation; (3) unmap each recorded range through the 15 shootdown path; (4) only after every invalidation acknowledgement, drop references. With the epoch check and the mapping installation both under the grant lock, a racing map either completes before the epoch advance and is torn down by step 3, or fails. Also state the maximum safe-point interval that bounds the quiescence wait, since 60 claims no grace period is unbounded but no bound is given for a CPU inside a long non-blocking syscall.

### R1-R4-4: No memory-pressure reclamation policy; OOM victim metric is undefined; no kill rate limiting

- ID: R1-R4-4
- Severity: Critical
- Target: 80-security, OOM policy; 15-virtual-memory, Known Limitations; 55-filesystem, Page cache integration; 25-process, Invariant 6
- Requirement: THPCS 11.7 ("The system MUST define behavior under memory pressure, including reclamation priorities, allocation failure propagation, and protection of critical reserves"); internal consistency with 25 Invariant 6
- Evidence: 80: "when global free memory falls below the 64 MiB reserve, the kernel kills the process with the largest `quota` overshoot ratio, records an audit event, and reclaims." 25 Invariant 6: "`alloc` calls on behalf of a process check the frame budget; exceeding it returns `KErr::NoMem` ... rather than killing the process." 15: "There is no swap: memory pressure is handled by the OOM policy ... not by reclamation to disk." No document specifies page-cache eviction, and 55 describes no reclaim path for cached frames at all.
- Impact: Three defects. First, THPCS 11.7 is violated: no reclamation priorities exist; the page cache has no eviction path, so clean cached frames accumulate while the kernel kills processes. Second, the kill metric is undefined: quotas are enforced, so no process can overshoot its quota, making "quota overshoot ratio" either zero for every process or computed from uncharged memory (page cache and kernel allocations are not assigned to any quota by the design); the selection rule cannot be implemented as written. Third, no rate limiting, per-process kill accounting, or per-culprit charging exists: unprivileged code can drive global free memory under the reserve through uncharged page-cache growth (reading distinct files) while staying under its own quota, causing repeated kills of unrelated processes, with service restarts turning this into a thrash loop. This is a denial-of-service against the availability objectives of a multi-user system.
- Correction: Add a reclamation policy to 15 and 55: under pressure, reclaim clean page-cache frames first (LRU or ring order), with dirty pages reclaimed after writeback; killing begins only after reclaim fails. Redefine the victim score on implementable inputs, for example `charged_frames / quota` where page-cache frames are charged to the mapping or faulting process, and specify the accounting rule. Add kill dampening: a minimum interval between kills, a per-process kill counter in the audit record, and an escalation path to a forced reclaim. Specify the default quota, quota inheritance at spawn (child quota deducted from parent or explicitly set), and note that `process_spawn(path, args, grants)` currently has no quota parameter at all.

### R1-R4-5: The speculative execution exception does not satisfy THPCS 52.3

- ID: R1-R4-5
- Severity: Critical
- Target: 80-security, Algorithm item 10 and Known Limitations
- Requirement: THPCS 52.3, 0.5
- Evidence: 80 item 10: "Residual exposure for cross-address-space speculation attacks is declared as unmitigated in R1 for user-to-user bounds; this is a recorded conformance exception per THPCS 52.3 with a review date tied to the target matrix." THPCS 52.3: "An exception request MUST identify the exact requirement, scope, reason, risk, compensating controls, expiration or review date, and approving authority."
- Impact: The exception record identifies only the scope (user-to-user bounds, R1) and an indefinite review trigger. It does not cite the exact requirement (THPCS 34.7), gives no reason, no risk assessment, no compensating controls, and no approving authority; no designated approval authority is defined anywhere in the project, so THPCS 0.5 approval is impossible. "A review date tied to the target matrix" is an undated event, since hardware procurement is unscheduled and the matrix CPU column is Unknown. The claim that this is a recorded conformance exception per THPCS 52.3 is therefore false as written, and an unmitigated speculative-execution exposure ships without a valid waiver.
- Correction: Write the exception record with all eight 52.3 fields: requirement THPCS 34.7; scope: user-to-user cross-address-space transient execution in R1; reason: mitigation selection depends on the target CPU population, which is unknown; risk: cross-address-space secret disclosure between local processes; compensating controls: process isolation, KASLR, user ASLR, and the R1 single-operator deployment posture; expiration: a calendar date or a dated milestone, not an undated event; approving authority: define one, for example the review board owner named by 95-review-protocol.md, and record the approval.

### R1-R4-6: Handle generation wraparound breaks the stale-handle invariant

- ID: R1-R4-6
- Severity: High
- Target: 25-process, Formal Definitions and Invariant 1; 00-architecture, Handle definition
- Requirement: internal consistency (25 Invariant 1); THPCS 34.3
- Evidence: 00: "Handle = u64 // (index:u32, generation:u32); generation is monotonic per slot". 25: "gen: u32, // generation, monotonic per slot, starts at 1". 25 Invariant 1: "A handle value with a stale generation never resolves; generation is monotonic per slot." The free list is a FIFO of reusable slots, capacity 4096. No wrap or saturation rule is stated.
- Impact: A u32 generation cannot be monotonic over unbounded slot reuse. Whether it wraps or saturates, Invariant 1 fails: after wrap, a stale handle value aliases a new object; after saturation, every reuse of the slot shares one generation. A process can cycle a single slot (keep exactly one slot free, then open and close in a loop), incrementing that slot's generation once per cycle, reaching 2^32 in roughly an hour of tight-loop syscalls; a busy multi-user service cycling handles over weeks of uptime reaches wrap without any anomaly. A stale handle value saved by a victim (in memory, in a message, in an inherited buffer) then resolves to an unrelated new object in the same slot.
- Correction: Repartition the 64-bit handle as index:u16 (the table capacity is 4096, so 16 bits are sufficient with headroom) and generation:u48, which makes wraparound unreachable at any realistic churn while keeping the handle a u64. Alternatively, retire a slot permanently when its generation reaches the maximum, shrinking capacity negligibly. State the rule as an invariant in 25.

### R1-R4-7: Two parallel authority models; CapSet is unintegrated; grant and transfer rights contradict

- ID: R1-R4-7
- Severity: High
- Target: 80-security, Formal Definitions and Algorithm item 5; 25-process, Algorithm step 5 and Invariant 2; 60-ipc-sync, Known Limitations
- Requirement: THPCS 34.8; internal consistency
- Evidence: 80 defines `Principal = struct { pid, caps: CapSet }` and `CapSet = struct { admin, net_admin, vol_admin, grantor }`. No other document references Principal or CapSet; the 25 `Process` struct carries no caps; no syscall or component checks any cap; 52 and 55 contain no net_admin or vol_admin check. 25 step 5: "`grant` right required" to transfer at spawn; 25 Invariant 2: "`grant` is required to transfer at all". 60 Known Limitations: objects are "transferred with the transfer right".
- Impact: Two authority models coexist and neither is complete. The boolean capability set is dead specification: it is defined, never integrated, and never checked, so 80's claim that authority flows only through handle grants is contradicted by its own Principal definition. Separately, 25 and 60 disagree on which right gates handle transfer (`grant` versus `transfer`), so the rights lattice cannot be implemented without choosing one, and the choice changes whether rights can flow between processes.
- Correction: Choose one model. Recommended: delete CapSet and Principal from 80, since handle rights with the grant and transfer rules cover the same ground and are already integrated; alternatively, integrate caps fully (Process carries caps, caps are set at spawn from the spawner's caps and never widen, each privileged syscall checks the relevant cap). Unify the transfer rule: state that spawn-time handle grants require the `grant` right and live handle transfer requires the `transfer` right (or merge the two rights), and correct 25 or 60 so both documents state the same rule.

### R1-R4-8: Trust chain root is described inconsistently; key enrollment strategy and key revocation are unspecified

- ID: R1-R4-8
- Severity: High
- Target: 70-boot, Algorithm step 1; 80-security, Formal Definitions and Known Limitations; 25-process, Known Limitations
- Requirement: product inventory 2.1 (Secure Boot integration and key enrollment strategy) and 5.3 (key lifecycle) via the 00 coverage table; THPCS 47.1, 47.2; internal consistency
- Evidence: 70 step 1: "`ksboot` loads the KIF kernel image, verifies its Ed25519 signature chain against the Secure Boot key store". 80: `TrustStore.root` is "compiled into the kernel image at build time". 25: "The signing trust chain is rooted in the kernel image key store compiled at build time; key rotation requires a kernel rebuild in R1." 80 Known Limitations records only "no runtime key update in R1". No document specifies how any key enters the platform trust store, who signs ksboot, or how delegated signer keys are revoked or expire.
- Impact: The root of trust is contradictory: 70 roots kernel verification in the firmware key store, while 80 and 25 root the chain in a store compiled into the kernel image, which cannot verify the kernel before the kernel is loaded. The enrollment strategy required by inventory 2.1 is absent, and it is not optional: mainstream firmware key stores hold X.509 certificates and do not accept raw Ed25519 keys, so "verifies its Ed25519 signature chain against the Secure Boot key store" is not implementable without an enrollment decision (platform key replacement, a shim-style loader signed by a standard UEFI certificate authority with the Keystone root embedded, or a custom db enrollment tool). Each choice is a different supply-chain dependency that THPCS 47.1 requires in a dependency inventory. Delegated signer keys have no expiry and no revocation: a compromised delegated key signs valid images forever, and the recorded limitation covers rotation only, not revocation.
- Correction: State one root-of-truth chain: ksboot embeds the Keystone root public key at ksboot build time; the enrollment strategy is declared (recommend the shim model: ksboot signed by a standard UEFI CA, Keystone root embedded, UEFI CA dependency recorded in the supply-chain inventory; alternatively a documented platform-key enrollment procedure at install). Reconcile 70 with 80 and 25. Give delegated key entries expiry semantics and a compiled-in revocation list that is updated on rebuild, and record the no-runtime-revocation limitation explicitly, not just the no-rotation one.

### R1-R4-9: The constant-time posture is internally contradictory

- ID: R1-R4-9
- Severity: High
- Target: 80-security, Algorithm item 8 and Known Limitations
- Requirement: THPCS 34.5, 34.6; internal consistency
- Evidence: Item 8: "Cryptographic comparisons are constant-time; a constant-time claim requires recorded evidence per THPCS 34.6 before any crypto primitive ships." Known Limitations: "Constant-time evidence for the shipped crypto primitives is pending; until recorded, no primitive is claimed constant-time and none ships in a security boundary."
- Impact: Three defects. The first sentence of item 8 asserts a present-tense property ("comparisons are constant-time") that the Known Limitations disclaim. The clause "none ships in a security boundary" is false: Ed25519 verification gates every image load and the boot chain (80 item 6, 70 invariant 5), and the ChaCha20 DRBG serves `getrandom` and user ASLR (80 item 9); both operate on security boundaries in R1. THPCS 34.5 requires each secret-dependent routine to state whether constant-time behavior is required; a blanket deferral does not satisfy that per-routine obligation, and the DRBG (secret state) has no stated requirement.
- Correction: Replace item 8 with per-routine statements: Ed25519 verification operates on public keys and public signatures, constant-time behavior is not required, state this; the DRBG must not use secret-dependent table indices or branches, state this as the requirement with the evidence plan (THPCS 34.6: target, compiler, input classification, leakage model, analysis method) due before release. Delete "none ships in a security boundary" and state instead which primitives ship on security boundaries and what is claimed about each.

### R1-R4-10: Entropy estimate model is unspecified; the no-RDRAND fallback and ksboot KASLR source are undefined

- ID: R1-R4-10
- Severity: High
- Target: 80-security, Formal Definitions and Algorithm item 9; 70-boot, Algorithm step 5
- Requirement: product inventory 5.3 (random-number generation suitable for cryptography) via the 00 coverage table; THPCS 34.2 (stated assumptions)
- Evidence: 80 item 9: "Entropy: RDRAND (when CPUID reports it) mixed with interrupt timing and the boot clock; the DRBG reseeds when the estimate reaches 256 bits and refuses `getrandom` before first seed with `KErr::Again`." `EntropyPool.estimate: AtomicU64 // bits of entropy mixed` has no stated estimate model. No document states what ksboot uses to randomize the kernel base ("KASLR re-randomization of the kernel base (done in `ksboot` before jump)"), what user ASLR uses before the DRBG is seeded, whether there is periodic reseeding, or any health testing of RDRAND.
- Impact: The 256-bit threshold is not defensible without a per-source estimate model: interrupt timing and the boot clock have no stated credit rate, and an optimistic estimate yields a weak seed that is nonetheless declared sufficient. On CPUs without RDRAND, the sources are interrupt timing and the boot clock, whose boot-time quality is poor and whose fallback posture (delay getrandom and ASLR, or proceed with reduced entropy) is unspecified. KASLR randomization happens in ksboot before the kernel DRBG exists; if its source is the boot clock alone, the kernel base is predictable and the KASLR hardening item is ineffective. The inventory 5.3 coverage claim ("Designed here") is not defensible for cryptographic randomness.
- Correction: Specify the estimate model: conservative per-source credits (for example, RDRAND credited only after startup and continuous health tests; interrupt timing credited at a stated low fixed rate; boot clock credited zero bits), the mixing construction, a periodic reseed interval after first seed, and the fallback: when RDRAND is absent, getrandom and ASLR placement block until the estimate threshold is reached, and ksboot refuses to boot or declares reduced-entropy KASLR through a recorded exception. State the ksboot randomness source explicitly in 70.

### R1-R4-11: The privileged operation register is incomplete and does not exist as an artifact

- ID: R1-R4-11
- Severity: High
- Target: 80-security, Invariant 5; 40-interrupt-time, 15-virtual-memory, 50-io-completion, 30-syscall-abi, 70-boot
- Requirement: THPCS 35.1, 35.2, 22.5, 35.4
- Evidence: 80 Invariant 5: "Every privileged operation (IOMMU map, volume mount, image verify, grant create) appears in the privileged operation register (THPCS 35.1) with reviewer and preconditions." THPCS 35.2: "Port I/O, device configuration, interrupt-controller access, and control-register updates MUST be isolated behind authorized interfaces." The design performs at least the following additional privileged operations, none registered anywhere: `irq_register` and MSI-X vector programming (40), x2APIC initialization and LAPIC timer MMIO programming (40), HPET MMIO access (40), mprotect and unmap with TLB shootdown IPIs (15), CR3 and PCID switching (15, 20), the syscall MSR trampoline and swapgs sequence (30), io_ring_create double mapping (50, registered only as an unsafe operation, not in the privileged register), IOMMU identity-map installation and removal and domain attachment (50), and KASLR page-table construction (70).
- Impact: THPCS 35.1 requires every privileged operation to be listed with module, purpose, privilege level, target, preconditions, and reviewer. The four-operation enumeration in 80 understates the inventory by an order of magnitude, and no register artifact exists in the design at all. Interrupt-controller access is explicitly named by 35.2 and is unlisted. Without the register, privilege confinement cannot be reviewed, and the 35.4 security-review triggers (page permissions, interrupt handling, device access) have no anchor.
- Correction: Add the privileged operation register as a design artifact (a table in 80 or a new document), seeded with the full list above, each row carrying the six THPCS 35.1 fields. Keep the unsafe operation register (50) separate and cross-reference rows that appear in both.

### R1-R4-12: The inventory section 5 coverage claim is not defensible; the multi-user claim has no enforcement basis

- ID: R1-R4-12
- Severity: High
- Target: 00-architecture, coverage table and milestone text; 80-security, threat model and Known Limitations; 55-filesystem, Inode definition
- Requirement: product inventory 5.1, 5.2, 5.3 via the 00 coverage table ("Platform, kernel, memory, syscalls, security | 1, 3, 4, 5 | Designed here"); THPCS 34.2
- Evidence: 00: "R1 (this design) is a multi-user text-console system". The 55 `Inode` has no owner, mode, or ACL field; KS-FS access is mediated only by volume-handle possession. No document defines users, authentication, sessions, credential verification, account lockout, or a login gate; 70 spawns init directly. The 80 threat model does not include a second local user as an attacker, which is the primary threat a multi-user claim creates, and does not enumerate entry points or trust boundaries as THPCS 34.2 requires. 80 records only "There is no mandatory access control in R1" as a limitation. Inventory 5.1 items (auditing policy, access-control lists and inheritance, default-deny boundaries, privilege elevation workflow) and 5.3 items (measured boot, data-at-rest encryption, firewall, certificate store, vulnerability response process) are neither designed nor recorded as deferred.
- Impact: The coverage row marks inventory section 5 as designed, which is not defensible: the identity model, discretionary access control, ACLs, auditing policy, measured boot, encryption at rest, and firewall posture are absent without a deferral record. Inter-user file protection does not exist: any process granted volume write can overwrite any other user's data files. A reader implementing from these documents cannot build the claimed multi-user system.
- Correction: Either rescope R1 honestly: a single-operator, multi-process system, with the coverage table corrected to "section 5 subset: capability model, signing, entropy, hardening designed; identity, ACLs, auditing policy, measured boot, encryption, firewall deferred to R2/R3 with a deferral record", or add the missing security design (owner and mode or ACL fields on inodes, an authentication and session service, a login gate before init grants dispersal). The first option matches the actual design and is recommended for R1. Extend the 80 threat model with an explicit entry-point and trust-boundary list per THPCS 34.2.

### R1-R4-13: The qualification design omits fuzzing and failure-path testing

- ID: R1-R4-13
- Severity: High
- Target: 90-performance-contracts, register scope; 00-architecture, coverage table row "Testing and qualification | 35 | Specified in 90"; 25, 52, 55, 10 as affected parsers
- Requirement: THPCS 38.5, 38.1, 37.3; product inventory 35.2
- Evidence: 00 coverage table claims inventory section 35 is "Specified in `90-performance-contracts.md`". 90 contains performance contracts, measurement method, and baseline definitions only. No document defines any fuzz target or budget. THPCS 38.5: "Critical parsers and memory-management components MUST have a defined fuzzing budget in continuous integration or release qualification." The design's critical parsers are the KEF image parser (25), the network header parser (52), the KS-FS metadata parser (55), the ACPI and boot-config parsers (70), and the frame allocator and VM fault path (10, 15).
- Impact: The claim that testing and qualification is specified in 90 is not defensible: performance qualification is specified, robustness and security testing is not. At implementation time this becomes a direct THPCS 38.5 MUST violation. The KEF parser and the network parser are the two largest attacker-facing input surfaces in the design (attacker controls file contents and network input per the threat model), and neither has a planned fuzzing budget, corpus policy, or failure-path test set (THPCS 37.3: allocation failure, malformed inputs, resource exhaustion).
- Correction: Extend 90 (or add a sibling verification register) with a robustness qualification table: per parser and per memory-management component, the fuzz target, input domain, seed and corpus policy, CI budget (hours or executions), and the invariant checks run per input (CEP-SMT-01 section 38.3 posture: memory safety, state consistency, error handling). Include failure-path test obligations for allocation failure and exhaustion on the 10, 15, and 50 paths.

### R1-R4-14: The structured log and audit store have no owning component

- ID: R1-R4-14
- Severity: Medium
- Target: 80-security, Audit paragraph and `audit` signature; 00-architecture, coverage table row for section 31
- Requirement: THPCS 34.10, 0.7; internal consistency with the 00 coverage table
- Evidence: 80: security-relevant events "are written to the structured log with bounded formatting in restricted contexts (THPCS 34.10)" and `fn audit(ev: SecEvent) -> Result<(), KErr>`. 70 publishes BootRecord "to the structured log". 00 claims "Diagnostics | 31 | Structured log and boot record in R1". No document defines the structured log: its storage, its integrity, its retention, who can read it, who can write it, or its behavior when the write path fails.
- Impact: The audit trail is a security control with no design. THPCS 34.10 requires diagnostic paths to be safe under failure and resource exhaustion; the OOM-kill audit event is emitted exactly when memory is exhausted, and the allocation and I/O behavior of the log write on that path is unspecified. Because KS-FS has no access control, an audit log stored as a normal file is readable and modifiable by any process holding a volume write grant, destroying the evidentiary value of image-verification failures, revocations, and OOM-kill records.
- Correction: Designate an owner for the structured log (a new component document or a section of 80): a pre-allocated kernel ring buffer as the restricted-context write path (no allocation, no I/O on the audit path), an asynchronous drain to a protected destination (a dedicated volume region or a file whose handle is never granted), append-only or hash-chained records for integrity, a retention policy, and read access limited to a console or admin path.

### R1-R4-15: Verification obligations are named but not specified as tasks

- ID: R1-R4-15
- Severity: Medium
- Target: 10-frame-allocator (Algorithm step 4, Invariant 3), 25-process (Algorithm step 1), 30-syscall-abi (Invariant 2), 55-filesystem (Invariant 5), 90-performance-contracts
- Requirement: CEP-SMT-01 sections 2 and 3 (steps 1 to 4); THPCS 30.1, 33.1; THPCS Specification Dependencies item 3
- Evidence: 10 cites "CEP-SMT-01 PROFILE:TRANSACTIONALITY" and "PROFILE:ACCOUNTING"; 25 cites "CEP-SMT-01 transactionality"; 30 Invariant 2: "handlers without that annotation are verified transactional at entry phase (CEP-SMT-01 PROFILE:TRANSACTIONALITY)"; 55 Invariant 5 cites "CEP-SMT-01 PROFILE:OWNERSHIP over extent insertion". No document states, for any of these, the property predicate with its input domain, the search bounds, the encoding, or the result classification that CEP-SMT-01 steps 2 to 4 require before execution. 30 uses the present-tense "are verified", which asserts a verification status stronger than E0 while 90 records all evidence as E0. The design also contains no THPCS Part VIII layer plan (TOBA, TMA, TAIE, Lean, Carcara, TTP packaging are unaddressed) and no dependency register mapping TTH identifiers to specification versions, which the THPCS specification-dependency clause requires of every production implementation.
- Impact: The profile citations are obligations without task definitions: an implementer cannot run them, and a reviewer cannot check them. The "are verified" phrasing in 30 asserts performed verification that no evidence record supports, which is exactly the loose evidence language CEP-SMT-01 section 10 prohibits.
- Correction: Add a verification plan section (in 90 or a new document): one row per cited obligation, each with target function, property predicate, input domain, bounds (steps, path conditions, loop iterations, solver time and memory), encoding and solver, and the evidence-class target. Reword 30 Invariant 2 in obligation form, for example "must be verified transactional at entry phase before the handler is declared conformant". Begin the TTH dependency register required by the THPCS specification-dependency clause.

### R1-R4-16: The IOMMU identity-mapping window is bounded too weakly; VT-d absence behavior is unspecified

- ID: R1-R4-16
- Severity: Medium
- Target: 50-io-completion, IOMMU paragraph; 70-boot, Algorithm steps 5 and 6
- Requirement: THPCS 14.1, 35.2; internal consistency with the 80 threat model (file contents attacker-controlled)
- Evidence: 50: "Identity mapping exists only between controller init and domain attachment during boot and is removed before the first user task runs." 70 performs root volume mount and init image verification at the Spawn phase, after KernelInit. The design does not state which devices are initialized inside the window, and does not require the window to close before any data-bearing device command. 50 says the IOMMU is "mandatory (Intel VT-d)" but no document states that boot is refused on platforms without it, in contrast to the explicit SMEP/SMAP refusal in 80 item 1.
- Impact: The stated bound ("before the first user task runs") is weaker than the init order requires and permits data-bearing storage reads, including reads of attacker-influenced disk content during mount and init image verification, to occur under an unrestricted DMA translation. A device fault during that window can write anywhere in physical memory, which is precisely the exposure the per-device domain control exists to bound. Platforms without VT-d have undefined behavior despite the "mandatory" claim.
- Correction: Strengthen the 50 invariant: each device's identity mapping is removed before the first data-bearing command issued to that device, and before root volume mount in particular; better, create the device domain and map its initial queues before the controller is enabled, eliminating the identity window entirely. Enumerate the devices initialized inside any remaining window. State that boot is refused with a declared message when VT-d is absent, mirroring the SMEP/SMAP rule.

### R1-R4-17: On-disk metadata validation and mount authority are unspecified

- ID: R1-R4-17
- Severity: Medium
- Target: 55-filesystem, Formal Definitions, Recovery, and `vol_mount`; 70-boot, Algorithm step 1 (boot config read)
- Requirement: THPCS 34.3
- Evidence: 55 Inode and ExtentTree are parsed from disk; the recovery rule is "take the root with the highest valid generation whose blocks all checksum correctly". No document specifies structural validation: extent bounds against device size, B+ tree depth caps, inode sanity, block type checks. `vol_mount(dev: Handle) -> Result<Handle, KErr>` has no stated authority requirement (which right or capability authorizes mounting). The ksboot boot config (path, PciAddr, bitmap) is read from the root volume and parsed with no stated field validation.
- Impact: crc32c detects accidental corruption; it provides no authenticity, since anyone who can modify blocks can recompute it, so it is not a validation mechanism against the declared attacker-controlled file contents. If any volume other than the fixed root volume is ever mounted (vol_mount exists in R1, and removable media arrives in R2), a hostile filesystem image reaches the parser with no specified bounds or type checks, violating THPCS 34.3 at this trust boundary. The mount authority question determines whether an unprivileged process can feed the kernel a crafted volume.
- Correction: Specify mount-time validation as an invariant set in 55: per-block type and generation checks, extent bounds against device geometry, tree depth and fan-in caps, inode size bounds, and rejection (treated as absent) on any failure. State the authority required for vol_mount (a write right on the block device handle, or an admin path). Declare explicitly that crc32c is accidental-corruption detection only and that on-disk authenticity is out of scope for the fixed root volume in R1, recorded as a limitation. Specify boot-config field validation in 70.

### R1-R4-18: Defense-in-depth decisions are unrecorded

- ID: R1-R4-18
- Severity: Medium
- Target: 80-security, Hardening baseline
- Requirement: THPCS 34.11, 0.3 (SHOULD deviations require recorded justification)
- Evidence: The hardening baseline covers SMEP, SMAP, W^X, KASLR, guard pages, and no-setuid. It is silent on stack protections (canaries), control-flow protections (IBT, shadow stack, kernel CFI), and hardened allocation policies, which THPCS 34.11 lists among the recommended measures. No justification or deferral record exists for the omissions.
- Impact: THPCS 34.11 is a SHOULD: an unrecorded omission is a deviation without the technical justification that THPCS 0.3 requires. The target matrix being Unknown is a valid reason to defer a CPU-dependent decision, but only if recorded as such.
- Correction: Add rows to the hardening baseline recording the decision for each 34.11 item: adopted, deferred pending target hardware (with the review tied to target matrix population), or rejected with a reason. Stack canaries and kernel CFI do not depend on the target matrix and should be decided now.

### R1-R4-19: Per-protocol network header validation is not specified

- ID: R1-R4-19
- Severity: Low
- Target: 52-network-stack, Algorithm step 3 and Invariant 2
- Requirement: THPCS 34.3
- Evidence: Invariant 2: "Every header field access is preceded by a bounds check against the validated received length." The design states the meta-rule but no per-protocol validation order: IPv4 IHL and total-length versus received length, IPv6 fixed header and extension-header chain traversal (per-header length fields and a chain bound), TCP data offset versus segment length and options parsing, and UDP length field versus received length are not enumerated. Fragment handling is declared minimal ("No fragmentation support beyond the IPv4 minimum") without stating what happens to IPv6 fragmented packets, which IPv6 requires to be handled or explicitly dropped.
- Impact: The meta-invariant is correct but not implementable or reviewable without the per-protocol check order; extension-header chains are the classic unbounded-loop location in receive paths.
- Correction: Add a validation table to 52: for each protocol layer, the fields checked, the order, the bounds expression, and the drop behavior, including an explicit extension-header chain bound and the IPv6 fragment policy (drop and count).

### R1-R4-20: KIF and KEF container naming is inconsistent

- ID: R1-R4-20
- Severity: Low
- Target: 70-boot, Formal Definitions; 25-process, KEF paragraph
- Requirement: internal consistency; doc standards precision
- Evidence: 70: "the kernel image is a signed KIF container". 25: "The KEF executable format carries a signature manifest over section records". If these are two formats, KIF is never defined anywhere; if one format, the names disagree.
- Impact: The trust-chain description in 70 refers to a container that no document defines, and the image-verification invariant in 80 refers only to "images" without distinguishing them.
- Correction: Either define KIF in 70 (or in a shared definitions section of 00) as the kernel container variant of KEF, or use one name for both and state that the same signed container format serves kernel and user images.

### R1-R4-21: The pipe writer timeout is declared but never stated

- ID: R1-R4-21
- Severity: Low
- Target: 60-ipc-sync, Pipes paragraph
- Requirement: THPCS 17.6
- Evidence: "A full pipe blocks the writer with a declared timeout; a read wakes writers." The timeout value, its default, and whether it is per-call or per-pipe are absent from every document.
- Impact: THPCS 17.6 requires wait operations to define timeout behavior; the behavior is referenced but the bound is not specified, so the pipe path cannot be implemented from the documents.
- Correction: State the default timeout value, its unit, whether it is settable at pipe creation, and the return value on expiry (KErr::TimeOut with no data consumed).

### R1-R4-22: THPCS Part IX contains no randomness-quality requirement

- ID: R1-R4-22
- Severity: Info
- Target: tether standard.md, Part IX (section 34); standards owner
- Requirement: THPCS 34 (gap); product inventory 5.3
- Evidence: THPCS section 34 covers threat models, input validation, constant-time behavior, secret handling, and logging, but contains no requirement for random-number quality: no entropy estimate model, no health testing, no fallback behavior. The product inventory requires "Random-number generation suitable for cryptography".
- Impact: R1-R4-10 could cite no THPCS section for entropy quality; the design must lean on the inventory claim alone. This is a standards gap, not a design defect.
- Correction: Recommend to the standards owner that THPCS Part IX add a randomness section covering entropy source qualification, estimate models, health testing, DRBG reseed policy, and fallback posture. Per the review protocol, this finding requires no action on the design documents.

## Reviewer R5: Claims, Qualification, and Documentation

### R1-R5-1: Unmodeled dependency cycle between process and filesystem breaks the layering invariant
- ID: R1-R5-1
- Severity: Critical
- Target: doc/25-process.md and doc/55-filesystem.md, Integration Points; doc/00-architecture.md, Formal Definitions and Invariant 1
- Requirement: THPCS 2.3; internal consistency with 00 invariant 1
- Evidence: 25 lists "Depends on: ... `55-filesystem.md` (image read)". 55 lists "Depends on: ... `25-process.md` (volume handles)" and "Depended on by: `25-process.md` (image loading)". This is a dependency cycle. The 00 layering places process in L1 ("L1 kernel core : frame allocator, virtual memory, scheduler, process, interrupt and time") and filesystem in L2, so the 25 to 55 edge points upward. 00 invariant 1 states "Dependencies point strictly downward in the layering ... An L1 component never calls an L2 component." No document models or justifies the cycle; THPCS 2.3 requires dependencies to be acyclic unless a cycle is explicitly modeled and justified.
- Impact: The layering invariant is false as written. Freezing this design locks a graph in which process spawn needs the filesystem to read images while the filesystem needs process handles for volumes; component isolation, init ordering, and any CI layer check fail on the first commit.
- Correction: Invert the image-read edge. Define in 25 an input interface, for example `ImageSource` with a section-read operation, passed as a parameter into `process_spawn`; the spawn syscall handler in 30 (which already fronts both components) supplies `fs_read` as the implementation. Remove 55 from the Depends on list of 25; 55 keeps its downward dependency on 25. The cycle and the upward edge both disappear and 30 becomes the declared composition point.

### R1-R5-2: Performance contract schema omits fields THPCS 40.1 mandates
- ID: R1-R5-2
- Severity: Critical
- Target: doc/90-performance-contracts.md, Formal Definitions and register rows
- Requirement: THPCS 40.1; THPCS Appendix F
- Evidence: `PerfContract` carries id, component, objective ("a falsifiable statement with metric, tail, and target"), baseline, evidence, status. THPCS 40.1 requires each written performance contract to identify, among other items, the Tether execution context, the workload family and input distribution, the memory, stack, and code-size limits, and the determinism requirements. No field and no register row carries any of these; the row table columns are ID, Component, Objective, Baseline only. THPCS Appendix F supplies a complete contract template that the register does not use.
- Impact: The register is by its own abstract the performance contract artifact for the project. Executed as designed it produces contracts that cannot conform to 40.1, and later gates lose data they depend on: 41.3 acceptance has no resource limits to check, 41.5 has no code-size budget to weigh, and 41.6 requalification cannot detect a determinism regression because determinism was never recorded.
- Correction: Adopt the Appendix F field set in `PerfContract`: add context, workload_family, input_distribution, limits (stack, heap, code size), numerical contract where applicable, and determinism. Populate every existing row; where a field does not apply, record "not applicable" with a reason instead of omitting the field.

### R1-R5-3: ISR budget acceptance by percentile contradicts the worst-case rule
- ID: R1-R5-3
- Severity: Critical
- Target: doc/90-performance-contracts.md, row PC-40-1; doc/40-interrupt-time.md, Formal Definitions and Algorithm
- Requirement: THPCS 43.1, 43.4, 43.6
- Evidence: PC-40-1 reads "ISR budget compliance: p99.9 < 2 us per registered ISR". 40 declares "IsrBudget = 2_000 ns" and "The ISR runs with a 2 us budget", with work that does not fit deferred to the bucket, that is, treated as a hard bound. THPCS 43.1 states "A percentile, average, or maximum observed measurement MUST NOT substitute for a justified WCET bound."
- Impact: The qualification method substitutes a p99.9 measurement for the worst-case bound the design depends on. A release could pass with ISRs whose worst case exceeds 2 us up to one sample in a thousand; the deferral decision in 40 then rests on a bound that was never established, which is technically unsound for a hard budget.
- Correction: Change PC-40-1 acceptance to a justified WCET bound per registered ISR: the registration path in `irq_register` requires a declared worst-case path argument (bounded loop inventory, blocking bounds per THPCS 43.5), qualification verifies it by machine-code inspection (THPCS Appendix I) and records it per 43.6, and the p99.9 distribution is retained as supporting evidence only. Acceptance is: WCET bound at or under 2 us.

### R1-R5-4: Baseline BR-1 is unexecutable as designed and partly self-contradicted
- ID: R1-R5-4
- Severity: High
- Target: doc/90-performance-contracts.md, Algorithm (Baseline set), Invariants, Known Limitations
- Requirement: THPCS 40.3, 40.10; internal consistency
- Evidence: The baseline text says "same benchmark binaries where the ABI allows; Keystone-side ports are compiled with the Tether toolchain at the recorded flags". R1 has no Linux or POSIX compatibility (00: "A POSIX compatibility environment is a non-goal for R1"; 30 defines a native Tether ABI), so the "where the ABI allows" clause is vacuous: no Linux binary can execute on R1. The Known Limitations section then states "until the port method is recorded, throughput comparisons between systems are not valid and are not made", while all seventeen rows carry Baseline BR-1, including throughput row PC-50-2 and boot row PC-70-1. The schema comment "baseline: BaselineId, // comparison target, never empty" forbids the honest answer for rows whose objective is not baseline-relative. No owner or milestone is attached to producing the port method.
- Impact: Qualification step 3 cannot execute for any row as specified. Either rows lose their baseline (violating the schema and THPCS 40.3) or comparisons are made that the register itself declares invalid, violating 40.10's requirement that a claim state an exact baseline.
- Correction: Design the port method now in 90: a named benchmark corpus maintained as dual-target source (Tether and C), compiled per side with recorded toolchains and flags; a null-benchmark harness overhead calibration measured on both systems and subtracted from latency figures; a declared comparability class per row (kernel-path latency comparable, user-code-dominated throughput not comparable). Amend the baseline rule to permit "none (device-relative)" with a recorded reason, and assign PC-50-2 and PC-70-1 that value with reasons (device ceiling; boot is measured against its own objective).

### R1-R5-5: Qualification set contains no representative workload
- ID: R1-R5-5
- Severity: High
- Target: doc/90-performance-contracts.md, register rows
- Requirement: THPCS 40.2
- Evidence: All seventeen rows are single-operation microbenchmarks (one frame alloc, one fault, one context switch, one syscall, one 4 KiB read, one fsync, one boot). THPCS 40.2: "Benchmarks MUST use representative workloads. Tiny synthetic inputs MAY be useful for diagnosis but MUST NOT be the sole basis for production qualification." No composite or application-level workload family is declared anywhere, and 90 invariant 4 makes these rows the release gate.
- Impact: System-level effects are invisible to qualification: cross-component lock contention, allocator fragmentation under mixed load, timer heap behavior with thousands of timers, page cache and ring interaction under concurrent network and storage traffic. A release could qualify while regressing every real workload.
- Correction: Add at least three composite workload rows with declared input distributions: a build-like mixed CPU and filesystem load across N processes, a network request-response stream with concurrent storage I/O, and a multi-process console session replay. Attach the regression thresholds required by THPCS 41.4 (see R1-R5-8) to the composite rows, and state that micro rows are diagnostic.

### R1-R5-6: Coverage table asserts designs that do not exist and silently omits inventory sections
- ID: R1-R5-6
- Severity: High
- Target: doc/00-architecture.md, Integration Points (Product inventory coverage table)
- Requirement: internal consistency; documentation standard section 1 (completeness); doc/95-review-protocol.md (freeze gates implementation)
- Evidence: The table states "Init and service manager designed" (sections 18, 19), "Text console shell in R1" (section 20), and "Structured log and boot record in R1" (section 31). No document in doc/ designs init's behavior beyond the spawn grants in 70, a service manager, a shell, or the structured log; 55 references "the shell and service manager (user space)" and 70 and 80 write to "the structured log" purely as external dependents. The console device itself (the asset 80's threat model protects, and the handle 25 grants to init) has no owning document. Additionally, the table titled "Product inventory coverage for R1" has no row at all for inventory sections 14, 17, 21, 22, 24, 25, 27, 28, 29, 30, 32, 34, 36, 37, and 38, so coverage cannot be audited for them.
- Impact: R1's defining user-facing surfaces cannot be implemented from this design, and per 95 a frozen design gates implementation funding, so the milestone cannot be executed as scoped. The table misleads the freeze decision in both directions: false "designed" claims and silent omissions.
- Correction: Either add design content before freeze (an init and service manager section, a shell section, a structured log owner, a console driver owner, each with the seven-section structure or a row in a new user-space document) or change the dispositions to "not designed in R1; deferred" and shrink the R1 milestone claim accordingly. Add rows for every omitted inventory section with an explicit disposition (designed, deferred to Rn, or non-goal).

### R1-R5-7: The multi-user milestone claim has no supporting design
- ID: R1-R5-7
- Severity: High
- Target: doc/00-architecture.md, Formal Definitions (milestones); README.md, Scope
- Requirement: THPCS 0.7 (traceability of claims); product inventory sections 5.2 and 19
- Evidence: 00: "R1 (this design) is a multi-user text-console system". README: "R1 is a multi-user text-console system". The only principal model in the design is 80's `Principal = struct { pid, caps: CapSet }`, which has no user identity. No document designs accounts, credential verification, login, sessions, or any per-user construct; 25 invariant 3 grants init a fixed boot set with "no ambient authority and no setuid mechanism". The coverage table defers only "full account UI" to R3, implying an account model exists; none does.
- Impact: The headline R1 claim is not traceable to any designed mechanism. Either the claim is false or a required component is missing from the design set that is being frozen.
- Correction: Either rename the milestone in 00 and the README to "multi-process, capability-isolated text-console system", or add a minimal account design (local account record, credential verification, session creation per inventory 5.2) as a component document before freeze.

### R1-R5-8: No regression thresholds are defined
- ID: R1-R5-8
- Severity: High
- Target: doc/90-performance-contracts.md, Algorithm and Invariants
- Requirement: THPCS 41.4
- Evidence: Absence. 90 defines objectives, acceptance, and requalification triggers (41.6), but no acceptable regression thresholds for critical workloads appear in 90 or any other document. THPCS 41.4: "The project MUST define acceptable regression thresholds for critical workloads. A gain in one workload MUST NOT conceal an unacceptable regression in another declared workload."
- Impact: At the first post-qualification change there is no defined disposition for a measured regression: no threshold separates acceptable noise from a blocking regression, and a large gain on one row can mask a regression on another with no rule to stop it.
- Correction: Add a threshold table to 90: per composite workload row, a regression above a stated percentage on p50 or p99 blocks acceptance of the change; per micro row, a larger stated tolerance with a recorded-justification path; and an explicit rule that no aggregate score may trade a gain on one row against a regression on another.

### R1-R5-9: No test, fuzz, or build-configuration design exists; coverage row 35 is misattributed
- ID: R1-R5-9
- Severity: High
- Target: doc/00-architecture.md, coverage table row for section 35; doc/90-performance-contracts.md
- Requirement: THPCS 37.1, 38.1, 38.5, 27.1; product inventory section 35
- Evidence: The coverage table states "Testing and qualification | 35 | Specified in `90-performance-contracts.md`", but 90 specifies performance measurement and qualification only; it contains no unit, integration, conformance, or failure-path test design (37.1, 37.3), no fuzz targets (38.1) for the parsers the design itself declares (ACPI tables in 70, KEF manifests in 25, network headers in 52, KS-FS metadata in 55, the frame allocator in 10), and no build-configuration matrix (27.1 requires six distinct configurations). THPCS 38.5: "Critical parsers and memory-management components MUST have a defined fuzzing budget in continuous integration or release qualification."
- Impact: Implementation starts with no test architecture; the 38.5 obligation has no owner, no budget, and no artifact; the coverage claim is inaccurate and the freeze decision is made against a false statement.
- Correction: Add a test and qualification infrastructure section (in 90 or a new document): named fuzz targets per parser and allocator with CI budgets and seed retention per 38.4, the per-component conformance suite inventory, failure-path test obligations per 37.3, and the build configuration matrix per 27.1. Correct the coverage row to point at it.

### R1-R5-10: The boundary between a design parameter and a performance claim is undefined
- ID: R1-R5-10
- Severity: Medium
- Target: doc/90-performance-contracts.md, Invariant 1; component documents containing timing constants
- Requirement: internal consistency; THPCS 40.10
- Evidence: 90 invariant 1: "Every performance number in any document or commit message traces to a row in this register by ID." Component documents contain timing numbers that trace to no row: 20 has the 750 us slice floor and the 950 ms RT throttle window; 40 has the 2 ms drain budget, the 1 ms publication interval, and the 200 ns skew threshold; 80 has the 64 MiB reserve. Only the ISR budget (PC-40-1) and the boot objective (PC-70-1) are registered. No document defines which numbers count as performance numbers.
- Impact: The invariant is either violated by the current documents or unenforceable. Because the boundary is arbitrary, a future document can state an unmeasured performance target as a "parameter" and escape the register, which is exactly what 00 invariant 6 and 90 invariant 3 exist to prevent.
- Correction: Define in 90's Formal Definitions: a performance claim is a measured or objective value of a register metric (latency, throughput, boot time, budget compliance); capacity, policy, and threshold constants are design parameters recorded in component Formal Definitions and are excluded from the register. Reword invariant 1 accordingly, and add a rule that any timing constant that functions as an acceptance bound must have a row.

### R1-R5-11: Candidate-set obligation is not bound per contract; the solver-generated row is omitted
- ID: R1-R5-11
- Severity: Medium
- Target: doc/90-performance-contracts.md, Algorithm step 2
- Requirement: THPCS 41.2 and Appendix B
- Evidence: Step 2 says "Implement the candidate set per THPCS Appendix B (reference, O2, O3, LTO, PGO where applicable, unsafe, intrinsic, assembly, joint) and record which rows are applicable with reasons for the rest." The enumeration names nine of the eleven Appendix B rows; SMT-CANDIDATE (solver-generated) and ASM-A64 are absent. No artifact maps contract IDs to the candidates each must produce, so the "recorded technical reason" that Appendix B requires for not-applicable rows has no home, and nothing states when, relative to implementation, the candidate set must exist.
- Impact: At implementation time candidate-set production is discretionary; a component can ship with only the reference row and still satisfy the register as written, and conformance to 41.2 cannot be audited.
- Correction: Add a candidate matrix to 90: rows are contract IDs, columns are the eleven Appendix B candidates, cells are required or not-applicable with a reason field. Include SMT-CANDIDATE with an explicit supported or not-supported decision for the workbench, and ASM-A64 as not-applicable for R1 with the x86-64-only rationale.

### R1-R5-12: No release evidence set is defined and the R1 release status is ambiguous
- ID: R1-R5-12
- Severity: Medium
- Target: doc/00-architecture.md, doc/90-performance-contracts.md, doc/80-security.md
- Requirement: THPCS 48.1, 47.5, 48.3
- Evidence: THPCS 48.1 requires a release to include ten evidence classes. No project document maps them to producing artifacts: 90 covers only performance qualification records; 80 references "the release process (security review gate)" without defining it; 00 defers to "the release process defined by THPCS Part XIII" with no project artifact. No vulnerability response process exists (47.5), no rollback or recovery procedure (48.3) exists before R2, and no update or security-fix delivery mechanism is designed in any milestone before R2, although the product inventory section 39 lists "a way to deliver security fixes" as required for a usable system. Nothing states whether R1 is a shipped release or an engineering milestone.
- Impact: If R1 is deployed, 47.5, 48.1, and 48.3 are all unmet and unowned. If R1 is an engineering milestone, the release-qualification language in 90 and 80 is unscoped and the recovery deferral to R2 is being read as a product statement.
- Correction: Add a release evidence section to 00 mapping each 48.1 item to its producing artifact and owner (determinism and WCET records come from the R1-R5-3 fix; security review status from 80's gate; and so on). Declare R1's status explicitly. If R1 ships, add the 47.5 vulnerability process and a fix-delivery design row; the recovery deferral to R2 then needs its own design row before deployment.

### R1-R5-13: Register lacks rows for hot paths in process, IPC, and security; no criticality criterion
- ID: R1-R5-13
- Severity: Medium
- Target: doc/90-performance-contracts.md, register rows; doc/00-architecture.md, Invariant 3
- Requirement: THPCS 40.1; internal consistency with 00 invariant 3
- Evidence: 00 invariant 3: "Every performance-critical component has a row in the performance contract register before it is implemented." There is no row for handle-table lookup in 25 (on the path of the 60 ns syscall objective PC-30-1), no row for futex wait and wake or event set in 60 (the primary user synchronization primitive, and the wake path beneath PC-20-2), and no row for Ed25519 image verification in 80 (which gates the 400 ms boot objective PC-70-1 and every spawn) or for `getrandom`. No document defines the criterion that makes a component performance-critical.
- Impact: 25, 60, and 80 can be implemented without contracts, violating 00 invariant 3 by omission, and the boot objective silently depends on an unregistered and unbounded component (signature verification).
- Correction: Add rows (for example PC-25-1 handle lookup p50, PC-60-1 futex wake-to-parked p99, PC-80-1 Ed25519 verify time per MiB) or record the determination that a component is not performance-critical with a reason in the register; define the criticality criterion in 00 or 90.

### R1-R5-14: Integration Points lists do not mirror; the syscall document contradicts its own signature list
- ID: R1-R5-14
- Severity: Medium
- Target: doc/30-syscall-abi.md, doc/50-io-completion.md, doc/52-network-stack.md, doc/40-interrupt-time.md, doc/70-boot.md, doc/10-frame-allocator.md, doc/15-virtual-memory.md, doc/20-scheduler.md, doc/25-process.md, doc/60-ipc-sync.md, Integration Points sections
- Requirement: documentation standard section 3.6; internal consistency
- Evidence: The dependency lists are asymmetric or incomplete in at least eight places: (a) 30's Depends on lists only 20, 15, and 40, while its own boundary signature list includes sys_process_spawn (25), sys_io_submit and sys_io_wait (50), sys_socket_ops (52), sys_wait_ops and sys_grant_ops (60), and sys_getrandom (80); (b) 50's algorithm "wake[s] waiters via the ring's event handle" but its Depends on list omits 60 (events) and 20 (wake); (c) 20's Depended on by lists 50, which does not list 20; (d) 52's Depends on omits 60 although it wakes socket readable events and 60 lists 52 as a dependent; (e) 40's Depends on omits 70 although 70 lists 40 as a dependent for MADT and HPET data; (f) 10's Depended on by omits 52 and 60, both of which list 10; (g) 15's Depended on by omits 80, which lists 15; (h) 25's Depended on by omits 55 and 80, both of which list 25.
- Impact: The init-order table in 70 and the layering check in 00 cannot be derived from the integration sections; implementers will discover hidden dependencies at integration time, and the mirror errors mask the true fan-in of the scheduler and handle table.
- Correction: Regenerate every Integration Points section from a single machine-checked dependency graph kept alongside the design; add a mirror check (every edge appears in both lists) to the documentation enforcement pipeline, and drive 70's init order table from the same graph.

### R1-R5-15: The L0 layer has no owning document and the IPI primitive is undefined
- ID: R1-R5-15
- Severity: Medium
- Target: doc/00-architecture.md, Formal Definitions (layering); doc/40-interrupt-time.md and doc/15-virtual-memory.md, Integration Points
- Requirement: documentation standard section 3.6; internal consistency
- Evidence: 00 declares "L0 arch : paging entry, context switch, atomic and barrier primitives, per-CPU areas", but no document in doc/ owns these primitives. 40 depends on "00-architecture.md (L0 primitives: IPI, per-CPU areas)", yet 00 defines no primitives, only the layering. 15 depends on "40-interrupt-time.md (IPI mechanism)" and 20 needs "reschedule IPIs", yet 40's published signatures (irq_register, timer_arm, timer_cancel, clock_read, defer) contain no IPI operation. Additionally, the declared L0 contents overlap L1 ownership (context switch is owned by 20, page tables by 15), and the layering assigns no layer to documents 30, 70, and 80.
- Impact: The shootdown IPI (15), reschedule IPI (20), per-CPU areas, and atomics are load-bearing mechanisms with no defined interface or owner; implementation of three components blocks on an artifact that does not exist.
- Correction: Either add an L0 primitives document owning per-CPU areas, atomics and barriers, IPI send and acknowledge (with exact signatures), and the context-switch core, or reassign each L0 item to an existing component and correct 00's layer definition. Assign layers (or an explicit cross-cutting designation) to 30, 70, and 80.

### R1-R5-16: Big-O complexity statements are missing from most Algorithm sections
- ID: R1-R5-16
- Severity: Medium
- Target: doc/00-architecture.md, doc/25-process.md, doc/30-syscall-abi.md, doc/40-interrupt-time.md, doc/50-io-completion.md, doc/52-network-stack.md, doc/55-filesystem.md, doc/60-ipc-sync.md, doc/70-boot.md, doc/80-security.md, doc/90-performance-contracts.md, doc/95-review-protocol.md, Algorithm sections
- Requirement: doc standards section 3.4
- Evidence: Section 3.4 requires the Algorithm section to "State the time and space complexity using Big-O notation." Only 10, 15, and 20 state any time complexity (10: "O(max_order) ... the magazine path is O(1)"; 20: "Enqueue and dequeue are O(log n) tree operations"), and no document states space complexity. The handle lookup in 25, the timer heap operations in 40, the submission path in 50, the header parse in 52, the extent tree operations in 55, and the bucket operations in 60 all lack stated bounds.
- Impact: Complexity is a design property that the register's latency objectives presuppose (the p50 objectives for schedule and fault paths are only achievable if the pick and lookup paths are logarithmic or constant); without stated bounds, reviewers and implementers cannot check the objectives against the algorithms, and the structure rule is violated in twelve of fifteen documents.
- Correction: Add a complexity statement to every Algorithm section (for example 40: heap insert and extract O(log n), drain amortized O(k); 55: extent lookup and insert O(log n); 50: submission O(n) in batch size with O(1) per entry; 25: handle lookup O(1)) and space bounds where structures are sized. For process documents where complexity is not meaningful (95, 90), record "not applicable" rather than silence, or request an exception clause from the standards owner.

### R1-R5-17: Installation process is silently missing; row 23 conflates signing with packaging
- ID: R1-R5-17
- Severity: Medium
- Target: doc/00-architecture.md, coverage table row for sections 23 and 33; doc/70-boot.md; doc/55-filesystem.md
- Requirement: product inventory section 39 ("Installer or documented installation process" is required); documentation standard section 1 (completeness)
- Evidence: The coverage table maps section 23 to "Signed image model in R1", but image signing is integrity verification, not packaging or installation. No document designs how the system is placed on a machine: ksboot enrollment, disk layout, partition table support (absent everywhere; 70's KsbootConfig declares a whole NVMe controller as the root volume), or initial KS-FS volume creation tooling. The product inventory lists an installer or documented installation process as required for a usable system.
- Impact: R1 cannot be installed or reproduced on target hardware from the design; the first integration milestone has no defined entry procedure, and the coverage row misleads the reader about section 23 coverage.
- Correction: Add an installation design row: declared disk layout (whole-device or GPT), ksboot installation and Secure Boot key enrollment steps, and the initial volume creation tool, or a documented manual installation procedure in 70's Known Limitations with the coverage row corrected to "installation process: documented manual procedure" or "deferred".

### R1-R5-18: Interrupt and NMI stack budgets are undeclared
- ID: R1-R5-18
- Severity: Medium
- Target: doc/40-interrupt-time.md, Algorithm (interrupt entry); doc/80-security.md
- Requirement: THPCS 5.9; documentation standard section 3.3
- Evidence: 40's entry stub "switches to the interrupt stack if nesting depth is 0" and 40's Known Limitations assign NMI to the watchdog, but no document declares the interrupt stack size, an NMI stack, or the x86-64 IST mechanism. 30 and 80 declare only the 16 KiB per-CPU kernel stacks. THPCS 5.9 requires dynamic stack use to have a verifiable upper bound checked against the target's stack budget.
- Impact: Stack sizing is a boot-critical parameter; without declared interrupt and NMI stacks, the guard-page and overflow analysis in 80 is incomplete and the entry path cannot be implemented. (Joint disposition with R1 and R3 suggested, since the entry trampoline and IST layout cross their surfaces.)
- Correction: Declare in 40's Formal Definitions the interrupt stack and NMI stack sizes with guard pages, the IST assignments for NMI and double fault, and the per-vector nesting policy; record the worst-case ISR stack depth as part of the R1-R5-3 WCET record.

### R1-R5-19: Process frame quota has no value and no setter
- ID: R1-R5-19
- Severity: Medium
- Target: doc/25-process.md, Formal Definitions and Integration Points
- Requirement: documentation standard section 3.3 (domain and range of all fields); internal consistency
- Evidence: `Process.quota` is commented only as "frame budget, handle budget". The handle budget is 4096 (Known Limitations), but the frame budget has no default, no range, and no assignment path: `process_spawn(path, args, grants)` takes no quota parameter, and no boot configuration field carries one. 80's OOM policy is defined in terms of "the largest quota overshoot ratio", which requires quotas to exist and be set.
- Impact: Spawn cannot be implemented without an arbitrary constant chosen at coding time, and the OOM kill policy in 80 references a mechanism that has no defined value source. (Primary ownership is R2's memory surface; recorded here for coverage and joint disposition.)
- Correction: Define the default frame quota, its range, and its setter (a spawn parameter inherited from the spawner's remaining quota, or a boot-config value for init), and record it in 25's Formal Definitions.

### R1-R5-20: Invariants lack stated violation behavior
- ID: R1-R5-20
- Severity: Low
- Target: multiple documents, Invariants sections (for example 20 invariant 3, 40 invariant 3, 50 invariant 1)
- Requirement: doc standards section 3.5
- Evidence: Section 3.5: "Violation of an invariant must result in a panic or a well-defined error state." Many invariants state no violation behavior: 20 invariant 3 (lock ordering) has no detection or failure statement, 40 invariant 3 (ISR discipline) likewise, and 50 invariant 1 (ring monotonicity) states no check. Some invariants are enforced with defined errors (10, 25, 30) and 60 invariant 5 explicitly declares itself a documented limitation rather than an enforced invariant, so the design already uses several enforcement classes without naming them.
- Impact: Invariants without a violation behavior are untestable per THPCS 37.2 and leave implementers to guess whether a breach panics, returns an error, or is an audit finding.
- Correction: Annotate every invariant with an enforcement class: runtime-checked panic, runtime-checked error, construction-enforced with the verifying analysis named, or audit-only. This satisfies section 3.5 and directly feeds the test design required by R1-R5-9.

### R1-R5-21: Register definition precision: EnvRecord undefined, sample count misattributed, measurement integrity not elaborated
- ID: R1-R5-21
- Severity: Low
- Target: doc/90-performance-contracts.md, Formal Definitions and Algorithm
- Requirement: doc standards section 3.3; THPCS 40.4, 40.7
- Evidence: `Claim = struct { contract: ContractId, measured: Dist, env: EnvRecord }` uses `EnvRecord`, which is never defined; its contents are only implied by a reference to THPCS 40.9. The comment "n >= 30 per THPCS 40.4" attributes the count to a section that requires repeated trials but sets no number; 30 is the register's own policy choice. Algorithm step 3 elaborates 40.4, 40.5, 40.8, and 40.9 mechanics but relies on a blanket "per THPCS section 40" for 40.7 (dead-code elimination prevention, harness review for overhead and bias).
- Impact: The environment record, the artifact 40.9 makes mandatory, has no defined fields; a reader may believe the standard itself mandates 30 trials; and the harness-integrity obligations are the ones most likely to be missed in a from-scratch measurement harness.
- Correction: Define EnvRecord with the 40.9 fields (CPU model and stepping, microcode, memory configuration, environment, compiler, LLVM, linker, flags, target features, input, harness revision); reword the comment to "n >= 30 (register policy; THPCS 40.4 requires repeated trials)"; and add the 40.7 obligations to step 3 explicitly (anti-elimination harness pattern, reviewed harness overhead).

### R1-R5-22: Non-dependency content is placed inside Formal Definitions and Integration Points of the architecture document
- ID: R1-R5-22
- Severity: Low
- Target: doc/00-architecture.md, Formal Definitions and Integration Points
- Requirement: doc standards sections 3.3 and 3.6
- Evidence: Section 3.3 is for "core data types" but 00's Formal Definitions also contain the target matrix and the milestone paragraph; section 3.6 is a "precise description of dependencies" but 00's Integration Points also contain the product inventory coverage table; 00 declares no boundary signatures and does not say why (95, by contrast, states "Signatures at the boundary: none").
- Impact: The exact-structure rule is bent in the entry document, which sets precedent for the rest of the directory, and the coverage table has no sanctioned home, which contributed to R1-R5-6 going unnoticed.
- Correction: State "Signatures at the boundary: none (policy document)" in 00, and either request an annex allowance from the standards owner for cross-cutting tables (target matrix, milestones, coverage) or move the coverage table to a scope document whose purpose it is.

### R1-R5-23: Formal Definitions contain entries that are not valid signatures and boundary types are undefined
- ID: R1-R5-23
- Severity: Low
- Target: doc/30-syscall-abi.md, doc/55-filesystem.md, doc/15-virtual-memory.md, doc/25-process.md, doc/60-ipc-sync.md, doc/20-scheduler.md, Formal Definitions and Integration Points
- Requirement: doc standards section 3.3
- Evidence: 30 defines "CopyIn = enum-checked accessor over user memory:" followed by a function, which is prose in a definition position, not a struct or enum signature. 55 contains "ctime, mtime: u64" (two field names in one slot) and "Block = 4096 bytes" (a value where a type is required). Boundary signatures use types that no document defines: `VRange` and `FileId` (15), `GrantId` (25, 60), `TaskConfig`, `TaskParam`, and `WakeFlags` (20).
- Impact: The definitions cannot be mechanically checked against implementations, and cross-module signatures reference types with no owner, so two implementers can invent different representations of the same boundary type.
- Correction: Correct the malformed entries, and define every boundary type either in the owning document's Formal Definitions or in a shared identifier block in 00 (which already defines CpuId, FrameId, TaskId, Handle, PciAddr, KErr; extend it with VRange, FileId, GrantId, and the configuration structs).

### R1-R5-24: Freeze rule leaves verification-round outcomes undefined
- ID: R1-R5-24
- Severity: Low
- Target: doc/95-review-protocol.md, Algorithm (freeze rule)
- Requirement: internal consistency of the protocol
- Evidence: "The next and final round is verification-only: reviewers confirm each previous finding's disposition is real in the text, and no new findings are raised beyond Low or Info. The freeze record lists all open findings and their severities." The protocol does not define the outcome if a verification-round reviewer finds a disposition not actually applied, or raises a finding of Medium or higher; and "open finding" is never defined (whether a dispositioned finding can remain open, and which severities may remain open in a frozen record).
- Impact: A verification round that surfaces a real problem has no defined exit: continuing contradicts "final round", and freezing anyway contradicts the freeze rule's intent.
- Correction: Define: a verification-round finding above Info, or a disposition found not applied, reopens a full round with outcome Continue; "open" means disposition Rejected or Applied with a recorded follow-up; a revision may freeze only with zero open Critical and High findings, and the freeze record lists open Medium and Low findings with owners.

### R1-R5-25: Severity ladder omits the likelihood dimension and implementation-phase classification rules are absent
- ID: R1-R5-25
- Severity: Low
- Target: doc/95-review-protocol.md, Formal Definitions (Severity)
- Requirement: THPCS 52.1
- Evidence: THPCS 52.1: "Findings SHOULD be classified as critical, high, medium, low, or informational according to impact and likelihood. The project's classification rules MUST be documented." 95's Severity definitions match the five classes but are impact-only; no likelihood criterion exists. 95's rules also govern design review only; no document extends classification rules to implementation-phase compliance findings under THPCS Part XIV.
- Impact: When implementation begins, THPCS 52 findings will be classified under rules that do not satisfy the documented-rules requirement's likelihood dimension, and the design-review ladder will be silently reused outside its scope.
- Correction: Add a likelihood axis to the severity rules (for example, Critical requires high impact; likelihood separates High from Medium within equal impact) and add a short section defining classification rules for implementation-phase audit findings, satisfying 52.1.

### R1-R5-26: README style and toolchain traceability
- ID: R1-R5-26
- Severity: Low
- Target: README.md
- Requirement: doc standards section 1 and section 2; THPCS 0.7 and 26.1
- Evidence: The opening line "is made ONLY by the tether programming language, ATP, SMT, AND ITP solvers" is a sentence fragment with emphasis capitals and an undefined acronym (ATP). The toolchain pointer is an unpinned repository URL; THPCS 26.1 requires exact toolchain revisions, and the THPCS Document Control requires a dependency register mapping referenced Tether identifiers to exact revisions, neither of which the README or any document begins.
- Impact: The project's front page violates the documentation standard it cites, and the toolchain identity is not traceable, which THPCS treats as a hard requirement for every build record that will follow.
- Correction: Rewrite the line as a plain statement (implementation language: Tether; verification: SMT and interactive theorem proving per CEP-SMT-01), and pin the compiler dependency to an exact revision or commit in a dependency register entry referenced from the README.

### R1-R5-27: Two stray non-rule lines in the documentation standard
- ID: R1-R5-27
- Severity: Info
- Target: doc standards.md, section 2 (Prohibited Elements)
- Requirement: doc standards section 1 (objectivity); doc/95-review-protocol.md Known Limitations (the protocol has no authority over standards)
- Evidence: The prohibited-elements list contains two lowercase sentences that read as personal process remarks addressed to a reader rather than documentation rules; one contains a grammatical error. Neither is stated as a rule, neither is enforceable by review or tooling, and both conflict with the section 1 objectivity principle the rest of the document applies.
- Impact: The standard's authority and machine-checkability are weakened at its most-cited section.
- Correction: Recommend to the standards owner that both lines be deleted. Recorded as Info because changing a standard is outside this protocol's authority.

## Dispositions (spec owner)

All 108 findings received a disposition. 106 Applied or AppliedRedesign; 2 Rejected (both are standards gaps recorded as Info with recommendations to the standards owner, per the protocol's Known Limitations).

| Finding | Disposition | Applied in revision 2 |
|---|---|---|
| R1-R1-1 | AppliedRedesign | 20, 40: rq lock declared task-context-only, ISRs never acquire it, tick handler only accounts and arms; timer heap lock declared interrupt-disabling local (THPCS 17.4); balancing moved to task context |
| R1-R1-2 | AppliedRedesign | 15: PTE install by compare-and-swap, loser frees its copy and skips the reference drop; linearization point stated; joint with R1-R2-4 |
| R1-R1-3 | AppliedRedesign | 20: full EEVDF machinery (per-rq virtual clock, ve carried across sleeps, vd recomputed at enqueue, augmented tree O(log n) pick, eligibility rule); vruntime deleted |
| R1-R1-4 | AppliedRedesign | 20: token-bucket sliding window, running RT evicted at exhaustion, deadline armed to exhaustion instant when RT runs with Fair runnable |
| R1-R1-5 | AppliedRedesign | 20, 40, 50: per-CPU kernel worker tasks drain buckets; ISR never wakes or locks; CQE publication and wake run in the worker; return-to-user drain removed; housekeeping sentence corrected |
| R1-R1-6 | Applied | 40: invariant restated as per-CPU non-decreasing with the declared 200 ns cross-CPU tolerance; resync forward-only |
| R1-R1-7 | Applied | 05, 20: TaskCtx publication protocol (on-CPU flag, wake defers enqueue); XSAVE sizing note |
| R1-R1-8 | AppliedRedesign | 15, 05, 60: cross-AS shootdown by INVPCID per PCID in the IPI handler; revocation integrated |
| R1-R1-9 | Applied | 20: safe points, cancellation, quiescence counter, tickless entry declined with pending waiters, preempt counter; referenced by 25, 30, 60 |
| R1-R1-10 | AppliedRedesign | 90: PC-40-1 split into a WCET bound row and a distribution row; acceptance by justified bound |
| R1-R1-11 | Applied | 40: NMI subsection with rules, NMI-safe buffers, watchdog heartbeat |
| R1-R1-12 | AppliedRedesign | 20: schedule() rewritten with explicit lock states and an atomic two-lock pull |
| R1-R1-13 | Applied | 20: invariant 3 restated as trylock-only secondary acquisitions, deadlock-free by construction |
| R1-R1-14 | AppliedRedesign | 15: shootdown rewritten (shared batch descriptor, IPI-carried pointer, ack counter, no AS lock during wait, threshold full flush); joint with R1-R2-5 |
| R1-R1-15 | AppliedRedesign | 40: migration removed, idle CPU keeps its heap and arms the local deadline; TimerId and OnIdle defined; target generalized |
| R1-R1-16 | Applied | 40: vectors 32..=254; in-service blocking replaces masking; per-vector masking via the MSI-X table only |
| R1-R1-17 | Applied | 20: invariant 4 restated with the earlier-vd preemption exception |
| R1-R1-18 | Applied | 15: PCID lifecycle (teardown flush, LRU steal on exhaustion); joint with R1-R2-11 |
| R1-R1-19 | Applied | 20: load metric, per-level thresholds, busiest excludes local, affinity rules |
| R1-R1-20 | Applied | 30: premise deleted, all user pointers revalidated after a park |
| R1-R1-21 | Applied | 25: lookup lock-free with atomic increment and generation recheck; wording corrected |
| R1-R1-22 | Applied | 05: ipi_resched and ipi_shootdown signatures declared |
| R1-R2-1 | AppliedRedesign | 15: fault handler fills the frame before the PTE install; 10 stays fill-free; PC-10-1 unchanged |
| R1-R2-2 | AppliedRedesign | 10: 4 MiB-aligned core spans plus non-coalescing edge pools; in-domain buddy check added |
| R1-R2-3 | AppliedRedesign | 10: single atomic refcount in FrameMeta, free guard by compare-and-swap, state transition table, SharedFrame redefined as a typed handle |
| R1-R2-4 | AppliedRedesign | 15: joint with R1-R1-2 |
| R1-R2-5 | AppliedRedesign | 15, 20, 40, 05: joint with R1-R1-14 plus atomic AS.cpus, switch updates the bitmap, flush-pending flag |
| R1-R2-6 | AppliedRedesign | 15, 60, 55: max perm stored per region at map time; mprotect and mmap intersect; grants restricted to r and w in R1 |
| R1-R2-7 | Applied | 15, 55, 60, 25: reference ownership per kind; revoke-before-unmap in the teardown order |
| R1-R2-8 | AppliedRedesign | 15, 25: private flag on file regions; image sections copied into private anonymous frames at load; writable file mappings require the write right |
| R1-R2-9 | AppliedRedesign | 50: kernel-private authoritative index copies; user-published indices validated; violation returns KErr::Invalid with a logged counter |
| R1-R2-10 | AppliedRedesign | 25: image sections private-copied after verification, charged to the process quota; joint with R1-R4-1 |
| R1-R2-11 | Applied | 15: joint with R1-R1-18 |
| R1-R2-12 | AppliedRedesign | 01, 70, 80: PCID and INVPCID added to the mandatory hardware table with boot refusal |
| R1-R2-13 | AppliedRedesign | 15: order-9 huge fault with full fill; COW splits first; pin splits the mapping first; diagnostic row PC-15-3 added |
| R1-R2-14 | Applied | 50: teardown ordering (ack, IOMMU unmap, IOTLB invalidate, pin drop); per-device IOVA arena; reset path; coherent DMA declared |
| R1-R2-15 | AppliedRedesign | 80, 55, 15: reclamation stages before the kill; page cache charged to the faulting process |
| R1-R2-16 | Applied | 15: higher-half direct map declared and registered in the unsafe operation register |
| R1-R2-17 | Applied | 15: tables allocated at map, whole tree freed at teardown only |
| R1-R2-18 | Applied | 10: preemption-disabled condition unified; Owned transition on pop; dma flag defined; live atomic; handoff initialization stated |
| R1-R2-19 | AppliedRedesign | 92: full CEP-SMT row set for the allocator; quiescence defined; identity includes magazines |
| R1-R2-20 | Applied | 91: false-sharing investigation recorded with a trigger and an owner |
| R1-R2-21 | Applied | 10: DomainStats fields defined; R1 control policy declared |
| R1-R3-1 | Applied | 30, 25: value space below 2^63 declared; slot retirement at gen 2^31 on a u48 generation; ReadySet a 63-bit mask with a 63-ring limit; error bits 16..62 zero |
| R1-R3-2 | AppliedRedesign | 30: normative entry contract (LSTAR stub sequence, FMASK, STAC/CLAC bounds, over-six rule, sysret canonicality, NMI window, no-unwind policy) |
| R1-R3-3 | AppliedRedesign | 30: ABI page split into a data page with a registered kernel RW alias and a code page; vaddr constants published; seqlock protocol written out |
| R1-R3-4 | AppliedRedesign | 25, 70: KEF completed (entry field, 4 KiB alignment at permission boundaries, PIC with a loader-applied bias); KASLR in ksboot; randomized load bias in spawn |
| R1-R3-5 | Applied | 30, 50: premise deleted; per-access validation; sibling-unmap race outcome defined |
| R1-R3-6 | AppliedRedesign | 50: PRP model corrected; PRP lists for arbitrary page counts; SGL an optimization |
| R1-R3-7 | AppliedRedesign | 50: validate, pre-pin all, advance head, submit; pre-head failure aborts atomically; post-head failures produce error CQEs |
| R1-R3-8 | Applied | 50, 52: all device-visible memory domain-registered with owners per class |
| R1-R3-9 | Applied | 52: offload matrix per protocol and direction, TX descriptor fields, loopback policy, fallback bound stated |
| R1-R3-10 | AppliedRedesign | 70: trampoline specified (SIPI vector, 16-bit stub, long-mode transition, timing, online timeout, CR3 handoff, identity removal) |
| R1-R3-11 | AppliedRedesign | 01, 70: consolidated mandatory hardware table with boot-time checks as an explicit early step |
| R1-R3-12 | AppliedRedesign | 05, 15, 40, 50, 52: L0 primitive names carry all ISA mechanisms; per-profile ordering claims; x2APIC MSR wording fixed |
| R1-R3-13 | Applied | 25: ABI page remap step added to spawn; dependency lists updated |
| R1-R3-14 | Applied | 40: ClockSource reduced to Tsc with HPET as calibration reference; AArch64 note corrected |
| R1-R3-15 | Applied | 30: dead conditional removed |
| R1-R3-16 | Applied | 52: Busy fallback as a bounded periodic retransmission scan; degradation declared |
| R1-R4-1 | AppliedRedesign | 25, 15: image sections private-copied at load; joint with R1-R2-10 |
| R1-R4-2 | AppliedRedesign | 15, 60, 80: all mapping paths enumerated; mprotect x only on verified image regions; grants r and w only; anonymous regions never gain x |
| R1-R4-3 | AppliedRedesign | 60: revocation rewritten (grant lock, epoch, recorded mappings, unmap by shootdown, drop after acks, bounded interval) |
| R1-R4-4 | AppliedRedesign | 80, 55, 15, 25: reclamation stages; victim score on charged frames; dampening; quota parameter with inheritance |
| R1-R4-5 | Applied | 80: exception record with all eight 52.3 fields, named authority, dated expiration |
| R1-R4-6 | AppliedRedesign | 25: handle repartitioned as index:u16 and gen:u48 with a retirement rule |
| R1-R4-7 | AppliedRedesign | 80, 25, 60: CapSet and Principal deleted; transfer right unified |
| R1-R4-8 | AppliedRedesign | 70, 80, 25: ksboot-embedded root with the shim enrollment model; delegated expiry and compiled revocation list; the three documents reconciled |
| R1-R4-9 | Applied | 80: per-routine constant-time statements; DRBG requirement stated with the evidence plan |
| R1-R4-10 | Applied | 80, 70: estimate model with per-source credits and health tests; periodic reseed; fallback blocks; ksboot source stated |
| R1-R4-11 | Applied | 80: privileged operation register artifact seeded with 24 rows |
| R1-R4-12 | AppliedRedesign | 01, 80: R1 rescope to single-operator multi-process; coverage corrected; threat model entry points listed |
| R1-R4-13 | Applied | 91: robustness table with fuzz targets, budgets, seeds, failure paths; joint with R1-R5-9 |
| R1-R4-14 | AppliedRedesign | 65: structured log owned with a pre-allocated ring, protected drain, hash chain, retention |
| R1-R4-15 | AppliedRedesign | 92: verification plan rows; 30 reworded to obligation form; TTH dependency register begun |
| R1-R4-16 | AppliedRedesign | 50, 01: domains attached before the controller is enabled, no identity window; VT-d refusal |
| R1-R4-17 | Applied | 55, 70: mount validation invariants; vol_mount authority; crc32c scope declared; boot config validation |
| R1-R4-18 | Applied | 80: 34.11 decision table (canaries adopted; CFI deferred with a review trigger) |
| R1-R4-19 | Applied | 52: per-protocol validation table; IPv6 fragments dropped and counted |
| R1-R4-20 | Applied | 00: KIF defined as the kernel variant of KEF in the shared identifier block |
| R1-R4-21 | Applied | 60: pipe timeout specified (default 5000 ms, per-call, expiry behavior) |
| R1-R4-22 | Rejected | standards gap, no design action; recommendation recorded for the standards owner |
| R1-R5-1 | AppliedRedesign | 25, 30: ImageSource interface parameter; 30 is the composition point; cycle removed |
| R1-R5-2 | Applied | 90: Appendix F field set adopted; rows populated; not-applicable-with-reason allowed |
| R1-R5-3 | AppliedRedesign | 90: joint with R1-R1-10 |
| R1-R5-4 | AppliedRedesign | 90: port method designed; device-relative baseline class; PC-50-2 and PC-70-1 reassigned |
| R1-R5-5 | Applied | 90: three composite workload rows added |
| R1-R5-6 | AppliedRedesign | 01, 65: coverage table complete for all inventory sections; new user-space document owns init, console, shell, and the structured log |
| R1-R5-7 | AppliedRedesign | 01, README: milestone renamed to single-operator multi-process |
| R1-R5-8 | Applied | 90: regression threshold table |
| R1-R5-9 | Applied | 91: joint with R1-R4-13 |
| R1-R5-10 | Applied | 90: parameter versus claim boundary defined |
| R1-R5-11 | Applied | 90: candidate matrix with all eleven Appendix B rows |
| R1-R5-12 | Applied | 01: release evidence mapping; R1 declared an engineering milestone |
| R1-R5-13 | Applied | 90: PC-25-1, PC-60-1, PC-80-1 added; criticality criterion defined in 01 |
| R1-R5-14 | Applied | all documents: Integration Points regenerated symmetrically; init order derived from the graph |
| R1-R5-15 | AppliedRedesign | 05, 00: L0 primitives document; layer assignments completed |
| R1-R5-16 | Applied | all documents: Big-O and space statements added; not-applicable-with-reason for process documents |
| R1-R5-17 | AppliedRedesign | 70, 01: installation procedure designed (whole-device volume, ksboot install, key enrollment) |
| R1-R5-18 | Applied | 40: interrupt stack 8 KiB, NMI stack 4 KiB, IST assignments declared |
| R1-R5-19 | Applied | 25: quota default, range, spawn parameter, inheritance |
| R1-R5-20 | Applied | all documents: enforcement classes annotated per invariant |
| R1-R5-21 | Applied | 90: EnvRecord defined; policy note; 40.7 obligations explicit |
| R1-R5-22 | AppliedRedesign | 00, 01: target matrix, milestones, and coverage moved to the scope document; 00 states no signatures |
| R1-R5-23 | Applied | all documents: malformed entries fixed; boundary types owned in 00, 20, 55, 60 |
| R1-R5-24 | Applied | 95: verification-round exit defined; open defined |
| R1-R5-25 | Applied | 95: likelihood axis; implementation-phase classification rules |
| R1-R5-26 | Applied | README, 92: plain statement; toolchain pinned to the tether-compiler commit of 2026-12-07 |
| R1-R5-27 | Rejected | standards change, no design action; recommendation recorded for the standards owner |

Round 1 outcome: Continue. Revision 2 follows.

