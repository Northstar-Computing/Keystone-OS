# Boot Chain

**Abstract**
This component owns the transition from platform firmware to a running kernel with all CPUs online and the first user process spawned, and the installation procedure. Inputs are the UEFI environment, the ACPI tables, and the kernel image. Outputs are an initialized kernel, a populated frame allocator, the init process, and a boot record.

**Formal Definitions**
```text
BootPhase   = enum { Firmware, Ksboot, Early, KernelInit, Spawn }  // monotonic

BootRecord  = struct {
    t_firmware: u64, t_kmain: u64, t_smp: u64, t_init: u64,   // ms timestamps
    hw:         BootHw,           // memory map digest, CPUID summary, ACPI table digests
}

KsbootConfig = struct {           // read from the root volume; every field validated:
    kernel_path:  Path,           // non-empty, at most 256 bytes, no traversal
    root_volume:  PciAddr,        // declared NVMe controller
    housekeeping: Bitmap,        // non-empty, default CPU 0
    init_quota:   u64,            // range 256..=1 MiB frames (25)
}
```
KIF is the kernel variant of KEF (00, 25): the same container grammar, the kernel section set, position-independent with a loader-applied bias, no relocation table.

Trust chain (one root of truth, R1-R4-8): ksboot embeds the Keystone root public key at ksboot build time. Enrollment strategy: the shim model; ksboot is signed by a standard UEFI certificate authority, the Keystone root is embedded in ksboot, and the UEFI CA dependency is recorded in the supply-chain inventory (92). The chain is: UEFI Secure Boot verifies ksboot; ksboot verifies the kernel (KIF) and init (KEF) against the embedded root and delegated keys (80 holds the trust store semantics). Delegated key entries carry expiry semantics and a compiled-in revocation list updated on rebuild (80).

**Algorithm**
Installation procedure (R1-R5-17):
1. Boot the ksboot install media (the same signed ksboot image).
2. Select the target NVMe controller; create a whole-device KS-FS volume (no GUID partition table in R1; it is deferred to R2 with removable media, recorded in 01).
3. Write the kernel image (KIF) and init (KEF); write the boot config.
4. Enroll keys per the shim model: the platform db keeps the UEFI CA that signs ksboot; the Keystone root never enters the platform store.
5. The initial volume creation tool is the ksboot install command; a volume with no KS-FS magic is treated as uninitialized and the install refuses to continue destructively without confirmation on the console.

Boot:
1. Firmware hands control to ksboot (UEFI boot entry). ksboot verifies the KIF kernel signature chain against the embedded root, reads and validates the boot config from the declared root volume, and locates the controller.
2. ksboot draws its randomness source: RDRAND when CPUID reports it (mixed with boot-clock jitter); when RDRAND is absent, reduced-entropy KASLR is applied and recorded as an exception (80); ksboot randomizes the kernel base with the bias applied to the position-independent kernel, builds the initial PML4 with the higher-half kernel mapping at the randomized base and the direct map (15), and exits boot services with the firmware memory map (R1-R4-10, R1-R3-4).
3. Early phase, with the mandatory hardware check as an explicit first step (01 feature table: x86-64-v2, SMEP, SMAP, invariant TSC, x2APIC, PCID, INVPCID, VT-d; each failure halts with the declared refusal message):
   a. Parse the UEFI memory map; build the boot allocator over free conventional regions; parse ACPI (MADT, SRAT, FADT, DMAR, HPET); detect topology and NUMA domains; bring up the LAPIC in x2APIC mode (MSR access).
   b. SMP bring-up: broadcast INIT, wait 10 ms, SIPI to the declared trampoline vector, wait 200 us, second SIPI (per the architecture manual). The trampoline is a 16-bit stub at physical 0x8000 (SIPI vector 0x08): it loads the declared GDT, sets CR3 to the kernel PML4 built by ksboot, enables long mode, and jumps to the higher-half `ap_entry`. An AP that does not signal online within 1 s is declared failed per the MADT lapic list; invariant 4 allows the boot to continue with the declared-failure path (the online set at boot is final; no hotplug).
   c. The ksboot identity mapping exists only during ksboot execution; the kernel runs on the ksboot-built PML4 from the first instruction (the CR3 handoff is the jump in step 2; there is no separate ksboot table teardown at kernel runtime).
4. KernelInit: hand the memory map to 10 (spans split into 4 MiB-aligned cores plus edge pools; FrameMeta initialized), retire the boot allocator (terminal state; later use panics), initialize components in the dependency order derived from the component graph (05, 10, 15, 20, 25, 40, 50, 52, 55, 60, 30), attach every device DmaDomain before enabling its controller (50; no identity window), record the layout applied by ksboot.
5. Spawn: mount the root volume, verify the init image, spawn PID 1 with the declared grant set and the boot-config init quota. Timestamps are recorded at each phase boundary into BootRecord and published to the structured log (65).

Boot measurement: the objective is 400 ms from kmain to init spawn on the declared target (row PC-70-1, own objective, device-relative baseline, 90). Bring-up is O(n) over components, O(1) space beyond fixed structures.

**Invariants**
1. Boot phases are monotonic; no phase code runs after its successor begins (enforcement: panic).
2. No component is called before its entry in the init order table; violations panic (enforcement: panic).
3. The boot allocator is unreachable after KernelInit completes (enforcement: panic).
4. Every CPU is online or declared failed before Spawn; the online set is quiescent (enforcement: audit; the 1 s timeout is the bound).
5. ksboot, the kernel, and init are all signature-verified before transfer of control; a failure at any step halts with a declared message (enforcement: panic).
6. Every boot config field is validated against its declared domain before use (enforcement: error; the field rules above are the check).

**Integration Points**
Depends on: 01 (mandatory hardware table), 05 (per-CPU and IST setup), 10 (handoff), 15 (initial PML4, direct map), 40 (MADT, HPET, x2APIC), 50 (DMAR, domain attach), 25 (init spawn), 65 (log publication), 80 (trust store semantics).
Depended on by: every component (init order); 90 (boot objective).
Signatures at the boundary:
```text
fn kmain(handoff: &Handoff) -> Result<(), KErr>
fn ap_entry(cpu: CpuId) -> Result<(), KErr>
```

**Known Limitations**
No CPU or memory hotplug; the online set at boot is final. No suspend, resume, or hibernate in R1. The boot order table is fixed at compile time. If the declared root controller is absent, boot fails with a declared message; the install procedure (above) is the only supported path onto a machine. Recovery boot entries and fallback selection are deferred to R2 (01).
