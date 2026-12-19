# Architecture overview

This describes implemented responsibilities and known boundaries. It does not imply that every package is wired into the same end-user entry point.

## Language input paths

Eru currently has two distinct English-input paths. They are complementary experiments, not interchangeable implementations:

```text
                         +-> eru.language <-> eru.semantics -> existing runtime
English input -----------|
                         +-> ACE + ERG -> eru.translation -> draft CBit
```

- `eru/language/` contains Eru's deterministic seed/learned grammar, morphology, lexical structures, and constituent analysis.
- `eru/semantics/` composes language-layer structures into semantic objects while retaining uncertainty and unresolved roles.
- `eru/translation/english_to_cbit.py` is the newer ACE/ERG-backed transfer prototype introduced by the FORGOT IT direction. It consumes DELPH-IN MRS structures, audits whether the current transfer rules account for the semantic relations, and emits a draft CBit only for its supported slice. Unsupported structures return `NEEDS_REVIEW`.

The ACE/ERG translator is not currently an adapter over `eru.language.parser` or `SemanticComposer`. It uses a different parser and semantic representation (MRS/DMRS). Do not force the two paths together by pretending their intermediate structures are equivalent. The newer translator is the current direction for the English-to-CBit transfer experiment.

**Important dependency clarification:** the existing `eru.language` and `eru.semantics` packages are not fully independent or cleanly layered today. The semantic package imports language primitives, while `eru.language.structure` imports semantic data types. The semantic composer also connects both sides. This cross-package dependency is real and should be treated as an architectural seam to investigate—not hidden behind a claim that the semantic package is language-independent. Any future decoupling should begin with a small shared contract for structural analysis and semantic result types, backed by import and behavior tests.

The root `eru_translate.py` is a compatibility launcher for `eru.translation.english_to_cbit`. New implementation belongs in the package, not in the launcher.

**Developer-interface adapter seam:** `eru.adapters.reasoning_question` currently accepts `DeveloperInterface` directly and uses its workspace reasoner to create a goal triple for supported yes/no questions. `DeveloperInterface.run_reasoning_question` imports this adapter locally, avoiding an eager import cycle but leaving the adapter coupled to the broad developer facade. Existing coverage exercises the public facade; a future decoupling should introduce a narrow structural protocol for the workspace/reasoner operations and direct adapter tests before changing the dependency.

## Package ownership

- `eru/language/` owns grammar, lexical learning, morphology, and language-specific structure.
- `eru/semantics/` owns semantic interpretation and composition over language-layer inputs; it currently has the cross-dependency described above.
- `eru/translation/` contains the ACE/ERG-to-CBit transfer prototype. It currently has a narrow single-event support boundary and is deliberately separate from the existing parser/composer path.
- `eru/adapters/` converts graph or semantic-layer values into the canonical core explicitly.
- `eru/knowledge/core/` owns the canonical SemanticCore, propositions, evidence, and reasoner APIs.
- `eru/knowledge/graph/` and `eru/knowledge/stores/` implement graph and SQLite-backed knowledge paths.
- `eru/retrieval/` indexes knowledge and evaluates bounded proof candidates.
- `eru/runtime/` connects discourse, query handling, responses, and command-line interaction.
- `eru/neural/` contains optional classifiers, translation experiments, datasets, and checkpoint-backed evaluation code. It is not a dependency of the deterministic ACE/ERG transfer prototype.
- `eru/tools/` contains demonstrations, diagnostics, and benchmarks.

## CBit and representation boundaries

The ACE/ERG translator currently defines a small padded-string CBit draft format for display and JSON inspection. The canonical knowledge model in `eru/knowledge/core/semantic_core.py` is a different, role-bearing persistent representation with identity, evidence, and knowledge-state boundaries.

These types must not be conflated or silently substituted for one another. A future integration should introduce an explicit, validated conversion step from a completed translator draft into the canonical model. A draft must not be promoted to established knowledge merely because it passed structural validation.

## Knowledge and reasoning boundaries

The graph/runtime path, SQLite proof-query store, and canonical in-memory SemanticCore are related but distinct storage paths. The SemanticCore promoter is available as an adapter and is not the persistence mechanism behind every interactive entry point.

Translation, storage, and evidence are separate concerns. Parsing or storing a proposition does not itself establish its truth.


**Runtime/developer-facade seam:** several `eru.runtime.cbit_*` modules import `DeveloperInterface` and related records from `eru.dev.interface`. They do more than annotate types: depending on the module, they inspect the interface workspace, call interface operations such as abduction or imagination, or read snapshots. Meanwhile `eru.dev.ui` composes several runtime modules. This is not by itself proof of a runtime import cycle, but it means the runtime layer is not independent of the developer facade. A safe future refactor should first separate shared data contracts (such as CBit input and proposition records) from the facade, then define narrow protocols for the specific workspace operations each runtime module uses. Keep `DeveloperInterface` as the public orchestration API and preserve existing behavior with integration tests while moving dependencies inward in small steps.
