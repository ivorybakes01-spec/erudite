# Eru — General User Manual

**Edition:** ERUDITE-ver-B1 working manual  
**Audience:** People using Eru, not people developing it.

This manual explains Eru in everyday language. You do not need to know how Eru is programmed or how CBit is implemented to understand the guidance here.

> **Important status note:** This is the B1 user manual being developed alongside the beta. The repository already contains tested reasoning, memory, communication, and agent-state components, but they are not yet all connected to one finished end-user application. Where a feature is not yet available through a supported user interface, this manual says so instead of pretending it works. See [B1 readiness](docs/B1_READINESS_AUDIT.md).

## 1. What is Eru?

Eru is being built as an inspectable reasoning agent. Its purpose is to work with structured information, evidence, knowledge, goals, memory, and eventually connected environments.

Eru is designed around a few important ideas:

- An assertion is not automatically a verified fact.
- Information should retain where it came from.
- A conclusion should have a reason that can be inspected.
- Not knowing something is different from knowing it is false.
- A remembered statement is context, not proof.
- Eru should be able to question assumptions instead of automatically agreeing.
- Actions require suitable information and permission; discussing an action is not the same as performing it.

Eru is not yet a finished general-purpose assistant. Its supported abilities depend on which application entry point and components are connected.

## 2. Getting started

### Current repository demonstrations

From the project folder, the repository currently provides several demonstrations:

```bash
python demo.py
python interactive.py
python conversation_demo.py
```

These are legacy demonstrations of different parts of the project. They are not one unified B1 application, and some accept ordinary English input. They should not be confused with the strict CBit dialogue protocol described below.

If the project uses a virtual environment, run the commands with its Python executable, for example:

```bash
.venv/bin/python interactive.py
```

To run the project's tests:

```bash
.venv/bin/python -m pytest -q
```

### The B1 interface

The intended Eru user interface communicates through CBit. The strict CBit dialogue protocol exists as a software component, but a polished, general-user application and complete onboarding flow are still B1 integration work. Do not assume that launching one of the legacy demonstrations opens the finished B1 experience.

## 3. Communicating with Eru

Eru's communication format is called CBit. Think of it as a precise way to express a statement, question, or instruction so that Eru does not have to guess what you mean.

You do not need to learn the developer internals to understand the basic idea:

- A statement gives Eru a proposition.
- A question asks Eru to examine a proposition.
- A correction tells Eru that an earlier interpretation or record needs review.
- A reference connects a mention to a particular thing or earlier message.
- A response reports what Eru did with the request.

The examples below show the current CBit dialogue envelope style. They are examples of the protocol, not claims that every command is available from a finished graphical interface.

### Example: give Eru information

```text
(USER ASSERT ERU FOURTH=CONTENT:(DOG CAN BARK))
```

This records the proposition as information reported by the user. It does **not** independently prove that the proposition is true.

A successful response includes a generated-response envelope and a status indicating that evidence was recorded.

### Example: ask a question

```text
(USER ASK ERU FOURTH=QUESTION:(DOG CAN BARK))
```

Eru checks the available knowledge for the requested proposition.

Possible outcomes include:

- **ANSWERED:** Eru found supported or inferred information for the question.
- **UNKNOWN:** Eru could not establish an answer from the available information.
- **NEEDS_REVIEW:** The request could not be safely interpreted or handled.

An unknown answer does not mean the proposition is false.

### Example: answer a question from Eru

When Eru asks a question, it gives that question an event identifier, such as `ERU_QUESTION_1`. The response must refer to that exact question:

```text
(USER ANSWER ERU FOURTH=ANSWERS:ERU_QUESTION_1)
```

This records which question the answer responds to. It does not, by itself, establish the truth of every proposition mentioned in the answer.

### Example: register a reference

A reference can be registered when a conversation needs to keep track of what a label refers to:

```text
(USER REGISTER_REFERENCE ERU FOURTH=REFERENCE:(R1 REFERS_TO OBJECT))
```

A candidate can then be associated with that reference:

```text
(USER ADD_REFERENCE_CANDIDATE ERU FOURTH=CANDIDATE:(R1 CANDIDATE COMMUNICATION_3))
```

If more than one candidate exists, Eru should not silently guess which one is correct. An explicit selection is required:

```text
(USER SELECT_REFERENCE ERU FOURTH=SELECTION:(R1 SELECTS COMMUNICATION_3))
```

The candidate must be a valid earlier communication event in the same conversation.

## 4. Understanding Eru's responses

Eru's response status describes what happened to the request. It is not a universal confidence score.

| Status | Plain-language meaning |
|---|---|
| `EVIDENCE_RECORDED` | The supplied proposition was recorded as reported evidence. |
| `ANSWERED` | The question received a supported answer. |
| `UNKNOWN` | Available information did not establish an answer. |
| `NEEDS_REVIEW` | The request needs clarification or is outside the supported format. |
| `REFERENCE_REGISTERED` | A reference was created. |
| `REFERENCE_CANDIDATE_ADDED` | A possible referent was recorded. |
| `REFERENCE_RESOLVED` | An explicit valid selection resolved the reference. |

A response envelope such as:

```text
(ERU GENERATE_RESPONSE USER FOURTH=RESPONDS_TO:COMMUNICATION_1)
```

means Eru generated a response associated with the identified communication event. It does not prove that an external application delivered the response or that a human read it.

## 5. Memory: what Eru remembers

Eru has several memory-related components with different jobs.

- **Working memory** holds recent information temporarily.
- **Long-term memory** stores selected information across sessions.
- **Project memory** organises updates, open questions, corrections, and next steps for a project.
- **Agent state** stores operational information such as goals, reflections, and waypoints.
- **Situation memory** holds a limited recent history of observations from an environment.

These systems are not all exposed through one unified user interface yet.

### Important memory rules

1. A memory records that information was supplied or observed; it does not automatically make the information true.
2. A reported statement should remain identified as reported.
3. Conflicting reports can be retained rather than silently overwriting one another.
4. A correction should preserve the history of what was corrected.
5. Short-term observations should not automatically become permanent knowledge.
6. Recalling a memory does not make it proof of a current situation.

### Example: correcting a remembered project detail

A good correction should identify the project and the earlier detail, then state the replacement information clearly. Eru's project-memory component supports explicit correction records, but the complete user-facing correction workflow is still part of B1 integration.

## 6. Goals and progress

Eru's agent-state component supports a goal lifecycle. A goal can be proposed, reviewed, activated, paused, completed, rejected, or retired, subject to permitted transitions.

The important distinction is that **proposing a goal does not activate it**.

For example, the current state component supports requests in this form:

```text
(USER PROPOSE_GOAL G1 FOURTH=GOAL:(ERU EXPLORE AREA))
```

A proposal starts in the proposed state. A separate review is required before it can become active:

```text
(USER REVIEW_GOAL G1 FOURTH=STATUS:ACTIVE)
```

The software component requires the relevant source communication-event identifier for operations that need provenance. This is currently a component API, not yet a complete general-user workflow.

## 7. Knowledge, evidence, and uncertainty

Eru is intended to keep several things separate:

- **A proposition:** what is being claimed.
- **Evidence:** information offered in support of or against a proposition.
- **A conclusion:** what follows from the available evidence and rules.
- **A hypothesis:** a possible explanation that has not been established.
- **A contradiction:** information that conflicts with another claim.
- **An unknown:** a question for which the available information is insufficient.

### Example

Suppose a user reports that a particular dog can bark.

Eru can record that report. It should not describe the report as independent verification. If the user later asks whether the dog can bark, Eru's answer should preserve the source and status of the information.

### Why Eru may disagree

Eru should not agree merely because a user states something confidently. It may identify missing evidence, conflicting information, an invalid inference, or an assumption that has not been established.

A disagreement should be explainable. It should not be treated as proof that the opposite claim is true.

## 8. Projects and ongoing work

Project memory is intended to help Eru preserve continuity across work sessions. A project can have:

- A description.
- Progress updates.
- Open questions.
- Next steps.
- Corrections.
- Links to related memories.

Project suggestions are not the same as selecting a project. Context should be attached deliberately so that Eru does not silently mix unrelated work.

The project-memory storage component exists. A unified user-facing project manager remains part of the B1 integration work.

## 9. Connected environments

Eru's core is intended to work independently of any one environment. An adapter connects it to a particular environment and translates observations and permitted actions into the environment-neutral interface.

Minecraft is the first planned demonstration environment.

The intended cycle is:

1. Observe the environment.
2. Build a current situation from those observations.
3. Consider the goal and relevant knowledge.
4. Propose an action.
5. Check whether the action is permitted and sufficiently grounded.
6. Execute only through an authorised adapter.
7. Observe the result.
8. Compare the result with the expectation.

An observation can become stale. A location remembered earlier may no longer be safe or reachable. Eru should not treat an old observation as proof of the current state.

The full EYES-to-agent runtime and reliable task execution are still integration goals; this manual does not claim they are complete.

## 10. User-facing rules

These are the expectations the B1 product should uphold:

1. **Eru can be wrong.** Inspect important conclusions.
2. **Eru should show its basis.** Ask what evidence or reasoning supports a conclusion.
3. **Unknown is not false.** Lack of proof is not proof of the opposite.
4. **A report is not independent verification.** Eru should preserve who or what supplied information.
5. **Memory is not automatically truth.** Remembered information can be incomplete or outdated.
6. **Eru may ask questions.** Clarification is better than silently guessing.
7. **Eru may disagree.** It should explain why, not simply mirror the user's position.
8. **Goals require review.** A proposed objective is not automatically active.
9. **Actions require permission.** A plan or suggestion is not an executed action.
10. **Old observations can become stale.** Current actions need current information.
11. **Corrections should be traceable.** Changing a record should not erase the history of the correction.
12. **Unsupported requests should remain unresolved.** Eru should not invent an answer to appear capable.

## 11. Frequently asked questions

### Does Eru know everything?

No. Eru can only reason over the information, rules, and capabilities available to it. Missing knowledge should remain missing until suitable information is supplied and evaluated.

### If Eru says UNKNOWN, does that mean the answer is no?

No. It means Eru could not establish the answer from the information available.

### Does telling Eru something make it a fact?

No. A user report can be recorded as evidence with its source. It is not automatically independently verified or promoted to established truth.

### Can Eru remember things after it closes?

Persistent memory components exist, but persistence depends on which store and runtime are configured. Not every demonstration uses every memory component.

### Can Eru remember a project?

Project memory storage exists. The complete, unified user-facing project workflow is still being integrated for B1.

### Can Eru set its own goals?

Eru can propose goals in the agent-state model. Proposals require review before activation. A proposal is not permission to take real-world action.

### Can Eru control Minecraft?

Minecraft integration is a development target. The repository contains a separate Minecraft runtime project, but this general manual does not promise that the complete B1 application currently provides reliable autonomous Minecraft operation.

### Why does Eru sometimes ask for clarification?

The request may be ambiguous, incomplete, unsupported, or refer to something that has not been resolved. Asking is safer than silently choosing an interpretation.

### Does Eru's memory prove something happened?

No. Memory preserves records and their provenance. A remembered report remains a report unless separate evidence and review establish more.

### Is every feature in this manual already available?

No. This is the working B1 manual and it explicitly distinguishes implemented components from unfinished integration. The B1 release manual must be checked against the final shipped application before release.

## 12. Troubleshooting

### Eru does not accept my CBit

Check that the request uses one supported dialogue form, that the actor is `USER`, that the recipient is `ERU`, and that any required fourth component has the correct role. Do not add unsupported context, modifiers, or extra data to dialogue envelopes.

### Eru says the request needs review

The proposition may be malformed, the operation may be unsupported, or a required reference may be missing. Simplify the request and check that its components are complete.

### Eru returns UNKNOWN

This is not necessarily an error. It may mean the current knowledge base has no sufficient supporting information. Supply relevant evidence through a supported workflow or leave the question unresolved.

### A reference remains unresolved

One candidate is not automatically enough to establish the referent. Add valid candidates and make an explicit selection when the intended referent is known.

### A goal cannot be activated

Check its current status and whether the transition is allowed. A proposed goal needs an explicit review event before activation.

### An environment action is refused

The observation may be stale, required information may be missing, or the action may not be authorised. Do not bypass a safety refusal by reusing old observations.

### A demonstration behaves differently from this manual

The repository has multiple experimental entry points. Check which program you launched. The B1 release should provide one clearly documented primary entry point; until then, a demonstration should not be assumed to expose the entire system.

## 13. Where to go next

- [B1 readiness audit](docs/B1_READINESS_AUDIT.md) — what is implemented and what still needs integration.
- [Documentation index](docs/README.md) — guides and technical references.
- [Project README](README.md) — repository overview and development commands.

The CBit rulebook and developer references are intended for people extending Eru. They are not prerequisites for understanding this manual.
