# ERUDITE-ver-B1 — Integration and Readiness Audit

**Purpose:** Track whether the repository's existing components form a coherent beta product. This is an engineering status document, not a user manual.

## Current baseline

This audit is based on the repository state at the start of the B1 release branch, including the user's reported successful local test run on `agent/agency-state-v1`. The assistant has not independently executed the test suite in the user's local environment.

## Implemented components in the baseline

| Area | Existing implementation | Important boundary |
|---|---|---|
| Reasoning | Evidence-aware reasoning, bounded inference, proof traces, deliberation, assessments | Several knowledge paths and entry points remain distinct. |
| CBit dialogue | Strict CBit envelope parser and `ConversationLoop.handle_cbit` | The CBit protocol is callable as a component; no finished general-user application is established by this fact. |
| Communication history | Event model, conversation state, durable ledger | Transport lifecycle records are not equivalent to proof that a human read a message. |
| Memory | Working and long-term memory, project memory | Retrieval is not yet unified across all memory and agent-state stores. |
| Agent state | Persistent goals, affect-signal history, reflections, waypoints | State protocol is not routed through `ConversationLoop.handle_cbit`. |
| Situation state | Bounded generic observation buffer | No EYES JSON integration or Minecraft-specific interpretation in the generic core. |
| Environment integration | Separate Minecraft runtime work exists | It is not yet demonstrated as a complete, environment-neutral B1 adapter lifecycle. |
| Documentation | Developer references and earlier user-facing guides | Earlier user manual content describes legacy English demonstrations and does not accurately describe the intended CBit-only B1 interface. |

## P0 integration work

These are the most important gaps between the current component baseline and a coherent B1.

### 1. One supported primary runtime

- [ ] Establish one documented B1 launch command.
- [ ] Route strict CBit communication through the primary runtime.
- [ ] Expose supported user operations through that runtime.
- [ ] Remove ambiguity between legacy demonstrations and the B1 application.
- [ ] Provide clear startup, shutdown, persistence, and recovery behavior.

### 2. Complete CBit user workflow

- [ ] Route agent-state operations through the CBit dialogue boundary.
- [ ] Preserve source communication event IDs when state operations are recorded.
- [ ] Define an answer envelope that carries both the answer-to-question reference and the answer content.
- [ ] Preserve provenance for the substantive content of user answers.
- [ ] Return structured, inspectable CBit responses for each operation.
- [ ] Provide consistent handling of malformed, unsupported, and ambiguous requests.
- [ ] Ensure every supported user-facing operation is documented with tested examples.

### 3. Unified memory and agent context

- [ ] Define retrieval across long-term memory, project memory, goals, reflections, and waypoints.
- [ ] Preserve source, epistemic status, time, environment, and scope in retrieval results.
- [ ] Prevent a retrieved memory from being treated as proof merely because it matched.
- [ ] Keep transient situation observations separate from durable memory.
- [ ] Define explicit promotion/consolidation rules.

### 4. Universal output and provenance

- [ ] Ensure CBit responses preserve evidence status and provenance.
- [ ] Ensure every output uses the required reasoning and communication review.
- [ ] Distinguish generated response, transport handoff, delivery, and receipt.
- [ ] Keep unknown, contradicted, incomplete, and unsupported outcomes distinct.
- [ ] Test integrated paths, not only component-level behavior.

### 5. Environment adapter contract

- [ ] Define the environment-neutral observation and action contract.
- [ ] Connect EYES through an adapter rather than importing Minecraft details into the core.
- [ ] Track observation freshness and environment identity.
- [ ] Attribute changes to Eru or external causes only when supported by event evidence.
- [ ] Require explicit action authorization and preserve emergency-stop behavior.
- [ ] Evaluate observed outcomes against predictions.

## P1 beta enhancements

- [ ] Automated prediction-versus-outcome reflection.
- [ ] Affect signals derived from recorded events with auditable rationale.
- [ ] Richer task planning and progress evaluation.
- [ ] More useful knowledge and memory retrieval.
- [ ] End-to-end Minecraft task demonstrations.
- [ ] User-facing diagnostics that explain refusals and unknown results.

## P2 post-beta ambitions

- [ ] Large-scale candidate knowledge ingestion.
- [ ] Additional environment adapters.
- [ ] Long-horizon autonomous task management.
- [ ] Advanced self-evaluation and carefully governed self-modification.

## General User Manual acceptance checklist

- [x] Separate from the technical CBit developer references.
- [x] Plain-language explanation of Eru and its boundaries.
- [x] Practical CBit communication examples.
- [x] Explanations of statuses, memory, goals, evidence, and uncertainty.
- [x] User-facing rules.
- [x] FAQ and troubleshooting.
- [x] Explicit distinction between existing components and unfinished product integration.
- [ ] Validate every example against executable tests.
- [ ] Reconcile the manual with the final B1 primary interface.
- [ ] Add screenshots only after the actual user interface is stable.
- [ ] Complete a beginner usability review.

## Release gate

B1 should not be called a finished user beta until a new user can install and launch one supported application, communicate through the intended CBit interface, use the documented core workflows, inspect relevant explanations, close and reopen the application without losing promised data, and recover from common errors using the general manual.

Passing component tests is necessary but not sufficient for this release gate.
