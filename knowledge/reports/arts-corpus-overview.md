# Arts Corpus Overview

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** Transcriber Protocol v1
- **Date:** 2026-12-31
- **Status:** Candidate knowledge only; nothing approved or promoted.

## Corpus totals

| Measure | Total |
|---|---:|
| Candidate proposition records | **996** |
| Corpus-wide unique CBits | **Not certified; duplicate scan pending** |
| Registered source records | **203** |
| Proposition-level provenance links | **1005** |
| Unresolved scope/ambiguity items | **83** |
| Conflict sets | **0** |
| CANDIDATE lifecycle records | **711** |
| DRAFT lifecycle records | **140** |
| NEEDS_REVIEW lifecycle records | **145** |
| Promotions | **0** |

## Batch breakdown

| Batch | Focus | Candidate CBits | Sources | Provenance | Unresolved |
|---|---|---:|---:|---:|---:|
| `arts-foundations-001` | Initial performing-arts and heritage framework | 8 | 5 | 8 | 2 |
| `arts-foundations-002` | Visual works, performing arts, literary genres, subtypes | 44 | 9 | 47 | 3 |
| `arts-foundations-003` | Visual-work vocabulary, built works, instrument classes, live performance | 36 | 9 | 36 | 2 |
| `arts-foundations-004` | Painting subtypes, print processes, instruments, built works | 25 | 7 | 31 | 2 |
| `arts-foundations-005` | Mosaics, enamelware, architectural/building classifications | 23 | 10 | 23 | 2 |
| `arts-foundations-006` | Building functions, instrument/photo/print/sculpture subtypes | 64 | 10 | 64 | 2 |
| `arts-relations-001` | Initial artwork-to-creator attribution relations (`PAINT`) | 10 | 10 | 10 | 1 |
| `arts-relations-002` | Expanded museum-catalogued painting attributions (`PAINT`) | 28 | 28 | 28 | 0 |
| `arts-relations-003` | Drawing creation (`DRAW`) and explicit depicted subjects (`DEPICTS`) | 17 | 14 | 17 | 0 |
| `film-photo-anime-001` | Photography processes, film language, Japanese animation, and Studio Ghibli catalogue works | 58 | 8 | 58 | 1 |
| `film-photo-anime-002` | Film sound technologies and Studio Ghibli personnel-role classifications | 26 | 3 | 26 | 0 |
| `film-photo-anime-003` | Animation-production vocabulary and foundational photographic camera concepts | 20 | 4 | 20 | 0 |
| `commonsense-foundations-001` | Manually transcribed biological, water-cycle, solar-system, and MyPlate classifications | 40 | 6 | 40 | 4 |
| `commonsense-foundations-002` | Manually transcribed furniture, vehicle, and transportation-mode classifications | 38 | 3 | 38 | 4 |
| `commonsense-physical-foundations-003` | Matter classifications, water phase-change concepts and causal relations, living-things needs and adaptation | 38 | 4 | 38 | 4 |
| `commonsense-earthsystems-004` | NOAA cloud types and USGS watersheds, freshwater features, groundwater, and aquifers | 20 | 5 | 20 | 3 |
| `commonsense-landforms-005` | Natural landform and geographic-feature classifications from NPS, BGS, and USGS | 20 | 5 | 20 | 2 |
| `commonsense-animal-groups-006` | Animal-group classifications across invertebrate phyla, chordates, and selected vertebrate groups | 51 | 12 | 51 | 4 |
| `commonsense-plant-groups-007` | Land-plant divisions, bryophytes, seedless vascular plants, gymnosperms, and angiosperm groups | 46 | 7 | 46 | 4 |
| `commonsense-fungi-groups-008` | Updated fungal phyla and source-defined fungal forms/examples | 32 | 4 | 32 | 5 |
| `commonsense-rock-groups-009` | Geological rock-group and rock-type classifications | 34 | 5 | 34 | 2 |
| `commonsense-human-organ-systems-010` | Human organ-system component relations (`HAS_PART`); source-rights hold | 38 | 2 | 38 | 3 |
| `commonsense-human-heart-anatomy-011` | Selected internal human-heart anatomy (`HAS_PART`); source-rights hold | 26 | 2 | 26 | 3 |
| `commonsense-human-respiratory-anatomy-012` | Respiratory-system anatomy (`HAS_PART`); source-rights hold | 31 | 2 | 31 | 3 |
| `commonsense-human-digestive-anatomy-013` | Digestive-system anatomy (`HAS_PART`); source-rights hold | 47 | 4 | 47 | 4 |
| `commonsense-human-urinary-anatomy-014` | Selected urinary-tract and nephron structures (`HAS_PART`) | 11 | 4 | 11 | 3 |
| `commonsense-rodent-kidney-anatomy-015` | Rodent kidney gross and microscopic anatomical structures (`HAS_PART`) | 25 | 2 | 25 | 3 |
| `commonsense-rat-liver-anatomy-016` | Rat liver gross and microscopic anatomical structures (`HAS_PART`) | 26 | 2 | 26 | 4 |
| `commonsense-rodent-adrenal-anatomy-017` | Rodent adrenal-gland capsule, cortex/zones, and selected cortical/medullary cell structures (`HAS_PART`) | 42 | 2 | 42 | 4 |
| `commonsense-everyday-routines-018` | Everyday actions: handwashing, food handling, recycling, and package preparation (`DOES`) | 39 | 4 | 39 | 4 |
| `commonsense-physical-interactions-019` | Force categories, motion effects, and everyday push/pull examples (`IS_A`, `CAUSES`, `DOES`) | 24 | 7 | 24 | 4 |
| `commonsense-everyday-routines-018` | Everyday actions: handwashing, food handling, recycling, and package preparation (`DOES`) | 39 | 4 | 39 | 4 |
| `commonsense-physical-interactions-019` | Force categories, motion effects, and everyday push/pull examples (`IS_A`, `CAUSES`, `DOES`) | 24 | 7 | 24 | 4 |
| `commonsense-spatial-containment-020` | Everyday inside/within location examples (`LOCATED_IN`) | 9 | 4 | 9 | 1 |
| **Total** |  | **996** | **203** | **1005** | **83** |

## Encoding decisions

1. The six foundations batches use the established `IS_A` pattern for source-backed category membership.
2. Arts Relations 001–002 use documented `PAINT`; Arts Relations 003 uses documented `DRAW` and `DEPICTS`.
3. Getty AAT hierarchies remain source-scoped controlled-vocabulary classifications; they are not a universal ontology.
4. UNESCO performing-arts classifications, Getty visual-arts classifications, literary genres, and building/instrument cataloguing categories remain distinct frameworks.
5. Repeated propositions are consolidated onto canonical candidate IDs; additional sources remain provenance, not duplicate propositions.
6. Film/photo/anime batch 001 adds photography processes, film-language classifications, Japanese animation/studio classifications, and 24 titles listed in Studio Ghibli's official works catalogue. The Nausicaä entry preserves the official note that Topcraft produced it; catalogue listing is not equated with Studio Ghibli production.
7. Film/photo/anime batch 002 adds 12 BFI-sourced film-sound classifications and 14 Studio Ghibli personnel-role classifications from official credits/history. These are person-to-role classifications only; no director/producer/composer/voice-actor-to-film relation is asserted.
8. Film/photo/anime batch 003 adds 14 animation-production classifications from BFI and National Film Board educational glossaries, plus 6 camera/photography classifications from National Gallery glossaries. All remain source-defined classifications.
9. Common Sense Foundations 001 adds 40 individually authored, source-backed classifications from OpenStax, USGS, NOAA, NASA, and USDA. Every proposition has a matching version-2 semantic envelope preserving KIND + EVERY, positive polarity, source scope, and NOT_ADJUDICATED truth status. Four relational claims are explicitly unresolved rather than forced into IS_A.
10. Common Sense Foundations 002 adds 38 manually transcribed furniture, vehicle, and transportation-mode classifications from NCERT/PSSCIVE and an academic transportation terminology paper. Four further gaps are held: furniture purpose, furniture materials, vehicle transport function, and typical light/heavy vehicle grouping. The typical groupings were not encoded as universal IS_A claims.
11. Common Sense Physical Foundations 003 adds 38 individually transcribed candidates from OpenStax, USGS, and NPS: states and classifications of matter, water states and phase-change categories, source-explicit water-cycle causal statements, precipitation vocabulary, survival needs, habitat, and adaptation categories. It uses only documented IS_A and CAUSES predicates. Causal statements carry KIND + GENERIC; classification statements carry KIND + EVERY. Four property/state-transition/scope gaps remain unresolved. Three precipitation classifications already present in batch 001 were removed during cross-batch duplicate review.
12. Common Sense Earth Systems 004 adds 20 NOAA/USGS candidates covering cloud types, watersheds, flowing surface water, wetlands, groundwater, and aquifers.
13. Common Sense Landforms 005 adds 20 NPS/BGS/USGS candidates covering landforms and selected geographic features.
14. Common Sense Animal Groups 006 adds 51 OpenStax/Smithsonian candidates spanning selected invertebrate phyla, chordates, fishes, amphibians, birds, and mammals. It preserves informal vertebrate/invertebrate and fish-group usage as source-scoped categories, and holds bird/reptile lineage handling for ontology review.
15. Common Sense Plant Groups 007 adds 46 OpenStax candidates spanning land-plant divisions, bryophytes, seedless vascular plants, seed plants, gymnosperms, and angiosperm subgroups/examples. It preserves the textbook's caveats about gymnosperm phylogeny, polyphyletic eudicots, club-moss naming, and monocot/eudicot identification exceptions.
16. Common Sense Fungi Groups 008 adds 32 candidates: the 19 fungal phyla listed in a 2024 phylogenomic review, plus selected source-defined fungal forms and examples. It explicitly avoids treating Zygomycota and Deuteromycota as current phyla and preserves the growth-form and lichen-composition distinctions.
17. Common Sense Rock Groups 009 adds 34 source-scoped geological classifications from NPS, USGS, USDA NRCS, and Arkansas Geological Survey references. It covers major rock groups, igneous subdivisions, selected sedimentary classes/examples, and foliated/non-foliated metamorphic groups. It deliberately excludes composition, causal, and property claims pending exact predicate mapping; a later audit confirmed the registered HAS_PART direction.
18. Common Sense Human Organ Systems 010 adds 38 source-backed whole-to-component relations from OpenStax Figures 1.4 and 1.5, covering listed components across eleven human organ systems. It uses registered HAS_PART only, preserves overlapping organ memberships, and does not claim the figure lists are exhaustive.
19. Common Sense Human Heart Anatomy 011 adds 26 selected whole-to-component relations from OpenStax Anatomy and Physiology 2e section 19.1, covering heart chambers, wall layers, septa, valves, auricles, selected ventricular structures, and generic valve components. It avoids physiology, blood-flow, medical, and exhaustive-inventory claims.
20. Common Sense Human Respiratory Anatomy 012 adds 31 selected whole-to-component relations from OpenStax Anatomy and Physiology 2e sections 22.1 and 22.2, covering nasal cavity and pharyngeal structures, tracheal structures, lung lobes and subdivisions, pleural layers, and alveolar structures. It preserves generic source-level anatomy and avoids airflow, physiology, blood-supply, innervation, medical, and exhaustive-inventory claims.
21. Common Sense Human Digestive Anatomy 013 adds 47 selected whole-to-component relations from OpenStax Anatomy and Physiology 2e sections 23.3–23.6, covering oral-cavity and tongue structures, major salivary glands, tooth components, esophageal sphincters, stomach regions and selected mucosal structures, intestinal subdivisions, and selected liver structures. Optional quadrate/caudate liver-lobe nomenclature remains unresolved; function, digestion, secretion, absorption, and process claims are excluded.
22. Common Sense Human Urinary Anatomy 014 adds 11 selected whole-to-component relations from U.S. National Institutes of Health and National Library of Medicine sources, covering urinary-tract organ membership, kidney/nephron structure, and source-defined proximal/loop/distal tubule terminology. The collecting-duct/nephron boundary and broader gross-kidney anatomy remain unresolved or deferred; no urine-formation or medical claims are encoded.
25. Source-rights audit: all 142 candidates in batches 010–013 derived from OpenStax have been moved to NEEDS_REVIEW. OpenStax page notices state that its material may not be used to train language models or ingested into LLM offerings without prior written permission. Four unresolved rights-review records were added; no permission or ingestion clearance is inferred. These candidates remain isolated and must not be promoted or ingested until rights are confirmed or provenance is replaced.
23. Common Sense Rodent Kidney Anatomy 015 adds 25 selected whole-to-component relations from U.S. National Toxicology Program rodent kidney atlases, covering gross kidney landmarks, medullary regions, nephron segments, glomerular microstructures, proximal-tubule microvilli, and selected papillary/pelvic structures. The rodent-only scope is explicit; no human generalization or toxicology/medical claims are made.
24. Common Sense Rat Liver Anatomy 016 adds 26 selected whole-to-component relations from the NTP Rodent Ultrastructure Atlas, covering the liver capsule and lobular architecture, portal-triad components, selected hepatocyte organelles/surface structures, and selected sinusoidal, vascular, biliary, stellate-cell, and Kupffer-cell structures. The rat-specific scope is retained. NTP's public-domain policy is recorded as a source-rights basis; no atlas images were copied. Ambiguous or spatial-only descriptions remain unresolved.

## Validation performed

- The six foundations batches: **200 candidates**, **50 sources**, **209 provenance links**.
- Arts Relations 001: **10 candidates**, **10 sources**, **10 provenance links**.
- Arts Relations 002: **28 candidates**, **28 sources**, **28 provenance links**.
- Arts Relations 003: **17 candidates**, **14 sources**, **17 provenance links**.
- Film/photo/anime 001: **58 candidates**, **8 sources**, **58 provenance links**, **1 unresolved encoding gap**.
- Film/photo/anime 002: **26 candidates**, **3 sources**, **26 provenance links**; all candidates use documented `IS_A`, and all batch-local references resolve.
- Film/photo/anime 003: **20 candidates**, **4 sources**, **20 provenance links**; all candidates use documented `IS_A`, and all batch-local references resolve.
- The prior twelve arts/media batches contained **359 candidates**; Common Sense Foundations 001 adds 40, Common Sense Foundations 002 adds 38, Common Sense Physical Foundations 003 adds 38, Common Sense Earth Systems 004 adds 20, Common Sense Landforms 005 adds 20, and Common Sense Animal Groups 006 adds 51 distinct CBit strings, for a corpus total of **716 unique candidate records**.
- Common Sense Foundations 001: **40 candidates**, **6 sources**, **40 provenance links**, **40 semantic envelopes**, **4 unresolved encoding gaps**.
- Common Sense Foundations 002: **38 candidates**, **3 sources**, **38 provenance links**, **38 semantic envelopes**, **4 unresolved encoding/scope gaps**.
- Common Sense Physical Foundations 003: **38 candidates**, **4 sources**, **38 provenance links**, **38 semantic envelopes**, **4 unresolved items**; the batch uses only documented IS_A and CAUSES predicates.
- Common Sense Earth Systems 004: **20 candidates**, **5 sources**, **20 provenance links**, **20 semantic envelopes**, **3 unresolved items**; all candidates use documented IS_A classifications from NOAA and USGS sources.
- Common Sense Landforms 005: **20 candidates**, **5 sources**, **20 provenance links**, **20 semantic envelopes**, **2 unresolved items**; all candidates use documented IS_A classifications from NPS, BGS, and USGS sources.
- Common Sense Animal Groups 006: **51 candidates**, **12 sources**, **51 provenance links**, **51 semantic envelopes**, **4 unresolved taxonomy/terminology items**; all candidates use documented IS_A triples.
- Common Sense Plant Groups 007: **46 candidates**, **7 sources**, **46 provenance links**, **46 semantic envelopes**, **4 unresolved taxonomy/terminology items**; all candidates use documented IS_A triples.
- Common Sense Fungi Groups 008: **32 candidates**, **4 sources**, **32 provenance links**, **32 semantic envelopes**, **5 unresolved taxonomy/growth-form items**; all candidates use documented IS_A triples.
- All twenty-two manifests and conflict files are recorded; cross-batch validation found no duplicate candidate IDs or CBit strings, no dangling candidate provenance, and no promotions.
- Common Sense Foundations 001–002 and Common Sense Physical Foundations 003 were manually checked for candidate/envelope ID alignment, source/provenance resolution, and documented predicate usage. Batch 003 has 38 matching envelopes, 38 provenance links, 4 sources, no dangling references, and no duplicate CBits. The full corpus contains 716 unique candidate IDs and CBit strings, 170 source records, and 725 provenance links. Local parser and runtime validation were not run.

### Validation not performed

- No local Python test suite was executed.
- No runtime ingestion/parser validation was executed from this remote repository session.
- Structural checks establish record shape and referential integrity, not factual truth or final runtime acceptance.

**No candidate has been written to the approved knowledge store.** Human adjudication remains separate from transcription.

- Common Sense Rock Groups 009: **34 candidates**, **5 sources**, **34 provenance links**, **34 semantic envelopes**, **2 unresolved relation-mapping items**; all candidates use documented IS_A triples. The relation audit confirms HAS_PART's whole-to-component direction and inverse PART_OF; HAS_SUBSTANCE and HAS_ATTRIBUTE are not registered in the graph relation ontology (HAS_PROPERTY and specific property predicates are available instead).
- Updated corpus totals after batch 009: **678 unique candidate IDs and CBit strings**, **168 source records**, **687 provenance links**, and **47 unresolved items**. Candidate lifecycle counts: **675 CANDIDATE**, **3 NEEDS_REVIEW**. No conflicts or promotions were added.
- Common Sense Human Organ Systems 010: **38 candidates**, **2 sources**, **38 provenance links**, **38 semantic envelopes**, **2 scope notes**; all use registered HAS_PART in the documented whole-to-component direction. No parser/runtime tests or cross-batch duplicate scan were run for this batch.
- Updated corpus totals after batch 010: **716 unique candidate IDs and CBit strings**, **170 source records**, **725 provenance links**, and **49 unresolved/scope items**. Candidate lifecycle counts: **713 CANDIDATE**, **3 NEEDS_REVIEW**. No conflicts or promotions were added.
- Common Sense Human Heart Anatomy 011: **26 candidates**, **26 matching CandidateEnvelope v2 records**, **2 sources**, **26 provenance links**, and **2 scope/ambiguity records**. All tuples use registered HAS_PART in whole-to-component direction. Batch-local structural checks passed; cross-batch duplicate scan and local parser/runtime tests were not run.
- Updated corpus totals after batch 011: **742 unique candidate IDs and CBit strings**, **172 source records**, **751 provenance links**, and **51 unresolved/scope items**. Candidate lifecycle counts: **739 CANDIDATE**, **3 NEEDS_REVIEW**. Zero conflict sets and zero promotions.
- Common Sense Human Respiratory Anatomy 012: **31 candidates**, **31 matching CandidateEnvelope v2 records**, **2 sources**, **31 provenance links**, and **2 scope/ambiguity records**. All tuples use registered HAS_PART in whole-to-component direction; quantification remains UNRESOLVED. Batch-local structural checks passed; cross-batch duplicate scan and local parser/runtime tests were not run.
- Updated corpus totals after batch 012: **773 unique candidate IDs and CBit strings**, **174 source records**, **782 provenance links**, and **53 unresolved/scope items**. Candidate lifecycle counts: **770 CANDIDATE**, **3 NEEDS_REVIEW**. Zero conflict sets and zero promotions.
- Common Sense Human Digestive Anatomy 013: **47 candidates**, **47 matching CandidateEnvelope v2 records**, **4 sources**, **47 provenance links**, and **3 unresolved scope/encoding items**. All tuples use registered HAS_PART in whole-to-component direction; quantification remains UNRESOLVED. Batch-local structural checks passed; cross-batch duplicate scan and local parser/runtime tests were not run.
- Updated corpus totals after batch 013: **820 candidate IDs and CBit strings**, **178 source records**, **829 provenance links**, and **56 unresolved/scope items**. Candidate lifecycle counts: **817 CANDIDATE**, **3 NEEDS_REVIEW**. Zero conflict sets and zero promotions.
- Common Sense Human Urinary Anatomy 014: **11 candidates**, **11 matching CandidateEnvelope v2 records**, **4 sources**, **11 provenance links**, and **3 unresolved scope/terminology items**. All tuples use registered HAS_PART in whole-to-component direction; quantification remains UNRESOLVED. Batch-local structural checks passed; cross-batch duplicate scan and local parser/runtime tests were not run.
- Updated corpus totals after batch 014: **831 candidate IDs and CBit strings**, **182 source records**, **840 provenance links**, and **59 unresolved/scope items**. Candidate lifecycle counts: **828 CANDIDATE**, **3 NEEDS_REVIEW**. Zero conflict sets and zero promotions.
- Common Sense Rodent Kidney Anatomy 015: **25 candidates**, **25 matching CandidateEnvelope v2 records**, **2 sources**, **25 provenance links**, and **3 unresolved scope/terminology items**. All tuples use registered HAS_PART in whole-to-component direction; quantification remains UNRESOLVED. Batch-local structural checks passed; cross-batch duplicate scan and local parser/runtime tests were not run.
- Updated corpus totals after batch 015: **856 candidate IDs and CBit strings**, **184 source records**, **865 provenance links**, and **62 unresolved/scope items**. Candidate lifecycle counts: **711 CANDIDATE**, **145 NEEDS_REVIEW**. Zero conflict sets and zero promotions.

- Common Sense Rodent Adrenal Anatomy 017 adds 42 selected whole-to-component relations from the NTP Rodent Ultrastructure Atlas adrenal-gland page. The batch covers capsule, cortex, medulla, three cortical zones, selected cortical-cell organelles/surface structures, and selected medullary cell structures. The page is rodent-focused but does not identify one species for every detail, so species-level generalization is avoided. All candidates remain DRAFT pending canonical parser acceptance; 4 scope/encoding notes are unresolved. No images were copied and no approved-store writes were made.
- Updated recorded corpus totals after batch 017: **924 candidate proposition records**, **188 source records**, **933 provenance links**, and **74 unresolved items**. Lifecycle counts: **711 CANDIDATE**, **68 DRAFT**, **145 NEEDS_REVIEW**. Corpus-wide duplicate scan and canonical parser/runtime validation remain outstanding; therefore corpus-wide unique-CBit count is not newly certified. Zero conflict sets and zero promotions.

- Common Sense Everyday Routines 018 is the first intentional pivot from anatomy/taxonomy to practical everyday actions. It adds 39 source-backed action types from CDC, FoodSafety.gov, EPA, and USPS guidance: handwashing, kitchen cleaning and food handling, recycling preparation, and domestic package preparation. All candidates use registered `DOES` and retain recommendation/procedural modality, KIND scope, GENERIC quantification, and NOT_ADJUDICATED status. The candidates remain DRAFT pending canonical parser/runtime acceptance. Four unresolved items preserve procedural encoding gaps and local/service scope. No anatomy claims were added and no approved-store writes were made.
- Updated recorded corpus totals after batch 018: **963 proposition records**, **192 sources**, **972 provenance links**, and **78 unresolved items**; **711 CANDIDATE**, **107 DRAFT**, **145 NEEDS_REVIEW**. Corpus-wide duplicate scan and canonical parser/runtime validation remain outstanding; unique-CBit count is not certified. Zero conflict sets and zero promotions.

- Common Sense Physical Interactions 019 adds 24 source-backed candidates on force categories, friction, motion/shape effects, gravity, magnetism, and familiar push/pull examples. It uses only existing relations (`IS_A`, `CAUSES`, `DOES`). Source-specific taxonomy differences and causal boundary conditions are retained as unresolved; all records remain DRAFT pending canonical parser acceptance and source-rights review.
- Updated recorded corpus totals after batch 019: **987 proposition records**, **199 sources**, **996 provenance links**, and **82 unresolved items**; **711 CANDIDATE**, **131 DRAFT**, **145 NEEDS_REVIEW**. Corpus-wide duplicate scan and canonical parser/runtime validation remain outstanding. Zero conflict sets and zero promotions.


- Common Sense Spatial Containment 020 adds 9 DRAFT examples using the registered `LOCATED_IN` relation: ball in box, dog in doghouse, block in box, treasure in bookcase, person in car, fruit in basket, water in containers/bottle, and small objects in a classroom. Envelopes preserve KIND + SOME quantification because these are examples, not universal rules. No inverse CONTAINS edges were mechanically duplicated and no unsupported spatial predicates were invented. One unresolved item records the lack of more specific spatial relations and distinctions.
- Updated recorded corpus totals after batch 020: **996 proposition records**, **203 sources**, **1005 provenance links**, **83 unresolved items**; **711 CANDIDATE**, **140 DRAFT**, **145 NEEDS_REVIEW**. Corpus-wide unique-CBit count remains uncertified. Canonical parser/runtime validation and local Python tests remain outstanding. Zero conflict sets and zero promotions.
