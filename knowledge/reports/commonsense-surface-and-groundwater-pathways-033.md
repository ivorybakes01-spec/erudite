# commonsense-surface-and-groundwater-pathways-033

- **Branch:** `knowledge/actions-events-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add connected hydrological pathways rather than repeating water-cycle process labels already present in earlier knowledge. This batch links precipitation with infiltration and surface runoff, traces groundwater recharge and discharge, connects surface runoff with streamflow, and records plant-root uptake and transpiration.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 22 |
| CandidateEnvelope v2 records | 22 |
| Sources | 4 |
| Provenance links | 22 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NOAA — The Water Cycle](https://www.noaa.gov/education/resource-collections/freshwater/water-cycle) — water movement between surface, soil, groundwater, plants, and atmosphere.
2. [USGS — Infiltration and the Water Cycle](https://www.usgs.gov/water-science-school/science/infiltration-and-water-cycle) — infiltration, recharge, soil and land-cover conditions, and plant uptake.
3. [USGS — Groundwater Flow and the Water Cycle](https://www.usgs.gov/water-science-school/science/groundwater-flow-and-water-cycle) — groundwater location, aquifers, movement, and discharge.
4. [USGS — Surface Runoff and the Water Cycle](https://www.usgs.gov/water-science-school/science/surface-runoff-and-water-cycle) — runoff pathways, streamflow, and environmental factors.

## Encoding decisions

- Uses only registered `CAUSES`, `BEFORE`, `LOCATED_IN`, and `CAN`; no new process taxonomy labels were added where earlier batches already cover them.
- Precipitation pathways use SOME quantification because only portions of precipitation follow each pathway.
- Groundwater is described as occupying spaces between soil and rock particles, not as underground rivers.
- Aquifer and groundwater are kept distinct: an aquifer is a formation that permits groundwater flow.
- Environmental factors and conditional relationships remain explicit in qualifiers and unresolved items.
- No flood forecasting, safety instructions, or numeric rates are included.

## Unresolved

1. Precipitation partitioning depends on weather, soil, vegetation, land cover, and slope.
2. Basin-specific routes vary; not all streams follow one path to the ocean.
3. Groundwater flow depends on porosity, permeability, saturation, and confining layers.
4. Source-level rights review remains separate; restricted USGS media are not reused.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 22 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
