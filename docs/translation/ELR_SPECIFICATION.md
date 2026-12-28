# Eru Linguistic Representation (ELR) Specification

**Status:** Draft — Phase 0 design contract  
**Scope:** English-to-CBit translation architecture; parser-independent intermediate representation  
**Branch:** `architecture/reorganize-translation`

This document records the current ELR design decisions. It is a contract for the next implementation phase, not a claim that every field or enum has already been finalized. Items marked **Open** must be resolved before the relevant implementation depends on them.

## 1. Purpose and boundaries

ELR is Eru's parser-independent representation of linguistic analysis. It preserves what an analyzer extracts from language so that a separate formatter can convert supported structures into the existing CBit architecture.

The pipeline is:

```text
Input text
  -> sentence segmentation
  -> language-specific analyzer
  -> analyzer-output adapter
  -> ELR
  -> CBit formatter
  -> existing CBits and typed connections
```

Responsibilities are deliberately separated:

- **Analyzer:** identifies linguistic structure and possible analyses.
- **Adapter:** converts analyzer-specific output into ELR.
- **ELR:** stores linguistic structure, alternatives, uncertainty, source evidence, and provenance. It does not reason about truth.
- **CBit formatter:** formats supported ELR structures into the existing CBit system. It does not decide what is true or invent missing meaning.
- **Reasoning system:** operates on Eru's knowledge structures after translation. It is outside ELR.

ELR must not change the CBit schema to accommodate parser output. If the formatter cannot represent some ELR information, it must preserve the ELR and report the limitation rather than silently discard information.

**Architecture boundary:** ELR is the stable intermediate contract between language analysis and CBit formatting. It must preserve enough normalized linguistic structure that the formatter can convert supported content into the existing CBits quickly and deterministically. Changes to the downstream reasoning system must not require redesigning the analyzer adapters or ELR; only the CBit formatter or its explicitly versioned interface may need coordinated changes. The translator does not depend on reasoning-system internals and does not perform reasoning.

A linguistic representation is not an assertion that a described entity, event, or property exists.

## 2. Core design decisions

The following decisions were established during Phase 0:

1. An input document contains sentence-level ELRs: one ELR sentence record per segmented sentence.
2. A sentence may contain multiple alternative interpretations. Alternatives remain separate; a parser preference does not make one interpretation certain.
3. Original input text and source spans are preserved so extracted structures can be traced back to the source.
4. Unknown words are preserved as lexical items. Their meanings must not be invented.
5. Reliably extracted grammatical information is retained even if the current CBit formatter cannot encode it.
6. Feature states distinguish at least **known**, **unknown**, **not expressed**, and **not applicable**. These states are not interchangeable.
7. Raw analyzer output may be retained separately for diagnostics and traceability. ELR itself must not depend on parser-specific structures or terminology.
8. Predicates and their arguments belong to their respective clauses. Stable IDs support references across clauses.
9. Clauses are stored as a flat collection within an interpretation and connected by explicit relationships, rather than requiring nested clause objects.
10. Entity mentions can share a reference when coreference is resolved. Unresolved references remain explicitly unresolved.
11. Predicates preserve their surface form and normalized lemma separately. Analyzer lexical identity may also be retained as provenance.
12. Argument roles are predicate-specific. Analyzer argument positions must not be treated as universal semantic roles.
13. Relationships are typed, directed, and evidence-backed. Temporal order does not by itself imply causation.
14. Grammatical features use an extensible typed collection and attach to the structure they describe.
15. Parser preference, extraction certainty, and resolution status are separate properties. None of them establishes truth.
16. JSON is the official ELR serialization format.
17. Source spans use zero-based Unicode code-point offsets with an exclusive end offset. The coordinate system is declared explicitly so offsets cannot be misinterpreted.
18. ELR schema versions use semantic versioning: major for breaking changes, minor for backward-compatible additions, and patch for clarifications or fixes that do not change the structure.
19. Readers must not silently reinterpret unsupported schema versions. Unsupported major versions produce an explicit incompatibility result; compatible minor and patch versions may be read according to declared feature support, and unknown optional fields should be preserved when possible.
20. Readers and writers preserve unknown fields when round-tripping a document, without treating those fields as understood or usable data.
21. Grammatical feature vocabularies use standardized core names with extensible namespaced extensions; every feature declares a value type, and unknown feature names are preserved without being interpreted.
22. Relationship vocabularies use standardized core types with extensible namespaced types; relationships remain directed with explicit endpoints, and unknown types are preserved without being interpreted.
23. Relationship endpoints may reference any supported ELR object type. Each relationship type defines which endpoint types are valid; endpoints are not restricted to clauses.
24. Relationships declare directionality as `DIRECTED` or `UNDIRECTED`. Undirected relationships still store two explicit endpoints, but endpoint order carries no semantic direction.
25. Multi-part linguistic relationships are represented by relationship groups with stable IDs and multiple member references. Pairwise relationships remain available for genuinely separate relations.
26. Resolved coreference is represented canonically by shared entity reference IDs across mentions. Unresolved mentions remain explicitly unresolved; separate identity relationships are not required merely to express shared reference.
27. Entity reference IDs may be document-level so a later component can represent references across sentence boundaries. The translator must not resolve pronouns by contextual reasoning or assign them to earlier entities. Pronoun mentions and their unresolved reference slots remain distinct unless the linguistic analyzer supplies a direct, explicit resolution as part of its linguistic analysis; contextual identity decisions belong to the reasoning system. Any resolved references must remain interpretation-consistent: mutually exclusive alternatives must not be accidentally merged through shared IDs.
28. Predicates support multiword constructions: preserve a normalized lexical head, all surface components and their source spans (including discontinuous spans), and a construction identity linking the components.
29. Ellipsis is represented explicitly as omitted linguistic material, not silently completed as though it appeared in the source. Where an elided element is linked to a parallel or licensing construction, preserve that link as linguistic evidence; do not invent a recovery when the analysis does not support one.
30. ELR supports non-clausal fragments alongside clauses. Fragments preserve their analyzed linguistic content without being forced into complete clauses or having missing subjects, predicates, or other material invented.
31. ELR explicitly preserves interrogative constructions and their type, distinguishing yes/no questions, WH questions, embedded questions, and other analyzer-supported question forms. Question structure must not be converted into an ordinary assertion.
32. The translator preserves sentence-level structures and document-level connections without contextually resolving pronouns. Pronouns remain explicit mentions with unresolved reference slots unless the analyzer directly supplies a linguistic resolution. Contextual pronoun resolution and evaluation of competing referents belong to the reasoning system. The formatter must preserve unresolved pronouns in CBit-compatible form where possible and report any representational limitation rather than inventing an identity or silently dropping the mention.
33. Linguistic analysis status and CBit formatting status are separate dimensions. Analysis records whether the analyzer/adapter produced a complete, partial, or failed linguistic analysis. Formatting records whether the ELR content was fully represented in CBits, only partly represented, or could not be represented faithfully. A formatting limitation must not be reported as an analysis failure, and a successful analysis does not guarantee that every ELR structure is representable in CBits. Input that is linguistically unfinished remains explicitly unfinished; the translator must not complete it or invent omitted content.
34. Cross-sentence linguistic connections are represented at document scope using the same typed relationship and relationship-group mechanisms used within sentence interpretations. Preserve sentence records independently; document-level relationships may connect supported objects across sentences when the analyzer supplies linguistic evidence for the connection. Do not create a separate cross-sentence relationship system, resolve pronouns contextually, or infer causation from sentence order or temporal sequence. The exact serialized fields for document-level relationships remain part of JSON schema work.
35. Every supported language is analyzed by a language-specific analyzer and adapter, but all adapters produce the same parser-independent ELR contract. Language-specific grammar and parser details remain inside the analyzer/adapter boundary; they must not create incompatible language-specific ELR formats or leak parser-specific structures into core ELR. The shared CBit formatter consumes ELR regardless of source language and formats only what the existing CBit architecture can faithfully represent. Language-specific distinctions that cannot be normalized without loss must be preserved as typed, namespaced ELR features or structures, not silently discarded or forced into an inaccurate common category. Translation remains linguistic analysis and formatting only; it does not perform reasoning or truth evaluation.
36. A language may have multiple supported analyzers. Each analyzer has its own isolated adapter, and every adapter for that language must produce the same parser-independent ELR contract. Analyzer identity, version, configuration, and provenance may be recorded so outputs can be traced and compared. The existence of multiple analyzers does not authorize the translator to merge incompatible analyses, treat analyzer agreement as truth, or silently choose one interpretation as certain. Alternative analyses and their provenance must remain distinguishable where they differ; any selection or comparison policy must be explicit and must not alter the shared ELR contract or CBit architecture.
37. When multiple analyzers produce different interpretations of the same input, preserve each materially distinct analysis as a separate ELR interpretation or explicitly provenance-linked analysis alternative. Record which analyzer and configuration produced each alternative. Do not merge incompatible structures, silently discard disagreement, or automatically select an interpretation solely because an analyzer ranks it higher. If analyzers produce equivalent structures, their provenance may be associated with the same normalized interpretation without duplicating its linguistic content, provided the distinct sources remain traceable. Analyzer agreement or disagreement is evidence about the analyses, not a truth determination.
38. If a configured analyzer fails, the translator may try another configured analyzer for the same language. Each attempt and its outcome must be traceable through analyzer provenance and diagnostics. A successful fallback is treated like any other analyzer result and must not be presented as though it came from the failed primary analyzer. If all configured analyzers fail to produce usable linguistic analysis, preserve the original input and report analysis status `FAILED`; do not fabricate an interpretation or infer missing structure merely to make translation succeed. Fallback order and retry policy are configuration/runtime policies, not changes to the ELR contract.

39. Translation is **document-aware but not context-resolving**. A language analyzer may receive broader document context when that context helps it identify candidate linguistic structures, including structurally ambiguous readings. The adapter must preserve materially distinct candidate interpretations and record the analyzer/context provenance available for them. The translator must not rank, select, eliminate, or rewrite alternatives merely because one reading seems more plausible in light of another sentence. Cross-sentence evidence may be evaluated by the reasoning system, which may assess competing interpretations without changing the source linguistic analyses. Sentence records remain independently identifiable; context does not merge their structures. This rule applies to attachment and other structural ambiguities as well as reference ambiguity.

40. Analyzer provenance records the context scope supplied to each analyzer attempt. It distinguishes sentence-only input from document-context input and, when document context is supplied, records the IDs of the other sentence records made available to that analyzer. This is provenance about available input, not a claim that the analyzer relied on every supplied sentence or resolved an ambiguity correctly. It does not authorize the translator to select or discard interpretations. The record belongs to the analyzer attempt, so different analyzers or attempts may have different context scopes.

41. A document preserves paragraph structure separately from sentence records. Paragraphs are ordered document-level groups with stable IDs, source spans, and ordered references to their member sentence IDs. Sentence records remain top-level and independently identifiable; paragraphs do not contain or duplicate sentence ELRs. Each sentence belongs to exactly one paragraph, and paragraph membership preserves source order. If the input has no detectable paragraph breaks, represent it as one paragraph. Paragraph boundaries are organizational metadata and do not imply semantic, causal, or discourse relationships.
42. A document may preserve its source organization through an ordered, hierarchical `document_blocks[]` collection. Blocks have stable IDs, types, parent references, sibling order, and source spans. Blocks reference existing paragraph records rather than duplicating paragraph or sentence content. A `PARAGRAPH` block references exactly one paragraph record; structural containers such as `LIST` and `DIALOGUE` contain typed child blocks, with `LIST_ITEM` and `DIALOGUE_TURN` respectively able to contain child `PARAGRAPH` blocks. All nesting uses the same parent-reference mechanism. The hierarchy preserves document organization only; it does not imply semantic, causal, temporal, or discourse relationships. New and unknown block types remain preservable without interpretation by unsupported implementations. Existing paragraph and sentence records remain canonical.

43. An analyzer's explicit top-level qeq handle constraint may be normalized into a parser-independent ELR relationship only when its low handle maps unambiguously to exactly one predicate label. The relationship type is namespaced `ELR_LINGUISTIC:SCOPE_QEQ`, directed from the containing clause to that predicate, and retains the original high/low handles plus the marker `HANDLE_SCOPE_CONSTRAINT_ONLY`. This records the analyzer's handle-scope constraint only; it does not assert quantifier meaning, predicate scope interpretation, truth, or semantic dependency. Constraints whose endpoints cannot be grounded unambiguously remain solely in the namespaced raw analyzer extension.


## 3. Top-level structure

The conceptual structure is:

```text
ELR_DOCUMENT
  document_id
  source
    original_text
    language
  paragraphs[]
    paragraph_id
    source_span
    sentence_ids[]
  document_blocks[]
    block_id
    block_type
    parent_block_id
    order
    source_span
    paragraph_id  # required for PARAGRAPH blocks
  sentences[]
    sentence_id
    source_span
    interpretations[]
      interpretation_id
      clauses[]
        clause_id
        source_span
        predicates[]
        arguments[]
        features[]
        interrogative_structure
      entity_mentions[]
      relationships[]
      fragments[]
        fragment_id
        source_span
        predicates[]
        arguments[]
        entity_mentions[]
        features[]
        relationships[]
        analysis_status
      features[]
      analysis_status
      parser_preference
  document_relationships[]
  analyzer_metadata
    analyzer_attempts[]
      input_context
        scope
        available_sentence_ids
  raw_analysis_reference
```

This is a conceptual hierarchy, not a finalized serialization schema. **Decision:** JSON is the chosen serialized/wire format for ELR documents. Exact field names and required/optional field definitions remain open.

### 3.1 Document

The document groups the complete supplied input, its paragraph structure, and its sentence records. It is organizational; it does not perform reasoning.

Required concepts:

- Stable document identifier.
- Original input text.
- Language identifier, when known.
- Ordered paragraph records that group sentence IDs without containing or duplicating sentence ELRs.
- When document-block structure is represented, an ordered `document_blocks[]` hierarchy that references canonical paragraph records without duplicating their content.
- Ordered sentence records.
- Document-level relationships connecting supported objects across sentences when supplied by linguistic analysis, using the same relationship types, directionality rules, evidence requirements, and relationship-group mechanism as sentence-level relationships.
- Analyzer and adapter provenance sufficient to identify how the analysis was produced.
- For each analyzer attempt, the input context scope (`SENTENCE_ONLY` or `DOCUMENT`) and, when document context was supplied, the IDs of other sentence records made available to that attempt. This records availability, not which context the analyzer actually relied on.

### 3.1.1 Paragraphs

Paragraphs are document-level organizational groups. Each paragraph has a stable ID, a source span into the original input, and an ordered list of the sentence IDs it contains. Paragraph records are ordered by their position in the source.

Sentence records remain in the document's top-level `sentences[]` collection. A paragraph references those records; it does not nest, copy, or own a second version of a sentence ELR. Every sentence belongs to exactly one paragraph, and the order of sentence IDs within each paragraph must agree with source order. Across paragraphs, the combined sentence order must agree with the document's top-level sentence order.

If the supplied input contains no detectable paragraph breaks, represent it as one paragraph containing all sentence records. Empty input may have no paragraph records. Paragraph spans cover the paragraph's source content; paragraph-separating whitespace remains preserved in the original source text and need not be assigned to either neighboring paragraph.

Paragraph boundaries do not, by themselves, establish semantic, causal, temporal, coreference, or other discourse relationships. Such relationships must still be represented explicitly and supported by linguistic analysis. Paragraph grouping must not cause interpretations to be merged or ambiguities to be resolved.

The initial paragraph model groups sentence records only. Other document block types, such as headings, list items, or table cells, are not silently forced into this model; their representation can be specified separately if required.

### 3.1.2 Document blocks

**Decision 42:** A document may preserve its source organization through an ordered, hierarchical `document_blocks[]` collection. Paragraph records and sentence records remain canonical; document blocks organize and reference them without copying their linguistic content.

Each block has:

- `block_id`: stable identifier unique within the document.
- `block_type`: a type name. Core initial types are `PARAGRAPH`, `HEADING`, `LIST`, `LIST_ITEM`, `DIALOGUE`, and `DIALOGUE_TURN`. The vocabulary is extensible; unknown types must be preserved without being treated as understood.
- `parent_block_id`: the parent block's ID, or `null` for a top-level block.
- `order`: a non-negative integer giving the block's position among its siblings.
- `source_span`: the block's source span, using the document's declared coordinate system.
- `paragraph_id`: required for a `PARAGRAPH` block and referencing exactly one existing paragraph record; omitted for other block types unless a future extension explicitly defines it.

All nesting uses `parent_block_id`. A list contains list-item blocks; a list item may contain paragraph blocks and nested lists. A dialogue contains dialogue-turn blocks; a dialogue turn may contain paragraph blocks. A top-level paragraph is represented by a top-level paragraph block. A paragraph block references the existing paragraph record; it does not duplicate its sentence IDs or sentence ELRs. Every paragraph represented in the block hierarchy is referenced by exactly one paragraph block. Each block has one parent at most, sibling order values are unique, parent references must resolve, and parent cycles are prohibited. Detailed containment validation is performed by the structural validator; unsupported child/type combinations must be reported rather than silently reinterpreted.

Headings and other standalone blocks preserve their source span and type. Their linguistic content, when analyzed, remains in the existing sentence/paragraph structures; block records do not create substitute ELRs. The document-block hierarchy is organizational only. Nesting, adjacency, and order do not establish semantic, causal, temporal, coreference, or discourse relationships.

For migration compatibility, documents using an earlier schema version may omit `document_blocks`. When the feature is present, it must follow this contract. The exact set of supported block types may grow without changing the paragraph or sentence ELR contracts.

### 3.2 Sentence

Each sentence record corresponds to one segmented source sentence and contains one or more interpretations when available. Sentence records remain independently identifiable; document-level connections may link them without merging their sentence structures.

An analyzer may be given surrounding document context to produce candidate analyses, but contextual plausibility must not cause the translator or adapter to collapse competing readings into one. Preserve the alternatives and their available provenance so the reasoning system can evaluate them against document-level evidence. This is distinct from sentence segmentation: a complex sentence remains one sentence record, with its clauses and internal relationships represented inside each interpretation.

Cross-sentence connections belong to the containing document's `document_relationships[]`, not to a merged sentence or a special parallel structure. Such relationships reuse the established relationship vocabulary, directionality, evidence, and relationship-group rules. They are included only when supported by the linguistic analysis; the translator does not invent contextual links or resolve pronouns.

Required concepts:

- Stable sentence identifier.
- Source span into the original input.
- One or more interpretation records, or an explicit analysis status if no usable interpretation was produced.

### 3.3 Interpretation

An interpretation is one coherent analysis of a sentence. Alternative interpretations must not be merged into one structure in a way that makes mutually exclusive readings appear simultaneously asserted.

An interpretation contains:

- A flat collection of clauses.
- Individual lexical items, preserved separately from larger entity mentions, with source spans and available grammatical analysis. Their presence does not require the translator to assign a semantic unknown-status judgment or invent a meaning.
- Entity mentions and their reference links.
- Explicit relationships between relevant structures.
- Grammatical features attached at the appropriate scope.
- Analysis and resolution statuses.
- Optional parser preference/ranking information.

A preferred interpretation remains an interpretation, not a fact.

### 3.4 Clause

Clauses are flat members of an interpretation. Each clause has a stable ID and its own source span where available.

Predicates and arguments are associated with the clause in which the analyzer identifies them. Cross-clause connections are represented by explicit references and relationships, not by silently nesting one clause inside another.

A clause may also carry features that apply to the clause as a whole.

### 3.5 Non-clausal fragments

**Decision:** An interpretation may contain non-clausal fragments alongside its clause collection. A fragment is a linguistic unit that the analysis does not identify as a complete clause. It has a stable ID, source span where available, and an explicit analysis status. It may preserve any supported predicates, arguments, entity mentions, grammatical features, and relationships without requiring those elements to be wrapped in an invented complete clause.

Examples include standalone responses such as `Yes.`, exclamative phrases such as `What a beautiful day!`, prepositional or subordinate fragments such as `Because of the rain.`, and non-finite phrases such as `Running through the forest.` Their exact classification depends on the linguistic analysis; these examples do not prescribe one universal fragment subtype.

A fragment must not cause the translator to invent an unexpressed subject, predicate, or other missing material merely to satisfy the clause structure. If an analysis identifies omitted material, represent it under the ellipsis contract. If the structure cannot be analyzed further, preserve the fragment with an appropriate unresolved or incomplete status rather than discarding it.

The exact fragment subtype vocabulary and JSON fields remain part of detailed schema work.

### 3.6 Interrogative constructions

**Decision:** ELR explicitly preserves question structure rather than treating interrogative input as an ordinary declarative assertion. Where supported by the analysis, record the interrogative construction's type and the linguistic structure it applies to.

At minimum, distinguish:

- **YES_NO:** a polar question such as `Did Alice leave?`.
- **WH:** a question containing an interrogative element such as `Who opened the door?`. Preserve the interrogative element and its role or unresolved answer slot where the analysis provides that information.
- **EMBEDDED:** an interrogative clause embedded within another construction, such as `I wonder whether Bob arrived.`. Preserve that it is embedded; do not mistake the embedded question for the matrix clause's direct speech act.
- **OTHER:** another question construction identified by the analyzer, with its available structure preserved rather than forced into one of the categories above.

Direct-question force and embedded interrogative content must remain distinguishable. Question type, scope, and relevant interrogative elements should be represented as linguistic structure/features with source evidence. The presence of a question does not assert that its possible answer is true, and the formatter must not turn the question into a declarative proposition.

If the analyzer cannot determine a subtype, preserve the interrogative status with an unknown or unresolved subtype rather than guessing. Exact JSON fields and the complete question-construction vocabulary remain part of detailed schema work.

### 3.7 Predicate

A predicate record preserves, where available:

- Stable ELR-local predicate ID.
- Surface form as written in the source.
- Normalized lemma.
- Source span.
- Predicate-specific lexical identity from the analyzer, stored as provenance rather than as a required parser-independent identifier.
- Its arguments.
- Features that apply to the predicate.
- Extraction and resolution status.

Example:

```text
PREDICATE
  surface_form: "running"
  lemma: "run"
  source_span: span("running")
  analyzer_lexical_identity: "_run_v_1"  # optional provenance
```

Surface form and lemma must not overwrite one another.

**Decision:** A predicate may consist of multiple surface components rather than one contiguous token sequence. Preserve the normalized lexical head, each surface component, each component's source span, and a construction identity linking the components as one predicate construction. Components may be discontinuous in the source. Do not collapse the original component information into a fabricated contiguous span or lose particles that contribute to the construction's meaning.

For example, in `Alice looked up the answer`, the predicate construction includes the surface components `looked` and `up`; the normalized lexical head may be `look`. The construction identity links both components while retaining their individual source spans.

### 3.6 Argument

An argument links a predicate to a linguistic participant, entity mention, or other argument value identified by the analysis.

Preserve separately, when available:

- Stable argument ID.
- Referenced mention/entity or other argument value.
- Grammatical role.
- Semantic role.
- Original analyzer argument position.
- Predicate-specific role identity.
- Source evidence and span.
- Extraction and resolution status.

Argument positions such as ARG1, ARG2, or ARG3 are analyzer-level positions. They are not universal semantic roles. Role mappings must be justified for the particular predicate and construction; unknown roles remain unknown.

### 3.7 Entity mentions and references

A mention records an occurrence in the source text. Multiple mentions may point to a shared entity reference only when an explicit linguistic analysis supplies that resolution. Contextual reasoning about who a pronoun refers to is not a translator responsibility.

Preserve:

- Mention ID and source span.
- Surface text.
- Optional grammatical information.
- Shared reference ID when resolved.
- Resolution status and supporting evidence.

If a pronoun or other expression is not explicitly resolved by the linguistic analyzer, retain the mention and mark its reference unresolved. The translator must not resolve it through contextual reasoning, including proximity, grammatical compatibility, or plausibility. The reasoning system may later evaluate the unresolved reference using document context and its own evidence and uncertainty rules.

A shared reference is a linguistic coreference result, not proof that the entity exists in the world.

**Decision:** When a linguistic analysis explicitly resolves two or more mentions as referring to the same entity, they may share one entity reference ID. If a reference is not explicitly resolved by linguistic analysis, mentions retain their own records and an explicit unresolved status rather than sharing a guessed reference ID. In particular, the translator does not infer that a pronoun refers to a previous mention merely from context, proximity, grammatical compatibility, or plausibility.

**Decision:** Entity reference IDs may be scoped to the document so references can be represented across sentence boundaries. This scope does not authorize the translator to perform contextual coreference reasoning. Pronoun mentions remain independently represented with unresolved reference slots for the reasoning system to evaluate later. Any explicit linguistic resolutions must respect interpretation alternatives: mutually exclusive readings must not be merged by assigning them a shared reference that incorrectly makes their entities identical.

### 3.8 Relationships

Relationships connect clauses, predicates, mentions, or other explicitly supported targets. Each relationship is:

- Typed.
- Directed, with explicit source and target.
- Evidence-backed, with source span and/or analyzer evidence.
- Accompanied by an explicit resolution status.

Possible relationship types include causal, reason, temporal-before, temporal-after, condition, contrast, purpose, and coordination. This list is illustrative and extensible, not a finalized closed enum.

Do not collapse distinct linguistic relations into one another. In particular, temporal order alone must never create a causal relationship.

**Decision:** Relationship types use standardized core names (`CAUSE`, `REASON`, `BEFORE`, `AFTER`, `CONDITION`, `CONTRAST`, `PURPOSE`, and `COORDINATION`) while allowing distinguishable namespaced extensions. Every relationship remains directed and identifies explicit source and target endpoints. Unknown relationship types are preserved but not interpreted by unsupported implementations.

**Decision:** Relationship endpoints may reference any supported ELR object type, including clauses, predicates, arguments, and entity mentions. Endpoint validity is constrained by the relationship type's definition; allowing a broad set of endpoint object types does not mean every combination is valid. For example, a temporal relation may connect predicates, while a clause-level reason relation may connect clauses. Mention coreference may be represented by shared reference IDs or a dedicated relationship if its contract requires one.

**Decision:** Every relationship declares directionality as `DIRECTED` or `UNDIRECTED`. Both forms store two explicit endpoints. For `DIRECTED`, source and target have distinct semantic roles. For `UNDIRECTED`, the two endpoints are semantically unordered; their storage order must not be interpreted as direction. Relationship type definitions specify which directionality is valid.

**Decision:** Multi-part linguistic relationships are represented by relationship groups. A group has a stable ID and references multiple members, preserving that those members participate in one construction. The group carries the applicable relationship type, directionality where meaningful, and supporting evidence/provenance. Members may reference any supported ELR object type, subject to the relationship type's endpoint/member rules. Ordinary pairwise relationships remain available when the linguistic analysis identifies separate two-part relations; they must not be substituted for a group when doing so would lose the unity of one multi-part construction.

The exact serialized fields and membership constraints for relationship groups remain part of the detailed JSON schema work.

### 3.9 Ellipsis and omitted material

**Decision:** Linguistic material omitted by ellipsis is represented explicitly as omitted, rather than being silently inserted into the source representation. The ELR must preserve the distinction between material actually expressed in the input and material that an analysis identifies as elided.

When an elided element can be linked to a parallel or otherwise licensing construction, preserve that relationship and its supporting evidence. For example, in `Alice likes tea, and Bob coffee`, the second coordinated clause contains an elided predicate. Its ELR representation may link the omitted predicate slot to the corresponding predicate in the parallel clause, while still marking the predicate as elided and retaining the source evidence. This link records a linguistic recovery licensed by the construction; it does not make the omitted word part of the original text.

If the omitted material cannot be recovered reliably, preserve an incomplete/elided structure and its unresolved status. Do not guess the missing words, predicate, arguments, or meaning merely to make the representation complete. The exact JSON fields and validation rules for elided elements remain part of detailed schema work.

## 4. Grammatical features

Grammatical information is represented as an extensible collection of typed features rather than a permanently fixed set of fields.

A feature has, conceptually:

- Feature name/type.
- Value, when known.
- Status.
- Source evidence and optional source span.
- Scope/owner: the clause, predicate, argument, or mention to which it applies.
- Provenance.

Example:

```text
FEATURE
  name: ASPECT
  value: PROGRESSIVE
  status: KNOWN
  source: "is opening"
  owner: predicate_id
```

Feature ownership matters. Tense or aspect may be associated with a predicate or clause according to the analyzer's analysis; number may belong to a noun phrase or mention; modality belongs to the relevant predicate or clause. Do not place every feature at sentence level by default.

The feature system must be able to preserve information that the current CBit formatter does not support.

**Decision:** The feature vocabulary has standardized core names (for example, `TENSE`, `ASPECT`, `NUMBER`, and `MODALITY`) and permits extensions. Extension names must be distinguishable from core names, preferably through an explicit namespace or prefix. Every feature declares its value type so consumers can validate its shape without guessing. Unknown feature names and values are preserved, but are not interpreted or used by implementations that do not support them.

## 5. Statuses and uncertainty

At minimum, the model must distinguish these feature states:

- **KNOWN:** a value was identified.
- **UNKNOWN:** the feature may apply, but the analyzer could not determine its value.
- **NOT_EXPRESSED:** the feature is not expressed in the relevant linguistic structure.
- **NOT_APPLICABLE:** the feature does not apply to that structure.

Do not use a missing field as a substitute for one of these states when the distinction matters.

Three independent dimensions must remain separate:

1. **Parser preference:** relative preference or ranking among alternative interpretations, if supplied by the analyzer.
2. **Extraction certainty:** whether a particular element or value was identified, uncertain, or unavailable.
3. **Resolution status:** whether a reference, argument, or relationship was resolved.

The exact enums and whether extraction certainty should be categorical, numeric, or both are **Open**. Parser scores must retain their scale and source; scores from different analyzers must not be assumed comparable.

No confidence or status field is a truth value.

### 5.1 Analysis and formatting outcomes

**Decision:** Analysis and formatting outcomes are reported independently.

- **Analysis status** describes the linguistic analysis produced by the analyzer/adapter: `COMPLETE`, `PARTIAL`, or `FAILED`. A partial analysis preserves all structures and information that were reliably extracted, along with explicit gaps or unfinished portions. `FAILED` means no usable linguistic analysis was produced; it does not mean the input is meaningless.
- **Formatting status** describes the result of converting ELR into the existing CBit structures: `COMPLETE`, `PARTIAL`, or `UNREPRESENTABLE`. `PARTIAL` means some ELR content was formatted while other content could not be represented faithfully. `UNREPRESENTABLE` means no faithful CBit result can be produced for the relevant ELR content. A formatter limitation does not change the ELR analysis status.

A translation report must identify which dimension each status belongs to and list every omitted or unsupported element with its reason. It must not silently discard ELR information. `NEEDS_REVIEW` may be reported as a diagnostic where appropriate, but it must not replace or conflate the independent analysis and formatting outcomes.

An input that ends mid-construction or otherwise signals an unfinished linguistic unit is represented as unfinished (for example, an explicit `UNFINISHED` status on the relevant construction/fragment). The translator preserves what is present and does not invent the missing continuation. `UNFINISHED` describes the input structure; it is not itself an analysis failure or a claim that the input is invalid.

## 6. Unknown lexical items

Unknown words must remain in ELR with their exact surface form and source span. Preserve grammatical information when the analyzer can identify it, such as a possible part of speech or syntactic role.

An unknown lexical item does not invalidate the entire sentence. ELR must not fabricate a lemma, definition, entity identity, or semantic role to make the structure look complete.

**Open:** The exact lexical-status vocabulary and how temporary analyzer-assigned identifiers are represented need to be specified with the adapter contract.

## 7. Source spans and evidence

Every extracted element should retain a source span whenever the analyzer or adapter can provide one. Spans must refer to the original input, not to normalized or rewritten text.

**Decision:** Source spans use zero-based Unicode code-point offsets into the original input text, with an exclusive end offset. For example, in `The dax moved.`, `dax` has `start: 4` and `end: 7`. The span representation must declare this coordinate system explicitly. Offsets always refer to the original input; any normalized-text or token alignment must be represented separately rather than changing the meaning of source offsets.

Evidence may include source spans, source text, analyzer relation identifiers, or references to raw analyzer structures. Evidence supports traceability; it does not establish that a proposition is true.

## 8. Analyzer adapter and raw output

The analyzer is replaceable, and a language may have multiple supported analyzers. An analyzer may receive sentence-local input or broader document context, depending on its capabilities and configuration. Context-aware analysis may identify candidate readings that depend on surrounding sentences, but those readings remain linguistic candidates: the translator/adapter preserves materially distinct alternatives and their provenance rather than selecting the contextually most plausible one. The reasoning system owns evaluation of cross-sentence evidence and any preference or selection among interpretations; that evaluation must not rewrite the original ELR analyses. If a configured analyzer fails, the translator may attempt another configured analyzer for that language. Record each attempt and outcome in diagnostics/provenance; a fallback result must identify the analyzer that actually produced it. If no configured analyzer produces usable analysis, preserve the input and report analysis status `FAILED` rather than fabricating linguistic structure. Retry order and fallback policy are runtime/configuration concerns. Each analyzer must be isolated behind its own adapter, and all adapters for that language convert analyzer output into the same common ELR model. Analyzer identity, version, configuration, and provenance should be retained so an ELR result can be traced to its source. Different analyzers may produce different or competing analyses; the translator must preserve those differences and their provenance rather than merging incompatible readings or treating agreement as proof of truth. When outputs materially disagree, retain each distinct analysis separately and identify its analyzer and configuration. Do not automatically choose the highest-ranked output as the sole interpretation. Equivalent normalized analyses may share one interpretation record if all contributing analyzer provenance remains traceable; this avoids needless duplication without concealing analyzer agreement or disagreement. Any policy for selecting, comparing, or presenting analyzer outputs must be explicit and must not create analyzer-specific ELR variants. English, German, Japanese, and any future supported languages must not define incompatible ELR variants. Each adapter handles the linguistic analysis and parser-specific details of its own language, then maps supported findings into the shared parser-independent contract. The shared CBit formatter consumes that ELR without depending on which language or analyzer produced it.

A language-independent contract does not require pretending that all languages express grammar in identical ways. Language-specific distinctions must be retained in appropriate ELR structures or typed, namespaced features when they cannot be mapped losslessly to a core feature. An adapter must not silently discard such distinctions or force them into an inaccurate category. If a distinction cannot be represented by the current ELR contract, the adapter must preserve the available source/provenance and report the limitation for contract evolution.

The adapter may understand parser-specific concepts, but parser-specific types must not leak into the core ELR contract. Analyzer lexical IDs, raw handles, parser scores, and native relation labels belong in optional provenance fields or an external raw-analysis record.

Raw analyzer output may be retained for debugging and reproducibility, separately from normalized ELR. The ELR must remain usable without loading or interpreting that raw output.

**Open:** Raw-output storage format, retention policy, and whether it is embedded or referenced externally are implementation decisions.

## 9. Formatter contract

The CBit formatter consumes ELR, not raw parser output.

It must:

- Use only information supported by ELR.
- Respect the existing CBit architecture.
- Preserve explicit predicate-specific argument roles.
- Create typed connections only when supported by the linguistic structure.
- Never infer causation from temporal order.
- Never turn alternative interpretations into one combined reading.
- Report unsupported, ambiguous, or unrepresentable information.
- Never silently discard ELR information.

If a feature or structure cannot currently be represented in CBits, the formatter may return a partial result or a review status according to the established translation-report contract, but ELR remains intact.

The formatter does not evaluate truth, resolve beliefs, or decide whether represented entities/events exist.

## 10. Validation requirements

An ELR validator should check structural integrity, not factual truth.

Minimum validation responsibilities:

1. IDs are unique within their defined scope.
2. Every reference points to an existing target or carries an explicit unresolved status.
3. Every relationship has a valid type, direction, and endpoint references.
4. Relationship evidence is present where required by the relationship contract.
5. Feature values and statuses are structurally compatible.
6. A feature is attached to a valid owner and scope.
7. Source spans are valid under the declared coordinate system and remain within the original input.
8. Alternative interpretations remain separate.
9. Parser-specific data is confined to provenance/raw-analysis areas.
10. Unknown or unsupported information is not silently converted into a guessed value.

Validation must not reject a sentence merely because it contains unknown words, unresolved references, or features unsupported by the current formatter. Those conditions should be represented explicitly.

**Open:** Exact severity levels (error, warning, review-needed), partial-structure rules, and serialization schema validation need to be finalized.

## 11. Illustrative examples

These examples show intended meaning, not a final JSON schema.

### 11.1 Predicate-specific arguments

Input: "Asgore gave Frisk a flower."

```text
CLAUSE C1
  PREDICATE P1
    surface_form: "gave"
    lemma: "give"
    ARGUMENTS
      giver: mention("Asgore")
      recipient: mention("Frisk")
      theme: mention("a flower")
```

The semantic roles are specific to GIVE. The example does not establish a universal ARG1/ARG2/ARG3 mapping.

### 11.2 Multiple clauses and a reason relationship

Input: "Zor opened the door because the room was cold."

```text
CLAUSES
  C1: "Zor opened the door."
  C2: "the room was cold"

RELATIONSHIP
  type: REASON
  source: C2
  target: C1
  evidence: "because"
```

The clauses are stored flat. The explicit relationship connects them.

### 11.3 Ambiguous attachment

Input: "I saw the man with the telescope."

If the analyzer returns both readings, preserve them as separate interpretations:

- One interpretation attaches the telescope phrase to the seeing event.
- Another attaches the telescope phrase to the man.

Do not combine both readings into one interpretation or silently discard an analyzer-reported alternative. If the analyzer returns only one reading, ELR records the analysis it received; it must not claim to have discovered alternatives that were not supplied.

### 11.4 Unknown word

Input: "The dax is sitting."

Preserve "dax" as an unknown lexical item with its source span and any available grammatical analysis. Do not invent its meaning. Other parts of the sentence may still be represented.

### 11.5 Unsupported grammatical information

Input: "Zor is opening the door."

If progressive aspect is identified, retain it in ELR even if the current formatter cannot encode it. The formatter must report that limitation rather than erase the aspect from the intermediate representation.

### 11.6 Unfinished construction

Input: `Nora handed Eli the blue folder because...`

Preserve the clause `Nora handed Eli the blue folder` and the expressed `BECAUSE` construction. Mark the explanation/construction as `UNFINISHED` because the input ends before its complement or continuation is supplied. Do not invent a reason, add missing words, or attempt to complete the sentence. The unfinished status describes the linguistic input; it does not make the supplied clause invalid.

### 11.7 Cross-sentence relationships

Input: `The bell rang. The class began.`

Keep two independent sentence records. If the analyzer identifies an explicit linguistic connection between the ringing and the class beginning, represent that connection in the document's `document_relationships[]` using the existing typed relationship mechanism and its supporting evidence. Do not infer a causal relationship merely from the order of the sentences. If no linguistic connection is identified, preserve the two sentences without inventing one.

### 11.8 Unresolved pronouns across sentences

Input: "Zor picked up a box. He carried it outside."

Preserve both sentence structures independently. The mentions "He" and "it" remain explicit pronoun mentions with unresolved reference slots; the translator does not assign them to "Zor" or "a box" by contextual reasoning. Preserve document-level sentence connections and all grammatical information that may help downstream reasoning. The formatter should represent the pronouns in CBit-compatible form where possible, for example as distinct mentions in the second sentence, rather than replacing them with guessed entity identities. If the existing CBit architecture cannot faithfully represent an unresolved pronoun, report the limitation instead of inventing an identity or silently dropping it.

## 12. Serialization format

**Decision:** ELR documents will be serialized as JSON.

JSON is the interchange and storage format, not a reasoning model and not a constraint on the internal implementation language. Python implementations may use dataclasses or other typed internal objects, provided they serialize to and validate against the agreed JSON contract.

The eventual contract should define a JSON Schema (or equivalent machine-checkable schema) so required fields, types, enums, references, and structural constraints can be validated consistently. Every serialized ELR document must carry an explicit schema version.

**Draft artifact:** The first machine-readable schema draft is stored at [`elr.schema.json`](./elr.schema.json). It is the review draft for ELR 0.3.0, not yet a finalized contract. JSON Schema checks object shape and local types; cross-reference integrity, source-span bounds, interpretation consistency, and other cross-object rules require a separate ELR semantic validator.

**Decision:** Schema versions use semantic versioning (`MAJOR.MINOR.PATCH`): major versions indicate breaking structural or semantic contract changes; minor versions add backward-compatible capabilities; patch versions clarify or fix the schema without changing its structure or meaning.

**Decision:** Readers must not silently reinterpret an unsupported schema version. An unsupported major version produces an explicit incompatibility result rather than a guessed interpretation. Minor and patch versions may be read when the reader supports the features they use. Unknown optional fields should be preserved when possible; unknown required features or fields must produce an explicit unsupported-feature result rather than being ignored.

**Decision:** When a reader loads and then writes an ELR document, it should preserve unknown fields and their values without interpreting, modifying, or using them. If safe preservation is not possible, the operation must report that limitation rather than silently dropping the data. Preserving an unknown field does not imply that the implementation understands or supports its meaning.

**Still open:** exact JSON property names, detailed reader/writer compatibility rules, and whether the canonical schema will target a specific JSON Schema draft.

## 13. Open design questions

These items are intentionally not settled by the current decisions:

- Exact serialized schema and required/optional field definitions.
- Detailed rules and extension mechanisms for preserving language-specific grammatical distinctions in the shared ELR without introducing incompatible language-specific variants.
- Normalized-text and token alignment details beyond the canonical source offsets.
- Controlled vocabularies for clause types, relationship types, grammatical features, and statuses.
- Exact serialized fields and validation rules for multiword predicate components, construction identities, and discontinuous source spans.
- Exact fragment subtype vocabulary and JSON fields, and representation of constructions without a straightforward predicate.
- Exact JSON fields and full vocabulary for interrogative constructions, including interrogative scope and WH-element roles.
- Exact JSON fields and validation constraints for elided elements, including how omitted slots and licensing links are serialized.
- Exact JSON fields and validation constraints for document-level relationships, alongside preserving unresolved pronoun reference slots in CBit-compatible output.
- Exact mechanics for maintaining explicit linguistically resolved entity references across alternative interpretations, including how conflicting assignments are isolated.
- Explicit policy for comparing or presenting outputs from multiple analyzers for the same language, including how competing analyses remain separate.
- Exact normalization and equivalence criteria for determining when outputs from different analyzers can share one ELR interpretation while retaining separate provenance.
- Representation of parser scores and confidence across different analyzers.
- Fallback analyzer ordering, retry policy, and diagnostic representation for failed analyzer attempts.
- Raw analyzer output storage and retention.
- Detailed serialization of independent analysis and formatting outcome statuses, including diagnostic/report structure.
- How adapter-reported alternatives are represented when their structures overlap or share nodes.
- Exact JSON fields and validation constraints for relationship groups, including member cardinality and how group directionality is expressed.

These questions should be resolved explicitly before implementation relies on a particular choice.

## 14. Definition of done for the ELR contract

The contract is ready for implementation when:

- The top-level hierarchy and object ownership are unambiguous.
- Required fields and data types are specified.
- Status and relationship vocabularies are defined or have a clear extensibility mechanism.
- Reference and relationship integrity rules are testable.
- Source-span coordinates are unambiguous.
- Analyzer-specific data is isolated from core ELR.
- Examples cover simple clauses, multiple clauses, ambiguity, unknown lexical items without translator-assigned semantic judgments, unfinished input, unresolved pronouns across sentences, and unsupported grammatical features.
- Analysis outcomes and CBit formatting outcomes are independently represented and validated.
- The adapter and formatter interfaces can be implemented without changing CBits or importing parser-specific structures into the formatter.


## 15. Current Reasoning integration boundary

The current Reasoning-side semantic model and its constraints are documented separately in [REASONING_INTEGRATION.md](./REASONING_INTEGRATION.md). That integration contract takes precedence over older assumptions in this draft whenever the current Reasoning implementation differs. In particular, ELR remains the loss-preserving linguistic representation; CBit formatting must follow the current canonical Proposition/CBit model, and translation must not create evidence, derivations, or knowledge-status changes as a side effect.




### Decision 44 — Normalize explicitly grounded event relationships

The ACE/ERG adapter may normalize an event relationship only when the MRS explicitly supplies a recognized operator or an event-valued predicate argument and both endpoints resolve unambiguously to event predicates in the same interpretation.

The current reviewed operator mappings are:

- `_if_x_then`: `ARG2` is the condition and `ARG1` is the result; emit directed `ELR_LINGUISTIC:CONDITION_RESULT` from condition to result.
- `_because_x`: `ARG2` is the cause and `ARG1` is the effect; emit directed `ELR_LINGUISTIC:CAUSES` from cause to effect.
- `_before_*`: with `ARG1` as the matrix event and `ARG2` as the adjunct event, emit `ELR_LINGUISTIC:BEFORE` from matrix event to adjunct event.
- `_after_*`: with the same endpoint convention, emit `ELR_LINGUISTIC:BEFORE` from adjunct event to matrix event.

An event-valued handle argument may be represented as a directed `ELR_LINGUISTIC:EMBEDDED_EVENT_ARGUMENT` relationship. Its original analyzer argument position is retained as metadata; the adapter does not promote that position to a universal semantic role.

Event handles are resolved only through one unambiguous qeq target label (or one unique event variable / reviewed nominalization path). Missing, duplicate, or ambiguous endpoints produce an explicit relationship diagnostic and remain available in the raw MRS extension. The adapter must not infer causation from sentence order, infer temporal order from mention order, or create an event relationship merely because two events appear together.

These are linguistic-structure records only. They do not assert that either event occurred, create a Proposition or Event in Reasoning, add evidence, or change knowledge status. The current single-CBit formatter continues to return `NEEDS_REVIEW` when such multi-event relationships are present.

### Current adapter preservation guarantees

The ACE/ERG adapter stores native MRS scope handles, handle constraints, and predication labels/arguments in the namespaced `analyzer_extensions.ACE_ERG_MRS` field. Raw analyzer data remains available even when a narrowly reviewed subset is also normalized: grounded top-level and explicitly owned argument qeq constraints become limited scope links, quantifier-variable bindings are recorded without resolving scope, and explicitly encoded conditional, causal, temporal, and embedded-event structures become ELR relationships only when their endpoints resolve unambiguously. These normalized links do not replace or erase the native MRS representation. Pronoun mentions remain unresolved unless a separate resolution source is supplied. Semantic argument roles are emitted only for explicitly reviewed lexical-frame mappings; unreviewed analyzer argument positions remain namespaced analyzer data.


### Decision 45 — Declare analysis coverage separately from linguistic absence

An ELR interpretation may include an optional `analysis_coverage[]` inventory. Each record names a coverage dimension, a status (`AVAILABLE`, `PARTIAL`, or `NOT_PROVIDED`), and a reason. These records describe the capabilities and limitations of the analysis path that produced the interpretation; they do not describe whether a grammatical feature or relationship is present in the source text.

A missing coverage record must never be interpreted as proof that a dimension is absent, unsupported, or available. `NOT_PROVIDED` means the producing analysis path explicitly declares that it did not supply that dimension. `PARTIAL` means only a documented subset is supplied. Raw analyzer material may remain preserved in namespaced extensions even when normalized coverage is partial.

The formatter's accounting report must inventory these declarations and distinguish them from extracted ELR records. This allows Eru to report both what the analyzer found and what its current analysis path could not provide without inventing negative linguistic facts.


### Decision 46 — Preserve underspecified operator and quantifier structure

The ACE/ERG adapter preserves grounded MRS qeq constraints beyond the top handle when the high handle is owned by an explicit scopal argument and the low handle identifies exactly one predicate label. The normalized relationship retains the source predicate (or clause top), source argument position, high/low handles, operator classification, and an explicit statement that the relationship is only an underspecified handle constraint.

Quantifier predications with explicit ARG0, RSTR, and BODY arguments also produce `quantifier_bindings[]` records. These identify the quantifier predication, its bound MRS variable, and every non-quantifier predication sharing that variable. This is an analyzer-grounded variable binding, not an interpretation of the quantifier's lexical meaning and not a complete scope reading. The adapter does not choose among scope trees licensed by MRS underspecification.

Recognized negation and a deliberately narrow, reviewed set of modal operators receive typed `NEGATION_SCOPE` and `MODALITY_SCOPE` links when their scopal argument is grounded by one qeq target. Other scopal arguments remain typed as unclassified scope links or solely in the raw MRS extension. Missing or ambiguous targets are not guessed.

When the MRS index variable explicitly supplies `SF=ques`, the clause receives an interrogative structure with `question_type=UNKNOWN`, direct-clause scope, and the observed sentence force. Recognized `which_q` predications are retained as WH-quantifier candidates with unresolved answer slots, but are not linked to a particular question event because MRS may not provide that association. The adapter does not infer YES_NO or WH from surface plausibility. The current CBit formatter continues to reject interrogative, negation, and modality structures rather than turning them into positive declarative CBit drafts.

Tense, progressive aspect, perfect aspect, sentence force, and mood remain attached to their MRS event variable as features. The formatter continues to map only its explicitly supported tense subset; positive progressive/perfect aspect and non-default sentence force or mood remain review conditions. This decision expands linguistic preservation, not Reasoning's CBit input contract.


### Decision 47 — Initial flat-fragment quantifier scope enumeration (ELR 0.5.0)

ELR 0.5.0 adds explicit scope-resolution metadata and per-reading trees. The ACE/ERG adapter resolves one deliberately narrow MRS fragment: one top qeq to a terminal body label; quantifiers with uniquely grounded RSTR and BODY qeqs; every BODY targeting that same terminal label; each bound variable identifying exactly one non-quantifier predication in its restriction label and occurring in the terminal body; and no additional or nested scopal structure.

For this fragment, every permutation of the quantifiers is enumerated as a nested quantifier chain. Serialization order is deterministic only, not a parser preference or ranking. Each tree preserves the quantifier predication, lexical identity, bound variable, restriction scope, and body.

Enumeration is bounded at 64 readings by default. If the cap is exceeded, candidates are retained with LIMIT_REACHED and enumeration_complete=false; they must not be treated as exhaustive. Structures outside the supported fragment produce UNSUPPORTED_STRUCTURE, no fabricated readings, and an adapter diagnostic. Analyses without quantifiers produce NOT_APPLICABLE.

This was not a general MRS scope solver. At ELR 0.5.0, nested quantifiers in restrictions, embedded scopal operators, multiple body scopes, duplicate or ungrounded handle constraints, extra scope labels, and other constructions remained unresolved. Decision 48 extends the resolver to a documented recursive qeq subset; operator interactions and other unsupported structures remain unresolved. Native MRS data and normalized qeq links remain preserved. COMPLETE means exhaustive only for the fragment supported by the applicable schema version. These linguistic readings do not assert propositions or alter Reasoning knowledge status.


### Decision 48 — Enumerate recursively nested quantifier scope where qeq constraints license it

ELR 0.6.0 replaces the flat-chain-only resolver with a bounded recursive resolver for a larger, still deliberately restricted MRS fragment. A quantifier can be inserted into a scope gap only when its BODY qeq targets that gap's low label. Its RSTR qeq opens a nested restriction gap, which may itself contain quantifiers whose BODY constraints target that restriction label. The resolver enumerates trees recursively and requires every quantifier to occur exactly once.

Each quantifier's bound variable must have exactly one predication anchor in its restriction subtree and must be used by a predication in its body subtree. The resolver requires uniquely owned qeq handles, distinct quantifier labels, explicit target labels, and complete accounting of all labels and handle constraints. The output tree represents restriction and body as recursive scope-tree nodes.

The resolver does not interpret lexical quantifier meanings, decide truth conditions, or select a preferred reading. The quantifier-order list is a deterministic pre-order traversal of each tree, not a ranking. COMPLETE means exhaustive only for the declared recursive qeq fragment. The reading cap and a separate bounded-search budget both produce LIMIT_REACHED with enumeration_complete=false.

Non-qeq scope relations, embedded scopal operators, shared or unowned handles, ungrounded variables, unsupported label structures, and any structure for which no complete tree can be grounded remain UNSUPPORTED_STRUCTURE. Native MRS data and normalized handle constraints remain preserved in ELR. These trees are linguistic analyses only and do not create propositions, evidence, events, or knowledge-status changes in Reasoning.
