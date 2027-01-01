# ConceptNet quality and adjudication policy

## Preservation

The `assertions` table is the immutable imported source layer. It retains the
canonical assertion URI, the exact source relation URI, endpoints, derived
query predicate, original endpoint URIs, source weight, and full source
metadata JSON. Quality review never rewrites or deletes this layer.

## Separate dimensions

- `source_weight` is the numeric weight supplied by ConceptNet. It is not a
  truth score, probability, confidence, or reliability rating.
- `source_reliability` is a categorical provenance profile (for example,
  community-contributed, lexical resource, ontology, or unknown). It is not a
  measured accuracy score and never promotes an assertion.
- `adjudication_status` begins as `NOT_ADJUDICATED`.
- `truth_status` begins as `UNVERIFIED_SOURCE_ASSERTION`.

Unknown source families remain `UNKNOWN`; no reliability is guessed.

## Automated checks

The first audit version flags self-references, self-links for selected
irreflexive relations, identical-normalised-term antonyms, redundant
self-synonyms, distinct-from self-links, and pairs simultaneously asserted as
synonyms and antonyms. These are review signals, not automatic rejections.
Polysemy, differing senses, and source-specific semantics can explain apparent
conflicts.

The `review_queue` contains flagged assertions and preserves all flag reasons.
Review status is separate from adjudication; resolving a queue item does not
approve its claim.

## Approval boundary

`ConceptNetEnglish.approved_assertions()` returns only records explicitly
marked both `APPROVED` and `VERIFIED`. The ingestion and quality-audit paths
never set those values. Until a separate human adjudication process changes
both fields, the approved result is empty. Ordinary `lookup()` remains a
source-assertion lookup and visibly labels each result unverified.

## Limits

These rules catch structural and selected semantic anomalies; they cannot
determine general factual truth. A clean assertion still requires source
assessment and, where appropriate, independent corroboration.
