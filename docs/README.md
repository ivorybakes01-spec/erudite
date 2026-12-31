# Documentation index

This index separates general user guidance from developer references, specifications, proposals, and historical reports.

## Start here — general users

- [General User Manual](../USER_MANUAL.md) — plain-language guide to Eru, its user-facing rules, memory, goals, uncertainty, FAQ, and troubleshooting.
- [Everyday Examples](USER_EXAMPLES.md) — practical CBit interaction examples and explanations.
- [B1 Readiness Audit](B1_READINESS_AUDIT.md) — current implementation boundaries and remaining integration work.
- [Project README](../README.md) — repository overview and current quick-start demonstrations.

## Runtime and development

- [Interactive runtime guide](INTERACTIVE_RUNTIME_GUIDE.md) — existing shell commands and CBit workspace operations.
- [Workbench user guide](WORKBENCH_USER_GUIDE.md) — browser workbench workflows.
- [Architecture overview](ARCHITECTURE.md) — implemented package ownership and boundaries.
- [Development guide](DEVELOPMENT.md) — environment, tests, and developer entry points.
- [Developer interface](DEVELOPER_INTERFACE.md) — typed Python API and reasoning workspace.

## Canonical CBit and knowledge model

- [CBit rulebook](CBIT_RULEBOOK.md) — current CBit structures, roles, modifiers, and reasoning boundaries.
- [CBit model rulebook](CBIT_MODEL_RULEBOOK.md) — model-level representation and semantics reference.
- [CBit wiki](CBIT_WIKI.md) — CBit concepts and examples.
- [Recursive propositions and CBits](ERU_BETA_TRIPLES.md) — canonical SemanticCore model and triple-only inference behavior.
- [Approval and contradiction policy](APPROVAL_CONTRADICTION_POLICY.md) — approval authority and conservative conflict handling.
- [General knowledge](GENERAL_KNOWLEDGE.md) — curated knowledge catalog and import boundaries.
- [Humanities knowledge](HUMANITIES_KNOWLEDGE.md) — curated humanities catalog and relationship data.
- [Datasets](DATASETS.md) — data sources, artifacts, provenance, and local indexes.
- [Semantic dataset Phase 1](SEMANTIC_DATASET_PHASE1.md) — dataset schema and split contract.
- [Semantic dataset Phase 2](SEMANTIC_DATASET_PHASE2.md) — generated corpus, validation, and quality limitations.
- [EruMap design notes](erumap.md) — proposed format; no reader or writer is implemented.

## Reasoning, learning, and decision systems

- [Reasoning architecture proposal](REASONING_ARCHITECTURE_PROPOSAL.md)
- [General reasoning controller audit](GENERAL_REASONING_CONTROLLER_AUDIT.md)
- [Reasoning evidence-independence design](REASONING_EVIDENCE_INDEPENDENCE_DESIGN.md)
- [Reasoning evidence-independence audit](REASONING_EVIDENCE_INDEPENDENCE_AUDIT.md)
- [Reasoning inference safety audit](REASONING_INFERENCE_SAFETY_AUDIT.md)
- [Inductive rule lifecycle](INDUCTIVE_RULE_LIFECYCLE.md)
- [Inference learning lab](INFERENCE_LEARNING_LAB.md)
- [EPBAP-01](EPBAP_01.md)
- [EPBAP-02](EPBAP_02.md)
- [EPBAP-03](EPBAP_03.md)
- [Scientific learning](SCIENTIFIC_LEARNING.md)
- [Outcome prediction calibration](OUTCOME_PREDICTION_CALIBRATION.md)
- [Outcome valuation](OUTCOME_VALUATION.md)
- [Action evaluation](ACTION_EVALUATION.md)
- [World context and change attribution](WORLD_CONTEXT_AND_CHANGE_ATTRIBUTION.md)
- [Memory Core v1](MEMORY_CORE_V1.md)
- [Agent Core v1](AGENT_CORE_V1.md)
- [Project Memory v1](PROJECT_MEMORY_V1.md)
- [Agent State v1](AGENT_STATE_V1.md)
- [Backstory instances](BACKSTORY_INSTANCES.md)
- [Minecraft perception](MINECRAFT_PERCEPTION.md)

## Language, translation, and communication — developer references

- [CBit dialogue protocol](CBIT_DIALOGUE_PROTOCOL_V1.md) — strict CBit message envelopes and communication event handling.
- [Communication model](COMMUNICATION_MODEL_V1.md) — communication acts, provenance, and transport lifecycle.
- [Conversation state](CONVERSATION_STATE_MODEL_V1.md) — deterministic conversation-state reconstruction.
- [English-to-Eru IR schema audit](ENGLISH_TO_ERU_IR_SCHEMA_AUDIT.md)
- [Earlier English-to-Eru IR design](ENGLISH_TO_ERU_INTERMEDIATE_REPRESENTATION_DESIGN.md)
- [English-to-CBit training](ENGLISH_TO_CBIT_TRAINING.md)
- [Neural Phase 1](NEURAL_PHASE_1.md)
- [Neural Phase 2](NEURAL_PHASE_2.md)
- [Neural Phase 3](NEURAL_PHASE_3.md)
- [Massive language-boundary evaluation](NEURAL_MASSIVE_EVALUATION.md)
- [Eru-to-English neural realization](ERU_TO_ENGLISH_NEURAL.md)
- [Eru-to-English variants](ERU_TO_ENGLISH_VARIANTS.md)
- [Language realization](ERU_LANGUAGE_REALIZATION.md)
- [Output intelligence](OUTPUT_INTELLIGENCE.md)
- [Language-reasoning assessment bundle](LANGUAGE_REASONING_BUNDLE.md)
- [Translation documentation](translation/README.md)

## Ethics and identity

- [AI ethics and identity](AI_ETHICS_AND_IDENTITY.md)

## Evaluation reports and investigation records

These preserve results from particular investigations. They are not universal performance guarantees.

- [CBit output evaluation](CBIT_OUTPUT_EVALUATION.md)
- [English output evaluation](ERUDITE_ENGLISH_OUTPUT_EVALUATION.md)
- [Eru-to-English smoke diagnostic](ERU_TO_ENGLISH_SMOKE_DIAGNOSTIC_REPORT.md)
- [Eru-to-English diagnostic investigation](ERU_TO_ENGLISH_DIAGNOSTIC_INVESTIGATION.md)
- [Eru-to-English alignment memorization report](ERU_TO_ENGLISH_ALIGNMENT_MEMORIZATION_REPORT.md)
- [Eru-to-English matched-vocabulary multi-seed report](ERU_TO_ENGLISH_MATCHED_VOCAB_MULTI_SEED_REPORT.md)
- [Eru-to-English serialization factorial report](ERU_TO_ENGLISH_SERIALIZATION_FACTORIAL_REPORT.md)
- [Eru-to-English source ablation report](ERU_TO_ENGLISH_SOURCE_ABLATION_REPORT.md)
- [CBit question-reasoning current state](CBIT_QUESTION_REASONING_CURRENT_STATE.md)
- [CBit question-reasoning test campaign](cbit_question_reasoning_test_campaign.md)
- [CBit semantic-dimensions findings](cbit_semantic_dimensions_findings.md)
- [CBit structure exploration](cbit_structure_exploration.md)
- [Event and situation exploration findings](event_situation_exploration_findings.md)
- [Situation integration exploration findings](situation_integration_exploration_findings.md)
- [CBit rulebook test script](CBIT_RULEBOOK_TESTS.py)

## Archived references

- [Original reasoning development plan](archive/REASONING_DEVELOPMENT_PLAN_ORIGINAL.md)
- [Legacy CBit annotation conventions](archive/CBIT_ANNOTATION_CONVENTIONS_LEGACY.md)

## Reading authority

When documents disagree, use this order:

1. Current implementation and its tests for what the code actually does.
2. Current specifications and user/developer guides for intended supported behavior.
3. Audits and experiment reports for findings limited to their stated setup.
4. Proposals and historical design notes for ideas not yet implemented.

Keep the general user manual focused on user tasks and understandable rules. Put schemas, APIs, implementation details, and developer contracts in their own technical references.
