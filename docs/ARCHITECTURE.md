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

**Developer-interface adapter seam:** `eru.adapters.reasoning_question` now accepts the narrow `ReasoningInterfaceView` protocol from `eru.contracts.reasoning`, rather than importing the broad `DeveloperInterface`. The protocol describes only the workspace/reasoner operations needed to create a goal triple. `DeveloperInterface.run_reasoning_question` remains the public orchestration API and satisfies the protocol structurally. Direct adapter tests use a small fake implementation to verify that the adapter needs no other facade behavior.

## Package ownership

- `eru/language/` owns grammar, lexical learning, morphology, and language-specific structure.
- `eru/semantics/` owns semantic interpretation and composition over language-layer inputs; it currently has the cross-dependency described above.
- `eru/translation/` contains the ACE/ERG-to-CBit transfer prototype. It currently has a narrow single-event support boundary and is deliberately separate from the existing parser/composer path.
- `eru/adapters/` converts graph or semantic-layer values into the canonical core explicitly.
- `eru/knowledge/core/` owns the canonical SemanticCore, propositions, evidence, and reasoner APIs.
- `eru/knowledge/graph/` and `eru/knowledge/stores/` implement graph and SQLite-backed knowledge paths.
- `eru/retrieval/` indexes knowledge and evaluates bounded proof candidates.
- `eru/runtime/` connects discourse, query handling, responses, and command-line interaction.
- `eru/agent/` owns environment-independent agent contracts: goal records, bounded affect-like control state, adapter-advertised capabilities, and proposal-only action review. Persistent goal/affect/reflection/waypoint state and bounded transient situation observations are implemented in `eru/agent/state.py`. It does not execute actions or depend on Minecraft.
- `eru/neural/` contains optional classifiers, translation experiments, datasets, and checkpoint-backed evaluation code. It is not a dependency of the deterministic ACE/ERG transfer prototype.
- `eru/tools/` contains demonstrations, diagnostics, and benchmarks.

## CBit and representation boundaries

The ACE/ERG translator currently defines a small padded-string CBit draft format for display and JSON inspection. The canonical knowledge model in `eru/knowledge/core/semantic_core.py` is a different, role-bearing persistent representation with identity, evidence, and knowledge-state boundaries.

These types must not be conflated or silently substituted for one another. A future integration should introduce an explicit, validated conversion step from a completed translator draft into the canonical model. A draft must not be promoted to established knowledge merely because it passed structural validation.

## Knowledge and reasoning boundaries

The graph/runtime path, SQLite proof-query store, and canonical in-memory SemanticCore are related but distinct storage paths. The SemanticCore promoter is available as an adapter and is not the persistence mechanism behind every interactive entry point.

Translation, storage, and evidence are separate concerns. Parsing or storing a proposition does not itself establish its truth.


**Runtime/developer-facade seam:** shared `CBitInput` and `PropositionRecord` data types now live in `eru.contracts.cbit`; `CBitInput` validates required and optional text fields and fourth-component shape at runtime, and `eru.dev.interface` re-exports the types by importing them, preserving the existing `eru.dev` public API. The CBit runtime modules now depend on narrow structural protocols in `eru.contracts.cbit_runtime` for inspection, snapshots, abduction, imagination, and workspace access rather than importing `DeveloperInterface`. The question adapter similarly uses `ReasoningInterfaceView` from `eru.contracts.reasoning`. `DeveloperInterface` remains the public orchestration API and satisfies these protocols structurally. `eru.dev.ui` and `eru.runtime.interactive` remain application-level composition points and may depend on both runtime capabilities and the developer facade; that is intentional orchestration, not a lower-level runtime dependency.


## Core reasoning module boundaries

The canonical reasoning code keeps its historical import paths while separating
immutable records from stateful services:

- `semantic_core_models.py` owns semantic value objects, identifiers, evidence
  and provenance records, policy records, and quantity/spatial record types.
  `semantic_core.py` owns the in-memory registry, evidence lifecycle,
  proposition status, promotion, serialization, and claim operations. It
  re-exports the model types for compatibility.
- `triple_reasoner_models.py` owns immutable inspection, explanation,
  traversal, discovery, conflict, and learning-record types.
  `triple_reasoner.py` owns `ReasoningContext` and `TripleReasoner`
  services. It re-exports the record types for compatibility.
- `reasoning_models.py` owns bounded-reasoning task, state, operation,
  selection, adequacy, and report contracts.
  `reasoning_controller.py` owns operation implementations, scheduling,
  feedback review, rule-revision evaluation, and controller orchestration.
  It re-exports the contracts for compatibility.

These are ownership boundaries, not changes to epistemic behavior. The model
modules do not perform inference, promote evidence, mutate a knowledge
workspace, or make decisions. Existing service entry points and record import
paths remain supported.


The bounded reasoning controller is now decomposed by execution responsibility:

- `reasoning_operations.py` owns the six built-in operations and their
  applicability diagnostics.
- `reasoning_support.py` owns shared read-only evidence, referent, rendering,
  contrast, and context-scope helpers.
- `reasoning_rule_revision.py` owns held-out prediction checks, generated
  example evaluation, related-rule replay, and feedback-rule validation.
- `reasoning_controller.py` remains the public orchestration and compatibility
  facade: task execution, scheduling, feedback review, reporting, and legacy
  re-exports stay there. Rule-revision helpers are shared through the dedicated
  revision module, rather than duplicated in the controller or support layer.

The extraction preserves operation names and helper import paths. It does not
change selection scores, inference budgets, evidence assessment, rule activation,
or proof construction.

## Developer workbench boundaries

The local browser workbench keeps its public launcher and DeveloperWorkbench
API in `eru/dev/ui.py`, while separating two implementation concerns:

- `eru/dev/workbench_page.py` owns the static HTML/CSS/JavaScript page. It
  contains presentation only and does not own workbench state or request
  handling.
- `eru/dev/workbench_serialization.py` owns typed tool-argument decoding,
  JSON-template generation, and conversion of workbench values to JSON-safe
  values. The UI module re-exports these helpers so existing imports remain
  compatible.
- `eru/dev/ui.py` remains the public composition point for workbench state,
  CBit/dialogue operations, and API request dispatch. Dataset operations and
  HTTP transport are delegated to their dedicated modules below.

This split does not change routes, request payloads, saved workspace behavior,
or the public workbench launcher. The static page and serialization helpers
have independent module-boundary tests.


The HTTP transport and server lifecycle are also separated from the workbench
facade:

- `eru/dev/workbench_http.py` owns the HTTP request handler, response encoding,
  read-only endpoint policy, loopback server startup, and command-line entry
  point.
- `eru/dev/ui.py` retains `DeveloperWorkbench` and re-exports the historical
  `make_handler`, `serve`, and `main` entry points for compatibility.
- The HTTP module resolves the workbench facade only when the server starts,
  avoiding a module import cycle while keeping transport independent of
  workbench implementation details.

The HTTP extraction preserves request paths, payload handling, response
headers, error mapping, autosave behavior, and loopback-only binding.


The workbench's external knowledge operations now have a dedicated service:

- `eru/dev/workbench_knowledge.py` owns native WordNet-CBit indexing and
  lookup, ConceptNet lookup, dataset readiness checks, and provenance-preserving
  imports into the active workspace.
- `WorkbenchKnowledgeService` receives an interface provider rather than a
  fixed interface instance. This matters because workbench restore/reset
  replaces the active `DeveloperInterface`; the service resolves the current
  interface at operation time instead of retaining a stale reference.
- `eru/dev/ui.py` retains its historical private method entry points as thin
  delegates, preserving the existing workbench API and endpoint behavior.

The service does not promote imported material to independently verified facts.
Source attribution and evidence provenance remain intact.


The workbench API dispatch layer now has its own module:

- `eru/dev/workbench_api.py` owns endpoint-to-operation dispatch, request
  validation, and response assembly for the workbench API.
- `DeveloperWorkbench.handle()` is now a compatibility-preserving delegation
  point. The dispatcher receives the workbench as an explicit collaborator and
  calls its domain methods/services; it does not own domain state.
- HTTP transport remains in `workbench_http.py`, while the dispatcher remains
  independent of HTTP server classes and socket handling.

This creates three explicit layers: HTTP transport, API dispatch, and domain
operations/state. Existing endpoint paths, payload contracts, persistence
behavior, and return shapes are intended to remain unchanged.


The CBit dialogue domain now has a dedicated service:

- `eru/dev/workbench_dialogue.py` owns CBit command interpretation,
  command-specific reasoning orchestration, and evidence-aware dialogue result
  formatting.
- `CBitDialogueService` resolves the current interface through its workbench
  collaborator, so restored or replaced workspaces are not left behind in a
  stale service reference.
- `eru/dev/ui.py` keeps its historical private dialogue methods as thin
  delegates. The API dispatcher can continue using those compatibility methods
  without taking ownership of dialogue behavior.

The service extraction preserves the existing command vocabulary, evidence
assessment, inference calls, context handling, hypothetical planning boundaries,
and response structures. It does not add a natural-language translator or alter
the separate English-to-CBit transfer path.


Tool discovery and invocation now have a dedicated service:

- `eru/dev/workbench_tools.py` owns the fixed operation allowlist, typed
  parameter catalog, argument decoding, and invocation of approved interface
  methods.
- `WorkbenchToolService` resolves the current interface through a provider,
  so a restored or reset workspace is used immediately.
- `DeveloperWorkbench.tool_catalog()`, `invoke_tool()`, and the historical
  `_TOOL_METHODS` export remain compatibility entry points.

The extraction preserves the operation allowlist, parameter descriptions,
required-argument templates, type decoding, and rejection of unknown
operations or arguments. It does not add tool permissions or widen the
callable surface.


Read-only workspace presentation now has a dedicated service:

- `eru/dev/workbench_state.py` owns the JSON-ready workspace state view and
  raw workspace snapshot operation.
- `WorkbenchStateService` reads the active interface and persistence path
  through its workbench collaborator, so replacing the interface after restore
  is reflected immediately.
- `DeveloperWorkbench.state()` and `snapshot()` remain stable delegation
  points for API dispatch and existing callers.

The extraction preserves proposition labels, evidence counts and sources,
assessment values, rule and hypothesis summaries, persistence metadata, and
the underlying snapshot structure. It does not mutate workspace knowledge.


Workspace lifecycle ownership is now separated from the workbench facade:

- `eru/dev/workbench_lifecycle.py` owns workspace creation, loading,
  persistence, restore, reset, and checkpoint callback registration.
- `WorkbenchLifecycleService` attaches the workbench persistence callback
  whenever an interface is installed, including after restore and reset.
- `DeveloperWorkbench` retains compatibility methods for creation and
  persistence and exposes explicit `restore()` and `reset()` operations.
- API restore/reset routes now use those lifecycle operations instead of
  constructing or replacing interfaces directly.

This also closes a callback-wiring gap: restored and reset interfaces receive
the same checkpoint persistence behavior as the initial interface. Workspace
replacement remains protected by the workbench lock.


The workbench service dependencies are now narrowed at their construction
boundaries:

- Dialogue receives only an interface provider, not the full workbench.
- State presentation receives an interface provider, the synchronization lock,
  and a workspace-path provider; it cannot reach unrelated workbench services.
- Lifecycle is typed against a small structural host contract containing only
  the persistence and workspace members it needs.
- Knowledge and tool services already receive interface providers.

The public facade remains the composition root, and the API dispatcher
intentionally receives that facade for endpoint orchestration. These contracts
reduce accidental cross-service coupling without changing endpoint behavior or
the stable DeveloperWorkbench methods.
