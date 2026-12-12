#!/usr/bin/env python3
# Round 7 patches part 2: 50, 52, 55, 60, 65, 70, 80, 90, 91, 92, 00, 01, README
import sys
D = "/home/z/my-project/keystone-os/"

def patch(path, old, new, tag, root=False):
    p = ("" if root else "doc/") + path
    with open(D+p) as f: c = f.read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} in {p}"); return False
    with open(D+p, "w") as f: f.write(c.replace(old, new))
    print(f"ok {tag}"); return True

ok = True

# --- 50: R7-R2-11/R7-R3-4 batched IOTLB + fixed-buffer pre-registration
ok &= patch("50-io-completion.md",
"Pre-pin all entries: `pin` (15) elevates refc for every buffer page and registers the request's IOVA range in the device arena.",
"Pre-pin all entries: `pin` (15) elevates refc for every buffer page and registers the request's IOVA range in the device arena; fixed buffers (SqeFlags) are pinned once and their IOVA pre-registered at first use in a per-ring pinned-buffer table (bounded: 64 KiB of pinned IOVA per ring), so steady-state fixed-buffer I/O performs no per-request map, unmap, or invalidation (R7-R2-11).",
"R7-R2-11a")

ok &= patch("50-io-completion.md",
"the kworker driver routine reads completions, builds CQEs, and for each request: device completion acknowledgement (acquire), IOMMU unmap of the request's IOVA range, IOTLB invalidation, then unpin (R1-R2-14).",
"the kworker driver routine reads completions, builds CQEs, and drains the completed requests as one batch (R7-R3-4): per request, device completion acknowledgement (acquire) and IOVA unmap (page-table removal); then one batched IOTLB invalidation covering the drained IOVA range (queued invalidation with a wait descriptor, or one per drained batch); then unpin all (R1-R2-14). The per-request order ack-then-unmap and the global order invalidate-before-unpin are preserved in happens-before; the invalidation cost amortizes over the batch instead of serializing each 4 KiB completion.",
"R7-R3-4")

ok &= patch("50-io-completion.md",
"4. A pinned frame holds its refc and its IOVA mapping for the entire duration the device can address it; the teardown order is acknowledgement, unmap, IOTLB invalidate, unpin (enforcement: audit; the order is the check).",
"4. A pinned frame holds its refc and its IOVA mapping for the entire duration the device can address it; the teardown order is acknowledgement, unmap, batched IOTLB invalidate, then unpin, at batch granularity with the same happens-before order (enforcement: audit; the order is the check; R7-R3-4).",
"R7-R3-4b")

# --- 50: R7-R3-9 copy justification
ok &= patch("50-io-completion.md",
"1. Copy in the SQE batch. Validate every entry: handle resolution and rights, buffer bounds, offset and length overflow. A malformed batch aborts with `KErr::Invalid` and executes nothing.",
"1. Copy in the SQE batch. The copy exists because both ring mappings are user-writable: after the copy the batch is kernel-private, so validation and pinning see stable bytes; reading in place would admit a user race between validation and use (TOCTOU; R7-R3-9). Validate every entry: handle resolution and rights, buffer bounds, offset and length overflow. A malformed batch aborts with `KErr::Invalid` and executes nothing.",
"R7-R3-9")

# --- 50: R7-R3-10 deferral justification
ok &= patch("50-io-completion.md",
"Completion path (in the kworker, never in the ISR; R1-R1-5): the ISR dequeues the completion (acquire load on the device index) and enqueues deferred work;",
"Completion path (in the kworker, never in the ISR; R1-R1-5): the deferral is forced by THPCS 15.3, since per-request teardown includes IOMMU unmap, IOTLB invalidation (microsecond-class, a blocking-class wait on the invalidation queue), and waiter wake through 60, none of which fits the 2 us ISR_WCET bound; the ISR performs only the lock-free dequeue and per-slot bucket publication (R7-R3-10). The ISR dequeues the completion (acquire load on the device index) and enqueues deferred work;",
"R7-R3-10")

# --- 50: R7-R5-5 ResultWord -> RetWord
ok &= patch("50-io-completion.md",
"Cqe         = struct { result: ResultWord, user_tag: u64 }",
"Cqe         = struct { result: RetWord, user_tag: u64 }   // RetWord per 00 (R7-R5-5)",
"R7-R5-5a")

# --- 52: R7-R3-5 same-CPU inline send
ok &= patch("52-network-stack.md",
"Send path (R4-R1-4): the submitting io_submit validates and pins the user pages (pinning stays on the submitting CPU) and enqueues a NetSend deferred item to the flow CPU's kworker;",
"Send path (R4-R1-4): the submitting io_submit validates and pins the user pages (pinning stays on the submitting CPU); when the submitting CPU equals the flow CPU, the NetSend work executes inline in the caller's task context (validate, pin, build headers in the per-CPU scratch, offload bits, release-store doorbell) and the syscall returns, eliminating the deferral hop on the RSS-aligned common case; a cross-CPU send enqueues a NetSend deferred item to the flow CPU's kworker (R7-R3-5). Either way all socket state manipulation is flow-CPU only (invariant 5 holds: inline execution runs on the flow CPU);",
"R7-R3-5")

# --- 52: R7-R3-8 RSS table wording
ok &= patch("52-network-stack.md",
"// hashed to a CPU via the RSS table published by the NIC; the kernel does not rehash",
"""// hashed by the NIC (Toeplitz over the FlowKey fields) to a queue through the RSS
// indirection table programmed by the kernel at NIC init; the kernel does not rehash;
// the flow CPU of a FlowKey is the CPU owning the RSS queue the table maps it to
// (R7-R3-8)""",
"R7-R3-8")

# --- 52: R7-R5-2 static gateway MAC
ok &= patch("52-network-stack.md",
"Cost: parse O(1) per header with the chain bound; flow lookup O(1) hash; send path O(1) per segment plus the copy. Space: O(rx cap + tx queue) per socket.",
"Link delivery in R1 uses a statically configured next-hop gateway MAC recorded in the boot config, and the network time service is configured by IP address; ARP/NDP, ICMP, DHCP, and DNS are deferred to R2 with the deferral recorded in 01 (R7-R5-2). Cost: parse O(1) per header with the chain bound; flow lookup O(1) hash; send path O(1) per segment plus the copy. Space: O(rx cap + tx queue) per socket.",
"R7-R5-2")

# --- 55: R7-R2-12 sharded page-cache lock
ok &= patch("55-filesystem.md",
"""PageCache   = struct {
    lock:     RawSpin,             // per-volume page-cache lock; inside domain in the 20
                                  // order; the fill never holds it across allocation
                                  // or device I/O (R4-R2-4)""",
"""PageCache   = struct {
    locks:    [RawSpin; 16],      // 16 shard locks indexed by a bit-mix of (FileId,
                                  // block_index), the same hashing idiom as 60's futex
                                  // buckets; per-shard fill protocol identical to the
                                  // per-volume form (lookup, release, allocate and read,
                                  // re-take, checked insert with retain, one retry);
                                  // LRU updated at eviction granularity under a coarse
                                  // reclaim lock; inside domain in the 20 order; the
                                  // fill never holds a shard lock across allocation
                                  // or device I/O (R4-R2-4, R7-R2-12)""",
"R7-R2-12")

# --- 55: R7-R5-3 missing fs signatures
ok &= patch("55-filesystem.md",
"""fn fs_fsync(v: Handle, fh: Handle) -> Result<(), KErr>
```""",
"""fn fs_fsync(v: Handle, fh: Handle) -> Result<(), KErr>
fn fs_create(v: Handle, parent: Handle, name: &[u8], kind: InodeKind) -> Result<Handle, KErr>
fn fs_unlink(v: Handle, h: Handle) -> Result<(), KErr>
fn fs_rename(v: Handle, h: Handle, parent: Handle, name: &[u8]) -> Result<(), KErr>  // the COW
                                  // transaction above covers both parents
fn fs_readdir(v: Handle, dir: Handle, buf: UserPtr, len: u32) -> Result<u32, KErr>
                                  // InodeKind = enum { File, Dir, Symlink } per the
                                  // Inode.kind domain (R7-R5-3)
```""",
"R7-R5-3")

# --- 55: charge is 25-owned (fix R7 shard text ref)
ok &= patch("55-filesystem.md",
"frames:   LruList,             // eviction policy below; clean frames first,\n                                  // dirty after writeback",
"frames:   LruList,             // eviction policy below; clean frames first, dirty\n                                  // after writeback; charge is per-frame in 25's\n                                  // counter, so sharding changes no charge rule",
"R7-R2-12b")

# --- 60: R7-R4-19 grant range-length capacity check
ok &= patch("60-ipc-sync.md",
"1. `grant_create(as, range, perm)`: the interface takes a range in the granter's address space, not raw frame numbers.",
"1. `grant_create(as, range, perm)`: the interface takes a range in the granter's address space, not raw frame numbers. The range length is checked against the 32-page frames capacity before any reference is retained: a range exceeding 32 pages rejects with KErr::Perm with no state mutated (transactional, VP-25-1 class; R7-R4-19); the same cap bounds the recorded-mappings assumption of VP-60-1's domain.",
"R7-R4-19")

# --- 65: nothing required beyond 30's veneer note (R7-R3-3 references the 65 runtime)
# --- 70: R7-R4-11 version floor anti-rollback
ok &= patch("70-boot.md",
"1. Firmware hands control to ksboot (UEFI boot entry). ksboot verifies the KIF kernel signature chain against the embedded root, reads and validates the boot config from the declared root volume, and locates the controller.",
"1. Firmware hands control to ksboot (UEFI boot entry). ksboot verifies the KIF kernel signature chain against the embedded root, rejects any kernel or init image whose KEF container version is lower than the version floor compiled into this ksboot (rollback protection: one integer compare per image; the R2 key-store volume supersedes it; R7-R4-11), reads and validates the boot config from the declared root volume, and locates the controller.",
"R7-R4-11a")

ok &= patch("70-boot.md",
"3. Write the kernel image (KIF) and init (KEF); write the boot config.",
"3. Write the kernel image (KIF) and init (KEF), each at a container version at or above the ksboot version floor; write the boot config.",
"R7-R4-11b")

# --- 70: R7-R4-13 ARCH_CAPABILITIES check
ok &= patch("70-boot.md",
"   a. Parse the UEFI memory map; build the boot allocator over free conventional regions; parse ACPI (MADT, SRAT, FADT, DMAR, HPET); detect topology and NUMA domains; bring up the LAPIC in x2APIC mode (MSR access).",
"   a. Parse the UEFI memory map; build the boot allocator over free conventional regions; parse ACPI (MADT, SRAT, FADT, DMAR, HPET); detect topology and NUMA domains; bring up the LAPIC in x2APIC mode (MSR access); read IA32_ARCH_CAPABILITIES and record the mitigation-presence bits (RDCL_NO or equivalent) that select 80 item 10's no-software-thunking branch, with the branch taken recorded in the BootRecord (R7-R4-13).",
"R7-R4-13")

# --- 70: R7-R3-6 INIT overlap
ok &= patch("70-boot.md",
"   b. SMP bring-up: broadcast INIT, wait 10 ms, SIPI to the declared trampoline vector, wait 200 us, second SIPI.",
"   b. SMP bring-up: broadcast INIT as the first act of this step, then perform the remaining BSP-local bring-up work that needs no other CPU (x2APIC setup, topology and NUMA detection, per-CPU area and GDT/TSS construction) during the 10 ms INIT wait, overlapping rather than idling it (R7-R3-6); then SIPI to the declared trampoline vector, wait 200 us, second SIPI.",
"R7-R3-6")

# --- 70: R7-R4-18 UEFI surfaces named
ok &= patch("70-boot.md",
"Depends on: 01 (mandatory features, policy references), 05 (per-CPU and IST setup), 10 (handoff), 15 (initial PML4, direct map, KASLR window), 20, 25, 40, 50, 52, 55, 60, 30 (init order), 65 (log publication), 80 (trust store semantics, references only).",
"Depends on: 05 (per-CPU and IST setup), 10 (handoff), 15 (initial PML4, direct map, KASLR window), 20, 25, 40, 50, 52, 55, 60, 30 (init order), 65 (log publication). References, not call edges: 01 (mandatory features, policy), 80 (trust store semantics; the 80 entry-point list names the UEFI boot-services interfaces consumed by ksboot as in-scope input; R7-R4-18).",
"R7-R4-18")

# --- 80: R7-R4-3/R7-R4-8 entry-point additions
ok &= patch("80-security.md",
"- Entry points (the complete list): syscalls (30), page faults (15), the ABI pages (30), submission ring entries (50), network frames (52), on-disk metadata (55), the KEF image parser (25), ACPI table parsing (70), boot config (70), grant operations (60), and the user-code exception vectors #DE, #BP, #OF, #AC, and #DB (40; R5-R3-1).",
"- Entry points (the complete list): syscalls (30), page faults (15), the ABI pages (30), submission ring entries (50), network frames (52), on-disk metadata (55), the KEF image parser (25), ACPI table parsing (70), boot config (70), grant operations (60), the user-code exception vectors #DE, #BP, #OF, #AC, and #DB (40; R5-R3-1), the interrupt entry path (40 stub, reachable via device vectors and the IOAPIC platform path), the NMI discovery path (05, watchdog-reachable), the deferred-work bucket drain (40/20, exhaustion-reachable), the spawn grant-list and teardown composition points (30/25), the futex wait/wake user-address and user-word reads (60), the file read/write user-buffer copies (55), the platform device key-event queue reads (40, 65), and the UEFI boot-services interfaces consumed by ksboot (GOP mode, memory map, variable services; 70) (R7-R4-3, R7-R4-8, R7-R4-18).",
"R7-R4-3")

# --- 80: R7-R4-5 OOM DoS surface
ok &= patch("80-security.md",
"- Assets: process isolation, kernel integrity, secrets, availability of the console path.",
"- Assets: process isolation, kernel integrity, secrets, availability of the console path, and availability of the OOM-protected set (init, console, log) and of any process holding a non-transferable resource; the OOM policy, the dampening counter, and the 500 ms kill-entry threshold are the DoS response surface (R7-R4-5).",
"R7-R4-5a")

ok &= patch("80-security.md",
"- Security objectives: unsigned code never executes; one process cannot read or write another process's memory; no process can consume unaccounted kernel memory; the console path stays available (R2-R4-5).",
"- Security objectives: unsigned code never executes; one process cannot read or write another process's memory; no process can consume unaccounted kernel memory; no process can force a kill of another process except by exhausting its own quota; the console path stays available (R2-R4-5, R7-R4-5).",
"R7-R4-5b")

# --- 80: R7-R5-12 OOM parameter table
ok &= patch("80-security.md",
"""DelegatedKey = struct {
    key:      Ed25519,
    expires:   u64,               // checked at verify time (R2-R4-1)
    usage:     enum { Kernel, Init, Driver, UserImage },
}                             // class mapping (R4-R4-6): the embedded root or
                              // Kernel-scoped keys sign KIF; the root or Init-scoped
                              // keys sign the init image; UserImage-scoped keys sign
                              // user images; Driver is reserved for R2; scoping is
                              // enforced at verify time in ksboot and the 25 loader
                              // (R2-R4-1)
// revoked: compiled-in revocation list, updated on rebuild""",
"""DelegatedKey = struct {
    key:      Ed25519,
    expires:   u64,               // checked at verify time (R2-R4-1)
    usage:     enum { Kernel, Init, Driver, UserImage },
}                             // class mapping (R4-R4-6): the embedded root or
                              // Kernel-scoped keys sign KIF; the root or Init-scoped
                              // keys sign the init image; UserImage-scoped keys sign
                              // user images; Driver is reserved for R2; scoping is
                              // enforced at verify time in ksboot and the 25 loader
                              // (R2-R4-1)
// revoked: compiled-in revocation list, updated on rebuild

OOM parameters (design parameters per the 90 boundary rule; R7-R5-12):
| Parameter | Value |
|---|---|
| OOM_RESERVE | 64 MiB global free-memory reserve, reclaim entry trigger |
| KILL_ENTRY_WINDOW | 500 ms of sustained stage-1/2 activity before kill entry |
| KILL_DAMPEN_INTERVAL | 500 ms minimum interval between kills |""",
"R7-R5-12")

# --- 80: R7-R4-4 DRBG exception record; R7-R4-11 rollback exception record
ok &= patch("80-security.md",
"""Audit: security events (image verification failures, grant revocations, OOM kills with dampening counters, entropy state, IOMMU violations, log chain breaks) go to the structured log (65)""",
"""Exception records for DRBG constant-time evidence and R1 rollback deferral (THPCS 52.3, all eight fields each; R7-R4-4, R7-R4-11):

| Field | DRBG constant-time evidence | R1 rollback deferral |
|---|---|---|
| Requirement | THPCS 34.5/34.6 | THPCS 48.3 |
| Scope | the ChaCha20 DRBG permutation and seed-mixing path in 40 | the R1 fixed-root-volume boot chain |
| Reason | evidence plan due at R1 close (INV-FS-3) | key-store volume with rollback protection deferred to R2 per 01 |
| Risk | timing side channel on the DRBG state, bounded by RDRAND-sourced entropy and single-operator scope | substitution of an older still-validly-signed image pair; attacker needs volume write access |
| Compensating controls | source-level no-secret-index and no-secret-branch rule already stated | mount validation (55), single-operator scope, audit events on every verify, the ksboot version floor (70; R7-R4-11) |
| Expiration | the R1 milestone close | R2 start |
| Approving authority | the spec owner per 95 | the spec owner per 95 |
| Approval | recorded in the round-7 round record | recorded in the round-7 round record |

Audit: security events (image verification failures, grant revocations, OOM kills with dampening counters, entropy state, IOMMU violations, log chain breaks) go to the structured log (65)""",
"R7-R4-4")

# --- 80: R7-R4-6 hardening item 1 accessor scope; R7-R4-15 ABI non-secret classification
ok &= patch("80-security.md",
"1. SMEP and SMAP mandatory; boot refuses without them (01). SMAP brackets every user access with STAC/CLAC (30).",
"1. SMEP and SMAP mandatory; boot refuses without them (01). SMAP brackets every user access with STAC/CLAC (30), covering the 15 accessors (all user-memory copies), the over-six-argument saved-RSP read, and the batch accessor forms (R7-R4-6, R7-R3-2).",
"R7-R4-6")

ok &= patch("80-security.md",
"8. Secrets: key material lives in SecretHandle regions;",
"12. ABI page contents are declared non-secret (clock values, the cpu_online bitmap): the fixed vaddr is accepted because no secret is readable at a fixed vaddr, so the user-ASLR control is not needed for this surface (R7-R4-15). Secrets: key material lives in SecretHandle regions;",
"R7-R4-15")

# --- 80: R7-R4-11/12/17 Ed25519 vs SHA-256 cost split references
ok &= patch("80-security.md",
"8. All executable images are Ed25519-verified before mapping; image sections are private copies owned by the process, never page-cache aliases; unsigned code never executes (25).",
"8. All executable images are Ed25519-verified before mapping; the manifest signature is O(1) in image size (per-verification, rows PC-80-1a) while the section-digest pipeline is the per-MiB cost (SHA-256 with SHA-NI mandatory, row PC-80-1b; R7-R4-17); image sections are demand-copied or read-only image-frame mappings owned by the process, never page-cache aliases; unsigned code never executes (25, R7-R2-10).",
"R7-R4-17a")

ok &= patch("80-security.md",
"fn verify_image(buf: &[u8]) -> Result<ImageId, KErr>",
"fn verify_image(buf: &[u8]) -> Result<ImageId, KErr>   // signature per manifest + digest pipeline per MiB (R7-R4-17)",
"R7-R4-17b")

# --- 90: R7-R5-7 PerfContract field set; R7-R4-17 split rows; R7-R4-10 OOM row; R7-R1-16 PC-20-4; R7-R5-9 PC-20-5
ok &= patch("90-performance-contracts.md",
"""    evidence:     EvidenceClass, // E0..E4 per CEP-SMT-01 section 9
    status:        enum { Draft, Measuring, Qualified, Failed },
}""",
"""    evidence:     EvidenceClass, // E0..E4 per CEP-SMT-01 section 9
    status:        enum { Draft, Measuring, Qualified, Failed },
    // Appendix F fields carried per row, values inherited from 01/92 so each register
    // line stays one row (R7-R5-7): owner: DocId; effects: String; target: KS-A (01);
    // isa: x86-64-v3 plus the 01 mandatory list; toolchain: the pinned Tether revision
    // (92 supply-chain register); mem_bw: String; correctness and security: pointers to
    // the owning document's contract; wcet: "not applicable" except PC-40-1;
    // taie/formal: evidence pointers; bench_env: EnvRecord at first measurement;
    // qual_state tracks status
}""",
"R7-R5-7")

ok &= patch("90-performance-contracts.md",
"| PC-80-1 | Security | Ed25519 verify: < 3 ms per MiB on the declared target (gates PC-70-1 and every spawn) | BR-1 | kernel, task context | not applicable (fixed kernel structures; no per-row resource limits; R3-R5-3) | not applicable (no determinism requirement on this row; R3-R5-3) | not applicable (no floating-point or approximate arithmetic on the path; R3-R5-3) |",
"""| PC-80-1a | Security | Ed25519 manifest verification: p99 < 100 us per verification (one at ksboot for KIF, one per KEF spawn; workload family image verification at boot and spawn; input distribution: KIF/KEF containers per the 25 format table, at most 64 sections, container at most 64 MiB) | BR-1 | kernel, task context | not applicable (fixed kernel structures; no per-row resource limits; R3-R5-3) | not applicable (no determinism requirement on this row; R3-R5-3) | not applicable (no floating-point or approximate arithmetic on the path; R3-R5-3) |
| PC-80-1b | Security | SHA-256 section-digest pipeline: < 3 ms per MiB on the declared target with SHA-NI mandatory (01 row added, R7-R4-17); same workload family and input distribution as PC-80-1a; gates PC-70-1 and every spawn | BR-1 | kernel, task context | not applicable (fixed kernel structures; no per-row resource limits; R3-R5-3) | not applicable (no determinism requirement on this row; R3-R5-3) | not applicable (no floating-point or approximate arithmetic on the path; R3-R5-3) |
| PC-80-2 | Security | OOM stage-1/2 raise-free-memory window and kill-entry threshold: 500 ms sustained stage-1/2 activity before kill entry; diagnostic row verifying the window on the memory-pressure harness (91 obligation exists); workload family: memory pressure with a charging process mix; input distribution: staged charge growth to the reserve | none (policy window; own objective) | kernel, task context | not applicable (fixed kernel structures; no per-row resource limits; R3-R5-3) | not applicable (no determinism requirement on this row; R3-R5-3) | not applicable (no floating-point or approximate arithmetic on the path; R3-R5-3) |
| PC-20-4 | Scheduler | interrupt-return safe-point consumption path: p99 < 2 us measured at the declared k_max eligibility flips; workload family: timer-plus-device interrupt mix; input distribution: 16 runnable, 4 flips per return | BR-1 | kernel, interrupt-return context | not applicable (fixed kernel structures; no per-row resource limits; R3-R5-3) | not applicable (no determinism requirement on this row; R3-R5-3) | not applicable (no floating-point or approximate arithmetic on the path; R3-R5-3) |
| PC-20-5 | Scheduler | RT wake-to-run bound: worst case bounded by SAFE_POINT_INTERVAL plus the measured context switch; objective p99 < 12 ms with the bound argument recorded; workload family: RT wake to an idle same-LLC target; input distribution: highest RT priority, single wake | none (bound acceptance, own objective) | kernel, task context | not applicable (fixed kernel structures; no per-row resource limits; R3-R5-3) | not applicable (no determinism requirement on this row; R3-R5-3) | not applicable (no floating-point or approximate arithmetic on the path; R3-R5-3) |""",
"R7-90rows")

# --- 91: new investigations
ok &= patch("91-test-qualification.md",
"| INV-FS-3 DRBG constant-time evidence (80 item 8) | 80 | before the R1 milestone closes |",
"""| INV-FS-3 DRBG constant-time evidence (80 item 8) | 80 | before the R1 milestone closes |
| INV-FS-4 magazine refill-batch optimum (10 REFILL_BATCH derivation) | 10 | first hardware qualification on KS-A |
| INV-FS-5 LLC color-aware magazine refill | 10 | PC-C-1 composite at first hardware qualification |""",
"R7-91")

# --- 92: R7-R4-7 VP-60-1 split; R7-R4-12 target naming; R7-R4-14 mapping additions
ok &= patch("92-verification-plan.md",
"| VP-60-1 | 60 grant revoke order | OWNERSHIP | for every grant, all recorded mappings are removed by shootdown before the grant's creation references drop; stale entries are revalidated and skipped; no path holds a grant lock across an AS-lock acquisition; no publish ever occurs for an unvalidated epoch; a concurrent grantee unmap racing the revoke never deadlocks; a fault during a failed map never resolves a dead grant (R3-R2-4, R4-R1-2, R4-R2-3, R5-R1-1) | one granter, up to 4 targets, up to 8 recorded mappings each, one revoke racing one grant_map and one grantee unmap, partial unmaps splitting entries, one fault during a failed map | 60 steps, 60 paths, 10 loops, 30 s, 512 MiB |",
"""| VP-60-1 | 60 grant_revoke (with 15 unmap/shootdown and 10 drop_ref as environment) | OWNERSHIP | for every grant, all recorded mappings are removed by shootdown before the grant's creation references drop; stale entries are revalidated and skipped; no path holds a grant lock across an AS-lock acquisition (revoke vs. grantee unmap, split entries) | one granter, up to 4 targets, up to 8 recorded mappings each (the 32-page grant cap bounds this domain), one revoke racing one grantee unmap with partial splits | 60 steps, 60 paths, 10 loops, 30 s, 512 MiB |
| VP-60-1a | 60 grant_revoke epoch vs. grant_map | OWNERSHIP | no publish ever occurs for an unvalidated epoch: a racing map either records before the epoch advance and is torn down by the revoke, or fails | one revoke racing one grant_map | 60 steps, 60 paths, 10 loops, 30 s |
| VP-60-1c | 15 Shared fault path (with 60 grant liveness check) | OWNERSHIP | a fault during a failed map never resolves a dead grant; a Shared-region fault never installs a PTE for a frame whose references are already dropped (R5-R4-1) | one dead grant, one faulting task, frames freed and reallocated | 50 steps, 50 paths, 10 loops, 30 s |""",
"R7-R4-7")

ok &= patch("92-verification-plan.md",
"| VP-60-4 | 60 fault on a dead grant region | OWNERSHIP |",
"| VP-60-4 | 15 Shared fault on a dead grant region (with 60 grant liveness as environment) | OWNERSHIP |",
"R7-R4-12")

ok &= patch("92-verification-plan.md",
"| 80 inv 4 (stale-grant rejection) | VP-60-2 |",
"""| 80 inv 4 (stale-grant rejection) | VP-60-2 |
| 30 inv 2 (entry-phase transactionality) | VP-30-1 |
| 50 inv 1 (ring-index validation) | VP-50-1 |
| 55 inv 5 (extent overlap) | VP-55-1 |
| 80 inv 3 (DRBG seed gate) | reclassified Audit: 40 inv 8 is the error-checked enforcement (KErr::Again), restated policy |
| 80 inv 5 (privileged-operation register completeness) | Audit: the register table is the artifact, reclassified with reason |
| 80 inv 6 (OOM inputs recorded) | Audit: reclassified with reason (the counters are the recorded inputs) |""",
"R7-R4-14")

# --- 01: R7-R4-17 SHA-NI mandatory; R7-R5-1 row 3; R7-R5-2 row 10
ok &= patch("01-scope.md",
"| RDRAND | CPUID 1 ECX bit 30, startup and continuous health tests | \"rng: RDRAND required\" |",
"""| RDRAND | CPUID 1 ECX bit 30, startup and continuous health tests | "rng: RDRAND required" |
| SHA-NI | CPUID 7 EBX bit 31 (gates PC-80-1b; R7-R4-17) | "cpu: SHA-NI required" |""",
"R7-R4-17c")

ok &= patch("01-scope.md",
"| 3 | Kernel | Designed (05, 10, 15, 20, 25, 40) |",
"| 3 | Kernel | Designed subset (05, 10, 15, 20, 25, 40); process debugging and inspection interfaces deferred to R2 (recorded, 25); named kernel objects non-goal R1 (recorded, 60); syscall tracing and auditing non-goal R1 (recorded) |",
"R7-R5-1")

ok &= patch("01-scope.md",
"| 10 | Networking | Designed subset: wired Ethernet, IPv4/IPv6, TCP/UDP, loopback (52); firewall deferred to R2; WiFi deferred to R3 |",
"| 10 | Networking | Designed subset: wired Ethernet, IPv4/IPv6, TCP/UDP data paths, loopback (52); R1 link delivery is a statically configured next-hop gateway MAC (52); ARP/NDP, ICMP, DHCP, and DNS deferred to R2 (recorded; R7-R5-2); firewall deferred to R2; WiFi deferred to R3 |",
"R7-R5-2b")

# --- 00: R7-R5-4 mirror-rule class for 70/80/register references; R7-R5-5 KErr freeze; ProcessId/ImageId owners
ok &= patch("00-architecture.md",
"KErr     = enum { Fault, Invalid, Busy, NoMem, NoEnt, Perm, TimeOut, Again, ... } // frozen at R1",
"KErr     = enum { Fault, Invalid, Busy, NoMem, NoEnt, Perm, TimeOut, Again } // exactly these eight variants at R1, closed and frozen; NoEnt is reserved for the R2 additive version (R7-R5-6)",
"R7-R5-6")

ok &= patch("00-architecture.md",
"ABI_DATA_VA  = 0x0000_5000_0000_0000   // fixed vaddr, user R, kernel RW alias (owner: here)",
"""ProcessId = u64                  // monotonic per boot (owner: 25; R7-R5-5)
ImageId   = struct               // the verified image record (owner: 25; R7-R5-5)
UserPtr   = usize                // canonical user-half address; validity established
                                  // only inside a fault-safe accessor bracket (owner: 15)
ABI_DATA_VA  = 0x0000_5000_0000_0000   // fixed vaddr, user R, kernel RW alias (owner: here)""",
"R7-R5-5")

ok &= patch("00-architecture.md",
"3. Handoff-data class: components consume 70's Handoff structures (memory map, ACPI data, framebuffer record, boot config) during 70's init sequence; this is data consumption, not a component call into 70, so no component lists 70 as a call dependency.",
"3. Handoff-data class: components consume 70's Handoff structures (memory map, ACPI data, framebuffer record, boot config) during 70's init sequence; this is data consumption, not a component call into 70, so no component lists 70 as a call dependency. Reference class (R7-R5-13): policy and standard references (01, 80, the registers) are listed under a separate References line in Integration Points, never under Depends on; the mirror rule applies to call edges and to the reference class symmetrically (if X references Y's policy, Y's Depended-on-by list may note it, and one-sided entries are reconciled at the same check; R7-R5-4).",
"R7-R5-4")

# --- README: R7-R5-14 factual status
with open(D+"README.md") as f: c = f.read()
old = "Verification uses automated theorem proving, SMT solving per CEP-SMT-01, and interactive theorem proving per the THPCS verification architecture."
new = "Verification is specified per CEP-SMT-01 and THPCS Part VIII (doc/92-verification-plan.md); no obligation row has been executed yet, all rows target E1 at design close, and Lean proofs are planned but not started."
if old in c and c.count(old) == 1:
    with open(D+"README.md", "w") as f: f.write(c.replace(old, new))
    print("ok R7-R5-14")
else:
    print("MISS R7-R5-14"); ok = False

# --- 55: page cache lock references in algorithm text
with open(D+"doc/55-filesystem.md") as f: c = f.read()
old = "Fill (R4-R2-4): look up under the cache lock, release, allocate and read, re-take, checked insert;"
new = "Fill (R4-R2-4): look up under the shard lock, release, allocate and read, re-take, checked insert;"
if old in c and c.count(old) == 1:
    c = c.replace(old, new); print("ok R7-R2-12c")
else:
    print("MISS R7-R2-12c"); ok = False
old2 = "look up under the cache lock, release, allocate and read"
new2 = "look up under the shard lock, release, allocate and read"
if old2 in c:
    c = c.replace(old2, new2)
with open(D+"doc/55-filesystem.md", "w") as f: f.write(c)

print("PART2", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
