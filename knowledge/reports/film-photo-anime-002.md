# Film, Photography, Anime & Studio Ghibli — Batch 002

- **Batch:** `film-photo-anime-002`
- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** Transcriber Protocol v1
- **Date:** 2026-12-30
- **Status:** Candidate knowledge only; no approvals or promotions.

## Scope

This batch adds source-backed film-sound terminology and classifications of people by roles explicitly credited in Studio Ghibli's official film catalogue/history.

It deliberately does **not** encode director-to-film, producer-to-film, composer-to-film, or voice-actor-to-film relations. Those predicate definitions remain a schema-review task. Instead, it records only person-to-role classifications that can be represented with the documented `IS_A` predicate.

## Contents

- **12** film-sound classifications: silent-cinema era, live accompaniment, sound-on-disc, Vitaphone, Phonofilm, optical recording, variable-density and variable-area soundtracks, mono, stereo, surround, and multichannel digital sound.
- **14** Studio Ghibli personnel-role classifications: director, screenwriter, producer, composer, author, theme-song artist, and voice actor roles.
- **3** source records: one BFI educational article and two official Studio Ghibli sources.
- **26** proposition-level provenance links.
- **0** unresolved items; **0** conflict sets; **0** promotions.

## Source and encoding limitations

The BFI source describes the historical development and technical forms of film sound. The Studio Ghibli catalogue and history provide explicit production credits. Person-role candidates mean only that the cited official source credits the person in that role. They do not assert a relationship to every film in the catalogue or independently adjudicate creative authorship.

Every candidate uses the documented three-component `IS_A` pattern. No new predicate vocabulary was added. No creator-to-work relation was guessed.

## Validation

- JSON records were serialized in the required JSONL format.
- Candidate, source, and provenance IDs are unique within the batch.
- Each candidate has one provenance link and each link resolves to a source record.
- All 26 CBits use the documented `IS_A` predicate and three-component structure.
- Checked against the prior 58-candidate film/photo/anime batch; no duplicate proposition strings were found.
- **No local Python tests or runtime parser/ingestion tests were run.** Remote structural checks do not establish factual truth or runtime acceptance.

**No candidate was written to the approved knowledge store or promoted.**
