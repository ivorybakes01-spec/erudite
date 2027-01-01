# commonsense-simple-machines-042

- **Branch:** `knowledge/everyday-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add everyday mechanical-system knowledge around the six simple machines and compound machines. This batch connects categories, selected components, and abstract capabilities while avoiding practical construction or tool-use instructions.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 24 |
| CandidateEnvelope v2 records | 24 |
| Sources | 3 |
| Provenance links | 24 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NASA — Simple Machines Classroom Connection](https://www.nasa.gov/wp-content/uploads/2022/06/simple_machines_classroom_connection_508.pdf) — six categories and compound machines.
2. [NASA eClips Glossary](https://science.nasa.gov/eclips/resources/glossary/) — definitions of levers, pulleys, screws, wedges, wheel-and-axle, and simple machines.
3. [NASA — Simple Machine Web](https://www.grc.nasa.gov/www/k-12/Summer_Training/KaeAvenueES/Simple_Machine_Web.html) — high-level mechanical capabilities and gear classification.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PART`, and `CAN`.
- Component claims use SOME quantification where designs vary.
- Simple-machine capabilities are abstract and do not imply that work or energy is created.
- No sharp-tool examples, construction steps, fastening procedures, load-lifting instructions, or equipment operation are included.
- No quantitative mechanical-advantage calculations are encoded.

## Unresolved

1. The six-category taxonomy is conventional and may overlap in real devices.
2. Components vary across lever and pulley designs.
3. Mechanical advantage depends on geometry and conditions not represented in the current CBit model.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 24 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
