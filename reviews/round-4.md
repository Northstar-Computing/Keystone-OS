# Round 4 Review Record

Revision reviewed: 66272d0 and 2c67d6d (design revision 4)
Method: verification of every round 3 disposition plus a full re-attack, per `doc/95-review-protocol.md`. Each reviewer re-read all twenty documents in `doc/` in full; R3 traced the git history of the entry-path text. Reviewer text below is verbatim; only formatting was normalized.
Outcome: Continue. 58 of 63 checked findings VERIFIED; 5 NOT RESOLVED (R3-R1-3, R3-R5-3 partial, R1-R5-14, R2-R5-1, plus the R3-R1-4 half noted below). 33 new findings: 4 Critical (the grant/AS lock inversion filed independently by R2, R4, and R5 as one issue), 6 High, 11 Medium, 12 Low.

## Reviewer R1: Scheduling and Execution Contexts

Part 1, verification:
- R3-R1-1: VERIFIED (20 Fair policy item 1 adds the migration rebase and item 2 the min-ve fallback pick; VP-20-1 extended); the rebase's domain defect filed as R4-R1-7.
- R3-R1-2: VERIFIED (20 RT throttle: deadline armed to exhaustion minus SAFE_POINT_INTERVAL); the slot-quantization residual filed as R4-R1-3.
- R3-R1-3: NOT RESOLVED (25's Integration Points still list 60 for handle transfer, 60's Depended-on-by omits 25, and 70's init order still carries the pre-fix groups; only the 00 register entry was applied).
- R3-R1-4: VERIFIED (40: timer_arm and timer_cancel local-only); 52's send-path text was not updated and the contradiction is filed as R4-R1-4.
- R3-R1-5: VERIFIED (20 wake step 3: single-critical-section clear and enqueue; wake checks under the target lock).
- R3-R1-6: VERIFIED (20: consumed at every interrupt return); the fix's own wording is unsound in nested and lock-held cases, filed as R4-R1-1.
- R3-R1-7: VERIFIED (20 wake step 2: outranking over (class, priority) including RT over RT).
- R3-R1-8: VERIFIED (15 pcid comment: PCID-less sentinel, flush_pending, 4096 limit with KErr::Busy).
- R3-R1-9: VERIFIED (20 global lock-order paragraph plus the wake restructure); violated by the grant paths, filed as R4-R1-2.
- R3-R1-10: VERIFIED (20 parameters: SLICE_MAX and SLICE_RULE); the rule is degenerate, filed as R4-R1-9.
- R3-R1-11: VERIFIED (80 register row 29 reworded to the waiter-count rule).
- R3-R1-12: VERIFIED (20 Fair policy item 4: the min-ve among ineligible augmentation).

Part 2, new findings:

### R4-R1-1: The interrupt-return consumption self-deadlocks against an interrupted runqueue-lock holder and runs in interrupt context on nested returns
- ID: R4-R1-1
- Severity: Critical
- Target: 20 (deferred work handoff; invariants 2 and 8; safe points item 4); 40 (Algorithm steps 1 and 2); 05 (PerCpu.pending)
- Requirement: THPCS 15.3, 16.2; internal consistency with 20 invariants 2 and 8
- Evidence: 20: the publication is consumed at every interrupt return "under the rq lock in the interrupted task's context". 40 step 1 permits nesting. The rq lock is not declared interrupt-disabling, so interrupts are enabled during rq critical sections.
- Impact: Two failure modes. A device interrupt arriving while the interrupted task holds the rq lock returns to that task, and the consumption path attempts to acquire the rq lock held by the very context it must resume; a non-reentrant RawSpin self-deadlocks the CPU. Second, the return from a nested inner interrupt has the outer ISR as its interrupted context, so performing the kworker activation there violates 20 invariant 2 and invariant 8 (panic).
- Correction: Gate the consumption on the interrupted context: consume only when the interrupted context is task context with preempt_count equal to zero; when it is another ISR, never consume, leaving the pending bits for the outer return; when preempt_count is nonzero, defer to the next safe point, which is bounded by the declared bounded critical sections rather than SAFE_POINT_INTERVAL. Record the rule in 20's handoff paragraph, 40 step 3, and 05's pending-field comment.

### R4-R1-2: The grant and address-space locks are inverted between documents, with a self-deadlock in grant_revoke
- ID: R4-R1-2
- Severity: Critical
- Target: 20 (global lock order); 60 (grant_map, grant_revoke); 15 (unmap steps 1 and 3)
- Requirement: THPCS 16.6; internal consistency with 15 step 3
- Evidence: 20 declares AS before grant. 60's grant_map holds the grant lock across the target-AS install; grant_revoke holds it across the revalidation, the unmap, and the reference drops (nesting grant above domain at the drop). 15's unmap holds the AS lock across the grant-lock removal: the two nestings are inverse.
- Impact: A revoker holding a grant lock and waiting for the target AS lock deadlocks against a target task holding its own AS lock in sys_unmap and waiting for the same grant lock; both are ordinary user-triggerable operations. During revoke, the unmap call re-acquires the grant lock the revoker already holds, a self-deadlock on a non-reentrant spinlock. Revoke also holds the grant lock across the shootdown wait, contradicting 15 step 3's holding-no-other-lock rule.
- Correction: Restructure to a single nesting direction. Reorder 20's list as required by the grant paths; 15's unmap collects the Shared-region grant identifiers under the AS lock and removes them from the grant mappings lists after dropping the AS lock; revoke's internal unmap skips the mappings-list removal because the revoker owns the list; revoke drops the grant lock before each shootdown wait and revalidates the epoch on re-acquisition. Update the 20 order table and VP-60-1's domain.

### R4-R1-3: The RT throttle's slot quantization breaks the any-1000-ms-window guarantee
- ID: R4-R1-3
- Severity: High
- Target: 20 (RtWindow; Design parameters; RT throttle; invariant 5); 91 (scheduler suite)
- Requirement: THPCS 42.2; internal consistency of invariant 5
- Evidence: RtWindow's 8-slot sum covers an interval of length between 875 and 1000 ms, not the guaranteed 1000 ms. Counter-example: with continuous RT starting at a slot phase of 50, the sum first reaches RT_LIMIT at t = s + 1025, so RT runs 1025 ms continuously and the true window is fully RT, leaving Fair 0 ms against the guaranteed 45.
- Impact: Invariant 5 is not defensible; adverse phase extends RT occupancy by up to one slot beyond RT_LIMIT in a true sliding window.
- Correction: Prorate the denial threshold to the covered length: deny dispatch when sum >= RT_LIMIT x L / 1000, where L = 875 + p is the current covered length. With RT_LIMIT at 948 ms, the worst true 1000 ms window holds at most 954.5 ms of RT, delivering Fair at least 45.5 ms. Record the arithmetic in the parameters table and extend the scheduler suite with a phase-swept RT saturation case.

### R4-R1-4: Documents 40 and 52 contradict each other on which CPU runs the send path, and 52's text violates its own invariant 5
- ID: R4-R1-4
- Severity: High
- Target: 52 (Send path; invariant 5); 40 (Timer programming)
- Requirement: THPCS 16.2; internal consistency
- Evidence: 40: "52 hands socket timer operations to the flow CPU's kworker as deferred work, which also places the send path's TCP state on the flow CPU". 52's send path is unchanged: io_submit builds segment headers on the submitting CPU, with no flow-CPU handoff, contradicting invariant 5 (construction-enforced).
- Impact: Following 52 as written, segment header construction reads and updates TCP state off the flow CPU, a data race under THPCS 16.2 that corrupts TCP state.
- Correction: Rewrite 52's send path: the submitting io_submit validates, pins the user pages, and enqueues a NetSend deferred item to the flow CPU's kworker; the kworker builds the segment headers from the socket state on the flow CPU and posts the doorbell; completion drops the pins. Pinning stays on the submitting CPU; all socket state manipulation is flow-CPU only. Note in 90 that PC-52-2 now includes the deferral hop.

### R4-R1-5: Document 60's wake algorithm contradicts the declared protocol and its own bucket-lock claim
- ID: R4-R1-5
- Severity: Medium
- Target: 60 (wake; Formal Definitions comment); 20 (global lock order)
- Requirement: THPCS 16.6; internal consistency
- Evidence: 20: "wake collects the woken task list under the bucket lock and performs the wakes after dropping it". 60: "take the bucket lock, fire up to count waiters FIFO, mark each Fired, wake each task, drop the lock", performing the wakes, each requiring the target rq lock, under the bucket lock, the reverse of the declared order. 60's own claim that the bucket lock is the only lock in a futex operation contradicts its algorithm.
- Impact: An implementer following 60's algorithm reintroduces the shared-bucket spin latency that R3-R1-9 eliminated and violates the declared order.
- Correction: Rewrite 60's wake to match 20: under the bucket lock, mark the fired waiters and collect their task identifiers; drop the lock; then wake each task under the target rq lock, setting need_resched and sending ipi_resched where applicable. Restrict the only-lock claim to wait_compare.

### R4-R1-6: The deadline-arming and tickless-exit rules have no evaluation points, so a tickless RT CPU can starve a locally woken Fair task
- ID: R4-R1-6
- Severity: Medium
- Target: 20 (Deadline arming; RT throttle; Tickless)
- Requirement: internal consistency of invariant 5 with the tickless design
- Evidence: The deadline-arming rule states no evaluation point; the RT throttle arms only "while an RT task runs and any Fair task is runnable"; the tickless paragraph states only an entry condition. A CPU entering tickless running one FIFO RT task with no timers receives a local Fair-task enqueue that does not outrank the RT task; nothing re-evaluates the tickless condition or the deadline at the enqueue.
- Impact: The Fair task starves until the RT task blocks or a remote pull happens; invariant 5's guarantee is unbounded in this path.
- Correction: State the evaluation points: every local runqueue state change performed under the rq lock re-evaluates both the armed deadline and the tickless condition; a tickless CPU whose runnable count exceeds one exits tickless and arms the earliest deadline immediately; the wake path's local-enqueue branch performs this re-evaluation before returning.

### R4-R1-7: The migration ve rebase can underflow the declared u64 domain
- ID: R4-R1-7
- Severity: Medium
- Target: 20 (Task.ve; Fair policy item 1); 92 (VP-20-1)
- Requirement: THPCS 3.2; soundness of the R3-R1-1 fix
- Evidence: ve is declared u64 and the rebase subtracts vtime_src from ve_old; a credited task has ve_old below vtime_src, and the result goes negative whenever vtime_dst is below the task's credit, which occurs when the destination runqueue has been idle, exactly the pull case.
- Impact: In unsigned arithmetic the subtraction wraps near 2^64, so the migrated task becomes deeply and permanently ineligible; its deadline and min-ve position are corrupted.
- Correction: Store ve as a signed i64 and compute the rebase in signed arithmetic; eligibility remains ve at or below rq.vtime under signed comparison, and the tree keys operate on the signed value. Update Task.ve's domain, the rebase text, and VP-20-1.

### R4-R1-8: The min-ve fallback's stated justification is false for the lone-task case
- ID: R4-R1-8
- Severity: Low
- Target: 20 (Fair policy item 2)
- Requirement: internal consistency
- Evidence: For a lone ineligible task, vtime and ve advance at the same rate, the gap stays constant, and eligibility is never restored; the stated reason is wrong although the rule is correct.
- Impact: An implementer relying on the reason could omit the fallback where it matters or assert a flip that never occurs.
- Correction: Reword: while it is the only runnable task its ve and vtime advance at equal rates, so eligibility may not restore until another task arrives; the fallback rule, not eligibility restoration, is what guarantees progress.

### R4-R1-9: SLICE_RULE is degenerate over the declared weight domain
- ID: R4-R1-9
- Severity: Low
- Target: 20 (Design parameters, SLICE_RULE and SLICE_MAX)
- Requirement: doc standards 3.4
- Evidence: With weight 88..=1024, SLICE_FLOOR x weight / 1024 is at most SLICE_FLOOR, so the clamp yields SLICE_FLOOR for every legal task; the scaled term and SLICE_MAX can never take effect.
- Impact: The parameter presents dead arithmetic as policy.
- Correction: State the constant rule honestly and delete SLICE_RULE and SLICE_MAX, or invert the scaling to the weight-inverted form (SLICE_FLOOR x 1024 / weight) so the scaled value can exceed the floor within the declared domain.

### R4-R1-10: The park sequence's lock order is unstated and the natural order violates the declared global order
- ID: R4-R1-10
- Severity: Low
- Target: 20 (park; global lock order); 60 (wait_compare step 3); 40 (heap lock)
- Requirement: THPCS 16.6
- Evidence: The natural implementation dequeues the task under the rq lock and then arms the timeout timer under the heap lock, which is rq before heap, the reverse of the declared order.
- Impact: No deadlock is reachable, but the natural implementation violates the declared discipline and the audit has no conforming text to check.
- Correction: Specify the park sequence: arm the timeout timer under the heap lock first, then take the rq lock and dequeue; a timer that fires before the park completes observes an on_cpu or queued task, and the on_cpu deferral and idempotent enqueue handle it.

## Reviewer R2: Memory and Allocation

Part 1, verification: all 8 round 3 findings VERIFIED, none NOT RESOLVED.

Part 2, new findings:

### R4-R2-1: The grant and AS lock protocols nest in both directions and deadlock against the declared global order
- ID: R4-R2-1
- Severity: Critical
- Target: 60 (grant_map, grant_revoke); 15 (unmap step 1); 20 (global lock order); 25 (teardown step 3)
- Requirement: THPCS 16.6; internal consistency with 20's declared order
- Evidence: 20 declares AS before grant. 15's unmap step 1 does the legal direction. 60's grant_map does the illegal direction (grant held across the target-AS install); grant_revoke likewise holds the grant lock across the unmap path. Additionally, the revoke clause scopes the reference drops under the grant lock, and a drop that reaches zero takes the domain lock, nesting grant above domain, which the order forbids since domain is outermost.
- Impact: CPU A executes unmap of a Shared region (holds the grantee AS lock, waits for the grant lock) while CPU B executes grant_map or grant_revoke targeting the same AS (holds the grant lock, waits for that AS lock). The circular wait deadlocks both CPUs; the design violates its own THPCS 16.6 discipline.
- Correction: Reorder 20's list to "domain, timer heap, rq, grant, AS, bucket" (grant outside AS). grant_map keeps the grant lock across install and record as written (now legal); grant_revoke holds the grant lock for the epoch advance, dead flag, and mapping snapshot only, releases it, performs the per-entry revalidation and unmapping (grant above AS, now legal), and performs the reference drops and charge releases with no lock held above domain. 15's unmap moves the grant-entry removal out of the AS-lock section. Add the deadlock pair to VP-60-1's domain and to the grant-ops fuzz target.

### R4-R2-2: The head_of lifecycle is incomplete and its consumer is unspecified
- ID: R4-R2-2
- Severity: High
- Target: 10 (FrameMeta.head_of; alloc step 3; invariant 6; the transition table)
- Requirement: THPCS 9.6; internal consistency with 10 invariant 6
- Evidence: Alloc step 3 writes head_of only for non-head covered frames of a block allocation, so an order-0 allocation never writes the returned frame's head_of, and the head of a new block never has its own head_of cleared; the last-drop reset covers the word only, never head_of. A frame that was a sub-frame of a freed split block carries a stale head_of after reallocation, and nothing in the specified algorithms ever reads head_of at all.
- Impact: Under the allocator-side routing reading, a retain or drop on a reallocated former sub-frame applies its CAS to the stale head's word, corrupting an unrelated frame's refc. Under the caller-side reading, head_of is written and never read, and invariant 6 has no specified mechanism.
- Correction: Pick one mechanism and complete it. Recommended: make the caller the router; 15's Region.head and 55's cache entry carry the head FrameId, callers pass the head to retain, drop_ref, and free, delete head_of from FrameMeta, and restate invariant 6 as a caller obligation with the last-drop reset covering the word only.

### R4-R2-3: Partial unmap of a Shared region leaves the grant's mapping record stale or the remnant unrecorded
- ID: R4-R2-3
- Severity: High
- Target: 60 (Grant.mappings; unmap interaction); 15 (unmap step 1)
- Requirement: THPCS 34.4; internal consistency with 60 invariant 3
- Evidence: Nothing specifies the update for an unmap range that covers only part of a grant mapping: the region record is split and a remnant Shared region of the same grant stays mapped. Removing the whole entry leaves the remnant unrecorded; keeping the entry unchanged leaves it stale-wide.
- Impact: With the entry removed, a later revoke does not see the remnant in its snapshot, drops the grant's references, and frees the frames while the remnant's PTEs still map them: the grantee retains access to freed memory. With the entry stale-wide, revoke unmaps the recorded range and destroys whatever the grantee lawfully placed there.
- Correction: Specify the entry update rule: an unmap that partially covers a grant mapping updates the mappings list in the same operation as the region removal; the covered portion is removed from the recorded entry and the remaining portion is recorded as its own entry. Revoke's revalidation then matches the narrow entries. Extend VP-60-1's domain with the partial-unmap sequence.

### R4-R2-4: The page cache has no declared lock, no place in the global order, and no duplicate-fill resolution
- ID: R4-R2-4
- Severity: High
- Target: 55 (PageCache; the fill interface); 20 (global lock order); 15 (fault step 2, File bullets)
- Requirement: THPCS 16.5, 16.2
- Evidence: PageCache declares the LruList and the charge map with no lock; no document states which lock protects the page cache or the (file, offset) mapping; 20's order list omits any page-cache lock class. 15's fault step 2 calls the fill with the AS lock dropped, and two CPUs faulting the same uncached page both allocate, both read from the device, and both insert.
- Impact: The same file page can be double-cached with inconsistent content between CPUs; the LruList and charge structures can be corrupted; the loser's frame leaks or evicts wrongly. The most common file-backed path has no specified concurrency contract.
- Correction: Declare a per-volume page-cache lock protecting the LruList and the (file, offset) mapping, added to 20's order inside domain; specify the fill as lock-scoped phases: look up under the cache lock, release, allocate and read, re-take, checked insert; if another filler inserted the page meanwhile, release the newly filled frame and use the cached one. Add the concurrent same-page fill to the vm-fault fuzz target.

### R4-R2-5: The page-cache writeback path has no block mapping, and the natural implementation violates the no-in-place rule
- ID: R4-R2-5
- Severity: High
- Target: 55 (write path; page cache integration; invariant 4); 90 (PC-55-2)
- Requirement: internal consistency with 55 invariant 4
- Evidence: Nothing states which on-disk block a dirty frame is written to. Invariant 4 forbids in-place modification of live blocks, and the COW path stages all modified blocks as new allocations. A writeback honoring the rule must stage new blocks, force them durable, and commit a root flip. The fsync forcing clause dropped in revision 2 was never restored; no document states fsync's operation.
- Impact: The natural implementation (in-place data writes) makes invariant 4 false and breaks the crash-consistency claim for the most common write path: a torn in-place write destroys the committed content of a block the published root still references.
- Correction: Specify writeback as a transaction: a writeback batch stages the covered data blocks as new allocations, writes them with FUA, and commits the root flip referencing them; at commit the page-cache frames' block mapping moves to the new blocks and the old blocks are freed after the flip. fsync forces the file's pending writeback batch and then the root flip, and returns only after both. Restore the fsync sentence in the write path.

### R4-R2-6: The fault revalidation does not state an identity check, and one reading installs one region's resolution into another's page
- ID: R4-R2-6
- Severity: Medium
- Target: 15 (fault step 4); 92 (VP-15-2)
- Requirement: internal consistency; THPCS 34.4
- Evidence: The subject of "no longer covering" is ambiguous: the step-1 region, or any region found now. Under the second reading, a task can unmap the faulted region and map a fresh region at the same vaddr between step 1 and step 4; the revalidation finds the new region and the install places the old region's resolved frame under the new region's record.
- Impact: Under that reading, a Shared-region fault's resolution installed into a File-private record makes the later unmap drop a reference the mapping never took, releasing the grant's reference prematurely; the later revoke double-drops. VP-15-2's domain covers fault-versus-unmap and fault-versus-revoke but not fault-versus-remap.
- Correction: State the identity check explicitly: the region found at step 4 must be the same region as at step 1 (same record identity); if a different region covers, abort and let the instruction retry. Extend VP-15-2's domain with fault-versus-remap.

### R4-R2-7: The framebuffer physical range has no memory-map classification and can enter the allocator
- ID: R4-R2-7
- Severity: Medium
- Target: 70 (Handoff; handoff to 10); 10 (retention table); 15 (Device region); 65
- Requirement: THPCS 11.4; internal consistency
- Evidence: 70 marks only boot services code, data, and loader data as Boot. Nothing states the classification of the Handoff framebuffer range. If the firmware reports it as free conventional memory, 10 hands those frames to allocations while 15 maps the same range RW into the console service's user address space, and invariant 3's Device clause has no holder for the framebuffer at all.
- Impact: The user-mapped Device region aliases allocatable frames: any later recipient of those frames is readable and writable through the console service's mapping.
- Correction: 70 marks the Handoff framebuffer range as Boot at handoff and records it in the retention table as never released and never allocatable (it is not RAM-managed; there is no owning device to reset). 10's retention table gains the never-released case. Invariant 3's Device clause states that the framebuffer range carries no allocator reference because it is never allocatable.

### R4-R2-8: Device mappings are declared both write-combining and uncached
- ID: R4-R2-8
- Severity: Low
- Target: 15 (RegionKind::Device comment; Known Limitations)
- Requirement: internal consistency
- Evidence: The Device region comment reads write-combining while the Known Limitations read uncached; the two choices differ in both performance and ordering semantics, and UC on the framebuffer path destroys blit throughput.
- Correction: State write-combining for the framebuffer Device region and keep UC as the default for any future device region, or unify on one type; fix the Known Limitations sentence accordingly.

### R4-R2-9: The console handles have no backing object kinds, and the framebuffer is typed as a handle
- ID: R4-R2-9
- Severity: Low
- Target: 65 (Console.fb, serial, kbd); 25 (KernelObj)
- Requirement: internal consistency; doc standards 3.3
- Evidence: Console.fb is typed Handle, but the framebuffer is a region mapped at spawn, and KernelObj has no kind for a device mapping. The serial and key-event handles likewise have no KernelObj kind.
- Impact: The handle values cannot resolve through 25's table_get; the revocable-at-teardown phrase has no specified mechanism.
- Correction: Type fb as the mapped VRange in the console service's AS (revocation is the AS teardown path); declare the serial and key-event queues as IoRing objects or add a platform-device object kind to KernelObj with defined rights.

### R4-R2-10: HandoffId is used normatively but declared nowhere
- ID: R4-R2-10
- Severity: Low
- Target: 15 (RegionKind::Device(HandoffId)); 00 (identifier block); 70 (Handoff struct)
- Requirement: 00's single-owner rule; doc standards 3.3
- Evidence: 15's RegionKind is keyed by HandoffId, but 00's identifier block does not contain it, and 70's kmain signature references a Handoff struct that is not defined in 70's Formal Definitions.
- Impact: The type's domain is undefined; the layer check and the pipeline cannot verify the reference.
- Correction: Add HandoffId (owner: 70) to 00's identifier block, and define the Handoff struct in 70's Formal Definitions (memory map, ACPI table digests, framebuffer record, boot config, and the fields 05 and 10 consume).

### R4-R2-11: huge is not restricted to Anon regions, and no other kind has a huge resolution path
- ID: R4-R2-11
- Severity: Low
- Target: 15 (Region.huge; fault step 2); 30 (sys_map)
- Requirement: internal consistency
- Evidence: Region.huge is a plain bool with no per-kind restriction. The fault path resolves huge only for Anon; a huge File region would require 512 physically contiguous page-cache frames, which the page cache never guarantees; huge Shared and Device regions have no resolution path at all.
- Impact: An mmap request with huge set on a file, grant, or device mapping is accepted by the region layer and unresolvable at fault time.
- Correction: State that huge is valid only for Anon regions in R1; sys_map rejects huge for File, Shared, and Device regions with KErr::Invalid. Note it in 15's Known Limitations.

## Reviewer R3: ABI, Assembly, and Target

Part 1, verification: 12 of 13 round 3 findings VERIFIED plus the R2-R3-12 carry-over; none NOT RESOLVED (residuals filed as new findings below).

Part 2, new findings:

### R4-R3-1: The #PF routing has no ring split and no fixup mechanism, so the promised fault-safe accessor behavior is undeliverable as specified
- ID: R4-R3-1
- Severity: High
- Target: 40 (Exception table), 15 (fault path; owner of copy fixups per 30), 30 (step 3, entry-phase transactionality, VP-30-1)
- Requirement: THPCS 35.3, 22.1; internal consistency between 30, 40, and 15
- Evidence: 40's table routes #PF to 15's fault path with the ring split applied only to the other vectors; #PF is excluded. 15's fault path performs no ring test and no fixup lookup. 30 depends on "15 (copy fixups)" but no document defines a fixup mechanism; the word fixup appears only in 30's dependency list.
- Impact: A copy_in or copy_out that touches an unmapped user page raises a ring-0 #PF inside the accessor; under the specified routing it reaches 15's user fault path, terminates the process, and contradicts 30's published error model and VP-30-1. A genuine kernel-mode fault is handled the same way, so a kernel defect silently kills a user process instead of panicking.
- Correction: Extend 40's #PF row with the ring and fixup split: ring-3 origin routes to 15's fault path; ring-0 origin inside a registered fixup region returns through the fixup to the accessor's error path, which yields KErr::Fault; ring-0 origin elsewhere is a kernel panic. Specify the fixup registration in 15 (an accessor fixup table: kernel text ranges with recovery points, installed by 30's accessors and consulted by the #PF entry before routing), and have 15's fault path state that it handles ring-3 faults only.

### R4-R3-2: The interrupt fast-path stack switch is specified twice with inconsistent mechanisms, no IDT gate declaration exists, and the applied R1-R1-16 text was dropped
- ID: R4-R3-2
- Severity: Medium
- Target: 05 (PerCpu.ist_stack, Tss), 40 (Algorithm step 1)
- Requirement: THPCS 22.1, 15.7; internal consistency; regression of an applied disposition
- Evidence: 05 labels the stack IST1 and the Tss holds IST1 to IST3; 40 step 1 specifies a software depth test switch. No document states which IDT gates carry IST selectors. Under the hardware reading, two nested gates selecting IST1 reset RSP to TSS.IST1 and clobber the outer frame; under the software reading, IST1 is a mislabel. The same-vector rule applied in revision 2 (the R1-R1-16 disposition) was deleted by the revision 3 edit and remains absent; git history confirms it existed at afd76f6.
- Impact: The interrupt entry contract cannot be implemented unambiguously; the unsafe reading corrupts the outer handler frame, and the dropped same-vector rule removes the stated protection for the masked-source case.
- Correction: Declare the gate table: external interrupt gates carry no IST selector and the stub performs the software switch onto the per-CPU interrupt stack per the depth test; NMI (vector 2) selects IST2; #DF (vector 8) selects IST3; no other gate selects an IST. Rename the stack from IST1 to the per-CPU interrupt stack. Restore the same-vector in-service and per-vector masking rule.

### R4-R3-3: 15 contradicts itself on the Device region memory type
- ID: R4-R3-3
- Severity: Low
- Target: 15 (RegionKind Device; Known Limitations)
- Requirement: internal consistency
- Evidence: The Formal Definitions declare the Device region write-combining; the Known Limitations still state uncached.
- Correction: Update the Known Limitations sentence to write-combining for the framebuffer with UC the default for any future MMIO instance, or key the memory type per Handoff record.

### R4-R3-4: HandoffId is used but never declared
- ID: R4-R3-4
- Severity: Low
- Target: 15 (RegionKind Device(HandoffId)); 00 (shared type list)
- Requirement: 00's single-owner type rule; doc standards 3.3
- Evidence: The identifier appears only in 15; 00's shared type list contains no HandoffId and no document defines its domain.
- Correction: Add HandoffId to 00's list (owner 70, monotonic per boot, indexing the Handoff records consumed at spawn) and reference it from 15.

### R4-R3-5: The pio primitive is absent from the cross-references that claim completeness
- ID: R4-R3-5
- Severity: Low
- Target: 05 (pio); 80 (privileged operation register); 00 (L0 primitive list)
- Requirement: 80 invariant 5; 00's L0 declaration
- Evidence: 05 declares pio as the only sanctioned ring-0 access class for port space; the 80 register contains no port-I/O row; 00's list omits pio from the nine names.
- Correction: Add a register row (port I/O at 0x60, 0x64, and the serial ports; module 05, 40; preconditions: platform device owned, byte-wide accesses per the controller contract) and add pio to 00's list.

### R4-R3-6: 01's v3 floor row omits AVX
- ID: R4-R3-6
- Severity: Low
- Target: 01 (mandatory hardware table, v3 baseline row)
- Requirement: THPCS 21.1; exactness of the declared floor
- Evidence: The row checks AVX2, BMI1, BMI2, F16C, FMA, LZCNT, MOVBE, and the v2 subset, but not AVX (leaf 1 ECX bit 28), which the v3 set includes; a toolchain building at v3 may emit AVX anywhere. The omission is benign only because AVX2, FMA, and F16C imply AVX per the SDM dependency rules.
- Correction: Add bit 28 to the row, or record in the row that AVX is covered by the dependency of the checked bits.

### R4-R3-7: 30 step 1 names the deleted per-CPU kernel stack
- ID: R4-R3-7
- Severity: Low
- Target: 30 (Algorithm step 1); 05 (PerCpu)
- Requirement: THPCS 22.1; internal consistency after the R3-R3-1 redesign
- Evidence: 30 step 1: loads the per-CPU kernel stack pointer from the GS base; 05 deleted the per-CPU trampoline stack and the pointer at the GS base is now PerCpu.cur_kstack, the current task's per-task stack top.
- Correction: One clause: loads PerCpu.cur_kstack (the current task's kernel stack top) from the GS base.

### R4-R3-8: 40 carries untagged ordering claims contrary to 00's rule
- ID: R4-R3-8
- Severity: Low
- Target: 40 (Algorithm step 2, invariant 4); 00 (per-profile rule)
- Requirement: 00's declared rule; THPCS 21.2
- Evidence: 40's WorkBucket publication claims are ordering claims in an L1 document with neither a claim-site tag nor a per-document statement, unlike 15, 25, 30, and 60.
- Correction: Add the one-line per-document statement to 40, identical in form to 25's.

## Reviewer R4: Security and Verification Evidence

Part 1, verification: all 9 round 3 findings VERIFIED; none NOT RESOLVED.

Part 2, new findings:

### R4-R4-1: Grant operations invert the declared global lock order; ABBA deadlock with grantee unmap
- ID: R4-R4-1
- Severity: Critical
- Target: 60 (Grant lifecycle steps 2 and 3); 15 (unmap steps 1 and 3); 20 (global lock order)
- Requirement: THPCS 16.6, 17.2; internal consistency with 20's declared order and the 05 and 15 wait contracts
- Evidence: grant_map and grant_revoke install, revalidate, and unmap region records, which requires the AS lock, while holding the grant lock: an outer class acquired while holding an inner one. The grantee-initiated unmap of a Shared region acquires the grant lock while holding the AS lock, which conforms. The two paths form an ABBA pair on the same grant object and the same grantee address space, both reachable by unprivileged syscalls. Independently, holding the grant lock across the shootdown wait contradicts the stated holding-no-other-lock wait contract.
- Impact: Each CPU spins on the other's lock indefinitely; the revoke's shootdown acknowledgements never arrive because the target CPU is spinning, so the declared 10 ms bound is exceeded without limit, and the spinning CPUs never reach a safe point, stalling every quiescence waiter on the machine.
- Correction: Conform 60 to the declared order; never acquire an AS lock while holding a grant lock. grant_map: validate the target range under the AS lock and insert the region record; then under the grant lock validate the epoch and, if live, record (target, range); if dead, remove the inserted region and return KErr::Perm. grant_revoke: under the grant lock, advance the epoch, set dead, snapshot the mappings list, release the lock; then for each snapshot entry, revalidate under the AS lock, unmap through the 15 path, and drop the references and charges after the acknowledgements. Record the acquisition discipline as a 60 invariant and extend VP-60-1 with a concurrent grantee unmap racing the revoke.

### R4-R4-2: IPv4 fragment reassembly capacity and charge owner are undeclared
- ID: R4-R4-2
- Severity: High
- Target: 52 (validation table IPv4 fragments row, receive path, Space statement); 25 (charged); 80 (memory pressure stages)
- Requirement: THPCS 9.3, 11.7; internal consistency with the 80 availability objective
- Evidence: The only declared bound is the 64 KiB maximum datagram. The concurrent partial-datagram count, the expiry timer, and the charge owner are unstated. Reassembly precedes socket enqueue, so no process charge covers it.
- Impact: A network attacker, a declared attacker capability, sends deliberate partial datagrams and accumulates kernel-held frames that no pressure stage can reclaim: they are not file-backed page cache, not charged to any process, and not socket-queued, so stages 1 and 2 cannot touch them and stage 3 kills processes that hold none of the memory, then refuses, leaving the machine exhausted.
- Correction: Declare the reassembly design in 52: a global partial-datagram table with a stated entry cap (64 concurrent partial datagrams), a stated expiry timer on the 40 timer heap after which incomplete entries drop and count, frames charged to the destination socket's owning process once the flow is resolvable and to a declared kernel account before that, and drop-and-count behavior named for both the per-entry and the table-cap overflow cases. Add reassembly overflow to the 91 failure-path obligations.

### R4-R4-3: The 30 sys_grant_ops contract still describes the raw page-table walk
- ID: R4-R4-3
- Severity: Low
- Target: 30 (Algorithm step 4); 60 (Grant lifecycle step 1)
- Requirement: internal consistency with the R3-R4-1 rule in 60
- Evidence: 30 step 4: "the kernel (60) walks the caller's page tables, requires every covered page mapped with the required perm, and retains per frame". 60 step 1: the walk reads region records under the AS lock (not raw PTEs), user kinds only.
- Impact: The 30 summary restates the pre-fix walk mechanism without the user-half, ABI-page, or user-kind restrictions; an implementer following the normative entry contract rebuilds the escalation vector that R3-R4-1 closed.
- Correction: Update 30 step 4 to reference 60's region-record walk and the domain rule, deleting the page-tables wording.

### R4-R4-4: Serial port I/O and IA32_TSC_AUX programming are absent from the privileged operation register
- ID: R4-R4-4
- Severity: Low
- Target: 80 (privileged operation register); 40 (platform drivers paragraph); 05 (pio and MsrSet)
- Requirement: THPCS 35.1, 35.2
- Evidence: The register covers the IOAPIC platform path and x2APIC MSRs but contains no row for the serial port accesses, the pio class, or the IA32_TSC_AUX MSR write, all three added in revision 4.
- Impact: THPCS 35.1 requires every privileged operation to appear in the register; invariant 5 claims the table is that artifact, and three revision 4 mechanisms are missing.
- Correction: Add a row for the port-space access class naming its two device users (PS/2 and serial, module 40 via the 05 pio abstraction) and a row for IA32_TSC_AUX programming at bring-up (module 05, 70), each with level, preconditions, and reviewer.

### R4-R4-5: 15 declares Device mappings uncached and the framebuffer write-combining
- ID: R4-R4-5
- Severity: Low
- Target: 15 (RegionKind Device comment and Known Limitations); 65 (Console)
- Requirement: internal consistency
- Evidence: The Known Limitations state Device mappings are uncached while the RegionKind comment and 65 declare write-combining; the revision 4 redefinition left the old blanket sentence in place.
- Correction: Reword the Known Limitations sentence to the per-instance rule: write-combining for the framebuffer, uncached for any future MMIO instance.

### R4-R4-6: The Init and Driver delegated-key usage scopes verify nothing in R1
- ID: R4-R4-6
- Severity: Low
- Target: 80 (DelegatedKey); 25 (ImageId); 01 (coverage row 7)
- Requirement: internal consistency; THPCS 34.8
- Evidence: An Init-scoped key can sign no image, since init requires the root or a Kernel-scoped key; a Driver-scoped key verifies nothing, since drivers are in-tree and unsigned. Two enum arms are dead, and the mapping from usage scopes to image classes is otherwise undefined.
- Correction: Either delete the Init and Driver arms for R1, or state the class mapping explicitly: Kernel-scoped keys sign KIF, Init-scoped keys sign the init image, UserImage-scoped keys sign user images, and Driver is reserved for R2. Correct the 80 rule sentence accordingly.

### R4-R4-7: Spawn behavior is undefined when the DRBG is quarantined past its reseed bound
- ID: R4-R4-7
- Severity: Low
- Target: 25 (Algorithm step 4); 40 (entropy paragraph)
- Requirement: THPCS 34.2 (declared behavior); completeness of the R3-R4-6 rule
- Evidence: 25 step 4: "if the DRBG is not yet seeded, spawn blocks until it is". The blocking clause covers only the unseeded case. When the DRBG is quarantined past its bound, the bias draw returns KErr::Busy and no document states whether spawn propagates the error or blocks awaiting recovery; recovery may never occur once RDRAND is quarantined.
- Correction: State in 25 step 4 that a KErr::Busy draw fails the spawn with that error, with blocking reserved for the pre-first-seed case only.

### R4-R4-8: HandoffId has no owner and the Handoff structure is undefined
- ID: R4-R4-8
- Severity: Low
- Target: 15 (RegionKind Device); 00 (shared identifier types); 70 (Handoff usage)
- Requirement: internal consistency with the 00 single-owner rule; THPCS 2.4
- Evidence: 00's shared-type block lists CpuId through ABI_CODE_VA with no HandoffId; 70 passes handoff: &Handoff to kmain and names its contents only in prose; no document defines the structure's fields.
- Impact: The Handoff is the ksboot-to-kernel trust-boundary artifact whose exact layout two independently built components must agree on; a mismatch between ksboot and the kernel is a boot-time correctness failure with no design record to check against.
- Correction: Declare HandoffId and the Handoff structure with its field list in 00's shared-type block or in 70's Formal Definitions with 00 referencing it, recording that ksboot is the writer and the kernel the validating consumer.

### R4-R4-9: 80 invariant 6 conflicts with the revised victim selection
- ID: R4-R4-9
- Severity: Low
- Target: 80 (Invariant 6 and memory pressure stage 3)
- Requirement: internal consistency
- Evidence: Invariant 6 permits only the charged and quota counters as selection inputs, which excludes the protected-set skip and the lifetime tie-break that the algorithm itself performs.
- Impact: An audit implemented against the invariant flags the algorithm's legitimate inputs, and the two texts disagree on what the audited property is.
- Correction: Reword invariant 6 to include the declared protected set and process lifetime among the recorded inputs, never unrecorded heuristics.

## Reviewer R5: Claims, Qualification, and Documentation

Part 1, verification: 8 of 9 round 3 findings VERIFIED; R3-R5-3 NOT RESOLVED (the Numerical column and distributions were added but the bare not-applicable cells remain without reasons). Carry-overs R1-R5-14 and R2-R5-1 NOT RESOLVED (unmirrored edges persist; the 25/60 pair still declares mutual dependence outside the register; 70's init order still carries the pre-fix groups). R2-R5-11 VERIFIED.

Part 2, new findings:

### R4-R5-1: The XSAVEOPT check reads a register bit that does not exist
- ID: R4-R5-1
- Severity: Critical (high impact, likely: the boot gate is technically unsound)
- Target: 01 (mandatory hardware feature table, XSAVE/XSAVEOPT row)
- Requirement: THPCS 21.1 and 21.3; internal consistency with 01 invariant 3
- Evidence: The row reads "leaf 1 ECX bits 26, 53". CPUID leaf 1 ECX is a 32-bit register; bit 53 does not exist in it. XSAVEOPT is reported at leaf 0xD, sub-leaf 1, EAX bit 0. The XSAVE half (bit 26) is correct. The v3 mask also omits AVX (leaf 1 ECX bit 28), which the v3 level includes.
- Impact: An implementation of the check as specified either fails to compile, performs an out-of-range shift with undefined behavior, or reads a permanently zero bit and refuses boot on every CPU with the declared message. The gate cannot establish the feature it declares, the same defect class as R3-R5-1, introduced by the row added in this revision.
- Correction: Change the row to "leaf 1 ECX bit 26 (XSAVE), bit 28 (AVX); leaf 0xD sub-leaf 1 EAX bit 0 (XSAVEOPT)".

### R4-R5-2: grant_map and grant_revoke hold the grant lock across AS-lock acquisitions, violating the declared global order and forming an AB-BA pair with unmap of a Shared region
- ID: R4-R5-2
- Severity: High
- Target: 60 (Grant lifecycle); 20 (global lock order); 15 (unmap step 1)
- Requirement: THPCS 16.6; internal consistency with 20's declared order
- Evidence: 20 declares AS before grant, which permits holding AS then grant and prohibits the reverse. 60's grant_map and grant_revoke both acquire the AS lock while holding the grant lock; 15's unmap step 1 acquires the grant lock while holding the AS lock. The two nestings are inverse.
- Impact: A target process unmapping a granted region concurrently with the granter's revoke on the same grant deadlocks. The specified sequence violates the project's own declared order, and THPCS 16.6 permits an exception only when documented and checked; no exception is recorded.
- Correction: Reorder 60's sequences to respect AS-before-grant; grant_map validates under the target AS lock, then takes the grant lock, revalidates the epoch, installs and records; grant_revoke takes the grant lock for the epoch advance and snapshot only, drops it, then performs each unmap through 15 and re-takes the grant lock per entry to remove the record. Record the chosen discipline in 20's order paragraph.

### R4-R5-3: SLICE_RULE is arithmetically degenerate
- ID: R4-R5-3
- Severity: Medium
- Target: 20 (design-parameter table, SLICE_RULE, SLICE_MAX)
- Requirement: doc standards section 1 (precision); internal consistency
- Evidence: SLICE_FLOOR times weight over 1024 is at or below SLICE_FLOOR for every weight at or below 1024, so the clamp always returns SLICE_FLOOR; SLICE_MAX is unreachable, since reaching it would require weight 5462, above the declared maximum.
- Impact: The stated rule does not do what its clamp bounds imply: slice is weight-independent as written and SLICE_MAX is dead. An implementer must guess between the formula and the evident intent.
- Correction: Either state the constant rule honestly and delete SLICE_MAX, or invert the scaling to slice = clamp(SLICE_FLOOR x 1024 / weight, SLICE_FLOOR, SLICE_MAX), which yields 750 us at weight 1024, reaches SLICE_MAX at weight 192 and below, and gives lower-weight tasks longer turns while heavier tasks keep the floor.

### R4-R5-4: 15's Device-kind statements are internally inconsistent after the HandoffId change
- ID: R4-R5-4
- Severity: Medium
- Target: 15 (RegionKind, Invariant 3, Known Limitations); 92 (VP-15-1)
- Requirement: internal consistency; doc standards section 1
- Evidence: The Formal Definitions declare write-combining while the Known Limitations state uncached. Invariant 3 states the driver holds the reference for Device, and VP-15-1 repeats it, but the R1 Device instance is a firmware MMIO range: it has no FrameId and no reference count, so the clause cannot hold for it.
- Correction: Fix the Known Limitations to the per-instance rule; amend invariant 3 and VP-15-1 to scope the frame-reference rule to the Anon, File, and Shared kinds and to state that Device mappings hold no frame and no reference.

### R4-R5-5: Four invariants annotated Construct in their documents are reclassified Audit in 92, and several Construct annotations cite no verifying row
- ID: R4-R5-5
- Severity: Medium
- Target: 25 invariant 3; 52 invariants 3 and 5; 55 invariant 2; 50 invariants 2 and 3; 60 invariants 1 and 3; 80 invariant 4; 92 (mapping table); 91 (EnfClass rule)
- Requirement: internal consistency with 91's rule and 92's own rule
- Evidence: 25 invariant 3, 52 invariants 3 and 5, and 55 invariant 2 carry Construct annotations in their own documents while 92's mapping table lists all four as reclassified Audit with the reason recorded in 92's table rather than in the owning document. 50 invariants 2 and 3, 60 invariants 1 and 3, and 80 invariant 4 use bare construction-enforced annotations without naming the verifying row.
- Impact: The enforcement-class chain disagrees for four invariants between the owning documents and the mapping table, and the pipeline check that 91 states rejects the design as written.
- Correction: Update the four owning documents' annotations to Audit with their reasons in place, and add the verifying row citations to 50 (VP-50-2), 60 (VP-60-2, VP-60-1), and 80 (VP-60-2); alternatively amend 91 and 92 to make 92's table the single naming authority.

### R4-R5-6: The floor sentence, the target matrix extensions column, and 70's feature enumeration omit the three newly added mandatory rows
- ID: R4-R5-6
- Severity: Low
- Target: 01 (floor sentence, target matrix Extensions column); 70 (step 4)
- Requirement: internal consistency with 01 invariant 3; THPCS 21.1
- Evidence: The floor sentence and the Extensions cell name only x86-64-v3 plus INVPCID, PCID, x2APIC, and invariant TSC, but the mandatory table now also requires XSAVE, XSAVEOPT, TSC-deadline mode, and RDTSCP; 70's parenthetical enumerates the same old list.
- Impact: Two summary declarations of the hardware floor inside 01 and 70's enumeration disagree with the authoritative table, the drift that 01 invariant 3 exists to prevent.
- Correction: Extend the floor sentence, update the Extensions cell, and either extend 70's parenthetical or reduce it to a bare reference to the 01 table.

### R4-R5-7: 00's L0 primitive list omits pio
- ID: R4-R5-7
- Severity: Low
- Target: 00 (L0 primitive list); 05 (Signatures)
- Requirement: internal consistency with 00's own claim; doc standards section 3.6
- Evidence: 00 lists nine names but 05 declares ten signatures; pio, the typed port-I/O abstraction for the PS/2 and serial platform devices, is missing, and 40 references it by name.
- Correction: Add pio to 00's list.

### R4-R5-8: HandoffId has no owner and Handoff is never defined as a type
- ID: R4-R5-8
- Severity: Low
- Target: 15 (RegionKind, Device(HandoffId)); 00 (shared type block); 70 (Signatures)
- Requirement: internal consistency with 00's single-owner rule; doc standards section 3.3
- Evidence: HandoffId appears in no type block; 70's boundary signatures use handoff: &Handoff while 70's Formal Definitions define only BootPhase, BootRecord, and KsbootConfig.
- Correction: Add HandoffId and Handoff to 00's shared type block with owner 70, with Handoff containing the memory map, ACPI digests, framebuffer record, and boot config fields, or define both in 70's Formal Definitions and reference them from 15.

### R4-R5-9: 30's grant_ops handler contract describes a page-table walk that 60 replaced with a region-record walk
- ID: R4-R5-9
- Severity: Medium
- Target: 30 (Algorithm step 4); 60 (Grant lifecycle step 1); 92 (VP-60-3)
- Requirement: internal consistency; THPCS 34.3
- Evidence: 30 step 4 states the kernel walks the caller's page tables, while 60's revision 4 grant_create reads region records under the AS lock, and VP-60-3 verifies the region-record rule.
- Impact: The two documents specify different verification mechanisms for the same security-relevant operation; an implementer following 30 performs a PTE walk, which would admit grants over device and supervisor mappings, violating the VP-60-3 property.
- Correction: Update 30 step 4 to the region-record walk, matching 60 and VP-60-3.

## Dispositions (spec owner)

| Finding | Disposition | Applied in revision 5 |
|---|---|---|
| R3-R1-3 | AppliedRedesign | 25, 60, 70: 25-to-60 edge removed; integration lists regenerated with the mirror verified; init order now 05, 10, {20,40}, 25, {15,55,50,60} as one service group, 52, 30, 65 |
| R3-R5-3 | Applied | 90: every bare not-applicable cell now carries its reason |
| R1-R5-14 | Applied | all documents: Integration Points regenerated; mirror verified pairwise (joint with R3-R1-3) |
| R2-R5-1 | AppliedRedesign | 00, 25, 60, 70: the service-group register entry now matches the declared edges; 25 and 60 no longer list each other; handle resolution at the 30 composition point |
| R4-R1-1 | AppliedRedesign | 20, 40, 05: consumption gated on interrupted task context with preempt_count zero; nested ISR never consumes; preempt_count nonzero defers to the next safe point |
| R4-R1-2 | AppliedRedesign | 20, 60, 15, 92: single nesting direction adopted (order domain, heap, rq, grant, AS, bucket); revoke snapshots then drops the grant lock; 15's unmap removes grant entries after dropping the AS lock; the revoke-internal unmap skips list removal; VP-60-1 domain extended (joint with R4-R2-1, R4-R4-1, R4-R5-2) |
| R4-R1-3 | Applied | 20: prorated denial threshold (RT_LIMIT 948 ms, deny when sum >= RT_LIMIT x L/1000); arithmetic recorded; scheduler suite gains a phase-swept RT saturation case |
| R4-R1-4 | AppliedRedesign | 52: send path rewritten to the flow-CPU kworker deferral; PC-52-2 noted |
| R4-R1-5 | Applied | 60: wake collects under the bucket lock, wakes after dropping; the only-lock claim restricted to wait_compare |
| R4-R1-6 | Applied | 20: evaluation points at every rq state change; tickless exit when runnable exceeds one |
| R4-R1-7 | Applied | 20, 92: ve as signed i64; rebase in signed arithmetic; VP-20-1 domain updated |
| R4-R1-8 | Applied | 20: min-ve justification reworded |
| R4-R1-9 | AppliedRedesign | 20: SLICE_RULE inverted to the weight-inverted form (SLICE_FLOOR x 1024 / weight, floor to SLICE_MAX) |
| R4-R1-10 | Applied | 20: park sequence specified (heap lock first, then rq) |
| R4-R2-1 | AppliedRedesign | joint R4-R1-2 |
| R4-R2-2 | AppliedRedesign | 10, 15, 55: caller-side routing; Region.head and the cache entry carry the head FrameId; head_of deleted from FrameMeta; invariant 6 restated as a caller obligation |
| R4-R2-3 | Applied | 60, 15: partial unmap splits the recorded entry; the remnant is its own entry |
| R4-R2-4 | AppliedRedesign | 55, 20, 91: per-volume page-cache lock inside domain; fill as lock-scoped phases with checked insert; vm-fault fuzz extended |
| R4-R2-5 | AppliedRedesign | 55: writeback as a transaction (stage, FUA, root flip); fsync forces data then flip; the fsync sentence restored |
| R4-R2-6 | Applied | 15, 92: identity check at step 4; VP-15-2 extended with fault-versus-remap |
| R4-R2-7 | Applied | 70, 10, 15: framebuffer range marked Boot, never released, never allocatable; invariant 3's Device clause restated |
| R4-R2-8 | Applied | 15: Known Limitations reworded to the per-instance memory-type rule |
| R4-R2-9 | Applied | 65, 25: fb typed as the mapped VRange; serial and key-event queues as PlatformDev objects with defined rights |
| R4-R2-10 | Applied | 00, 70: HandoffId added (owner 70); Handoff struct defined in 70 with the field list |
| R4-R2-11 | Applied | 15, 30: huge valid only for Anon; sys_map rejects huge for File, Shared, Device |
| R4-R3-1 | AppliedRedesign | 40, 15, 30: #PF ring and fixup split; the accessor fixup table registered in 15; 15 handles ring-3 faults only |
| R4-R3-2 | AppliedRedesign | 05, 40: gate table declared (external gates no IST; NMI IST2; #DF IST3); stack renamed the per-CPU interrupt stack; same-vector rule restored |
| R4-R3-3 | Applied | 15: Known Limitations per-instance memory type |
| R4-R3-4 | Applied | 00, 70: HandoffId declared (joint R4-R2-10) |
| R4-R3-5 | Applied | 80, 00: port-I/O register row; pio added to 00's list |
| R4-R3-6 | Applied | 01: AVX bit 28 added with the dependency note |
| R4-R3-7 | Applied | 30: cur_kstack wording |
| R4-R3-8 | Applied | 40: per-document profile statement added |
| R4-R4-1 | AppliedRedesign | joint R4-R1-2 |
| R4-R4-2 | AppliedRedesign | 52, 25, 91: reassembly design (64-entry table, expiry timer, charge owner, drop-and-count); failure-path obligations extended |
| R4-R4-3 | Applied | 30: step 4 updated to the region-record walk |
| R4-R4-4 | Applied | 80: register rows 30 and 31 (port I/O class, IA32_TSC_AUX) |
| R4-R4-5 | Applied | 15: per-instance memory type (joint R4-R2-8) |
| R4-R4-6 | Applied | 80: class mapping stated (Kernel signs KIF, Init signs init, UserImage signs user images, Driver reserved R2); rule sentence corrected |
| R4-R4-7 | Applied | 25: KErr::Busy draw fails the spawn; blocking reserved for the pre-first-seed case |
| R4-R4-8 | Applied | 00, 70: Handoff defined (joint R4-R2-10) |
| R4-R4-9 | Applied | 80: invariant 6 reworded to include the protected set and lifetime |
| R4-R5-1 | AppliedRedesign | 01: XSAVEOPT moved to leaf 0xD sub-leaf 1 EAX bit 0; AVX bit 28 added |
| R4-R5-2 | AppliedRedesign | joint R4-R1-2 |
| R4-R5-3 | AppliedRedesign | 20: the weight-inverted SLICE_RULE (joint R4-R1-9) |
| R4-R5-4 | Applied | 15, 92: invariant 3 and VP-15-1 scoped to Anon, File, Shared; Device holds no frame |
| R4-R5-5 | Applied | 25, 52, 55, 50, 60, 80: owning-document annotations aligned to the mapping table; row citations added |
| R4-R5-6 | Applied | 01, 70: floor sentence and parenthetical extended to all mandatory rows |
| R4-R5-7 | Applied | 00: pio added |
| R4-R5-8 | Applied | 00, 70: Handoff defined (joint R4-R2-10) |
| R4-R5-9 | Applied | 30: step 4 to the region-record walk (joint R4-R4-3) |

Round 4 outcome: Continue. Revision 5 follows.
