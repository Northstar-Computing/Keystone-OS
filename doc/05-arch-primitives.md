# Architecture Primitives

**Abstract**
This component owns the per-CPU areas, atomics and barriers, inter-processor interrupts, TLB operations, the context-switch core, and the entry trampolines for interrupts and system calls. Inputs are requests from L1 and L2 components. Outputs are the completed primitive operations and, for shootdowns, acknowledgment state.

**Formal Definitions**
```text
PerCpu = struct {
    self:      *PerCpu,            // GS base; fixed at bring-up (70)
    cpu:       CpuId,
    current:   AtomicU64,          // current TaskId, published before interrupts on entry
    kstack:    *u8,                // per-CPU kernel stack top, 16 KiB, guard page below
    ist_stack: *u8,               // interrupt stack, 8 KiB (IST1)
    nmi_stack: *u8,               // NMI stack, 4 KiB (IST2)
    df_stack:  *u8,               // double-fault stack, 4 KiB (IST3)
    entry_depth: AtomicU32,       // NMI-in-entry tolerance flag (R1-R3-2)
    quiesce_gen: AtomicU64,       // incremented at every safe point and schedule (20)
}

BatchDesc = struct {              // shootdown batch, reference-counted
    range:    VRange,
    full_as:  bool,               // above the 64-page threshold: single PCID flush
    pcid:     u16,                // target AS PCID
    ack:      AtomicU32,          // remaining acknowledgements
}

AckState  = enum { Done, Pending, Failed }
CpuBitmap = u64                  // bit per CPU, 0..63
```

Per-profile ordering contract: KS-A (x86-64 TSO) release stores are ordered and plain loads are ordered; KS-B requires acquire loads at consumers and a release barrier before device doorbell stores. Every ordering claim in an L1 or L2 document names its profile through these primitive names.

**Algorithm**
`ipi_shootdown(cpus, batch)`: for each target CPU in the bitmap, send the shootdown vector carrying a pointer to the shared BatchDesc; the receiving CPU applies INVPCID by PCID (or a full flush when `full_as`), decrements `ack` with a release store, and returns from the IPI; the initiator waits without holding any other lock and returns Done when `ack` reaches zero. A BatchDesc above the 64-page threshold sets `full_as`, so each target performs one PCID flush instead of per-page invalidation. Cost: O(k) in target CPUs, O(1) per target, space O(1) per batch.

`context_switch_core(cur, next)`: the outgoing task is marked on-CPU (not wakeable, not on any runqueue) until its context save completes; the save is XSAVEOPT for vector state sized from the boot CPU, then callee-saved GPRs; the subsequent publication (enqueue or rq lock handoff, 20) is the release point; the acquiring CPU's access to the saved context is ordered by the corresponding acquire (THPCS 16.4). The register-switch portion runs with interrupts disabled; interrupts are re-enabled after the switch (20 invariant 6).

`tlb_invalidate_local(range)`: applies only when the current AS is the target AS; cross-address-space operations go through `ipi_shootdown`, since `invlpg` affects only the invoking CPU's current PCID context (R1-R1-8).

Entry trampolines (syscall and interrupt) are defined normatively in 30 and 40; this component owns the per-CPU state they publish and the IST assignments above.

**Invariants**
1. PerCpu.current is published before interrupts are enabled on any entry path (enforcement: panic, checked by the entry-audit checklist).
2. A BatchDesc is alive until ack reaches zero; it is never reused while pending (enforcement: construction-enforced by the reference count, verified in 92 row VP-05-2).
3. The context-save publication establishes happens-before for every later reader of TaskCtx (enforcement: construction-enforced, verified in 92 row VP-05-3).
4. IST stacks have guard pages below them and are never used by task context (enforcement: panic on the guard page).

**Integration Points**
Depends on: 70 (bring-up: per-CPU allocation, IST setup).
Depended on by: 15 (tlb_invalidate_local, ipi_shootdown, BatchDesc), 20 (context_switch_core, ipi_resched, per-CPU areas, quiesce_gen), 30 (entry trampoline state), 40 (ipi vector allocation, entry_depth), 50 and 52 (fence_release, fence_acquire, per-profile doorbell ordering).
Signatures at the boundary:
```text
fn ipi_resched(cpu: CpuId) -> Result<(), KErr>
fn ipi_shootdown(cpus: CpuBitmap, batch: &BatchDesc) -> Result<AckState, KErr>
fn tlb_invalidate_local(r: VRange) -> Result<(), KErr>
fn fence_release() -> (); fn fence_acquire() -> ()
fn context_switch_core(cur: &mut TaskCtx, next: &TaskCtx) -> Result<(), KErr>
fn percpu(cpu: CpuId) -> Result<&PerCpu, KErr>
```

**Known Limitations**
One shootdown vector and one reschedule vector exist; vector allocation is fixed at boot. BatchDesc payload is a pointer, so at most one outstanding batch per initiator is supported in R1; concurrent initiators queue by the per-CPU batch lock. The XSAVE area is sized from the boot CPU; heterogeneous XSAVE component sets are out of scope for the declared target (single-CPU-model requirement recorded in 01).
