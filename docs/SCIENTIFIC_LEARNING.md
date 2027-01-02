# Scientific Learning (initial reasoning capability)

## Purpose

Scientific Learning provides a reusable, non-neural workflow for investigating
an unfamiliar environment. It records hypotheses, explicit predictions,
experiment proposals, observations, and the evidence each result contributes.

It is environment-agnostic. The first demonstration environment can be
Minesweeper, but this module contains no Minesweeper rules or game-specific
assumptions.

## General background knowledge

Eru now has a separate, explicit `BackgroundKnowledge` catalog containing
conservative, environment-independent reasoning foundations. Its entries are
labeled as structural assumptions, methodological principles, or definitions.
The initial set covers observation versus truth, missing information as
unknown, association versus causation, temporal sequence versus causation,
testable predictions, tracking relevant experimental conditions, competing
explanations, and the possibility that actions may change an interactive
environment.

These entries are not inserted into `SemanticCore`, are not observations, and
do not become discoveries through repeated use. The initial catalog contains no
Minesweeper rules or other environment-specific answers. It is versioned and
serializable independently.

## Current capabilities

- Maintain explicit, separately labeled background reasoning foundations.
- Generate provisional action/outcome hypotheses from repeated experiments
  with exactly matching recorded starting states and actions.
- Preserve contrary outcomes as challenging evidence; insufficiently repeated
  outcomes are reported rather than treated as support.

- Store provisional environment-model hypotheses in the existing
  `HypothesisRegistry`.
- Propose an experiment with its starting observation, action, purpose, and
  explicit predicted outcome for each hypothesis being tested.
- Rank proposed experiments by how much their predicted outcomes disagree.
  This is an ordinal experiment-design heuristic, not a probability.
- Record an observed result and compare it with each explicit prediction.
- Attach supporting or challenging evidence to the relevant hypotheses.
- Preserve experiment and observation history through a versioned snapshot.
- Reject duplicate evaluation, mismatched starting states, cross-environment
  hypotheses, and malformed snapshot relationships.

A failed prediction is retained as challenging evidence. Missing predictions
are not treated as failures. Evidence does not automatically confirm or reject
a hypothesis.

## Deliberate boundaries of this first slice

The current slice includes a bounded observation-driven hypothesis
generator, explicit symbolic prediction models, an experiment selector, and a
reusable adapter/runner boundary for executing selected experiments.
It still does **not** infer arbitrary causal structures, discover hidden
variables, or guarantee generalization to unseen states. Remaining work
includes:

1. An observation adapter for genuinely interactive environments that
   exposes only what the environment legitimately reveals.
2. More expressive, testable symbolic abstractions beyond bounded state
   property conjunctions.
3. Robust evaluation under noise, missing/irrelevant properties, environment
   drift, and larger action spaces.

Keeping those boundaries explicit prevents an experiment manager from
pretending it has discovered a rule when a developer supplied that rule.

## Symbolic candidate models and discriminating probes

The next layer adds `SymbolicActionOutcomeModeler`, which builds two
inspectable candidate abstractions from repeated recorded trials:

- `EXACT_STATE`: predicts an outcome only when the recorded action and all
  recorded state conditions match.
- `ACTION_ONLY_PLURALITY`: proposes the uniquely most frequent outcome for
  an action across multiple recorded starting states. Contrary observations
  remain attached as challenging evidence; ties produce no broad model.

`SymbolicPredictionEngine` applies these explicit conditions. A condition
mismatch returns `UNKNOWN`, never a negative outcome. Models are scoped to
one environment.

`DiscriminatingExperimentFinder` examines caller-supplied candidate states
and actions, returning only probes where at least two applicable models make
different concrete predictions. It does not execute actions or inspect hidden
environment state. The returned probes can be passed to the existing
scientific experiment ledger with their model hypothesis IDs and predicted
outcomes.

This is deliberately a small first model language. It does not yet infer
arbitrary causal structures, discover hidden variables, or generalize safely
to unseen state dimensions. The action-only plurality model is a competing
candidate abstraction, not proof that state is irrelevant.
 
## Minimal conditional candidate models

`SymbolicActionOutcomeModeler` also searches for compact conjunctions of
state-property values. It considers conditions from one property upward
(default maximum: two properties), groups trials matching each condition, and
proposes a `MINIMAL_CONDITION` model only when at least two matching trials
share one observed outcome. A larger condition is skipped when an already
found smaller condition explains that same outcome for the corresponding
values. Conditions that are equivalent to the full recorded state are left
to the `EXACT_STATE` model.

For example, if `cover=open` repeatedly produces `light_on` while
`switch=off` is constant in those trials, the compact candidate can be
`cover=open -> light_on`; it does not unnecessarily include
`switch=off`. This is a candidate generalization, not proof that the omitted
property is irrelevant. Prediction outside the observed combinations remains
a hypothesis to test, and unmatched required conditions still return
`UNKNOWN`. If later matching trials disagree with an existing conditional
candidate, the new observations are attached as challenging evidence to that
hypothesis; the model is no longer silently treated as consistently supported.

The same ongoing evidence synchronization applies to exact-state and
action-only plurality candidates. Exact-state hypotheses are challenged only
by conflicting outcomes under the same recorded starting state and action;
different starting states do not by themselves falsify an exact-state model.
Action-only hypotheses receive support or challenge evidence from the complete
recorded action sample, including new observations that change a plurality or
turn it into a tie. Challenged models remain provisional candidates and are
never promoted to established truth by this process.

The modeler can search larger conjunctions by setting
`max_condition_count`. The default stays small to keep the search inspectable
and computationally bounded by the chosen condition size.

## Observational state-property analysis

`StatePropertyAnalyzer` compares the outcomes recorded for each value of
each state property, scoped to one environment and action. It reports:

- `DISCRIMINATING`: every pair of recorded property values has disjoint
  observed outcome sets.
- `PARTIALLY_DISCRIMINATING`: some value pairs have disjoint outcome sets,
  while other pairs overlap.
- `NOT_DISCRIMINATING`: all recorded value pairs have overlapping outcome
  sets.
- `INSUFFICIENT_VARIATION`: fewer than two distinct values were recorded.

A missing property is represented explicitly as `None` / `<not recorded>`,
rather than silently discarded. Each profile includes its trial count and
observed outcomes. These labels describe the recorded sample only: they do not
establish causation, prove irrelevance, or guarantee predictions for unseen
states. In particular, `NOT_DISCRIMINATING` means only that the current trials
do not separate outcomes by that property.

## Observation-driven hypothesis generation

The `ObservationHypothesisGenerator` searches recorded observations directly
for repeated state-property/value and outcome patterns. Unlike the compact
modeler, it does not require all matching trials to agree before proposing a
candidate. For each condition and outcome with at least the configured
minimum number of supporting trials (default two), it creates or reuses a
separate provisional hypothesis. Other outcomes observed under the same
condition are attached as challenging evidence. This allows Eru to preserve
competing explanations instead of discarding a mixed pattern.

The generator reports each candidate's condition, outcome, support count,
challenge count, and total matching trials. It also reports patterns excluded
for insufficient support, redundant clean supersets, or adjudicated/terminal hypotheses.
Explicitly confirmed hypotheses are not silently revised by automatic discovery.
Repeated generation reuses matching hypotheses and evidence IDs, avoiding
duplicate evidence. Search is bounded by a configurable maximum condition
size and is scoped to one environment and action.

These are observational candidate explanations only. A generated candidate
does not assert that a condition causes an outcome, does not guarantee
prediction in unseen states, and is never automatically confirmed. Candidate
conditions and outcomes can be used to formulate explicit predictions and
design experiments that distinguish competing explanations.


## Autonomous experiment selection

`AutonomousExperimentSelector` combines the symbolic modeler with
`ObservationHypothesisGenerator` candidates and passes them to the
discriminating-probe finder. This matters when multiple outcomes each have
repeated support under the same condition: the clean-condition symbolic
modeler may omit that mixed pattern, while the observation generator retains
each competing outcome as a separate provisional hypothesis. The selector
uses caller-supplied candidate states/actions, applies each candidate only
when its recorded condition matches, and proposes probes only when at least
two applicable hypotheses make different concrete predictions. Equivalent
patterns already represented by a symbolic model are not added twice. It prefers greater prediction disagreement and then more hypotheses
tested; this is an ordinal heuristic, not a probability or a guarantee of
information gain.

The selector reuses pending equivalent proposals rather than duplicating them.
If one hypothesis is represented by multiple model abstractions that predict
different outcomes for the same probe, that probe is excluded as internally
ambiguous. Rejected and superseded hypotheses are not used. The caller or
environment adapter remains responsible for supplying safe, feasible candidate
states/actions and executing a selected proposal. When a result is recorded
through `ScientificLearningSystem`, it supports matching predictions and
challenges alternatives. No experiment is executed automatically, and no
hypothesis is promoted to truth.

## Orchestrated scientific-learning cycle

`ScientificLearningCycle` coordinates observation recording, direct
observation-driven hypothesis generation, symbolic model generation,
discriminating experiment selection, and result evaluation. Its
`process_observation` method accepts a visible transition from an environment
adapter, records it even when no hypothesis predicted it, generates candidate
patterns for that action, and returns the next selected experiment proposals.

Recording unpredicted observations is essential during initial exploration:
Eru cannot require a hypothesis before it has any evidence from which to form
one. These raw observations are stored in the same append-only observation
ledger and survive snapshots, but they do not automatically support any
hypothesis. Candidate generators attach evidence only when they explicitly
compare a pattern with those records.

The cycle itself does not execute actions. The separate
`ScientificEnvironmentAdapter` protocol defines the execution boundary:
an adapter must validate that a proposal's environment, starting state, and
action are legal and reachable before changing the environment. It then
returns an `EnvironmentExperimentResult` containing the actual visible
pre-action state, outcome, and source label.

`ScientificExperimentRunner` checks that the proposal belongs to its
learning cycle and adapter environment, verifies that the returned state
matches the proposed starting state, and records the result through the
cycle. The runner never receives the environment object, hidden state, or
transition rules. The adapter remains responsible for safety and feasibility;
the runner cannot independently verify that an adapter is honest or safe.

This is the boundary implemented by `MinesweeperEnvironmentAdapter`: expose
only the visible board and legal player actions, not the hidden mine layout.

The earlier cycle-level end-to-end test uses a mock unfamiliar environment to exercise four
unpredicted observations, competing candidate explanations, selection of a
discriminating experiment, and evaluation of the returned result. It tests
orchestration and interface boundaries, not the quality of discovery in a
real environment.

## Evidence and status

Hypotheses remain provisional. Supporting observations can make a hypothesis
`SUPPORTED`; any challenging observation makes it `CHALLENGED`. Neither
status is established truth. Confirmation/rejection remains an explicit
adjudication outside the automatic evidence-counting process.

The system records the source label supplied with an observation, but a source
label alone does not establish source independence or reliability.

## First test environment

Use a small unfamiliar interactive environment (eventually Minesweeper) with
the game-specific rule solver disabled. Keep the environment's hidden state
inaccessible to the observation adapter. Compare Eru's predictions with the
actual observations and print the full evidence trail.


## Opaque environment benchmark

`tests.knowledge.test_scientific_learning_environment` adds a small black-box
benchmark with a visible-only adapter. The environment accepts a visible
state and action, then returns an outcome. Its transition implementation is
kept inside the environment fixture. The learner receives only visible
state/action/outcome records; the adapter owns the environment and implements
the execution protocol without passing the environment object or rule
description to the learner.

The training set varies two visible properties and repeats each condition.
The benchmark then tests predictions on held-out states containing a switch
value absent from training. It checks that the observation-driven generator
retains the simpler repeated surface/outcome patterns, that the symbolic
prediction engine applies those conditions to the held-out observations, and
that an unmatched condition returns `UNKNOWN`.

This is a controlled interface and generalization test, not evidence of
general-purpose scientific intelligence. The fixture has a deliberately
simple deterministic mechanism and a small, known set of visible properties.
Additional robustness cases now cover:

- **Noisy outcomes:** a repeated pattern remains available, but contrary
  observations are retained as challenge evidence. The current system does
  not estimate a noise distribution or calculate calibrated probabilities.
- **Missing and irrelevant properties:** compact candidates can use the
  consistently observed relevant field without requiring a sometimes-missing
  field or adding a constant field. This is evidence about the sampled cases,
  not proof that omitted properties are causally irrelevant.
- **Multiple actions:** discovery is scoped independently by environment and
  action, preventing observations from different actions from being merged.
- **Behavior changes:** contradictory outcomes under the same visible
  condition preserve competing candidates and challenge both explanations.
  The current learner detects inconsistency but does not yet infer the timing,
  cause, or dynamics of environment drift.

The adapter execution tests also verify that a selected proposal is executed
and recorded through the runner, and that a result reporting the wrong
starting state is rejected without evaluating the proposal.


## Temporal outcome-shift detection

`TemporalOutcomeShiftDetector` compares adjacent fixed-size windows of
observations for the same exact visible state and action. It reports a
suspected shift only when the earlier window is internally consistent, the
recent window is internally consistent, and their outcomes differ. Each
reported shift retains the observation IDs in both windows so the evidence
can be inspected.

This is a conservative sample-level detector, not a statistical change-point
model. It does not infer when within the interval the environment changed,
why it changed, whether a hidden variable changed, or whether the new outcome
will persist. Unstable windows are not labeled as a shift. The detector uses
the append order of the observation ledger and analyzes each exact
state/action pair independently.


### Noisy and multi-action observation test

The environment test suite includes a scripted noisy observation stream with
two visible surface patterns, varying irrelevant fields, and occasional
contradictory outcomes. It verifies that dominant patterns retain both
supporting and challenging evidence, that irrelevant fields can be omitted
from the minimal condition, and that discovery remains scoped to the requested
action. This is a deterministic robustness test, not a statistical estimate
of noise rates or a claim of probabilistic learning.

## Bounded initial exploration policy

`InitialExplorationPolicy` supplies a deterministic bootstrap schedule for
the period before Eru has competing hypotheses to distinguish. It takes
explicit candidate visible states and candidate legal actions from the
caller, then schedules each unique state/action pair once per repetition
round. The schedule is round-robin and can be capped with `max_trials`.

This is intentionally a coverage policy, not an information-gain optimizer.
It does not invent states or actions, establish that the candidate set is
complete, inspect hidden environment state, or execute trials. The caller
must validate each scheduled pair and obtain its observation through the
environment adapter. Repetitions are explicit because repeated observations
are needed before the existing discovery components can propose patterns.

## Bounded scientific exploration session

`ScientificExplorationSession` connects the bootstrap policy, observation
cycle, experiment selector, and adapter runner. It first executes the bounded
initial coverage schedule, recording every returned visible observation.
It then repeatedly selects and executes a discriminating proposal until the
total trial budget is exhausted or no such proposal is available.

The adapter must implement `execute_trial(state, action)` for unpredicted
bootstrap observations as well as `execute_experiment(proposal)` for
prediction-testing experiments. Both methods return the same validated
visible-result structure. The session checks environment identity and exact
starting-state agreement before recording bootstrap evidence; the experiment
runner performs the corresponding checks for selected proposals.

The report distinguishes initial coverage trials from discriminating
experiments and states why the run stopped. The session does not invent
candidate states/actions, inspect hidden environment state, estimate
probabilities, or promote hypotheses. Its total number of executions cannot
exceed `max_trials`.


## Sequential interactive exploration

Stateful environments need a different driver from the resettable
`ScientificExplorationSession`. `InteractiveScientificExplorationSession`
uses a live adapter with four operations: observe the current visible state,
list currently legal actions, execute one action, and report whether the
episode is terminal. It never asks the adapter to recreate an arbitrary past
state or repeats an action against a stale observation.

The session first asks the existing selector whether competing provisional
models distinguish any currently legal action from the exact current visible
state. If so, it executes that proposal and records its result against the
explicit predictions. Otherwise, it uses a caller-supplied legal-action policy
(the default is simply the first legal action), records the unpredicted
observation, and continues from the newly observed state. The default policy
is a transparent fallback, not an information-gain strategy or a domain
solver. The action budget is enforced across both kinds of execution.

The adapter is the trust boundary: it must not include hidden environment
state in `observe()`, action results, or source metadata. The session checks
that every returned transition began at the exact state it just observed and
that any selected proposal's action is currently legal. These checks catch
stale or inconsistent adapter responses; they cannot prove that an adapter
has not leaked hidden information through its visible fields.

The generic session remains game-agnostic; its observation-driven hypotheses
do not independently encode Minesweeper rules, and its state-property
abstractions are not a Minesweeper solver. Domain-specific rules belong in a
separate adapter or policy plugin and must be evaluated separately. This keeps
the generic interaction layer reusable without pretending that its general
learning capabilities solve every game.


## Grid-world interactive benchmark

`GridWorldBenchmark` is the first concrete adapter for the sequential
interactive exploration interface. Its environment exposes only the current
cell category and the four neighboring cell categories. It does not expose
coordinates, the complete layout, or the transition implementation. Movement
attempts into walls are legal observations with a `BLOCKED` outcome, so the
learner can test competing action/outcome explanations.

Training can use multiple layouts under one environment-family identifier.
The benchmark then builds symbolic candidate models from the accumulated
training ledger. Held-out evaluation runs on a separate adapter and reports
correct, incorrect, unknown, and ambiguous predictions independently. Held-out
transitions are deliberately not written into the training ledger.

This benchmark is a narrow integration test, not a claim of general
intelligence. The current learner's bounded state-condition search may only
generalize where local visible features repeat. Accuracy is reported only
alongside coverage; UNKNOWN and AMBIGUOUS predictions are not silently counted
as correct. The direction-sweep policy is a deterministic exploration policy,
not a shortest-path planner.


## First game plugin: Minesweeper

`MinesweeperEnvironmentAdapter` now implements the same live-environment
contract used by the grid-world benchmark. It owns the hidden mine coordinates
and exposes only the visible board, dimensions, status, legal actions, and
visible action results. Hidden coordinates are not included in observations
or result metadata.

`MinesweeperReasoningPolicy` is an optional domain plugin. It delegates
visible-board constraint analysis to the existing `MinesweeperReasoner`,
chooses a logically forced safe reveal or mine flag, and returns `None`
when the visible board does not force a move or contains a contradiction.
The generic interactive session now treats `None` as an explicit
`ACTION_POLICY_ABSTAINED` stop rather than inventing a move.

Domain-controlled games can set
`use_discriminating_experiments=False`. This prevents the generic
scientific-experiment selector from overriding the game's own policy with a
merely informative but strategically unsafe legal action. The observation
ledger and generic session remain reusable; only the adapter and action
policy are Minesweeper-specific.

This integration validates the plugin boundary and safe abstention. It does
**not** demonstrate that the generic symbolic learner has independently
discovered Minesweeper's rules: the Minesweeper policy uses a separately
implemented constraint reasoner. That distinction is intentional and must
remain visible in evaluation reports.

The existing browser lab at `demos/minesweeper_web/` now routes each Eru move
through `InteractiveScientificExplorationSession`. The browser interface and
its board-generation engine remain in place; the Python game adapter owns the
hidden layout, while the action policy receives only the visible observation
and legal actions. Each executed move is recorded in the generic scientific
learning observation ledger. Discriminating experiments are disabled for this
game so generic probes cannot override the Minesweeper policy. Deductions,
risk, and lookahead remain selectable policy modes; uncertain choices remain
clearly distinct from logical deductions.

The same contract is intended for Chess and other turn-based environments.
A Chess adapter would expose the current visible position, legal moves (for
example, UCI strings), terminal status, and the result of executing a move.
A Chess policy/search module would choose among those legal moves. The
interactive session, observation ledger, hypothesis lifecycle, and evidence
handling would not need to be rewritten. Only the adapter and optional
domain-specific policy/rule module would be added.


### Running a first complete Minesweeper episode

The adapter supports a safe first-reveal rule by default. If the opening
reveal would hit a mine, the adapter relocates that mine to the first eligible
hidden safe cell before revealing the opening cell. This is an explicit
environment rule, not a deduction by Eru. The policy uses the first hidden
cell as its opening move only while the board has no revealed clues; after
that, it chooses only deductions supported by visible constraints and
abstains when none are available.

A complete episode can use the generic interactive session with
`MinesweeperReasoningPolicy` and
`use_discriminating_experiments=False`. The browser lab uses the same session
with a richer lab policy that preserves its deductions, risk, and lookahead
modes. It calls the session with a one-action budget for each browser Step,
allowing the existing playback controls to remain responsive. The lab's board
generator creates the configured empty opening before the adapter is
initialized; that setup is performed by the game engine, not inferred by Eru.
The episode ends when the game is won/lost, the action budget is exhausted,
or the policy abstains.


## Minesweeper experience-learning mode

The browser lab includes a separate `learn` decision mode backed by
`demos/minesweeper_web/learning.py`. It does not call
`MinesweeperReasoner`, `MinesweeperRiskEstimator`, or
`MinesweeperLookahead` when selecting an action. It receives only the adapter's
visible board and legal actions.

The game plugin describes each candidate reveal using a richer, visible
context. It records the symbol in each of the eight directional neighboring
positions (including board edges), the value and local visible context of each
neighboring clue, aggregate hidden/flagged/revealed counts, board dimensions,
and whether the target is a corner, edge, or interior cell. It does not receive
or record hidden mine coordinates or the hidden total mine count as an
observation feature. It records the observed result as either `SAFE_REVEAL`
or `MINE_HIT`, then delegates candidate generation and evidence tracking to
the existing generic `ScientificLearningCycle` and
`ObservationHypothesisGenerator`.

The observation-hypothesis search remains bounded to conditions containing at
most two features. The richer vocabulary therefore allows directional and
contextual feature pairs to be considered without an uncontrolled explosion
of large feature combinations. It is still a limited empirical pattern learner,
not a complete spatial model or Minesweeper solver.

The learner is shared across games while the local lab server process remains
running. It proposes patterns only after repeated support (minimum two
observations). A matching, unchallenged safe-reveal pattern may guide a later
exploratory choice. Conflicting patterns are not used for a learned-safe
recommendation. When no sufficiently supported pattern matches, the learner
chooses a hidden cell for further exploration. It never flags a cell based on
learned experience.

These recommendations are empirical predictions, not logical deductions or
proofs. A learned-safe recommendation can still hit a mine. All hypotheses
remain provisional; this mode does not promote anything to established truth.
The game adapter continues to own and conceal the actual mine layout.

This first version is deliberately bounded: it learns local reveal-outcome
regularities, not a complete formal Minesweeper rule system. It does not yet
persist its learning snapshot across server restarts, and its neighborhood
feature vocabulary is a game-plugin abstraction rather than a universal
environment representation. The generic learning ledger and hypothesis
generator remain reusable by other environment plugins.


The learning panel also reports cumulative games started, wins, and losses
for the lifetime of the running lab server. A game is counted when its board
is generated; stalled and error sessions count as games played but not as wins
or losses. The browser's **Loop games** control can
automatically start a fresh randomly seeded board after each win or loss.
Pausing the loop stops future games without clearing the learner's evidence
or counters. These in-memory counters and learning observations reset when
the server process restarts.


## Generic teacher guidance interface

`TeachingInterface` in `eru/knowledge/core/teaching_interface.py` records
teacher interventions independently from observations, hypotheses, and
reasoning conclusions. It supports four domain-neutral guidance kinds:

- `REDIRECT`: point Eru toward relevant visible evidence or a relationship.
- `QUESTION`: ask Eru to inspect a possibility or compare explanations.
- `TEACH`: introduce a candidate concept or rule for Eru to evaluate.
- `CORRECT`: identify a suspected error or overlooked piece of evidence.

Every guidance record retains its environment, teacher identity, source,
optional scope, and optional visible context. Reviews are separate,
append-only records with a rationale and optional evidence/hypothesis
references. A later review does not erase an earlier one.

Review statuses describe Eru's current handling of the guidance. In
particular, `SUPPORTED_AS_HYPOTHESIS` means only that evidence currently
supports a provisional hypothesis; it is not truth confirmation and does not
modify the hypothesis registry or proposition truth state. Automated teachers
use the same interface and provenance fields as human teachers.

The generic interface is integrated with the Minesweeper learning
demonstration. Its browser panel accepts a guidance kind, a short text prompt,
and a structured investigation scope. The supported Minesweeper scopes are
directional neighbors, nearby clue context, board position/count context, and
general exploration. The structured scope—not an assumed interpretation of
arbitrary prose—changes which visible contexts or learned candidates receive
priority. For example, directional guidance prioritizes targets with more
visible neighboring positions and evaluates hypotheses conditioned on
directional features.

Guidance is recorded with its source and a separate
`INVESTIGATING` review. The prompt text remains available for audit; the
current Minesweeper adapter does not claim to semantically understand arbitrary
natural-language instructions. The teacher cannot specify a target cell,
supply hidden mine locations, dictate an action, or directly change a
hypothesis outcome. Eru still chooses among legal reveal actions using its
own learner, and all learned patterns remain provisional. The same
`TeachingInterface.submit` boundary is available to future automated teachers.

## Relational numeric rule discovery

`RelationalRuleDiscoverer` adds a generic first step beyond exact feature-value
patterns. It searches recorded numeric properties for reusable relationships:
pairwise equality/ordering and small three-property addition/subtraction
expressions. Property names act as variables and observed numbers are values,
so records such as `clue=1, hidden_sources=1` and
`clue=3, hidden_sources=3` can support the same candidate
`clue == hidden_sources`, even when unrelated fields differ.

This component does not know what a clue, source, mine, or safe outcome means.
An environment adapter may expose named numeric observations, but it does not
supply the relationship being sought. The discoverer compares candidate
expressions against the append-only observation ledger, attaches both
supporting and challenging observations, and leaves every generated rule
provisional. A later counterexample challenges the existing candidate without
rewriting earlier observations.

The initial expression grammar is deliberately bounded and transparent. It
does not yet discover arbitrary formulas, nested relations, quantifiers,
causal structure, or variable-role equivalence. It may generate spurious
associations; those are candidates to test, not conclusions to trust. The next
integration step is to expose useful numeric measurements through environment
adapters and use the relational candidates to propose discriminating
experiments.

## Inspectable relational discovery lab

Run `python -m demos.relational_rule_lab` to exercise the generic discoverer
against two synthetic environments. The first varies numeric values and
irrelevant noise, then includes a same-expression counterexample. The second
contains three-property arithmetic cases. The data labels are intentionally
generic; no Minesweeper relationship is supplied.

Each candidate now has a plain-language explanation before its technical
expression. It describes the relationship in ordinary words, how many
examples were checked, what outcomes occurred when the relationship was
present, and what happened when it was absent. It then gives a cautious
assessment:

- **Promising in this sample:** the target outcome appeared whenever the
  relationship held, and did not appear in the checked examples where it was
  absent.
- **Mixed evidence:** at least one example had the relationship but a
  different outcome.
- **Does not distinguish the outcome:** the target outcome also appeared
  when the relationship was absent.
- **Not tested against counterexamples:** no checked example lacked the
  relationship.

These labels compare only the recorded examples. They are not probabilities,
confidence scores, causal explanations, or proof of a universal rule. Missing
numeric fields are excluded from the comparison rather than treated as
examples where a relationship was false.

The demo prints only the two highest-ranked candidate explanations per
environment to keep the output readable; the full candidate list remains
available in the discovery report. Technical expressions and individual
evidence traces remain available for audit. This is an explanation of the
explicit evaluation trace, not hidden chain-of-thought.

Additional automated tests cover equality generalization, arithmetic,
ordering, counterexamples, missing/non-numeric fields, plain-language
explanations, comparison against examples where a relationship is absent, and
environment/action isolation. A candidate association is not a causal
explanation or proof of a universal rule.


## Open-ended 2D object-world lab

Run `python -m demos.object_world_lab` to watch a small 4x4 world with an
agent, a movable crate, a lever, and a lamp. The world exposes its current map,
object positions/states, and currently available actions. The adapter owns the
transition mechanics and rejects actions that are not currently available.

There is deliberately no objective, reward, score, win, loss, or terminal
state. The demo stops only after a fixed action budget. The baseline action
policy chooses the currently available action it has tried the fewest times;
this is an explicit exploration baseline, not a claim that Eru has developed
general autonomous goals or a complete action-planning capability.

Every step records the visible state before the action, the selected action,
the observed effect, and the visible state afterward. The interactive
scientific-learning session also records the before-state/action/outcome in
the append-only learning ledger and runs the existing observation-based
hypothesis generator. The full transition history is retained by the adapter
for inspection. No hidden map or hidden object state is exposed.

The environment is intentionally small and deterministic so that action
selection and state changes can be inspected. It is a first open-ended
interaction testbed, not yet a general-purpose 2D simulator or evidence that
the learner understands object affordances.


## Side-view block sandbox browser lab

Run `python -m demos.object_world_web.server` and open
`http://127.0.0.1:8766` to explore a small side-view block world. The
procedurally varied world contains a surface, dirt and stone layers, trees,
leaves, a water feature, and open underground pockets. The browser renders
only the currently explored viewport; the environment retains the complete
world and sends Eru the visible viewport, inventory, and legal action list.

Eru can move horizontally, jump, drop, mine adjacent materials, chop wood,
and place collected blocks. Mining changes the tile and inventory; placing a
block changes the terrain again. The camera follows the agent and newly
visited cells become visible. The environment has no goal, score, reward,
win, loss, or terminal state.

The current `CuriosityPolicy` is an explicit bootstrap heuristic. It
prioritizes currently legal gathering interactions, then placement, then
movement, with position-and-action repetition counts so it does not simply alternate between two directions. It is not a learned Minecraft
strategy, a planner, or evidence that Eru understands the world. The generic
interactive scientific session records each visible before-state, action,
and outcome. All generated hypotheses remain provisional.

The adapter now gives every generated or placed block a stable object ID
within the current world session. Each action experience retains the acting
player's absolute coordinates plus the target object's absolute coordinates,
relative x/y offsets, tile type, object ID, and a named spatial relation such
as `LEFT_OF_PLAYER` or `BELOW_PLAYER`. The observation ledger retains all of
that raw context. For hypothesis discovery, the adapter also supplies a
compact `learning_features` projection containing only relative offsets,
target material, and spatial relation. The generic hypothesis generator uses
that projection when present and otherwise preserves its existing behavior.
This prevents different absolute coordinates, unique IDs, or rendered maps
from being treated as different learning problems when the interaction is
otherwise the same. These features are observations, not pre-supplied rules.

Grass can be mined for dirt. Digging away the block supporting the player
causes the player to fall until supported again, and the world exposes
individual blocks above, below, left, and right as interaction targets. The
current physics remain deliberately simple: jumping is a one-cell upward
impulse, and this is not yet a complete platform-physics simulation.

This is an initial interaction sandbox, not a full Minecraft clone. It does
not yet include crafting recipes, enemies, health, day/night, flowing liquids,
or equipment. Spatial observations and transition effects are evidence for
the generic learning system; the environment adapter alone defines physical
mechanics. No game-specific rule is added to the generic learning/session
layer.


### Curiosity and human-play modes

The browser lab has two ways to interact with the same world and learning
ledger:

- **Curiosity mode:** Eru uses an inspectable spatial novelty heuristic
  to choose among currently legal actions. Hypotheses are generated from
  observations, but candidate hypotheses do not each trigger a separate
  world-configuration experiment. This keeps action selection from becoming
  an exercise in enumerating possible states. The heuristic is still a
  hand-designed baseline, not an intrinsic drive or evidence of understanding.
- **You play · Eru watches:** the human selects legal actions through the
  browser. The server executes them through the same environment adapter and
  records each visible transition in the same scientific-learning ledger,
  with a `human-player` source. Hypothesis discovery runs on those observations.
  Human actions do not get mistaken for Eru-selected actions.

The two modes share the world and evidence model, but only one controls actions
at a time. Switching modes does not erase observations. Resetting the world
starts a fresh session and learning ledger. In player mode, Eru observes the
visible state and consequences; it is not given hidden terrain information.


## Mandatory execution authorization

Every adapter execution through the scientific runners now requires an explicit
`ActionGuard`. The selected-experiment runner checks it immediately before
execution; the bounded exploration session checks it before both bootstrap
trials and selected experiments; the live interactive session checks it before
every action. Missing guards are rejected at construction. Refusal, a
non-boolean result, or a raised guard exception prevents the adapter call.

A production guard should be an `AgencyActionGuard` backed by a fresh
`ActionDeliberationSpec` for the current visible state, including current
SemanticCore evidence, consequence level, reversibility, and authorization.
A local legality check in a synthetic demo is not a substitute for this
evidence-backed gate in a real environment. Direct adapter calls outside these
orchestration classes remain a separate audit requirement.
