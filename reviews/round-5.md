# Round 5 Review Record

Revision reviewed: 250a167 (design revision 5)
Method: verification of every round 4 disposition plus a full re-attack, per `doc/95-review-protocol.md`. Each reviewer re-read all twenty documents in `doc/` in full; R3 traced the revision 4 to 5 git history. Reviewer text below is verbatim; only formatting was normalized.
Outcome: Continue. 41 of 47 checked findings VERIFIED; 6 NOT RESOLVED (R3-R1-3, R4-R3-7, R4-R4-3/R4-R5-9, R1-R5-14, R2-R5-1, with R3-R5-3 now verified). 29 new findings: 5 Critical (the grant_map publish-before-validate window filed independently by R1, R2, and R4 as one issue, plus mprotect widening and the root-flip serialization), 5 High, 15 Medium, 8 Low. Reviewer R5's own domain filed zero Critical and zero High.

## Reviewer R1: Scheduling and Execution Contexts

Part 1, verification:
- R4-R1-1: VERIFIED (20: consumed only in task context with preempt_count zero; nested ISR never consumes; preempt_count nonzero defers; mirrored in 40 and 05).
- R4-R1-2: VERIFIED (20 keeps AS before grant with the prohibition sentence; revoke snapshots and drops the grant lock; 15 removes grant entries after dropping the AS lock; VP-60-1 extended); the residual grant_map defect is filed as R5-R1-1.
- R4-R1-3: VERIFIED (20 parameters: prorated RT_LIMIT with the worst-window arithmetic).
- R4-R1-4: VERIFIED (52 send path deferred to the flow CPU); the stale cross-reference to 90 is filed as R5-R1-7.
- R4-R1-5: VERIFIED (60 wake collects then wakes after dropping; only-lock claim restricted); the residual wording contradiction is filed as R5-R1-8.
- R4-R1-6: VERIFIED (20: evaluation points at every rq state change; tickless exit at runnable above one).
- R4-R1-7: VERIFIED (20 Task.ve: signed i64 with signed rebase; VP-20-1 updated); the vd domain is filed as R5-R1-4.
- R4-R1-8: VERIFIED (20: the fallback rule, not eligibility restoration, guarantees progress).
- R4-R1-9: VERIFIED (20: the weight-inverted SLICE_RULE, non-degenerate).
- R4-R1-10: VERIFIED (20: the park sequence arms the timer under the heap lock first).
- R3-R1-3 (carry-over): NOT RESOLVED (25's Depends on still lists 60 for handle transfer, an upward L1-to-L2 edge outside the register, and 60's Depended on by omits 25; only the 00 registration and the 70 init order were applied).

Part 2, new findings:

### R5-R1-1: grant_map publishes the Shared region before validating the grant epoch
- ID: R5-R1-1
- Severity: Critical
- Target: 60 (grant_map); 15 (Shared fault resolution; invariant 3); 20 (global lock order)
- Requirement: THPCS 16.4; 15 invariant 3 (VP-15-1); the 80 process-isolation objective
- Evidence: grant_map inserts the region record (kind Shared) into the target's interval tree before the epoch is checked. The fault path is "Shared: read the grant object (60) for the frames" with no liveness check, and the install revalidation's identity check passes because the transient region is still present. A revoke completing inside the window misses the mapping (not yet in the mappings list), drops the grant's references, and frees the frames.
- Impact: A concurrent fault in the target during the insert-to-validate window resolves the transient region through a dead grant whose references are dropped, installing PTEs to freed or reallocated frames: cross-process memory corruption. Separately, the dead branch removes the region under the AS lock inside a paragraph that opens by taking the grant lock, which the 20 order forbids.
- Correction: Restructure grant_map to validate before publishing: take the target AS lock, take the grant lock inside it, validate the epoch; if dead, release both and return KErr::Perm with nothing inserted; if live, insert the region record and record (target, range) in the same critical section, then release both. Add a defense-in-depth rule that the Shared fault resolution validates the grant's liveness under the grant lock and fails the fault with KErr::Fault on a dead grant. Extend VP-15-2 and note the interleaving in VP-60-1.

### R5-R1-2: ve is rebased only on pull migration; cross-runqueue wakes compare ve against a foreign clock
- ID: R5-R1-2
- Severity: High
- Target: 20 (Task.ve; Fair policy item 1; wake path step 1)
- Requirement: internal soundness of the complete-EEVDF claim; THPCS 42.1
- Evidence: The rebase is stated only for pull migration. The wake path enqueues onto task.cpu, the LRU idle CPU in the LLC domain, or the waker's CPU, and no rule rebases ve at those placements. A blocked task's ve was last accounted against its previous runqueue's vtime, and idle runqueues' clocks lag.
- Impact: The preferred wake target is an idle CPU, so the common case is a task waking onto a lower-vtime runqueue carrying a high ve: it is ineligible until the destination's vtime advances to its old-clock value, unbounded on a lightly loaded runqueue, and the task is starved behind every newly enqueued eligible task.
- Correction: Record the vtime of the runqueue the task was last accounted on (a ve_base field, updated at every sleep dequeue and every migration), and rebase ve at every enqueue onto a different runqueue: ve_new = ve_old - ve_base + vtime_dst, in signed arithmetic. State the rule for wake placement, pull, and any future push; extend VP-20-1.

### R5-R1-3: The park sequence lacks a post-dequeue recheck, so a wake racing the park is lost
- ID: R5-R1-3
- Severity: High
- Target: 20 (safe points item 2, park sequence); 60 (wake; wait_compare)
- Requirement: THPCS 17.6; internal consistency of the waiter state machine
- Evidence: In the interleaving where the waker's enqueue observes the task still queued (the park has not yet dequeued it), the enqueue is an idempotent no-op; the parking task then dequeues itself under the rq lock and blocks. The waiter is Fired, the task is blocked, and in the timer case the timeout timer has already fired and been removed, so nothing will wake it.
- Impact: A user-triggerable lost wake hangs the task (an untimed wait blocks forever; a timed wait reports a spurious timeout). The window is crossed on every futex wait and is landable by retrying producers, exactly the interleaving the classic wait-protocol recheck exists to close.
- Correction: Add the post-dequeue recheck to the park sequence: after dequeueing itself under the rq lock, the task re-checks its wake condition (the waiter state under the bucket lock, or a per-task wake_pending bit set by the wake path before its enqueue attempt); if Fired or wake_pending is set, the park aborts, the task re-enqueues itself, and wait_compare proceeds. Define wake-on-queued as setting wake_pending rather than a no-op. Extend VP-60-2.

### R5-R1-4: vd is declared u64 while ve is i64; the deadline wraps for deeply credited migrated tasks
- ID: R5-R1-4
- Severity: Medium
- Target: 20 (Task.vd; Fair policy item 2)
- Requirement: THPCS 3.2
- Evidence: vd is u64 while ve is i64 and may go negative under credit. The rebase is negative whenever the task's credit exceeds vtime_dst, the normal state of a long-queued task pulled to a mostly idle runqueue. The slice term is at most about 46.5 ms of virtual time; credit grows with queueing time and is unbounded.
- Impact: When the credit exceeds the slice term, the sum is negative and wraps in the declared u64 domain; the wrapped vd is near 2^64, so the task with the largest credit is ordered last in the vd tree instead of first, inverting the EEVDF pick order and distorting the wake comparison of step 2 and invariant 4.
- Correction: Declare vd i64; key the augmented tree and its aggregates on signed vd; the pick, the aggregate, and the strictly-earlier comparison use signed ordering. Update VP-20-2's domain to a negative-ve task.

### R5-R1-5: The grant mappings list and its snapshot allocate under the grant lock
- ID: R5-R1-5
- Severity: Medium
- Target: 60 (Grant.mappings; grant_map; grant_revoke)
- Requirement: THPCS 17.2
- Evidence: A Vec push beyond capacity allocates, and a snapshot is a fresh allocation; both occur with the grant spinlock held.
- Impact: Both specified operations violate THPCS 17.2 whenever the Vec grows or the snapshot is taken; the grant-lock discipline has no conforming text for the source audit to check.
- Correction: Declare the mappings container fixed-capacity with a recorded bound (32 entries per grant, exhaustion KErr::NoMem) or pre-allocated nodes; have revoke iterate in place with the epoch protecting against concurrent modification. State the no-allocation rule for the grant lock in 60 invariant 4.

### R5-R1-6: The watchdog's stall action is undefined, and the perf-counter NMI client does not exist in R1
- ID: R5-R1-6
- Severity: Medium
- Target: 40 (NMI context; Known Limitations); 01 (row 31)
- Requirement: THPCS 44.6
- Evidence: No document states the heartbeat threshold, the stall rule, or the action taken when a CPU's heartbeat stops. 01 row 31 defers profiling APIs to R2, so the perf-counter client has no R1 design.
- Impact: A watchdog with an unspecified action either does nothing (concealing stalls) or takes an action the design never declared. The perf mention allocates an NMI client for a subsystem the coverage table defers.
- Correction: Specify the watchdog policy in 40 as design parameters: the heartbeat is the per-CPU quiesce_gen read in the NMI handler, the threshold 3 times SAFE_POINT_INTERVAL, and the action on a stalled CPU: an NMI-context audit record to the NMI buffer plus removal of the CPU from the online set, with the declared fallback when the record path itself is stalled. Drop the perf-counter client from R1's NMI uses or record the R2 deferral explicitly.

### R5-R1-7: 52 attributes the PC-52-2 deferral-hop note to 90, but 90's row is unchanged
- ID: R5-R1-7
- Severity: Low
- Target: 52 (send path); 90 (PC-52-2)
- Requirement: internal consistency; 90 invariant 1
- Evidence: 52: "PC-52-2 now includes the deferral hop (90)". 90's row still reads "1500 B TCP send syscall-to-doorbell: p50 < 5 us" with no mention of the hop.
- Correction: Add the note to 90's PC-52-2 row or delete the parenthetical in 52.

### R5-R1-8: 60's wake-order sentence states the opposite of the declared global order
- ID: R5-R1-8
- Severity: Low
- Target: 60 (wake, closing sentence); 20 (global lock order)
- Requirement: internal consistency; THPCS 16.6
- Evidence: "wake takes it before every other class, per the 20 order." The 20 order lists the futex bucket last (innermost), so per that order the bucket lock is taken after every other class in any nesting.
- Correction: Reword: the bucket lock is the only lock in wait_compare; wake holds no lock across the enqueue, so the order does not apply between the bucket and the target rq locks; within any nesting the bucket is innermost per the 20 order.

## Reviewer R2: Memory and Allocation

Part 1, verification: all 11 round 4 findings VERIFIED; none NOT RESOLVED.

Part 2, new findings:

### R5-R2-1: mprotect's in-place PTE update widens w on File regions without the fault path's protections
- ID: R5-R2-1
- Severity: Critical
- Target: 15 (Algorithm, unmap/mprotect step 2; fault step 2 File bullets)
- Requirement: THPCS 34.4; internal consistency with 55's fsync contract
- Evidence: The in-place mprotect rule sets the PTE writable with no write fault. The File fault path installs PTEs read-only at first fault, tying the COW copy (private) and the dirty marking (shared) to the write fault. Sequence: map a writable file, read-fault a page so the PTE is present and read-only, mprotect to r, then mprotect back to r+w: the in-place rule sets the PTE writable with no write fault, so the protections tied to the write fault never run.
- Impact: For a private mapping, user writes go directly into the shared page-cache frame with no COW copy: the private mapping's writes become visible to every other mapping of the file. For a shared mapping, the write is never marked dirty because dirty marking is tied to the write fault, so fsync returns success without the data being durable and the write is lost across a crash. Reachable by sequential syscalls with no race.
- Correction: Make the mprotect PTE update kind-aware. For File regions, mprotect never sets w on a read-only PTE in place; it updates the region record's perm and leaves the PTE read-only, so the write fault performs the COW copy (private) or the dirty marking and re-install (shared). Narrowing and all non-File kinds keep the in-place rule. State the write fault's present-read-only to writable transition as an in-place bit update, so the fault path carries one install rule covering both the non-present CAS and the RO-present update.

### R5-R2-2: The 55 root-flip transaction path has no specified serialization, and both natural implementations are unsound
- ID: R5-R2-2
- Severity: Critical
- Target: 55 (COW update path; writeback transaction; PageCache.lock); 90 (PC-55-2)
- Requirement: THPCS 16.6, 17.2; internal consistency with 55 invariant 2
- Evidence: The transaction procedures name no lock and no single-writer rule. The only 55 lock is the per-volume cache RawSpin, and its stated discipline covers the fill only. The callers are concurrent by construction: fsync is user-triggered per file, the 80 stage-2 writeback is pressure-triggered, and metadata transactions share the same volume root and the same COW free list.
- Impact: Without mutual exclusion, two transactions built from the same committed root race at the flip: the later flip silently discards the earlier one's committed changes while its blocks were already freed, producing lost updates, double-frees, or permanent leaks in the free list, so invariant 2's crash-consistency claim is not defensible. Holding the cache spinlock across the whole transaction instead would hold a spinlock across the FUA device writes, violating THPCS 17.2.
- Correction: Serialize all root-flipping transactions per volume with a sleeping lock (a new 55 lock class, task context, legal across I/O per THPCS 16.5), held across staging, the FUA writes, and the flip; keep the cache spinlock for bounded in-memory sections only. State that fsync, the pressure-driven writeback, and metadata transactions all enter through the per-volume transaction lock. Extend VP-55-1's domain or add a row for the serialization.

### R5-R2-3: grant_map inserts the region before the epoch check, leaving a transient Shared region of a dead grant over freed frames
- ID: R5-R2-3
- Severity: Medium
- Target: 60 (grant_map); 15 (fault step 2, Shared bullet)
- Requirement: THPCS 34.4; internal consistency with the 80 isolation objective
- Evidence: Between the insert and the removal, the target AS contains a Shared region of a grant whose revoke may have already completed and freed the frames. The fault path's Shared bullet reads the grant object for the frames with no dead check, and the step 4 revalidation passes because the region record still exists.
- Impact: A fault on the transient region resolves against freed frames and installs PTEs over memory reallocated to another owner: cross-process exposure.
- Correction: Add a dead check to the fault path: 15's Shared resolution reads the grant object under its lock and returns KErr::Fault if the grant is dead, so the frames list of a dead grant is never resolvable into PTEs. This closes the window regardless of grant_map's internal ordering; optionally also re-check the epoch after the record step.

### R5-R2-4: The mapping's retain after a page-cache fill is not placed under the cache lock and races stage-1 eviction
- ID: R5-R2-4
- Severity: Medium
- Target: 15 (fault step 2, File private); 55 (fill); 80 (stage 1)
- Requirement: THPCS 16.2; internal consistency with the charge rules
- Evidence: The retain is 15's operation after the fill returns, and nothing places it inside the cache-lock section. Eviction drops the cache reference and the charge, and a just-filled clean frame is a prime eviction candidate under pressure.
- Impact: Between the fill's insert and the mapping's retain, eviction can free the frame; the retain then CASes on a freed frame, fails, and the fault path propagates an unspecified error, terminating a task that did nothing wrong, or forcing a refill loop under sustained pressure.
- Correction: The fill returns the frame with the caller's reference already retained: the checked insert and the retain happen in one cache-lock section. A retain that still fails retries the fill once before erroring. State the placement in 55's fill and in 15's step 2.

### R5-R2-5: pin's behavior on non-present pages and on frame-less regions is unspecified
- ID: R5-R2-5
- Severity: Medium
- Target: 15 (pin); 50 (io_submit step 3)
- Requirement: THPCS 9.1; internal consistency with 15 invariant 3
- Evidence: A UserPtr buffer can cover pages never faulted in (no PTE, no frame) and, for the console service, Device ranges, which carry no frame and no reference. No document states whether pin faults the pages in, rejects, or skips them, and no failure code is named.
- Impact: The submission fast path is undefined on its most common input, an untouched buffer. The two natural choices differ in permission and charge semantics.
- Correction: Specify: pin resolves non-present pages through the same per-kind resolution as the fault path (Anon fill, page-cache fill, grant frames) before elevating refc; pin over a Device region or any frame-less range returns KErr::Invalid; an unresolvable page yields KErr::Fault. State it in 15's pin and mirror it in 50's pre-pin step.

### R5-R2-6: Partial-range unmap and mprotect on huge mappings lack the split rule, and the in-place mprotect rule assumes 4 KiB PTEs
- ID: R5-R2-6
- Severity: Medium
- Target: 15 (Known Limitations; unmap/mprotect algorithm)
- Requirement: internal consistency with 10 invariant 6
- Evidence: The split rule lists only pin and COW. Unmap and mprotect are absent. The per-PTE rules operate per PTE, but a sub-range of a 2 MiB mapping is covered by a single 2 MiB PTE whose permission bits cannot be changed for part of its range.
- Impact: A partial unmap or mprotect on a huge region cannot be implemented as written: the region record splits but the PTE does not. The implementer must also invent the refc accounting, since the split that elevates the head's refc is exactly what a partial unmap must trigger.
- Correction: Add unmap and mprotect to the split rule: any operation whose range partially covers a huge mapping first splits the affected 2 MiB PTEs to 4 KiB, using the same split as pin and COW, elevating the head's refc to the live sub-mapping count in the same step; the per-PTE rules then apply.

### R5-R2-7: 55's split-huge cache-entry sentence is dead text, and 10's invariant 6 cites the dead half
- ID: R5-R2-7
- Severity: Low
- Target: 55 (page cache integration); 10 (invariant 6)
- Requirement: doc standards 3.3; internal consistency
- Evidence: Page-cache frames are file-backed, and Huge is valid only for Anon regions, so no cache entry can ever be part of a split huge block.
- Impact: Dead text implies a page-cache path for split blocks that cannot arise.
- Correction: Delete the cache-entry clause from 55's sentence and from 10 invariant 6; heads are carried by 15's Region.head only, for Anon mappings.

### R5-R2-8: The framebuffer Device mapping's creating step is specified in no algorithm, and its vaddr rule is unstated
- ID: R5-R2-8
- Severity: Low
- Target: 65 (Console.fb; init sequence); 25 (process_spawn); 15 (Device region)
- Requirement: doc standards 3.4; internal consistency
- Evidence: No document's Algorithm contains the creating step: 25's spawn steps map only the ABI pages and the image sections, and no rule states how the vaddr is chosen given the ASLR exclusion.
- Correction: Add the step to 25's process_spawn, keyed by the Handoff id: create the Device region at a kernel-chosen vaddr outside the ASLR bias window, registered in the unsafe operation register. State the vaddr rule: fixed per boot from the Handoff and recorded in the BootRecord.

### R5-R2-9: The PlatformDev rights declaration contradicts the serial console's output use
- ID: R5-R2-9
- Severity: Low
- Target: 25 (KernelObj.PlatformDev); 65 (Console.serial)
- Requirement: internal consistency with the rights model
- Evidence: The serial console is the console output fallback and is listed under console out, so console_write writes through it, but the PlatformDev type carries read right only.
- Impact: Under the rights model, a read-right-only handle cannot authorize the serial writes, so the console fallback path is dead as specified.
- Correction: Split the rights per handle: the serial console handle carries the write right because it is console out, and the key-event queue handle carries the read right because it is console in.

## Reviewer R3: ABI, Assembly, and Target

Part 1, verification: 7 of 8 round 4 findings VERIFIED; R4-R3-7 NOT RESOLVED (30 step 1 still reads "loads the per-CPU kernel stack pointer from the GS base"; no cur_kstack wording exists in 30).

Part 2, new findings:

### R5-R3-1: The exception table omits attacker-reachable ring-3 vectors; the entry-point completeness claim is false
- ID: R5-R3-1
- Severity: High
- Target: 40 (Algorithm, exception table); 80 (Algorithm, threat model entry points)
- Requirement: THPCS 34.2, 35.3; internal consistency with 80's complete-list claim
- Evidence: No outcome is declared for #DE (vector 0), #BP (3), #OF (4), #AC (17), or #MC (18). Ring-3 code can raise #DE (division), #DB (TF via POPFQ), #BP (INT3), and #OF (SP plus INTO). #AC occurs whenever CR0.AM is set and user code sets AC, and CR0.AM is declared nowhere; #MC is the hardware-error path and CR4.MCE is declared nowhere.
- Impact: A user program executing a division by zero or setting TF produces an exception whose handling is unspecified. With IDT gates installed only for the tabled vectors, the architecturally defined result is a further exception on the unhandled vector and a triple fault, a machine reset: an attacker-triggered denial of service against a declared security objective.
- Correction: Extend 40's table: ring-3 #DE, #BP, #OF, #AC, and #DB terminate the task with KErr::Fault and an audit event; the same vectors from ring 0 are a kernel panic (#DB from ring 0: no debugger exists in R1, so panic). #MC halts with a declared message and 05's bring-up declares CR4.MCE set. Declare CR0.AM clear at bring-up so #AC cannot occur, or add it to the terminate list. Replace "#DB is reserved and unused in R1" with the ring split. Add the user-code exception vectors to 80's entry-point list.

### R5-R3-2: 50's io_submit step 5 contradicts 52's deferred NetSend path
- ID: R5-R3-2
- Severity: Medium
- Target: 50 (Algorithm step 5); 52 (Algorithm, send path)
- Requirement: internal consistency between 50 and 52; THPCS 2.4
- Evidence: 50 step 5 submits each entry to the device queue within the syscall, while 52's NetSend defers the device submission to the flow CPU's kworker after the syscall returns. No text states where a deferred-hop failure produces its error CQE.
- Impact: The two normative Algorithm sections give contradictory instructions for the same SQE op class.
- Correction: Amend 50 step 5: storage ops are submitted within the syscall; NetSend and NetRecv are enqueued as deferred items to the flow CPU's kworker per 52, which performs the device submission. A per-entry failure at either hop produces an error CQE; invariant 6 governs the deferred case.

### R5-R3-3: Bitmap and AtomicBitmap are used but never declared
- ID: R5-R3-3
- Severity: Low
- Target: 30 (AbiData.cpu_online); 70 (KsbootConfig.housekeeping); 15 (AddressSpace.cpus); 00 (shared type list)
- Requirement: 00's single-owner type rule; doc standards 3.3
- Evidence: 05 defines CpuBitmap; no document defines Bitmap or AtomicBitmap, and 00's shared type list contains neither.
- Correction: Declare one type in 00's list, owner 05: Bitmap = u64, bit per CPU; state AtomicBitmap in 15 as the atomically updated form; reference from 30 and 70.

### R5-R3-4: The fault-safe accessor has no owning signature and no mirrored edges
- ID: R5-R3-4
- Severity: Low
- Target: 30 (Algorithm step 3); 15 (FixupTbl installer); 50, 52, 55, 60 (users)
- Requirement: 00's edge rules and mirror check; doc standards 3.6
- Evidence: The accessor mechanism is specified in prose in 30 and 15 states the FixupTbl is installed by 30's accessors; 60, 50, 52, and 55 all copy user memory, but none declares a copy_in or copy_out signature at a boundary or lists 30 in its Depends on, so the lateral edges the design depends on are undeclared and escape the mirror check.
- Correction: Declare the accessor signatures in 30's boundary list (copy_in and copy_out with UserPtr, length, and KErr::Fault on fault), add 30 to the Depends on lists of 50, 52, 55, and 60 with mirrored updates, and state in 15 that only accessor-bracketed copies are covered by the FixupTbl.

## Reviewer R4: Security and Verification Evidence

Part 1, verification: 8 of 9 round 4 findings VERIFIED; R4-R4-3 NOT RESOLVED (30 step 4 still reads the pre-fix page-table-walk text; no region-record wording appears anywhere in 30).

Part 2, new findings:

### R5-R4-1: A fault on a grant region can map frames whose references a concurrent revoke already dropped
- ID: R5-R4-1
- Severity: Critical
- Target: 15 (Algorithm step 2, Shared); 60 (Grant lifecycle steps 2 and 3)
- Requirement: THPCS 34.4, 34.1; internal consistency with 15 invariant 3 and the 80 isolation objective
- Evidence: Between the map's region insert and its dead-grant removal, the Shared region is published in the target's region tree, while the revoke, which never sees the unrecorded mapping, completes and drops the grant's frame references. The fault path reads the grant object for the frames with no liveness or epoch check.
- Impact: A page fault on that range in the window reads the dead grant's frame list and installs PTEs for frames whose last reference is gone; the frames return to the allocator and can be reallocated to another process, giving the target read and write access to another process's memory. Two cooperating processes orchestrate the whole sequence.
- Correction: Change the Shared ownership rule so the mapping holds one reference per page: the fault path, under the grant lock, validates grant liveness (a dead grant fails the fault with KErr::Fault) and retains per frame before installing the PTE; grant_create retains the creation references; grant_revoke drops only the creation references; grantee unmap and AS teardown drop the mapping references, so frames free when both drain. Update 15 invariant 3, 15 unmap step 2, 25 teardown step 3, and VP-15-1. Additionally order grant_map to validate the epoch under the grant lock before inserting the region record. Add VP-60-4 covering the fault-during-failed-map interleaving.

### R5-R4-2: The reassembly table has no declared synchronization and its expiry timer cannot be cancelled cross-CPU
- ID: R5-R4-2
- Severity: Critical
- Target: 52 (IPv4 reassembly design); 40 (timer programming); 20 (global lock order)
- Requirement: THPCS 16.2, 43.2; internal consistency with 40's local-only timer rule
- Evidence: No lock is declared for the table and no lock class for it exists in 20's order. Non-first IPv4 fragments carry no transport header, so a multi-queue RSS NIC hashes them differently from the first fragment; fragments of one datagram arrive on different CPUs and the global table is read and written concurrently by several kwokers with no declared synchronization. Separately, the expiry timer is armed on the entry-creating CPU's heap; a datagram completed on a different CPU cannot cancel it.
- Impact: A data race on the primary attacker-controlled input path, and the expiry timer fires on an entry that may already be completed and freed, or the completion must leave the entry in place, defeating the 64-entry cap.
- Correction: Key each partial datagram to the first fragment's RSS queue CPU and hand non-first fragments to that CPU's kworker as deferred work, so one CPU owns each entry and the expiry timer is armed and cancelled locally. Declare the lock class if a global table is retained. State the expiry idempotence rule as a 52 invariant: the timer callback drops by TimerId and treats absence as already completed. Add the cross-queue fragment case to the 91 obligations.

### R5-R4-3: The unsafe operation register is cited five times and exists nowhere
- ID: R5-R4-3
- Severity: High
- Target: 15 (Device region, direct map, FixupTbl); 30 (ABI data alias); 50 (double mapping); 80; 01 (release mapping)
- Requirement: THPCS 18.1 and Appendix L; internal consistency with 01's security-review evidence claim
- Evidence: Five design-level unsafe operations cite the register; no document contains it. 80 holds the privileged operation register and the exception records only.
- Impact: None of the five operations has a recorded owner, preconditions, memory regions, provenance assumptions, or reviewer, which THPCS 18.1 with the Appendix L template requires. The 01 release mapping claims security review status is produced by 80 register tables; with one register absent, the R1 security gate cannot produce its evidence.
- Correction: Instantiate the unsafe operation register as a second table in 80, seeded with one Appendix L-formatted row per operation: the ABI data alias (30), the direct map (15), the Device region at spawn (15), the FixupTbl (15), and the ring double mapping (50). Reference the register from 01's evidence mapping.

### R5-R4-4: The serial console handle is typed read-only but granted as console-out authority
- ID: R5-R4-4
- Severity: Medium
- Target: 25 (KernelObj PlatformDev); 65 (Console.serial and the init grant set)
- Requirement: THPCS 34.8; internal consistency with 25 invariant 2 and 80 item 5
- Evidence: The serial console is an output device granted as part of console-out authority, but its object type carries only the read right, so the rights model cannot authorize console_write over serial.
- Impact: Either the write is rejected, removing the fallback path of a declared asset, or the write is performed without any right, outside the capability model.
- Correction: Define per-device rights for PlatformDev objects in 25: the key-event queue handle carries read, the serial handle carries write. Correct the 65 comment and state the serial write right in the init grant enumeration.

### R5-R4-5: Privileged register row 15 states a lock state the revised revoke protocol no longer holds
- ID: R5-R4-5
- Severity: Low
- Target: 80 (privileged operation register row 15)
- Requirement: internal consistency with the revised 60 protocol; THPCS 35.1
- Evidence: Row 15: "grant lock held". The revision 5 revoke holds the grant lock only for the epoch advance and the snapshot, and performs the unmap, the record removal, and the reference drop with no grant lock held across the wait.
- Correction: Reword row 15's preconditions to the create/map/revoke lock states of the revised protocol.

### R5-R4-6: 60 assigns the futex bucket lock two contradictory positions in the order
- ID: R5-R4-6
- Severity: Low
- Target: 60 (Formal Definitions, bucket lock; wake paragraph)
- Requirement: internal consistency with 20's global lock order
- Evidence: The Formal Definitions say the bucket lock is taken after every other lock class per the 20 order; the wake paragraph says wake takes it before every other class, per the 20 order. The two sentences give opposite positions, and the second cites the order as authority for the wrong one.
- Correction: Replace the wake sentence with: wake acquires the bucket lock alone, collects the woken task identifiers, drops it, and only then acquires rq locks; the bucket lock is never held while acquiring another class.

## Reviewer R5: Claims, Qualification, and Documentation

Part 1, verification: 8 of 9 round 4 findings VERIFIED; R4-R5-9 NOT RESOLVED (30 step 4 still reads the pre-fix page-table-walk text). Carry-overs R1-R5-14 and R2-R5-1 NOT RESOLVED (unmirrored edges persist; the 25/60 mutual edge persists). R3-R5-3 VERIFIED.

Part 2, new findings:

### R5-R5-1: The init order places 25 before two of its declared dependencies
- ID: R5-R5-1
- Severity: Medium
- Target: 70 (Algorithm step 5); 25 (Integration Points); 00 (edge classes)
- Requirement: internal consistency with 70 invariant 2 and 00 invariant 1; THPCS 2.3
- Evidence: 70 step 5 orders 25 before the service group, but 25's Depends on lists 15 (AS, mappings) and 60 (handle transfer), both of which now initialize after 25. In the round 4 order the {15, 55} group preceded 25, so the reorder regressed 15's position. The stated order also cannot be derived from the graph while the unregistered 25-to-60 mutual edge persists.
- Impact: 70 invariant 2 panic-enforces the table, so an implementation cannot satisfy both the table and 25's declared dependencies; the derived-from-the-graph claim is false.
- Correction: Remove the 25-to-60 edge per the R2-R5-1 correction (handle transfer at the 30 composition point), then re-derive: 05, 10, the {20, 40} group, the {15, 55, 50, 60} service group, 25, 52, 30, 65. Verify the derivation mechanically and record the check beside the table.

### R5-R5-2: grant_map's dead path holds the grant lock across an AS-lock acquisition
- ID: R5-R5-2
- Severity: Medium
- Target: 60 (grant_map step 2); 20 (global lock order)
- Requirement: THPCS 16.6; internal consistency with 20's order paragraph
- Evidence: "if dead, remove the inserted region under the AS lock and return KErr::Perm". No release of the grant lock is stated before the removal, so the sequence as written acquires the target AS lock while holding the grant lock, which 20 forbids.
- Correction: Rewrite the dead branch: release the grant lock, then remove the inserted region under the AS lock and return KErr::Perm. State the lock state at every acquisition and release in grant_map to the same standard as grant_revoke.

### R5-R5-3: 52's Known Limitations contradict the new IPv4 reassembly design
- ID: R5-R5-3
- Severity: Medium
- Target: 52 (Known Limitations vs the validation table and the reassembly design)
- Requirement: doc standards section 3.7; internal consistency
- Evidence: The Known Limitations state "No fragmentation beyond the IPv4 minimum", while the validation table and the design specify general reassembly with 64 entries and a 30 s expiry.
- Correction: Replace the clause with "IPv4 reassembly within the declared caps (64 concurrent datagrams, 64 KiB per datagram, 30 s expiry); IPv6 fragments are dropped and counted".

### R5-R5-4: The reassembly kernel charge account is declared nowhere
- ID: R5-R5-4
- Severity: Medium
- Target: 52 (IPv4 reassembly design); 25 (Process.charged); 80 (objectives and memory-pressure policy)
- Requirement: THPCS 9.1; internal consistency with 25's single-charge-owner rule and the 80 objective
- Evidence: 52 states "charged to the destination socket's owning process once the flow is resolvable and to a declared kernel account before that". No document declares a kernel account.
- Impact: Pre-flow fragments (an attacker-controlled quantity) are charged to an account with no owner, no recorded counter, and no stated bound. The worst case is computable from the caps (4 MiB) but is stated nowhere.
- Correction: Declare the account in 25 alongside the per-process counters: a kernel reassembly charge bucket, bounded by the table caps (at most 4 MiB), counted against the kernel reserve; state in 52 that the account is bounded by the caps and that cap overflow drops and counts.

### R5-R5-5: 52 asserts a register update that was not made, and PC-52-2's context is stale
- ID: R5-R5-5
- Severity: Medium
- Target: 52 (Send path); 90 (row PC-52-2)
- Requirement: THPCS 0.7 and 40.1; internal consistency
- Evidence: 52's Send path ends "PC-52-2 now includes the deferral hop (90)". 90's row names neither the hop nor the two-CPU context.
- Correction: Update PC-52-2's objective to include the flow-CPU deferral hop and its Context to "kernel, task context (submitting CPU) through kworker (flow CPU)".

### R5-R5-6: The serial console handle carries read right only, blocking the fallback output path
- ID: R5-R5-6
- Severity: Medium
- Target: 25 (KernelObj PlatformDev); 65 (Console.serial and the init grant set); 40 (platform device drivers)
- Requirement: internal consistency with the 25 rights model; THPCS 2.4
- Evidence: 40 declares the serial console driver's operations as init and write, and 65's init grant set lists the serial handle under console out, but the PlatformDev type carries read right only.
- Correction: Scope the rights per device class: the serial console handle carries write (plus read only if serial input is ever exposed, which R1 does not declare), while the PS/2 key-event queue handle keeps read right only. Amend 25's PlatformDev comment and 65's Console.serial accordingly.

### R5-R5-7: The reassembly engine has no adversarial fragment-sequence fuzz coverage
- ID: R5-R5-7
- Severity: Medium
- Target: 91 (net-headers domain and failure-path obligations); 52 (IPv4 reassembly design)
- Requirement: THPCS 38.2 and 38.1
- Evidence: The net-headers domain is per-frame. The reassembly design is a stateful sequence machine whose canonical adversarial inputs are fragment sequences: overlapping offsets with conflicting data, duplicates, out-of-order arrival, and length conflicts. The design specifies caps and expiry but not overlap semantics.
- Correction: Extend net-headers' domain to include fragmented datagram sequences, add an overlap-semantics rule to 52's design (reject-and-count on any overlap is the simplest sound rule), and add the overlap case to the failure-path obligations.

### R5-R5-8: The vd field's declared type contradicts its defining expression
- ID: R5-R5-8
- Severity: Medium
- Target: 20 (Task.ve, Task.vd); 92 (VP-20-1)
- Requirement: doc standards section 3.3
- Evidence: ve is i64 and may go negative under credit, while vd remains u64. With a credit-holding task rebased onto a younger runqueue, the sum can be negative, and a u64 vd wraps to a huge value, inverting the earliest-deadline pick for exactly the tasks that should be picked first.
- Correction: Declare vd: i64 and key the tree and all comparisons on signed vd, or state an explicit clamp that keeps the sum non-negative and record it in VP-20-1's predicate.

### R5-R5-9: 92's mapping table mislabels 10 invariant 6 as Construct
- ID: R5-R5-9
- Severity: Low
- Target: 92 (Construct-class mapping table); 10 (invariant 6)
- Requirement: internal consistency with 92's own table rule and 91's EnfClass rule
- Evidence: 10's invariant 6 is annotated Audit in the owning document, while the mapping table lists it without the reclassified tag the other four reclassified entries carry.
- Correction: Change the table entry to "reclassified Audit: caller obligation, checked by the Tether source audit; VP-10-5 covers the state-machine portion as supporting evidence".

### R5-R5-10: The TSS IST array retains an unused slot
- ID: R5-R5-10
- Severity: Low
- Target: 05 (Formal Definitions, Tss)
- Requirement: doc standards section 3.3
- Evidence: The struct declares ist: [*u8; 3] while its comment names two occupants (IST2 and IST3) after the software switch removed IST1 from external gates.
- Correction: Declare ist: [*u8; 2] indexed from IST2, or state "ist[0] (IST1) is unused in R1 and reserved".

### R5-R5-11: Process lifetime is a recorded OOM input that no document records
- ID: R5-R5-11
- Severity: Low
- Target: 80 (invariant 6 and stage 3); 25 (Process)
- Requirement: internal consistency with 80 invariant 6
- Evidence: Stage 3 breaks ties toward the longer-lived process, but no document declares a per-process creation time or age; 25's Process struct has no timestamp.
- Correction: Add a creation timestamp (monotonic ns at spawn) to 25's Process and reference it from 80's stage 3, or drop the lifetime tie-break in favor of a deterministic secondary key that is already recorded (lowest ProcessId).

## Dispositions (spec owner)

| Finding | Disposition | Applied in revision 6 |
|---|---|---|
| R3-R1-3 | AppliedRedesign | 25, 60: the 25-to-60 and 60-to-25 edges removed; integration lists regenerated and the mirror verified |
| R4-R3-7 | Applied | 30: step 1 loads PerCpu.cur_kstack |
| R4-R4-3 / R4-R5-9 | Applied | 30: step 4 references 60's region-record walk and the domain rule |
| R1-R5-14 | AppliedRedesign | all documents: integration lists regenerated; the 52-to-65 edge removed; the 40 note dropped; the 90/91/92 cluster mirrored |
| R2-R5-1 | AppliedRedesign | 00, 25, 60, 70: edges removed; init order re-derived as 05, 10, {20,40}, {15,55,50,60}, 25, 52, 30, 65 |
| R5-R1-1 | AppliedRedesign | 60: grant_map validates the epoch under the grant lock before inserting, in one AS-then-grant critical section; 15: the Shared fault resolution validates grant liveness under the grant lock, KErr::Fault on dead; VP-15-2 and VP-60-1 extended (joint with R5-R2-3, R5-R4-1) |
| R5-R1-2 | Applied | 20: ve_base recorded at every sleep dequeue and migration; rebase at every enqueue onto a different runqueue |
| R5-R1-3 | AppliedRedesign | 20, 60: post-dequeue recheck with the wake_pending bit; wake-on-queued sets wake_pending |
| R5-R1-4 | Applied | 20, 92: vd i64 with signed tree keys and comparisons |
| R5-R1-5 | Applied | 60: mappings fixed-capacity 32, exhaustion KErr::NoMem; revoke iterates in place; the no-allocation rule stated |
| R5-R1-6 | Applied | 40: watchdog policy parameters (quiesce_gen heartbeat, threshold 3x SAFE_POINT_INTERVAL, NMI audit record plus online-set removal); the perf client dropped from R1 |
| R5-R1-7 | Applied | 90: PC-52-2 objective and context updated (joint R5-R5-5) |
| R5-R1-8 | Applied | 60: the wake-order sentence reworded |
| R5-R2-1 | AppliedRedesign | 15: mprotect kind-aware; File PTEs never gain w in place; the RO-to-RW fault transition stated as an in-place bit update |
| R5-R2-2 | AppliedRedesign | 55: per-volume transaction sleeping lock held across staging, FUA writes, and the flip; all root-flipping paths enter through it |
| R5-R2-3 | AppliedRedesign | joint R5-R1-1 |
| R5-R2-4 | Applied | 55, 15: the fill returns the frame with the caller's reference retained in one cache-lock section; one retry |
| R5-R2-5 | Applied | 15, 50: pin resolves non-present pages per-kind; Device returns KErr::Invalid |
| R5-R2-6 | Applied | 15: unmap and mprotect added to the split rule |
| R5-R2-7 | Applied | 55, 10: the cache-entry clause deleted; heads carried by Region.head only |
| R5-R2-8 | Applied | 25: the spawn step creating the Device region at a kernel-chosen vaddr outside the ASLR window, recorded in BootRecord |
| R5-R2-9 | Applied | 25, 65: serial write right; key-event read right |
| R5-R3-1 | AppliedRedesign | 40, 80, 05: the exception table extended (ring-3 #DE/#BP/#OF/#AC/#DB terminate; ring-0 panic; #MC halt with CR4.MCE; CR0.AM clear); 80's entry-point list extended |
| R5-R3-2 | Applied | 50: step 5 amended for the deferred NetSend class |
| R5-R3-3 | Applied | 00, 15: Bitmap declared (owner 05); AtomicBitmap stated in 15 |
| R5-R3-4 | Applied | 30, 50, 52, 55, 60, 15: copy_in/copy_out signatures declared; 30 added to the users' Depends on with mirrors; FixupTbl coverage stated |
| R5-R4-1 | AppliedRedesign | joint R5-R1-1: the mapping holds one reference per page; grant_create retains creation references; revoke drops creation references; unmap and teardown drop mapping references |
| R5-R4-2 | AppliedRedesign | 52, 91: reassembly keyed to the first fragment's RSS queue CPU; non-first fragments handed to that CPU's kworker; expiry idempotent by TimerId; the lock class declared |
| R5-R4-3 | AppliedRedesign | 80, 01: the unsafe operation register instantiated with the five Appendix L rows; the evidence mapping references it |
| R5-R4-4 | Applied | 25, 65: joint R5-R2-9 |
| R5-R4-5 | Applied | 80: register row 15 reworded to the revised lock states |
| R5-R4-6 | Applied | 60: the wake sentence replaced |
| R5-R5-1 | AppliedRedesign | 70: init order re-derived after the edge removal (joint R2-R5-1) |
| R5-R5-2 | Applied | 60: the dead branch releases the grant lock before the removal |
| R5-R5-3 | Applied | 52: the Known Limitations clause replaced with the declared caps |
| R5-R5-4 | Applied | 25, 52: the kernel reassembly charge bucket declared, bounded 4 MiB, counted against the kernel reserve |
| R5-R5-5 | Applied | 90: PC-52-2 updated |
| R5-R5-6 | Applied | 25, 65: joint R5-R2-9 |
| R5-R5-7 | Applied | 91, 52: fragment-sequence fuzz domain; the overlap rule reject-and-count; the obligation added |
| R5-R5-8 | Applied | 20: joint R5-R1-4 |
| R5-R5-9 | Applied | 92: the 10 invariant 6 entry reclassified Audit with the supporting-evidence note |
| R5-R5-10 | Applied | 05: ist[0] declared unused in R1 and reserved |
| R5-R5-11 | Applied | 25: a creation timestamp added to Process and referenced from 80's stage 3 |

Round 5 outcome: Continue. Revision 6 follows.
