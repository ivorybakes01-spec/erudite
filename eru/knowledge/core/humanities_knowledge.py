"""Manually curated humanities, history, biography, and discovery CBit catalog.

Entries are testimony claims with explicit provenance labels. Importing does not
promote propositions, create rules, or imply that all historical attribution
questions are settled.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance

HUMANITIES_KNOWLEDGE_ID = "humanities-and-discoveries-v1"
HUMANITIES_SOURCE_ID = "curated:humanities-and-discoveries:v1"
HUMANITIES_SOURCE_DESCRIPTION = (
    "A manually curated introductory reference catalog of historical people, "
    "civilizations, events, scientific contributors, philosophical traditions, "
    "authors, and literary works. Entries are testimony and require claim-level "
    "review; traditional attributions and disputed interpretations are labeled."
)
HUMANITIES_SOURCE_CONFIDENCE = 0.8


@dataclass(frozen=True)
class HumanitiesEntry:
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
class HumanitiesLoadReport:
    knowledge_id: str
    source_id: str
    total_entries: int
    new_evidence: int
    reused_evidence: int
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    domain_counts: tuple[tuple[str, int], ...]


def _e(identifier: str, domain: str, topic: str, subject: str,
       predicate: str, obj: str, statement: str) -> HumanitiesEntry:
    return HumanitiesEntry(
        identifier, domain, topic, CBitInput(subject, predicate, obj), statement
    )


_ENTRIES = (
    # Ancient civilizations, institutions, and historical developments.
    _e("hist-001", "history", "mesopotamia", "ANCIENT_MESOPOTAMIA", "LOCATED_IN", "FERTILE_CRESCENT", "Ancient Mesopotamian civilizations developed in the region commonly called the Fertile Crescent."),
    _e("hist-002", "history", "writing", "CUNEIFORM", "ASSOCIATED_WITH", "ANCIENT_MESOPOTAMIA", "Cuneiform writing developed in ancient Mesopotamia."),
    _e("hist-003", "history", "egypt", "ANCIENT_EGYPT", "DEVELOPED_ALONG", "NILE_RIVER", "Ancient Egyptian civilization developed along the Nile River."),
    _e("hist-004", "history", "egypt", "ANCIENT_EGYPT", "USED", "HIEROGLYPHIC_WRITING", "Ancient Egyptians used hieroglyphic writing."),
    _e("hist-005", "history", "greece", "ANCIENT_GREECE", "INFLUENCED", "WESTERN_PHILOSOPHY", "Ancient Greek thinkers strongly influenced later Western philosophical traditions."),
    _e("hist-006", "history", "rome", "ROMAN_REPUBLIC", "PRECEDED", "ROMAN_EMPIRE", "The Roman Republic preceded the Roman Empire."),
    _e("hist-007", "history", "rome", "ROMAN_EMPIRE", "USED", "LATIN", "Latin was a major language of the Roman Empire."),
    _e("hist-008", "history", "china", "HAN_DYNASTY", "RULED", "CHINA", "The Han dynasty ruled China for substantial periods from 206 BCE to 220 CE."),
    _e("hist-009", "history", "china", "SILK_ROAD", "CONNECTED", "EAST_ASIA_AND_EURASIA", "The Silk Road network connected East Asia with regions across Central Asia and beyond."),
    _e("hist-010", "history", "india", "INDUS_VALLEY_CIVILIZATION", "DEVELOPED_IN", "SOUTH_ASIA", "The Indus Valley civilization developed in South Asia."),
    _e("hist-011", "history", "africa", "MALI_EMPIRE", "WAS_CENTERED_IN", "WEST_AFRICA", "The Mali Empire was centered in West Africa."),
    _e("hist-012", "history", "africa", "MANSA_MUSA", "RULED", "MALI_EMPIRE", "Mansa Musa ruled the Mali Empire in the fourteenth century."),
    _e("hist-013", "history", "americas", "MAYA_CIVILIZATION", "DEVELOPED_IN", "MESOAMERICA", "Maya civilization developed in Mesoamerica."),
    _e("hist-014", "history", "americas", "AZTEC_EMPIRE", "CENTERED_ON", "TENOCHTITLAN", "The Aztec Empire was centered on the city of Tenochtitlan."),
    _e("hist-015", "history", "americas", "INCA_EMPIRE", "CENTERED_IN", "ANDEAN_REGION", "The Inca Empire developed across the Andean region of South America."),
    _e("hist-016", "history", "medieval", "BYZANTINE_EMPIRE", "CONTINUED_FROM", "EASTERN_ROMAN_EMPIRE", "The Byzantine Empire is commonly understood as the continuation of the eastern Roman Empire."),
    _e("hist-017", "history", "medieval", "HOUSE_OF_WISDOM", "ASSOCIATED_WITH", "ABBASID_BAGHDAD", "The House of Wisdom is associated with scholarship in Abbasid Baghdad."),
    _e("hist-018", "history", "medieval", "UNIVERSITY_OF_BOLOGNA", "IS_AN_EARLY", "EUROPEAN_UNIVERSITY", "The University of Bologna is among the earliest universities in Europe."),
    _e("hist-019", "history", "printing", "JOHANNES_GUTENBERG", "ASSOCIATED_WITH", "EUROPEAN_MOVABLE_TYPE_PRINTING", "Johannes Gutenberg is associated with the development of movable-type printing in Europe."),
    _e("hist-020", "history", "exploration", "COLUMBIAN_EXCHANGE", "CONNECTED", "OLD_WORLD_AND_NEW_WORLD", "The Columbian Exchange transferred organisms, goods, people, and diseases between the Americas and Afro-Eurasia."),
    _e("hist-021", "history", "revolutions", "FRENCH_REVOLUTION", "BEGAN_IN", "1789", "The French Revolution began in 1789."),
    _e("hist-022", "history", "revolutions", "HAITIAN_REVOLUTION", "LED_TO", "INDEPENDENT_HAITI", "The Haitian Revolution led to the establishment of independent Haiti."),
    _e("hist-023", "history", "revolutions", "AMERICAN_DECLARATION_OF_INDEPENDENCE", "ADOPTED_IN", "1776", "The United States Declaration of Independence was adopted in 1776."),
    _e("hist-024", "history", "industrialization", "INDUSTRIAL_REVOLUTION", "BEGAN_IN", "BRITAIN", "The Industrial Revolution began in Britain before spreading to other regions."),
    _e("hist-025", "history", "modern", "UNITED_NATIONS", "FOUNDED_IN", "1945", "The United Nations was founded in 1945."),
    _e("hist-026", "history", "modern", "UNIVERSAL_DECLARATION_OF_HUMAN_RIGHTS", "ADOPTED_IN", "1948", "The Universal Declaration of Human Rights was adopted by the United Nations in 1948."),
    _e("hist-027", "history", "modern", "APOLLO_11", "LANDED_HUMANS_ON", "MOON", "Apollo 11 carried the first humans to land on the Moon in 1969."),
    _e("hist-028", "history", "modern", "BERLIN_WALL", "FELL_IN", "1989", "The Berlin Wall fell in 1989."),
    _e("hist-029", "history", "modern", "SOUTH_AFRICAN_APARTHEID", "ENDED_IN", "1994", "The apartheid system in South Africa ended with the transition to democratic elections in 1994."),
    _e("hist-030", "history", "historical-method", "PRIMARY_SOURCE", "WAS_CREATED_DURING", "STUDIED_PERIOD", "A primary source is produced during or close to the period or event being studied, though its perspective still requires evaluation."),

    # Historical people, political thinkers, and philosophers.
    _e("person-001", "biography", "philosophy", "SOCRATES", "ASSOCIATED_WITH", "ANCIENT_GREEK_PHILOSOPHY", "Socrates was an ancient Greek philosopher known chiefly through accounts written by others."),
    _e("person-002", "biography", "philosophy", "PLATO", "WAS_A_STUDENT_OF", "SOCRATES", "Plato was a student of Socrates."),
    _e("person-003", "biography", "philosophy", "ARISTOTLE", "WAS_A_STUDENT_OF", "PLATO", "Aristotle studied at Plato's Academy."),
    _e("person-004", "biography", "philosophy", "ARISTOTLE", "TUTORED", "ALEXANDER_THE_GREAT", "Aristotle is traditionally reported to have tutored Alexander the Great."),
    _e("person-005", "biography", "philosophy", "CONFUCIUS", "ASSOCIATED_WITH", "CONFUCIANISM", "Confucius is the central historical figure associated with Confucianism."),
    _e("person-006", "biography", "philosophy", "LAOZI", "TRADITIONALLY_ASSOCIATED_WITH", "DAO_DE_JING", "The Dao De Jing is traditionally attributed to Laozi, though its authorship and composition history are debated."),
    _e("person-007", "biography", "philosophy", "HYPATIA", "WORKED_IN", "ALEXANDRIA", "Hypatia was a philosopher and mathematician who worked in Alexandria."),
    _e("person-008", "biography", "philosophy", "IBN_SINA", "WROTE", "THE_CANON_OF_MEDICINE", "Ibn Sina, also known as Avicenna, wrote The Canon of Medicine."),
    _e("person-009", "biography", "philosophy", "IBN_RUSHD", "WROTE_COMMENTARIES_ON", "ARISTOTLE", "Ibn Rushd wrote influential commentaries on Aristotle."),
    _e("person-010", "biography", "philosophy", "THOMAS_AQUINAS", "WROTE", "SUMMA_THEOLOGIAE", "Thomas Aquinas wrote the Summa Theologiae."),
    _e("person-011", "biography", "political-thought", "NICCOLO_MACHIAVELLI", "WROTE", "THE_PRINCE", "Niccolo Machiavelli wrote The Prince."),
    _e("person-012", "biography", "political-thought", "THOMAS_HOBBES", "WROTE", "LEVIATHAN", "Thomas Hobbes wrote Leviathan."),
    _e("person-013", "biography", "political-thought", "JOHN_LOCKE", "WROTE", "TWO_TREATISES_OF_GOVERNMENT", "John Locke wrote Two Treatises of Government."),
    _e("person-014", "biography", "political-thought", "MARY_WOLLSTONECRAFT", "WROTE", "A_VINDICATION_OF_THE_RIGHTS_OF_WOMAN", "Mary Wollstonecraft wrote A Vindication of the Rights of Woman."),
    _e("person-015", "biography", "political-thought", "KARL_MARX", "COAUTHORED", "THE_COMMUNIST_MANIFESTO", "Karl Marx coauthored The Communist Manifesto with Friedrich Engels."),
    _e("person-016", "biography", "political-thought", "HANNAH_ARENDT", "WROTE", "THE_ORIGINS_OF_TOTALITARIANISM", "Hannah Arendt wrote The Origins of Totalitarianism."),
    _e("person-017", "biography", "political-thought", "FREDERICK_DOUGLASS", "WROTE", "NARRATIVE_OF_THE_LIFE_OF_FREDERICK_DOUGLASS", "Frederick Douglass published an influential autobiographical narrative in 1845."),
    _e("person-018", "biography", "political-thought", "NELSON_MANDELA", "BECAME_PRESIDENT_OF", "SOUTH_AFRICA", "Nelson Mandela became president of South Africa in 1994."),
    _e("person-019", "biography", "political-thought", "MAHATMA_GANDHI", "LED", "INDIAN_INDEPENDENCE_MOVEMENT", "Mahatma Gandhi was a prominent leader in the Indian independence movement."),
    _e("person-020", "biography", "political-thought", "MARTIN_LUTHER_KING_JR", "LED", "US_CIVIL_RIGHTS_MOVEMENT", "Martin Luther King Jr. was a prominent leader in the United States civil rights movement."),

    # Scientists, mathematicians, inventors, and discoveries.
    _e("science-001", "science-history", "astronomy", "ARISTARCHUS_OF_SAMOS", "PROPOSED", "HELIOCENTRIC_MODEL", "Aristarchus of Samos proposed an early heliocentric model of the cosmos."),
    _e("science-002", "science-history", "astronomy", "NICOLAUS_COPERNICUS", "PUBLISHED", "DE_REVOLUTIONIBUS", "Nicolaus Copernicus published De revolutionibus in 1543."),
    _e("science-003", "science-history", "astronomy", "GALILEO_GALILEI", "OBSERVED", "JUPITER_MOONS", "Galileo Galilei observed four large moons of Jupiter using a telescope."),
    _e("science-004", "science-history", "astronomy", "JOHANNES_KEPLER", "FORMULATED", "PLANETARY_MOTION_LAWS", "Johannes Kepler formulated laws describing planetary motion."),
    _e("science-005", "science-history", "physics", "ISAAC_NEWTON", "WROTE", "PRINCIPIA_MATHEMATICA", "Isaac Newton published Philosophiæ Naturalis Principia Mathematica in 1687."),
    _e("science-006", "science-history", "physics", "MICHAEL_FARADAY", "CONTRIBUTED_TO", "ELECTROMAGNETIC_INDUCTION", "Michael Faraday discovered electromagnetic induction."),
    _e("science-007", "science-history", "physics", "JAMES_CLERK_MAXWELL", "FORMULATED", "MAXWELLS_EQUATIONS", "James Clerk Maxwell formulated equations unifying electricity and magnetism."),
    _e("science-008", "science-history", "physics", "ALBERT_EINSTEIN", "DEVELOPED", "SPECIAL_RELATIVITY", "Albert Einstein published the special theory of relativity in 1905."),
    _e("science-009", "science-history", "physics", "ALBERT_EINSTEIN", "DEVELOPED", "GENERAL_RELATIVITY", "Albert Einstein presented the general theory of relativity in 1915."),
    _e("science-010", "science-history", "physics", "EMMY_NOETHER", "PROVED", "NOETHERS_THEOREM", "Emmy Noether proved a theorem connecting continuous symmetries with conservation laws."),
    _e("science-011", "science-history", "physics", "CHIEN_SHIUNG_WU", "LED_EXPERIMENTAL_TEST_OF", "PARITY_NONCONSERVATION", "Chien-Shiung Wu led the experiment that demonstrated parity violation in beta decay."),
    _e("science-012", "science-history", "chemistry", "ANTOINE_LAVOISIER", "CONTRIBUTED_TO", "MODERN_CHEMISTRY", "Antoine Lavoisier helped establish modern chemical nomenclature and quantitative chemistry."),
    _e("science-013", "science-history", "chemistry", "DMITRI_MENDELEEV", "CREATED", "PERIODIC_TABLE_FRAMEWORK", "Dmitri Mendeleev developed a periodic table that organized elements and predicted properties of undiscovered elements."),
    _e("science-014", "science-history", "chemistry", "MARIE_CURIE", "RESEARCHED", "RADIOACTIVITY", "Marie Curie conducted pioneering research on radioactivity."),
    _e("science-015", "science-history", "chemistry", "MARIE_CURIE", "DISCOVERED_WITH_PIERRE_CURIE", "POLONIUM_AND_RADIUM", "Marie Curie and Pierre Curie discovered polonium and radium."),
    _e("science-016", "science-history", "chemistry", "MARIE_CURIE", "RECEIVED_NOBEL_PRIZE_IN", "PHYSICS_AND_CHEMISTRY", "Marie Curie received Nobel Prizes in Physics and Chemistry."),
    _e("science-017", "science-history", "biology", "CAROLUS_LINNAEUS", "DEVELOPED", "BINOMIAL_NOMENCLATURE_SYSTEM", "Carl Linnaeus helped formalize modern binomial nomenclature."),
    _e("science-018", "science-history", "biology", "CHARLES_DARWIN", "WROTE", "ON_THE_ORIGIN_OF_SPECIES", "Charles Darwin published On the Origin of Species in 1859."),
    _e("science-019", "science-history", "biology", "ALFRED_RUSSEL_WALLACE", "INDEPENDENTLY_DEVELOPED", "NATURAL_SELECTION", "Alfred Russel Wallace independently developed a theory of evolution by natural selection."),
    _e("science-020", "science-history", "biology", "GREGOR_MENDEL", "STUDIED", "INHERITANCE_IN_PEA_PLANTS", "Gregor Mendel studied inheritance through experiments with pea plants."),
    _e("science-021", "science-history", "biology", "LOUIS_PASTEUR", "DEVELOPED", "PASTEURIZATION", "Louis Pasteur's work led to the process known as pasteurization."),
    _e("science-022", "science-history", "biology", "ROSALIND_FRANKLIN", "PRODUCED", "DNA_X_RAY_DIFFRACTION_DATA", "Rosalind Franklin produced important X-ray diffraction data that contributed to understanding DNA structure."),
    _e("science-023", "science-history", "biology", "JAMES_WATSON_AND_FRANCIS_CRICK", "PROPOSED", "DNA_DOUBLE_HELIX_MODEL", "James Watson and Francis Crick proposed the double-helix model of DNA, drawing on experimental evidence including work by Rosalind Franklin and Maurice Wilkins."),
    _e("science-024", "science-history", "biology", "BARBARA_MCCLINTOCK", "DISCOVERED", "TRANSPOSABLE_GENETIC_ELEMENTS", "Barbara McClintock discovered transposable genetic elements."),
    _e("science-025", "science-history", "mathematics", "EUCLID", "WROTE", "ELEMENTS", "Euclid wrote the mathematical treatise known as Elements."),
    _e("science-026", "science-history", "mathematics", "ARCHIMEDES", "CONTRIBUTED_TO", "GEOMETRY_AND_MECHANICS", "Archimedes made major contributions to geometry and mechanics."),
    _e("science-027", "science-history", "mathematics", "AL_KHWARIZMI", "CONTRIBUTED_TO", "ALGEBRA", "Al-Khwarizmi's work contributed to the development of algebra."),
    _e("science-028", "science-history", "mathematics", "ADA_LOVELACE", "WROTE", "NOTES_ON_ANALYTICAL_ENGINE", "Ada Lovelace wrote notes describing how the Analytical Engine could manipulate symbols and calculate Bernoulli numbers."),
    _e("science-029", "science-history", "mathematics", "ALAN_TURING", "PUBLISHED", "COMPUTING_MACHINERY_AND_INTELLIGENCE", "Alan Turing published Computing Machinery and Intelligence in 1950."),
    _e("science-030", "science-history", "computing", "GRACE_HOPPER", "CONTRIBUTED_TO", "COMPILER_DEVELOPMENT", "Grace Hopper made important contributions to compiler development and programming languages."),
    _e("science-031", "science-history", "computing", "TIM_BERNERS_LEE", "INVENTED", "WORLD_WIDE_WEB", "Tim Berners-Lee invented the World Wide Web."),
    _e("science-032", "science-history", "computing", "KATHERINE_JOHNSON", "CALCULATED", "NASA_FLIGHT_TRAJECTORIES", "Katherine Johnson performed mathematical calculations for major NASA spaceflight missions."),
    _e("science-033", "science-history", "medicine", "HIPPOCRATES", "ASSOCIATED_WITH", "ANCIENT_GREEK_MEDICINE", "Hippocrates is traditionally associated with the development of ancient Greek medicine."),
    _e("science-034", "science-history", "medicine", "IBN_AL_HAYTHAM", "WROTE", "BOOK_OF_OPTICS", "Ibn al-Haytham wrote the influential Book of Optics."),
    _e("science-035", "science-history", "medicine", "EDWARD_JENNER", "DEVELOPED", "SMALLPOX_VACCINATION_METHOD", "Edward Jenner developed an early successful method of vaccination against smallpox."),
    _e("science-036", "science-history", "medicine", "ALEXANDER_FLEMING", "DISCOVERED", "PENICILLIN", "Alexander Fleming discovered penicillin's antibacterial effect in 1928."),
    _e("science-037", "science-history", "medicine", "TU_YOUYOU", "DISCOVERED", "ARTEMISININ", "Tu Youyou led research that identified artemisinin as an effective antimalarial treatment."),
    _e("science-038", "science-history", "engineering", "JAMES_WATT", "IMPROVED", "STEAM_ENGINE", "James Watt made major improvements to the steam engine."),
    _e("science-039", "science-history", "engineering", "NIKOLA_TESLA", "CONTRIBUTED_TO", "ALTERNATING_CURRENT_SYSTEMS", "Nikola Tesla made important contributions to alternating-current electrical systems."),
    _e("science-040", "science-history", "engineering", "HEDY_LAMARR", "COINVENTED", "FREQUENCY_HOPPING_SYSTEM", "Hedy Lamarr and George Antheil patented a frequency-hopping communication system."),

    # Literature: works, authors, genres, and literary traditions.
    _e("lit-001", "literature", "epic", "HOMER", "TRADITIONALLY_ATTRIBUTED_AUTHOR_OF", "ILIAD", "The Iliad is traditionally attributed to Homer; the poem's composition history is complex."),
    _e("lit-002", "literature", "epic", "HOMER", "TRADITIONALLY_ATTRIBUTED_AUTHOR_OF", "ODYSSEY", "The Odyssey is traditionally attributed to Homer; the poem's composition history is debated."),
    _e("lit-003", "literature", "epic", "GILGAMESH", "IS_A", "ANCIENT_MESOPOTAMIAN_EPIC", "The Epic of Gilgamesh is an ancient Mesopotamian literary work."),
    _e("lit-004", "literature", "epic", "VYASA", "TRADITIONALLY_ASSOCIATED_WITH", "MAHABHARATA", "The Mahabharata is traditionally associated with the sage Vyasa."),
    _e("lit-005", "literature", "epic", "VALMIKI", "TRADITIONALLY_ATTRIBUTED_AUTHOR_OF", "RAMAYANA", "The Ramayana is traditionally attributed to Valmiki."),
    _e("lit-006", "literature", "classical", "SOPHOCLES", "WROTE", "OEDIPUS_REX", "Sophocles wrote the tragedy Oedipus Rex."),
    _e("lit-007", "literature", "classical", "VIRGIL", "WROTE", "AENEID", "Virgil wrote the Roman epic Aeneid."),
    _e("lit-008", "literature", "classical", "OVID", "WROTE", "METAMORPHOSES", "Ovid wrote the poem Metamorphoses."),
    _e("lit-009", "literature", "medieval", "DANTE_ALIGHIERI", "WROTE", "DIVINE_COMEDY", "Dante Alighieri wrote the Divine Comedy."),
    _e("lit-010", "literature", "medieval", "GEOFFREY_CHAUCER", "WROTE", "CANTERBURY_TALES", "Geoffrey Chaucer wrote The Canterbury Tales."),
    _e("lit-011", "literature", "early-modern", "WILLIAM_SHAKESPEARE", "WROTE", "HAMLET", "William Shakespeare wrote Hamlet."),
    _e("lit-012", "literature", "early-modern", "WILLIAM_SHAKESPEARE", "WROTE", "MACBETH", "William Shakespeare wrote Macbeth."),
    _e("lit-013", "literature", "early-modern", "MIGUEL_DE_CERVANTES", "WROTE", "DON_QUIXOTE", "Miguel de Cervantes wrote Don Quixote."),
    _e("lit-014", "literature", "early-modern", "JOHN_MILTON", "WROTE", "PARADISE_LOST", "John Milton wrote Paradise Lost."),
    _e("lit-015", "literature", "novel", "JANE_AUSTEN", "WROTE", "PRIDE_AND_PREJUDICE", "Jane Austen wrote Pride and Prejudice."),
    _e("lit-016", "literature", "novel", "MARY_SHELLEY", "WROTE", "FRANKENSTEIN", "Mary Shelley wrote Frankenstein."),
    _e("lit-017", "literature", "novel", "CHARLES_DICKENS", "WROTE", "GREAT_EXPECTATIONS", "Charles Dickens wrote Great Expectations."),
    _e("lit-018", "literature", "novel", "VICTOR_HUGO", "WROTE", "LES_MISERABLES", "Victor Hugo wrote Les Miserables."),
    _e("lit-019", "literature", "novel", "LEO_TOLSTOY", "WROTE", "WAR_AND_PEACE", "Leo Tolstoy wrote War and Peace."),
    _e("lit-020", "literature", "novel", "FYODOR_DOSTOEVSKY", "WROTE", "CRIME_AND_PUNISHMENT", "Fyodor Dostoevsky wrote Crime and Punishment."),
    _e("lit-021", "literature", "novel", "HERMAN_MELVILLE", "WROTE", "MOBY_DICK", "Herman Melville wrote Moby-Dick."),
    _e("lit-022", "literature", "novel", "MARK_TWAIN", "WROTE", "ADVENTURES_OF_HUCKLEBERRY_FINN", "Mark Twain wrote Adventures of Huckleberry Finn."),
    _e("lit-023", "literature", "novel", "GEORGE_ORWELL", "WROTE", "NINETEEN_EIGHTY_FOUR", "George Orwell wrote Nineteen Eighty-Four."),
    _e("lit-024", "literature", "novel", "ALDOUS_HUXLEY", "WROTE", "BRAVE_NEW_WORLD", "Aldous Huxley wrote Brave New World."),
    _e("lit-025", "literature", "novel", "CHINUA_ACHEBE", "WROTE", "THINGS_FALL_APART", "Chinua Achebe wrote Things Fall Apart."),
    _e("lit-026", "literature", "novel", "GABRIEL_GARCIA_MARQUEZ", "WROTE", "ONE_HUNDRED_YEARS_OF_SOLITUDE", "Gabriel Garcia Marquez wrote One Hundred Years of Solitude."),
    _e("lit-027", "literature", "novel", "TONI_MORRISON", "WROTE", "BELOVED", "Toni Morrison wrote Beloved."),
    _e("lit-028", "literature", "poetry", "EMILY_DICKINSON", "WROTE", "BECAUSE_I_COULD_NOT_STOP_FOR_DEATH", "Emily Dickinson wrote the poem Because I could not stop for Death."),
    _e("lit-029", "literature", "poetry", "LANGSTON_HUGHES", "WROTE", "THE_NEGRO_SPEAKS_OF_RIVERS", "Langston Hughes wrote The Negro Speaks of Rivers."),
    _e("lit-030", "literature", "poetry", "RABINDRANATH_TAGORE", "WROTE", "GITANJALI", "Rabindranath Tagore wrote Gitanjali."),
    _e("lit-031", "literature", "drama", "HENRIK_IBSEN", "WROTE", "A_DOLLS_HOUSE", "Henrik Ibsen wrote A Doll's House."),
    _e("lit-032", "literature", "drama", "ARTHUR_MILLER", "WROTE", "THE_CRUCIBLE", "Arthur Miller wrote The Crucible."),
    _e("lit-033", "literature", "fantasy", "J_R_R_TOLKIEN", "WROTE", "THE_HOBBIT", "J. R. R. Tolkien wrote The Hobbit."),
    _e("lit-034", "literature", "fantasy", "J_R_R_TOLKIEN", "WROTE", "THE_LORD_OF_THE_RINGS", "J. R. R. Tolkien wrote The Lord of the Rings."),
    _e("lit-035", "literature", "fantasy", "URSULA_K_LE_GUIN", "WROTE", "A_WIZARD_OF_EARTHSEA", "Ursula K. Le Guin wrote A Wizard of Earthsea."),
    _e("lit-036", "literature", "science-fiction", "FRANKENSTEIN", "IS_FOUNDATIONAL_WORK_OF", "EARLY_SCIENCE_FICTION", "Frankenstein is often discussed as an early foundational work of science fiction."),
    _e("lit-037", "literature", "science-fiction", "H_G_WELLS", "WROTE", "THE_TIME_MACHINE", "H. G. Wells wrote The Time Machine."),
    _e("lit-038", "literature", "science-fiction", "OCTAVIA_BUTLER", "WROTE", "KINDRED", "Octavia E. Butler wrote Kindred."),
    _e("lit-039", "literature", "literary-concepts", "METAPHOR", "IS_A", "FIGURATIVE_LANGUAGE_DEVICE", "A metaphor describes one thing in terms of another to create meaning or comparison."),
    _e("lit-040", "literature", "literary-concepts", "IRONY", "IS_A", "LITERARY_DEVICE", "Irony involves a contrast between expectation and reality, or between literal and intended meaning."),
    _e("lit-041", "literature", "literary-concepts", "NARRATOR", "PRESENTS", "NARRATIVE", "A narrator is the voice or agent that presents a narrative."),
    _e("lit-042", "literature", "literary-concepts", "THEME", "IS_A", "CENTRAL_IDEA_IN_WORK", "A theme is a central idea or recurring concern in a literary work."),
    _e("lit-043", "literature", "literary-concepts", "GENRE", "CLASSIFIES", "LITERARY_WORKS", "Genre classifies literary works by shared conventions or features."),
)


def humanities_knowledge_v1() -> tuple[HumanitiesEntry, ...]:
    return _ENTRIES


def validate_humanities_knowledge(
    entries: Iterable[HumanitiesEntry] | None = None,
) -> tuple[str, ...]:
    values = tuple(_ENTRIES if entries is None else entries)
    errors: list[str] = []
    if any(not isinstance(item, HumanitiesEntry) for item in values):
        return ("all entries must be HumanitiesEntry instances",)
    ids = [item.id for item in values]
    cbits = [item.cbit for item in values]
    if len(ids) != len(set(ids)):
        errors.append("duplicate entry IDs")
    if len(cbits) != len(set(cbits)):
        errors.append("duplicate CBit inputs")
    return tuple(errors)


def apply_humanities_knowledge(interface, *, context: str | None = None) -> HumanitiesLoadReport:
    """Import the catalog as testimony only; never establish claims or rules."""
    entries = humanities_knowledge_v1()
    errors = validate_humanities_knowledge(entries)
    if errors:
        raise ValueError("invalid humanities catalog: " + "; ".join(errors))
    if context is not None and (not isinstance(context, str) or not context.strip()):
        raise ValueError("context must be non-empty text or None")

    proposition_ids: list[str] = []
    evidence_ids: list[str] = []
    new_evidence = 0
    reused_evidence = 0
    for item in entries:
        observed = interface.observe(CBitInput(
            item.cbit.subject, item.cbit.predicate, item.cbit.object, context=context
        ))
        proposition_id = str(observed.cbit.proposition.id)
        record = interface.inspect(proposition_id)
        evidence_content = f"[{item.domain}/{item.topic}] {item.statement}"
        existing = next((
            evidence for evidence in record.evidence
            if evidence.source == HUMANITIES_SOURCE_ID
            and evidence.origin is EvidenceOrigin.TESTIMONY
            and evidence.stance is EvidenceStance.SUPPORTS
            and evidence.content == evidence_content
        ), None)
        evidence = existing or interface.add_evidence(
            observed.cbit.proposition.id,
            stance=EvidenceStance.SUPPORTS,
            source=HUMANITIES_SOURCE_ID,
            confidence=HUMANITIES_SOURCE_CONFIDENCE,
            origin=EvidenceOrigin.TESTIMONY,
            content=evidence_content,
        )
        if existing is None:
            new_evidence += 1
        else:
            reused_evidence += 1
        proposition_ids.append(proposition_id)
        evidence_ids.append(str(evidence.id))

    return HumanitiesLoadReport(
        HUMANITIES_KNOWLEDGE_ID, HUMANITIES_SOURCE_ID, len(entries),
        new_evidence, reused_evidence, tuple(proposition_ids), tuple(evidence_ids),
        tuple(sorted(Counter(item.domain for item in entries).items())),
    )
