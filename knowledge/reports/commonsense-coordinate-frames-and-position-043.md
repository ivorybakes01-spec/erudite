# commonsense-coordinate-frames-and-position-043

- **Branch:** `knowledge/space-time-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add the reference-frame concepts needed to represent position and movement in two- and three-dimensional environments. The batch distinguishes a coordinate system from a position, an origin from an axis, and a Cartesian coordinate triple from other coordinate representations.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 36 |
| CandidateEnvelope v2 records | 36 |
| Sources | 3 |
| Provenance links | 36 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NASA — Coordinated Earth: Measuring Space in the Near-Earth Environment](https://science.nasa.gov/svs/coordinated-earth-measuring-space-in-the-near-earth-environment/) — origins, X/Y/Z axes, coordinate frames, and transformations.
2. [NASA — Rectangular and Polar Coordinates](https://www.grc.nasa.gov/www/K-12/airplane/coords.html) — Cartesian origins, perpendicular axes, and position representation.
3. [NIST — Pose Mathematics for Path Planning](https://www.nist.gov/ctl/smart-connected-systems-division/networked-control-systems-group/pose-mathematics-path-planning) — Cartesian, cylindrical, and spherical translational representations.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PART`, `HAS_PROPERTY`, and `CAN`.
- X/Y/Z are frame-relative labels, not universal physical directions.
- Two- and three-dimensional Cartesian systems are distinguished.
- Spherical and cylindrical systems are included as alternative coordinate representations.
- Position is always relative to a chosen origin and frame.
- No numeric examples, transformation matrices, coordinate conversions, or device-specific location tracking are included.

## Unresolved

1. Coordinate-frame orientation, handedness, and identity need structured metadata.
2. Axis and origin structure varies between dimensions and frames.
3. Coordinate conversions need typed units, angular conventions, and transform functions.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 36 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
