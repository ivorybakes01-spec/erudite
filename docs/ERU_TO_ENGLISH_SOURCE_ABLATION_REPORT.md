# Eru → English source representation ablation report

## 1. Executive summary

This read-only diagnostic investigated whether the existing serialized Eru source makes semantic learning unnecessarily difficult. Three representations were compared on the same 16 training records for 100 epochs: the existing serialization, a semantic-only canonical serialization, and a compact structural serialization.

**Confirmed findings:**

- The production source is much noisier than `act` and `reified`: it serializes metadata and a complete duplicate of the corpus target.
- Removing metadata and duplicated English target text reduces first-example source length from 297 characters/53 whitespace groups (70 production tokenizer tokens) to 119 characters/27 whitespace groups and 27 production tokenizer tokens for the canonical representation.
- No representation achieved exact teacher-forced or autoregressive sequence memorization on the 16-record probe. Teacher-forced exact sequence accuracy was 0/16 and greedy exact accuracy was 0/16 for all three.
- EOS and punctuation remained learned reliably in all representations.
- The compact representation improved teacher-forced overall token accuracy from 59.05% to 65.71%, and semantic entity/content accuracy from 0 to 2/15 and 2/24. No representation improved exact greedy generation, which remained generic.
- Removing the corpus target can reduce validation loss slightly, from 2.7736 to 2.4888 for canonical serialization, but the difference is not supported as representation superiority by multiple seeds.

**Verdict:** Evidence is suggestive that source simplification may reduce learning difficulty and improve some semantic predictions, but it is not sufficient to establish source simplification as the primary fix. Serialization is likely a contributing limitation. A representation, capacity, or training-methodology change must first be separated from vocabulary, initialization, and chance effects in repeated experiments.

## 2. Existing source representation

### Source construction

Production loading calls `serialize_eru_input(row["eru_input"])`. The serializer recursively:

1. sorts dictionary keys;
2. omits `None` values;
3. emits each key in uppercase with `=` separators;
4. adds `{}` and `[]` structure markers;
5. uppercases string leaf values;
6. emits booleans as `TRUE` or `FALSE`.

The production source tokenizer is `Vocabulary.tokenize()`, based on `[A-Za-z0-9_]+|[^\w\s]`. Therefore punctuation and structure markers remain separate source tokens.

The first training record contains these `eru_input` fields:

```text
act
category
group_id
id
reified
split
target
```

Its semantic information is the assertion action and the nested reified statement. `category`, `id`, `split`, and `target` are record metadata or serialized corpus presentation; the group ID is null and omitted by the serializer.

### Semantic duplication

The `target` field duplicates the meaning of `act` and `reified` in a prose/graph representation:

```text
ACT:
ASSERTION

GRAPH:
(LEILA)-[:IS_A]->(FARMER)

REIFIED:
SUBJECT = LEILA
PREDICATE = IS_A
OBJECT = FARMER
```

The English target is consequently present on the source side as well as the target side. The outer `category`, `id`, and `split` fields add corpus organization rather than claim meaning, while provenance and schema metadata live outside `eru_input` and are not serialized by this path.

### Role of preserved fields

| Element | Representation role | Current production role |
|---|---|---|
| `act` | Assertion operation/act type | Serialized, semantic |
| `reified` | Claim structure and semantic roles | Serialized, semantic |
| subject | Entity/argument identity | Nested under `reified`, semantic |
| predicate | Relation/property identity | Nested under `reified`, semantic |
| object | Entity/property value | Nested under `reified`, semantic |
| `form` / statement list | Structural reification distinction | Serialized, structural |
| `category` | Dataset organization | Serialized, metadata |
| `id` | Record identity | Serialized, metadata |
| `split` | Corpus partition | Serialized, metadata |
| `target` | Corpus Eru textual presentation | Serialized, duplicates semantics |

These roles do not establish that every metadata field is harmless. They demonstrate only that the serializer does not distinguish semantic fields from corpus fields.

## 3. Controlled representations

### A. Existing representation

The existing representation reproduced production `serialize_eru_input(row["eru_input"])` exactly. It was the no-change baseline and retained metadata and target duplication.

### B. Canonical semantic representation

The canonical representation serialized only:

```text
{ act: row["eru_input"]["act"], reified: row["eru_input"]["reified"] }
```

It used the production structure-preserving serializer, retaining nested dictionaries, statement lists, entity identity, predicate identity, operators and structural keys while removing record-level metadata and duplicated target presentation.

### C. Minimal structural representation

The minimal representation emitted sorted keys and nested values as compact labels, for example:

```text
ACT:ASSERTION REIFIED:FORM:SINGLE
STATEMENTS:ITEM1:OBJECT:FARMER
PREDICATE:IS_A SUBJECT:LEILA
```

This representation retained act, reified structure, statement list order, nested field labels, predicate identity and entity values. It did not invent or remove an Eru semantic distinction.

**Metric caution:** The experimental harness reported whitespace split count rather than production tokenizer count for the minimal source. Its reported mean of five whitespace groups is not five production tokens. Using `tokenize()`, the first minimal source contains 21 tokens; across the 16-record probe it is shorter than canonical/production in characters and semantic field count but should not be treated as a five-token source.

## 4. Methodology

The isolated experiment used:

- 16 corpus-order training records;
- 16 corpus-order validation records;
- the existing attentional bidirectional-GRU architecture;
- existing source and target vocabularies;
- existing attention, decoder, loss, batch, and greedy-decoding code;
- model dimension 32 and hidden dimension 16;
- AdamW learning rate 0.003;
- batch size 16;
- seed 1729;
- 100 training epochs;
- restoration of the minimum-validation model state;
- temporary `/tmp` artifacts only;
- teacher-forced and greedy measurements on the same training records.

The source vocabulary differed by representation and consequently model initialization differed in embedding dimensions or random draws. Thus the experiment controlled architecture and training settings but not vocabulary and initialization exactly.

## 5. Quantitative results

### Loss and memorization

| Representation | Source chars | Source production tokens, first example | Source vocab | Final train loss | Min validation loss | Teacher tokens | Entity | Content | EOS | TF exact | Greedy exact |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Existing | 296.625 mean | 70 | 89 | 0.04135 | 2.77359, epoch 37 | 62/105 = 59.05% | 0/15 | 0/24 | 16/16 | 0/16 | 0/16 |
| Canonical | 118.875 mean | 27 | 59 | 0.03359 | 2.48880, epoch 35 | 60/105 = 57.14% | 0/15 | 0/24 | 16/16 | 0/16 | 0/16 |
| Minimal | 94.875 mean | 21 | 56 | 0.04964 | 2.62989, epoch 42 | 69/105 = 65.71% | 2/15 = 13.33% | 2/24 = 8.33% | 16/16 | 0/16 | 0/16 |

The canonical mean validation result improved by 0.2848 relative to existing, but canonical teacher-forced overall accuracy was slightly lower. This rules out validation loss as proof of semantic improvement.

### Per-position accuracy

| Representation | Position 1 | Position 2 | Position 3 | Position 4 | Position 5 | Position 6 | Positions 7–8 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Existing | 75.0% | 6.25% | 81.25% | 18.75% | 68.75% | 81.25% | 100% |
| Canonical | 75.0% | 6.25% | 75.0% | 18.75% | 62.5% | 81.25% | 100% |
| Minimal | 75.0% | 25.0% | 93.75% | 25.0% | 75.0% | 81.25% | 100% |

Positions 1–6 had 16 contributing examples; positions 7–8 had 6 and 3 respectively.

The compact representation improved positions 2 and 3 substantially. Content improvements remain sparse, and its positions 4–5 are still far below reliable memorization.

### Structural categories

| Representation | Entity/reference | Predicate/content | Punctuation | EOS |
|---|---:|---:|---:|---:|
| Existing | 0/15 = 0% | 0/24 = 0% | 16/16 = 100% | 16/16 = 100% |
| Canonical | 0/15 = 0% | 0/24 = 0% | 16/16 = 100% | 16/16 = 100% |
| Minimal | 2/15 = 13.33% | 2/24 = 8.33% | 16/16 = 100% | 16/16 = 100% |

There was no structural/operator category measured in the experimental harness separate from the entity/content/other buckets. Both existing and canonical retained fully learnable punctuation/EOS behavior.

## 6. Representative predictions

All representations converged to generic outputs. The table shows the first six experiment predictions.

| ID | Reference | Existing teacher / greedy | Canonical teacher / greedy | Minimal teacher / greedy |
|---|---|---|---|---|
| eru-00001 | Leila is a farmer. | `The is a..` / `The is a.` | `The is a..` / `The is a.` | `The is a..` / `The lesson is a.` |
| eru-00002 | The key is dry. | `The is is a.` / `The is a.` | `The is is a.` / `The is a.` | `The lesson is a.` / `The lesson is a.` |
| eru-00003 | The wall is safe. | `The is is a.` / `The is a.` | `The is is a.` / `The is a.` | `The lesson is a.` / `The lesson is a.` |
| eru-00004 | The cat is behind the shelf. | `The is is a the..` / `The is a.` | `The is is a...` / `The is a.` | `The key is a the..` / `The key is a.` |
| eru-00005 | The truck is blue. | `The is is a.` / `The is a.` | `The is is a.` / `The is a.` | `The lesson is a.` / `The lesson is a.` |
| eru-00006 | Sam likes the eagle. | `The is the..` / `The is a.` | `The is the..` / `The is a.` | `The is the..` / `The lesson is a.` |

These outputs demonstrate that semantic gains are small and do not translate into sequence generation.

## 7. Interpretation

### Shorter sequences

Canonical and minimal sources shorten the first record from 70 production tokens to 27 and 21 production tokens. This likely reduced encoder burden and helped some structural/content token predictions in aggregate. However, minimal accuracy also could reflect differences in serialization tokenization rather than purely sequence length.

### Removed metadata

The canonical source removes category, ID, split and target text. The canonical validation minimum improved, while canonical semantic entity/content accuracy did not improve. This supports a validation-effect interpretation, not conclusive proof that metadata removal teaches semantic alignment.

### Removed duplication

Canonical serialization does remove the English target duplication. Its validation loss improvement is compatible with removing a strong source-target leakage/noise pattern. Yet the result remains insufficient because teacher-forced semantic accuracy did not improve and a single experiment lacks repeated-seed confirmation.

### Vocabulary and initialization

The three source vocabularies were 89, 59 and 56 tokens. The target vocabulary and architecture were held fixed, but source vocabulary dimensions differed. Random initialization was seeded identically before model construction, but the random streams are nevertheless consumed differently by differently-sized embeddings. The compact result therefore cannot be attributed exclusively to representation.

### Chance and scale

One seed and 16 records are especially sensitive to initialization and optimization trajectories. The small improvements in compact content/entity accuracy are suggestive but not statistically reliable. In the same run, minimal produces two semantic successes, while exact sequence correctness remains zero.

## 8. Diagnosis classification

- **Confirmed:** Existing serialization includes metadata and duplicate corpus target text.
- **Confirmed:** Canonical/compact representations reduce source length and source vocabulary.
- **Confirmed:** All representations fail exact teacher-forced and greedy memorization.
- **Confirmed:** Compact representation improves teacher-forced token and limited semantic categories in this single run.
- **Confirmed:** EOS and punctuation are consistently learned.
- **Suspected:** Metadata/duplicate target text can make source-target learning harder.
- **Suspected:** Compact labels improve short-run optimization for selected semantic tokens.
- **Not demonstrated:** Any representation solves translation or autoregressive generation.
- **Not demonstrated:** Canonical source is a robust improvement across seeds.
- **Not demonstrated:** Source simplification alone is the primary cause of the translation failure.

## 9. Limitations

- Single seed and tiny training set.
- No held-out or full-corpus generalization evaluation.
- Different source embeddings and random initialization dimensions.
- Controlled source vocabularies were not frozen or padded to a common vocabulary.
- The compact run's reported source whitespace length was not the production-token length.
- Semantic categories were heuristic and operator/structural content was not reported separately in the harness.
- The greedy implementation was a local equivalent used for output collection; production greedy decoding was covered separately.
- Best-validation checkpoints were compared, not final epoch states.
- The first 16 records are not representative of the complete 69,708-example corpus.

## 10. Recommendation

**Source simplification has suggestive but not conclusive experimental support.** The evidence supports reducing metadata and duplicate serialized target text in future controlled work. It does not currently justify treating canonicalization as proven superior or implementing it without further experiments.

Next investigation should:

1. repeat existing/canonical/minimal conditions over several seeds;
2. hold a common source token vocabulary or use matched embedding dimensions;
3. report production tokenizer lengths in every result;
4. stratify by semantic category and independently measure structural/operator tokens;
5. expand to 32–64 unique records and include held-out validation;
6. compare best-validation and fixed-epoch checkpoints;
7. test whether canonical gains survive matched initialization;
8. avoid exact-sequence claims unless teacher-forced and greedy metrics both improve.

If repeated canonical/compact runs consistently improve semantic token prediction without changing vocabulary effects, source simplification is supported and should precede architecture changes. If gains disappear under repeated, matched-vocabulary runs, attention should shift toward capacity, optimization exposure, target alignment, or autoregressive training rather than serialization.

The current evidence is therefore best summarized as: **Eru source serialization may add unnecessary learning difficulty, but this small ablation does not establish that semantic extraction itself is the sole or dominant failure mode.**
