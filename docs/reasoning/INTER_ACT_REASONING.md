# Inter-act communication reasoning

## Purpose

The conversation loop now derives an inspectable analysis from its ordered
communication-event history and the deterministic conversational-state snapshot.
This is a reasoning layer over communication structure, not a natural-language
intent classifier and not a world-truth engine.

## What it currently reasons about

- Explicit event links: answers, generated responses linked to a question, and
  transport lifecycle events linked to a generated response.
- Open questions: an ASK remains open until a later ANSWER explicitly links to it.
- Pending commitments: PROMISE and OFFER remain pending until separate later
  evidence records an outcome through the state model.
- Reference resolution: unresolved and ambiguous references remain visible.
- Disputed positions: identical recorded content with both AGREE and DISAGREE
  events is surfaced as a disagreement in expressed positions. It is not treated
  as proof that either proposition is true or false.
- Response transport: generation, handoff, delivery, and receipt remain distinct.
  A generated response is not assumed to have been handed off, delivered, or read.
  Invalid lifecycle ordering and explicit delivery failures are surfaced separately.
- Explicit topic state: the current topic is sourced from the latest explicit
  CHANGE_TOPIC event, not guessed from ordinary content.

## Non-inference rules

The analyzer does not:
- infer hidden intent from wording;
- infer a topic from similarity or a named entity in message content;
- resolve references without an explicit selection;
- treat agreement, disagreement, assertion, report, or repetition as proof;
- infer that a promised or requested action occurred;
- infer delivery or receipt from response generation;
- silently repair missing, forward-pointing, or invalid event links;
- accept a delivery or receipt event that violates transport lifecycle ordering.

Malformed or missing links become findings rather than being silently accepted.
Findings are descriptions of the communication record, not new world propositions.

## Integration

ConversationTurn.inter_act_analysis exposes the analysis for ordinary turns.
ConversationLoop.last_inter_act_analysis is refreshed after CBit-only ingress,
user-directed CBit questions, transport updates, and ordinary turns. On resume,
the loop rebuilds conversational state from the durable ledger and analyzes the
replayed event history.

## Current limits

This is a conservative structural reasoner. It does not yet perform semantic
contradiction analysis across differently worded CBits, infer causal relations,
or decide which participant's position is correct. Those require explicit
predicate semantics, evidence assessment, and separately inspectable inference
rules. The current implementation intentionally does not guess them.
