# Legacy CBit annotation conventions

> Historical annotation reference. Its component-count, modifier, frequency, prevalence, and frame rules do not define the current canonical CBit contract. Use the [current CBit rulebook](../CBIT_RULEBOOK.md) and [canonical model reference](../ERU_BETA_TRIPLES.md) for current behavior. The original text is preserved below for dataset and research history.

---

# CBIT Annotation Conventions and Spec Gaps

## Rules Applied

### 1. Tuple Format
- CBits use parenthesized tuple format: `(SUBJECT PREDICATE OBJECT [FOURTH=ROLE:VALUE] [MODIFIER=VALUE] [FREQUENCY=VALUE] [PREVALENCE=VALUE])`
- Sizes: TRIPLE(3), QUAD(4), PENTA(5), HEXA(6), HEPTA(7)
- Components beyond the core 3 are optional and omitted when absent (never padded)

### 2. Component Rules
- **Subject**: Exactly one per CBit. In passives, the `by`-agent becomes the subject.
- **Predicate**: Normalized to supported lemma (e.g., `drinking`→`DRINK`, `fed`→`FEED`). Unfamiliar words kept as-is without claiming knowledge.
- **Object**: Required. For intransitive events, use `NOTAPPLICABLEPARTCBIT` as the third component — it is structural, not a participant.
- **Fourth component**: At most one, predicate-dependent. Include role when known (`FOURTH=RECIPIENT:NAME`, `FOURTH=SOURCE:NAME`, `FOURTH=RESULT_COLOR:COLOR`, `FOURTH=SEASON:WINTER`). Unknown roles → `PREDICATE_DEPENDENT` and ambiguous.
- **Modifier**: At most one. Supported values: `PAST`, `FUTURE`, `PROGRESSIVE`, `NEGATED`. Tense alone is not a second `TIME` frame.
- **Frequency**: At most one. Qualitative labels: `SOMETIMES`, `OCCASIONALLY`, `RARELY`, `OFTEN`, `FREQUENTLY`, `USUALLY`, `ALWAYS`, `NEVER`. Not calibrated percentages; `ALWAYS` ≠ universal quantification.
- **Prevalence**: At most one. Qualitative labels: `MOSTLY`, `MAINLY`, `PREDOMINANTLY`. Not confidence scores; does not imply frequency, and frequency does not imply prevalence.

### 3. Frame Wrapper (canonical output)
- `ACT`: one of `ASSERTION`, `QUESTION`, `CORRECTION`, `EXPLANATION`
- `FRAMES`: numbered `FRAME 1` through `FRAME n` (max 4), each containing one parenthesized CBit
- `CONNECTIONS`: typed links between frames. One `FROM`, one `ROLE`, one `TO` per link. No self-links or duplicates.
- Link roles: `CONTENT`, `RELATIVE`, `COORDINATION`, `CAUSE`, `CONDITION`, `RESULT`, `TIME`, `PROPERTY_OF`, `RELATION_OF`

### 4. Metadata (not in tuple)
- **Polarity**: `POSITIVE` or `NEGATIVE`. `NEGATIVE` does not create the matching positive fact. At tuple level, negation can also use `MODIFIER=NEGATED`.
- **Scope**: `INDIVIDUAL` (one specific thing) or `KIND` (kind/category). Claims in different contexts do not combine.
- **Quantification**: `NONE` or `GENERIC`. Not represented in the tuple itself; conveyed via metadata.
- **Context**: Exact scope label (e.g., `story-17`). Annotated in the `ACT` section, not as a tuple component.

### 5. Question Formation
- `ACT: QUESTION` with `?` replacing missing slot(s)
- Can leave multiple slots open: `(? IS_A ?)`, `(? ? ?)`
- `UNKNOWN` means no match, not `false`

### 6. Negation Handling
- Tuple-level: `MODIFIER=NEGATED`
- Proposition-level: `NEGATIVE` polarity
- `NOT (...)` notation is from the older interactive shell, not the CBit tuple format itself.

### 7. Wh-Questions
- Replace component(s) with `?`
- Can leave multiple slots open: `(? IS_A ?)`, `(? ? ?)`

### 8. Quantifier Representation
- Universal/Existential: represented via metadata (scope/KIND), not in the tuple
- Cardinal numbers: `AMOUNTNUM` property frame (e.g., `DOG AMOUNTNUM THREE`)
- Prevalence: `MOSTLY`, `MAINLY`, `PREDOMINANTLY` (qualitative majority)
- Negative determiners (`no dog`) and negative quantifier scope: **UNSUPPORTED** (spec gap)
- "Few" quantifier: **UNSUPPORTED** (not in prevalence vocabulary)

### 9. Coordination
- Use COORDINATION links between frames
- Maintain clause order from source sentence
- Exclusive vs. inclusive disjunction (`either...or`) not distinguished
- Nested/or scope not distinguishable in CBit grammar (spec gap)

### 10. Possessives
- Possessive 's: decomposed into `MARIA HAS DOG` + `DOG SLEEP` (two independent assertions)
- No explicit coreference link between frames beyond shared entity names
- `of`-possessive: `NEIGHBOR HAS DOG` + `DOG BARK`

### 11. Relative Clauses
- Subject relative: RELATIVE link from relative frame to main frame's subject endpoint
- Object relative: RELATIVE link from relative frame to main frame's object endpoint
- Non-restrictive vs. restrictive distinction not represented
- Nested relatives: multiple RELATIVE links chained
- Reported speech: CONTENT link from belief frame to reported proposition frame

### 12. Time and Tense
- Modifier: `PAST`, `FUTURE`, `PROGRESSIVE`, `NEGATED`
- Explicit time adjuncts: represented as separate `TIME` frames linked to event
- `FUTURE` records tense; separately expressed time adjuncts (e.g., `YESTERDAY`, `BEFORE_NOON`) are their own `TIME` frames
- Past perfect (`had finished`): approximated as `PAST` since no perfect aspect component exists
- No perfect aspect component in the grammar

### 13. Comparatives and Degree
- Comparative adjectives (`taller than`, `faster than`): **UNSUPPORTED** (no comparative component in grammar)
- Degree adverbs (`very`, `too`): **UNSUPPORTED**
- Too...infinitive construction: **UNSUPPORTED**
- Multiplicative comparison (`twice as much as`): **UNSUPPORTED**
- 'Fewer than': approximated as `AMOUNTNUM FIVE` (says exactly 5, not "fewer than 5")

### 11. Quantifier Scope
- Universal quantifier (`every`): represented via metadata, not in tuple
- Existential quantifier (`some`): represented via metadata
- Negative quantifier scope (`no teacher`, `not every`): **UNSUPPORTED** (spec gap)
- Partitive (`fewer than five`): approximated as `AMOUNTNUM FIVE` (loses the "fewer than")
- Distributive vs. collective: not distinguishable in CBit grammar (spec gap)

### 12. Possessives
- Possessive 's: decomposed into `MARIA HAS DOG` + `DOG SLEEP` (two independent assertions)
- No explicit coreference link between frames beyond shared entity names
- `of`-possessive: `NEIGHBOR HAS DOG` + `DOG BARK`

### 13. Verb Forms
- `BELIEVES`: used as belief predicate with CONTENT link
- `SAY`: used as reported speech predicate with CONTENT link
- `OWN`: used for possession relations
- Spatial predicates: `AT` (location), `ON` (spatial preposition)

### 12. Naming Conventions
- Labels: UPPERCASE, letters/digits/underscores only
- Multiword concepts: underscores (e.g., `ICE_CREAM`, `RESULT_COLOR`)
- Do not silently replace unusual source words with familiar guesses
- Predicate lemmas where mapping is supported; participant labels preserve expressed surface value

### 13. Frame Limits
- Maximum 4 frames per sentence
- Maximum 7 components per CBit tuple
- No repeated roles within a CBit

## Spec Gaps (Sentences Marked UNSUPPORTED)

The following sentence categories cannot be fully represented in the CBit grammar. Each entry documents the specific gap:

### Quantifier Scope Gaps
- **ID 9**: "Nobody saw the accident" — Negative quantifier subject "nobody" (no person) cannot be represented; conflates quantification with negation
- **ID 29**: "No dog barks" — Negative determiner "no dog" (no dog at all) cannot be represented; `MODIFIER=NEGATED` would mean "a dog does not bark" (different meaning)
- **ID 87**: "Not every dog that barks bites" — Negated universal quantifier cannot be represented
- **ID 89**: "Tom did not eat any of the apples that Maria bought" — NPI "any" not separately representable; partitive "of the" not representable
- **ID 86 (Reading 1 & 2)**: "Every student read a book that no teacher recommended" — Negative quantifier "no teacher" inside relative clause is UNSUPPORTED in both wide-scope and narrow-scope readings
- **ID 90**: "'Few dogs bark at night, but all of them wake Tom.'" — "Few" not in prevalence vocabulary; pronoun anaphora "them" across clauses is a spec gap
- **ID 91**: "Everyone who owns a dog loves it" — Donkey anaphora (universal + relative clause + pronoun reference across frames) is a spec gap

### Manner and Degree Gaps
- **ID 18**: "The dog sleeps quietly" — Manner adverb "quietly" has no CBit component; modifier position only supports tense/aspect/polarity
- **ID 19**: "Tom ate quickly" — Transitive verb "eat" used intransitively; manner adverb "quickly" not representable
- **ID 20**: "A very tall man entered" — Degree adverb "very" and adjective "tall" not representable (degree modifiers not in grammar)

### Aspect Gaps
- **ID 23**: "Maria has owned a dog" — Present perfect aspect not in modifier vocabulary (only PAST, FUTURE, PROGRESSIVE, NEGATED)
- **ID 25**: "Tom had finished before Anna arrived" — Past perfect approximated as PAST since no perfect aspect component exists

### Comparative and Degree Gaps
- **ID 92**: "Tom is taller than any student in the class." — Comparative "taller than" not representable; "any" in comparative context is a negative polarity item/universal quantifier (spec gap)
- **ID 93**: "Anna runs faster than Tom, but not as fast as Maria." — Two comparatives not representable; negation compounds the gap
- **ID 94**: "The dog is too old to run." — Degree construction "too old" not representable; infinitive "to run" not representable; copula with degree adjective is a spec gap
- **ID 95**: "At least three dogs barked, and fewer than five cats slept." — `AMOUNTNUM THREE` and `AMOUNTNUM FIVE` say "exactly 3" and "exactly 5", losing the "at least" and "fewer than" semantics
- **ID 96**: "Tom paid twice as much as Anna." — Multiplicative comparison not representable; ellipsis in second conjunct not separately handled

### Coordination Gaps
- **ID 45 (Reading 1 & 2)**: "Maria and Tom, or Anna alone, will own the dog." — Nested and/or scope not distinguishable in CBit grammar; COORDINATION links used for all connections

### Anaphora and Coreference Gaps
- **ID 90**: "'Few dogs bark at night, but all of them wake Tom.'" — Pronoun anaphora "them" referring back to "dogs" across coordinated clauses is a spec gap
- **ID 91**: "Everyone who owns a dog loves it" — Donkey anaphora (universal + relative clause + pronoun reference across frames) is a spec gap

### Other Gaps
- **ID 61**: Nested relatives + belief + pronoun — "old" attribute dropped due to 4-frame limit; noted in Notes
- **ID 73**: Typo (lowercase "Tom" in frame 4) — corrected to uppercase "TOM"

### Correctly Handled Constructions (No Gap)
These constructions are successfully represented in the CBit format:
- Intransitive verbs with `NOTAPPLICABLEPARTCBIT`
- Passive voice with by-agent as subject
- Ditransitive verbs with fourth component (recipient/source/result color)
- Attributive adjectives via property frames
- Stacked adjectives via multiple property frames
- Yes/no questions with `ACT: QUESTION`
- Wh-questions with `?` open slots
- Cardinal numbers via `AMOUNTNUM` property frames
- Universal/existential quantifiers via metadata
- Possessive 's decomposed into possession + event frames
- of-possessive decomposition
- Kinship relations with `HAS_SISTER` etc.
- Spatial prepositions (`ON`, `AT`)
- COORDINATION links between frames
- Relative clauses (subject and object) with RELATIVE links
- Nested relatives with chained RELATIVE links
- Reported speech with CONTENT links
- Explicit time adjuncts as separate `TIME` frames
- MODIFIER values: `PAST`, `FUTURE`, `PROGRESSIVE`, `NEGATED`
- FREQUENCY labels: `SOMETIMES`, `OCCASIONALLY`, `RARELY`, `OFTEN`, `FREQUENTLY`, `USUALLY`, `ALWAYS`, `NEVER`
- PREVALENCE labels: `MOSTLY`, `MAINLY`, `PREDOMINANTLY`
- `NOTAPPLICABLEPARTCBIT` for intransitive events
- Fourth components with role labels (RECIPIENT, SOURCE, RESULT_COLOR, SEASON)

## Summary of Coverage

Successfully represented (80+ sentences): Basic transitive/intransitive events, passives, ditransitives, adjectives via property frames, wh-questions, cardinal numbers, simple possessives, spatial prepositions, COORDINATION links, relative clauses, reported speech, explicit time adjuncts, tense modifiers, frequency/prevalence labels.

UNSUPPORTED (13+ sentences): Primarily gaps in: negative quantifier scope, comparative/superlative degree, manner adverbs, perfect aspect, nested/or quantifier scope, donkey anaphora, degree adverbs, multiplicative comparison, and some coordination/disjunction patterns.

The CBit format is intentionally narrow and does not claim to represent all English constructions. Unrepresentable constructions should remain as review candidates or be handled by an explicit abstention path rather than being forced into the nearest-looking supported tuple.
