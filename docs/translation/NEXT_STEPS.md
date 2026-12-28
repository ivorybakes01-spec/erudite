# English-to-CBit Translation: Next Steps

**Status:** Active implementation roadmap  
**Target branch:** `architecture/reorganize-translation`

## Non-negotiable architectural decisions

1. **The current Reasoning-side CBit and Proposition contracts are authoritative.** The Translator must adapt to the latest Reasoning implementation; do not redesign Reasoning structures to accommodate English or parser limitations. Recheck the Reasoning branch before changing shared interfaces.
2. Translation and reasoning are separate planes. Translation performs linguistic analysis and structural formatting; it does not decide what is true, learn meanings, evaluate evidence, or form hypotheses.
3. The intermediate representation must preserve all reliably extracted linguistic information, including information the current CBit formatter cannot yet encode.
4. Unsupported or ambiguous structure must be reported explicitly. Never silently discard it or pretend a partial translation is complete.
5. The English parser is replaceable. Parser-specific formats such as ERG MRS must not become the permanent interface for the rest of Eru.

## Target pipeline

```text
English
  -> sentence segmentation
  -> language-specific linguistic analyzer (currently ACE + ERG)
  -> parser-output adapter
  -> Eru Linguistic Representation (ELR)
  -> parser-independent ELR
  -> ELR-to-CBitInput formatter
  -> application-owned Reasoning handoff and evidence policy
  -> current canonical Propositions/CBit views
```

Future language analyzers should feed the same ELR. The formatter consumes normalized ELR roles/features and emits only the current Reasoning-side CBitInput contract. The Translator never creates evidence or changes proposition status.

## Current implementation status — 2026-12-27

Implemented on this branch:

- ELR 0.6.0 document wrapper, schema, examples, source-span validation, and document-block hierarchy validation.
- ACE/ERG-to-ELR adapter preserving supplied interpretations, predications, arguments, variable features, source spans, and parser provenance.
- Raw MRS top/index, handle constraints, labels, and native arguments remain in a namespaced analyzer extension. Grounded top-level and quantifier RSTR/BODY qeq constraints are additionally normalized as explicitly underspecified ELR_LINGUISTIC:SCOPE_QEQ relationships; quantifier-variable bindings are recorded without choosing a scope reading. Explicit conditional, causal, temporal, and embedded-event links are normalized into directed ELR relationships only when both event endpoints resolve unambiguously; otherwise a review diagnostic is emitted and the raw MRS remains available.
- Pronoun mentions remain unresolved unless a separate resolution source is supplied. Direct interrogative force is represented explicitly; WH-quantifier candidates are preserved without guessing which event they modify. Grounded negation and a reviewed set of modal-operator scope links are retained as typed ELR structures and rejected by the current CBit formatter. Entity mentions retain their source predicate link and lexical surface/normalized form.
- Explicit lexical-frame argument-role mappings currently cover `_chase_v_1` and `_give_v_1`. Other ERG argument positions remain analyzer-specific and cannot be treated as universal semantic roles.
- A parser-independent ELR formatter that returns one `CBitInput` draft per supported event frame and separate typed records for explicitly grounded conditional, causal, temporal, and embedded-event links. It preserves competing interpretations independently, rejects unsupported relationship structures atomically, and creates no evidence or knowledge-status changes.

Still incomplete:

- General quantifier-scope interpretation remains incomplete; the current recursive resolver covers only its documented qeq fragment.
- [x] Multi-clause formatting for independently representable event frames and explicitly supported predicate-to-predicate relationships across clauses. The formatter preserves the source clause ID for every CBit draft and never infers links from order or proximity.
- [ ] Full scope-tree resolution and interpretation remain unsupported. Clause-to-clause endpoint relationships and multi-part relationship groups remain unsupported; direct question subtype resolution, embedded-question/WH-event linking, semantic mapping of negation and modality into Reasoning, voice, and disjunction remain incomplete. Aspect is preserved, but positive progressive/perfect forms remain unrepresentable in the current CBitInput contract.
- [x] A document-level ACE/ERG pipeline and 'python -m eru.translation' command-line entry point, integrating segmentation, all returned ACE alternatives, ELR validation, document formatting, and JSON reporting. The legacy direct-MRS prototype remains separate for compatibility.
- [ ] Wikipedia page retrieval/markup extraction and preservation of headings, lists, tables, references, and other article blocks.
- [ ] Run the expanded translation test suite against the current local checkout after pulling this batch.


## Work plan

### Phase 0 — Establish the ELR contract

- [ ] Define the purpose and boundaries of the Eru Linguistic Representation (ELR).
- [ ] Specify its data model: sentence/document, clauses, predicates, participants, arguments, grammatical roles, references, and typed structural relationships.
- [ ] Specify how lexical forms and source spans are retained.
- [ ] Specify how tense, aspect, voice, mood/modality, negation, quantification, questions, and other grammatical features are represented.
- [ ] Specify how alternative parses, ambiguity, unresolved references, and analyzer confidence/provenance are recorded.
- [ ] Define the distinction between information extracted by an analyzer and information actually represented by CBits.
- [ ] Review the contract against representative MRS/DMRS examples before implementation.

**Exit condition:** ELR can preserve the relevant structure of the current reviewed examples without requiring the CBit formatter to support every feature.

### Phase 1 — Isolate the linguistic analyzer

- [ ] Keep ACE/ERG as the current English analysis backend.
- [ ] Move MRS/DMRS-specific interpretation behind a dedicated adapter boundary.
- [ ] Preserve parser output and useful diagnostics for inspection.
- [ ] Preserve multiple candidate parses and ambiguity rather than silently treating one uncertain parse as certain.
- [ ] Ensure parser-specific labels and handles do not leak unnecessarily into downstream interfaces.

**Exit condition:** The rest of the translation pipeline consumes ELR, not raw MRS.

### Phase 2 — Build and validate ELR conversion

- [ ] Convert MRS/DMRS structures into ELR objects.
- [ ] Preserve predicate lexical forms and argument identities.
- [ ] Preserve grammatical roles and clause/event relationships explicitly represented by the analyzer.
- [ ] Preserve tense, aspect, voice, modality, negation, quantifier scope, sentence force, and other extracted features.
- [ ] Preserve unresolved references and competing interpretations as unresolved/ambiguous data.
- [ ] Track the source of each extracted item so decisions can be inspected.
- [ ] Add round-trip or structural assertions where meaningful; do not claim semantic round-tripping where none exists.

**Exit condition:** Tests can inspect ELR directly and verify that extracted linguistic information has not disappeared.

### Phase 3 — Separate CBit formatting from parsing

- [ ] Make the formatter consume ELR rather than MRS.
- [ ] Map only explicitly supported ELR structures into the existing CBit architecture.
- [ ] Preserve existing predicate-specific argument-role mappings; do not generalize argument positions across predicates without evidence.
- [x] Build one CBitInput draft per supported event frame and preserve validated typed connections separately for supported multi-event structures.
- [ ] Keep grammatical information that has no current CBit representation in ELR.
- [ ] Return an explicit unsupported/needs-review report when required structure cannot be represented.
- [ ] Do not infer meanings, truth, causation, coreference, or missing relationships from proximity or plausibility.

**Exit condition:** CBit formatting can be improved independently of the English analyzer, without changing CBit definitions.

### Phase 4 — Information-loss and coverage auditing

- [x] Add an initial formatting-accounting report to each interpretation result.
- [x] Classify inventoried ELR records as formatted, represented by a relationship, retained in ELR, unresolved, or unsupported.
- [x] Extend accounting to every ELR schema record family, nested analyzer-extension records, provenance, evidence, source spans, and explicit analysis-coverage declarations.
- [x] Add a document-level report that keeps analysis status independent from formatting status and accounts for paragraphs, document blocks, sentences, analyzer attempts, and preserved cross-sentence relationships.
- [x] Ensure extracted records receive a unique-path disposition and known analysis gaps are explicitly distinguished from absent linguistic content.
- [ ] Keep NEEDS_REVIEW as a conservative abstention/reporting outcome, not a claim that the sentence is invalid.

**Exit condition:** Every translation can explain what was extracted, what was formatted, and what remains unsupported or uncertain.

#**Phase 4 implementation note — 2026-12-27:** The formatter now inventories schema-defined interpretation records, nested provenance/evidence/source spans, analyzer extensions, and declared analysis coverage. Coverage declarations distinguish `NOT_PROVIDED` and `PARTIAL` from a feature that was actually absent in the source. The ACE/ERG adapter declares only limitations established by its current sentence-scoped implementation. This is an accounting report, not a claim that unreported dimensions are absent.

## Phase 5 — Expand the test suite

- [x] Add end-to-end pipeline tests for segmentation, ELR validation, supported CBit output, multiple ACE alternatives, parser failures, empty input, and JSON reporting.
- [x] Test analyzer-to-ELR conversion independently.
- [x] Test ELR-to-CBit formatting independently using hand-authored ELR fixtures.
- [x] Test complete English-to-CBit integration through an injectable ACE-parser boundary; live ACE/ERG smoke testing remains an environment-level verification.
- [ ] Cover simple clauses, multiple events, argument roles, tense, aspect, voice, modality, negation, questions, embedded clauses, relative clauses, coordination/disjunction, quantification, properties, spatial relations, and reference/coreference.
- [ ] Include ambiguous and unsupported cases and verify safe abstention.
- [ ] Retain regression tests for existing supported examples, including GIVE recipient handling and typed multi-event connections.
- [ ] Keep held-out evaluation data out of rule extraction and tuning.

**Exit condition:** Each pipeline layer has focused tests, and integration tests verify that the layers work together without hidden information loss.

### Phase 6 — Future extensibility

- [ ] Define a language-analyzer interface that outputs ELR.
- [ ] Evaluate a second language only after the ELR contract is stable.
- [ ] Keep language-specific grammar and morphology in the language analyzer.
- [ ] Keep CBit formatting language-independent wherever the ELR provides equivalent structure.

**Exit condition:** A second language can use the same ELR and formatter without changing the CBit architecture.

## Initial diagnostic cases

Use the reviewed MRS archive and existing regression suite as initial fixtures, especially:

- Progressive aspect: “Alphys is studying the machine.”
- Recipient role: “Asgore gave Frisk a flower.”
- Property attachment: “The red box ...”
- Modality: “... can open ...”
- Disjunction: “Undyne or Alphys ...”
- Embedded question and perfect aspect: “Ralsei asked whether Noelle had found the key.”

These cases are diagnostic inputs, not permission to infer unsupported semantics. Inspect the analyzer output and preserve what it explicitly represents.

## Definition of done for this roadmap

The translation path has a documented, testable ELR boundary; parser-specific data is isolated; the formatter consumes ELR and emits only structures supported by the existing CBit architecture; and an information-loss audit makes unsupported or ambiguous material visible. The CBit architecture remains unchanged.


## Phase 5A — Bounded MRS quantifier-scope enumeration

- [x] Add scope-resolution metadata and per-reading trees to ELR 0.5.0.
- [x] Enumerate all quantifier orders for a validated flat MRS fragment with one shared body scope.
- [x] Abstain on nested, overlapping, or otherwise unsupported scope structures.
- [x] Bound enumeration and mark truncated output as non-exhaustive.
- [x] Extend coverage with recursively nested restriction gaps, grounded variable checks, and regression fixtures.

**Exit condition:** Complete means exhaustive only within the declared fragment; unsupported structures and truncated results remain visibly incomplete.


### Phase 5B — Expand recursive scope coverage against real ACE/ERG output

- [x] Replace flat-only scope-chain enumeration with bounded recursive restriction/body trees for the documented qeq fragment.
- [x] Preserve all enumerated readings without ranking and validate quantifier anchors and body-variable use.
- [x] Make the ELR schema recursive so nested restriction trees survive validation and round-tripping.
- [ ] Capture real ACE/ERG MRS fixtures for nested quantifiers, relative clauses, negation interactions, and multiple scopal operators.
- [ ] Add each newly supported MRS construction only after its constraints and ambiguity set are demonstrated by real analyzer output.
- [ ] Keep unsupported operator combinations as explicit abstentions until their scope interaction is modeled.

Exit condition: New constructions are covered by real analyzer fixtures, exhaustive reading tests for the supported subset, and negative tests proving unsupported structures are not guessed.
