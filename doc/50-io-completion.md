# I/O Completion Model

**Abstract**
This component owns per-process submission and completion rings, the NVMe storage driver, the IOMMU with per-device DMA domains, and the unified asynchronous I/O path. Inputs are validated submission batches from the syscall layer and device completions from interrupts. Outputs are completion entries published to user mode and storage operations in flight.

**Formal Definitions**
```text
RingCap     = u32                // power of two, 256..=4096

IoRing      = struct {
    id:      RingId,
    sq:      RingHalf,            // user writes entries, kernel consumes
    cq:      RingHalf,            // kernel writes entries, user consumes
    ksq_idx: PrivIdx,             // authoritative kernel copies of the indices (R1-R2-9):
    kcq_idx: PrivIdx,             // every user-published index is validated against
                                  // these before use; a violation returns KErr::Invalid
    owner:   ProcessId,
}

RingHalf    = struct {
    pages:   [FrameId],           // double-mapped: one frame set, two mappings
    head:    AtomicU32,           // consumer index
    tail:    AtomicU32,           // producer index
    cap:     RingCap,
}

Sqe         = struct {
    op:      Op,                  // Read | Write | Sync | NetSend | NetRecv
    handle:  Handle,              // Volume or Socket with matching rights
    off:     u64, len: u32,
    buf:     UserPtr,             // validated; page alignment not required
    flags:   SqeFlags,            // fixed buffers, barrier semantics
    user_tag: u64,
}
Cqe         = struct { result: RetWord, user_tag: u64 }   // RetWord per 00 (R7-R5-5)

DmaDomain   = struct {            // created and mapped before the controller is enabled;
                                 // there is no identity mapping window in R1
    dev:     PciAddr,
    arena:   IovaArena,           // FrameSet = struct { base: FrameId, count: u64 } (owner: here; R8-R5-3); IovaArena = struct { base: u64, end: u64,
                                  // alloc: BTreeMap<VRange, FrameSet> }, the per-device
                                  // allocator carved at ring and pool creation, static
                                  // steady-state (owner: here; R7-R5-5 residual, R8-R5-0)
: queues mapped at controller
                                  // init, receive frames at posting, header scratch at
                                  // ring creation, per-ring descriptor pools (PRP lists
                                  // and equivalents) carved at ring creation and
                                  // pre-registered so the submission fast path performs
                                  // no per-request map or unmap, pinned user buffers per
                                  // request; removed at ring or device teardown
                                  // (R2-R3-6, R2-R2-14)
}
PoolCapacityRule: worst case one descriptor entry per pinned page minus one, per
in-flight request, bounded by ring capacity (R2-R3-6).
```
The double mapping is a registered unsafe operation (THPCS unsafe operation register) with the contract: the alias pair is created only by this component; both mappings are RW, never X; the frame set is pinned for the ring lifetime; no safe borrow spans both aliases. The direct map (15) and the ABI data alias (30) carry the same register style.

PRP model (R1-R3-6): PRP1 carries the buffer start at an arbitrary offset; PRP2 is either the second page or a pointer to a PRP list of 4 KiB-aligned pages; no contiguity is required anywhere; PRP lists cover arbitrary page counts, so SGL is an optional optimization reported by the device, never a correctness dependency.

**Algorithm**
`io_submit(ring, count)` (R1-R3-7, R1-R2-9):
1. Copy in the SQE batch. The copy exists because both ring mappings are user-writable: after the copy the batch is kernel-private, so validation and pinning see stable bytes; reading in place would admit a user race between validation and use (TOCTOU; R7-R3-9). Validate every entry: handle resolution and rights, buffer bounds, offset and length overflow. A malformed batch aborts with `KErr::Invalid` and executes nothing.
2. Validate the user-published indices against the authoritative kernel copies: sq.tail monotonic non-decreasing, the difference from the consumed count bounded by capacity, masked at use; a violation returns `KErr::Invalid` with a logged counter; user tampering with kernel-written fields (cq.tail, sq.head) is detected by the same monotonicity check.
3. Pre-pin all entries: `pin` (15) elevates refc for every buffer page and registers the request's IOVA range in the device arena; fixed buffers (SqeFlags) are pinned once and their IOVA pre-registered at first use in a per-ring pinned-buffer table (bounded: 64 KiB of pinned IOVA per ring), so steady-state fixed-buffer I/O performs no per-request map, unmap, or invalidation (R7-R2-11). A pin or map failure before the head advance aborts the whole batch atomically (invariant 6).
4. Advance the SQ head with a release store; on KS-A a release store suffices, on KS-B an acquire load is required at the consumer (per-profile rule named per 05).
5. Submit per op class (R5-R3-2): storage ops (Read, Write, Sync) are submitted to the device queue within the syscall; NetRecv and cross-CPU NetSend are enqueued as deferred items to the flow CPU's kworker per 52, which performs the device submission; a NetSend whose submitting CPU equals the flow CPU executes inline in the caller's task context per 52 (same validation, pinning, quota, and error-CQE rules), eliminating the deferral hop (R8-R3-3). A per-entry failure at either hop produces an error CQE for that entry before the syscall returns or at the deferred hop's completion; the CQE count always equals the consumed count (invariant 6).

Completion path (in the kworker, never in the ISR; R1-R1-5): the deferral is forced by THPCS 15.3, since per-request teardown includes IOMMU unmap, IOTLB invalidation (microsecond-class, a blocking-class wait on the invalidation queue), and waiter wake through 60, none of which fits the 2 us ISR_WCET bound; the ISR performs only the lock-free dequeue and per-slot bucket publication (R7-R3-10). The ISR dequeues the completion (acquire load on the device index) and enqueues deferred work; the kworker driver routine reads completions, builds CQEs, and drains the completed requests as one batch (R7-R3-4): per request, device completion acknowledgement (acquire) and IOVA unmap (page-table removal); then one batched IOTLB invalidation covering the drained IOVA range (queued invalidation with a wait descriptor, or one per drained batch); then unpin all (R1-R2-14). The per-request order ack-then-unmap and the global order invalidate-before-unpin are preserved in happens-before; the invalidation cost amortizes over the batch instead of serializing each 4 KiB completion. After the pins drop, the CQ tail is published with a release store and waiters are woken via the ring's event handle (60). The doorbell store is a release store after the descriptor is fully written (THPCS 13.4); on KS-B a barrier precedes every doorbell store (05).

Teardown of a process with in-flight I/O (25 step 2): cancel, wait for completions; on timeout, the device reset path per THPCS 14.6 (controller disable, queue deletion, re-enable) before unmapping; the wait is bounded by the reset sequence.

All device-visible memory (queues, posted receive frames, header scratch, per-request descriptor structures including PRP lists, pinned user buffers) is registered in the owning domain before the device can reference it (R1-R3-8, R2-R3-6).

R1 x86-64 DMA paths are cache coherent; the AArch64 port must define its cache maintenance at ownership transitions (THPCS 14.4) (R1-R2-14).

Cost: submission O(n) in batch size, O(1) per entry; completion O(1) per entry plus the unmap. Space: O(capacity) per ring half plus the arena.

**Invariants**
1. Kernel-held ring index copies are authoritative; a user-published index that violates monotonicity or capacity returns KErr::Invalid with a logged counter (enforcement: error; verified in 92 row VP-50-1).
2. A slot is reused only after the consumer published its head with a release store (enforcement: Construct, verified by 92 row VP-50-2; R4-R5-5).
3. A descriptor is never reused while the device may own it; the completion acknowledgement is the ownership transfer back to the CPU (enforcement: Construct, verified by 92 row VP-50-2; THPCS 14.5; R4-R5-5).
4. A pinned frame holds its refc and its IOVA mapping for the entire duration the device can address it; the teardown order is acknowledgement, unmap, batched IOTLB invalidate, then unpin, at batch granularity with the same happens-before order (enforcement: audit; the order is the check; R7-R3-4).
5. Ring pages are RW, never X; the double mapping is registered (enforcement: panic).
6. A failed io_submit before the head advance leaves all rings, pins, and arena state unchanged; after the head advance, every consumed entry receives exactly one CQE (enforcement: error).
7. The sibling-unmap race has a defined outcome: pins own the frame for the device's benefit and the device owns the content until the acknowledgement; the frame is released only after the pin drops, whatever the mapping state (enforcement: audit; stated as the defined behavior, R1-R3-5).

**Integration Points**
Depends on: 10 (frames), 15 (pin, unpin, direct map, accessors for the SQE copy), 25 (ring ownership, rights), 40 (MSI-X, deferred work), 60 (event handles, waits), 05 (fences, per-profile doorbell ordering). Handle resolution at the 30 composition point (00).
Depended on by: 52 (net ops ride the same rings), 55 (page cache fill and writeback), 30 (entry)., 70 (init, bring-up call)
Signatures at the boundary:
```text
fn io_ring_create(cap: RingCap) -> Result<Handle, KErr>
fn io_submit(ring: Handle, n: u32) -> Result<u32, KErr>
fn io_wait(rings: &[Handle], timeout: u64) -> Result<ReadySet, KErr>   // max 63 rings
fn io_cancel(ring: Handle, tag: u64) -> Result<(), KErr>
```

**Known Limitations**
Maximum 8 NVMe namespaces and 8 network ports in R1. Ring capacity is fixed at creation. io_cancel is best-effort for in-flight device requests; completed work is reported normally and cancel returns the final state. A ring handle transfers wholly; there is no shared submission across processes in R1. One outstanding batch per initiator per ring; concurrent submissions from one process serialize at the ring lock.
