# Humanities, History, and Discoveries CBit Catalog

The manually authored humanities_knowledge module adds a second curated reference catalog alongside the general-world-knowledge seed.

## Coverage

Version 1 now contains 433 atomic TRIPLE claims across four domains, including 330 history propositions. This release adds another 100 manually authored history entries covering prehistory, early Near Eastern states, ancient Mediterranean and African societies, South and East Asian history, Indigenous American civilizations, medieval Europe and Africa, West and Central Asia, early-modern empires, revolutions, industrialization, and modern social and political change.

- **History (330):** ancient Mesopotamia, Egypt, Persia, Greece, Rome, South Asia, East Asia, African kingdoms and trade, Indigenous American civilizations, medieval and early-modern Europe, revolutions, global conflicts, decolonization, the Cold War, and historical method, prehistory, ancient states, medieval societies, early-modern empires, industrialization, and modern social movements.
- **Biography (20):** philosophers, political thinkers, reformers, and historical leaders, with explicit relationships such as student-of, wrote, and ruled.
- **Science history (40):** astronomers, physicists, chemists, biologists, mathematicians, computing pioneers, medical researchers, and engineers.
- **Literature (43):** epic traditions, classical works, medieval literature, early-modern works, novels, poetry, drama, fantasy, science fiction, and literary concepts.

People, works, discoveries, and events are represented as distinct entities. Authorship, contribution, influence, and traditional attribution use distinct predicates rather than being collapsed into a generic relationship. The history catalog now includes 100 explicit cross-link triples connecting events, people, institutions, locations, ideas, and consequences. These links are manually authored claims, not automatically generated causal rules; shared entities make related records discoverable without asserting that every connection is causal.

## Import

    from eru.dev.interface import DeveloperInterface
    from eru.knowledge import apply_humanities_knowledge

    interface = DeveloperInterface()
    report = apply_humanities_knowledge(interface)
    print(report.total_entries)
    print(report.domain_counts)

An optional context scopes every proposition in the import:

    report = apply_humanities_knowledge(interface, context="history-study")

The importer is idempotent for the same workspace, source, and context.

## Persistent terminal import

To merge both curated catalogs into the standard workbench snapshot, run from the repository root:

    python -m eru.knowledge.core.curated_knowledge_import

The command loads data/eru_workbench_workspace.json when it already exists, adds both catalogs as testimony evidence, and saves the updated snapshot. It creates the snapshot if it does not exist. Select one catalog with --catalog general or --catalog humanities; repeat --catalog to select both explicitly. Use --workspace PATH to select another snapshot. Stop the workbench before running the importer against its active snapshot, then restart it so it reloads the saved state.

The importer preserves existing workspace propositions, evidence, and registered rules. Re-running it reuses matching evidence instead of duplicating it. It does not promote claims or activate inference rules.

## Epistemic and historical boundaries

Importing creates testimony evidence from curated:humanities-and-discoveries:v1. It does not establish propositions, activate rules, or derive additional claims. The source confidence is metadata for this curated testimony, not a calibrated probability that every claim is true.

Historical attributions are not all equally certain. The dataset explicitly labels traditional attributions where authorship or composition history is debated. Other claims are introductory summaries and should be challenged or supplemented when more precise chronology, regional context, or historiography is required.

This is a starter catalog, not an exhaustive or culturally balanced history. Future releases should expand geographic coverage, add primary-source and scholarly provenance, and distinguish contested interpretations from well-established dates and relationships.
