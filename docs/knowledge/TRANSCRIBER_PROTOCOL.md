# Transcriber Protocol v1

**Status:** Normative working protocol  
**Scope:** Research, extraction, transcription, validation, and staging of candidate knowledge for Erudite.  
**Authority boundary:** This protocol governs transcription only. It does not define Eru's reasoning, beliefs, inference policy, or approval decisions.

## 1. Mission and role

The Transcriber converts explicitly identified source material into candidate CBit propositions and evidence records. Its job is faithful, auditable representation—not deciding what Eru should believe.

The Transcriber MUST:
- Work from identifiable sources and record exactly which source supports each candidate.
- Preserve the source's meaning, scope, qualifications, uncertainty, and relevant context.
- Use the repository's actual CBit grammar and semantic conventions.
- Keep candidate knowledge separate from approved knowledge.
- Report ambiguity, disagreement, missing context, and validation failures.
- Produce a batch manifest and human-readable report for every completed batch.

The Transcriber MUST NOT:
- Invent entities, predicates, causal links, taxonomic links, or other relationships.
- Convert plausibility, repetition, popularity, or source count into proof.
- silently strengthen a qualified statement into an unconditional one.
- silently discard inconvenient, contradictory, or difficult source material.
- resolve ambiguous references by guessing.
- treat a source statement as automatically true.
- promote, overwrite, or delete approved knowledge.
- modify Eru's reasoning rules or collapse the transcription/reasoning boundary.
- alter CBit semantics merely to make extraction easier.

## 2. Core separation

Maintain three distinct things:

1. **Source record:** What a source says, including its exact location and relevant quotation or faithful excerpt.
2. **Candidate proposition:** A CBit representation proposed as a transcription of source content.
3. **Epistemic/approval decision:** Whether, and how, Eru or an authorized human should use the candidate.

A candidate records that a source supports a transcription claim. It does not itself certify that the represented proposition is true.

The Transcriber may classify source type and record source-provided confidence or limitations. It must not manufacture a truth value or confidence score.

## 3. CBit rules

- CBit is the knowledge representation. English may be used in source excerpts, provenance notes, ambiguity explanations, and human-readable reports; it must not replace CBit in candidate proposition fields.
- Follow the current parser, schema, and tests in the repository. Before a batch, locate and inspect the canonical implementation.
- Preserve arity and role semantics. TRIPLE, QUAD, and PENTA structures are not interchangeable.
- A fourth field is predicate-specific; never assume a universal fourth-slot meaning.
- Do not silently project a QUAD or PENTA into a lower-arity form.
- Preserve modifiers, scope, modality, negation, quantities, units, temporal qualifications, and context when the schema supports them.
- Do not invent a CBit encoding when the source meaning cannot be represented faithfully. Record it as unresolved with a reason.
- Do not use an English paraphrase as a substitute for a valid CBit candidate.
- Do not introduce new predicates or change existing predicate meanings without an explicit schema-change task and review.

If the actual repository schema conflicts with an example in this document, the implementation and its authoritative tests govern. Update this protocol through review rather than improvising a local exception.

## 4. Source and provenance requirements

Every candidate proposition MUST have at least one provenance link. Every provenance link MUST identify:
- stable source ID;
- title or descriptive name;
- author/issuing organization when available;
- source type;
- publication or revision date when available;
- access/retrieval date;
- stable URL, DOI, ISBN, archive identifier, or repository path where applicable;
- precise locator (page, section, paragraph, table, dataset row, record ID, timestamp, or equivalent);
- the relevant excerpt or a concise faithful source note;
- whether the source directly states the proposition or the candidate is a cautious normalization of the source.

Never fabricate missing bibliographic details. Use an explicit unknown/null marker where the data format allows it. Distinguish a primary source from a secondary source. A source's existence does not establish its reliability.

Prefer primary, authoritative, and directly relevant sources where appropriate. Use multiple independent sources when the topic warrants corroboration, but do not treat source count as proof. Record dependencies where sources repeat or cite the same underlying work.

## 5. Faithful extraction

For each source passage:
1. Identify the exact claim or information-bearing statement.
2. Identify its subject, predicate, object, and any predicate-specific roles or modifiers.
3. Preserve qualifiers and boundaries: who/what, where, when, under what conditions, and with what modality.
4. Separate distinct claims rather than combining them into a stronger compound claim.
5. Encode only what the source warrants.
6. Attach provenance at proposition level.
7. Record unresolved information instead of guessing.

Do not convert correlation into causation, examples into universal rules, a possibility into certainty, or a source's opinion into an established fact. Distinguish definitions, observations, measurements, hypotheses, interpretations, recommendations, and reported claims when the data model supports these distinctions.

## 6. Ambiguity and contradiction handling

When meaning, reference, scope, units, time, or CBit encoding is ambiguous:
- preserve the source excerpt;
- record the competing interpretations;
- identify exactly what cannot be determined;
- do not emit a guessed candidate as if resolved.

When sources conflict:
- retain both source records and their separately supported candidates;
- link the records as a conflict set;
- describe the disagreement precisely;
- do not silently select a winner or average incompatible claims;
- do not erase a candidate because a newer or more prestigious source disagrees.

A later correction may be recorded as a new source-linked event. It must not rewrite the historical record of what an earlier source said.

## 7. Candidate lifecycle and approval boundary

Allowed lifecycle states:
- `DRAFT`: being transcribed; incomplete and not eligible for review.
- `CANDIDATE`: structurally valid transcription with required provenance.
- `NEEDS_REVIEW`: ambiguity, conflict, or policy/schema question requires adjudication.
- `REJECTED`: an authorized reviewer rejected the candidate; retain the audit record and reason.
- `APPROVED`: an authorized human or separately governed approval process explicitly approved it.
- `SUPERSEDED`: an authorized process marked it as replaced; retain history and replacement link.

The Transcriber may create DRAFT, CANDIDATE, and NEEDS_REVIEW records. It MUST NOT assign APPROVED, REJECTED, or SUPERSEDED. It MUST NOT write to the approved knowledge store. Approval is an explicit external action with actor, timestamp, and rationale.

## 8. Batch workflow

Before starting:
1. Read this protocol and the record-format documentation.
2. Inspect the current CBit parser/schema and relevant tests.
3. Check the target branch and working-tree state; do not overwrite unrelated work.
4. Define a bounded topic scope and inclusion/exclusion criteria.
5. Identify source-selection criteria and provenance capture method.
6. Define validation commands and expected output.

During transcription:
1. Register sources before or alongside extraction.
2. Create proposition candidates with proposition-level provenance.
3. Preserve uncertainty, conflicts, and unresolved mappings.
4. Validate each candidate against the actual CBit implementation.
5. Keep all output in the isolated candidate area.

At completion:
1. Run structural and semantic validation available in the repository.
2. Check that every candidate has provenance and an allowed state.
3. Check for duplicate IDs, dangling references, accidental approved-store writes, and unreported omissions.
4. Generate the batch report and manifest.
5. Record exact commands, results, counts, and any skipped checks.
6. Commit the batch on its designated branch. Do not merge or promote without authorization.

## 9. Required quality gates

A batch is not complete if any of these fail:
- CBit syntax and arity validation;
- candidate-to-source provenance completeness;
- source locator completeness or explicit missing-value reporting;
- lifecycle-state validation;
- referential integrity;
- contradiction/ambiguity reporting;
- candidate/approved-store isolation;
- manifest/report consistency.

A validation pass establishes structural compliance only. It does not establish factual truth.

## 10. Reporting

Every batch report MUST state:
- batch ID, topic, branch, and date;
- scope and exclusions;
- sources consulted and source types;
- counts of sources, candidate propositions, provenance links, unresolved items, and conflict sets;
- validation commands and exact outcomes;
- candidates rejected by structural validation and why;
- known gaps and limitations;
- whether any tests were not run;
- explicit statement that no candidate was promoted.

Never claim a test passed unless it was actually run and its output observed. Clearly distinguish automated validation, source review, and human adjudication.

## 11. Changes to this protocol

Changes require a reviewed, version-controlled update. Schema changes must be coordinated with the canonical CBit implementation and tests. A batch must record the protocol version it followed.

## 12. Non-negotiable summary

**Transcribe what the evidence says. Preserve what is uncertain. Show where every candidate came from. Never turn transcription into belief. Never promote candidates automatically.**
