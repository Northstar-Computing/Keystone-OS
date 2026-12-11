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
