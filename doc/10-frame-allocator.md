# Physical Frame Allocator

**Abstract**
The frame allocator owns all physical memory after boot. It provides frame allocation and release per NUMA domain, a per-CPU fast path, and the accounting that the virtual memory manager and the I/O layer depend on. Inputs are allocation requests with order, domain, and flags; outputs are `FrameId` values or typed errors. It consumes the boot-time memory map and hands frames to every kernel subsystem.

**Formal Definitions**
```text
FrameId     = u64                 // physical frame number; frame i covers [i*4096, i*4096+4096)
Order       = u8                  // domain 0..=10; block size = 4096 << order bytes (max 4 MiB)
DomainId    = u8                  // NUMA domain index, 0..=7
AllocFlags  = struct { dma: bool, below4g: bool }

FrameMeta   = struct {
    state:    FrameState,          // Free | Owned | Magazine | Boot
    order:    u8,                  // valid order of the block this frame heads, or 0
    domain:   DomainId,
    refc:     u32,                 // shared owners, 0 for exclusive; see SharedFrame
}

FrameState  = enum { Free, Owned, Magazine(u8 /*cpu*/), Boot }

Domain      = struct {
    base:     FrameId,
    count:    FrameId,             // frames in this domain
    buddy:    Buddy,               // per-order free lists, orders 0..=10
    live:     AtomicI64,           // frames currently owned (not free)
    mags:     [PerCpuMag; NCPUS],  // per-CPU single-frame cache, capacity 32
}

Buddy       = struct {
    free:     [FreeList; 11],      // free_list[o] heads blocks of order o
    free_count: [AtomicI64; 11],   // per-order counts
}

PerCpuMag   = struct {
    frames:   [FrameId; 32],       // LIFO stack, local to one CPU
    len:      u8,                  // 0..=32
}
```
A frame is in exactly one free list, in exactly one magazine, or owned with `refc` defined. Domain and ownership bookkeeping is stored in a global `FrameMeta` array indexed by `FrameId`, allocated at boot from the boot region.

**Algorithm**
`alloc(order, domain, flags) -> Result<FrameId, KErr>`:
1. If `order == 0` and the current CPU magazine for `domain` is non-empty, pop the top frame. Cost O(1), no locks, interrupts disabled on this CPU only.
2. If the magazine is empty, refill it from the domain buddy under the domain lock: take up to 32 order-0 blocks, or split a higher-order block as needed. Release the lock before returning.
3. Buddy allocation: find the smallest order `o >= order` with a non-empty list, remove the head, split down to `order`, inserting halves into their lists. Mark the returned frame `Owned`, set `refc = 0` (exclusive) in the metadata write before the pointer is returned.
4. On any failure return `Err` without mutating allocator state (transactionality, CEP-SMT-01 PROFILE:TRANSACTIONALITY).

`free(frame, order)`:
1. Look up `FrameMeta`. If `state != Owned` or `order != meta.order`, return `Err(KErr::Invalid)`; this is the double-free and wrong-order guard.
2. If `refc > 0`, decrement; release to a free list only when the count reaches zero.
3. Insert into the per-CPU magazine if `order == 0` and space exists; otherwise coalesce upward under the domain lock: a buddy is the free block of identical order with XOR of the block address by `(1 << order) << 12` bits; coalesce while the buddy is free and order < 10.

Worst-case cost is O(max_order) for alloc and free through the buddy path; the magazine path is O(1). All buddy critical sections are bounded and contain no blocking operations (THPCS section 17.2).

**Invariants**
1. A frame is in exactly one of: a free list, a magazine, the owned state. The state machine transitions only through `alloc` and `free`.
2. No frame appears in two free lists. Consecutive free blocks at the same order within a domain are merged before insertion completes.
3. Per-order counters and per-domain `live` equal the free list population and owned count at every quiescent point (CEP-SMT-01 PROFILE:ACCOUNTING).
4. Magazine contents belong to the owning CPU only; other CPUs never read them. Access requires preemption disabled on that CPU.
5. A failed `alloc` leaves all counters, lists, magazines, and metadata unchanged.
6. Frames marked `Boot` are never returned by `alloc`; the boot allocator is retired before the first task-context allocation and any later use panics.

**Integration Points**
Depends on: `70-boot.md` (memory map, metadata array placement), `00-architecture.md` (L1 position).
Depended on by: `15-virtual-memory.md` (`alloc`, `free`, `SharedFrame` refcount elevation), `50-io-completion.md` (DMA buffer frames, pinning), `55-filesystem.md` (page cache frames), `25-process.md` (frame quotas).
Signatures at the boundary:
```text
fn alloc(order: u8, dom: DomainId, f: AllocFlags) -> Result<FrameId, KErr>
fn free(frame: FrameId, order: u8) -> Result<(), KErr>
fn retain(frame: FrameId) -> Result<(), KErr>      // refc += 1, requires Owned
fn drop_ref(frame: FrameId) -> Result<(), KErr>    // refc -= 1; frees at zero
fn stats(dom: DomainId) -> DomainStats
```

**Known Limitations**
No compaction or migration: long-lived systems can fragment; the maximum contiguous allocation is 4 MiB (order 10) per request. Contiguous allocations larger than 4 MiB are not supported in R1. DMA below 4 GiB is satisfied only from domains intersecting that range; `below4g` requests that cannot be satisfied return `Err(KErr::NoMem)` rather than blocking. The magazine refill batch of 32 is fixed and not tunable at runtime.
