# Physical Frame Allocator

**Abstract**
The frame allocator owns all physical memory after boot. It provides frame allocation and release per NUMA domain, a per-CPU fast path, and accounting. Inputs are allocation requests with order and domain; outputs are `FrameId` values or typed errors. It consumes the boot memory map and hands frames to every kernel subsystem.

**Formal Definitions**
```text
FrameId     = u64                 // frame i covers [i*4096, i*4096+4096)
Order       = u8                  // 0..=10; block size 4096 << order bytes, max 4 MiB
DomainId    = u8                  // NUMA domain index, 0..=7

FrameWord   = u64                 // the single atomic word per frame (R2-R2-1):
                                  // bits 56..63 state tag, bits 0..31 refc, bits 32..55
                                  // reserved: bits 32..39 may carry the split-owner Sub
                                  // tag stamp per the split rule below, bits 40..55 zero
                                  // forever; the valid encodings are checked by VP-10-2
                                  // (R7-R2-13). Every transition is a CAS on this word;
                                  // there is no separate state or refc field.

FrameState  = enum { Free, Owned, Magazine(u8 /*cpu*/), Reclaim, Boot, Sub }
                                  // Sub: a covered frame of a split huge block; the
                                  // word's bits 32..39 stamp the owning head's low bits,
                                  // and retain, drop_ref, and free on a Sub-tagged frame
                                  // return KErr::Invalid: the wrong-route (routing a
                                  // sub-frame instead of the head) is machine-detected,
                                  // not audit-hoped (R7-R2-4)

FrameMeta   = struct {
    word:     AtomicU64,           // FrameWord
    order:    u8,                  // order of the block this frame heads, or 0
    domain:   DomainId,
}                                   // there is no head_of field: the caller routes
                                    // split-block operations through the head FrameId
                                    // carried by 15's Region.head only (R4-R2-2,
                                    // R5-R2-7, R6-R4-8)

BuddySpan  = struct {             // buddy-managed span: 4 MiB aligned, 2^k frames
    base:     FrameId,             // base % 1024 == 0
    count:    FrameId,             // power of two frames
}
EdgePool    = struct {            // non-coalescing order-0 pool for span remainders
    frames:   FreeList,
}
PerCpuMag   = struct {
    frames:   [FrameId; 32],       // LIFO, local to one CPU; the magazine occupies its
                                    // own 64-byte-aligned, line-padded slots (32 frames
                                    // = 256 B over 4 lines; len shares the frames[0]
                                    // line), never sharing a line with the Domain lock,
                                    // the free lists, or `live` (R7-R2-1)
    len:      u8,
    owned:    u32,                  // per-magazine owned count, maintained to equal len exactly at every preemption-disabled boundary: a free-to-magazine insert increments both, a pop decrements both (R9-R2-5), private to one CPU,
                                    // plain reads/writes with preemption disabled
                                    // (R7-R2-1)
}
Domain      = struct {
    spans:    Vec<BuddySpan>,
    edges:    Vec<EdgePool>,       // remainders, never coalesced
    buddy:    Buddy,
    live:     AtomicI64,           // frames not on the free lists or edge pools (owned plus magazine-resident), line-padded; updated once per refill
                                    // batch (increment by the batch size under the domain
                                    // lock) and once per batch drain, never per pop
                                    // (R7-R2-1); a drain is frames leaving magazine
                                    // space to the buddy or edge pools under the domain
                                    // lock, decrementing len and owned together by
                                    // the drained count (the owned == len identity
                                    // holds at all four mutation points: pop, insert,
                                    // drain, and refill (refill sets both to the batch
                                    // count in one step; the magazine is empty at
                                    // refill; R11-R2-1); the
                                    // quiescent identity of invariant 5 is the state
                                    // classification, not this counter (R8-R2-2);
                                    // global free memory for 80's stage-0 OOM trigger is
                                    // the sum over domains of (buddy free_count + edge
                                    // pool count + the sum of magazine len), the formula
                                    // named as the 80 stage-0 input; atomic updates
                                    // outside the domain lock
    mags:     [PerCpuMag; NCPUS],  // NCPUS = 64 maximum, the CpuId domain bound (00; R8-R5-3); per-CPU frame cache, capacity 32, each line-padded
}
Buddy       = struct {
    free:     [FreeList; 11],
    free_count: [AtomicI64; 11],
}
DomainStats = struct {            // updated under the domain lock
    largest_free: [u8; 11],
    free_count:   [i64; 11],
    mags_held:    i64,
    frag_ratio:   u64,             // 1 - (largest_free_bytes / total_free_bytes), Q16
}
```
Transition table (all transitions are single CAS operations on FrameWord; R2-R2-1):

| From | To | Guard | Ordering |
|---|---|---|---|
| (Free, 0) | (Magazine, 0) | domain lock held at refill | release on unlock |
| (Magazine, 0) | (Owned, 0) | pop with preemption disabled | Acquire on the CAS |
| (Owned, n) | (Owned, n+1) | retain: single CAS | Acquire on the CAS |
| (Owned, n) | (Owned, n-1) | drop_ref: single CAS; at zero the releasing CPU completes the free under the domain lock; a checked subtraction at refc 0 returns KErr::Invalid | release at domain unlock |
| (Owned, 0) | (Reclaim, 0) | free: single CAS; a concurrent duplicate free fails the CAS and returns KErr::Invalid | Acquire on the CAS |
| (Reclaim, 0) | (Free or Magazine, 0) | CAS winner completes free | release on list insert |
| (Owned, 0) | (Sub, stamp=head low 8 bits) | split critical section, domain lock held | Acquire on the CAS |
| (Sub, any) | (Free, 0) | last-drop free winner, before list insertion; covered frames re-enter solely inside the head's order-9 buddy/edge free path, never the magazine path (R11-R2-3: a magazine insertion would double-own a covered frame) | release on list insert |
| (Sub, any) | any other | never; retain, drop_ref, and free on a Sub-tagged frame return KErr::Invalid | none |
| (Boot, any) | any | never; boot frames are not allocatable | none |

**Algorithm**
`alloc(order, domain) -> Result<FrameId, KErr>`:
1. If order is 0 and the magazine for the domain is non-empty, pop with preemption disabled; CAS the word from (Magazine, 0) to (Owned, 0); the pop decrements the magazine's private `owned` counter (a plain write, no shared-line traffic, R7-R2-1); `live` is not touched. Cost O(1), no locks, no shared cache-line writes.
2. If the magazine is empty, refill under the domain lock from the buddy, folding edge-pool frames into the magazine when the buddy is empty at order 0 (R2-R2-10); the refill count is the design parameter REFILL_BATCH = clamp(domain_free_frames / 64, 8, 64) frames (a stated derivation: the buddy pop is O(1) amortized per frame and the domain lock hold is O(batch) non-blocking list pops, so the batch amortizes lock acquisitions against hold time; the optimum is recorded at first hardware qualification as an INV row per INV-FS-1 practice; R7-R2-2); the refill increments `live` by the batch size once under the lock, and the magazine's `owned` is set to the batch count; release the lock before returning. Order-greater-than-0 requests bypass the magazine to the buddy path directly (per-order magazines are ruled out: space cost NCPUS x 11 orders x 32 entries for a near-zero hit rate; R7-R2-2).
3. Buddy allocation: find the smallest order `o >= order` with a non-empty list, remove the head, split down; then transition every covered frame of the returned block to (Owned, 0), all inside the same alloc critical section (domain lock on the buddy path, preemption disabled on the magazine path) (R3-R2-1, R4-R2-2). Buddy arithmetic in frame units: buddy = head ^ (1 << order); the computed buddy is checked in-domain before any coalesce or split. `live` is updated by 2^k for an order-k allocation.
4. Any failure returns Err with no state mutation (transactionality; verified in 92 row VP-10-1).

`free(frame, order)`:
1. Look up FrameMeta; CAS the word from (Owned, 0) to (Reclaim, 0). A mismatched state or order returns `Err(KErr::Invalid)`; this is the double-free and wrong-order guard, and the CAS makes it atomic against concurrent duplicate frees.
2. The CAS winner inserts into the magazine if order is 0 and space exists (with preemption disabled on the owning CPU); an edge-classified frame whose magazine is full inserts into the edge pool under the domain lock (R6-R2-6); otherwise the winner coalesces upward under the domain lock while the in-domain buddy is Free at the same order. Edge classification is decidable by geometry: a frame is edge-classified when it lies inside none of the domain's BuddySpans, a lookup against Domain.spans (R3-R2-8).
3. `drop_ref(frame)`: CAS from (Owned, n) to (Owned, n-1); at zero the releasing CPU completes the free path.

All magazine accesses (pop, insert, refill write) run with preemption disabled on the owning CPU (R2-R2-13).

Quiescence for the accounting identity (invariant 6): observed under the domain lock, or when all CPUs of the domain have advanced quiesce_gen (05) since observation began. The identity: `total = free lists + edge pools + magazines + owned` (R2-R2-10).

Worst case is O(max_order) through the buddy path; the magazine path is O(1). Space is O(max_phys/4 KiB) for FrameMeta plus O(64 * 32) frames in magazines.

**Invariants**
1. A frame is in exactly one of: a free list, an edge pool, a magazine, the Owned state, or Boot (enforcement: panic; 92 row VP-10-2).
2. No frame appears in two free lists; in-domain free blocks at the same order are merged before insertion completes (enforcement: Construct, verified by 92 row VP-10-2).
3. A failed alloc leaves all counters, lists, pools, magazines, and metadata unchanged (enforcement: error; 92 row VP-10-1).
4. Frames marked Boot are never returned by alloc; the boot allocator is retired before the first task-context allocation and later use panics. Boot-region retention: boot services code, boot services data, and loader data are marked Boot at handoff until the owning device is reset and its DmaDomain attached (70's quiescence step), then released (R2-R4-3) (enforcement: panic).
5. The accounting identity `total = free + edges + magazines + owned` holds at every quiescent point (enforcement: audit; 92 row VP-10-3).
6. For a split huge block the caller routes through the head FrameId carried by 15's Region.head only: every retain, drop, and free passes the head, the head is freed only when the last sub-mapping drops, the split operation elevates the head's refc to the live sub-mapping count in one stated step, and the last-drop free winner resets every covered frame's word (the word only; there is no head_of field) before list insertion (R3-R2-1, R4-R2-2). The head frame itself is excluded from the Sub stamp: the head's word stays (Owned, elevated refc) so the head-routed retain, drop_ref, and free of invariant 6 remain valid; only the non-head covered frames carry the Sub tag (R9-R2-2; the transition table's Sub rows therefore never apply to a head word). The split step additionally stamps every covered non-head frame's word to the Sub state with the owning head's low bits in bits 32..39 (one CAS per covered frame inside the split critical section; the split already performs O(512) PTE writes, so the stamp is noise; the stamp is identically 0 for all R1 splits since order-9 heads are 512-frame aligned, and it is reserved-zero until a smaller split order exists; the head's own word is excluded and stays Owned — R9-R2-2), and retain, drop_ref, and free on a Sub-tagged frame return KErr::Invalid, so the wrong-route is machine-detected (R7-R2-4) (enforcement: the Sub tag is Construct-enforced by the state machine itself, verified by 92 row VP-10-5; the caller's head-routing obligation remains Audit, checked by the Tether source audit).

**Integration Points**
Depends on: 05 (per-CPU areas, quiesce_gen). Consumes Handoff data from 70 (memory map, region retention table; handoff-data class, 00).
Depended on by: 15 (alloc, free, retain, drop_ref), 20 (kernel, worker, and idle stacks), 25 (frame quotas, charged counter), 50 (pin frames), 52 (receive frames), 55 (page cache frames), 60 (grant references via retain), 70 (init, bring-up call)
Signatures at the boundary:
```text
fn alloc(order: u8, dom: DomainId) -> Result<FrameId, KErr>
fn free(frame: FrameId, order: u8) -> Result<(), KErr>
fn retain(frame: FrameId) -> Result<(), KErr>
fn drop_ref(frame: FrameId) -> Result<(), KErr>
fn stats(dom: DomainId) -> DomainStats
```

**Known Limitations**
No compaction or migration; fragmentation control is: none in R1, bounded by the 4 MiB maximum order and the absence of compaction; frag_ratio makes the degradation observable (THPCS 10.5). Contiguous allocations above 4 MiB are not supported. The magazine refill batch is the derived REFILL_BATCH parameter above (the fixed-32 record is superseded; R7-R2-2); the magazine capacity 32 is fixed. FrameMeta false sharing is an open measurement: recorded in 91 (INV-FS-1), trigger at first hardware qualification; the refill-batch optimum is a second open measurement: INV-FS-4 in 91, same trigger. LLC color-aware magazine refill (frames chosen congruent to a CPU-derived color class) is a recorded investigation, not an R1 default: INV-FS-5 in 91, trigger the PC-C-1 composite at first hardware qualification; first-touch random placement is the measured baseline (R7-R2-3). There are no dma or below4g flags: with a mandatory IOMMU (01) no consumer needs below-4-GiB physical placement (R2-R2-15).
