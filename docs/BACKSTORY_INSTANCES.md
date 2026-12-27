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
