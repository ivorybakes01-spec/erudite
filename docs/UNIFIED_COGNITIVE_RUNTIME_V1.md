# Unified Cognitive Runtime v1

## Purpose

The CognitiveRuntime is the single dispatch boundary for the existing CBit
conversation, evidence reasoning, learning, agency, and mathematical reasoning
services. It composes existing implementations; it does not create a parallel
reasoner or silently reinterpret free text.

Communication remains through explicit CBit message envelopes. English is an
optional readback for supported conversation and mathematical results, not the
canonical input representation.

## Dispatch rules

- Explicit ASSERTION, QUESTION, GREETING, ANSWER, and other supported message
  acts are delegated to the existing integrated conversation/learning runtime.
- REQUEST content must be one syntactically valid CBit triple.
- Agency request predicates are routed to the existing evidence-aware agency
  query surface.
- REQUEST_MATHEMATICAL_DERIVATION resolves exactly one
  MATHEMATICAL_RELATION CBit by its subject label and calls
  CBitMathematicalDeriver.
- Unknown request predicates, malformed tuples, ambiguous problem subjects,
  and unsupported extra components are refused. They are not translated into
  another operation.
- A caller can submit a structured ReasoningTask to the existing bounded
  ReasoningController. The task is not inferred from prose.
- REQUEST_REASONING_TASK resumes an existing saved reasoning task by ID.
- REQUEST_LEARNING_REVIEW runs the existing LearningCoordinator and durable
  learning dialogue bridge.

## Example CBit requests

Read active agency objectives:

~~~text
REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
~~~

Derive a supported mathematical problem whose relationship CBit has subject
PROBLEM_A:

~~~text
REQUEST: (ERU REQUEST_MATHEMATICAL_DERIVATION PROBLEM_A)
~~~

Resume a saved reasoning task. Convert the saved UUID to the CBit-safe
reference with CognitiveRuntime.reasoning_task_reference(task_id). The helper
returns TASK_ followed by the uppercase hexadecimal encoding of the original
task ID, so the complete reference remains a legal CBit label:

~~~text
REQUEST: (ERU REQUEST_REASONING_TASK TASK_REFERENCE)
~~~

Run a bounded learning review and issue eligible CBit questions:

~~~text
REQUEST: (ERU REQUEST_LEARNING_REVIEW ACTIVE)
~~~

The mathematical operation is not inferred from the numbers. The referenced
problem must already contain exactly one supported MATHEMATICAL_RELATION
CBit and supported HAS_MATH_OPERAND CBits with valid typed quantity data.
The derived result remains INFERRED and PROVISIONAL. Replay verification is
included in the dispatch trace.

## Inspectability and boundaries

Every dispatch returns an operation name, status, and trace steps explaining
why the operation was selected or refused. Reasoning, agency, and mathematical
services remain responsible for their own evidence checks and lifecycle rules.

For larger explicitly structured tasks, CognitiveRuntime.run_cycle() accepts a
ReasoningCycleRequest. The caller can supply a ReasoningTask, hypothetical
scenario state and action models, planning goals, or an ethical deliberation
case with an approved principle registry and decision inputs. The shared
ReasoningCycle coordinates only the supplied services and preserves each
stage's skipped, completed, or blocked status. It does not infer scenario
outcomes, probabilities, principles, or action models from free text.

This version does not:
- parse English into CBit or guess a user's intended operation;
- autonomously invent missing operands, relations, assumptions, or evidence;
- turn a successful calculation into established knowledge;
- execute external actions;
- claim every existing subsystem is automatically invoked on every message.

The primary EruditeRuntime.handle() now routes REQUEST messages through
CognitiveRuntime. The runtime integrates conversation, durable learning
dialogue, agency queries, saved reasoning-task resumption, bounded evidence
reasoning, learning review, and CBit mathematical derivation. Scenario/ethical deliberation are available through run_cycle() when their
structured inputs are supplied; they are not guessed from CBit request prose.
External environment action remains adapter-specific and is not executed by
this dispatcher. Persistent memory can be supplied when constructing EruditeRuntime
through memory_core and project_memory. The runtime does not silently create a
memory database or choose a persistence location. If no memory store is
provided, conversation memory capture remains disabled.

## Validation

Focused tests are in tests/runtime/test_cognitive_runtime.py. They cover
CBit dispatch, unknown/malformed requests, mathematical derivation and replay,
structured reasoning, and rejection of unsupported components.

The implementation has not been executed in the hosted repository-editing
environment. Run the focused test and then the full suite locally before
treating this milestone as validated.
