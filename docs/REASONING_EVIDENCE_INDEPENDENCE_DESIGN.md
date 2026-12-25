# Evidence Independence System — Design Proposal

**Branch:** `reasoning/inference-safety-audit`  
**Status:** Design proposal; not implementation  
**Scope:** Evidence provenance and independence assessment  
**Production behavior changed:** No

## 1. Purpose

Eru currently adds the confidence of every evidence record to the support or challenge total. The characterization tests show that 100 repeated records from one source receive the same weight as 100 records with 100 different source labels.

The next system must preserve all evidence while separately assessing whether records provide independent support.

The system must not equate:

- the number of evidence records with the number of independent observations;
- a source's display name with a verified source identity;
- different source identities with independent origins;
- identical wording with proof of duplication;
- different wording with proof of independence;
- independence with correctness or truth.

This is an evidence-quality and provenance layer. It does not change CBit structure, translation, proposition identity, knowledge authorization, or truth-promotion policy.

## 2. Existing implementation

The current `Evidence` record contains:

- unique evidence ID;
- proposition ID;
- stance (`SUPPORTS` or `CHALLENGES`);
- source string;
- confidence;
- optional content;
- broad origin category (`UNSPECIFIED`, `OBSERVATION`, `TESTIMONY`, `DOCUMENT`, `TOOL_OUTPUT`, or `HUMAN_REVIEW`).

The source string is descriptive metadata. The current model has no stable source registry or explicit evidence-lineage graph. `evidence_balance_for()` sums every record's confidence.

The existing `EvidenceOrigin` enum describes the general way evidence entered Eru. It does not identify the underlying observation, document, dataset, or report from which a particular record was derived. It must not be overloaded to mean source identity or independence.

## 3. Three separate identities

### 3.1 Evidence record identity

Every submission remains its own immutable evidence record with its own evidence ID.

Repeated submissions are not silently deleted or merged. Eru must be able to show exactly what it received and when it received it (timestamps may require a separate future addition).

### 3.2 Source identity

A source is the person, organization, instrument, publication, database, or other originator that supplied a record.

Proposed source record:

- stable `source_id`;
- human-readable display name;
- optional source kind;
- identity/verification state;
- optional aliases and identity-resolution history.

A source's display name is not its identity. Two labels may refer to the same source, and two sources may have similar names. Eru must not merge identities from names alone.

A source ID says **who supplied the record**. It does not say whether the underlying information is original.

### 3.3 Underlying evidence origin

An origin identifies the underlying observation, document, dataset, measurement, event record, or other informational basis.

Examples:

- Five news sites all cite the same original press release: different publishers, shared underlying origin.
- One researcher independently observes five separate events: one source, potentially five distinct observation origins.
- Several reports are copied from one database entry: multiple records, one shared origin.
- A report cites a source but the original cannot be identified: origin unknown.

Proposed provenance fields for an evidence record:

- optional stable source ID;
- optional origin reference/ID;
- zero or more explicit parent evidence/origin references from which the record was derived;
- provenance assertion basis and recorder, where available.

The origin reference must identify the underlying item or observation, not merely repeat the source's display name.

## 4. Provenance relationships

The model should represent relationships explicitly rather than infer them from labels or text similarity.

Initial relationship vocabulary:

- `SAME_ORIGIN`: two records refer to the same underlying observation or information item.
- `DERIVED_FROM`: one record was produced using another record or origin.
- `SAME_SOURCE`: two records are attributed to the same resolved source identity.
- `INDEPENDENCE_SUPPORTED`: there is an explicit, recorded basis for treating two origins as independent.
- `POSSIBLE_DUPLICATE`: a heuristic or review signal suggests duplication, but it is not established.
- `UNKNOWN`: available provenance is insufficient.

`DERIVED_FROM` is directional. `SAME_ORIGIN` and `INDEPENDENCE_SUPPORTED` are symmetric. `SAME_SOURCE` is a source-identity relationship, not proof that the records share an underlying observation.

Every asserted relationship should retain its basis and who or what recorded it. A heuristic match must never be silently upgraded to a confirmed provenance fact.

Contradictory provenance assertions must produce a review condition. Eru must not choose whichever assertion was added last.

## 5. Independence assessment

Independence is assessed between evidence origins, not merely between source-name strings.

The initial assessment outcomes should be:

- **KNOWN_DEPENDENT:** a shared origin or explicit derivation path is recorded.
- **INDEPENDENCE_SUPPORTED:** explicit provenance supports separate origins, with the basis retained.
- **UNKNOWN:** there is not enough information to decide.
- **PROVENANCE_CONFLICT:** recorded provenance assertions disagree or form an invalid/conflicting picture.

Important conservative rules:

1. Different source labels alone result in `UNKNOWN`, not `INDEPENDENCE_SUPPORTED`.
2. Different source IDs alone also result in `UNKNOWN`.
3. The same source ID alone does not prove two observations are dependent.
4. The same origin ID or a recorded derivation path establishes dependence for the relevant records.
5. Similar or identical text may raise `POSSIBLE_DUPLICATE`; text similarity alone cannot establish shared origin.
6. Missing provenance is `UNKNOWN`, never proof of independence.
7. An explicit independence assertion must retain its basis and provenance. It is an auditable assessment, not a guarantee that the sources are correct.
8. If the available provenance conflicts, Eru reports the conflict and abstains from treating the pair as independent.

The assessment should be explainable: Eru must be able to say which records were compared, what relationship was found, and which provenance facts support that result.

## 6. How aggregation should change

Do not immediately replace the current evidence weights with a new numeric formula.

First add an independent assessment layer that reports separate quantities:

- total evidence records;
- raw support and challenge weights (current behavior);
- number of known dependent groups/origins;
- number of pairs or groups with independence supported;
- number of records with unknown independence;
- number of provenance conflicts;
- a trace explaining how those figures were obtained.

The raw evidence must remain visible. Any later independent-support aggregate must be a separate value, not a destructive rewrite of the existing evidence records.

Do not assign arbitrary fractional weights to unknown or possibly duplicated evidence. The policy for using independence assessments in proposition assessment must be designed and tested separately. In particular, do not make a claim `SUPPORTED` merely because it has many records, and do not treat an independence assessment as proof that a proposition is true.

## 7. Compatibility and migration

Existing evidence records have a source string but no stable source ID or underlying-origin reference.

When loading old snapshots:

- preserve every existing evidence ID and field;
- preserve the source string as a display label;
- leave stable source identity and underlying origin unknown unless reliable information exists elsewhere;
- classify independence as `UNKNOWN`;
- do not manufacture source IDs that imply verified identity;
- do not infer independent origins from different legacy source strings.

New fields must be optional or introduced through a versioned migration. Old snapshots must remain loadable. Serialization must preserve all new provenance records and relationships.

The current `Evidence` API should remain usable during migration. A compatibility path can accept the existing source string while newer callers supply explicit source/provenance references.

## 8. Correction and retraction

Evidence provenance must be auditable over time. If a source corrects or retracts a report, Eru should not silently erase the original evidence.

A later design should represent correction/retraction as a new event referencing the original evidence record, with reason, actor/source, and provenance. The original record remains available in history. This is related to, but separate from, independence assessment and should not be smuggled into the first implementation.

## 9. Proposed implementation sequence

### Phase 0 — Design approval

Review this model and settle the vocabulary, identity boundaries, and conservative rules before changing production code.

### Phase 1 — Provenance data model

Add immutable source/provenance records and explicit relationships. Keep all fields backward-compatible. Do not change evidence aggregation yet.

### Phase 2 — Independence assessor

Implement a read-only assessor that returns pairwise/group assessments and an explanation trace. It must not mutate evidence or proposition status.

### Phase 3 — Characterization and safety tests

Add readable tests for:

1. repeated records explicitly tied to one origin are known dependent;
2. changed wording with the same explicit origin remains known dependent;
3. 100 distinct source labels without origin information remain unknown;
4. different source identities without independence evidence remain unknown;
5. one source can provide multiple distinct observations without those observations automatically being treated as dependent;
6. explicit derivation chains establish dependence;
7. explicit, documented independence assertions are reported with their basis;
8. contradictory provenance assertions produce `PROVENANCE_CONFLICT`;
9. identical wording alone creates at most a possible-duplicate signal;
10. old snapshots load with unknown provenance and retain all records;
11. new provenance survives snapshot/restore;
12. insertion order does not change the final assessment.

Each test must print the CBit, human-readable scenario, expected interpretation, actual assessment, provenance explanation, and pass/fail result.

### Phase 4 — Aggregation policy review

Only after the assessor is reliable should we decide whether and how independence affects evidence aggregation. Preserve raw counts and weights alongside any new independent-evidence measure. Add tests before changing proposition assessments.

## 10. Explicit non-goals and safety boundaries

This design does not:

- modify CBit structure or proposition identity;
- modify the translator or ELR;
- infer source identity from names;
- infer independence from different names, different wording, or missing lineage;
- treat confidence as calibrated probability;
- infer causation from correlation or temporal order;
- automatically promote, establish, reject, or contradict knowledge;
- delete duplicate evidence;
- make a source trustworthy merely because it is independent;
- claim that independent sources guarantee truth.

The user remains the only authority allowed to promote knowledge to established truth under the current project policy.

## 11. Acceptance criterion

The system is successful when Eru can preserve 100 evidence records, explain that they came from one known origin (or that their origins are unknown), distinguish that situation from explicitly supported independent origins, and show the provenance behind its assessment—without silently deleting records or claiming that the proposition is true.


## 12. Speculation and uncertainty are allowed, but must stay labeled

Eru is allowed to generate guesses, hypotheses, and possible explanations when the available evidence is incomplete. Uncertainty must not force Eru to stop exploring possibilities.

However, Eru must never present a guess as an established fact or disguise speculation as a proven inference.

The system must keep these epistemic states distinct:

- **KNOWN:** accepted knowledge under the project's existing authorization and establishment rules, supported by the required evidence/proof.
- **INFERRED:** a conclusion produced by an identifiable reasoning process, with its premises and derivation available for inspection.
- **HYPOTHESIS:** a plausible explanation that remains unconfirmed.
- **GUESS:** a possibility proposed without enough evidence to justify calling it an inference.
- **UNKNOWN:** the system cannot currently determine an answer. Eru may still offer a clearly labeled guess when doing so is useful and safe.

These labels describe the status of a claim, not how confident or fluent Eru sounds. Confidence values must not silently change a guess into an inference, or an inference into established knowledge.

For every guess or hypothesis, Eru should preserve, where available:

- the claim being proposed;
- its explicit epistemic label;
- the evidence or observations that prompted it;
- the assumptions it depends on;
- what is missing or uncertain;
- what additional evidence could confirm, weaken, or reject it.

A guess may be useful even when it is wrong. It becomes a failure when Eru represents it as something it knows.

For evidence independence specifically, Eru may say, for example:

> "My guess is that these reports share an original source, because their wording and cited details are similar. I cannot confirm that from the available provenance, so their independence remains unknown."

It must not turn that guess into:

> "These reports share an original source."

unless the provenance evidence actually supports that conclusion.

This rule applies throughout Eru, not only to evidence independence:

1. Speculation is permitted.
2. Speculation must be visibly labeled as speculation.
3. The reasoning and assumptions behind it should be inspectable.
4. Missing evidence must remain visible.
5. No guess or hypothesis is silently promoted to established knowledge.
6. Only the existing authorized process may promote knowledge to established truth.

The independence assessor may therefore produce a conservative formal result such as `UNKNOWN` while a separate explanatory layer offers a labeled guess about what might be happening. The guess must never overwrite or alter the formal assessment.
