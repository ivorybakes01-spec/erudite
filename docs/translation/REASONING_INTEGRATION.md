# Reasoning Integration Contract

**Status:** Translator-side integration contract; aligned to the current `reasoning/inference-safety-audit` branch snapshot inspected on 2026-12-26.
**Scope:** ELR-to-Reasoning boundary and CBit formatting.
**Authority:** When this document conflicts with newer Reasoning-side implementation or decisions, the Reasoning side takes precedence. This document must then be updated.

## 1. Current Reasoning-side semantic model

The current Reasoning branch defines these distinct structures:

- `Concept`: a persistent referent identity. Its existence in the registry is not evidence that the referent exists in the world.
- `Proposition`: canonical statement content, with a predicate, named arguments, polarity, scope, quantification, optional context, and optional structured data. It is independent of evidence and knowledge status.
- `Event`: a particular event frame with an action and named roles. Creating an Event does not assert that the event occurred.
- `CBit`: a validated three-to-eight-component view over one canonical Proposition. It is not a second proposition or a separate persistent event object.
- `Evidence`, `Derivation`, `PropositionAssessment`, and `KnowledgeStatus`: separate epistemic/provenance structures. They must not be fabricated by the translator from linguistic analysis alone.

The current `CBit` model requires exactly one `SUBJECT` and one `OBJECT`, unique argument roles, and at most one predicate-dependent argument role. Its named qualifier roles include `MODIFIER`, `FREQUENCY`, `PREVALENCE`, and `MODALITY`. The component view orders the core subject/predicate/object followed by supported optional components.

The current `SemanticCore.create_cbit()` convenience method accepts a predicate-dependent fourth component, modifier, frequency, and prevalence. It does not currently expose a modality parameter, even though the `CBit` view has a modality component. The translator must not assume that every model-level component is constructible through every convenience API. Treat this as an integration gap to resolve with the Reasoning owner, not as permission to bypass validation or mutate Reasoning code from this branch.

## 2. Translator responsibilities

The Translator owns:

1. language-specific analysis and analyzer adapters;
2. parser-independent ELR construction;
3. preservation of source spans, alternative interpretations, grammatical features, predicate-specific roles, unresolved references, and provenance;
4. a formatter that reports which ELR structures can and cannot be represented by the current Reasoning contracts.

The Translator does not own:

- world-knowledge truth decisions;
- evidence aggregation or independence assessment;
- inference, derivation creation, or proof validation;
- proposition assessment or knowledge-status transitions;
- approval, contradiction adjudication, or promotion.

The source sentence is evidence of what linguistic content was supplied. It is not, by itself, evidence that the described proposition is true in the world. Parsing a sentence must not automatically create supporting `Evidence`, a `Derivation`, or a non-`UNKNOWN` `KnowledgeStatus`.

## 3. ELR-to-Reasoning mapping rules

### 3.1 Concepts and mentions

- Preserve each mention and its source span in ELR.
- Reuse a Reasoning `ConceptId` only when the linguistic analysis actually resolves the mentions to the same referent under the ELR coreference contract.
- An unresolved pronoun remains unresolved. Do not select a nearby concept.
- Unknown lexical items may be represented in ELR without inventing a definition or asserting world existence.
- A temporary analyzer-assigned identifier is provenance/analysis identity, not automatically a persistent Reasoning `ConceptId`.

### 3.2 Predicates and arguments

- Preserve predicate surface form, normalized lemma, analyzer lexical identity, and each argument's predicate-specific role separately.
- Analyzer positions such as `ARG1`, `ARG2`, and `ARG3` are not universal semantic roles.
- Only apply a semantic-role mapping when it is justified for that predicate and construction.
- Do not force an argument into the fourth CBit component merely because it is the next available slot.
- If a proposition needs more than one predicate-dependent role, cannot supply exactly one subject/object, or otherwise violates the current CBit validator, preserve it in ELR and report it as unformatted/needs review. Do not silently drop arguments or create a malformed CBit.
- Do not silently project a richer proposition into a triple. Any explicitly supported reduced view must be identified as lossy and retain a trace to the full ELR structure.

### 3.3 Events and embedded clauses

- ELR clauses and predicates are linguistic structures; they are not automatically Reasoning `Event` records.
- A Reasoning `Event` may represent a particular event frame, but its creation does not assert occurrence.
- Embedded clauses, propositions, and event-valued arguments must retain their explicit references and relationships in ELR.
- The Translator formatter may emit one validated `CBitInput` draft per explicitly represented event frame and a separate typed relationship record for supported directed links (`CONDITION_RESULT`, `CAUSES`, `BEFORE`, and `EMBEDDED_EVENT_ARGUMENT`). These relationship records are linguistic handoff data, not Reasoning `Event` or `Proposition` objects and not proof that an event occurred. Each formatted CBit draft remains paired with its source ELR predicate ID, and each formatted relationship retains its complete source ELR record, including evidence and provenance.
- A multi-event interpretation is complete only when every event frame formats and every relationship is supported and connects two distinct event predicates. Unsupported scope links, unresolved endpoints, or unrepresented event-valued arguments keep the interpretation at `NEEDS_REVIEW`; no partial CBit list is returned.
- Do not invent an event occurrence proposition, evidence record, or causal relation to make a clause fit the Reasoning model.
- Temporal relations remain distinct from causal relations. Sentence order or event order alone never creates causation.

### 3.4 Grammatical operators and qualifiers

- Preserve tense, aspect, polarity, modality, quantification, scope, and other grammatical features in ELR with their ownership and status.
- The current formatter has one narrowly defined omission policy for ordinary ERG event-variable defaults: `SF=prop` and `MOOD=indicative`. Neither has a matching field in the current `CBitInput`, so neither is copied into the draft. They remain unchanged in ELR and receive `PRESERVED_IN_ELR` accounting entries. This is an explicit, inspectable policy for ordinary declarative/indicative defaults, not permission to discard arbitrary grammatical features.
- Other sentence-force values (including `ques` and `comm`), non-default mood (including `subjunctive`), unknown values, and unrecognized features remain review conditions. They must not be collapsed into the same declarative CBit draft.
- Grounded top-handle and quantifier RSTR/BODY qeq records may be retained as explicitly marked underspecified MRS handle constraints. Quantifier-variable bindings identify analyzer-linked predications but do not resolve a complete scope tree or assign quantifier meaning. The formatter may tolerate only these exact, endpoint-validated structural records while leaving them `PRESERVED_IN_ELR`.
- Negation and modality scope links remain typed ELR relationships and are not converted into positive declarative CBit drafts. The current formatter rejects them until Reasoning provides a matching semantic input contract.
- Direct interrogative force is preserved as interrogative structure; it is never formatted as an ordinary assertion.
- Map a feature to a Reasoning field/component only when the target contract has a semantically matching field and the mapping is unambiguous.
- Do not convert a grammatical feature into a truth judgment.
- The current Reasoning CBit model has named qualifier roles, but the convenience constructor does not expose every model-level qualifier. Unsupported mappings remain explicit formatter limitations.

### 3.5 Alternatives and uncertainty

- Keep mutually exclusive analyzer interpretations separate.
- Parser ranking is not certainty, and extraction certainty is not truth.
- A preferred parse must not be registered as the only real-world interpretation merely because the analyzer ranked it first.
- If the available Reasoning interface cannot represent alternatives, preserve them in ELR and return a formatting report rather than choosing one silently.

### 3.6 Formatting accounting

Each `InterpretationFormatting` result includes an `accounting` collection. Each entry identifies a known ELR record by its source path and, when available, stable object ID. Its disposition is one of:

- `FORMATTED`: represented in a `CBitInput` draft, including source mentions and entity anchors used by that draft.
- `REPRESENTED_AS_RELATIONSHIP`: represented by a separately retained, explicitly validated linguistic relationship.
- `PRESERVED_IN_ELR`: retained in ELR but not represented by the current formatted handoff.
- `UNRESOLVED`: a required identity, role, endpoint, or structural value could not be resolved or validated.
- `UNSUPPORTED`: the current formatter does not support the identified content.

Entries include the relevant formatting issue codes where the formatter can attach them to a source record. A parent event may be marked unsupported while otherwise-valid child records remain preserved in ELR; the report must not imply that those child records were individually malformed.

The initial inventory covers the known interpretation, clause, predicate, argument, feature, entity-mention, relationship, fragment, and ellipsis record families. It does not claim to interpret arbitrary namespaced analyzer extensions or unknown future schema fields. Those remain preserved in ELR and outside the current accounting vocabulary. The accounting report is diagnostic metadata only: it does not alter ELR, select interpretations, create Reasoning objects, or change epistemic state.

### 3.8 Multi-clause formatting

The interpretation formatter now supports multiple flat ELR clauses when every clause contains at least one explicitly classified event frame and each frame can be formatted independently. It emits one CBitInput draft per event frame without merging clause contents. The result's `event_predicate_ids` and `event_clause_ids` are positionally aligned with `cbit_inputs`, preserving the source clause for every draft.

Explicit directed relationships may connect event predicates across clauses when their type is one of the currently supported event relationship types (`CONDITION_RESULT`, `CAUSES`, `BEFORE`, or `EMBEDDED_EVENT_ARGUMENT`). Each formatted relationship retains its complete source ELR record and both endpoint clause IDs. Relationship direction and endpoint identity must be explicit; clause order, sentence order, or proximity never creates a connection.

This is intentionally not full clause semantics. Clause-to-clause endpoint relationships, relationship groups, clauses without a supported event frame, unsupported clause-level features, interrogatives, ellipsis, and unresolved event frames remain review conditions. Relationship groups are not flattened into pairwise links. If any required frame or relationship cannot be represented, the interpretation returns no partial CBit list. ELR remains unchanged and authoritative.

### 3.7 Document-level formatting report

The public `format_document()` entry point formats each sentence independently and returns a `DocumentFormatting` report. It does not merge sentence interpretations, infer discourse links, or resolve cross-sentence references.

The report carries two independent aggregate outcomes:

- `analysis_status`: `COMPLETE`, `PARTIAL`, `FAILED`, or `UNKNOWN`, derived from sentence analysis statuses.
- `formatting_status`: `COMPLETE`, `PARTIAL`, or `UNREPRESENTABLE`, derived from sentence formatting outcomes and document-level content not yet represented by the CBit handoff.

A sentence whose analysis failed remains marked `analysis_status=FAILED`; the lack of CBit output is reported separately as `formatting_status=UNREPRESENTABLE`. Conversely, a partial linguistic analysis may still be completely formatted if all ELR content supplied to the formatter is representable. These statuses must never be collapsed into one success/failure flag.

Paragraphs, document blocks, sentence records, and analyzer attempts receive document-level accounting entries. Explicit `document_relationships` remain available on the returned report and are marked `UNSUPPORTED` by formatting accounting until a cross-sentence handoff contract is implemented. Malformed relationship records are retained and reported as unresolved. This report is an aggregation and preservation boundary; it does not claim full multi-clause or cross-sentence formatting support.

## 4. Epistemic and authorization boundary

The current Reasoning implementation separates proposition structure, evidence assessment, and knowledge status. In particular:

- Creating a Concept, Proposition, CBit, or Event does not establish a fact.
- The translator must not create `Evidence` merely because it parsed a source sentence.
- The translator must not create derivations or claim a proof trace.
- The translator must not set `OBSERVED`, `LEARNED`, `INFERRED`, `PROVISIONAL`, `ESTABLISHED`, or `CONTRADICTED` as a side effect of translation.
- Current Reasoning-side authorization code enforces that only the user, acting with user authority, may establish or adjudicate a proposition as contradicted. Translator code must not attempt to bypass that boundary.

A later application layer may decide how a user's explicitly supplied statement is recorded as testimony or other evidence. That decision belongs outside the language adapter and formatter, and must retain the distinction between evidence that someone said something and evidence that the statement is true.

## 5. Current integration gaps

These are findings from comparing the current Reasoning branch with the Translator branch; they are not instructions to alter Reasoning from the Translator branch.

1. **No ELR-to-SemanticCore adapter:** the Translator branch now has an ELR-to-`CBitInput` formatter for a deliberately narrow, validated subset. It returns a draft payload only; it does not create Reasoning concepts, propositions, or events, and it does not create evidence or change epistemic state.
2. **CBit constructor coverage:** `CBit` exposes modality, while `SemanticCore.create_cbit()` currently lacks a modality parameter.
3. **CBitInput mismatch:** the current Reasoning `CBitInput` is a narrow application payload, not a general ELR serialization format. Its optional nested proposition shape is not a substitute for arbitrary ELR clause/relationship structure.
4. **Event mapping is unsettled:** a linguistic predicate frame should not be turned into an occurrence claim. A dedicated mapping contract is needed before creating Reasoning Event records from ELR.
5. **Source evidence handoff is unsettled:** translation provenance and world-claim evidence are different. The application boundary must explicitly decide whether/how a user's utterance is recorded as testimony; the translator itself must not do so.

Until these gaps are resolved, ELR is the authoritative loss-preserving output of translation. The current formatter may produce a validated `CBitInput` draft for supported cases, but it reports unsupported content and does not mutate epistemic state. The application layer must explicitly decide whether a user's utterance becomes testimony/evidence before any Reasoning workspace operation.

## 6. Verification requirements before integration

A future adapter must have tests showing that:

- translating a sentence creates no evidence, derivation, assessment, or knowledge-status promotion;
- concepts created for linguistic references are not treated as proof of real-world existence;
- an Event frame does not imply event occurrence;
- predicate-specific argument roles survive without universal ARG-position assumptions;
- unsupported or excess arguments remain recoverable from ELR;
- no lossy triple projection occurs silently;
- alternatives remain distinct;
- unresolved pronouns remain unresolved;
- aspect, modality, quantification, polarity, and scope are either faithfully mapped or explicitly reported as unsupported;
- no temporal ordering is converted into causation;
- invalid CBit shapes are rejected by the Reasoning contract rather than repaired by padding.

No Reasoning-side production behavior is changed by this document.
