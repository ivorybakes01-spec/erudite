# commonsense-home-plumbing-systems-046

- **Branch:** `knowledge/everyday-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Represent the ordinary structure of a home plumbing system without turning this knowledge batch into a repair or installation guide. The batch distinguishes supply and drainage subsystems, fixtures and appliances, common drainage components, traps, water meters, and common pipe material categories.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 32 |
| CandidateEnvelope v2 records | 32 |
| Sources | 3 |
| Provenance links | 32 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [Louisville MSD — Your Home Plumbing System](https://louisvillemsd.org/programs/programs-and-projects/what-happens-after-you-flush/your-home-plumbing-system) — supply, fixtures/appliances, drainage, meters, traps, wastewater.
2. [Purdue University — Introduction to Building Plumbing](https://engineering.purdue.edu/PlumbingSafety/resources/plumbing101) — building plumbing systems and components.
3. [NSF — Faucets and Plumbing Products](https://www.nsf.org/consumer-resources/articles/faucets-plumbing-products) — copper, PVC, CPVC, PEX and drinking-water contact certification.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PART`, `HAS_PROPERTY`, and `CAN`.
- Common component examples are source-scoped, not a universal exhaustive inventory.
- P-traps are a subtype of plumbing trap, not the only trap design.
- Pipe material categories do not imply universal suitability for drinking-water contact.
- No installation, repair, soldering, cutting, code-compliance, or equipment-operation instructions are included.

## Unresolved

1. Building plumbing layouts vary by building type, jurisdiction, and installed equipment.
2. Trap designs and water-seal conditions vary.
3. Pipe material suitability depends on application and certification.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Production CandidateEnvelope loader and core CBit model:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 32 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
