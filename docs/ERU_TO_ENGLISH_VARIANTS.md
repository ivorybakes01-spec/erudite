# Eru → English variants

## Purpose

This dataset adds multiple natural English expressions to the repository's existing
20,000-record Eru semantic corpus. It is additive: the source JSONL files and
`data/eru_semantic_dataset_phase2/` are never modified.

The generated records preserve the source `act`, `reified`, graph, provenance,
identifier, and split. The source English sentence is retained as
`original_english`, while `english_variants` contains validated output variants.

## Schema

```json
{
  "id": "eru-00001",
  "eru_input": {"act": "ASSERTION", "reified": {"form": "single", "statements": []}},
  "english_variants": ["First expression.", "Second expression."],
  "original_english": "Source expression.",
  "semantic_category": "basic_assertions",
  "split": "train",
  "provenance": {"source_file": "eru_01_basic_assertions.jsonl", "source_line": 1},
  "generator_version": "1.0.0",
  "schema_version": "1.0"
}
```

`eru_input` is the structured source record minus its English-only surface field.
It therefore remains suitable as neural-network input. Source identity and split
assignment are retained independently from generated variants.

## Generation

```bash
./.venv/bin/python -m eru.knowledge.core.eru_to_english_variants \
  --source englisheruneural \
  --output data/eru_to_english_variants
```

The output directory must not exist. This prevents accidental canonical corpus
updates and failed runs are not written over prior artifacts.

## Output

- `dataset.jsonl`: all examples
- `splits/train.jsonl`: training examples
- `splits/validation.jsonl` and `splits/val.jsonl`: validation examples
- `splits/test.jsonl`: test examples
- `rejected.jsonl`: records with no usable output
- `manifest.json`: counts, configuration, and limitations
- `generation_report.json`: machine-readable generation summary

## Validation

The generator removes empty strings and exact normalized duplicates. It also
rejects candidate variants that are too similar to an accepted variant. Input
variants never overwrite source records or source splits, and duplicate source
semantics remain in their existing source split.

The implementation is template-driven and deterministic. It does not use an LLM
self-consistency test as proof of correctness, and it does not reverse-parse all
English back to Eru. Conditional and multi-statement records should receive
human review before being used as authoritative training data.

## Known limits

- Variant quality is intentionally limited to safe construction-level
  transformations.
- The source corpus has only one authoritative English surface sentence.
- Unknown predicates are preserved as source text rather than given invented
  definitions.
- No independent general English parser is available, so no claim of complete
  semantic verification is made.
