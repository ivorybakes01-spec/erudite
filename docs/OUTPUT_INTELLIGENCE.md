# Output Intelligence

## Purpose

Output Intelligence decides what kind of response a request calls for and produces an inspectable plan for scope, format, and content treatment. It is separate from factual reasoning and from the existing low-level output transformation pipeline.

The initial implementation provides:

- Output-intent categories: direct answer, explanation, overview, detailed explanation, comprehensive response, creative writing, practical writing, structured output, conversational response, and unclassified request.
- Scope levels: minimum, standard, detailed, and comprehensive.
- Format choices: prose, list, table, steps, story, poem, song, letter, essay, report, and unspecified.
- Content modes: factual, creative, mixed, and social.
- An inspectable plan attached to each ConversationLoop turn and included in universal pre-output deliberation.
- Typed composition segments that distinguish factual, invented, and structural content.
- A backend protocol for future language generation.

## Core boundary

Output planning does not change factual truth status, evidence, or knowledge. The plan explicitly records that factual knowledge mutation is not allowed during response composition.

Creative writing is permitted to invent material because invention is the requested task. Invented segments are still not factual evidence and must not be imported into the knowledge base. A factual segment in a composition draft must carry evidence references. A factual-only plan rejects invented segments. Mixed factual/fictional work must keep the two origins distinguishable.

## Scope selection

The controller chooses the smallest scope supported by the request:

- A yes/no question defaults to minimum scope.
- A normal explanation or overview defaults to standard scope.
- An explicit request for detail selects detailed scope.
- A request for every detail or a comprehensive treatment selects comprehensive scope.
- Explicit caller-supplied intent, scope, and format override heuristic recognition.

This first recognizer is deterministic and keyword-based. It is a foundation, not a general natural-language intent model. Ambiguous requests remain unclassified rather than being assigned an invented intention.

## Composition backend

`OutputComposer` is an adapter, not a language model. It accepts an optional `CompositionBackend` implementation and validates the returned typed draft. When no backend is configured, it raises `CompositionBackendUnavailable`. The ConversationLoop reports this limitation for creative and practical writing requests instead of pretending to have generated an artifact.

This means the current runtime can recognize and plan a request to write a story or song, but it cannot yet generate unrestricted prose, fiction, or lyrics on its own. A future backend must implement the protocol and return typed segments with factual/invented provenance.

A backend can be injected into `ConversationLoop` through `OutputComposer`. The loop validates the returned `CompositionDraft`, then exposes it on `ConversationTurn.composition_draft`. The default remains no backend, so the system never fabricates a successful composition result.

The current CBit answer realizer already emits compact evidence-based replies. Output Intelligence records the desired scope for those turns, but it does not yet expand a detailed or comprehensive factual answer beyond the narrow question forms supported by the current CBit question layer. The plan is supplied to composition backends so they can honor scope when that capability exists.

## Example

```python
from eru.runtime.output_intelligence import OutputPlanner, OutputRequest

planner = OutputPlanner()
plan = planner.plan(OutputRequest(
    "Make up a song about a dragon.",
    message_act="REQUEST",
))
print(plan.explain())
```

The plan identifies creative-writing intent, song format, standard scope, and the need for a generation backend. It does not create the song or add any fictional statement to factual knowledge.

## Test

```bash
python -m pytest -q tests/runtime/test_output_intelligence.py
```

The integration tests also cover ConversationLoop and pre-output deliberation.
