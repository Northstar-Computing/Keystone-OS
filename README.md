### Keystone OS

Keystone OS is implemented only in the Tether programming language (Tether compiler, pinned revision 38641c00825f3eca484f920729c60fb377e63cc9d61602114cc2398c723137c6, 2026-12-07). Verification uses automated theorem proving, SMT solving per CEP-SMT-01, and interactive theorem proving per the THPCS verification architecture.

https://github.com/axiomzero2/tether-compiler

### Status

Design phase. Component specifications live in `doc/`. Revision history is
the commit log. Adversarial review records are maintained by the spec owner
outside the repository and are the revision authority. The review protocol is
`doc/95-review-protocol.md`.
R1 is an engineering milestone: a single-operator, multi-process,
capability-isolated text-console system.

### Standards

- `tether standard.md` (THPCS-STD-001): engineering standard for Tether and unsafe assembly
- `verification standard.md` (CEP-SMT-01): property-directed bounded SMT verification
- `doc standards.md`: documentation structure and style
- `OS requirements.md`: product inventory used for scope and coverage

### Document index

| Document | Component |
|---|---|
| `doc/00-architecture.md` | System architecture and layering |
| `doc/01-scope.md` | Scope, targets, milestones, coverage |
| `doc/05-arch-primitives.md` | Architecture primitives (L0) |
| `doc/10-frame-allocator.md` | Physical frame allocator |
| `doc/15-virtual-memory.md` | Virtual memory manager |
| `doc/20-scheduler.md` | Scheduler |
| `doc/25-process.md` | Process and task management |
| `doc/30-syscall-abi.md` | System call interface |
| `doc/40-interrupt-time.md` | Interrupts and time |
| `doc/50-io-completion.md` | I/O completion model |
| `doc/52-network-stack.md` | Network stack |
| `doc/55-filesystem.md` | KS-FS filesystem |
| `doc/60-ipc-sync.md` | IPC and synchronization |
| `doc/65-user-space.md` | Init, console, shell, services, structured log |
| `doc/70-boot.md` | Boot chain and installation |
| `doc/80-security.md` | Security baseline |
| `doc/90-performance-contracts.md` | Performance contract register |
| `doc/91-test-qualification.md` | Test and qualification infrastructure |
| `doc/92-verification-plan.md` | Verification plan and dependency register |
| `doc/95-review-protocol.md` | Design review protocol |

### Scope

R1 is a single-operator, multi-process, capability-isolated text-console system:
full SMP, virtual memory, signed process images, NVMe storage, KS-FS, wired
Ethernet, and the security baseline. Graphics, audio, WiFi, removable media,
accounts, and updates are later milestones; see `doc/01-scope.md` for the full
coverage table. License: Apache 2.0 (see `LICENSE`).
