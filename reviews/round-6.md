# Round 6 Review Record

Revision reviewed: f381533 (design revision 6)
Method: verification of every round 5 disposition plus a full re-attack, per `doc/95-review-protocol.md`. Each reviewer re-read all twenty documents in `doc/` in full; R3 traced the revision 5 to 6 git history. Reviewer text below is verbatim; only formatting was normalized.
Outcome: Continue. 51 of 61 checked findings VERIFIED; 10 NOT RESOLVED or partially resolved (R5-R1-8, R5-R2-7 half, R5-R4-6, R1-R5-14, R3-R1-3 carried to verified with new-edge regressions). 26 new findings: 2 Critical, 3 High, 14 Medium, 9 Low. Reviewers R3 and R4 filed no Critical and no High.

## Reviewer R1: Scheduling and Execution Contexts

Part 1, verification:
- R5-R1-1: VERIFIED (60: epoch validated before any publish; 15: dead-grant fault check; VP-15-2 and VP-60-1 extended and VP-60-4 added).
- R5-R1-2: VERIFIED (20 Task.ve_base and the rebase at every enqueue onto a different runqueue); the missing initial value is filed as R6-R1-4.
- R5-R1-3: VERIFIED (20: the post-dequeue recheck with wake_pending); the residual observation window is filed as R6-R1-1.
- R5-R1-4: VERIFIED (20 Task.vd: i64 with signed ordering).
- R5-R1-5: VERIFIED (60: fixed-capacity mappings, no allocation under the grant lock); the malformed struct definition is filed as R6-R1-8.
- R5-R1-6: VERIFIED (40: the watchdog policy parameters); the removal action's contradictions are filed as R6-R1-6 and the stale perf sentence as R6-R1-7.
- R5-R1-7: VERIFIED (90 PC-52-2 with the deferral hop and two-CPU context).
- R5-R1-8: NOT RESOLVED (60's closing sentence still reads "wake takes it before every other class, per the 20 order").
- R3-R1-3 (carry-over): VERIFIED (the 25-to-60 edge and cycle are gone); the revision 6 regeneration introduced new upward and unmirrored edges and broke the init order, filed as R6-R1-2 and R6-R1-3.

Part 2, new findings:

### R6-R1-1: The park and wake handshake leaves an unspecified delivery path for a wake observed while the task is on_cpu and parking
- ID: R6-R1-1
- Severity: High
- Target: 20 (wake path step 3; safe points item 2); 05 (PerCpu.pending)
- Requirement: THPCS 17.6; internal soundness of the R5-R1-3 fix
- Evidence: Consider a wake arriving after the parking task's self-dequeue and before it blocks: the task is not queued (so wake_pending is not set) and is on_cpu (so the wake defers). The recheck finds wake_pending clear and the task blocks, switching to the idle task. Read literally, the switching CPU "enqueues the outgoing task" unconditionally, which re-enqueues every parking task; read as performing only the deferral, the delivery for a target switching to idle is unspecified, and a deferred enqueue landing during the switch to idle can strand a runnable task behind hlt with no wake event; for an untimed wait the strand is unbounded.
- Correction: Unify the two wake observations on the same bit: a wake that finds the task either queued or on_cpu sets wake_pending under the target rq lock and sends ipi_resched. Make the park's self-dequeue and the wake_pending recheck one rq-lock critical section. Specify the switch-out rule as: clear on_cpu and, if wake_pending is set, enqueue the outgoing task. Specify the idle body as: re-check the rq and need_resched before hlt. Extend VP-05-3's domain to a remote waker racing a parking task between its dequeue and its block.

### R6-R1-2: The fault-safe accessor ownership move to 30 creates an upward call edge and unmirrored dependency edges
- ID: R6-R1-2
- Severity: High
- Target: 30 (Integration Points; step 3); 25, 50, 52, 60 (Integration Points); 00 (invariant 1; edge classes)
- Requirement: THPCS 2.3; 00 invariant 1
- Evidence: 30 now owns the fault-safe accessors; 25's Depends on lists 30, an L1-to-L2 upward call edge; 50, 52, and 60 list the same edge; 55 uses the accessors without declaring the edge. 30's Depended on by lists only 65, so the four declared edges are unmirrored and 55's use is undeclared.
- Impact: The panic-enforced layer check rejects 25-to-30 and the mirror check rejects all four declared accessor edges plus the undeclared 55 use.
- Correction: Move the accessor signatures to 05 or 15, or keep ownership in 30 and apply the composition pattern; regenerate the integration lists and verify the mirror in both directions.

### R6-R1-3: The 70 init order is not a topological order of the declared graph; the mechanical-verification claim is false
- ID: R6-R1-3
- Severity: Medium
- Target: 70 (KernelInit step 5; invariant 2); 25, 50, 52, 55, 60 (Integration Points)
- Requirement: internal consistency; 70 invariant 2
- Evidence: The declared edges contain six back edges against the stated order: 50 depends on 25 and 55 depends on 25, both initialized inside the service group before 25; and 25, 50, 52, and 60 depend on 30, which initializes after all of them.
- Impact: No topological derivation can produce the stated order, so the verified-mechanically claim is false.
- Correction: Re-derive the order after the accessor fix and place 25 before the service group, or remove the 50-to-25 and 55-to-25 edges by composition. Record the derived order with the mechanical check's output.

### R6-R1-4: ve_base has no declared initial value; the zero default corrupts the first rebase of a task that has not yet slept
- ID: R6-R1-4
- Severity: Medium
- Target: 20 (Task.ve_base; Fair policy item 1); 92 (VP-20-1)
- Requirement: doc standards 3.4; internal soundness of the R5-R1-2 fix
- Evidence: A task that is spawned, runs, is preempted, and is then pulled has had neither a sleep dequeue nor a migration, so ve_base holds the constructor default. With the natural zero default, ve_new is roughly twice the correct magnitude.
- Impact: The migrated task's ve lands far above the destination's vtime and it is starved behind every later arrival.
- Correction: State that ve_base is initialized to the target runqueue's vtime at the task's first enqueue, in the same step that initializes ve, and that every rebase updates ve_base to vtime_dst atomically with the enqueue. Extend VP-20-1's domain with a never-slept task pulled cross-runqueue.

### R6-R1-5: Park timeout timers cannot be cancelled under the local-only rule, and their late fire for a non-parked task is unspecified
- ID: R6-R1-5
- Severity: Medium
- Target: 20 (safe points item 2); 40 (Timer programming; TimerEvent; invariant 2); 60 (wait_compare)
- Requirement: THPCS 17.6; 40 invariant 2
- Evidence: A waker running on another CPU cannot cancel the timer, and the woken task typically resumes on the waker's CPU. TimerEvent carries no waiter or bucket identity, so the callback cannot check the waiter state; wake_pending has no stated clear point.
- Impact: Every early-completing timed wait leaves a live timer that later wakes a task that is no longer parked; the stale wake_pending produces a spurious park abort on the next wait; sustained early completions with long timeouts can exhaust the heap.
- Correction: The timer is never cancelled on wake; a futex-timeout TimerEvent carries the bucket key and waiter identity; the callback checks the waiter state under the bucket lock and is a no-op unless the waiter is still Waiting; wake_pending is cleared atomically by the consuming recheck. State the KErr::Busy handling in 60's wait contract.

### R6-R1-6: The watchdog's stall action contradicts the no-hotplug declarations and is not executable from NMI context
- ID: R6-R1-6
- Severity: Medium
- Target: 40 (NMI context, watchdog policy); 70 (Known Limitations); 30 (AbiData.cpu_online); 01 (row 14)
- Requirement: THPCS 44.6, 15.4, 16.2
- Evidence: The online-set removal mutates shared scheduler state from NMI context with no lock, and 70 declares the online set final with no hotplug. The heartbeat mechanism is underspecified: quiesce_gen is a generation counter and the threshold is a time bound, with no stated NMI source, period, or comparison rule.
- Correction: Restrict the NMI-context action to the NMI-safe buffer; declare the NMI source and period (the LVT timer in NMI mode) and define the stall test as two successive reads with no generation advance; the housekeeping kworker consumes the record in task context, applies the online-set update under the publication seqlock, and applies the declared scheduling consequences; if runtime removal is out of scope for R1, declare the action to be the audit record plus operator notification and record CPU removal as an R2 item.

### R6-R1-7: 40's Known Limitations still names perf counters as an NMI use after the perf client was dropped
- ID: R6-R1-7
- Severity: Low
- Target: 40 (Known Limitations; NMI context)
- Requirement: internal consistency
- Correction: Change the sentence to "NMI serves the watchdog only in R1".

### R6-R1-8: The Grant struct declares two fields named mappings with contradictory types and references an undefined type
- ID: R6-R1-8
- Severity: Low
- Target: 60 (Formal Definitions, Grant)
- Requirement: doc standards 3.3
- Evidence: The struct contains the fixed-capacity array and, four lines later, the Vec declaration; GrantMap is defined nowhere.
- Correction: Delete the Vec line and define GrantMap in the Formal Definitions.

### R6-R1-9: The 32-frame grant capacity cap is not recorded as a limitation
- ID: R6-R1-9
- Severity: Low
- Target: 60 (Formal Definitions, Grant.frames; Known Limitations)
- Requirement: doc standards 3.7
- Evidence: The cap fixes the maximum grant at 32 pages (128 KiB) and the Known Limitations do not mention it.
- Correction: Record the cap in 60's Known Limitations, or raise the capacity with a recorded reason.

## Reviewer R2: Memory and Allocation

Part 1, verification: 8 of 9 round 5 findings VERIFIED; R5-R2-7 NOT RESOLVED (the 55 half was applied but 10 still cites 55's cache entry).

Part 2, new findings:

### R6-R2-1: grant_revoke drops the creation references inside the per-entry loop, over-releasing or leaking by entry count
- ID: R6-R2-1
- Severity: Critical
- Target: 60 (grant_revoke step 3; Grant.frames)
- Requirement: THPCS 9.6; internal consistency with the R5-R4-1 ownership model
- Evidence: The creation references are one per frame for the whole grant, while multi-entry grants are a supported case, so the loop executes the drop clause once per entry. Under the whole-set reading, a grant with N entries drops the creation component N times; under the frames-of-this-entry reading, frames whose mappings were all removed by earlier grantee unmappings never receive their creation drop.
- Impact: Under the whole-set reading the frames' refc reaches zero while the granter's own mapping still holds them; the frames are freed and reallocated under a live mapping. Under the per-entry reading the creation references leak permanently.
- Correction: Hoist the creation drop out of the loop: per entry the loop performs only revalidate, unmap, and remove-record; after the loop completes, drop the creation references once for every frame in the grant's list. Extend VP-60-1's predicate: the creation drop occurs exactly once per grant, independent of the entry count.

### R6-R2-2: mprotect's File branch specifies no narrowing behavior, and the literal reading leaves writable PTEs after a read-only transition
- ID: R6-R2-2
- Severity: High
- Target: 15 (unmap/mprotect step 2; fault step 2 File bullets)
- Requirement: THPCS 34.4; internal consistency with 55's fsync contract
- Evidence: No sentence specifies the writable-to-read-only direction for File PTEs. A write fault installs writable PTEs; after mprotect to read-only those PTEs remain writable under the literal rule, so the requested permission change is not enforced. For a shared mapping, writes through the retained writable PTE after an intervening writeback cleaned the frame occur with no fault and no dirty marking, so fsync returns success without the data being durable.
- Correction: Complete the rule symmetrically. mprotect may clear the w bit in place for every kind; it may set w in place only for Anon and Shared. For File regions: narrowing clears the w bit in place; widening updates the region perm only and leaves the PTE read-only, so the write fault performs the COW copy or the dirty marking and re-install. Add the narrowing case to the vm-fault fuzz domain.

### R6-R2-3: The 55 transaction lock is absent from the global order, and its relation to the cache spinlock is unstated
- ID: R6-R2-3
- Severity: Medium
- Target: 55 (transaction lock); 20 (global lock order)
- Requirement: THPCS 16.6, 17.2
- Evidence: 20's order contains no transaction class; 55 declares the lock with no placement. The transaction's device submissions also take 50's ring lock, whose position is likewise undeclared.
- Correction: Add the transaction lock to the 20 order in its enforced position (outermost, acquired with no other lock held); state that no path holds the cache spinlock or a 50 ring lock across the transaction-lock acquisition, and that the commit-time mapping move takes the cache spinlock inside the transaction lock.

### R6-R2-4: The 80 pressure stages name no executor, no context, and no owner for the 500 ms kill-entry measurement
- ID: R6-R2-4
- Severity: Medium
- Target: 80 (stages 0 to 3); 55 (eviction policy); 15 (Known Limitations)
- Requirement: THPCS 15.1
- Evidence: No document names the executing component, the execution context, or the timer owner of the 500 ms window.
- Correction: Assign the executor: the reclaim runs in the task context of the allocator that observed the shortfall; the 500 ms kill-entry window is armed as a 40 OneShot timer whose callback runs in the arming CPU's kworker and applies stage 3. Record the executor and timer ownership in 80 and mirror in 55.

### R6-R2-5: The Grant struct declares the mappings field twice with contradictory types, and GrantMap is undefined
- ID: R6-R2-5
- Severity: Medium
- Target: 60 (Formal Definitions, Grant)
- Requirement: doc standards 3.3
- Evidence: The struct carries the fixed array and the Vec eight lines apart; GrantMap is defined nowhere.
- Correction: Delete the Vec line and define GrantMap or declare the fixed array over the (ProcessId, VRange) tuple.

### R6-R2-6: The edge-pool insertion branch of the free path carries no synchronization condition
- ID: R6-R2-6
- Severity: Medium
- Target: 10 (free step 2; EdgePool)
- Requirement: THPCS 16.2; 10 invariant 2
- Evidence: The magazine branch carries preemption-disabled, the buddy branch the domain lock, the edge branch carries neither. EdgePool.frames is a per-domain shared FreeList and frees of edge-classified frames can originate on any CPU.
- Correction: State that the edge insertion runs under the domain lock, matching the alloc-side fold and the coalesce branch.

### R6-R2-7: The fault path's unwind performs allocator frees inside AS-lock sections, against the declared order
- ID: R6-R2-7
- Severity: Medium
- Target: 15 (fault steps 3 and 4); 10 (free path); 20 (global lock order)
- Requirement: THPCS 16.6
- Evidence: The abort path frees the frame and drops the retain while the AS lock is held; 10's free takes the domain lock, and 20 declares domain outermost. 60's equivalent path carries the explicit no-lock-above-domain rule; 15's unwind carries no such statement.
- Correction: State that the abort's free, the loser-CAS free, and the COW drop occur after releasing the AS lock, mirroring 60's rule in 15's step 4.

## Reviewer R3: ABI, Assembly, and Target

Part 1, verification: all 4 round 5 findings VERIFIED (residuals filed as new findings below).

Part 2, new findings:

### R6-R3-1: The #MC row cites an undefined mechanism, an undeclared gate and stack, and undeclared CR4 and CR0 programming
- ID: R6-R3-1
- Severity: Medium
- Target: 40 (exception table); 05 (Tss, bring-up); 80 (privileged operation register)
- Requirement: THPCS 22.5; 80 invariant 5
- Evidence: "IST3-style handling" is defined nowhere; 05's gate table declares no gate for vector 18, so the literal reading shares the #DF stack with #MC. Neither CR4.MCE nor CR0.AM appears in 05, and CR4/CR0 programming has no row in 80's register.
- Correction: In 40, write "#MC (vector 18) halts with a declared message on the current stack; no IST is assigned". In 05, add "CR4.MCE set, CR0.AM clear, at bring-up". In 80, add register row 32 for CR4 and CR0 bring-up programming.

### R6-R3-2: The watchdog removal policy contradicts the NMI context discipline and the finality of the boot online set
- ID: R6-R3-2
- Severity: Medium
- Target: 40 (NMI context); 70 (invariant 4, Known Limitations); 30 (AbiData.cpu_online)
- Requirement: THPCS 15.4; 40 invariant 7
- Evidence: Removing a CPU from the online set mutates shared scheduler state, which is not an NMI-buffer write; the fallback clause states the removal is performed even when the record path is stalled. 70 declares the online set final with no hotplug.
- Correction: Restate so the handler only writes the NMI buffer; the housekeeping CPU's kworker drains the buffers, applies the removal under the publication seqlock, and publishes cpu_online; declare the online set's post-boot owner and note in 70 that runtime removal on failure is the one sanctioned change.

### R6-R3-3: The two NMI usage statements in 40 disagree
- ID: R6-R3-3
- Severity: Low
- Target: 40 (Algorithm versus Known Limitations)
- Correction: Change the Known Limitations sentence to "NMI serves the watchdog only".

### R6-R3-4: The cross-CPU deferred-work hand required by 52 is performed by no declared mechanism
- ID: R6-R3-4
- Severity: Medium
- Target: 52 (send path, reassembly); 40 (defer, WorkBucket); 20 (deferred work handoff)
- Requirement: THPCS 2.4
- Evidence: Three call sites require enqueueing deferred work onto another CPU's kworker. 40's defer signature carries no target parameter; the WorkBucket is per-CPU; the idle-delivery IPI rule is absent from the current text.
- Correction: Declare `fn defer_to(cpu: CpuId, w: DeferredWork) -> Result<(), KErr>` in 40: advance the target bucket's tail with a release store (multi-producer), set the target's dwork_pending bit, send ipi_resched when the target is idle or tickless; extend VP-40-2's domain to one remote producer; state in 20 that the consumption rule applies unchanged to remotely set bits.

### R6-R3-5: The kernel reassembly charge bucket is declared per-process but specified as one global bucket
- ID: R6-R3-5
- Severity: Medium
- Target: 25 (Process); 52 (reassembly design)
- Requirement: the 80 objective on unaccounted memory
- Evidence: 52 charges a single global bucket; 25 declares the field inside the per-process struct, so the bound becomes per-process.
- Correction: Move the bucket out of Process to a single module-level global counter in 25, bounded 4 MiB, counted against the kernel reserve.

### R6-R3-6: Unsafe-operation register U1 misstates the ABI data page permissions
- ID: R6-R3-6
- Severity: Low
- Target: 80 (register, row U1)
- Requirement: internal consistency with 30 and 00
- Evidence: U1's preconditions say "both mappings RW" while 30 and 00 declare user R, kernel RW alias, and 30 invariant 4 forbids user write.
- Correction: Rewrite U1's preconditions as "user mapping R, kernel RW alias; never X; no safe borrow spans both aliases".

### R6-R3-7: Revision 6 left editing residuals in two Formal Definitions
- ID: R6-R3-7
- Severity: Low
- Target: 60 (Grant); 25 (Process)
- Requirement: doc standards 3.3
- Evidence: 60's Grant declares the mappings field twice; 25's Process lost the indentation of the new KernelReassembly field.
- Correction: Delete the legacy Vec field; restore the indentation (subject to R6-R3-5's relocation).

### R6-R3-8: 55's dependency list omits the accessor edge the R5-R3-4 disposition declares
- ID: R6-R3-8
- Severity: Low
- Target: 55 (Integration Points); 30 (step 3)
- Requirement: 00 invariant 1 (mirror rule)
- Evidence: 30 step 3 states 55's copies route through the accessors, but 55's Depends on omits 30, so the edge set is asymmetric.
- Correction: Add the accessor edge to 55's Depends on (or relocate the accessor ownership per R6-R1-2 and reference downward).

## Reviewer R4: Security and Verification Evidence

Part 1, verification: 5 of 6 round 5 findings VERIFIED; R5-R4-6 NOT RESOLVED (60's wake closing sentence is unchanged from revision 5 despite the Applied disposition).

Part 2, new findings:

### R6-R4-1: The Grant struct declares the mappings field twice with conflicting types
- ID: R6-R4-1
- Severity: Medium
- Target: 60 (Formal Definitions, Grant)
- Requirement: internal consistency; THPCS 2.4; doc standards 3.3
- Evidence: The fixed-capacity array and the unbounded Vec share the field name; GrantMap is defined nowhere.
- Correction: Delete the stale Vec line and define GrantMap beside the Grant struct.

### R6-R4-2: The kernel reassembly charge bucket is declared as a per-process field
- ID: R6-R4-2
- Severity: Medium
- Target: 25 (Process.KernelReassembly); 52 (reassembly design)
- Requirement: the 80 objective on unaccounted memory; THPCS 4.1
- Evidence: The bucket's only users are fragments whose flow is not yet resolvable, and those have no owning process, so there is no Process instance whose field can be charged; a global account cannot live inside a per-process structure.
- Correction: Move the bucket to a kernel-global declaration in 25 beside the kernel reserve accounting, keep the single 4 MiB bound, and delete the Process field.

### R6-R4-3: The 55 transaction sleeping lock is absent from the global lock order
- ID: R6-R4-3
- Severity: Medium
- Target: 55 (transaction lock); 20 (global lock order)
- Requirement: THPCS 16.6
- Evidence: The transaction lock is held across staging, which allocates frames through 10 and therefore acquires the domain lock, so it must sit outside the domain class; nothing states this.
- Correction: Add the transaction lock to 20's order, outermost before the domain and page-cache classes, and state that no other lock class is acquired before it on any root-flipping path.

### R6-R4-4: The cross-CPU deferred-work handoff has no declared mechanism
- ID: R6-R4-4
- Severity: Medium
- Target: 52 (send path and reassembly); 40 (WorkBucket and defer)
- Requirement: THPCS 2.4
- Evidence: Both 52 paths require enqueueing deferred work into another CPU's bucket; 40 declares one WorkBucket per CPU with a local producer, and its defer signature carries no target CPU.
- Correction: Declare defer_to(cpu, work) in 40 with a multi-producer tail, the target's dwork_pending bit, and ipi_resched when the target is idle; or restate both 52 paths to avoid remote handoff. Record the WorkBucket producer discipline as a 40 invariant.

### R6-R4-5: The unsafe operation register rows omit most of the Appendix L fields they claim
- ID: R6-R4-5
- Severity: Medium
- Target: 80 (unsafe operation register)
- Requirement: THPCS 18.1 and Appendix L
- Evidence: The rows carry identifier, operation, module, category, reason, preconditions, and reviewer; the template additionally requires memory regions, ownership and aliasing assumptions, provenance, alignment, ABI assumptions, contexts, effects, postconditions, failure behavior, evidence, tests, and last review revision. Row U4 also misattributes the FixupTbl reviewer.
- Correction: Extend the register to the full Appendix L field set per row, populate U1 through U5, and correct U4's attribution.

### R6-R4-6: The Shared fault path does not state when the grant lock is released
- ID: R6-R4-6
- Severity: Low
- Target: 15 (Algorithm step 2 Shared and step 4)
- Requirement: 20's order; VP-60-1; THPCS 16.6
- Evidence: No sentence releases the grant lock between the retain and the install; if held into step 4, the fault path acquires the AS lock while holding the grant lock, which 20 forbids.
- Correction: Add to step 2: the grant lock is released after the per-page retain and before the step 4 AS-lock section; a revoke racing the window is caught by the step 4 revalidation.

### R6-R4-7: 40's Known Limitations still list perf counters as an NMI client
- ID: R6-R4-7
- Severity: Low
- Target: 40 (Known Limitations and the NMI paragraph)
- Correction: Replace with "NMI serves the watchdog only in R1".

### R6-R4-8: 10 still routes split-block heads through 55's cache entry
- ID: R6-R4-8
- Severity: Low
- Target: 10 (FrameMeta comment and invariant 6); 55 (page cache integration)
- Requirement: internal consistency with 55's R5-R2-7 rule
- Evidence: 10 names a carrier that 55 has removed.
- Correction: Delete "and 55's cache entry" from both places in 10, leaving Region.head as the single carrier.

## Reviewer R5: Claims, Qualification, and Documentation

Part 1, verification: 11 of 11 round 5 findings VERIFIED plus R4-R5-9; R1-R5-14 NOT RESOLVED (unmirrored edges persist); R2-R5-1 VERIFIED (with the contradictory leftover filed as R6-R5-8).

Part 2, new findings:

### R6-R5-1: The accessor ownership creates an upward L1-to-L2 edge, an unregistered mutual cycle, and four init-order contradictions
- ID: R6-R5-1
- Severity: Critical
- Target: 25, 30 (Integration Points); 00 (edge classes and invariant 1); 70 (Algorithm step 5)
- Requirement: THPCS 2.3; 00 invariant 1 and 70 invariant 2
- Evidence: 25's Depends on lists 30, an L1-to-L2 upward call, while 30's Depends on lists 25, so the pair forms a mutual service cycle in no register entry. The same accessor ownership makes 50, 52, and 60 list 30, yet 70's init order places 30 after all of them while claiming a mechanically verified derivation; a derivation over a graph containing those edges cannot produce that order.
- Impact: The build-time layer check rejects the design's own graph; the derived-from-the-graph and verified-mechanically claims are false.
- Correction: Relocate the accessor owning signatures from 30 to 15, which already owns the FixupTbl and the recovery path; publish copy_in and copy_out in 15's boundary, keep 30 as a referencing consumer, delete the four accessor edges, and re-derive the init order, which then holds unchanged. Either delete the verified-mechanically sentence or make the check an actual pipeline rule.

### R6-R5-2: The Grant struct declares the field mappings twice and references an undefined type
- ID: R6-R5-2
- Severity: Medium
- Target: 60 (Formal Definitions, Grant)
- Requirement: doc standards 3.3
- Correction: Delete the stale Vec line, keep the fixed-capacity array, and define GrantMap in the same block.

### R6-R5-3: The kernel reassembly charge bucket is declared as a per-process field
- ID: R6-R5-3
- Severity: Medium
- Target: 25 (Process.KernelReassembly); 52 (reassembly design)
- Requirement: THPCS 9.1
- Correction: Hoist the bucket to a module-level global counter in 25, bounded by the 52 caps, counted against the kernel reserve.

### R6-R5-4: Verification row VP-15-1 is stale against the redesigned Shared-region ownership
- ID: R6-R5-4
- Severity: Medium
- Target: 92 (VP-15-1); 15 (invariant 3)
- Requirement: CEP-SMT-01 section 2.1
- Evidence: The predicate reads "grant object for Shared", while the redesigned invariant reads "the mapping holds one per-page reference and the grant holds the creation references".
- Impact: Executing VP-15-1 would establish the pre-redesign property and the E2 gate would accept it against the wrong obligation.
- Correction: Update the predicate to the dual-reference discipline and extend the domain to the mapping-reference drop at grantee unmap.

### R6-R5-5: 40's NMI scope contradicts itself
- ID: R6-R5-5
- Severity: Medium
- Target: 40 (Algorithm versus Known Limitations)
- Correction: Update the Known Limitations sentence to "NMI serves the watchdog only in R1".

### R6-R5-6: The shared type Bitmap has no owning definition
- ID: R6-R5-6
- Severity: Low
- Target: 00 (shared type block); 05 (Formal Definitions); 30 (AbiData); 70 (KsbootConfig)
- Requirement: 00's single-owner rule
- Evidence: 00 declares Bitmap with owner 05, but 05's declarations contain only CpuBitmap, never Bitmap.
- Correction: Add "Bitmap = u64 // bit per CPU" to 05's Formal Definitions, or change 00's entry to an alias so it resolves.

### R6-R5-7: The unsafe-operation register misattributes the FixupTbl reviewer
- ID: R6-R5-7
- Severity: Low
- Target: 80 (register, row U4)
- Requirement: THPCS 18.1 and 35.1
- Evidence: Row U4 lists "R5 round 1"; the FixupTbl entered through R5-R3-4 (reviewer R3, round 5).
- Correction: Change the reviewer cell to "R3 round 5".

### R6-R5-8: 25's dependent list retains a stale entry that contradicts its own adjacent note
- ID: R6-R5-8
- Severity: Low
- Target: 25 (Integration Points)
- Requirement: 00's mirror rule
- Evidence: The list retains "60 (handles, transfer right)" immediately before the sentence stating handle transfer happens at the 30 composition point, and 60's Depends on no longer lists 25.
- Correction: Delete the entry.

## Dispositions (spec owner)

| Finding | Disposition | Applied in revision 7 |
|---|---|---|
| R5-R1-8 | Applied | 60: the wake closing sentence replaced with the never-held-across-acquisition rule |
| R5-R2-7 | Applied | 10: the cache-entry carrier deleted from the FrameMeta comment and invariant 6 |
| R5-R4-6 | Applied | 60: same sentence as R5-R1-8 |
| R1-R5-14 | AppliedRedesign | all documents: the accessor edges deleted; 80's list split into call edges and references; the 90/91/92 cluster mirrored; 20's and 15's stale dependents removed |
| R6-R1-1 | AppliedRedesign | 20: wake sets wake_pending for both queued and on_cpu observations with ipi_resched; the park recheck is one rq-lock section with the dequeue; the switch-out enqueue is conditional on wake_pending; the idle body rechecks before hlt; VP-05-3 extended |
| R6-R1-2 | AppliedRedesign | 15: the copy_in/copy_out owning signatures moved from 30 to 15; 25, 50, 52, 60 reference 15 downward; 30 keeps the entry-path text (joint R6-R5-1) |
| R6-R1-3 | AppliedRedesign | 70: the 50-to-25 and 55-to-25 edges removed by composition; the init order re-derived and the mechanical check recorded |
| R6-R1-4 | Applied | 20: ve_base initialized at first enqueue with ve; every rebase updates it to vtime_dst; VP-20-1 extended |
| R6-R1-5 | AppliedRedesign | 20, 40, 60: the park timer lifecycle (never cancelled; callback checks the waiter state; wake_pending cleared by the consuming recheck); KErr::Busy handling stated |
| R6-R1-6 | AppliedRedesign | 40: the NMI action restricted to the buffer record; the LVT NMI source and two-read stall test declared; the housekeeping kworker applies removal in task context; 70 notes the one sanctioned runtime change |
| R6-R1-7 | Applied | 40: Known Limitations, watchdog only |
| R6-R1-8 | Applied | 60: the Vec line deleted; GrantMap defined |
| R6-R1-9 | Applied | 60: the 32-page cap recorded in Known Limitations |
| R6-R2-1 | AppliedRedesign | 60: the creation drop hoisted out of the loop, once per grant; VP-60-1 predicate extended |
| R6-R2-2 | AppliedRedesign | 15: mprotect may clear w in place for every kind and set w in place only for Anon and Shared; the fuzz domain extended |
| R6-R2-3 | AppliedRedesign | 20, 55: the transaction lock added to the order as outermost; the commit-time move takes the cache spinlock inside it |
| R6-R2-4 | AppliedRedesign | 80, 55: the executor assigned (the shortfall-observing allocator's task context); the 500 ms window a 40 OneShot in the arming CPU's kworker |
| R6-R2-5 | Applied | 60: the Vec line deleted; GrantMap defined |
| R6-R2-6 | Applied | 10: the edge insertion runs under the domain lock |
| R6-R2-7 | Applied | 15: the unwind frees after releasing the AS lock |
| R6-R3-1 | Applied | 40, 05, 80: #MC on the current stack, no IST; CR4.MCE set and CR0.AM clear at bring-up; register row 32 |
| R6-R3-2 | AppliedRedesign | 40, 70: the handler writes the buffer only; the kworker drains, removes under the seqlock, and publishes; 70 notes the sanctioned change |
| R6-R3-3 | Applied | 40: Known Limitations, watchdog only |
| R6-R3-4 | AppliedRedesign | 40: defer_to(cpu, work) declared (multi-producer tail, remote pending bit, ipi_resched when idle); VP-40-2 extended |
| R6-R3-5 | AppliedRedesign | 25: the bucket hoisted to a global counter |
| R6-R3-6 | Applied | 80: U1 preconditions corrected |
| R6-R3-7 | Applied | 60, 25: the residuals cleaned |
| R6-R3-8 | AppliedRedesign | 55: the accessor edge replaced by the downward 15 reference (joint R6-R1-2) |
| R6-R4-1 | Applied | 60: the Vec line deleted; GrantMap defined |
| R6-R4-2 | AppliedRedesign | 25: the bucket hoisted (joint R6-R3-5) |
| R6-R4-3 | AppliedRedesign | 20, 55: the transaction lock in the order (joint R6-R2-3) |
| R6-R4-4 | AppliedRedesign | 40: defer_to declared (joint R6-R3-4) |
| R6-R4-5 | Applied | 80: the register extended to the full Appendix L field set; U4 attribution corrected |
| R6-R4-6 | Applied | 15: the grant lock released after the retain |
| R6-R4-7 | Applied | 40: Known Limitations, watchdog only |
| R6-R4-8 | Applied | 10: the cache-entry carrier deleted |
| R6-R5-1 | AppliedRedesign | 15, 30, 25, 50, 52, 60, 70: the accessor ownership moved to 15; the edges deleted; the order re-derived (joint R6-R1-2) |
| R6-R5-2 | Applied | 60: the Vec line deleted; GrantMap defined |
| R6-R5-3 | AppliedRedesign | 25: the bucket hoisted (joint R6-R3-5) |
| R6-R5-4 | Applied | 92: VP-15-1 updated to the dual-reference discipline |
| R6-R5-5 | Applied | 40: Known Limitations, watchdog only |
| R6-R5-6 | Applied | 05: Bitmap added to the Formal Definitions |
| R6-R5-7 | Applied | 80: U4 reviewer corrected to R3 round 5 |
| R6-R5-8 | Applied | 25: the stale 60 entry deleted |

Round 6 outcome: Continue. Revision 7 follows.
