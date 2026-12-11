# Boot Chain

**Abstract**
This component owns the transition from platform firmware to a running kernel with all CPUs online and the first user process spawned. Inputs are the UEFI environment, the ACPI tables, and the kernel image. Outputs are an initialized kernel, a populated frame allocator, and the init process.

**Formal Definitions**
```text
BootPhase   = enum { Firmware, Ksboot, Early, KernelInit, Spawn }   // monotonic, never regresses

BootRecord  = struct {
    t_firmware: u64,              // ms at ExitBootServices
    t_kmain:    u64,              // ms at kernel entry
    t_smp:      u64,              // ms at last AP online
    t_init:     u64,              // ms at init spawn
    hw:         BootHw,           // memory map digest, CPUID summary, ACPI table digests
}

KsbootConfig = struct {
    kernel_path:  Path,
    root_volume:  PciAddr,        // declared NVMe controller for the root volume
    housekeeping: Bitmap,        // default CPU 0
}

InitGrants  = struct {           // the complete authority set handed to init
    console:  Handle,
    root_vol: Handle,
    cfg:      Handle,             // boot config file, read-only
}
```
`ksboot` is a signed UEFI application; the kernel image is a signed KIF container. Both signatures chain to the Secure Boot key store; the boot is refused if verification fails.

**Algorithm**
1. Firmware hands control to `ksboot` (UEFI boot entry). `ksboot` loads the KIF kernel image, verifies its Ed25519 signature chain against the Secure Boot enrolled keys, locates the declared root volume controller, and reads the boot config.
2. `ksboot` exits boot services with the firmware memory map, installs an identity mapping plus a higher-half mapping for the kernel image, and jumps to `kmain` at the higher-half entry.
3. Early phase (boot context, THPCS 15.5): parse the UEFI memory map; build the boot allocator over free conventional regions; parse ACPI (MADT, SRAT, FADT, HPET); detect CPU topology and NUMA domains; bring up the LAPIC in x2APIC mode.
4. SMP bring-up: broadcast INIT-SIPI-SIPI to application processors per the MADT; each AP builds its per-CPU area, sets its stack from the boot allocator, and parks in the scheduler waiting for the init release.
5. KernelInit: hand the boot regions to the frame allocator (`10-frame-allocator.md`), retire the boot allocator (state flips to a terminal value; later use panics), initialize L1 and L2 components in dependency order (a fixed table declared in this document: allocator, VM, irq, time, scheduler, process, io, fs, net), enable KASLR re-randomization of the kernel base (done in `ksboot` before jump; the kernel records the final layout).
6. Spawn: mount the root volume, verify the init image, spawn PID 1 with `InitGrants`. Timestamps are recorded at each phase boundary into `BootRecord` and published to the structured log.

Boot measurement: the boot objective is 400 ms from `kmain` to init spawn on the declared target (an objective, Unknown until measured; recorded in the performance register).

**Invariants**
1. Boot phases are monotonic; no phase code runs after its successor begins.
2. No component is called before its entry in the init order table; violations panic.
3. The boot allocator is unreachable after KernelInit completes (terminal state, panic on use).
4. Every CPU is online or declared failed before Spawn; init runs only when the online set is quiescent.
5. The kernel image, ksboot, and init image are all signature-verified before transfer of control; a failure at any verification step halts with a declared message.

**Integration Points**
Depends on: platform firmware (UEFI 2.5+ services), ACPI 6.x tables, `00-architecture.md` targets.
Depended on by: every component (init order), `10-frame-allocator.md` (memory map), `40-interrupt-time.md` (MADT, HPET), `25-process.md` (init spawn).
Signatures at the boundary:
```text
fn kmain(handoff: &Handoff) -> Result<(), KErr>          // kernel entry from ksboot
fn ap_entry(cpu: CpuId) -> Result<(), KErr>              // per-AP entry
```

**Known Limitations**
No CPU or memory hotplug; the online set at boot is final. No suspend, resume, or hibernate in R1. The boot order table is fixed at compile time; runtime reordering is not supported. If the declared root controller is absent, boot fails with a declared message (no fallback scan). Recovery and fallback selection (a second boot entry) is deferred to R2 per the coverage table in `00-architecture.md`.
