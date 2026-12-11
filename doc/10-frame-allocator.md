# Physical Frame Allocator

**Abstract**
The frame allocator owns all physical memory after boot. It provides frame allocation and release per NUMA domain, a per-CPU fast path, and accounting. Inputs are allocation requests with order, domain, and flags; outputs are `FrameId` values or typed errors. It consumes the boot memory map and hands frames to every kernel subsystem.

**Formal Definitions**
```text
FrameId     = u64                 // frame i covers [i*4096, i*4096+4096)
Order       = u8                  // 0..=10; block size 4096 << order bytes, max 4 MiB
DomainId    = u8                  // NUMA domain index, 0..=7
AllocFlags  = struct {            // dma: restrict to domains intersecting the 4 GiB window;
                                  // dma is a placement constraint, not a separate pool
    dma: bool, below4g: bool,
}

FrameState  = enum { Free, Owned, Magazine(u8 /*cpu*/), Reclaim, Boot }
// Reclaim is the transient state used by the compare-and-swap free guard

FrameMeta   = struct {            // one entry per frame, initialized at handoff
    state:    AtomicU8,           // FrameState as tag
    refc:     AtomicU32,          // the only refcount in the system (single-owner rule)
    order:    u8,                 // order of the block this frame heads, or 0
    domain:   DomainId,
}

BuddySpan  = struct {             // buddy-managed span: 4 MiB aligned, 2^k frames
    base:     FrameId,            // base % 1024 == 0
    count:    FrameId,            // power of two frames
}

EdgePool    = struct {            // non-coalescing order-0 pool for span remainders
    frames:   FreeList,
}

Domain      = struct {
    spans:    Vec<BuddySpan>,     // from 70 handoff: each UEFI region split into
                                  // 4 MiB-aligned cores plus remainders
    edges:    Vec<EdgePool>,      // remainders, never coalesced
    buddy:    Buddy,              // per-order free lists over all spans of this domain
    live:     AtomicI64,          // owned frames, updated outside the domain lock
                                  // with an atomic increment on alloc, decrement on free
    mags:     [PerCpuMag; NCPUS], // per-CPU frame cache, capacity 32
}

Buddy       = struct {
    free:     [FreeList; 11],
    free_count: [AtomicI64; 11],
}

PerCpuMag   = struct {
    frames:   [FrameId; 32],      // LIFO, local to one CPU
    len:      u8,                 // 0..=32
}

DomainStats = struct {            // updated under the domain lock
    largest_free: [u8; 11],       // largest free block per order
    free_count:   [i64; 11],
    mags_held:    i64,            // frames currently in magazines of this domain
    frag_ratio:   u64,            // 1 - (largest_free_bytes / total_free_bytes), Q16
}
```
State transition table (all transitions atomic; ordering listed per transition):

| From | To | Guard | Ordering |
|---|---|---|---|
| Free | Magazine | domain lock held at refill | release on unlock |
| Magazine | Owned | pop with preemption disabled | Acquire on state read, state store before return |
| Owned | Reclaim | compare-and-swap on free | Acquire on CAS |
| Reclaim | Free or Magazine | CAS winner completes free | release on list insert |
| Owned | Owned | retain: fetch_add refc | Acquire on state check |
| Owned | Owned | drop_ref: fetch_sub refc; zero performs the release under the domain lock | release at domain unlock |
| Boot | any | never; boot frames are not allocatable | none |

A magazine pop performs the same Owned transition and refc=0 write as the buddy path before the frame is returned (R1-R2-18).

**Algorithm**
`alloc(order, domain, flags) -> Result<FrameId, KErr>`:
1. If order is 0 and the current CPU magazine for the domain is non-empty, pop with preemption disabled on that CPU; write state Owned, refc 0; update `live` with an atomic increment. Cost O(1), no locks.
2. If the magazine is empty, refill up to 32 frames from the domain buddy under the domain lock; split higher-order blocks as needed; release the lock before returning.
3. Buddy allocation: find the smallest order `o >= order` with a non-empty list, remove the head, split down; mark Owned, refc 0, before the pointer is returned. Buddy arithmetic is the XOR of the block base frame number by `(1 << order) << 12` bits; every computed buddy is checked in-domain (`FrameMeta[buddy].domain == this domain` and buddy inside a span of this domain) before any coalesce or split (R1-R2-2).
4. Any failure returns Err with no state mutation (transactionality; verified in 92 row VP-10-1).

`free(frame, order)`:
1. Look up FrameMeta. If state is not Owned or order mismatches, return `Err(KErr::Invalid)`; this is the double-free and wrong-order guard.
2. Compare-and-swap Owned to Reclaim; a concurrent duplicate free fails the CAS atomically and returns `Err(KErr::Invalid)` (R1-R2-3).
3. If refc is above zero after the CAS (a concurrent retain raced), revert to Owned and return `Err(KErr::Busy)`; the caller retries or defers.
4. Insert into the magazine if order is 0 and space exists; otherwise coalesce upward under the domain lock while the in-domain buddy is Free at the same order.

Worst case is O(max_order) = O(11) through the buddy path; the magazine path is O(1). Space is O(max_phys/4 KiB) for FrameMeta plus O(64 * 32) frames in magazines.

Quiescence for the accounting identity (invariant 4): observed under the domain lock, or when all CPUs of the domain are at a safe point (20); the identity includes magazines: `total = free lists + magazine contents + owned` (R1-R2-19).

**Invariants**
1. A frame is in exactly one of: a free list, an edge pool, a magazine, the Owned state, or Boot (enforcement: panic; checked by 92 row VP-10-2).
2. No frame appears in two free lists; consecutive in-domain free blocks at the same order are merged before insertion completes (enforcement: construction-enforced, verified in 92 row VP-10-2).
3. The dma flag restricts placement to domains intersecting the 4 GiB window; `below4g` requests that cannot be satisfied return `KErr::NoMem` rather than blocking (enforcement: error).
4. A failed alloc leaves all counters, lists, magazines, and metadata unchanged (enforcement: error; verified in 92 row VP-10-1).
5. Frames marked Boot are never returned by alloc; the boot allocator is retired before the first task-context allocation and later use panics (enforcement: panic).
6. The accounting identity `total = free + magazines + owned` holds at every quiescent point as defined above (enforcement: audit; checked by 92 row VP-10-3).

**Integration Points**
Depends on: 70 (memory map, handoff, FrameMeta initialization: Free for handed-over frames, Boot for retained), 05 (per-CPU areas), 20 (safe points define quiescence).
Depended on by: 15 (alloc, free, retain, drop_ref), 50 (DMA pin frames), 55 (page cache frames), 25 (frame quotas), 52 (receive frames), 60 (grant object references).
Depended on by mirror: 15, 25, 50, 52, 55, 60 list 10 in their Depends on.
Signatures at the boundary:
```text
fn alloc(order: u8, dom: DomainId, f: AllocFlags) -> Result<FrameId, KErr>
fn free(frame: FrameId, order: u8) -> Result<(), KErr>
fn retain(frame: FrameId) -> Result<(), KErr>      // refc += 1, requires Owned
fn drop_ref(frame: FrameId) -> Result<(), KErr>    // refc -= 1; frees at zero
fn stats(dom: DomainId) -> DomainStats
```

**Known Limitations**
No compaction or migration; fragmentation control is: none in R1, bounded by the 4 MiB maximum order and the absence of compaction; `frag_ratio` in DomainStats makes the degradation observable (THPCS 10.5). Contiguous allocations above 4 MiB are not supported. Magazine refill batch 32 is fixed. FrameMeta false sharing is an open measurement: the investigation is recorded in 91 (row INV-FS-1) with a trigger at first hardware qualification.
