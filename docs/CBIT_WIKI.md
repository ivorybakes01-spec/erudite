# CBits: working wiki and Translator contract

**Status:** working specification for the Reasoning/Translator boundary. This page records the intended CBit target, examples, current implementation facts, and known gaps. It deliberately does not treat experimental datasets or old documentation as semantic authority.

**Authority rule:** when this page conflicts with older CBit documents or generated datasets, follow the newest explicit architecture decisions made by the project owner. In particular, the intended core shape here is TRIPLE / QUAD / PENTA only. The repository currently contains older and wider implementations; those are documented as implementation drift, not silently adopted as the specification.

## 1. What a CBit is

A CBit is one structured proposition: a claim with a subject, predicate, and object. It describes what a statement means structurally. It does **not** say whether the statement is true, whether its entities exist, or whether it should become established knowledge.

The Translator's job is to transfer linguistic structure into this representation. It must not decide truth, invent missing facts, perform inference, resolve uncertainty by guessing, or promote knowledge.

The Reasoner owns the semantic rules. The Translator follows those rules and reports when the source sentence cannot be represented without losing meaning.

## 2. The intended core shape

The intended CBit has three required core components and at most two optional components:

| Size | Components | Meaning |
|---|---|---|
| TRIPLE | entity, predicate, entity | The basic proposition. |
| QUAD | entity, predicate, entity, **one** optional component | Either one predicate-dependent component OR one modifier. |
| PENTA | entity, predicate, entity, predicate-dependent component, modifier | Both optional components are present. |

The order is fixed:

```text
(SUBJECT PREDICATE OBJECT)
(SUBJECT PREDICATE OBJECT FOURTH=ROLE:VALUE)
(SUBJECT PREDICATE OBJECT MODIFIER=VALUE)
(SUBJECT PREDICATE OBJECT FOURTH=ROLE:VALUE MODIFIER=VALUE)
```

Rules:

1. Exactly one subject, one predicate, and one object position.
2. The fourth component is optional and predicate-dependent. Its role must be explicit when known.
3. The modifier is optional and occupies a separate role from the fourth component.
4. A QUAD has one optional component, not both.
5. A PENTA has both the fourth component and modifier.
6. No sixth, seventh, or eighth CBit component is part of this intended core.
7. Never silently drop a meaningful part of the source to force a sentence into a smaller CBit.
8. Do not turn a sentence with multiple independent propositions into one overloaded CBit.

### The no-object marker

The object position remains structurally required. For an intransitive predicate with no expressed object, use the reserved marker `NOTAPPLICABLEPARTCBIT` in that position:

```text
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

This marker is structural only. It is not an entity, participant, or claim that something called NOTAPPLICABLEPARTCBIT exists. It must not be used in the subject, predicate, or fourth-component position.

## 3. Component meanings

### Subject and object

Subject and object refer to entities or concepts occupying the relation's roles. They are not necessarily the first and last noun phrases in the English sentence; grammatical voice can change surface order.

The stored referent identity is more important than its display label. Two things may both be labelled `DOG` while having different identities. Conversely, repeated mentions of the same entity should reuse the same identity only when there is adequate coreference evidence.

### Predicate

The predicate names the relation or action. It must be a stable, reviewed label, not an arbitrary guess based on a word's spelling.

Examples:

- `IS_A`: taxonomic/category membership.
- `COLOR`: an entity's colour property.
- `READ`: reading relation/action.
- `GIVE`: transfer relation/action.
- `AT`: spatial relation, when the intended location semantics are clear.

A predicate label alone does not define its full semantics. The Reasoner needs a reviewed predicate definition: expected roles, argument types where known, and any permitted inference rules. Similar-looking words are not automatically synonyms.

### Predicate-dependent fourth component

The fourth component records one extra participant or value whose role depends on the predicate. It is not a universal extra slot for arbitrary details.

Examples:

- `GIVE` may use `RECIPIENT`.
- `BORROW` may use `SOURCE`.
- A reviewed result-producing predicate may use a role such as `RESULT_COLOR`.

Use explicit role labels:

```text
(ALICE GIVE BOOK FOURTH=RECIPIENT:CAROL)
(TARIN BORROW KEY FOURTH=SOURCE:IVO)
```

The role mapping must be defined for the predicate. Do not assume ARG3, the third noun phrase, or a preposition always means the same role across predicates.

Only one such fourth component fits in the intended CBit. If the sentence expresses several additional independent participants, do not cram them into one field. It needs a supported multi-proposition representation or a future extension.

### Modifier

The modifier is one separate, reviewed qualifier of the proposition/event. The current English-to-CBit prototype maps past and future tense to `PAST` and `FUTURE`; present/untensed is left unmarked.

```text
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=FUTURE)
```

Do not assume that every tense, aspect, mood, polarity, or adverb can be represented by the same modifier slot. The accepted vocabulary and combination rules must be defined by the Reasoner. For example, past-progressive combines two semantic dimensions and is not safely represented by choosing one and discarding the other.

## 4. Outside-the-tuple information

These are important semantic or knowledge dimensions, but they are not extra core CBit slots:

- **Polarity:** whether the proposition itself is positive or negative.
- **Scope / quantification:** whether a claim concerns an individual, a kind, every member, some members, no members, etc.
- **Context:** the context in which a proposition is asserted, such as a particular story, experiment, world, or conversation.
- **Typed data:** numbers, units, coordinates, equations, and other structured values.
- **Evidence:** who or what supplied a record, its origin, and whether it supports or challenges a proposition.
- **Derivation:** which rule and premise propositions support an inferred conclusion.
- **Sentence-level structure:** how multiple CBits relate within one utterance.

The semantic core already has some fields and types for polarity, scope, quantification, context, typed data, evidence, and derivations. Their existence in Python is not proof that the Translator can express them or that the Reasoner implements their full semantics.

**Do not confuse proposition polarity with evidence stance.** Evidence can support the proposition `BIRD CANNOT_FLY`, or challenge the proposition `BIRD CAN_FLY`. Evidence stance does not rewrite the proposition's polarity.

## 5. Sentence bundles are not larger CBits

A sentence can express multiple propositions. The intended approach is to represent each proposition as its own CBit and connect them using an explicitly defined sentence-level structure.

A frame number or connection is not a CBit component, and must not become a hidden event object in the core. Connections must preserve the actual relationship expressed by the sentence. Shared words or shared participants alone do not prove that two propositions are causally, temporally, or logically connected.

The current Translator prototype has a sentence wrapper with `ACT`, `FRAMES`, and `CONNECTIONS`. Treat that as a transfer/output wrapper, not as the definition of a CBit. The prototype currently emits `ASSERTION`; it does not yet reliably identify all utterance acts.

## 6. Worked examples

These examples illustrate the intended representation. They are specification examples, not claims that the current Translator can already produce every one of them.

### A. Basic category relation

English: “A dog is an animal.”

```text
(DOG IS_A ANIMAL)
```

This is a triple. It states a category relation; it does not establish that a particular dog exists.

### B. Basic property

English: “The car is red.”

```text
(CAR COLOR RED)
```

The predicate makes the property relation explicit. This does not mean the current Translator already handles adjective-to-property transfer.

### C. Ordinary relation

English: “Alice reads a book.”

```text
(ALICE READ BOOK)
```

### D. Intransitive event

English: “The fox ran.”

```text
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

The object marker means no object was expressed.

### E. Predicate-dependent recipient

English: “Alice gave Carol a book.”

```text
(ALICE GIVE BOOK FOURTH=RECIPIENT:CAROL)
```

The recipient role is attached to GIVE. The Translator currently has one reviewed mapping for GIVE's additional argument: ARG3 to RECIPIENT.

### F. Predicate-dependent source

English: “Tarin borrowed a key from Ivo.”

```text
(TARIN BORROW KEY FOURTH=SOURCE:IVO MODIFIER=PAST)
```

This is a PENTA. The target CBit shape can represent this, but the current Translator does not have a BORROW-to-SOURCE role mapping.

### G. Fourth component and modifier together

English: “Alice gave Carol a book yesterday.”

```text
(ALICE GIVE BOOK FOURTH=RECIPIENT:CAROL MODIFIER=PAST)
```

The fourth component represents the recipient; the modifier represents the past event. The word “yesterday” also expresses a more specific time adjunct. If that distinction matters, a separate time proposition and a supported connection are required; it must not be silently collapsed into `PAST`.

### H. Unknown word preserved without invented meaning

English: “The dax moved the box.”

A conservative draft may preserve `DAX` as an unknown lexical label if the grammar identifies it as a noun:

```text
(DAX MOVE BOX MODIFIER=PAST)
```

This only preserves the word's role in the sentence. It does not mean Eru knows what a dax is, that a dax exists, or that the statement is true. If the grammar cannot establish the role, the Translator must return `NEEDS_REVIEW`.

### I. Distinct entities with the same label

Suppose two dogs are visible. Their display labels may both be `DOG`, but they must not automatically become the same referent. The proposition should refer to stable entity IDs in storage; the readable label is not the identity.

### J. Negative proposition

English: “The bird does not fly.”

The proposition tuple remains structurally unchanged, while the draft carries separate metadata: `"proposition": {"polarity": "NEGATIVE"}`. This is supported only when the ERG negation relation is explicitly attached to exactly one event. Polarity is proposition content, not evidence stance and not a CBit tuple slot. Unsupported negation structures still return `NEEDS_REVIEW`.

### K. A conditional sentence

English: “If Zor moves the box, the door opens.”

This is not one CBit. It contains a condition and a result, each represented separately, plus an explicit conditional relationship. The current prototype has a limited conditional-operator transfer path, but its wrapper/operator representation is experimental and is not yet the final canonical CBit syntax.

### L. A causal sentence

English: “The door opened because Zor moved the box.”

This contains two event propositions and an explicitly stated causal relation. The current prototype recognizes a limited ERG `because` operator and emits a `CAUSE` connection. That transfer does not authorize the Reasoner to infer causation from mere temporal order or correlation.

### M. Temporal ordering

English: “Zor moved the box before the door opened.”

The two events need separate propositions and an explicit `BEFORE` relationship. The current prototype handles a limited set of ERG before/after operators. It does not provide a general temporal logic or event chronology system.

### N. Pronoun / coreference

English: “Alice saw Bob. She waved.”

The Translator must not assume that “she” refers to Alice merely because Alice is the nearest or only named person in a simplistic local heuristic. A coreference decision needs explicit linguistic evidence or a reviewable unresolved reference. The current prototype deliberately rejects unresolved pronouns.

### O. Property phrase attached to an event participant

English: “Sana painted the small mural.”

The event and the mural's size are separate propositions. A sentence-level connection can indicate that the size property belongs to the event's object, if that connection is explicitly supported. Do not put `SMALL` into a result-role slot: it is a descriptive property, not necessarily an outcome selected by PAINT.

### P. Quantity and arithmetic

English: “The box contains six apples.”

The quantity must be represented as an explicit numeric value with a clear unit/count target and provenance. A formula or number stored as typed data is not automatically a fact about the world. Current arithmetic primitives can evaluate expressions with explicit variable bindings, but the end-to-end path from a quantity CBit, through variable binding, to a proof-backed derived quantity and a query response is incomplete.

### Q. Spatial observation

An observed entity at a coordinate can be represented as a spatial proposition plus typed coordinate data, with the coordinate frame and units made explicit. A bare `AT` predicate is not enough to distinguish world, dimension, coordinate system, or measurement source. The Minecraft observation adapter should preserve the raw snapshot and its provenance separately from any normalized CBit.

## 7. What the current Translator actually supports

Repository inspection at branch `reasoning/inference-safety-audit`, commit `5b3c3ceab2d4dc0d5df0a7c394d7a21c0c345086`.

The current prototype is `eru/translation/english_to_cbit.py`. It uses ACE + ERG through PyDelphin and transfers from MRS structures. It is a narrow rule-based transfer prototype, not a general English understanding system.

### Verified implementation behavior

- Converts a supported single event into a CBit draft when subject/object roles resolve.
- Preserves unknown noun and verb surface labels in supported cases; unknown labels do not gain definitions.
- Maps past and future tense to `MODIFIER=PAST` and `MODIFIER=FUTURE`; present/untensed events remain unmarked.
- Has one explicit predicate-specific role mapping: `GIVE` / `ARG3` -> `RECIPIENT`.
- Has limited multi-event handling, with a maximum of four event frames.
- Handles a limited embedded-content relationship.
- Handles one supported conditional operator, one causal `because` operator, or one temporal before/after operator per transfer, subject to resolvable endpoints and a single connected frame structure.
- Rejects unresolved pronouns rather than assigning a guessed antecedent.
- Transfers explicitly event-scoped ERG negation (`neg` / `neg_rel`) into proposition metadata as `polarity: NEGATIVE`; positive events carry `polarity: POSITIVE`. Polarity is not added to the CBit tuple.
- Rejects negation relations that cannot be attached to exactly one event, and rejects multiple negation relations targeting the same event.
- Audits for unhandled semantic relations and unmapped extra event roles.
- Returns `NEEDS_REVIEW` when the current transfer rules cannot account for the sentence.

### Important limitations in the implementation

- It uses only the highest-ranked ACE parse for default translation. Alternative parses are available in debug output, but the default path does not resolve ambiguity between them.
- The multi-event frame limit is four.
- Only the specific relationship operators implemented in the code are handled; nested/compound operators and multiple operators of the same kind are rejected.
- The only explicit extra event-role mapping is GIVE/RECIPIENT. Other predicates and roles require reviewed mappings.
- Quantifier scope and meaning are not transferred.
- Explicit event-scoped negation is transferred to separate proposition metadata; other or unattached negation forms remain unsupported and are rejected.
- Aspect is not transferred.
- Adjectival property relations, many adverbs, relative clauses, coordination, and numerous adjuncts are not generally transferred.
- Pronoun antecedents/coreference are not resolved.
- Passive voice has not been established as a reliable supported case by the current tests; do not assume it works.
- The prototype's output is a padded display draft. It is not the canonical stored CBit and must pass an explicit adapter/validation boundary before entering SemanticCore.
- The prototype currently emits an assertion wrapper even though the source may be a question or another speech act.
- Some user-facing limitation text in the code is stale and contradicts implemented behavior (for example, it says fourth roles are not transferred despite the GIVE/RECIPIENT test). This wiki's implementation summary is based on the current code and tests, not that stale text.

## 8. Known gaps: sentences we cannot safely translate yet

The table separates a representation/design gap from a Translator implementation gap. “Not currently safe” means the Translator must abstain or preserve an unresolved structure; it must not guess.

| English construction | Why it is not solved | Required work |
|---|---|---|
| “Every dog barks.” | Quantifier scope and universal semantics are not defined end-to-end. | Define quantifier scope, variables, counterexamples, and non-existence behavior. |
| “Some dogs bark.” | `SOME` must not be mistaken for a count or universal claim. | Define existential semantics and binding. |
| “No dogs bark.” | Negative quantification is distinct from a negative individual proposition. | Define negative quantifier scope and its interaction with polarity. |
| “Most birds fly.” | “Most” needs a comparison class and denominator; it is not a confidence score. | Define reference classes and prevalence semantics before inference. |
| “Alice is not tall.” | Event-scoped negation transfer now exists, but adjective-to-property analysis and the scope/attachment of adjectival negation are not yet supported. | Add reviewed adjective/property transfer and preserve negation scope; otherwise abstain. |
| “Alice may leave.” | Possibility, permission, and capability are different modalities. | Define modality outside the three-to-five-component core or design a separate proposition layer. |
| “Alice was running.” | Past tense plus progressive aspect cannot be reduced to one unexamined modifier. | Define aspect and compositional tense/aspect semantics. |
| “Alice gave Bob a book and Carol a pen.” | More than one recipient/transfer relation is expressed; a single fourth component cannot hold both. | Produce multiple propositions with explicit event/reference structure; define coordination. |
| “Alice saw the dog that chased the cat.” | Relative-clause attachment and argument binding are not generally transferred. | Define relative-clause links and exact endpoint/coreference behavior. |
| “Alice bought it after she saw it.” | Pronoun references need identity resolution; repeated “it” may refer to different entities. | Add explicit, confidence-aware coreference transfer; abstain when unresolved. |
| “The red car stopped.” | Adjective/property relation is not generally transferred by the current prototype. | Define property propositions and participant attachment. |
| “Alice is taller than Bob.” | A lexical predicate can name a comparison, but degree, scale, units, and comparison semantics are not represented by a simple label alone. | Define comparison relations and typed degree values. |
| “The second box is twice as heavy.” | Ordinal reference, comparison target, measurement, and ratio are entangled. | Define entity ordering, measurement binding, units, and ratio proof structure. |
| “John has three times as many apples as Susie.” | Current arithmetic primitives do not retrieve and bind CBit quantities into a symbolic relation and derive a proof-backed result end-to-end. | Build measurement-to-variable binding, reusable operations, provenance, and query integration. |
| “The key is in the drawer under the table.” | Nested spatial relations and reference frames are not handled by the current Translator. | Define spatial relation composition and coordinate/reference-frame semantics. |
| “Alice believes Bob left.” | Content clause transfer is limited; belief is not the same as asserting Bob left. | Define propositional attitudes and keep embedded content separate from accepted facts. |
| “Either Alice or Bob opened the door, but not both.” | Exclusive disjunction and scope are not represented by the current tested transfer. | Define coordination/disjunction semantics and exclusivity. |
| “Alice did not leave because she was tired.” | Negation scope, causal relation, and pronoun reference interact. | Require all three structures to be represented before transfer; otherwise abstain. |
| “The machine stopped, then restarted.” | A sequence of events is not automatically a causal relation or a state transition. | Define temporal ordering and state-transition evidence separately. |
| “This animal is a pig.” | The mapping from an observed external identifier to a concept is knowledge/mapping input, not something to infer from the word alone. | Add an explicit reviewed entity/type mapping with source and provenance. |

## 9. Rules for Translator authors

1. **Preserve, don't interpret beyond evidence.** Transfer what the source encodes; do not invent world knowledge.
2. **Do not use plausibility to repair syntax or semantics.** A strange sentence may still be what the user said.
3. **Do not silently discard a relation.** If any meaningful MRS/DMRS relation is unrepresented, return `NEEDS_REVIEW`.
4. **Do not confuse lexical labels with concepts.** `DAX` can be preserved as a label without a definition.
5. **Do not conflate surface words and entity identity.** Names and repeated labels need explicit referent handling.
6. **Do not infer roles from argument number globally.** Role mappings are predicate-specific and reviewed.
7. **Do not choose an arbitrary parse.** If parse alternatives change meaning and no selection rule is justified, abstain or expose alternatives.
8. **Do not flatten multiple propositions into one CBit.**
9. **Do not convert time order into causation.**
10. **Do not turn questions into assertions.** The utterance act must be preserved.
11. **Do not emit a partial CBit as a complete translation.** Drafts must carry status and warnings.
12. **Do not store a translation as truth.** Translation output is a representation candidate, not evidence that the proposition is true.
13. **Do not use unreviewed generated datasets as semantic authority or automatic training truth.** Every accepted example needs a reviewed meaning, rule provenance, and a split designation.

## 10. Dataset policy

The Open English WordNet CBit files (`data/knowledge/oewn_cbits.json.gz` and `oewn_noun_cbits.json.gz`) are experimental, unverified, and explicitly not trusted as a semantic authority. Do not use them to define CBit rules, establish facts, or automatically train the Translator. They may be audited later as candidate material, with every mapping checked against a trusted lexical source and project rules.

The same general caution applies to generated English-to-CBit pairs: a large corpus is not proof of correctness. Training examples need review and provenance. Hold-out examples must remain held out and must not be used to invent or tune rules.

Tests can establish that code preserves a representation or rejects a case. They do not, by themselves, establish that the linguistic analysis or the intended semantic rule is correct.

## 11. Repository discrepancies to resolve

The repository currently contains incompatible generations of CBit design:

- `docs/CBIT_MODEL_RULEBOOK.md` describes a seven-component maximum.
- `docs/CBIT_RULEBOOK.md` and `eru/knowledge/core/semantic_core.py` describe/allow up to eight components, including `MODALITY`.
- `CBitSize` in the semantic core defines TRIPLE through OCTA.
- The current Translator draft has padded subject/predicate/object/fourth/modifier fields, plus optional frequency, prevalence, and modality.
- `eru/contracts/cbit.py` exposes a different application input contract, including context, typed data, and frequency/prevalence.
- The newer intended project architecture is TRIPLE / QUAD / PENTA only, with one predicate-dependent component and one modifier; frequency, prevalence, modality, and other semantic dimensions must not be smuggled into extra core slots.

These are not harmless documentation differences. They affect identity, validation, serialization, translation, and inference. The next implementation work should reconcile the canonical model and contracts with the intended TRIPLE/QUAD/PENTA design, while preserving compatibility explicitly where needed. Do not change the core shape merely to match an old corpus or old rulebook.

## 12. Implementation references

- Intended recent architecture direction: commit `14ce7445e4ac3d1ec707a17d2e1ddf51fcf3b1a1` (“FORGOT IT”).
- Current branch inspected: `reasoning/inference-safety-audit`.
- Current branch head at inspection: `5b3c3ceab2d4dc0d5df0a7c394d7a21c0c345086`.
- Canonical semantic model: `eru/knowledge/core/semantic_core.py`.
- Shared application input contract: `eru/contracts/cbit.py`.
- Current ACE/ERG transfer prototype: `eru/translation/english_to_cbit.py`.
- Transfer tests: `tests/translation/test_english_to_cbit.py`.
- Semantic shape tests: `tests/knowledge/test_cbit.py` and `tests/knowledge/test_cbit_semantic_dimensions.py`.
- Structure exploration findings: `docs/cbit_structure_exploration.md`.
- Semantic-dimension findings: `docs/cbit_semantic_dimensions_findings.md`.
- Older, conflicting guides: `docs/CBIT_MODEL_RULEBOOK.md`, `docs/CBIT_RULEBOOK.md`, and `annotationconventions.md`.

This page is the working guide for the Reasoning/Translator contract. When a new rule is approved, update this page and add positive and refusal tests before expanding the Translator's supported coverage.
