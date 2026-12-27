# Isolated backstory instances

The backstory experiment creates two independent Eru workspaces:

- `AI-Eru`: a supplied artificial-intelligence origin story.
- `Human-Eru`: a supplied human origin story.

Both use the same reasoning implementation. Only their initial backstory data differs.

## Create the instances

```python
from eru.knowledge.core.backstory_instances import create_backstory_instances

ai_eru, human_eru = create_backstory_instances()

# Each instance owns a separate DeveloperInterface and ReasoningWorkspace.
ai_eru.interface.save("ai_eru_snapshot.json")
human_eru.interface.save("human_eru_snapshot.json")
```

The seed propositions are CBits. Each one receives evidence with:

- origin `TESTIMONY`;
- a source ID identifying the particular backstory;
- the original natural-language statement as evidence content;
- its own instance ID as CBit context.

Loading a backstory records what that instance was told. It does not establish that the biography is objectively true. The seed loader does not share a workspace, hypothesis registry, or self-reasoning ledger between instances.

## Experiment controls

When adding the later common knowledge curriculum:

1. Apply exactly the same CBit inputs to both interfaces.
2. Apply them in the same order.
3. Use matching source/provenance information.
4. Keep the two snapshots and all later hypotheses separate.
5. Compare conclusions together with their evidence and derivation traces.

Do not copy conclusions from one instance into the other. That would contaminate the comparison.

## Current scope

The first seed is deliberately conservative. It represents the two narratives as supplied claims, not as verified biographies. Some statements about identity, capability, and values are still simple propositions; the backstory definition also retains a coarse claim-kind label for experiment setup. A later conversational reasoner should be responsible for interpreting these claims, identifying unsupported implications, and forming revisable self-model hypotheses.


## Apply the same shared curriculum

Define a curriculum once, then apply it to both instances. The loader preserves each instance's separate context and workspace while using the same curriculum source and original statement text.

```python
from eru.contracts.cbit import CBitInput
from eru.knowledge.core.backstory_instances import (
    BackstoryClaim,
    BackstoryClaimKind,
    SharedKnowledgeCurriculum,
    apply_shared_curriculum_to_instances,
    create_backstory_instances,
)

ai_eru, human_eru = create_backstory_instances()

foundation = SharedKnowledgeCurriculum(
    curriculum_id="foundation-v1",
    source_id="curriculum:foundation-v1",
    source_description="Shared introductory knowledge",
    claims=(
        BackstoryClaim(
            CBitInput("EARTH", "IS_A", "PLANET"),
            "Earth is a planet.",
            BackstoryClaimKind.HISTORICAL,
        ),
        BackstoryClaim(
            CBitInput("SUN", "IS_A", "STAR"),
            "The Sun is a star.",
            BackstoryClaimKind.HISTORICAL,
        ),
    ),
)

applications = apply_shared_curriculum_to_instances(
    (ai_eru, human_eru),
    foundation,
)
```

Each application result lists the instance ID, curriculum ID, proposition IDs, and evidence IDs. The same curriculum can be applied again without duplicating matching testimony evidence. Shared claims are scoped to the receiving instance, so the two workspaces remain independent.

The example curriculum is intentionally small. The experiment's actual curriculum should be fixed before comparing the instances, and every later addition should be applied to both in the same order.

## Fixed foundation curriculum v1

The initial shared curriculum is defined in
`eru.knowledge.core.foundation_curriculum.foundation_curriculum_v1()`.
It contains 36 ordered, declarative claims across six domains:

1. Mathematics: quantities, counting, arithmetic, equations.
2. Physics: matter, motion, force, gravity, energy.
3. Biology: cells, organisms, heredity, populations, ecosystems.
4. Logic: premises, conclusions, arguments, contradictions, validity, ambiguity.
5. Epistemology: evidence, testimony, observation, hypotheses, causation, uncertainty.
6. Scientific method: questions, predictions, experiments, measurement, repeated trials, revision.

Load it identically into the two isolated instances:

```python
from eru.knowledge.core.backstory_instances import (
    apply_shared_curriculum_to_instances,
    create_backstory_instances,
)
from eru.knowledge.core.foundation_curriculum import foundation_curriculum_v1

ai_eru, human_eru = create_backstory_instances()
foundation = foundation_curriculum_v1()
applications = apply_shared_curriculum_to_instances(
    (ai_eru, human_eru),
    foundation,
)
```

The curriculum has a fixed ID and source ID, a deterministic claim order, and
one common testimony source. Its statements remain testimony rather than
established truth. The entries describe domain concepts; they do not install
executable inference rules. In particular, neither instance is given a
prewritten identity, value system, or definition of intelligence.

For a controlled comparison, create fresh instances, apply the same version
in the same order, and do not selectively add later information to only one
instance. Record any later curriculum version as a separate experimental
condition rather than silently modifying v1.


## Context-scoped natural-language questions

Natural-language question evaluation can be explicitly scoped to one instance.
This is required for curriculum claims because they retain the receiving
instance's context. Omitting the context preserves the legacy behavior of
searching only unscoped propositions; it does not silently search every
instance.

```python
from eru.runtime.natural_questions import answer_natural_question

answer = answer_natural_question(
    ai_eru.interface,
    "What is number?",
    context=ai_eru.instance_id,
)
```

The context is inherited by compound-question subqueries and every underlying
proposition lookup. A context query returns only propositions whose context
exactly matches the requested instance ID. Passing `context=None` explicitly
selects only unscoped propositions.

This enables direct retrieval and joined-question tests without making
instance-scoped curriculum knowledge global. It does not add inference rules:
a returned record is evidence for a stored claim, not a newly deduced fact.
Unknown controls should remain unknown, and any future deductive answer must
include a separate rule-based derivation trace.


## Controlled two-premise inference experiment

The curriculum is declarative and does not install rules. A separate
experimental test demonstrates the existing rule engine using one explicitly
supplied, defeasible rule:

- GENE IS_REGION_OF DNA
- DNA CARRIES HEREDITARY_INFORMATION
- therefore, under the declared experimental rule, GENE CARRIES
  HEREDITARY_INFORMATION

The rule is scoped to one instance and run only in that context. The derived
proposition is assessed as `INFERRED`, has no fabricated direct evidence, and
retains a derivation whose trace names both premise propositions and the rule.
The other instance receives no derived proposition despite having the same
curriculum, because its semantic core is separate.

This is an engine/provenance control, **not evidence that Eru discovered the
rule** and not a claim that property inheritance is universally valid. The
rule is deliberately defeasible. A later experiment must test whether Eru can
propose candidate rules from repeated observations, preserve them as
provisional, and validate them against counterexamples before any rule is
approved for inference.
