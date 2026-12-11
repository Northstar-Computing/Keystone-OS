# KS-FS Filesystem

**Abstract**
KS-FS is the native filesystem. It owns the on-disk format, the extent map, the page cache integration for file data, and crash-consistent updates. Inputs are file operations from the ring path and mount requests from boot. Outputs are file contents through the page cache and durable metadata after sync points.

**Formal Definitions**
```text
Block       = 4096 bytes          // one block per frame; block addresses are FrameId-like u64
Checksum    = u32                 // crc32c, hardware-accelerated (SSE4.2 is in the v2 baseline)

Inode       = struct {
    id:       u64,
    kind:     enum { File, Dir, Symlink },
    size:     u64,
    extents:  ExtentTree,          // B+ tree of Extent { logical, block, len }
    inline:   Option<[u8; 1024]>, // file data up to 1024 bytes stored in the inode
    ctime, mtime: u64,
}

SuperBlock  = struct {
    magic:    u64,
    root:     Block,               // root inode block, flipped atomically
    gen:      u64,                 // tree generation, increments per root flip
    uuid:     [u8; 16],
}

Txn         = struct {
    new_blocks: Vec<Block>,       // blocks written this transaction
    new_root:  Block,             // candidate root
}
```
Every metadata block carries a header with the tree generation and a crc32c over the block. A block whose generation does not equal the committed root generation is ignored during recovery.

**Algorithm**
Copy-on-write update path:
1. Stage all modified blocks as new allocations (`Txn.new_blocks`), never modifying live blocks in place. Leaf updates, extent changes, and inode writes all follow this rule.
2. Write the new blocks with the device; metadata root flips require the data blocks to be durable first. The storage path issues write commands with the force-unit-access flag when the device reports FUA support; otherwise a write-then-flush sequence is used and the flush completion is the durability point.
3. Atomically publish: write the new root block, then flip `SuperBlock.root` and increment `gen` with a single aligned 8-byte release store. Torn states are impossible because a reader either sees the old root with the old gen or the new root with the new gen; blocks of the other generation are ignored.
4. Free the old blocks only after the flip is durable (a following transaction reclaims them; the free list is itself COW).

Page cache integration: file data is cached as page cache frames (`15-virtual-memory.md` maps them on fault). Read path fills from the device through `50-io-completion.md`. Write path copies into the page cache and marks dirty; writeback batches 1 MiB per device queue and orders data before the metadata root flip (fsync forces both: data FUA, then root flip).

Small files (up to 1024 bytes) live inline in the inode and avoid block allocation entirely. Directory entries are records in B+ leaves keyed by name hash; rename is a single COW transaction covering both parents (atomic rename, no intermediate state observable after recovery).

Recovery: on mount, read the superblock, take the root with the highest valid generation whose blocks all checksum correctly; replay nothing (COW needs no journal). A torn root block is detected by checksum and the previous generation is used.

**Invariants**
1. Every reachable block verifies its crc32c; a failing block is treated as absent, never as data.
2. The published root is always the root of a fully written, fully durable tree; the flip is a single aligned atomic store (THPCS 11.3 applied to storage).
3. Data blocks of a file are durable before the metadata root flip that references them.
4. No live block is modified in place; in-place modification exists only for the superblock root field with the atomicity rule above.
5. Two overlapping extents for the same logical range of one inode never coexist (CEP-SMT-01 PROFILE:OWNERSHIP over extent insertion).

**Integration Points**
Depends on: `50-io-completion.md` (device I/O, FUA ordering), `10-frame-allocator.md` (page cache frames), `15-virtual-memory.md` (file-backed mapping), `25-process.md` (volume handles).
Depended on by: `25-process.md` (image loading), the shell and service manager (user space).
Signatures at the boundary:
```text
fn vol_mount(dev: Handle) -> Result<Handle, KErr>
fn fs_lookup(v: Handle, path: &Path) -> Result<Handle, KErr>
fn fs_read(v: Handle, fh: Handle, off: u64, buf: UserPtr, len: u32) -> Result<u32, KErr>
fn fs_write(v: Handle, fh: Handle, off: u64, buf: UserPtr, len: u32) -> Result<u32, KErr>
fn fs_fsync(v: Handle, fh: Handle) -> Result<(), KErr>
```

**Known Limitations**
No hard links in R1 (symlinks only). No quotas, no snapshots, no compression, no sparse files, no deduplication. One volume per mount; multi-volume namespace management is deferred with the mount manager to R2. Inline data is capped at 1024 bytes and files that grow beyond it migrate to extents on the next write transaction. The crc32c routine requires SSE4.2, which is inside the declared x86-64-v2 baseline; the AArch64 port will use the ARM crc32 instruction and that profile is unimplemented.
