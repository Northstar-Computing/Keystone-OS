#!/usr/bin/env python3
# Round 11: finish the three open dispositions (R11-R4-3, R11-R4-5, R11-R5-1)
D = "/home/z/my-project/keystone-os/"
import sys

def patch(rel, old, new, tag):
    c = open(D+rel).read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} (count={c.count(old) if old in c else 0})"); return False
    open(D+rel, "w").write(c.replace(old, new)); print(f"ok {tag}"); return True

ok = True

# R11-R4-3: drain-failure writer attribution + ro-wrap class name
ok &= patch("doc/80-security.md",
'''                                  // the log path
                                  // itself (65), the kwokers (20), the watchdog drain
                                  // (40), task termination (30/40 exception paths),
                                  // service failures and read-only-volume wrap (65);''',
'''                                  // the log path
                                  // itself (65), the kwokers (20), the watchdog drain
                                  // (40, which owns the drain-failure class on its
                                  // stalled-drain path), task termination (30/40
                                  // exception paths), service failures (65) and
                                  // read-only-volume wrap (the ro-wrap class, 65);''',
"R11-R4-3")

# R11-R4-5 (accepted faster design): rescope 80 invariant 7, 01 is milestone-scoping owner
ok &= patch("doc/80-security.md",
"No exception is active without a record in the table above (enforcement: panic; ",
"No exception is active without a record in the table above; milestone-scoping deferrals recorded in 01's coverage table (its designed/deferred/non-goal dispositions) are owned by 01 and need no 80 record — 01 is the milestone-scoping owner, 80 the risk-exception owner (R11-R4-5; enforcement: panic; ",
"R11-R4-5")

# R11-R5-1 (High): fix the definitions block — SecEvent gets real fields, the fence
# closes after SecEvent (not after DebridgedKey), EntropyPool stays inside the fence,
# and the stray empty ```text after the signatures block is removed.
ok &= patch("doc/80-security.md",
'''EntropyPool  = struct {
    state:   CsprngState,         // ChaCha20-based DRBG
    estimate: AtomicU64,          // bits of entropy mixed, per the credit table below
}

SecEvent    = struct {           // one audit record bound for the 65 structured log:''',
'''SecEvent    = struct {           // one audit record bound for the 65 structured log:
                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break, entropy-state quarantine/reseed,
                                  // kernel-log saturation, kworker overrun, watchdog
                                  // removal, task-termination, service-failure,
                                  // drain-failure, ro-wrap — the closed set named
                                  // in the Formal Definitions table below),''',
"R11-R5-1a")

# Now that SecEvent's header carries the class-list comment, give it fields and close it;
# move EntropyPool after the closed SecEvent struct.
ok &= patch("doc/80-security.md",
'''                                  // review of R8-R4-4; R10-R4-1), actor ProcessId,
                                  // detail payload with no secret material (R8-R4-4);
                                  // owner: here (R7-R5-5 residual, R8-R5-0; moved into
                                  // Formal Definitions per R8-R5-10; R9-R4-5)
```''',
'''                                  // review of R8-R4-4; R10-R4-1), actor ProcessId,
                                  // detail payload with no secret material (R8-R4-4);
                                  // owner: here (R7-R5-5 residual, R8-R5-0; moved into
                                  // Formal Definitions per R8-R5-10; R9-R4-5)
    class:     u8,                // the closed class set above (R11-R5-1: fields now
                                  // explicit)
    actor:     ProcessId,         // the acting process, 25
    payload:   [u8; 48],          // class-specific detail, no secret material
}

EntropyPool  = struct {
    state:   CsprngState,         // ChaCha20-based DRBG
    estimate: AtomicU64,          // bits of entropy mixed, per the credit table below
}

```text
```
There is no Principal or CapSet type''',
"R11-R5-1b")

print("FINISH-R11", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
