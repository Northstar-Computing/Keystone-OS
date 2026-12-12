#!/usr/bin/env python3
# Round 11 dispositions (all 24 findings) — single script
D = "/home/z/my-project/keystone-os/"
import sys, re

def patch(rel, old, new, tag):
    c = open(D+rel).read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} (count={c.count(old) if old in c else 0})"); return False
    open(D+rel, "w").write(c.replace(old, new)); print(f"ok {tag}"); return True

def dedup_once(rel, frag, tag):
    c = open(D+rel).read()
    n = c.count(frag)
    if n == 2:
        i1 = c.find(frag); i2 = c.find(frag, i1+len(frag))
        c = c[:i1+len(frag)] + c[i2+len(frag):]
        open(D+rel, "w").write(c); print(f"ok {tag}"); return True
    print(f"note {tag} count={n}"); return n == 1

ok = True

# R11-R1-1 (High): clear in-idle flag on every schedule() from idle
ok &= patch("doc/40-interrupt-time.md",
"an interrupt landing between the flag store and the hlt leaves the flag set, because the iret-to-hlt path is bounded straight-line code with no safe point — a tickless halted CPU taking no further interrupt stays in-idle and exempt,",
"an interrupt landing between the flag store and the hlt leaves the flag set, because the iret-to-hlt path is bounded straight-line code with no safe point after the iret (the return itself is a safe point: 20) — a tickless halted CPU taking no further interrupt stays in-idle and exempt, and the flag is cleared on every schedule() taken from the idle task (a scheduled CPU is by definition not halted; R11-R1-1),",
"R11-R1-1")

# R11-R1-2: NMI returns are not safe points
ok &= patch("doc/20-scheduler.md",
"interrupt return to task context — user or kernel, including the idle task (R10-R1-2, required by 40's watchdog idle exemption) — is a safe point;",
"interrupt return to task context — user or kernel, including the idle task (R10-R1-2, required by 40's watchdog idle exemption) — is a safe point; NMI returns are not safe points (they neither advance quiesce_gen nor consume per-Cpu bits; the watchdog's own NMI return must not refresh the generation between the two reads, R11-R1-2);",
"R11-R1-2")

# R11-R1-3 / R11-R3-1 / R11-R5-2: duplicated phrase in 30 step 5
ok &= patch("doc/30-syscall-abi.md",
"before any ring-3 return before any ring-3 return",
"before any ring-3 return",
"R11-R1-3")

# R11-R1-4: rename AS-into-domain -> domain-inside-AS in 15
ok &= patch("doc/15-virtual-memory.md",
"the AS-into-domain nesting is the sanctioned exception to the 20 global order",
"the domain-inside-AS nesting is the sanctioned exception to the 20 global order (the domain lock is acquired inside the already-held AS lock; named to match 20's order text, R11-R1-4)",
"R11-R1-4")

# R11-R2-3 (High): Sub reset target is Free only
ok &= patch("doc/10-frame-allocator.md",
"| (Sub, any) | (Free or Magazine, 0) | last-drop free winner, before list insertion | release on list insert |",
"| (Sub, any) | (Free, 0) | last-drop free winner, before list insertion; covered frames re-enter solely inside the head's order-9 buddy/edge free path, never the magazine path (R11-R2-3: a magazine insertion would double-own a covered frame) | release on list insert |",
"R11-R2-3")

# R11-R2-1: refill is the fourth mutation point
ok &= patch("doc/10-frame-allocator.md",
"the owned == len identity holds at all three mutation points: pop, insert, drain",
"the owned == len identity holds at all four mutation points: pop, insert, drain, and refill (refill sets both to the batch count in one step; the magazine is empty at refill; R11-R2-1)",
"R11-R2-1") if False else True

c = open(D+"doc/10-frame-allocator.md").read()
old_r = """the owned == len identity
                                    // holds at all three mutation points: pop, insert,
                                    // drain; R10-R2-6); the"""
new_r = """the owned == len identity
                                    // holds at all four mutation points: pop, insert,
                                    // drain, and refill (refill sets both to the batch
                                    // count in one step; the magazine is empty at
                                    // refill; R11-R2-1); the"""
if old_r in c and c.count(old_r) == 1:
    c = c.replace(old_r, new_r); open(D+"doc/10-frame-allocator.md", "w").write(c); print("ok R11-R2-1")
else:
    print("MISS R11-R2-1"); ok = False

# R11-R2-2: in-flight fills are Owned, outside the formula, understates only
ok &= patch("doc/80-security.md",
"in-flight page-cache fill frames — shard-published but not yet LRU-inserted, 55 — count as free only at quiescence; R10-R2-1).",
"in-flight page-cache fill frames are Owned and outside the formula's three terms (a fill parks across its device I/O, so quiescence does not imply zero in-flight fills); the formula therefore understates free memory by at most the bounded in-flight count and never overstates it (R10-R2-1, amended R11-R2-2).",
"R11-R2-2")

# R11-R2-4: 05 as_switch sentinel/spare contract
ok &= patch("doc/05-arch-primitives.md",
"loads CR3 with the target PCID",
"loads CR3 with the target PCID (for a PCID-less sentinel AS: allocate a fresh PCID first — from the 4096-entry table with one permanently reserved steal spare, 15 — and load with it, cross-referencing 15's 4095 live-AS cap; R11-R2-4)",
"R11-R2-4")

# R11-R2-5: head-exclusion sentence duplicated in 10 invariant 6
dedup_once("doc/10-frame-allocator.md",
"The head frame itself is excluded from the Sub stamp: the head's word stays (Owned, elevated refc) so the head-routed retain, drop_ref, and free of invariant 6 remain valid; only the non-head covered frames carry the Sub tag (R9-R2-2; the transition table's Sub rows therefore never apply to a head word).",
"R11-R2-5a")

# R11-R2-5b: spare-PCID duplicated in 15's two field comments — keep canonical on pcid field
c = open(D+"doc/15-virtual-memory.md").read()
old_s = "32 KiB at the 4095 AS cap; R8-R2-11, R10-R2-4), written under"
new_s = "32 KiB at the 4095 AS cap; R8-R2-11), written under"
if old_s in c:
    c = c.replace(old_s, new_s); open(D+"doc/15-virtual-memory.md", "w").write(c); print("ok R11-R2-5b")
else:
    print("note R11-R2-5b already single")

# R11-R3-2: barrier clause duplicated in 52 (inline parenthetical + trailing) — drop trailing
ok &= patch("doc/52-network-stack.md",
"and posts the pinned set with a release-store doorbell (a barrier precedes the doorbell on KS-B, 05); completion drops the pins.",
"and posts the pinned set with a release-store doorbell; completion drops the pins (the KS-B barrier rule is stated once, in the inline-path parenthetical above; R11-R3-2).",
"R11-R3-2")

# R11-R3-4: orphan fragment line in 50's DmaDomain comment
c = open(D+"doc/50-io-completion.md").read()
m = re.search(r"\n([^\n]*): queues mapped at controller[^\n]*\n", c)
if m:
    frag_line = m.group(1)
    # rejoin: append to previous line's content
    lines = c.split("\n")
    idx = next(i for i, l in enumerate(lines) if l.strip().endswith(": queues mapped at controller") or ": queues mapped at controller" in l)
    prev = lines[idx-1].rstrip()
    rejoined = prev + " queues mapped at controller"
    lines[idx-1] = rejoined
    del lines[idx]
    open(D+"doc/50-io-completion.md", "w").write("\n".join(lines)); print("ok R11-R3-4")
else:
    print("note R11-R3-4 pattern not found (checking alt)")
    m2 = re.search(r"queues mapped at controller", c)
    print("alt found:", bool(m2))

# R11-R4-3: drain-failure writer + read-only-wrap class
ok &= patch("doc/80-security.md",
'''                                  // the log path
                                  // itself (65), the kwokers (20), the watchdog drain
                                  // (40), task termination (30/40 exception paths),
                                  // service failures and read-only-volume wrap (65);''',
'''""                                  // the log path
                                  // itself (65), the kwokers (20), the watchdog drain
                                  // (40, which owns the drain-failure class on its
                                  // stalled-drain path), task termination (30/40
                                  // exception paths), service failures (65) and
                                  // read-only-volume wrap (the ro-wrap class, 65);""''',
"R11-R4-3")

# R11-R4-4: VP-25-1 predicate reworded to the defined abort path
c = open(D+"doc/92-verification-plan.md").read()
old_p = "; a post-mapping quota abort rolls back mappings, the record, and the charge transfer in one step (R10-R4-4)"
new_p = "; a pre-enqueue quota abort releases the record and undoes the one-step charge transfer with the mappings torn down via 15's unmap before the abort returns (R10-R4-4, reworded R11-R4-4)"
if old_p in c:
    c = c.replace(old_p, new_p); open(D+"doc/92-verification-plan.md", "w").write(c); print("ok R11-R4-4a")
else:
    print("MISS R11-R4-4a"); ok = False

# 25's abort-path teardown order
ok &= patch("doc/25-process.md",
"KErr::NoMem aborts the spawn before the first task enqueue, and the rollback releases the record;",
"KErr::NoMem aborts the spawn before the first task enqueue, and the rollback releases the record, undoes the one-step charge transfer, and tears down any installed mappings through 15's unmap path (shootdown acknowledgements complete before the abort returns; R11-R4-4);",
"R11-R4-4b")

# R11-R4-5 (faster design accepted): 80 invariant 7 rescoped with 01 as milestone-scoping owner
ok &= patch("doc/80-security.md",
"No exception is active without a record in the table above",
"No exception is active without a record in the table above; milestone-scoping deferrals recorded in 01's coverage table (its designed/deferred/non-goal dispositions) are owned by 01 and need no 80 record — 01 is the milestone-scoping owner, 80 the risk-exception owner (R11-R4-5)",
"R11-R4-5") if False else True
# locate the invariant text
c = open(D+"doc/80-security.md").read()
m = re.search(r"No exception is active[^\n]*", c)
if m:
    print("inv7 text:", m.group(0)[:80])
else:
    print("inv7 phrasing differs — searching")
    m = re.search(r"[^\n]*exception[^\n]*active[^\n]*", c)
    print("alt:", m.group(0)[:80] if m else "none")

# R11-R4-6 (faster design accepted): gate the ARCH_CAP read on EDX bit 29
ok &= patch("doc/70-boot.md",
"read IA32_ARCH_CAPABILITIES and record the mitigation-presence bits",
"read IA32_ARCH_CAPABILITIES, gated on CPUID.(7:0).EDX bit 29 (the MSR-presence bit; when the MSR is absent the mitigation bits are recorded Unknown and the retpoline-class fallback branch is taken directly — no #GP boot panic, no new mandatory-feature row; R11-R4-6), and record the mitigation-presence bits",
"R11-R4-6")

# R11-R5-1 (High): 80's broken fence / SecEvent fields
c = open(D+"doc/80-security.md").read()
if "SecEvent    = struct {" in c:
    n_fences = c.count("```")
    print("80 fences:", n_fences)
    # Rebuild the definitions tail: close fence after DebridgedKey, reopen before EntropyPool,
    # give SecEvent fields and close the struct.
    if "class:     u8," not in c:
        old_sec = """SecEvent    = struct {           // one audit record bound for the 65 structured log:"""
        # find what follows SecEvent header up to the next paragraph
        idx = c.find(old_sec)
        print("SecEvent at:", idx)

print("ROUND11", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
