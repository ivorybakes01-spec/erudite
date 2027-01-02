# Erudite Beta Capability Roadmap

## Purpose and status

This document is the active integration roadmap for the seven beta capability
areas. It distinguishes existing implementation from integrated behavior and
remaining work. A module or passing unit test does not, by itself, mean a
capability is complete in the running system.

The current engineering target is one coherent Eru runtime that connects
memory, world understanding, evidence-grounded learning, agency, planning,
communication, and self-model services without collapsing their separate
responsibilities.

**Validation note:** the user confirmed that the full suite passed after the
associative-retrieval and expanded formation-policy batch. The current
contradiction/supersession and lifecycle batch has focused tests authored but
has not yet been executed in the project environment. No independent test run
is claimed here.

## Architectural invariants

1. CBit remains the underlying communication protocol. This roadmap does not
   authorise translation or natural-language parsing changes.
2. Evidence, observation, testimony, inference, hypotheses, adjudication, and
   established knowledge remain distinct.
3. A memory records what was experienced or represented; it is not
   automatically a world fact.
4. Hypotheses remain provisional until their explicit review and promotion
   lifecycle permits a status change.
5. Causal attribution requires more than temporal proximity or co-occurrence.
6. Plans and action evaluations are not execution. Live execution requires a
   current, fail-closed authorisation and adapter-side atomic validation.
7. Self-records and computational affect signals do not establish subjective
   experience, consciousness, or human-like emotions.
8. Historical records are revised or superseded without silently erasing their
   provenance or prior contents.

## Capability assessment

Status labels:
- **Implemented component:** a concrete module/API exists.
- **Partially integrated:** connected at one or more composition points, but
  important runtime paths remain opt-in or caller-managed.
- **Not complete:** required behavior is missing, too narrow, or not yet
  demonstrated end-to-end.
- **Validation pending:** latest changes need tests in the project environment.

### 1. Memory and experience

**Existing components**
- Memory Core: bounded working memory and SQLite long-term memory, typed
  origins and epistemic status, retrieval, explicit consolidation, revision,
  archive/restore, and append-only event history.
- Memory Architecture v2: typed memory links, link history, waypoints, and
  volatile working-context snapshots.
- Episodic Memory: ordered experience steps with actor, action, result,
  source, epistemic status, and action attribution.
- Memory Intelligence: cross-store retrieval, association candidates,
  revision candidates, entity-label candidates, experience-pattern summaries,
  goal-aware retrieval, and review-priority heuristics.
- Project Memory: explicit project membership, updates, open questions,
  next steps, and append-only corrections.

**Integration state**
- ConversationLoop optionally captures incoming messages as TOLD/REPORTED,
  captures Eru replies separately as SELF_RECORDED/UNKNOWN, recalls memories
  before capture, and stores episodes.
- Project context is attached only when a caller supplies an explicit project
  ID. Lexical project candidates are not automatic project selection.
- The integrated runtime accepts MemoryCore and ProjectMemory and passes them
  to its owned ConversationLoop. A caller-supplied ConversationLoop remains
  the owner of its own memory configuration; mixing both ownership paths is
  rejected.
- `runtime.retrieve_memories()` exposes MemoryIntelligence cross-store
  retrieval while retaining LONG_TERM versus EPISODIC source labels. It is
  unavailable when memory is not configured and refuses calls after runtime
  closure.
- `runtime.retrieve_associated_memories()` follows explicitly stored typed
  MemoryStructure links and Episode.related_memory_ids across long-term,
  episodic, and project records. Results preserve source layer, seed identity,
  depth, path, exact typed link records, link provenance, and each record's
  original epistemic status. Inactive links are excluded; lexical similarity
  never creates an association.
- Conversation episodes created with an explicitly selected project record
  retain references to that project and its attached updates, open questions,
  next steps, and corrections. Project selection remains explicit.
- `runtime.assess_memory_formation()` evaluates importance, rehearsals,
  explicit keep intent, future relevance, consequence, uniqueness, and source
  quality, returning an inspectable recommendation without writing memory.
  `runtime.retain_memory()` persists only a persistent candidate after an
  explicit approval argument. It does not alter epistemic status.
- `MemoryIntelligence.review_revisions()` labels candidate pairs as
  POSSIBLE_CONTRADICTION, POSSIBLE_UPDATE, POSSIBLE_VALUE_CONFLICT,
  or RELATED_OR_UNCLEAR from
  polarity, temporal, and numeric-difference signals. Each review now carries
  both source records' origin, epistemic status, and source provenance.
  `runtime.review_memory_revisions()` exposes these reports. Directional
  supersession is proposed only when explicit earlier/current temporal wording
  supports it; polarity or value differences alone never choose which record
  wins. These labels remain heuristic candidates, not semantic proof. `runtime.supersede_memory()`
  records an explicit adjudication in an append-only table; it requires
  approval, adjudicator, source, and note, rejects cycles and enforces a
  linear one-to-one version chain. SQLite triggers reject edits or deletion of
  adjudication rows. A superseded predecessor cannot be revised in place;
  corrections must create a new successor record. Neither memory is deleted. Default
  list/search omit superseded predecessors by default; explicit
  `include_superseded=True` history access can include them, and their
  source/event history remains intact. Superseded endpoints are also excluded
  from active typed-link traversal and episode-to-memory association, while
  historical links and episode references remain preserved.
- Runtime shutdown closes its owned auxiliary memory-structure and
  conversation/episodic connections while leaving caller-owned long-term
  memory stores open. Durable episodic and adjudication records survive
  reopening the same SQLite database; working memory remains session-local
  and is not silently persisted. Long-term record mutations and their audit
  events now commit atomically; episodic multi-row writes and supersession
  adjudications use SQLite transactions with foreign-key enforcement, busy
  timeouts, and full synchronous durability. Supersession chain validation is
  serialized inside an immediate write transaction to prevent reciprocal
  concurrent decisions from creating a cycle. Typed-link creation/retraction
  and waypoint creation/transitions now commit state and audit events atomically
  too. Focused tests cover injected failures in memory, episode, link, waypoint,
  and supersession writes, plus competing supersession decisions; execution
  remains pending.

**Remaining work**
- Add evidence-backed calibration of uniqueness and source-quality signals;
  current values are explicit caller-supplied assessments, not automatically
  inferred reliability scores. Keep this separate from epistemic truth.
- Add policy-controlled working-memory consolidation/retrieval scheduling;
  durable retention is now available through explicit runtime approval, but
  conversation capture remains working-memory-first.
- Expand contradiction review beyond lexical/polarity/temporal/value signals;
  current classifications are candidates only and cannot establish semantic
  contradiction. Explicit supersession adjudication is now available and
  append-only; both original records remain intact.
- Test concurrent access, corrupt snapshots, stale project references, and
  crash injection around every multi-table write; current SQLite reopen and
  supersession persistence paths have focused tests authored but not yet run.
- Measure retrieval quality on held-out queries; lexical overlap is only a
  baseline and must not be described as semantic understanding.

### 2. Understanding the world

**Existing components**
- SemanticCore and the CBit model represent propositions, arguments, roles,
  scopes, typed data, evidence, and assessment.
- WorldModel stores observations separately from interpretations.
- WorldContextEngine records actions, before/after observations, changes, and
  provisional SELF/WORLD/MIXED/UNKNOWN attribution candidates.
- Spatial, temporal, quantity, and event/situation reasoning components exist.

**Remaining work**
- Connect live perception adapters to a common observation contract with
  timestamps, source, visibility, confidence/quality metadata, and environment
  scope.
- Maintain entity identity across observations without merging colliding names
  or labels.
- Integrate event/state transition records with the world model and memory
  while retaining observation provenance.
- Add explicit causal hypothesis generation and tests that distinguish
  intervention evidence from correlation and temporal order.
- Make incomplete coverage explicit: unknown properties, unobserved regions,
  stale observations, and adapter limitations must remain visible.
- Test conflicting sensors, delayed observations, out-of-order timestamps,
  environment resets, and external changes during an Eru action.

### 3. Learning

**Existing components**
- Evidence-backed learning, hypothesis registry, challenge evidence, explicit
  predictions, experiment proposals, scientific learning cycles, and
  observation-driven candidate generation.
- Contradictory outcomes are retained as challenges; missing predictions are
  not counted as failures.
- Candidate generalisations are bounded and provisional.

**Remaining work**
- Integrate learning results with Memory Intelligence and world-model
  observation history through provenance-preserving references, not copied
  untyped facts.
- Add explicit held-out evaluation and drift detection to every generalisation
  path.
- Track why a hypothesis was proposed, which evidence supports/challenges it,
  what tests were run, and why a later adjudication occurred.
- Add noise, missing-feature, irrelevant-feature, duplicate-source, adversarial
  observation, and environment-reset tests.
- Ensure all autonomous experiment entry points use the same current agency
  guard; audit direct adapter execution helpers beyond the scientific runner.

### 4. Agency and independent thought

**Existing components**
- Persistent AgencyLedger for objectives, priorities, curiosity proposals,
  assumption challenges, self-evaluations, disagreements, and action records.
- AgencyCoordinator validates evidence and proposition references against the
  current SemanticCore.
- Evidence-backed disagreement with authority/creator is recorded for review,
  not automatically imposed.
- Consequence-aware action preflight and reusable AgencyActionGuard exist.
- Scientific experiment and live exploration execution boundaries require
  explicit guards and fail closed.

**Remaining work**
- Unify objective IDs and references across AgencyLedger, ProjectMemory,
  planning, and experience records.
- Add dependency-aware goal conflict resolution, explicit goal revision, and
  outcome-linked completion evidence.
- Let curiosity proposals become bounded information-seeking tasks only through
  a policy-controlled tool broker with permission, cost, scope, and provenance.
- Discover relevant evidence candidates automatically, then require the
  coordinator to validate exact proposition/evidence links at use time.
- Audit every direct execution path, including game runtimes, demos, and helper
  methods. The adapter must enforce legality atomically at execution time.
- Add lifecycle recovery tests for interrupted action, stale preflight,
  permission revocation, duplicate execution, and partially recorded outcomes.

### 5. Decision-making and planning

**Existing components**
- Symbolic planning, scenario reasoning, uncertain decision evaluation,
  consequence levels, action evaluation, outcome prediction, and explicit
  decision reports.
- Plans can be inspected and revised; decision reports are not execution.
- Agency preflight provides a separate action permission gate.

**Remaining work**
- Introduce one stable plan record linking objective, subgoals, dependencies,
  resources, predicted outcomes, decision evidence, action authorisations,
  execution records, and observed results.
- Add progress monitoring against explicit success criteria.
- Detect blocked, stale, infeasible, and failed plans separately.
- Require replanning to preserve the failed plan and its outcome history.
- Compare predictions with observed results and feed discrepancies into
  provisional learning/self-evaluation records.
- Test partial completion, resource changes, competing goals, uncertain
  branches, and irreversible consequences.

### 6. Communication

**Existing components**
- CBit message envelopes and conversation loop.
- CBit question interpretation, answer planning/realisation, communicative
  reasoning, dialogue continuity, and durable learning dialogue.
- ReasoningCycle and PreOutputDeliberator review answer basis, communication
  choices, and contextual safeguards before output.
- Output intelligence plans intent, scope, and format, while unsupported
  composition remains explicitly unavailable.

**Remaining work**
- Add a single CBit-native command contract for agency, memory, planning,
  clarification, and adjudication operations.
- Link each explanation to exact reasoning trace, proposition, evidence,
  hypothesis, and decision IDs rather than free-form summaries alone.
- Track unresolved references and dialogue commitments across sessions.
- Detect mismatches between a requested communicative act and available
  supported operation; ask clarification instead of silently reinterpreting.
- Expand detailed answer construction only when the underlying reasoning
  service supports the requested scope.
- Keep translation outside this workstream.

### 7. Self-model and internal state

**Existing components**
- SelfReasoningLedger records candidate self-model claims, capability
  declarations, motivations, decision reflections, and belief-revision
  candidates.
- EmotionalReasoning records typed computational affect-like states,
  interpretations, preferences, and motivation signals.
- ReasoningCycle and PreOutputDeliberator expose structured reasoning and
  communication review traces.
- WorldContextEngine distinguishes SELF, WORLD, MIXED, and UNKNOWN action
  attribution.

**Remaining work**
- Persist self-model records and computational state across sessions with
  explicit provenance and lifecycle.
- Connect capability declarations to executable capability tests and runtime
  health checks; distinguish declared, tested, and unavailable capabilities.
- Track active commitments and current computational state in a bounded,
  inspectable state snapshot.
- Connect affect-like signals to decision features only through explicit,
  testable policies; measure whether they alter prioritisation or abstention.
- Add calibration tests for self-assessment, including overclaiming,
  underclaiming, stale capability declarations, and unavailable dependencies.
- Never represent computational affect as proof of subjective feelings.

## Integration order

The order is dependency-driven, not a claim that later areas are less
important.

1. **Runtime composition and persistence:** finish memory/project integration,
   ownership rules, lifecycle recovery, and stable runtime configuration.
2. **Shared identity and provenance references:** connect memory, world,
   hypothesis, agency, plan, and episode records without merging their stores
   or epistemic meanings.
3. **Unified objective-to-plan lifecycle:** connect goals, subgoals, plans,
   execution authorisation, observed outcomes, and revision history.
4. **World-to-learning loop:** route observations into candidate hypotheses,
   tests, and challenge evidence; retain exceptions and environment scope.
5. **CBit command and explanation surface:** expose existing capabilities
   through explicit CBit contracts and trace references.
6. **Self-model and computational state:** persist capability/commitment state
   and connect it to the integrated decision cycle.
7. **End-to-end beta evaluation:** test multi-session continuity, contradictory
   evidence, stale state, failed plans, unavailable tools, and recovery.

## Persistent engineering backlog

The following are open until implemented and covered by focused tests:

- [ ] Extend caller-owned memory-store lifecycle tests to concurrent access,
      shared SQLite connection stress, and crash-injection recovery. Runtime now
      closes only connections it creates; borrowed long-term stores remain open.
- [ ] Calibrate caller-supplied uniqueness and source-quality assessments
      against source registries and duplicate/near-duplicate evaluation data.
- [ ] Add policy-controlled background consolidation scheduling without
      silently persisting all conversation captures.
- [ ] Improve contradiction candidate recall/precision beyond lexical signals;
      current candidate labels are heuristic, not adjudicated truth.
- [ ] Add append-only supersession reconsideration/reversal and explicit
      multi-source convergence; current adjudications are immutable linear
      one-to-one version links and cannot merge multiple predecessors.
- [ ] Common observation contract and entity continuity across perception.
- [ ] Causal hypothesis and intervention-evidence workflow.
- [ ] Shared provenance references across memory/world/learning/agency/plans.
- [ ] Audit all direct environment execution paths for current authorisation.
- [ ] Unified objective, dependency, plan, and outcome lifecycle.
- [ ] CBit-native commands for memory, agency, planning, and adjudication.
- [ ] Trace-linked explanations and cross-session dialogue commitments.
- [ ] Persisted self-model and computational state with calibration.
- [ ] End-to-end multi-session beta benchmark and failure-recovery campaign.

## Validation discipline

For each item, report separately:
- **Implemented:** code and public contract exist.
- **Tested:** named tests ran and passed in the project environment.
- **Independently verified:** validation was repeated by a separate process or
  reviewer.
- **Remaining limitation:** behavior not covered or not guaranteed.

A full passing test suite does not prove general intelligence, semantic
understanding, complete knowledge, reliable causal discovery, or safe
unrestricted autonomy.
