# Human Knowledge v1

## Scope

Human Knowledge v1 is the first source-backed CBit catalog for personality
measurement, historical psychology, friendship, and ethical theory. It contains
**36 manually authored CBit claims** linked to **9 exact source pages**.

| Area | Claims |
|---|---:|
| Personality measurement | 9 |
| Habit and will (historical psychology) | 7 |
| Emotion (historical theories) | 5 |
| Friendship (Aristotle) | 5 |
| Ethical frameworks (Mill, Kant, Aristotle) | 10 |
| **Total** | **36** |

This is a small foundation, not a complete account of humanity. It does not yet
contain a modern, broad social-psychology corpus, a comprehensive moral
psychology model, or a public-person biography database.

## Source policy

The catalog deliberately uses sources whose reuse status is explicit and
compatible with a source-backed knowledge base. It avoids importing content
from sources that prohibit ingestion into AI offerings or have reuse
restrictions incompatible with the intended project.

### Public-domain personality measurement references

- [International Personality Item Pool](https://ipip.ori.org/) — its site
  states that its items and scales are public domain. No questionnaire items
  are copied into Eru.
- [NIH: International Personality Item Pool NEO](https://www.nih.gov/node/21486)
  — instrument description identifies a 120-item self-report questionnaire
  assessing the Big Five; the page lists copyright as “No”.
- [Carnegie Mellon: IPIP Big-Five Factor Markers](https://www.cmu.edu/common-cold-project/measures-by-study/psychological-and-social-constructs/personality-measures/big-five-personality-factors.html)
  — describes the five dimensions and identifies the measure as public domain.

### Public-domain primary texts

Project Gutenberg identifies the following original works as public domain in
the United States. The catalog records original summaries, not copied passages.
Check jurisdiction-specific status before distribution outside the United
States.

- [William James, The Principles of Psychology, Volume 1](https://www.gutenberg.org/ebooks/57628)
  — habit and the self.
- [William James, The Principles of Psychology, Volume 2](https://www.gutenberg.org/ebooks/57634)
  — emotion, instinct, and will.
- [Charles Darwin, The Expression of the Emotions in Man and Animals](https://www.gutenberg.org/ebooks/1227)
  — historical comparative account of emotional expression.
- [John Stuart Mill, Utilitarianism](https://www.gutenberg.org/ebooks/11224)
  — utilitarian moral theory.
- [Immanuel Kant, Fundamental Principles of the Metaphysic of Morals](https://www.gutenberg.org/ebooks/5682)
  — duty and the categorical imperative.
- [Aristotle, The Nicomachean Ethics](https://www.gutenberg.org/ebooks/8438)
  — virtue, practical wisdom, happiness, and friendship.

## Important epistemic distinction

Several psychology claims in this first batch are explicitly marked as
historical theories. James's account of emotion and Darwin's account of
emotional expression are not presented as settled modern consensus. The
Mill, Kant, and Aristotle entries record what those philosophers argued;
they do not assert that their ethical frameworks are universally correct.

The IPIP entries describe instruments and dimensions. They do not diagnose
people, turn trait scores into identities, or infer personality from isolated
behaviour.

## Representation and import

Implementation: eru/knowledge/core/human_knowledge.py

Public lazy exports:

- human_knowledge_v1()
- human_knowledge_sources()
- validate_human_knowledge()
- load_human_knowledge(interface)

Each entry contains:

- one simple CBit triple with an explicit context scope;
- a domain and topic;
- an epistemic kind (definition, measurement description, historical theory,
  or normative framework);
- an explanatory audit statement and scope note;
- one or more exact source-page references.

Every source page is represented by a document origin. Evidence is recorded
with EvidenceOrigin.DOCUMENT, a publication identity, an underlying
document-origin ID, and two DERIVED_FROM provenance relations. Source identity
is initially UNKNOWN; identifying a publication does not establish that
every claim in it is true.

The import uses observe plus documentary evidence creation. It does not call
assert_cbit, establish knowledge, activate rules, or derive new propositions.
Re-import reuses existing evidence, source records, origin records, and
provenance links.

The per-evidence confidence value (currently 0.8) is a curation heuristic, not
a calibrated probability. It must not be interpreted as a truth score.

## Known limitations and next work

- The 36 claims are a deliberately small first batch.
- The historical psychology entries need to be supplemented with modern,
  permissively licensed or public-domain empirical research.
- Motivation, emotion regulation, social behaviour, cooperation, conflict,
  relationships beyond Aristotle's account, development, culture, institutions,
  and moral psychology need substantial expansion.
- Care ethics, rights theories, metaethics, moral development, and cultural
  variation need additional sources that permit reuse.
- Public biography needs identity disambiguation, source-specific claims, and
  disputed-attribution support before bulk import.
- The catalog does not use WordNet or ConceptNet as a substitute for human
  world knowledge. WordNet remains a lexical graph; ConceptNet remains an
  optional assertion index.
- The catalog is not yet connected to automatic retrieval in the cognitive
  runtime. Import and retrieval remain separate tasks.

Focused tests are in tests/knowledge/test_human_knowledge.py. They cover
CBit parser validation, source completeness, provenance links, no automatic
promotion, invalid-catalog refusal, and idempotent re-import.
