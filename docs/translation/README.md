# English-to-CBit translation prototype

## Current implementation

The current transfer prototype is eru.translation.english_to_cbit. The root-level eru_translate.py remains as a compatibility launcher:

```bash
python eru_translate.py "The dog chased the cat." --grammar /path/to/erg.dat
```

The prototype uses ACE with a compiled DELPH-IN English Resource Grammar (ERG), accessed through PyDelphin. Install PyDelphin in the active Python environment and provide the ACE executable and grammar image using --ace and --grammar, or configure the defaults in the module.

## Transfer policy

This is deliberately not a complete English-to-CBit translator. It accepts a single clear lexical event or a structurally linked set of up to four event predicates, with resolvable subjects and optional objects, and only when all non-grammatical MRS relations are accounted for by the current rules. An event-valued ARG2 handle is followed through an MRS qeq constraint; a resolved embedded event becomes a separate frame connected with CONTENT. The ERG `_if_x_then` operator is transferred as an `IF CONDITIONAL` frame; its ARG2 event is the CONDITION and its ARG1 event is the RESULT, each resolved through qeq constraints. The ERG `_because_x` operator produces a directed `CAUSE` connection from its ARG2 cause event to its ARG1 effect event. Both endpoints must resolve to distinct event frames; the translator does not infer causation from event order or co-occurrence. The ERG `_before_x_h`/`_after_x_h` operators are transferred as a directed `BEFORE` connection from the adjunct event (ARG2) to the matrix event (ARG1), with both handle arguments resolved through qeq constraints. The `_before_p_state`/`_after_p_state` and `_before_p`/`_after_p` variants are also recognized; an adjunct nominalization is followed through its qeq-linked event. Both endpoints must resolve to distinct event frames. This records the temporal ordering only and never implies causation. Events are never linked merely because they occur in the same sentence. Past and future tense are represented as MODIFIER=PAST and MODIFIER=FUTURE; present and untensed embedded events are unmarked. The CBit draft and canonical CBit formats have an independent MODALITY component, but ACE/MRS extraction of English modal constructions is not implemented yet.

Negation, unsupported tense, unresolved pronouns, extra event roles, event structures without an unambiguous supported link, modal constructions not yet transferred, and other untransferred relations cause abstention with NEEDS_REVIEW. The current ERG/MRS transfer does not resolve pronoun antecedents: a pronoun variable is not treated as identical to a nearby noun variable, and proximity or plausibility is not sufficient evidence of coreference. This is intentional: a partial tuple must not be presented as a complete translation when relevant meaning was discarded.

Use --debug to inspect candidate parses, MRS, DMRS, and transfer warnings. Use --json PATH to save the structured diagnostic output. The default translation path considers the highest-ranked ACE parse; debug output exposes additional candidates rather than silently selecting a lower-ranked reading.

## Relationship to existing Eru language code

This path is separate from eru.language and eru.semantics. Those packages use Eru's own seed/learned grammar and compositional analysis. The ACE/ERG path uses MRS/DMRS as its parser-facing representation. They should not be merged until a concrete adapter contract is specified and tested.

## Relationship to canonical CBits

The translator's padded-string CBit is a draft output contract. It is not the same class as the canonical role-bearing CBit/Proposition in eru.knowledge.core.semantic_core. Keep the boundary explicit. Conversion and knowledge promotion require a separate validation and evidence policy.

## Dataset discipline

The benchmark and corpus files are not interchangeable. In particular, rows marked as hold-out must remain excluded from rule extraction and tuning. Build explicit, testable transfer rules from reviewed non-hold-out examples, record their provenance, and preserve independent evaluation sets.


## Current ELR adapter coverage

The ACE/ERG adapter now retains MRS top/index handles, all handle constraints, and native predication labels/arguments in a namespaced `ACE_ERG_MRS` extension. These parser-specific values are retained for later scope analysis but are not reinterpreted as ELR semantic relationships.

The adapter also distinguishes a pronoun mention from a resolved referent: the mention is preserved, but its discourse reference remains `UNRESOLVED` unless a separate resolution source is supplied. Quantifier EPs such as `pronoun_q` are not misclassified as entity mentions.

Semantic argument roles are assigned only through explicit lexical-frame mappings. The initial reviewed ACE/ERG mappings are limited to `_chase_v_1` and `_give_v_1`; other ARG positions remain namespaced analyzer positions. Callers may supply additional exact-predicate mappings after review. This is not a general ARG1/ARG2 subject/object rule.


## ELR-to-CBit formatting

`eru.translation.elr_to_cbit.format_interpretation()` is the parser-independent formatter boundary. It consumes one normalized ELR interpretation and returns either one validated `CBitInput` or a `NEEDS_REVIEW` report. It never chooses among alternative interpretations. The companion `format_sentence()` returns one independent result for every analyzer interpretation, preserving competing parses without ranking them.

The formatter requires exactly one complete clause and one explicitly classified event predicate. Subject/object roles must already be normalized to the `ELR_CORE` namespace; it never treats `ARG1` or `ARG2` as universal semantic roles. It supports at most one predicate-dependent argument plus the current CBitInput modifier, frequency, and prevalence fields. It rejects unresolved entity references, unsupported predicates, questions, unrepresented aspect/modality, multiple event frames, and other content that would otherwise be lost.

A successful result is a draft `CBitInput`, not a proposition, evidence record, derivation, assessment, or knowledge-status change. Application code remains responsible for deciding whether a user's utterance should be recorded as testimony and for passing the payload through the Reasoning workspace's own policies. The original ELR remains the loss-preserving linguistic record in every case.
