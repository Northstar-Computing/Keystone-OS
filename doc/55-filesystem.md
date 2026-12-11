# KS-FS Filesystem

**Abstract**
KS-FS is the native filesystem. It owns the on-disk format, the extent map, the page cache with its eviction policy, and crash-consistent updates. Inputs are file operations from the ring path and mount requests. Outputs are file contents through the page cache and durable metadata after sync points.

**Formal Definitions**
```text
Block       = u32                 // block index; 4096 bytes per block, one block per frame
Checksum    = u32                 // crc32c, hardware-accelerated (SSE4.2 is inside the
                                 // x86-64-v2 baseline, 01)

Inode       = struct {
    id:       FileId,             // u64, owned here (00)
    kind:     enum { File, Dir, Symlink },
    size:     u64,
    extents:  ExtentTree,          // B+ tree of Extent { logical, block, len }
    inline:   Option<[u8; 1024]>, // file data up to 1024 bytes stored in the inode
    ctime:    u64,                 // separate fields, both defined (R1-R5-23)
    mtime:    u64,
}

SuperBlock  = struct {
    magic:    u64,
    root:     Block,               // root inode block, flipped atomically
    gen:      u64,                 // tree generation, increments per root flip
    uuid:     [u8; 16],
}

Txn         = struct {
    new_blocks: Vec<Block>,
    new_root:  Block,
}

PageCache   = struct {
    frames:   LruList,             // eviction policy below; clean frames first,
                                  // dirty after writeback (R1-R2-15)
    charged:  BTreeMap<ProcessId, i64>,  // page-cache frames are charged to the
                                         // faulting or mapping process (80's OOM input)
}
```
FileId is owned here (00). crc32c is accidental-corruption detection only; on-disk authenticity is out of scope for the fixed root volume in R1 and is recorded as a limitation (R1-R4-17).

**Algorithm**
Copy-on-write update path:
1. Stage all modified blocks as new allocations; live blocks are never modified in place. Data blocks of a file are durable before the metadata root flip that references them: the storage path issues writes with the force-unit-access flag when the device reports FUA, otherwise a write-then-flush sequence whose completion is the durability point.
2. Atomically publish: write the new root block, then flip `SuperBlock.root` and increment `gen` with a single aligned 8-byte release store. A reader sees either the old root with the old gen or the new root with the new gen; blocks of the other generation are ignored during recovery.
3. Free the old blocks only after the flip is durable; the free list is itself COW.

Page cache integration and ownership (R1-R2-7): the page cache holds its own reference for every cached frame; a mapping holds one additional reference at fault; eviction removes the frame from the LRU list and drops the cache reference, so a frame with live mapping references stays allocated until they drain. Write path copies into the page cache and marks dirty; writeback batches 1 MiB per device queue.

Eviction policy (R1-R2-15): under memory pressure (80 stages), reclaim clean page-cache frames first (no I/O, immediate); then write back dirty frames within a bounded per-device budget; frames pinned for in-flight DMA are excluded until the device completes; only then does 80 proceed toward the kill stage.

Recovery on mount: read the superblock, take the root with the highest valid generation whose blocks all checksum correctly; replay nothing (COW needs no journal).

Mount-time validation invariants (R1-R4-17): per-block type and generation checks; extent bounds against device geometry; tree depth cap 4 and fan-in bounds per node; inode size bounds; any failure rejects the block as absent. `vol_mount` requires a transfer-gated block-device handle (25): mount authority is the transfer right on the volume handle, granted by init (65).

Renames are one COW transaction covering both parents; no intermediate state is observable after recovery. Inline data up to 1024 bytes avoids block allocation; growth beyond it migrates to extents on the next write transaction.

Cost: extent lookup and insert O(log n); read hit O(1) copy; writeback O(batch). Space: O(blocks) for the tree, O(cache size) for the page cache.

**Invariants**
1. Every reachable block verifies its crc32c; a failing block is treated as absent, never as data (enforcement: error at recovery).
2. The published root is always the root of a fully written, fully durable tree; the flip is a single aligned atomic store (enforcement: construction-enforced; THPCS 11.3 applied to storage).
3. Data blocks are durable before the metadata root flip that references them (enforcement: audit; the FUA or flush completion is the check).
4. No live block is modified in place; the only in-place store is the superblock root field under rule 2 (enforcement: audit).
5. Two overlapping extents for the same logical range of one inode never coexist (enforcement: error; verified in 92 row VP-55-1, CEP-SMT-01 OWNERSHIP).
6. Mount validation rejects any structurally invalid block as absent (enforcement: error; the table in the Algorithm section is the check list).

**Integration Points**
Depends on: 50 (device I/O, FUA ordering), 10 (page cache frames), 15 (file-backed mapping, private and shared flags), 25 (volume handles, ImageSource reads reach 25 only via 30's composition point).
Depended on by: 25 (image reads via 30), 30 (file ops), 65 (init and the shell).
Signatures at the boundary:
```text
fn vol_mount(dev: Handle) -> Result<Handle, KErr>          // transfer-gated (25)
fn fs_lookup(v: Handle, path: &Path) -> Result<Handle, KErr>
fn fs_read(v: Handle, fh: Handle, off: u64, buf: UserPtr, len: u32) -> Result<u32, KErr>
fn fs_write(v: Handle, fh: Handle, off: u64, buf: UserPtr, len: u32) -> Result<u32, KErr>
fn fs_fsync(v: Handle, fh: Handle) -> Result<(), KErr>
```

**Known Limitations**
No hard links in R1 (symlinks only). No quotas, no snapshots, no compression, no sparse files, no deduplication. One volume per mount; the mount manager is deferred to R2 with removable media. Whole-device volumes only; the GUID partition table is deferred to R2. The crc32c routine requires SSE4.2, inside the declared baseline (01); the AArch64 port uses the ARM crc32 instruction and that profile is unimplemented.
