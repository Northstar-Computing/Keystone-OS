# THPCS-STD-001
# High-Performance Tether, Unsafe Assembly, and Machine-Level Engineering Standard

**Version:** 2.0.0  
**Status:** Expanded Normative Master Specification  
**Classification:** Maximum-Performance Systems Engineering  
**Primary Language:** Tether (TTH-001 through TTH-021)  
**Assembly Language:** Tether unsafe inline assembly (`unsafe { asm!(...) }`)  
**Compiler Backend:** LLVM  
**Target Architectures:** x86-64 and AArch64  
**Verification Architecture:** TOBA, TMA, TAIE, cvc5, Z3, Lean 4, and Carcara  
**Conformance Model:** One unified standard; no reduced conformance tiers  
**Supersedes:** THPCS-STD-001 version 1.0.0

---

# Document Control

## Change Summary

Version 2.0.0 substantially expands the version 1.0.0 standard. It adds explicit requirements for specification dependencies, language and ABI contracts, data representation, ownership state transitions, allocation domains, virtual memory, cache coherency, execution contexts, concurrency protocols, assembly review, compiler reproducibility, security engineering, verification evidence, benchmarking methodology, release qualification, and operational governance.

This revision is intentionally strict. It does not make unsafe operations inherently forbidden; it requires them to be isolated, justified, bounded, reviewed, and supported by evidence. It does not permit a performance target to override correctness, memory safety, security, or determinism contracts.

## Specification Dependencies and Assumptions

THPCS references Tether language rules and subsystems identified as TTH-001 through TTH-021, including TOBA, TMA, TAIE, TTP, and the TTH-008 memory model. The source material supplied for this revision names those systems but does not contain their complete normative definitions.

Accordingly:

1. THPCS defines requirements for how those subsystems MUST be used and audited.
2. THPCS does not silently invent a grammar, type-system rule, memory-model rule, or compiler guarantee that belongs to a missing TTH specification.
3. Every production implementation MUST maintain a dependency register mapping each referenced TTH identifier to an exact specification version, revision, or source commit.
4. An absent, ambiguous, or contradictory dependency MUST be recorded as an unresolved compliance issue. It MUST NOT be replaced by an undocumented assumption.
5. Where this document establishes a stricter engineering requirement than a referenced TTH document, the stricter requirement applies to THPCS conformance unless the governing TTH authority explicitly resolves the conflict.

The names and syntax used in examples are normative only where this document explicitly says they are. Illustrative pseudocode MUST NOT be mistaken for a complete Tether grammar.

---

# PART I. FOUNDATIONAL REQUIREMENTS

# 0. Authority, Scope, and Normative Terminology

## 0.1 Scope

THPCS defines a rigorous engineering standard for maximum-performance systems software written in Tether and, where justified, architecture-specific unsafe inline assembly.

It applies to production code, compiler intrinsics, generated code, runtime components, low-level libraries, hardware-facing components, and optimization tooling maintained as part of a THPCS project.

The standard governs:

- Tether source organization, explicitness, type declarations, and effect declarations.
- Ownership, borrowing, aliasing, lifetime, initialization, and destruction.
- Pointer provenance, address spaces, object representation, and layout.
- Allocation, region management, virtual memory, physical memory, and resource accounting.
- Cache hierarchy, TLB behavior, DMA, MMIO, and device interaction.
- Task, interrupt, NMI, boot, exception, and other execution contexts.
- Threading, atomics, locks, lock-free algorithms, reclamation, and progress guarantees.
- Unsafe blocks, inline assembly, compiler contracts, and ABI preservation.
- x86-64 and AArch64 instruction selection, SIMD, and microarchitecture qualification.
- LLVM lowering, optimization passes, link-time optimization, and profile-guided optimization.
- TAIE abstract interpretation, SMT-assisted verification, Lean proof development, and proof-certificate checking.
- Testing, fuzzing, static analysis, model checking, benchmarking, and performance qualification.
- Security properties, constant-time behavior, hardening, supply-chain integrity, and release governance.

## 0.2 Engineering Objective

The central objective is to maximize useful, correct work completed per unit of time on the declared target hardware and workload.

The phrase *useful performance* excludes gains obtained by:

- Producing incorrect results.
- Violating Tether ownership, lifetime, or provenance rules.
- Introducing data races or invalid synchronization.
- Violating the ABI or target ISA contract.
- Removing required security checks.
- Changing required numerical semantics.
- Exceeding resource, power, thermal, timing, or determinism constraints.
- Making the build or result impossible to reproduce or audit.

## 0.3 Normative Terminology

The terms **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, **MAY**, and **OPTIONAL** are to be interpreted as binding requirement levels.

| Term | Meaning |
|---|---|
| MUST / REQUIRED / SHALL | Absolute requirement for applicable implementations. |
| MUST NOT / SHALL NOT | Absolute prohibition for applicable implementations. |
| SHOULD | Strong recommendation; a deviation requires a recorded technical justification and approval. |
| SHOULD NOT | Strong discouragement; a deviation requires a recorded technical justification and approval. |
| MAY / OPTIONAL | Permitted but not required. |
| PROHIBITED | Explicitly forbidden, regardless of local convenience. |
| QUALIFIED | Meets the specified evidence and acceptance requirements for a declared target and workload. |
| VERIFIED | Supported by a stated proof or verification method with documented assumptions and scope. |
| TESTED | Exercised by tests; not thereby mathematically proven. |
| UNKNOWN | Not established by available evidence. |

## 0.4 Applicability

A requirement applies whenever a component uses the relevant capability or enters the relevant execution context. A project MUST NOT claim a requirement is inapplicable merely because it has not documented the capability it uses.

For example, a component that accesses a device register is subject to MMIO requirements even if its design document calls the operation ordinary memory access.

## 0.5 Unified Conformance

There are no reduced conformance tiers. A project claiming THPCS conformance MUST satisfy every applicable requirement in this standard.

A project MAY identify unsupported targets or unimplemented optional subsystems. It MUST NOT label an incomplete implementation as fully conformant. Any waiver MUST be explicit, scoped, approved by the designated authority, and reported as a conformance exception. A waiver does not convert a violation into compliance.

## 0.6 Correctness Has Priority

Correctness, memory safety, ownership invariants, security contracts, ABI correctness, and required determinism are hard constraints.

No benchmark result, schedule pressure, code-size target, or performance claim can authorize violation of those constraints.

## 0.7 Requirement Traceability

Every production component MUST have traceability from:

1. Its stated requirements.
2. Its source modules and generated sources.
3. Its public interfaces and effect declarations.
4. Its tests and static analyses.
5. Its proofs and assumptions, where applicable.
6. Its build configuration.
7. Its benchmark and qualification records.
8. Its release artifact.

Traceability records MUST identify exact revisions rather than relying on mutable branch names.

## 0.8 Engineering Records

A THPCS project MUST maintain a controlled location for architecture decisions, threat models, performance contracts, verification evidence, known limitations, deviations, and release records.

Records MUST identify an owner, creation date, affected component, applicable target, status, and revision. Superseded records MUST remain discoverable for audit purposes.

---

# PART II. LANGUAGE FOUNDATION AND SOURCE ENGINEERING

# 1. Mission and Performance Philosophy

## 1.1 Primary Objective

Optimization MUST target the complete relevant execution path, not isolated source expressions. The path includes Tether semantics, ownership operations, effect propagation, unsafe boundaries, LLVM IR, machine-code generation, ABI transitions, memory-system behavior, and the target processor.

## 1.2 Explicitness Principle

Tether's explicitness requirements MUST make material costs and side effects visible at the source boundary.

Operations that allocate, block, perform I/O, mutate externally visible state, access devices, synchronize, panic, or cross an FFI boundary MUST expose the relevant effects through the applicable Tether mechanism.

An API MUST NOT disguise an expensive or context-sensitive operation behind a harmless-looking accessor.

## 1.3 Whole-Program Optimization

Performance-critical components MUST be assessed in their real call graph and deployment context. A local transformation MUST be rejected when it improves a microbenchmark but degrades the declared workload, increases tail latency beyond its contract, or violates resource limits.

## 1.4 Algorithm Before Instruction Tuning

The project MUST first determine whether the algorithm performs unnecessary work. Asymptotic complexity, data representation, access locality, batching, and work elimination MUST be examined before instruction-level tuning is accepted.

## 1.5 Evidence-Based Engineering

Source appearance is not performance evidence. Low-level syntax, unsafe blocks, intrinsics, handwritten assembly, and wider vector types MUST NOT be presumed faster.

Every accepted optimization MUST have:

- A stated bottleneck hypothesis.
- A correctness argument.
- A reproducible baseline.
- A measured candidate result.
- An explanation of target and workload applicability.
- A record of trade-offs, including code size and resource use.

# 2. Source Architecture and Module Boundaries

## 2.1 Module Responsibilities

Every module MUST have a documented responsibility and MUST avoid unrelated ownership of global state, allocators, device access, or synchronization policy.

A module SHOULD expose the smallest public interface that satisfies its consumers. Implementation-only details MUST remain private unless an explicit ABI or interoperability requirement makes them public.

## 2.2 Layering

Projects SHOULD separate at least the following logical layers where applicable:

1. Pure algorithms and data transformations.
2. Tether-safe resource and ownership abstractions.
3. Allocation and memory-management services.
4. Synchronization and execution-context services.
5. Hardware and architecture interfaces.
6. Platform integration and FFI boundaries.
7. Application or subsystem policy.

Higher-level modules MUST NOT bypass lower-level invariants by directly manipulating internal state.

## 2.3 Dependency Direction

Dependencies MUST be acyclic unless a cycle is explicitly modeled and justified by the language or build architecture. A low-level memory primitive MUST NOT depend on high-level application policy.

## 2.4 Public API Contracts

Every public API MUST document:

- Parameter and return-value types.
- Ownership consumed, borrowed, or returned.
- Whether references may alias.
- Effects and possible failures.
- Required execution context.
- Initialization and destruction responsibilities.
- Thread-safety and reentrancy properties.
- Any alignment, capacity, lifetime, or device-state preconditions.
- Whether behavior is deterministic.

## 2.5 Generated Source

Generated Tether source MUST be reproducible from declared inputs. Generators MUST validate their inputs, produce deterministic output where required, and identify the generator version.

Generated code MUST pass the same semantic analysis, static checks, tests, and review requirements as handwritten code. Generated status MUST NOT be used to excuse missing audits.

# 3. Explicit Language and Type Requirements

## 3.1 Explicit Type Declarations

Where TTH-003 requires explicit types, all variables, parameters, return types, generic arguments, and externally visible constants MUST have explicit types.

The compiler MUST reject prohibited inference rather than silently selecting a representation. Diagnostics SHOULD identify the missing type and the source location.

## 3.2 Numeric Width and Signedness

Every integer used in a representation-sensitive operation MUST have an explicit width and signedness. Conversions MUST state whether they are checked, saturating, wrapping, sign-extending, zero-extending, or bit-preserving.

A conversion MUST NOT silently discard high-order bits or reinterpret a signed value as unsigned.

## 3.3 Arithmetic Semantics

The language and project MUST define the behavior of overflow, division by zero, shifts outside the operand width, signed minimum divided by negative one, and invalid floating-point operations.

Code MUST NOT rely on behavior that is unspecified by the governing TTH language definition. Where checked arithmetic is required, failure MUST be handled explicitly.

## 3.4 Boolean and Enumeration Representation

Boolean and enumeration values MUST have valid representations at every safe boundary. Unsafe code that receives externally supplied bits MUST validate that those bits represent a valid value before constructing a typed value with validity invariants.

## 3.5 Generic Parameters

Generic arguments MUST be explicit where required by TTH-003. Monomorphization and specialization MUST preserve semantic contracts and MUST have bounded code-size impact for production targets.

## 3.6 Trait and Dispatch Behavior

Static dispatch MUST be preferred when it meets the design requirement and produces acceptable code size. Dynamic dispatch MUST be explicit and documented, including the storage, vtable, lifetime, and branch costs it introduces.

## 3.7 Representation Attributes

Representation, alignment, packing, and layout attributes MUST be truthful and MUST be validated against the target ABI. An alignment assertion MUST NOT exceed the actual guarantee of the backing storage.

## 3.8 No Accidental ABI

Internal type layout MUST NOT become a public binary contract accidentally. Any type crossing a stable ABI boundary MUST have an explicit representation contract and compatibility policy.

# 4. Ownership, Borrowing, and Lifetime Engineering

## 4.1 Ownership Authority

Each owned resource MUST have one clearly identified owner at any point in its lifetime, except where the applicable Tether abstraction explicitly defines shared ownership.

Ownership transitions MUST be represented using the Tether-defined mechanisms. Under the supplied THPCS language model, moving a non-`Copy` value requires explicit `move`.

## 4.2 Borrow Lifetimes

Every borrow MUST remain within the validity interval of the originating owner. A raw pointer derived from a borrow MUST NOT outlive the borrow unless a separately specified unsafe contract proves the backing allocation remains valid.

## 4.3 Shared and Exclusive Access

Shared references MUST NOT be used to mutate ordinary non-atomic state. Exclusive mutable access MUST be exclusive for the complete interval required by the Tether borrowing rules.

Unsafe code MUST NOT create aliases that invalidate a safe borrow, even when the machine instruction sequence appears to work on a particular compiler version.

## 4.4 Ownership State Machines

Resource abstractions SHOULD define explicit states such as:

- Uninitialized.
- Initialized and owned.
- Borrowed.
- In transfer.
- Published to another execution context.
- Device-owned.
- Retired but not reclaimable.
- Reclaimable.
- Destroyed.

Transitions MUST define the operation that authorizes the transition, the responsible owner, and the conditions under which the transition is valid.

## 4.5 Initialization

Storage MUST NOT be read as a valid `T` until all fields and invariants required by `T` have been initialized.

Partially initialized values MUST remain represented by an initialization-aware type or state. Error paths MUST release or safely retain every initialized subresource without reading uninitialized storage.

## 4.6 Destruction and Cleanup

The destruction policy MUST be explicit. Where Tether prohibits silent destruction, resources MUST be released through `drop()`, `defer`, or an explicitly consuming operation supported by the language.

Cleanup operations MUST specify whether they can fail, block, allocate, perform I/O, or require a particular execution context.

## 4.7 Partial Failure

Every multi-step initialization or acquisition sequence MUST define rollback behavior. If rollback can itself fail, the design MUST state how the remaining resource is tracked and eventually released.

## 4.8 Pinning and Address Stability

Any object whose address must remain stable MUST use a documented address-stability abstraction. Moving, reallocating, or compacting such an object MUST be prohibited while address-dependent invariants remain active.

## 4.9 TOBA Enforcement

TOBA MUST report ownership, borrow, lifetime, and aliasing violations with actionable diagnostics. Suppression of a TOBA diagnostic MUST require a narrowly scoped justification and review. A successful compile MUST NOT be described as a proof of properties outside TOBA's documented analysis scope.

# 5. Prohibited Tether Features and Practices

## 5.1 Implicit Type Inference

PROHIBITED where disallowed by TTH-003. Representation-sensitive types MUST be written explicitly.

## 5.2 Implicit Heap Allocation

PROHIBITED. Every heap allocation MUST identify its allocator or allocation domain and declare the applicable allocation effect.

## 5.3 Implicit Ownership Transfer

PROHIBITED for non-`Copy` values. Every transfer MUST be visible in source and review.

## 5.4 Implicit Borrowing and Dereferencing

PROHIBITED where disallowed by TTH-004. Borrow and dereference operations MUST be explicit.

## 5.5 Implicit Numeric Coercion

PROHIBITED. Every narrowing, widening, signedness change, or bit reinterpretation MUST be explicit.

## 5.6 Silent Destruction

PROHIBITED where disallowed by TTH-004 and TTH-007. Resource cleanup MUST be explicit and auditable.

## 5.7 Unrestricted Interior Mutability

PROHIBITED in safe code except through explicitly synchronized abstractions permitted by Tether.

## 5.8 Implicit Dynamic Dispatch

PROHIBITED. Vtable-based dispatch MUST be explicit.

## 5.9 Unbounded Stack Allocation

PROHIBITED. Dynamic stack use MUST have a verifiable upper bound and MUST be checked against the target's stack budget.

## 5.10 Unjustified Assumptions

PROHIBITED:

- Unjustified `#[assume(...)]` or equivalent compiler assumptions.
- False alignment or layout assertions.
- Invalid non-null pointer wrappers.
- False `Send` or `Sync` implementations.
- Assumptions about initialization not established by the construction path.
- Assumptions about device completion not established by a device protocol.

## 5.11 Hidden Side Effects

Macros, helpers, accessors, and generic abstractions MUST NOT conceal allocation, blocking, synchronization, I/O, mutation, panic, or unsafe operations from their documented effect contracts.

# 6. Effects, Failures, and Execution Contracts

## 6.1 Effect Declarations

Every function MUST declare the effects required by the Tether effect system. At minimum, the project MUST distinguish relevant effects for allocation, I/O, synchronization, blocking, device access, mutation of external state, panic, and FFI.

The exact effect vocabulary MUST be taken from the governing TTH specification; THPCS MUST NOT invent an incompatible compiler syntax.

## 6.2 Effect Propagation

A caller MUST account for the complete effects of every callee. Wrappers MUST NOT erase or narrow effects unless they genuinely establish a stronger contract.

## 6.3 Pure Functions

A function declared pure MUST NOT read or mutate mutable global state, hardware state, time, random state, or other external state unless the Tether language definition explicitly models that access as pure.

## 6.4 Failure Representation

Fallible operations MUST use an explicit failure representation such as `Result<T, E>` or the language's designated equivalent. Failure MUST NOT be silently converted into success or ignored.

## 6.5 Panic and Unwinding

The project MUST select a defined panic policy for each target. Panic behavior across FFI boundaries MUST be specified. A panic MUST NOT cross an `extern "C"` boundary unless the ABI and both sides explicitly support that behavior.

## 6.6 Error Context

Error values SHOULD identify the failed operation and enough context to diagnose the failure without exposing secrets or creating unbounded formatting work in a restricted context.

## 6.7 Context-Specific API Contracts

Functions that allocate, block, sleep, schedule, acquire a potentially contended lock, perform unbounded work, or use general-purpose I/O MUST declare the contexts in which they are permitted.

# PART III. MEMORY AND RESOURCE ENGINEERING

# 7. Pointer Provenance and Address-Space Integrity

## 7.1 Provenance Preservation

Every dereferenceable pointer MUST have valid provenance under the governing Tether model. A numeric address alone MUST NOT be treated as sufficient authority to access memory.

## 7.2 Pointer Arithmetic

Pointer arithmetic MUST remain within the bounds and provenance of the originating allocation, including the permitted one-past-end state where defined by Tether.

Arithmetic MUST NOT wrap into another allocation or manufacture access to adjacent objects.

## 7.3 Integer-to-Pointer Conversion

Integer-to-pointer conversion MUST use an explicitly defined provenance-recovery or hardware-mapping operation. The resulting pointer MUST carry a documented authority, address space, alignment, and lifetime contract.

## 7.4 Address Spaces

Ordinary RAM, MMIO, device memory, executable memory, physical addresses, virtual addresses, and special address spaces MUST remain distinguishable in types or equivalent compiler-visible contracts.

## 7.5 Raw Pointer Lifetime

A raw pointer MUST NOT be retained beyond the lifetime of its backing allocation, mapping, pin, or authorization. The owner MUST be able to establish when all dependent pointers have ceased to be usable.

## 7.6 Pointer Comparison

Pointer ordering and subtraction MUST be limited to cases defined by the language and allocation model. Relational comparison between unrelated allocations MUST NOT be used as a portable ordering mechanism.

## 7.7 Pointer Metadata

Fat-pointer metadata, slice lengths, trait-object metadata, and address-space metadata MUST be preserved and validated when converting representations.

# 8. Object Layout, Alignment, and Initialization

## 8.1 Layout Stability

Any type whose layout is observed outside its defining module MUST have an explicit layout contract. Internal layout MAY change only where no external consumer depends on it.

## 8.2 Alignment

Allocators and object constructors MUST satisfy the declared alignment. Over-aligned values MUST NOT be placed in storage that guarantees less alignment.

## 8.3 Padding Bytes

Padding bytes MUST NOT be assumed initialized or stable unless the language and construction path guarantee it. Hashing, comparing, serializing, or transmitting raw object bytes MUST account for padding and invalid representations.

## 8.4 Serialization

External formats MUST use explicit serialization and validation. Raw memory copies MUST NOT be treated as serialization unless representation, endianness, padding, and validity are all part of the format contract.

## 8.5 `Uninit<T>`

`Uninit<T>` storage MUST NOT be read as `T` until initialization is complete and verified. Every field, discriminant, and nested invariant MUST be established before conversion to an initialized value.

## 8.6 Copy Operations

`memcpy`-style operations MAY be used only where the type's representation and validity rules permit bytewise copying. Types with ownership, self-references, drop behavior, pointer metadata, or internal invariants require a type-specific operation unless their specification explicitly permits raw copying.

## 8.7 Zero Initialization

Zero-filled bytes MUST NOT be assumed to represent a valid value of every type. A zero-initialization operation MUST be restricted to types for which the representation is proven valid.

# 9. Allocation and Resource Domains

## 9.1 Allocation Authority

Dynamic allocation MUST be isolated to approved allocator interfaces. Every allocation MUST identify:

- Allocator or allocation domain.
- Requested and granted size.
- Alignment.
- Ownership recipient.
- Lifetime and reclamation condition.
- Failure behavior.
- Applicable execution contexts.
- Accounting category.

## 9.2 No Hidden Allocation

A container, formatting function, closure, iterator, string conversion, error path, or standard-library helper MUST NOT allocate without an explicit and documented allocation effect.

## 9.3 Capacity Planning

Bounded-resource components MUST define capacity limits. Capacity exhaustion MUST have explicit behavior and MUST NOT silently trigger an unbounded fallback.

## 9.4 Allocation Failure

Allocation failure MUST be propagated or handled according to a documented policy. A production subsystem MUST NOT assume allocation cannot fail unless the allocator's contract proves that property for the exact domain and operating conditions.

## 9.5 Allocator Separation

Projects SHOULD separate allocation domains when lifetime, execution context, security, or performance requirements differ. Examples include boot-time allocation, per-task allocation, interrupt-safe pools, DMA-capable buffers, and long-lived kernel objects.

## 9.6 Deallocation

Deallocation MUST use the allocator and layout contract corresponding to the allocation. Double-free, mismatched allocator use, invalid layout, and premature reclamation MUST be prevented by the ownership design and verified where feasible.

## 9.7 Reallocation

Reallocation MUST invalidate or update every dependent pointer and reference according to the ownership model. A reallocation MUST NOT occur while incompatible borrows or device references remain active.

## 9.8 Resource Accounting

Long-running systems SHOULD track allocation counts, live bytes, peak bytes, fragmentation, allocation failures, and per-domain limits. Diagnostics MUST avoid unsafe recursion into the allocator being diagnosed.

# 10. Regions, Pools, and Lifetime-Based Allocation

## 10.1 Region Contracts

A region MUST define its owner, capacity, alignment policy, allocation policy, and destruction point.

## 10.2 Region Reset

A region MUST NOT be reset while any reference, pointer, DMA operation, task, or device can still access its contents.

## 10.3 Pool Contracts

A fixed-size pool MUST define object size, alignment, capacity, free-list integrity, concurrency policy, exhaustion behavior, and reclamation rules.

## 10.4 Interrupt-Safe Pools

Any pool usable in interrupt context MUST have a bounded operation time and MUST NOT rely on a blocking lock or unbounded retry loop.

## 10.5 Fragmentation

Allocators used by long-lived or real-time paths MUST define how fragmentation is measured and controlled. Worst-case allocation behavior MUST be considered where a hard timing contract exists.

# 11. Virtual Memory and Physical Memory

## 11.1 Mapping Contracts

Every mapping MUST declare virtual range, physical backing, permissions, cacheability, address space, ownership, lifetime, and mapping granularity.

## 11.2 Permission Discipline

Writable and executable permissions SHOULD be separated. A region MUST NOT become executable merely because it is writable or because a convenience mapping API defaults to broad permissions.

## 11.3 Mapping Changes

Permission or address changes MUST include the architecture-required synchronization and translation invalidation steps. The implementation MUST account for other processors that may retain stale translations.

## 11.4 Page Ownership

Physical pages MUST have explicit ownership and state. A page MUST NOT be returned to an allocator while a CPU mapping, DMA engine, device, or deferred reclamation protocol can still reference it.

## 11.5 Guard Regions

Guard pages or equivalent bounds mechanisms SHOULD be used around sensitive stacks and critical memory regions where supported and appropriate.

## 11.6 Huge Pages

Large-page use MUST be justified by working-set and TLB measurements. It MUST account for fragmentation, permission granularity, migration, and memory pressure.

## 11.7 Memory Pressure

The system MUST define behavior under memory pressure, including reclamation priorities, allocation failure propagation, and protection of critical reserves.

# 12. Cache, TLB, and Memory-Level Engineering

## 12.1 Access Models

Every major performance-critical data structure MUST document its expected access pattern, working-set size, mutation frequency, sharing pattern, and locality assumptions.

## 12.2 Cache-Line Sharing

False sharing MUST be investigated for frequently modified shared data. Padding or separation MAY be used only after measurement and MUST account for memory-footprint costs.

## 12.3 Cache Blocking and Tiling

Cache blocking, tiling, and hot/cold data separation MUST be considered for workloads where locality is a plausible bottleneck. Any transformation MUST be benchmarked on representative data sizes.

## 12.4 Software Prefetch

Software prefetching MUST NOT be added by intuition alone. It MUST be supported by evidence that the target workload benefits and does not suffer from cache pollution or resource contention.

## 12.5 TLB Behavior

Large or irregular working sets MUST be evaluated for translation-cache pressure. Page size and access order MUST be treated as measurable design variables.

## 12.6 Memory-Level Parallelism

Independent memory operations SHOULD be exposed when doing so does not increase invalid speculation, resource pressure, or total work. Dependent loads MUST NOT be artificially serialized without a stated reason.

## 12.7 NUMA and Locality Domains

On systems with non-uniform memory access, allocation and scheduling policy MUST document locality assumptions. Cross-domain access costs SHOULD be measured for major shared structures.

# 13. MMIO and Device Memory

## 13.1 Dedicated Abstractions

MMIO MUST use `Mmio<T>` handles or the governing Tether device-memory abstraction. Device registers MUST NOT be accessed through ordinary references to normal RAM.

## 13.2 Volatile Semantics

Volatile access MUST be used only for the semantics it provides under the Tether and compiler contract. Volatile MUST NOT be treated as a general inter-thread synchronization primitive or as a substitute for memory barriers.

## 13.3 Register Width and Alignment

Every register access MUST use the width, alignment, and access method required by the device specification. Unaligned, merged, split, or repeated accesses MUST NOT be assumed equivalent unless the device contract says so.

## 13.4 Ordering

Device access ordering MUST satisfy the device and architecture requirements. Compiler ordering, CPU memory ordering, and device protocol ordering MUST be distinguished.

## 13.5 Device Lifetime

An MMIO mapping MUST remain valid for the entire period in which an accessor can be used. Device removal or reset MUST invalidate outstanding handles through a controlled protocol.

## 13.6 Register Side Effects

Read-to-clear, write-one-to-clear, write-only, latch, FIFO, and side-effecting registers MUST have accessors that encode their special semantics. Generic read-modify-write operations MUST NOT be applied to registers where they are unsafe.

# 14. DMA and Cache Coherency

## 14.1 Ownership Protocol

Every DMA buffer MUST have an explicit CPU/device ownership protocol. At any point, the design MUST identify which agent may read or write the buffer.

## 14.2 Lifetime

A DMA buffer MUST NOT be freed, moved, remapped, or reused until the device has completed access and the completion state has been observed under the correct ordering rules.

## 14.3 Addressability

DMA-capable memory MUST satisfy the device's address-width, alignment, boundary, and mapping restrictions. CPU virtual addresses MUST NOT be passed as device addresses unless the platform contract explicitly equates them.

## 14.4 Coherent and Non-Coherent Systems

The implementation MUST identify whether the relevant DMA path is coherent. Non-coherent systems MUST perform the required cache maintenance at the correct ownership transitions.

## 14.5 Descriptor Rings

Descriptor ownership, producer/consumer indices, wrap behavior, queue capacity, and memory ordering MUST be documented. A descriptor MUST NOT be reused while the device may still own it.

## 14.6 Completion and Failure

Timeout, device reset, cancellation, and partial completion MUST have defined recovery procedures. A timeout MUST NOT be treated as proof that a device has stopped accessing memory.

---

# PART IV. EXECUTION CONTEXT AND CONCURRENCY

# 15. Execution Context Model

## 15.1 Required Context Declarations

Every context-sensitive function MUST identify allowed execution contexts. The project MUST define the semantics and restrictions for at least those contexts it uses, such as Task, Interrupt, NMI, Boot, Exception, and atomic or non-sleepable sections.

## 15.2 Context Capabilities

Each context MUST specify whether it permits:

- Heap allocation.
- Blocking or sleeping.
- Scheduling or yielding.
- Lock acquisition and which lock classes.
- General-purpose I/O and formatting.
- Page faults or lazy memory operations.
- Panic or unwinding.
- Device access.
- Dynamic stack use.
- Nested interrupt handling.

## 15.3 Interrupt Context

Interrupt handlers MUST have bounded work, MUST NOT block, and MUST NOT perform general-purpose heap allocation. Work that can be deferred SHOULD be transferred to an appropriate task context.

## 15.4 NMI Context

NMI handlers MUST use only facilities explicitly designed for NMI reentrancy and bounded execution. They MUST NOT acquire locks that may be held by interrupted code.

## 15.5 Boot Context

Boot code MUST document which runtime facilities are initialized and which remain unavailable. It MUST NOT call services whose allocator, scheduler, interrupt controller, or device state has not been initialized.

## 15.6 Atomic Sections

Atomic sections MUST be short, bounded, and free of blocking operations. Their entry and exit semantics MUST match the architecture and Tether memory model.

## 15.7 Context Transitions

A context transition MUST preserve stack, register, privilege, interrupt-state, ownership, and ABI requirements. Every transition MUST have a documented entry and exit contract.

# 16. Concurrency and the Tether Memory Model

## 16.1 Memory-Model Authority

Every concurrent implementation MUST comply with TTH-008. The project MUST maintain a concise explanation of the memory-model guarantees it relies upon.

## 16.2 Data-Race Freedom

Data races are PROHIBITED. Shared mutable state MUST be protected by a valid synchronization primitive or represented with an appropriate atomic protocol.

## 16.3 Atomic Ordering

Atomic ordering MUST be the weakest ordering proven sufficient for correctness. The selected ordering MUST be justified by the publication, observation, and lifetime protocol.

Using `Relaxed` ordering for synchronization-critical publication is PROHIBITED. `Acquire`, `Release`, `AcqRel`, and sequentially consistent operations MUST NOT be substituted mechanically; their role in the protocol MUST be documented.

## 16.4 Publication

An object MUST be fully initialized before it is published to another execution context. The publication operation MUST establish the required happens-before relationship.

## 16.5 Locking

Every lock MUST document its protecting data, permitted contexts, reentrancy, fairness expectations, and whether acquisition can block.

## 16.6 Lock Ordering

Projects using multiple locks MUST define a global lock order or another deadlock-prevention discipline. Any intentional exception MUST be documented and checked.

## 16.7 Lock Hold Time

Locks MUST NOT be held across operations that can block, suspend, invoke unknown callbacks, or enter untrusted code unless the design proves that behavior safe.

## 16.8 Await and Suspension

A `MutexGuard` or equivalent guard MUST NOT remain live across an `.await` suspension point unless the lock abstraction explicitly supports that use and the design proves it cannot deadlock or violate context rules.

## 16.9 Reentrancy

Functions that may be invoked recursively, from callbacks, or from interrupt contexts MUST document reentrancy behavior. Global scratch buffers and mutable singleton state MUST NOT be used without a safe reentrancy protocol.

## 16.10 Progress Properties

Concurrent algorithms MUST state whether they are blocking, obstruction-free, lock-free, or wait-free where those classifications are relevant. A lock-free claim MUST include a valid progress argument; absence of a mutex is not proof of lock freedom.

## 16.11 Linearizability

Operations advertised as atomic at the abstract API level MUST identify their linearization point or provide an equivalent proof argument.

## 16.12 Lock-Free Reclamation

Hazard pointers, epochs, RCU, reference counting, or other reclamation methods MUST document their safety condition, grace-period rule, stalled-reader behavior, memory-ordering assumptions, and bounded-resource behavior.

## 16.13 Device Concurrency

CPU synchronization alone MUST NOT be assumed to synchronize a device. Device ownership and completion MUST use the device protocol and required memory barriers.

## 16.14 Thread Transfer

A `!Send` type MUST NOT cross thread boundaries. Any `Send` or `Sync` implementation MUST be justified by the actual representation and access protocol, not by intended use.

# 17. Synchronization Primitive Requirements

## 17.1 Primitive Inventory

A project MUST maintain an inventory of synchronization primitives, including mutexes, spinlocks, read/write locks, atomics, completion objects, queues, and interrupt masking mechanisms.

## 17.2 Spinlocks

Spinlocks MUST only be used where the waiting context is permitted to spin and the critical section is strictly bounded. A spinlock MUST NOT be held while performing I/O, allocation, scheduling, sleeping, or arbitrary callback execution.

## 17.3 Sleeping Locks

Sleeping locks MUST NOT be acquired in interrupt, NMI, or other non-sleepable contexts.

## 17.4 Interrupt-Safe Locks

A lock shared between task and interrupt contexts MUST define how local interrupts and cross-CPU concurrency are handled. Local interrupt disabling alone MUST NOT be treated as cross-CPU mutual exclusion.

## 17.5 Atomics in Assembly

Raw assembly atomics MUST specify memory ordering, alignment, clobbers, compiler barriers, CPU barriers, and interaction with the TTH-008 model.

## 17.6 Timeouts and Cancellation

Wait operations MUST define timeout behavior, cancellation safety, and whether a timeout leaves ownership or operation state unchanged.

---

# PART V. UNSAFE TETHER AND INLINE ASSEMBLY

# 18. Unsafe Boundary Policy

## 18.1 Unsafe Justification

Every unsafe block MUST have a written safety justification adjacent to the block or attached through a project-approved review record.

The justification MUST list:

- The invariant that safe code cannot express or establish.
- Preconditions required before entry.
- Memory regions and objects accessed.
- Ownership and aliasing assumptions.
- Register and ABI assumptions.
- Side effects and execution-context requirements.
- Postconditions established on return.
- Failure and interruption behavior.

## 18.2 Narrow Scope

Unsafe blocks MUST be as small as practical. A large unsafe region MUST NOT be used merely to avoid documenting several independent invariants.

## 18.3 Safe Wrapper Requirements

An unsafe primitive intended for broad use SHOULD be wrapped in a safe abstraction that validates its inputs, preserves invariants, and exposes an appropriate effect and context contract.

## 18.4 Unsafe Does Not Repair Invalid State

Unsafe code MUST NOT be used to silence TOBA, TMA, or compiler diagnostics without actually proving the violated invariant is satisfied.

## 18.5 Review

Every unsafe block MUST receive review from a person or designated review process competent in the relevant language, compiler, ABI, and architecture rules. Critical assembly SHOULD receive independent review.

# 19. Inline Assembly Interface and Contract

## 19.1 Primary Form

The required interface is Tether's unsafe inline assembly form:

```tether
unsafe {
    asm!(
        "instruction",
        in(reg) input,
        out(reg) output,
        options(nostack, preserves_flags)
    );
}
```

This is an interface illustration, not a complete grammar. The exact operand classes, clobber syntax, and option semantics MUST be taken from the governing Tether compiler specification.

## 19.2 Required Contract

Every assembly block MUST accurately describe:

- All inputs and outputs.
- Whether outputs are initialized on every control-flow path.
- Registers read, written, or destroyed.
- Condition-code and flag behavior.
- Memory reads and writes.
- Compiler ordering requirements.
- CPU ordering requirements.
- Stack behavior.
- Control-flow behavior.
- Required instruction-set extensions.
- Alignment and provenance assumptions.
- Device or privileged side effects, where applicable.

## 19.3 Operand Correctness

An input-only operand MUST NOT be modified. A read/write operand MUST be declared using the appropriate compiler-supported form. Outputs MUST NOT be read before being initialized.

## 19.4 Clobbers

Every register or machine resource changed by the block MUST be declared as clobbered or represented as an output. Missing clobbers are correctness defects.

## 19.5 Memory Effects

The block MUST declare its memory effects accurately. A block that reads or writes memory MUST NOT claim to have no memory effect.

A compiler memory barrier and a hardware memory barrier are different mechanisms. The implementation MUST use the one or both required by the contract.

## 19.6 Flags

A block MUST NOT claim to preserve flags if it changes any architecturally visible condition-code state covered by the compiler contract.

## 19.7 Stack and Frame State

Ordinary inline assembly MUST NOT modify the stack pointer or frame pointer. It MUST NOT make hidden calls or return through an unmodeled control-flow path.

## 19.8 Control Flow

Branching out of an assembly block is PROHIBITED unless the compiler interface explicitly models the complete control-flow edge and its effects.

## 19.9 Volatile Assembly

Volatile assembly MUST be used only when required to preserve an externally observable side effect that the compiler could otherwise remove. `volatile` MUST NOT conceal missing output operands, memory effects, or clobbers.

## 19.10 No Hardcoded Allocatable Registers

Assembly MUST NOT assume a register is free when the compiler owns register allocation. Fixed-register requirements MUST use the compiler's supported constraints and ABI rules.

## 19.11 Provenance Side Effects

If assembly constructs, modifies, or stores pointer values or allocation metadata, its safety contract MUST specify the resulting provenance and validity. A raw bit pattern is not by itself proof of a valid pointer.

## 19.12 Assembly Documentation

Every nontrivial assembly block MUST include a concise explanation of the algorithm, target assumptions, instruction dependencies, expected bottleneck, and reason a safe or intrinsic implementation is insufficient.

# 20. ABI and Calling-Convention Requirements

## 20.1 ABI Declaration

Every target MUST declare its ABI, calling convention, data layout, stack alignment, preserved registers, argument passing rules, return-value rules, and unwind behavior.

## 20.2 Boundary Validation

Values crossing an ABI boundary MUST be represented exactly as required by that ABI. Tether-only types MUST NOT cross a foreign boundary without an explicit compatible representation.

## 20.3 Register Preservation

Handwritten assembly functions MUST preserve every callee-saved register required by the ABI and MUST restore required machine state before returning.

## 20.4 Stack Alignment

The stack MUST satisfy the ABI alignment requirement at every call boundary. Stack red zones, shadow space, unwind metadata, and platform-specific reservations MUST be respected where applicable.

## 20.5 FFI Safety

FFI interfaces MUST define ownership transfer, pointer validity, buffer length, structure layout, error reporting, thread-safety, and callback lifetime.

## 20.6 Callback Lifetime

A foreign callback MUST NOT retain a pointer or invoke a callback after the documented lifetime expires. Reentrancy and concurrent invocation MUST be stated.

# PART VI. TARGET ARCHITECTURES AND MICROARCHITECTURE

# 21. Target Profile and ISA Qualification

## 21.1 Target Declaration

Every release MUST identify the exact target architecture, ABI, ISA baseline, enabled extensions, compiler target features, and minimum supported processor requirements.

## 21.2 Separate Architecture Profiles

x86-64 and AArch64 MUST maintain separate instruction legality, ABI, cost, memory-ordering, and microarchitecture profiles.

## 21.3 Feature Dispatch

Runtime feature detection MUST be correct for the executing processor and operating system state. A code path requiring an unsupported extension MUST NOT execute.

## 21.4 Baseline Path

Where a product supports a baseline processor, it MUST provide a valid baseline implementation or explicitly declare the hardware requirement. Optimized paths MUST be selected only after their prerequisites are established.

## 21.5 Unsupported Extensions

Unsupported, disabled, or unauthorized ISA extensions are PROHIBITED. Compilation success on a development machine does not establish deployment support.

## 21.6 Mandatory Investigation Areas

The optimizer MUST investigate applicable alternatives for arithmetic, address generation, bit manipulation, branch behavior, vector operations, atomics, and memory movement.

Relevant x86-64 extensions MAY include AVX2, AVX-512, BMI2, ADCX/ADOX, and AMX. Relevant AArch64 extensions MAY include NEON, SVE/SVE2, SME, LSE atomics, and MTE. Their presence MUST be established by the target profile rather than presumed.

# 22. x86-64 Engineering Profile

## 22.1 ABI and Register Rules

The profile MUST identify the selected platform ABI, integer and vector argument registers, return registers, caller-saved registers, callee-saved registers, stack alignment, red-zone policy, and unwind requirements.

## 22.2 Partial-Register and Dependency Effects

The optimizer SHOULD consider partial-register behavior, flag dependencies, dependency-breaking idioms, and register renaming behavior where measurements or target documentation show they matter.

## 22.3 Vector State

The profile MUST document enabled vector-state support and operating-system context-management requirements. An ISA feature MUST NOT be used solely because the CPU advertises it if the required architectural state is unavailable.

## 22.4 Frequency and Power Effects

Wide-vector execution MUST be evaluated for frequency, power, and thermal effects on the actual target family. A higher nominal vector width MUST NOT automatically win qualification.

## 22.5 Privileged Instructions

Privileged instructions, port I/O, control-register operations, and model-specific register access MUST be isolated to authorized components and documented against the platform privilege model.

# 23. AArch64 Engineering Profile

## 23.1 ABI and Register Rules

The profile MUST identify the applicable AAPCS64 or platform ABI variant, register preservation rules, stack alignment, argument passing, return rules, and unwind metadata.

## 23.2 Memory Ordering

Load/store and atomic sequences MUST use barriers and ordering semantics appropriate to the TTH-008 model and target architecture. The reasoning MUST distinguish compiler ordering from architectural ordering.

## 23.3 SIMD and Scalable Vectors

NEON, SVE, and SVE2 usage MUST account for vector length assumptions, predication, ABI support, and runtime feature availability.

## 23.4 SME and Special State

SME or other stateful extensions MUST be used only where the execution environment, operating system, ABI, and context-switch policy support them.

## 23.5 Pointer Authentication and Memory Tagging

Where pointer authentication or memory tagging is enabled, the project MUST document the relevant ABI and allocation contracts. Code MUST NOT strip, forge, or invalidate authentication or tag metadata outside an explicitly authorized primitive.

# 24. Register Allocation and Instruction Scheduling

## 24.1 Register Pressure

Every performance-critical implementation SHOULD be examined for live-range length, register-class pressure, spills, reloads, and unnecessary moves.

## 24.2 ABI Costs

The cost of calls, callee-saved register use, stack traffic, and cross-module boundaries MUST be considered in the relevant workload.

## 24.3 Scheduling

Instruction scheduling MUST respect data dependencies, flags, memory ordering, exceptions, and side effects. Reordering is permitted only where the semantic contract allows it.

## 24.4 Dependency Graphs

Hot kernels SHOULD be examined as dependency graphs. Independent work MAY be exposed to increase overlap, but artificial parallelism MUST NOT increase total work or resource pressure enough to reduce useful performance.

## 24.5 Spill Policy

Spills MUST be measured rather than inferred from source size. A source transformation that increases register pressure MUST be assessed for its effect on the final machine code.

# 25. SIMD and Vector Engineering

## 25.1 Vectorization Investigation

Every suitable data-parallel kernel MUST be evaluated for automatic vectorization, explicit compiler intrinsics, and handwritten SIMD assembly where justified.

## 25.2 Semantic Equivalence

Vectorized code MUST preserve the numerical and memory semantics required by the component. Tail handling, alignment, masks, exception behavior, and reduction order MUST be considered.

## 25.3 Vector Width

Wider vectors MUST NOT be accepted automatically. Register pressure, frequency behavior, throughput, memory bandwidth, tail overhead, and deployment compatibility MUST be measured.

## 25.4 Alignment

Aligned loads and stores MUST be used only when the alignment precondition is established. A false alignment assumption is a correctness defect, not an optimization hint.

## 25.5 Scalar Remainders

Vector loops MUST handle remaining elements without out-of-bounds access or invalid masked operations.

## 25.6 Reductions

Parallel reductions MUST document reassociation and numerical-error behavior. Strict floating-point semantics MUST be retained unless a component explicitly permits a different contract.

# PART VII. COMPILER AND OPTIMIZATION ENGINEERING

# 26. Tether Compiler Contract

## 26.1 Compiler Identity

Every build MUST record the exact Tether compiler revision, LLVM revision, target triple, target features, linker, and relevant build flags.

## 26.2 Semantic Preservation

Every compiler transformation MUST preserve Tether-defined behavior, including ownership, lifetimes, effects, initialization, pointer provenance, concurrency, and execution-context restrictions.

## 26.3 LLVM `undef` and `poison`

The compiler MUST NOT introduce or propagate LLVM `undef` or `poison` in a way that violates Tether's initialization and validity guarantees. The compiler validation suite MUST include tests for relevant lowering paths.

## 26.4 Metadata Integrity

Alias, noalias, alignment, dereferenceability, nonnull, invariant, and range metadata MUST be emitted only when proven by the language semantics and source facts.

## 26.5 Diagnostic Integrity

The compiler MUST provide diagnostics for violated mandatory language and effect rules. Diagnostic suppression MUST NOT change program semantics or silently bypass safety checks.

## 26.6 Compiler Regression Testing

Compiler upgrades MUST run language conformance tests, TOBA/TMA tests, TAIE checks, assembly tests, code-generation comparisons, and target-specific regression suites.

# 27. Optimization Pipeline and Build Modes

## 27.1 Required Build Modes

The project MUST maintain distinct configurations for:

- Development and diagnostics.
- Correctness testing.
- Sanitizer or instrumented testing where supported.
- Formal and static analysis.
- Performance measurement.
- Release deployment.

## 27.2 Flag Control

All optimization and code-generation flags MUST be documented and version-controlled. Build scripts MUST NOT silently depend on machine-local compiler settings.

## 27.3 Optimization Level

No optimization level is intrinsically qualified. `-O2`, `-O3`, LTO, PGO, and target-specific flags MUST be evaluated for the declared workload and processor.

## 27.4 Link-Time Optimization

LTO MAY be used where it improves the complete program without violating module, ABI, build-time, or reproducibility requirements. The project MUST retain a non-LTO comparison where it is relevant to qualification.

## 27.5 Profile-Guided Optimization

PGO profiles MUST be collected from representative workloads. Stale, unrepresentative, or environment-specific profiles MUST NOT be treated as valid production evidence.

## 27.6 Specialization

Monomorphization and specialization MUST be constrained by code-size, instruction-cache, link-time, and compile-time budgets. Specialization MUST NOT produce semantically distinct behavior for equivalent generic contracts.

## 27.7 Build Determinism

Where reproducible builds are required, timestamps, environment variables, path leakage, randomized ordering, and nondeterministic generators MUST be controlled or normalized.

# 28. Joint Tether and Assembly Optimization

## 28.1 Unified Domain

Safe Tether, unsafe Tether, LLVM intrinsics, and inline assembly MUST be considered parts of one computation. Artificial preference for any source form is PROHIBITED.

## 28.2 Optimization Domains

The optimization process MUST consider:

1. Safe Tether optimization.
2. Unsafe Tether optimization.
3. Intrinsic and compiler-assisted optimization.
4. Inline assembly optimization.
5. Joint optimization across all boundaries.

## 28.3 Boundary Costs

The project SHOULD inspect redundant moves, spills, checks, conversions, and register constraints introduced by a safe/unsafe boundary. Removing a boundary cost MUST preserve the boundary's safety contract.

## 28.4 No Safety Evasion

A transformation MUST NOT be accepted merely because it moves an operation into assembly and thereby avoids a compiler diagnostic or language invariant.

## 28.5 Candidate Retention

The project SHOULD retain a readable reference implementation alongside optimized candidates. The reference implementation MUST remain semantically representative and testable.

# 29. Offline Optimization and Verification Workbench

## 29.1 Execution Separation

SMT solvers and the Lean 4 kernel MUST NOT run during ordinary application runtime. The standard production build MUST NOT require an interactive proof assistant or solver to execute the application.

## 29.2 Workbench Responsibilities

The offline workbench MUST support:

- Source discovery and revision identification.
- Tether parsing and semantic analysis.
- TOBA and TMA checks.
- TAIE abstract interpretation.
- Inline assembly extraction and target decoding.
- Machine-state modeling.
- Candidate generation.
- Equivalence checking.
- Proof-certificate validation.
- Compiler code generation.
- Machine-code inspection.
- Hardware benchmarking.
- Source patch generation.
- Regression testing.
- TTP evidence packaging.

## 29.3 Source Preservation

The workbench MUST preserve the original source, candidate source, assembly, solver queries, proof artifacts, compiler output, benchmark inputs, and final decision record.

## 29.4 Human Review

Automatically generated candidates MUST NOT be merged solely because a solver reports equivalence or a benchmark reports improvement. Review MUST examine readability, maintainability, assumptions, target applicability, and security implications.

## 29.5 Candidate Isolation

A candidate MUST be evaluated in an isolated build and test environment. Failed or unverified candidates MUST NOT modify the production source tree.

# PART VIII. FORMAL VERIFICATION AND STATIC ANALYSIS

# 30. Verification Architecture

## 30.1 Verification Layers

The project MUST distinguish the responsibilities of:

- Parsing and type checking.
- TOBA ownership and borrow analysis.
- TMA semantic analysis as defined by its governing specification.
- TAIE abstract interpretation.
- Unit, integration, property, and fuzz testing.
- Model checking where applicable.
- SMT solving.
- Interactive theorem proving.
- Proof-certificate checking.
- Manual review.

No single layer MUST be represented as proving properties outside its documented scope.

## 30.2 cvc5

cvc5 MUST be the primary automatic SMT solver for supported Tether verification conditions, including applicable bit-vector, arithmetic, and array reasoning.

A solver result MUST retain the exact query, solver version, configuration, timeout, assumptions, and result status.

## 30.3 Z3

Z3 MUST be supported as an independent secondary solver for differential checking, alternative solving strategies, and counterexample discovery.

Agreement between two solvers is useful evidence but MUST NOT be represented as a proof independent of their shared modeling assumptions.

## 30.4 Lean 4

Lean 4 MUST be available for interactive theorem proving and proof checking of higher-order properties, inductive invariants, and complex reasoning that exceeds the intended automatic solver scope.

A theorem is only as strong as its definitions, assumptions, imported axioms, and proof environment. These MUST be recorded.

## 30.5 Carcara

Carcara MUST independently check Alethe proof certificates produced by the supported SMT workflow. Unchecked, incomplete, or unresolved proof certificates MUST NOT be accepted as fully checked proofs.

## 30.6 TAIE

TAIE MUST conservatively approximate program behavior for the properties it claims to analyze. It MUST NOT report a property as established when a behavior capable of violating it remains within the analysis model.

TAIE MUST NOT replace mandatory TOBA ownership checks.

## 30.7 Unknown and Inconclusive Results

Timeout, unsupported theory, unknown, resource exhaustion, incomplete analysis, and solver disagreement MUST remain distinct result states. None may be silently converted into success.

# 31. TAIE Abstract Interpretation Requirements

## 31.1 Required Analyses

TAIE MUST support the analyses required by its governing specification and SHOULD cover, where applicable:

- Numeric interval and range bounds.
- Bit-width and signedness facts.
- Pointer provenance and allocation bounds.
- Object initialization state.
- Stack and region bounds.
- Control-flow reachability.
- Resource-state transitions.
- Context and effect constraints.

## 31.2 Soundness Direction

TAIE MUST be conservative: it may report uncertainty when a property is actually safe, but it MUST NOT claim safety when an unsafe behavior remains possible within the modeled program.

## 31.3 Widening and Approximation

Any widening, abstraction, path merging, or approximation that reduces precision MUST be documented. A lost fact MUST become unknown rather than being guessed.

## 31.4 Interprocedural Analysis

Where TAIE reasons across function boundaries, it MUST use verified summaries or conservatively account for the callee's effects and possible states.

## 31.5 Inline Assembly

Assembly MUST be modeled using explicit semantics or treated conservatively as an unknown effect over the declared clobbers and memory region. TAIE MUST NOT assume an assembly block is harmless because its source text is short.

## 31.6 Analysis Records

Every production analysis run MUST record input revision, analyzer revision, configuration, target, results, warnings, and unresolved findings.

# 32. SMT and Equivalence Checking

## 32.1 Machine-State Model

Assembly equivalence checks MUST model the state relevant to the block, including registers, flags, memory, control flow, and any declared architectural state.

## 32.2 Preconditions and Postconditions

Every equivalence query MUST state its preconditions and the postcondition being established. Missing constraints MUST NOT be silently assumed.

## 32.3 Bit-Vector Semantics

Machine-width arithmetic MUST use fixed-width bit-vector semantics where appropriate. Mathematical integers MUST NOT be substituted for machine integers when overflow, truncation, or wraparound affects behavior.

## 32.4 Memory Model

A memory abstraction MUST preserve relevant aliasing and ordering behavior. A simplified model MUST document what it excludes.

## 32.5 Undefined or Unmodeled Behavior

A candidate MUST NOT be accepted by proving equivalence only on executions that exclude a known valid input or hardware state. Unmodeled behavior MUST be reported explicitly.

## 32.6 Candidate Equivalence

A candidate is equivalent only relative to its stated model, assumptions, target, and observable behavior. The decision record MUST state these limits.

# 33. Tether Theorem Package (TTP)

## 33.1 Package Contents

A TTP artifact package MUST include:

- Source revision and hashes.
- Tether and compiler versions.
- Relevant formal definitions.
- Proof statements and assumptions.
- Solver queries and versions.
- Proof certificates.
- Carcara validation results.
- Lean source and build environment where used.
- TAIE results.
- Known limitations and exclusions.

## 33.2 Reproducibility

A reviewer MUST be able to reproduce the proof check from the package or from a documented environment. A screenshot or prose statement that a proof succeeded is insufficient evidence.

## 33.3 Proof Status

Every claim MUST be labeled as one of:

- Proved under explicit assumptions.
- Solver-checked under a recorded model.
- Statically analyzed with stated guarantees.
- Tested but not formally proved.
- Manually reviewed.
- Assumed.
- Unknown.

## 33.4 Proof Scope

Proofs MUST identify what they do not establish. A proof of arithmetic equivalence does not automatically prove memory safety, concurrency correctness, timing, or performance.

# PART IX. SECURITY ENGINEERING

# 34. Security Requirements

## 34.1 Security Is a Hard Constraint

Performance MUST NOT justify memory corruption, privilege violations, information disclosure, invalid control transfer, data races, or violation of required cryptographic behavior.

## 34.2 Threat Model

Every security-sensitive component MUST have a threat model identifying assets, trust boundaries, attacker capabilities, entry points, assumptions, and security objectives.

## 34.3 Input Validation

Data crossing a trust boundary MUST be validated before it is used to construct typed values or influence privileged operations. Length, range, alignment, encoding, and state must be checked as applicable.

## 34.4 Memory Safety

Unsafe operations MUST preserve the invariants needed to prevent out-of-bounds access, use-after-free, double-free, uninitialized reads, type confusion, and invalid control flow.

## 34.5 Constant-Time Requirements

Cryptographic or secret-dependent routines MUST state whether constant-time behavior is required. Where required, secret data MUST NOT control branch decisions, memory addresses, table lookups, or variable-latency operations in ways that violate the stated leakage model.

## 34.6 Constant-Time Evidence

A constant-time claim MUST identify the target, compiler, input classification, leakage model, and analysis method. Source inspection alone is insufficient. Compiler output and relevant microarchitectural behavior MUST be considered.

## 34.7 Speculative Execution and Side Channels

Where the threat model includes speculative execution, cache timing, branch prediction, or transient execution, the component MUST document applicable mitigations and residual exposure.

## 34.8 Privilege Boundaries

Privileged operations MUST be confined to authorized modules. Public interfaces MUST validate caller authority and execution context before performing privileged work.

## 34.9 Secret Handling

Secrets MUST have documented storage, access, lifetime, and zeroization requirements. Zeroization MUST use a mechanism that the compiler cannot legally optimize away under the relevant language and toolchain contract.

## 34.10 Logging and Diagnostics

Logs MUST NOT expose secrets, authentication material, or sensitive memory contents. Diagnostic paths MUST be safe under failure and resource exhaustion.

## 34.11 Defense in Depth

Where supported and relevant, projects SHOULD use stack protections, control-flow protections, address-space isolation, read-only mappings, guard pages, memory tagging, and hardened allocation policies.

# 35. Unsafe and Privileged Operation Governance

## 35.1 Privileged Instruction Register

Every privileged instruction or operation MUST be listed in a controlled register identifying the module, purpose, privilege level, target, preconditions, and reviewer.

## 35.2 I/O Authority

Port I/O, device configuration, interrupt-controller access, and control-register updates MUST be isolated behind authorized interfaces.

## 35.3 Fault Handling

Faults caused by malformed input, unsupported instructions, invalid mappings, and device failures MUST have defined handling. A fault MUST NOT be mistaken for a successful operation.

## 35.4 Security Review

Any change to privilege transitions, page permissions, interrupt handling, device access, executable memory, or cryptographic code MUST trigger security review.

# PART X. NUMERICAL AND FLOATING-POINT ENGINEERING

# 36. Numerical Correctness

## 36.1 Default Contract

Strict numerical behavior MUST be the default. Fast-math MUST NOT be enabled globally.

## 36.2 Reassociation

Floating-point reassociation MUST NOT occur unless the component explicitly permits it and records the changed numerical contract.

## 36.3 Rounding and Exceptions

Where observable, the component MUST document rounding mode, subnormal handling, exception behavior, NaN behavior, signed zero behavior, and fused-operation policy.

## 36.4 Integer and Floating Conversion

Conversions MUST define rounding, saturation, overflow, NaN, and out-of-range behavior. Unchecked conversion MUST NOT be used on unvalidated external input.

## 36.5 Reproducibility

Numerically reproducible components MUST specify whether they require deterministic operation order, bitwise equality, bounded error, or another criterion.

## 36.6 Error Budgets

Approximate numerical algorithms MUST define an acceptable error metric, workload domain, input bounds, and validation procedure.

---

# PART XI. TESTING, VALIDATION, AND QUALIFICATION

# 37. Universal Verification Requirements

## 37.1 Testing Layers

Every component MUST use tests appropriate to its behavior, including unit, integration, boundary, negative, regression, and system tests.

## 37.2 Testable Invariants

Important invariants SHOULD be executable as assertions, property tests, model checks, or static rules where practical.

## 37.3 Failure-Path Testing

Tests MUST cover allocation failure, malformed inputs, partial initialization, timeout, cancellation, device failure, and resource exhaustion where those conditions are possible.

## 37.4 Boundary Testing

Numeric limits, alignment boundaries, buffer-length boundaries, page boundaries, ring wraparound, and maximum capacity MUST be tested as applicable.

## 37.5 Regression Tests

Every confirmed correctness defect MUST result in a regression test unless the project records why a test is infeasible.

## 37.6 Test Independence

Tests MUST NOT depend on an unrecorded machine-local configuration or shared state left by another test. Test ordering MUST NOT hide failures.

# 38. Fuzzing and Property-Based Testing

## 38.1 Fuzz Targets

Parsers, serializers, protocol handlers, allocators, state machines, and unsafe API boundaries SHOULD have fuzz targets where feasible.

## 38.2 Input Domains

Fuzzing MUST include malformed, truncated, oversized, boundary, and adversarial inputs appropriate to the interface.

## 38.3 Invariant Checking

Fuzz targets SHOULD verify memory safety, state consistency, error handling, and ownership invariants after each generated operation.

## 38.4 Reproducibility

Every discovered failure MUST retain the seed or minimized input, build configuration, tool version, and relevant execution environment.

## 38.5 Fuzz Duration

Critical parsers and memory-management components MUST have a defined fuzzing budget in continuous integration or release qualification. A duration target is evidence of testing, not proof that no defect exists.

# 39. Sanitizers, Dynamic Analysis, and Model Checking

## 39.1 Instrumentation

Where supported, development and CI builds SHOULD use memory, address, undefined-behavior, race, and thread-safety instrumentation appropriate to the language and target.

## 39.2 Instrumentation Limits

Instrumentation may alter timing, layout, or scheduling. Instrumented results MUST NOT be substituted for production performance measurements.

## 39.3 Model Checking

Small, critical concurrent state machines SHOULD be modeled using an appropriate model checker or exhaustive state exploration method.

## 39.4 Stress Testing

Concurrency and device paths MUST be stress-tested under varied scheduling, contention, and completion timing. Stress testing MUST NOT be described as a formal proof.

## 39.5 Hardware Testing

Where behavior depends on actual cache coherence, device ordering, interrupt timing, or processor features, testing MUST include representative hardware or a clearly stated reason why hardware validation is unavailable.

# 40. Benchmark Design and Statistical Method

## 40.1 Performance Contract

Every performance-critical component MUST have a written performance contract identifying:

- Target processor and platform.
- ISA baseline and enabled extensions.
- Tether execution context.
- Workload family and input distribution.
- Primary metric and target.
- Latency or throughput objective.
- Memory, stack, and code-size limits.
- Numerical and correctness requirements.
- Determinism requirements.

## 40.2 Representative Inputs

Benchmarks MUST use representative workloads. Tiny synthetic inputs MAY be useful for diagnosis but MUST NOT be the sole basis for production qualification.

## 40.3 Baselines

Every optimization MUST be compared to a declared baseline built with recorded compiler and target settings.

## 40.4 Repeated Trials

Significant comparisons MUST use repeated independent trials. Warm-up, setup, cache state, CPU affinity, background load, and frequency policy MUST be documented where they materially affect results.

## 40.5 Distribution Reporting

Latency measurements SHOULD report a distribution, including median and relevant tail percentiles. A single best-case number MUST NOT be presented as representative performance.

## 40.6 Counters

Relevant measurements MAY include cycles, retired instructions, IPC, branch misses, cache misses, TLB misses, memory bandwidth, context switches, and power. Counters MUST be interpreted in relation to a stated bottleneck hypothesis.

## 40.7 Measurement Integrity

Benchmark code MUST prevent dead-code elimination and MUST ensure the measured work is the intended work. The measurement harness MUST be reviewed for overhead and bias.

## 40.8 Variance and Outliers

The methodology MUST state how variance and outliers are handled. Outliers MUST NOT be discarded merely because they weaken a desired result.

## 40.9 Environment Record

Every significant benchmark MUST record CPU model and stepping where available, microcode, memory configuration, operating environment, compiler, LLVM, linker, build flags, target features, test input, and benchmark harness revision.

## 40.10 Performance Claims

A claim MUST state the exact baseline, candidate, target, workload, metric, sample method, and observed result. Claims MUST NOT generalize beyond the measured conditions without supporting evidence.

# 41. Performance Qualification and Acceptance

## 41.1 Qualification Authority

A component MUST NOT be described as performance-qualified solely because it uses optimized Tether, intrinsics, or handwritten assembly.

## 41.2 Required Candidate Set

For a significant hot kernel, the project SHOULD retain comparisons for:

- Reference safe Tether.
- Optimized safe Tether.
- LTO and/or PGO configuration where applicable.
- Explicit unsafe Tether candidate where justified.
- Intrinsic candidate where applicable.
- Architecture-specific assembly candidate where justified.
- Joint candidate.
- Solver-generated candidate where supported.

## 41.3 Acceptance Gate

An optimization MUST pass all applicable correctness, safety, security, numerical, determinism, resource, and performance requirements.

## 41.4 Regression Limits

The project MUST define acceptable regression thresholds for critical workloads. A gain in one workload MUST NOT conceal an unacceptable regression in another declared workload.

## 41.5 Code-Size and Build-Cost Trade-Offs

Qualification SHOULD consider code size, compile time, link time, instruction-cache effects, maintenance cost, and debugability in addition to runtime throughput.

## 41.6 Requalification

A significant compiler, linker, source, ISA, microcode, or target-platform change MUST trigger requalification when it can affect the performance or correctness contract.

---

# PART XII. DETERMINISM, REAL-TIME, AND EMBEDDED SYSTEMS

# 42. Determinism Model

## 42.1 Determinism Categories

Every component with a determinism requirement MUST state which properties are required:

- Functional determinism.
- Bitwise determinism.
- Ordering determinism.
- Scheduling determinism.
- Timing determinism.
- Resource-consumption determinism.

## 42.2 Observed Variance

Low observed variance MUST NOT be described as a worst-case timing guarantee.

## 42.3 Sources of Nondeterminism

The analysis MUST consider concurrency, interrupt arrival, scheduling, cache state, page faults, allocation, device completion, randomized algorithms, clock sources, and external input as applicable.

## 42.4 Deterministic Replay

Where deterministic replay is required, the project MUST record the external events, ordering information, and state required to reproduce the relevant execution within the documented scope.

# 43. Worst-Case Execution-Time Engineering

## 43.1 WCET Requirement

A component with a hard real-time deadline MUST have a justified worst-case execution-time analysis. A percentile, average, or maximum observed measurement MUST NOT substitute for a justified WCET bound.

## 43.2 Bounded Loops

Every loop in a hard real-time path MUST have a finite, justified iteration bound. Unbounded retries, unbounded queue draining, and unbounded allocation searches are PROHIBITED in such paths.

## 43.3 Blocking and Allocation

Hard real-time paths MUST NOT use unbounded blocking or unbounded allocation. Any permitted resource operation MUST have a justified worst-case bound.

## 43.4 Interrupt Budgets

Every interrupt handler MUST have a documented maximum execution budget and MUST defer work that cannot safely fit within that budget.

## 43.5 Timing Interference

The analysis MUST account for relevant interrupt interference, preemption, cache effects, bus contention, DMA traffic, and shared-resource contention.

## 43.6 WCET Evidence

The record MUST identify the analysis method, processor assumptions, compiler output, path constraints, hardware behavior assumptions, and unresolved uncertainty.

# 44. Embedded and Bare-Metal Profile

## 44.1 Target Declaration

Every embedded deployment MUST declare the exact processor core, memory map, peripheral set, clock assumptions, interrupt model, and available runtime facilities.

## 44.2 Startup

Startup code MUST document reset state assumptions, stack establishment, memory initialization, relocation, zeroing, constructor policy, and transition into the Tether runtime.

## 44.3 Memory Map

Every memory region MUST be classified by owner, address range, cacheability, executability, permissions, device status, and lifetime.

## 44.4 Peripheral Contracts

Every peripheral driver MUST define register layout, access widths, reset values, sequencing, timing, error conditions, and device-specific ordering requirements.

## 44.5 Clock and Timer Sources

Timekeeping MUST identify clock source, resolution, drift, rollover behavior, synchronization, and whether the clock is suitable for deadlines or measurement.

## 44.6 Watchdogs

Watchdog servicing MUST be tied to demonstrated system progress. Blind periodic servicing MUST NOT conceal a stalled subsystem.

## 44.7 Power and Thermal Limits

Embedded performance qualification MUST consider available power, thermal envelope, clock throttling, and energy consumption where they constrain deployment.

# PART XIII. COMPILER, BUILD, AND RELEASE GOVERNANCE

# 45. Compiler Configuration Qualification

## 45.1 Version Pinning

Every release MUST pin the Tether compiler, LLVM, linker, assembler, and relevant code-generation tools to exact versions or source revisions.

## 45.2 Configuration Manifest

The build MUST emit a machine-readable manifest containing target triple, CPU features, ABI, optimization flags, link options, LTO/PGO state, and relevant environment configuration.

## 45.3 Toolchain Changes

A toolchain upgrade MUST include compatibility review, conformance tests, code-generation review for critical routines, and performance requalification where relevant.

## 45.4 Compiler Bugs

A known compiler bug affecting correctness, safety, security, or performance qualification MUST be recorded with affected versions, workaround, and resolution status.

## 45.5 Unsupported Compiler Behavior

The project MUST NOT rely on undocumented LLVM behavior. Any required backend behavior MUST be tied to a documented contract or regression test and treated as a toolchain dependency.

# 46. Reproducible Build Requirements

## 46.1 Source Identity

Every release MUST identify all source revisions, generated inputs, submodules, dependencies, and patches.

## 46.2 Deterministic Inputs

Build generators MUST have deterministic inputs and outputs where reproducible generation is required.

## 46.3 Environment Control

The build MUST control relevant environment variables, locale, time zone, filesystem ordering, timestamps, paths, and network dependencies.

## 46.4 Binary Comparison

Where bit-reproducibility is required, independently generated artifacts MUST be compared and unexplained differences investigated.

## 46.5 Dependency Integrity

External dependencies MUST be pinned and verified using approved integrity mechanisms. Unreviewed dependency substitution is PROHIBITED.

# 47. Supply-Chain and Artifact Security

## 47.1 Dependency Inventory

The project MUST maintain an inventory of source and binary dependencies, including compiler tools, code generators, solver tools, and build scripts.

## 47.2 Provenance

Release artifacts MUST be traceable to source revisions, build environment, toolchain, and signing identity.

## 47.3 Artifact Integrity

Release artifacts MUST be integrity-checked. Signing keys MUST be controlled and MUST NOT be stored in ordinary source repositories.

## 47.4 Build Isolation

Release builds SHOULD run in a controlled environment with minimal unnecessary network access and restricted write permissions.

## 47.5 Vulnerability Response

The project MUST define a process for receiving, triaging, fixing, and documenting vulnerabilities in project code and dependencies.

# 48. Release Acceptance

## 48.1 Required Release Evidence

A release MUST include:

- Source and dependency revision manifest.
- Compiler and build configuration manifest.
- Test results.
- Static-analysis and TAIE results.
- Required proof artifacts and proof status.
- Security review status.
- Performance qualification records.
- Determinism or WCET records where applicable.
- Known limitations and approved exceptions.
- Artifact integrity and signing evidence.

## 48.2 Failed Gates

A failed mandatory gate MUST block release unless a formally authorized exception process applies. A release MUST NOT conceal a failed gate by omitting its result.

## 48.3 Release Rollback

The project MUST maintain a rollback or recovery procedure appropriate to the deployment model. The procedure MUST identify the last known-good artifact and the conditions for returning to it.

## 48.4 Post-Release Monitoring

Production deployments SHOULD collect performance, reliability, memory, and failure telemetry consistent with the privacy and security requirements. Monitoring MUST NOT leak sensitive data.

---

# PART XIV. AUDIT, COMPLIANCE, AND CHANGE CONTROL

# 49. Tether Source Audit

The automated Tether audit MUST detect or flag, within its declared analysis scope:

- Prohibited implicit type inference.
- Implicit heap allocation.
- Implicit ownership transfer.
- Missing or incorrect effect declarations.
- Execution-context violations.
- Pointer provenance violations.
- Uninitialized memory reads.
- Invalid layout or alignment assumptions.
- Data races and invalid atomic usage detectable by the analysis.
- Unjustified unsafe blocks.
- Invalid `Send` or `Sync` claims where analyzable.
- Unhandled fallible results.
- Hidden side effects in macros or abstractions.
- Unbounded resource use in restricted components.

The audit MUST distinguish errors, warnings, unsupported patterns, and analysis uncertainty.

# 50. Inline Assembly Audit

Every `unsafe { asm!(...) }` block MUST be checked for:

- Instruction validity for the declared ISA.
- Operand class and width correctness.
- Input/output initialization correctness.
- Register clobber completeness.
- Condition-code and flag correctness.
- Memory effect correctness.
- Compiler and CPU ordering requirements.
- Stack and frame behavior.
- ABI preservation.
- Control-flow validity.
- Provenance side effects.
- Privilege requirements.
- Feature-detection and deployment support.
- Semantic equivalence to the intended operation.

# 51. Architecture and Microarchitecture Audit

For every significant hot kernel, the investigation MUST consider:

- Front end: instruction count, code footprint, decode behavior, branch structure.
- Execution engine: dependency chains, throughput limits, execution-resource contention.
- Registers: live ranges, register pressure, spills, ABI preservation.
- Memory: working set, locality, cache conflicts, false sharing, TLB behavior.
- Parallel execution: scaling, contention, synchronization, atomic ordering.
- Power and thermal behavior where relevant.
- Results across every claimed target microarchitecture.

Unknown values MUST be marked unknown. Guessed values MUST NOT be represented as architectural facts.

# 52. Compliance Findings and Deviations

## 52.1 Finding Classification

Findings SHOULD be classified as critical, high, medium, low, or informational according to impact and likelihood. The project's classification rules MUST be documented.

## 52.2 Finding Record

Every finding MUST include the affected component, violated requirement, evidence, impact, owner, corrective action, and status.

## 52.3 Exceptions

An exception request MUST identify the exact requirement, scope, reason, risk, compensating controls, expiration or review date, and approving authority.

## 52.4 No Permanent Silent Waivers

Exceptions MUST NOT be permanent by default. They MUST be reviewed when the affected code, target, threat model, or toolchain changes.

# 53. Change Management

## 53.1 Change Classification

Changes MUST be classified by their potential impact on language semantics, memory safety, ABI, concurrency, device access, security, determinism, performance, and compatibility.

## 53.2 Required Review Triggers

Independent review MUST be required for changes to:

- Unsafe blocks or inline assembly.
- Allocators and reclamation.
- Pointer provenance or object representation.
- Atomics and synchronization.
- Interrupt, NMI, exception, or privilege transitions.
- MMIO and DMA protocols.
- Compiler lowering or target features.
- Cryptographic or constant-time routines.
- Public ABI and serialized formats.

## 53.3 Review Evidence

A change request MUST include tests, analysis, proofs where required, and benchmark records when the change claims a performance effect.

## 53.4 Rollback Readiness

Changes to critical memory, concurrency, compiler, and device paths MUST include a recovery or rollback strategy appropriate to the system.

---

# PART XV. OPTIMIZATION DECISION FRAMEWORK

# 54. Optimization Search and Superoptimization

## 54.1 Purpose

The optimization workbench MAY provide a search engine for assembly and Tether kernels. Search MUST remain bounded by explicit time, memory, and candidate-count budgets.

## 54.2 Search Domains

The engine SHOULD support, where modeled:

- Instruction and operand selection.
- Fixed-width arithmetic.
- Register-state transformations.
- Condition-code dependencies.
- Register allocation and coalescing.
- Instruction scheduling.
- SIMD and vector selection.
- Memory-operation selection.
- Complete hot-kernel candidates.

## 54.3 Search Objectives

Correctness is a hard constraint. Candidate scoring MAY consider latency, throughput, code size, dependency depth, register pressure, energy, and determinism.

## 54.4 Search Pruning

Pruning rules MUST be sound with respect to the search model. A heuristic prune MUST be labeled as heuristic and MUST NOT be represented as proof that a candidate cannot be optimal.

## 54.5 Candidate Limits

The workbench MUST enforce resource budgets. Search failure or timeout MUST produce an incomplete result, not a false assertion that no better candidate exists.

## 54.6 Final Validation

Every selected candidate MUST be rebuilt, retested, reverified as required, and benchmarked outside the search engine's internal estimate.

# 55. Hardware Cost Models

## 55.1 Separate Models

x86-64 and AArch64 MUST use separate architecture-specific cost models.

## 55.2 Required Cost Dimensions

Models SHOULD include instruction latency, reciprocal throughput, execution-resource usage, dependency behavior, register pressure, vector costs, memory-operation costs, branch behavior, and code-size effects.

## 55.3 Model Provenance

Every cost-model value MUST identify its source, target family, confidence, and version. Unknown values MUST remain unknown.

## 55.4 Calibration

Models SHOULD be calibrated against measurements on actual hardware. Calibration MUST NOT be tuned solely to make a chosen candidate appear superior.

## 55.5 Model Limitations

A static model is a search aid, not a substitute for hardware measurement. Model estimates MUST NOT be presented as measured performance.

# 56. Optimization Decision Record

Every accepted substantial optimization MUST record:

1. Optimization identifier.
2. Component and source revision.
3. Declared workload and target.
4. Observed bottleneck and evidence.
5. Original implementation.
6. Candidate implementation.
7. Safety and ownership contract.
8. TAIE and static-analysis results.
9. Formal verification status and assumptions.
10. Compiler and LLVM configuration.
11. Machine-code inspection findings.
12. Benchmark methodology and results.
13. Code-size and resource impact.
14. Determinism and numerical impact.
15. Security impact.
16. Final decision and reviewer approval.

# PART XVI. MATHEMATICAL REASONING AND DIRECT TETHER IMPLEMENTATION

## 57. Mathematical-to-Code Translation Methodology

### 57.1. Purpose and Scope

This section specifies the engineering methodology by which a developer translates mathematical ideas into executable Tether implementations.

The methodology applies to mathematical expressions, equations, definitions, theorems, proofs, algorithms, recurrences, identities, inequalities, mathematical structures, and complete mathematical procedures.

The objective is to produce an implementation that:

1. Preserves the intended mathematical meaning.
2. Implements the required mathematical operation rather than merely resembling its notation.
3. Uses an appropriate computational algorithm.
4. Selects representations that preserve the required properties of the mathematical domain.
5. Minimizes computational work, memory consumption, allocation, data movement, and execution overhead.
6. Exploits the capabilities of Tether and the target architecture.
7. Has explicit correctness conditions and a defensible verification argument.

This methodology governs the developer's reasoning and implementation process. It does not define an automated mathematical compiler, mathematical intermediate representation, or automatic source-generation subsystem.

The developer performs the translation directly.

### 57.2. Fundamental Translation Model

Mathematical-to-code translation SHALL follow the transformation:

    Mathematical Object
        -> Mathematical Interpretation
        -> Computational Meaning
        -> Executable Procedure
        -> Representation Selection
        -> Tether Implementation
        -> Optimization
        -> Verification

Each transformation has a distinct responsibility.

**Mathematical interpretation** establishes what the original mathematics actually states.

**Computational meaning** establishes what must be calculated, decided, constructed, enumerated, or demonstrated.

**Executable procedure** determines how the required result can be obtained using finite computational resources.

**Representation selection** determines how mathematical objects and operations are represented on the machine.

**Tether implementation** expresses the procedure using the language's actual semantics and facilities.

**Optimization** reduces computational cost while preserving the implementation's required behavior.

**Verification** establishes that the implementation satisfies its mathematical specification.

A developer MUST NOT skip a transformation merely because the original mathematics appears straightforward.

In particular, a mathematical expression MUST NOT be translated mechanically into syntactically similar source code without first establishing the semantics of its operations.

### 57.3. Step 1: Identify the Mathematical Object

The developer SHALL first determine exactly what mathematical object is being translated.

This requires identifying:

- The mathematical domain.
- The codomain, where applicable.
- The objects being manipulated.
- The parameters defining the problem.
- The variables that may change.
- The constants that remain fixed.
- The relationships between the objects.
- The operations defined over those objects.
- The assumptions under which those operations are valid.
- The conditions under which the result exists.
- The conditions under which the result is unique.
- The conditions under which the result is defined.
- Any constraints imposed on valid inputs or outputs.

The developer SHALL distinguish between mathematical objects that have similar notation but different semantics.

For example, the developer MUST distinguish:

- Integer addition from modular addition.
- Exact rational division from floating-point division.
- Mathematical equality from approximate numerical equality.
- Set membership from sequence indexing.
- A mathematical function from an executable procedure with side effects.
- An unbounded integer from a fixed-width machine integer.
- A finite sum from an infinite series.
- An exact solution from an approximation.

The distinction MUST be preserved throughout the implementation.

The developer SHALL explicitly resolve every mathematical ambiguity that could affect the result.

An unspecified convention MUST NOT silently become an implementation assumption.

### 57.4. Step 2: Rewrite the Mathematics as Operational Meaning

The developer SHALL explain the mathematical operation independently of its notation.

The objective is to answer:

- What information enters the operation?
- What information is produced?
- What relationship must hold between the input and output?
- What transformations occur?
- Which quantities must be calculated?
- Which quantities can be derived from other quantities?
- Which conditions determine the next operation?
- What constitutes completion?
- What constitutes failure?
- What makes the result correct?

The mathematical statement SHALL be rewritten mentally or in development notes as an operational description.

For example, a mathematical definition of a greatest common divisor does not prescribe a particular executable algorithm.

The developer must determine that the required result is the greatest positive integer dividing both inputs, then select a procedure that obtains that result.

The definition establishes the required result. The algorithm establishes how to obtain it.

These are separate engineering decisions.

The developer SHALL identify whether the mathematical operation requires:

1. Direct evaluation.
2. Repeated evaluation.
3. Recursive decomposition.
4. Iterative refinement.
5. Enumeration.
6. Search.
7. Optimization.
8. Reduction.
9. Transformation.
10. Construction of a witness.
11. Decision of a proposition.
12. Approximation.
13. Symbolic manipulation.
14. A combination of these operations.

The selected interpretation MUST satisfy the original mathematical definition.

### 57.5. Step 3: Derive the Executable Algorithm

The developer SHALL derive an algorithm from the mathematical requirements.

This is the central reasoning stage.

The developer MUST NOT assume that the notation used to express a mathematical result is the best computational method for obtaining it.

Instead, the developer SHALL investigate the mathematical structure of the problem to identify a suitable procedure.

The derivation SHALL consider:

**A. Direct computation**

Determine whether the result can be obtained directly from a finite expression.

Identify the required operations, their dependencies, and the order in which they must be evaluated.

**B. Algebraic transformation**

Determine whether the expression can be transformed into an equivalent form requiring fewer operations.

Investigate:

- Factorization.
- Cancellation.
- Common factors.
- Common subexpressions.
- Symmetry.
- Associativity.
- Distributivity.
- Recurrence relations.
- Closed-form expressions.
- Equivalent identities.
- Bounds that eliminate unnecessary calculations.

Every transformation MUST preserve the original result under its applicable assumptions.

**C. Algorithmic substitution**

Determine whether a different algorithm computes the same mathematical object more efficiently.

For example, an operation defined through repeated subtraction may admit a division-based algorithm; an explicitly defined sum may admit a recurrence or closed form.

The developer SHALL compare plausible algorithms rather than automatically implementing the first definition encountered.

**D. Decomposition**

Determine whether the problem can be divided into smaller subproblems.

Identify:

- The decomposition rule.
- The relationship between subproblems.
- The combination operation.
- The base cases.
- The correctness of the decomposition.
- The cost of combining results.

**E. State reduction**

Determine whether intermediate mathematical state can be eliminated.

Investigate whether the result depends only on a smaller sufficient state rather than the complete history of computation.

Where valid, retain only the information necessary to calculate the next state or final result.

**F. Reuse**

Identify calculations whose results are required multiple times.

Determine whether they should be:

- Calculated once and reused.
- Maintained incrementally.
- Cached.
- Recomputed because storage costs exceed computation costs.
- Eliminated through algebraic reformulation.

The algorithm SHALL be selected based on its complete computational behavior, not merely its apparent simplicity.

### 57.6. Step 4: Establish the Mathematical Preconditions

Before implementing the algorithm, the developer SHALL determine the exact conditions under which each operation is valid.

For every important transformation or operation, identify its preconditions.

Examples include:

- A divisor must be nonzero.
- A denominator must be nonzero.
- A square root may require a nonnegative real input.
- A logarithm may require a positive real input.
- A matrix inverse requires an invertible matrix.
- A recurrence may require valid initial values.
- A sorting transformation may require a valid ordering relation.
- A cancellation may require the cancelled quantity to be nonzero.
- A division-based simplification may require additional divisibility conditions.

The developer SHALL distinguish between:

1. Preconditions guaranteed by the public input contract.
2. Preconditions established by an earlier computation.
3. Preconditions established by an invariant.
4. Preconditions requiring runtime validation.
5. Preconditions that cannot be established.

An optimization relying on a precondition MUST NOT be applied unless that precondition is established.

The implementation SHALL handle invalid inputs according to its specified failure behavior.

### 57.7. Step 5: Determine the Required Mathematical Guarantees

The developer SHALL determine which mathematical properties the implementation must preserve.

These may include:

- Exact equality.
- Integer divisibility.
- Ordering.
- Positivity.
- Non-negativity.
- Boundedness.
- Monotonicity.
- Symmetry.
- Antisymmetry.
- Associativity.
- Commutativity.
- Idempotence.
- Orthogonality.
- Normalization.
- Conservation.
- Invertibility.
- Convergence.
- Uniqueness.
- Existence.
- Termination.

The developer SHALL distinguish properties that are essential to correctness from properties that are merely useful.

This distinction determines which transformations are permissible.

For example, reassociation of integer addition may be valid under unbounded integer semantics, but reassociation of floating-point addition can change the result.

Likewise, replacing an exact computation with an approximation is permissible only when the specification permits approximation and defines the acceptable error.

### 57.8. Step 6: Select the Computational Representation

The developer SHALL select a machine representation for every mathematical object that participates in the implementation.

The representation MUST support the mathematical operations required by the algorithm.

Representation selection SHALL consider:

1. Value range.
2. Precision.
3. Exactness.
4. Sign representation.
5. Overflow behavior.
6. Underflow behavior.
7. Rounding behavior.
8. Required arithmetic operations.
9. Memory footprint.
10. Execution cost.
11. Conversion cost.
12. Intermediate-value growth.
13. Target architecture capabilities.

The developer SHALL calculate or establish the possible ranges of intermediate values, not merely the ranges of final results.

A final result fitting within a machine type does not establish that all intermediate computations fit within that type.

The developer SHALL choose among suitable representations, including:

- Native fixed-width integers.
- Wider fixed-width integers.
- Arbitrary-precision integers.
- Exact rational representations.
- Floating-point representations.
- Fixed-point representations.
- Decimal representations.
- Modular representations.
- Packed representations.
- Specialized domain-specific representations.

The selection SHALL be based on the actual mathematical requirements.

**Exactness requirement:** If the mathematical specification requires exact results, the implementation MUST use a representation and operation sequence that preserve exactness.

Floating-point arithmetic MUST NOT be substituted for exact arithmetic merely because it is faster.

**Range requirement:** If fixed-width arithmetic is selected, the developer MUST establish that all permitted computations remain within the representable range or define explicit overflow handling.

**Precision requirement:** If approximate arithmetic is permitted, the developer MUST establish an appropriate precision and error model.

### 57.9. Step 7: Translate Mathematical Operations into Machine Operations

The developer SHALL map each mathematical operation to an appropriate executable operation.

For every operation, determine:

- Its mathematical meaning.
- Its Tether operation.
- Its operand representation.
- Its result representation.
- Its preconditions.
- Its possible failure conditions.
- Its execution cost.
- Its effect on program state.
- Its interaction with surrounding operations.

The developer MUST account for differences between mathematical and machine semantics.

This includes:

**Addition and subtraction**

Establish range safety, signedness, overflow semantics, and whether the operation is exact.

**Multiplication**

Establish intermediate width, overflow behavior, and whether multiplication can be replaced by a mathematically equivalent cheaper operation.

**Division**

Establish divisor validity, quotient semantics, remainder semantics, rounding behavior, and whether exact divisibility is required.

**Exponentiation**

Determine whether repeated multiplication, exponentiation by squaring, specialized exponentiation, or a closed form is appropriate.

**Comparison**

Establish whether comparison is exact, approximate, lexicographic, structural, or domain-specific.

**Logical operations**

Preserve truth conditions, short-circuit behavior, and any required evaluation ordering.

**Bitwise operations**

Use them only when their relationship to the mathematical domain is established.

**Conversions**

Determine whether conversion is exact, narrowing, widening, saturating, checked, or approximate.

The developer SHALL NOT treat operations with similar syntax as interchangeable when their semantics differ.

### 57.10. Step 8: Derive the Program's Control Flow

The developer SHALL translate the algorithm's logical structure into explicit executable control flow.

The translation SHALL preserve the mathematical decision structure.

For each conditional expression, determine:

- The proposition being tested.
- The conditions under which it is true.
- The conditions under which it is false.
- Whether the cases are exhaustive.
- Whether the cases overlap.
- Whether case ordering affects correctness.

For each iteration, determine:

- The initial state.
- The iteration condition.
- The state transition.
- The invariant.
- The termination condition.
- The resulting state.
- The behavior if the expected termination condition is not reached.

For each recursive definition, determine:

- The base case.
- The recursive case.
- The reduction in problem size.
- The termination argument.
- The maximum recursion depth.
- Whether repeated subproblems exist.
- Whether an iterative implementation is preferable.

The developer SHALL convert mathematical case distinctions into executable branches without omitting valid cases.

Where an algorithm admits multiple control-flow structures, the developer SHALL choose the structure that preserves clarity and correctness while minimizing unnecessary execution overhead.

### 57.11. Step 9: Translate Mathematical Definitions into Functions

A mathematical function defines a relationship between inputs and outputs.

A Tether function is an executable construct with concrete parameter types, return types, evaluation behavior, and potentially observable effects.

The developer SHALL establish the correspondence between them.

For every mathematical function, determine:

1. Its domain.
2. Its codomain.
3. Its input constraints.
4. Its output requirements.
5. Its defining relationship.
6. Its computational procedure.
7. Its termination behavior.
8. Its failure behavior.
9. Its required precision.
10. Its side-effect requirements.

The function signature SHALL represent the mathematical interface as accurately as the language permits.

The implementation SHALL preserve the mathematical function's required behavior over its supported input domain.

A mathematically total function MUST NOT accidentally become partial because of unchecked machine limitations.

Where the machine cannot represent every mathematically valid input or output, the implementation SHALL define the supported domain and failure behavior explicitly.

### 57.12. Step 10: Translate Mathematical Proofs into Implementation Reasoning

Mathematical proofs provide more than evidence that a result is true. They frequently contain the structure needed to derive an algorithm.

The developer SHALL inspect proofs for executable constructions, recurrences, bounds, invariants, and transformations.

The translation SHALL distinguish:

**Constructive proofs**

These may directly provide a method for producing an object satisfying a property.

The developer SHALL identify the construction and translate its operations into executable steps.

**Inductive proofs**

These may establish recursive or iterative procedures.

The developer SHALL identify the base case, induction hypothesis, and transition that establishes the next case.

**Existence proofs**

The developer SHALL determine whether the proof actually constructs a witness.

A nonconstructive existence proof MUST NOT be treated as an executable construction without an additional algorithm.

**Uniqueness proofs**

These establish that a result is uniquely determined, but do not necessarily provide an efficient way to calculate it.

The developer SHALL derive or select a separate computational method where necessary.

**Bound proofs**

These can establish safe integer ranges, iteration limits, memory requirements, and termination bounds.

The developer SHOULD use these results to justify representation and optimization decisions.

**Invariant proofs**

These establish properties maintained throughout an algorithm.

The developer SHALL translate relevant invariants into implementation assertions, verification conditions, or documented correctness arguments.

A proof's conclusion MUST NOT be assumed to imply an efficient algorithm.

### 57.13. Step 11: Select the Most Efficient Mathematical Form

Before writing the final implementation, the developer SHALL investigate whether the derived algorithm can be simplified further.

The developer SHALL consider:

- Whether a closed form exists.
- Whether a recurrence avoids repeated evaluation.
- Whether a factorization reduces operation count.
- Whether common terms can be calculated once.
- Whether an intermediate value is unnecessary.
- Whether a data structure can be eliminated.
- Whether a sequence can be generated incrementally.
- Whether a calculation can be performed in place.
- Whether an operation can be combined with another operation.
- Whether the algorithm can avoid unnecessary branches.
- Whether a smaller state is sufficient.
- Whether the computation can be terminated early under a proven condition.
- Whether the input structure permits a specialized algorithm.

The developer SHALL compare mathematically equivalent formulations using their actual computational costs.

An expression requiring fewer mathematical symbols is not necessarily computationally cheaper.

An algorithm with fewer arithmetic operations is not necessarily faster if it introduces expensive memory access, branching, conversions, or dependencies.

The selected formulation SHOULD minimize total execution cost while preserving the required semantics.

### 57.14. Step 12: Translate Sums, Products, and Sequences

For a mathematical summation or product, the developer SHALL establish:

- The index domain.
- The initial index.
- The terminal index.
- The increment.
- The empty-domain result.
- The accumulator's initial value.
- The accumulator's representation.
- The order of evaluation.
- The intermediate range.
- The final result requirements.

The developer SHALL determine whether the operation admits:

1. A direct closed form.
2. A recurrence.
3. An incremental update.
4. A loop.
5. A tree reduction.
6. A parallel reduction.
7. A specialized numerical algorithm.

For finite sums, the implementation MUST preserve the intended set of terms and their multiplicities.

For infinite sums, the developer MUST identify a valid finite approximation or other executable interpretation.

For products, the developer SHALL consider intermediate growth and whether a mathematically valid alternative representation is required.

The developer SHALL account for the fact that changing reduction order may change floating-point results.

### 57.15. Step 13: Translate Matrices and Higher-Dimensional Mathematics

For matrices, tensors, vectors, and related structures, the developer SHALL establish:

- Dimensionality.
- Shape constraints.
- Element domain.
- Storage layout.
- Indexing convention.
- Required algebraic operations.
- Sparsity characteristics.
- Validity conditions.
- Output shape.
- Intermediate storage requirements.

The developer SHALL select algorithms based on the structure of the operands.

The developer SHOULD investigate:

- Dense versus sparse representations.
- Row-major versus column-major layouts.
- Contiguous access.
- Cache locality.
- Blocking and tiling.
- Vectorization.
- Fused operations.
- Reuse of intermediate decompositions.
- In-place transformations.
- Parallel execution.
- Numerical stability.

The implementation MUST preserve dimensional and algebraic constraints.

A dimensionally invalid mathematical operation MUST NOT become an unchecked memory access or silently produce a malformed result.

### 57.16. Step 14: Derive and Maintain Invariants

Every nontrivial iterative or stateful algorithm SHALL have its important invariants identified.

The developer SHALL derive invariants from the mathematical definition and algorithmic transition.

An invariant MUST:

1. Hold before the first iteration.
2. Remain true after every valid transition.
3. Support the correctness argument.
4. Relate the current program state to the intended mathematical result.

The developer SHALL identify invariants concerning:

- Value ranges.
- Ordering.
- Index bounds.
- Conservation.
- Positivity.
- Normalization.
- Structural validity.
- Partial results.
- Accumulated error.
- Remaining work.
- Loop progress.

Where useful, invariants SHOULD be expressed as assertions or checked through verification.

The developer MAY eliminate redundant runtime checks only when the relevant invariant is established and remains valid under all permitted execution paths.

### 57.17. Step 15: Establish Termination

Every algorithm intended to terminate SHALL have an explicit termination argument.

The developer SHALL identify a termination measure or another valid argument demonstrating that execution eventually reaches its completion condition.

For iterative algorithms, this may be:

- A decreasing nonnegative integer.
- A bounded iteration count.
- A finite search space.
- A monotonically advancing index.
- A convergent process with a valid stopping rule.
- A finite sequence of state transitions.

For recursive algorithms, the developer SHALL establish that recursive calls make progress toward a base case.

A mathematical process that does not necessarily terminate MUST NOT be represented as an unbounded computation without an explicit execution policy.

For approximation algorithms, the developer SHALL define the stopping condition, iteration budget, or convergence requirement.

### 57.18. Step 16: Translate the Algorithm into Tether

Only after the mathematical operation, algorithm, representations, and correctness conditions are established SHALL the developer write the final Tether implementation.

The developer SHALL use Tether's actual language semantics and facilities.

This includes:

- Static types.
- Generic types.
- Ownership.
- Borrowing.
- Lifetimes.
- Mutability.
- Function boundaries.
- Control flow.
- Error handling.
- Memory allocation.
- Collection types.
- Iterators.
- Numeric types.
- Concurrency.
- Unsafe operations, where permitted.
- Target-specific facilities.

The translation SHALL map each algorithmic operation to the smallest appropriate set of Tether operations that preserves its semantics.

The developer SHALL avoid introducing abstractions, allocations, conversions, or intermediate objects that are unnecessary for the mathematical operation.

However, implementation density MUST NOT justify violating type safety, ownership rules, memory safety, or the specified behavior.

### 57.19. Step 17: Minimize Intermediate Work

The developer SHALL inspect the implementation for unnecessary intermediate computation.

For each intermediate value, determine:

- Whether it is mathematically necessary.
- Whether it is used more than once.
- Whether it can be computed directly into its destination.
- Whether it can be replaced with a smaller representation.
- Whether it can be reused.
- Whether it can be eliminated through algebraic transformation.
- Whether retaining it is cheaper than recomputing it.

The developer SHOULD minimize:

- Temporary allocations.
- Unnecessary copies.
- Redundant conversions.
- Repeated calculations.
- Intermediate collections.
- Unnecessary function calls.
- Excessive abstraction overhead.
- Unnecessary synchronization.
- Redundant branches.
- Unnecessary memory traffic.

The implementation SHOULD maintain only the state required to produce the result.

The developer SHALL distinguish between mathematically necessary intermediate values and implementation artifacts introduced by the chosen translation.

### 57.20. Step 18: Optimize for Tether and the Target Machine

After obtaining a correct implementation, the developer SHALL investigate machine-level optimization opportunities.

Optimization SHALL be guided by the actual algorithm and target architecture.

The developer SHOULD consider:

- Native instruction widths.
- Register pressure.
- Instruction selection.
- SIMD capabilities.
- Cache behavior.
- Memory bandwidth.
- Data alignment.
- Branch prediction.
- Instruction latency.
- Instruction throughput.
- Integer multiplication and division costs.
- Floating-point execution characteristics.
- Loop overhead.
- Inlining.
- Specialization.
- Parallel execution.

The developer SHALL distinguish algorithmic optimization from instruction-level optimization.

Algorithmic improvements SHOULD be investigated first when they reduce asymptotic complexity or eliminate substantial repeated work.

Low-level optimization MUST NOT introduce behavior inconsistent with the mathematical specification.

### 57.21. Step 19: Validate Mathematical Equivalence

The implementation SHALL be compared against the mathematical specification.

The developer SHALL establish that the implementation computes the required mathematical result for every supported input.

The validation SHALL consider:

1. Input-domain correspondence.
2. Output-domain correspondence.
3. Operation correspondence.
4. Control-flow correspondence.
5. Preservation of invariants.
6. Termination.
7. Representation correctness.
8. Error and failure behavior.
9. Boundary conditions.
10. Numerical error, where applicable.

The developer SHOULD use multiple independent validation methods where practical.

These may include:

- Mathematical derivation.
- Formal proofs.
- SMT solving.
- Exact arithmetic.
- Property-based testing.
- Differential testing.
- Boundary testing.
- Exhaustive testing over bounded domains.
- Independent reference implementations.
- Runtime assertions.

Testing alone MUST NOT be described as a proof of universal correctness.

### 57.22. Step 20: Perform Adversarial Mathematical Testing

The developer SHALL test inputs that expose incorrect assumptions and representation failures.

Testing SHALL include applicable cases such as:

- Zero.
- One.
- Negative values.
- Empty inputs.
- Singleton inputs.
- Maximum representable values.
- Minimum representable values.
- Overflow boundaries.
- Division boundaries.
- Degenerate matrices.
- Singular systems.
- Repeated values.
- Duplicate elements.
- Highly unbalanced inputs.
- Worst-case algorithmic inputs.
- Nonconvergent cases.
- Invalid mathematical domains.

The developer SHALL test conditions where algebraic transformations cease to be valid.

The purpose is not merely to test typical behavior, but to challenge the assumptions on which the translation depends.

### 57.23. Step 21: Optimize Without Changing Meaning

Every optimization SHALL be treated as a transformation of an already established implementation.

The developer SHALL determine:

- The original behavior.
- The proposed transformation.
- The mathematical identity or machine-level equivalence supporting it.
- The preconditions required.
- The possible semantic differences.
- The expected performance benefit.
- The verification required.

An optimization MUST NOT be accepted solely because it appears faster or produces the expected result on a small collection of examples.

The developer SHALL reject transformations that violate required exactness, ordering, numerical behavior, memory safety, or other specified properties.

Where the transformation changes permitted numerical error, the new error behavior MUST be established against the specification.

### 57.24. Step 22: Measure the Actual Implementation

The developer SHALL measure performance rather than infer it solely from source appearance.

Measurements SHOULD include the relevant dimensions of:

- Execution time.
- Throughput.
- Latency.
- Instruction count.
- Allocation count.
- Memory consumption.
- Cache behavior.
- Branch behavior.
- Scaling with input size.
- Parallel efficiency.

The developer SHALL use representative inputs and include adversarial inputs where relevant.

A proposed optimization SHOULD be retained only when its measured benefit justifies its complexity and does not compromise correctness.

### 57.25. Required Translation Record

For substantial mathematical implementations, the developer SHOULD maintain a concise engineering record containing:

1. Original mathematical requirement.
2. Mathematical interpretation.
3. Input and output domains.
4. Assumptions and preconditions.
5. Selected algorithm.
6. Reason for algorithm selection.
7. Rejected alternatives where consequential.
8. Representation decisions.
9. Intermediate range and precision analysis.
10. Correctness argument.
11. Termination argument.
12. Important invariants.
13. Tether-specific implementation decisions.
14. Optimization decisions.
15. Verification evidence.
16. Known limitations.

The record MUST distinguish mathematical guarantees from implementation guarantees and empirical observations.

### 57.26. Final Translation Standard

A mathematical implementation is acceptable only when the developer can explain:

- What the mathematics means.
- Why the selected algorithm computes the required result.
- Why its operations are valid.
- Why its representations preserve the required properties.
- Why its control flow implements the algorithm.
- Why it terminates when termination is required.
- Why its optimizations preserve correctness.
- Why its Tether implementation is safe.
- Why its performance characteristics are acceptable.
- What evidence establishes its correctness.

The final implementation SHALL be a direct, faithful, efficient executable realization of the mathematical idea.

The developer MUST optimize the translation, not distort the mathematics to accommodate an unnecessarily poor implementation.

The governing principle is:

**Understand the mathematics completely, derive the best executable method, represent its objects correctly, express that method directly in Tether, eliminate unnecessary work, and establish that the resulting program still computes exactly what the mathematics requires.**
---

# PART XVI. GOVERNING PRINCIPLES

# 57. Final Acceptance Principles

1. Correctness and Tether safety invariants are hard constraints, not performance trade-offs.
2. Defined Tether behavior and strict pointer provenance MUST be preserved.
3. The complete effect and execution-context contract MUST be preserved.
4. The ABI and target ISA contract MUST be preserved.
5. Security requirements MUST NOT be weakened to obtain a benchmark gain.
6. The actual target processor is the authority for measured performance.
7. The declared workload determines whether an optimization is useful.
8. Algorithmic work elimination takes precedence over polishing avoidable work.
9. Data movement, allocation, cache behavior, and provenance tracking are first-class costs.
10. Safe Tether, unsafe Tether, intrinsics, and assembly MUST compete on equal semantic and measurement terms.
11. Static cost models and TAIE estimates are aids, not substitutes for physical measurement or formal proof.
12. A solver result is only as strong as its model and assumptions.
13. Unknown behavior MUST be identified as unknown, not disguised as certainty.
14. No source construct is inherently fast merely because it is low-level.
15. Every performance claim MUST be reproducible and traceable to exact toolchain and target revisions.
16. Every production unsafe operation MUST have a documented invariant and review record.
17. Every resource MUST have a defined owner, lifetime, and reclamation condition.
18. Every concurrent protocol MUST state its memory-ordering and progress assumptions.
19. Every device interaction MUST distinguish CPU memory semantics from device protocol semantics.
20. Every hard real-time claim MUST be supported by a justified worst-case analysis.
21. Every release MUST retain enough evidence to reconstruct its source, build, verification, and qualification state.
22. Performance is maximized only within the boundaries of correctness, safety, security, and declared operational constraints.

---

# APPENDIX A. REQUIRED OFFLINE WORKBENCH PIPELINE

The mandatory logical workbench pipeline is:

1. Source and dependency discovery.
2. Exact revision and hash capture.
3. Tether parsing and semantic analysis.
4. TOBA ownership and borrow analysis.
5. TMA analysis as defined by its governing specification.
6. TAIE abstract interpretation.
7. Inline assembly extraction.
8. Target instruction decoding and machine-state modeling.
9. Candidate generation.
10. Candidate pre-screening.
11. SMT-assisted verification.
12. Lean proof development or checking where required.
13. Carcara proof-certificate validation.
14. Tether/LLVM compilation.
15. Generated-code inspection.
16. Unit, regression, fuzz, and integration testing.
17. Actual hardware benchmarking.
18. Cross-candidate comparison.
19. Source patch generation.
20. Independent review.
21. Final regression and re-verification.
22. TTP artifact generation.
23. Acceptance or rejection record.

A failure at any mandatory stage MUST remain visible. The pipeline MUST NOT automatically promote an unverified candidate.

# APPENDIX B. REQUIRED COMPILER AND BACKEND COMPARISON MATRIX

| Candidate | Implementation | Required evidence |
|---|---|---|
| TETHER-REFERENCE | Reference safe Tether | Correctness tests and baseline benchmark |
| TETHER-SAFE-O2 | Safe Tether with LLVM `-O2` | Tests, machine-code review, benchmark |
| TETHER-SAFE-O3 | Safe Tether with LLVM `-O3` | Tests, machine-code review, benchmark |
| TETHER-LTO | Tether with LLVM LTO | Whole-program tests and benchmark |
| TETHER-PGO | Representative profile-guided Tether | Profile provenance, tests, benchmark |
| TETHER-UNSAFE | Explicit unsafe Tether candidate | Unsafe audit, proof/test evidence, benchmark |
| TETHER-INTRINSIC | Compiler intrinsic candidate | Target-feature validation, tests, benchmark |
| ASM-X86 | x86-64 inline assembly | Assembly audit, equivalence evidence, hardware benchmark |
| ASM-A64 | AArch64 inline assembly | Assembly audit, equivalence evidence, hardware benchmark |
| JOINT | Joint Tether and assembly candidate | Full combined contract, tests, proof where applicable, benchmark |
| SMT-CANDIDATE | Offline solver-generated candidate | Model, assumptions, checked proof, independent benchmark |

A row MAY be marked not applicable only with a recorded technical reason.

# APPENDIX C. REQUIRED TETHER AUDIT CHECKLIST

- [ ] Explicit types satisfy TTH-003.
- [ ] No prohibited implicit allocation exists.
- [ ] Ownership transfer is explicit.
- [ ] Borrowing and dereferencing are explicit.
- [ ] Numeric conversions state their semantics.
- [ ] Cleanup and destruction are explicit.
- [ ] Effects are declared and propagated.
- [ ] Execution-context restrictions are respected.
- [ ] Pointer provenance is preserved.
- [ ] Object initialization is complete before reads.
- [ ] Layout and alignment assertions are valid.
- [ ] Fallible results are handled.
- [ ] `Send` and `Sync` claims are justified.
- [ ] No data race or invalid atomic protocol is introduced.
- [ ] Unsafe blocks have written safety justifications.
- [ ] Bounded-resource paths have capacity and stack limits.
- [ ] FFI contracts define layout, ownership, and lifetime.

# APPENDIX D. REQUIRED INLINE ASSEMBLY AUDIT CHECKLIST

- [ ] ISA and extension availability are established.
- [ ] Instructions are valid for the declared target.
- [ ] Operand widths and classes are correct.
- [ ] Every input is declared.
- [ ] Every output is declared and initialized on all paths.
- [ ] Read/write operands are represented correctly.
- [ ] Every clobbered register is declared.
- [ ] Flag effects are represented correctly.
- [ ] Memory effects are represented correctly.
- [ ] Compiler ordering requirements are satisfied.
- [ ] CPU ordering requirements are satisfied.
- [ ] Stack and frame state are preserved.
- [ ] ABI-preserved registers are restored.
- [ ] Control flow remains within the declared contract.
- [ ] Provenance and pointer validity are preserved.
- [ ] Privileged effects are authorized.
- [ ] Semantic equivalence is established to the required level.
- [ ] Independent review is complete.

# APPENDIX E. REQUIRED OPTIMIZATION RECORD TEMPLATE

```text
Optimization identifier:
Component identifier:
Source revision:
Target processor and platform:
ISA baseline and extensions:
Tether execution context:
Declared effects:
Workload description:
Primary metric:
Observed bottleneck:
Baseline implementation:
Candidate implementation:
Correctness contract:
Ownership and provenance assumptions:
Concurrency contract:
TAIE analysis status:
Formal verification status:
Solver versions and assumptions:
Carcara certificate status:
Lean proof status:
Compiler and LLVM versions:
Build flags and target features:
Machine-code inspection notes:
Benchmark methodology:
Benchmark results and variance:
Code-size and resource impact:
Numerical impact:
Determinism impact:
Security impact:
Known limitations:
Decision:
Reviewer(s):
Approval date:
```

# APPENDIX F. PERFORMANCE CONTRACT TEMPLATE

```text
Component identifier:
Component owner:
Tether execution context:
Declared effects:
Target processor(s):
Platform and ABI:
ISA baseline:
Optional ISA extensions:
Tether compiler and LLVM versions:
Workload family:
Representative input range:
Primary performance objective:
Latency or throughput requirement:
Tail-latency requirement:
Code-size limit:
Stack limit:
Heap/resource limit:
Memory-bandwidth assumptions:
Functional correctness contract:
Numerical contract:
Concurrency contract:
Security contract:
Determinism contract:
WCET requirement, if applicable:
TAIE analysis status:
Formal verification status:
Benchmark environment:
Qualification state:
Known limitations:
```

# APPENDIX G. FORMAL VERIFICATION RECORD TEMPLATE

```text
Verification identifier:
Property being established:
Affected component and source revision:
Target and execution context:
Formal model revision:
Preconditions:
Postconditions:
Invariants:
Assumptions:
Excluded behaviors:
TAIE result:
SMT solver and version:
SMT query hash:
SMT result:
Proof certificate location and hash:
Carcara version and result:
Lean version and result:
Imported axioms or trusted assumptions:
Known model limitations:
Independent reviewer:
Final status: Proved / Solver-checked / Analyzed / Tested / Assumed / Unknown
```

# APPENDIX H. REQUIRED PERFORMANCE QUALIFICATION MATRIX

| Candidate | Correctness | TOBA/TMA | TAIE | Assembly audit | Machine-code inspection | Latency | Throughput | Resource limits | Determinism | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| Reference safe Tether | Required | Required | Applicable | N/A | Required | Required | Required | Required | As applicable | Pending |
| LLVM `-O2` safe | Required | Required | Applicable | N/A | Required | Required | Required | Required | As applicable | Pending |
| LLVM `-O3` safe | Required | Required | Applicable | N/A | Required | Required | Required | Required | As applicable | Pending |
| LTO/PGO | Required | Required | Applicable | N/A | Required | Required | Required | Required | As applicable | Pending |
| Unsafe Tether | Required | Required | Required | Required | Required | Required | Required | Required | As applicable | Pending |
| Intrinsic candidate | Required | Required | Required | Applicable | Required | Required | Required | Required | As applicable | Pending |
| Assembly candidate | Required | Required | Required | Required | Required | Required | Required | Required | As applicable | Pending |
| Joint candidate | Required | Required | Required | Required | Required | Required | Required | Required | As applicable | Pending |

# APPENDIX I. MICROARCHITECTURE INVESTIGATION CHECKLIST

- [ ] Front-end instruction count and code footprint reviewed.
- [ ] Branch behavior and prediction sensitivity reviewed.
- [ ] Dependency depth and critical path reviewed.
- [ ] Execution-resource contention reviewed.
- [ ] Register pressure, spills, and reloads reviewed.
- [ ] ABI and call-boundary costs reviewed.
- [ ] Working-set size and cache locality reviewed.
- [ ] False sharing reviewed.
- [ ] TLB behavior reviewed.
- [ ] Memory-level parallelism reviewed.
- [ ] Atomic and synchronization cost reviewed.
- [ ] Vector width and frequency effects reviewed.
- [ ] Power and thermal effects reviewed where applicable.
- [ ] Measurements repeated on every claimed target family.

# APPENDIX J. DETERMINISM AND REAL-TIME CHECKLIST

- [ ] Required determinism category is stated.
- [ ] Execution context restrictions are enforced.
- [ ] Allocation in the critical path is absent or bounded and justified.
- [ ] Every critical loop has a finite bound.
- [ ] Stack bounds are established.
- [ ] Blocking and retry behavior are bounded.
- [ ] Interrupt budgets are documented.
- [ ] Device completion and DMA ownership protocols are defined.
- [ ] Atomic ordering is justified under TTH-008.
- [ ] WCET assumptions and evidence are retained where required.
- [ ] Observed percentiles are not misrepresented as WCET proofs.

# APPENDIX K. HARDWARE QUALIFICATION MATRIX TEMPLATE

| Target ID | CPU/core | Microarchitecture | ABI | ISA baseline | Enabled extensions | Memory configuration | Compiler target | Test status | Performance status |
|---|---|---|---|---|---|---|---|---|---|
| Target-A | TBD | TBD | TBD | TBD | TBD | TBD | TBD | Pending | Pending |
| Target-B | TBD | TBD | TBD | TBD | TBD | TBD | TBD | Pending | Pending |

A candidate qualified on one microarchitecture MUST NOT automatically be treated as qualified on another microarchitecture implementing the same ISA.

# APPENDIX L. UNSAFE OPERATION REGISTER TEMPLATE

```text
Unsafe operation identifier:
Source location:
Owning module:
Operation category:
Reason safe Tether is insufficient:
Preconditions:
Memory regions accessed:
Ownership assumptions:
Pointer provenance assumptions:
Alignment assumptions:
Register/ABI assumptions:
Execution contexts permitted:
Effects and side effects:
Postconditions:
Failure and interruption behavior:
Static-analysis evidence:
Formal verification evidence:
Tests:
Reviewer:
Last review revision:
```

# APPENDIX M. RELEASE ACCEPTANCE CHECKLIST

- [ ] Exact source revisions and dependency set recorded.
- [ ] Tether and LLVM toolchain revisions pinned.
- [ ] Build configuration manifest generated.
- [ ] Reproducibility requirements satisfied.
- [ ] Mandatory unit and integration tests pass.
- [ ] Failure-path tests pass.
- [ ] Fuzzing requirements satisfied.
- [ ] TOBA and TMA checks pass.
- [ ] TAIE analysis completed with no unresolved critical finding.
- [ ] Required proof artifacts checked.
- [ ] Unsafe and assembly audits complete.
- [ ] Security review complete.
- [ ] Performance qualification complete.
- [ ] Determinism and WCET requirements satisfied where applicable.
- [ ] Known limitations and exceptions documented.
- [ ] Release artifact integrity verified.
- [ ] Signing and provenance evidence retained.
- [ ] Rollback or recovery procedure documented.

# APPENDIX N. REQUIREMENT TRACEABILITY TEMPLATE

```text
Requirement identifier:
Requirement text:
Applicable subsystem:
Source modules:
Public interfaces:
Implementation owner:
Static checks:
Tests:
Formal properties:
Benchmark/qualification evidence:
Release evidence location:
Status:
Known gap or exception:
Last reviewed revision:
```

# APPENDIX O. VERSION 2.0.0 PRECEDENCE AND SCOPE

This document is THPCS-STD-001 version 2.0.0. It expands the THPCS maximum-performance engineering requirements for Tether and unsafe inline assembly.

It requires explicit source semantics, ownership and lifetime discipline, strict pointer provenance, accurate effect declarations, context-aware resource use, verified assembly contracts, architecture-specific qualification, conservative static analysis, appropriately scoped formal evidence, reproducible measurement, security review, and controlled release governance.

The standard makes no claim that a named Tether subsystem is fully defined by this document. TTH-001 through TTH-021 and their associated compiler/runtime contracts remain authoritative dependencies and MUST be versioned and traceable in every conforming project.

There are no reduced conformance tiers. Correctness, Tether safety invariants, ABI compliance, security obligations, and declared determinism requirements are absolute constraints. Performance is established through target-specific, workload-specific, reproducible measurement and qualification.
