# Network Stack

**Abstract**
This component owns the kernel-resident Ethernet, IPv4, IPv6, TCP, and UDP paths and the socket object model. Inputs are submission ring entries for send and receive, device completions, and socket operations. Outputs are delivered data in socket buffers, transmitted frames, and socket state transitions.

**Formal Definitions**
```text
Socket      = struct {
    id:       SockId,
    proto:    enum { Tcp, Udp },
    local:    EndPoint, remote: EndPoint,
    state:    TcpState,           // TCP only; UDP sockets are always Ready
    rx:       BoundedQueue<FrameId>,  // page-cache-backed receive frames, cap 1024 frames
    tx_q:     BoundedQueue<PinnedSet>,// pinned user frames awaiting completion
    quota:    ByteQuota,          // per-socket byte budget, default 4 MiB
}

EndPoint    = struct { addr: IpAddr, port: u16 }

FlowKey     = struct { src: IpAddr, dst: IpAddr, proto: u8, ports: (u16, u16) }
// hashed to a CPU via RSS table published by the NIC; the kernel does not rehash
```
The receive path owns frames from DMA to delivery; frames live in the page cache frame pool owned by this component (`10-frame-allocator.md` domain 0 preferred for LLC locality on the RSS queue CPU).

**Algorithm**
Receive path (MSI-X completion on the RSS queue CPU):
1. The NIC DMAs into a posted receive frame (one frame per packet, headroom 128 bytes for headers, MTU 1500 base; jumbo frames not supported in R1).
2. The ISR dequeues the completion, validates the descriptor (length bounds against the frame), and hands the frame to the stack in deferred work on the same CPU.
3. Header parse in place: bounds-check every header length against the received length before reading fields (THPCS 34.3). Checksum: devices on the supported list must offload IPv4 and TCP checksums; the stack verifies offloaded checksum status and computes a software fallback with a bounded routine when the device did not offload.
4. TCP processing on the flow CPU: lookup the socket by `FlowKey`, apply the state machine, then enqueue the frame in `rx`. If the queue is at capacity, the frame is dropped and counted per socket (declared backpressure policy; the stack never blocks in interrupt or deferred context, THPCS 15.3).
5. Wake the socket's readable event; the reader copies out through `recv` into a user buffer (one copy from the page cache frame to user memory; zero-copy grant receive is not implemented in R1).

Send path: `io_submit` with `NetSend` pins user pages, builds the segment headers in a per-CPU header scratch (never in the user buffer), and posts the pinned set to the NIC with a release store doorbell. Completion drops the pins. TCP congestion control: CUBIC. Retransmission timers ride the per-CPU timer heap of the flow CPU.

**Invariants**
1. A frame handed to the stack is either delivered to a socket queue, forwarded (not in R1), or dropped with a counter; it is never leaked and never double-enqueued.
2. Every header field access is preceded by a bounds check against the validated received length.
3. A pinned send frame stays pinned until the device completion acknowledgement (THPCS 14.2); the pin list is per request tag.
4. Socket queues are bounded by quota; the stack never blocks interrupt or deferred context on a full queue.
5. TCP state transitions are driven only on the flow CPU for a given socket; no two CPUs process the same socket concurrently.

**Integration Points**
Depends on: `50-io-completion.md` (rings, completions, pinning), `40-interrupt-time.md` (timers, deferred work), `10-frame-allocator.md` (receive frames).
Depended on by: `30-syscall-abi.md` (socket ops), the time synchronization service (NTP corrections to `40-interrupt-time.md`).
Signatures at the boundary:
```text
fn socket_create(proto: Proto, local: EndPoint) -> Result<Handle, KErr>
fn socket_connect(h: Handle, remote: EndPoint) -> Result<(), KErr>
fn socket_stats(h: Handle) -> SockStats        // drops, bytes, rtt, cw
```

**Known Limitations**
Wired Ethernet only in R1; the supported NIC list is declared per target and requires MSI-X, multiple queues, and checksum offload. No fragmentation support beyond the IPv4 minimum; jumbo frames are not supported. `recv` performs one copy; grant-mapped zero-copy receive is deferred. There is no forwarding, no VLAN, no ECN negotiation in R1. Loopback is implemented as a virtual device on the same submission path.
