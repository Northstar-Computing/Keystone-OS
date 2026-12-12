# Security Baseline

**Abstract**
This component owns the threat model, the privilege model, the signing trust chain, the entropy source, the memory-pressure policy, the exception records, and the hardening baseline. Inputs are policy from 01 and the trust store semantics. Outputs are enforced checks at every boundary below and audit records in the structured log (65).

**Formal Definitions**
```text
TrustStore   = struct {
    root:    Ed25519,             // embedded in ksboot at ksboot build time (70)
    keys:    Vec<DelegatedKey>,   // delegated signers; each entry carries expiry
                                 // semantics and a usage scope; the compiled-in
                                 // revocation list is checked at verify time
}
DelegatedKey = struct {
    key:      Ed25519,
    expires:  u64,               // checked at verify time (R2-R4-1)
    usage:    enum { Kernel, Init, Driver, UserImage },
}                             // class mapping (R4-R4-6): the embedded root or
                              // Kernel-scoped keys sign KIF; the root or Init-scoped
                              // keys sign the init image; UserImage-scoped keys sign
                              // user images; Driver is reserved for R2; scoping is
                              // enforced at verify time in ksboot and the 25 loader
                              // (R2-R4-1)
// revoked: compiled-in revocation list, updated on rebuild

```

OOM parameters (design parameters per the 90 boundary rule; R7-R5-12, R8-R5-14):

| Parameter | Value |
|---|---|
| OOM_RESERVE | 64 MiB global free-memory reserve, reclaim entry trigger |
| KILL_ENTRY_WINDOW | 500 ms of sustained stage-1/2 activity before kill entry |
| KILL_DAMPEN_INTERVAL | 500 ms minimum interval between kills |

SecEvent    = struct {           // one audit record bound for the 65 structured log:
                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break, entropy-state quarantine/reseed,
                                  // kernel-log saturation, kworker overrun, watchdog
                                  // removal, task-termination, service-failure,
                                  // drain-failure, ro-wrap — the closed set of every LogRing
                                  // writer's event classes: the verification path (25),
                                  // grant ops (60), OOM (this doc), the IOMMU (50),
                                  // the log chain (65), entropy (40), the log path
                                  // itself (65), the kwokers (20), the watchdog drain
                                  // (40, which owns the drain-failure class on its
                                  // stalled-drain path), task termination (30/40
                                  // exception paths), service failures (65) and
                                  // read-only-volume wrap (the ro-wrap class, 65);
                                  // checked at implementation by the payload-content
                                  // review of R8-R4-4; R10-R4-1), actor ProcessId,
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

There is no Principal or CapSet type: authority flows only through handle rights with the transfer rule (25, 60). The ASLR and getrandom policy below is part of this document.

**Algorithm**
Threat model (THPCS 34.2, with assets, objectives, entry points, and trust boundaries):
- Assets: process isolation, kernel integrity, secrets, availability of the console path, and availability of the OOM-protected set (init, console, log) and of any process holding a non-transferable resource; the OOM policy, the dampening counter, and the 500 ms kill-entry threshold are the DoS response surface (R7-R4-5).
- Security objectives: unsigned code never executes; one process cannot read or write another process's memory; no process can consume unaccounted kernel memory; no process can force a kill of another process except by exhausting its own quota; the console path stays available (R2-R4-5, R7-R4-5).
- Attacker capabilities: unprivileged user code, network input, file contents. Out of scope: physical access, firmware compromise above the Secure Boot chain, proximity side channels.
- Entry points (the complete list): syscalls (30), page faults (15), the ABI pages (30), submission ring entries (50), network frames (52), on-disk metadata (55), the KEF image parser (25), ACPI table parsing (70), boot config (70), grant operations (60), the user-code exception vectors #DE, #BP, #OF, #AC, and #DB (40; R5-R3-1), the interrupt entry path (40 stub, reachable via device vectors and the IOAPIC platform path), the NMI discovery path (05, watchdog-reachable), the deferred-work bucket drain (40/20, exhaustion-reachable), the spawn grant-list and teardown composition points (30/25), the futex wait/wake user-address and user-word reads (60), the file read/write user-buffer copies (55), the platform device key-event queue reads (40, 65), and the UEFI boot-services interfaces consumed by ksboot (GOP mode, memory map, variable services; 70), and the clock-adjustment values supplied by the network time service through sys_clock_ops (30/40/65), validated against the declared step bound and the forward-only step-monotonic rule (R7-R4-3, R7-R4-8, R7-R4-18, R8-R4-2).
- Trust boundaries: user to kernel at the entry points above; device to kernel at the DmaDomain edge (50); disk to kernel at the mount validation edge (55).
- R1 is single-operator, multi-process (01): a second local user is not in the R1 threat model; accounts and inter-user protection are deferred to R2 and recorded in 01.

Hardening baseline:
1. SMEP and SMAP mandatory; boot refuses without them (01). SMAP brackets every user access with STAC/CLAC (30), covering the 15 accessors (all user-memory copies), the over-six-argument saved-RSP read, and the batch accessor forms (R7-R4-6, R7-R3-2).
2. W^X at every mapping path: mmap, mprotect, image load, grant_map. Anonymous regions never gain x; x is possible only on regions carrying a verified image record; grants are r and w only (15, 60).
3. KASLR of the kernel base applied by ksboot; user ASLR by the randomized load bias in 25; the fixed ABI pages are excluded and declared (30).
4. Kernel stacks 16 KiB, interrupt stack 8 KiB, NMI stack 4 KiB, double-fault stack 4 KiB, all with guard pages (05, 40).
5. No setuid mechanism; authority flows only through transfer-gated handles (25).
6. All executable images are Ed25519-verified before mapping; the manifest signature is O(1) in image size (per-verification, row PC-80-1a) while the section-digest pipeline is the per-MiB cost (SHA-256 with SHA-NI mandatory, row PC-80-1b; R7-R4-17); image sections are demand-copied or read-only image-frame mappings owned by the process, never page-cache aliases; unsigned code never executes (25, R7-R2-10).
7. The IOMMU is mandatory; every device sits in its own DmaDomain attached before the controller is enabled; there is no identity window (50, 01).
8. ABI page contents are declared non-secret (clock values, the cpu_online bitmap): the fixed vaddr is accepted because no secret is readable at a fixed vaddr, so the user-ASLR control is not needed for this surface (R7-R4-15). Secrets: key material lives in SecretHandle regions; zeroization uses volatile stores plus a compiler barrier the toolchain cannot remove (THPCS 34.9). Constant-time, per routine (THPCS 34.5, 34.6): Ed25519 verification operates on public keys and public signatures, so constant-time behavior is not required for it; the DRBG must not use secret-dependent table indices or branches, and the evidence plan (target, compiler, input classification, leakage model, analysis method) is due before the R1 milestone closes. Both ship on security boundaries; this is what is claimed about each (R1-R4-9).
9. Entropy (executed by 40 per this policy): the credit table, the aperiodic-only interrupt credit, the sampled quantity, and the mixing construction are declared there; the runtime health-test failure rule (quarantine, audit, serve-until-reseed-bound then KErr::Busy, estimate reset at reseed) is specified in 40 and mirrored here as policy (R3-R4-6). RDRAND is mandatory (01); there is no RDRAND-absent fallback; the ksboot reduced-entropy exception is deleted as dead.
10. Speculative execution: on CPUs with architectural mitigations, no software thunking; otherwise retpoline-class mitigation at boot and it is recorded. Residual exposure is the exception record below, not a silent omission.

Memory pressure policy, stages in order (R2-R4-11):
0. Entry trigger: reclaim begins when global free memory falls below the 64 MiB reserve (the formula of 10: buddy free_count + edge pool count + magazine len per domain; in-flight page-cache fill frames are Owned and outside the formula's three terms (a fill parks across its device I/O, so quiescence does not imply zero in-flight fills); the formula therefore understates free memory by at most the bounded in-flight count and never overstates it (R10-R2-1, amended R11-R2-2).
1. Reclaim clean page-cache frames (55): immediate, no I/O.
2. Write back dirty page-cache frames within the bounded per-device budget (55).
3. Kill-entry threshold: kill only when stages 1 and 2 cannot raise free memory above the reserve within 500 ms of sustained stage-1/2 activity. Victim selection (R3-R4-5): rank by absolute charged frames first, with charged over quota only as a secondary preference among near-equal consumers; the OOM-protected set (init, the console service, the log service) is skipped unless it is the only remaining candidate; ties break toward the longer-lived process; when no unprotected process has a nonzero charge, the policy records the condition and refuses to kill. The victim score draws on 25's charged counter, the single charge owner (mappings, pins, page-cache frames, kernel buffers including socket queues, and grant-held frames until freed); the highest-ranked victim is killed; the OOM audit event uses the pre-allocated LogRing write path (65), safe under exhaustion. Kill dampening: a minimum 500 ms interval between kills, a per-process kill counter in the audit record, and escalation to a forced reclaim before any second kill of the same process. The console path and the kernel reserve are protected by pre-reserved frames.

Defense-in-depth decisions (THPCS 34.11, each recorded):
- Stack canaries: adopted.
- Kernel CFI: deferred pending target hardware (exception record per THPCS 52.3, below in the exception table with all eight fields; R8-R4-10, R10-R4-3).
- Read-only mappings of static data: adopted (W^X table immutable, 30).
- Guard pages: adopted (item 4).
- Hardened allocation (freed-frame scrubbing on release in debug builds): adopted for the debug matrix rows (91).
- Address-space isolation above single AS: deferred with accounts to R2 (01; exception record per THPCS 52.3, below in the exception table with all eight fields; R8-R4-10, R10-R4-3).

Privileged operation register (THPCS 35.1; reviewer is the round record that covered the operation):

| # | Operation | Module | Level | Preconditions | Reviewer |
|---|---|---|---|---|---|
| 1 | syscall MSR trampoline and swapgs | 30 | ring0 | FMASK set; per-CPU state published | R3 round 1 |
| 2 | CR3 and PCID switch | 05, 15, 20 | ring0 | next AS valid; bitmap updated after | R3 round 1 |
| 3 | invlpg local invalidation | 05 | ring0 | current AS is the target AS | R3 round 1 |
| 4 | ipi_shootdown (INVPCID per PCID) | 05, 15 | ring0 | BatchDesc alive; no other lock held | R3 round 1 |
| 5 | ipi_resched | 05, 20 | ring0 | target CPU valid | R3 round 1 |
| 6 | x2APIC init and MSR access | 40, 70 | ring0 | mandatory feature check passed | R3 round 1 |
| 7 | LAPIC timer programming (MSR) | 40 | ring0 | heap lock held | R3 round 1 |
| 8 | MSI-X vector programming | 40, 50 | ring0 | device owned; domain attached | R3 round 1 |
| 9 | IOAPIC platform path (SCI, PS/2) | 40 | ring0 | platform device declared | R3 round 1 |
| 10 | HPET MMIO access (calibration) | 40, 70 | ring0 | ACPI HPET present | R3 round 1 |
| 11 | IOMMU domain create, attach, unmap, IOTLB invalidate | 50 | ring0 | DMAR present; VT-d check passed | R4 round 1 |
| 12 | io_ring_create double mapping | 50 | ring0 | pages pinned; alias registered | R4 round 1 |
| 13 | ring index private copies | 50 | ring0 | ring owned by caller | R4 round 1 |
| 14 | image verify (Ed25519) | 25, 70 | ring0 | full read before verify | R4 round 1 |
| 15 | grant create, map, revoke | 60 | ring0 | create: granter owns frames; map: epoch validated before any publish, AS then grant, dead releases both; revoke: epoch advanced and mappings iterated under the grant lock, unmap and reference drop lockless (R5-R4-5) | R4 round 1 |
| 16 | mprotect permission change | 15, 30 | ring0 | max_perm check; shootdown after | R4 round 1 |
| 17 | unmap with shootdown | 15, 30 | ring0 | range valid; ack before return | R4 round 1 |
| 18 | KASLR bias application | 70 (ksboot) | loader | position-independent image verified | R3 round 1 |
| 19 | initial PML4 and direct map construction | 70 (ksboot), 15 | loader | memory map parsed | R2 round 1 |
| 20 | SMP trampoline (INIT/SIPI/SIPI, long mode) | 70 | ring0 | MADT parsed; trampoline at 0x8000 | R3 round 1 |
| 21 | vol_mount (mount validation) | 55 | ring0 | write right on the block-device handle; validation table passed | R4 round 2 |
| 22 | frame alloc/free/refc (metadata state machine) | 10 | ring0 | state transitions per the 10 table | R2 round 1 |
| 23 | page fault resolution (PTE CAS) | 15 | ring0 | region lookup; CAS install | R2 round 1 |
| 24 | LogRing write (restricted context) | 65, 80 | ring0 | no alloc, no I/O on the path | R4 round 2 |
| 25 | interrupt-state manipulation (cli, sti) | 30, 05, 40 | ring0 | per the entry and lock contracts | R3 round 2 |
| 26 | descriptor-table loads (lgdt, lidt) | 05, 70 | ring0 | GDT and TSS declared in 05 | R3 round 2 |
| 27 | XCR0 programming (XSETBV) | 05, 70 | ring0 | XSAVE area sized at bring-up | R3 round 2 |
| 28 | PCIe config-space and BAR access | 50, 70 | ring0 | controller owned; domain attached | R3 round 2 |
| 29 | hlt (idle path) | 20 | ring0 | idle task defined; the waiter-count rule of 20 applies: hlt is permitted with the SAFE_POINT_INTERVAL timer armed when waiters are present (R3-R1-11) | R1 round 3 |
| 30 | port I/O class (PS/2 at 0x60 and 0x64, serial ports) | 40 via 05 | ring0 | platform device owned; byte-wide accesses per the controller contract (R4-R4-4) | R3 round 4 |
| 31 | IA32_TSC_AUX programming | 05, 70 | ring0 | bring-up; RDTSCP mandatory (01) (R4-R4-4) | R3 round 4 |
| 32 | CR4 and CR0 bring-up programming (SMEP, SMAP, MCE set; AM clear) | 05 via 70 | ring0 | the 01 feature checks passed at the earlier gate (R6-R3-1) | R3 round 6 |

Appendix L remainder for every row (R6-R4-5):

Memory regions and objects accessed: the page frames of each operation, registered at creation and listed above. Ownership and aliasing assumptions: no safe borrow spans two aliases of one frame set; each alias maps the same frames with the declared per-alias permissions. Pointer provenance: frame ownership flows only through the 10 state machine and the 15 region records. Alignment assumptions: page-granular mappings for all five operations. Register and ABI assumptions: none, apart from the page-table walk for each mapping. Execution contexts permitted: task context only (30 publication at boot; system bring-up for U2, U3, U4 installation). Effects and side effects: the creation and maintenance of the listed aliases and mappings; no device side effects. Postconditions: every alias and mapping in this table exists with exactly the declared permissions for its lifetime. Failure and interruption behavior: creation failure at boot halts with a declared message; no runtime failure path exists for these five. Static-analysis and formal-verification evidence: the THPCS 49 Tether source audit covers the maintenance paths; the CEP-SMT rows VP-15-1 and VP-30-1 cover the fault and accessor paths. Tests: the 91 conformance suites for the ABI page and the rings; the boot phase suite for U2 and U3. Last review revision: round 6, revision 7 (R6-R4-5).
Unsafe operation register (THPCS 18.1, Appendix L format; R5-R4-3). Security review status for the 01 release mapping is produced by the 80 register tables, now both of them:

| # | Operation | Module | Category | Reason safe Tether is insufficient | Preconditions | Reviewer |
|---|---|---|---|---|---|---|
| U1 | ABI data alias (one frame set, two mappings) | 30 | aliasing | the kernel must publish time data readable in user mode without a copy per access | user mapping R, kernel RW alias; never X; pages held for the system lifetime; no safe borrow spans both aliases (R6-R3-6) | R3 round 2 |
| U2 | direct map of all physical memory | 15 (ksboot builds, 15 maintains) | aliasing | the kernel must address any frame it owns without per-frame mappings | RW, NX, kernel-only; no user PTE points into it; never executable | R2 round 1 |
| U3 | Handoff framebuffer Device region at spawn | 25 | device mapping | the console service renders without kernel mediation per frame | write-combining, NX, excluded from user ASLR, revocable at AS teardown; the range is never allocatable | R4 round 2 |
| U4 | FixupTbl (accessor fixup table) | 15 | fault recovery | the fault-safe accessors need a #PF recovery path inside kernel text | only accessor-bracketed copies covered; entries are kernel text ranges with recovery points; consulted before #PF routing (R6-R5-7) | R3 round 5 |
| U5 | io_ring double mapping | 50 | aliasing | user and kernel must share ring memory without a copy per operation | pages pinned for the ring lifetime; both mappings RW never X; no safe borrow spans both aliases | R4 round 1 |

Exception records (THPCS 52.3, all eight fields each). RDRAND is mandatory (01) so the ksboot reduced-entropy case is dead and carries no record (R2-R4-6):

| Field | Speculative execution exception |
|---|---|
| Requirement | THPCS 34.7 |
| Scope | user-to-user cross-address-space transient execution, R1 |
| Reason | mitigation selection depends on the target CPU population, Unknown in 01 |
| Risk | cross-address-space secret disclosure between local processes |
| Compensating controls | process isolation, KASLR, user ASLR, single-operator deployment |
| Expiration | the earlier of R2 start or 2027-06-30 |
| Approving authority | the spec owner per 95 (exception approvals are recorded in the round records) |
| Approval | recorded in round-2 and round-3 of the spec owner's round records (maintained outside the repository per 95) |

Exception records for DRBG constant-time evidence and R1 rollback deferral (THPCS 52.3, all eight fields each; R7-R4-4, R7-R4-11):

| Field | DRBG constant-time evidence | R1 rollback deferral |
|---|---|---|
| Requirement | THPCS 34.5/34.6 | THPCS 48.3 |
| Scope | the ChaCha20 DRBG permutation and seed-mixing path in 40 | the R1 fixed-root-volume boot chain |
| Reason | evidence plan due at R1 close (INV-FS-3) | key-store volume with rollback protection deferred to R2 per 01 |
| Risk | a timing side channel on the DRBG state could let a local process predict its own and other processes' random outputs; bounded by single-operator scope, the source-level no-secret-index and no-secret-branch rule, and the evidence deadline at R1 close (R8-R4-8) | substitution of an older still-validly-signed image pair; attacker needs volume write access |
| Compensating controls | source-level no-secret-index and no-secret-branch rule already stated | mount validation (55), single-operator scope, audit events on every verify, the ksboot version floor (70; R7-R4-11) |
| Requirement | THPCS 34.7 (residual exposure documented) and hardening item 1 (SMAP brackets) | — |
| Scope | the wider AC window of batch accessor brackets (30) during which ring-0 code including nested interrupt handlers runs with EFLAGS.AC=1 (R8-R3-2) | — |
| Reason | per-entry brackets relaxed to one bracket per contiguous validated batch for batch throughput (R7-R3-2) | — |
| Risk | kernel accesses to user memory inside the window are not SMAP-checked; nested ISR code inherits AC=1 | — |
| Compensating controls | per-entry FixupTbl recovery independent of bracket width, ISRs perform no user-memory access (40), CR0.AM cleared so #AC cannot arise (R6-R3-1), single-operator deployment | — |
| Expiration | R1 close | — |
| Approving authority | the spec owner | — |
| Approval | the round-8 round record (R10-R4-2 field completion) | — |
| Requirement | THPCS 34.7 | Kernel CFI (80 item: deferred pending target hardware) |
| Scope | kernel indirect-branch targets | address-space isolation above single AS |
| Reason | target-hardware population pending (01) | R2 scope deferral with accounts kept (01) |
| Risk | indirect-branch target substitution inside the kernel | cross-AS secret exposure above the single-AS model |
| Compensating controls | the trust-store verify gate on every executed image, single-operator deployment | single-AS isolation active (15/50); multi-AS is R2 |
| Expiration | 01 target-matrix population | R2 start |
| Approving authority | the spec owner | the spec owner |
| Approval | the round-10 round record (R10-R4-3) | the round-10 round record (R10-R4-3) |
| Expiration | the R1 milestone close | R2 start |
| Approving authority | the spec owner per 95 | the spec owner per 95 |
| Approval | recorded in the round-7 round record | recorded in the round-7 round record |

Audit: security events (image verification failures, grant revocations, OOM kills with dampening counters, entropy state (counters and health-test status only), IOMMU violations, log chain breaks) go to the structured log (65) with bounded formatting; detail payloads and log records carry no secret material — no keys, no DRBG key or counter, no entropy samples, no raw memory contents (THPCS 34.10; enforcement: audit, payload-content review at implementation; R8-R4-4); the write path is safe under failure and exhaustion (pre-allocated LogRing).

Algorithm complexity: not applicable (policy document; the checks above are the algorithm).

**Invariants**
1. No mapping is both writable and executable, checked at every mapping path: mmap, mprotect, image load, grant_map (enforcement: error KErr::Perm; restated by 15 invariant 2).
2. No unsigned image is ever mapped executable; verification precedes mapping; image sections are demand-copied private frames or read-only mappings of verified image frames owned by the process, never page-cache aliases (enforcement: audit; 25 invariant 4; R8-R4-5).
3. Entropy is never served before the DRBG is seeded (enforcement: error KErr::Again).
4. A revoked grant cannot be re-mapped; the epoch check rejects stale grants (enforcement: Construct, verified by 92 row VP-60-2; 60; R4-R5-5).
5. Every privileged operation appears in the register above with reviewer and preconditions (enforcement: audit; the table is the artifact).
6. The OOM kill target is computed only from recorded inputs (the charged and quota counters, the declared protected set, and process lifetime), never from unrecorded heuristics (R4-R4-9) (enforcement: audit).
7. No exception is active without a record in the table above; milestone-scoping deferrals recorded in 01's coverage table (its designed/deferred/non-goal dispositions) are owned by 01 and need no 80 record — 01 is the milestone-scoping owner, 80 the risk-exception owner (R11-R4-5; enforcement: panic; the release gate refuses).

**Integration Points**
Depends on: 01 (policy, mandatory features), 70 (feature checks, trust chain), 25 (grant model, quota), 15 (W^X), 50 (IOMMU), 65 (log).
Depended on by: every component that performs a privileged operation; the release process (security review gate).
Signatures at the boundary:
```text
fn verify_image(buf: &[u8]) -> Result<ImageId, KErr>   // signature per manifest + digest pipeline per MiB (R7-R4-17)
fn getrandom(out: &mut [u8]) -> Result<(), KErr>
fn audit(ev: SecEvent) -> Result<(), KErr>
```

**Known Limitations**
Key rotation and delegated-key revocation require a rebuild; the compiled-in list is the mechanism (70, 92). No mandatory access control in R1; the capability grant model is the only policy mechanism. On-disk authenticity is out of scope for the fixed root volume (55) and crc32c is accidental-corruption detection only. Constant-time evidence for the DRBG is pending; until recorded, the DRBG requirement is stated but not claimed as verified.
