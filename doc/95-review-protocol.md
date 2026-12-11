# Design Review Protocol

**Abstract**
This protocol owns the iteration process for the design documents in `doc/`. Inputs are a spec revision and five independent domain review passes. Outputs are finding records, dispositions, and a frozen revision.

**Formal Definitions**
```text
Severity     = enum {
    Critical,   // violates a MUST, breaks a correctness or security claim, or is technically unsound
    High,       // violates a SHOULD without recorded justification, or a claim is not defensible
    Medium,     // a gap or ambiguity that blocks implementation
    Low,        // editorial or clarity
    Info,       // observation, no action required
}

Finding      = struct {
    id:        FindingId,          // R<round>-<reviewer>-<n>, unique forever
    severity:  Severity,
    target:    DocId,
    requirement: String,          // exact standard reference, e.g. "THPCS 17.2"
    evidence:  String,            // quoted spec text or absence
    impact:    String,
    correction: String,           // proposed patch, or a faster and better design where applicable
}

Disposition  = enum {
    Applied,               // patched as proposed
    AppliedRedesign,       // patched with a different, faster or simpler design
    Rejected,              // not applied; requires a recorded technical justification
}

RoundRecord  = struct {
    revision:  String,             // commit hash reviewed
    findings:  Vec<Finding>,
    dispositions: Vec<(FindingId, Disposition)>,
    outcome:   enum { Continue, Frozen },
}
```

**Algorithm**
One round:
1. Five reviewers work independently. Each reviewer reads the four project standards in full and the complete current spec in full. Skimming is prohibited; a reviewer who did not read a document does not review against it.
2. Each reviewer produces findings against the standards: technical unsoundness, requirement violations, undefended claims, and internal inconsistencies. Where a finding concerns performance, the correction may propose a different design that is faster or better; the disposition chooses the strongest option.
3. Findings are recorded verbatim in `reviews/round-<n>.md` under the reviewer's section, unedited except for formatting.
4. The spec owner writes a disposition for every finding and patches the spec. Dispositions with Rejected carry a technical justification in the round record.
5. The patched revision is committed and the next round begins against it.

Freeze rule: a round that produces zero Critical and zero High findings ends with `outcome: Frozen`. The next and final round is verification-only: reviewers confirm each previous finding's disposition is real in the text, and no new findings are raised beyond Low or Info. The freeze record lists all open findings and their severities.

Reviewer domains and their primary standard surface:
1. R1 Scheduling and execution contexts: THPCS Parts IV and XII; documents 20, 40, and the scheduling portions of 15.
2. R2 Memory and allocation: THPCS Part III and CEP-SMT-01; documents 10, 15, and the memory portions of 50 and 55.
3. R3 ABI, assembly, and target: THPCS Parts V, VI, VII; documents 30, 50, 52, 70, and the ABI table.
4. R4 Security and verification evidence: THPCS Parts VIII and IX, CEP-SMT-01; document 80 and the evidence classes everywhere.
5. R5 Claims, qualification, and documentation: THPCS Part XI, the documentation standard, the product inventory; document 00, 90, and all documents for structure.

**Invariants**
1. Every finding has a unique permanent ID; findings are never renumbered.
2. Every finding receives a disposition before the next round starts; no finding is dropped silently.
3. Reviewer text is recorded verbatim; owner text (dispositions) is attributed to the owner.
4. A revision is only called frozen under the freeze rule; the word frozen never appears otherwise.
5. Each round record states the exact commit hash reviewed.

**Integration Points**
Depends on: all documents in `doc/`, the four standards at the repository root.
Depended on by: the release process (design freeze is a gate for implementation funding of a component).
Signatures at the boundary: none; this protocol operates on documents only.

**Known Limitations**
The protocol reviews design documents; it does not review code, which does not exist yet. Rounds are sequential; there is no partial review of a subset of documents. The protocol has no authority over the standards; a finding that requires changing a standard is recorded as Info with a recommendation to the standards owner.
