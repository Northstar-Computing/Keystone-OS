# Keystone System Architecture

**Abstract**
This document defines the decomposition of the Keystone operating system into components, the layering rules between them, the declared hardware targets, the release milestones, and the policy that governs performance claims. It is the entry point to the component documents in `doc/`. It consumes the project standards (THPCS-STD-001, CEP-SMT-01, the documentation standard, the product inventory) and produces the component map and the milestone plan used by every other document in this directory.

**Formal Definitions**
A component is a unit with a documented responsibility, a public interface, and a single owning module. The system layering is a strict order over components:

```text
L0 arch        : paging entry, context switch, atomic and barrier primitives, per-CPU areas
L1 kernel core : frame allocator, virtual memory, scheduler, process, interrupt and time
L2 io          : completion rings, NVMe, network stack, filesystem, IPC
L3 user        : init, services, shell, applications
```

Core identifier types used across all components:

```text
CpuId    = u8    // domain 0..63, R1 maximum 64 CPUs
FrameId  = u64   // physical frame number, domain 0..=MAX_PHYS/4096
TaskId   = u64   // monotonic, never reused within a boot
Handle   = u64   // (index:u32, generation:u32); generation is monotonic per slot
PciAddr  = u16   // (bus:8, device:5, function:3)
KErr     = enum { Fault, Invalid, Busy, NoMem, NoEnt, Perm, TimeOut, Again, ... }
```

Declared target matrix (THPCS Appendix K format). Unknown entries remain Unknown until measured; they are never guessed:

| Target ID | CPU | Microarch | ABI | ISA baseline | Extensions | Memory | Status |
|---|---|---|---|---|---|---|---|
| KS-A | Unknown | Unknown | SysV-like, Tether | x86-64-v2 | AVX2, BMI2 (runtime dispatch) | DDR, 2 GiB floor | Pending |
| KS-B | Unknown | Unknown | AAPCS64, Tether | AArch64 v8.4 | LSE, SVE (runtime dispatch) | DDR, 2 GiB floor | Deferred |

Release milestones: R1 (this design) is a multi-user text-console system: full SMP, virtual memory, signed process images, NVMe storage, KS-FS, wired Ethernet, and the security baseline. R2 adds removable media, USB class devices, and power management. R3 adds the graphical desktop, audio, and WiFi. A POSIX compatibility environment is a non-goal for R1 and is tracked as optional per the product inventory section 39.

**Algorithm**
System bring-up order (details in `70-boot.md`): firmware handoff, boot allocator, ACPI parse, SMP bring-up, NUMA domain construction, frame allocator handoff, kernel services, init spawn. Dispatch flow for a synchronous syscall: entry (`30-syscall-abi.md`), validation, component call, result encoding, return. Dispatch flow for device completion: interrupt (`40-interrupt-time.md`), deferred bucket, completion ring publication (`50-io-completion.md`), wake.

**Invariants**
1. Dependencies point strictly downward in the layering. An L2 component never calls an L3 component; an L1 component never calls an L2 component.
2. Every component document in `doc/` follows the seven-section structure of the documentation standard.
3. Every performance-critical component has a row in the performance contract register (`90-performance-contracts.md`) before it is implemented.
4. Every resource has one owner, a defined lifetime, and a defined reclamation condition (THPCS section 4.1).
5. No mapping is simultaneously writable and executable (THPCS section 11.2).
6. Claims of speed appear only as contract rows in the register; no component document contains an unmeasured performance number presented as fact.

**Integration Points**
Depends on: THPCS-STD-001 (`tether standard.md`), CEP-SMT-01 (`verification standard.md`), documentation standard (`doc standards.md`), product inventory (`OS requirements.md`).
Depended on by: every component document in `doc/`; the release process defined by THPCS Part XIII.

Product inventory coverage for R1 (section numbers refer to `OS requirements.md`):

| Inventory area | Sections | R1 disposition |
|---|---|---|
| Platform, kernel, memory, syscalls, security | 1, 3, 4, 5 | Designed here |
| Boot and recovery | 2 | Boot designed; recovery environment deferred to R2 |
| Drivers (PCIe, NVMe, Ethernet class) | 6, 7 | Designed subset; other classes deferred to R2 |
| Storage and filesystem | 8, 9 | Designed (KS-FS) |
| Networking (wired) | 10 | Designed subset |
| Graphics, input, audio | 11, 12, 13 | Deferred to R3 per inventory section 41 guidance |
| IPC | 15 | Designed |
| Executable loading, ABI | 16 | Designed (KEF loader); C runtime is a non-goal for R1 |
| Services, accounts | 18, 19 | Init and service manager designed; full account UI deferred to R3 |
| Shell | 20 | Text console shell in R1 |
| Packaging, updates | 23, 33 | Signed image model in R1; update service deferred to R2 |
| Virtualization, containers | 26 | Non-goal R1 |
| Diagnostics | 31 | Structured log and boot record in R1 |
| Testing and qualification | 35 | Specified in `90-performance-contracts.md` |

**Known Limitations**
R1 supports exactly one architecture (x86-64). The AArch64 profile (KS-B) is deferred; THPCS section 21.2 applies when it is started. R1 has no CPU hotplug, no memory hotplug, no suspend or resume, and a maximum of 64 CPUs. The target matrix CPU column is Unknown until reference hardware is procured; all timing objectives in the register are therefore objectives, not measurements, and are marked Unknown per THPCS section 51.
