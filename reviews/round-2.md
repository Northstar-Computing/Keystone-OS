# Round 2 Review Record

Revision reviewed: afd76f6 (design revision 2)
Method: verification of every round 1 disposition plus a full re-attack, per `doc/95-review-protocol.md`. Each reviewer re-read all twenty documents in `doc/` in full. Reviewer text below is verbatim; only formatting was normalized.
Outcome: Continue. 100 of 108 round 1 findings VERIFIED; 8 NOT RESOLVED or partially resolved (R1-R1-4, R1-R4-5, R1-R5-2, R1-R5-11, R1-R5-14, and R1-R4-22 verified per its Rejected extent). 75 new findings: 6 Critical, 15 High, 29 Medium, 22 Low, 3 Info.

## Reviewer R1: Scheduling and Execution Contexts

Part 1, verification:
- R1-R1-1: VERIFIED (20 lock declared task-context only; 40 timer heap interrupt-disabling local per THPCS 17.4; residual contradiction filed as R2-R1-1).
- R1-R1-2: VERIFIED (15 fault step 4 CAS install, loser cleanup, linearization point named).
- R1-R1-3: VERIFIED (20 vtime clock, ve carry, eligibility rule, augmented tree; vruntime deleted; unit defect filed as R2-R1-4).
- R1-R1-4: NOT RESOLVED (token bucket without capacity allows a burst far beyond the 1 s window; invariant 5 still not delivered).
- R1-R1-5: VERIFIED (per-CPU KWorker; 50 publishes CQEs in the kworker; return-to-user drain removed; activation mechanism filed as R2-R1-1).
- R1-R1-6: VERIFIED (40: per-CPU non-decreasing, 200 ns tolerance, forward-only resync).
- R1-R1-7: VERIFIED (20 on_cpu flag, 05 publication point and acquire ordering).
- R1-R1-8: VERIFIED (05 tlb_invalidate_local restriction; cross-AS via ipi_shootdown INVPCID).
- R1-R1-9: VERIFIED (20 safe-point, cancellation, quiescence section; referenced by 25, 30, 60).
- R1-R1-10: VERIFIED (40 IsrWcet bound; irq_register takes WcetBound; 90 rows split).
- R1-R1-11: VERIFIED (40 NMI paragraph, NMI-safe buffers, watchdog heartbeats).
- R1-R1-12: VERIFIED (20 schedule() lock states; pull atomic under both locks).
- R1-R1-13: VERIFIED (20 invariant 3 trylock-only secondary acquisitions).
- R1-R1-14: VERIFIED (15 BatchDesc, ack counter, no lock during wait, 64-page threshold).
- R1-R1-15: VERIFIED (40 no migration; TimerEvent id; generalized target; TimerId owned by 00).
- R1-R1-16: VERIFIED (40 vectors 32..=254; in-service blocking; MSI-X table masking).
- R1-R1-17: VERIFIED (20 invariant 4 earlier-vd exception).
- R1-R1-18: VERIFIED (15 pcid lifecycle; steal path unsound as written, filed as R2-R1-2).
- R1-R1-19: VERIFIED (20 load metric, thresholds, busiest excludes local, affinity rules).
- R1-R1-20: VERIFIED (30 step 3 revalidation after any park).
- R1-R1-21: VERIFIED (25 lock-free lookup, bounded-waiting wording).
- R1-R1-22: VERIFIED (05 ipi signatures declared).

Part 2, new findings:

### R2-R1-1: Interrupt-context producers contradict the task-context-only runqueue lock
- ID: R2-R1-1
- Severity: Critical
- Target: 20 (RunQueue.lock, invariant 2, Fair policy item 1, deferred-work paragraph); 40 (Algorithm step 3, invariant 5)
- Requirement: THPCS 17.4, 16.2; internal consistency
- Evidence: 20 declares the rq lock task-context only and invariant 2 requires all runqueue mutations under it. Three interrupt-context producers must nevertheless mutate scheduler state: 40 step 3 "Bucket enqueue ... makes the local kworker runnable (20)" (a runqueue mutation executed in the ISR); 20 Fair policy item 1 "vtime advances as execution is accounted (tick or context switch)" with eligibility maintenance on vtime advance (runqueue mutations by the tick handler); 40 invariant 5 "firing removes it from the heap before the callback runs" with no context stated, and Task and Flow targets require wakes that take task-context locks.
- Impact: An ISR that enqueues the kworker while the interrupted task holds the local rq lock spins forever on its own CPU; the tick handler either takes the lock in interrupt context with the same self-deadlock or updates vtime without it, a data race under THPCS 16.2.
- Correction: Specify the interrupt-to-scheduler handoff: interrupt context performs only lock-free per-CPU publication (bucket tail advance, accounting delta into a per-CPU field, expired-event list), then raises need_resched or sends ipi_resched. All scheduler mutations (vtime commit, eligibility maintenance, kworker activation, timer-callback execution, task wake) run at the interrupt-return safe point or in the kworker, in task context under the rq lock; timer callbacks become DeferredWork items carrying the TimerEvent. This is also the faster design: the ISR path shrinks to two atomic stores and an IPI. The alternative is reverting the rq lock to an interrupt-disabling lock and restating invariant 2.

### R2-R1-2: PCID steal can alias two address spaces in the TLB
- ID: R2-R1-2
- Severity: Critical
- Target: 15 (AddressSpace.pcid, flush_pending); 05 (context switch)
- Requirement: THPCS 11.3; process isolation claim
- Evidence: 15: "on exhaustion the least-recently-used PCID is stolen and its AS marked flush_pending". The teardown path performs the flush; the steal path performs none. flush_pending is checked before user return by a CPU installing into the old AS, but the CPUs holding the old AS's stale translations run other address spaces and never observe that flag. No document states whether CR3 loads set NOFLUSH.
- Impact: Under the NOFLUSH reading, a CPU that previously ran the old address space and later runs the new one inherits the old AS's translations for the reused PCID: cross-address-space memory corruption and information disclosure whenever the PCID space wraps under churn.
- Correction: On steal, before reassignment, perform an ipi_shootdown full_as flush of that PCID to every CPU in the old AS's cpus bitmap, mirroring the teardown path. State the CR3 policy: NOFLUSH is permitted only when switching to an AS whose PCID has not been stolen or flushed since that CPU last ran it; flush_pending covers the concurrent-switch race.

### R2-R1-3: The preemption delivery rules were dropped from the wake path and the tickless text
- ID: R2-R1-3
- Severity: High
- Target: 20 (Wake path, Tickless, WakeFlags)
- Requirement: internal consistency; THPCS 15.7
- Evidence: Revision 1 stated the preemption check on wake and arming the deadline to the next preemption point. Revision 2's wake path specifies the IPI only for idle targets and says nothing about busy targets; the Tickless paragraph no longer arms the next Fair preemption point; WakeFlags.preempt_if_outranks is referenced by no algorithm text.
- Impact: A wake on a busy CPU has no specified preemption delivery; on a tickless single-task CPU a woken RT task can wait for the lifetime of a compute-bound Fair task, defeating the RT class; slice-end enforcement has no stated arming rule.
- Correction: Restore and complete: wake evaluates preemption against the target's current task (RT over Fair; Fair over Fair only when preempt_if_outranks is set and the vd is strictly earlier); when preemption applies, set need_resched on the target under its rq lock and send ipi_resched, mandatory for tickless targets; the deadline is armed to the earliest of the next timer event, the running task's slice end, and the throttle exhaustion instant.

### R2-R1-4: The EEVDF deadline formula is inconsistent with the eligibility-time scaling
- ID: R2-R1-4
- Severity: High
- Target: 20 (Task.ve, Task.vd; Fair policy items 3 and 4)
- Requirement: internal consistency; the complete-EEVDF claim
- Evidence: The ve update and vtime rules carry the 1024 scaling constant; the deadline rule is "vd = ve + slice / weight" with no constant. With weight 1024 and slice 750000 ns the deadline span is about 732 virtual ns instead of 750000, a factor of 1024.
- Impact: Deadlines expire about three orders of magnitude early; pick order and the invariant 4 exception deviate from EEVDF whenever weights differ. The complete-EEVDF heading is not defensible.
- Correction: Change the rule to vd = ve + slice * 1024 / weight in the field comment and Fair policy item 3, or rescale all quantities consistently.

### R2-R1-5: The shootdown wait leaves the interrupt state and the self-targeted case undefined
- ID: R2-R1-5
- Severity: High
- Target: 05 (ipi_shootdown); 15 (unmap step 3)
- Requirement: THPCS 16.6; internal consistency
- Evidence: Neither document states whether interrupts are enabled during the wait, and neither addresses a batch whose target bitmap includes the initiator's own CPU, the common case for self-unmap.
- Impact: With interrupts disabled, a self-targeted batch never receives its own IPI and the initiator waits forever on every self-unmap, and symmetric initiators deadlock.
- Correction: State that the wait executes with interrupts enabled; state that a self-targeted batch is applied synchronously on the initiator before the wait begins, with the initiator's acknowledgement counted before waiting. Add both rules to the 05 contract and reference from 15.

### R2-R1-6: Tickless busy CPUs never reach a safe point, so quiescence, cancellation, and teardown waits are unbounded
- ID: R2-R1-6
- Severity: High
- Target: 20 (Safe points item 3, Tickless); 40 (NMI paragraph); 25 (Teardown step 1); 60 (grant_revoke)
- Requirement: internal consistency; THPCS 16.12
- Evidence: A user-mode compute loop performs no safe point unless an interrupt arrives; the tickless rule protects only at entry ("A CPU entering tickless idle with pending quiescence waiters declines tickless"), not for a waiter that registers after the CPU is tickless. 40 lists the quiesce counter among NMI-reentrant facilities without stating the operation.
- Impact: A grant revoke or teardown waiting for a tickless CPU running a compute-bound user task blocks for the lifetime of that task; the 10 ms bound claim in 60 does not hold for such CPUs. If the NMI handler increments quiesce_gen, the grace period is defeated.
- Correction: Specify that NMI handlers only read quiesce_gen, never increment it. Specify that every quiescence, cancellation, and teardown waiter forces the target CPUs out of tickless: quiescence_wait and cancel send ipi_resched to each target, whose delivery and return path is itself a safe point; the tickless entry condition additionally checks a global waiter count raised before recording generations.

### R2-R1-7: The declared dependency graph contains cycles the layering invariant forbids
- ID: R2-R1-7
- Severity: High
- Target: 20, 40 Integration Points; 00 invariant 1; 15, 55, 60, 30 Integration Points
- Requirement: THPCS 2.3; 00 invariant 1
- Evidence: 20 depends on 40 and 40 on 20; the same for 15 and 55, 15 and 60; 30 (L2) depends on 80 (cross-cutting), which 00 invariant 1 prohibits; the init order in 70 cannot be derived from the declared graph because 15 precedes its declared dependency 40.
- Impact: THPCS 2.3 requires acyclic dependencies unless explicitly modeled and justified; the layer check as specified fails on the design's own edges.
- Correction: Break the cycles using the composition pattern 25 established for the loader, or register them as permitted cycles with justification; re-derive the init order from the repaired graph.

### R2-R1-8: The RT within-priority policy regressed to FIFO-only
- ID: R2-R1-8
- Severity: Medium
- Target: 20 (RunQueue.rt, TaskConfig)
- Requirement: internal consistency; THPCS 42.3
- Evidence: Revision 1 defined FIFO or RR per task flag; revision 2 keeps only FifoList with no comment, TaskConfig carries no RR flag, and no record states the removal.
- Impact: Under pure FIFO within a priority level, a non-yielding RT task starves every equal-priority RT task on that CPU for its entire runtime.
- Correction: Restore the per-task round-robin flag with a stated RR quantum, or record FIFO-only as a Known Limitation with the starvation consequence. The RR flag is the better design.

### R2-R1-9: The RT class carries no stated latency contract
- ID: R2-R1-9
- Severity: Medium
- Target: 20 (Safe points item 4, Known Limitations); 90
- Requirement: THPCS 42.1; 90 boundary rule
- Evidence: No register row states an RT wake-to-run objective and the Known Limitations do not state the bound the preemption model implies (10 ms safe-point interval plus switch).
- Impact: Users of the RT class cannot know what it promises; no qualification row can fail it.
- Correction: State the bound as a design parameter and record that no hard real-time claim is made, so THPCS 43.1 does not yet apply.

### R2-R1-10: ve initialization on spawn is unspecified
- ID: R2-R1-10
- Severity: Medium
- Target: 20 (Task.ve; Fair policy)
- Requirement: doc standards 3.4; internal completeness
- Evidence: No initial value for ve and no algorithm step sets it at spawn or first enqueue.
- Impact: The natural wrong choice, ve = 0, gives every new task a lag equal to the entire accumulated vtime; spawn storms would preempt and hold the machine.
- Correction: A task's ve is initialized to the target runqueue's vtime at its first enqueue (zero initial lag); SetWeight does not change ve.

### R2-R1-11: The idle task is no longer defined
- ID: R2-R1-11
- Severity: Low
- Target: 20 (Formal Definitions; schedule() step 2; Tickless)
- Requirement: internal consistency
- Evidence: Revision 1 declared the per-CPU idle task; revision 2 references idle repeatedly but defines no idle task, and schedule() step 2 has no terminal case when the queue is empty and the pull fails.
- Impact: The pick's terminal case is unstated, and if the idle task is placed on the Fair tree it enters total_weight and advances vtime while idle, giving sleeping tasks artificial priority on wake.
- Correction: Define the idle task: per CPU, not on any runqueue, not counted in nr_running, load, or total_weight, picked only when the local queue is empty after the pull; vtime does not advance while only the idle task runs.

### R2-R1-12: The eligibility maintenance complexity claim is inaccurate
- ID: R2-R1-12
- Severity: Low
- Target: 20 (RunQueue.fair comment)
- Requirement: doc standards 3.4
- Evidence: One vtime advance can flip the eligibility of many nodes at once; each flip requires an aggregate update along its path to the root.
- Impact: Maintenance is O(k log n) for k flips, worst case O(n log n), not O(log n); the stated cost model is the basis of the PC-20-3 budget.
- Correction: State the cost as O(k log n) per vtime advance for k flips and O(log n) amortized per pick.

### R2-R1-13: Lock-discipline enforcement cites the wrong audit instrument
- ID: R2-R1-13
- Severity: Low
- Target: 20 invariant 2; 40 invariant 3
- Requirement: THPCS 49 versus 50; internal consistency
- Evidence: Both are annotated "checked by the assembly audit checklist" while the properties live in Tether source, which THPCS 49 assigns to the Tether source audit.
- Impact: The named artifact would not contain the check.
- Correction: Change both annotations to the Tether source audit (THPCS 49).

### R2-R1-14: Balancing and throttle constants violate the register boundary rule
- ID: R2-R1-14
- Severity: Low
- Target: 20 (Balancing, RT throttle); 90 boundary rule
- Requirement: 90 boundary rule; doc standards 3.3
- Evidence: The per-level balancing threshold appears only as "the threshold at that level" with no value and no Formal Definitions entry; the RT rate lives in Algorithm prose, while the kworker budget and slice floor are correctly placed.
- Impact: The candidacy rule cannot be implemented or audited; the claims check has violations inside doc 20 itself.
- Correction: Add the constants to 20's Formal Definitions: the per-level threshold table, the RT window parameters, each labeled a design parameter.

### R2-R1-15: The context-switch core is declared fallible
- ID: R2-R1-15
- Severity: Low
- Target: 05 (context_switch_core signature)
- Requirement: THPCS 2.4; internal consistency
- Evidence: The signature returns Result; once the register switch has begun there is no state to which an Err return could transfer control.
- Impact: A fallible signature invites callers to write error paths that cannot execute.
- Correction: Make the switch core infallible, with all validation performed by the caller before entry, matching the privileged-operation register precondition.

## Reviewer R2: Memory and Allocation

Part 1, verification: all 21 round 1 findings VERIFIED, none NOT RESOLVED.

Part 2, new findings:

### R2-R2-1: The retain and free protocol leaves an interleaving where a completed free coexists with a live reference
- ID: R2-R2-1
- Severity: Critical
- Target: 10 (state transition table; free steps 2 and 3; boundary signatures)
- Requirement: THPCS 9.6, 16.2
- Evidence: Retain is specified as "fetch_add refc, Acquire on state check" with the check before the increment and no recheck; free CASes Owned to Reclaim, and "if refc is above zero after the CAS ... revert to Owned". The window: the retaining CPU reads state Owned; the freeing CPU completes the CAS, reads refc zero, and completes the insertion; the retaining CPU's fetch_add then lands on a frame that is already free-listed; alloc step 1 later writes refc 0, silently destroying the counted reference. drop_ref at refc zero is unspecified.
- Impact: A reference silently vanishes or arrives on a frame owned by another user: premature free, corrupted high refc, or underflow. Pin-versus-unmap concurrency is a designed path (50 invariant 7).
- Correction: Pack state and refc into one 64-bit atomic word in FrameMeta (state in the high bits, refc in the low 32) so retain is a single CAS from (Owned, n) to (Owned, n+1) and free is a single CAS from (Owned, 0) to (Reclaim, 0). Specify drop_ref at refc zero as a checked subtraction returning KErr::Invalid. Extend VP-10-2's domain with this interleaving.

### R2-R2-2: A concurrent unmap or grant revocation is invisible to the fault path's CAS install
- ID: R2-R2-2
- Severity: Critical
- Target: 15 (fault steps 1 to 4; unmap steps 1 to 5); 60 (grant_revoke step 3)
- Requirement: THPCS 11.3, 16.4; consistency with 80 invariant 4
- Evidence: The fault path's CAS install treats a lost CAS as a concurrent fault. An unmap produces the same non-present encoding; the fault path cannot hold the AS lock across a File resolution (device I/O, THPCS 17.2), and no step revalidates the region between the step 1 lookup and the step 4 install.
- Impact: A fault in flight when the unmap or revoke completes installs a PTE for a region that no longer exists: the visibility contract of 15 invariant 5 and the revoked-grant guarantee of 80 invariant 4 are broken, and the installed frame's reference is orphaned outside the region tree.
- Correction: Add revalidation to step 4: at install time, under the AS lock, re-lookup the region covering the faulting vaddr; if absent, no longer covering, or no longer permitting the access, abort, free the allocated or copied frame, drop the transient retain, and return KErr::Fault. Extend VP-15-2 to fault-versus-unmap and fault-versus-revoke.

### R2-R2-3: grant_create takes FrameIds with no specified ownership validation
- ID: R2-R2-3
- Severity: Critical
- Target: 60 (Grant lifecycle step 1; signatures); 30 (sys_grant_ops)
- Requirement: THPCS 34.8, 34.4
- Evidence: The signature passes raw physical frame numbers from the caller; no algorithm step specifies the ownership check, the component performing it, or the evidence.
- Impact: Frame numbers are small enumerable integers; implemented as published, the path grants arbitrary physical frames, including other processes' memory and kernel structures.
- Correction: Change the interface to a range in the granter's address space: grant_create(as, range, perm). The kernel walks the granter's page tables, requires every covered page mapped by the granter with the required perm, retains one reference per frame, and records the frames in the grant object. Specify the validation in 60's algorithm and 30's handler contract.

### R2-R2-4: The buddy XOR formula mixes frame numbers with a byte-scaled constant
- ID: R2-R2-4
- Severity: Critical
- Target: 10 (Algorithm, alloc step 3)
- Requirement: THPCS 9.6; correctness of the normative formula
- Evidence: FrameId is the frame number in 4 KiB units, so the buddy of head frame f at order o is f ^ (1 << o). The text XORs by (1 << o) << 12, the block size in bytes, 4096 times too large in frame units.
- Impact: The computed buddy is 4096 frames away; where the value lands in a span and the frame is Free, coalescing merges unrelated blocks and permits the same frames to be handed out twice.
- Correction: State the arithmetic in frame units: buddy = head ^ (1 << order). Alternatively express as an address operation. VP-10-4 verifies the corrected formula.

### R2-R2-5: The flush_pending handshake is a Dekker store-load pattern with no fence on either side
- ID: R2-R2-5
- Severity: High
- Target: 15 (flush_pending; unmap step 4; invariant 6); 05 (per-profile ordering contract); 20 (context switch)
- Requirement: THPCS 16.3, 11.3; consistency with 15 invariant 6
- Evidence: The initiator stores the flag then loads the bitmap; the installer stores its bit then loads the flag. Release stores do not order a store before a subsequent load; under TSO both loads can read stale values. No fence is specified; 15 attributes the bit-set to 20 and 20 does not carry it.
- Impact: A CPU can set its bit, miss the flag, and return to user mode with a stale translation for a range whose unmap already returned: invariant 6's superset claim is false.
- Correction: Close the pattern with the AS lock instead of fences: the context switch takes the AS lock, sets the incoming bit, checks flush_pending, and releases, with interrupts already disabled for the switch; the initiator sets flush_pending under the AS lock before its first bitmap read. Assign the operation to 05's context_switch_core explicitly. Alternatively specify full fences on both sides and correct 05's blanket statement.

### R2-R2-6: A stolen PCID leaves the victim's translations in place for the new address space
- ID: R2-R2-6
- Severity: High
- Target: 15 (AddressSpace.pcid)
- Requirement: THPCS 11.3; isolation claim
- Evidence: The steal path performs no flush; flush_pending's only consumer is the next installation of the victim, which may never fire.
- Impact: The new address space inherits the victim's mappings on every CPU that cached the victim: cross-process memory exposure.
- Correction: At steal time, perform the teardown operation: an ipi_shootdown single-PCID flush of the stolen PCID on every CPU in the victim's AS.cpus, completing before the new address space may use the PCID. Steals occur only at exhaustion, so the cost is rare.

### R2-R2-7: Dirty tracking for writes through shared file mappings is unspecified
- ID: R2-R2-7
- Severity: High
- Target: 15 (fault step 2, File shared); 55 (write path, writeback)
- Requirement: THPCS 11.7; consistency with 55's fsync contract
- Evidence: No document specifies how a write performed through an installed writable PTE is observed: whether shared writable PTEs are installed writable at first fault, and when the hardware dirty bit is harvested.
- Impact: fsync cannot see dirtiness produced through a mapping; data written via a shared mapping is not written back and is lost across a crash.
- Correction: Install shared writable file PTEs read-only at first fault; the write fault marks the page cache frame dirty and re-installs the PTE writable. One fault per page, no dirty-bit harvest. State it in 15 and 55.

### R2-R2-8: Page cache charge attribution and uncharge-on-reclaim are unspecified
- ID: R2-R2-8
- Severity: High
- Target: 55 (PageCache.charged; eviction); 25 (charged; invariant 6); 80 (stage 3)
- Requirement: THPCS 9.8; consistency with 80 invariant 6
- Evidence: No rule states which process is charged when several map the same frame, whether fs_read fills are charged, or whether reclaim releases the charge.
- Impact: A process reading a file larger than its quota through a mapping is terminated at the quota boundary because nothing uncharges when stage 1 reclaims; the OOM score's attribution for multiply-mapped frames is undefined.
- Correction: Specify: the charge follows the faulting process; reclaim (stage 1 or writeback) releases the charge, so quota recovers with the reclaim stages; a frame still mapped after its charger exits becomes pool-owned. State whether fs_read fills are charged. Mirror in 80.

### R2-R2-9: The direct map's creation point is contradictory and the KASLR window constraint is missing
- ID: R2-R2-9
- Severity: Medium
- Target: 15 (direct map paragraph); 70 (step 2); 80 (register row 19)
- Requirement: internal consistency; THPCS 44.3
- Evidence: 15 says the direct map is created at KernelInit after the frame allocator handoff; 70 says ksboot builds it in the initial PML4. Nothing bounds the randomized kernel base away from the direct map window.
- Impact: The two documents assign creation to different phases; if the direct map appears only at KernelInit, the Early phase has no access to physical memory outside the kernel image mapping. Nothing prevents the KASLR base from landing inside the direct map window.
- Correction: Fix 15: ksboot constructs the direct map in the initial PML4; 15 owns its maintenance and states "present from kmain; never extended". Declare the KASLR base window below 0xFFFF_9000_0000_0000 and require ksboot to draw the bias inside it. State MAX_PHYS's source, the parsed memory map.

### R2-R2-10: Edge pools are declared but have no alloc or free path
- ID: R2-R2-10
- Severity: Medium
- Target: 10 (EdgePool; alloc and free; invariant 6)
- Requirement: THPCS 9.1; internal consistency
- Evidence: EdgePool is declared as the non-coalescing order-0 pool for remainders, but the alloc algorithm consults only the magazine and the buddy, and an edge frame whose magazine is full is routed to the buddy path where the in-domain check fails.
- Impact: Edge frames handed over at boot are never allocatable as specified; the accounting identity's terms are ambiguous between invariant 1 and invariant 6.
- Correction: Add the edge path: order-0 alloc falls back to the domain's edge pools when magazine and buddy are empty, or the refill folds edge frames into the magazine; free of an edge frame inserts into its edge pool when the magazine is full. Include edge pools in invariant 6's identity and VP-10-3.

### R2-R2-11: Sub-frame ownership after a huge mapping split is unspecified
- ID: R2-R2-11
- Severity: Medium
- Target: 10 (FrameMeta, transition table); 15 (COW step 3, pin, unmap step 5)
- Requirement: THPCS 11.4; consistency with 15 invariant 3
- Evidence: The huge fault allocates one order-9 block; FrameMeta has no state for a sub-frame of an allocated block. After the split, 4 KiB PTEs reference sub-frames whose state is unspecified, and unmap step 5 names no target frame for those pages.
- Impact: The split path cannot be implemented against the state machine; a naive implementation leaks the block or frees it while most of it is still mapped.
- Correction: The head remains the owner; every sub-page drop routes to the head's FrameId; the region record carries the head frame; refc counts live sub-mappings, the head freed when the last sub-page unmaps. State the rule in 10's transition table and 15's split path; add to VP-15-1's domain.

### R2-R2-12: The AS lock is used by the algorithms but not declared
- ID: R2-R2-12
- Severity: Low
- Target: 15 (AddressSpace; Algorithm; invariant 4)
- Requirement: doc standards 3.3; internal consistency
- Evidence: The AddressSpace struct declares no lock member while the unmap algorithm and invariant 4 rely on the AS lock.
- Impact: The lock's type, ownership, and discipline are unspecified.
- Correction: Declare the lock in AddressSpace with its discipline: task context, bounded sections, never held across I/O; the fault path holds it for the lookup and the install recheck.

### R2-R2-13: The free path's magazine insert lacks its synchronization condition
- ID: R2-R2-13
- Severity: Low
- Target: 10 (free step 4; alloc step 2)
- Requirement: THPCS 15.6; internal consistency
- Evidence: The pop specifies preemption disabled; the insert and the refill's magazine writes do not.
- Impact: A task switch on the same CPU between the space check and the insert corrupts the magazine.
- Correction: State that every magazine access (pop, insert, refill write) runs with preemption disabled on the owning CPU.

### R2-R2-14: PC-15-1 does not state whether huge first-touch faults are in scope
- ID: R2-R2-14
- Severity: Low
- Target: 90 (PC-15-1); 15 (fault step 2, Anon huge)
- Requirement: THPCS 40.1
- Evidence: The huge path fills 2 MiB per first touch; the row does not state whether huge faults are excluded.
- Impact: A run including huge faults fails the row spuriously; a run excluding them is undocumented.
- Correction: Scope PC-15-1 to 4 KiB faults and add the huge-fault cost to PC-15-3's diagnostic or a separate row.

### R2-R2-15: The dma flag has no consumer and its semantics do not deliver the implied placement
- ID: R2-R2-15
- Severity: Low
- Target: 10 (AllocFlags; invariant 3)
- Requirement: THPCS 9.1
- Evidence: No document sets the flag; 50 maps IOVAs through the mandatory IOMMU, so no consumer needs below-4-GiB physical placement.
- Impact: Dead interface text with imprecise semantics.
- Correction: Delete dma and below4g, or restate dma as a frame-level constraint and name its consumer. With a mandatory IOMMU the likely answer is deletion.

### R2-R2-16: The registered fault event referenced by the fault handler is defined nowhere
- ID: R2-R2-16
- Severity: Low
- Target: 15 (fault step 1); 30 (syscall list)
- Requirement: doc standards 3.4; internal consistency
- Evidence: No syscall registers a fault event and no component defines the mechanism.
- Impact: An implementer must invent the interface or drop the alternative; the two behaviors have different security consequences.
- Correction: Define the mechanism or delete the clause and specify termination only.

## Reviewer R3: ABI, Assembly, and Target

Part 1, verification: all 16 round 1 findings VERIFIED. The applied entry contract contains a hole filed as R2-R3-1; the applied trampoline contains a contradiction filed as R2-R3-2.

Part 2, new findings:

### R2-R3-1: The syscall exit contract omits swapgs, so the second entry runs on a stale or user GS base
- ID: R2-R3-1
- Severity: Critical
- Target: 30 (Algorithm steps 1 and 5)
- Requirement: THPCS 22.1, 15.7; soundness of the entry contract
- Evidence: Step 1 requires swapgs on entry. Step 5 states the complete exit sequence (RCX, R11, canonicality, sysret) with no exit swapgs; KERNEL_GS_BASE appears nowhere.
- Impact: After the first return, GS.base in ring 3 holds the kernel per-CPU base: the per-CPU virtual address is disclosed to user mode and user GS usage is corrupted. On the next entry, swapgs loads KERNEL_GS_BASE (the stale user value), so the kernel executes per-CPU accesses through a stale or user-influenced base; page faults in ring 0 and a double fault follow deterministically from the second syscall onward.
- Correction: Extend step 5: restore the saved user RSP, perform the last per-CPU access, then swapgs, then sysret. Declare KERNEL_GS_BASE semantics in 30, require the context switch in 05 to save the outgoing task's user GS base into TaskCtx and load the incoming task's into KERNEL_GS_BASE, and declare the user-mode GS policy.

### R2-R3-2: The SMP trampoline and the CR3 handoff require a low identity window that the declared PML4 contents forbid
- ID: R2-R3-2
- Severity: Critical
- Target: 70 (Algorithm steps 2, 3b, 3c)
- Requirement: THPCS 44.2; internal consistency
- Evidence: Step 3c states the identity mapping exists only during ksboot execution, while the kernel runs on the ksboot-built PML4 from the first instruction. Enabling long mode sets CR0.PG while the CPU fetches at linear 0x8000; the loaded PML4 maps neither 0x8000 nor any alias of it.
- Impact: Every AP faults immediately after paging enable and triple faults; there is no exception path that early. The same constraint applies to the BSP handoff. As specified, SMP bring-up cannot execute.
- Correction: Include a low identity window in the initial PML4 covering at least the trampoline page at 0x8000 and the ksboot handoff stub; keep it until SMP bring-up completes; remove it at the end of the Early phase with an ipi_shootdown before Spawn. Amend step 3c accordingly.

### R2-R3-3: The interrupt trampoline has no GS discipline for ring-3 origin and return
- ID: R2-R3-3
- Severity: High
- Target: 40 (Algorithm step 1); 05
- Requirement: THPCS 15.7, 22.1; consistency with 30's entry contract
- Evidence: 05 defines the trampolines normatively to 30 and 40; 40's step 1 contains no ring test, no swapgs on ring-3 origin, no swapgs before iret to ring 3, and no no-swapgs rule for kernel-origin interrupts.
- Impact: An interrupt arriving while the CPU is in ring 3 (the common case) enters with the user GS base; the stub, the tick accounting, and the bucket enqueue access per-Cpu state through a stale or user base.
- Correction: Specify the interrupt trampoline symmetrically with 30's syscall contract: on entry, test the interrupted ring from the saved frame; if ring 3, swapgs; switch stacks; on return to ring 3, swapgs before iretq; kernel-origin interrupts perform no swapgs.

### R2-R3-4: The NMI-in-entry tolerance mechanism is asserted three times and specified nowhere; the flag is unreachable in the window it must tolerate
- ID: R2-R3-4
- Severity: High
- Target: 30 step 6; 05 (entry_depth); 40 (NMI context)
- Requirement: THPCS 15.4, 22.5
- Evidence: PerCpu is addressed through the GS base, and the window the flag must mark is exactly the interval in which the GS base is not the kernel's. No document states how the handler reads the flag in that window.
- Impact: The mechanism is circular: the flag that marks "GS is wrong" is reachable only through GS. An NMI in that window either dereferences a user-influenced base or wrongly skips the swapgs.
- Correction: Specify a GS-independent discovery path in 05: the NMI stub runs on IST2 (no GS required), reads the CPU id from the x2APIC ID MSR, and reaches a fixed per-CPU pointer table through RIP-relative addressing from the stub; only then reads entry_depth and decides whether to swapgs. Reference the chosen mechanism from 30 step 6 and 40's NMI paragraph.

### R2-R3-5: GDT, TSS, IA32_STAR, and KERNEL_GS_BASE are undeclared; "the declared GDT" is a dangling reference
- ID: R2-R3-5
- Severity: Medium
- Target: 70 step 3b; 05; 30
- Requirement: THPCS 22.1, 15.7
- Evidence: No GDT is declared in any document; no document mentions a TSS, yet IST assignments exist only in a TSS. 30 names LSTAR and FMASK; IA32_STAR and KERNEL_GS_BASE appear nowhere.
- Impact: The entry paths, the trampoline, and the IST guarantees cannot be installed; the assembly audit cannot check against a declaration.
- Correction: Declare in 05 the GDT contents (ring-0 code and data descriptors, one TSS descriptor per CPU), the TSS with IST1 to IST3, and their per-CPU installation. Declare in 30 the full MSR set with values: LSTAR, STAR, SFMASK, and the KERNEL_GS_BASE initialization policy. Replace 70's "the declared GDT" with a reference to 05.

### R2-R3-6: PRP lists are device-fetched memory absent from the device-visible enumeration, with no storage or IOVA registration specified
- ID: R2-R3-6
- Severity: Medium
- Target: 50 (DmaDomain; PRP model)
- Requirement: THPCS 13.5, 14.3
- Evidence: The controller fetches the PRP list by DMA from the PRP2 address; per-request descriptor structures appear in none of the four enumerated classes, and no document states where PRP lists are stored or how their IOVAs are registered.
- Impact: For any buffer spanning more than two pages, the controller dereferences an IOVA not mapped in the device domain; under the mandatory-IOMMU rule the fetch fails, so multi-page I/O is unimplementable as specified.
- Correction: Extend the arena enumeration with per-request descriptor structures (PRP lists and equivalents). Source them from a per-ring pool carved from the domain arena at ring creation, pre-registered so the submission fast path performs no per-request map or unmap; state the pool capacity rule.

### R2-R3-7: The KEF grammar omits the file layout: no section file offsets, no BSS marker, no single-exec-section rule
- ID: R2-R3-7
- Severity: Medium
- Target: 25 (KEF; Algorithm steps 1 and 3); 70 (KIF shares the grammar)
- Requirement: THPCS 34.3; doc standards 3.3
- Evidence: No field states where each section's bytes live in the container; no marker distinguishes content-backed sections from zero-fill (BSS is referenced but not expressible in Sec); nothing states how many sections may carry x or which one "the code section" is; step 3's copy has no source.
- Impact: The loader and ksboot cannot locate section content to verify digests or copy bytes; the kef-parser fuzz target cannot be built against the grammar; BSS cannot be represented.
- Correction: Add to Sec: file_off (or a declared sequential packing rule, each section 4 KiB aligned in the file), a content flag (Bytes or ZeroFill), and a rule that at most one section carries x, with entry referring to it. Digest over Bytes content only. KIF inherits the additions.

### R2-R3-8: The KS-A row declares a v2 baseline while making v3 features and INVPCID mandatory, with no check rows for AVX2 and BMI2
- ID: R2-R3-8
- Severity: Medium
- Target: 01 (target matrix, mandatory hardware table)
- Requirement: THPCS 21.1, 21.4
- Evidence: AVX2 and BMI2 are v3 features, so the row states two different floors; the mandatory table has no check rows for them, and nothing in the design consumes them.
- Impact: The declared minimum processor requirement is self-contradictory; two features declared mandatory are never checked at boot; procurement receives two different floors.
- Correction: Option (a): declare the honest floor "x86-64-v3 plus INVPCID, PCID, x2APIC, invariant TSC" and add check rows for every listed feature. Option (b): revert AVX2 and BMI2 to runtime dispatch and keep v2. Option (a) is simpler given the narrow-hardware strategy.

### R2-R3-9: 00's L0 rule is violated by residual ISA mechanisms in 15; the AS switch is not an L0 primitive
- ID: R2-R3-9
- Severity: Medium
- Target: 15 (Algorithm); 00; 05
- Requirement: THPCS 21.2; consistency with 00's layering rule
- Evidence: 15's unmap path repeats the INVPCID selection and 15's context switch performs the CR3/PCID operation inline; the address-space switch is a target-specific mechanism with no L0 primitive.
- Impact: On KS-B the same lines are wrong (TTBR0 with ASID, TLBI by ASID), so the port must rewrite L1 algorithm text rather than rebind L0.
- Correction: Add as_switch(next: &AddressSpace) to 05's primitive set (KS-A: CR3 with PCID; KS-B: TTBR0 with ASID); delete the INVPCID sentence from 15; replace 15's CR3/PCID sentence with the as_switch call.

### R2-R3-10: The direct map creation phase and owner contradict 70 against 15
- ID: R2-R3-10
- Severity: Low
- Target: 70 step 2; 15 (direct map)
- Requirement: internal consistency; 70 invariant 2
- Evidence: 70 assigns construction to ksboot; 15 assigns it to KernelInit after the frame allocator handoff.
- Impact: Two documents assign creation of the same mapping to different phases and owners, conflicting with the fixed init order table.
- Correction: ksboot creates the direct map over the firmware-reported RAM; 15's statement becomes "present from kmain; never extended", with the unsafe-operation register entry attributed to the ksboot phase.

### R2-R3-11: The v2 check row's CPUID leaf set does not match the v2 definition
- ID: R2-R3-11
- Severity: Low
- Target: 01 (mandatory hardware table, v2 row)
- Requirement: THPCS 21.1
- Evidence: The row consults leaf 7, which carries no v2 feature, and omits leaf 0x80000001 ECX bit 0 (LAHF/SAHF), a v2 requirement.
- Impact: The boot check can pass a CPU that lacks LAHF/SAHF while consulting a leaf that carries no v2 feature.
- Correction: Restate the row per the v2 definition, or supersede it by the v3 declaration per R2-R3-8 with the bit positions enumerated per row.

### R2-R3-12: Ordering claims in 15, 30, and 60 omit the profile tag required by 00
- ID: R2-R3-12
- Severity: Low
- Target: 15, 30, 60; 00's ordering-claim rule
- Requirement: consistency with 00's rule
- Evidence: None of the release-store and acquire claims names KS-A or KS-B.
- Impact: On KS-B the untagged claims are incomplete; the declared rule is not enforced anywhere.
- Correction: Add the profile tag to each claim, or state once per document that all its ordering claims follow the 05 per-profile rule, and add the check to the documentation pipeline.

### R2-R3-13: The Handle bit layout order is unspecified
- ID: R2-R3-13
- Severity: Low
- Target: 00 (Handle); 25 (table_get)
- Requirement: THPCS 20.2; doc standards 3.3
- Evidence: Neither document states which field occupies the low bits; the layout is an ABI constant user mode must encode and decode.
- Impact: Two implementations may choose opposite orders and fail to interoperate.
- Correction: State the layout explicitly in 00's type block (for example bits 0..15 index, bits 16..63 gen), and state that slot retirement at gen 2^31 and an index below 4096 keep bit 63 clear, preserving the RetWord rule.

## Reviewer R4: Security and Verification Evidence

Part 1, verification: 21 VERIFIED; R1-R4-5 NOT RESOLVED (the approving authority "the review board owner named by 95" is a role 95 nowhere defines, and the Approval field points to a round-2 record that did not exist at revision 2); R1-R4-22 VERIFIED per its Rejected extent.

Part 2, new findings:

### R2-R4-1: Delegated signing keys are not scoped; any delegated key can sign the kernel
- ID: R2-R4-1
- Severity: High
- Target: 80 (TrustStore); 70 (trust chain); 25 (ImageId)
- Requirement: THPCS 47.2, 47.3, 34.8
- Evidence: No document assigns a usage scope to any key, and 25 ImageId.key permits "ksboot-embedded root or delegated key" for any image.
- Impact: Kernel-signing authority is the union of the root and every delegated key; a delegated key issued for user images can sign a KIF kernel or init, and ksboot will boot it, giving the signer ring 0 and the complete init grant set.
- Correction: Add a usage field to DelegatedKey (kernel, init, driver, user_image) enforced at verify time in ksboot and the 25 loader; permit only the embedded root, or a key explicitly scoped for kernels, to sign KIF and init; record the scoping rule in 80 and reference from 70 and 25.

### R2-R4-2: Socket receive buffers are uncharged to any process quota
- ID: R2-R4-2
- Severity: High
- Target: 52 (Socket); 25 (charged); 80 (pressure policy)
- Requirement: THPCS 11.7; consistency with 25 invariant 6
- Evidence: Receive frames are allocated by the stack at DMA posting and are neither faulted nor mapped by the owning process, so no rule charges them; the per-socket 4 MiB cap is the only bound.
- Impact: One process under its frame quota can hold about 16 GiB of receive demand through handle capacity; the OOM score stays near zero while the pressure kills other processes every 500 ms. Loopback needs no network attachment.
- Correction: Charge every kernel buffer held on behalf of a process, including socket receive queues, to that process's charged counter; state that ByteQuota is a sub-limit inside the frame quota. Add a 52 rule that socket-queued frames are excluded from eviction until delivered or dropped with a counter.

### R2-R4-3: Firmware-era DMA ownership at the boot handoff is unspecified
- ID: R2-R4-3
- Severity: High
- Target: 70 (steps 2 to 4); 10 (handoff)
- Requirement: THPCS 14.2, 15.5
- Evidence: No document states that firmware storage I/O is quiesced, that the firmware-enabled NVMe controller is reset before the handoff, or which region types are retained and when released.
- Impact: After ExitBootServices, firmware buffers occupy memory the design hands to the frame allocator while the controller remains firmware-enabled until KernelInit; a completion or lazy writeback landing after the handoff corrupts a frame that may already be allocated and in use.
- Correction: Add an explicit quiescence step to 70: before or immediately after ExitBootServices, ksboot or kmain stops firmware storage access, then admits the affected regions. Specify the retention table in 10: boot services code, boot services data, and loader data are marked Boot until the owning device is reset and its DmaDomain attached, then released. Record as an invariant in 70.

### R2-R4-4: The supply-chain dependency inventory does not exist; 70 cites a 92 record that is absent
- ID: R2-R4-4
- Severity: High
- Target: 70 (trust chain); 92 (TTH register); 01 (release mapping)
- Requirement: THPCS 47.1, 47.2, 46.5
- Evidence: 92 contains only the TTH dependency register; there is no entry for the UEFI certificate authority, the firmware interfaces, the benchmark corpus, or any other binary dependency, yet 70 states the UEFI CA dependency is recorded there.
- Impact: The shim model makes a standard UEFI CA the root of the boot chain, the most consequential external dependency, and the revision states it is recorded where it is not.
- Correction: Extend 92 or add a supply-chain register: the UEFI CA that signs ksboot, the pinned compiler and LLVM revisions, the solver tools, the dual-target corpus, the firmware interfaces consumed. Correct 70's reference; make that register the 48.1 dependency-revision evidence in 01.

### R2-R4-5: The threat model no longer identifies assets or security objectives
- ID: R2-R4-5
- Severity: Medium
- Target: 80 (threat model)
- Requirement: THPCS 34.2
- Evidence: Revision 2 lists capabilities, scope, entry points, and trust boundaries; the revision 1 assets sentence and any objectives statement are gone.
- Impact: The model is less complete against 34.2 than revision 1 was; no stated objective anchors console availability or kernel integrity when later documents make trade-offs.
- Correction: Restore the assets sentence and add an explicit security objectives list.

### R2-R4-6: The ksboot entropy exception cites a 01 hardware row that does not exist
- ID: R2-R4-6
- Severity: Medium
- Target: 80 (exception records); 01 (mandatory hardware table)
- Requirement: THPCS 52.3
- Evidence: The exception's compensating control is "RDRAND present on the supported list, 01", but 01 has no RDRAND row and RDRAND is not part of the v2 baseline.
- Impact: A RDRAND-less CPU that passes every 01 check boots with reduced kernel-base randomization while the record asserts it cannot.
- Correction: Add RDRAND to 01's mandatory table with a refusal message, which confines the exception to out-of-list hardware (and makes it dead), or rewrite the compensating-controls field to the actual control.

### R2-R4-7: Construct-class invariants name no verifying 92 row
- ID: R2-R4-7
- Severity: Medium
- Target: 91 (EnfClass); Invariants of 15, 20, 25, 40, 50, 52, 55, 60, 65, 80
- Requirement: consistency with 91's rule; CEP-SMT-01 section 9
- Evidence: At least eighteen Construct-annotated invariants name no row and have none in 92 (15 invariant 6; 20 invariants 1, 4, 7; 25 invariants 1, 3, 5; 40 invariants 2, 4, 5; 50 invariants 2, 3; 52 invariants 3, 5; 55 invariant 2; 60 invariants 1, 3; 65 invariant 3; 80 invariant 4).
- Impact: Construct degrades to an unverified assertion; the panic-classed citation check in 92 invariant 1 cannot fire.
- Correction: Add 92 rows for the Construct invariants that warrant bounded verification (grant revoke teardown order, timer single-fire, ring slot reuse, socket single-CPU processing, refcount drain, migration atomicity, stale-grant rejection), reclassify the remainder as Audit with a reason, and extend the documentation pipeline check so every Construct annotation must carry a resolvable 92 row.

### R2-R4-8: Quota is never returned on process exit, and the page-cache charge has two owners
- ID: R2-R4-8
- Severity: Medium
- Target: 25 (quota, charged, teardown); 55 (PageCache.charged)
- Requirement: THPCS 4.1, 9.8
- Evidence: No step returns the child's quota to the spawner; 25's charged counter and 55's charged map are two structures recording the same page-cache charge with no reconciliation rule, and 80 names 25's counter as the OOM input while 55 claims the same role.
- Impact: A supervisor that spawns and reaps services permanently consumes quota; a crash-looping service consumes quota once per restart; after enough spawns the system can start no new process until reboot. The duplicated structures can disagree.
- Correction: State in 25 teardown that the child's unspent quota returns to the spawner or a declared system pool after the process's frames are reclaimed. Designate one owner of the page-cache charge (25's counter), redefine 55's map as a derived diagnostic, and record the reconciliation in the 92 accounting row.

### R2-R4-9: File-handle rights derivation is unspecified and mount authority is conflated with the transfer right
- ID: R2-R4-9
- Severity: Medium
- Target: 55 (mount validation, signatures); 25 (Rights); 15 (File)
- Requirement: THPCS 34.8, 2.4
- Evidence: No document states what rights fs_lookup assigns to a created file handle or how they derive from the volume handle; vol_mount authority reuses the transfer right, a delegation right, as an operation right.
- Impact: An implementer cannot write the authority checks; as written a holder with read and transfer but without write may mount.
- Correction: Define rights derivation in 55: fs_lookup assigns the volume handle's read and write rights; fs_write and writable shared mappings require write on the file handle. Replace the vol_mount authority rule with an operation right: write on the block-device handle.

### R2-R4-10: The interrupt-timing entropy credit does not exclude periodic sources or state its sampling model
- ID: R2-R4-10
- Severity: Medium
- Target: 80 (item 9, credit table)
- Requirement: THPCS 34.2; soundness of the estimate model
- Evidence: The credit does not distinguish interrupt sources, does not exclude the 1 ms timekeeper timer armed continuously, and does not state what is sampled or how samples enter the mixing step.
- Impact: A fixed-period stream carries close to zero timing entropy while the design treats 256 credited bits as a full seed; the fallback path is exactly where the estimate would be most optimistic.
- Correction: Restrict the credit to aperiodic sources (device completions, keyboard, network) and exclude fixed-period timer interrupts, or justify the periodic contribution with a stated jitter model; name the sampled quantity (the TSC read at interrupt entry) and the per-sample bound; record the model as an assumption.

### R2-R4-11: The memory-pressure policy names stages but no entry or kill thresholds
- ID: R2-R4-11
- Severity: Low
- Target: 80 (memory pressure policy)
- Requirement: THPCS 11.7; 00 numeric-policy rule
- Evidence: The policy lists stages and the reserve but no entry condition and no threshold that moves the system from stage 2 to stage 3; revision 1's trigger sentence was dropped in the rewrite.
- Impact: The implementer invents the most safety-relevant numbers in the policy.
- Correction: Restore the trigger (reclaim begins when free memory falls below the reserve) and add the kill-entry condition (kill only when stages 1 and 2 cannot raise free memory above the reserve within a stated bound), both recorded as design parameters.

### R2-R4-12: Service-failure escalation unconditionally forces a system-wide reclaim
- ID: R2-R4-12
- Severity: Low
- Target: 65 (RestartPolicy)
- Requirement: THPCS 11.7; design soundness
- Evidence: "Escalation is a forced reclaim plus operator notification" regardless of exit cause.
- Impact: A crash-looping but otherwise harmless service degrades I/O performance for every other process.
- Correction: Gate the forced reclaim on the exit cause: only when the service was killed by the OOM policy.

### R2-R4-13: The privileged operation register omits residual privileged instructions
- ID: R2-R4-13
- Severity: Low
- Target: 80 (privileged operation register)
- Requirement: THPCS 35.1, 35.2
- Evidence: The register omits cli and sti, descriptor-table loads (lgdt, the IDT load), XCR0 programming (XSETBV), PCIe config-space and BAR access, and hlt in the idle path.
- Impact: Invariant 5's claim that the table is the 35.1 audit basis does not hold while entries are missing.
- Correction: Add rows for each, with module, level, preconditions, and reviewer.

### R2-R4-14: The IPv4 validation row leaves the segment-length definition ambiguous
- ID: R2-R4-14
- Severity: Low
- Target: 52 (per-protocol validation table)
- Requirement: THPCS 34.3; CEP-SMT-01 ARITHMETIC
- Evidence: The row checks total length against "header" without stating whether header means 20 bytes or IHL*4; the TCP row checks data offset against "segment length" without defining it. If total length may be smaller than IHL*4, the segment-length computation underflows.
- Impact: A packet with total length below its IHL-derived header length can pass validation, and the length arithmetic can underflow a u32.
- Correction: Amend the row to require IHL*4 <= total length; define segment length as total length minus IHL*4 computed only after that check; define header per row (20 fixed, IHL*4 full, 8 UDP).

### R2-R4-15: The threat-model entry-point list omits two parsing surfaces the test plan fuzzes
- ID: R2-R4-15
- Severity: Low
- Target: 80 (entry points); 91 (fuzz table)
- Requirement: THPCS 34.2; internal consistency
- Evidence: 80 calls its list complete but omits the KEF image parser (25) and ACPI table parsing (70), both fuzzed by 91.
- Impact: The two documents disagree about where the trust boundary sits.
- Correction: Add both to the 80 list, or record in 91 that those targets are defensive depth rather than threat-model surfaces.

### R2-R4-16: The init grant set is enumerated differently in 25 and 65
- ID: R2-R4-16
- Severity: Low
- Target: 25 invariant 3; 65 (init sequence)
- Requirement: internal consistency; THPCS 34.8
- Evidence: 25 lists "console, root volume, boot config"; 65 lists "console out, console in, root volume, boot config, log drain".
- Impact: The root of the authority graph is ambiguous between two documents.
- Correction: Make 65 the single owner of the enumeration and have 25 invariant 3 reference it.

### R2-R4-17: The RDRAND-absent first-seed wait is unbounded and silent
- ID: R2-R4-17
- Severity: Low
- Target: 80 (item 9); 25 (step 4)
- Requirement: THPCS 34.2; completeness of the fallback design
- Evidence: Nothing bounds the wait or provides operator feedback; at the credited rate the expected wait is on the order of minutes on a quiet machine.
- Impact: On RDRAND-less hardware that passes the 01 checks, boot appears to hang at the first spawn with no console message.
- Correction: Declare the expected first-seed delay, emit a console message before spawn blocks on the fallback path, and record a bounded-boot-time decision; or make RDRAND mandatory per R2-R4-6, which removes the fallback.

## Reviewer R5: Claims, Qualification, and Documentation

Part 1, verification: 24 VERIFIED; R1-R5-2, R1-R5-11, and R1-R5-14 NOT RESOLVED (the register rows never received the Appendix F field values; the per-row candidate matrix does not exist in the design; asymmetric integration edges persist, including 65's "Depended on by: none" contradicted by 70 and 80).

Part 2, new findings:

### R2-R5-1: The declared dependency graph contains eleven two-document cycles, prohibited component-to-cross-cutting edges, an upward edge, and an unlayered document
- ID: R2-R5-1
- Severity: Critical (high impact, likely: violates the THPCS 2.3 acyclicity MUST and the design's own panic-enforced layering invariant)
- Target: 00 invariant 1; Integration Points of 05, 10, 15, 20, 25, 30, 40, 55, 60, 65, 70, 80
- Requirement: THPCS 2.3; 00 invariant 1
- Evidence: Both directions are declared for eleven pairs (20/40, 15/55, 15/60, 25/60, 25/30, 05/70, 10/70, 40/70, 70/80, 80/65, and 65's contradicted none). 00 invariant 1 states no component document depends on the cross-cutting documents, yet 05, 10, and 40 depend on 70 and 65 depends on 80; the same invariant requires strictly downward edges, yet 25 (L1) depends on 30 (L2); 01 appears in no layer at all.
- Impact: 00 mandates a build-time layer check that rejects an illegal edge; that check would reject the design's own declared graph. 70's claim that the init order is derived from the graph is false on a cyclic graph.
- Correction: Regenerate the graph from a single source and repair each class of defect: add a permitted-cycle register to 00 per THPCS 2.3 with one entry per mutual-service pair naming the interface each side owns; declare a handoff-data edge class for the boot pairs; remove the upward 25-to-30 edge by moving the ABI page definitions; assign 01 to the cross-cutting set; regenerate every Integration Points list from the repaired graph so the mirror rule becomes true.

### R2-R5-2: The composite rows that gate qualification carry no falsifiable objective, so the gate cannot fail
- ID: R2-R5-2
- Severity: Critical (high impact, likely: the qualification gate is vacuous and the THPCS 40.1 contract content MUST is unmet on the gating rows)
- Target: 90 (PC-C-1, PC-C-2, PC-C-3; secondary PC-15-3)
- Requirement: THPCS 40.1; 90's own schema and invariant 4
- Evidence: All three composite rows read "objective set at qualification", with no metric, tail percentile, target, or input distribution. A row with no target can never fail, so the gate can never block; setting the target after the first measurement removes the pre-registration discipline.
- Impact: The system-level qualification gate rests on rows that cannot produce a Failed status; the freeze decision would lock a gate whose pass condition is undefined.
- Correction: State the composite objectives now, before any measurement, with declared input distributions; targets revisable only through the register's revision mechanism and only before the first measurement of that row. Give PC-15-3 a decision rule (for example, 2 MiB pages enabled by default only if the TLB miss rate improves by a declared margin).

### R2-R5-3: Coverage rows 7, 12, and 17 claim designs that no document contains
- ID: R2-R5-3
- Severity: High (high impact, possible)
- Target: 01 (coverage rows 7, 12, 17); 65
- Requirement: 01 invariant 2; THPCS 44.4
- Evidence: Row 17 claims "Tether runtime and syscall wrappers designed in 65", but 65 contains no runtime library, syscall wrapper table, heap design, or startup convention. Rows 7 and 12 claim the PS/2 keyboard, but no document defines the keyboard controller; 65's Console holds only an input handle.
- Impact: The two entry surfaces that make R1 an interactive system (keyboard input and any user program at all) cannot be implemented from the design; the coverage table hides both gaps behind designed dispositions.
- Correction: Add both designs before freeze: a console input section (keyboard controller initialization and register contract per THPCS 44.4, IRQ1 delivery, scancode set and translation, key event queue) and a user-space runtime section (syscall wrapper table over 30's interface, user heap on sys_map with an allocator per THPCS 9.1, program startup convention).

### R2-R5-4: SMT-CANDIDATE support is claimed through a workbench that no document designs
- ID: R2-R5-4
- Severity: High (high impact, possible)
- Target: 90 (candidate matrix); 92
- Requirement: THPCS 29.2 and Appendix A; the 90-to-92 pointer
- Evidence: 90 states SMT-CANDIDATE is supported through the workbench, 92; 92 contains no workbench design, no candidate generation, none of the fifteen capabilities THPCS 29.2 requires. The word workbench appears in doc/ only in 90 itself.
- Impact: The register binds hot-path rows to a solver-generated candidate whose production infrastructure is undesigned.
- Correction: Mark SMT-CANDIDATE not-applicable-for-R1 with the recorded reason that no solver-generated candidates will be produced in R1 and a review trigger at R2 start, and amend the matrix defaults; or add the workbench design.

### R2-R5-5: Document 05 has no register rows although it sits on the path of many registered objectives
- ID: R2-R5-5
- Severity: Medium (medium impact, likely)
- Target: 90 (register rows); 00 invariant 3
- Requirement: consistency with 00 invariant 3
- Evidence: 05 owns context_switch_core (PC-20-1 path), ipi_resched (PC-20-2), ipi_shootdown (PC-15-2), and the entry trampoline state (PC-30-1), yet no PC-05 row exists. 65 is the same for the PC-C-3 console path.
- Impact: By the design's own rule, 05 cannot pass the release gate that funds implementation, and 05 is the first component in the init order.
- Correction: Add PC-05-1 (ipi_shootdown send-to-last-acknowledgement, 8 targets) and PC-05-2 (context_switch_core save-restore portion), or record an attribution rule in 90: a component whose mechanisms are measured exclusively through another component's rows is listed on those rows in a measured-components field.

### R2-R5-6: Construct-class invariants lack the verifying-row citation that 91 and 95 require
- ID: R2-R5-6
- Severity: Medium (medium impact, likely)
- Target: 91; Invariants of 15, 20, 25, 40, 50, 52, 55, 60, 65; 92
- Requirement: consistency with 91's rule and 95's mapping
- Evidence: The citations exist only for 05 invariants 2 and 3, 10 invariant 2, and 15 invariants 3 and 4; at least eighteen Construct-class invariants carry no row. 92 plans a Lean proof for 20's eligibility invariant but assigns it no row identifier.
- Impact: The Construct obligations map to nothing; the enforcement-class scheme silently degrades to review-only for most of the kernel's structural invariants.
- Correction: Add a mapping table to 92 listing every Construct-class invariant with a row identifier; alternatively split the class into Construct (row-named) and Review, and update 91 and 95.

### R2-R5-7: Two cross-references point at content the target document does not contain
- ID: R2-R5-7
- Severity: Medium (medium impact, likely)
- Target: 80 (exception records); 91 (Known Limitations); 95; 92
- Requirement: THPCS 52.3; internal consistency
- Evidence: 80's exception records name "the review board owner named by 95", a role 95 defines nowhere. 91 states instrumented-build support is recorded in 92, but 92 contains no record of instrumentation or sanitizer support for the pinned revision.
- Impact: The two recorded conformance exceptions have no identifiable approver; the six-mode build matrix depends on a toolchain capability whose status is unrecorded.
- Correction: Define the approving role in 95 and name it concretely in 80's table. Add a row to 92's dependency register recording whether the pinned toolchain supports the instrumented modes, with the absence path.

### R2-R5-8: The test design omits declared entry points and core components
- ID: R2-R5-8
- Severity: Medium (medium impact, possible)
- Target: 91 (fuzz table, conformance suites)
- Requirement: THPCS 37.1, 38.1, 38.5
- Evidence: 80's entry point list includes submission ring entries (50) and grant operations (60), yet the fuzz table has no target for 50's SQE batch and ring-index validation and no target for 60's grant sequences including the racing map-revoke case. The conformance list has no suite for 20 (EEVDF eligibility, RT throttle, slice guarantee, quiescence bound) and none for 60 (futex wake semantics, grant lifecycle, pipe timeout).
- Impact: The two untrusted-input paths most exposed to malformed input after the network stack are untested by design, and the scheduler and IPC components have no conformance suite.
- Correction: Add fuzz rows sqe-batch (50) and grant-ops (60); add conformance suites scheduler and ipc.

### R2-R5-9: The VGA text console assumes a display capability the declared firmware path does not guarantee
- ID: R2-R5-9
- Severity: Medium (medium impact, possible)
- Target: 65 (Console); 01 (mandatory hardware table, invariant 3); 70 (Handoff)
- Requirement: consistency with 01 invariant 3; THPCS 44.1
- Evidence: 65 presumes legacy VGA text mode; UEFI firmware hands off with a graphics output protocol framebuffer, not text mode, and machines without a compatibility module are not required to expose a usable text mode. 01's table contains no display row.
- Impact: On machines without functional legacy text mode the interactive console silently degrades to serial; the assumption is undeclared, so neither a refusal message nor a fallback is defined.
- Correction: Design the robust path: ksboot reads the graphics output protocol mode before ExitBootServices and records the framebuffer address, geometry, and format in Handoff; 65 renders an 8x16 ASCII font into the linear framebuffer with a software text buffer; the serial console remains the fallback.

### R2-R5-10: Policy tables occupy the Formal Definitions and Integration Points sections of 01
- ID: R2-R5-10
- Severity: Low (any impact, unlikely)
- Target: 01 (Formal Definitions, Integration Points)
- Requirement: doc standards 3.3, 3.6
- Evidence: The target matrix, the mandatory hardware table, and the release evidence mapping sit in Formal Definitions; the coverage table sits in Integration Points. This repeats the placement pattern corrected in 00 by round 1.
- Impact: The exact-structure rule is bent in the document that now carries the cross-cutting tables.
- Correction: Request the annex allowance from the standards owner, or move each table adjacent to the Algorithm procedure it instantiates and state that the tables are annexes to their sections.

### R2-R5-11: Residual structure gaps in 80, 90, and 95
- ID: R2-R5-11
- Severity: Low (any impact, unlikely)
- Target: 80 (Algorithm); 90 (Integration Points); 95 (Invariants, Known Limitations)
- Requirement: doc standards 3.4, 3.5; consistency with 91's EnfClass rule
- Evidence: 80's Algorithm carries no complexity statement; the not-applicable lines in 90 and 95 are misplaced outside the Algorithm sections; 95's five invariants carry no enforcement-class annotation.
- Impact: The annotations added for round 1 findings are absent or misplaced in three documents.
- Correction: Add the not-applicable line to 80's Algorithm; move the lines in 90 and 95 into their Algorithm sections; annotate 95's invariants.

### R2-R5-12: Coverage row 2 overstates the designed range of inventory sections 2.2 and 2.3
- ID: R2-R5-12
- Severity: Low (any impact, unlikely)
- Target: 01 (coverage row 2)
- Requirement: internal consistency with 70 Known Limitations and 01 rows 5 and 19
- Evidence: Row 2 claims 2.1 to 2.3 designed, but 2.2 includes boot fallback selection deferred to R2, and 2.3 includes the login screen and profiles deferred with accounts.
- Impact: The row claims a designed range wider than the design.
- Correction: Reword row 2 precisely per the deferrals.

### R2-R5-13: Editorial residuals in 25 and 90
- ID: R2-R5-13
- Severity: Low (any impact, unlikely)
- Target: 25 (Known Limitations); 90 (row PC-60-1)
- Requirement: doc standards section 1
- Evidence: 25 states "effective capacity decays negligibly", subjective and unquantified; PC-60-1's "futex wake-to-parked-task-wake" is not a defined metric name.
- Impact: One claim is unquantified and one metric cannot be measured as written.
- Correction: Replace the adverb with the computable bound; rename the PC-60-1 metric to a defined phrase.

### R2-R5-14: The documentation standard's signature rule names a language the project does not use
- ID: R2-R5-14
- Severity: Info
- Target: doc standards.md section 3.3; all documents in doc/
- Requirement: doc standards section 3.3; THPCS primary language declaration
- Evidence: Section 3.3 requires Rust struct/enum signatures while the project's primary language is Tether; every document uses Tether-shaped signatures.
- Impact: A literal reading of the standard finds all twenty documents non-conforming on signature language; the mismatch is a standards-side artifact.
- Correction: Recommend to the standards owner that section 3.3 be reworded to the project's implementation language. No design action; recorded as Info per 95's rule for standards findings.

## Dispositions (spec owner)

Carry-over dispositions first, then the 75 round 2 findings. All Applied or AppliedRedesign except two Rejected standards findings (R2-R5-14, and the standing R1-R4-22).

| Finding | Disposition | Applied in revision 3 |
|---|---|---|
| R1-R1-4 | AppliedRedesign | 20: RT accounting replaced by an 8x125 ms trailing-window accumulator checked at dispatch and every 125 ms while RT runs; running RT evicted at the exhaustion instant; invariant 5 restated with the delivery allowance |
| R1-R4-5 | Applied | 80, 95: approving authority defined as the spec owner per 95, approval recorded in round records; both exception rows updated |
| R1-R5-2 | Applied | 90: register rows restructured with the full Appendix F field set per row |
| R1-R5-11 | Applied | 90: full per-row candidate matrix table with the hot-path row class defined |
| R1-R5-14 | AppliedRedesign | all documents: Integration Points regenerated from the repaired graph; mirror rule now holds pairwise |
| R2-R1-1 | AppliedRedesign | 05, 20, 40: interrupt context performs only lock-free per-CPU publication; all scheduler mutations at the safe point or in the kworker; timer callbacks become DeferredWork |
| R2-R1-2 | AppliedRedesign | 15, 05: steal performs the teardown flush before reassignment; NOFLUSH policy stated |
| R2-R1-3 | Applied | 20: preemption delivery restored for busy targets; deadline armed to the earliest of timer, slice end, and throttle exhaustion; WakeFlags referenced |
| R2-R1-4 | Applied | 20: vd = ve + slice * 1024 / weight |
| R2-R1-5 | Applied | 05, 15: wait with interrupts enabled; self-targeted batch applied synchronously before the wait |
| R2-R1-6 | AppliedRedesign | 20, 40, 25, 60: NMI reads quiesce_gen only; quiescence_wait and cancel send ipi_resched; tickless entry checks a global waiter count |
| R2-R1-7 | AppliedRedesign | 00, all: permitted-cycle register; handoff-data edge class; upward edge removed; 01 layered; graph repaired (joint R2-R5-1) |
| R2-R1-8 | Applied | 20: per-task RR flag restored, quantum 750 us |
| R2-R1-9 | Applied | 20: RT latency bound stated as a design parameter; no hard real-time claim |
| R2-R1-10 | Applied | 20: ve initialized to the target rq vtime at first enqueue |
| R2-R1-11 | Applied | 20: idle task defined with the accounting exclusion |
| R2-R1-12 | Applied | 20: complexity restated O(k log n) per advance, O(log n) amortized per pick |
| R2-R1-13 | Applied | 20, 40: enforcement annotations moved to the Tether source audit |
| R2-R1-14 | Applied | 20: thresholds, RT window, kworker budget, slice floor moved to Formal Definitions as design parameters |
| R2-R1-15 | Applied | 05: context_switch_core infallible, validation by the caller |
| R2-R2-1 | AppliedRedesign | 10: state and refc packed into one 64-bit atomic word; retain and free are single CAS operations; drop_ref checked at zero |
| R2-R2-2 | AppliedRedesign | 15: install-time region revalidation under the AS lock; VP-15-2 extended |
| R2-R2-3 | AppliedRedesign | 60, 30: grant_create(as, range, perm) with a page-table walk and per-frame retain |
| R2-R2-4 | Applied | 10: buddy = head ^ (1 << order) in frame units |
| R2-R2-5 | AppliedRedesign | 05, 15, 20: flush_pending handshake under the AS lock inside the switch; initiator sets the flag under the AS lock |
| R2-R2-6 | AppliedRedesign | 15: steal performs the teardown flush (joint R2-R1-2) |
| R2-R2-7 | AppliedRedesign | 15, 55: shared writable file PTEs installed read-only; write fault marks dirty and re-installs writable |
| R2-R2-8 | Applied | 55, 25, 80: charge follows the faulting process; reclaim releases it; fs_read fills charged to the reader |
| R2-R2-9 | AppliedRedesign | 15, 70: ksboot constructs the direct map; present from kmain; KASLR window declared below the direct map |
| R2-R2-10 | Applied | 10: edge pool alloc and free paths; identity includes edge pools |
| R2-R2-11 | Applied | 10, 15: head-owned sub-frame rule with refc counting sub-mappings |
| R2-R2-12 | Applied | 15: AS lock declared with its discipline |
| R2-R2-13 | Applied | 10: all magazine accesses under preemption disabled |
| R2-R2-14 | Applied | 90: PC-15-1 scoped to 4 KiB faults |
| R2-R2-15 | AppliedRedesign | 10: dma and below4g deleted (mandatory IOMMU) |
| R2-R2-16 | Applied | 15: fault-event clause deleted; termination only |
| R2-R3-1 | AppliedRedesign | 30, 05: exit swapgs; KERNEL_GS_BASE semantics; switch saves and loads the user GS base; user GS policy declared |
| R2-R3-2 | AppliedRedesign | 70: low identity window covering the trampoline and handoff stub until SMP completes; removed with ipi_shootdown before Spawn |
| R2-R3-3 | AppliedRedesign | 40, 05: interrupt trampoline ring test and swapgs discipline |
| R2-R3-4 | AppliedRedesign | 05, 30, 40: NMI discovery path on IST2 via x2APIC ID MSR and RIP-relative table |
| R2-R3-5 | AppliedRedesign | 05, 30, 70: GDT, TSS, and the full MSR set declared (LSTAR, STAR, SFMASK, KERNEL_GS_BASE) |
| R2-R3-6 | Applied | 50: per-ring PRP list pool carved from the arena at ring creation; capacity rule stated |
| R2-R3-7 | Applied | 25, 70: KEF layout completed (file offsets, content flag, single x section); KIF inherits |
| R2-R3-8 | AppliedRedesign | 01: floor restated as x86-64-v3 plus INVPCID, PCID, x2APIC, invariant TSC; check rows added for AVX2 and BMI2 |
| R2-R3-9 | AppliedRedesign | 05, 15: as_switch primitive added; inline ISA text removed from 15 |
| R2-R3-10 | Applied | 15, 70: joint R2-R2-9 |
| R2-R3-11 | Applied | 01: baseline row superseded by the v3 declaration with enumerated bit positions |
| R2-R3-12 | Applied | 15, 30, 60, 00: per-document profile statements added; pipeline check noted |
| R2-R3-13 | Applied | 00: Handle layout declared (index low 16 bits, gen high 48) with the bit 63 argument |
| R2-R4-1 | Applied | 80, 70, 25: DelegatedKey usage scoping (kernel, init, driver, user_image) enforced at verify |
| R2-R4-2 | AppliedRedesign | 52, 25: socket queues charged to the process; ByteQuota a sub-limit; queued frames excluded from eviction |
| R2-R4-3 | AppliedRedesign | 70, 10: firmware quiescence step; boot-region retention table; invariant recorded |
| R2-R4-4 | AppliedRedesign | 92, 70, 01: supply-chain register added; references corrected; 48.1 evidence remapped |
| R2-R4-5 | Applied | 80: assets sentence and security objectives list restored |
| R2-R4-6 | AppliedRedesign | 01, 80: RDRAND mandatory with a refusal row; the ksboot reduced-entropy exception deleted (dead) |
| R2-R4-7 | Applied | 92, docs: Construct mapping table; rows added; remainder reclassified Audit with reasons; pipeline check extended (joint R2-R5-6) |
| R2-R4-8 | AppliedRedesign | 25, 55: quota returned on exit; 25's counter is the single charge owner; 55's map a derived diagnostic |
| R2-R4-9 | Applied | 55, 25: rights derivation defined; vol_mount requires write on the block-device handle |
| R2-R4-10 | Applied | 80: credit restricted to aperiodic sources; sampled quantity and bound stated; assumption recorded |
| R2-R4-11 | Applied | 80: entry trigger and kill-entry threshold restored as design parameters |
| R2-R4-12 | Applied | 65: forced reclaim gated on the OOM-kill cause |
| R2-R4-13 | Applied | 80: register rows 25 to 29 added (cli/sti, descriptor loads, XSETBV, PCIe config, hlt) |
| R2-R4-14 | Applied | 52: IPv4 row amended; segment length defined after the check; headers defined per row |
| R2-R4-15 | Applied | 80: KEF parser and ACPI parsing added to the entry-point list |
| R2-R4-16 | Applied | 65, 25: 65 owns the init grant enumeration; 25 references it |
| R2-R4-17 | AppliedRedesign | 01, 80: RDRAND mandatory removes the fallback; the wait finding is moot; reseed policy retained |
| R2-R5-1 | AppliedRedesign | 00, all: joint R2-R1-7; graph repaired and regenerated |
| R2-R5-2 | Applied | 90: composite objectives stated with distributions; revision-before-measurement rule; PC-15-3 decision rule |
| R2-R5-3 | AppliedRedesign | 65: keyboard controller design and user-space runtime section added |
| R2-R5-4 | AppliedRedesign | 90: SMT-CANDIDATE not-applicable-for-R1 with a recorded reason and an R2 review trigger |
| R2-R5-5 | Applied | 90: PC-05-1 and PC-05-2 added; measured-components attribution rule for 65 |
| R2-R5-6 | Applied | 92: joint R2-R4-7 |
| R2-R5-7 | Applied | 95, 80, 92: approving authority defined (spec owner); instrumented toolchain row recorded |
| R2-R5-8 | Applied | 91: sqe-batch and grant-ops fuzz rows; scheduler and ipc conformance suites |
| R2-R5-9 | AppliedRedesign | 70, 65: GOP framebuffer recorded in Handoff; software text buffer with an 8x16 font; serial fallback |
| R2-R5-10 | Applied | 01: tables declared as annexes to their sections; coverage table placed after the audit procedure |
| R2-R5-11 | Applied | 80, 90, 95: complexity lines placed in Algorithm; 95 invariants annotated |
| R2-R5-12 | Applied | 01: row 2 reworded precisely |
| R2-R5-13 | Applied | 25, 90: capacity bound stated; PC-60-1 metric renamed |
| R2-R5-14 | Rejected | standards change, no design action; recommendation recorded for the standards owner |

Round 2 outcome: Continue. Revision 3 follows.

