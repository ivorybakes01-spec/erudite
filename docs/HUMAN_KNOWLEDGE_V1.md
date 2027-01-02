# Human Knowledge v1

## Scope

Human Knowledge v1 is the first source-backed CBit catalog aimed at human
psychology and moral understanding. It contains **46 manually authored CBit
claims** linked to **15 exact source pages** from three publishers/reference
collections.

| Area | Claims |
|---|---:|
| Personality and individual differences | 11 |
| Motivation | 4 |
| Emotion | 4 |
| Social behaviour and conformity | 7 |
| Relationships | 4 |
| Lifespan development | 1 |
| Normative ethics, virtue, metaethics, moral emotions | 15 |
| **Total** | **46** |

The initial batch covers introductory concepts, not a complete model of
humanity. It does not yet contain a public-person biography corpus, a complete
moral psychology model, or a broad cross-cultural ethnographic dataset.

## Source coverage

### OpenStax / Rice University — Psychology 2e

The following section pages provide introductory psychology references:

- [9.1 What Is Lifespan Development?](https://openstax.org/books/psychology-2e/pages/9-1-what-is-lifespan-development)
- [10.1 Motivation](https://openstax.org/books/psychology-2e/pages/10-1-motivation)
- [10.4 Emotion](https://openstax.org/books/psychology-2e/pages/10-4-emotion)
- [11.1 What Is Personality?](https://openstax.org/books/psychology-2e/pages/11-1-what-is-personality)
- [11.4 Learning Approaches](https://openstax.org/books/psychology-2e/pages/11-4-learning-approaches)
- [11.7 Trait Theorists](https://openstax.org/books/psychology-2e/pages/11-7-trait-theorists)
- [12.1 What Is Social Psychology?](https://openstax.org/books/psychology-2e/pages/12-1-what-is-social-psychology)
- [12.4 Conformity, Compliance, and Obedience](https://openstax.org/books/psychology-2e/pages/12-4-conformity-compliance-and-obedience)
- [12.7 Prosocial Behavior](https://openstax.org/books/psychology-2e/pages/12-7-prosocial-behavior)

OpenStax Psychology 2e is licensed CC BY-NC-SA 4.0. The catalog records
original, concise factual propositions rather than copying textbook prose.
Attribution and share-alike conditions must be respected for adapted material.

### American Psychological Association

- [Personality](https://www.apa.org/topics/personality) — overview definition
  and factors shaping personality.

### Stanford Encyclopedia of Philosophy

- [Virtue Ethics](https://plato.stanford.edu/entries/ethics-virtue/)
- [Deontological Ethics](https://plato.stanford.edu/entries/ethics-deontological/)
- [Moral Theory](https://plato.stanford.edu/entries/moral-theory/)
- [Moral Relativism](https://plato.stanford.edu/entries/moral-relativism/)
- [Moral Phenomenology](https://plato.stanford.edu/entries/moral-phenomenology/)

The philosophy references are used to represent theories and distinctions,
not to assert that one ethical framework is universally correct. Their prose
is not copied into the CBit corpus.

## Representation and import

Implementation: `eru/knowledge/core/human_knowledge.py`

Public lazy exports:

- `human_knowledge_v1()`
- `human_knowledge_sources()`
- `validate_human_knowledge()`
- `load_human_knowledge(interface)`

Each entry contains:

- one simple CBit triple with an explicit context scope;
- a domain and topic;
- an epistemic kind (definition, empirical summary, theoretical model,
  normative framework, or metaethical position);
- an explanatory audit statement and scope note;
- one or more exact source-page references.

Every source page is represented by a document origin. Evidence is recorded
with `EvidenceOrigin.DOCUMENT`, a publication identity, an underlying
document-origin ID, and two `DERIVED_FROM` provenance relations. Source identity
is initially `UNKNOWN`; identifying a publication does not establish that
every claim in it is true.

The import uses `observe` plus direct documentary evidence creation. It does
not call `assert_cbit`, establish knowledge, activate rules, or derive new
propositions. Re-import reuses existing evidence, source records, origin
records, and provenance links.

The per-evidence confidence value (currently 0.8) is a curation heuristic, not
a calibrated probability. It must not be interpreted as a truth score.

## Known limitations and next work

- The 46 claims are an introductory seed, not comprehensive human knowledge.
- Several claims have only one secondary source. Contested or high-consequence
  claims need independent corroboration and explicit disagreement records.
- Moral psychology, moral development, empathy, care ethics, relationships,
  attachment concepts, culture, institutions, and social history need further
  source-backed expansion.
- Public biography needs identity disambiguation, source-specific claims, and
  disputed-attribution support before bulk import.
- The catalog does not use WordNet or ConceptNet as a substitute for human
  world knowledge. WordNet remains a lexical graph; ConceptNet remains an
  optional assertion index.
- The catalog is not yet connected to automatic retrieval in the cognitive
  runtime. Import and retrieval remain separate tasks.

Focused tests are in `tests/knowledge/test_human_knowledge.py`. They cover
CBit parser validation, required sources, provenance links, no automatic
promotion, invalid-catalog refusal, and idempotent re-import.
