# Human Knowledge Expansion Roadmap

## Why the current knowledge base feels thin

The existing resources have different jobs and should not be treated as one
general knowledge source:

- Open English WordNet 2025 is compiled into approximately 314,540 native
  CBits. It supplies lexical senses and semantic relations. It is useful for
  word/concept structure, but it is not a broad, evidence-backed account of
  human behaviour, personality, ethics, relationships, or society.
- ConceptNet is an optional English assertion index. It is not automatically
  loaded into SemanticCore as established knowledge; selected assertions must
  be reviewed and imported. Its weights and source URLs are not a substitute
  for claim-level evaluation.
- The current general-world catalog contains 316 introductory claims and the
  humanities catalog contains 433. Both are manually authored CBits, but their
  imports currently attach broad catalog-level testimony rather than a distinct
  documentary provenance chain for every source-backed claim.

The immediate gap is therefore not merely the number of words or concepts. Eru
needs more **world knowledge represented directly as CBit propositions**, with
claim-level sources, scope, uncertainty, and disagreement preserved.

## Design rules

1. **CBit is the knowledge representation.** Entries are manually authored as
   CBit structures. No English-to-CBit model, ACE, ERG, MRS, or automatic
   translation pipeline is part of this work.
2. **A source is not truth.** Importing a source creates supporting evidence
   and provenance links. It does not establish a proposition, promote its
   status, or activate inference rules.
3. **Claim-level provenance.** Every entry identifies one or more exact source
   pages and section locators. Evidence records link to both a publication
   identity and a specific document origin.
4. **Different epistemic kinds stay different.** Empirical findings,
   definitions, theoretical models, normative frameworks, historical claims,
   and cultural observations must not be blended into one undifferentiated
   category.
5. **Moral theories are represented as theories.** Consequentialism,
   deontology, virtue ethics, care ethics, relativism, and other positions are
   described with their own scope. Eru must not encode one contested moral
   framework as universally established fact.
6. **Culture and context matter.** A claim about a particular society, era,
   group, or institution must carry that scope. Avoid converting local norms
   into universal claims about humanity.
7. **No personality diagnosis from isolated behaviour.** General personality
   knowledge describes research constructs. Claims about identifiable people
   require their own reliable sources and must not be inferred from a few
   actions.
8. **Preserve contradictions.** Conflicting sources and theories remain
   separate, inspectable evidence. No majority vote or repeated-source count
   silently settles a dispute.

## Initial Human Understanding domains

| Domain | Intended coverage |
|---|---|
| Personality | Traits, individual differences, development, context, personality models |
| Emotion | Emotional components, appraisal, regulation, cultural variation |
| Motivation | Goals, intrinsic/extrinsic motivation, self-efficacy, social motives |
| Social behaviour | Norms, roles, conformity, cooperation, conflict, group behaviour |
| Relationships | Friendship, trust, reciprocity, attachment concepts, family and community |
| Moral psychology | Moral emotions, moral judgement, empathy, moral development, disagreement |
| Ethics | Normative theories, virtues, duties, consequences, care, rights, metaethics |
| Human development | Lifespan development, learning, cognition, identity, social development |
| Culture and society | Institutions, customs, social structures, cultural variation |
| People and biography | Publicly documented people, actions, roles, contributions, disputed accounts |

The first batch now covers personality measurement, introductory psychology
from the CC BY 4.0 Psychology - H5P Edition, historical psychology from
William James and Charles Darwin, Aristotle's account of friendship, and
ethical frameworks as argued by Mill, Kant, and Aristotle. Historical theories
are attributed to their authors rather than presented as modern consensus.
Later batches must add newer empirical research, culture, institutions, and
carefully sourced public biography.

## Source policy

The initial source set is deliberately restricted to resources with explicit
public-domain or permissive reuse statements:

- The BCcampus Psychology - H5P Edition is CC BY 4.0 except where otherwise
  noted. Only text-section facts are paraphrased; no images, H5P activities,
  or third-party materials are copied.
- The International Personality Item Pool states that its items and scales are
  public domain; no questionnaire items are copied.
- NIH's IPIP NEO Common Data Elements page lists the instrument copyright as
  "No"; the catalog records the instrument description, not its items.
- Carnegie Mellon's IPIP Big-Five Factor Markers page identifies the measure as
  public domain.
- The Project Gutenberg editions of William James, Charles Darwin, John Stuart
  Mill, Immanuel Kant, and Aristotle are identified as public domain in the
  United States. Their original texts are summarized in new CBit propositions,
  not copied. Verify jurisdiction-specific status before distribution outside
  the United States.

Sources that explicitly prohibit ingestion into AI offerings, or whose reuse
terms are incompatible with the intended project, are excluded from the
imported catalog unless written permission is obtained. In particular, the
later OpenStax Psychology 2e edition is excluded because its preface contains
an explicit AI-ingestion restriction; the CC BY 4.0 H5P edition is a distinct
adaptation of the first edition.

Every imported source identity remains UNKNOWN unless the source identity is
independently verified. Source identity verification and claim truth are
separate questions.

## Acceptance criteria for the human-knowledge importer

- Each claim is an explicit CBitInput and passes the existing CBit parser.
- Each claim has at least one registered source page and exact locator.
- Each evidence item records EvidenceOrigin.DOCUMENT, a source identity, and
  an underlying document origin.
- Provenance relations connect evidence to its source and document origin.
- Re-import is idempotent: no duplicate evidence or provenance links.
- Every entry has an epistemic kind, scope, and explanatory audit statement.
- Invalid source references, empty claims, duplicate IDs, and invalid CBits are
  rejected before import.
- Import does not call assert_cbit, promote knowledge status, or create rules.
- Tests verify evidence/source/origin links, replay-safe import, and the
  distinction between supported evidence and established knowledge.

## Persistent backlog

- [ ] Expand the first human-knowledge batch beyond introductory psychology
      into relationships, development, culture, institutions, and moral
      psychology.
- [ ] Add multiple independent sources for contested or high-consequence claims.
- [ ] Add source-specific disagreement and supersession handling without
      deleting older evidence.
- [ ] Build a source-backed public-person biography schema with identity
      disambiguation and disputed-attribution support.
- [ ] Audit current general and humanities catalogs for claim-level source
      coverage; migrate them without losing proposition identity or history.
- [ ] Connect knowledge retrieval to the CBit cognitive runtime while keeping
      retrieval evidence distinct from accepted conclusions.
- [ ] Add held-out human-knowledge benchmarks that measure retrieval,
      contradiction handling, scope preservation, and refusal—not just the
      number of imported CBits.

## Current implementation status

The CBit communication runtime is implemented and its latest GitHub Actions
run passed. Human Knowledge v1 now contains 188 CBit claims and 51 exact source
pages from 13 publication identities. Every claim is manually authored as a
CBit, scoped, assigned an epistemic kind, and linked to one or more document
origins. The catalog includes introductory psychology, learning, memory, cognition,
culture, social groups, family, power, interpersonal communication,
self-perception, listening, conflict, friendship, and several competing
ethical frameworks. The CBit-only interactive shell loads it by default;
other EruditeRuntime clients can opt in. Runtime tests cover exact-context
retrieval and confirm that unscoped queries do not cross into scoped claims.

The 188-claim catalog contains 51 exact source pages from 13 publication
identities. The interpersonal-communication expansion adds 33 claims from 10
chapter pages whose individual page metadata explicitly identifies CC BY 3.0.
The 48-case CBit retrieval benchmark passed 48/48 cases in GitHub Actions on
commit b2c5769e2cfaf6d3635f7de7b930035e29810152. That run passed 76 focused
tests and 2,049 full-suite tests (14 optional skips). A subsequent runtime
integration commit b4be79516b5b7f7a1fa628b8b71157531e809f28 also passed the
same focused and full suites.

The benchmark checks exact retrieval, context-scoped open-slot queries,
unknown results, malformed-query refusal, and workspace immutability. It
covers listening, self-perception, self-disclosure, emotion communication,
conflict, friendship, and family communication as well as the earlier
psychology, social, and ethical domains. It remains a visible regression set,
not a hidden holdout or a natural-language understanding evaluation.

Keep the limitations and backlog above open; 188 claims are a broader seed,
not comprehensive human knowledge. The next knowledge expansion needs more
independent source families and deeper coverage of moral psychology,
institutions, cross-cultural perspectives, and everyday practical knowledge.
