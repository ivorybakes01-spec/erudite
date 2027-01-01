# Guided CBit Builder v1

## Purpose

The terminal builder is a manual construction workflow. The source sentence is
stored verbatim and is never parsed, translated, or used to guess a predicate,
argument, role, modifier, or link. The user explicitly constructs each CBit.

Run from the repository root:

```bash
python -m eru.dev.cbit_builder --output data/cbit_candidates.jsonl

# Validate an existing candidate file without entering the builder
python -m eru.dev.cbit_builder --check --output data/cbit_candidates.jsonl
```

The output is JSONL: one complete idea per line, using schema version 1.
Appending is protected by an exclusive Linux file lock and fsync; existing
records are validated before a new record is appended. Duplicate candidate IDs
are rejected. A malformed existing file blocks further appends rather than
being silently extended.
Each line preserves the original sentence, utterance act, every CBit frame,
its read-back, directed connections, unresolved notes, and candidate status.
An idea may contain any number of frames; frame IDs are consecutive and are
renumbered with link endpoints when an unlinked frame is deleted. Appending one
line stores the idea as one aggregate; no frame is separately asserted into
SemanticCore. Each frame's CBit tuple is validated by the existing CBit parser.
The neural pointer frame parser has a four-frame limit and is deliberately not
used here; groups larger than four remain valid builder candidates but are not
currently consumable by that neural frame-parser path.

## JSONL record shape

Each line is one aggregate object with these fields:

- `schema_version`: currently `1`.
- `candidate_id`: unique ID for the complete idea.
- `original_sentence`: exact source text entered by the user.
- `source_kind`: always `USER_SUPPLIED`; this records origin, not identity
  authentication or external evidence.
- `source_sha256`: digest of the exact preserved sentence, checked on load.
- `act`: manually selected utterance act.
- `frames`: ordered CBit frame records (`frame_id`, `cbit`, `readback`).
- `connections`: directed link records (`source_frame`, `role`,
  `target_frame`, optional `target_argument`, and candidate status).
- `unresolved`: meaning that could not safely be represented.
- `status`: always `CANDIDATE`.
- `created_at`: UTC timestamp.

Frame and link IDs are local to the idea. They are not persistent SemanticCore
proposition IDs, and the JSONL file is not a knowledge-store import format.

## Vocabulary boundary

The initial predicate list is deliberately limited to meanings and examples
documented in `docs/CBIT_RULEBOOK.md`. It is not a claim that this is Eru's
complete predicate vocabulary. New labels and meanings must not be invented
inside the builder. The seed includes the rulebook's reviewed examples for READ, DRINK, FEED,
AT, PAINT, BORROW, GIVE, ARRIVE, OPEN, CONDITIONAL, BARK, CAN_FLY, CARRY,
SIZE, MATERIAL, TIME, RUN, FLY, TELL, LEAVE, WASH, CLEAN, FIND, AMOUNTNUM,
COLOR, DRAW, DEPICTS, STATE, SLEEP, SEE, CHASE, SEND, and the direct
relation predicates CAUSES and BEFORE. Qualifier options
are predicate-specific: BARK and FLY support the reviewed frequency examples;
CAN_FLY and FLY support the reviewed prevalence examples; event predicates
support PAST, FUTURE, and PROGRESSIVE, with NEGATED limited to simple explicit
event negation.
Every modifier, frequency, and prevalence choice is displayed with a short
meaning. Qualitative frequency/prevalence labels are not converted into
invented numeric thresholds. Predicate-specific fourth roles are offered only
for documented pairs:
PAINT/RESULT_COLOR, BORROW/SOURCE, GIVE/RECIPIENT, SEND/RECIPIENT, and
FLY/SEASON. Predicates named in prose but lacking a reviewed example are not
offered yet. MOVE is also withheld: its current reviewed example requires
`MODALITY=CAPABILITY`, which this builder cannot represent without loss.

The builder preserves the sentence-level ACT separately as ASSERTION,
QUESTION, CORRECTION, EXPLANATION, or UNRESOLVED. The builder calls
`parse_cbit_tuple()` for final CBit syntax validation. The parser does not
validate the real-world meaning of a predicate; the reviewed catalogue
supplies the limited semantic guard.

Modifiers, frequency, and prevalence are selected from controlled lists.
The current application CBit parser does not represent the semantic core's
separate polarity, scope, or quantification fields, and it does not parse the
rulebook's MODALITY component. It does support the rulebook's single
`MODIFIER=NEGATED` convention for simple explicit event negation. That does
not encode every interaction of negation with tense, scope, or quantifiers.
If the source contains those more complex interactions, or quantification or
modality, the user must record them in an unresolved note before confirming.

## Linked ideas

The builder offers link roles whose source predicate semantics are covered
by its reviewed catalogue: CONTENT, RELATIVE, COORDINATION, CAUSE, BEFORE,
CONDITION, RESULT, TIME, PROPERTY_OF, and RELATION_OF. CONTENT is currently
restricted to the reviewed TELL predicate; PROPERTY_OF is restricted to
reviewed property predicates; RELATION_OF is restricted to reviewed relation
predicates. Connections
are directed from a source frame to a target frame.
PROPERTY_OF and RELATION_OF can identify a specific target argument, such as
FRAME 1.OBJECT.

A link is a separate relation record, not an extra CBit component. The direct
CBit predicates `CAUSES` and `BEFORE` are distinct from the sentence-level
`CAUSE` and `BEFORE` connection roles. COORDINATION never means CAUSE.
Sentence-level CAUSE and BEFORE retain their documented direction and
require two reviewed event predicates. PROPERTY_OF requires a reviewed
property predicate (SIZE, MATERIAL, COLOR, STATE, or AMOUNTNUM);
RELATION_OF requires a reviewed relation predicate (AT or DEPICTS). The
rulebook has no reviewed contrast link for
English "but"; that relation must remain unresolved rather than being
mislabeled as COORDINATION.
CONDITION and RESULT must be paired from the same frame whose predicate is
CONDITIONAL. The builder offers the rulebook's IF/CONDITIONAL operator example.
All frames and links remain inside one candidate envelope, so a conditional
consequence is not independently asserted as a fact.

The repository's existing multi-frame parser and reward validator live in
`eru/neural/cbit_pointer.py` and `eru/neural/cbit_rl_reward.py`; importing
that path also imports PyTorch and the pointer-translator stack. The guided
builder deliberately does not import or execute those neural modules. It uses
the existing pure CBit tuple parser and validates its application-level frame
and link records against the same documented frame conventions. A future
shared-contract refactor should extract the deterministic frame parser and
validator from the neural package so both paths use one implementation.

### Example: one conditional idea

For the source sentence:

> If the ferry arrives, Niko will open the gate.

The user can construct one candidate group:

- `FRAME 1`: `(IF CONDITIONAL NOTAPPLICABLEPARTCBIT)`
- `FRAME 2`: `(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)`
- `FRAME 3`: `(NIKO OPEN GATE MODIFIER=FUTURE)`
- `FRAME 1 --CONDITION--> FRAME 2`
- `FRAME 1 --RESULT--> FRAME 3`

The two event frames are not separately asserted. They remain inside the
single candidate group with the conditional operator and its two directed
links. Removing either link makes the conditional candidate invalid.

## Candidate and truth boundary

A confirmed idea is saved with status `CANDIDATE`. It is not evidence, an
assertion, an inference, or established knowledge. The builder does not call
`assert_cbit()`, add evidence, or promote a proposition. Its application-level
CandidateEnvelope is not a pre-existing SemanticCore CandidateEnvelope type.

New entity labels require explicit confirmation and can be reused within the
current idea. Refusing a new label does not add it to the builder's label
cache. Editing a CBit reopens the same guided field-by-field builder; raw
unreviewed tuple entry is not required.
Back navigation returns to the preceding construction step; it does not
silently preserve a partially edited CBit. Cancelling an add/edit/link wizard
returns to the idea menu without discarding previously completed work; only
quitting from the main idea menu cancels the whole unsaved idea. Deleting an unlinked frame
renumbers remaining frames and updates their connection endpoints so frame
numbers remain consecutive.
A linked frame cannot be deleted until its links are removed. Cancel exits
without writing the current idea. A sentence that cannot be represented can
still be saved with no frames and one or more unresolved notes.

## Known limitations / backlog

- The predicate catalogue is intentionally small; it must grow only through
  reviewed, source-backed additions.
- Predicate descriptions and deterministic read-back templates are compact
  guidance, not a full English realization system. They preserve the selected
  labels and qualifiers but do not infer articles, pronouns, or richer syntax.
- The current parser contract lacks polarity, scope, quantification, and
  modality input fields. The builder preserves such meaning as unresolved
  notes; extending the contract requires a separate reviewed design.
- The deterministic frame parser/validator remains coupled to the neural
  pointer package. The builder mirrors its documented invariants locally;
  extracting a pure shared contract is a follow-up to prevent drift.
- JSONL is append-only. A malformed existing line is reported, not silently
  skipped or repaired. Schema version 1 is explicit; unknown future versions
  are rejected until a migration is defined.
- The interactive flow supports cancel, back from menus, CBit editing,
  CBit deletion after unlinking, link removal, and whole-idea review. It does
  not edit an existing saved JSONL record in place; edit before confirmation.

## Tests

```bash
python -m unittest tests.dev.test_cbit_builder -v
python -m unittest discover -s tests -v
```

These commands have not yet been run against this branch. Remote repository
commits are implementation, not test validation.
