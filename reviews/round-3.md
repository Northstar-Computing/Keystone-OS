# Round 3 Review Record

Revision reviewed: a26fb8e (design revision 3)
Method: verification of every round 2 disposition plus a full re-attack, per `doc/95-review-protocol.md`. Each reviewer re-read all twenty documents in `doc/` in full. Reviewer text below is verbatim; only formatting was normalized.
Outcome: Continue. 92 of 97 checked findings VERIFIED; 5 NOT RESOLVED (R2-R3-12, R1-R5-14, R2-R5-1, R2-R5-11 partial, plus the R1-R1-4 carry-over now verified). 40 new findings: 5 Critical, 8 High, 18 Medium, 8 Low, 1 Info-level none.

## Reviewer R1: Scheduling and Execution Contexts

Part 1, verification:
- R2-R1-1: VERIFIED (20 lock comment and deferred-work handoff; 40 step 2 lock-free publication; timer callbacks as DeferredWork in the kworker); residual latency defect filed as R3-R1-6.
- R2-R1-2: VERIFIED (15 pcid comment: steal performs the teardown flush before reassignment; 05 NOFLUSH rule); residual gap filed as R3-R1-8.
- R2-R1-3: VERIFIED (20 wake path step 2 with the outranking rule, need_resched, mandatory IPI for tickless targets, and the Deadline arming paragraph).
- R2-R1-4: VERIFIED (20: vd = ve + slice * 1024 / weight).
- R2-R1-5: VERIFIED (05: self-targeted batch applied synchronously; wait with interrupts enabled; 15 mirrors).
- R2-R1-6: VERIFIED (20 quiescence item 3: NMI reads only; ipi_resched to targets; global waiter count).
- R2-R1-7: VERIFIED for the filed edges (00 edge classes and the permitted-cycle register); additional unregistered cycles filed as R3-R1-3.
- R2-R1-8: VERIFIED (20 rr flag, TaskConfig.rr, RR_QUANTUM in the parameters table).
- R2-R1-9: VERIFIED (20 RT latency contract stated as a design parameter, no hard real-time claim); contract delivery filed as R3-R1-7.
- R2-R1-10: VERIFIED (20 Task.ve: initialized to target rq vtime at first enqueue; SetWeight unchanged).
- R2-R1-11: VERIFIED (20 IdleTask defined with the accounting exclusion; vtime not advanced while only idle runs).
- R2-R1-12: VERIFIED (20: O(k log n) per advance, O(log n) amortized per pick); the flip-location mechanism filed as R3-R1-12.
- R2-R1-13: VERIFIED (20 invariant 2 and 40 invariant 3: Tether source audit, THPCS 49).
- R2-R1-14: VERIFIED (20 and 40 Design parameters tables).
- R2-R1-15: VERIFIED (05: infallible context_switch_core, validation by the caller).
- R1-R1-4: VERIFIED (20 RT throttle trailing RtWindow, denial at RT_LIMIT, eviction at the projected exhaustion instant, invariant 5 restated); allowance arithmetic filed as R3-R1-2.

Part 2, new findings:

### R3-R1-1: The EEVDF pick is undefined when no runnable Fair task is eligible
- ID: R3-R1-1
- Severity: Critical
- Target: 20 (Fair policy items 1 and 2; schedule() step 2; RunQueue.fair and vtime; the pull in step 3)
- Requirement: internal soundness of the stated policy
- Evidence: The pick is defined only as the eligible Fair minimum-vd node; the idle fallback applies only when the local queue is empty after a pull attempt. No rule covers a non-empty queue in which no task is eligible. That state is reachable through migration (pull with ve carried and no rebase onto a lower-vtime runqueue) and through departure of a credited task.
- Impact: In the undefined state an implementer either panics, runs idle, or force-picks. Running idle is catastrophic: vtime does not advance while only the idle task runs, so the runnable tasks never become eligible and the CPU idles permanently with runnable work.
- Correction: Add the missing pick rule: when the local queue is non-empty and no node is eligible, pick the node with minimum ve and run it. Additionally rebase ve on migration by the source and destination vtime difference. Record both rules in the VP-20-1 domain.

### R3-R1-2: RT_FAIR_GUARANTEE is not deliverable; the allowance is smaller than the safe-point-bounded eviction delay
- ID: R3-R1-2
- Severity: High
- Target: 20 (Design parameters; RT throttle; safe points item 4; invariant 5)
- Requirement: internal consistency; THPCS 42.2
- Evidence: The parameters table declares a 45 ms guarantee with a 5 ms allowance while SAFE_POINT_INTERVAL is 10 ms; the kernel is preemptible at safe points, so an RT task in a kernel section at the exhaustion instant delays its own eviction by up to SAFE_POINT_INTERVAL. Worst case leaves 40 ms for Fair, below the guaranteed 45.
- Impact: An RT task cycling through syscalls can hold the window open indefinitely; the audited invariant fails under the design's own parameters.
- Correction: Arm the preemption deadline to the projected exhaustion instant minus SAFE_POINT_INTERVAL (clamped at now), so eviction is requested one safe-point interval before true exhaustion; keeps the guarantee at 45 ms. Record the arithmetic in the parameters table.

### R3-R1-3: The dependency graph contains an unregistered cycle set larger than the permitted-cycle register, including an upward L1 to L2 edge
- ID: R3-R1-3
- Severity: High
- Target: 00 (edge classes; register; invariant 1); 25, 60, 55, 50 (Integration Points); 70 (init order)
- Requirement: THPCS 2.3; 00 invariant 1
- Evidence: The register sanctions only 20/40, 15/55, and 15/60. The declared edges nevertheless contain 25 (L1) depending on 60 (L2), an upward edge; 60 depends on 25, making an unregistered mutual cycle; and the strongly connected set {15, 55, 25, 60, 50} exists through paths such as 15 to 55 to 50 to 15. The 70 init order contradicts the claim of derivation from the repaired graph.
- Impact: The panic-enforced layer check rejects the specification's own integration lists, and the init order cannot be derived from the declared graph.
- Correction: Break the extra edges with the composition pattern already used for ImageSource: move handle transfer to a composition point in 30 (removing 25 to 60), and register the remaining strongly connected set with per-interface ownership, or compose 55's device I/O at init. Re-derive the 70 init order from the repaired graph and verify it topologically in the documentation pipeline.

### R3-R1-4: A remotely armed timer cannot maintain the armed-deadline invariant; the LAPIC timer is CPU-local
- ID: R3-R1-4
- Severity: High
- Target: 40 (Timer programming; invariant 2); 05 (signatures); 52 (retransmission timers)
- Requirement: internal consistency; THPCS 15.7
- Evidence: The x2APIC timer MSR is accessible only from the owning CPU, the heap is per-CPU, the register precondition for timer programming is "heap lock held", and no reprogram IPI exists. 52 places retransmission timers on the flow CPU's heap while the send path runs on the submitting CPU; timer_arm carries no locality rule.
- Impact: Any enqueue onto another CPU's heap that becomes the earliest event cannot reprogram the target's LAPIC deadline, so invariant 2 is false whenever a remote arm occurs; timeouts fire arbitrarily late.
- Correction: Declare timer_arm and timer_cancel local-only; 52 hands socket timer operations to the flow CPU's kworker as deferred work, which also brings the send path's TCP state onto the flow CPU. If a remote arm is ever required, add a timer-reprogram IPI. The local-only rule is the simpler and faster design for R1.

### R3-R1-5: The on_cpu clear to enqueue window permits a double enqueue
- ID: R3-R1-5
- Severity: Medium
- Target: 20 (Task.on_cpu; wake path step 3; invariant 7); 05 (context_switch_core)
- Requirement: THPCS 16.4; 20 invariant 1
- Evidence: No text states that the on_cpu clear and the enqueue occur in one rq-lock critical section. A waker observing on_cpu false between the clear and the switching CPU's enqueue enqueues the task; the switching CPU then enqueues the same task.
- Impact: The task is enqueued twice, violating invariant 1 and corrupting the augmented tree's aggregates.
- Correction: The switching CPU clears on_cpu and enqueues the outgoing task in a single rq-lock critical section; the wake path checks on_cpu under the target runqueue's lock. Extend VP-05-3's domain to the remote-waker race.

### R3-R1-6: Deferred-work activation waits for a return-to-user safe point and can stall up to 10 ms in kernel mode
- ID: R3-R1-6
- Severity: Medium
- Target: 20 (safe points item 1; deferred-work handoff); 40 (step 3); 90 (PC-50-1, PC-52-1, PC-52-2, PC-C-1, PC-C-2)
- Requirement: internal consistency between the safe-point rule and the latency objectives
- Evidence: An interrupt that returns to a kernel-mode task between safe points leaves the dwork bit pending for up to SAFE_POINT_INTERVAL before the kworker is even made runnable.
- Impact: All I/O completions and timer callbacks inherit a worst-case activation delay of 10 ms under kernel-heavy load; the PC-50-1 class objectives are not defensible.
- Correction: Consume the per-CPU publication on every interrupt return regardless of the interrupted ring: commit the accounting delta, run eligibility maintenance, and activate the kworker under the rq lock in the interrupted task's context. The preemption decision still waits for a safe point.

### R3-R1-7: The outranking relation omits RT over RT, and a running FIFO RT task has no armed deadline
- ID: R3-R1-7
- Severity: Medium
- Target: 20 (wake path step 2; RT class; Deadline arming; RT latency contract)
- Requirement: internal consistency
- Evidence: Wake step 2 enumerates RT over Fair and Fair over Fair; RT over RT is absent. A FIFO RT task has no quantum, so no slice end exists for it; the throttle deadline arms only when a Fair task is runnable.
- Impact: A higher-priority RT task waking on a CPU running a lower-priority FIFO RT task with no Fair task runnable matches no case, so the wake is not delivered until the running task blocks, unbounded; the stated RT latency contract is not delivered.
- Correction: Define outranking as the strict order over (class, priority): RT over Fair unconditionally, and RT over RT when the woken task's priority number is lower. Add the case to the wake enumeration; the need_resched plus ipi_resched mechanism then bounds wake-to-run by SAFE_POINT_INTERVAL plus the switch.

### R3-R1-8: The PCID steal leaves the victim address space's state undefined
- ID: R3-R1-8
- Severity: Medium
- Target: 15 (AddressSpace.pcid); 05 (as_switch)
- Requirement: THPCS 9.3; completeness of the R2-R1-2 fix
- Evidence: The text specifies the flush protecting the new owner but nothing about the victim: its pcid field is not invalidated, no rule covers its next as_switch, and no bound exists for repeated stealing beyond 4096 live address spaces.
- Impact: If the victim's pcid field keeps the stolen value, its next as_switch aliases the new owner's translations, reintroducing the hazard R2-R1-2 closed.
- Correction: On steal, set the victim's pcid to a sentinel (PCID-less), mark it flush_pending, allocate a fresh PCID at its next switch, with a just-stolen victim marked most-recently-used. Declare the live-address-space limit (4096) with a defined failure mode (KErr::Busy at as_create beyond the limit).

### R3-R1-9: No global lock-order discipline covers the non-runqueue locks
- ID: R3-R1-9
- Severity: Medium
- Target: 60 (wake; grant_revoke); 20 (park; invariant 3); 40 (heap lock)
- Requirement: THPCS 16.6
- Evidence: The only stated discipline covers rq pairs. The text nests bucket before rq (wake holds the bucket lock across each wake's rq acquisition), grant before AS, and potentially rq before heap. No order is stated among rq, heap, bucket, AS, grant, and domain locks.
- Impact: THPCS 16.6 requires a global lock order or another deadlock-prevention discipline; implementers must invent one, and a futex bucket lock held across a remote rq spin adds unbounded latency to unrelated operations.
- Correction: Add a global lock-order table (domain, heap, rq, AS, grant, bucket). Restructure wake to collect the woken list under the bucket lock and perform the wakes after dropping it; ordered by construction and faster.

### R3-R1-10: The Fair slice assignment rule is unspecified
- ID: R3-R1-10
- Severity: Medium
- Target: 20 (Task.slice; Fair policy item 2; Design parameters)
- Requirement: doc standards 3.4; internal completeness
- Evidence: slice is "ns granted for the current turn, minimum SLICE_FLOOR" and the table records only the floor; no rule assigns the value, no maximum exists, and the deadline, pick order, and invariant 4 all depend on it.
- Impact: The Fair policy cannot be implemented as stated; different choices produce different fairness and preemption behavior.
- Correction: State the rule in the parameters table: slice = clamp(SLICE_FLOOR * weight / 1024, SLICE_FLOOR, SLICE_MAX) with SLICE_MAX recorded (4 ms), or fix slice at SLICE_FLOOR.

### R3-R1-11: The hlt precondition contradicts the waiter-present tickless-decline rule
- ID: R3-R1-11
- Severity: Low
- Target: 80 (register row 29); 20 (quiescence item 3)
- Requirement: internal consistency
- Evidence: Row 29 requires "no waiters pending" while 20 arms a SAFE_POINT_INTERVAL timer and the CPU still idles between ticks, which requires halting with waiters pending.
- Impact: An implementer either busy-waits for up to 10 ms or violates the registered precondition.
- Correction: Reword the precondition to "idle task defined; the waiter-count rule of 20 applies: hlt is permitted with the timer armed when waiters are present".

### R3-R1-12: The eligibility-flip location mechanism is unspecified
- ID: R3-R1-12
- Severity: Low
- Target: 20 (RunQueue.fair; Fair policy item 4)
- Requirement: doc standards 3.4; consistency of the stated complexity
- Evidence: Locating the k nodes whose ve crosses the new vtime requires an index over ve among ineligible nodes; a vd-keyed tree with an eligible-minimum aggregate cannot enumerate them, and the only alternative is a full scan.
- Impact: The stated O(k log n) maintenance cost is not achievable with the declared structure.
- Correction: Add the augmentation: each subtree also stores the minimum ve among ineligible nodes, so the maintenance pass descends to the flipping nodes in O(k log n). Record it in the RunQueue.fair comment and VP-20-1.

## Reviewer R2: Memory and Allocation

Part 1, verification: all 16 round 2 findings VERIFIED, none NOT RESOLVED.

Part 2, new findings:

### R3-R2-1: The frames of an allocated multi-frame block have no specified state, and the coalesce guard can hand them out twice
- ID: R3-R2-1
- Severity: Critical
- Target: 10 (FrameMeta, FrameWord, transition table, invariants 1 and 6, alloc step 3, free step 2); 15 (huge fault, COW step 3, unmap step 5, Region.head)
- Requirement: THPCS 9.6, 11.4; consistency with 10 invariant 1
- Evidence: Alloc step 3 CASes only the returned head to (Owned, 0). For an order-9 allocation the other 511 covered frames keep (Free, 0); no step transitions them, and nothing states when head_of is set. Invariant 1 requires every frame in exactly one residence; the 511 are in none while their words read Free. The coalesce guard reads the word: freeing the frame immediately above an owned order-9 block computes a buddy that is the block's last sub-frame, reads (Free, 0), and merges it while the head still owns the block. The virtual split is equally unspecified: before any split the huge mapping holds one reference for the whole region; after the split, the first sub-region unmap drops refc from 1 to zero and frees the whole block under 511 live sub-regions. The live counter's granularity for an order-k allocation is unstated, and the head's free path never resets the covered frames' words.
- Impact: Double allocation of physical frames across processes; premature free of a block with live mappings; stale head_of routing. VP-10-2 and VP-10-5 would judge the covered frames Free and allocatable.
- Correction: At allocation of order k, transition every covered frame's word to (Owned, 0) inside the alloc critical section; set each sub-frame's head_of to the head in the same section. At the virtual split, the splitting operation elevates the head's refc to the number of live sub-mappings in one stated step. At the last drop, the free winner resets every covered frame's word before list insertion. live is updated by 2^k per order-k alloc and free. Extend VP-10-5's domain to the word states of all covered frames and the split-time elevation.

### R3-R2-2: The mprotect branch of the shared unmap algorithm is unspecified and, as written, performs an unmap
- ID: R3-R2-2
- Severity: High
- Target: 15 (the shared unmap/mprotect block, steps 1 to 6)
- Requirement: internal consistency; THPCS 11.3
- Evidence: The shared block specifies clearing PTEs and dropping references, and no step reinstalls PTEs with the new permission or states that mprotect drops no references. Implemented as written, mprotect clears the PTEs, never reinstalls them, and drops the frame references, unmapping the region instead of changing its permissions. The concurrent-fault window between the clear and any reinstall is open.
- Impact: Every mprotect call destroys the mapping it should reprotect; a racing fault can replace page contents with zeros.
- Correction: Specify the mprotect branch: update the permission bits of the existing PTEs in place with release stores on the same PFNs, no clear, no reinstall, no reference drop; the region record's perm changes under the AS lock; the shootdown flushes stale translations; the reference drop applies to unmap only. In-place updates close the fault window because the PTE stays present.

### R3-R2-3: Frames held by grant objects escape the charge accounting when the granter unmaps
- ID: R3-R2-3
- Severity: High
- Target: 60 (grant lifecycle); 25 (charged, invariant 6); 80 (objectives, stage 3)
- Requirement: THPCS 9.8; consistency with 80's objective on unaccounted memory
- Evidence: grant_create retains one reference per covered frame while the granter maps them, so the frames are charged to the granter as mappings. Nothing prevents the granter from unmapping its own range afterwards; a reference held by a grant object is not in 25's charged list, so the frame stays alive with no process's counter covering it.
- Impact: A process can hold frames outside its quota and outside the OOM victim score, repeated up to its handle capacity; an unprivileged process can exhaust physical memory while the kill policy aims at the wrong processes.
- Correction: Make the charge follow the frame until it returns to the pool, whatever holds the reference: a frame's charge persists through grant references and is released only when the frame is freed (revoke, eviction, or teardown). grant_create does not release the granter's charge; grant_revoke releases it at the reference drop. Mirror in 80 stage 3.

### R3-R2-4: grant_revoke unmaps stale recorded ranges and destroys the grantee's later mappings
- ID: R3-R2-4
- Severity: High
- Target: 60 (Grant.mappings, revoke step 3); 15 (unmap of Shared regions)
- Requirement: THPCS 34.4; consistency with 80's isolation objective
- Evidence: A grantee can unmap a Shared region like any other region, and no text removes the entry from the grant's list. grant_revoke then unmaps each recorded range. If the grantee unmapped the grant mapping and placed its own anonymous regions at the same vaddrs, revoke unmaps those regions and drops their references.
- Impact: The granter can at any time unmap and free whatever the grantee currently has at the recorded vaddrs, including private data placed there after lawfully unmapping the grant mapping.
- Correction: Close the staleness at both ends: the grantee's unmap of a Shared region removes the matching entry from the originating grant's mappings list under the grant lock (15's unmap path calls 60); grant_revoke revalidates each recorded mapping against the current region table (kind Shared with this grant's id) and skips entries that no longer match, with the skip counted. State both in 60 and 15.

### R3-R2-5: The write-fault routing contradicts itself between the File-shared rule and the numeric COW trigger
- ID: R3-R2-5
- Severity: Medium
- Target: 15 (fault steps 2 and 3); 55 (write path sentence)
- Requirement: internal consistency; THPCS 11.7
- Evidence: Step 2's File-shared bullet re-installs writable on a write fault; step 3 routes a write fault to COW when "refc above 1 after the mapping's own retain". A shared file mapping holds the cache's reference plus its own mapping reference, so refc is 2, above 1, and the numeric trigger routes the shared write fault into the COW path.
- Impact: An implementer coding the guard from step 3's parenthetical copies shared file pages instead of writing through; data written through shared mappings is lost at the next crash and invisible to fsync.
- Correction: Route by region kind and delete the numeric trigger: a write fault on a File private region takes COW; a write fault on a File shared region marks the frame dirty and re-installs writable; the refc value never selects the path.

### R3-R2-6: The framebuffer has no mapping path into the console service's user address space
- ID: R3-R2-6
- Severity: Medium
- Target: 65 (Console.fb); 15 (RegionKind::Device); 70 (Handoff framebuffer record)
- Requirement: THPCS 11.1; internal consistency
- Evidence: No document specifies how the framebuffer becomes mapped in the console service's address space: RegionKind::Device takes a PciAddr and the GOP framebuffer is not a PCIe device; grants are created over existing mappings; spawn maps nothing beyond the ABI pages; the direct map is kernel-only.
- Impact: The console service cannot access the framebuffer as specified; only the serial fallback is reachable.
- Correction: Declare one mechanism: 70 records the framebuffer range in the Handoff; 15 installs it at spawn as a Device region keyed by a Handoff id, RW, NX, write-combining; 25's spawn maps it into the console service at a recorded vaddr. Register the mapping in the unsafe operation register.

### R3-R2-7: The 92 obligation table does not match the invariants cited to it
- ID: R3-R2-7
- Severity: Medium
- Target: 92 (obligation rows; Construct mapping table); 10 (invariant 5)
- Requirement: CEP-SMT-01 sections 2 and 3; consistency with 92 invariant 1
- Evidence: The mapping table cites VP-05-4, VP-10-5, VP-15-3, VP-20-1, VP-20-2, VP-25-3, VP-40-2, VP-50-2, VP-60-1, VP-60-2, and VP-65-1; the obligation table contains none of them, and VP-15-3 is defined nowhere. 10 invariant 5 cites VP-10-3 for an identity that omits edge pools while VP-10-3's predicate includes them.
- Impact: The flush_pending handshake has no verification row; the citation check fails; the accounting row verifies a different identity than the one cited.
- Correction: Rewrite the obligation table to contain every cited row with predicate, domain, and bounds. VP-15-3's predicate: the handshake under the AS lock establishes that no CPU returns to user mode holding a stale translation for a range whose initiator has returned. Correct VP-10-3 to include edge pools in the identity.

### R3-R2-8: The free path's edge routing predicate is not decidable as phrased
- ID: R3-R2-8
- Severity: Low
- Target: 10 (free step 2; FrameWord spare bits)
- Requirement: doc standards 3.3; THPCS 9.1
- Evidence: Free step 2 routes to "the edge pool if the frame came from an edge pool", but FrameMeta records no origin and the word's spare bits are zero.
- Impact: An implementer must invent the classification; the wrong choice fails the in-domain check and leaves the frame with no destination.
- Correction: State the decidable form: a frame is edge-classified when it is not inside any BuddySpan of the domain, a lookup against Domain.spans; or record the classification in the spare bits at handoff. State which.

## Reviewer R3: ABI, Assembly, and Target

Part 1, verification: 12 of 13 round 2 findings VERIFIED; R2-R3-12 NOT RESOLVED (60 carries no per-profile statement and no pipeline check exists; the statement was added only to 15, 30, and 25).

Part 2, new findings:

### R3-R3-1: No per-task kernel stack exists; every blocking path parks on a shared per-CPU stack whose contents cannot survive a deschedule
- ID: R3-R3-1
- Severity: Critical (high impact, certain: the design contains no mechanism at all)
- Target: 05 (PerCpu, context_switch_core), 20 (TaskCtx, spawn), 30 step 4; cross-domain: 60 wait_compare, 50 io_wait, 15 File fill
- Requirement: THPCS 15.7, 5.9; completeness of the park mechanism
- Evidence: 05 declares the only stack a syscall can run on as the per-CPU kernel stack, and 30 step 1 runs every syscall on it. 30 step 4 parks the task; 60 parks the task; 15 drops the AS lock during a File fill. No document allocates a kernel stack per task: TaskCtx carries no kernel RSP; 25's spawn creates only the user stack; the plural kernel stacks note in 20 is defined nowhere.
- Impact: A parked task holds its kernel frame on a per-CPU stack that the next syscall overwrites. With more tasks than CPUs, every blocking syscall, futex wait, io_wait, and file-fill fault is unimplementable as specified.
- Correction: Introduce per-task kernel stacks: one 16 KiB stack per task with a guard page below, quota-charged, allocated at spawn; TaskCtx gains the kernel RSP and the first-run entry point; PerCpu gains the current task's kernel stack top, published at context switch before user return, and TSS.rsp0 is set to it at every switch so ring-3-origin exceptions enter on the current task's stack (no IST for #PF). IST1 to IST3 remain for the interrupt fast path, NMI, and double fault. The per-CPU trampoline stack can then be deleted.

### R3-R3-2: 05 invariant 5 on KERNEL_GS_BASE contradicts the swapgs pairing that 30's entry and exit contracts require
- ID: R3-R3-2
- Severity: High
- Target: 05 (MsrSet, invariant 5), 30 steps 1 and 5; 92 VP-05-4
- Requirement: THPCS 22.1; internal consistency; defensibility of a Construct-verified invariant
- Evidence: Invariant 5 requires KERNEL_GS_BASE to always hold the user GS base of the context that will next run in ring 3, but 30 step 1 requires the post-swapgs GS.base to be the per-CPU pointer, possible only if KGSB held the per-CPU pointer at the end of the ring-3 interval, which 30 step 5's exit swapgs produces. The specification is unsatisfiable as written; VP-05-4 encodes a property that cannot hold.
- Impact: An implementer satisfying invariant 5 during ring 3 makes the entry swapgs load a user-influenced value into GS.base, a kernel-integrity failure; an implementer following the operative convention violates the invariant.
- Correction: Restate invariant 5 as the two-interval rule: while in ring 0, KGSB holds the user GS base of the context that will next run in ring 3; while in ring 3, and from the exit swapgs to the sysret, KGSB holds the per-CPU base; the entry and exit swapgs exchange the two. Update VP-05-4's predicate.

### R3-R3-3: The NMI GS mechanism is specified on the entry side only; the return swapgs and the entry_depth transitions are undefined
- ID: R3-R3-3
- Severity: High
- Target: 05 (NMI discovery path, entry_depth), 30 step 6, 40 NMI context
- Requirement: THPCS 15.4, 22.1; defensibility of the tolerance claim
- Evidence: No document states the return side: after a ring-3-origin NMI that swapped, nothing performs the matching swapgs before iretq. entry_depth has no defined setter, values, or transition points.
- Impact: The first ring-3 NMI corrupts the GS pairing: the kernel per-CPU base is disclosed to user mode and the following syscall runs the kernel on a user-influenced GS.base.
- Correction: Prefer the simpler and faster design: declare the NMI handler GS-free end to end. The discovery path already provides GS-independent per-CPU access and 40 restricts NMI work to NMI-safe buffers, so the swapgs clause can be deleted outright and the interrupted GS state is preserved by construction; delete entry_depth under the GS-free design.

### R3-R3-4: The user-space console requires ring-3 device access that no mechanism in the design provides
- ID: R3-R3-4
- Severity: High
- Target: 65 (Console, Kbd, Init step 3); cross-domain: 05 (Tss), 40, 15 (Device regions), 60 (grants), 80 (rows 9 and 28)
- Requirement: THPCS 22.5, 7.4, 34.8; internal consistency between 65, 40, and 80
- Evidence: 65's Kbd places device registers in the user-space console service with an Mmio type, and the Algorithm instructs it to initialize the PS/2 controller. No mechanism grants ring-3 device access: no io_bitmap, no iopl path, no port-I/O or device-mapping syscall, grants are frame-based, Device regions are driver-declared, and 80 row 28 places BAR access at ring0. PS/2 ports are port I/O, not MMIO, so the typing is also wrong.
- Impact: The R1 console cannot be built; a naive fix via the TSS io_bitmap exposes the entire port space, contradicting the trust boundaries.
- Correction: Declare the kernel the sole device owner: the PS/2 controller init and ISR in 40's platform path; the serial port init and write in a 40 platform driver; the framebuffer mapped into the console service's AS by the kernel at spawn as a Device region (w only, write-combining), recorded in the init grant set, revocable at teardown. Delete "regs: Mmio<0x60/0x64>" from 65; the console service becomes event and render only. Type kernel-side port access as port I/O behind a dedicated abstraction.

### R3-R3-5: The mandatory feature table does not cover the declared v3 floor or the features the design itself uses
- ID: R3-R3-5
- Severity: Medium
- Target: 01 (mandatory hardware table); 05 (XSAVEOPT); 20 and 40 (LAPIC deadline)
- Requirement: THPCS 21.1, 21.4; consistency with the declared floor
- Evidence: The v3 row verifies only five features while the declared floor additionally requires BMI1, F16C, FMA, LZCNT, MOVBE, CMPXCHG16B, POPCNT, SSE3, and SSSE3. 05 uses XSAVE and XSAVEOPT with no check rows. 20 and 40 arm the LAPIC deadline without declaring the timer mode; TSC-deadline mode requires leaf 1 ECX bit 24.
- Impact: The gate under-checks its own declaration; the first context switch faults on a part without XSAVE; the timer path is unimplementable without a declared mode.
- Correction: Publish the complete masks as constants or enumerate every bit of the declared floor; add rows for XSAVE, XSAVEOPT, and the timer mode (TSC-deadline: check bit 24 and add MSR 0x6E0 to the register).

### R3-R3-6: 00's L0 primitive name list is stale and 40 inlines a target-specific timer access
- ID: R3-R3-6
- Severity: Medium
- Target: 00 (L0 rule and primitive list); 40 (timer programming); 05 (boundary signatures)
- Requirement: THPCS 21.2; consistency with 00's layering rule
- Evidence: Of the nine names 00 lists, tlb_shootdown_batch exists nowhere (05's primitive is ipi_shootdown over a BatchDesc); syscall_entry, syscall_exit, and timer_reprogram have no owning signature; 40's algorithm inlines the LAPIC MSR access, a target-specific mechanism in an L1 document.
- Impact: On KS-B the timer reprogram and the trampolines are different mechanisms, so the inline text must be rewritten rather than rebound; the layer check cannot validate names against signatures.
- Correction: Add timer_reprogram to 05 (KS-A: the LAPIC timer MSR sequence; KS-B: the architectural timer) and have 40 call it; reconcile 00's list with 05's signatures; state the trampolines' joint ownership.

### R3-R3-7: The declared getcpu fast path has no data source
- ID: R3-R3-7
- Severity: Medium
- Target: 30 (AbiData, AbiCode, Known Limitations)
- Requirement: THPCS 20.1; doc standards 3.3; completeness of the ABI
- Evidence: AbiCode declares entry_getcpu while AbiData publishes only an online-set bitmap; no RDTSCP or IA32_TSC_AUX appears anywhere, and the syscall list has no getcpu entry.
- Impact: The function cannot be implemented from the declared ABI surface.
- Correction: Declare RDTSCP (add the row to 01), program IA32_TSC_AUX = CpuId at bring-up (add the MSR to 05's MsrSet and a row to the privileged register), and define entry_getcpu as rdtscp returning TSC_AUX; roughly 20 to 30 cycles. Alternatively drop getcpu and serve it through sys_clock_ops.

### R3-R3-8: Exception handling is defined for page faults only; the remaining exception vectors and the double-fault handler are unspecified
- ID: R3-R3-8
- Severity: Medium
- Target: 40 (vector table), 15 (fault path), 05 (IDT, IST3), 80 (entry-point list)
- Requirement: THPCS 35.3; internal completeness
- Evidence: No document defines the outcome of ring-3 #GP, #UD, #NM, #XM, #MF, or #SS, although the threat model grants the attacker full user code. No #DF handler contract exists although IST3 is allocated.
- Impact: The IDT cannot be filled from the specification; a user-mode privileged instruction has an undefined result.
- Correction: Declare the exception table in 40: #PF via 15; ring-3 #GP, #UD, #NM, #XM, #MF, #SS: terminate the task with KErr::Fault and an audit event; the same vectors from ring 0: kernel panic; #DF on IST3: halt with a declared message; #DB: reserved and unused in R1. No IST for #PF.

### R3-R3-9: ksboot executes RDRAND before any feature check can refuse it
- ID: R3-R3-9
- Severity: Low
- Target: 70 steps 2 and 4
- Requirement: THPCS 21.3; consistency of the refusal path
- Evidence: Step 2 draws from RDRAND; the RDRAND check sits in step 4's Early phase, after ksboot has executed the instruction.
- Impact: On a CPU without RDRAND, ksboot takes #UD before any check; the refusal message is unreachable.
- Correction: ksboot performs its own CPUID check before the first RDRAND and halts with the declared message.

### R3-R3-10: The image-load permission rule is an undefined phrase
- ID: R3-R3-10
- Severity: Low
- Target: 25 step 3
- Requirement: THPCS 20.2; doc standards 3.3; consistency with 15 invariant 2
- Evidence: "map with the declared perms intersected with rw". No rw set is defined; read literally, the intersection strips x from exec sections, contradicting the KEF validation and 15's image-only x rule.
- Impact: The effective permission of a mapped image section cannot be determined from the text.
- Correction: Replace with "map with the declared perms (validated at load: rx or rw, never wx)".

### R3-R3-11: The transfer of control to kmain is no longer stated
- ID: R3-R3-11
- Severity: Low
- Target: 70 steps 2 to 4
- Requirement: internal completeness; doc standards 3.4
- Evidence: Revision 2 ended step 2 with the jump to kmain; revision 3 ends at ExitBootServices and the GOP record, and no step performs the jump, although BootRecord still timestamps t_kmain and step 4c says the kernel runs from the first instruction.
- Impact: The loader-to-kernel boundary is implied but unstated.
- Correction: Restore the sentence at the end of step 3: ksboot jumps to kmain at the higher-half entry with the Handoff; the CR3 handoff is this jump.

### R3-R3-12: 55 cites a v2 baseline that 01 no longer declares
- ID: R3-R3-12
- Severity: Low
- Target: 55 Formal Definitions and Known Limitations
- Requirement: internal consistency after the R2-R3-8 redesign
- Evidence: 55 says SSE4.2 is inside the x86-64-v2 baseline; 01 now declares the v3 floor.
- Impact: A stale cross-reference.
- Correction: "SSE4.2 is inside the x86-64-v3 floor (01)".

## Reviewer R4: Security and Verification Evidence

Part 1, verification: all 17 round 2 findings VERIFIED plus the R1-R4-5 carry-over; none NOT RESOLVED.

Part 2, new findings:

### R3-R4-1: grant_create over kernel-half ranges escalates to full kernel memory access
- ID: R3-R4-1
- Severity: Critical
- Target: 60 (Grant lifecycle step 1); 30 (step 4); 15 (RegionKind, direct map)
- Requirement: THPCS 34.8, 34.4; consistency with the 80 objectives and 15 invariant 7
- Evidence: grant_create walks the granter's page tables and requires every covered page to be mapped with the required perm. The direct map is RW and the kernel image is RX in every PML4, so a w grant over a direct-map range and an r grant over the kernel image both pass the stated check as written. grant_map installs at a caller-chosen vaddr with no validation.
- Impact: The malicious process grant_maps the retained frames at a user vaddr and reads and writes all kernel memory, including kernel stacks, the DRBG state, and the trust store. Full kernel compromise by one unprivileged syscall, present in the specified text.
- Correction: Add a domain rule to 60 grant_create: the range must lie entirely in the user half, exclude the fixed ABI pages, and every covered page must be covered by a user-kind region record (Anon, File, Shared) whose effective perm satisfies the request; the walk reads region records under the AS lock rather than raw PTEs; any Device, Kernel, or supervisor mapping rejects with KErr::Perm. Add the matching validation to grant_map (user half, no ABI pages, no overlap). Mirror in 30 step 4 and add VP-60-3.

### R3-R4-2: The user-space console service has no authorized device-access mechanism
- ID: R3-R4-2
- Severity: High
- Target: 65 (Console and Kbd definitions, Init step 3); 30 (syscall list); 40 (irq_register); 15 (Device regions)
- Requirement: THPCS 34.8, 35.2, 13.1
- Evidence: 65 is L3 user space and owns the console driver, with Kbd placing PS/2 registers in user space typed Mmio and the framebuffer from the Handoff. The 30 syscall list contains no interrupt-registration, port-I/O, or device-mapping entry; ring 3 cannot execute port I/O at all without an I/O privilege grant that no document provides.
- Impact: The console service cannot start. Any naive fix breaks the privilege boundary: io_bitmap exposes every port; an unrestricted device-mapping syscall lets any process map any device. The console path is a declared asset and objective in 80.
- Correction: Specify the authorized interface: a kernel-side console stub that owns the PS/2 port I/O and the IRQ1 registration (40 platform path, register row 9) and exposes a bounded key-event queue to the console service through a handle, plus a one-time Device mapping of the framebuffer created by the kernel during 70 Spawn for the process holding the console-out handle, recorded in 15 with a driver-declared perm and an owner. Correct the Kbd register type to port I/O and name the owning interface per THPCS 35.2.

### R3-R4-3: KEF pre-verification parsing lacks declared bounds and an uncharged read buffer
- ID: R3-R4-3
- Severity: Medium
- Target: 25 (KEF format and Algorithm step 1); 80 (register row 14)
- Requirement: THPCS 34.3
- Evidence: The KEF grammar has an unbounded sections vector with no section-count cap, no file_off and len bound against the container length, no vbase plus len overflow check, and no total-size bound. The structure is parsed before the signature can be verified. Register row 14 states "full read before verify" with no size bound and no charge rule.
- Impact: The pre-verification parse can be driven to unbounded or overflowing computation on hostile structures, and the full read can consume kernel memory proportional to an attacker-chosen file size before any quota check rejects it.
- Correction: Add a validation table to 25 step 1: section count cap, per-section file_off and len bounded by the container length, vbase 4 KiB aligned with no overflow and pairwise disjointness, at most one x section, ZeroFill carries no digest, and a declared maximum container size (64 MiB) with the read buffer charged to the spawning process's quota and KErr::NoMem on breach.

### R3-R4-4: The thirteen mapped verification rows are identifiers without predicates or domains
- ID: R3-R4-4
- Severity: Medium
- Target: 92 (obligation table and Construct mapping paragraph)
- Requirement: CEP-SMT-01 sections 2.1 and 3
- Evidence: The obligation table contains none of the thirteen rows the mapping table cites; they exist as one-line sketches with the blanket statement that bounds follow the VP-10 pattern.
- Impact: Thirteen rows exist as names only, so the Construct-class invariants they verify have no specified task, and the citation check passes on identifiers that carry no verifiable content.
- Correction: Extend the obligation table with the thirteen rows, each with profile, predicate, domain, and bounds in the same form as VP-10-1 through VP-55-1, and delete the blanket-pattern paragraph.

### R3-R4-5: The OOM victim score selects the process nearest its own quota, not the largest consumer
- ID: R3-R4-5
- Severity: Medium
- Target: 80 (stage 3); 25 (quota and charged)
- Requirement: THPCS 11.7; soundness of the policy
- Evidence: The score is charged over quota; quota is set at spawn within a wide range and is not proportional to need. No document protects init or the console and log services from selection, states a tie-break, or defines the no-eligible-victim case.
- Impact: The score ranks processes by how close they are to their own limits; a large-quota process consuming several times more than anyone else can carry a lower score, so the policy kills frugal processes before the dominant consumer. Killing init destroys supervision system-wide.
- Correction: Select by absolute charged frames first, charged over quota only as a secondary preference among near-equal consumers; define an OOM-protected set (init, console, log) skipped unless it is the only remaining candidate; add a tie-break and a defined refusal outcome when no unprotected process has a nonzero charge.

### R3-R4-6: Runtime RDRAND health-test failure has no defined behavior
- ID: R3-R4-6
- Severity: Medium
- Target: 40 (EntropyPool and entropy paragraph); 80 (item 9); 01 (RDRAND row)
- Requirement: THPCS 34.2, 34.1; completeness of the entropy design
- Evidence: No document states what happens when the continuous tests fail after boot: whether samples are discarded, credit stops, the DRBG keeps serving, getrandom returns an error, or the event is audited. The post-seed behavior of the estimate counter is unstated.
- Impact: A DRBG whose source fails health checks mid-operation and keeps serving is the standard failure mode the tests exist to catch; the design leaves the choice to the implementer.
- Correction: On a continuous health-test failure: quarantine the source (no further credit, samples discarded), audit through the LogRing, the DRBG serves only until its declared reseed bound and then returns a declared error (extend KErr or reuse KErr::Busy with a documented meaning); the estimate resets to zero at each successful reseed. Add the failure path to the 91 obligations.

### R3-R4-7: ksboot consumes RDRAND before the mandatory feature check that guards it
- ID: R3-R4-7
- Severity: Low
- Target: 70 (steps 2 and 4); 01 (mandatory table)
- Requirement: internal consistency; completeness of the refusal design
- Evidence: Step 2 draws from RDRAND; the check sits in step 4, after ksboot has executed.
- Impact: On a CPU without RDRAND, ksboot takes an undefined-opcode exception; the refusal message is never printed.
- Correction: ksboot performs the CPUID check itself before first use and halts with the declared message.

### R3-R4-8: Two stale references still gate vol_mount on the transfer right
- ID: R3-R4-8
- Severity: Low
- Target: 55 (Signatures comment); 80 (register row 21)
- Requirement: internal consistency with the R2-R4-9 rule
- Evidence: The signature line still reads "transfer-gated (25)" and register row 21 still reads "transfer-gated handle".
- Impact: Both contradict the applied rule and restate the conflation R2-R4-9 removed.
- Correction: Update both fields to "write right on the block-device handle (55)".

### R3-R4-9: TCP segment length is undefined for IPv6-carried segments
- ID: R3-R4-9
- Severity: Low
- Target: 52 (per-protocol validation table, TCP row)
- Requirement: THPCS 34.3; completeness of the R2-R4-14 fix
- Evidence: The TCP row references the IPv4 row's definition; for TCP over IPv6, segment length is the payload length minus the consumed extension-header bytes, and no row defines it.
- Impact: The bounds check over IPv6 compares the data offset against an undefined quantity.
- Correction: Add the definition to the IPv6 row and reference both in the TCP row.

## Reviewer R5: Claims, Qualification, and Documentation

Part 1, verification: R1-R5-2 and R1-R5-11 VERIFIED; R1-R5-14, R2-R5-1, and R2-R5-11 NOT RESOLVED (asymmetric edges persist; the 25/60 pair still declares mutual dependence outside the register; in 95 the complexity line and invariant-class annotation remain outside their sections). Of the fourteen round 2 findings, eleven VERIFIED, three covered by the NOT RESOLVED set above.

Part 2, new findings:

### R3-R5-1: The mandatory feature table does not establish the baseline it claims to check
- ID: R3-R5-1
- Severity: Critical (high impact, likely: technically unsound; the boot gate rejects the declared target population)
- Target: 01 (mandatory hardware table and target matrix); 70 (step 4)
- Requirement: THPCS 21.1, 21.3, 21.5; consistency with 01 invariant 3
- Evidence: The INVPCID row reads "CPUID 7 EBX bit 16". Bit 16 of leaf 7 EBX is AVX512F; INVPCID is bit 10 of the same register. The v3 row verifies only five features while the declared floor additionally requires BMI1, F16C, FMA, LZCNT, MOVBE, CMPXCHG16B, POPCNT, SSE3, and SSSE3.
- Impact: The INVPCID gate reads the AVX512F bit, so every v3 CPU without AVX512F, the majority of the v3 population, is refused boot with a message that misreports the cause. In the other direction, a CPU presenting AVX2 and BMI2 but lacking the rest passes the gate and can execute v3 code the compiler emitted, violating THPCS 21.3 and 21.5.
- Correction: Correct the INVPCID check to leaf 7 EBX bit 10. Extend the v3 row to the complete feature set: leaf 7 EBX bits 3 (BMI1), 5 (AVX2), 8 (BMI2); leaf 1 ECX bits 0 (SSE3), 9 (SSSE3), 12 (FMA), 13 (CMPXCHG16B), 19, 20 (SSE4.1, SSE4.2), 22 (MOVBE), 23 (POPCNT), 29 (F16C); leaf 0x80000001 ECX bits 0 (LAHF/SAHF) and 5 (LZCNT). Alternatively restate the baseline as exactly the checked set and stop calling it v3.

### R3-R5-2: Candidate matrix not-applicable reasons do not cover five rows
- ID: R3-R5-2
- Severity: High
- Target: 90 (candidate matrix)
- Requirement: THPCS 41.2 and Appendix B
- Evidence: The blanket reason covers only PC-70-1, PC-55-2, PC-40-1, PC-40-2, PC-C-1 to PC-C-3, and PC-15-3. Five rows carry no applicable reason: PC-05-1, PC-15-2, PC-50-2, PC-52-1, and PC-80-1, which its own row says gates PC-70-1 and every spawn, exactly the routine class the intrinsic and assembly candidates exist for.
- Impact: At qualification the candidate-set obligation for those five rows is silently dropped; the exclusion of PC-80-1 has no recorded justification.
- Correction: Add per-row technical reasons: PC-05-1 and PC-15-2, dominated by IPI delivery and invalidation hardware latency rather than instruction selection; PC-50-2, device ceiling bounds the result; PC-52-1, receive path dominated by NIC DMA latency while PC-52-2 covers the same path's instruction cost; PC-80-1, add it to the hot-path class.

### R3-R5-3: Register rows omit the numerical field, reasons for not-applicable entries, and non-degenerate input distributions
- ID: R3-R5-3
- Severity: Medium
- Target: 90 (register row table and PerfContract schema)
- Requirement: THPCS 40.1; consistency with 90's own schema
- Evidence: The schema carries a numerical field but the table has no Numerical column; the Limits and Determinism cells of most micro rows are bare "not applicable" with no reason; PC-50-1 and PC-50-2 state no working-set extent or access distribution; PC-C-1 gives a file-size range with no distribution.
- Impact: The falsifiability of the affected rows depends on unstated quantities: a 4 KiB random read over a 100 MiB working set and over a 4 GiB working set produce different p99 values. Two implementers can build different benchmarks and both be conformant.
- Correction: Add a Numerical column; fill every bare not-applicable cell with its reason; declare the working sets (uniformly random 4 KiB offsets over a declared 256 MiB working set) and the PC-C-1 size mix.

### R3-R5-4: Eleven new verification rows are declared by name only, without the plan's own schema fields
- ID: R3-R5-4
- Severity: Medium
- Target: 92 (Construct-class mapping table and the new-row declaration)
- Requirement: CEP-SMT-01 sections 2.1 and 3
- Evidence: None of the eleven cited rows appears in the obligation table with the VRow fields; the paragraph below declares them with one-line sketches and a blanket bounds statement.
- Impact: The Construct-class invariants cite rows that cannot be executed or reviewed as specified; the E1 target at design close cannot be met for them.
- Correction: Add the eleven rows to the obligation table with full VRow fields, for example VP-60-1: profile OWNERSHIP, predicate "for every grant, all recorded mappings are removed by shootdown before the grant's last reference drops", domain "one granter, up to 4 targets, up to 8 recorded mappings each, one revoke racing one grant_map", bounds "60 steps, 60 paths, 10 loops, 30 s, 512 MiB".

### R3-R5-5: Failure-path obligations omit cancellation, device failure, the memory-pressure stages, and crash recovery
- ID: R3-R5-5
- Severity: Medium
- Target: 91 (failure-path obligations and conformance suites)
- Requirement: THPCS 37.3
- Evidence: Not covered anywhere in 91: task cancellation (20's safe-point unwinding, 25's teardown step 1, 30's park revalidation), the device reset path (50), the memory-pressure stages of 80, the crash-consistency recovery of 55, and the LogRing wrap on a read-only volume.
- Impact: Cancellation unwinding is the highest-risk error path in the kernel; the OOM policy chooses which process dies; the recovery path carries the crash-safety claim. The implemented suite would violate 37.3.
- Correction: Extend the obligations: cancellation of a parked syscall and of a task mid-teardown; device-failure injection driving the 50 reset path; a memory-pressure harness driving the 80 stages with the dampening counters checked; torn-root and stale-generation images for mount recovery plus a crash-consistency test interrupting between the data-durability point and the root flip; LogRing wrap behavior.

### R3-R5-6: The L0 primitive name list in 00 contains names no document declares
- ID: R3-R5-6
- Severity: Low
- Target: 00 (Formal Definitions, L0 primitive name list)
- Requirement: internal consistency with 05's declared signatures; doc standards 3.6
- Evidence: 00 lists tlb_shootdown_batch, syscall_entry, syscall_exit, and timer_reprogram. No document declares or references any of these four; 05's actual signatures differ, the trampolines are normative in 30 and 40, and timer programming is 40's algorithm.
- Impact: Four of the ten names resolve to nothing; the documentation pipeline checking references finds dangling names.
- Correction: Replace the list with the names 05 actually declares and state the joint ownership explicitly.

### R3-R5-7: Console font array size contradicts the stated glyph count
- ID: R3-R5-7
- Severity: Low
- Target: 65 (Console.font)
- Requirement: internal consistency; doc standards 3.3
- Evidence: "font: [u8; 4096], // 8x16 ASCII font, 96 glyphs". At 16 bytes per glyph, 96 glyphs occupy 1536 bytes; 4096 corresponds to 256 glyphs.
- Impact: The declared array and the stated glyph count disagree; an implementer sizing the static asset cannot tell which is authoritative.
- Correction: Keep [u8; 4096] and declare 256 glyph slots with the ASCII 96 mapped and the remainder reserved, or declare [u8; 1536].

### R3-R5-8: README status line is one revision stale
- ID: R3-R5-8
- Severity: Low
- Target: README.md, Status
- Requirement: THPCS 0.7; internal consistency
- Evidence: The README states "Design phase, revision 2." The repository is at design revision 3, and 80's exception record cites reviews/round-3.
- Impact: The front page misstates the current design revision.
- Correction: Update the Status line with each revision commit, or remove the revision number and point to the review records as the authority.

### R3-R5-9: Coverage rows 18, 24, and 31 record designed subsets without dispositioning the remainder
- ID: R3-R5-9
- Severity: Low
- Target: 01 (coverage rows 18, 24, 31)
- Requirement: internal consistency with 01's own algorithm and invariant 2
- Evidence: Row 18 reads "Designed (65)" without qualification, but 65 designs 18.1 and four services of 18.2 while the remaining 18.2 services are designed nowhere and their deferral is recorded nowhere. Row 24 lists three builtins without dispositioning the remainder of 24.1. Row 31 names the structured log and boot record while crash dumps, tracing, and profiling are neither designed nor recorded as deferred.
- Impact: The three rows read as section-level designed claims while the majority of each section is silently undispositioned; the freeze decision leans on this table.
- Correction: Reword to the row-2 pattern: row 18 "18.1 designed (65); 18.2 subset designed (log, console, network time); remainder deferred (recorded)"; row 24 "terminal, shell, and the listed builtins designed; remainder deferred with the desktop (recorded)"; row 31 "structured log and boot record designed (65); crash dumps, tracing, and profiling deferred (recorded)".

## Dispositions (spec owner)

Carry-overs first, then the 40 round 3 findings. All Applied or AppliedRedesign except none rejected.

| Finding | Disposition | Applied in revision 4 |
|---|---|---|
| R2-R3-12 | Applied | 60, 00: per-profile statement added to 60; the documentation pipeline checks the profile-tag rule |
| R1-R5-14 | AppliedRedesign | all documents: Integration Points regenerated from the repaired graph with the SCC registered; mirror verified pairwise |
| R2-R5-1 | AppliedRedesign | 00, 25, 60, 50, 70: 25-to-60 edge removed by moving handle transfer to the 30 composition point; the SCC {15,55,50} plus the 15/60 pair registered as the file-backed and shared-memory service group; init order re-derived |
| R2-R5-11 | Applied | 95: complexity line moved into the Algorithm section; invariant classes annotated in place |
| R3-R1-1 | AppliedRedesign | 20: pick min-ve when none eligible; ve rebased on migration by the vtime difference; VP-20-1 domain extended |
| R3-R1-2 | Applied | 20: deadline armed to exhaustion minus SAFE_POINT_INTERVAL; arithmetic recorded in the parameters table |
| R3-R1-3 | AppliedRedesign | 00, 25, 60, 50, 70: graph repaired (25-to-60 removed; handle resolution at the 30 composition point); the {15,55,50} cycle registered with the 15/60 pair; init order: 05, 10, {20,40}, 25, {15,55,50,60}, 52, 30, 65 |
| R3-R1-4 | Applied | 40, 52, 05: timer_arm and timer_cancel local-only; socket timer operations handed to the flow CPU's kworker |
| R3-R1-5 | Applied | 20, 05: on_cpu clear and enqueue in one rq-lock section; wake checks under the target lock; VP-05-3 domain extended |
| R3-R1-6 | Applied | 20, 40: the publication is consumed on every interrupt return; need_resched still waits for the safe point |
| R3-R1-7 | Applied | 20: outranking defined over (class, priority) including RT over RT; FIFO RT covered by the throttle deadline rule |
| R3-R1-8 | Applied | 15: victim set PCID-less with flush_pending; fresh PCID at next switch; live-AS limit 4096 with KErr::Busy |
| R3-R1-9 | AppliedRedesign | 20, 40, 60, 15: global lock-order table (domain, heap, rq, AS, grant, bucket); wake collects the list under the bucket lock and wakes after dropping it |
| R3-R1-10 | Applied | 20: slice = clamp(SLICE_FLOOR * weight / 1024, SLICE_FLOOR, SLICE_MAX 4 ms) |
| R3-R1-11 | Applied | 80: hlt precondition reworded to the waiter-count rule |
| R3-R1-12 | Applied | 20: subtree min-ve among ineligible nodes augmentation |
| R3-R2-1 | AppliedRedesign | 10, 15: full-block transition at alloc, split-time elevation, last-drop reset, live by 2^k; VP-10-5 extended |
| R3-R2-2 | AppliedRedesign | 15: mprotect updates permission bits in place, no clear, no drop; unmap-only drops references |
| R3-R2-3 | AppliedRedesign | 25, 60, 80: the charge follows the frame until freed; grant_create does not release the charge; revoke releases at the drop |
| R3-R2-4 | AppliedRedesign | 60, 15: grantee unmap removes the mapping entry under the grant lock; revoke revalidates against the current region table and skips stale |
| R3-R2-5 | Applied | 15, 55: routing by region kind; the numeric trigger deleted |
| R3-R2-6 | AppliedRedesign | 15, 70, 25: Handoff-keyed Device region for the framebuffer, mapped at spawn, write-combining, registered |
| R3-R2-7 | AppliedRedesign | 92: obligation table rewritten with every cited row in full schema form; VP-10-3 predicate corrected |
| R3-R2-8 | Applied | 10: edge classification by the not-inside-any-BuddySpan lookup |
| R3-R3-1 | AppliedRedesign | 05, 20, 25: per-task 16 KiB kernel stacks, quota-charged; TaskCtx kernel RSP; TSS.rsp0 at every switch; no IST for #PF; trampoline stack deleted |
| R3-R3-2 | Applied | 05, 92: invariant 5 restated as the two-interval rule; VP-05-4 predicate updated |
| R3-R3-3 | AppliedRedesign | 05, 30, 40: NMI handler GS-free end to end; the swapgs clause and entry_depth deleted |
| R3-R3-4 | AppliedRedesign | 65, 40, 15, 80: kernel owns PS/2 port I/O and IRQ1 plus the serial driver; framebuffer Device mapping at spawn (w, write-combining); console service is event and render; port I/O typed behind a 05 abstraction |
| R3-R3-5 | AppliedRedesign | 01, 05, 40: full v3 masks enumerated; XSAVE, XSAVEOPT, TSC-deadline (bit 24, MSR 0x6E0) added |
| R3-R3-6 | AppliedRedesign | 00, 05, 40: timer_reprogram added to 05 and called by 40; 00's list reconciled; joint trampoline ownership stated |
| R3-R3-7 | Applied | 01, 05, 30, 80: RDTSCP declared; IA32_TSC_AUX = CpuId at bring-up; entry_getcpu via rdtscp |
| R3-R3-8 | Applied | 40, 15, 05: exception table declared (ring-3 terminate with audit, ring-0 panic, #DF halt, #DB unused); no IST for #PF |
| R3-R3-9 | Applied | 70: ksboot performs the CPUID check before first RDRAND |
| R3-R3-10 | Applied | 25: "declared perms (validated at load: rx or rw, never wx)" |
| R3-R3-11 | Applied | 70: kmain jump sentence restored |
| R3-R3-12 | Applied | 55: v3 floor reference |
| R3-R4-1 | AppliedRedesign | 60, 30, 15, 92: grant_create domain rule (user half, ABI pages excluded, region-record walk, user kinds only); grant_map validates the target; VP-60-3 added |
| R3-R4-2 | AppliedRedesign | 65, 40, 15: joint R3-R3-4 |
| R3-R4-3 | Applied | 25, 80: KEF validation table with a 64-section cap, container bounds, 64 MiB max, charged read buffer |
| R3-R4-4 | Applied | 92: joint R3-R2-7 |
| R3-R4-5 | AppliedRedesign | 80, 25: victim by absolute charged first; OOM-protected set (init, console, log); tie-break; refusal outcome |
| R3-R4-6 | Applied | 40, 80, 91: health-test failure quarantine, audit, serve-until-reseed-bound then declared error; estimate resets at reseed |
| R3-R4-7 | Applied | 70: joint R3-R3-9 |
| R3-R4-8 | Applied | 55, 80: vol_mount stale references updated to the write right |
| R3-R4-9 | Applied | 52: IPv6 segment length defined; TCP row references both |
| R3-R5-1 | AppliedRedesign | 01: INVPCID corrected to bit 10; the complete v3 masks enumerated (joint R3-R3-5) |
| R3-R5-2 | Applied | 90: per-row not-applicable reasons for the five rows; PC-80-1 added to the hot-path class |
| R3-R5-3 | Applied | 90: Numerical column; reasons on every not-applicable cell; 256 MiB working set declared; PC-C-1 size mix |
| R3-R5-4 | Applied | 92: joint R3-R2-7 |
| R3-R5-5 | Applied | 91: cancellation, device reset, memory-pressure harness, crash recovery, LogRing wrap obligations |
| R3-R5-6 | Applied | 00, 05: L0 list replaced with the declared names; joint trampoline ownership stated (joint R3-R3-6) |
| R3-R5-7 | Applied | 65: 256 glyph slots with the ASCII 96 mapped, remainder reserved |
| R3-R5-8 | Applied | README: revision line removed; review records named as the authority |
| R3-R5-9 | Applied | 01: rows 18, 24, 31 reworded to the designed-subset pattern |

Round 3 outcome: Continue. Revision 4 follows.

