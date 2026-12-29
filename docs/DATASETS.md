# Data and model artifact catalog

This catalog records what the repository contains and what local code shows
about each artifact. It does not establish external provenance or licensing
where no source record is present. Files with unclear purpose are retained.

## Eru corpora

- `englisheruneural/` contains the v1.1 English/Eru JSONL corpus and lexicon.
  Its [README](../englisheruneural/README_eru_dataset.md) describes the 20,000
  examples and generation assumptions. `eru.neural.corpus_seq2seq` reads this
  directory, and the variant generator uses it as its source corpus. The
  generator scripts are also retained in `eru_generator_scripts.zip`; the
  archive is not extracted or used by the current code paths found in the
  audit.
- `data/eru_semantic_dataset_phase2/` contains the generated Phase 2 dataset,
  split files, and manifest. See
  [the generation notes](SEMANTIC_DATASET_PHASE2.md) and
  [the Phase 1 data contract](SEMANTIC_DATASET_PHASE1.md).
- `data/eru_to_english_variants/` contains generated English variants,
  evaluation artifacts, split files, and generation metadata. See
  [the variants specification](ERU_TO_ENGLISH_VARIANTS.md). The generator
  explicitly writes both `splits/val.jsonl` and
  `splits/validation.jsonl` as aliases for the same validation records. It
  also writes both `manifest.json` and `generation_report.json` from the same
  manifest. These duplicate outputs are current generator behavior and are
  preserved for compatibility.
- `english-wordnet-2025-json/` contains the Open English WordNet 2025 JSON
  export, organized by lexical category and initial letter. The modular
  `eru.knowledge.lexical_base.OpenEnglishWordNet` importer builds a local,
  ignored SQLite index at `data/knowledge/open_english_wordnet.sqlite3`;
  lookup retains multiple senses and recorded relations instead of asserting
  lexical entries as world facts. Build it with
  `.venv/bin/python -m eru.knowledge.lexical_base import-json`. The upstream
  resource is derived from Princeton WordNet and distributed under CC BY 4.0;
  see the [official downloads and attribution page](https://en-word.net/downloads)
  and [upstream license](https://github.com/globalwordnet/english-wordnet/blob/main/LICENSE.md).
  This 2025 edition covers common nouns, verbs, adjectives, and adverbs; proper
  names are handled by the separate Open English Namenet resource and are not
  present here. See also [third-party notices](../THIRD_PARTY_NOTICES.md).
- `data/knowledge/oewn_cbits.json.gz` is the generated, standalone Eru-native
  CBit dataset compiled from all noun, verb, adjective, adjective-satellite,
  and adverb synsets in that source. It contains 107,519 synsets, 137,313
  lexical forms, and 314,540 CBits (including 185,081 `HAS_SENSE` links and
  129,459 direct lexical relation links). Definitions are retained only as
  attributed concept descriptions; external identifiers and gloss text are not
  executable facts or rules. The earlier `oewn_noun_cbits.json.gz` noun-only
  artifact remains supported as a compatibility fallback.

  Regenerate with:
  `.venv/bin/python -m eru.knowledge.native_cbit_dataset --database data/knowledge/open_english_wordnet.sqlite3 --output data/knowledge/oewn_cbits.json.gz`.

- `data/knowledge/oewn_noun_cbits.json.gz` is a generated, standalone legacy
  noun-only Eru-native CBit dataset. It contains
  71,864 noun sense concepts, 97,618 lexical-form concepts, and 198,388 CBits
  (including 74,224 direct `IS_A` KIND/EVERY hypernym links). Ambiguous terms
  connect to multiple separate sense concepts. Definitions are retained only
  as attributed concept descriptions; they are not rules or asserted world
  facts. The compressed dataset includes its source attribution and CC BY 4.0
  license, but its runtime loader does not open the WordNet JSON or SQLite
  index. Regenerate with:
  `.venv/bin/python -m eru.knowledge.native_cbit_dataset --database data/knowledge/open_english_wordnet.sqlite3 --output data/knowledge/oewn_noun_cbits.json.gz`.
  The standard `python interactive.py` shell loads this packaged file at
  startup when it is present. Use `base <word>` (for example, `base dog`) to
  inspect matching concepts and their CBits. This native CBit workspace is
  separate from the shell's legacy `teach`/`learn`/`ask` memory; those commands
  do not query or modify the dataset. In the browser developer workbench, use
  the **Native CBit database** card; its first search loads the dataset into a
  separate read-only workspace. The **Base lexicon lookup** card is the
  dictionary lookup and is separate.
- `data/knowledge/conceptnet_en.sqlite3` is an optional indexed local copy of
  every ConceptNet 5.7.0 assertion whose start and end concepts are both
  English. It keeps ConceptNet's canonical assertion and concept URIs, source
  weights, and source metadata. Search is read-only; the browser workbench
  imports only individually selected assertions into the active workspace and
  preserves `DOCUMENT` provenance. Source weights remain metadata, not
  calibrated probabilities. Download the upstream 498 MB compressed TSV:

  ```bash
  curl -fL https://s3.amazonaws.com/conceptnet/downloads/2019/edges/conceptnet-assertions-5.7.0.csv.gz \
    -o data/knowledge/conceptnet-assertions-5.7.0.csv.gz
  .venv/bin/python -m eru.knowledge.conceptnet_base import-tsv \
    --source data/knowledge/conceptnet-assertions-5.7.0.csv.gz
  ```

  The resulting SQLite database is generated locally and excluded from version
  control. ConceptNet data is CC BY-SA 4.0; see
  [third-party notices](../THIRD_PARTY_NOTICES.md) before redistribution.
  Searching this index is separate from the WordNet native-CBit index.

## General-world knowledge\n\n- `eru.knowledge.core.general_knowledge` contains the manually curated\n  `general-world-knowledge-v1` catalog: 316 atomic claims across 14 broad\n  domains. It complements the lexical Open English WordNet dataset rather than\n  duplicating its sense inventory. Import is explicit through\n  `apply_general_knowledge(interface)` and records testimony evidence only; it\n  does not promote claims or activate inference rules. See\n  [the general knowledge guide](GENERAL_KNOWLEDGE.md).\n\n## Model checkpoints

The English-to-CBit translator's paired corpus is documented in
[ENGLISH_TO_CBIT_TRAINING.md](ENGLISH_TO_CBIT_TRAINING.md). It currently has
181,865 controlled synthetic examples in train, validation, and test splits,
plus separate Data1 and Data2 files for sequential training; the generation
rules and limits are documented there.

`eru/neural/checkpoints/` contains checkpoints used by the optional neural
modules. Checkpoint paths are defined in the corresponding model/training
modules, including `eru.neural.training`, `eru.neural.act_model`,
`eru.neural.corpus_seq2seq`, and `eru.neural.eru_to_english_seq2seq`. Preserve
these files unless their consumers and reproducibility requirements have been
checked.

## Local knowledge

`conversation.sqlite` is the default local database for the conversation demo.
It contains `facts` and `negative_facts` tables. It is excluded by `.gitignore`
to reduce the chance of committing local conversation knowledge. Use
`--database PATH` to select a different database.

## Regeneration

Dataset generators generally refuse to overwrite an existing output path.
Follow the output-directory instructions in each generator document and
preserve existing generated artifacts until a replacement has been validated.
