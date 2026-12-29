# Conversational Pragmatics Foundation v1

## Purpose

This module begins Eru's coverage of informal human conversation: greetings,
slang, short answers, reactions, idioms, conversational control, and politeness.
It is not a general English parser, a complete slang dictionary, or a neural
input model. The catalogue is manually curated and deliberately conservative.

The key distinction is between **the words used** and **the communicative act
performed**. For example, "look what the cat dragged in" is usually a playful
recognition of someone's arrival, not a report about a cat.

## Initial inventory

The first inventory contains 66 expression records across six categories and
275 manually curated surface variants:

- greetings and openings;
- slang and abbreviations;
- short reactions;
- idioms and figurative expressions;
- conversation management;
- politeness and social responses.

Each record includes an identifier, category, surface variants, candidate
communicative functions, proposed CBit representation, optional context
requirements, a cautious tone label, and notes.

Examples:

| Surface form | Candidate function | Proposed communicative CBit |
|---|---|---|
| "yo" | greeting | `(SPEAKER GREET ADDRESSEE)` |
| "wsg" | greeting | `(SPEAKER GREET ADDRESSEE)` |
| "nah" | negative answer | `(SPEAKER ANSWER_NO CURRENT_QUESTION)` |
| "my bad" | admit fault | `(SPEAKER ACKNOWLEDGE_RESPONSIBILITY CURRENT_MISTAKE)` |
| "how?" | request explanation | `(SPEAKER REQUEST_EXPLANATION CURRENT_CLAIM)` |
| "look what the cat dragged in" | playful recognition | `(SPEAKER PLAYFULLY_ACKNOWLEDGE_ARRIVAL ADDRESSEE)` |
| "spill the beans" | request disclosure | `(SPEAKER DISCLOSE INFORMATION CURRENT_SECRET)` |
| "go on" | request continuation | `(SPEAKER REQUEST_CONTINUATION ADDRESSEE)` |

These are **proposed communicative CBits**. They preserve the utterance's
social or conversational meaning and are not evidence that the described
world event occurred. The predicate vocabulary is an initial proposal for
review, not a claim that every label is already part of Eru's approved
knowledge ontology. The current sentence-level `ACT` wrapper remains a
separate concern; this inventory does not silently expand its validated
values.

## Ambiguity and context

Short expressions are often polysemous:

- "How?" can request a method, request an explanation, or express disbelief.
- "What?" can request clarification, express surprise, or challenge a claim.
- "Nah" can answer a yes/no question, reject a suggestion, or express playful
  disagreement.
- "Wsg" / "what's up" can be an informal greeting or a question about current status.
- "Oh" can acknowledge, indicate realization, or express disappointment.
- "Bro" can be an informal address or a reaction.

The lookup API returns `RESOLVED`, `AMBIGUOUS`, or `UNKNOWN`. A meaning with
context requirements is selected only when the caller supplies all required
context tags. Context is not inferred by this module. If context does not
distinguish the readings, all alternatives are retained.

Unknown phrases are not paraphrased or guessed. Their normalized surface form
is preserved in an `UNKNOWN` result for a later NN interpreter or review
process.

## Multi-expression utterances

`interpret_utterance()` performs a conservative longest-phrase-first pass
over a short utterance. It can recognize multiple reviewed expressions while
preserving unmatched spans:

```python
from eru.runtime.conversational_pragmatics import ConversationalPragmatics

engine = ConversationalPragmatics()
result = engine.interpret_utterance(
    "yo wsg eru how you doing",
    context_tags=("conversation_opening",),
    known_vocatives=("Eru",),
)
for segment in result.segments:
    print(segment.text, segment.interpretation.resolution.value)
    for candidate in segment.interpretation.candidates:
        print(" ", candidate.function, candidate.cbit)
```

The expected segmentation is `yo`, `wsg`, `eru`, and `how you doing`.
When the caller supplies `known_vocatives=("Eru",)`, the name-like span is
recognized as a vocative/addressee reference rather than treated as a phrase.
The final phrase can be interpreted as a social greeting when the upstream
caller explicitly supplies the `conversation_opening` context tag. The
vocative's identity is supplied by context; it is not guessed from spelling.

This is phrase segmentation, not sentence parsing. It does not merge duplicate
greetings, determine who a name refers to, infer omitted syntax, or resolve
all meanings in a multi-clause utterance.

## Tone safeguards

Tone labels are descriptions of possible communicative style, not assertions
about the speaker's actual emotional state. Most entries default to
`UNSPECIFIED`. Slang, punctuation, and abbreviations alone must not be used
to claim that a speaker is angry, happy, sarcastic, amused, or sincere.
A future interpreter may propose tone with evidence and alternatives, but it
must not silently promote that proposal to fact.

## CBit boundary

A phrase can perform a communicative act without asserting a proposition
about the external world. The proposed patterns therefore use conversational
participants and context referents such as `SPEAKER`, `ADDRESSEE`,
`CURRENT_QUESTION`, and `CURRENT_TOPIC`. These are symbolic placeholders
whose referents must be supplied by the conversation layer.

The CBit strings are checked for a minimal parenthesized triple shape here.
This is not a substitute for full semantic-core parsing, ontology review, or
validation that each predicate and placeholder has an appropriate referent.
No phrase lookup creates a permanent concept, proposition, evidence record,
rule, or belief.

## Neural input integration (future)

The intended future input path is:

1. NN proposes expression spans, candidate meanings, and context-dependent
   alternatives.
2. The deterministic catalogue supplies reviewed matches and candidate
   communicative CBits where available.
3. A validator checks structure, required participants, and unresolved
   ambiguity.
4. Eru receives only validated candidate structures, with provenance to the
   original utterance. Candidate interpretation is not automatically truth.
5. Unknown or unsupported language remains unresolved rather than being
   forced into a known entry.

The present module is an initial deterministic reference inventory. It is not
connected to the conversation loop and does not claim open-ended language
understanding.

## Terminal demonstration

Run the demonstration bundle:

```bash
python -m eru.assessment.conversational_pragmatics_lab
python -m eru.assessment.conversational_pragmatics_lab --quiet
```

It demonstrates multi-expression greetings, a context-resolved negative
answer, an ambiguous short question, a figurative greeting, an uncertainty
marker, and a request to continue.

## Run tests

```bash
python -m pytest -q tests/runtime/test_conversational_pragmatics.py
```

## Known limitations

- The catalogue is a small first slice, not comprehensive coverage.
- Usage varies by age, region, community, relationship, and situation.
- Exact phrase matching does not handle arbitrary compositional sentences.
- Some entries have broad or provisional semantic predicates requiring review.
- Context tags must be supplied by an upstream component; this module does not
  resolve pronouns, infer intent from conversation history, or read sarcasm.
- The current CBit candidate check is syntactic only.
- No neural model is trained or connected in this release.
