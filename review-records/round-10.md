# Round 10 Record — Keystone-OS Design Review

**Revision reviewed:** f63fb43 (revision 10)
**Revised revision:** 0b845a6 (revision 11, pushed to review-round-7)
**Reviewers:** R1–R5, all reports complete under the compact-output rule.
**Totals: 36 findings (1 High, 0 Critical); all 36 votes OPTIMAL, zero FASTER-DESIGN-PROPOSED.**

## The one High finding

**R10-R1-1** the round-9 idle-flag rule cleared the flag on every interrupt return, so an interrupt landing between the flag store and the hlt would leave a halted CPU flag-clear — two watchdog NMIs then falsely removed a healthy idle CPU. Applied: RIP-distinguished clear rule — the return path clears the flag only when the interrupted RIP is past the hlt; a pre-hlt interrupt leaves it set (the iret-to-hlt path is bounded straight-line code with no safe point) (40).

## Notable mediums applied

- **R10-R3-4** (security-relevant): round 9's mitigation gate named the wrong bits — ARCH_CAP bit 8 is TAA_NO, and CPUID.(7:0).EDX bit 29 is only the MSR-presence bit, not mitigation presence; the "or" would have selected no-thunking on any CPU with the MSR. Corrected: gate = RDCL_NO (bit 0) AND IBRS_ALL (bit 1), EDX 29 as read precondition only (70).
- **R10-R3-1/2 + R10-R5-3**: watchdog detection is the second consecutive no-advance read (2 x 30 ms = 60 ms worst case), and the restart bound must cite the 1024 ms kworker drain bound — total 1084 ms, factor ~4 below the 4.29 s product bound (the "three orders" claim corrected; WATCHDOG_PERIOD added to 40's table).
- **R10-R4-1**: SecEvent's closed-set claim was false in both directions — added the missing classes (task-termination, service-failure, drain-failure) and enumerated every LogRing writer by document.
- **R10-R4-2/R10-R4-3**: the AC-window exception record was duplicated and field-incomplete; CFI/ASI deferrals named field labels without values — all three now full eight-field THPCS 52.3 records in the exception table.
- **R10-R1-3/R10-R5-4 + R10-R5-5**: the AS-into-domain nesting exception and the 55 transaction lock are now recorded in 20's global-order text (the dangling "recorded in 20" citations resolved).
- **R10-R2-4**: live-AS cap corrected to 4095 with the spare PCID reserved; sizing note updated.
- **R10-R4-6**: 30's handler section now declares the sys_clock_ops entry-validation contract (owner 40, caller-visible check in 30).
- **R10-R1-4**: integer scaling for the fractional Smt balance threshold (delta*8 >= remote).
- **R10-R5-6**: 01's coverage domain stated as sections 1–41 (section 0 and glossary excluded by rule).
- **R10-R2-1**: in-flight fill frames count as free only at quiescence in the OOM stage-0 formula.
- **R10-R2-6**: drain decrements owned with len (identity at all three mutation points).
- **R10-R4-4**: VP-25-1 extended with the post-mapping quota-abort rollback.
- **R10-R4-5**: 60 now cites its own VP-60-0 row, not VP-25-1.
- Dedup/punctuation repairs: the intra-line doubled set_param sentence (20), the doubled charge-transfer sentence (25), the AC-window block (80), the trailing flow-CPU sentence (52), the stray "., " on all twelve Depended-on-by lines.

## Outcome: Continue

One High (a round-9 patch defect in the idle-flag rule, caught and fixed) means the freeze rule is not yet met. The trend is converging: 59 → 36 → 36 findings, Highs 3 → 6 → 1, and rounds 9–10 produced zero faster-design votes — the round-7 performance designs are stable. Round 11 runs against 0b845a6.
