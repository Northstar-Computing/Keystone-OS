# IPC and Synchronization

**Abstract**
This component owns user-facing wait and wake operations, event objects, shared memory grants, and pipes. Inputs are wait calls with timeouts, wake calls, and grant operations. Outputs are completed waits, published wakes, and mapped shared regions.

**Formal Definitions**
```text
Grant       = struct {
    id:       GrantId,            // owned here (00)
    frames:   Vec<FrameId>,       // references held by this grant object only;
                                  // mappings hold none
    perm:     Perm,               // r and w only in R1; x is never granted
    epoch:    u64,                // revocation generation
    dead:     AtomicBool,
    mappings: Vec<(ProcessId, VRange)>,  // recorded by grant_map under the grant lock;
                                         // a target may map one grant at several vaddrs,
                                         // all recorded
}

Event       = struct {
    id:       EventId,            // owned here (00)
    set:      AtomicBool,         // manual or auto reset per flag
}

WaitBucket  = struct {
    lock:     RawSpin,            // bounded; no allocation under this lock
    waiters:  List<Waiter>,
}
Waiter      = struct {
    task:     TaskId,
    key:      u64,
    deadline: Option<u64>,
    state:    enum { Waiting, Fired, Cancelled },
}
```
256 futex buckets indexed by a bit-mix of the user address. The bucket lock is the only lock in a futex operation.

**Algorithm**
`wait_compare(addr, expected, timeout)`:
1. Hash the address to a bucket; take the bucket lock.
2. Re-read the user word through a bounded fault-safe accessor; a difference from `expected` returns `KErr::Again` without parking.
3. Insert a Waiter, drop the lock, park the task (20) with the timer armed for the timeout.
4. On wake or timeout, retake the lock, remove the waiter (idempotent when already Fired or Cancelled), and return.

`wake(addr, count)`: take the bucket lock, fire up to count waiters FIFO, mark each Fired, wake each task, drop the lock. User-side protocol: the mutator performs an atomic RMW with release semantics on the word, then calls wake; the kernel-side acquire on bucket access pairs with it (THPCS 16.3, 16.4). The kernel does not verify the user-side release; misuse degrades to a missed wake covered by the timeout (documented limitation, 60 invariant 5 class).

Grant lifecycle:
1. `grant_create(as, range, perm)` (R2-R2-3): the interface takes a range in the granter's address space, not raw frame numbers. The kernel walks the granter's page tables (15), requires every covered page to be mapped by the granter with the required perm, retains one reference per frame (10), and records the frames in the grant object. perm is r and w only; a w grant requires a writable mapping in the granter's AS.
2. `grant_map`: under the grant lock, validate the epoch against the current generation, install the mapping in the target AS, record (target, range) in the grant's mappings list. A concurrent `grant_revoke` holds the same lock, so a racing map either completes before the epoch advance and is torn down by the revoke, or fails.
3. `grant_revoke`: under the grant lock, advance the epoch and set dead; enumerate the recorded mappings; unmap each through the 15 shootdown path; after every invalidation acknowledgement, drop the grant's references. The quiescence wait is bounded by the 10 ms safe-point interval declared in 20 (maximum safe-point interval; the wait needs one increment of quiesce_gen per CPU).

Pipes: ring buffer over granted frames, capacity 64 KiB default. The writer's blocking wait carries a per-call timeout parameter: default 5000 ms, range 0..=60000 ms, unit ms, settable at pipe creation; expiry returns `KErr::TimeOut` with no data consumed (R1-R4-21). A read wakes writers.

Cost: bucket operations O(1) amortized (list insert and removal O(1)); grant revoke O(mappings) plus the shootdown. Space: O(waiters) per bucket, O(mappings) per grant.

**Invariants**
1. A waiter is on exactly one bucket list; state transitions are Waiting to Fired or Waiting to Cancelled, never back (enforcement: construction-enforced).
2. No process exits with a waiter still enqueued; teardown drains buckets before freeing the task record (enforcement: audit; 25 step 4).
3. A grant's perm is r and w only, never wider than the granter's own mapping perm at grant time; a revoke removes every recorded mapping before the references drop (enforcement: construction-enforced under the grant lock).
4. The bucket lock is held only across bounded, non-blocking operations (enforcement: audit).
5. The wake protocol pairs with a user-side release; an unpaired wake is a documented limitation, not a kernel-enforced invariant (enforcement: audit-only class).

**Integration Points**
Depends on: 10 (grant references via retain), 15 (grant mapping, shootdown unmap; permitted cycle, 00: this document owns the grant objects read by the 15 Shared fault path; 15 owns the mapping install called here), 20 (park, wake, quiescence_wait), 25 (handles, transfer right).
Depended on by: 30 (wait ops), 50 (completion waits), 52 (socket readable events), 65 (services).
Signatures at the boundary:
```text
fn wait_compare(addr: UserPtr, expected: u64, timeout: u64) -> Result<WaitOutcome, KErr>
fn wake(addr: UserPtr, count: u32) -> Result<u32, KErr>
fn event_create(auto: bool) -> Result<Handle, KErr>
fn event_set(h: Handle) -> Result<(), KErr>
fn grant_create(as: &AddressSpace, range: VRange, perm: Perm) -> Result<Handle, KErr>
fn grant_map(h: Handle, at: VAddr) -> Result<(), KErr>
fn grant_revoke(h: Handle) -> Result<(), KErr>
```

**Known Limitations**
No named objects in R1; all IPC objects are reached through handles passed at spawn or transferred with the transfer right. Futex hashing is fixed at 256 buckets; contention on one bucket is a measured cost, not tuned in R1. One grant may be mapped by several targets at several vaddrs; all are recorded, so revocation cost grows with the mapping count.
