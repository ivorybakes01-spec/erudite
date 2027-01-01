# Common Sense Reference and Context 028

**Status:** DRAFT candidate batch; isolated and unapproved  
**Date:** 2026-12-31  
**Branch:** `knowledge/transcriber-protocol-v1`

## Purpose

This batch transcribes source-backed conceptual categories concerning reference and discourse context. It is deliberately not an implementation of reference resolution. In particular, it does not map the words *it*, *that*, *there*, *this*, *he*, *she*, or *they* to entities.

Reference resolution belongs to Eru's reasoning process. It must use the available evidence and preserve multiple candidates when context does not determine one. The translator may preserve the expression and its structure, but must not settle the referent.

## Contents

- **18 DRAFT propositions**
- **18 CandidateEnvelope v2 records**
- **2 source records**
- **18 proposition-level provenance links**
- **6 unresolved items**
- **0 conflict sets**
- **0 promotions**

All candidate CBits use registered three-component `IS_A`. The source frameworks are scoped to their research contexts; no universal language rule is asserted.

## Sources

1. Peeters, David; Emiel Krahmer; Alfons Maes (2021), “A conceptual framework for the study of demonstrative reference,” *Psychonomic Bulletin & Review*. Open access, CC BY 4.0. https://link.springer.com/article/10.3758/s13423-020-01822-8
2. Khachaturyan, Maria (2020), “Common Ground in Demonstrative Reference: The Case of Mano (Mande),” *Frontiers in Psychology*. Open access, CC BY 4.0. https://doi.org/10.3389/fpsyg.2020.543549

No source text, fieldnotes, audio, or restricted dataset was copied into this batch. Attribution and license information are retained in source records.

## Coverage

The candidates classify demonstrative and context-dependent reference practices; exophoric, endophoric, discourse-deictic, and anaphoric reference; recognitional reference; common ground; interactional history; joint attention; referent accessibility; and the physical, psychological, and referent-intrinsic factors discussed in the cited framework.

The Mano study is not generalized to English or all languages. Its discussion of mixed deictic/endophoric uses, engagement area, and interactional history remains explicitly source-scoped.

## Important reasoning boundary

A taxonomy of reference types does not resolve a live reference. In a particular conversation, Eru must consider candidate antecedents and referents, discourse recency and structure, semantic compatibility, event roles, physical scene, gesture or other perceptual evidence, participant-specific knowledge, and prior interaction where available. These are potential evidence sources, not deterministic rules. A recent mention may be a useful cue without being the intended referent. Common ground must not be presumed merely because information appeared somewhere in the conversation.

When evidence supports more than one referent, Eru must preserve the alternatives and uncertainty, seek clarification when appropriate, or abstain from asserting a resolution. Later turns may revise an earlier interpretation without rewriting the historical record of what was previously inferred.

## Unresolved items

1. Canonical event schema for expressions, candidate referents, evidence, speaker perspective, and revision.
2. Overlap among exophoric, endophoric, anaphoric, discourse-deictic, and mixed reference.
3. Participant-specific common ground and interactional history.
4. No universal weighting of physical, psychological, and referent-intrinsic factors.
5. Language- and activity-specific scope of the Mano findings.
6. Missing canonical representation for competing candidates, graded accessibility, confidence, and later-turn revision.

## Validation

Batch-local structural inspection passed: JSONL parsing, unique IDs/CBits, candidate-envelope alignment, registered relation names, three-field tuple shape, provenance/source resolution, DRAFT-only lifecycle, and manifest consistency.

**Not run:** canonical CBit parser acceptance, local Python tests, cross-batch duplicate scan, factual adjudication, or runtime reference-resolution tests. Because the canonical parser was not run, every proposition remains **DRAFT**.

No approved knowledge was modified. No candidate was promoted.
