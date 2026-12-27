"""A fixed, neutral starter curriculum shared by isolated Eru instances.

The curriculum supplies introductory domain statements as testimony. It does
not install executable inference rules, define Eru's identity or values, or
promote any supplied statement to established truth.
"""
from __future__ import annotations

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.backstory_instances import (
    BackstoryClaim,
    BackstoryClaimKind,
    SharedKnowledgeCurriculum,
)


CURRICULUM_ID = "foundation-v1"
CURRICULUM_SOURCE_ID = "curriculum:foundation-v1"
CURRICULUM_SOURCE_DESCRIPTION = (
    "A fixed introductory curriculum covering mathematics, physics, biology, "
    "logic, epistemology, and scientific method"
)


def _claim(subject: str, predicate: str, obj: str, statement: str) -> BackstoryClaim:
    return BackstoryClaim(
        CBitInput(subject, predicate, obj),
        statement,
        BackstoryClaimKind.FOUNDATIONAL,
    )


def foundation_curriculum_v1() -> SharedKnowledgeCurriculum:
    """Return the same 36 foundational claims in a deterministic order.

    Claims are deliberately simple declarative statements. Logical and
    scientific-method entries describe concepts; they are not executable
    inference rules or privileged reasoning procedures.
    """
    claims = (
        # Mathematics: quantities, operations, and relationships.
        _claim("NUMBER", "REPRESENTS", "QUANTITY",
               "A number can represent a quantity."),
        _claim("NATURAL_NUMBER", "USED_FOR", "COUNTING",
               "Natural numbers are commonly used for counting."),
        _claim("ZERO", "REPRESENTS", "NO_QUANTITY",
               "Zero represents no quantity."),
        _claim("ADDITION", "COMBINES", "QUANTITIES",
               "Addition combines quantities."),
        _claim("MULTIPLICATION", "REPRESENTS", "REPEATED_EQUAL_GROUPS",
               "Multiplication can represent repeated groups of equal size."),
        _claim("EQUATION", "STATES", "EQUALITY",
               "An equation states that two expressions are equal."),

        # Physics: matter, motion, forces, and energy.
        _claim("MATTER", "HAS_PROPERTY", "MASS",
               "Matter has mass."),
        _claim("MATTER", "OCCUPIES", "SPACE",
               "Matter occupies space."),
        _claim("MOTION", "DESCRIBES", "POSITION_CHANGE_OVER_TIME",
               "Motion describes a change in position over time."),
        _claim("FORCE", "CAN_CHANGE", "MOTION",
               "A net force can change an object's motion."),
        _claim("GRAVITY", "ATTRACTS", "MASS",
               "Gravity is an attraction between objects that have mass."),
        _claim("ENERGY", "CAN_BE", "TRANSFERRED_OR_TRANSFORMED",
               "Energy can be transferred between objects or transformed from one form to another."),

        # Biology: cells, organisms, heredity, and ecosystems.
        _claim("CELL", "IS_A", "BASIC_UNIT_OF_LIFE",
               "The cell is the basic structural and functional unit of living organisms."),
        _claim("ORGANISM", "CONSISTS_OF", "ONE_OR_MORE_CELLS",
               "A living organism consists of one or more cells."),
        _claim("DNA", "CARRIES", "HEREDITARY_INFORMATION",
               "DNA carries hereditary information in many living organisms."),
        _claim("GENE", "IS_REGION_OF", "DNA",
               "A gene is a region of DNA associated with a functional product."),
        _claim("POPULATION", "CONTAINS", "SAME_SPECIES_ORGANISMS",
               "A biological population contains organisms of the same species living in an area."),
        _claim("ECOSYSTEM", "INCLUDES", "ORGANISMS_AND_ENVIRONMENT",
               "An ecosystem includes living organisms and the nonliving parts of their environment."),

        # Logic: the vocabulary of arguments and consistency, not inference code.
        _claim("ARGUMENT", "CONTAINS", "PREMISES_AND_CONCLUSION",
               "An argument contains premises and a conclusion."),
        _claim("PREMISE", "SUPPORTS", "CONCLUSION",
               "A premise is a statement offered in support of a conclusion."),
        _claim("CONCLUSION", "IS_CLAIM_IN", "ARGUMENT",
               "A conclusion is a claim that an argument attempts to establish."),
        _claim("CONTRADICTION", "INVOLVES", "INCOMPATIBLE_CLAIMS",
               "A contradiction involves claims that cannot both be true under the same interpretation."),
        _claim("VALIDITY", "CONCERNS", "LOGICAL_SUPPORT",
               "Logical validity concerns whether a conclusion follows from an argument's premises."),
        _claim("AMBIGUITY", "ALLOWS", "MULTIPLE_INTERPRETATIONS",
               "An ambiguous statement allows more than one interpretation."),

        # Epistemology: sources, evidence, and limits on conclusions.
        _claim("EVIDENCE", "CAN_SUPPORT", "CLAIM",
               "Evidence can support or count against a claim."),
        _claim("TESTIMONY", "IS_SOURCE_OF", "INFORMATION",
               "Testimony is one possible source of information."),
        _claim("OBSERVATION", "RECORDS", "PERCEIVED_INFORMATION",
               "An observation records information obtained through observation."),
        _claim("HYPOTHESIS", "IS_A", "PROVISIONAL_EXPLANATION",
               "A hypothesis is a provisional explanation that can be examined."),
        _claim("CORRELATION", "DOES_NOT_BY_ITSELF_ESTABLISH", "CAUSATION",
               "A correlation between variables does not by itself establish that one causes the other."),
        _claim("UNCERTAINTY", "REMAINS_WHEN", "EVIDENCE_IS_INCOMPLETE",
               "Uncertainty can remain when evidence is incomplete or inconclusive."),

        # Scientific method: investigation, prediction, and revision.
        _claim("SCIENTIFIC_INVESTIGATION", "CAN_BEGIN_WITH", "QUESTION",
               "A scientific investigation can begin with a question about an observation."),
        _claim("HYPOTHESIS", "CAN_GENERATE", "PREDICTION",
               "A hypothesis can be used to generate a testable prediction."),
        _claim("EXPERIMENT", "TESTS", "PREDICTION",
               "An experiment can test a prediction under specified conditions."),
        _claim("MEASUREMENT", "PRODUCES", "RECORDED_RESULT",
               "A measurement produces a recorded result using a defined procedure."),
        _claim("REPEATED_TRIALS", "CAN_REVEAL", "VARIATION",
               "Repeated trials can reveal variation in experimental results."),
        _claim("SCIENTIFIC_EXPLANATION", "CAN_BE_REVISED_WITH", "NEW_EVIDENCE",
               "A scientific explanation can be revised when new evidence warrants revision."),
    )
    return SharedKnowledgeCurriculum(
        curriculum_id=CURRICULUM_ID,
        source_id=CURRICULUM_SOURCE_ID,
        source_description=CURRICULUM_SOURCE_DESCRIPTION,
        claims=claims,
    )
