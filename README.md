### keystone OS
is made ONLY by the tether programming language, ATP, SMT, AND ITP solvers.

https://github.com/axiomzero2/tether-compiler

### Status

Design phase. The component specifications live in `doc/`. Revision history and
adversarial review records live in `reviews/`. The review protocol is
`doc/95-review-protocol.md`.

### Standards

- `tether standard.md` (THPCS-STD-001): engineering standard for Tether and unsafe assembly
- `verification standard.md` (CEP-SMT-01): property-directed bounded SMT verification
- `doc standards.md`: documentation structure and style
- `OS requirements.md`: product inventory used for scope and coverage

### Document index

| Document | Component |
|---|---|
| `doc/00-architecture.md` | System architecture, targets, coverage |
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
| `doc/70-boot.md` | Boot chain |
| `doc/80-security.md` | Security baseline |
| `doc/90-performance-contracts.md` | Performance contract register |
| `doc/95-review-protocol.md` | Design review protocol |

### Scope

R1 is a multi-user text-console system: SMP, virtual memory, signed process
images, NVMe storage, KS-FS, wired Ethernet, and the security baseline.
Graphical desktop, audio, WiFi, and removable media are later milestones.
