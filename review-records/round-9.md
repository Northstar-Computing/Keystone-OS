# Round 9 Record — Keystone-OS Design Review

**Revision reviewed:** 6b0a9e7 (revision 9)
**Revised revision:** f63fb43 (revision 10, pushed to review-round-7)
**Reviewers:** R1 scheduling/execution, R2 memory/allocation, R3 ABI/assembly/target, R4 security/verification, R5 claims/qualification/documentation — all five reports arrived complete under the compact-output rule.
**Totals: 36 findings (6 High, 0 Critical); all 36 votes OPTIMAL, zero FASTER-DESIGN-PROPOSED.** The round-7 faster designs have now survived two adversarial re-audits unchanged.

## The six High findings and dispositions

1. **R9-R1-1** vtime domain claim arithmetically false (12.6-year true horizon at rate 1024/88, not 292 years) — Applied: corrected horizon plus a recorded 10-year-per-boot uptime obligation (20).
2. **R9-R1-2** the round-8 wake clamp fired only on cross-runqueue rebase, so same-rq wakes still carried unbounded sleep credit — Applied: clamp at every wake enqueue, same or different runqueue (20).
3. **R9-R1-3** the load-balance pull formula underflowed u64 when local > remote — Applied: gate on remote > local, signed i128 delta, division-free form restated (20).
4. **R9-R3-1** the inline clock readout's unsigned delta underflows for a reader CPU behind the housekeeping publication by up to SKEW_TOLERANCE — Applied: signed delta clamped at zero (30).
5. **R9-R3-2** readout aging under a housekeeping stall had no restart bound — Applied: declared 130 ms total bound (30 ms watchdog detection + 100 ms scheduling allowance), three orders inside the 4.29 s product bound; the watchdog firing condition itself caps the gap (40).
6. **R9-R3-3** 30's termination branch directed a GS "restore" while 05's carve-out forbids the exit swapgs — Applied: reworded — no exit swapgs, KGSB dead-but-unread (30).

## Mediums applied

R9-R2-1 the 55 fill/evictor lock order was AB-BA as worded — every path now coarse-then-shard with the LRU insert in a coarse-only section after the shard commit. R9-R2-2 the Sub stamp covered the head frame, making split blocks unfreeable — head excluded, stays (Owned, elevated refc). R9-R2-3 PCID steal could recurse from switch context — one spare PCID reserved outside the stealable set (4095). R9-R2-4/R9-R4-4 the Image ownership rule sat outside the invariant VP-15-1 verifies — invariant 3 and the VP-15-1 predicate extended with the Image conjunct. R9-R2-5 magazine owned/len relationship undefined — maintained equal at every preemption-disabled boundary. R9-R2-8 step-4 enumeration now includes huge Anon faults. R9-R3-4 the 05 GS carve-out now covers every ring-0 task-termination path (syscall exit and 40's exception termination). R9-R3-5 the quota-check ordering rule stated per path (inline pre-doorbell, deferred via the completion ring). R9-R4-3 negative in-range clock steps rejected at entry by the sys_clock_ops handler. R9-R4-6 the mitigation gate names the exact bits (ARCH_CAPABILITIES bit 8 / CPUID.(7:0).EDX bit 29). R9-R1-4 MAX_CRITICAL_SECTION = 10 ms design parameter recorded, exceeding rule for the 30 ms watchdog now checkable. R9-R1-5 the in-idle flag scoped to the hlt window only.

## Dedup repairs (6 sites)

Round-8's patch script double-applied blocks while recovering from its quoting failures; round 9 caught every site: the 15 parameter table, 65's LogRec line and clock field, 40's CLOCK_ADJUST_MAX row, 30's product-bound clause, 92's VP-60-0 row, and 05's duplicated R8-R3-11 clause — all removed, keeping the R8/R9-cited copies.

## Outcome: Continue

Six High findings mean the freeze rule was not met in round 9. All were patch defects of rounds 7-8 rather than design regressions: five of the six High findings were defects in round-8's own patch text (clamp scope, unsigned delta, GS reword, formula wrap, horizon arithmetic), and the sixth (R9-R2-1) closed the last declared lock-order contradiction. Round 10 runs against f63fb43.
