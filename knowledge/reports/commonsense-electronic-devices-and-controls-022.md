# commonsense-electronic-devices-and-controls-022

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add practical knowledge about everyday electronic devices and controls: which common peripherals are classified as input or output devices, what capabilities they provide, and the high-level role of a light switch. Electrical content is conceptual only; this batch contains no wiring or installation guidance.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 24 |
| CandidateEnvelope v2 records | 24 |
| Sources | 2 |
| Provenance links | 24 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [WJEC — Functionality of different hardware devices](https://resource.download.wjec.co.uk/vtc/2025-26/vq/vq25-26_5-1/pdf/en/1-1-1_functionality-of-different-hardware-devices_a.pdf)
2. [Legrand — Light Switches](https://www.legrand.com/en/our-solutions/light-switches)

## Encoding decisions

- Used only registered `IS_A` and `CAN` relations.
- Input/output classifications follow the WJEC source's own categories.
- `CAN` represents the documented capability, not exclusive or intended purpose.
- Light-switch statements remain high-level conceptual capabilities; no practical electrical instructions are included.
- The ontology still lacks a dedicated purpose/affordance relation; `USED_FOR` and `AFFORDS` were not invented.

## Unresolved

1. Some peripherals combine input and output roles; source classifications are not exhaustive.
2. Capability is not equivalent to intended purpose or designed affordance.
3. WJEC source-rights and model-ingestion permissions have not been independently cleared.

## Validation

- Generated 24 candidate records, 24 envelopes, 2 sources, 24 provenance links, and 3 unresolved records.
- Batch-local structural inspection checks: unique IDs/CBits, candidate-envelope alignment, registered relations, three-field tuples, source/provenance references, DRAFT lifecycle, and manifest consistency.
- **Not run:** canonical CBit parser acceptance, local Python tests, corpus-wide duplicate scan, factual adjudication, or source-rights clearance.

**No candidate was promoted. Approved knowledge was not modified.**
