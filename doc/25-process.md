# Process and Task Management

**Abstract**
This component owns process objects, task objects, handle tables, the executable image loader (KEF), and process lifecycle including teardown. Inputs are spawn requests with a signed image, granted handles, and a quota; exit requests; and handle operations. Outputs are running processes, typed handle values, and final teardown.

**Formal Definitions**
```text
Rights       = struct { read: bool, write: bool, transfer: bool }
// transfer gates every handle pass to another process: spawn-time grants and live
// transfers (unified rule, R1-R4-7); there is no separate grant right

HandleEntry  = struct {
    gen:      u64,               // 48-bit generation, monotonic per slot from 1;
                                 // a slot is retired permanently when gen reaches 2^31
                                 // (table exhaustion then returns KErr::NoMem) (R1-R4-6)
    obj:      KernelObj,
    rights:   Rights,
}

KernelObj    = enum {
    Task(TaskId), Process(ProcessId), IoRing(RingId), Event(EventId),
    Volume(VolId), Socket(SockId), MemGrant(GrantId),
}

HandleTable  = struct {
    slots:    Vec<HandleEntry>,    // capacity 4096
    free:     FifoList<usize>,
    epoch:    AtomicU64,           // revocation grace (THPCS 16.12)
}

Process      = struct {
    id:        ProcessId,
    as:        AddressSpace,
    tasks:     List<TaskId>,
    table:     HandleTable,
    quota:     FrameQuota,         // default 16384 frames (64 MiB), range 256..=1 MiB
                                  // frames; set at spawn: child quota is a spawn
                                  // parameter deducted from the spawner's remaining
                                  // quota, init's comes from boot config (R1-R5-19)
    charged:   AtomicI64,          // frames charged to this process: its own mappings,
                                  // pins, and page-cache frames faulted by it (R1-R4-4)
    image:     ImageId,
}

ImageSource  = trait {            // breaks the 25-to-55 dependency cycle (R1-R5-1);
                                 // 30 supplies fs_read from 55 at the composition point
    fn section_read(id: FileId, off: u64, buf: &mut [u8]) -> Result<u32, KErr>;
}

ImageId      = struct {           // KEF signature record, retained for audit
    alg:       enum { Ed25519 },
    key:       SigningKeyRef,      // ksboot-embedded root or delegated key (80)
    digest:    [u8; 32],
}
```
KEF format (one grammar for user images; KIF is the kernel section-set variant, 00). Every permission-class boundary is 4 KiB aligned; sections are position-independent and a loader-applied bias relocates them (no relocation table):

```text
KEF = struct {
    magic:     u64,
    version:   u32,              // additive
    entry:     u32,              // entry offset within the code section
    sections:  Vec<Sec>,         // base, len, perm, digest; w and x never both set
    manifest:  Ed25519 signature over the section table and digests
}
```

**Algorithm**
`process_spawn(img: &dyn ImageSource, path, args, grants, quota)`:
1. Read and fully validate the KEF image through ImageSource: signature over the manifest, per-section digests, permission sanity, alignment. Any failure aborts before any mapping is created (transactionality; verified in 92 row VP-25-1).
2. Create Process, empty AS, handle table; remap the ABI pages (data page R, code page RX, 30) at their fixed vaddrs.
3. Copy every verified section into private anonymous frames charged to the process quota, then map with the declared perms intersected with rw: exec sections RX from the private copy, data sections RW from the private copy, BSS zero-filled (R1-R2-10, R1-R4-1: images never alias the page cache).
4. Apply a randomized load bias (user ASLR): code, data, stack, and heap regions are placed at randomized bases; the fixed ABI pages are excluded. The bias is drawn from the DRBG (80); if the DRBG is not yet seeded, spawn blocks until it is (R1-R4-10).
5. Create the initial task with the manifest entry; stack anonymous with a guard page below (THPCS 11.5).
6. Transfer granted handles from the spawner with rights intersected by the spawner's rights; every grant, spawn-time or live, requires the transfer right on the source handle.
7. Enqueue the initial task (20).

Handle lookup `table_get(handle)`, lock-free (R1-R1-21):
1. Split into (index, gen). Read the slot; if gen matches and the slot is live, increment the object refcount atomically, then recheck the generation; if the generation changed, undo the increment and retry. Bounded, non-blocking in the THPCS 16.10 sense (bounded waiting, not wait-free).

Teardown on exit, fixed order, idempotent (R1-R2-7):
1. Stop remaining tasks at safe points (20); cancellation unwinds kernel operations.
2. Cancel outstanding I/O: cancel rings, wait for completions; on timeout take the device reset path (50) before unmapping.
3. Revoke grants this process created: enumerate recorded grantee mappings, unmap via shootdown, drop references after acks (60).
4. Revoke and free the handle table; drain wait queues.
5. Unmap the AS: drops mapping references for Anon and File; whole page-table tree freed; PCID flushed by shootdown (15).
6. Free the image record; return charged frames to the pool.

Handle lookup is O(1); spawn is O(image size) for the copy, O(sections log sections) for validation; teardown is O(slots + mappings). Space: O(table capacity + image size + quota).

**Invariants**
1. A handle value with a stale generation never resolves; generation is monotonic per slot and the slot retires at gen 2^31 (enforcement: construction-enforced).
2. Rights are never widened: a transferred handle carries at most the source rights, and the transfer right is required for every grant, spawn-time or live (enforcement: error KErr::Perm).
3. A process begins with exactly the handles passed at spawn; init receives the declared boot set (console, root volume, boot config). No ambient authority; no setuid mechanism (enforcement: construction-enforced).
4. Every executable mapping traces to a verified image record held by this process; unsigned code never executes; image sections are private copies, never page-cache aliases (enforcement: audit; 80 restates as its invariant 2).
5. An object is freed only after its refcount drains to zero (enforcement: construction-enforced).
6. Quota enforcement: allocations on behalf of a process check the frame budget and the charged counter; exceeding them returns KErr::NoMem to the caller, never a kill (enforcement: error).
7. Teardown completes without waiting on unbounded device behavior: the reset path bounds the wait (enforcement: audit; 50 owns the bound).

**Integration Points**
Depends on: 15 (AS, mappings), 10 (frames, quotas), 20 (task spawn, stop, safe points), 55 (via ImageSource at 30's composition point only), 60 (handle transfer), 30 (ABI pages).
Depended on by: 30 (spawn family composition), 50 (rings, in-flight teardown), 52 (socket handles), 55 (volume handles, image reads for audit), 60 (handle transfer), 80 (quota accounting).
Signatures at the boundary:
```text
fn process_spawn(img: &dyn ImageSource, path: &Path, args: Args,
                  grants: GrantList, quota: FrameQuota) -> Result<Handle, KErr>
fn process_exit(code: i32) -> Result<(), KErr>
fn handle_close(h: Handle) -> Result<(), KErr>
fn handle_dup(h: Handle, rights: Rights) -> Result<Handle, KErr>   // rights subset only
```

**Known Limitations**
No debugging or inspection interface in R1. Args are copied into the new AS once. Handle table capacity is fixed at 4096 with slot retirement; effective capacity decays negligibly. Key rotation requires a rebuild; delegated key revocation is by compiled-in list updated on rebuild (80). The private-copy image load costs one copy per load, charged to the quota; this is the accepted price of removing the page-cache alias for code (R1-R4-1).
