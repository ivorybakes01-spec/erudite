# Documentation index

This index separates current implementation guides from specifications and
reports about experiments. Experimental results describe the run and data
available when they were written; they are not guarantees about current model
quality.

## Start here

- [Project README](../README.md): overview, launch commands, package map, and
  current capability boundaries.
- [User manual](../USER_MANUAL.md): basic use, persistence, and supported
  CBit forms.
- [Interactive runtime guide](INTERACTIVE_RUNTIME_GUIDE.md): shell commands,
  response behavior, and programmatic examples.
- [Architecture overview](ARCHITECTURE.md): implemented subsystem ownership
  and data flow.
- [Development guide](DEVELOPMENT.md): Python environment, test commands, and
  entry points.
- [Developer interface](DEVELOPER_INTERFACE.md): typed Python API for CBit
  observations, assertions, rules, inference, explanations, hypotheses, and
  snapshots.
- [Data and model artifact catalog](DATASETS.md): corpus and checkpoint
  locations, consumers, and provenance questions.

## Implemented knowledge and language specifications

- [Recursive propositions and CBits](ERU_BETA_TRIPLES.md): canonical
  SemanticCore model, role-preserving CBits, persistence boundaries, and
  triple-only rule behavior.
- [Approval and contradiction policy](APPROVAL_CONTRADICTION_POLICY.md):
  approval authority and conservative conflict handling.
- [EruMap design notes](erumap.md): proposed file format and unresolved design
  decisions; this is not an implemented storage format.

## Deterministic English-to-CBit translation

- [ACE/ERG translation prototype](translation/README.md): current conservative English-to-CBit transfer path, supported slice, abstention behavior, and boundaries from the existing Eru parser.

## Neural translator and dataset experiments

- [Neural Phase 1](NEURAL_PHASE_1.md): initial translator experiment.
- [Neural Phase 2](NEURAL_PHASE_2.md): controlled paraphrase classifier.
- [Neural Phase 3](NEURAL_PHASE_3.md): unknown-word preservation experiment.
- [Eru-to-English neural translator](ERU_TO_ENGLISH_NEURAL.md): architecture
  and evaluation limits.
- [Eru-to-English variants](ERU_TO_ENGLISH_VARIANTS.md): variant dataset
  schema and generation.
- [Massive language-boundary evaluation](NEURAL_MASSIVE_EVALUATION.md):
  diagnostic evaluation report.
- [Semantic dataset Phase 1](SEMANTIC_DATASET_PHASE1.md): dataset contract.
- [Semantic dataset Phase 2](SEMANTIC_DATASET_PHASE2.md): generated data and
  quality limits.
- The `ERU_TO_ENGLISH_*REPORT.md` and diagnostic documents record individual
  investigations. The [serialization factorial report](ERU_TO_ENGLISH_SERIALIZATION_FACTORIAL_REPORT.md)
  and [source ablation report](ERU_TO_ENGLISH_SOURCE_ABLATION_REPORT.md) link
  to related runs.

## Proposals, audits, and historical plans

- [Reasoning architecture proposal](REASONING_ARCHITECTURE_PROPOSAL.md) records
  the Phase A audit and proposed staged design; implementation is pending review.
- [English-to-Eru IR schema audit](ENGLISH_TO_ERU_IR_SCHEMA_AUDIT.md) records
  an audit and recommendation; proposed nodes and formats are not all
  implemented.
- [Earlier IR design](ENGLISH_TO_ERU_INTERMEDIATE_REPRESENTATION_DESIGN.md)
  is explicitly superseded by the schema audit. It is retained for design
  history.
- [PHASES.txt](../PHASES.txt) is a historical development plan and is retained
  at the project root because source comments refer to it. Treat the code and
  current guides as authoritative for implemented behavior.
