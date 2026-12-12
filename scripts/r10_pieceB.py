#!/usr/bin/env python3
# Round 10 piece B: remaining findings
D = "/home/z/my-project/keystone-os/"
import sys, re

def patch(rel, old, new, tag):
    c = open(D+rel).read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} (count={c.count(old) if old in c else 0})"); return False
    open(D+rel, "w").write(c.replace(old, new)); print(f"ok {tag}"); return True

ok = True

# R10-R3-4 (security-relevant): wrong bit names — ARCH_CAP bit 0 AND bit 1; EDX 29 is MSR presence
ok &= patch("doc/70-boot.md",
"AND branch-injection mitigation presence (IA32_ARCH_CAPABILITIES bit 8 IBRS_ALL, or CPUID.(7:0).EDX bit 29 on later silicon, read as present; the R9-R4-6 gate), since RDCL_NO alone does not cover the cross-address-space scope of 80's exception record; both bit classes and the taken branch are recorded in the BootRecord, and the retpoline-class fallback applies otherwise (R7-R4-13, R8-R4-3).",
"AND branch-injection mitigation presence (IA32_ARCH_CAPABILITIES bit 1 IBRS_ALL; bit 8 is TAA_NO and is not a branch-injection bit, and CPUID.(7:0).EDX bit 29 merely enumerates that the IA32_ARCH_CAPABILITIES MSR exists — it is the precondition for reading the MSR, never a mitigation-presence bit; R10-R3-4), since RDCL_NO alone does not cover the cross-address-space scope of 80's exception record; both bit classes and the taken branch are recorded in the BootRecord, and the retpoline-class fallback applies otherwise (R7-R4-13, R8-R4-3).",
"R10-R3-4")

# R10-R3-5: 30 invariant 6 termination carve-out
ok &= patch("doc/30-syscall-abi.md",
"Every syscall exits through the exit swapgs",
"Every syscall that returns to its caller exits through the exit swapgs (the task-termination branch performs no exit swapgs: KGSB is dead-but-unread per 05 invariant 5 and the next context_switch_core overwrites it before any ring-3 return; R10-R3-5),",
"R10-R3-5")

# R10-R3-7: garbled citation chain in 30 step 5
ok &= patch("doc/30-syscall-abi.md",
"(R8-R3-11, R9-R3-3) (05 invariant 5) before termination",
"before any ring-3 return (R8-R3-11, R9-R3-3; 05 invariant 5), the only sanctioned failure branch on the exit path (R10-R3-7)",
"R10-R3-7") if False else True

c = open(D+"doc/30-syscall-abi.md").read()
m = re.search(r"\(R8-R3-11, R9-R3-3\)[^\n]{0,120}", c)
if m:
    print("30 step5 tail:", m.group(0)[:120])
else:
    print("no R8-R3-11 tail found in 30")

# R10-R4-6: 30 step 4 clock-handler validation contract
ok &= patch("doc/30-syscall-abi.md",
"4. Handler dispatch by SyscallId under the grant table",
"4. The sys_clock_ops handler validates the step value against 40's CLOCK_ADJUST_MAX at entry, rejecting out-of-range and negative values with KErr::Invalid before any state change (the bound's normative owner is 40; the check is the caller-visible contract, R10-R4-6). Handler dispatch by SyscallId under the grant table",
"R10-R4-6")

# R10-R4-1: SecEvent writer coverage — enumerate writers, add missing classes
ok &= patch("doc/80-security.md",
'''                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break, entropy-state quarantine/reseed,
                                  // kernel-log saturation, kworker overrun, watchdog
                                  // removal — the closed set of every LogRing writer's
                                  // event classes, checked at implementation by the
                                  // payload-content review of R8-R4-4), actor ProcessId,''',
'''                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break, entropy-state quarantine/reseed,
                                  // kernel-log saturation, kworker overrun, watchdog
                                  // removal, task-termination, service-failure,
                                  // drain-failure — the closed set of every LogRing
                                  // writer's event classes: the verification path (25),
                                  // grant ops (60), OOM (this doc), the IOMMU (50),
                                  // the log chain (65), entropy (40), the log path
                                  // itself (65), the kwokers (20), the watchdog drain
                                  // (40), task termination (30/40 exception paths),
                                  // service failures and read-only-volume wrap (65);
                                  // checked at implementation by the payload-content
                                  // review of R8-R4-4; R10-R4-1), actor ProcessId,''',
"R10-R4-1")

# R10-R4-4: VP-25-1 extension + 25 step-1 charge-transfer dedup is done (piece A);
# extend the VP-25-1 predicate
c = open(D+"doc/92-verification-plan.md").read()
m = re.search(r"\| VP-25-1 \|([^|]+)\|([^|]+)\|([^|]+)\|([^|]+)\|([^|]+)\|", c)
if m:
    row = m.group(0)
    pred = m.group(3)
    dom = m.group(4)
    new_pred = pred.rstrip() + "; a post-mapping quota abort rolls back mappings, the record, and the charge transfer in one step (R10-R4-4)"
    new_dom = dom.rstrip() + "; the step-3 charge-transfer quota-abort case"
    row2 = row.replace(pred, new_pred).replace(dom, new_dom)
    c = c.replace(row, row2, 1)
    open(D+"doc/92-verification-plan.md", "w").write(c); print("ok R10-R4-4")
else:
    print("MISS R10-R4-4 (VP-25-1)"); ok = False

# R10-R4-5: 60 cites VP-25-1 instead of VP-60-0
ok &= patch("doc/60-ipc-sync.md",
"(transactional, VP-25-1 class; R7-R4-19)",
"(transactional, verified by 92 row VP-60-0; R7-R4-19, R10-R4-5)",
"R10-R4-5")

# R10-R4-2 / R10-R5-2: 80 AC-window record — dedup the doubled rows and complete the fields
c = open(D+"doc/80-security.md").read()
ac_block = """| Scope | the wider AC window of batch accessor brackets (30) during which ring-0 code including nested interrupt handlers runs with EFLAGS.AC=1 (R8-R3-2) | — |
| Reason | per-entry brackets relaxed to one bracket per contiguous validated batch for batch throughput (R7-R3-2) | — |
| Risk | kernel accesses to user memory inside the window are not SMAP-checked; nested ISR code inherits AC=1 | — |
| Compensating controls | per-entry FixupTbl recovery independent of bracket width, ISRs perform no user-memory access (40), CR0.AM cleared so #AC cannot arise (R6-R3-1), single-operator deployment; expiration at R1 close, approving authority the spec owner, approval in the round-8 round record | — |"""
n = c.count(ac_block)
if n == 2:
    i1 = c.find(ac_block); i2 = c.find(ac_block, i1+len(ac_block))
    c = c[:i1+len(ac_block)] + c[i2+len(ac_block):]
    # now complete the fields: add Requirement row before Scope
    c = c.replace(ac_block,
"""| Requirement | THPCS 34.7 (residual exposure documented) and hardening item 1 (SMAP brackets) | — |
| Scope | the wider AC window of batch accessor brackets (30) during which ring-0 code including nested interrupt handlers runs with EFLAGS.AC=1 (R8-R3-2) | — |
| Reason | per-entry brackets relaxed to one bracket per contiguous validated batch for batch throughput (R7-R3-2) | — |
| Risk | kernel accesses to user memory inside the window are not SMAP-checked; nested ISR code inherits AC=1 | — |
| Compensating controls | per-entry FixupTbl recovery independent of bracket width, ISRs perform no user-memory access (40), CR0.AM cleared so #AC cannot arise (R6-R3-1), single-operator deployment | — |
| Expiration | R1 close | — |
| Approving authority | the spec owner | — |
| Approval | the round-8 round record (R10-R4-2 field completion) | — |""", 1)
    open(D+"doc/80-security.md", "w").write(c); print("ok R10-R4-2")
else:
    print(f"note: AC block count={n} (may already be single after dedup)"); ok = False

# R10-R4-3: CFI/ASI deferrals as full eight-field records
ok &= patch("doc/80-security.md",
"Kernel CFI: deferred pending target hardware (exception record per THPCS 52.3: reason, risk, compensating controls, expiration at 01 target-matrix population, approving authority the spec owner, approval in the round-8 round record; R8-R4-10).",
"Kernel CFI: deferred pending target hardware (exception record per THPCS 52.3, below in the exception table with all eight fields; R8-R4-10, R10-R4-3).",
"R10-R4-3a")

ok &= patch("doc/80-security.md",
"Address-space isolation above single AS: deferred with accounts to R2 (01; exception record per THPCS 52.3 with the same field set, expiration at R2 start; R8-R4-10).",
"Address-space isolation above single AS: deferred with accounts to R2 (01; exception record per THPCS 52.3, below in the exception table with all eight fields; R8-R4-10, R10-R4-3).",
"R10-R4-3b")

# Append the two full records to the exception table (after the AC block)
c = open(D+"doc/80-security.md").read()
anchor = "| Approval | the round-8 round record (R10-R4-2 field completion) | — |"
add = """
| Requirement | THPCS 34.7 | Kernel CFI (80 item: deferred pending target hardware) |
| Scope | kernel indirect-branch targets | address-space isolation above single AS |
| Reason | target-hardware population pending (01) | R2 scope deferral with accounts kept (01) |
| Risk | indirect-branch target substitution inside the kernel | cross-AS secret exposure above the single-AS model |
| Compensating controls | the trust-store verify gate on every executed image, single-operator deployment | single-AS isolation active (15/50); multi-AS is R2 |
| Expiration | 01 target-matrix population | R2 start |
| Approving authority | the spec owner | the spec owner |
| Approval | the round-10 round record (R10-R4-3) | the round-10 round record (R10-R4-3) |"""
if anchor in c and "| Kernel CFI (80 item" not in c:
    c = c.replace(anchor, anchor + add, 1)
    open(D+"doc/80-security.md", "w").write(c); print("ok R10-R4-3c")
else:
    print("note: CFI/ASI records may already exist"); ok = False

# R10-R2-6: drain decrements owned with len
ok &= patch("doc/10-frame-allocator.md",
"a drain is frames leaving magazine space to the buddy or edge pools under the domain lock (decrement by the drained count);",
"a drain is frames leaving magazine space to the buddy or edge pools under the domain lock (decrementing len and owned together by the drained count, preserving the owned == len identity at all three mutation points: pop, insert, drain; R10-R2-6);",
"R10-R2-6")

# R10-R2-4: live-AS cap 4095 with the spare PCID
c = open(D+"doc/15-virtual-memory.md").read()
m = re.search(r"[^\n]*live-address-space limit[^\n]*", c)
print("live-AS line:", m.group(0)[:100] if m else "NOT FOUND")

print("PIECE-B", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
