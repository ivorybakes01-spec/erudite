# English → Eru intermediate representation design

> **Superseded by refinement report:** the retained text below is the earlier broad proposal. The canonical, audited MVP specification is [ENGLISH_TO_ERU_IR_SCHEMA_AUDIT.md](ENGLISH_TO_ERU_IR_SCHEMA_AUDIT.md). In particular, the audited report replaces the mixed line-oriented/S-expression notation with one canonical parenthesized S-expression format and narrows the node model to the existing semantic boundary.

## 1. Executive recommendation

Eru should introduce a small, typed, hierarchical **linguistic meaning IR** between English decoding and Eru construction. The IR should contain local entity nodes, semantic roles, predicates, operators, nested scopes, uncertainty, discourse act, and temporary references, but it should not contain permanent concept IDs, CBits, CBytes, CBranches, truth status, provenance, or knowledge-promotion decisions.

The recommended serialization is an **indent-free S-expression with typed nodes and local identifiers**:

```text
utt(kind=assertion, root=p1)
p1:prop(pred=SEE, roles={agent:u1, patient:u2}, time=past)
u1:ref(surface="Samuel", status=resolved_candidate)
u2:ent(surface="car", properties=[u3], modifiers=[u4], def=indefinite)
u3:prop(pred=COLOR, roles={theme:u2, value:red})
u4:loc(kind=outside, frame=u5)
u5:ent(surface="house", possessor=u1, def=definite)
```

This is intentionally slightly more verbose than compressed labels, but simpler than full Eru: every node is structurally bounded, every relation has a role, nesting is explicit, local references remain local, and the deterministic interpreter can perform validation and resolution separately.

**Decision:** Do not implement this as production output yet. Prototype it with a data-only toy sequence model and strict round-trip validation, then compare it with direct English → CBit learning.

## 2. Why a separate layer is necessary

The current English → Eru model already demonstrates the boundary problem. Its target representation can identify a communication act and graph edges, but [representation.py](../eru/neural/representation.py) also couples portable labels with semantic role validation, unresolved surface forms, and final concept resolution. [semantic_to_core.py](../eru/adapters/semantic_to_core.py) resolves labels into concepts and promotes only assertions, while [translator_contract.py](../eru/neural/translator_contract.py) rejects malformed symbolic output before it reaches semantic promotion.

The existing architecture has useful pieces for an IR:

- propositions already carry predicate, typed arguments, polarity, scope, and quantification in [semantic_core.py](../eru/knowledge/core/semantic_core.py);
- propositions and events have explicit semantic roles;
- [semantic.py](../eru/semantics/semantic.py) retains entities, properties, events, negation, commands, questions, references, fragments, coordination, and ambiguity;
- [USER_MANUAL.md](../USER_MANUAL.md) states that unresolved words and truth/evidence/provenance are separate from CBit content; and
- CBytes and CBranches are derived views, not portable source meaning, in [triple_reasoner.py](../eru/knowledge/core/triple_reasoner.py).

However, direct generation conflates interpretation with identity resolution and knowledge construction. An IR should make those stages explicit and permit rejection of bad interpretations without guessing.

## 3. Architectural responsibilities

### Neural linguistic interpreter

The neural component receives English and emits the IR.

Confirmed responsibilities:

1. Determine the discourse act: assertion, question, command, correction, explanation, or incomplete/uncertain.
2. Identify entities, concepts, events, actions, and properties, represented by local IDs.
3. Identify predicates and named semantic roles.
4. Preserve composition, nesting, coordination, modifiers, and temporal/spatial relations.
5. Explicitly encode polarity, modality, uncertainty, attribution, scope, and alternatives.
6. Preserve unresolved references and surface text instead of inventing permanent identities.
7. Emit multiple readings for genuinely ambiguous language when supported by confidence data.
8. Copy names and other unknown surface tokens so no unknown entity identity is silently normalized.

The neural output must **not** create IDs for CBits or concepts, decide fact status, approve promotion, choose between unresolved identities from context, or mutate a knowledge store.

### Machine-oriented IR

The IR is a validated syntax tree over meaning. It is not compressed English and not CBit JSON.

Required properties:

- typed nodes;
- stable local node IDs scoped to one utterance;
- explicit roles and operator arity;
- nested propositions and coordinated structures;
- modality and negation at a named scope node;
- unresolved references that retain their surface form;
- candidate readings or alternatives rather than one false confident reading;
- deterministic canonical ordering;
- strict validation, with no repairs that change semantics.

### Deterministic semantic interpreter

The semantic system:

1. parses and validates IR grammar;
2. canonicalizes operator and argument forms;
3. resolves local references against context and the concept store;
4. proposes new candidates without asserting them;
5. asks the ambiguity policy to choose only when there is sufficient context;
6. maps resolved meanings into propositions, evidence, and knowledge APIs;
7. validates argument roles against predicates;
8. performs promotion or knowledge construction only under the existing evidence/approval policy.

The deterministic system never silently guesses an identity. If resolution is ambiguous, the IR remains unresolved, an ambiguity branch is returned, or clarification is requested.

## 4. Proposed IR data model

Each utterance has a header and zero or more local nodes.

```text
UTT act=<ACT> root=<NODE> lang=en confidence=<0..1>
```

Node grammar:

```text
NODE:ENTITY ; {kind=entity, surface=<text>, status=<resolved_candidate|unresolved>, aliases=[...], determiner=<...>}
NODE:CONCEPT ; {kind=concept, lexeme=<text>, status=<unresolved|candidate>}
NODE:PROP ; {kind=prop, pred=<symbol>, roles={...}, polarity=<positive|negative|unresolved>, scope=<individual|kind|unresolved>, quant=<none|some|every|no|generic|unresolved>}
NODE:EVENT ; {kind=event, action=<symbol>, roles={<role>:<node>, ...}, time=<NODE>, location=<NODE>, aspect=<...>}
NODE:MODAL ; {operator=<can|may|might|must|should|will>, content=<NODE>, confidence=<...>}
NODE:SCOPE ; {operator=<not|past|...>, content=<NODE>}
NODE:ATTITUDE ; {source=<NODE>, predicate=<believes|says|knows|...>, content=<NODE>, fact=not_asserted}
NODE:REL ; {pred=<relation>, roles={<role>:<node>, ...}}
NODE:COORD ; {operator=<and|or>, items=[<NODE>, ...]}
NODE:ALT ; {items=[<reading-node>, ...], reason=<lexical|structural|...>}
NODE:REF ; {surface=<text>, candidates=[<local-node>, ...], resolved=<NODE|none>}
NODE:TIME ; {kind=<absolute|relative|interval>, value=<text>, relation=<before|after>, anchor=<NODE|none>}
NODE:LOC ; {kind=<at|in|near|outside|inside>, target=<NODE>, relation=<...>}
NODE:FRAGMENT ; {surface=<text>, unresolved_roles=[...], status=incomplete}
```

A node line is terminated by one logical newline. Nested scopes can point to child node IDs. Canonicalization rules are:

- sort argument roles lexically;
- preserve declared list order where order is semantically significant;
- omit default fields only if defaults are lossless and documented;
- always emit explicit node type;
- always emit negation and modality as dedicated wrapper scopes;
- never reuse a local ID for a node with different meaning;
- escape embedded whitespace and punctuation deterministically.

This retains the existing `predicate/arguments/polarity/scope/quantification` proposition shape while adding composition, event, attitude, temporal, and uncertainty nodes. It is also aligned with the semantic dataclasses already present in [semantic.py](../eru/semantics/semantic.py).

## 5. Core node and relationship types

| Type | Meaning | Required data | Interpretation result |
|---|---|---|---|
| `ENTITY` | A linguistic entity mention | surface, status | resolves to a candidate concept or remains unresolved |
| `CONCEPT` | An abstract concept word | lexeme, status | candidate concept or resolved concept |
| `PROP` | A proposition or property statement | predicate, roles | canonical proposition candidate |
| `EVENT` | An action occurrence frame | action, roles | proposition/event frame without asserted occurrence |
| `MODAL` | Possibility/necessity/ability | operator, content | operator wrapper on proposition/event |
| `SCOPE` | Unary scope operator | operator, content | operator attached to the correct node |
| `ATTITUDE` | Reported belief/say/claim | source, predicate, content | attributed nested proposition |
| `REF` | Context-dependent reference | surface, candidates | resolved local identity when context permits |
| `REL` | Additional typed relation | predicate, roles | role-validated relation |
| `COORD` | And/or composition | operator, items | coordination of propositions/events |
| `ALT` | Multiple valid readings | readings, reason | ambiguity result, not silent choice |
| `TIME` / `LOC` | Modification of an event or proposition | values and relation | normalized temporal/spatial structure |
| `FRAGMENT` | Partial/unparseable meaning | surface, unresolved roles | incomplete interpretation |

## 6. Representation examples

The following examples include illustrative IR output. Predicate and role names are borrowed from existing concepts or are listed literally as linguistic labels; they are not claims that a production lexicon already exists.

### 1. Basic assertion

English: `Alice is a person.`

```text
UTT act=assertion root=p1
p1:prop pred=IS_A roles={instance:e1 kind:e2} polarity=positive scope=individual quant=none
E1:entity surface=Alice status=resolved_candidate
E2:entity surface=person status=resolved_candidate
```

### 2. Property

English: `The bee is yellow.`

```text
UTT act=assertion root=p1
p1:prop pred=HAS_PROPERTY roles={subject:e1 property:e2} polarity=positive scope=individual quant=none
e1:entity surface="bee" status=resolved_candidate determiner=definite
e2:concept lexeme=yellow status=resolved_candidate
```

### 3. Negation

English: `Bob is not a bee.`

```text
UTT act=assertion root=s1
s1:scope operator=not content=p1
p1:prop pred=IS_A roles={instance:e1 kind:e2} polarity=positive scope=individual quant=none
e1:entity surface=Bob status=resolved_candidate
e2:entity surface=bee status=resolved_candidate determiner=indefinite
```

### 4. Multiple entities and transfer

English: `Alice gave the book to Bob.`

```text
UTT act=assertion root=e1
e1:event action=GIVE roles={agent:e2 theme:e3 recipient:e4} time=past
E2:entity surface=Alice status=resolved_candidate
E3:entity surface=book status=resolved_candidate determiner=definite
E4:entity surface=Bob status=resolved_candidate
```

### 5. Event with simultaneous properties

English: `The red bicycle is outside.`

```text
UTT act=assertion root=l1
l1:scope operator=present content=p1
p1:prop pred=LOCATED roles={theme:e1 location=l2} polarity=positive scope=individual quant=none
e1:entity surface=bicycle status=resolved_candidate determiner=definite properties=[c1]
c1:concept lexeme=red status=resolved_candidate
l2:rel pred=OUTSIDE roles={relatum:none}
```

### 6. Nested relationship

English: `Alice's teacher trusts Bob.`

```text
UTT act=assertion root=e1
e1:event action=TRUST roles={agent:e2 patient:e4} time=past
e2:entity surface=teacher status=resolved_candidate possessive_of=e3
e3:entity surface=Alice status=resolved_candidate
e4:entity surface=Bob status=resolved_candidate
```

### 7. Coreference

English: `Alice saw her mother.`

```text
UTT act=assertion root=e1
e1:event action=SEE roles={agent:e2 patient:e3} time=past
e2:entity surface=Alice status=resolved_candidate
e3:entity surface=mother status=resolved_candidate ref_of=r1
e4:ref surface=her candidates=[e2]
```

The actual output for `her` should point only to candidate entities allowed by context; the semantic interpreter chooses the referent or returns ambiguity.

### 8. Attribute and scope of negation

English: `Alice did not see a red car.`

```text
UTT act=assertion root=s1
s1:scope operator=not content=e1
e1:event action=SEE roles={agent:e2 patient:e3} time=past
e2:entity surface=Alice status=resolved_candidate
e3:entity surface=car status=resolved_candidate determiner=indefinite properties=[c1]
c1:concept lexeme=red status=resolved_candidate
```

### 9. Property negation versus event negation

English: `Alice saw a car that was not red.`

```text
UTT act=assertion root=e1
e1:event action=SEE roles={agent:e2 patient=e3} time=past
e2:entity surface=Alice status=resolved_candidate
e3:entity surface=car status=resolved_candidate determiner=indefinite properties=[s1]
s1:scope operator=not content=p1
p1:prop pred=HAS_PROPERTY roles={subject:e3 property:c1} polarity=positive scope=individual quant=none
c1:concept lexeme=red status=resolved_candidate
```

### 10. Possibility

English: `Alice might have seen a red car.`

```text
UTT act=assertion root=m1
m1:modal operator=might content=e1 confidence=unresolved
e1:event action=SEE roles={agent=e2 patient=e3} time=past aspect=perfect
e2:entity surface=Alice status=resolved_candidate
e3:entity surface=car status=resolved_candidate properties=[c1]
c1:concept lexeme=red status=resolved_candidate
```

### 11. Attribution

English: `Alice believes that life exists on Mars.`

```text
UTT act=assertion root=a1
a1:attitude source=e1 predicate=BELIEVE content=p1 fact=not_asserted
e1:entity surface=Alice status=resolved_candidate
p1:prop pred=EXISTS roles={theme:e2 location=e3} polarity=positive scope=individual quant=none
e2:entity surface=life status=resolved_candidate
e3:entity surface=Mars status=resolved_candidate
```

### 12. Reported speech

English: `Alice said he saw a red car.`

```text
UTT act=assertion root=a1
a1:attitude source=e1 predicate=SAY content=e2 fact=not_asserted
e1:entity surface=Alice status=resolved_candidate
e2:event action=SEE roles={agent=r1 patient=e3} time=past
r1:ref surface=he candidates=[] resolved=none
e3:entity surface=car status=resolved_candidate properties=[c1]
c1:concept lexeme=red status=resolved_candidate
```

The neural output must not infer who `he` means merely to make the record complete.

### 13. Yesterday

English: `Samuel saw the car yesterday.`

```text
UTT act=assertion root=e1
e1:event action=SEE roles={agent=e2 patient=e3} time=t1
e2:entity surface=Samuel status=resolved_candidate
e3:entity surface=car status=resolved_candidate determiner=definite
t1:time kind=absolute value=yesterday relation=at
```

### 14. Location and possessor

English: `Samuel saw the car outside his house.`

```text
UTT act=assertion root=e1
e1:event action=SEE roles={agent=e2 patient=e3} location=l1 time=past
e2:entity surface=Samuel status=resolved_candidate
e3:entity surface=car status=resolved_candidate determiner=definite
l1:loc kind=outside target=e4
e4:entity surface=house status=resolved_candidate determiner=definite possessor=r1
r1:ref surface=his candidates=[e2]
```

### 15. Conditional

English: `If it rains, close the window.`

```text
UTT act=command root=c1
c1:conditional antecedent=e1 consequent=d1
e1:event action=RAIN roles={} time=present
d1:command action=CLOSE roles={theme=e2} politeness=none
e2:entity surface=window status=resolved_candidate determiner=definite
```

### 16. Conjunction

English: `Alice runs and Bob swims.`

```text
UTT act=assertion root=c1
c1:coord operator=and items=[e1,e2]
e1:event action=RUN roles={agent=e3} time=present
e2:event action=SWIM roles={agent=e4} time=present
e3:entity surface=Alice status=resolved_candidate
e4:entity surface=Bob status=resolved_candidate
```

### 17. Disjunction

English: `Alice owns a car or a bicycle.`

```text
UTT act=assertion root=p1
p1:prop pred=OWNS roles={subject=e1 object=c1} polarity=positive scope=individual quant=none
c1:coord operator=or items=[e2,e3]
e1:entity surface=Alice status=resolved_candidate
e2:entity surface=car status=resolved_candidate determiner=indefinite
e3:entity surface=bicycle status=resolved_candidate determiner=indefinite
```

### 18. Question

English: `Did Alice see the red car yesterday?`

```text
UTT act=question root=q1
q1:question content=e1 focus=unknown
e1:event action=SEE roles={agent=e2 patient=e3} time=t1 aspect=perfect
e2:entity surface=Alice status=resolved_candidate
e3:entity surface=car status=resolved_candidate determiner=definite properties=[c1]
c1:concept lexeme=red status=resolved_candidate
t1:time kind=absolute value=yesterday relation=at
```

### 19. Ambiguous attachment

English: `I saw the man with binoculars.`

```text
UTT act=assertion root=a1
a1:alt reason=attachment_prepositional_phrase items=[r1,r2]
r1:event action=SEE roles={agent=e1 patient=e2 instrument=e3} time=past
r2:event action=SEE roles={agent=e1 patient=e3 instrument=e4} time=past
```

The alternate attachment of `with binoculars` is preserved as two readings. This example is illustrative; final IDs for both readings should be local, complete, and validated independently.

### 20. Incomplete sentence

English: `Red bicycle near.`

```text
UTT act=fragment root=f1
f1:fragment surface="Red bicycle near" unresolved_roles=[predicate,location_target]
e1:entity surface=bicycle status=resolved_candidate properties=[c1]
c1:concept lexeme=red status=resolved_candidate
l1:loc kind=near target=unknown
```

## 7. Deterministic interpretation by example

For all examples, the interpreter should execute the same pipeline:

1. parse syntax and enforce node type/field constraints;
2. reject dangling references and unknown fields;
3. canonicalize operators without adding language assumptions;
4. resolve known aliases, surface forms, and local coreference candidates;
5. detect unresolved predicates and roles;
6. create no permanent knowledge for unresolved, ambiguous, or incomplete meanings;
7. construct evidence-bearing proposals from assertions only after resolution and confidence/approval checks.

Attitudes are a special case. For `Alice believes that life exists on Mars`, the nested proposition has an attribution context and `fact=not_asserted`. Promotion would never copy it to the root proposition store as an established fact. It may be stored as Alice's reported attitude only with appropriate evidence and authority.

Negation examples preserve two different IR trees: `did not see red car` wraps the entire event, whereas the non-red car wraps only the car's property predicate.

Modality wraps the content proposition/event and therefore remains distinguishable from positive belief. The same wrapper strategy handles `might`, `can`, `may`, `must`, and `should`, while keeping deontic and epistemic readings explicit where the language distinguishes them.

## 8. Semantics-preservation properties

### Required distinctions

The design preserves:

- entity role and predicate role;
- subject, agent, patient, theme, recipient, instrument, and location;
- property ownership by entity;
- event and proposition identity;
- negation polarity and scope;
- possibility/necessity separately from assertion strength;
- reported attribution separately from root truth;
- temporal and spatial modification of the correct node;
- quantification and scope;
- coordination and nested operators;
- pronouns and local candidate references;
- incomplete and ambiguous readings;
- repeated references through one local node ID.

### Deliberately not represented

- permanent concept or CBit IDs;
- evidence, truth, and approval decisions;
- knowledge-store mutation;
- provenance or source authority;
- arbitrary context resolution policies;
- inferred fact identity;
- guessed entity disambiguation;
- CByte or CBranch structures, which are derived views rather than linguistic meaning.

### Losslessness versus underspecification

The IR must distinguish two kinds of output:

- **lossless**: every linguistic distinction can be mapped to a node and operator;
- **underspecified**: the text is incomplete or genuinely unresolved, and that unresolved status is explicit.

It is preferable to emit `REF(... resolved=none)` or `FRAGMENT` than to guess. The neural loss and output validator should penalize resolution guesses as invalid rather than allow the semantic interpreter to repair them.

## 9. Ambiguity and uncertainty handling

### Uncertainty classes

Keep these distinct:

1. **Unknown vocabulary**: the word is outside the neural vocabulary. Copy its normalized or raw surface form and mark it unknown.
2. **Unknown entity identity**: the entity label is known linguistically, but its permanent concept ID is not known.
3. **Unknown relationship**: the text denotes a relation not represented in the current predicate lexicon. Emit a candidate predicate with a qualified surface form rather than inventing an existing predicate.
4. **Unknown structure**: the parser cannot establish roles, attachment, or scope.
5. **Ambiguity**: multiple structurally valid readings are supported.
6. **Incomplete language**: required participants or structure are missing.

### Output policy

The translator may return:

- one validated reading with unresolved local references;
- multiple readings under `ALT` with evidence/surface support;
- `FRAGMENT` for incomplete or structurally unsupported text;
- a rejection if syntax or semantics is internally inconsistent.

Unknown predicates may use a stable `lexeme@surface` candidate field, but must not be promoted to a named permanent predicate merely because it appears outside training data.

### Confidence

Confidence belongs to a reading and a resolution candidate, not to factual truth. The semantic interpreter must not convert confidence into permanent knowledge. Existing evidence, authority, and promotion APIs remain separate.

## 10. Neural-network compatibility

### Expected vocabulary behavior

A sequence model needs a shared vocabulary for:

- structural keywords (`UTT`, `PROP`, `EVENT`, `roles`, `polarity`, operators);
- role and predicate tokens;
- node IDs and punctuation;
- source entities, concepts, and unknown surface text.

The vocabulary can grow with training predicates or use canonical lexical tokens. It should not generate permanent concept IDs. Entity/predicate surface strings may use Unicode escapes and unknown tokens, but the model must preserve them exactly enough for resolution and provenance.

### Complexity risks

Compared with direct CBit generation, the IR is expected to reduce pressure on permanent identity decisions but may increase sequence complexity through:

- repeated local node references;
- nested scope wrappers;
- canonical field ordering;
- balanced node-ID and role references;
- explicit default and uncertainty values;
- alternatives;
- coordination and event time/location nodes.

The existing experiments are evidence only that compact serialization can improve teacher-forced token accuracy in a constrained subset; it is not evidence that the architecture is semantically general. In particular, the factorial report recorded teacher-forced gains for compact semantic content but approximately zero exact greedy sequences and generic generated outputs. Any future IR experiment therefore must report both teacher forcing and free-running output.

### Failure detection

The strict validator should fail on:

- dangling references;
- duplicate local IDs;
- cyclic node references that have no valid scope meaning;
- missing required roles;
- unknown node types or predicates;
- impossible operator arity;
- properties attached to the wrong node;
- `ALT` readings that share no stated source evidence;
- unresolved references in a field that requires resolution;
- a nested proposition marked `fact=asserted` under a belief;
- inconsistent temporality or negation scope;
- malformed strings or escaping;
- any attempt to emit CBit/provenance/status fields directly.

## 11. Direct English → CBit comparison

| Dimension | Direct CBit output | English → IR → resolver |
|---|---|---|
| Entity identity | Model may generate permanent-style labels | Model emits temporary mention/local candidate only |
| Nested claims | Often flattened or encoded specially | Native typed scopes and nested nodes |
| Negation/modality | Often tied to predicate or hidden in punctuation | Explicit wrappers at precise scope |
| Ambiguity | Usually reduced to one output | Multiple readings preserved |
| Unknown vocabulary | Model or unknown token substitutes | Surface form preserved and resolver consulted |
| Knowledge mutation | Vulnerable to conflating output with fact | No mutation before deterministic resolution/approval |
| Validator simplicity | Model output must encode graph plus discourse truth | Syntax validator followed by semantic resolver |
| Training vocabulary | CBit labels plus English names | IR control tokens plus safe lexical copy |
| Sequence complexity | Compact but semantics/identity are interdependent | Longer but semantic roles and unresolveds explicit |
| Error localization | Hard to distinguish parse, resolution, or promotion errors | Separate syntax, resolution, ambiguity, and promotion errors |

The likely advantage of IR is architectural: errors can be rejected without guessing and the deterministic layer owns identity. The likely disadvantage is a longer, highly structured target. This is not a reason to choose IR automatically; it must be tested empirically.

## 12. Extensibility

Extensibility must separate four cases that direct `UNKNOWN` cannot unify.

### Unknown vocabulary

The neural model encounters an unseen English word. The IR emits the source token with an unknown lexical status. The deterministic lexicon may propose or reject a concept later.

### Unknown entity identity

The neural model recognizes a person/object mention but has no permanent identity. The IR emits local node `REF(status=unresolved, surface="Ada")`. The resolver can match aliases or propose a new concept without writing it.

### Unknown relationship

The neural model recognizes that there is a relation but the predicate is not in the controlled predicate inventory. It emits a relation using the source label and a `relationship=unknown_predicate` annotation. The resolver may add a human-reviewed predicate mapping; the model architecture need not be changed.

### Unknown structure

The language exceeds supported grammar or roles. The output is `FRAGMENT` or `ALT`; this does not become an invented relation.

### New concepts and predicates

A typed IR can use `CONCEPT(surface=... status=...)` and `REL(surface=... status=...)`. Vocabulary growth should be added to the model only through a versioned training and tokenizer update. Unknown form support remains available even without retraining all architecture parameters.

## 13. Information-loss analysis

The proposed design preserves or explicitly marks the following:

- `Samuel saw a red car.` records SEE, agent Samuel, patient car, property red, and past/event occurrence;
- `Samuel saw a car that was not red.` keeps red negation attached to car;
- `Samuel did not see a red car.` puts NOT at the event scope;
- `Samuel might have seen a red car.` adds MIGHT and perfect-past semantics;
- `Samuel said he saw a red car.` separates reported speech from asserted fact, and leaves pronoun resolution unresolved unless context supports it.

Information lost by a careless direct triple would be:

- property attachment in negative property statements;
- negation scope;
- modality and reported speech;
- event versus property nesting;
- temporary reference status;
- certainty provenance;
- uncertainty about attachment.

Information intentionally not preserved in the IR is permanent identity. That omission should cause a resolution operation, not data loss: the meaning remains complete while identity is unresolved.

## 14. Current limitations and failure modes

1. The current neural serialization experiments show improved compact token metrics but weak semantics and free-running exactness; those results do not validate a new hierarchical format.
2. Existing semantic parsing supports selected TRIPLE, QUAD, and PENTA patterns but remains incomplete for general nested English composition.
3. Coreference policy is not yet backed by a production resolver or persistent anaphora context.
4. Predicate role inventories must be explicit and tested; broad free-form relations could recreate unknown predicates at scale.
5. A JSON/S-expression target can be syntactically balanced but semantically invalid; strict validation is required.
6. Long repetition and previous-token feedback may cause repeated node IDs or malformed scope wrappers.
7. Unknown predicates can be copied but cannot safely be assigned to permanent concepts.
8. Source mentions such as pronouns, tense, and deictic time require context that is not present in isolated sentence records.
9. Confirmation or uncertainty from confidence scores may be conflated with epistemic modality unless separately encoded.
10. This report does not establish semantic completeness for every English construction; new coverage should be driven by corpus analysis and round-trip tests.

## 15. Recommended experimental prototype

Use a **read-only first stage followed by an isolated toy model**:

1. Create a small 500–2,000 sentence corpus covering assertions, properties, events, negation, possibility, attribution, time/location, coordination, questions, fragments, and one sense of coreference.
2. Generate canonical IR labels deterministically from the existing structured Eru records and hand-reviewed semantic analysis; do not create new speculative language semantics.
3. Keep a shared IR vocabulary and repeated 16-, 32-, and 64-example memorization splits.
4. Train the existing seq2seq architecture unchanged on English → IR with strict syntax validity.
5. Measure four independent metrics:
   - exact IR match;
   - node/role/operator accuracy;
   - local-reference accuracy;
   - strict parse and semantic round-trip validity.
6. Run greedy generation and report teacher-forced and autoregressive exactness separately.
7. Add a separate small semantic interpreter that validates IR and performs contextual resolution for known concepts only.
8. Test unresolved and ambiguous examples end-to-end without promoting them into facts.
9. Compare against direct English → current Eru representation using matched data, vocabulary, architecture, and seeds.
10. Only after repeatable semantic validity exceeds direct output and malformed IR rates are acceptable, consider integrating a prototype.

The first decision gate should not be fluency or surface string similarity. It should be: **Does every generated valid IR preserve role, scope, and unresolved reference distinctions under greedy decoding?**

## 16. Final recommendation

The proposed IR is supported as the most inspectable architecture boundary. It separates linguistic interpretation, identity resolution, and truth/promotion. It does not solve neural learning automatically: an explicit hierarchical format and repeated local references introduce new sequence-learning difficulty.

Next work should therefore be a 16–64 record controlled prototype, not production integration. If direct CBit output and IR output are compared and IR has worse syntax validity and semantic-token accuracy, return to the existing direct representation and investigate the model capacity/training methodology. If IR improves semantic preservation and strict validity repeatedly, then the deterministic resolver can be implemented behind a typed interface while permanent CBits and knowledge promotion remain unchanged.
