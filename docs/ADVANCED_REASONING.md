# Advanced Reasoning Coordinator

The advanced reasoning coordinator composes Eru's existing symbolic reasoning services into one inspectable problem-solving pass. CognitiveRuntime.reason_advanced() exposes the same coordinator through the integrated runtime.

This is not a replacement inference engine or a natural-language task classifier. Callers provide a structured decomposition and explicit evidence/model references. The coordinator composes existing services rather than maintaining a second proposition store.

## Capability coverage

| Capability | Implementation |
|---|---|
| Logical reasoning | Each subproblem is executed through the existing ReasoningController. Its registered evidence-contrast, rule-inference, rule-discovery, abduction, planning, and query operations retain their existing applicability checks, traces, budgets, and provenance. |
| Critical thinking | Explicit premises are checked against current SemanticCore assessments, active supporting/challenging evidence, and exact opposite-polarity propositions. Assumptions remain separate, labelled inputs. |
| Complex problem solving | ProblemDecomposition is a dependency DAG. It rejects missing dependencies and cycles, runs in deterministic topological order, and blocks downstream parts when prerequisites remain unresolved. |
| Cause and effect | Explicit CausalQuestion records are passed to the conservative causal assessor. Temporal precedence, co-occurrence, reported attribution, and mechanism-backed candidates remain distinct. |
| Pattern recognition | discover_patterns() groups currently supported CBits by predicate, context, and argument-role shape. It separately reports entities shared across multiple CBits in the same context. Inferred propositions are excluded unless explicitly requested. |
| Structural connections | Caller-selected CBit pairs are compared by the existing compare_cbits(). Structural similarity is not silently promoted to semantic equivalence. |
| Scenario and counterfactual reasoning | Explicit state/action/outcome models are explored by ScenarioReasoner. Branch limits and truncation are preserved. Hypothetical leaves never become observations. |

## Core API

~~~python
from eru.knowledge.core.advanced_reasoning import (
    AdvancedReasoningCoordinator,
    AdvancedReasoningRequest,
    ProblemDecomposition,
    ProblemPart,
    PatternPair,
    CausalQuestion,
)
from eru.knowledge.core.reasoning_models import ReasoningQueryPattern

coordinator = AdvancedReasoningCoordinator(interface)

decomposition = ProblemDecomposition((
    ProblemPart(
        part_id="classify",
        objective="Establish the device category.",
        goal_ids=(str(classification_proposition.id),),
    ),
    ProblemPart(
        part_id="check-requirements",
        objective="Check the requirements of that category.",
        query_patterns=(ReasoningQueryPattern(predicate="REQUIRES"),),
        depends_on=("classify",),
    ),
))

report = coordinator.reason(AdvancedReasoningRequest(
    decomposition=decomposition,
    premise_ids=(str(classification_proposition.id),),
    assumptions=("The supplied sensor is calibrated.",),
    pattern_context="DEVICE_MODEL_1",
))
~~~

report.part_results contains each subproblem's full ReasoningReport and its status. A blocked part identifies its unmet dependency IDs. report.critical_review reports premise assessments and evidence concerns. report.pattern_discovery contains recurring frame clusters and shared-entity connections. Causal assessments and scenario runs are returned separately.

The integrated runtime exposes the coordinator without changing the CBit request grammar:

~~~python
report = cognitive_runtime.reason_advanced(request)
~~~

## Safety and epistemic boundaries

- An assumption is never asserted merely because it appears in a request.
- Unknown, challenged, conflicting, or stale premises are not treated as established.
- An inferred premise must still have a derivation record; it is not misclassified as directly supported evidence.
- Exact opposite propositions are surfaced. Broader exclusivity is not guessed from predicate names.
- Pattern clusters are scoped by exact context. context=None means unscoped propositions only, not all contexts.
- Causal assessments do not establish causation. The existing causal assessor retains its evidence and mechanism requirements.
- Scenario outcomes are hypothetical and qualitative unless a caller supplies a separately justified model; no probabilities are invented.
- No external action is executed. Planning results remain plans.
- The ReasoningController can create its ordinary traceable inferences. The coordinator itself does not create direct evidence or promote propositions.
- Overall completion is bounded by the supplied goals, explicit models, selected context, registered operations, and budgets. It is not a claim of universal correctness or general intelligence.

## Known limitations / backlog

1. Decomposition is caller-authored. There is no general natural-language planner that safely invents subproblem goals from arbitrary prose.
2. Pattern discovery is structural and context-local. It does not claim semantic equivalence or automatically learn a new predicate meaning.
3. Critical review reports explicit assumptions but does not prove or refute arbitrary assumptions without proposition/evidence bindings.
4. Causal analysis depends on explicit endpoint, timestamp, evidence, and mechanism inputs. It does not discover causal mechanisms from raw observations by itself.
5. Scenario coverage depends on the completeness of caller-supplied action preconditions and outcomes; an unmodelled outcome cannot be discovered by simulation.
6. The runtime method is a Python API. A full CBit command protocol for submitting a multi-part reasoning request and retrieving its complete report remains separate work.
7. This integration has not been independently validated outside the repository's automated test suite.

## Verification record

The implementation and regression tests are committed on reasoning/advanced-reasoning. GitHub Actions validated commit 74807381825fd656bd7e9cbe3617e85df74362a0:

- Reasoning regression: 96 tests passed.
- Python full suite: 2,111 tests passed, 14 skipped.

These are automated CI results for that exact commit. They are not a claim of independent real-world verification or general intelligence.
