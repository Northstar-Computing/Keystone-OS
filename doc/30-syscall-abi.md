# System Call Interface

**Abstract**
This component owns the syscall entry and exit paths, the syscall table, argument validation, the user-mode ABI page, and the error model. Inputs are user-mode `syscall` instructions and reads of the ABI page. Outputs are `Result` values in registers and side effects in kernel components.

**Formal Definitions**
```text
SyscallId   = u32                // stable per ABI version; versions are additive only
RetWord     = u64                // bit 63 clear: value; bit 63 set: KErr code in bits 0..=15

AbiPage     = struct {           // read-only mapping at a fixed published vaddr, RX
    clock_mono:  SeqLock<u64>,   // ns
    clock_real:  SeqLock<u64>,   // ns, step-monotonic
    tsc_hz:      SeqLock<u64>,   // calibrated, invariant-TSC systems only
    cpu_online:  SeqLock<Bitmap>,
    // code entry points for user-mode reads of the above
}

CopyIn      = enum-checked accessor over user memory:
fn copy_in<T>(src: UserPtr, dst: &mut T) -> Result<(), KErr>   // bounds-validated, fault-safe
```
The x86-64 kernel ABI: System V register assignment for arguments (rdi, rsi, rdx, r10, r8, r9), return in rax. The kernel is compiled without a red zone; every entry switches to the per-CPU kernel stack (16 KiB, guard page below). The syscall table is a static array of `fn(UserArgs) -> Result<RetWord, KErr>` built at compile time and mapped read-only.

**Algorithm**
Entry path:
1. `syscall` instruction swaps to the per-CPU kernel stack via the MSR trampoline; `swapgs` sequence per the ABI; interrupts re-enabled after the entry sequence completes.
2. Bounds-check the syscall number against the table; unknown returns `KErr::Invalid` with no other effect.
3. Copy in all user-pointer arguments via `copy_in` with fault-safe fixups: a fault during copy-in returns `KErr::Fault` and the call has not mutated kernel state (transactionality for the entry phase).
4. Invoke the handler. Handlers declare effects and context per THPCS section 6; blocking handlers park the task at a cancellation safe point and re-validate user pointers after any park (a park can be long; the address space does not change under the task, but grants may have been revoked, so post-park revalidation is mandatory).
5. Encode the result; `sysret` path restores user state.

Batch submission for I/O is a single call into `50-io-completion.md` (`io_submit`), not a generic batch of arbitrary syscalls; this bounds the validation cost to one entry per batch.

ABI page publication: the timekeeper (`40-interrupt-time.md`) writes new clock values under the seqlock and publishes with a release store; user readers retry on sequence change. The page is remapped into every AS at spawn time by `25-process.md`; its vaddr is fixed and published in the ABI document, so its presence does not perturb ASLR for other regions.

**Invariants**
1. Every user pointer is validated by `copy_in` or `copy_out` before dereference; no user pointer is retained past syscall return (THPCS 7.5).
2. A syscall that returns an error has either mutated no state or documented non-transactional behavior in its handler contract; handlers without that annotation are verified transactional at entry phase (CEP-SMT-01 PROFILE:TRANSACTIONALITY).
3. The syscall table is immutable after boot; its pages are never writable (THPCS 11.2).
4. The ABI page is never writable from user mode; its code is measured and signed at boot.
5. No syscall handler executes with a spinlock held across a blocking operation (THPCS 17.2), and no handler allocates in interrupt context (it is task context only).

**Integration Points**
Depends on: `20-scheduler.md` (parks, safe points), `15-virtual-memory.md` (copy_in fixups), `40-interrupt-time.md` (ABI page data).
Depended on by: every user-mode component; the compatibility layer in a later milestone wraps these calls.
Signatures at the boundary (stable, additive versioned):
```text
sys_process_spawn, sys_handle_ops, sys_map, sys_unmap, sys_mprotect,
sys_io_submit, sys_io_wait, sys_socket_ops, sys_wait_ops, sys_clock_ops,
sys_getrandom, sys_task_ops, sys_grant_ops
```

**Known Limitations**
The ABI page provides `clock_gettime` and `getcpu` fast paths only; all other calls enter the kernel. There is no vDSO-style variable publication beyond the seqlock fields listed. Blocking handlers hold no user pointers across a park without post-park revalidation; this cost is accepted for revocation safety. `RetWord` encodes errors in a 16-bit space shared by all components; the KErr table is frozen at R1 release and extensions are additive.
