# English-to-CBit Translation: Next Steps

**Status:** Architecture/design roadmap  
**Target branch:** `architecture/reorganize-translation`

## Non-negotiable architectural decisions

1. **The CBit architecture is fixed for this work.** Do not redesign CBits to accommodate English or limitations in the parser.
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
  -> CBit formatter
  -> existing CBits + typed connections
  -> structural validation and translation report
```

Future language analyzers should feed the same ELR. The CBit formatter and CBit architecture should not need language-specific redesign.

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
- [ ] Build CBits and typed connections for supported multi-event structures.
- [ ] Keep grammatical information that has no current CBit representation in ELR.
- [ ] Return an explicit unsupported/needs-review report when required structure cannot be represented.
- [ ] Do not infer meanings, truth, causation, coreference, or missing relationships from proximity or plausibility.

**Exit condition:** CBit formatting can be improved independently of the English analyzer, without changing CBit definitions.

### Phase 4 — Information-loss and coverage auditing

- [ ] Add a feature accounting report for each translation.
- [ ] Classify extracted information as represented in CBits/connections, retained in ELR but not yet formatted, unresolved/ambiguous, or unavailable from the analyzer.
- [ ] Distinguish analyzer failure from formatter limitation.
- [ ] Ensure no required extracted feature is silently dropped.
- [ ] Keep NEEDS_REVIEW as a conservative abstention/reporting outcome, not a claim that the sentence is invalid.

**Exit condition:** Every translation can explain what was extracted, what was formatted, and what remains unsupported or uncertain.

### Phase 5 — Expand the test suite

- [ ] Test analyzer-to-ELR conversion independently.
- [ ] Test ELR-to-CBit formatting independently using hand-authored ELR fixtures.
- [ ] Test complete English-to-CBit integration.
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
