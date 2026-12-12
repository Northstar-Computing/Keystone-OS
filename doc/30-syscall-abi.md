# System Call Interface

**Abstract**
This component owns the syscall entry and exit paths, the syscall table, argument validation, the user-mode ABI pages, and the error model. Inputs are user-mode `syscall` instructions and reads of the ABI pages. Outputs are `Result` values in registers and side effects in kernel components.

**Formal Definitions**
```text
SyscallId   = u32                // stable per ABI version; versions are additive only
RetWord     = u64                // bit 63 clear: value; all successful values are below
                                 // 2^63, a declared part of the ABI. bit 63 set: KErr in
                                 // bits 0..=15; bits 16..62 are zero
ReadySet    = u64                // at most a 63-bit mask over the wait set; wait sets
                                 // larger than 63 rings are rejected with KErr::Invalid

AbiData     = struct {           // at ABI_DATA_VA (00), user mapping R; kernel RW alias
                                 // of the same frames, registered in the unsafe
                                 // operation register; never executable
    clock_mono:  SeqLock<u64>,   // ns
    clock_real:  SeqLock<u64>,   // ns, step-monotonic
    tsc_hz:      SeqLock<u64>,   // calibrated at boot; invariant TSC is mandatory (01)
    tsc_readout: SeqLock<TscReadout>, // {tsc_base: u64, mono_base: u64, mult: u64}, one
                                 // reciprocal pair (shift 32) per timekeeper pass; the
                                 // user-mode fast path computes mono = mono_base +
                                 // (rdtscp() - tsc_base) * mult >> 32 inline in the 65
                                 // runtime: one acquire-load of the sequence, one
                                 // RDTSCP, re-check, retry on change or odd (R7-R3-3);
                                 // monotonicity is preserved because per-CPU TSC is
                                 // non-decreasing and resync is forward-only (40), and
                                 // multiplication by a positive constant is monotone
                                 // the delta (rdtscp()-tsc_base) is computed signed
                                 // and clamped at zero: a reader CPU up to
                                 // SKEW_TOLERANCE (200 ns, 40 invariant 1) behind the
                                 // housekeeping publication TSC yields zero, never a
                                 // wrapped u64 (R9-R3-1); below the product bound: the
                                 // u64 product (rdtscp()-tsc_base)*mult fits only when
                                 // the elapsed time since tsc_base is below 2^32 ns; the readout is
                                 // republished every TIMEKEEPER_INTERVAL (1 ms, three
                                 // orders inside the bound) and the timekeeper rebases
                                 // tsc_base at every publication, so a readout ages
                                 // at most one interval plus bounded scheduling delay
                                 // on a live system (R8-R3-1, R9-R3-2)
    cpu_online:  SeqLock<Bitmap>,
}
AbiCode     = struct {           // at ABI_CODE_VA (00), user mapping RX; covered by the
                                 // kernel image signature; never writable through any
                                 // mapping after boot
    entry_clock_read:  fn() -> u64,
    entry_getcpu:      fn() -> CpuId,
}
```
The x86-64 kernel ABI: System V argument registers (rdi, rsi, rdx, r10, r8, r9), return in rax. Preserved across the boundary: all GPRs except rax, rcx, r11; vector state follows the declared convention's volatile rules. The kernel is compiled without a red zone. The syscall table is a static array built at compile time, mapped read-only, immutable after boot (W^X). The MsrSet values (STAR, LSTAR, SFMASK, KERNEL_GS_BASE) are declared in 05 and programmed at bring-up (R2-R3-5). Ordering claims in this document follow the 05 per-profile rule (R2-R3-12).

**Algorithm**
Entry contract (normative):
1. The `syscall` instruction transfers to the LSTAR stub. The stub performs swapgs first, loads PerCpu.cur_kstack, the current task's kernel stack top (R4-R3-7), from the GS base (the instruction itself does not switch stacks; RSP is 16-aligned by construction — 05 cur_kstack — so the stub performs no alignment arithmetic, R8-R3-6), publishes per-CPU current-task state, and enables interrupts at a declared instruction boundary (the sti point is after the per-CPU publication; FMASK clears IF, DF, and AC on entry).
2. Bounds-check the syscall number; unknown returns KErr::Invalid with no other effect. More than six arguments: read from the saved user RSP through the fault-safe accessor, or reject with KErr::Invalid for handlers that do not declare the extension.
3. Validate user memory with the fault-safe accessors owned by 15 (copy_in and copy_out): SMAP is active, so the kernel brackets every accessor with STAC and CLAC within the bounds of the single access; batch accessors (copy_in_batch, copy_out_batch, owned by 15) bracket one contiguous validated batch with a single STAC/CLAC pair while per-entry #PF fixup granularity is retained (FixupTbl recovery is per entry, independent of bracket width); single-word accessors keep the per-access bracket; the residual wider AC window is recorded in the 80 speculative-execution exception record (R7-R3-2). no user pointer is retained past syscall return (THPCS 7.5); no validation result survives a park or an accessor call. A park can be long; the address space can change under the task through grant revocation and sibling unmap while it is parked, so all user pointers are revalidated after any park (R6-R1-2, R6-R5-1).
4. Invoke the handler. Handlers declare effects and context per THPCS 6; blocking handlers park at a cancellation safe point (20) and revalidate on wake. The sys_clock_ops handler contract (R10-R4-6): the handler validates the step value against 40's CLOCK_ADJUST_MAX at entry, rejecting out-of-range and negative values with KErr::Invalid before any state change (the bound's normative owner is 40; the entry check is the caller-visible contract). The sys_grant_ops handler contract: grant_create takes an address-space range in the caller's AS; the kernel (60) validates the range against the caller's region records under the AS lock (not raw PTEs), requires every covered page to lie in a user-kind region with the required perm, and retains per frame (R2-R2-3, R4-R4-3).
5. Exit contract (R2-R3-1): restore the saved user RSP, perform the last per-CPU access, then swapgs, then the sysret sequence: restore RCX and R11 from the saved user state, check the restored RIP for canonicality and execute sysret; a non-canonical restored RIP does not execute sysret: the stub routes to the 40 task-termination path (KErr::Fault plus audit event) with GS state restored per the two-interval rule on the continuation branch; on the task-termination branch no exit swapgs is performed — KGSB retains the terminated task's base, dead-but-unread per 05's carve-out, and the next context_switch_core overwrites it before any ring-3 return before any ring-3 return (R8-R3-11, R9-R3-3; 05 invariant 5), the task-termination branch being the only sanctioned failure branch on the exit path; the check itself is mandatory for soundness, since sysret with a non-canonical RCX raises #GP in ring 0, the CVE-2014-8139 class (R7-R3-1). Unwinding across the boundary is prohibited: a panic in a handler is a kernel panic (no-unwind policy).
6. The NMI window needs no tolerance mechanism: the 05 NMI path is GS-free end to end, so the interrupted GS state is preserved by construction (R3-R3-3). User-mode GS is unspecified in R1: there is no user GS API; the kernel preserves the task's user GS base in TaskCtx (05).

Entry-phase transactionality: a fault during validation returns KErr::Fault with no kernel state mutated; handlers without a non-transactional annotation must be verified transactional at entry phase before they are declared conformant (obligation form; 92 row VP-30-1).

Batch submission for I/O is a single call into 50; there is no generic multi-syscall batch.

ABI page publication: the timekeeper (40) supplies values; this component's publication routine writes each field under its seqlock: store odd, write fields, store even with release. User readers of the data page fields acquire-load the sequence, read fields, re-check, retry on change or odd; the entry_clock_read code-page entry point remains as a compatibility veneer for one ABI version, with the inline readout sequence as the documented fast path (R7-R3-3, R7-R3-7).

Cost: trivial non-blocking call O(1); validation O(1) per pointer with copy cost O(len); batch accessors amortize the STAC/CLAC pair over the batch (R7-R3-2). Algorithm complexity otherwise not applicable beyond these statements.

**Invariants**
1. Every user pointer is validated by a fault-safe accessor at the point of use; no user pointer is retained past syscall return (enforcement: audit, checked by the Tether source audit, THPCS 49).
2. A syscall that returns an error has mutated no state or carries a documented non-transactional annotation verified before conformance (enforcement: error; 92 row VP-30-1).
3. The syscall table and the ABI code page are never writable after boot (enforcement: panic; W^X).
4. The ABI data page is never writable from user mode and never executable in any mapping (enforcement: panic).
5. Handlers execute in task context only; none allocates in interrupt context (enforcement: audit).
6. Every syscall that returns to its caller exits through the exit swapgs (the task-termination branch performs no exit swapgs: KGSB is dead-but-unread per 05 invariant 5 and the next context_switch_core overwrites it before any ring-3 return; R10-R3-5), before sysret; GS.base in ring 3 never holds the kernel per-CPU base (enforcement: panic; R2-R3-1).

**Integration Points**
Depends on: 15 (accessors, copy fixups, mmap family), 20 (parks, safe points), 40 (ABI data values, getrandom), 25 (spawn family composition, ABI page remap data from 00), 50 (io_submit, io_wait), 52 (socket ops), 55 (file ops; supplies 25's ImageSource implementation at the composition point), 60 (wait and grant ops), 05 (entry trampoline, MsrSet, fences).
Depended on by: 65 (the runtime's syscall wrappers), 70 (init, bring-up call)
Signatures at the boundary (stable, additive versioned):
```text
sys_process_spawn, sys_handle_ops, sys_map, sys_unmap, sys_mprotect,
sys_io_submit, sys_io_wait, sys_socket_ops, sys_wait_ops, sys_clock_ops,
sys_getrandom, sys_task_ops, sys_grant_ops
```

**Known Limitations**
The ABI pages provide clock_gettime and getcpu fast paths only. The error encoding reserves bits 16..62 as zero; a future subcode space requires an ABI version bump. Blocking handlers revalidate after every park; this cost is accepted for revocation safety. The over-six-argument extension is opt-in per handler and rejects by default.
