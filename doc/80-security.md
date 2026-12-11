# Security Baseline

**Abstract**
This component owns the threat model, the privilege model, the signing trust chain, the entropy source, and the hardening baseline applied system-wide. Inputs are policy from the architecture and the trust store compiled at build time. Outputs are enforced checks at every boundary described below and audit records in the structured log.

**Formal Definitions**
```text
Principal    = struct { pid: ProcessId, caps: CapSet }
CapSet       = struct { admin: bool, net_admin: bool, vol_admin: bool, grantor: bool }

TrustStore   = struct {
    root:    Ed25519,             // compiled into the kernel image at build time
    keys:    Vec<Ed25519>,        // delegated signers (drivers, user images)
}

EntropyPool  = struct {
    state:   CsprngState,         // ChaCha20-based DRBG
    estimate: AtomicU64,          // bits of entropy mixed
}

SecretHandle = struct { region: Region, zeroize: fn(&mut [u8]) }   // volatile scrub on drop
```

**Algorithm**
Threat model (per THPCS 34.2): the attacker controls unprivileged user code, network input, and file contents. Assets are process isolation, kernel integrity, secrets, and availability of the console path. Out of scope: physical access, firmware compromise above the Secure Boot chain, and side channels requiring physical proximity. Residual exposure is declared below rather than omitted.

Hardening baseline applied by the build and the runtime:
1. SMEP and SMAP are mandatory; boot refuses CPUs without them.
2. W^X system-wide: no writable executable mapping exists at any point (`15-virtual-memory.md` invariant 2, enforced at mmap and at image load).
3. KASLR for the kernel base and for user ASLR for all regions except the fixed ABI page.
4. Kernel stacks are 16 KiB with guard pages below (THPCS 11.5).
5. No setuid mechanism; authority flows only through handle grants (THPCS 34.8), and the init grant set is the complete authority inventory at boot.
6. All executable images are Ed25519-verified against the trust store before mapping; unsigned code never executes.
7. The IOMMU is active with per-device domains before the first user task runs.
8. Secrets: key material lives in `SecretHandle` regions; zeroization uses volatile stores plus a compiler barrier that the toolchain cannot remove (THPCS 34.9). Cryptographic comparisons are constant-time; a constant-time claim requires recorded evidence per THPCS 34.6 before any crypto primitive ships.
9. Entropy: RDRAND (when CPUID reports it) mixed with interrupt timing and the boot clock; the DRBG reseeds when the estimate reaches 256 bits and refuses `getrandom` before first seed with `KErr::Again`.
10. Speculative execution: on CPUs with hardware mitigations (architectural, eIBRS-class), no software thunking is applied. On CPUs without them, the kernel applies retpoline-style mitigation at boot and records it. Residual exposure for cross-address-space speculation attacks is declared as unmitigated in R1 for user-to-user bounds; this is a recorded conformance exception per THPCS 52.3 with a review date tied to the target matrix.

OOM policy: when global free memory falls below the 64 MiB reserve, the kernel kills the process with the largest `quota` overshoot ratio, records an audit event, and reclaims. The console path and the kernel reserve are protected from allocation failure by pre-reserved frames.

Audit: security-relevant events (image verification failures, grant revocations, OOM kills, entropy state, IOMMU violations) are written to the structured log with bounded formatting in restricted contexts (THPCS 34.10).

**Invariants**
1. No mapping is both writable and executable (system-wide, checked at every mapping path).
2. No unsigned image is ever mapped executable; verification precedes mapping.
3. Entropy is never served before the DRBG is seeded.
4. A revoked grant cannot be re-mapped without a new grant; the epoch check rejects stale grants.
5. Every privileged operation (IOMMU map, volume mount, image verify, grant create) appears in the privileged operation register (THPCS 35.1) with reviewer and preconditions.
6. The kill target of the OOM policy is computed from recorded counters, never from unrecorded heuristics.

**Integration Points**
Depends on: `00-architecture.md` (policy), `70-boot.md` (CPU feature checks at early phase), `25-process.md` (grant model), `15-virtual-memory.md` (W^X enforcement), `50-io-completion.md` (IOMMU).
Depended on by: every component that performs a privileged operation; the release process (security review gate).
Signatures at the boundary:
```text
fn verify_image(buf: &[u8]) -> Result<ImageId, KErr>
fn getrandom(out: &mut [u8]) -> Result<(), KErr>
fn audit(ev: SecEvent) -> Result<(), KErr>
```

**Known Limitations**
The trust store requires a kernel rebuild to rotate keys (no runtime key update in R1). Constant-time evidence for the shipped crypto primitives is pending; until recorded, no primitive is claimed constant-time and none ships in a security boundary. The speculative execution exception in item 10 is reviewed when the target matrix is populated with real CPU models. There is no mandatory access control in R1; the capability grant model is the only policy mechanism.
