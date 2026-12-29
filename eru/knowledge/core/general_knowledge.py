"""A broad, inspectable general-world-knowledge seed for Eru.

The catalog is deliberately data-first. Each row is one atomic proposition;
related propositions remain separate CBits rather than being overloaded into
one record. Loading adds testimony evidence only. It does not establish facts,
activate rules, or infer additional propositions.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance


GENERAL_KNOWLEDGE_ID = "general-world-knowledge-v1"
GENERAL_KNOWLEDGE_SOURCE_ID = "curated:general-world-knowledge:v1"
GENERAL_KNOWLEDGE_SOURCE_DESCRIPTION = (
    "A manually curated introductory reference set spanning natural science, "
    "mathematics, geography, computing, society, and everyday physical systems. "
    "Its entries are supplied testimony and require source-specific review before "
    "being treated as established knowledge."
)
GENERAL_KNOWLEDGE_CONFIDENCE = 0.8


@dataclass(frozen=True)
class GeneralKnowledgeEntry:
    """One atomic claim, encoded separately from its explanatory wording."""

    id: str
    domain: str
    topic: str
    cbit: CBitInput
    statement: str

    def __post_init__(self) -> None:
        for name in ("id", "domain", "topic", "statement"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        if not isinstance(self.cbit, CBitInput):
            raise TypeError("cbit must be a CBitInput")


@dataclass(frozen=True)
class GeneralKnowledgeLoadReport:
    """Audit summary for one import into one SemanticCore-backed interface."""

    knowledge_id: str
    source_id: str
    total_entries: int
    new_evidence: int
    reused_evidence: int
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    domain_counts: tuple[tuple[str, int], ...]


def _entry(
    identifier: str,
    domain: str,
    topic: str,
    subject: str,
    predicate: str,
    obj: str,
    statement: str,
    *,
    extra_role: str | None = None,
    extra_value: str | None = None,
) -> GeneralKnowledgeEntry:
    return GeneralKnowledgeEntry(
        identifier,
        domain,
        topic,
        CBitInput(
            subject,
            predicate,
            obj,
            extra_role=extra_role,
            extra_value=extra_value,
        ),
        statement,
    )


# One row per claim. Closely related facts are intentionally separate so that
# support, challenge, revision, and retrieval can target the precise claim.
_ENTRIES = (
    # Logic, knowledge, and scientific method.
    _entry("logic-001", "logic", "arguments", "ARGUMENT", "HAS_PART", "PREMISES", "An argument contains one or more premises."),
    _entry("logic-002", "logic", "arguments", "ARGUMENT", "HAS_PART", "CONCLUSION", "An argument contains a conclusion."),
    _entry("logic-003", "logic", "arguments", "PREMISE", "CAN_SUPPORT", "CONCLUSION", "A premise can provide support for an argument's conclusion."),
    _entry("logic-004", "logic", "validity", "VALID_ARGUMENT", "PRESERVES", "TRUTH", "A deductively valid argument cannot have true premises and a false conclusion under its stated interpretation."),
    _entry("logic-005", "logic", "soundness", "SOUND_ARGUMENT", "REQUIRES", "VALIDITY_AND_TRUE_PREMISES", "A sound deductive argument is valid and has true premises."),
    _entry("logic-006", "logic", "definitions", "DEFINITION", "SPECIFIES", "MEANING_OR_CRITERIA", "A definition specifies the meaning or criteria for applying a term."),
    _entry("logic-007", "logic", "ambiguity", "AMBIGUOUS_EXPRESSION", "ALLOWS", "MULTIPLE_INTERPRETATIONS", "An ambiguous expression permits more than one interpretation."),
    _entry("logic-008", "logic", "identity", "IDENTITY_RELATION", "IS", "REFLEXIVE", "Identity is reflexive: each thing is identical to itself."),
    _entry("logic-009", "logic", "identity", "IDENTITY_RELATION", "IS", "SYMMETRIC", "Identity is symmetric: if A is identical to B, B is identical to A."),
    _entry("logic-010", "logic", "identity", "IDENTITY_RELATION", "IS", "TRANSITIVE", "Identity is transitive: if A is identical to B and B to C, A is identical to C."),
    _entry("logic-011", "epistemology", "evidence", "EVIDENCE", "CAN_SUPPORT", "CLAIM", "Evidence can support a claim."),
    _entry("logic-012", "epistemology", "evidence", "EVIDENCE", "CAN_CHALLENGE", "CLAIM", "Evidence can count against or challenge a claim."),
    _entry("logic-013", "epistemology", "uncertainty", "MISSING_INFORMATION", "DOES_NOT_ESTABLISH", "NEGATION", "Missing information does not by itself establish that a claim is false."),
    _entry("logic-014", "epistemology", "causation", "CORRELATION", "DOES_NOT_ESTABLISH", "CAUSATION", "Correlation alone does not establish causation."),
    _entry("logic-015", "epistemology", "causation", "TEMPORAL_PRECEDENCE", "DOES_NOT_ESTABLISH", "CAUSATION", "An event occurring earlier than another does not by itself establish that it caused the later event."),
    _entry("logic-016", "epistemology", "hypotheses", "EMPIRICAL_HYPOTHESIS", "CAN_GENERATE", "TESTABLE_PREDICTION", "An empirical hypothesis can generate predictions that can be compared with observations."),
    _entry("logic-017", "epistemology", "replication", "REPEATED_INDEPENDENT_TESTS", "CAN_INCREASE", "CONFIDENCE_IN_RESULT", "Repeated independent tests can increase confidence in a result when they use suitable methods."),
    _entry("logic-018", "epistemology", "measurement", "MEASUREMENT", "DEPENDS_ON", "PROCEDURE_AND_INSTRUMENT", "A measurement depends on the procedure and instrument used."),
    _entry("logic-019", "epistemology", "models", "MODEL", "REPRESENTS", "SELECTED_ASPECTS_OF_SYSTEM", "A model represents selected aspects of a system rather than every detail of it."),
    _entry("logic-020", "epistemology", "models", "MODEL", "HAS", "LIMITATIONS", "Every model has limitations within the scope of its assumptions and evidence."),
    _entry("logic-021", "logic", "contradiction", "CONTRADICTION", "INVOLVES", "INCOMPATIBLE_CLAIMS", "A contradiction involves claims that cannot both be true under the same interpretation and conditions."),
    _entry("logic-022", "logic", "revision", "CONCLUSION", "CAN_BE_REVISED_BY", "NEW_EVIDENCE", "A conclusion can be revised when relevant new evidence warrants revision."),
    _entry("logic-023", "logic", "classification", "CLASSIFICATION", "DEPENDS_ON", "DEFINED_CRITERIA", "A classification depends on the criteria used to define its categories."),
    _entry("logic-024", "logic", "quantification", "SOME", "DOES_NOT_MEAN", "ALL", "An existential claim that some members have a property does not establish that all members have it."),

    # Mathematics and quantitative structures.
    _entry("math-001", "mathematics", "numbers", "INTEGER", "IS_A", "RATIONAL_NUMBER", "Every integer is a rational number."),
    _entry("math-002", "mathematics", "numbers", "RATIONAL_NUMBER", "IS_A", "REAL_NUMBER", "Every rational number is a real number."),
    _entry("math-003", "mathematics", "numbers", "NATURAL_NUMBER", "USED_FOR", "COUNTING", "Natural numbers are commonly used for counting."),
    _entry("math-004", "mathematics", "numbers", "ZERO", "IS_IDENTITY_FOR", "ADDITION", "Zero is the additive identity: adding zero leaves a number unchanged."),
    _entry("math-005", "mathematics", "numbers", "ONE", "IS_IDENTITY_FOR", "MULTIPLICATION", "One is the multiplicative identity: multiplying by one leaves a number unchanged."),
    _entry("math-006", "mathematics", "operations", "ADDITION", "IS", "COMMUTATIVE", "Addition of real numbers is commutative."),
    _entry("math-007", "mathematics", "operations", "MULTIPLICATION", "IS", "COMMUTATIVE", "Multiplication of real numbers is commutative."),
    _entry("math-008", "mathematics", "operations", "ADDITION", "IS", "ASSOCIATIVE", "Addition of real numbers is associative."),
    _entry("math-009", "mathematics", "operations", "MULTIPLICATION", "IS", "ASSOCIATIVE", "Multiplication of real numbers is associative."),
    _entry("math-010", "mathematics", "operations", "MULTIPLICATION", "DISTRIBUTES_OVER", "ADDITION", "Multiplication distributes over addition."),
    _entry("math-011", "mathematics", "equations", "EQUATION", "ASSERTS", "EQUALITY_OF_EXPRESSIONS", "An equation asserts that two expressions have equal values."),
    _entry("math-012", "mathematics", "geometry", "TRIANGLE", "HAS", "THREE_SIDES", "A triangle has three sides."),
    _entry("math-013", "mathematics", "geometry", "TRIANGLE", "HAS", "THREE_ANGLES", "A triangle has three interior angles."),
    _entry("math-014", "mathematics", "geometry", "EUCLIDEAN_TRIANGLE", "INTERIOR_ANGLE_SUM", "180_DEGREES", "The interior angles of a Euclidean triangle sum to 180 degrees."),
    _entry("math-015", "mathematics", "geometry", "SQUARE", "HAS", "FOUR_EQUAL_SIDES", "A square has four equal sides."),
    _entry("math-016", "mathematics", "geometry", "CIRCLE", "HAS", "CONSTANT_RADIUS", "Every point on a circle is the same distance from its center."),
    _entry("math-017", "mathematics", "statistics", "MEAN", "IS_SENSITIVE_TO", "EXTREME_VALUES", "The arithmetic mean is sensitive to extreme values."),
    _entry("math-018", "mathematics", "statistics", "MEDIAN", "IS", "MIDDLE_ORDER_STATISTIC", "The median is the middle value of an ordered dataset, or the mean of the two middle values for an even-sized dataset."),
    _entry("math-019", "mathematics", "probability", "PROBABILITY", "RANGES_FROM", "ZERO_TO_ONE", "A probability is between zero and one inclusive."),
    _entry("math-020", "mathematics", "probability", "CERTAIN_EVENT", "HAS_PROBABILITY", "ONE", "A certain event has probability one in its probability model."),
    _entry("math-021", "mathematics", "probability", "IMPOSSIBLE_EVENT", "HAS_PROBABILITY", "ZERO", "An impossible event has probability zero in its probability model."),
    _entry("math-022", "mathematics", "measurement", "UNIT_CONVERSION", "PRESERVES", "MEASURED_QUANTITY", "A correct unit conversion changes the numerical representation while preserving the measured quantity."),
    _entry("math-023", "mathematics", "proportions", "DIRECT_PROPORTION", "HAS_CONSTANT", "RATIO", "In a direct proportion, the ratio between corresponding quantities is constant."),
    _entry("math-024", "mathematics", "functions", "FUNCTION", "MAPS", "INPUT_TO_OUTPUT", "A mathematical function assigns exactly one output to each input in its domain."),

    # Physics: mechanics, energy, waves, electricity, and thermodynamics.
    _entry("physics-001", "physics", "matter", "MATTER", "HAS_PROPERTY", "MASS", "Matter has mass."),
    _entry("physics-002", "physics", "matter", "MATTER", "OCCUPIES", "SPACE", "Matter occupies space."),
    _entry("physics-003", "physics", "motion", "MOTION", "DESCRIBES", "POSITION_CHANGE_OVER_TIME", "Motion describes a change in position over time."),
    _entry("physics-004", "physics", "motion", "VELOCITY", "INCLUDES", "SPEED_AND_DIRECTION", "Velocity includes both speed and direction."),
    _entry("physics-005", "physics", "motion", "ACCELERATION", "DESCRIBES", "VELOCITY_CHANGE_OVER_TIME", "Acceleration describes the rate of change of velocity."),
    _entry("physics-006", "physics", "forces", "NET_FORCE", "CAN_CHANGE", "VELOCITY", "A nonzero net force causes acceleration and changes an object's velocity."),
    _entry("physics-007", "physics", "forces", "NEWTON_FIRST_LAW", "DESCRIBES", "INERTIA", "An object maintains its state of rest or uniform straight-line motion when the net external force is zero."),
    _entry("physics-008", "physics", "forces", "WEIGHT", "IS_FORCE_DUE_TO", "GRAVITY", "An object's weight is the gravitational force acting on it."),
    _entry("physics-009", "physics", "gravity", "GRAVITY", "ATTRACTS", "MASSIVE_OBJECTS", "Gravity attracts objects with mass toward one another."),
    _entry("physics-010", "physics", "gravity", "EARTH", "ATTRACTS", "NEARBY_OBJECTS", "Earth's gravity attracts nearby objects toward Earth's center of mass."),
    _entry("physics-011", "physics", "energy", "ENERGY", "CAN_BE", "TRANSFERRED", "Energy can be transferred between objects or systems."),
    _entry("physics-012", "physics", "energy", "ENERGY", "CAN_BE", "TRANSFORMED", "Energy can be transformed from one form into another."),
    _entry("physics-013", "physics", "energy", "ENERGY", "IS_CONSERVED_IN", "ISOLATED_SYSTEM", "The total energy of an isolated system is conserved."),
    _entry("physics-014", "physics", "momentum", "MOMENTUM", "DEPENDS_ON", "MASS_AND_VELOCITY", "Linear momentum depends on an object's mass and velocity."),
    _entry("physics-015", "physics", "momentum", "TOTAL_MOMENTUM", "IS_CONSERVED_IN", "ISOLATED_SYSTEM", "Total momentum is conserved in an isolated system."),
    _entry("physics-016", "physics", "friction", "FRICTION", "OPPOSES", "RELATIVE_SURFACE_MOTION", "Friction opposes relative motion or the tendency of relative motion between contacting surfaces."),
    _entry("physics-017", "physics", "pressure", "PRESSURE", "IS_FORCE_PER", "AREA", "Pressure is force per unit area."),
    _entry("physics-018", "physics", "buoyancy", "BUOYANT_FORCE", "ACTS", "UPWARD_IN_FLUID", "A fluid exerts a buoyant force on an immersed object, directed upward in ordinary gravitational conditions."),
    _entry("physics-019", "physics", "waves", "WAVE", "TRANSFERS", "ENERGY", "A wave transfers energy without requiring a net transport of the medium over a full cycle."),
    _entry("physics-020", "physics", "sound", "SOUND", "REQUIRES", "MATERIAL_MEDIUM", "Sound requires a material medium and does not propagate through a perfect vacuum."),
    _entry("physics-021", "physics", "light", "LIGHT", "CAN_PROPAGATE_THROUGH", "VACUUM", "Light can propagate through a vacuum."),
    _entry("physics-022", "physics", "light", "LIGHT_SPEED_IN_VACUUM", "IS_APPROXIMATELY", "299792458_METERS_PER_SECOND", "The speed of light in vacuum is exactly 299,792,458 meters per second."),
    _entry("physics-023", "physics", "electricity", "ELECTRIC_CURRENT", "IS_RATE_OF", "ELECTRIC_CHARGE_FLOW", "Electric current is the rate of flow of electric charge."),
    _entry("physics-024", "physics", "electricity", "VOLTAGE", "IS", "ELECTRIC_POTENTIAL_DIFFERENCE", "Voltage is electric potential difference between two points."),
    _entry("physics-025", "physics", "electricity", "RESISTANCE", "OPPOSES", "ELECTRIC_CURRENT", "Electrical resistance opposes the flow of electric current."),
    _entry("physics-026", "physics", "thermodynamics", "HEAT", "FLOWS_SPONTANEOUSLY_FROM", "HOTTER_TO_COLDER", "Heat flows spontaneously from a higher-temperature body to a lower-temperature body."),
    _entry("physics-027", "physics", "thermodynamics", "TEMPERATURE", "RELATES_TO", "THERMAL_STATE", "Temperature characterizes the thermal state of a system."),
    _entry("physics-028", "physics", "thermodynamics", "ABSOLUTE_ZERO", "IS", "ZERO_KELVIN", "Absolute zero is zero kelvin."),
    _entry("physics-029", "physics", "thermodynamics", "PURE_WATER_FREEZING_POINT", "IS_APPROXIMATELY", "ZERO_CELSIUS", "Pure water freezes at approximately zero degrees Celsius at standard atmospheric pressure."),
    _entry("physics-030", "physics", "thermodynamics", "PURE_WATER_BOILING_POINT", "IS_APPROXIMATELY", "ONE_HUNDRED_CELSIUS", "Pure water boils at approximately 100 degrees Celsius at standard atmospheric pressure."),
    _entry("physics-031", "physics", "thermodynamics", "THERMAL_EXPANSION", "OFTEN_INCREASES_WITH", "TEMPERATURE", "Many materials expand when their temperature increases, though the amount and even the sign depend on the material and conditions."),
    _entry("physics-032", "physics", "optics", "REFLECTION", "CHANGES", "LIGHT_DIRECTION", "Reflection changes the direction of light at a surface."),
    _entry("physics-033", "physics", "optics", "REFRACTION", "CHANGES", "WAVE_DIRECTION_AT_MEDIUM_BOUNDARY", "Refraction changes a wave's direction when its speed changes across a boundary, except at normal incidence."),
    _entry("physics-034", "physics", "magnetism", "MAGNETIC_FIELD", "EXERTS_FORCE_ON", "MOVING_CHARGES", "A magnetic field exerts a force on moving electric charges."),
    _entry("physics-035", "physics", "fluids", "FLUID", "FLOWS_TO", "TAKE_CONTAINER_SHAPE", "A fluid flows and takes the shape of its container while retaining its volume if it is a liquid."),

    # Chemistry and materials.
    _entry("chem-001", "chemistry", "atoms", "ATOM", "CONTAINS", "NUCLEUS_AND_ELECTRONS", "An atom contains a nucleus and electrons."),
    _entry("chem-002", "chemistry", "atoms", "ATOMIC_NUCLEUS", "CONTAINS", "PROTONS_AND_NEUTRONS", "An atomic nucleus contains protons and, except for ordinary hydrogen-1, neutrons."),
    _entry("chem-003", "chemistry", "atoms", "PROTON", "HAS_CHARGE", "POSITIVE", "A proton has positive electric charge."),
    _entry("chem-004", "chemistry", "atoms", "ELECTRON", "HAS_CHARGE", "NEGATIVE", "An electron has negative electric charge."),
    _entry("chem-005", "chemistry", "atoms", "NEUTRON", "HAS_CHARGE", "ZERO", "A neutron has no net electric charge."),
    _entry("chem-006", "chemistry", "elements", "CHEMICAL_ELEMENT", "DEFINED_BY", "PROTON_NUMBER", "A chemical element is defined by the number of protons in its atoms."),
    _entry("chem-007", "chemistry", "periodic-table", "PERIODIC_TABLE", "ORGANIZES", "CHEMICAL_ELEMENTS", "The periodic table organizes chemical elements by atomic number and recurring properties."),
    _entry("chem-008", "chemistry", "molecules", "MOLECULE", "CONTAINS", "BONDED_ATOMS", "A molecule contains two or more atoms held together by chemical bonds."),
    _entry("chem-009", "chemistry", "water", "WATER", "CHEMICAL_FORMULA", "H2O", "A water molecule contains two hydrogen atoms and one oxygen atom."),
    _entry("chem-010", "chemistry", "mixtures", "MIXTURE", "CONTAINS", "MULTIPLE_SUBSTANCES", "A mixture contains multiple substances that are physically combined."),
    _entry("chem-011", "chemistry", "mixtures", "SOLUTION", "IS_A", "HOMOGENEOUS_MIXTURE", "A solution is a homogeneous mixture."),
    _entry("chem-012", "chemistry", "reactions", "CHEMICAL_REACTION", "REARRANGES", "ATOMS", "A chemical reaction rearranges atoms into different chemical substances."),
    _entry("chem-013", "chemistry", "reactions", "CHEMICAL_REACTION", "CONSERVES", "ATOM_NUCLEI", "Ordinary chemical reactions conserve the identities and numbers of atomic nuclei."),
    _entry("chem-014", "chemistry", "reactions", "CATALYST", "CHANGES", "REACTION_RATE", "A catalyst changes the rate of a chemical reaction without being consumed overall in the net reaction."),
    _entry("chem-015", "chemistry", "acids-bases", "ACID", "DONATES", "PROTON_IN_BRONSTED_LOWRY_MODEL", "A Brønsted-Lowry acid donates a proton."),
    _entry("chem-016", "chemistry", "acids-bases", "BASE", "ACCEPTS", "PROTON_IN_BRONSTED_LOWRY_MODEL", "A Brønsted-Lowry base accepts a proton."),
    _entry("chem-017", "chemistry", "states", "SOLID", "HAS", "FIXED_SHAPE_AND_VOLUME", "A solid generally has a fixed shape and volume."),
    _entry("chem-018", "chemistry", "states", "GAS", "HAS", "NO_FIXED_SHAPE_OR_VOLUME", "A gas has neither a fixed shape nor a fixed volume."),
    _entry("chem-019", "chemistry", "states", "LIQUID", "HAS", "FIXED_VOLUME", "A liquid has a relatively fixed volume but takes the shape of its container."),
    _entry("chem-020", "chemistry", "bonding", "IONIC_BONDING", "INVOLVES", "ELECTROSTATIC_ATTRACTION_OF_IONS", "Ionic bonding involves electrostatic attraction between oppositely charged ions."),
    _entry("chem-021", "chemistry", "bonding", "COVALENT_BOND", "INVOLVES", "SHARED_ELECTRON_PAIRS", "A covalent bond involves shared electron pairs between atoms."),
    _entry("chem-022", "chemistry", "materials", "METAL", "OFTEN_CONDUCTS", "HEAT_AND_ELECTRICITY", "Metals often conduct heat and electricity well, though conductivity varies by material."),
    _entry("chem-023", "chemistry", "materials", "POLYMER", "CONSISTS_OF", "REPEATING_MOLECULAR_UNITS", "A polymer consists of large molecules built from repeating structural units."),
    _entry("chem-024", "chemistry", "materials", "ALLOY", "IS", "METALLIC_MIXTURE_OR_SOLID_SOLUTION", "An alloy is a metallic material containing multiple elements, at least one of which is a metal."),

    # Biology, genetics, evolution, and ecology.
    _entry("bio-001", "biology", "cells", "CELL", "IS", "BASIC_UNIT_OF_LIFE", "The cell is the basic structural and functional unit of living organisms."),
    _entry("bio-002", "biology", "cells", "UNICELLULAR_ORGANISM", "CONSISTS_OF", "ONE_CELL", "A unicellular organism consists of one cell."),
    _entry("bio-003", "biology", "cells", "MULTICELLULAR_ORGANISM", "CONSISTS_OF", "MANY_CELLS", "A multicellular organism consists of many cells."),
    _entry("bio-004", "biology", "cells", "CELL_MEMBRANE", "REGULATES", "MOVEMENT_IN_AND_OUT_OF_CELL", "The cell membrane regulates the movement of substances into and out of a cell."),
    _entry("bio-005", "biology", "cells", "CYTOPLASM", "IS_FOUND_IN", "CELLS", "Cytoplasm is found inside cells."),
    _entry("bio-006", "biology", "cells", "RIBOSOME", "PERFORMS", "PROTEIN_SYNTHESIS", "Ribosomes perform protein synthesis."),
    _entry("bio-007", "biology", "cells", "MITOCHONDRION", "PERFORMS", "CELLULAR_RESPIRATION", "Mitochondria are major sites of aerobic cellular respiration in eukaryotic cells."),
    _entry("bio-008", "biology", "cells", "CHLOROPLAST", "PERFORMS", "PHOTOSYNTHESIS", "Chloroplasts are the main sites of photosynthesis in plants and many algae."),
    _entry("bio-009", "biology", "genetics", "DNA", "CARRIES", "HEREDITARY_INFORMATION", "DNA carries hereditary information in cellular life."),
    _entry("bio-010", "biology", "genetics", "GENE", "IS_REGION_OF", "DNA", "A gene is a region of DNA associated with a functional product."),
    _entry("bio-011", "biology", "genetics", "CHROMOSOME", "CONTAINS", "DNA_AND_ASSOCIATED_PROTEINS", "A chromosome contains DNA and associated proteins."),
    _entry("bio-012", "biology", "genetics", "RNA", "PARTICIPATES_IN", "GENE_EXPRESSION", "RNA participates in gene expression and several cellular processes."),
    _entry("bio-013", "biology", "genetics", "MUTATION", "IS_CHANGE_IN", "GENETIC_SEQUENCE", "A mutation is a change in a genetic sequence."),
    _entry("bio-014", "biology", "evolution", "EVOLUTION", "IS_CHANGE_IN", "HERITABLE_TRAITS_OF_POPULATIONS", "Biological evolution is change in heritable traits of populations across generations."),
    _entry("bio-015", "biology", "evolution", "NATURAL_SELECTION", "ACTS_ON", "HERITABLE_VARIATION", "Natural selection acts on heritable variation that affects reproductive success."),
    _entry("bio-016", "biology", "evolution", "NATURAL_SELECTION", "CAN_CHANGE", "TRAIT_FREQUENCIES_IN_POPULATION", "Natural selection can change the frequencies of heritable traits in a population."),
    _entry("bio-017", "biology", "evolution", "INDIVIDUAL_ORGANISM", "DOES_NOT_EVOLVE_AS", "POPULATION", "Evolution is defined across populations over generations, not as an individual changing its inherited genetic makeup during its lifetime."),
    _entry("bio-018", "biology", "organisms", "HOMEOSTASIS", "MAINTAINS", "INTERNAL_CONDITIONS", "Homeostasis is the regulation of internal conditions within ranges compatible with life."),
    _entry("bio-019", "biology", "organisms", "METABOLISM", "INCLUDES", "CHEMICAL_REACTIONS_OF_ORGANISM", "Metabolism includes the chemical reactions occurring within an organism."),
    _entry("bio-020", "biology", "reproduction", "REPRODUCTION", "PRODUCES", "OFFSPRING", "Reproduction produces offspring and enables biological lineages to continue."),
    _entry("bio-021", "biology", "ecology", "POPULATION", "CONTAINS", "SAME_SPECIES_IN_ONE_AREA", "A biological population consists of members of the same species living in a particular area."),
    _entry("bio-022", "biology", "ecology", "COMMUNITY", "CONTAINS", "MULTIPLE_POPULATIONS", "An ecological community contains populations of different species in an area."),
    _entry("bio-023", "biology", "ecology", "ECOSYSTEM", "INCLUDES", "COMMUNITY_AND_ABIOTIC_ENVIRONMENT", "An ecosystem includes a biological community and its nonliving environment."),
    _entry("bio-024", "biology", "ecology", "FOOD_WEB", "REPRESENTS", "FEEDING_RELATIONSHIPS", "A food web represents feeding relationships among organisms in an ecosystem."),
    _entry("bio-025", "biology", "ecology", "DECOMPOSER", "BREAKS_DOWN", "DEAD_ORGANIC_MATTER", "Decomposers break down dead organic matter and recycle nutrients."),
    _entry("bio-026", "biology", "ecology", "BIODIVERSITY", "DESCRIBES", "VARIETY_OF_LIFE", "Biodiversity describes the variety of life across genes, species, and ecosystems."),
    _entry("bio-027", "biology", "ecology", "ENERGY_IN_ECOSYSTEM", "FLOWS_THROUGH", "FOOD_WEBS", "Energy flows through ecosystems via feeding relationships and is eventually dissipated as heat."),
    _entry("bio-028", "biology", "plants", "PHOTOSYNTHESIS", "USES", "LIGHT_ENERGY", "Photosynthesis uses light energy to drive the synthesis of energy-rich organic molecules."),
    _entry("bio-029", "biology", "plants", "PHOTOSYNTHESIS", "USES", "CARBON_DIOXIDE_AND_WATER", "Oxygenic photosynthesis uses carbon dioxide and water as reactants."),
    _entry("bio-030", "biology", "plants", "OXYGENIC_PHOTOSYNTHESIS", "RELEASES", "OXYGEN", "Oxygenic photosynthesis releases molecular oxygen."),
    _entry("bio-031", "biology", "microbiology", "BACTERIUM", "IS", "PROKARYOTIC_CELL", "A bacterium is a prokaryotic organism."),
    _entry("bio-032", "biology", "microbiology", "VIRUS", "REQUIRES", "HOST_CELL_FOR_REPLICATION", "A virus requires a host cell's machinery to replicate."),
    _entry("bio-033", "biology", "classification", "SPECIES", "IS_CLASSIFICATION_UNIT_FOR", "ORGANISMS", "Species is a basic taxonomic unit used to classify organisms, though its precise definition varies across lineages."),
    _entry("bio-034", "biology", "classification", "FUNGI", "ARE", "EUKARYOTES", "Fungi are eukaryotic organisms."),
    _entry("bio-035", "biology", "classification", "PLANTS", "ARE", "EUKARYOTES", "Plants are eukaryotic organisms."),

    # Human body and health-related general biology.
    _entry("body-001", "human_biology", "circulation", "HEART", "PUMPS", "BLOOD", "The human heart pumps blood through the circulatory system."),
    _entry("body-002", "human_biology", "circulation", "ARTERY", "CARRIES_BLOOD", "AWAY_FROM_HEART", "An artery carries blood away from the heart."),
    _entry("body-003", "human_biology", "circulation", "VEIN", "CARRIES_BLOOD", "TOWARD_HEART", "A vein carries blood toward the heart."),
    _entry("body-004", "human_biology", "respiration", "LUNGS", "ENABLE", "GAS_EXCHANGE", "The lungs enable gas exchange between air and blood."),
    _entry("body-005", "human_biology", "respiration", "ALVEOLI", "ARE_SITE_OF", "GAS_EXCHANGE", "Alveoli are the main sites of gas exchange in human lungs."),
    _entry("body-006", "human_biology", "nervous-system", "BRAIN", "IS_PART_OF", "CENTRAL_NERVOUS_SYSTEM", "The brain is part of the central nervous system."),
    _entry("body-007", "human_biology", "nervous-system", "SPINAL_CORD", "IS_PART_OF", "CENTRAL_NERVOUS_SYSTEM", "The spinal cord is part of the central nervous system."),
    _entry("body-008", "human_biology", "nervous-system", "NEURON", "TRANSMITS", "ELECTROCHEMICAL_SIGNALS", "Neurons transmit information using electrical and chemical signaling."),
    _entry("body-009", "human_biology", "digestion", "SMALL_INTESTINE", "ABSORBS", "MANY_NUTRIENTS", "The small intestine absorbs most nutrients from digested food."),
    _entry("body-010", "human_biology", "digestion", "STOMACH", "BEGINS", "PROTEIN_DIGESTION", "The stomach begins substantial protein digestion."),
    _entry("body-011", "human_biology", "skeletal-system", "SKELETON", "PROVIDES", "STRUCTURAL_SUPPORT", "The human skeleton provides structural support and protects some organs."),
    _entry("body-012", "human_biology", "muscular-system", "SKELETAL_MUSCLE", "ENABLES", "VOLUNTARY_MOVEMENT", "Skeletal muscles enable voluntary body movement."),
    _entry("body-013", "human_biology", "immune-system", "IMMUNE_SYSTEM", "DEFENDS_AGAINST", "PATHOGENS", "The immune system helps defend the body against pathogens."),
    _entry("body-014", "human_biology", "endocrine-system", "HORMONE", "IS", "CHEMICAL_SIGNAL", "A hormone is a chemical signal that affects target cells or tissues."),
    _entry("body-015", "human_biology", "kidneys", "KIDNEYS", "FILTER", "BLOOD_PLASMA", "The kidneys filter blood plasma and regulate water, electrolyte, and waste balance."),
    _entry("body-016", "human_biology", "skin", "SKIN", "IS_PART_OF", "INTEGUMENTARY_SYSTEM", "Skin is the largest organ of the human integumentary system."),

    # Earth science, weather, and climate.
    _entry("earth-001", "earth_science", "planet", "EARTH", "IS_A", "TERRESTRIAL_PLANET", "Earth is a terrestrial planet."),
    _entry("earth-002", "earth_science", "planet", "EARTH", "HAS", "SOLID_SURFACE", "Earth has a solid surface composed of crustal rock and sediment."),
    _entry("earth-003", "earth_science", "structure", "EARTH", "HAS_LAYER", "CRUST", "Earth has a crust."),
    _entry("earth-004", "earth_science", "structure", "EARTH", "HAS_LAYER", "MANTLE", "Earth has a mantle beneath its crust."),
    _entry("earth-005", "earth_science", "structure", "EARTH", "HAS_LAYER", "CORE", "Earth has a metallic core."),
    _entry("earth-006", "earth_science", "tectonics", "EARTH_LITHOSPHERE", "IS_DIVIDED_INTO", "TECTONIC_PLATES", "Earth's lithosphere is divided into tectonic plates."),
    _entry("earth-007", "earth_science", "tectonics", "TECTONIC_PLATES", "MOVE_RELATIVE_TO", "ONE_ANOTHER", "Tectonic plates move relative to one another."),
    _entry("earth-008", "earth_science", "tectonics", "PLATE_INTERACTIONS", "CAN_CAUSE", "EARTHQUAKES", "Interactions and movement along faults at plate boundaries can cause earthquakes."),
    _entry("earth-009", "earth_science", "rock-cycle", "IGNEOUS_ROCK", "FORMS_FROM", "COOLED_MAGMA_OR_LAVA", "Igneous rock forms when magma or lava cools and solidifies."),
    _entry("earth-010", "earth_science", "rock-cycle", "SEDIMENTARY_ROCK", "CAN_FORM_FROM", "COMPACTED_SEDIMENT", "Sedimentary rock can form through deposition, compaction, and cementation of sediment."),
    _entry("earth-011", "earth_science", "rock-cycle", "METAMORPHIC_ROCK", "FORMS_BY", "HEAT_AND_PRESSURE", "Metamorphic rock forms when existing rock changes under heat, pressure, or chemically active fluids without fully melting."),
    _entry("earth-012", "earth_science", "water-cycle", "WATER_CYCLE", "INCLUDES", "EVAPORATION", "Evaporation is a process in the water cycle."),
    _entry("earth-013", "earth_science", "water-cycle", "WATER_CYCLE", "INCLUDES", "CONDENSATION", "Condensation is a process in the water cycle."),
    _entry("earth-014", "earth_science", "water-cycle", "WATER_CYCLE", "INCLUDES", "PRECIPITATION", "Precipitation is a process in the water cycle."),
    _entry("earth-015", "earth_science", "weather", "WEATHER", "DESCRIBES", "SHORT_TERM_ATMOSPHERIC_CONDITIONS", "Weather describes short-term atmospheric conditions at a place and time."),
    _entry("earth-016", "earth_science", "climate", "CLIMATE", "DESCRIBES", "LONG_TERM_WEATHER_PATTERNS", "Climate describes long-term patterns and statistics of weather."),
    _entry("earth-017", "earth_science", "atmosphere", "EARTH_ATMOSPHERE", "CONTAINS_MOSTLY", "NITROGEN_AND_OXYGEN", "Earth's dry atmosphere is composed mostly of nitrogen and oxygen."),
    _entry("earth-018", "earth_science", "atmosphere", "OZONE_LAYER", "ABSORBS", "MUCH_ULTRAVIOLET_RADIATION", "The stratospheric ozone layer absorbs much of the Sun's harmful ultraviolet radiation."),
    _entry("earth-019", "earth_science", "climate", "GREENHOUSE_GASES", "ABSORB_AND_EMIT", "INFRARED_RADIATION", "Greenhouse gases absorb and emit infrared radiation."),
    _entry("earth-020", "earth_science", "climate", "INCREASED_GREENHOUSE_GAS_CONCENTRATION", "CAN_INCREASE", "GLOBAL_MEAN_TEMPERATURE", "Increasing greenhouse-gas concentrations strengthens the greenhouse effect and warms the climate system."),
    _entry("earth-021", "earth_science", "oceans", "OCEAN_WATER", "CONTAINS", "DISSOLVED_SALTS", "Ocean water contains dissolved salts."),
    _entry("earth-022", "earth_science", "oceans", "OCEAN_CURRENTS", "TRANSPORT", "HEAT", "Ocean currents transport heat around the planet."),
    _entry("earth-023", "earth_science", "soil", "SOIL", "CONTAINS", "MINERAL_PARTICLES_AND_ORGANIC_MATTER", "Soil contains mineral particles, organic matter, water, air, and living organisms."),
    _entry("earth-024", "earth_science", "natural-hazards", "VOLCANO", "CAN_RELEASE", "LAVA_ASH_AND_GASES", "A volcano can release lava, ash, and gases."),

    # Astronomy and space.
    _entry("astro-001", "astronomy", "solar-system", "SUN", "IS_A", "STAR", "The Sun is a star."),
    _entry("astro-002", "astronomy", "solar-system", "EARTH", "ORBITS", "SUN", "Earth orbits the Sun."),
    _entry("astro-003", "astronomy", "solar-system", "MOON", "ORBITS", "EARTH", "The Moon orbits Earth."),
    _entry("astro-004", "astronomy", "solar-system", "SOLAR_SYSTEM", "CONTAINS", "EIGHT_PLANETS", "The Solar System contains eight recognized planets."),
    _entry("astro-005", "astronomy", "solar-system", "MERCURY", "IS_CLOSEST_PLANET_TO", "SUN", "Mercury is the closest planet to the Sun."),
    _entry("astro-006", "astronomy", "solar-system", "NEPTUNE", "IS_FARTHEST_PLANET_FROM", "SUN", "Neptune is the farthest recognized planet from the Sun."),
    _entry("astro-007", "astronomy", "solar-system", "JUPITER", "IS", "LARGEST_SOLAR_SYSTEM_PLANET", "Jupiter is the largest planet in the Solar System."),
    _entry("astro-008", "astronomy", "solar-system", "SATURN", "IS_KNOWN_FOR", "PROMINENT_RINGS", "Saturn is known for its prominent ring system."),
    _entry("astro-009", "astronomy", "stars", "STAR", "PRODUCES_ENERGY_BY", "NUCLEAR_FUSION", "A star produces energy through nuclear fusion in its interior."),
    _entry("astro-010", "astronomy", "stars", "STAR_COLOR", "RELATES_TO", "SURFACE_TEMPERATURE", "A star's color is related to its surface temperature."),
    _entry("astro-011", "astronomy", "galaxies", "MILKY_WAY", "IS_A", "GALAXY", "The Milky Way is a galaxy."),
    _entry("astro-012", "astronomy", "galaxies", "SOLAR_SYSTEM", "IS_LOCATED_IN", "MILKY_WAY", "The Solar System is located in the Milky Way galaxy."),
    _entry("astro-013", "astronomy", "cosmology", "UNIVERSE", "IS", "EXPANDING", "The universe is expanding on large cosmological scales."),
    _entry("astro-014", "astronomy", "gravity", "ORBIT", "RESULTS_FROM", "GRAVITATIONAL_MOTION", "An orbit is a path followed under gravitational influence and the object's motion."),
    _entry("astro-015", "astronomy", "observation", "LIGHT_FROM_DISTANT_OBJECT", "TAKES_TIME_TO", "REACH_OBSERVER", "Light from a distant astronomical object takes time to reach an observer."),
    _entry("astro-016", "astronomy", "moon", "MOON_PHASES", "DEPEND_ON", "SUN_EARTH_MOON_GEOMETRY", "The Moon's phases depend on the relative geometry of the Sun, Earth, and Moon."),
    _entry("astro-017", "astronomy", "earth-motion", "EARTH_ROTATION", "CAUSES", "DAY_NIGHT_CYCLE", "Earth's rotation causes the regular day-night cycle."),
    _entry("astro-018", "astronomy", "earth-motion", "EARTH_ORBIT_AND_AXIAL_TILT", "CONTRIBUTE_TO", "SEASONS", "Earth's axial tilt combined with its orbit around the Sun produces the seasons."),

    # Geography and human settlement.
    _entry("geo-001", "geography", "continents", "EARTH_LANDMASSES", "ARE_GROUPED_INTO", "CONTINENTS", "Large landmasses are commonly grouped into continents."),
    _entry("geo-002", "geography", "oceans", "PACIFIC_OCEAN", "IS", "LARGEST_OCEAN", "The Pacific Ocean is the largest ocean by area."),
    _entry("geo-003", "geography", "oceans", "ATLANTIC_OCEAN", "IS", "SECOND_LARGEST_OCEAN", "The Atlantic Ocean is the second-largest ocean by area."),
    _entry("geo-004", "geography", "coordinates", "LATITUDE", "MEASURES", "ANGULAR_DISTANCE_FROM_EQUATOR", "Latitude measures angular position north or south of the equator."),
    _entry("geo-005", "geography", "coordinates", "LONGITUDE", "MEASURES", "ANGULAR_DISTANCE_FROM_PRIME_MERIDIAN", "Longitude measures angular position east or west of the prime meridian."),
    _entry("geo-006", "geography", "coordinates", "EQUATOR", "DIVIDES", "NORTHERN_AND_SOUTHERN_HEMISPHERES", "The equator divides Earth into the Northern and Southern Hemispheres."),
    _entry("geo-007", "geography", "coordinates", "PRIME_MERIDIAN", "DIVIDES", "EASTERN_AND_WESTERN_LONGITUDE", "The prime meridian is the reference line for zero degrees longitude."),
    _entry("geo-008", "geography", "landforms", "MOUNTAIN", "IS", "ELEVATED_LANDFORM", "A mountain is a significantly elevated landform."),
    _entry("geo-009", "geography", "landforms", "RIVER", "FLOWS_THROUGH", "CHANNEL", "A river flows through a channel."),
    _entry("geo-010", "geography", "landforms", "DELTA", "CAN_FORM_AT", "RIVER_MOUTH", "A river delta can form where a river deposits sediment near its mouth."),
    _entry("geo-011", "geography", "settlement", "CITY", "CONTAINS", "BUILT_ENVIRONMENT_AND_POPULATION", "A city is a human settlement with a concentrated population and built environment."),
    _entry("geo-012", "geography", "settlement", "POPULATION_DENSITY", "RELATES_POPULATION_TO", "LAND_AREA", "Population density relates the number of people in an area to its land area."),
    _entry("geo-013", "geography", "maps", "MAP", "REPRESENTS", "GEOGRAPHIC_SPACE", "A map is a representation of geographic space."),
    _entry("geo-014", "geography", "maps", "MAP_PROJECTION", "DISTORTS", "SOME_SPATIAL_PROPERTIES", "Every flat map projection distorts at least some spatial properties of Earth's curved surface."),
    _entry("geo-015", "geography", "time-zones", "TIME_ZONE", "DEFINES", "LOCAL_CIVIL_TIME_REGION", "A time zone defines the local civil time used by a region."),

    # Computing, information, and networks.
    _entry("comp-001", "computing", "computers", "COMPUTER", "PROCESSES", "INFORMATION", "A computer processes information according to instructions."),
    _entry("comp-002", "computing", "computers", "CPU", "EXECUTES", "MACHINE_INSTRUCTIONS", "A central processing unit executes machine instructions."),
    _entry("comp-003", "computing", "computers", "RAM", "IS", "VOLATILE_MEMORY", "Main random-access memory is generally volatile: its contents are not retained when power is removed."),
    _entry("comp-004", "computing", "computers", "STORAGE_DEVICE", "RETAINS", "DATA_WITHOUT_CONTINUOUS_POWER", "Nonvolatile storage devices retain data without continuous power."),
    _entry("comp-005", "computing", "computers", "BINARY_DIGIT", "HAS_VALUES", "ZERO_OR_ONE", "A binary digit has one of two values: zero or one."),
    _entry("comp-006", "computing", "computers", "BYTE", "COMMONLY_CONTAINS", "EIGHT_BITS", "A byte commonly contains eight bits."),
    _entry("comp-007", "computing", "software", "PROGRAM", "IS_SEQUENCE_OF", "INSTRUCTIONS", "A computer program is a sequence or structure of instructions interpreted or executed by a computing system."),
    _entry("comp-008", "computing", "software", "ALGORITHM", "SPECIFIES", "PROCEDURE_FOR_TASK", "An algorithm specifies a procedure for solving a problem or performing a task."),
    _entry("comp-009", "computing", "software", "DATA_STRUCTURE", "ORGANIZES", "DATA", "A data structure organizes data for storage and operations."),
    _entry("comp-010", "computing", "software", "DATABASE", "ORGANIZES", "PERSISTENT_DATA", "A database organizes data for persistent storage, retrieval, and management."),
    _entry("comp-011", "computing", "networks", "COMPUTER_NETWORK", "CONNECTS", "COMPUTING_DEVICES", "A computer network connects computing devices so they can exchange data."),
    _entry("comp-012", "computing", "networks", "INTERNET", "IS", "NETWORK_OF_NETWORKS", "The Internet is a global network of interconnected networks."),
    _entry("comp-013", "computing", "networks", "IP_ADDRESS", "IDENTIFIES", "NETWORK_INTERFACE", "An IP address identifies a network interface within an IP network's addressing system."),
    _entry("comp-014", "computing", "networks", "DNS", "TRANSLATES", "DOMAIN_NAMES_TO_RECORDS", "The Domain Name System translates domain names into resource records such as IP addresses."),
    _entry("comp-015", "computing", "security", "ENCRYPTION", "TRANSFORMS", "DATA_USING_KEY", "Encryption transforms data using a key so that authorized decryption is needed to recover the protected information."),
    _entry("comp-016", "computing", "security", "HASH_FUNCTION", "MAPS", "INPUT_TO_FIXED_LENGTH_DIGEST", "A cryptographic hash function maps input data to a fixed-length digest."),
    _entry("comp-017", "computing", "security", "AUTHENTICATION", "CHECKS", "CLAIMED_IDENTITY", "Authentication checks whether an entity is the one it claims to be."),
    _entry("comp-018", "computing", "security", "AUTHORIZATION", "DETERMINES", "PERMITTED_ACTIONS", "Authorization determines which actions an authenticated or identified entity is permitted to perform."),
    _entry("comp-019", "computing", "software", "BUG", "IS", "SOFTWARE_OR_SYSTEM_DEFECT", "A software bug is a defect that can cause unintended behavior."),
    _entry("comp-020", "computing", "software", "TEST", "CHECKS", "EXPECTED_BEHAVIOR", "A software test checks whether observed behavior meets specified expectations."),
    _entry("comp-021", "computing", "software", "VERSION_CONTROL", "TRACKS", "CHANGES_TO_FILES", "Version control tracks changes to files and supports collaboration and history."),
    _entry("comp-022", "computing", "networks", "ROUTER", "FORWARDS", "NETWORK_PACKETS", "A router forwards packets between networks based on routing information."),
    _entry("comp-023", "computing", "networks", "TCP", "PROVIDES", "RELIABLE_ORDERED_BYTE_STREAM", "TCP provides a reliable, ordered byte stream between network endpoints."),
    _entry("comp-024", "computing", "networks", "HTTP", "IS", "APPLICATION_LAYER_PROTOCOL", "HTTP is an application-layer protocol used for transferring hypermedia and other resources."),

    # Engineering, materials, and everyday physical systems.
    _entry("eng-001", "engineering", "structures", "BRIDGE", "TRANSFERS", "LOADS_TO_SUPPORTS", "A bridge transfers loads to its supports and foundations."),
    _entry("eng-002", "engineering", "structures", "STRUCTURAL_STABILITY", "DEPENDS_ON", "LOADS_AND_GEOMETRY", "Structural stability depends on geometry, material properties, supports, and applied loads."),
    _entry("eng-003", "engineering", "machines", "LEVER", "IS", "SIMPLE_MACHINE", "A lever is a simple machine that rotates around a fulcrum."),
    _entry("eng-004", "engineering", "machines", "PULLEY", "CAN_CHANGE", "FORCE_DIRECTION", "A fixed pulley can change the direction of an applied force."),
    _entry("eng-005", "engineering", "machines", "GEAR", "TRANSFERS", "ROTATIONAL_MOTION", "Gears transfer rotational motion between toothed wheels."),
    _entry("eng-006", "engineering", "materials", "CONCRETE", "IS_MADE_FROM", "CEMENT_WATER_AND_AGGREGATE", "Concrete is made from cement, water, and aggregate, with optional admixtures."),
    _entry("eng-007", "engineering", "materials", "STEEL", "IS_ALLOY_OF", "IRON_AND_CARBON", "Steel is an iron-based alloy containing carbon and sometimes other elements."),
    _entry("eng-008", "engineering", "materials", "GLASS", "IS", "AMORPHOUS_SOLID", "Common glass is an amorphous solid."),
    _entry("eng-009", "engineering", "materials", "RUBBER", "OFTEN_HAS", "ELASTIC_BEHAVIOR", "Many rubber materials exhibit substantial elastic deformation."),
    _entry("eng-010", "engineering", "electricity", "ELECTRIC_CIRCUIT", "REQUIRES", "CLOSED_CONDUCTIVE_PATH", "A sustained current in a simple circuit requires a closed conductive path and an appropriate source of potential difference."),
    _entry("eng-011", "engineering", "electricity", "FUSE", "INTERRUPTS", "EXCESSIVE_CURRENT", "A fuse is designed to interrupt a circuit when current exceeds its specified limit for long enough."),
    _entry("eng-012", "engineering", "energy", "ELECTRIC_MOTOR", "CONVERTS", "ELECTRICAL_TO_MECHANICAL_ENERGY", "An electric motor converts electrical energy into mechanical energy."),
    _entry("eng-013", "engineering", "energy", "GENERATOR", "CONVERTS", "MECHANICAL_TO_ELECTRICAL_ENERGY", "An electric generator converts mechanical energy into electrical energy."),
    _entry("eng-014", "engineering", "measurement", "SENSOR", "CONVERTS", "PHYSICAL_INPUT_TO_SIGNAL", "A sensor converts a physical input into a signal that can be measured or processed."),
    _entry("eng-015", "engineering", "measurement", "CALIBRATION", "COMPARES", "INSTRUMENT_WITH_REFERENCE", "Calibration compares an instrument's measurements with a reference standard."),
    _entry("eng-016", "engineering", "manufacturing", "3D_PRINTER", "BUILDS", "OBJECTS_LAYER_BY_LAYER", "Many 3D printers create objects by adding material in successive layers."),
    _entry("eng-017", "engineering", "materials", "THERMAL_INSULATOR", "REDUCES", "HEAT_TRANSFER", "A thermal insulator reduces the rate of heat transfer."),
    _entry("eng-018", "engineering", "materials", "ELECTRICAL_INSULATOR", "RESISTS", "ELECTRIC_CURRENT", "An electrical insulator strongly resists electric current under ordinary conditions."),

    # Economics, civics, and social organization.
    _entry("soc-001", "society", "economics", "SCARCITY", "MEANS", "LIMITED_RESOURCES_RELATIVE_TO_WANTS", "Scarcity means resources are limited relative to competing wants and uses."),
    _entry("soc-002", "society", "economics", "OPPORTUNITY_COST", "IS_VALUE_OF", "NEXT_BEST_ALTERNATIVE", "Opportunity cost is the value of the next-best alternative forgone."),
    _entry("soc-003", "society", "economics", "SUPPLY", "RELATES_TO", "QUANTITY_OFFERED_AT_PRICE", "Supply describes quantities sellers are willing and able to offer at different prices over a period."),
    _entry("soc-004", "society", "economics", "DEMAND", "RELATES_TO", "QUANTITY_WANTED_AT_PRICE", "Demand describes quantities buyers are willing and able to purchase at different prices over a period."),
    _entry("soc-005", "society", "economics", "MARKET_PRICE", "CAN_BE_AFFECTED_BY", "SUPPLY_AND_DEMAND", "Market prices can be affected by changes in supply and demand."),
    _entry("soc-006", "society", "economics", "TRADE", "INVOLVES", "EXCHANGE", "Trade involves the exchange of goods, services, or assets."),
    _entry("soc-007", "society", "economics", "MONEY", "CAN_SERVE_AS", "MEDIUM_OF_EXCHANGE", "Money can serve as a medium of exchange."),
    _entry("soc-008", "society", "economics", "MONEY", "CAN_SERVE_AS", "UNIT_OF_ACCOUNT", "Money can serve as a unit of account."),
    _entry("soc-009", "society", "economics", "MONEY", "CAN_SERVE_AS", "STORE_OF_VALUE", "Money can serve as a store of value."),
    _entry("soc-010", "society", "civics", "GOVERNMENT", "EXERCISES", "PUBLIC_AUTHORITY", "A government exercises public authority within a political system."),
    _entry("soc-011", "society", "civics", "LAW", "ESTABLISHES", "RULES_AND_PROCEDURES", "A law establishes rules and procedures recognized by a legal system."),
    _entry("soc-012", "society", "civics", "CONSTITUTION", "ESTABLISHES", "GOVERNMENT_FRAMEWORK", "A constitution establishes a framework for government and may define powers and rights."),
    _entry("soc-013", "society", "civics", "DEMOCRACY", "INCLUDES", "PUBLIC_PARTICIPATION_IN_GOVERNANCE", "Democracy includes forms of public participation in political decision-making."),
    _entry("soc-014", "society", "civics", "ELECTION", "IS_PROCESS_FOR", "SELECTING_REPRESENTATIVES_OR_DECISIONS", "An election is a process for selecting representatives or deciding public questions."),
    _entry("soc-015", "society", "institutions", "SCHOOL", "PROVIDES", "EDUCATION", "A school is an institution that provides organized education."),
    _entry("soc-016", "society", "institutions", "HOSPITAL", "PROVIDES", "HEALTHCARE_SERVICES", "A hospital provides healthcare services."),
    _entry("soc-017", "society", "communication", "LANGUAGE", "ENABLES", "COMMUNICATION", "Language enables communication through shared signs and conventions."),
    _entry("soc-018", "society", "communication", "WRITING", "RECORDS", "LANGUAGE", "Writing records language using visible or tactile symbols."),
    _entry("soc-019", "society", "society", "CULTURE", "INCLUDES", "SHARED_PRACTICES_AND_MEANINGS", "Culture includes shared practices, meanings, knowledge, and artifacts within a group."),
    _entry("soc-020", "society", "society", "INSTITUTION", "COORDINATES", "SOCIAL_ACTIVITY", "Social institutions coordinate recurring activities and relationships in a society."),

    # Everyday objects, time, and spatial relations.
    _entry("everyday-001", "everyday", "objects", "OBJECT", "HAS", "PHYSICAL_PROPERTIES", "A physical object has properties such as shape, mass, and material composition."),
    _entry("everyday-002", "everyday", "objects", "RIGID_BODY_MODEL", "APPROXIMATES", "OBJECT_WITH_NEGLIGIBLE_DEFORMATION", "A rigid-body model approximates an object whose deformation is negligible for the problem being studied."),
    _entry("everyday-003", "everyday", "materials", "WOOD", "IS", "BIOLOGICAL_MATERIAL", "Wood is a biological material derived from the stems and branches of woody plants."),
    _entry("everyday-004", "everyday", "materials", "PAPER", "IS_MADE_PRIMARILY_FROM", "PLANT_FIBERS", "Most paper is made primarily from processed plant fibers such as cellulose fibers."),
    _entry("everyday-005", "everyday", "objects", "DOOR", "CAN_CONTROL", "ACCESS_THROUGH_OPENING", "A door can control access through an opening."),
    _entry("everyday-006", "everyday", "objects", "CONTAINER", "CAN_HOLD", "MATERIAL", "A container can hold material within its boundaries."),
    _entry("everyday-007", "everyday", "objects", "TOOL", "IS_USED_TO", "PERFORM_TASK", "A tool is an object or device used to perform a task."),
    _entry("everyday-008", "everyday", "objects", "WHEEL", "ENABLES", "ROLLING_MOTION", "A wheel can enable rolling motion and reduce resistance compared with sliding in suitable conditions."),
    _entry("everyday-009", "everyday", "objects", "CLOCK", "MEASURES_OR_DISPLAYS", "TIME", "A clock measures or displays time."),
    _entry("everyday-010", "everyday", "objects", "THERMOMETER", "MEASURES", "TEMPERATURE", "A thermometer measures temperature."),
    _entry("everyday-011", "everyday", "objects", "SCALE", "MEASURES", "WEIGHT_OR_MASS", "A scale measures weight or mass depending on its design and calibration."),
    _entry("everyday-012", "everyday", "objects", "MIRROR", "REFLECTS", "LIGHT", "A mirror reflects light."),
    _entry("everyday-013", "everyday", "objects", "WINDOW_GLASS", "TRANSMITS", "SOME_VISIBLE_LIGHT", "Ordinary clear window glass transmits much of the visible light that strikes it."),
    _entry("everyday-014", "everyday", "objects", "CLOTHING", "CAN_PROVIDE", "THERMAL_PROTECTION", "Clothing can reduce heat loss or protect the body from environmental exposure."),
    _entry("everyday-015", "everyday", "objects", "BOOK", "CAN_STORE", "RECORDED_INFORMATION", "A book can store recorded information in a durable physical form."),
    _entry("everyday-016", "everyday", "objects", "BATTERY", "STORES", "CHEMICAL_ENERGY", "A battery stores energy chemically and can convert it into electrical energy."),
    _entry("everyday-017", "everyday", "objects", "REFRIGERATOR", "REMOVES", "HEAT_FROM_INTERIOR", "A refrigerator transfers heat from its interior to its surroundings using external work."),
    _entry("everyday-018", "everyday", "objects", "SOAP", "HELPS_REMOVE", "OILS_AND_DIRT", "Soap helps remove oils and dirt by interacting with both water and oily substances."),
    _entry("everyday-019", "everyday", "objects", "SOAP_BUBBLE", "IS_STABILIZED_BY", "SURFACTANT_FILM", "A soap bubble is stabilized by a thin liquid film containing surfactant."),
    _entry("everyday-020", "everyday", "objects", "SHADOW", "FORMS_WHEN", "OBJECT_BLOCKS_LIGHT", "A shadow forms when an object blocks light from reaching a surface."),
    _entry("everyday-021", "everyday", "objects", "RAINBOW", "INVOLVES", "REFRACTION_REFLECTION_AND_DISPERSION", "A rainbow involves refraction, internal reflection, and dispersion of sunlight in water droplets."),
    _entry("everyday-022", "everyday", "objects", "ICE", "IS", "SOLID_WATER", "Ice is the solid phase of water."),
    _entry("everyday-023", "everyday", "objects", "STEAM", "IS", "WATER_VAPOR", "Steam in its gaseous form is water vapor, although visible steam clouds contain tiny liquid droplets."),
    _entry("everyday-024", "everyday", "objects", "RUST", "FORMS_BY", "IRON_OXIDATION", "Rust forms through corrosion of iron, commonly involving oxygen and water."),

    # Time, space, and systems concepts.
    _entry("systems-001", "systems", "time", "DURATION", "MEASURES", "ELAPSED_TIME", "Duration measures elapsed time between two temporal boundaries."),
    _entry("systems-002", "systems", "time", "EVENT", "OCCURS_AT", "TIME_OR_INTERVAL", "An event occurs at a time or over a temporal interval."),
    _entry("systems-003", "systems", "space", "DISTANCE", "MEASURES", "SEPARATION", "Distance measures spatial separation between positions or objects."),
    _entry("systems-004", "systems", "space", "DIRECTION", "SPECIFIES", "ORIENTATION_OR_PATH", "Direction specifies an orientation or the way a displacement or motion is oriented."),
    _entry("systems-005", "systems", "systems", "SYSTEM", "CONTAINS", "INTERACTING_COMPONENTS", "A system contains components considered together for a particular analysis."),
    _entry("systems-006", "systems", "systems", "BOUNDARY", "SEPARATES", "SYSTEM_FROM_ENVIRONMENT", "A system boundary separates the system being studied from its environment."),
    _entry("systems-007", "systems", "systems", "FEEDBACK", "USES", "OUTPUT_TO_AFFECT_INPUT_OR_PROCESS", "A feedback process uses information about an output to affect a system's input or operation."),
    _entry("systems-008", "systems", "systems", "NEGATIVE_FEEDBACK", "TENDS_TO_REDUCE", "DEVIATION_FROM_REFERENCE", "Negative feedback tends to reduce deviation from a reference state."),
    _entry("systems-009", "systems", "systems", "POSITIVE_FEEDBACK", "CAN_AMPLIFY", "INITIAL_CHANGE", "Positive feedback can amplify an initial change."),
    _entry("systems-010", "systems", "systems", "OPEN_SYSTEM", "EXCHANGES", "MATTER_OR_ENERGY_WITH_ENVIRONMENT", "An open system exchanges matter, energy, or both with its environment."),
    _entry("systems-011", "systems", "systems", "CLOSED_SYSTEM", "EXCHANGES", "ENERGY_BUT_NOT_MATTER_WITH_ENVIRONMENT", "In thermodynamics, a closed system can exchange energy but not matter with its surroundings."),
    _entry("systems-012", "systems", "systems", "ISOLATED_SYSTEM", "EXCHANGES_NEITHER", "MATTER_NOR_ENERGY", "An ideal isolated system exchanges neither matter nor energy with its surroundings."),
    _entry("systems-013", "systems", "causality", "CAUSE", "CAN_PRODUCE", "EFFECT", "A cause can contribute to producing an effect, but causal claims require evidence beyond temporal order alone."),
    _entry("systems-014", "systems", "causality", "MULTIPLE_CAUSES", "CAN_CONTRIBUTE_TO", "ONE_EFFECT", "Multiple contributing causes can jointly produce one effect."),
    _entry("systems-015", "systems", "causality", "SAME_CAUSE", "CAN_HAVE", "DIFFERENT_EFFECTS_IN_DIFFERENT_CONTEXTS", "The same causal factor can have different effects under different surrounding conditions."),
)


def general_knowledge_v1() -> tuple[GeneralKnowledgeEntry, ...]:
    """Return the deterministic, immutable general-world-knowledge catalog."""
    return _ENTRIES


def validate_general_knowledge(
    entries: Iterable[GeneralKnowledgeEntry] | None = None,
) -> tuple[str, ...]:
    """Return validation errors without modifying or promoting any entry."""
    values = tuple(_ENTRIES if entries is None else entries)
    errors: list[str] = []
    ids = [item.id for item in values]
    if len(ids) != len(set(ids)):
        errors.append("duplicate entry IDs")
    cbits = [item.cbit for item in values]
    if len(cbits) != len(set(cbits)):
        errors.append("duplicate CBit inputs")
    for item in values:
        if not isinstance(item, GeneralKnowledgeEntry):
            errors.append("all entries must be GeneralKnowledgeEntry instances")
            continue
        if item.cbit.extra_role is None and item.cbit.extra_value is not None:
            errors.append(f"{item.id}: extra value has no role")
    return tuple(errors)


def apply_general_knowledge(
    interface,
    *,
    context: str | None = None,
) -> GeneralKnowledgeLoadReport:
    """Add the catalog as testimony to a DeveloperInterface-like workspace.

    This function never promotes claims, registers inference rules, or derives
    additional propositions. Existing matching evidence is reused on re-import.
    An explicit context scopes the entire import; the default is unscoped general
    knowledge so callers can query it alongside other unscoped propositions.
    """
    entries = general_knowledge_v1()
    errors = validate_general_knowledge(entries)
    if errors:
        raise ValueError("invalid general knowledge catalog: " + "; ".join(errors))
    if context is not None and (not isinstance(context, str) or not context.strip()):
        raise ValueError("context must be non-empty text or None")

    proposition_ids: list[str] = []
    evidence_ids: list[str] = []
    new_evidence = 0
    reused_evidence = 0
    for item in entries:
        payload = CBitInput(
            item.cbit.subject,
            item.cbit.predicate,
            item.cbit.object,
            extra_role=item.cbit.extra_role,
            extra_value=item.cbit.extra_value,
            modifier=item.cbit.modifier,
            context=context,
            extra_proposition=item.cbit.extra_proposition,
            data=item.cbit.data,
            frequency=item.cbit.frequency,
            prevalence=item.cbit.prevalence,
        )
        observed = interface.observe(payload)
        proposition_id = str(observed.cbit.proposition.id)
        record = interface.inspect(proposition_id)
        content = f"[{item.domain}/{item.topic}] {item.statement}"
        existing = next(
            (
                evidence for evidence in record.evidence
                if evidence.source == GENERAL_KNOWLEDGE_SOURCE_ID
                and evidence.origin is EvidenceOrigin.TESTIMONY
                and evidence.stance is EvidenceStance.SUPPORTS
                and evidence.content == content
            ),
            None,
        )
        evidence = existing or interface.add_evidence(
            observed.cbit.proposition.id,
            stance=EvidenceStance.SUPPORTS,
            source=GENERAL_KNOWLEDGE_SOURCE_ID,
            confidence=GENERAL_KNOWLEDGE_CONFIDENCE,
            origin=EvidenceOrigin.TESTIMONY,
            content=content,
        )
        if existing is None:
            new_evidence += 1
        else:
            reused_evidence += 1
        proposition_ids.append(proposition_id)
        evidence_ids.append(str(evidence.id))

    return GeneralKnowledgeLoadReport(
        knowledge_id=GENERAL_KNOWLEDGE_ID,
        source_id=GENERAL_KNOWLEDGE_SOURCE_ID,
        total_entries=len(entries),
        new_evidence=new_evidence,
        reused_evidence=reused_evidence,
        proposition_ids=tuple(proposition_ids),
        evidence_ids=tuple(evidence_ids),
        domain_counts=tuple(sorted(Counter(item.domain for item in entries).items())),
    )
