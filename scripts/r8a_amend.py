#!/usr/bin/env python3
# Pre-round-8 amendment: define the 19 remaining undefined boundary types (R7-R5-5 residual)
import sys
D = "/home/z/my-project/keystone-os/doc/"

def patch(path, old, new, tag):
    with open(D+path) as f: c = f.read()
    if old not in c or c.count(old) != 1:
        print(f"MISS {tag} in {path}"); return False
    with open(D+path, "w") as f: f.write(c.replace(old, new))
    print(f"ok {tag}"); return True

ok = True

# 05: PioWidth
ok &= patch("05-arch-primitives.md",
"`pio(port, width, val)`: typed port-I/O abstraction",
"""PioWidth    = enum { W8, W16, W32 }   // one of the three architecturally supported port
                                  // I/O widths (owner: here); every pio call declares its
                                  // width; a width mismatch with the device contract is
                                  // a review-checked defect (R7-R5-5 residual, R8-R5-0)
`pio(port, width, val)`: typed port-I/O abstraction""",
"R8a-05")

# 40: WorkCtx, IrqId, WcetBound, TimerKind, ClockKind, TimerTarget, CsprngState, HealthTests
ok &= patch("40-interrupt-time.md",
"DeferredWork = struct { fn_ptr: fn(ctx: &WorkCtx), ctx: WorkCtx }",
"""DeferredWork = struct { fn_ptr: fn(ctx: &WorkCtx), ctx: WorkCtx }
WorkCtx      = struct {           // the fixed-size context record carried with every
                                  // deferred item: one tagged union of { DmaC { ring,
                                  // cid }, Timer { ev: TimerEvent }, NetRx { frame },
                                  // Klog { rec } } with a declared size budget of 64 B,
                                  // no allocation at enqueue (owner: here; R7-R5-5
                                  // residual, R8-R5-0)
    tag:       u8,
    payload:   [u8; 56],
}
IrqId        = u8                 // registered interrupt line identity: the tuple
                                  // (vector, device) recorded at registration; the IrqId
                                  // is the vector for MSI-X and the mapped IOAPIC GSI for
                                  // the platform path (owner: here)
WcetBound    = u64                // ns; the declared worst-case execution-time bound of
                                  // a registered ISR, verified at qualification (90 rows
                                  // PC-40-1/PC-40-2; owner: here, mirrored in 90)
TimerKind    = enum { OneShot, OnIdle }  // the TimerEvent.kind domain (owner: here)
ClockKind    = enum { Tsc }        // the ClockSource.kind domain (owner: here); KS-B
                                  // will add Gtimer, unimplemented
TimerTarget  = enum { Task(TaskId), Flow(SockId), Kernel }  // the TimerEvent.target
                                  // domain (owner: here)
CsprngState  = struct {           // the ChaCha20 DRBG state: key and counter block,
                                  // 512-bit seed material, reseed counter and deadline
                                  // (owner: 80; the 40 pool is an instance; R7-R5-5)
    key:       [u8; 32],
    counter:   u64,
    reseed_at: u64,               // monotonic ns deadline
}
HealthTests  = struct {           // RDRAND startup and continuous health tests per 01:
                                  // repetition count test and adaptive proportion test
                                  // state (NIST SP 800-90B 2.5.4 class), owner: here
    rct_state: u32,
    apt_state: u32,
    apt_wins:  [u8; 512],
}""",
"R8a-40")

# 50: IovaArena
ok &= patch("50-io-completion.md",
"    arena:   IovaArena,           // per-device IOVA arena",
"""    arena:   IovaArena,           // IovaArena = struct { base: u64, end: u64,
                                  // alloc: BTreeMap<VRange, FrameSet> }, the per-device
                                  // allocator carved at ring and pool creation, static
                                  // steady-state (owner: here; R7-R5-5 residual, R8-R5-0)
""",
"R8a-50")

# 25: SigningKeyRef
ok &= patch("25-process.md",
"    key:       SigningKeyRef,      // the embedded root, or a delegated key whose usage",
"""    key:       SigningKeyRef,      // SigningKeyRef = enum { Root, Delegated(usize) },
                                  // an index into the compiled-in trust store resolved
                                  // at verify time (80 TrustStore; owner: 80; R7-R5-5
                                  // residual, R8-R5-0); the embedded root, or a
                                  // delegated key whose usage""",
"R8a-25")

# 60: WaitOutcome
ok &= patch("60-ipc-sync.md",
"fn wait_compare(addr: UserPtr, expected: u64, timeout: u64) -> Result<WaitOutcome, KErr>",
"""WaitOutcome  = enum { Woken, TimedOut, ValueChanged }  // wait_compare result before
                                  // KErr mapping: ValueChanged returns KErr::Again,
                                  // TimedOut maps KErr::TimeOut (owner: here; R7-R5-5
                                  // residual, R8-R5-0)
fn wait_compare(addr: UserPtr, expected: u64, timeout: u64) -> Result<WaitOutcome, KErr>""",
"R8a-60")

# 52: TcpState, IpAddr, ByteQuota
ok &= patch("52-network-stack.md",
"    state:    TcpState,           // TCP only; UDP sockets are always Ready",
"""    state:    TcpState,           // TcpState = enum { Closed, SynSent, SynRecv,
                                  // Established, FinWait1, FinWait2, CloseWait,
                                  // Closing, LastAck, TimeWait } (owner: here; R7-R5-5
                                  // residual, R8-R5-0); TCP only; UDP sockets are
                                  // always Ready""",
"R8a-52a")

ok &= patch("52-network-stack.md",
"EndPoint    = struct { addr: IpAddr, port: u16 }",
"""IpAddr      = enum { V4([u8; 4]), V6([u8; 16]) }  // owner: here (R7-R5-5 residual)
ByteQuota   = struct { bytes: u64, cap: u64 }  // per-socket sub-limit in bytes, default
                                  // 4 MiB, a sub-limit inside the process frame quota
                                  // (owner: here; R7-R5-5 residual, R8-R5-0)
EndPoint    = struct { addr: IpAddr, port: u16 }""",
"R8a-52b")

# 65: SysWrapper, LogEvent
ok &= patch("65-user-space.md",
"    wrappers: [SysWrapper; 13],   // one per published syscall (30), exact signatures",
"""    wrappers: [SysWrapper; 13],   // SysWrapper = struct { id: SyscallId, entry: fn
                                  // pointer with the 30-declared per-syscall signature
                                  // and effect } (owner: here; R7-R5-5 residual, R8-R5-0);
                                  // one per published syscall (30), exact signatures""",
"R8a-65a")

ok &= patch("65-user-space.md",
"LogRing      = struct {           // pre-allocated at boot, 256 KiB",
"""LogEvent    = struct {           // one structured log record: timestamp ns, source
                                  // DocId, event class, fixed 64 B payload slot, chain
                                  // sha256(prev) (owner: here; R7-R5-5 residual)
    ts:        u64,
    src:       u8,
    class:     u8,
    payload:   [u8; 64],
    chain:     [u8; 32],
}
LogRing      = struct {           // pre-allocated at boot, 256 KiB""",
"R8a-65b")

# 80: SecEvent
ok &= patch("80-security.md",
"Audit: security events (image verification failures,",
"""SecEvent    = struct {           // one audit record bound for the 65 structured log:
                                  // class (verify-fail, revoke, oom-kill, iommu-violation,
                                  // log-chain-break), actor ProcessId, detail payload
                                  // (owner: here; R7-R5-5 residual, R8-R5-0)
Audit: security events (image verification failures,""",
"R8a-80")

print("AMENDMENT", "ALL OK" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
