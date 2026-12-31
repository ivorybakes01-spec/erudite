# English-to-CBit translation prototype

## Current implementation

The current transfer prototype is eru.translation.english_to_cbit. The root-level eru_translate.py remains as a compatibility launcher:

```bash
python eru_translate.py "The dog chased the cat." --grammar /path/to/erg.dat
```

The prototype uses ACE with a compiled DELPH-IN English Resource Grammar (ERG), accessed through PyDelphin. Install PyDelphin in the active Python environment and provide the ACE executable and grammar image using --ace and --grammar, or configure the defaults in the module.

## Transfer policy

This is deliberately not a complete English-to-CBit translator. It accepts a single clear lexical event or a structurally linked set of up to four event predicates, with resolvable subjects and optional objects, and only when all non-grammatical MRS relations are accounted for by the current rules. An event-valued ARG2 handle is followed through an MRS qeq constraint; a resolved embedded event becomes a separate frame connected with CONTENT. If the handle cannot be resolved, translation abstains rather than dropping the embedded content. Binary ERG event conjunction is transferred as an explicit `COORDINATION` link when both conjuncts resolve to distinct event frames; noun coordination and nested coordination remain outside this transfer slice. The ERG `_if_x_then` operator is transferred as an `IF CONDITIONAL` frame; its ARG2 event is the CONDITION and its ARG1 event is the RESULT, each resolved through qeq constraints. The ERG `_because_x` operator produces a directed `CAUSE` connection from its ARG2 cause event to its ARG1 effect event. Both endpoints must resolve to distinct event frames; the translator does not infer causation from event order or co-occurrence. The ERG `_before_x_h`/`_after_x_h` operators are transferred as a directed `BEFORE` connection from the adjunct event (ARG2) to the matrix event (ARG1), with both handle arguments resolved through qeq constraints. The `_before_p_state`/`_after_p_state` and `_before_p`/`_after_p` variants are also recognized; an adjunct nominalization is followed through its qeq-linked event. Both endpoints must resolve to distinct event frames. This records the temporal ordering only and never implies causation. Events are never linked merely because they occur in the same sentence. Past and future tense are represented as MODIFIER=PAST and MODIFIER=FUTURE; progressive aspect is represented as MODIFIER=PROGRESSIVE when it is not combined with a tense that would require a second modifier. Perfect aspect and combinations such as past-progressive are not represented and cause NEEDS_REVIEW. Event-scoped negation is represented as MODIFIER=NEGATED when no other modifier is required; negation combined with tense/aspect causes NEEDS_REVIEW rather than dropping one of the meanings. The CBit draft and canonical CBit formats have an independent MODALITY component, but ACE/MRS extraction of English modal constructions is not implemented yet.

Unsupported tense/aspect combinations, unresolved third-person references, extra event roles, event structures without an unambiguous supported link, modal constructions not yet transferred, unsupported sentence forces, and other untransferred relations cause abstention with NEEDS_REVIEW. First-person and second-person pronouns are resolved from ERG person features to the discourse roles SPEAKER and HEARER. These are local grammatical roles, not real-world identities. Third-person pronouns are not resolved from proximity or plausibility; they require a supported discourse antecedent or explicit resolution. This preserves the distinction between deixis and anaphora.

Explicit non-spatial time adjuncts represented by ERG's `loc_nonsp` relation are transferred as a separate TIME frame when the event endpoint and a reviewed lexical time value (currently NOW, TODAY, YESTERDAY, TOMORROW, or SUNRISE) are unambiguous. The time frame is connected to its event with the TIME link. Unknown or ambiguous time expressions still cause NEEDS_REVIEW; they are not dropped.

Overt plural marking on lexical nouns is retained as a `NUMBER PLURAL` property frame; grammatical number on pronouns and names is not converted into an entity-number claim. Singular number remains unmarked. Definite and indefinite articles (`the`/`a`/`an`, plus the corresponding ERG quantifier forms) are retained as `DETERMINER DEFINITE` or `DETERMINER INDEFINITE` property frames. Other quantifiers such as `every`, `some`, and `no` are not flattened into these categories; they still require review. Only ERG adjective predicates (adjective POS) are eligible for property transfer; a verb sharing the same lemma, such as `open` in `_open_v_1`, is never reinterpreted as an adjective. Reviewed adjective values are transferred as separate property frames linked to the exact event participant endpoint. The current mapping covers common color, size, material, state, age, and construction values; it does not treat every adjective as a property automatically. Multiple property frames may describe the same participant. An unmapped adjective, or an adjective whose attachment cannot be tied to exactly one event participant, causes NEEDS_REVIEW.

The translator reads sentence force from the MRS `SF` feature. `prop` becomes `ACT: ASSERTION` and `ques` becomes `ACT: QUESTION`. `comm` (command/imperative) currently causes NEEDS_REVIEW because COMMAND is not in the approved CBit ACT vocabulary. The semantic frames are retained in diagnostic candidates for review, but the result is not reported as a completed translation or silently mislabeled as an assertion. Predicate-specific ARG3 transfer is reviewed for GIVE, SEND, and TELL recipients, and BORROW sources; argument position alone is never treated as a universal role mapping.

A useful diagnostic example is `Send me the file now.`. ERG supplies a second-person subject, a first-person recipient, a file object, and an explicit NOW adjunct. The transfer candidate therefore preserves `HEARER`, `SPEAKER`, `FILE`, and a linked `TIME NOW` frame. Because ERG marks the sentence as `SF=comm` and COMMAND is not in the approved ACT vocabulary, this remains a review candidate rather than a completed translation. The `--debug` output retains those semantic frames instead of discarding them.

```text
ACT:
UNSUPPORTED_COMMAND

FRAMES:
FRAME 1
(HEARER SEND FILE FOURTH=RECIPIENT:SPEAKER MODIFIER=NOTAPPLICABLEPARTCBIT)
FRAME 2
(HEARER TIME NOW FOURTH=NOTAPPLICABLEPARTCBIT MODIFIER=NOTAPPLICABLEPARTCBIT)
FRAME 3
(FILE DETERMINER DEFINITE FOURTH=NOTAPPLICABLEPARTCBIT MODIFIER=NOTAPPLICABLEPARTCBIT)

CONNECTIONS:
FROM=FRAME 2
ROLE=TIME
TO=FRAME 1
FROM=FRAME 3
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

Use --debug to inspect candidate parses, MRS, DMRS, and transfer warnings. Use --json PATH to save the structured diagnostic output. The preferred ACE parse is used only when it transfers successfully and no other successful parse among the returned candidates produces a different CBit meaning. Conflicting successful parses cause NEEDS_REVIEW instead of silent selection.

## Relationship to existing Eru language code

This path is separate from eru.language and eru.semantics. Those packages use Eru's own seed/learned grammar and compositional analysis. The ACE/ERG path uses MRS/DMRS as its parser-facing representation. They should not be merged until a concrete adapter contract is specified and tested.

## Relationship to canonical CBits

The translator's padded-string CBit is a draft output contract. It is not the same class as the canonical role-bearing CBit/Proposition in eru.knowledge.core.semantic_core. Keep the boundary explicit. Conversion and knowledge promotion require a separate validation and evidence policy.

## Dataset discipline

The benchmark and corpus files are not interchangeable. In particular, rows marked as hold-out must remain excluded from rule extraction and tuning. Build explicit, testable transfer rules from reviewed non-hold-out examples, record their provenance, and preserve independent evaluation sets.
