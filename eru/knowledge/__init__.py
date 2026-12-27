from eru.knowledge.core.action_evaluation import (
    ActionEvaluation,
    ActionEvaluator,
    AssessmentBasis,
    AssessmentDirection,
    AssessmentMagnitude,
    ConfidenceLevel,
    DimensionAssessment,
    EvaluationDimension,
)

from eru.knowledge.core.world_context import (
    ActionActor,
    AttributionKind,
    ChangeAttribution,
    ContextChange,
    WorldActionRecord,
    WorldContextEngine,
    WorldContextSnapshot,
)

from eru.knowledge.core.grid_world_benchmark import (
    GridWorldAdapter,
    GridWorldBenchmark,
    GridWorldEvaluationReport,
    GridWorldPredictionCase,
    GridWorldTrainingReport,
)

from eru.knowledge.core.temporal_outcome_shift_detector import (
    TemporalOutcomeShift,
    TemporalOutcomeShiftDetector,
    TemporalOutcomeShiftReport,
)

from eru.knowledge.core.scientific_environment import (
    EnvironmentExperimentResult,
    ScientificEnvironmentAdapter,
    ScientificExperimentRunner,
)

from eru.knowledge.core.interactive_scientific_exploration import (
    ActionPolicy,
    InteractiveScientificEnvironmentAdapter,
    InteractiveScientificExplorationReport,
    InteractiveScientificExplorationSession,
)

from eru.knowledge.core.scientific_exploration_session import (
    ScientificExplorationReport,
    ScientificExplorationSession,
)

from eru.knowledge.core.initial_exploration_policy import (
    InitialExplorationPolicy,
    InitialExplorationTrial,
)

from eru.knowledge.core.scientific_learning_cycle import (
    ScientificLearningCycle,
    ScientificCycleReport,
)

from eru.knowledge.core.autonomous_experiment_selector import (
    AutonomousExperimentSelector,
    ExperimentSelectionReport,
    SelectedExperiment,
)

from eru.knowledge.core.observation_hypothesis_generator import (
    ExcludedObservationPattern,
    ObservationHypothesisCandidate,
    ObservationHypothesisGenerationReport,
    ObservationHypothesisGenerator,
)

from eru.knowledge.core.symbolic_action_outcome_models import (
    ActionOutcomeModel,
    DiscriminatingExperimentFinder,
    DiscriminatingProbe,
    ModelPrediction,
    SymbolicActionOutcomeModeler,
    SymbolicPredictionEngine,
    UNKNOWN,
)

"""Canonical and graph-based knowledge representations."""

from eru.knowledge.core.action_outcome_hypothesis_generator import (
    ActionOutcomeHypothesisGenerator,
    ActionOutcomePattern,
    ExcludedActionOutcomeGroup,
    HypothesisGenerationReport,
)

from eru.knowledge.core.background_knowledge import (
    BackgroundKnowledge,
    BackgroundKnowledgeEntry,
    BackgroundKnowledgeRole,
    general_reasoning_foundations,
)

from eru.knowledge.core.scientific_learning import (
    ExperimentDiscrimination,
    ExperimentEvaluation,
    ExperimentProposal,
    HypothesisPrediction,
    PredictionEvaluation,
    PredictionStance,
    ScientificLearningSystem,
    ScientificObservation,
)

from eru.knowledge.core.state_property_analyzer import (
    StatePropertyAnalyzer,
    StatePropertyAssessment,
    StatePropertyProfile,
    StatePropertyStatus,
)

from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioChange,
    ScenarioChangeKind,
    ScenarioFact,
    ScenarioNode,
    ScenarioOutcome,
    ScenarioReasoner,
    ScenarioRun,
    ScenarioState,
    ScenarioStatus,
)
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    DecisionOutcome,
    UncertainAction,
    UncertainActionAssessment,
    UncertainDecision,
    UncertainDecisionPolicy,
    evaluate_uncertain_actions,
)

from eru.knowledge.core.minesweeper_environment import (
    MinesweeperEnvironmentAdapter,
    MinesweeperReasoningPolicy,
)

from eru.knowledge.core.minesweeper_reasoner import (
    MinesweeperAnalysis,
    MinesweeperConstraint,
    MinesweeperDeduction,
    MinesweeperReasoner,
)
from eru.knowledge.core.minesweeper_uncertainty import (
    MineRiskEstimate,
    MinesweeperRiskAnalysis,
    MinesweeperRiskEstimator,
)

from eru.knowledge.core.reference_recognition import (
    ReferenceCandidate,
    ReferenceCatalog,
    ReferenceEntry,
    ReferenceRecognition,
    ReferenceRecognizer,
)
from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisStatus,
    SemanticHypothesis,
)
from eru.knowledge.core.acquisition_quantity_reasoner import (
    AcquisitionQuantityReasoner,
    AcquisitionQuantityResult,
)
from eru.knowledge.core.quantity_state import (
    DerivedQuantityState,
    QuantityChangeObservation,
    QuantityState,
)
from eru.knowledge.core.quantity_difference_reasoner import (
    QuantityDifferenceReasoner,
    QuantityDifferenceResult,
)
from eru.knowledge.core.quantity_feature_comparator import (
    ExcludedFeatureObservation,
    QuantityFeatureComparator,
    QuantityFeatureComparisonResult,
    QuantityFeatureOutcome,
)
from eru.knowledge.core.quantity_pattern_discoverer import (
    EventFeatureSignature,
    ExcludedQuantityObservation,
    QuantityChangeDirection,
    QuantityPatternDiscovery,
    QuantityPatternDiscoverer,
    QuantityPatternGroup,
)
from eru.knowledge.core.quantity_pattern_validator import (
    ExcludedValidationObservation,
    QuantityPatternValidation,
    QuantityPatternValidator,
    QuantityValidationCase,
    QuantityValidationStatus,
)
from eru.knowledge.core.relationship_pattern_discoverer import (
    ExcludedPropertyProposition,
    PropertyObservation,
    PropertySignature,
    RelationshipPattern,
    RelationshipPatternDiscovery,
    RelationshipPatternDiscoverer,
)
from eru.knowledge.core.binary_to_binary_relationship_discoverer import (
    BinaryToBinaryDiscovery,
    BinaryToBinaryPattern,
    BinaryToBinaryRelationshipDiscoverer,
)
from eru.knowledge.core.binary_to_unary_relationship_discoverer import (
    BinaryRelationObservation,
    BinaryRelationSignature,
    BinaryToUnaryDiscovery,
    BinaryToUnaryPattern,
    BinaryToUnaryRelationshipDiscoverer,
    ExcludedBinaryRelationProposition,
    ExcludedEndpointPropertyProposition,
)
from eru.knowledge.core.binary_to_binary_relationship_validator import (
    BinaryToBinaryRelationshipValidator,
    BinaryToBinaryValidation,
    BinaryToBinaryValidationCase,
    BinaryToBinaryValidationStatus,
    ExcludedBinaryToBinaryBinding,
)
from eru.knowledge.core.binary_to_unary_relationship_validator import (
    BinaryToUnaryRelationshipValidator,
    BinaryToUnaryValidation,
    BinaryToUnaryValidationCase,
    BinaryToUnaryValidationStatus,
    ExcludedBinaryToUnaryBinding,
)
from eru.knowledge.core.relationship_pattern_validator import (
    ExcludedRelationshipValidationSubject,
    RelationshipPatternValidation,
    RelationshipPatternValidator,
    RelationshipValidationCase,
    RelationshipValidationStatus,
)

from eru.knowledge.core.arithmetic_reasoner import (
    ArithmeticEvaluation,
    ArithmeticInput,
    ArithmeticReasoner,
)

from eru.knowledge.core.semantic_core import (
    ApprovalAuthority,
    ApprovalRecord,
    ApprovalScenario,
    AuthorityPolicy,
    CBit,
    CBitComponent,
    CBitComponentKind,
    CBitSize,
    ContradictionPolicy,
    ContradictionResolution,
    EvidenceLifecycleAction,
    EvidenceLifecycleEvent,
    EvidenceOrigin,
    EvidenceStance,
    KnowledgeStatus,
    PredicateApprovalScope,
    PromotionPolicy,
    PropositionAssessment,
    RevisionRecord,
    SemanticCore,
    StatusSupportReview,
)
from eru.knowledge.core.triple_reasoner import (
    ConceptDiscovery,
    ConflictSummary,
    CBranch,
    CByte,
    DerivationTrace,
    EvidenceSummary,
    ExplanationReport,
    KnowledgeExpansion,
    LearningRevision,
    PredicateDefinition,
    PredicateDiscovery,
    ReasoningContext,
    ReasoningTrace,
    SelfEvaluation,
    TripleInspection,
    TripleReasoner,
    TraversalStep,
    TraversalVisit,
    TripleConnection,
    PotentialConflict,
    RelationshipDiscovery,
    RelationshipHypothesis,
    PropositionComparison,
    PropositionDifference,
    ValidationIssue,
    ValidationReport,
)
from eru.knowledge.core.triple_rules import (
    ConditionalRule,
    InferenceResult,
    InferenceRun,
    PatternMatch,
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
    Variable,
)

__all__ = [
    "ActionEvaluation",
    "ActionEvaluator",
    "AssessmentBasis",
    "AssessmentDirection",
    "AssessmentMagnitude",
    "ConfidenceLevel",
    "DimensionAssessment",
    "EvaluationDimension",
    "ActionActor",
    "AttributionKind",
    "ChangeAttribution",
    "ContextChange",
    "WorldActionRecord",
    "WorldContextEngine",
    "WorldContextSnapshot",
    "GridWorldAdapter",
    "GridWorldBenchmark",
    "GridWorldEvaluationReport",
    "GridWorldPredictionCase",
    "GridWorldTrainingReport",
    "TemporalOutcomeShift",
    "TemporalOutcomeShiftDetector",
    "TemporalOutcomeShiftReport",
    "ScientificLearningCycle",
    "ScientificCycleReport",
    "ActionPolicy",
    "AutonomousExperimentSelector",
    "ExperimentSelectionReport",
    "SelectedExperiment",
    "ExcludedObservationPattern",
    "ObservationHypothesisCandidate",
    "ObservationHypothesisGenerationReport",
    "ObservationHypothesisGenerator",
    "ActionOutcomeModel",
    "DiscriminatingExperimentFinder",
    "DiscriminatingProbe",
    "ModelPrediction",
    "SymbolicActionOutcomeModeler",
    "SymbolicPredictionEngine",
    "UNKNOWN",
    "ActionOutcomeHypothesisGenerator",
    "ActionOutcomePattern",
    "ExcludedActionOutcomeGroup",
    "HypothesisGenerationReport",
    "BackgroundKnowledge",
    "BackgroundKnowledgeEntry",
    "BackgroundKnowledgeRole",
    "general_reasoning_foundations",
    "ExperimentDiscrimination",
    "ExperimentEvaluation",
    "ExperimentProposal",
    "HypothesisPrediction",
    "PredictionEvaluation",
    "PredictionStance",
    "ScientificLearningSystem",
    "ScientificObservation",
    "StatePropertyAnalyzer",
    "StatePropertyAssessment",
    "StatePropertyProfile",
    "StatePropertyStatus",
    "ScenarioAction",
    "ScenarioChange",
    "ScenarioChangeKind",
    "ScenarioFact",
    "ScenarioNode",
    "ScenarioOutcome",
    "ScenarioReasoner",
    "ScenarioRun",
    "ScenarioState",
    "ScenarioStatus",
    "MinesweeperEnvironmentAdapter",
    "MinesweeperReasoningPolicy",
    "MineRiskEstimate",
    "MinesweeperRiskAnalysis",
    "MinesweeperRiskEstimator",
    "DecisionContext",
    "DecisionOutcome",
    "UncertainAction",
    "UncertainActionAssessment",
    "UncertainDecision",
    "UncertainDecisionPolicy",
    "evaluate_uncertain_actions",
    "MinesweeperAnalysis",
    "MinesweeperConstraint",
    "MinesweeperDeduction",
    "MinesweeperReasoner",
    "ReferenceCandidate",
    "ReferenceCatalog",
    "ReferenceEntry",
    "ReferenceRecognition",
    "ReferenceRecognizer",
    "QuantityChangeObservation",
    "QuantityState",
    "QuantityDifferenceReasoner",
    "QuantityDifferenceResult",
    "ExcludedFeatureObservation",
    "QuantityFeatureComparator",
    "QuantityFeatureComparisonResult",
    "QuantityFeatureOutcome",
    "EventFeatureSignature",
    "ExcludedQuantityObservation",
    "QuantityChangeDirection",
    "QuantityPatternDiscovery",
    "QuantityPatternDiscoverer",
    "QuantityPatternGroup",
    "ExcludedValidationObservation",
    "QuantityPatternValidation",
    "QuantityPatternValidator",
    "QuantityValidationCase",
    "QuantityValidationStatus",
    "BinaryToBinaryDiscovery",
    "BinaryToBinaryPattern",
    "BinaryToBinaryRelationshipDiscoverer",
    "BinaryToBinaryRelationshipValidator",
    "BinaryToBinaryValidation",
    "BinaryToBinaryValidationCase",
    "BinaryToBinaryValidationStatus",
    "ExcludedBinaryToBinaryBinding",
    "BinaryToUnaryRelationshipValidator",
    "BinaryToUnaryValidation",
    "BinaryToUnaryValidationCase",
    "BinaryToUnaryValidationStatus",
    "ExcludedBinaryToUnaryBinding",
    "BinaryRelationObservation",
    "BinaryRelationSignature",
    "BinaryToUnaryDiscovery",
    "BinaryToUnaryPattern",
    "BinaryToUnaryRelationshipDiscoverer",
    "ExcludedBinaryRelationProposition",
    "ExcludedEndpointPropertyProposition",
    "ExcludedPropertyProposition",
    "PropertyObservation",
    "PropertySignature",
    "RelationshipPattern",
    "RelationshipPatternDiscovery",
    "RelationshipPatternDiscoverer",
    "ExcludedRelationshipValidationSubject",
    "RelationshipPatternValidation",
    "RelationshipPatternValidator",
    "RelationshipValidationCase",
    "RelationshipValidationStatus",
    "HypothesisRegistry",
    "HypothesisStatus",
    "SemanticHypothesis",
    "AcquisitionQuantityReasoner",
    "AcquisitionQuantityResult",
    "DerivedQuantityState",
    "ArithmeticEvaluation",
    "ArithmeticInput",
    "ArithmeticReasoner",
    "ApprovalAuthority",
    "CBit",
    "CBitComponent",
    "CBitComponentKind",
    "CBitSize",
    "ConditionalRule",
    "ApprovalRecord",
    "ApprovalScenario",
    "AuthorityPolicy",
    "ContradictionPolicy",
    "ContradictionResolution",
    "EvidenceLifecycleAction",
    "EvidenceLifecycleEvent",
    "EvidenceOrigin",
    "PredicateApprovalScope",
    "ConceptDiscovery",
    "ConflictSummary",
    "CBranch",
    "CByte",
    "DerivationTrace",
    "EvidenceStance",
    "EvidenceSummary",
    "ExplanationReport",
    "InferenceResult",
    "InferenceRun",
    "KnowledgeExpansion",
    "LearningRevision",
    "KnowledgeStatus",
    "PredicateDefinition",
    "PredicateDiscovery",
    "PromotionPolicy",
    "PropositionAssessment",
    "ReasoningContext",
    "PropositionComparison",
    "PropositionDifference",
    "PotentialConflict",
    "RelationshipDiscovery",
    "RelationshipHypothesis",
    "PatternMatch",
    "ReasoningTrace",
    "SelfEvaluation",
    "RevisionRecord",
    "SemanticCore",
    "StatusSupportReview",
    "TripleInspection",
    "TriplePattern",
    "TripleReasoner",
    "TripleRule",
    "TripleRuleEngine",
    "TripleConnection",
    "TraversalStep",
    "TraversalVisit",
    "ValidationIssue",
    "ValidationReport",
    "Variable",
]
