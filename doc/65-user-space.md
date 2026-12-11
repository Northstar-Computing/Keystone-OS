# User Space

**Abstract**
This component owns the init process, the service manager, the console driver, the shell, and the structured log. Inputs are the boot grants from 70 and service definitions from the boot config. Outputs are a running service set, an interactive text console, and a durable structured log.

**Formal Definitions**
```text
Service     = struct {
    name:     String,
    image:    Path,               // KEF image, verified by 25 at load
    grants:   GrantList,          // handles it receives, transfer-gated
    wants:    Vec<String>,        // dependency declarations; started in parallel where
                                  // safe (topological order over the declared graph)
    restart:  RestartPolicy,
}

RestartPolicy = struct {          // dampening: backoff doubles from 1 s to 60 s max;
    max_tries: u8,                // after 5 failures the service is marked failed and an
    backoff:  u64,                // audit event is recorded; escalation is a forced
}                                 // reclaim plus operator notification (R1-R4-4)

LogRing      = struct {           // pre-allocated at boot, 256 KiB
    ring:     [LogRec; N],        // fixed-size records, at most 128 B each; bounded
    head:     AtomicU32,          // formatting; no allocation and no I/O on the write
    chain:    [u8; 32],           // path (THPCS 34.10); hash-chained: each record
}                                 // carries sha256(prev) for integrity

Console      = struct {
    out:      Handle,             // VGA text console and serial console, both attached
    in:       Handle,             // PS/2 keyboard via the IOAPIC platform path (01)
    screen:   [u16; 80*25],       // text mode, ASCII in R1 (01, i18n deferred)
}
```

**Algorithm**
Init sequence (PID 1, the complete authority inventory at boot: console out, console in, root volume, boot config, log drain):
1. Parse the boot config (validated per 70 field rules).
2. Start the log service: drain the kernel LogRing to the protected destination file on the root volume; the file's handle is never granted to any other process; append-only, hash-chained records; retention 4 MiB with rotation (R1-R4-14).
3. Start the console service; start the network service (time synchronization supplies bounded step-monotonic adjustments to 40).
4. Start the shell on the console.
5. Supervise: on service exit, apply the RestartPolicy; failed services are reported on the console and in the log.

Service startup order is a topological sort over the declared wants graph, O(V + E), with parallel start where the partial order allows. The structured log write path is: format into a stack record (bounded 128 B), hash-chain, copy into the LogRing with a release store; the drain runs in the log service's task context. Read access to the drained log is console-only (65) or by a transfer-gated handle granted by init.

Shell builtins: ls, cat, stat, ps, kill, sysinfo (boot record and DomainStats), mount listing. The shell holds no handles beyond console and the transfer-gated mounts granted by init (R1-R5-6 rows 18 to 21, 24).

Cost: service start O(image size) per 25; supervision O(1) per event. Space: O(services) plus the fixed LogRing.

**Invariants**
1. The log write path performs no allocation and no I/O (enforcement: audit; checked in the restricted-context review).
2. Every log record is chained to its predecessor; the drain verifies the chain and a broken chain is an audit event (enforcement: audit).
3. The log destination handle is never granted to any process other than the log service (enforcement: construction-enforced by transfer gating).
4. Init's grant set is exactly the declared boot set; the authority inventory is recorded at boot in the first log records (enforcement: audit).
5. A failed service is never restarted beyond the declared policy; the failure is audited (enforcement: audit).

**Integration Points**
Depends on: 25 (spawn, images), 55 (config and log files), 30 (ABI), 40 (console input via the platform path), 60 (waits, events), 80 (audit events feed the log).
Depended on by: none (top of L3); the release process consumes its supervision records.
Signatures at the boundary:
```text
fn service_start(s: &Service) -> Result<Handle, KErr>
fn log_write(ev: LogEvent) -> Result<(), KErr>     // kernel-side, restricted context
fn console_write(s: &[u8]) -> Result<(), KErr>
```

**Known Limitations**
Single console in R1 (no multi-terminal switching). No login or accounts: R1 is single-operator, multi-process (01); accounts are deferred to R2. The log drain depends on the root volume being writable; if it is read-only, the LogRing wraps and the oldest records are lost, with an audit event. Console renders ASCII only (01); Unicode is deferred to R3.
