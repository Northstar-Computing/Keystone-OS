#!/usr/bin/env python3
# Round 10 piece A: R10-R1-1 High + 40/20/52/30 fixes
D = "/home/z/my-project/keystone-os/"
import sys

def patch(rel, old, new, tag):
    c = open(D+rel).read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} (count={c.count(old) if old in c else 0})"); return False
    open(D+rel, "w").write(c.replace(old, new)); print(f"ok {tag}"); return True

ok = True

# R10-R1-1 (High): pre-hlt interrupt window — distinguish returns by saved RIP
ok &= patch("doc/40-interrupt-time.md",
"the idle loop publishes a per-CPU in-idle flag in the NMI-readable per-CPU table scoped to the hlt window only (plain store immediately before the hlt instruction, cleared on the interrupt-return path before any safe-point consumption; NMI reads it lock-free), and a CPU observed in-idle is exempt from the stall test only for that window — interrupt processing inside the idle loop runs with the flag clear, so a stall there is still detected (R9-R1-5); a healthy hlt-idle CPU advances quiesce_gen only on interrupt return;",
"the idle loop publishes a per-CPU in-idle flag in the NMI-readable per-CPU table scoped to the hlt window only (plain store immediately before the hlt instruction; NMI reads it lock-free), and a CPU observed in-idle is exempt from the stall test only for that window; the clear rule is RIP-distinguished (R10-R1-1): the interrupt-return path clears the flag only when the interrupted RIP is past the hlt (the CPU was actually halted); an interrupt landing between the flag store and the hlt leaves the flag set, because the iret-to-hlt path is bounded straight-line code with no safe point — a tickless halted CPU taking no further interrupt stays in-idle and exempt, while a stall in interrupt processing (flag clear) is still detected; a healthy hlt-idle CPU advances quiesce_gen only on interrupt return;",
"R10-R1-1")

# R10-R3-1/R10-R3-2/R10-R5-3: detection = 2 periods, restart cites 1024 ms bound, margin factor 33x
ok &= patch("doc/40-interrupt-time.md",
"the restart bound is declared as WATCHDOG_PERIOD (3 x SAFE_POINT_INTERVAL = 30 ms) for detection plus a 100 ms kworker-scheduling allowance — 130 ms total, three orders inside the 2^32 ns (4.29 s) product bound of 30's inline readout;",
"the restart bound is declared as 2 x WATCHDOG_PERIOD (2 x 3 x SAFE_POINT_INTERVAL = 60 ms, the two-NMI no-advance confirmation; R10-R3-1) for detection plus the kworker drain bound — 1024 ms at the declared caps (R8-R5-13; R10-R3-2) — for the restart publication, 1084 ms total, a factor of about 4 below the 2^32 ns (4.29 s) product bound of 30's inline readout (R10-R5-3);",
"R10-R3-1")

# R10-R1-5: WATCHDOG_PERIOD row in 40's parameter table
ok &= patch("doc/40-interrupt-time.md",
"| TIMEKEEPER_INTERVAL | 1 ms |",
"""| TIMEKEEPER_INTERVAL | 1 ms |
| WATCHDOG_PERIOD | 3 x SAFE_POINT_INTERVAL = 30 ms: the LVT NMI period; stall detection is the second consecutive no-advance read, so worst-case detection is 2 x WATCHDOG_PERIOD = 60 ms (R10-R1-5) |""",
"R10-R1-5")

# R10-R1-2: idle-task interrupt return is a safe point (20's list)
ok &= patch("doc/20-scheduler.md",
"3. Quiescence: quiesce_gen (05) increments at every safe point and every schedule;",
"3. Quiescence: quiesce_gen (05) increments at every safe point and every schedule; interrupt return to task context — user or kernel, including the idle task (R10-R1-2, required by 40's watchdog idle exemption) — is a safe point;",
"R10-R1-2")

# R10-R1-3 / R10-R5-4: AS-into-domain nesting recorded in 20's order text
ok &= patch("doc/20-scheduler.md",
"Global lock order (THPCS 16.6), outermost first: domain (10) and page cache (55, 16 shard locks per volume plus a coarse reclaim lock outside them; R4-R2-4, R7-R2-12, R8-R2-8),",
"Global lock order (THPCS 16.6), outermost first: the 55 transaction sleeping lock (outermost, task context, held across I/O), domain (10) and page cache (55, 16 shard locks per volume plus a coarse reclaim lock outside them; R4-R2-4, R7-R2-12, R8-R2-8; R10-R5-5),",
"R10-R5-5")

# append the nesting note right after the order sentence
c = open(D+"doc/20-scheduler.md").read()
anchor = "The rq-rq trylock rule and the heap's local-disable rule are per-class additions."
add = " Sanctioned nesting exception (R10-R1-3, R10-R5-4): the order-0 Anon fast path (15) nests the domain lock inside the AS lock, sound because the domain lock is a leaf — 10 acquires nothing above itself — and the section is O(REFILL_BATCH) <= 64 non-blocking pops; no other AS-inner nesting exists."
if anchor in c and add.strip() not in c:
    c = c.replace(anchor, anchor + add, 1)
    open(D+"doc/20-scheduler.md", "w").write(c); print("ok R10-R1-3")
else:
    print("MISS R10-R1-3"); ok = False

# R10-R1-4: integer scaling for the fractional Smt threshold
ok &= patch("doc/20-scheduler.md",
"a pull is gated on remote > local and authorized when the signed delta (remote - local, computed in i128 to forbid u64 wraparound) satisfies delta * 100 >= BALANCE_THRESHOLD * remote (equivalently delta/remote >= threshold/100, no division on the hot path; R9-R1-3); an idle CPU (local load 0, delta = remote) always authorizes an idle pull (R8-R1b-7)",
"a pull is gated on remote > local and authorized when the signed delta (remote - local, computed in i128 to forbid u64 wraparound) satisfies the integer-scaled comparison delta * 1000 >= 125 * remote for the Smt level (equivalently delta * 8 >= remote; R10-R1-4) and delta * 100 >= T * remote for the integer levels; an idle CPU (local load 0, delta = remote) always authorizes an idle pull (R8-R1b-7)",
"R10-R1-4")

# R10-R1-6 / R10-R5-1a: duplicated set_param sentence in 20
dup = "SetWeight does not change it (R2-R1-10). set_param on a queued task (R8-R1b-3): SetWeight and SetClass recompute vd from ve with the new weight and reinsert under the rq lock; SetClass RT->Fair reinitializes ve to the target runqueue's vtime (zero initial lag, the first-enqueue rule reapplied) and records ve_base at that enqueue"
c = open(D+"doc/20-scheduler.md").read()
n = c.count(dup)
if n == 2:
    i1 = c.find(dup); i2 = c.find(dup, i1+len(dup))
    # second copy follows the first (possibly with separator) — delete it
    between = c[i1+len(dup):i2]
    c = c[:i1+len(dup)] + c[i2+len(dup):]
    open(D+"doc/20-scheduler.md", "w").write(c); print("ok R10-R1-6 dedup")
elif n == 1:
    print("note: set_param sentence already single")
else:
    print(f"MISS R10-R1-6 (count={n})"); ok = False

# R10-R5-1b: duplicated charge-transfer sentence in 25
dup2 = "At step-3 completion the image frame set's charge transfers from the spawner's charged counter to the child's in one step (spawner decremented, child incremented by the frame count), checked against the child's quota; KErr::NoMem aborts the spawn before the first task enqueue, and the rollback releases the record; per-page COW drops release the child's charge incrementally as references drop (R8-R2-7)."
c = open(D+"doc/25-process.md").read()
n = c.count(dup2)
if n == 2:
    i1 = c.find(dup2); i2 = c.find(dup2, i1+len(dup2))
    c = c[:i1+len(dup2)] + c[i2+len(dup2):]
    open(D+"doc/25-process.md", "w").write(c); print("ok R10-R5-1b dedup")
elif n == 1:
    print("note: charge-transfer sentence already single")
else:
    print(f"MISS R10-R5-1b (count={n})"); ok = False

# R10-R3-3: inline quota CQE placement — after the step-4 head advance
ok &= patch("doc/52-network-stack.md",
"the pinned set is enqueued in tx_q and charged against the socket's ByteQuota before the doorbell store; a quota- or queue-exceeded entry produces an error CQE (KErr::NoMem) for that entry at the point of the failed check — inline at the pre-doorbell check before the SQ head is advanced, deferred at the flow-CPU hop with the CQE published at the deferred hop's completion (50 invariant 6; the deferred-path check is flow-CPU state probed after the syscall returns, so the CQE surfaces through the completion ring, never synchronously);",
"the pinned set is enqueued in tx_q and charged against the socket's ByteQuota before the doorbell store; a quota- or queue-exceeded entry produces an error CQE (KErr::NoMem) for that entry at the point of the failed check per 50's per-entry failure rule — inline: the pre-doorbell check fires within the syscall, and the error CQE is published after 50's step-4 SQ head advance and before the syscall returns (R10-R3-3); deferred: the flow-CPU hop's check publishes the CQE at the deferred hop's completion (50 invariant 6; the deferred-path check is flow-CPU state probed after the syscall returns, so the CQE surfaces through the completion ring, never synchronously);",
"R10-R3-3")

# R10-R3-6 / R10-R5-8: duplicated trailing sentence + barrier clause in 52
ok &= patch("doc/52-network-stack.md",
"Either way all socket state manipulation is flow-CPU only (invariant 5 holds: inline execution runs on the flow CPU); the kworker builds the segment headers from the socket state on the flow CPU (in the per-CPU header scratch, registered in the NIC's DmaDomain at ring creation, 50), requests the marked offloads, and posts the pinned set with a release-store doorbell (a barrier precedes the doorbell on KS-B, 05); completion drops the pins. All socket state manipulation is flow-CPU only, satisfying invariant 5. Congestion control: CUBIC. PC-52-2 now includes the deferral hop (90).",
"Either way all socket state manipulation is flow-CPU only (invariant 5 holds: inline execution runs on the flow CPU); the kworker builds the segment headers from the socket state on the flow CPU (in the per-CPU header scratch, registered in the NIC's DmaDomain at ring creation, 50), requests the marked offloads, and posts the pinned set with a release-store doorbell (a barrier precedes the doorbell on KS-B, 05); completion drops the pins. Congestion control: CUBIC. PC-52-2 now includes the deferral hop (90).",
"R10-R3-6")

print("PIECE-A", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
