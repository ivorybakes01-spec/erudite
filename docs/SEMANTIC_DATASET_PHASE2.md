# Eru semantic dataset: Phase 2 generation

Phase 2 creates a reproducible 20,000-record corpus using the Phase 1
`DatasetRecord`, `SemanticExpression`, graph projection, reified statement,
grader, and split implementation. Importing either dataset module does not
generate data or write files.

## Generate

From the project root, choose a **new output directory** (the generator refuses
to overwrite any path that already exists):

```bash
./.venv/bin/python -m eru.knowledge.core.semantic_dataset_generation \
  --output data/eru_semantic_dataset_phase2 \
  --count 20000 \
  --seed 0 \
  --validation-ratio 0.2 \
  --test-ratio 0.2
```

The Python API is also explicit:

```python
from eru.knowledge.core.semantic_dataset_generation import (
    GenerationConfig,
    write_phase2_dataset,
)

result = write_phase2_dataset(
    "data/eru_semantic_dataset_phase2",
    GenerationConfig(target_examples=20_000, seed=0),
)
print(result.manifest["audit"])
```

The older in-memory helper remains available as
`generate_phase2_dataset(target_examples=20_000, seed=0)`. It validates and
returns records but does not write files.

## Output files

- `dataset.jsonl`: all records with a `SPLIT` field.
- `splits/train.jsonl`, `splits/validation.jsonl`, `splits/test.jsonl`:
  corresponding subsets, serialized in the Phase 1 record format.
- `manifest.json`: schema and generator versions, configuration/seed, counts,
  audit and rejection summaries, split sizes, limitations, and SHA-256 hashes.

Every record's `NOTES` field contains JSON generation metadata:
`category`, `template_id`, `generation_rule`, `generator_version`,
`schema_version`, and `seed`. This is audit metadata, not semantic content.

## Distribution and generated constructions

The repository did not contain a separate authoritative dataset-generation
specification. The act distribution therefore preserves the prior explicit
generator allocation rather than inventing a new one:

| Communicative act | Count | Share |
|---|---:|---:|
| ASSERTION | 10,000 | 50% |
| QUESTION | 6,000 | 30% |
| COMMAND | 3,000 | 15% |
| OTHER | 1,000 | 5% |

The generated run uses the following documented subcategory mix. These
subcategory quotas are implementation choices to provide structural coverage;
they are not claimed as requirements from the unavailable standalone original
specification.

| Category | Examples |
|---|---:|
| Simple assertions | 2,000 |
| Negated propositions | 1,200 |
| Proposition-level modality | 1,000 |
| Ordered n-ary `GIVES` | 1,000 |
| `AND` / `OR` compositions | 1,800 |
| Attitude statements | 1,600 |
| Temporal statements | 900 |
| Explicit ambiguity | 500 |
| Yes/no questions (including ability questions) | 3,000 |
| Subject-variable questions | 1,000 |
| Object-variable questions | 1,000 |
| Location-variable questions | 1,000 |
| Commands | 3,000 |
| Formulaic greetings (`OTHER`) | 1,000 |

Commands use direct and polite forms with an explicit named addressee. `OTHER`
is restricted to formulaic greetings whose meaning is represented by `GREET`.

Templates use curated, type-compatible lexical lists and map each surface form
to a known Phase 1 operator. Ambiguous examples use a fixed “with” attachment
pattern and list both graph-compatible readings. Templates do not generate
conditionals: the Phase 1 operator vocabulary does not currently include an
`IF` construction. Other constructions without a reliable template are
intentionally omitted.

## Reproducibility and validation

Generation ordering uses a SHA-256-derived order from the configuration seed.
No wall-clock time or platform-dependent random state is stored in the corpus.
The same generator/schema versions, configuration, and seed yield identical
record order and serialized output. The manifest contains hashes of the
combined and split JSONL files.

Before writing, generation validates each selected record against Phase 1,
checks the grader's self-match, checks the required generation metadata, and
rejects duplicate IDs or exact English sentences. Rejected candidates and
validation failures are counted with reasons; the manifest records zero when
none occurred. Split grouping uses the Phase 1 union-find implementation:
canonical semantic content and shared `paraphrase_group` identifiers stay
together. The pipeline then reports and enforces zero cross-split equivalence
and paraphrase-family violations. Split sizes can vary from the requested
ratios when grouped families are indivisible.

The audit reports exact surface duplicates separately from semantic-content
duplicates. Intentional surface paraphrases (especially greetings) can share
one semantic group; these are kept in the same split, not silently counted as
new meanings.

## Generated artifact (seed 0)

The generated output in
[data/eru_semantic_dataset_phase2](../data/eru_semantic_dataset_phase2/)
contains exactly 20,000 examples. Its manifest records 20,000 structurally
valid examples, zero rejected examples, zero duplicate IDs, zero duplicate
English sentences, 16,431 semantic-content groups, and 3,569 additional
semantic-equivalent examples. The group-aware split contains 12,000 train,
4,000 validation, and 4,000 test records. Both cross-split equivalence and
explicit paraphrase-family violation counts are zero.

An independent read-back parsed and Phase 1-validated all 20,000 combined
JSONL records, checked each split assignment, reproduced the combined-file
SHA-256 from the manifest, and regenerated the same SHA-256 from the recorded
configuration and seed.

## Quality limits

All records are structurally validated and their graph/reified forms are
checked by Phase 1. Generation templates have been inspected and map
deterministically to their annotations, but this is **not** independent
English-to-semantics verification: Eru has no general English parser or
human review of all 20,000 generated sentences. Plausible lexical combinations
can still be pragmatically odd, and the audit must not be interpreted as proof
that every generated sentence is semantically perfect.

Splitting prevents leakage of canonical-equivalent records and explicitly
grouped paraphrases. It does not hold out every lexical item or template, so
the test split alone does not establish broad compositional generalization.
Generated records are synthetic controlled examples, not claims about the
real world. The `GIVES` argument positions are ordered but do not yet have
schema-level named semantic roles.
