# Eru semantic dataset: Phase 1 contract

Phase 1 defines the record and grading contract. Importing
`eru.knowledge.core.semantic_dataset` does not generate examples.
`phase1_hand_checked_examples()` returns a small curated test fixture, not a
training corpus. The Phase 2 generator and generated corpus are documented in
[SEMANTIC_DATASET_PHASE2.md](./SEMANTIC_DATASET_PHASE2.md).

## Record structure

Every `DatasetRecord` has an ID, English surface sentence, exactly one
`CommunicativeAct`, a `CanonicalGraph`, and a `ReifiedStatement`. `ID` identifies
the record, not its meaning. `SemanticExpression` optionally provides the
compositional semantic form; it is required for nested/logical structures that
cannot be faithfully represented by one flat triple. Its property-graph
projection and root reification are deterministic and validated against it.

Expression arguments are ordered. `AND`, `OR`, and `AMBIGUOUS` are commutative
and their proposition operands are sorted for canonical comparison. `NOT`,
tense/aspect wrappers, and proposition-level modal uses are unary and require a
nested expression. `CAN`, `MAY`, `MIGHT`, `MUST`, `SHOULD`, and `WILL` also
retain their relation form when supplied with two or more arguments. Other
supported relations accept two or more ordered arguments, allowing n-ary
predicates without flattening them. Unknown operators and malformed arities are
rejected. Nesting is limited to 64 levels to keep serialization and graph
projection bounded. `AFTER(A, B)` canonicalizes to `BEFORE(B, A)`;
`BEFORE` and `AFTER` are therefore one temporal relation with inverse argument
order.

`AMBIGUOUS(reading1, reading2, ...)` is a distinct, commutative expression for
multiple plausible readings; its operands must be proposition expressions and
must match the record's explicit `alternatives`. It is not a disjunction asserted
about the world and cannot be replaced by one selected reading. A nested
`AMBIGUOUS` node carries its alternatives structurally; the record-level
`ALTERNATIVE_EXPRESSIONS` field mirrors a root ambiguity only.

An example expression is serialized as:

```json
{
  "operator": "BELIEVES",
  "arguments": [
    {"entity": "alice"},
    {
      "operator": "HAS",
      "arguments": [{"entity": "mars"}, {"entity": "life"}]
    }
  ]
}
```

Binary relations retain their direct property-graph edge. A nested proposition
is additionally represented by a `PROPOSITION` node whose `operator` property
and position-bearing `ARGUMENT` edges expose its predicate and ordered operands.
Unary and logical expressions use the same proposition-node form, plus the
operator edge where applicable. These nodes use deterministic
`expression_<digest>` IDs; the IDs are references, not semantic content.
Reified subject/predicate/object identify the expression root; compound roots
use deterministic proposition references as documented by
`expression_reified_fields()`. Validation requires the graph to match the
expression projection exactly and rejects entity IDs that collide with reserved
proposition references.

## Identity and normalization

Entity IDs are dataset-local lexical references, not global real-world identity.
Text is case-folded, punctuation is reduced to token separators, and leading
articles `a`, `an`, and `the` are removed. Plurals, proper names, pronouns,
possessives, and demonstratives are retained: number or reference resolution
must not be guessed away by string normalization. Thus `a bee`, `The bee`, and
`BEE` share an ID; `bee` and `bees`, `this book` and `that book`, and `she` and
`he` do not. Distinct real-world entities with the same name require future
contextual IDs and are not disambiguated by this Phase 1 lexical rule.

Relation normalization uses a small explicit synonym set. It does not infer
synonymy from substring matches. `is able to` and `can` normalize to `CAN`;
`loves` remains distinct from `likes`, `supports` from `has`, and `teaches`
from `knows`.

Negation is explicit (`NOT` or a reified `negation` value); modal and temporal
operators/metadata remain distinct. Wh-question variables use `?role` IDs and
are preserved in the graph. Yes/no questions keep their proposition and differ
by communicative act. Commands use an action expression with
`CommunicativeAct.COMMAND` and imperative modality; they are not assertions
that the action occurred. `OTHER` is a separate act and does not imply a
proposition about the world.

Ambiguous records can carry multiple distinct `SemanticExpression` alternatives
and an ambiguity label. A `CONFLICTED` record requires at least two alternatives.
No alternative is silently selected as fact.

## Equivalence and grading

`SemanticCanonicalizer.semantic_equivalence_key()` excludes record IDs and
English wording, but includes communicative act, normalized semantic content,
context, negation, modality, temporality, ambiguity, and alternatives. A simple
flat relation and the same expression-backed relation share one meaning key.
It ignores graph/node/edge ordering and mapping-key order; preserves ordered
predicate arguments; sorts `AND`/`OR`/`AMBIGUOUS` operands; and normalizes
inverse temporal relations. Known provenance, source, confidence, evidence, and
status fields do not define semantic identity. The grader still checks expected
metadata and rejects graph/reification disagreements.

`SemanticGrader.grade(expected, predicted)` first validates both records, then
reports structure validity and semantic correspondence separately, followed by
act, entities, relations, graph topology, reification, negation, modality,
temporality, question variables, and ambiguity. Its `status` distinguishes
`MATCH`, `ALTERNATIVE`, `INCOMPLETE`, `MISMATCH`, `INVALID`, and `UNSUPPORTED`.
An `ALTERNATIVE` is accepted only when the predicted expression is an explicitly
listed reading, including when that reading is nested inside a belief or other
operator; an unlisted reading is rejected.
`SemanticGrader.semantic_equivalent()` remains strict canonical equivalence, so
an accepted alternative is not mistaken for an identical proposition.
Predicted unresolved variables or an incomplete subset of an expected
ambiguity are reported as `INCOMPLETE`, never as a match.

A structural pass is not proof that the English sentence matches its
annotation: the expected record must be hand-checked or independently
human-reviewed. Phase 1 fixtures test these English-to-structure pairings
explicitly; the grader itself is a deterministic structure comparator, not an
English parser or an LLM judge.

## Leakage-safe splits

`split_dataset()` validates records and requires unique record IDs, then uses
union-find grouping: records with the same semantic content are kept together
even across communicative acts and across flat/expression encodings. Records
sharing an explicit `paraphrase_group` are also joined transitively.
Deterministic hash ordering (including the seed) assigns whole groups to train,
validation, or test. Ratios are approximate when groups are uneven; no group is
divided to hit a target count. Held-out lexical/template families still need to
be deliberately authored for the future full dataset.

## Phase 1 boundary

The current representation supports ordered binary and n-ary relations, nested
propositions, conjunction/disjunction, unary negation and modal/tense/aspect
operators, variable slots, ambiguity alternatives, and metadata. It does not
provide an English parser, automatic word-sense or coreference resolution,
generalized quantifier semantics, named role schemas for arbitrary n-ary
predicates, or proof that a human-authored English annotation is correct.
Unsupported constructions must be reviewed and modeled before being added to
generated data. The Phase 2 templates intentionally omit conditionals and
other unsupported constructions.
