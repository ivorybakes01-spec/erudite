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
    # Expanded world-history chronology: states, exchanges, institutions, and turning points.
    _e("hist-031", "history", "ancient-near-east", "AKKADIAN_EMPIRE", "ASSOCIATED_WITH", "SARGON_OF_AKKAD", "Sargon of Akkad founded an empire in Mesopotamia in the third millennium BCE."),
    _e("hist-032", "history", "ancient-near-east", "CODE_OF_HAMMURABI", "COMPILED_UNDER", "HAMMURABI", "The law collection known as the Code of Hammurabi was compiled under the Babylonian king Hammurabi."),
    _e("hist-033", "history", "ancient-near-east", "HITTITE_EMPIRE", "DEVELOPED_IN", "ANATOLIA", "The Hittite Empire was centered in Anatolia."),
    _e("hist-034", "history", "ancient-near-east", "PHOENICIAN_CITIES", "PROMINENT_IN", "MEDITERRANEAN_MARITIME_TRADE", "Phoenician cities were prominent in Mediterranean maritime trade."),
    _e("hist-035", "history", "ancient-near-east", "PHOENICIAN_SCRIPT", "INFLUENCED", "GREEK_ALPHABET", "The Phoenician writing system influenced the development of the Greek alphabet."),
    _e("hist-036", "history", "ancient-near-east", "ACHAEMENID_PERSIAN_EMPIRE", "FOUNDED_BY", "CYRUS_THE_GREAT", "Cyrus the Great founded the Achaemenid Persian Empire in the sixth century BCE."),
    _e("hist-037", "history", "ancient-near-east", "ROYAL_ROAD", "SUPPORTED", "ACHAEMENID_COMMUNICATIONS", "The Achaemenid Royal Road supported communication and administration across the Persian Empire."),
    _e("hist-038", "history", "ancient-near-east", "GRECO_PERSIAN_WARS", "INVOLVED", "GREEK_CITIES_AND_ACHAEMENID_EMPIRE", "The Greco-Persian Wars involved conflicts between the Achaemenid Empire and several Greek city-states."),
    _e("hist-039", "history", "ancient-egypt", "OLD_KINGDOM_OF_EGYPT", "ASSOCIATED_WITH", "PYRAMID_BUILDING", "The Old Kingdom of Egypt is associated with major pyramid-building projects."),
    _e("hist-040", "history", "ancient-egypt", "HATSHEPSUT", "RULED_DURING", "EGYPTIAN_NEW_KINGDOM", "Hatshepsut ruled as pharaoh during Egypt's Eighteenth Dynasty in the New Kingdom."),
    _e("hist-041", "history", "ancient-egypt", "AKHENATEN", "PROMOTED", "ATEN_CULT", "The pharaoh Akhenaten promoted the worship of the Aten during his reign."),
    _e("hist-042", "history", "ancient-egypt", "ROSETTA_STONE", "AIDED_DECIPHERMENT_OF", "EGYPTIAN_HIEROGLYPHS", "The Rosetta Stone was crucial to the decipherment of Egyptian hieroglyphs."),
    _e("hist-043", "history", "ancient-greece", "ATHENIAN_DEMOCRACY", "DEVELOPED_IN", "ANCIENT_ATHENS", "A form of direct citizen democracy developed in ancient Athens, with participation restricted by status and gender."),
    _e("hist-044", "history", "ancient-greece", "PELOPONNESIAN_WAR", "FOUGHT_BETWEEN", "ATHENS_AND_SPARTA", "The Peloponnesian War was fought between Athens and Sparta and their respective allies."),
    _e("hist-045", "history", "ancient-greece", "ALEXANDER_THE_GREAT", "CONQUERED", "ACHAEMENID_PERSIAN_EMPIRE", "Alexander the Great conquered the Achaemenid Persian Empire."),
    _e("hist-046", "history", "ancient-greece", "HELLENISTIC_PERIOD", "FOLLOWED", "ALEXANDERS_CONQUESTS", "The Hellenistic period followed Alexander the Great's conquests and the fragmentation of his empire."),
    _e("hist-047", "history", "ancient-rome", "PUNIC_WARS", "FOUGHT_BETWEEN", "ROME_AND_CARTHAGE", "The Punic Wars were fought between Rome and Carthage."),
    _e("hist-048", "history", "ancient-rome", "JULIUS_CAESAR", "WAS_ASSASSINATED_IN", "44_BCE", "Julius Caesar was assassinated in 44 BCE."),
    _e("hist-049", "history", "ancient-rome", "AUGUSTUS", "BECAME_FIRST_EMPEROR_OF", "ROMAN_EMPIRE", "Augustus became the first Roman emperor."),
    _e("hist-050", "history", "ancient-rome", "EDICT_OF_MILAN", "ISSUED_IN", "313_CE", "The Edict of Milan in 313 CE established a policy of religious toleration for Christians in the Roman Empire."),
    _e("hist-051", "history", "ancient-rome", "WESTERN_ROMAN_EMPIRE", "ENDED_IN", "476_CE", "The conventional date for the end of the Western Roman Empire is 476 CE."),
    _e("hist-052", "history", "south-asia", "MAURYA_EMPIRE", "FOUNDED_BY", "CHANDRAGUPTA_MAURYA", "Chandragupta Maurya founded the Maurya Empire in the Indian subcontinent."),
    _e("hist-053", "history", "south-asia", "ASHOKA", "RULED", "MAURYA_EMPIRE", "Ashoka ruled the Maurya Empire in the third century BCE."),
    _e("hist-054", "history", "south-asia", "ASHOKA", "PROMOTED", "DHAMMA", "Ashoka's inscriptions describe the promotion of dhamma as an ethical and governing ideal."),
    _e("hist-055", "history", "south-asia", "GUPTA_EMPIRE", "RULED_PARTS_OF", "INDIAN_SUBCONTINENT", "The Gupta Empire ruled substantial parts of the Indian subcontinent in the fourth to sixth centuries CE."),
    _e("hist-056", "history", "south-asia", "NALANDA", "WAS_LOCATED_IN", "BIHAR", "The ancient monastic and educational center of Nalanda was located in present-day Bihar, India."),
    _e("hist-057", "history", "south-asia", "MUGHAL_EMPIRE", "FOUNDED_BY", "BABUR", "Babur founded the Mughal Empire in the Indian subcontinent in 1526."),
    _e("hist-058", "history", "south-asia", "AKBAR", "RULED", "MUGHAL_EMPIRE", "Akbar ruled the Mughal Empire from 1556 to 1605."),
    _e("hist-059", "history", "south-asia", "INDIAN_REBELLION_OF_1857", "CHALLENGED", "BRITISH_EAST_INDIA_COMPANY_RULE", "The Indian Rebellion of 1857 challenged the rule of the British East India Company."),
    _e("hist-060", "history", "south-asia", "PARTITION_OF_BRITISH_INDIA", "OCCURRED_IN", "1947", "British India was partitioned in 1947 as India and Pakistan became independent dominions."),
    _e("hist-061", "history", "east-asia", "QIN_DYNASTY", "UNIFIED", "CHINA", "The Qin dynasty unified much of the territory of China in 221 BCE."),
    _e("hist-062", "history", "east-asia", "QIN_SHI_HUANG", "STANDARDIZED", "WRITING_AND_MEASUREMENTS_IN_QIN_EMPIRE", "Qin Shi Huang's government standardized important systems of writing, weights, and measures."),
    _e("hist-063", "history", "east-asia", "SUI_DYNASTY", "REUNIFIED", "CHINA", "The Sui dynasty reunified China in 589 CE."),
    _e("hist-064", "history", "east-asia", "TANG_DYNASTY", "RULED", "CHINA", "The Tang dynasty ruled China from 618 to 907 CE."),
    _e("hist-065", "history", "east-asia", "SONG_DYNASTY", "ASSOCIATED_WITH", "ECONOMIC_AND_TECHNOLOGICAL_GROWTH", "The Song dynasty period saw major economic, urban, and technological developments in China."),
    _e("hist-066", "history", "east-asia", "YUAN_DYNASTY", "FOUNDED_BY", "KUBLAI_KHAN", "Kublai Khan founded the Yuan dynasty in China."),
    _e("hist-067", "history", "east-asia", "MING_DYNASTY", "FOLLOWED", "YUAN_DYNASTY", "The Ming dynasty followed the Yuan dynasty in China."),
    _e("hist-068", "history", "east-asia", "QING_DYNASTY", "WAS_LAST_IMPERIAL_DYNASTY_OF", "CHINA", "The Qing dynasty was the last imperial dynasty of China."),
    _e("hist-069", "history", "east-asia", "MEIJI_RESTORATION", "BEGAN_IN", "1868", "The Meiji Restoration began in 1868 and transformed Japan's political institutions."),
    _e("hist-070", "history", "east-asia", "TOKUGAWA_SHOGUNATE", "RULED", "JAPAN", "The Tokugawa shogunate governed Japan from the early seventeenth century until 1868."),
    _e("hist-071", "history", "east-asia", "JOSEON_DYNASTY", "WAS_FOUNDED_IN", "1392", "The Joseon dynasty was founded in Korea in 1392."),
    _e("hist-072", "history", "east-asia", "HANGUL", "WAS_CREATED_UNDER_PATRONAGE_OF", "SEJONG_THE_GREAT", "The Korean alphabet Hangul was created under the patronage of King Sejong in the fifteenth century."),
    _e("hist-073", "history", "africa", "KINGDOM_OF_KUSH", "DEVELOPED_IN", "NUBIA", "The Kingdom of Kush developed in Nubia, south of ancient Egypt."),
    _e("hist-074", "history", "africa", "AKSUMITE_KINGDOM", "DEVELOPED_IN", "HORN_OF_AFRICA", "The Aksumite kingdom developed in the Horn of Africa."),
    _e("hist-075", "history", "africa", "GREAT_ZIMBABWE", "WAS_BUILT_BY", "ANCESTORS_OF_SHONA_PEOPLES", "Great Zimbabwe was built by ancestors of the Shona peoples."),
    _e("hist-076", "history", "africa", "SWAHILI_COASTAL_CITIES", "PARTICIPATED_IN", "INDIAN_OCEAN_TRADE", "Swahili coastal cities participated in extensive Indian Ocean trade networks."),
    _e("hist-077", "history", "africa", "SONGHAI_EMPIRE", "BECAME_MAJOR_POWER_AFTER", "MALI_EMPIRE_DECLINE", "The Songhai Empire became a major West African power after the decline of Mali's dominance."),
    _e("hist-078", "history", "africa", "ASKIA_MOHAMMAD_I", "RULED", "SONGHAI_EMPIRE", "Askia Mohammad I ruled the Songhai Empire from the late fifteenth century."),
    _e("hist-079", "history", "africa", "ETHIOPIAN_EMPIRE", "DEFEATED_ITALY_AT", "BATTLE_OF_ADWA", "Ethiopian forces defeated an Italian invasion at the Battle of Adwa in 1896."),
    _e("hist-080", "history", "africa", "SCRAMBLE_FOR_AFRICA", "ACCELERATED_DURING", "LATE_NINETEENTH_CENTURY", "European powers accelerated the partition and colonization of Africa during the late nineteenth century."),
    _e("hist-081", "history", "americas", "OLMEC_CIVILIZATION", "DEVELOPED_IN", "GULF_COAST_OF_MEXICO", "Olmec civilization developed along the Gulf Coast of present-day Mexico."),
    _e("hist-082", "history", "americas", "TEOTIHUACAN", "BECAME_MAJOR_CITY_IN", "CENTRAL_MEXICO", "Teotihuacan became a major urban center in central Mexico during the first millennium CE."),
    _e("hist-083", "history", "americas", "MAYA_SOCIETIES", "DEVELOPED", "WRITING_AND_CALENDAR_SYSTEMS", "Maya societies developed complex writing and calendar systems."),
    _e("hist-084", "history", "americas", "TENOCHTITLAN", "WAS_FOUNDED_IN", "FOURTEENTH_CENTURY", "Tenochtitlan was founded in the fourteenth century on an island in Lake Texcoco."),
    _e("hist-085", "history", "americas", "SPANISH_CONQUEST_OF_MEXICO", "TOPPLED", "AZTEC_EMPIRE", "The Spanish conquest of Mexico, aided by Indigenous allies and devastating epidemics, toppled the Aztec Empire."),
    _e("hist-086", "history", "americas", "TAWANTINSUYU", "WAS_THE_NAME_OF", "INCA_EMPIRE", "Tawantinsuyu was the name used for the Inca imperial state."),
    _e("hist-087", "history", "americas", "SPANISH_CONQUEST_OF_PERU", "BROUGHT_UNDER_SPANISH_CONTROL", "INCA_IMPERIAL_GOVERNMENT", "The Spanish conquest of Peru brought the Inca imperial government under Spanish control."),
    _e("hist-088", "history", "americas", "HAUDENOSAUNEE_CONFEDERACY", "IS_ALSO_KNOWN_AS", "IROQUOIS_CONFEDERACY", "The Haudenosaunee Confederacy is also known in English as the Iroquois Confederacy."),
    _e("hist-089", "history", "americas", "US_CONSTITUTION", "WAS_SIGNED_IN", "1787", "The United States Constitution was signed in 1787."),
    _e("hist-090", "history", "americas", "US_CIVIL_WAR", "WAS_FOUGHT_FROM", "1861_TO_1865", "The United States Civil War was fought from 1861 to 1865."),
    _e("hist-091", "history", "americas", "EMANCIPATION_PROCLAMATION", "ISSUED_IN", "1863", "Abraham Lincoln issued the Emancipation Proclamation in 1863."),
    _e("hist-092", "history", "americas", "MEXICAN_INDEPENDENCE", "WAS_COMPLETED_IN", "1821", "Mexico achieved independence from Spain in 1821."),
    _e("hist-093", "history", "americas", "BRAZILIAN_INDEPENDENCE", "WAS_DECLARED_IN", "1822", "Brazil declared independence from Portugal in 1822."),
    _e("hist-094", "history", "americas", "GRAN_COLOMBIA", "WAS_ESTABLISHED_IN", "1819", "The republic known as Gran Colombia was established in 1819."),
    _e("hist-095", "history", "europe", "NORMAN_CONQUEST_OF_ENGLAND", "OCCURRED_IN", "1066", "The Norman Conquest of England occurred in 1066."),
    _e("hist-096", "history", "europe", "MAGNA_CARTA", "WAS_SEALED_IN", "1215", "King John sealed Magna Carta in 1215."),
    _e("hist-097", "history", "europe", "BLACK_DEATH", "SPREAD_ACROSS_EUROPE_DURING", "FOURTEENTH_CENTURY", "The Black Death spread across Europe during the fourteenth century."),
    _e("hist-098", "history", "europe", "HUNDRED_YEARS_WAR", "WAS_FOUGHT_BETWEEN", "ENGLAND_AND_FRANCE", "The Hundred Years' War was fought between the kingdoms of England and France and their allies."),
    _e("hist-099", "history", "europe", "PROTESTANT_REFORMATION", "IS_CONVENTIONALLY_DATED_FROM", "1517", "The Protestant Reformation is conventionally dated from Martin Luther's Ninety-five Theses in 1517."),
    _e("hist-100", "history", "europe", "PEACE_OF_WESTPHALIA", "WAS_SIGNED_IN", "1648", "The Peace of Westphalia in 1648 ended major conflicts of the Thirty Years' War and reshaped central European politics."),
    _e("hist-101", "history", "europe", "GLORIOUS_REVOLUTION", "OCCURRED_IN", "1688", "The Glorious Revolution in England occurred in 1688."),
    _e("hist-102", "history", "europe", "FRENCH_NATIONAL_ASSEMBLY", "ABOLISHED_MANY_FEUDAL_PRIVILEGES_IN", "AUGUST_1789", "The French National Assembly abolished many feudal privileges in August 1789."),
    _e("hist-103", "history", "europe", "NAPOLEON_BONAPARTE", "BECAME_EMPEROR_OF_FRANCE_IN", "1804", "Napoleon Bonaparte became Emperor of the French in 1804."),
    _e("hist-104", "history", "europe", "CONGRESS_OF_VIENNA", "MET_IN", "1814_TO_1815", "The Congress of Vienna met from 1814 to 1815 to reorganize Europe after the Napoleonic Wars."),
    _e("hist-105", "history", "europe", "ITALIAN_UNIFICATION", "CULMINATED_IN_ROME_IN", "1870", "The process of Italian unification culminated in the incorporation of Rome in 1870."),
    _e("hist-106", "history", "europe", "GERMAN_EMPIRE", "WAS_PROCLAIMED_IN", "1871", "The German Empire was proclaimed in 1871 after a series of wars and political agreements."),
    _e("hist-107", "history", "global-conflict", "WORLD_WAR_I", "WAS_FOUGHT_FROM", "1914_TO_1918", "World War I was fought from 1914 to 1918."),
    _e("hist-108", "history", "global-conflict", "TREATY_OF_VERSAILLES", "WAS_SIGNED_IN", "1919", "The Treaty of Versailles was signed in 1919 after World War I."),
    _e("hist-109", "history", "global-conflict", "RUSSIAN_REVOLUTION", "OCCURRED_IN", "1917", "The Russian Revolution of 1917 ended the rule of the Russian monarchy and brought the Bolsheviks to power later that year."),
    _e("hist-110", "history", "global-conflict", "LEAGUE_OF_NATIONS", "BEGAN_WORK_IN", "1920", "The League of Nations began its work in 1920."),
    _e("hist-111", "history", "global-conflict", "WORLD_WAR_II", "WAS_FOUGHT_FROM", "1939_TO_1945", "World War II was fought from 1939 to 1945."),
    _e("hist-112", "history", "global-conflict", "HOLOCAUST", "WAS_PERPETRATED_BY", "NAZI_GERMANY_AND_COLLABORATORS", "Nazi Germany and its collaborators perpetrated the Holocaust, the genocide of Europe's Jews, while also persecuting and murdering many other groups."),
    _e("hist-113", "history", "global-conflict", "UNITED_NATIONS_CHARTER", "ENTERED_INTO_FORCE_IN", "1945", "The United Nations Charter entered into force in 1945."),
    _e("hist-114", "history", "decolonization", "INDONESIAN_INDEPENDENCE", "WAS_RECOGNIZED_BY_NETHERLANDS_IN", "1949", "The Netherlands formally transferred sovereignty to the United States of Indonesia in 1949."),
    _e("hist-115", "history", "decolonization", "GHANA", "BECAME_INDEPENDENT_IN", "1957", "Ghana became independent from British colonial rule in 1957."),
    _e("hist-116", "history", "decolonization", "ALGERIAN_WAR_OF_INDEPENDENCE", "ENDED_WITH", "ALGERIAN_INDEPENDENCE_IN_1962", "The Algerian War of Independence ended with Algeria's independence in 1962."),
    _e("hist-117", "history", "decolonization", "CONGO_CRISIS", "BEGAN_IN", "1960", "The Congo Crisis began shortly after the Republic of the Congo became independent in 1960."),
    _e("hist-118", "history", "cold-war", "NATO", "WAS_FOUNDED_IN", "1949", "The North Atlantic Treaty Organization was founded in 1949."),
    _e("hist-119", "history", "cold-war", "WARSAW_PACT", "WAS_ESTABLISHED_IN", "1955", "The Warsaw Pact was established in 1955."),
    _e("hist-120", "history", "cold-war", "CUBAN_MISSILE_CRISIS", "OCCURRED_IN", "1962", "The Cuban Missile Crisis occurred in October 1962."),
    _e("hist-121", "history", "cold-war", "APOLLO_11", "LANDED_ON_MOON_IN", "1969", "Apollo 11 landed the first humans on the Moon in July 1969."),
    _e("hist-122", "history", "cold-war", "SOVIET_UNION", "DISSOLVED_IN", "1991", "The Soviet Union dissolved in 1991."),
    _e("hist-123", "history", "modern", "EUROPEAN_UNION", "WAS_ESTABLISHED_BY_MAASTRICHT_TREATY_IN", "1993", "The European Union was formally established when the Maastricht Treaty entered into force in 1993."),
    _e("hist-124", "history", "modern", "GENOCIDE_AGAINST_THE_TUTSI_IN_RWANDA", "OCCURRED_IN", "1994", "The 1994 genocide against the Tutsi took place in Rwanda."),
    _e("hist-125", "history", "modern", "SOUTH_AFRICAN_CONSTITUTION", "WAS_ADOPTED_IN", "1996", "South Africa's post-apartheid Constitution was adopted in 1996."),
    _e("hist-126", "history", "modern", "GOOD_FRIDAY_AGREEMENT", "WAS_SIGNED_IN", "1998", "The Good Friday Agreement was signed in 1998 as a major step in the Northern Ireland peace process."),
    _e("hist-127", "history", "modern", "APARTHEID", "WAS_A_SYSTEM_OF", "RACIAL_SEGREGATION_AND_WHITE_MINORITY_RULE", "Apartheid was a system of institutionalized racial segregation and white minority rule in South Africa."),
    _e("hist-128", "history", "historical-method", "HISTORICAL_CAUSATION", "CAN_INVOLVE", "MULTIPLE_INTERACTING_FACTORS", "Historical events commonly have multiple interacting causes rather than one isolated cause."),
    _e("hist-129", "history", "historical-method", "HISTORICAL_INTERPRETATION", "DEPENDS_ON", "EVIDENCE_AND_CONTEXT", "Historical interpretations depend on evidence, context, and the questions historians ask."),
    _e("hist-130", "history", "historical-method", "ORAL_HISTORY", "PRESERVES", "RECORDED_PERSONAL_TESTIMONY", "Oral history preserves recorded testimony and requires attention to memory, perspective, and context."),

    # Prehistory, early states, and ancient societies beyond the first release.
    _e("hist-131", "history", "prehistory", "NEOLITHIC_REVOLUTION", "TRANSFORMED", "HUMAN_SETTLEMENT_AND_FOOD_PRODUCTION", "The Neolithic transition involved the development of agriculture and more settled communities in several regions at different times."),
    _e("hist-132", "history", "prehistory", "GOBEKLI_TEPE", "IS_A", "PREPOTTERY_NEOLITHIC_ARCHAEOLOGICAL_SITE", "Gobekli Tepe in present-day Turkey contains monumental structures built by hunter-gatherer communities during the Pre-Pottery Neolithic."),
    _e("hist-133", "history", "prehistory", "JERICHO", "CONTAINS", "EARLY_SETTLEMENT_LAYERS", "Archaeological layers at Jericho preserve evidence of very early settlement and construction."),
    _e("hist-134", "history", "ancient-near-east", "EBLA", "WAS_A", "BRONZE_AGE_SYRIAN_KINGDOM", "Ebla was an important Bronze Age city-state in what is now Syria."),
    _e("hist-135", "history", "ancient-near-east", "UGARIT", "PRODUCED", "EARLY_ALPHABETIC_WRITING_EVIDENCE", "Texts from Ugarit preserve an important early alphabetic cuneiform writing system."),
    _e("hist-136", "history", "ancient-near-east", "ASSYRIAN_EMPIRE", "EXPANDED_ACROSS", "ANCIENT_NEAR_EAST", "The Neo-Assyrian Empire expanded across large parts of the ancient Near East during the first millennium BCE."),
    _e("hist-137", "history", "ancient-near-east", "NEBUCHADNEZZAR_II", "RULED", "NEO_BABYLONIAN_EMPIRE", "Nebuchadnezzar II ruled the Neo-Babylonian Empire in the sixth century BCE."),
    _e("hist-138", "history", "ancient-near-east", "CYRUS_CYLINDER", "IS_AN", "ACHAEMENID_ROYAL_INSCRIPTION", "The Cyrus Cylinder is an Achaemenid royal inscription whose modern interpretation as a human-rights charter is debated."),
    _e("hist-139", "history", "ancient-mediterranean", "MINOAN_CIVILIZATION", "FLOURISHED_ON", "CRETE", "Minoan civilization flourished on Crete during the Bronze Age."),
    _e("hist-140", "history", "ancient-mediterranean", "MYCENAEAN_CIVILIZATION", "USED", "LINEAR_B", "Mycenaean palace administrations used Linear B, an early written form of Greek."),
    _e("hist-141", "history", "ancient-mediterranean", "PHOENICIAN_COLONIZATION", "ESTABLISHED", "MEDITERRANEAN_SETTLEMENT_NETWORKS", "Phoenician communities established settlements and trading networks around the Mediterranean."),
    _e("hist-142", "history", "ancient-greece", "SOLON", "INTRODUCED", "ATHENIAN_POLITICAL_AND_LEGAL_REFORMS", "Solon introduced significant political and legal reforms in Athens in the early sixth century BCE."),
    _e("hist-143", "history", "ancient-greece", "PEISISTRATUS", "RULED", "ATHENS_AS_TYRANT", "Peisistratus ruled Athens as a tyrant during parts of the sixth century BCE."),
    _e("hist-144", "history", "ancient-greece", "CLEISTHENES", "ASSOCIATED_WITH", "ATHENIAN_DEMOCRATIC_REFORMS", "Cleisthenes is associated with reforms that helped establish Athenian democracy around 508/507 BCE."),
    _e("hist-145", "history", "ancient-greece", "BATTLE_OF_MARATHON", "WAS_FOUGHT_IN", "490_BCE", "The Battle of Marathon was fought in 490 BCE during the Greco-Persian Wars."),
    _e("hist-146", "history", "ancient-greece", "PELOPONNESIAN_WAR", "ENDED_WITH", "ATHENIAN_DEFEAT_IN_404_BCE", "The Peloponnesian War ended with Athens' defeat in 404 BCE."),
    _e("hist-147", "history", "ancient-greece", "MACEDONIAN_KINGDOM", "ROSE_TO_DOMINANCE_UNDER", "PHILIP_II", "The Macedonian kingdom rose to dominance in Greece under Philip II."),
    _e("hist-148", "history", "ancient-rome", "TWELVE_TABLES", "WERE_A", "EARLY_ROMAN_LAW_CODE", "The Twelve Tables were an early written codification of Roman law."),
    _e("hist-149", "history", "ancient-rome", "PUNIC_WAR_SECOND", "INCLUDED", "HANNIBALS_ITALIAN_CAMPAIGN", "The Second Punic War included Hannibal's campaign in Italy."),
    _e("hist-150", "history", "ancient-rome", "SPARTACUS", "LED", "MAJOR_SLAVE_REVOLT_AGAINST_ROME", "Spartacus led a major revolt of enslaved people against the Roman Republic in the first century BCE."),
    _e("hist-151", "history", "ancient-rome", "ROMAN_CITIZENSHIP", "WAS_EXTENDED_TO_MOST_FREE_IMPERIAL_INHABITANTS_BY", "CONSTITUTIO_ANTONINIANA_212_CE", "The Constitutio Antoniniana of 212 CE extended Roman citizenship to most free inhabitants of the empire."),
    _e("hist-152", "history", "ancient-rome", "DIOCLETIAN", "INTRODUCED", "TETRARCHIC_GOVERNMENT", "Diocletian introduced a tetrarchic system of imperial government to manage the Roman Empire."),
    _e("hist-153", "history", "ancient-rome", "CONSTANTINOPLE", "WAS_DEDICATED_AS_IMPERIAL_CAPITAL_IN", "330_CE", "Constantinople was dedicated as an imperial capital by Constantine in 330 CE."),
    _e("hist-154", "history", "ancient-rome", "THEODOSIUS_I", "MADE_NICENE_CHRISTIANITY_FAVORED_IMPERIAL_RELIGION_IN", "380_CE", "An edict issued under Theodosius I in 380 CE gave Nicene Christianity favored status as the imperial religion."),
    _e("hist-155", "history", "ancient-rome", "JUSTINIAN_CODE", "WAS_COMPILED_UNDER", "JUSTINIAN_I", "The Corpus Juris Civilis, often called the Justinian Code, was compiled under Emperor Justinian I."),
    _e("hist-156", "history", "ancient-africa", "CARTHAGE", "BECAME_A", "MAJOR_WESTERN_MEDITERRANEAN_POWER", "Carthage became a major political and commercial power in the western Mediterranean."),
    _e("hist-157", "history", "ancient-africa", "MEROE", "WAS_A_CENTRE_OF", "KINGDOM_OF_KUSH", "Meroe was an important political and cultural center of the Kingdom of Kush."),
    _e("hist-158", "history", "ancient-africa", "AXUM", "ISSUED", "OWN_COINAGE", "The Aksumite kingdom issued its own coinage and participated in Red Sea trade."),
    _e("hist-159", "history", "ancient-south-asia", "VEDIC_TRADITIONS", "FORMED_PART_OF", "EARLY_SOUTH_ASIAN_RELIGIOUS_HISTORY", "Vedic traditions were influential in the development of religious and philosophical traditions in South Asia."),
    _e("hist-160", "history", "ancient-south-asia", "BUDDHISM", "EMERGED_IN", "NORTHERN_INDIAN_SUBCONTINENT", "Buddhism emerged in the northern Indian subcontinent during the middle of the first millennium BCE."),
    _e("hist-161", "history", "ancient-south-asia", "JAINISM", "DEVELOPED_IN", "ANCIENT_INDIA", "Jainism developed in ancient India and is associated with a lineage of teachers including Mahavira."),
    _e("hist-162", "history", "ancient-south-asia", "KALINGA_WAR", "WAS_FOUGHT_BY", "ASHOKA_AND_KALINGA", "Ashoka's conquest of Kalinga was followed, according to his inscriptions, by a stated turn toward dhamma."),
    _e("hist-163", "history", "ancient-east-asia", "CONFUCIAN_CLASSICS", "BECAME_CENTRAL_TO", "CHINESE_EDUCATIONAL_TRADITIONS", "The Confucian classics became central to many later Chinese educational and examination traditions."),
    _e("hist-164", "history", "ancient-east-asia", "WARRING_STATES_PERIOD", "PRECEDED", "QIN_UNIFICATION_OF_CHINA", "The Warring States period preceded the Qin unification of China."),
    _e("hist-165", "history", "ancient-east-asia", "HAN_EMPIRE", "EXPANDED_CONTACT_WITH", "CENTRAL_ASIA", "The Han Empire expanded diplomatic, military, and commercial contacts with Central Asia."),
    _e("hist-166", "history", "ancient-east-asia", "PAPERMAKING", "WAS_RECORDED_IN_HAN_CHINA_DURING", "EASTERN_HAN_PERIOD", "Papermaking is documented in Han China, with later accounts associating an improvement with Cai Lun."),
    _e("hist-167", "history", "ancient-americas", "CARAL_SUPE", "IS_AN", "ANCIENT_ANDEAN_CIVILIZATION", "Caral-Supe in present-day Peru is among the earliest known urban civilizations in the Americas."),
    _e("hist-168", "history", "ancient-americas", "MOCHE_CULTURE", "FLOURISHED_IN", "NORTHERN_PERU", "Moche societies flourished along the northern coast of present-day Peru."),
    _e("hist-169", "history", "ancient-americas", "ZAPOTEC_CIVILIZATION", "DEVELOPED_AT", "MONTE_ALBAN", "Monte Alban was a major center of Zapotec civilization in Oaxaca."),
    _e("hist-170", "history", "ancient-americas", "CLASSIC_MAYA_PERIOD", "SAW_GROWTH_OF", "MAYA_CITY_STATES", "The Classic Maya period saw the development and competition of numerous Maya city-states."),
    _e("hist-171", "history", "medieval-europe", "CAROLINGIAN_EMPIRE", "WAS_RULED_BY", "CHARLEMAGNE", "Charlemagne ruled the Carolingian Empire and was crowned emperor in 800 CE."),
    _e("hist-172", "history", "medieval-europe", "TREATY_OF_VERDUN", "DIVIDED", "CAROLINGIAN_EMPIRE", "The Treaty of Verdun in 843 divided the Carolingian Empire among grandsons of Charlemagne."),
    _e("hist-173", "history", "medieval-europe", "DOMESDAY_BOOK", "WAS_COMMISSIONED_BY", "WILLIAM_I_OF_ENGLAND", "William I commissioned the Domesday survey, completed in 1086."),
    _e("hist-174", "history", "medieval-europe", "HANSEATIC_LEAGUE", "CONNECTED", "NORTH_EUROPEAN_TRADING_CITIES", "The Hanseatic League connected trading cities around the Baltic and North Seas."),
    _e("hist-175", "history", "medieval-europe", "MONGOL_INVASIONS_OF_EUROPE", "REACHED", "CENTRAL_AND_EASTERN_EUROPE", "Mongol armies invaded parts of central and eastern Europe in the thirteenth century."),
    _e("hist-176", "history", "medieval-europe", "MAGNA_CARTA", "WAS_REISSUED_IN", "1216_AND_LATER_YEARS", "Magna Carta was reissued in revised forms after 1215 and became influential in later constitutional history."),
    _e("hist-177", "history", "medieval-europe", "AVIGNON_PAPACY", "LASTED_FROM", "1309_TO_1377", "The Avignon Papacy refers to the period when the papal court resided in Avignon from 1309 to 1377."),
    _e("hist-178", "history", "medieval-europe", "OTTOMAN_CONQUEST_OF_CONSTANTINOPLE", "OCCURRED_IN", "1453", "Ottoman forces under Mehmed II captured Constantinople in 1453."),
    _e("hist-179", "history", "medieval-africa", "GHANA_EMPIRE", "WAS_A", "WEST_AFRICAN_SAHELIAN_STATE", "The Ghana Empire was an influential medieval state in the western Sahel, distinct from the modern nation of Ghana."),
    _e("hist-180", "history", "medieval-africa", "TIMBUKTU", "BECAME_A_CENTRE_OF", "TRANS_SAHARAN_TRADE_AND_LEARNING", "Timbuktu became an important center of trans-Saharan commerce and Islamic scholarship."),
    _e("hist-181", "history", "medieval-africa", "KILWA_SULTANATE", "PARTICIPATED_IN", "INDIAN_OCEAN_COMMERCE", "The Kilwa Sultanate participated in Indian Ocean trade along the East African coast."),
    _e("hist-182", "history", "medieval-africa", "ETHIOPIAN_ROCK_HEWN_CHURCHES_OF_LALIBELA", "WERE_CARVED_DURING", "MEDIEVAL_PERIOD", "The rock-hewn churches of Lalibela in Ethiopia were constructed during the medieval period."),
    _e("hist-183", "history", "medieval-west-asia", "ABBASID_CALIPHATE", "MOVED_ITS_CAPITAL_TO", "BAGHDAD", "The Abbasid Caliphate established Baghdad as its capital in the eighth century."),
    _e("hist-184", "history", "medieval-west-asia", "HOUSE_OF_WISDOM", "WAS_ASSOCIATED_WITH", "TRANSLATION_AND_SCHOLARSHIP_IN_BAGHDAD", "Baghdad's scholarly institutions and translation activity helped transmit and develop works across languages and disciplines."),
    _e("hist-185", "history", "medieval-west-asia", "SELJUK_TURKS", "ESTABLISHED_POWER_IN", "IRAN_AND_ANATOLIA", "Seljuk Turkic dynasties established major centers of power in Iran and Anatolia."),
    _e("hist-186", "history", "medieval-west-asia", "MONGOL_SACK_OF_BAGHDAD", "OCCURRED_IN", "1258", "Mongol forces captured Baghdad in 1258, ending the Abbasid caliphate's political rule there."),
    _e("hist-187", "history", "medieval-south-asia", "DELHI_SULTANATE", "RULED_PARTS_OF", "NORTHERN_INDIA", "The Delhi Sultanate ruled parts of northern India from the thirteenth to the sixteenth century."),
    _e("hist-188", "history", "medieval-south-asia", "VIJAYANAGARA_EMPIRE", "WAS_FOUNDED_IN", "1336", "The Vijayanagara Empire was founded in southern India in 1336."),
    _e("hist-189", "history", "medieval-east-asia", "HEIAN_PERIOD", "WAS_A_PERIOD_IN", "JAPANESE_HISTORY", "The Heian period in Japan lasted from 794 to 1185 and is associated with distinctive court culture and literature."),
    _e("hist-190", "history", "medieval-east-asia", "MONGOL_YUAN_RULE", "CONNECTED_CHINA_WITH", "EURASIAN_MONGOL_EMPIRE_NETWORKS", "Yuan rule connected China to wider political and commercial networks of the Mongol Empire."),
    _e("hist-191", "history", "medieval-east-asia", "GORYEO_DYNASTY", "RULED", "KOREA", "The Goryeo dynasty ruled Korea from 918 to 1392."),
    _e("hist-192", "history", "medieval-east-asia", "JAPANESE_KAMAKURA_SHOGUNATE", "WAS_ESTABLISHED_IN", "1192", "The Kamakura shogunate is conventionally dated from 1192, though warrior government developed earlier."),
    _e("hist-193", "history", "early-modern", "GUTENBERG_PRINTING", "HELPED_EXPAND", "EUROPEAN_PRINT_CULTURE", "Movable-type printing helped expand the production and circulation of texts in Europe."),
    _e("hist-194", "history", "early-modern", "PROTESTANT_REFORMATION", "CONTRIBUTED_TO", "WESTERN_CHRISTIAN_CONFESSIONAL_DIVISION", "The Protestant Reformation contributed to lasting divisions among Western Christian churches."),
    _e("hist-195", "history", "early-modern", "COUNCIL_OF_TRENT", "MET_FROM", "1545_TO_1563", "The Council of Trent met between 1545 and 1563 and shaped Catholic reform."),
    _e("hist-196", "history", "early-modern", "SPANISH_ARMADA", "WAS_DEFEATED_IN_CAMPAIGN_OF", "1588", "The Spanish Armada campaign against England in 1588 ended in failure for the Spanish fleet."),
    _e("hist-197", "history", "early-modern", "TOKUGAWA_BAKUFU", "BEGAN_AFTER", "SEKIGAHARA_CAMPAIGN_AND_TOKUGAWA_VICTORY", "Tokugawa rule followed Tokugawa Ieyasu's victory at Sekigahara in 1600 and the establishment of the shogunate in 1603."),
    _e("hist-198", "history", "early-modern", "DUTCH_EAST_INDIA_COMPANY", "WAS_CHARTERED_IN", "1602", "The Dutch East India Company was chartered in 1602 and became a major instrument of Dutch overseas commerce and empire."),
    _e("hist-199", "history", "early-modern", "ATLANTIC_SLAVE_TRADE", "FORCIBLY_TRANSPORTED", "MILLIONS_OF_ENSLAVED_AFRICANS", "The Atlantic slave trade forcibly transported millions of enslaved Africans to the Americas over several centuries."),
    _e("hist-200", "history", "early-modern", "TRANSATLANTIC_SLAVERY", "SHAPED", "ATLANTIC_WORLD_ECONOMIES_AND_SOCIETIES", "Enslaved labor and the institutions of slavery profoundly shaped economies and societies around the Atlantic."),
    _e("hist-201", "history", "early-modern", "QING_CONQUEST_OF_MING_CHINA", "ESTABLISHED", "QING_RULE_OVER_CHINA", "The Qing conquest replaced Ming rule and established a new imperial dynasty in China during the seventeenth century."),
    _e("hist-202", "history", "early-modern", "MUGHAL_EMPIRE", "COMMISSIONED", "TAJ_MAHAL", "Mughal emperor Shah Jahan commissioned the Taj Mahal as a mausoleum for Mumtaz Mahal."),
    _e("hist-203", "history", "early-modern", "AKBAR", "ESTABLISHED", "IMPERIAL_ADMINISTRATIVE_AND_CULTURAL_POLICIES", "Akbar expanded Mughal administration and pursued policies that included accommodation among some religious communities."),
    _e("hist-204", "history", "early-modern", "MARATHA_CONFEDERACY", "BECAME_A_MAJOR_POWER_IN", "INDIAN_SUBCONTINENT", "The Maratha polity became a major power in the Indian subcontinent during the seventeenth and eighteenth centuries."),
    _e("hist-205", "history", "early-modern", "PETER_THE_GREAT", "RULED", "RUSSIAN_EMPIRE", "Peter the Great ruled Russia from 1682 to 1725 and pursued major military and administrative reforms."),
    _e("hist-206", "history", "early-modern", "RUSSIAN_EMPIRE", "WAS_PROCLAIMED_IN", "1721", "Peter I proclaimed the Russian Empire in 1721."),
    _e("hist-207", "history", "early-modern", "SEVEN_YEARS_WAR", "WAS_FOUGHT_FROM", "1756_TO_1763", "The Seven Years' War was fought from 1756 to 1763 across several continents."),
    _e("hist-208", "history", "revolutions", "AMERICAN_REVOLUTIONARY_WAR", "WAS_FOUGHT_FROM", "1775_TO_1783", "The American Revolutionary War was fought from 1775 to 1783."),
    _e("hist-209", "history", "revolutions", "HAITIAN_REVOLUTION", "BEGAN_IN", "1791", "The Haitian Revolution began in 1791 in the French colony of Saint-Domingue."),
    _e("hist-210", "history", "revolutions", "HAITIAN_INDEPENDENCE", "WAS_DECLARED_IN", "1804", "Haiti declared independence in 1804 after the Haitian Revolution."),
    _e("hist-211", "history", "revolutions", "LATIN_AMERICAN_INDEPENDENCE_MOVEMENTS", "TRANSFORMED", "SPANISH_AND_PORTUGUESE_AMERICAN_EMPIRES", "Independence movements during the early nineteenth century transformed Spanish and Portuguese imperial rule in the Americas."),
    _e("hist-212", "history", "revolutions", "SIMON_BOLIVAR", "LED_INDEPENDENCE_CAMPAIGNS_IN", "NORTHERN_SOUTH_AMERICA", "Simón Bolívar led independence campaigns in northern South America."),
    _e("hist-213", "history", "revolutions", "BRAZILIAN_EMPIRE", "WAS_ESTABLISHED_IN", "1822", "Brazil became independent from Portugal in 1822 and initially formed an empire."),
    _e("hist-214", "history", "revolutions", "GREEK_WAR_OF_INDEPENDENCE", "LED_TO", "INDEPENDENT_GREEK_STATE", "The Greek War of Independence led to the establishment of an independent Greek state in the nineteenth century."),
    _e("hist-215", "history", "industrialization", "INDUSTRIALIZATION", "INCREASED", "FACTORY_PRODUCTION_AND_URBANIZATION", "Industrialization expanded factory production and accelerated urbanization in many regions."),
    _e("hist-216", "history", "industrialization", "RAILWAYS", "TRANSFORMED", "NINETEENTH_CENTURY_TRANSPORT", "Railway networks transformed transport, trade, migration, and military logistics during the nineteenth century."),
    _e("hist-217", "history", "industrialization", "MEIJI_GOVERNMENT", "PROMOTED", "JAPANESE_INDUSTRIAL_AND_INSTITUTIONAL_CHANGE", "The Meiji government promoted industrialization and major institutional changes in Japan."),
    _e("hist-218", "history", "modern", "FIRST_INTERNATIONAL", "WAS_FOUNDED_IN", "1864", "The International Workingmen's Association, later called the First International, was founded in 1864."),
    _e("hist-219", "history", "modern", "PARIS_COMMUNE", "GOVERNED_PARIS_DURING", "1871", "The Paris Commune governed Paris for a brief period in 1871."),
    _e("hist-220", "history", "modern", "BERLIN_CONFERENCE", "MET_FROM", "1884_TO_1885", "The Berlin Conference of 1884 to 1885 formalized rules among European powers for claims in Africa without African representation."),
    _e("hist-221", "history", "modern", "BOXER_UPRISING", "OCCURRED_IN", "CHINA_1899_TO_1901", "The Boxer Uprising occurred in China from 1899 to 1901 amid opposition to foreign influence and missionary activity."),
    _e("hist-222", "history", "modern", "RUSSO_JAPANESE_WAR", "WAS_FOUGHT_FROM", "1904_TO_1905", "The Russo-Japanese War was fought from 1904 to 1905."),
    _e("hist-223", "history", "modern", "MEXICAN_REVOLUTION", "BEGAN_IN", "1910", "The Mexican Revolution began in 1910 and involved multiple factions and changing political coalitions."),
    _e("hist-224", "history", "modern", "SENUSSI_AND_OTHER_LIBYAN_RESISTANCE", "OPPOSED", "ITALIAN_COLONIAL_RULE", "Libyan resistance movements opposed Italian colonial rule during the early twentieth century."),
    _e("hist-225", "history", "modern", "INDIAN_NATIONAL_CONGRESS", "WAS_FOUNDED_IN", "1885", "The Indian National Congress was founded in 1885 and became a major organization in the independence movement."),
    _e("hist-226", "history", "modern", "WOMENS_SUFFRAGE_MOVEMENTS", "CAMPAIGNED_FOR", "WOMENS_RIGHT_TO_VOTE", "Women's suffrage movements campaigned for voting rights through varied strategies in many countries."),
    _e("hist-227", "history", "modern", "CHINESE_XINHAI_REVOLUTION", "ENDED", "QING_DYNASTY_RULE_IN_1912", "The Xinhai Revolution led to the end of Qing imperial rule and the establishment of the Republic of China in 1912."),
    _e("hist-228", "history", "modern", "LEAGUE_OF_NATIONS_MANDATE_SYSTEM", "PLACED_FORMER_OTTOMAN_AND_GERMAN_TERRITORIES_UNDER", "MANDATED_ADMINISTRATIONS", "The League of Nations mandate system placed former Ottoman and German territories under administrations assigned to other powers."),
    _e("hist-229", "history", "modern", "GREAT_DEPRESSION", "BEGAN_WITH", "GLOBAL_ECONOMIC_CRISIS_AFTER_1929", "The Great Depression began around 1929 and became a prolonged international economic crisis."),
    _e("hist-230", "history", "historical-method", "HISTORICAL_PERIODIZATION", "IS_A", "ANALYTICAL_TOOL_WITH_CONVENTIONAL_BOUNDARIES", "Historical periods are analytical tools; their boundaries are conventional and can obscure gradual change and regional differences."),


    # Cross-links: people, institutions, events, ideas, and consequences.
    _e("hist-231", "history", "historical-relationships", "CUNEIFORM", "WAS_USED_BY", "ANCIENT_MESOPOTAMIAN_CITY_STATES", "Cuneiform was used by the administrative and scholarly institutions of Mesopotamian city-states."),
    _e("hist-232", "history", "historical-relationships", "ANCIENT_EGYPT", "DEPENDED_ON_AGRICULTURE_SUPPORTED_BY", "NILE_RIVER_FLOODPLAIN", "Agriculture in ancient Egypt depended heavily on the Nile floodplain and its seasonal waters."),
    _e("hist-233", "history", "historical-relationships", "HIEROGLYPHIC_WRITING", "WAS_DECIPHERED_WITH_HELP_FROM", "ROSETTA_STONE", "The Rosetta Stone was central to the modern decipherment of Egyptian hieroglyphic writing."),
    _e("hist-234", "history", "historical-relationships", "HATSHEPSUT", "RULED", "ANCIENT_EGYPT", "Hatshepsut ruled as pharaoh during Egypt's Eighteenth Dynasty."),
    _e("hist-235", "history", "historical-relationships", "AKHENATEN", "PROMOTED_WORSHIP_OF", "ATEN", "Akhenaten promoted the Aten cult and major religious changes during his reign."),
    _e("hist-236", "history", "historical-relationships", "PHOENICIAN_SETTLEMENTS", "INCLUDED", "CARTHAGE", "Carthage began as a Phoenician settlement and later became an independent major power."),
    _e("hist-237", "history", "historical-relationships", "ACHAEMENID_EMPIRE", "WAS_FOUNDED_BY", "CYRUS_THE_GREAT", "Cyrus the Great founded the Achaemenid Persian Empire."),
    _e("hist-238", "history", "historical-relationships", "GRECO_PERSIAN_WARS", "INCLUDED", "BATTLE_OF_MARATHON", "The Battle of Marathon was one engagement in the Greco-Persian Wars."),
    _e("hist-239", "history", "historical-relationships", "ATHENIAN_DEMOCRACY", "WAS_SHAPED_BY_REFORMS_OF", "CLEISTHENES", "The institutional foundations of Athenian democracy were shaped by reforms associated with Cleisthenes."),
    _e("hist-240", "history", "historical-relationships", "SOLON", "PRECEDED_REFORMS_OF", "CLEISTHENES", "Solon's earlier reforms formed part of the longer development of Athenian political institutions."),
    _e("hist-241", "history", "historical-relationships", "PELOPONNESIAN_WAR", "WAS_FOUGHT_BETWEEN", "ATHENS_AND_SPARTA", "The Peloponnesian War was fought between Athens and Sparta and their respective allies."),
    _e("hist-242", "history", "historical-relationships", "PHILIP_II", "WAS_FATHER_OF", "ALEXANDER_THE_GREAT", "Philip II of Macedon was the father of Alexander the Great."),
    _e("hist-243", "history", "historical-relationships", "ALEXANDER_THE_GREAT", "CONQUERED", "ACHAEMENID_EMPIRE", "Alexander the Great conquered the Achaemenid Persian Empire."),
    _e("hist-244", "history", "historical-relationships", "HELLENISTIC_PERIOD", "FOLLOWED_CONQUESTS_OF", "ALEXANDER_THE_GREAT", "The Hellenistic period followed Alexander's conquests and the formation of successor kingdoms."),
    _e("hist-245", "history", "historical-relationships", "ROMAN_REPUBLIC", "FOUGHT", "PUNIC_WARS", "The Roman Republic fought the Punic Wars against Carthage."),
    _e("hist-246", "history", "historical-relationships", "HANNIBAL", "COMMANDED_CARTHAGINIAN_FORCES_IN", "SECOND_PUNIC_WAR", "Hannibal commanded Carthaginian forces during the Second Punic War."),
    _e("hist-247", "history", "historical-relationships", "JULIUS_CAESAR", "CROSSED_THE_RUBICON_IN", "49_BCE", "Caesar crossed the Rubicon in 49 BCE, precipitating civil war in the Roman Republic."),
    _e("hist-248", "history", "historical-relationships", "AUGUSTUS", "ESTABLISHED", "PRINCIPATE", "Augustus established the principate, the political system of the early Roman Empire."),
    _e("hist-249", "history", "historical-relationships", "CONSTANTINE", "FOUNDED", "CONSTANTINOPLE", "Constantine refounded Byzantium as Constantinople, which was dedicated in 330 CE."),
    _e("hist-250", "history", "historical-relationships", "JUSTINIAN_I", "COMMISSIONED", "JUSTINIAN_CODE", "Justinian I commissioned the legal compilation known as the Corpus Juris Civilis."),
    _e("hist-251", "history", "historical-relationships", "ASHOKA", "WAS_A_RULER_OF", "MAURYA_EMPIRE", "Ashoka was an emperor of the Maurya Empire."),
    _e("hist-252", "history", "historical-relationships", "ASHOKA", "ISSUED", "ASHOKA_EDICTS", "Ashoka issued inscriptions commonly called the Edicts of Ashoka."),
    _e("hist-253", "history", "historical-relationships", "GUPTA_EMPIRE", "SUPPORTED_DEVELOPMENT_IN", "SANSKRIT_LEARNING_AND_SCIENCE", "The Gupta period saw important developments in Sanskrit literature, mathematics, and other fields."),
    _e("hist-254", "history", "historical-relationships", "NALANDA", "WAS_A_CENTRE_OF", "BUDDHIST_LEARNING", "Nalanda was a major center of Buddhist learning in South Asia."),
    _e("hist-255", "history", "historical-relationships", "MUGHAL_EMPIRE", "WAS_FOUNDED_BY", "BABUR", "Babur founded the Mughal Empire after victory at the First Battle of Panipat in 1526."),
    _e("hist-256", "history", "historical-relationships", "SHAH_JAHAN", "COMMISSIONED", "TAJ_MAHAL", "Shah Jahan commissioned the Taj Mahal in memory of Mumtaz Mahal."),
    _e("hist-257", "history", "historical-relationships", "INDIAN_REBELLION_OF_1857", "PRECEDED_TRANSFER_OF_GOVERNANCE_TO", "BRITISH_CROWN", "After the rebellion of 1857, the British Crown assumed direct governance of India in 1858."),
    _e("hist-258", "history", "historical-relationships", "INDIAN_INDEPENDENCE_MOVEMENT", "INCLUDED_LEADERSHIP_BY", "MAHATMA_GANDHI", "Mahatma Gandhi became one of the best-known leaders of the Indian independence movement."),
    _e("hist-259", "history", "historical-relationships", "PARTITION_OF_INDIA", "ACCOMPANIED_INDEPENDENCE_OF", "INDIA_AND_PAKISTAN", "The 1947 partition accompanied the end of British rule and the creation of India and Pakistan."),
    _e("hist-260", "history", "historical-relationships", "QIN_DYNASTY", "FOLLOWED", "WARRING_STATES_PERIOD", "The Qin dynasty followed the Warring States period and unified much of the territory of present-day China."),
    _e("hist-261", "history", "historical-relationships", "QIN_SHI_HUANG", "UNIFIED", "QIN_CHINA", "Qin Shi Huang unified the warring states and became the first emperor of a unified Chinese empire."),
    _e("hist-262", "history", "historical-relationships", "TANG_DYNASTY", "FOLLOWED", "SUI_DYNASTY", "The Tang dynasty followed the Sui dynasty in China."),
    _e("hist-263", "history", "historical-relationships", "SONG_DYNASTY", "FOLLOWED", "TANG_DYNASTY", "The Song dynasty followed the Five Dynasties and Ten Kingdoms period after the Tang collapse."),
    _e("hist-264", "history", "historical-relationships", "MING_DYNASTY", "WAS_FOUNDED_BY", "ZHU_YUANZHANG", "Zhu Yuanzhang founded the Ming dynasty and ruled as the Hongwu Emperor."),
    _e("hist-265", "history", "historical-relationships", "QING_DYNASTY", "FOLLOWED", "MING_DYNASTY", "The Qing dynasty replaced the Ming dynasty in China."),
    _e("hist-266", "history", "historical-relationships", "MEIJI_RESTORATION", "ENDED_RULE_OF", "TOKUGAWA_SHOGUNATE", "The Meiji Restoration ended the Tokugawa shogunate and restored imperial government in Japan."),
    _e("hist-267", "history", "historical-relationships", "HANGUL", "WAS_CREATED_UNDER_PATRONAGE_OF", "KING_SEJONG", "The Korean alphabet Hangul was promulgated under King Sejong in the fifteenth century."),
    _e("hist-268", "history", "historical-relationships", "GREAT_ZIMBABWE", "WAS_ASSOCIATED_WITH", "SHONA_ANCESTRAL_COMMUNITIES", "Great Zimbabwe was built by ancestors of Shona-speaking communities."),
    _e("hist-269", "history", "historical-relationships", "SONGHAI_EMPIRE", "ROSE_AFTER_DECLINE_OF", "MALI_EMPIRE", "The Songhai Empire rose to prominence as Mali's power declined."),
    _e("hist-270", "history", "historical-relationships", "ASKIA_MOHAMMAD_I", "UNDERTook_ADMINISTRATIVE_REFORMS_IN", "SONGHAI_EMPIRE", "Askia Mohammad I is associated with administrative and territorial reforms in the Songhai Empire."),
    _e("hist-271", "history", "historical-relationships", "BATTLE_OF_ADWA", "WAS_A_VICTORY_FOR", "ETHIOPIAN_EMPIRE", "Ethiopian forces defeated Italy at the Battle of Adwa in 1896."),
    _e("hist-272", "history", "historical-relationships", "SWAHILI_COAST_CITIES", "PARTICIPATED_IN", "INDIAN_OCEAN_TRADE", "Swahili coast city-states participated in Indian Ocean trade networks."),
    _e("hist-273", "history", "historical-relationships", "OLMEC_CIVILIZATION", "INFLUENCED_LATER_TRADITIONS_IN", "MESOAMERICA", "Olmec culture influenced later Mesoamerican traditions, though the exact pathways varied and remain studied."),
    _e("hist-274", "history", "historical-relationships", "TEOTIHUACAN", "WAS_A_MAJOR_CITY_IN", "ANCIENT_MESOAMERICA", "Teotihuacan was a major urban center in ancient Mesoamerica."),
    _e("hist-275", "history", "historical-relationships", "MAYA_CITY_STATES", "DEVELOPED", "MAYA_HIEROGLYPHIC_WRITING", "Maya city-states developed and used a sophisticated hieroglyphic writing system."),
    _e("hist-276", "history", "historical-relationships", "TENOCHTITLAN", "WAS_CAPITAL_OF", "AZTEC_EMPIRE", "Tenochtitlan was the capital of the Aztec Empire."),
    _e("hist-277", "history", "historical-relationships", "HERNAN_CORTES", "LED_SPANISH_CAMPAIGN_AGAINST", "AZTEC_EMPIRE", "Hernan Cortes led the Spanish campaign that overthrew the Aztec Empire with Indigenous allies."),
    _e("hist-278", "history", "historical-relationships", "TAWANTINSUYU", "WAS_ADMINISTERED_FROM", "CUSCO", "The Inca state, known as Tawantinsuyu, was administered from its capital at Cusco."),
    _e("hist-279", "history", "historical-relationships", "HAUDENOSAUNEE_CONFEDERACY", "INCLUDES", "MOHAWK_ONEIDA_ONONDAGA_CAYUGA_SENECA_AND_TUSCARORA", "The Haudenosaunee Confederacy comprises six nations: Mohawk, Oneida, Onondaga, Cayuga, Seneca, and Tuscarora."),
    _e("hist-280", "history", "historical-relationships", "US_CIVIL_WAR", "WAS_FOUGHT_OVER_MULTIPLE_ISSUES_INCLUDING", "SLAVERY_AND_UNION", "The US Civil War involved multiple political and constitutional issues, with slavery at its central cause."),
    _e("hist-281", "history", "historical-relationships", "EMANCIPATION_PROCLAMATION", "WAS_ISSUED_DURING", "US_CIVIL_WAR", "Abraham Lincoln issued the Emancipation Proclamation during the US Civil War."),
    _e("hist-282", "history", "historical-relationships", "MEXICAN_INDEPENDENCE", "WAS_DECLARED_IN", "1821", "Mexico achieved independence from Spain in 1821 after a prolonged war."),
    _e("hist-283", "history", "historical-relationships", "GRAN_COLOMBIA", "WAS_ESTABLISHED_AFTER", "SPANISH_AMERICAN_INDEPENDENCE_WARS", "Gran Colombia emerged from the Spanish American independence struggles."),
    _e("hist-284", "history", "historical-relationships", "NORMAN_CONQUEST", "BEGAN_WITH", "BATTLE_OF_HASTINGS", "The Norman Conquest of England began with William's victory at the Battle of Hastings in 1066."),
    _e("hist-285", "history", "historical-relationships", "MAGNA_CARTA", "WAS_SEALED_BY", "KING_JOHN", "King John sealed Magna Carta in 1215."),
    _e("hist-286", "history", "historical-relationships", "BLACK_DEATH", "SPREAD_THROUGH", "EURASIAN_TRADE_NETWORKS", "Trade and travel networks contributed to the spread of the Black Death across Eurasia."),
    _e("hist-287", "history", "historical-relationships", "HUNDRED_YEARS_WAR", "INCLUDED", "BATTLE_OF_AGINCOURT", "The Battle of Agincourt in 1415 was a major English victory during the Hundred Years War."),
    _e("hist-288", "history", "historical-relationships", "PROTESTANT_REFORMATION", "WAS_INITIATED_IN_PART_BY", "MARTIN_LUTHER", "Martin Luther's 1517 challenge to indulgence practices became a major catalyst of the Protestant Reformation."),
    _e("hist-289", "history", "historical-relationships", "PEACE_OF_WESTPHALIA", "ENDED", "THIRTY_YEARS_WAR", "The Peace of Westphalia in 1648 ended the Thirty Years' War."),
    _e("hist-290", "history", "historical-relationships", "GLORIOUS_REVOLUTION", "REMOVED_FROM_POWER", "JAMES_II_OF_ENGLAND", "The Glorious Revolution displaced James II and established a new constitutional settlement."),
    _e("hist-291", "history", "historical-relationships", "FRENCH_REVOLUTION", "OVERTHREW", "FRENCH_ABSOLUTE_MONARCHY", "The French Revolution dismantled the absolute monarchy and transformed French political institutions."),
    _e("hist-292", "history", "historical-relationships", "NAPOLEON_BONAPARTE", "ROSE_TO_POWER_DURING", "FRENCH_REVOLUTION", "Napoleon Bonaparte rose to power during the French Revolution."),
    _e("hist-293", "history", "historical-relationships", "CONGRESS_OF_VIENNA", "FOLLOWED_DEFEAT_OF", "NAPOLEON_BONAPARTE", "The Congress of Vienna followed Napoleon's defeat and sought to reorganize European political order."),
    _e("hist-294", "history", "historical-relationships", "ITALIAN_UNIFICATION", "WAS_LED_BY_MULTIPLE_FIGURES_INCLUDING", "GIUSEPPE_GARIBALDI", "Giuseppe Garibaldi was one of several major figures in Italian unification."),
    _e("hist-295", "history", "historical-relationships", "GERMAN_UNIFICATION", "WAS_ENGINEERED_BY", "OTTO_VON_BISMARCK", "Otto von Bismarck played a central role in German unification under Prussian leadership."),
    _e("hist-296", "history", "historical-relationships", "WORLD_WAR_I", "WAS_TRIGGERED_BY", "ASSASSINATION_OF_ARCHDUKE_FRANZ_FERDINAND", "The assassination of Archduke Franz Ferdinand triggered the July Crisis that led to World War I amid deeper structural tensions."),
    _e("hist-297", "history", "historical-relationships", "TREATY_OF_VERSAILLES", "WAS_SIGNED_AFTER", "WORLD_WAR_I", "The Treaty of Versailles was signed after World War I and imposed terms on Germany."),
    _e("hist-298", "history", "historical-relationships", "RUSSIAN_REVOLUTION", "LED_TO", "BOLSHEVIK_GOVERNMENT", "The Russian Revolution of 1917 led to Bolshevik rule after a period of political upheaval."),
    _e("hist-299", "history", "historical-relationships", "LEAGUE_OF_NATIONS", "WAS_CREATED_IN_PART_BY", "POST_WORLD_WAR_I_SETTLEMENT", "The League of Nations emerged from the post-World War I settlement."),
    _e("hist-300", "history", "historical-relationships", "WORLD_WAR_II", "WAS_FOLLOWED_BY", "UNITED_NATIONS", "The United Nations was established in 1945 in the aftermath of World War II."),
    _e("hist-301", "history", "historical-relationships", "HOLOCAUST", "WAS_PRECEDED_BY_ESCALATING", "ANTISEMITIC_PERSECUTION_BY_NAZI_REGIME", "The Holocaust followed years of escalating antisemitic persecution and state exclusion under Nazi rule."),
    _e("hist-302", "history", "historical-relationships", "UN_CHARTER", "ESTABLISHED", "UNITED_NATIONS", "The UN Charter established the United Nations as an international organization."),
    _e("hist-303", "history", "historical-relationships", "INDONESIAN_INDEPENDENCE", "FOLLOWED", "INDONESIAN_NATIONAL_REVOLUTION", "Indonesia's independence was secured after a revolution and conflict with the Netherlands."),
    _e("hist-304", "history", "historical-relationships", "GHANA_INDEPENDENCE", "ENDED_COLONIAL_RULE_BY", "UNITED_KINGDOM", "Ghana's independence in 1957 ended British colonial rule there."),
    _e("hist-305", "history", "historical-relationships", "ALGERIAN_WAR_OF_INDEPENDENCE", "LED_TO", "ALGERIAN_INDEPENDENCE", "The Algerian War of Independence led to independence from France in 1962."),
    _e("hist-306", "history", "historical-relationships", "CONGO_CRISIS", "FOLLOWED_INDEPENDENCE_OF", "REPUBLIC_OF_CONGO_1960", "The Congo Crisis followed the Republic of the Congo's independence in 1960."),
    _e("hist-307", "history", "historical-relationships", "NATO", "WAS_ESTABLISHED_BY", "NORTH_ATLANTIC_TREATY", "The North Atlantic Treaty established NATO in 1949."),
    _e("hist-308", "history", "historical-relationships", "WARSAW_PACT", "WAS_FOUNDED_IN", "1955", "The Warsaw Pact was founded in 1955 by the Soviet Union and allied states."),
    _e("hist-309", "history", "historical-relationships", "CUBAN_MISSILE_CRISIS", "INVOLVED", "UNITED_STATES_SOVIET_UNION_AND_CUBA", "The Cuban Missile Crisis involved the United States, the Soviet Union, and Cuba."),
    _e("hist-310", "history", "historical-relationships", "APOLLO_11", "WAS_PART_OF", "APOLLO_PROGRAM", "Apollo 11 was one mission in the United States Apollo program."),
    _e("hist-311", "history", "historical-relationships", "SOVIET_DISSOLUTION", "ENDED", "UNION_OF_SOVIET_SOCIALIST_REPUBLICS", "The dissolution of the Soviet Union in 1991 ended the USSR."),
    _e("hist-312", "history", "historical-relationships", "EUROPEAN_UNION", "DEVELOPED_FROM", "POSTWAR_EUROPEAN_INTEGRATION", "The European Union developed through postwar European integration initiatives."),
    _e("hist-313", "history", "historical-relationships", "RWANDAN_GENOCIDE", "OCCURRED_IN", "1994", "The Rwandan genocide occurred in 1994."),
    _e("hist-314", "history", "historical-relationships", "SOUTH_AFRICAN_APARTHEID", "WAS_ENDED_THROUGH", "NEGOTIATED_TRANSITION_AND_ELECTIONS", "The end of apartheid followed negotiations and the 1994 democratic election."),
    _e("hist-315", "history", "historical-relationships", "GOOD_FRIDAY_AGREEMENT", "ESTABLISHED_POWER_SHARING_IN", "NORTHERN_IRELAND", "The Good Friday Agreement established institutions for power-sharing and cooperation in Northern Ireland."),
    _e("hist-316", "history", "historical-relationships", "PRIMARY_SOURCE", "CAN_BE_INTERPRETED_ALONGSIDE", "SECONDARY_SOURCE", "Historians interpret primary sources in conversation with secondary scholarship and other evidence."),
    _e("hist-317", "history", "historical-relationships", "ORAL_HISTORY", "PRESERVES", "LIVED_EXPERIENCE_AND_COMMUNITY_MEMORY", "Oral history preserves testimony and community memory while requiring attention to perspective, context, and corroboration."),
    _e("hist-318", "history", "historical-relationships", "HISTORICAL_CAUSATION", "OFTEN_INVOLVES", "MULTIPLE_INTERACTING_CAUSES", "Historical outcomes commonly arise from multiple interacting causes rather than one isolated factor."),
    _e("hist-319", "history", "historical-relationships", "HISTORICAL_INTERPRETATION", "CAN_CHANGE_WITH", "NEW_EVIDENCE_AND_METHODS", "Historical interpretations can change when new evidence or methods become available."),
    _e("hist-320", "history", "historical-relationships", "HISTORICAL_ARGUMENT", "SHOULD_DISTINGUISH", "EVIDENCE_FROM_INTERPRETATION", "A historical argument should distinguish directly documented evidence from an interpretation built from it."),
    _e("hist-321", "history", "historical-relationships", "INDUSTRIAL_REVOLUTION", "WAS_ASSOCIATED_WITH", "URBANIZATION", "Industrialization and urbanization were closely connected, though their timing and forms varied by region."),
    _e("hist-322", "history", "historical-relationships", "ATLANTIC_SLAVE_TRADE", "WAS_ENABLED_BY", "EUROPEAN_COLONIAL_EMPIRES_AND_MARITIME_NETWORKS", "European colonial empires and maritime commercial networks enabled and profited from the Atlantic slave trade."),
    _e("hist-323", "history", "historical-relationships", "HAITIAN_REVOLUTION", "CHALLENGED", "FRENCH_COLONIAL_SLAVERY", "The Haitian Revolution overthrew slavery and colonial rule in Saint-Domingue."),
    _e("hist-324", "history", "historical-relationships", "HAITIAN_INDEPENDENCE", "FOLLOWED", "HAITIAN_REVOLUTION", "Haiti declared independence in 1804 after the revolutionary struggle."),
    _e("hist-325", "history", "historical-relationships", "AMERICAN_REVOLUTIONARY_WAR", "FOLLOWED", "AMERICAN_DECLARATION_OF_INDEPENDENCE", "The American Revolutionary War continued after the Declaration of Independence was adopted."),
    _e("hist-326", "history", "historical-relationships", "SEVEN_YEARS_WAR", "INFLUENCED", "AMERICAN_REVOLUTIONARY_WAR", "The costs and imperial consequences of the Seven Years' War contributed to tensions preceding the American Revolution."),
    _e("hist-327", "history", "historical-relationships", "BERLIN_CONFERENCE", "ACCELERATED_COMPETITION_FOR", "AFRICAN_COLONIAL_TERRITORIES", "The Berlin Conference formalized rules that facilitated intensified European competition for African territories."),
    _e("hist-328", "history", "historical-relationships", "RUSSO_JAPANESE_WAR", "ENDED_WITH", "TREATY_OF_PORTSMOUTH", "The Russo-Japanese War ended with the Treaty of Portsmouth in 1905."),
    _e("hist-329", "history", "historical-relationships", "MEXICAN_REVOLUTION", "LED_TO_MAJOR_POLITICAL_CHANGE_IN", "MEXICO", "The Mexican Revolution led to major political and social changes in Mexico."),
    _e("hist-330", "history", "historical-relationships", "WOMENS_SUFFRAGE_MOVEMENTS", "CONTRIBUTED_TO", "EXPANSION_OF_DEMOCRATIC_PARTICIPATION", "Women's suffrage movements contributed to the expansion of voting rights and democratic participation."),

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
