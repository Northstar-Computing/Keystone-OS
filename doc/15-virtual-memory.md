# Virtual Memory Manager

**Abstract**
The virtual memory manager owns address spaces, page tables, region records, copy-on-write, demand paging, and the page cache mapping. Inputs are mapping and unmapping requests from the syscall layer and page faults from the CPU. Outputs are modified address spaces, resolved faults, and completed unmaps with finished TLB invalidation.

**Formal Definitions**
```text
VAddr       = usize               // canonical 48-bit, kernel higher half at 0xFFFF_8000_0000_0000
Perm        = struct { r: bool, w: bool, x: bool }   // w and x are never both true
RegionKind  = enum { Anon, File(FileId, off), Shared(GrantId), Device(PciAddr), Kernel }

Region      = struct {
    vaddr:   VAddr,               // page-aligned start
    pages:   u64,                 // length in 4 KiB pages, > 0
    perm:    Perm,
    kind:    RegionKind,
    huge:    bool,                // 2 MiB alignment required when true
}

AddressSpace = struct {
    root:    FrameId,             // PML4 frame; refc retained by owner
    regions: IntervalTree<Region>, // augmented balanced tree keyed by vaddr
    cpus:    Bitmap,              // CPUs that may have this AS cached in TLB
    pcid:    u16,                 // 12-bit ASID, allocated at creation
}

SharedFrame = struct {            // explicit shared ownership per THPCS 4.1
    frame:   FrameId,
    refc:    AtomicU32,           // mediated by 10-frame-allocator retain/drop_ref
}
```
The interval tree supports `find(vaddr)`, `insert(Region)`, `remove(range)` in O(log n) with disjointness enforced; an insert overlapping an existing region is rejected with `KErr::Invalid`.

**Algorithm**
Page fault path (per-CPU, task context):
1. Switch to the faulting AS if needed; look up the region in the interval tree. No region or insufficient perm returns `KErr::Fault` to the fault handler which converts it to task termination or a registered fault event.
2. Classify: `Anon` maps a zeroed frame on first touch (frame contents are zero-filled by the allocator path before the PTE is installed); `File` resolves through the page cache (request to `55-filesystem.md`, then map); `Shared` maps the granted frame with the grant's perm mask.
3. For a write fault on a `refc > 0` frame (COW): copy the 4 KiB frame, drop the shared reference, install the private copy. Copy happens with the frame pinned; the source frame is never freed during the copy (retained first).
4. Install the PTE with a release store so a concurrently faulting CPU on another core observes the mapping only when complete (THPCS 16.4 publication).

`unmap(range) / mprotect(range)`:
1. Remove or modify region records; for each affected page, clear the PTE with a release store, then queue the page on this CPU's local invalidation list.
2. Perform all `invlpg` operations for the local CPU before acquiring any other lock.
3. For every CPU in `AS.cpus` other than self, send one reschedule-shootdown IPI carrying the batch; each target CPU drains its own pending list at the IPI. CPUs not in the bitmap are skipped.
4. `unmap` and `mprotect` return only after every target CPU has acknowledged invalidation. The POSIX-style visibility contract (accesses after return fault) is therefore maintained inside the syscall; no invalidation is deferred past the return (THPCS 11.3).
5. Freed frames drop their references after the last invalidation acknowledgement, never before.

Context switch: if the next task uses a different AS, load CR3 with the PCID; same-AS switches skip the load. The kernel is globally mapped in every PML4 (higher half), so kernel faults never require an AS switch.

**Invariants**
1. Regions in one AS are pairwise disjoint at every published point.
2. No mapping has `w` and `x` both true. The loader requests execute without write; writable code is rejected at the syscall layer.
3. Every present PTE points to a frame that the owner (anon set, page cache, or grant table) still holds a reference for. A frame is never returned to the allocator while a PTE can reference it.
4. A region record is never visible to a second CPU before its PTEs can fault-resolve consistently; region tree mutations happen under the AS lock, PTE installs are release stores.
5. `unmap`/`mprotect` return only after all target CPUs acknowledged TLB invalidation for the affected range.
6. `AS.cpus` is updated on every context switch that installs the AS; it is a superset of CPUs holding stale translations, never a subset.

**Integration Points**
Depends on: `10-frame-allocator.md` (`alloc`, `free`, `retain`, `drop_ref`), `40-interrupt-time.md` (IPI mechanism).
Depended on by: `25-process.md` (AS creation, teardown), `30-syscall-abi.md` (mmap-family entry), `50-io-completion.md` (user page pinning), `55-filesystem.md` (page cache mapping), `60-ipc-sync.md` (grant mapping).
Signatures at the boundary:
```text
fn as_create() -> Result<AddressSpace, KErr>
fn map(as: &mut AddressSpace, r: Region) -> Result<(), KErr>
fn unmap(as: &mut AddressSpace, range: VRange) -> Result<(), KErr>
fn mprotect(as: &mut AddressSpace, range: VRange, p: Perm) -> Result<(), KErr>
fn handle_fault(as: &AddressSpace, v: VAddr, acc: Perm) -> Result<(), KErr>
```

**Known Limitations**
R1 uses 4 KiB and 2 MiB pages only; 1 GiB pages are not implemented. There is no swap: memory pressure is handled by the OOM policy in `80-security.md` section on resource exhaustion, not by reclamation to disk. NUMA placement is first-touch only; mapped pages are never migrated between domains. `mprotect` narrowing a huge-page region may split it into 4 KiB mappings; splitting is implemented and costs a fresh PTE walk. Device mappings (`RegionKind::Device`) bypass the page cache and are uncached (UC- memory type); they require a driver handle with device rights.
