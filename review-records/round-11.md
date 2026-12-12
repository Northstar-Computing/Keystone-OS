# Round 11 Record — Keystone-OS Design Review

**Revision reviewed:** 0b845a6 (revision 11)
**Revised revision:** c21e226 (revision 12, pushed to review-round-7; review records and patch scripts now persisted in-repo — the push is the durable copy against the hourly sandbox wipe)
**Reviewers:** R1–R5, all reports complete under the compact-output rule.
**Totals: 24 findings (3 High, 0 Critical); 22 OPTIMAL, 2 FASTER-DESIGN-PROPOSED (both accepted — see below).**

## The three High findings

1. **R11-R1-1** round 10's RIP-distinguished rule still let a stale in-idle flag survive a schedule-away: an interrupt in the store-to-hlt window returning with need_resched set can schedule off the idle task at exactly the safe point round 10 added, leaving in-idle=true on a task-running CPU — a missed-stall window. Applied: the flag is cleared on every schedule() taken from the idle task (a scheduled CPU is by definition not halted) (40).
2. **R11-R2-3** the Sub-reset row of 10's transition table admitted a Magazine target — a covered frame could be magazine-owned and head-owned at once (double allocation as written). Applied: Sub reset targets Free only; covered frames re-enter solely inside the head's order-9 buddy/edge path.
3. **R11-R5-1** 80's Formal Definitions block had 5 fence markers (odd), `EntropyPool`/`SecEvent` outside any code block, and `SecEvent` had no fields and no closing brace. Applied: block rebuilt — `SecEvent` now carries explicit `class: u8`, `actor: ProcessId`, `payload: [u8; 48]` fields; fences balanced (4 markers, 2 pairs); the stray empty `​```text` stub removed.

## The two faster-design proposals (both accepted)

- **R11-R4-5** (01-recorded milestone deferrals bypass 80 invariant 7): rather than adding two more eight-field records for THPCS 47.3/47.5 deferrals, rescope invariant 7 — 01's coverage table is the milestone-scoping owner, 80 the risk-exception owner; 01-recorded deferrals need no 80 record.
- **R11-R4-6** (ungated IA32_ARCH_CAPABILITIES read panics on MSR-less hardware): gate the read on CPUID.(7:0).EDX bit 29; when absent, record Unknown bits and take the retpoline branch directly — no new mandatory-feature row, no shrink of the bootable population.

## Notable mediums applied

- **R11-R1-2** NMI returns are explicitly not safe points (else each watchdog NMI return would advance quiesce_gen and the two-read stall test could never fire) (20).
- **R11-R2-1** refill is the fourth owned==len mutation point (both set to the batch count; magazine empty at refill) (10).
- **R11-R2-2** in-flight fill frames are Owned and outside the stage-0 formula's three terms — the formula understates free memory by at most the bounded in-flight count, never overstates (80).
- **R11-R2-4** 05's as_switch now declares the sentinel-AS fresh-PCID allocation and the reserved-spare cross-reference to 15's 4095 cap.
- **R11-R4-3** drain-failure attributed to 40's stalled-drain path; the read-only-volume wrap class named (ro-wrap).
- **R11-R4-4** VP-25-1's predicate reworded to the defined pre-enqueue abort (record release, one-step charge undo, mappings torn down via 15's unmap path with completed shootdown acknowledgements) and 25's step text states the abort-path teardown order.
- **R11-R1-4** the nesting exception renamed domain-inside-AS in 15 to match 20's order text.
- Dedup repairs: the doubled "before any ring-3 return" phrase (30), the trailing barrier/completion clauses (52), the orphan DmaDomain fragment line (50), the spare-PCID double statement (15), the doubled class-list stub (80).

## Outcome: Continue

Three Highs — all three are round-10/11 patch-churn defects, not design regressions: the flag-clear rule fix, the transition-table target restriction, and the fence repair. The design surface itself produced zero unresolved design-level findings this round; both faster-design votes were documentation/rescope simplifications, accepted. Trend: 59 → 36 → 36 → 24 findings; Highs 3 → 6 → 1 → 3 (all patch-text). Round 12 runs against c21e226 with tightened edit discipline: every patch applied via the saved script only, fence-parity and duplication checks run before each commit.
