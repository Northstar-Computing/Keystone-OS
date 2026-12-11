# IPC and Synchronization

**Abstract**
This component owns user-facing wait and wake operations, event objects, shared memory grants, and pipes. Inputs are wait calls with timeouts, wake calls, and grant operations. Outputs are completed waits, published wakes, and mapped shared regions.

**Formal Definitions**
```text
WaitBucket  = struct {
    lock:     RawSpin,            // bounded; no allocation under this lock
    waiters:  List<Waiter>,
}

Waiter      = struct {
    task:     TaskId,
    key:      u64,                // hash of the futex word address or event id
    deadline: Option<u64>,
    state:    enum { Waiting, Fired, Cancelled },
}

Event       = struct {
    id:       EventId,
    set:      AtomicBool,         // manual or auto reset per flag
}

Grant       = struct {
    id:       GrantId,
    frames:   Vec<SharedFrame>,   // owned by the granting process
    perm:     Perm,               // never wider than the granter's mapping
    epoch:    u64,                // revocation generation
}
```
Futex buckets: 256 buckets, indexed by a bit-mix of the user address (one bucket per 1/256 of the hash space). The bucket lock is the only lock taken during a futex operation (single-lock discipline, no lock ordering concerns).

**Algorithm**
`wait_compare(addr, expected, timeout)`:
1. Hash the address to a bucket; take the bucket lock.
2. Re-read the user word through a bounded fault-safe accessor; if it differs from `expected`, return `KErr::Again` without parking.
3. Insert a `Waiter`, drop the lock, park the task (`20-scheduler.md`) with the timer armed for the timeout.
4. On wake or timeout, retake the lock, remove the waiter (idempotent if already fired or cancelled), and return.

`wake(addr, count)`: take the bucket lock, fire up to `count` waiters in FIFO order, mark each `Fired`, send wake to each task, drop the lock. The user-side protocol: the mutator performs an atomic RMW with release semantics on the word, then calls `wake`; the kernel-side acquire on bucket access pairs with it (publication protocol documented per THPCS 16.3 and 16.4).

Event objects: `event_set` stores true with a release store, then wakes all waiters on that event id. Auto-reset events fire exactly as many waiters as sets since the last fire. Event handles are waitable; `io_wait` (`50-io-completion.md`) accepts event handles and ring handles in one wait set.

Shared memory grants: `grant_create(frames, perm)` requires the granter to own the frames (own mapping with `w` for a writable grant). `grant_map` maps the frames into the target AS at a chosen vaddr with the grant perm. Revocation (`grant_revoke`) advances the epoch, waits for per-CPU quiescence (each CPU declares quiescent when it passes a safe point or schedules), then drops the granter's references. Bounded by the non-blocking lookup design of `25-process.md`; no grace period is unbounded.

Pipes: a ring buffer over granted frames, capacity 64 KiB default, bounded. A full pipe blocks the writer with a declared timeout; a read wakes writers. Pipe data is copied through the ring once per direction.

**Invariants**
1. A waiter is on exactly one bucket list; removal is idempotent and state transitions are Waiting to Fired or Waiting to Cancelled, never back.
2. No process exits with a waiter still enqueued; teardown drains buckets before freeing the task record.
3. A grant's perm is never wider than the granter's own mapping perm at grant time; revocation removes the mapping before the frames lose their reference.
4. The bucket lock is held only across bounded, non-blocking operations (THPCS 17.2).
5. Wake with a release-published user word is the only documented wake protocol; waking without the paired user-side release is a programming error the kernel does not detect in R1 (documented limitation, not an invariant the kernel enforces).

**Integration Points**
Depends on: `20-scheduler.md` (park, wake), `15-virtual-memory.md` (grant mapping, unmap), `25-process.md` (handles), `10-frame-allocator.md` (SharedFrame).
Depended on by: `50-io-completion.md` (completion waits), `52-network-stack.md` (socket readable events), user-space services.
Signatures at the boundary:
```text
fn wait_compare(addr: UserPtr, expected: u64, timeout: u64) -> Result<WaitOutcome, KErr>
fn wake(addr: UserPtr, count: u32) -> Result<u32, KErr>
fn event_create(auto: bool) -> Result<Handle, KErr>
fn event_set(h: Handle) -> Result<(), KErr>
fn grant_map(h: Handle, at: VAddr) -> Result<(), KErr>
fn grant_revoke(h: Handle) -> Result<(), KErr>
```

**Known Limitations**
No named objects in R1; all IPC objects are reached through handles passed at spawn or transferred with the transfer right. There is no distributed or cross-machine IPC. Futex hashing is fixed at 256 buckets; heavy contention on one bucket is a measured cost, not tuned in R1. The kernel does not verify the user-side release before a wake (the protocol is documented; misuse degrades to a missed wake that the timeout covers).
