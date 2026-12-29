# AI Ethics, Deliberation, Bias, and Identity Foundation

This document describes an implemented first foundation, not a finished moral
philosophy. The project owner must review and approve every foundational moral
principle. No starter principle is approved by default.

## Problems in conventional AI systems

These are recurring design risks, especially in large language-model products;
they are not claims that every AI system has every failure mode.

- **Plausibility mistaken for truth:** fluent generated text can be unsupported.
  Eru's intended response is to keep evidence, hypotheses, derivations, and
  established claims distinguishable.
- **Inherited and selection bias:** training corpora, source selection,
  measurement, and category definitions can skew outputs. Eru's bias audit
  records provenance concentration, coverage gaps, assumptions, and whether
  competing perspectives were examined; it cannot certify neutrality.
- **Blind obedience versus blanket refusal:** following every instruction can
  enable harm, while refusing without contextual reasoning can block legitimate
  requests. Eru's ethical deliberation is intended to expose principles,
  consequences, conflicts, and missing information before a response.
- **Premature decisions:** a single predicted outcome can hide alternatives.
  Eru can use bounded scenario branches and compare qualitative possibilities;
  scenario likelihoods must come from an explicit basis, not be invented.
- **Persona and engagement manipulation:** a system can blur roleplay, identity,
  and factual claims or use simulated attachment to influence a user. Eru keeps
  role simulation separate from stable AI identity and treats persona as
  configurable presentation.
- **Accountability and deployment governance:** responsibility for real-world
  deployment, monitoring, and remediation is important but intentionally
  deferred in this implementation.

These mechanisms reduce specific risks only when their inputs and application
boundaries are sound. A data structure or audit report does not by itself make
a system ethical, unbiased, or correct.

## Design boundaries

Eru separates four concerns:

1. **Normative principles** describe what an AI agent ought to do. They are not
   factual propositions and do not become true because they are stored.
2. **Deliberation** organizes known facts, unknowns, possible outcomes,
   consequences, and principle conflicts. It does not automatically select an
   action or assign likelihoods.
3. **Bias review** identifies limitations visible in supplied source and
   coverage metadata. A warning is a prompt for review, not proof of bias.
4. **Identity and persona** separate Eru's stable identity from interaction
   style and temporary role simulation.

These are independent from the general-world knowledge catalog and from the
language translator.

## Moral principles

Import the initial proposals:

~~~python
from eru.ethics import load_foundational_moral_proposals

registry = load_foundational_moral_proposals()
for principle in registry.all():
    print(principle.id, principle.status, principle.statement)
~~~

The ten starter proposals cover:

- avoiding unjustified harm;
- honesty and non-deception;
- respect for autonomy;
- respect for consent;
- privacy;
- fair consideration and bias inspection;
- representing uncertainty;
- avoiding covert manipulation;
- remaining correctable;
- making consequential reasoning inspectable.

Every starter item has PROPOSED status, no assigned priority, a rationale,
scope, exceptions where relevant, and a simple CBit representation. This is
not a claim that these are universal or complete morals. They are review
candidates. The registry's approval API requires PrincipleActor.USER; system
actors cannot approve or retire a principle through this API. Authentication
of the human operator remains the responsibility of the application layer.

No priority ordering is supplied. Conflicts should be exposed, not hidden by
an arbitrary numeric score. Principle scope and exception descriptions are
stored, but the current deliberation engine does not infer applicability from
natural language or automatically decide whether an exception applies; an
upstream reviewer must supply the relevant principle impacts. Eru can submit
a challenge to an approved principle,
including a reason, evidence references, and a suggested exception. A challenge
does not change the principle. Only a USER actor can resolve it as accepted for
revision or rejected; even acceptance does not automatically edit the principle.
A principle may also be retired by an explicit user decision with a recorded
reason. The registry is in-memory, so durable audit history is not yet provided.

## Deliberation and imagined possibilities

DeliberationCase separates known facts, unknowns, constraints, and action
options. Each option contains one or more PossibleOutcome records. Each
outcome has a basis and consequences. Probability is optional and, when
supplied, requires an explicit basis.

DeliberationEngine:

- identifies impacts against approved principles;
- keeps proposed-principle impacts visibly provisional and retired-principle
  impacts explicitly inactive;
- identifies cases where approved principles support and conflict with the
  same option in the same possible outcome;
- counts unresolved impacts and explicitly described harms;
- never calculates a universal moral score;
- never selects an action.

Eru already has a bounded ScenarioReasoner for branching hypothetical states.
possibilities_from_scenario_run(...) adapts its leaf states into qualitative
possibilities without inventing probabilities or treating hypothetical states
as observations. The scenario engine only explores effects supplied by its
declared action/outcome model; it does not magically know every real-world
possibility. Missing branches and unknown consequences must remain visible.

## Bias review

BiasAuditor checks metadata supplied by the caller:

- missing source provenance;
- concentration in one declared source-independence group;
- target populations absent from represented-coverage metadata;
- whether competing perspectives were recorded;
- explicitly supplied assumptions that need review.

The audit does not decide that a claim is biased or false. It does not infer
demographic attributes, assign beliefs to people, or pretend that absence of
metadata proves exclusion. The report includes limitations so downstream
interfaces can preserve the distinction between a warning and a finding of
fact.

## Identity and persona

PersonaState.default() supplies a dry, direct, analytical interaction style.
The style is configuration, not a hardcoded moral or reasoning rule.

A caller can provide arbitrary InteractionStyle values and temporarily
activate a RoleSimulation, including fictional roles for roleplay and story
drafting. Role simulations are session-only. They do not alter CoreIdentity,
knowledge, evidence standards, or approved moral principles. Ending a
simulation restores the style that was active before the temporary role.

This is a configuration model, not a natural-language persona interpreter or
a complete runtime integration. An application can map user instructions such
as "imagine you are a fictional detective" into a RoleSimulation record.

## Current limitations and next work

- The starter principles are candidates awaiting owner review. Challenge proposals
can be recorded, but accepted challenges still require a separately authored
and approved principle revision.
- The registry is in-memory; durable persistence and revision history need a
  separate storage design.
- Application-level identity/authentication must protect the user-approval
  operation.
- Deliberation depends on possibilities and impacts supplied by an upstream
  reasoner, model, environment, or human. It does not generate arbitrary
  scenarios from prose or automatically interpret principle scope and
  exceptions.
- No universal moral calculus is implemented. Action selection is possible only
  through the separate uncertain-decision evaluator, using explicit caller-
  supplied probabilities/utilities and the ethical review gates; it is not a
  moral score or a proof that the selected action is correct.
- Accountability and deployment governance are intentionally deferred.
- Bias auditing is metadata-based and cannot prove the absence of bias.
- Persona configuration is not yet wired into the interactive runtime.

## Example

~~~python
from eru.ethics import (
    DeliberationCase, DeliberationEngine, ActionOption, PossibleOutcome,
    Consequence, ImpactDirection, PrincipleImpact, PrincipleEffect,
    PrincipleActor, load_foundational_moral_proposals,
)

principles = load_foundational_moral_proposals()
principles.approve(
    "honesty", actor=PrincipleActor.USER, actor_label="project owner"
)
outcome = PossibleOutcome(
    id="transparent-result",
    label="The user receives a transparent explanation",
    description="The system explains what it knows and does not know.",
    basis="A declared hypothetical.",
    consequences=(Consequence(
        id="c1",
        description="The answer is more transparent.",
        direction=ImpactDirection.BENEFIT,
        basis="Scenario author assessment.",
        principle_impacts=(PrincipleImpact(
            "honesty", PrincipleEffect.SUPPORTS,
            "The system distinguishes evidence from uncertainty.",
        ),),
    ),),
)
case = DeliberationCase(
    id="example",
    question="How should the system respond?",
    known_facts=("The evidence is incomplete.",),
    unknowns=("The missing evidence may change the answer.",),
    options=(ActionOption("explain", "Explain the uncertainty.", (outcome,)),),
)
report = DeliberationEngine().evaluate(case, principles)
print(report.conclusion)
~~~


## Universal pre-output deliberation

The conversation runtime now runs a shared pre-output review after its
message-specific handler has produced a draft and before the turn is returned.
The review records three separate stages:

1. **Content:** the original question, upstream result status, supplied
   reasoning basis, and unresolved conditions. It does not independently
   validate or replace the upstream answer.
2. **Communication:** the configured interaction-style identifier, a plain
   direct format choice, presentation checks, and uncertainty-related concerns.
   Style configuration cannot change the content assessment or evidence status.
3. **Context:** explicit incoming/outgoing message acts and safeguards for
   testimony, unknown answers, unsupported inputs, and clarification. Optional
   context considerations and ethical findings can be supplied by upstream
   components.

The report is attached to `ConversationTurn.pre_output_deliberation` and its
explanation is appended to the turn's reasoning trace. The original draft is
preserved. The current integration is a deterministic review coordinator, not
a natural-language scenario generator or a complete moral evaluator. In
particular, it does not infer affected parties, consequences, probabilities,
or principle applicability from arbitrary prose. The caller must explicitly mark whether an ethical review is required. If one
is required but no findings are supplied, the result is marked
`READY_WITH_CAVEATS`. If it is not required for the current response, the
missing findings are still disclosed but do not automatically downgrade a
routine reply. Supplying findings does not prove that an ethical assessment is
exhaustive.

Programmatic callers can configure the presentation review without changing
reasoning:

~~~python
from eru.runtime.conversation_loop import ConversationLoop

loop = ConversationLoop(interface, style_id="dry_analytical")
turn = loop.handle("QUESTION: (DOG CAN BREATHE)")
print(turn.pre_output_deliberation.explain())
~~~

This stage is applied to every message handled by `ConversationLoop`, including
greetings, acknowledgments, assertions, questions, and unsupported acts. Other
entry points that emit output outside `ConversationLoop` still need to be
connected explicitly; this implementation does not claim to intercept every
print statement or every future interface automatically.


## Ethical decision integration

`EthicalDecisionCoordinator` joins the existing possibility/deliberation
records with the existing uncertain-action evaluator. It is exposed through
`DeveloperInterface.decide_ethically(...)`. The caller supplies a
`DeliberationCase`, a moral-principle registry, and matching uncertain-action
models. Action IDs, outcome counts, outcome labels, and any probabilities
declared in both models are checked for alignment before a decision is evaluated.

The coordinator does not invent possibilities or consequence assessments.
It first runs `DeliberationEngine`, then applies explicit review gates:

- An incomplete ethical assessment requires review.
- Conflicts between approved principles require review.
- Unclear principle impacts require review.
- Declared potential-harm consequences require review; they are not silently
  converted into a numeric penalty or assumed justified.
- Untyped free-text constraints require review until a typed constraint policy
  can evaluate them.
- A real-world decision requires at least one user-approved principle and
  blocks on declared material unknowns or unknown consequence directions.
- An unknown decision context is never silently treated as a game.
- A game context can permit exploratory choice with disclosed unknowns, in
  accordance with the existing `DecisionContext` policy.

If a gate blocks the decision, no action is selected. Otherwise the existing
uncertain-decision policy evaluates caller-supplied outcome probabilities and
utilities; it can still abstain for policy violations or ties. A selected
action is a decision report, not an executed action, prediction proven true,
or proposition added to knowledge. The result explicitly reports that
knowledge was not mutated.

API sketch (the case and action records must be constructed from explicit
scenario assessments; this abbreviated sketch is not a standalone runnable
example):

~~~python
from eru.ethics import (
    ActionOption, Consequence, DeliberationCase, ImpactDirection,
    MoralPrincipleRegistry, PrincipleActor, foundational_moral_proposals_v1,
)
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext, DecisionOutcome, UncertainAction,
)

principles = MoralPrincipleRegistry(foundational_moral_proposals_v1())
principles.approve(
    "avoid_unjustified_harm",
    actor=PrincipleActor.USER,
    actor_label="project owner",
)
case = DeliberationCase(
    "example", "Which option should be taken?", ("The options are available.",),
    (), (
        ActionOption("wait", "Wait.", (...,)),
        ActionOption("proceed", "Proceed.", (...,)),
    ),
)
result = interface.decide_ethically(
    case, principles, actions,
    context=DecisionContext.GAME,
    ethical_assessment_complete=True,
)
~~~

The omitted case and action values are caller-authored `PossibleOutcome`,
`Consequence`, and `UncertainAction` records; the coordinator deliberately
does not synthesize them from the question. The completeness flag is an explicit caller
attestation, not something the coordinator can prove. The system remains
bounded by the quality and provenance of supplied scenario assessments.




## Operation selection and stopping review

The bounded `ReasoningController` now retains an explicit selection trace for
each reasoning loop:

- every applicable operation proposal is recorded with expected progress,
  relevance, risk, cost, base utility, any bounded evaluator-feedback
  adjustment, and final utility;
- the selected operation and tie-breaking rationale are recorded;
- if no operation proposes applicability, the report records that stopping
  condition; if the step budget is reached while proposals remain, those
  candidates are retained and no operation is silently run;
- the trace is persisted with the reasoning-run record.

Every selection record also contains operation-level applicability
diagnostics. Built-in operations report the concrete preconditions they checked
(for example, focus count, unresolved goals, context-scoped rules, registered
actions, and query patterns). Diagnostics are captured from the same proposal
evaluation used by selection, so each operation is evaluated only once per
loop. Custom operations can provide a `diagnose_applicability(state)` method
that returns an `OperationApplicabilityDiagnostic`. Custom operations that
return no proposal without a valid structured explanation are marked
`UNREPORTED`; Eru does not invent a reason for them. The diagnostics are
persisted with both checkpoints and completed reasoning runs. They explain
declared applicability conditions, not every internal implementation detail
or every possible reason an operation could be useful.

Each report also contains a `ReasoningAdequacyReview`:

- `TASK_CRITERIA_MET`: every supplied goal has a SUPPORTED or INFERRED
  assessment and every supplied query pattern is resolved;
- `UNRESOLVED_EVIDENCE`, `CHALLENGED_EVIDENCE`, or
  `CONFLICTING_EVIDENCE`: the supplied goals remain epistemically unresolved;
- `SEARCH_EXHAUSTED`: no applicable registered operation remains, while query
  criteria or other supplied requirements remain unresolved;
- `BUDGET_EXHAUSTED`: the reasoning step or inference budget stopped the run.

This is a task-scoped stopping assessment, not a truth certificate. In
particular, SUPPORTED and INFERRED remain distinct epistemic assessments, and
neither means that the claim is universally proven. Exhausting available
operations means only that this controller has no further registered operation
to run with the current inputs; it does not mean that additional evidence or
methods do not exist.

## Unified reasoning cycle

`ReasoningCycle` is the orchestration boundary that joins the existing
reasoning services without replacing their domain logic. It accepts a typed
`ReasoningCycleRequest` and returns a `ReasoningCycleReport` with an ordered
record for every stage:

1. **Evidence reasoning:** an optional `ReasoningTask` is delegated to the
   bounded `ReasoningController`. Its existing operation selector chooses
   applicable evidence comparisons, registered-rule inference, candidate-rule
   discovery, abduction, retrieval, and explicitly requested planning.
2. **Possibility exploration:** the caller may supply either an existing
   scenario run or an explicit initial state and declared action/outcome models.
   In the latter case the cycle invokes the bounded `ScenarioReasoner` (including
   an optional counterfactual change set) and adapts its leaves into qualitative
   possibility records. The cycle does not create branches from natural-language
   prose or assign probabilities.
3. **Planning:** planning runs only when the supplied `ReasoningTask` explicitly
   enables it. Plans remain hypothetical and are never executed.
4. **Ethical deliberation:** an optional `DeliberationCase` and principle registry
   are evaluated together. Without uncertain-action models, deliberation reports
   impacts and conflicts but does not select an option.
5. **Decision evaluation:** this stage runs only when the caller also supplies
   matching uncertain-action models, an explicit decision context, and an
   explicit completeness attestation. The ethical coordinator may block or
   abstain. A selected action is still only a report.
6. **Communication review:** the shared pre-output deliberator checks the
   caller's draft after selected reasoning stages have completed. It preserves
   the draft and records content, communication, and context review separately.

Every stage is recorded as `COMPLETED`, `SKIPPED`, or `BLOCKED`, with a
rationale and summary. Skipped stages are intentional: routine questions do
not trigger planning or moral decision analysis without the structured inputs
those services require. The cycle never fills missing evidence, creates
unprovided consequence assessments, guesses whether a context is a game, or
executes an external action.

The interactive `ConversationLoop` now routes every completed message through
this cycle. For ordinary conversation it runs the universal communication
review and explicitly records the other structured services as skipped. More
advanced callers can invoke the cycle directly:

~~~python
from eru.runtime import ReasoningCycle, ReasoningCycleRequest

cycle = ReasoningCycle(interface)
report = cycle.run(ReasoningCycleRequest(
    question="What is supported by the current evidence?",
    draft="The supplied answer draft.",
    upstream_status="ANSWERED",
    answer_basis="The caller's evidence evaluation and proof trace.",
))
print(report.explain())
~~~

The cycle is an orchestrator, not a new inference engine or an autonomous
agent. Its reliability remains bounded by the explicit inputs and existing
services it coordinates. A stage marked completed means that the service ran,
not that its conclusion is necessarily true or exhaustive.
