# Virtual Memory Manager

**Abstract**
The virtual memory manager owns address spaces, page tables, region records, copy-on-write, demand paging, huge pages, the direct map, and the page cache mapping interface. Inputs are mapping and unmapping requests from the syscall layer and page faults from the CPU. Outputs are modified address spaces, resolved faults, and completed unmaps with finished TLB invalidation.

**Formal Definitions**
```text
VAddr       = usize               // canonical 48-bit; kernel higher half at 0xFFFF_8000_0000_0000
Perm        = struct { r: bool, w: bool, x: bool }  // w and x are never both true
RegionKind  = enum {
    Anon,                              // read and write at most
    File(FileId, off: u64, private: bool),  // private: COW on write; shared requires the
                                            // write right on the file handle (55)
    Shared(GrantId),                   // grant perm, r and w only in R1 (60)
    Device(PciAddr),                   // driver-declared perm, uncached
    Kernel,
}

Region      = struct {
    vaddr:   VAddr,               // page-aligned start
    pages:   u64,                 // length in 4 KiB pages, > 0
    perm:    Perm,                // effective perm
    max_perm: Perm,               // ceiling recorded at map time: grant perm for Shared,
                                  // file-handle rights for File, rw for Anon, driver
                                  // declaration for Device; mprotect and mmap intersect
                                  // perm with max_perm and reject wider requests (R1-R2-6)
    kind:    RegionKind,
    huge:    bool,                // 2 MiB alignment required when true
    image:   Option<ImageId>,     // set when the region backs a verified image section;
                                  // only such regions may ever hold x (R1-R4-2)
}

AddressSpace = struct {
    root:    FrameId,             // PML4 frame
    regions: IntervalTree<Region>,  // augmented balanced tree, O(log n) ops
    cpus:    AtomicBitmap,        // CPUs that may hold this AS in a TLB; superset of
                                 // stale-translation holders, updated by the switch (20)
    pcid:    u16,                 // 12-bit ASID; lifecycle: freed at teardown only after
                                 // an ipi_shootdown flush of this PCID on every AS.cpus
                                 // CPU; on exhaustion the least-recently-used PCID is
                                 // stolen and its AS marked flush_pending (R1-R1-18)
    flush_pending: AtomicBool,   // checked before user return; set by shootdown initiators
}
```
The direct map: `[0xFFFF_9000_0000_0000, +MAX_PHYS)` is mapped RW, NX, kernel-only, present in every PML4; it is created at KernelInit after the frame allocator handoff and registered in the unsafe operation register (50) with the contract that no user PTE ever points into it and that fills and copies go through it (R1-R2-16).

**Algorithm**
Page fault path (task context, per-CPU):
1. Look up the region in the interval tree. No region, or access above `perm`, returns `KErr::Fault`, which the handler converts to task termination or a registered fault event.
2. Classify and resolve:
   - `Anon` (huge): allocate order 9 from 10, fill the full 2 MiB through the direct map before any PTE is installed, install the 2 MiB PTE.
   - `Anon` (4 KiB): allocate order 0, fill the full 4 KiB through the direct map before the PTE is installed (R1-R2-1: the fill is here, not in the allocator; the allocator stays fill-free).
   - `File` private: resolve through the page cache (55), retain one refc for the mapping, map read-only; a write fault takes the COW path.
   - `File` shared: resolve through the page cache; writes mark the page cache frame dirty (55).
   - `Shared`: map the granted frame with the grant perm; the mapping holds no reference; the grant object holds it (R1-R2-7).
3. COW on a write fault (`refc > 0` after retain, which covers both fork-shared anon pages and private file pages whose page cache reference keeps refc above zero): split the range to 4 KiB first when the region is huge (using the mprotect split), copy the full page through the direct map with the source retained first, drop the shared reference only after the private copy is installed.
4. Install the PTE by a compare-and-swap from the non-present encoding. A concurrent resolver that loses the CAS frees its own allocated or copied frame, does not drop the shared reference, re-reads the winning PTE, and retries the instruction; the winning CAS is the linearization point and the THPCS 16.4 publication point (R1-R1-2, R1-R2-4).

`unmap(range)` and `mprotect(range, perm)`:
1. Under the AS lock: remove or modify region records; `perm` is intersected with `max_perm`; a wider request returns `KErr::Perm`; `x` may be set only on regions carrying an `image` record; anonymous regions never gain `x`; grants are r and w only (R1-R4-2).
2. Clear the PTEs with release stores; build one BatchDesc for the range (full_as when the range exceeds 64 pages).
3. Drop the AS lock, then send `ipi_shootdown` to AS.cpus. Each target applies INVPCID by PCID or a full flush, then acknowledges through the batch counter. The initiator waits holding no other lock; the wait is bounded by the safe-point bound declared in 20 (10 ms), with a full-flush fallback.
4. The initiator re-reads AS.cpus after sending; CPUs that appeared concurrently are covered by `flush_pending`: an installing CPU checks the flag before user return and flushes if set (R1-R2-5).
5. Return only after every acknowledgement. Drop frame references for Anon and File mappings after the last acknowledgement; grant mappings drop nothing (the grant object holds the reference) (R1-R2-7).
6. Page-table frames: allocated at map time; freed only with the whole tree at AS teardown, never on partial unmap; table frames count against the process quota (R1-R2-17).

Context switch: CR3 load with the PCID only when the AS differs; the switch (20) sets the incoming AS `cpus` bit before returning to user mode.

Fault cost: O(log n) region lookup, O(1) PTE work; 1 GiB unmap (262144 pages) arrives as a full_as batch, one PCID flush per CPU. Space: O(regions) for the tree, O(page tables) bounded by the mapped area, quota-charged.

**Invariants**
1. Regions in one AS are pairwise disjoint at every published point (enforcement: error, insert rejects overlaps with KErr::Invalid).
2. No mapping has w and x both true, at every mapping path: mmap, mprotect, image load, grant_map (enforcement: error KErr::Perm; 80 restates).
3. Every present PTE points to a frame for which the owner holds a reference: the mapping holds it for Anon and File, the grant object holds it for Shared, the driver holds it for Device (enforcement: construction-enforced, verified in 92 row VP-15-1).
4. A region record is visible only under the AS lock; PTE installs are CAS with release semantics (enforcement: construction-enforced, verified in 92 row VP-15-2).
5. unmap and mprotect return only after all target CPUs acknowledged invalidation for the range (enforcement: audit; the ack counter is the check).
6. AS.cpus is a superset of CPUs holding stale translations, never a subset; updates are atomic and ordered before user return (enforcement: construction-enforced).
7. The direct map is never executable and no user PTE points into it (enforcement: panic).

**Integration Points**
Depends on: 10 (alloc, free, retain, drop_ref), 05 (tlb_invalidate_local, ipi_shootdown, BatchDesc, per-profile fences), 40 (shootdown vectors, timer), 25 (AS creation and teardown), 55 (page cache resolution), 60 (grant objects).
Depended on by: 25 (AS teardown), 30 (mmap family), 50 (page pinning), 52 (loopback), 55 (page cache mapping), 60 (grant mapping), 80 (W^X restated).
Signatures at the boundary:
```text
fn as_create() -> Result<AddressSpace, KErr>
fn as_destroy(as: &mut AddressSpace) -> Result<(), KErr>   // whole-tree free, PCID flush
fn map(as: &mut AddressSpace, r: Region) -> Result<(), KErr>
fn unmap(as: &mut AddressSpace, range: VRange) -> Result<(), KErr>
fn mprotect(as: &mut AddressSpace, range: VRange, p: Perm) -> Result<(), KErr>
fn handle_fault(as: &AddressSpace, v: VAddr, acc: Perm) -> Result<(), KErr>
fn pin(range: VRange) -> Result<PinSet, KErr>              // used by 50; splits huge
                                                           // mappings to 4 KiB first (R1-R2-13)
fn unpin(p: PinSet) -> Result<(), KErr>
```

**Known Limitations**
1 GiB pages are not implemented; R1 uses 4 KiB and 2 MiB. No swap; pressure is handled by the reclamation stages in 80, not by paging to disk. NUMA placement is first-touch; mapped pages are never migrated. A huge mapping is split to 4 KiB before any pin (50) and before any COW resolution. Device mappings are uncached and bypass the page cache. Huge-page default enablement is gated on the diagnostic row PC-15-3 in 90 (THPCS 11.6 justification).
