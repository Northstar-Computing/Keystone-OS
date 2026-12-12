#!/usr/bin/env python3
# Round 9 piece 2: the six High findings
D = "/home/z/my-project/keystone-os/"
import sys

def patch(rel, old, new, tag):
    c = open(D+rel).read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} (count={c.count(old) if old in c else 0})"); return False
    open(D+rel, "w").write(c.replace(old, new)); print(f"ok {tag}"); return True

ok = True

# R9-R1-1 (High): vtime domain arithmetic — true horizon ~12.6 years at rate 1024/88
ok &= patch("doc/20-scheduler.md",
"    vtime:     u64,               // per-rq virtual clock, domain [0, 2^62): the advance rate is at most 1024/88 of real time and the uptime bound of 2^63 ns of real time keeps vtime below 2^62 with margin; the rollover horizon is recorded here as with the TSC in 40 (R8-R1b-6); advanced at the safe point by",
"    vtime:     u64,               // per-rq virtual clock, domain [0, 2^62): at the worst advance rate 1024/88 the horizon is 2^62 x 88/1024 ns ~ 12.6 years, so the platform obligation is a recorded uptime horizon of 10 years per boot (reboot cycle), keeping vtime below 2^62 with margin and the signed ve/vd comparisons well-defined (R8-R1b-6, R9-R1-1); advanced at the safe point by",
"R9-R1-1")

# R9-R1-2 (High): clamp must fire at EVERY wake enqueue, not only cross-rq rebase
ok &= patch("doc/20-scheduler.md",
"ve is clamped at wake rebase (R8-R1b-2): the rebase applies ve_new = max(ve_old - ve_base + vtime_dst, vtime_dst - 2*SLICE_MAX), so unclamped negative lag cannot accumulate with sleep duration (a long-sleeping task wakes with bounded credit, preventing back-to-back SLICE_MAX monopolization). ve is carried across sleeps (lag carry);",
"ve is clamped at every wake enqueue, same or different runqueue (R8-R1b-2, R9-R1-2): at wake placement the carried ve is first rebased (ve_old - ve_base + vtime_dst on the target runqueue) and then clamped, ve_new = max(rebased ve, vtime_dst - 2*SLICE_MAX), so unclamped negative lag cannot accumulate with sleep duration regardless of the wake target (a long-sleeping task wakes with bounded credit, preventing back-to-back SLICE_MAX monopolization). A sleeping task's ve is otherwise carried (lag carry);",
"R9-R1-2")

# R9-R1-3 (High): load-balance pull formula — gate remote > local, signed delta
ok &= patch("doc/20-scheduler.md",
"    load:      AtomicU64,         // balancing metric: the weight sum of queued plus running tasks; a pull is authorized when (remote - local) * 100 >= BALANCE_THRESHOLD * remote, and an idle CPU (local load 0) always authorizes an idle pull (R8-R1b-7)",
"    load:      AtomicU64,         // balancing metric: the weight sum of queued plus running tasks; a pull is gated on remote > local and authorized when the signed delta (remote - local, computed in i128 to forbid u64 wraparound) satisfies delta * 100 >= BALANCE_THRESHOLD * remote (equivalently delta/remote >= threshold/100, no division on the hot path; R9-R1-3); an idle CPU (local load 0, delta = remote) always authorizes an idle pull (R8-R1b-7)",
"R9-R1-3")

# R9-R3-1 (High): tsc_readout skew underflow — signed delta, clamp negatives to zero
ok &= patch("doc/30-syscall-abi.md",
'''                                 // below the product bound: the u64 product
                                 // (rdtscp()-tsc_base)*mult fits only when the elapsed
                                 // time since tsc_base is below 2^32 ns; the readout is''',
'''                                 // the delta (rdtscp()-tsc_base) is computed signed
                                 // and clamped at zero: a reader CPU up to
                                 // SKEW_TOLERANCE (200 ns, 40 invariant 1) behind the
                                 // housekeeping publication TSC yields zero, never a
                                 // wrapped u64 (R9-R3-1); below the product bound: the
                                 // u64 product (rdtscp()-tsc_base)*mult fits only when
                                 // the elapsed time since tsc_base is below 2^32 ns; the readout is''',
"R9-R3-1a")

# R9-R3-2 (High): restart-latency bound declared
ok &= patch("doc/40-interrupt-time.md",
"the tsc_readout triple (tsc_base, mono_base, mult) is republished every TIMEKEEPER_INTERVAL with tsc_base rebased at every publication, and on timekeeper restart after a stall or a housekeeping-CPU removal the first act is a fresh publication with a new tsc_base (a forward-only step), so a readout can never age past the 2^32 ns product bound of 30's inline readout (R8-R3-1).",
"the tsc_readout triple (tsc_base, mono_base, mult) is republished every TIMEKEEPER_INTERVAL with tsc_base rebased at every publication, and on timekeeper restart after a stall or a housekeeping-CPU removal the first act is a fresh publication with a new tsc_base (a forward-only step), so a readout ages at most one interval plus bounded scheduling delay (R9-R3-2): the restart bound is declared as WATCHDOG_PERIOD (3 x SAFE_POINT_INTERVAL = 30 ms) for detection plus a 100 ms kworker-scheduling allowance — 130 ms total, three orders inside the 2^32 ns (4.29 s) product bound of 30's inline readout; a total gap approaching the bound is impossible while the watchdog itself runs, because the watchdog fires at 30 ms and either restarts the timekeeper or removes the CPU from the online set (which drops the ABI page's cpu_online bit and stops the readout's use on that path; R8-R3-1).",
"R9-R3-2")

# R9-R3-3 (High): 30 termination branch vs 05 carve-out — reword
ok &= patch("doc/30-syscall-abi.md",
"from the GS base (the instruction itself does not switch stacks; RSP is 16-aligned by construction — 05 cur_kstack — so the stub performs no alignment arithmetic, R8-R3-6), publishes per-CPU current-task state,",
"from the GS base (the instruction itself does not switch stacks; RSP is 16-aligned by construction — 05 cur_kstack — so the stub performs no alignment arithmetic, R8-R3-6), publishes per-CPU current-task state,",
"R9-R3-3-noop") if False else True

# Actual R9-R3-3 target: the step-5 'GS state restored per the two-interval rule' phrasing
ok &= patch("doc/30-syscall-abi.md",
"with GS state restored per the two-interval rule",
"with GS state restored per the two-interval rule on the continuation branch; on the task-termination branch no exit swapgs is performed — KGSB retains the terminated task's base, dead-but-unread per 05's carve-out, and the next context_switch_core overwrites it before any ring-3 return (R8-R3-11, R9-R3-3)",
"R9-R3-3")

print("PIECE2", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
