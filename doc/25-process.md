# Process and Task Management

**Abstract**
This component owns process objects, task objects, handle tables, the executable image loader, and process lifecycle. Inputs are spawn requests with a signed image and granted handles, exit requests, and handle operations. Outputs are running processes, typed handle values, and final teardown.

**Formal Definitions**
```text
Rights       = struct { read: bool, write: bool, grant: bool, transfer: bool }

HandleEntry  = struct {
    gen:      u32,               // generation, monotonic per slot, starts at 1
    obj:      KernelObj,
    rights:   Rights,
}

KernelObj    = enum {
    Task(TaskId),
    Process(ProcessId),
    IoRing(RingId),
    Event(EventId),
    Volume(VolId),
    Socket(SockId),
    MemGrant(GrantId),
}

HandleTable  = struct {
    slots:    Vec<HandleEntry>,    // capacity 4096 per process, fixed
    free:     FifoList<usize>,     // reusable slots
    lock:     RawSpin,             // writers; readers use the epoch below
    epoch:    AtomicU64,           // revocation grace per THPCS 16.12
}

Process      = struct {
    id:        ProcessId,
    as:        AddressSpace,
    tasks:     List<TaskId>,
    table:     HandleTable,
    quota:     Quota,              // frame budget, handle budget
    image:     ImageId,            // signature record retained for audit
}

ImageId      = struct {            // KEF container header digest, verified at load
    alg:       enum { Ed25519 },
    key:       SigningKeyRef,      // trust chain root or delegated key
    digest:    [u8; 32],
}
```
The KEF executable format carries a signature manifest over section records; each section has base, length, permissions, and content digest. A section with `w` and `x` both set fails validation (THPCS 11.2).

**Algorithm**
`process_spawn(path, args, grants)`:
1. Open and fully validate the KEF image: signature over the manifest, per-section digests, permission sanity. Any failure aborts before any mapping is created (rollback-free validation path, CEP-SMT-01 transactionality).
2. Create `Process`, empty AS, handle table.
3. Map sections with their declared perms (exec sections mapped RX, data RW); zero-fill BSS.
4. Create the initial task with entry from the manifest, stack from an anonymous region with a guard page below (THPCS 11.5).
5. Transfer granted handles from the spawner with rights intersected by the spawner's rights on that handle (never widened, `grant` right required).
6. Enqueue the initial task (`20-scheduler.md`).

Handle lookup `table_get(handle)`:
1. Split into `(index, gen)`. Read the slot under the epoch counter; if `gen` matches and the slot is live, take a reference by incrementing the object's refcount under the table lock, then return.
2. A revocation marks the slot dead and advances `epoch`; in-flight lookups complete against the old epoch, finish their operation on the object, and the object is freed only when its refcount drains. Lookup is bounded and non-blocking (THPCS 16.12).

Teardown on exit: stop remaining tasks at safe points, drain wait queues, revoke and free the handle table, unmap the AS (which drops frame references), free the image record. Order is fixed: tasks, then table, then AS. No step can fail; teardown is idempotent per process.

**Invariants**
1. A handle value with a stale generation never resolves; generation is monotonic per slot.
2. Rights are never widened: a transferred or granted handle carries at most the source rights, and `grant` is required to transfer at all.
3. A process begins with exactly the handles passed at spawn; init receives the declared boot set (console, root volume, boot config). There is no ambient authority and no setuid mechanism.
4. Every executable section of every mapping chain traces to a verified signature record; unsigned code never executes.
5. An object is freed only after its refcount drains to zero; a freed object is never reachable from a live handle.
6. Quota enforcement: `alloc` calls on behalf of a process check the frame budget; exceeding it returns `KErr::NoMem` to the caller rather than killing the process. The OOM policy acts only when global free memory falls under the reserve threshold.

**Integration Points**
Depends on: `15-virtual-memory.md` (AS, mappings), `10-frame-allocator.md` (frames, quotas), `20-scheduler.md` (task spawn/stop), `55-filesystem.md` (image read).
Depended on by: `30-syscall-abi.md` (spawn family), `50-io-completion.md` (rings created per process), `60-ipc-sync.md` (handle transfer).
Signatures at the boundary:
```text
fn process_spawn(path: &Path, args: Args, grants: GrantList) -> Result<Handle, KErr>
fn process_exit(code: i32) -> Result<(), KErr>
fn handle_close(h: Handle) -> Result<(), KErr>
fn handle_dup(h: Handle, rights: Rights) -> Result<Handle, KErr>   // rights subset only
```

**Known Limitations**
No debugging or inspection interface in R1 (ptrace-equivalent deferred). No process suspension other than cancellation. `Args` are copied into the new AS once; no copy-on-write argv sharing. Handle table capacity is fixed at 4096; a full table returns `KErr::NoMem` for new handles. The signing trust chain is rooted in the kernel image key store compiled at build time; key rotation requires a kernel rebuild in R1.
