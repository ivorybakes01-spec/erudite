# Erudite AI — English → Eru IR schema audit and refinement

## 1. Existing architecture audit

### 1.1 Existing semantic representations

The canonical non-neural meaning model is `EruRepresentation` in [representation.py](../eru/neural/representation.py). It is a portable proposition with:

- a predicate;
- zero or more typed `ArgumentValue` records;
- polarity;
- scope;
- quantification;
- resolved/unresolved referent labels;
- an optional unresolved surface form.

It deliberately uses readable labels rather than permanent IDs, but it is currently limited to one proposition and does not provide general nesting for attribution, coordination, or scopes. Its JSON `serialize()` is a safe inspection format; `deserialize()` is strict but has no production replacement role proposed here.

The canonical knowledge model is deeper. [semantic_core.py](../eru/knowledge/core/semantic_core.py) defines:

- `Concept`, with a permanent `ConceptId` and optional label;
- `Argument(role, referent)`;
- `Proposition(id, predicate, arguments, polarity, scope, quantification)`;
- `Event(id, action, roles)`;
- nested propositions by allowing `PropositionId`, `ConceptId`, or `EventId` as referents;
- evidence, derivations, approval, policy, claims, and knowledge status separately from proposition content.

Important boundary: creating a proposition or triple does not assert truth. `SemanticCore.create_triple()` says this explicitly. This already prevents a neural output from becoming an established fact merely by being structurally valid.

The linguistic semantic layer in [semantic.py](../eru/semantics/semantic.py) has `Entity`, `Property`, `Event`, `Proposition`, `Negation`, `Command`, `Question`, `Reference`, `Fragment`, `EntityComposition`, `SemanticCoordination`, `SubordinateMeaning`, `SemanticSequence`, `AmbiguousInterpretation`, and `SemanticResult`. That is sufficient evidence that Eru has already begun to separate interpretation from canonical knowledge. It should be reused by an interpreter adapter, not replaced.

### 1.2 Production promotion boundary

[semantic_to_core.py](../eru/adapters/semantic_to_core.py) contains `SemanticCorePromoter`. Its `_promotion_failure()` rejects unknown, ambiguous, and incomplete interpretations and requires an asserted proposition with resolved entities, valid polarity, scope, and quantification. It creates concepts and a proposition, then creates supporting evidence. Importantly, the current promoter supports only a simple proposition and resolves entity labels locally by repeatedly creating concepts. It is not a general context resolver or knowledge approval engine.

[representation.py](../eru/neural/representation.py) should remain the validated portable proposition boundary for simple current propositions. It already documents that labels must be resolved by a caller. An IR should produce values that can be converted to this boundary where possible, then converted to `SemanticCore` objects. It should not be inserted as a parallel core type with permanent IDs.

[translator_contract.py](../eru/neural/translator_contract.py) validates a small ACT/GRAPH text contract and rejects malformed output. It is useful as an example of structural rejection, but graph-only validation has neither negation scope nor nested proposition support. It should be extended only behind a new adapter if a prototype is integrated.

### 1.3 CBit implementation

`Proposition` in `SemanticCore` is the canonical persistent proposition representation used by the CBit-like triple API. [triple_reasoner.py](../eru/knowledge/core/triple_reasoner.py) defines `CByte` and `CBranch` as derived, inspectable graph views. They are not linguistic meanings and must not enter the neural handoff format.

### 1.4 Verified gaps

The previous IR recommendation was too broad in two ways:

1. It proposed node types for almost every linguistic feature, duplicating existing semantic dataclasses and generating a long, higher-error target.
2. It mixed S-expression examples with line-oriented records in [ENGLISH_TO_ERU_INTERMEDIATE_REPRESENTATION_DESIGN.md](ENGLISH_TO_ERU_INTERMEDIATE_REPRESENTATION_DESIGN.md), which is not suitable as a test contract.

A second fundamental risk is that the proposed IR could become another general semantic language. This is rejected. The MVP IR will be a validation-and-handoff projection over existing structures, with a one-way interpreter adapter and no new reasoning engine.

Another limitation is implementation reality: [parse_semantic()](../eru/semantics/semantic.py) handles simple forms, limited negation, questions, known fragments, two ambiguities, and structures reachable through `SemanticComposer`; it does not yet guarantee the coverage shown in the earlier design examples. Therefore deterministic training labels from English should not be automatically generated without manual audit or parser coverage.

## 2. Minimal IR node model

### 2.1 Recommended nodes

The MVP needs only five semantic node kinds:

| Node | Required fields | Existing mapping |
|---|---|---|
| `ent` | `surface`, identity status | `Entity`, `ArgumentValue.referent`, `Concept` candidate |
| `prop` | predicate, named roles | `Proposition`, or nested `SemanticCore.Proposition` |
| `evt` | action, named roles | `Event` |
| `scope` | operator, content, optional modality/confidence | `Negation`, modality wrapper, nested propositions |
| `att` | attitude predicate, source, content | nested `BELIEVES`/`SAYS` proposition |

Additional structural nodes are needed, but should remain wrapper nodes rather than semantic duplicates:

| Wrapper | Purpose | Existing mapping |
|---|---|---|
| `coord` | `AND` or `OR` over statements | `SemanticCoordination` |
| `alt` | multiple supported readings | `AmbiguousInterpretation` |
| `frag` | incomplete or unsupported meaning | `Fragment` |
| `ref` | local coreference relation or candidate link | `Reference`; resolution data only |

Properties and modifiers are not separate graph facts in the MVP IR. They are fields on `ent` or `evt` where their attachment is grammatical: `mods=(red)`, and nested property propositions are emitted when the property itself is part of a scoped negation or quantification.

Time, location, and modality are fields or a `scope` wrapper rather than separate node types. `time`, `loc`, `asp`, and `modal` remain explicit attributes only on nodes that own them. They are not silently folded into generic metadata.

### 2.2 Identity fields

Every `ent` has exactly one identity status from:

- `mention`: a lexical mention with identity not established yet;
- `candidate`: at least one existing concept candidate;
- `resolved_local`: resolved against a local context or another local node;
- `unresolved`: identity cannot be resolved safely;
- `unknown_word`: a surface token absent from known vocabulary.

These statuses do not cause fact resolution. They only describe the confidence and stage of referent interpretation.

### 2.3 Minimal predicate compatibility

`pred=<symbol>` identifies known predicates. Unknown predicates use `pred=lexeme("glorp")`, with both display surface and known/unknown status. Unknown predicates are never normalized into a known symbol.

### 2.4 Scope model

Operators that govern a content node are always represented by a `scope` node. The IR does not allow negative polarity to be asserted only as a conventionally implied attribute.

Supported MVP operators:

- `not`;
- `can`, `may`, `might`, `must`, `should`, `will`;
- `past`, `present`, `future`;
- `question` (utterance wrapper) is represented by document act and question wrapper, not by proposition polarity;
- `command` uses document act plus a verb-oriented `evt/prop`.

## 3. Canonical serialization

A single canonical representation is required. This specification uses **one-line prefix S-expression syntax**. It is preferable to JSON here because:

- parentheses and tagged nodes reduce structural ambiguity;
- node declarations are fixed tokens rather than variable JSON object keys;
- local references remain compact;
- strings can use one JSON-style escaping convention;
- no indentation, commas, key order, line breaks, or whitespace variation is accepted.

JSON objects were considered, but nested braces/quotes increase token complexity and canonical target length for a small seq2seq model. It is also preferable to the previous line-oriented form because one document is valid or malformed independent of indentation.

### 3.1 Surface grammar

```ebnf
Document        = "doc" "(" Act ",root=" NodeRef ["," Context "]" ")" Node { Node } ;
Node            = NodeId "=" NodeExpr ;
NodeExpr        = Entity | Proposition | Event | Scope | Attitude
                | Coordination | Alternative | Fragment | Reference ;
Entity          = "ent" "(" Attributes ")" ;
Proposition     = "prop" "(" Predicate ",roles=" RoleMap
                  ["," AttributeList] ")" ;
Event           = "evt" "(" Action ",roles=" RoleMap
                  ["," AttributeList] ")" ;
Scope           = "scope" "(" Operator
                  (",content=" NodeRef
                   ["," "consequent=" NodeRef]
                   | ",anchor=" NodeRef)
                  ["," AttributeList] ")" ;
Attitude        = "att" "(" Predicate ",source=" NodeRef
                  ",content=" NodeRef ")" ;
Coordination    = "coord" "(" CoordOperator ",items=" NodeList ")" ;
Alternative     = "alt" "(" "reason=" String ",readings=" NodeList ")" ;
Fragment        = "frag" "(" "text=" String
                  ["," "issues=" StringList] ")" ;
Reference       = "ref" "(" "surface=" String ",targets=" NodeList
                  ["," "resolved=" NodeRef | "none"] ")" ;
Act             = "assertion" | "question" | "command" | "correction"
                | "explanation" | "fragment" ;
Operator        = "not" | "can" | "may" | "might" | "must"
                | "should" | "will" | "past" | "present" | "future"
                | "before" | "after" | "during" | "if" | "only" ;
Predicate       = UpperSymbol | "lexeme(" String ")" ;
Action          = UpperSymbol | "lexeme(" String ")" ;
RoleMap         = "(" [Role "=" NodeRef {"," Role "=" NodeRef}] ")" ;
NodeList        = "(" [NodeRef {"," NodeRef}] ")" ;
StringList      = "(" [String {"," String}] ")" ;
Attributes      = Attribute {"," Attribute} ;
AttributeList   = "(" Attribute {"," Attribute} ")" ;
Attribute       = AttributeName "=" (String | Symbol | NodeRef | NodeList) ;
NodeRef         = Identifier ;
Identifier      = "n" Integer ;
NodeId          = Identifier ;
UpperSymbol     = uppercase letter or digit/underscore, beginning uppercase ;
String          = JSON double-quoted string with JSON escaping ;
Integer         = decimal non-negative integer without leading zeroes.
```

Whitespace is permitted only as optional space after canonical field separators. Canonical output contains no whitespace after the document-level separators, and canonical tokens are emitted as above. The document and all declarations are one logical line. This grammar deliberately does not define a general quoted string parser; strings use JSON escape rules exactly: `\\`, `\"`, `\n`, `\r`, `\t`, `\b`, `\f`, and `\uXXXX` for other Unicode values. Control characters below U+0020 are forbidden. A decoder must reject surrogate-only escapes, duplicate fields, trailing commas, and unknown node fields.

Canonical ordering rules:

- document first;
- nodes declared depth-first in ascending numeric local ID, with the referenced root declared at ID zero or otherwise first;
- roles sorted lexically; modifiers sorted lexically for canonical records; list order retained only for coordination and reading lists;
- node attributes emitted in a fixed field order;
- no whitespace is generated by canonical serialization;
- unknown UTF-8 strings are represented as escaped JSON strings rather than changing the text token.

Example canonical serialization, illustrating nested nodes as declarations rather than embedding:

```text
doc(assertion,root=n0)n0=prop(SEE,roles=(agent=n1,patient=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite)
```

This is **a sequence** plus explicit declarations. It must not be parsed as a bag of whitespace or independent triples.

## 4. Local references and identity resolution

### 4.1 Types of mention

The IR has a four-stage distinction:

1. Mention: the neural model recognized a new nominal form;
2. Coreference: the mention is linked to local node(s) from prior context;
3. Candidate: one or more permanent concepts match the mention lexically or through context;
4. Permanent resolution is performed outside the neural model and is not represented in generated local node IDs.

The neural model can emit `n4=ref(surface="she",targets=(n1),resolved=none)` only when no context supports one safe choice. If context supports one target, it emits `resolved=n1`; alternatives remain in `alt`, not in a guessed `ent`.

### 4.2 Resolver rules

A deterministic interpreter must execute:

1. parse and validate syntax;
2. collect and validate local node references;
3. resolve intra-utterance pronouns by candidate gender/number/type and syntax, retaining alternatives;
4. resolve discourse references through context supplied by the caller;
5. query existing concept aliases;
6. generate candidate matches, but never choose a permanently stored concept without the configured resolver policy;
7. emit unresolved local mentions for unknown or ambiguous identity;
8. propose new concepts only when a proposition is otherwise safe and permitted by a caller policy;
9. pass resolved propositions to existing promotion/evidence APIs only; no direct graph mutation.

If a candidate concept exists but evidence is weak, the result remains unresolved with candidates, not a permanent concept. If multiple existing candidates are plausible, they are preserved in `ref.targets` or `alt`, and no winner is established.

Permanent IDs are not permitted in the IR grammar. Their only valid appearance is in interpreter introspection output, never in a neural target string.

### 4.3 Unknown vocabulary

`Samuel sees a glorp.` becomes the new lexeme under a known relationship or event:

```text
doc(assertion,root=n0)n0=prop(SEE,roles=(agent=n1,patient=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="glorp",identity=unknown_word)
```

Unknown words remain source surface forms. They are never rewritten to `UNKNOWN` only. Unknown predicates use `lexeme("glorp")` and remain distinct from an unknown entity.

## 5. Semantic scope

Scope nodes are mandatory around negation and modality. Belief and reported speech are mandatory `att` nodes.

### 5.1 Negation versus belief

`Alice believes that life exists on Mars.`:

```text
doc(assertion,root=n0)n0=att(BELIEVES,source=n1,content=n2)n1=ent(surface="Alice",identity=mention)n2=prop(EXISTS,roles=(theme=n3,location=n4),polarity=positive)n3=ent(surface="life",identity=mention)n4=ent(surface="Mars",identity=mention)
```

That representation has a nested content node. The nested proposition must not be asserted by root promotion. The factual nested proposition can only be promoted if the attitude converter has explicit rules and evidence policy for it. Canonical formatting in examples below uses declarations ordered and without extraneous spaces.

### 5.2 Negation inside belief

`Alice believes Bob does not own a car.`:

```text
doc(assertion,root=n0)n0=att(BELIEVES,source=n1,content=n2)n1=ent(surface="Alice",identity=mention)n2=scope(not,content=n3)n3=prop(OWNS,roles=(subject=n4,object=n5),polarity=positive)n4=ent(surface="Bob",identity=mention)n5=ent(surface="car",identity=mention,determiner=indefinite)
```

This is distinguishable from `Alice does not believe Bob owns a car.` which uses the outer negation on the attitude node:

```text
doc(assertion,root=n0)n0=scope(not,content=n1)n1=att(BELIEVES,source=n2,content=n3)n2=ent(surface="Alice",identity=mention)n3=prop(OWNS,roles=(subject=n4,object=n5))n4=ent(surface="Bob",identity=mention)n5=ent(surface="car",identity=mention,determiner=indefinite)
```

### 5.3 Possibility

`Samuel might have seen a car.`:

```text
doc(assertion,root=n0)n0=scope(might,content=n1)n1=evt(SEE,roles=(agent=n2,patient=n3),asp=perfect,time=past)n2=ent(surface="Samuel",identity=mention)n3=ent(surface="car",identity=mention,determiner=indefinite)
```

Possibility remains outside the occurrence proposition. The existing `SemanticCore.create_event()` does not represent an occurrence status, so MVP modality resolution should create a scoped proposition/event interpretation but must not generate an established occurrence.

### 5.4 Questions and commands

`Does Samuel own a car?` uses `doc(question)` rather than asserting positive polarity:

```text
doc(question,root=n0)n0=prop(OWNS,roles=(subject=n1,object=n2),polarity=positive)n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite)
```

Commands use `doc(command)` and may use an event:

```text
doc(command,root=n0)n0=evt(CLOSE,roles=(theme=n1))n1=ent(surface="window",identity=mention,determiner=definite)
```

## 6. Neural / interpreter boundary

| Function | Neural | Interpreter |
|---|---|---|
| classify English act | permitted | may validate consistency |
| identify predicates/actions | permitted | validates known roles, unknown-predicate status |
| identify roles and modifiers | permitted | checks arity and attachment |
| local temporary identifiers | permitted | required to resolve and validate |
| uncertainty and alternatives | permitted | preserves and ranks |
| unknown lexemes | permitted | can consult lexicon resolver |
| permanent concept/CBit ID | prohibited | only layer permitted to return resolved permanent IDs |
| truth/fact status | prohibited | determines interpretation from existing promotion policy |
| provenance/evidence | prohibited | existing evidence interfaces add it |
| knowledge construction | prohibited | existing SemanticCore promotion APIs after validation |
| identity disambiguation | provisional only | performs policy-aware resolution |
| reasoning | prohibited | no second system is introduced |

The interpreter pipeline is:

1. strict parse;
2. structural validation;
3. local reference and scope validation;
4. concept/predicate candidate lookup;
5. contextual coreference resolution;
6. conversion to existing `Entity`, `Event`, `Proposition`, `Negation`, `Question`, or `AmbiguousInterpretation` objects;
7. unresolved/ambiguous output if resolution is insufficient;
8. existing evidence/promotion APIs when all required conditions are met.

## 7. Strict validator

### 7.1 Fatal structural rejection

Reject and return no interpretive meaning when any of these occur:

- malformed serialization, escaping, duplicate declaration, duplicate field, trailing comma, unknown node type, unknown field, or unknown document act;
- duplicate local IDs;
- dangling or forward-ref target that is never declared;
- identifier not matching canonical form;
- reference cycle not consisting exclusively of permitted wrapper scope nesting;
- cycle of two entity/coreference mentions with resolved target, or self-resolution;
- prop/evt missing its predicate, root missing, or root referring to an undeclared node;
- role on a known predicate not in its role schema;
- missing required role on a known predicate;
- known predicate has incorrect arity or duplicate role;
- property attached directly to a scoped statement node rather than its entity/event;
- coordination has fewer than two items or a non-coreference item without semantic content;
- `alt` has fewer than two distinct readings, no reason, duplicate readings, or uses permanent IDs;
- nested `att` has no source and content;
- `scope(not/content)` points to itself or its parent in a cycle;
- permanent IDs, truth, provenance, evidence, source, status promotion, or knowledge mutation fields are present.

### 7.2 Recoverable unresolved or ambiguous results

These are not syntax failures and should create a valid unresolved result:

- unknown entity or predicate lexical status;
- unresolved pronoun with one or more targets retained;
- existing concepts with multiple candidates;
- unsupported structure emitted as `frag` with explicit unresolved issues;
- known attachment ambiguity represented as `alt`, not one arbitrarily chosen reading;
- incomplete required role emitted explicitly in `frag`, provided declaration syntax remains valid;
- unresolved polarity/quantification/scope if source language itself does not establish it.

Fatal errors are distinct from semantic incompleteness. Rejection prevents interpreter promotion; recovery records a meaningful unresolved or ambiguous interpretation.

## 8. Hand-audited examples

The canonical examples below use declarations and one logical line. For readability, entity or proposition declaration lines can be separated in discussion, but canonical serialization always has one line. Example maps are manually audited against this schema; no production parsing code exists for them yet.

### 1. Simple relation

`Samuel sees a car.`

```text
doc(assertion,root=n0)n0=prop(SEE,roles=(agent=n1,patient=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite)
```

Survives as agent, patient, and indefinite car.

### 2. Property

`Samuel sees a red car.`

```text
doc(assertion,root=n0)n0=prop(SEE,roles=(agent=n1,patient=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite,mods=(red))
```

Red is attached to car, not Samuel.

### 3. Nested property and location

`Samuel sees a red car outside the house.`

```text
doc(assertion,root=n0)n0=prop(SEE,roles=(agent=n1,patient=n2),loc=n3)n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite,mods=(red))n3=prop(OUTSIDE_OF,roles=(reference=n4))n4=ent(surface="house",identity=mention,determiner=definite)
```

Location must resolve as the spatial frame for the car/house relation.

### 4. Negation

`Samuel does not see a car.`

```text
doc(assertion,root=n0)n0=scope(not,content=n1)n1=prop(SEE,roles=(agent=n2,patient=n3))n2=ent(surface="Samuel",identity=mention)n3=ent(surface="car",identity=mention,determiner=indefinite)
```

### 5. Property negation

`Samuel sees a car that is not red.`

```text
doc(assertion,root=n0)n0=prop(SEE,roles=(agent=n1,patient=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite,mods=(n6))n6=scope(not,content=n7)n7=prop(HAS_PROPERTY,roles=(property=n8))n8=ent(surface="red",identity=concept)
```

This tests the validator rule that scoped property content may be nested under the entity to which it applies.

### 6. Event negation in belief

`Samuel believes that Alice did not see a car.`

```text
doc(assertion,root=n0)n0=att(BELIEVES,source=n1,content=n2)n1=ent(surface="Samuel",identity=mention)n2=scope(not,content=n3)n3=prop(SEE,roles=(agent=n4,patient=n5))n4=ent(surface="Alice",identity=mention)n5=ent(surface="car",identity=mention,determiner=indefinite)
```

### 7. Belief

`Alice believes life exists on Mars.`

```text
doc(assertion,root=n0)n0=att(BELIEVES,source=n1,content=n2)n1=ent(surface="Alice",identity=mention)n2=prop(EXISTS,roles=(theme=n3,location=n4))n3=ent(surface="life",identity=mention)n4=ent(surface="Mars",identity=mention)
```

The nested existence is attributed and not promoted as an asserted root.

### 8. Coordination

`Samuel sees a car and a house.`

```text
doc(assertion,root=n0)n0=coord(and,items=(n1,n2))n1=prop(SEE,roles=(agent=n3,patient=n4))n2=prop(SEE,roles=(agent=n3,patient=n5))n3=ent(surface="Samuel",identity=mention)n4=ent(surface="car",identity=mention,determiner=indefinite)n5=ent(surface="house",identity=mention,determiner=indefinite)
```

### 9. Disjunction

`Samuel sees either a car or a house.`

```text
doc(assertion,root=n0)n0=coord(or,items=(n1,n2))n1=prop(SEE,roles=(agent=n3,patient=n4))n2=prop(SEE,roles=(agent=n3,patient=n5))n3=ent(surface="Samuel",identity=mention)n4=ent(surface="car",identity=mention,determiner=indefinite)n5=ent(surface="house",identity=mention,determiner=indefinite)
```

### 10. Entity property

`The bicycle is red.`

```text
doc(assertion,root=n0)n0=prop(HAS_PROPERTY,roles=(subject=n1,property=n2))n1=ent(surface="bicycle",identity=mention,determiner=definite)n2=ent(surface="red",identity=mention)
```

### 11. Event

`Alice gave Bob the book yesterday.`

```text
doc(assertion,root=n0)n0=evt(GIVE,roles=(agent=n1,recipient=n2,theme=n3),time=n4)n1=ent(surface="Alice",identity=mention)n2=ent(surface="Bob",identity=mention)n3=ent(surface="book",identity=mention,determiner=definite)n4=ent(surface="yesterday",identity=mention)
```

### 12. Passive event

`The book was opened by Alice.`

```text
doc(assertion,root=n0)n0=evt(OPEN,roles=(agent=n1,theme=n2),voice=passive)n1=ent(surface="Alice",identity=mention)n2=ent(surface="book",identity=mention,determiner=definite)
```

### 13. Coreference

`Alice owns a car. She drives it.`

Because this test crosses utterances, the canonical document includes previous local IDs only if the context object supplies an utterance-local mapping:

```text
doc(assertion,root=n0,context=(n1,n2))n0=evt(DRIVE,roles=(agent=n3,theme=n4))n1=prop(OWNS,roles=(subject=n5,object=n6))n2=ent(surface="Alice",identity=mention)n3=ref(surface="She",targets=(n2),resolved=n2)n4=ref(surface="it",targets=(n6),resolved=n6)n5=ent(surface="Alice",identity=mention)n6=ent(surface="car",identity=mention,determiner=indefinite)
```

The context mapping is explicitly separate from permanent concept identity.

### 14. Ambiguous coreference

`Alice and Bob own a car. She drives it.`

```text
doc(assertion,root=n0)n0=evt(DRIVE,roles=(agent=n1,theme=n2))n1=ref(surface="She",targets=(n3,n4),resolved=none)n2=ref(surface="it",targets=(n5),resolved=n5)n3=ent(surface="Alice",identity=mention)n4=ent(surface="Bob",identity=mention)n5=ent(surface="car",identity=mention,determiner=indefinite)
```

### 15. Attachment ambiguity

`Samuel saw the man with the telescope.`

```text
doc(assertion,root=n0)n0=alt(reason="attachment_prepositional_phrase",readings=(n1,n2))n1=evt(SEE,roles=(agent=n3,patient=n4,instrument=n5))n2=evt(SEE,roles=(agent=n3,patient=n4),instrument_of=n5)n3=ent(surface="Samuel",identity=mention)n4=ent(surface="man",identity=mention,determiner=definite)n5=ent(surface="telescope",identity=mention,determiner=definite)
```

The first reading means Samuel used the telescope; the second preserves telescope attachment to the man. This schema must choose neither.

### 16. Question

`Does Samuel own a car?`

```text
doc(question,root=n0)n0=prop(OWNS,roles=(subject=n1,object=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite)
```

### 17. WH question

`Which car does Samuel own?`

```text
doc(question,root=n0)n0=prop(OWNS,roles=(subject=n1,object=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=unknown_identity,focus=which,determiner=indefinite)
```

### 18. Unknown vocabulary

`Samuel sees a glorp.`

```text
doc(assertion,root=n0)n0=prop(SEE,roles=(agent=n1,patient=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="glorp",identity=unknown_word)
```

### 19. Unknown predicate

`Samuel frobs the car.`

```text
doc(assertion,root=n0)n0=evt(lexeme("frobs"),roles=(agent=n1,theme=n2))n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=definite)
```

Unknown relationship is distinct from unknown entity.

### 20. Possibility

`Samuel might have seen a red car.`

```text
doc(assertion,root=n0)n0=scope(might,content=n1)n1=evt(SEE,roles=(agent=n2,patient=n3),asp=perfect,time=past)n2=ent(surface="Samuel",identity=mention)n3=ent(surface="car",identity=mention,determiner=indefinite,mods=(red))
```

### 21. Necessity

`Samuel must leave.`

```text
doc(assertion,root=n0)n0=scope(must,content=n1)n1=evt(LEAVE,roles=(agent=n2))n2=ent(surface="Samuel",identity=mention)
```

### 22. Reported speech

`Alice said Samuel saw a car.`

```text
doc(assertion,root=n0)n0=att(SAYS,source=n1,content=n2)n1=ent(surface="Alice",identity=mention)n2=prop(SAW,roles=(agent=n3,patient=n4),time=past)n3=ent(surface="Samuel",identity=mention)n4=ent(surface="car",identity=mention,determiner=indefinite)
```

Nested proposition is attributed, not asserted by the root.

### 23. Command

`Please close the window.`

```text
doc(command,root=n0)n0=evt(CLOSE,roles=(theme=n1))n1=ent(surface="window",identity=mention,determiner=definite)
```

### 24. Fragment

`Red bicycle near.`

```text
doc(fragment,root=n0)n0=frag(text="Red bicycle near",issues=("missing_predicate","missing_location_target"))
```

### 25. Conditional

`If it rains, close the window.`

```text
doc(command,root=n0)n0=scope(if,content=n1,consequent=n2)n1=evt(RAIN,roles=())n2=evt(CLOSE,roles=(theme=n3))n3=ent(surface="window",identity=mention,determiner=definite)
```

MVP conditional requires both antecedent and consequent fields rather than inferring a consequence from word order.

### 26. Temporal relation

`Samuel saw a car before the meeting.`

```text
doc(assertion,root=n0)n0=evt(SEE,roles=(agent=n1,patient=n2),time=n4)n1=ent(surface="Samuel",identity=mention)n2=ent(surface="car",identity=mention,determiner=indefinite)n3=ent(surface="meeting",identity=mention,determiner=definite)n4=scope(before,anchor=n3)
```

### 27. Spatial relation

`The red bicycle is outside the house.`

```text
doc(assertion,root=n0)n0=prop(LOCATED,roles=(theme=n1,location=n2))n1=ent(surface="bicycle",identity=mention,determiner=definite,mods=(red))n2=prop(OUTSIDE_OF,roles=(reference=n3))n3=ent(surface="house",identity=mention,determiner=definite)
```

This keeps `outside` as a relation, rather than encoding it into a synthesized entity surface. The interpreter can map the nested spatial predicate to the existing deterministic proposition structure.

### 28. Three-way alternative

`Alice saw either Bob or Carol.`

```text
doc(assertion,root=n0)n0=evt(SAW,roles=(agent=n1,patient=n2))n1=ent(surface="Alice",identity=mention)n2=coord(or,items=(n3,n4))n3=ent(surface="Bob",identity=mention)n4=ent(surface="Carol",identity=mention)
```

### 29. Quantification

`Every bee is an animal.`

```text
doc(assertion,root=n0)n0=prop(IS_A,roles=(instance=n1,kind=n2),scope=kind,quant=every)n1=ent(surface="bee",identity=mention)n2=ent(surface="animal",identity=mention,determiner=indefinite)
```

This example aligns directly with existing `Scope` and `Quantification` enums.

### 30. Correction

`No, Alice is not Bob.`

```text
doc(correction,root=n0)n0=scope(not,content=n1)n1=prop(IS_A,roles=(instance=n2,kind=n3),scope=individual,quant=none)n2=ent(surface="Alice",identity=mention)n3=ent(surface="Bob",identity=mention)
```

## 9. Information preserved and lost

The examples distinguish the required scope cases:

- Property attachment survives in `ent.mods`, not merely by repeated symbols;
- event negation is a scope wrapping the event;
- property negation is nested under the entity/property relation;
- belief and reported speech wrap content in `att`, preventing root assertion;
- modality wraps a content node without changing its proposition;
- coordination retains a shared agent through repeated local references;
- disjunction remains structural rather than becoming an OR predicate guessing a winner;
- unknown words and unknown predicates remain separate;
- ambiguity remains a list of readings;
- fragments remain incomplete rather than becoming guessed propositions.

The IR intentionally loses permanent referent identity, provenance, fact status, evidence, approval, and knowledge-store mutation. Those are not meaning payloads; they are produced later by the deterministic interpreter and existing promotion policy.

## 10. Prototype plan

This is specification work only; no prototype is implemented here.

### 10.1 Representation adapter

1. Add a non-production adapter that serializes hand-audited examples only.
2. Reuse existing `EruRepresentation` for simple propositions as a syntax-to-core target.
3. Add an interpreter package boundary that converts IR nodes to existing semantic dataclasses, returning failure objects for unsupported structures.
4. Do not create persistent IR dataclasses inside `SemanticCore`; the canonical model remains unchanged.

### 10.2 Data and training controls

- start with 16 tiny memorization examples and 20–30 audited examples;
- expand only after the hand labels pass round-trip tests;
- use the existing Attentional GRU and tokenizer where practical;
- use five seeds across direct English → current Eru and English → IR conditions;
- keep source vocabulary, target vocabulary, target shape, architecture, batch size, optimizer, and epoch count matched where technically possible;
- generate deterministic labels only where the parser and hand audit agree;
- keep checkpoints outside production directories.

### 10.3 Metrics

Report separately:

- syntax validity;
- exact IR sequence under teacher forcing;
- exact greedy sequence;
- node/type accuracy;
- predicate/action accuracy;
- role/argument accuracy;
- property attachment accuracy;
- negation scope accuracy;
- modality/attribution scope accuracy;
- local reference accuracy;
- alias or unknown-word retention;
- round-trip conversion accuracy into existing semantic dataclasses;
- promotion rejection rate for unresolved, ambiguous, and attributed content;

### 10.4 Success criteria

Do not declare success from teacher-forced token accuracy.

A prototype is acceptable only if, across repeated seeds:

- at least 95% of outputs parse and pass structural validation;
- at least 90% of non-ambiguous audited examples round-trip to the intended existing semantic meaning;
- no nested proposition under an attitude is promoted as a root assertion in test conversion;
- negation scope and property attachment are correct on at least 90% of evaluated negation/property examples;
- greedy exactness is nonzero and compared with direct English → Eru;
- unresolved and ambiguous cases are never silently converted to asserted permanent knowledge;
- tiny-subset semantic accuracy must beat chance; exact memorization alone is insufficient.

These gates are stricter than natural fluency and should be reestimated using a larger hand-audited set before implementation.

## 11. Fundamental flaws and unresolved decisions

### 11.1 Fundamental flaws in the first recommendation

1. **New language risk:** a separate permanent IR ontology with its own node type for every linguistic feature would recreate Eru rather than cleanly hand meaning to it.
2. **Mixed serialization:** line-oriented examples and S-expression prose prevented a valid neural target contract.
3. **Premature node expansion:** `TIME`, `LOC`, and attitudes as independent parallel hierarchies duplicate existing wrapper and proposition concepts.
4. **Identity ambiguity:** mentioning `resolved_candidate` but not defining candidate list, context precedence, or permanent-resolution ownership would allow the interpreter to guess.
5. **Truth conflation:** confidence attached to an IR root could be mistaken for fact confidence. Confidence belongs to interpretation/resolution candidates and not to knowledge truth.
6. **Overclaim from parser coverage:** the existing parser does not yet implement all requested constructions robustly. Hand-audited labels are required before synthetic expansion.

### 11.2 MVP unresolved decisions

- Whether context should be an explicit argument to a node declaration or a separate interpreter channel;
- exact role schemas for predicates beyond the existing subset;
- whether coreference targets include non-concept event nodes;
- whether entity modifiers should remain a list on `ent` or become nested property propositions;
- whether nested `att` propositions should be stored in SemanticCore immediately or returned as attributed interpretations only;
- how `before/after`, location, conditions, and possessives are represented once corpus coverage is sufficient;
- how unknown predicates gain stable candidate schemas without model vocabulary explosion;
- whether quantifier scope belongs on `prop` consistently with existing SemanticCore enums.

## 12. Recommendation

Reuse the existing semantic dataclasses and core promotion boundary. Adopt no permanent IR core object.

The smallest defensible MVP is:

- one canonical parenthesized S-expression document;
- temporary `ent`, `prop`, `evt`, `scope`, `att`, `coord`, `alt`, `frag`, and `ref` nodes;
- temporary IDs only;
- explicit identity states and local coreference candidates;
- strict scopes for negation, modality, attribution, and questions;
- deterministic conversion to existing semantic objects;
- existing evidence/approval APIs after resolution;
- hand-audited experiments before full training.

A direct English → current Eru prototype should remain the baseline. The IR earns integration only if repeated experiments improve strict structural validity, scoped semantic correctness, unresolved handling, and greedy semantic accuracy without teaching a second reasoning system.
