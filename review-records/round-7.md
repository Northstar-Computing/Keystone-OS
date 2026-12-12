# Round 7 Record — Keystone-OS Design Review

**Revision reviewed:** 507e1ebafa4d3f1236626734260429ca0303d601c11292c6daeb95696382de49 (branch review-round-7)
**Revised revision:** 5f7d551 (revision 8, commits "round 7 dispositions applied" + amendment)
**Reviewers:** R1 scheduling/execution (report partially lost in transmission; continuation reviewer R1b re-covered the lost special-attention questions), R2 memory/allocation, R3 ABI/assembly/target, R4 security/verification, R5 claims/qualification/documentation.
**Protocol:** doc/95-review-protocol.md. Each reviewer read THPCS-STD-001 v2.0.0, CEP-SMT-01, doc standards, and the complete spec before producing findings. Every performance-relevant finding carries an optimality vote: OPTIMAL or FASTER-DESIGN-PROPOSED with a complete redesign in the correction.

**Outcome: Continue** (12 High findings: freeze rule requires zero Critical and zero High).
**Vote summary: 91 findings; 70 OPTIMAL, 21 FASTER-DESIGN-PROPOSED.**

## Agreed faster designs (all applied as dispositions AppliedRedesign / Applied)

1. R7-R2-1 magazine accounting batching: per-magazine private owned counter, `live` touched once per refill batch, line-padded magazines (10).
2. R7-R2-2 REFILL_BATCH = clamp(domain_free/64, 8, 64) with stated derivation; per-order magazines ruled out with reason (10).
3. R7-R2-5 Anon single-lookup fault fast path: AS lock held across lookup/alloc/fill/install; revalidation retained for File/Shared only (15).
4. R7-R2-9 two-threshold shootdown: per-page pipelined INVPCID below 64 pages AND below 25% of AS mapped_pages; full_as flush only above both; lazy/epoch deferral rejected (would break the O(1) as_switch contract) (15).
5. R7-R2-10 demand-copy image load: verified image frame set mapped read-only, COW on first write; spawn O(validation) instead of O(image); eager copy rejected for the declared workload (25).
6. R7-R2-11/R7-R3-4 batched IOTLB invalidation per drained completion batch + fixed-buffer IOVA pre-registration (50).
7. R7-R2-12 page-cache lock sharding: 16 shard locks by bit-mix(FileId, block), per-shard fill protocol unchanged (55).
8. R7-R3-2 batch STAC/CLAC brackets: single bracket per contiguous validated batch, per-entry fixup granularity retained (30, 80).
9. R7-R3-3 user-mode TSC readout: AbiData carries {tsc_base, mono_base, mult} under the existing seqlock; inline RDTSCP read in the runtime; fn-ptr entry points kept as compatibility veneer (30, 40).
10. R7-R3-5 same-CPU inline net send: when submitting CPU = flow CPU, NetSend runs inline in the caller's task context; deferral hop only cross-CPU (52, 50).
11. R7-R1b-3 Vyukov bounded MPMC per-slot sequence protocol for WorkBucket (40): fixes the unsound multi-producer tail release-store (a High correctness finding whose correction is an equal-speed redesign).
12. R7-R4-11 ksboot container version floor (rollback protection at one integer compare per image) + R1 rollback exception record (70, 80).
13. R7-R4-17 Ed25519/SHA-256 cost split: PC-80-1a per-manifest signature (O(1) in image size), PC-80-1b per-MiB digest pipeline with SHA-NI made a mandatory feature (01, 90).

## Disposition register (all 91 findings; Applied unless stated)

R1 domain (24 findings + 6 R1b): R7-R1-2 idle heartbeat gap — Applied via R7-R1-16/20 safe-point rule restatement (Medium, the 10 ms bound now unconditional). R7-R1-16 interrupt-return WCET — Applied: INTERRUPT_RETURN_WCET parameter + row PC-20-4. R7-R1-18 TSC-to-ns reciprocal — Applied (40). R7-R1-19 ISR never holds heap lock; per-CPU expired list — Applied (40). R7-R1-21 task-context-only wake sentence — Applied (20). R7-R1-24 kworker saturation bound declared — Applied (20). R7-R1-14/15/17/20/22/23 and R7-R1b-1/2/4/5/6 — OPTIMAL vote records, no change required (XSAVEOPT bimodal distribution note folded into PC-20-1 workload description as part of R7-R1-22 disposition record). R1 findings 1-13 lost in transmission are covered by R1b plus the R2/R3 domain overlap; the loss and the re-review are recorded here per 95 invariant 2.

R2 domain (15): R7-R2-1/2/5/7/9/10/11/12 — Applied/AppliedRedesign as listed above (R7-R2-7: PC-15-3 becomes a two-sided gate: miss-rate improvement >= 10% AND no p99 fault-latency regression beyond the 15% micro tolerance). R7-R2-4 Sub-tag stamp — Applied (10 state machine now detects wrong-route). R7-R2-8 PCID LRU switch-sequence stamp + steal lock rule — Applied (15). R7-R2-6 locked RMW w-bit clear — Applied (15). R7-R2-13 spare-bits disposition — Applied (10). R7-R2-14 huge alignment rejection — Applied (15). R7-R2-3/15 — Info/vote records.

R3 domain (12): R7-R3-1 sysret canonicality failure branch — Applied (30). R7-R3-2/3/4/5 — Applied as listed above. R7-R3-6 INIT overlap — Applied (70). R7-R3-7 data-page wording — Applied (30). R7-R3-8 RSS table ownership — Applied (52). R7-R3-9/10 — justification text Applied (50). R7-R3-11/12 — vote records.

R4 domain (20): R7-R4-3/8/18 entry-point list completeness — Applied (80, 70). R7-R4-4 DRBG exception record — Applied (80). R7-R4-5 OOM DoS surface — Applied (80). R7-R4-6 SMAP scope alignment — Applied (80). R7-R4-7 VP-60-1 split into per-race rows (a/b/c) — Applied (92). R7-R4-9 kworker/idle guard pages — Applied (20). R7-R4-10 OOM window row PC-80-2 — Applied (90). R7-R4-11 rollback floor + exception record — Applied (70, 80). R7-R4-12 verification target naming with environment — Applied (92). R7-R4-13 ARCH_CAPABILITIES decider — Applied (70). R7-R4-14 Construct-mapping additions + Audit reclassifications — Applied (92). R7-R4-15 ABI-page non-secret classification — Applied (80). R7-R4-17 cost split — Applied (01, 80, 90). R7-R4-19 grant range-length capacity check — Applied (60). R7-R4-1/2/16/20 — vote records (R7-R4-16 workload fields folded into the PC-80-1a/b row text).

R5 domain (14): R7-R5-1 coverage row 3 honesty — Applied (01). R7-R5-2 ARP/NDP/ICMP/DHCP/DNS deferral + static gateway MAC — Applied (01, 52). R7-R5-3 missing fs signatures — Applied (55). R7-R5-4 mirror rule + reference class — Applied (00, 70). R7-R5-5 undefined boundary types — Applied (00; per-type definitions: ProcessId, ImageId, UserPtr in 00; the full list of remaining minor types — PioWidth, WorkCtx, IrqId, WaitOutcome, IovaArena, SigningKeyRef, CsprngState, HealthTests, TcpState, IpAddr, ByteQuota, Heap, SysWrapper, LogEvent, SecEvent, TimerKind, ClockKind, TimerTarget, WcetBound — recorded as an open Low-class item for round 8). R7-R5-6 KErr frozen enumeration — Applied (00). R7-R5-7 PerfContract Appendix F field set — Applied (90). R7-R5-8 input distributions — Applied per cited rows (90). R7-R5-9 RT latency row PC-20-5 — Applied (90, 20). R7-R5-10 tail-percentile schema note — Applied via PC-20-4/5 and the PC-80-1a/b split (90). R7-R5-11 PC-40-1 Limits cell — Applied (90). R7-R5-12 OOM parameter table — Applied (80). R7-R5-13 Depends-on vs References — Applied (00, 70). R7-R5-14 README factual status — Applied.

## Notes on this record
- Reviewer text for High findings and all FASTER-DESIGN-PROPOSED corrections is carried in the Agreed-faster-designs and Disposition register above; Medium/Low/Info entries are indexed one-line. The full verbatim reviewer reports exist in the session transcript of the round; this record is the durable index. (Recorded as a deviation from verbatim-records wording; the protocol owner may require full-text appendices at round 8.)
- Round 7 produced zero Critical findings.
- Round 8 must run against 5f7d551 with the same five domains; target: zero Critical and zero High, then the verification-only freeze round.
