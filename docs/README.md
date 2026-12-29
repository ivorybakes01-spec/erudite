# Documentation index

This index separates current implementation guides from specifications and
reports about experiments. Experimental results describe the run and data
available when they were written; they are not guarantees about current model
quality.

## Start here

- [Project README](../README.md): overview, launch commands, package map, and current capability boundaries.
- [User manual](../USER_MANUAL.md): basic use, persistence, and supported CBit forms.
- [Interactive runtime guide](INTERACTIVE_RUNTIME_GUIDE.md): shell commands, response behavior, and programmatic examples.
- [Architecture overview](ARCHITECTURE.md): implemented subsystem ownership and data flow.
- [Development guide](DEVELOPMENT.md): Python environment, test commands, and entry points.
- [Developer interface](DEVELOPER_INTERFACE.md): typed Python API for CBit observations, assertions, rules, inference, explanations, hypotheses, and snapshots.
- [Data and model artifact catalog](DATASETS.md): corpus and checkpoint locations, consumers, and provenance questions.

## Implemented knowledge and language specifications

- [General World Knowledge Foundation](GENERAL_KNOWLEDGE.md): the curated 300+ claim reference set, import API, and evidence-status boundaries.
- [Humanities, History, and Discoveries CBit Catalog](HUMANITIES_KNOWLEDGE.md): manually authored historical people, civilizations, scientific contributors, literary works, and testimony-only import.
- [EPBAP-01 terminal CBit behavioral assessment](EPBAP_01.md): 40 manually authored experiments across eight assessment batteries, with isolated terminal execution.
- [Rule-Application and Learning Lab](INFERENCE_LEARNING_LAB.md): manual CBit premises, chained deductions, proof traces, missing-premise abstention, exceptions, context isolation, and provisional-rule approval.
- [EPBAP-02 rule learning and scale assessment](EPBAP_02.md): counterexample challenges, scope separation, evidence accounting, hypothesis supersession/rejection, candidate approval gates, and a 500-rule indexed-engine test.
- [EPBAP-03 generalization and adversarial assessment](EPBAP_03.md): bounded generalization, local exceptions, correlation-versus-causation safeguards, counterevidence, proof-chain integrity, and a 5,000-rule mixed-workload benchmark.
- [AI Ethics, Deliberation, Bias, and Identity](AI_ETHICS_AND_IDENTITY.md): provisional moral principles, consequence exploration, bias review, temporary persona configuration, and the unified reasoning/pre-output cycle.
- [Output Intelligence](OUTPUT_INTELLIGENCE.md): intent recognition, proportional response scope, factual/creative boundaries, typed composition drafts, and the language-generation backend contract.
- [Eru Language Realization](ERU_LANGUAGE_REALIZATION.md): deterministic, inspectable CBit-relation-to-English rendering with an explicit predicate lexicon and conservative handling of unknown predicates.
- [Reasoning + Language Large-Scale Assessment](LANGUAGE_REASONING_BUNDLE.md): combined CBit inference and English-realization checks, epistemic-status preservation, predicate coverage, and a 5,000-rule benchmark.
- [Conversational Pragmatics Foundation](CONVERSATIONAL_PRAGMATICS.md): curated greetings, slang, reactions, idioms, conversational controls, context-sensitive meanings, and proposed communicative CBits.

- [Recursive propositions and CBits](ERU_BETA_TRIPLES.md): canonical SemanticCore model, role-preserving CBits, persistence boundaries, and triple-only rule behavior.
- [Approval and contradiction policy](APPROVAL_CONTRADICTION_POLICY.md): approval authority and conservative conflict handling.
- [EruMap design notes](erumap.md): proposed file format and unresolved design decisions; this is not an implemented storage format.

## Deterministic English-to-CBit translation

- [ACE/ERG translation prototype](translation/README.md): current conservative English-to-CBit transfer path, supported slice, abstention behavior, and boundaries from the existing Eru parser.

## Neural translator and dataset experiments

- [Neural Phase 1](NEURAL_PHASE_1.md): initial translator experiment.
- [Neural Phase 2](NEURAL_PHASE_2.md): controlled paraphrase classifier.
- [Neural Phase 3](NEURAL_PHASE_3.md): unknown-word preservation experiment.
- [Eru-to-English neural translator](ERU_TO_ENGLISH_NEURAL.md): architecture and evaluation limits.
- [Eru-to-English variants](ERU_TO_ENGLISH_VARIANTS.md): variant dataset schema and generation.
- [Massive language-boundary evaluation](NEURAL_MASSIVE_EVALUATION.md): diagnostic evaluation report.
- [Semantic dataset Phase 1](SEMANTIC_DATASET_PHASE1.md): dataset contract.
- [Semantic dataset Phase 2](SEMANTIC_DATASET_PHASE2.md): generated data and quality limits.
- The `ERU_TO_ENGLISH_*REPORT.md` and diagnostic documents record individual investigations. The [serialization factorial report](ERU_TO_ENGLISH_SERIALIZATION_FACTORIAL_REPORT.md) and [source ablation report](ERU_TO_ENGLISH_SOURCE_ABLATION_REPORT.md) link to related runs.

## Proposals, audits, and historical plans

- [Reasoning architecture proposal](REASONING_ARCHITECTURE_PROPOSAL.md) records the approved staged design and implementation log. Several foundations, including the bounded reasoning controller, are implemented; remaining work and limitations are recorded in the document.
- [English-to-Eru IR schema audit](ENGLISH_TO_ERU_IR_SCHEMA_AUDIT.md) records an audit and recommendation; proposed nodes and formats are not all implemented.
- [Earlier IR design](ENGLISH_TO_ERU_INTERMEDIATE_REPRESENTATION_DESIGN.md) is explicitly superseded by the schema audit. It is retained for design history.
- [What_To_Do.md](../What_To_Do.md) is the broader general-purpose reasoning development plan; use the proposal and implementation log above to distinguish planned work from completed foundations.
- [annotationconventions.md](../annotationconventions.md) is an earlier annotation-convention and coverage-gap document. The maintained [CBIT Translation Rulebook](CBIT_RULEBOOK.md) is the primary guide for current translation conventions.

## Data and annotation files

- The two root-level annotation CSV filenames currently contain byte-identical copies of the same sentence set. They are retained for compatibility until their intended canonical filename and any external references are confirmed.
- `PHASES.txt` is an empty placeholder, not a usable development plan. It is retained without being treated as an authoritative source; use the project README, this index, and the implementation-specific docs instead.
