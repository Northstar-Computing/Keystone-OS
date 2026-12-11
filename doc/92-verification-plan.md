# Verification Plan

**Abstract**
This plan owns the CEP-SMT-01 obligation rows with their predicates, domains, and bounds, the THPCS Part VIII layer assignments, and the TTH dependency register. Inputs are the verification obligations cited by component documents. Outputs are executed searches with recorded classifications and evidence classes for the qualification gate.

**Formal Definitions**
```text
VRow        = struct {            // one row per obligation, CEP-SMT-01 steps 1 to 4
    id:        String,            // VP-<component>-<n>
    target:    String,            // function and revision
    profile:   String,            // CEP-SMT-01 profile
    predicate: String,            // the property as a predicate over inputs and state
    domain:    String,            // explicit input constraints, justified by invariants
    bounds:    String,            // steps, path conditions, loop iterations, time, memory
    encoding:  String,            // solver and translation
    evidence:  EvidenceClass,     // target class; bounded UNSAT never promoted to E4
}
```

**Algorithm**
Execution per row follows CEP-SMT-01 section 3: select the target, define the property, constrain the domain, set the budget, prune without removing violating paths, encode, solve, minimize counterexamples, produce the report with the exact query, solver version, and result classification. Solver roles: cvc5 is primary; Z3 is the independent secondary for differential checking; agreement is evidence, never an independent proof. Carcara checks Alethe certificates from the supported workflow; unchecked certificates are not accepted as checked proofs. Cost: bounded per row by the stated budget.

Obligation rows (R1-R4-15, R1-R2-19):

| ID | Target | Profile | Predicate | Domain | Bounds |
|---|---|---|---|---|---|
| VP-10-1 | 10 alloc | TRANSACTIONALITY | result Err => state_after == state_before (counters, lists, magazines, hints) | frame_count > 0; scan domains valid; capacity sufficient | 50 steps, 50 paths, 10 loops, 30 s, 512 MiB |
| VP-10-2 | 10 alloc/free/retain | OWNERSHIP | no duplicate allocation; no double free; no free of unallocated; no overlap of contiguous reservations | states per the 10 transition table; preemption points declared | 80 steps, 80 paths, 10 loops, 30 s |
| VP-10-3 | 10 accounting | ACCOUNTING | total == free lists + magazines + owned at quiescence | quiescence per 10 (domain lock held or all domain CPUs at a safe point) | 60 steps, 60 paths, 10 loops, 30 s |
| VP-10-4 | 10 buddy | BOUNDS, ARITHMETIC | every computed buddy is in-domain before coalesce or split; XOR and shift arithmetic exact | spans 4 MiB aligned; edge pools excluded from coalescing | 60 steps, 60 paths, 10 loops, 30 s |
| VP-15-1 | 15 ownership | OWNERSHIP | every present PTE has a held reference: mapping for Anon and File, grant object for Shared, driver for Device | region kinds per 15; refc transitions per 10 | 80 steps, 80 paths, 10 loops, 30 s |
| VP-15-2 | 15 fault CAS | CONTROL_FLOW | the winning CAS is the linearization point; the loser frees its copy and skips the reference drop; no double install | two CPUs, one AS, one vaddr | 60 steps, 60 paths, 10 loops, 30 s |
| VP-25-1 | 25 spawn | TRANSACTIONALITY | validation failure before the first mapping => no state mutated (rollback-free path) | KEF fields in range; signature fail or digest fail injected | 50 steps, 50 paths, 10 loops, 30 s |
| VP-30-1 | 30 entry phase | TRANSACTIONALITY | validation fault => no kernel state mutated; annotated handlers verified before conformant | six args in registers; over-six rejected | 50 steps, 50 paths, 10 loops, 30 s |
| VP-50-1 | 50 ring validation | BOUNDS | a user-published index violating monotonicity or capacity returns KErr::Invalid; masked at use; no stale slot processed as an SQE | indices in u32; capacity 256..4096 | 60 steps, 60 paths, 10 loops, 30 s |
| VP-55-1 | 55 extent insert | OWNERSHIP | no overlapping extents for the same logical range | extents within device geometry; depth cap 4 | 60 steps, 60 paths, 10 loops, 30 s |
| VP-05-2 | 05 BatchDesc | OWNERSHIP | a batch is alive until ack reaches zero; never reused while pending | one initiator, k targets, k <= 64 | 50 steps, 50 paths, 10 loops, 30 s |
| VP-05-3 | 05 context switch | OWNERSHIP | the ctx-save publication happens-before every later reader | one outgoing, one incoming, one remote waker | 50 steps, 50 paths, 10 loops, 30 s |

THPCS Part VIII layer assignments:
- Parsing, type checking, TOBA, TMA: at compile time by the Tether toolchain (rows carry the translation revision).
- TAIE abstract interpretation: applied to the unsafe blocks in 05, 15 (CAS path), 50 (ring validation), with conservative approximations recorded per 31.5.
- SMT (cvc5 primary, Z3 differential, Carcara on Alethe certificates): the rows above.
- Lean 4: planned for the augmented-rbtree eligibility invariant in 20; not started; recorded as Unknown.
- TTP packaging: per THPCS 33.1 for every row that reaches E1 or above.

TTH dependency register (begun, R1-R4-15): TTH-001 through TTH-021 are referenced by THPCS but not separately versioned; the binding in force is: the Tether language rules as implemented by the pinned toolchain, tether-compiler commit 38641c00825f3eca484f920729c60fb377e63cc9d61602114cc2398c723137c6 (2026-12-07), with `tether standard.md` v2.0.0 as the governing engineering standard. The absence of separately versioned TTH specifications is recorded as an unresolved compliance item per the THPCS specification-dependency clause; it is not replaced by an undocumented assumption.

Instrumented toolchain support (R2-R5-7): the pinned revision's support for the Instrumented mode of the 91 build matrix is recorded here as Unknown; if absent, the Instrumented mode falls back to the Correctness mode with the sanitizer set empty, the fallback is recorded in the build manifest, and the 91 invariant 4 rule applies.

Supply-chain register (R2-R4-4), the dependency inventory for THPCS 47.1 and the 01 release mapping:

| Dependency | Role | Pin |
|---|---|---|
| Tether compiler | builds kernel, ksboot, user images | 38641c00825f3eca484f920729c60fb377e63cc9d61602114cc2398c723137c6 (2026-12-07) |
| LLVM (via the Tether compiler) | code generation | the revision shipped in the pinned compiler; recorded in the build manifest |
| cvc5 | primary SMT solver | pinned at first execution; recorded per VRow report |
| Z3 | secondary solver | pinned at first execution; recorded per VRow report |
| Lean 4 | planned proofs (20 eligibility) | pinned when started; Unknown now |
| Carcara | Alethe certificate checking | pinned at first execution |
| UEFI certificate authority | signs ksboot (shim model) | the CA recorded in the platform db at install; its fingerprint is written to the boot record |
| UEFI 2.5+ firmware interfaces | boot services, GOP, memory map | the interfaces of the platform, consumed via the 70 Handoff |
| Dual-target benchmark corpus | BR-1 comparability | the corpus repository and revision recorded at first capture |

Construct-class mapping table (R2-R4-7, R2-R5-6): every Construct-annotated invariant names its verifying row here; invariants without a row are reclassified Audit with a reason in their own document:

| Construct invariant | Verifying row |
|---|---|
| 05 inv 2 (BatchDesc lifetime) | VP-05-2 |
| 05 inv 3 (ctx-save publication) | VP-05-3 |
| 05 inv 5 (KERNEL_GS_BASE invariant) | VP-05-4 |
| 05 inv 6 (flush_pending handshake) | VP-15-3 |
| 10 inv 2 (no double free, no overlap) | VP-10-2 |
| 10 inv 6 sub-frame rule | VP-10-5 |
| 15 inv 3 (ownership per kind) | VP-15-1 |
| 15 inv 4 (CAS install and revalidation) | VP-15-2 |
| 15 inv 6 (AS.cpus superset) | VP-15-3 |
| 20 inv 1 (single runqueue, idle excluded) | VP-20-1 |
| 20 inv 4 (slice guarantee) | VP-20-2 |
| 20 inv 7 (on_cpu publication) | VP-05-3 |
| 25 inv 1 (generation monotonic, retirement) | VP-25-2 |
| 25 inv 3 (boot authority inventory) | reclassified Audit: recorded in the first log records at boot |
| 25 inv 5 (refcount drain) | VP-25-3 |
| 40 inv 2 (deadline never later) | VP-40-1 |
| 40 inv 4 (bucket release store) | VP-40-2 |
| 40 inv 5 (single fire, deferred callback) | VP-40-1 |
| 50 inv 2 (slot reuse after head publication) | VP-50-2 |
| 50 inv 3 (descriptor ownership at completion) | VP-50-2 |
| 52 inv 3 (pins until acknowledgement) | reclassified Audit: checked by the loop inventory at implementation |
| 52 inv 5 (flow-CPU serialization) | reclassified Audit: checked by the Tether source audit |
| 55 inv 2 (root flip atomicity) | reclassified Audit: verified by the 92 storage-ordering review at implementation |
| 60 inv 1 (waiter state machine) | VP-60-2 |
| 60 inv 3 (grant revoke order) | VP-60-1 |
| 65 inv 3 (log destination handle) | VP-65-1 |
| 80 inv 4 (stale-grant rejection) | VP-60-2 |

New rows added for the mapping (bounds follow the VP-10 and VP-15 pattern): VP-05-4 (KERNEL_GS_BASE), VP-10-5 (sub-frame ownership), VP-20-1 (migration atomicity and idle exclusion), VP-20-2 (slice guarantee under the pick rule), VP-25-3 (refcount drain), VP-40-1 extension (single fire and deadline ordering), VP-40-2 (bucket ordering), VP-50-2 (slot reuse and descriptor ownership), VP-60-1 (grant revoke order: mapping removal precedes the reference drop), VP-60-2 (waiter state machine and stale-grant rejection), VP-65-1 (log handle never granted). VP-15-2's domain is extended to fault-versus-unmap and fault-versus-revoke (R2-R2-2); VP-10-2's domain is extended with the retain-versus-free interleaving (R2-R2-1).

Evidence classes: every row targets E1 at design close; E2 before the R1 milestone gate; promotion to E3 or E4 requires the recorded assumptions; bounded UNSAT is never promoted to E4 (CEP-SMT-01 section 9).

**Invariants**
1. Every obligation cited by a component document has a row here (enforcement: panic; the documentation pipeline checks the citation set).
2. Result classifications stay distinct; UNKNOWN, TIMEOUT, BOUND_EXCEEDED, and TRANSLATION_FAILURE are never reported as successful verification (enforcement: error at the gate).
3. A bounded UNSAT result is never promoted to E4 (enforcement: error).
4. The dependency register maps every referenced TTH identifier to an exact revision or records the item unresolved (enforcement: audit).

**Integration Points**
Depends on: CEP-SMT-01, THPCS Part VIII, the component documents holding the obligations, 91 (fuzz targets complement the rows).
Depended on by: the qualification gate (evidence classes), 01 (release evidence), 90 (candidate matrix SMT-CANDIDATE support).
Signatures at the boundary: none (plan document; the rows are the boundary).

**Known Limitations**
No row has been executed; every row targets E1. Lean work has not started; the 20 eligibility invariant remains Tested, not Proved, until it does. Carcara runs on certificates from the cvc5 and Z3 workflow only; other provers are out of scope. The TTH specification set is unresolved as recorded above and revisited when the tether-compiler pins a language version.
