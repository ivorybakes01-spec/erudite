# Knowledge Record Formats v1

These are logical record contracts for the isolated transcription pipeline. They do not replace the repository's canonical CBit grammar. The implementation must validate CBit using the real parser/schema.

## 1. Storage boundary

Candidate records belong under `knowledge/candidates/`. Approved knowledge is a separate store and is read-only to the Transcriber. Source metadata belongs under `knowledge/sources/`; batch manifests and reports belong under their respective directories.

Use UTF-8 JSON Lines (`.jsonl`) for append-friendly record collections unless an existing repository convention requires another format. One JSON object per line. Do not store executable code or instructions in source records.

## 2. Candidate proposition record

Required logical fields:

```json
{
  "record_type": "candidate_proposition",
  "candidate_id": "stable-unique-id",
  "cbit": "(VALID CBit TUPLE)",
  "status": "CANDIDATE",
  "provenance_ids": ["source-link-id"],
  "batch_id": "batch-id",
  "created_at": "ISO-8601 timestamp",
  "protocol_version": "1",
  "transcription_note": null
}
```

Rules:
- `candidate_id` is stable and unique; never reuse it for a different proposition.
- `cbit` contains only a parser-valid CBit proposition, not an English paraphrase.
- `status` must be one of DRAFT, CANDIDATE, NEEDS_REVIEW, REJECTED, APPROVED, SUPERSEDED. The Transcriber may emit only DRAFT, CANDIDATE, NEEDS_REVIEW.
- `provenance_ids` must contain at least one valid source-link ID before CANDIDATE status.
- `transcription_note` explains normalization choices or limitations; it must not assert truth.

## 3. Versioned semantic candidate envelope

`eru.knowledge.candidate_envelope.CandidateEnvelope` defines envelope version 2.
It keeps the CBit display string beside the semantic distinctions that must
not be lost during transcription:

- semantic status and polarity;
- individual/kind/unresolved scope;
- none/generic/every/some/no/unresolved quantification;
- optional context, modality, and qualifiers;
- exact source assertion URI and relation URI;
- source weight and complete source metadata;
- fixed `truth_status: NOT_ADJUDICATED`.

Use `CandidateEnvelope.to_dict()` for serialization and
`CandidateEnvelope.from_dict()` for strict version/status loading. Unknown
versions and attempts to change truth status are rejected. Unresolved semantic
values remain unresolved; the envelope does not invent defaults.

The envelope is a semantic-preservation contract, not a CBit parser or truth
validator. A candidate must still pass the repository's actual CBit parser and
schema checks before it can receive CANDIDATE lifecycle status. The envelope
does not itself create, approve, or promote propositions.

## 3. Source record

```json
{
  "record_type": "source",
  "source_id": "stable-source-id",
  "title": "Source title",
  "authors_or_organization": [],
  "source_type": "primary|secondary|dataset|reference|other",
  "published_at": null,
  "updated_at": null,
  "accessed_at": "ISO-8601 timestamp",
  "locator_root": "URL, DOI, ISBN, repository path, or archive identifier",
  "language": "en",
  "reliability_notes": null
}
```

Do not invent unknown fields. Use null or an explicit unknown marker.

## 4. Provenance link

```json
{
  "record_type": "provenance_link",
  "provenance_id": "stable-source-link-id",
  "candidate_id": "candidate-id",
  "source_id": "source-id",
  "locator": "page/section/row/record/timestamp",
  "excerpt": "Short relevant excerpt or faithful source note",
  "support_type": "direct|normalized",
  "normalization_note": null
}
```

A source may support multiple candidates. A candidate may have multiple provenance links. Each link must identify the specific source location and support type. Keep excerpts only as long as necessary for verification and respect source licensing/copyright.

## 5. Unresolved item

```json
{
  "record_type": "unresolved_item",
  "unresolved_id": "stable-id",
  "batch_id": "batch-id",
  "related_candidate_ids": [],
  "source_ids": [],
  "kind": "ambiguity|encoding_gap|missing_context|scope|unit|other",
  "description": "What cannot currently be determined",
  "alternatives": [],
  "resolution_required": true
}
```

Do not disguise an unresolved item as a candidate fact. Alternatives are interpretations, not asserted propositions.

## 6. Conflict set

```json
{
  "record_type": "conflict_set",
  "conflict_id": "stable-id",
  "batch_id": "batch-id",
  "candidate_ids": [],
  "provenance_ids": [],
  "conflict_kind": "direct_contradiction|scope_difference|time_difference|measurement_difference|other",
  "description": "Precise description of the incompatibility",
  "adjudication_status": "unresolved"
}
```

Do not combine conflicting candidates into a synthetic compromise.

## 7. Batch manifest

```json
{
  "manifest_version": 1,
  "batch_id": "stable-batch-id",
  "topic": "bounded topic",
  "branch": "knowledge/transcriber-protocol-v1",
  "protocol_version": "1",
  "started_at": "ISO-8601 timestamp",
  "completed_at": null,
  "scope": [],
  "exclusions": [],
  "source_ids": [],
  "candidate_ids": [],
  "unresolved_ids": [],
  "conflict_ids": [],
  "validation": {
    "commands": [],
    "results": [],
    "tests_run": false
  },
  "promotion_performed": false
}
```

The manifest is the batch index, not a substitute for underlying records or the human-readable report.

## 8. Identity and immutability

IDs must be unique within their record type and stable across edits. If a source correction changes the meaning of a candidate, create a new candidate ID and link the history in the report or a dedicated supersession record. Do not silently mutate historical provenance. Avoid deriving IDs from mutable titles or paraphrases.

## 9. Validation minimums

A validator must reject:
- malformed JSON or missing required fields;
- duplicate IDs;
- unknown lifecycle states;
- Transcriber-authored APPROVED, REJECTED, or SUPERSEDED states;
- candidate records with no provenance;
- dangling candidate/source/provenance references;
- empty or parser-invalid CBit;
- manifests whose listed IDs do not exist;
- any candidate write into the approved store.

A validator should also flag:
- missing source dates or locators;
- duplicate or near-duplicate propositions;
- multiple candidates with apparently incompatible scope;
- provenance links marked normalized without a normalization note.

Structural validation must never label a proposition factually true.
