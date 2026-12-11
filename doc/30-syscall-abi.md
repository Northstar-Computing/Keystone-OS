# System Call Interface

**Abstract**
This component owns the syscall entry and exit paths, the syscall table, argument validation, the user-mode ABI pages, and the error model. Inputs are user-mode `syscall` instructions and reads of the ABI pages. Outputs are `Result` values in registers and side effects in kernel components.

**Formal Definitions**
```text
SyscallId   = u32                // stable per ABI version; versions are additive only
RetWord     = u64                // bit 63 clear: value; all successful values are below
                                 // 2^63, a declared part of the ABI (R1-R3-1).
                                 // bit 63 set: KErr in bits 0..=15; bits 16..62 are zero
ReadySet    = u64                // at most a 63-bit mask over the wait set; wait sets
                                 // larger than 63 rings are rejected with KErr::Invalid

AbiData     = struct {           // fixed vaddr 0x0000_5000_0000_0000, user mapping R;
                                 // kernel RW alias of the same frames, registered in the
                                 // unsafe operation register; never executable (R1-R3-3)
    clock_mono:  SeqLock<u64>,   // ns
    clock_real:  SeqLock<u64>,   // ns, step-monotonic
    tsc_hz:      SeqLock<u64>,   // calibrated at boot; invariant TSC is mandatory (01)
    cpu_online:  SeqLock<Bitmap>,
}
AbiCode     = struct {           // fixed vaddr 0x0000_5000_0000_1000, user mapping RX;
                                 // content covered by the kernel image signature;
                                 // never writable through any mapping after boot
    entry_clock_read:  fn() -> u64,
    entry_getcpu:      fn() -> CpuId,
}
```
The x86-64 kernel ABI: System V argument registers (rdi, rsi, rdx, r10, r8, r9), return in rax. Preserved across the boundary: all GPRs except rax, rcx, r11; vector state follows the declared convention's volatile rules. The kernel is compiled without a red zone. The syscall table is a static array built at compile time, mapped read-only, immutable after boot (W^X).

**Algorithm**
Entry contract (normative, R1-R3-2):
1. The `syscall` instruction transfers to the LSTAR stub. The stub performs swapgs first, loads the per-CPU kernel stack pointer from the GS base (the instruction itself does not switch stacks), aligns RSP to 16 bytes, publishes per-CPU current-task state, and enables interrupts at a declared instruction boundary (the sti point is after the per-CPU publication; FMASK clears IF, DF, and AC on entry).
2. Bounds-check the syscall number; unknown returns `KErr::Invalid` with no other effect. More than six arguments: read from the saved user RSP through the fault-safe accessor, or reject with `KErr::Invalid` for handlers that do not declare the extension.
3. Validate user memory with `copy_in` and `copy_out` (fault-safe accessors): SMAP is active, so the kernel brackets every accessor with STAC and CLAC within the bounds of the single access; no user pointer is retained past syscall return (THPCS 7.5); no validation result survives a park or an accessor call (R1-R3-5). A park can be long; the address space can change under the task through grant revocation and sibling unmap while it is parked, so all user pointers are revalidated after any park (R1-R1-20).
4. Invoke the handler. Handlers declare effects and context per THPCS 6; blocking handlers park at a cancellation safe point (20) and revalidate on wake.
5. Encode the result; the exit path restores RCX and R11 from the saved user state, checks the restored RIP for canonicality, and executes sysret. Unwinding across the boundary is prohibited: a panic in a handler is a kernel panic (no-unwind policy).
6. The NMI window is tolerated by the entry-depth flag (05): the NMI handler must operate correctly in either GS state.

Entry-phase transactionality: a fault during validation returns `KErr::Fault` with no kernel state mutated; handlers without a non-transactional annotation must be verified transactional at entry phase before they are declared conformant (obligation form; verified in 92 row VP-30-1) (R1-R4-15).

Batch submission for I/O is a single call into 50; there is no generic multi-syscall batch.

ABI page publication (R1-R3-3): the timekeeper (40) writes new values under each field's seqlock: store odd, write fields, store even with release. User readers on the code page acquire-load the sequence, read fields, re-check, and retry on change or odd.

Cost: trivial non-blocking call O(1); validation O(1) per pointer with the copy cost O(len).

**Invariants**
1. Every user pointer is validated by a fault-safe accessor at the point of use; no user pointer is retained past syscall return (enforcement: audit, checked by the assembly audit checklist).
2. A syscall that returns an error has mutated no state or carries a documented non-transactional annotation verified before conformance (enforcement: error; 92 row VP-30-1).
3. The syscall table and the ABI code page are never writable after boot (enforcement: panic; W^X).
4. The ABI data page is never writable from user mode and never executable in any mapping (enforcement: panic).
5. Handlers execute in task context only; none allocates in interrupt context (enforcement: audit).

**Integration Points**
Depends on: 20 (parks, safe points), 15 (copy fixups), 40 (ABI data), 05 (entry trampoline state, fences), and composes 25 (spawn), 50 (io_submit, io_wait), 52 (socket ops), 55 (file ops), 60 (wait and grant ops), 80 (getrandom) at the handler table (R1-R5-14).
Depended on by: user space (65) and every user program.
Signatures at the boundary (stable, additive versioned):
```text
sys_process_spawn, sys_handle_ops, sys_map, sys_unmap, sys_mprotect,
sys_io_submit, sys_io_wait, sys_socket_ops, sys_wait_ops, sys_clock_ops,
sys_getrandom, sys_task_ops, sys_grant_ops
```

**Known Limitations**
The ABI pages provide `clock_gettime` and `getcpu` fast paths only. The error encoding reserves bits 16..62 as zero; a future subcode space requires an ABI version bump. Blocking handlers revalidate after every park; this cost is accepted for revocation safety. The over-six-argument extension is opt-in per handler and rejects by default.
