# I/O Completion Model

**Abstract**
This component owns per-process submission and completion rings, the NVMe storage driver, the IOMMU, and the unified asynchronous I/O path. Inputs are validated submission batches from the syscall layer and device completions from interrupts. Outputs are completion entries published to user mode and storage operations in flight.

**Formal Definitions**
```text
RingCap     = u32                // power of two, 256..=4096
SqIdx       = u32                // monotonically increasing; masked by cap-1 at use

IoRing      = struct {
    sq:      RingHalf,            // user writes entries, kernel consumes
    cq:      RingHalf,            // kernel writes entries, user consumes
    owner:   ProcessId,
}

RingHalf    = struct {
    pages:   [FrameId],           // double-mapped: one set of frames, two mappings
    head:    AtomicU32,           // consumer index, release-published
    tail:    AtomicU32,           // producer index, release-published
    cap:     RingCap,
}

Sqe         = struct {
    op:      Op,                  // Read | Write | Sync | NetSend | NetRecv | Poll
    handle:  Handle,              // Volume or Socket with matching rights
    off:     u64, len: u32,
    buf:     UserPtr,             // validated, page-aligned not required
    flags:   SqeFlags,            // fixed buffers, barrier semantics
}

Cqe         = struct { result: ResultWord, user_tag: u64 }

DmaRegion   = struct {            // IOMMU-mapped, per device domain
    frames:  Vec<FrameId>,
    dev:     PciAddr,
    map:     IommuMap,
}
```
The double mapping creates two virtual aliases of the same physical frames. This is a registered unsafe operation (THPCS unsafe operation register) with the contract: the alias pair is created only by this component, both mappings are RW never X, the frame set is pinned for the ring lifetime, and no safe borrow spans both aliases.

**Algorithm**
`io_submit(ring, count)`:
1. Copy in the SQE batch; validate every entry: handle resolution and rights, buffer bounds, offset and length overflow checks, `w` and `x` perm rules do not apply here (data buffers are RW data). A malformed batch aborts with `KErr::Invalid` and executes nothing.
2. Publish the consumption: advance the SQ head with a release store so the user may reuse slots only after the kernel acknowledges.
3. For each entry: pin user pages (`15-virtual-memory.md` retains each frame, elevating refc; the DMA ownership protocol below transfers the buffer to the device), build the device request, submit to the device queue.
4. Completion interrupt path: the driver reads completion slots (acquire load on the device index), for each completion build the CQE, drop page pins only after the device has acknowledged the request (THPCS 14.2), publish the CQ tail with a release store, and wake waiters via the ring's event handle.

NVMe specifics: one admin queue plus N I/O queues, one per CPU (device max permitting, else shared pairs with declared sharing). Doorbell writes are MMIO stores issued after the descriptor is fully written (release ordering per THPCS 13.4). PRP construction requires 4 KiB-aligned, physically contiguous pairs; SGL is used when the device reports support and the buffer spans more than two pages. MSI-X vectors are registered per queue pair.

IOMMU: mandatory (Intel VT-d). Every device is placed in its own DMA domain. `DmaRegion` mapping is built from pinned frames only; devices cannot address any other memory. Identity mapping exists only between controller init and domain attachment during boot and is removed before the first user task runs.

**Invariants**
1. Ring indices are monotonic; the difference between tail and head never exceeds capacity.
2. A slot is reused only after the consumer published its head with a release store.
3. A descriptor is never reused while the device may own it; the completion acknowledgement is the transfer of ownership back to the CPU (THPCS 14.5).
4. A pinned frame has elevated refc for the entire duration the device can address it; pins drop after completion acknowledgement, never before.
5. Ring pages are RW and never X; the double mapping is registered in the unsafe operation register with the alias contract above.
6. A failed `io_submit` batch validation leaves all rings, pins, and device queues unchanged.

**Integration Points**
Depends on: `15-virtual-memory.md` (pin, unpin), `10-frame-allocator.md` (frames), `40-interrupt-time.md` (MSI-X, deferred work), `25-process.md` (ring ownership, handle rights).
Depended on by: `52-network-stack.md` (net ops ride the same rings), `55-filesystem.md` (page cache fill and writeback use the same submission path), `30-syscall-abi.md` (entry).
Signatures at the boundary:
```text
fn io_ring_create(cap: RingCap) -> Result<Handle, KErr>
fn io_submit(ring: Handle, n: u32) -> Result<u32, KErr>
fn io_wait(rings: &[Handle], timeout: u64) -> Result<ReadySet, KErr>
fn io_cancel(ring: Handle, tag: u64) -> Result<(), KErr>
```

**Known Limitations**
Maximum 8 NVMe namespaces and 8 network ports are supported in R1. Ring capacity is fixed at creation. `io_cancel` is best-effort for in-flight device requests; completed work is reported normally and cancel returns the final state. The kernel does not share a ring across processes; transfer of a ring handle transfers ownership wholly (no shared submission in R1).
