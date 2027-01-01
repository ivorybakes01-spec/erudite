# commonsense-rat-liver-anatomy-016

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch stages 26 selected rat liver structural propositions as DRAFT records because canonical CBit parser acceptance has not yet been verified from the U.S. National Toxicology Program's Rodent Ultrastructure Atlas.

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 26 |
| CandidateEnvelope v2 records | 26 |
| Sources | 2 |
| Provenance links | 26 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [Liver — Rodent Ultrastructure Atlas](https://ntp.niehs.nih.gov/atlas/us/hepatobiliary-system/liver), National Toxicology Program / NIEHS / NIH.
2. [NTP Web Policies — Copyright Information](https://ntp.niehs.nih.gov/support/policies), National Toxicology Program / NIEHS.

NTP's policy states that NTP website information is public domain unless a copyright is indicated; the page's text used here has no visible copyright notice. The policy separately requires permission for copyrighted photos, graphics, or other media. This batch transcribes facts from the page text and does not reproduce its images.

## Encoding decisions

- All CBits use registered `HAS_PART` in whole-to-component direction.
- Coverage includes the liver capsule and lobular architecture; portal-triad components; selected hepatocyte organelles and microvilli; sinusoidal endothelium; portal-artery smooth muscle; portal-vein endothelium; bile-duct microvilli; and selected hepatic stellate/Kupffer cell structures.
- All semantic envelopes use `KIND` scope, `UNRESOLVED` quantification, context `SOURCE_DEFINED_RAT_LIVER_ANATOMY`, and `NOT_ADJUDICATED` truth status.
- Rat-specific scope is preserved; no human or all-mammal generalization is made.
- Figure 1's caption ambiguity about the central vein and portal triad is explicitly unresolved; no central-vein-to-portal-triad relation is encoded.
- Location/occupancy descriptions (Kupffer cells in sinusoids, Ito cells and collagen fibrils in the space of Disse) are not forced into HAS_PART.
- Bile canaliculi between adjacent hepatocytes are not encoded as parts of a single hepatocyte.
- No liver function, physiology, disease, diagnosis, treatment, toxicology, or medical-risk claims are included.

## Validation

- Batch-local structural validation passed: 26 JSONL candidate records, 26 envelopes, 2 sources, 26 provenance links, 4 unresolved records, and 0 conflicts parsed; IDs/CBits are unique; candidate/envelope alignment and all references resolve; every tuple is a three-field HAS_PART; all envelopes retain NOT_ADJUDICATED and UNRESOLVED; manifest counts align; no promotion occurred.
- All 26 lifecycle records remain `DRAFT` because the canonical CBit parser/runtime validation was not run. This follows the protocol gate: structural shape alone is insufficient to assign `CANDIDATE` status.
- Structural checks do not establish factual truth or parser/runtime acceptance.
- **Not run:** cross-batch duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**
