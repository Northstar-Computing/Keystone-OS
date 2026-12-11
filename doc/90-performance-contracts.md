# Performance Contract Register

**Abstract**
This register owns the performance contracts for every performance-critical component, the qualification method, and the baseline definitions. Inputs are component objectives and measured results. Outputs are contract rows with evidence classes, and the acceptance decisions used by release qualification.

**Formal Definitions**
```text
PerfContract = struct {
    id:        ContractId,          // PC-<component>-<n>
    component: DocId,              // e.g. "20-scheduler"
    objective: Objective,          // a falsifiable statement with metric, tail, and target
    baseline:  BaselineId,         // comparison target, never empty
    evidence:  EvidenceClass,      // E0..E4 per CEP-SMT-01 section 9
    status:    enum { Draft, Measuring, Qualified, Failed },
}

Baseline     = struct {
    id:        BaselineId,
    system:    String,             // e.g. "Linux 6.12 LTS, config record BR-1"
    hw:        TargetId,           // from the 00-architecture matrix
    config:    String,             // pointer to the full tuning record
}

Claim        = struct { contract: ContractId, measured: Dist, env: EnvRecord }
Dist         = struct { p50: u64, p99: u64, p999: u64, n: u32 }   // n >= 30 per THPCS 40.4
```
No number in any component document is a performance claim unless it appears here first as an objective row. Objectives are stated with metric, tail percentile, and target; statuses start at Draft with evidence E0 (Unverified per CEP-SMT-01 section 9).

**Algorithm**
Qualification flow for a contract:
1. Declare the objective and baseline (this register).
2. Implement the candidate set per THPCS Appendix B (reference, O2, O3, LTO, PGO where applicable, unsafe, intrinsic, assembly, joint) and record which rows are applicable with reasons for the rest.
3. Measure per THPCS section 40: at least 30 trials after warm-up, affinity pinned, frequency governor fixed and recorded, distribution reported as p50, p99, p99.9. Outliers are kept in the record with a note; they are never silently dropped (THPCS 40.8).
4. Accept if the objective holds for the metric and tail under the recorded environment; mark the evidence class. A single best-case number never represents the component (THPCS 40.5).
5. Requalify on any trigger in THPCS 41.6 (compiler, target, or workload change).

Baseline set: the primary baseline is Linux 6.12 LTS on the same target hardware with a recorded configuration (governor performance, identical NIC and NVMe firmware, same benchmark binaries where the ABI allows; Keystone-side ports are compiled with the Tether toolchain at the recorded flags). The baseline record includes the full environment capture per THPCS 40.9.

Register rows (objectives, all Draft, all E0, all hardware Unknown until the target matrix is populated):

| ID | Component | Objective (metric, tail, target) | Baseline |
|---|---|---|---|
| PC-10-1 | Frame allocator | order-0 alloc via magazine: p50 < 50 ns, p99 < 150 ns | BR-1 |
| PC-10-2 | Frame allocator | order-0 free via magazine: p50 < 50 ns, p99 < 150 ns | BR-1 |
| PC-15-1 | Virtual memory | anonymous first-touch fault: p50 < 2 us, p99 < 8 us | BR-1 |
| PC-15-2 | Virtual memory | unmap 1 GiB region (256k pages), full invalidation acked: p99 < 3 ms | BR-1 |
| PC-20-1 | Scheduler | context switch incl. XSAVE: p50 < 800 ns, p99 < 2 us | BR-1 |
| PC-20-2 | Scheduler | wake-to-run cross-CPU (idle target, same LLC): p99 < 5 us | BR-1 |
| PC-20-3 | Scheduler | schedule() pick path, 16 runnable: p50 < 150 ns | BR-1 |
| PC-30-1 | Syscall | trivial non-blocking call round trip: p50 < 60 ns | BR-1 |
| PC-30-2 | Syscall | ABI page clock_gettime: p50 < 20 ns | BR-1 |
| PC-40-1 | Interrupt | ISR budget compliance: p99.9 < 2 us per registered ISR | BR-1 |
| PC-50-1 | I/O | 4 KiB random read, QD 1, warm cache miss: p99 < 15 us | BR-1 |
| PC-50-2 | I/O | 4 KiB random read, QD 32: throughput within 95% of device ceiling | BR-1 |
| PC-52-1 | Network | TCP RTT loopback half-trip: p50 < 15 us | BR-1 |
| PC-52-2 | Network | 1500 B TCP send syscall-to-doorbell: p50 < 5 us | BR-1 |
| PC-55-1 | Filesystem | 4 KiB page cache read hit: p50 < 1 us | BR-1 |
| PC-55-2 | Filesystem | fsync 64 KiB file, FUA path: p99 < 400 us | BR-1 |
| PC-70-1 | Boot | kmain to init spawn: < 400 ms | BR-1 |

**Invariants**
1. Every performance number in any document or commit message traces to a row in this register by ID.
2. No row advances to Qualified without the full distribution record and environment record.
3. Objective targets never appear in prose as achieved results; achieved results carry the row ID and the measurement record.
4. A contract that fails its objective stays Failed and blocks the release gate for that component (THPCS 48.2).
5. Baseline records are frozen at capture time; retuning a baseline requires a new BaselineId and a note in the row.

**Integration Points**
Depends on: `00-architecture.md` (target matrix), all component documents (objectives).
Depended on by: release qualification (THPCS Part XIII), the review protocol (`95-review-protocol.md`).
Signatures at the boundary:
```text
fn contract_add(c: PerfContract) -> Result<(), KErr>
fn claim_record(cl: Claim) -> Result<(), KErr>
fn contract_status(id: ContractId) -> Result<Status, KErr>
```

**Known Limitations**
No row has a measurement yet; the entire register is Draft at E0. The baseline BR-1 requires reference hardware that is not yet procured (target matrix CPU column Unknown). Porting benchmark binaries from the Linux baseline to Keystone requires the Tether toolchain and a declared port method; until the port method is recorded, throughput comparisons between systems are not valid and are not made.
