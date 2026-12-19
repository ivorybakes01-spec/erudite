# Eru → English controlled serialization factorial ablation

## 1. Executive summary

A controlled 2×2 experiment separated source **content** (full production Eru record versus `act + reified` only) from **serialization format** (production-style braces/equal signs versus compact labeled delimiters).

The five seed results indicate that compact syntax helps, especially when combined with semantic-only content:

| Condition | Content | Format | TF token accuracy | Entity | Content | Greedy exact |
|---|---|---|---:|---:|---:|---:|
| A | Full | Production | 49.31 ± 7.94% | 11.52 ± 7.02% | 20.44 ± 12.44% | 0 |
| B | Full | Compact | 50.50 ± 9.59% | 13.33 ± 11.91% | 22.67 ± 15.55% | 0.83 ± 1.02% |
| C | Semantic | Production | 48.47 ± 8.02% | 9.70 ± 7.99% | 20.89 ± 13.00% | 0 |
| D | Semantic | Compact | 55.79 ± 6.89% | 20.00 ± 5.28% | 27.56 ± 13.88% | 0.83 ± 1.02% |

The main result is a **content×format interaction**. Compact serialization alone did little in the full-content comparison: A→B improved teacher-forced token accuracy only 1.19 percentage points and the result had a high standard deviation. Semantic compact D improved teacher-forced accuracy by 7.32 points relative to semantic production C. The semantic-versus-full effect was weak or negative with production formatting (A→C: −0.84 points) but positive with compact formatting (B→D: +5.29 points).

This supports a qualified conclusion: compact syntax is associated with the improvement, but compact formatting appears most effective when it also removes noisy metadata/duplicated target text. It is not evidence that syntax alone universally improves the model.

## 2. Previous implementation and artifacts inspected

The prior experiment used:

- `/tmp/eru_source_ablation.py`
- `/tmp/eru_source_ablation_results.json`
- `/tmp/matched_ablation.py`
- `/tmp/matched_ablation_results.json`
- [ERU_TO_ENGLISH_SOURCE_ABLATION_REPORT.md](ERU_TO_ENGLISH_SOURCE_ABLATION_REPORT.md)
- [ERU_TO_ENGLISH_MATCHED_VOCAB_MULTI_SEED_REPORT.md](ERU_TO_ENGLISH_MATCHED_VOCAB_MULTI_SEED_REPORT.md)

Production dataset loading is in [eru_to_english_seq2seq.py](../eru/neural/eru_to_english_seq2seq.py). It serializes the complete `eru_input` dictionary through `serialize_eru_input()` before batching. `make_batch()` remains unchanged, and teacher-forced predictions and production `greedy_decode()` are unchanged.

Important prior confound identified and corrected here:

- The earlier one-seed representations used separate source vocabularies and source embedding shapes.
- The earlier local greedy loop did not call production `greedy_decode()`.
- Only five prior seeds were added to the matched experiment, while the current factorial uses those same five seeds and production decoding.

## 3. Four representations

### A. Full content, production style

Exactly preserves production `eru_input` and uses production formatting:

```text
{ ACT = ASSERTION CATEGORY = BASIC ASSERTIONS ID = ERU-00001 REIFIED = { FORM = SINGLE STATEMENTS = [ { OBJECT = FARMER PREDICATE = IS_A SUBJECT = LEILA } ] } SPLIT = TRAIN TARGET = ACT:
ASSERTION

GRAPH:
(LEILA)-[:IS_A]->(FARMER)

REIFIED:
SUBJECT = LEILA
PREDICATE = IS_A
OBJECT = FARMER } }
```

This includes `category`, `id`, `split`, and the duplicated corpus `target`.

### B. Full content, compact style

Retains every field from the production `eru_input`, including metadata and duplicated target text, but emits compact sorted key labels:

```text
ACT:ASSERTION CATEGORY:BASIC ASSERTIONS ID:ERU-00001
REIFIED:FORM:SINGLE STATEMENTS:ITEM1:OBJECT:FARMER
PREDICATE:IS_A SUBJECT:LEILA SPLIT:TRAIN
TARGET:ACT: ASSERTION ...
```

### C. Semantic-only, production style

Serializes only:

```python
{"act": input["act"], "reified": input["reified"]}
```

Example:

```text
{ ACT = ASSERTION REIFIED = { FORM = SINGLE STATEMENTS = [ { OBJECT = FARMER PREDICATE = IS_A SUBJECT = LEILA } ] } }
```

### D. Semantic-only, compact style

```text
ACT:ASSERTION REIFIED:FORM:SINGLE
STATEMENTS:ITEM1:OBJECT:FARMER PREDICATE:IS_A SUBJECT:LEILA
```

## 4. Semantic equivalence and data integrity

`act` and `reified` are exactly preserved between A and B, and between C and D. Compact full retains all production dictionary fields and list entries; null-valued fields omitted by production serialization are also omitted by compact serialization. Compact uses sorted dictionary keys and positional `ITEMn` labels, so lists preserve order.

Nested structures, subjects, objects, predicates, reified propositions, form markers, negation and modality remain represented in the same data object. Conditions C and D remove:

- `category`: corpus organization, not claim meaning;
- `id`: record identifier, not claim meaning;
- `split`: partition identifier, not claim meaning;
- `target`: redundant reified graph/English presentation; this duplicates semantic fields and supplies source-side text that is also the training target for translation.

Other top-level metadata outside `eru_input`, such as provenance, generator and schema versions, was already excluded by production loading and remains excluded from all four conditions.

The experiment used only production `split=train` records for training and production `split=val` records for validation. Record IDs were disjoint and no underlying record crossed the train/validation split. All four conditions used the same selected records and same first English target variant.

## 5. Experimental controls

- Architecture: production `AttentionalGRU`.
- Source vocabulary: one shared combined vocabulary for all four conditions.
- Target vocabulary: shared across conditions and seeds.
- Model dimensions: 32 encoder/decoder model, 16 hidden.
- Optimizer: AdamW, learning rate 0.003.
- Batch size: 16; 60 epochs for the main run.
- Dropout: 0.1.
- Gradient clipping: global norm 1.0.
- Seeds: `1729`, `2718`, `31415`, `4242`, `8675309`.
- Initialization: same seed and tensor shapes are used before training each condition, so source and target parameter shapes match exactly. Token meanings still differ, and remain a representational distinction.
- Decoding: production `greedy_decode()`.
- Checkpoints: temporary only, `/tmp/factorial_ablation_results.json`.

### Shared vocabulary statistics

| Item | Value |
|---|---:|
| Shared source vocabulary | 281 |
| Target vocabulary | 182 |
| Experimental source strings | train + validation × four conditions |
| Unknown source tokens in the subset | 0 |

The exact vocabulary size is coincidentally retained from the previous matched experiment because the same 48/16 subset and first-variant targets were used.

## 6. Source statistics and padding

| Condition | Mean characters | Median characters | Mean production tokens | Median production tokens |
|---|---:|---:|---:|---:|
| A full production | 378.69 | 350 | 85.00 | 80 |
| B full compact | 420.02 | 378 | 85.00 | 80 |
| C semantic production | 156.25 | 146 | 35.29 | 32 |
| D semantic compact | 127.50 | 119 | 28.96 | 26 |

Compact full (B) is character-longer than production full (A) in this implementation because key labels are not required to surround nested values and compact colons replace braces without removing target text. This is useful evidence that its token count—not raw character count—is the clean serialization comparison.

## 7. Results by seed

| Condition | Seed | TF token | TF exact | Greedy exact | Entity | Content | Grammar | Punctuation | EOS | Best val loss |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 1729 | 42.33% | 0 | 0 | 12.12% | 8.89% | 53.44% | 82.00% | 100% | 3.890 |
| A | 2718 | 58.91% | 0 | 0 | 21.21% | 35.56% | 76.34% | 94.00% | 100% | 3.759 |
| A | 31415 | 46.04% | 0 | 0 | 9.09% | 13.33% | 59.54% | 82.00% | 100% | 3.861 |
| A | 4242 | 40.59% | 0 | 0 | 0.00% | 8.89% | 51.15% | 82.00% | 100% | 3.901 |
| A | 8675309 | 58.66% | 0 | 0 | 15.15% | 35.56% | 76.34% | 94.00% | 100% | 3.767 |
| B | 1729 | 42.18% | 0 | 0 | 7.58% | 8.89% | 56.49% | 82.00% | 100% | 3.896 |
| B | 2718 | 62.87% | 0 | 0 | 27.27% | 44.44% | 73.28% | 94.00% | 100% | 3.733 |
| B | 31415 | 51.49% | 0 | 0 | 7.58% | 17.78% | 65.65% | 82.00% | 100% | 3.844 |
| B | 4242 | 40.10% | 0 | 1 | 3.03% | 4.44% | 51.15% | 82.00% | 95.83% | 3.859 |
| B | 8675309 | 55.94% | 0 | 1 | 21.21% | 37.78% | 76.34% | 94.00% | 91.67% | 3.800 |
| C | 1729 | 49.26% | 0 | 0 | 16.67% | 13.33% | 64.89% | 82.00% | 95.83% | 3.890 |
| C | 2718 | 57.67% | 0 | 0 | 16.67% | 37.78% | 76.34% | 94.00% | 100% | 3.785 |
| C | 31415 | 38.12% | 0 | 0 | 0.00% | 8.89% | 48.09% | 82.00% | 100% | 3.870 |
| C | 4242 | 40.59% | 0 | 0 | 0.00% | 8.89% | 50.38% | 82.00% | 100% | 3.872 |
| C | 8675309 | 56.68% | 0 | 0 | 15.15% | 35.56% | 69.47% | 94.00% | 100% | 3.768 |
| D | 1729 | 45.30% | 0 | 0 | 13.33% | 8.89% | 61.07% | 82.00% | 100% | 3.891 |
| D | 2718 | 61.14% | 0 | 0 | 26.67% | 35.56% | 77.10% | 94.00% | 100% | 3.701 |
| D | 31415 | 52.48% | 0 | 0 | 20.00% | 13.33% | 67.94% | 82.00% | 100% | 3.830 |
| D | 4242 | 65.10% | 1 | 1 | 30.00% | 44.44% | 83.97% | 94.00% | 100% | 3.749 |
| D | 8675309 | 54.95% | 0 | 1 | 20.00% | 35.56% | 71.76% | 94.00% | 100% | 3.874 |

Exactly one teacher-forced sequence was reproduced across the 240 main-condition evaluation instances. Exactly one greedy sequence was reproduced in each of B and D, so there was one exact greedy sequence in each of those aggregate seed populations (1/48 = 0.0208 per run, mean across runs = 0.0083 across 240 instances).

## 8. Aggregate and factorial effects

| Factor comparison | TF-token mean difference |
|---|---:|
| A→B: format, full content | +1.19 points |
| C→D: format, semantic content | +7.32 points |
| A→C: content, production format | −0.84 points |
| B→D: content, compact format | +5.29 points |
| Serialization×content interaction | **+6.13 percentage-point interaction estimate** |

Interaction estimate is `(D-C) − (B-A)` = `7.32 − 1.19 = +6.13` points.

Aggregate validation loss:

| Condition | Final train loss mean ± SD | Best validation loss mean ± SD |
|---|---:|---:|
| A | 0.4725 ± 0.0398 | 3.8357 ± 0.0607 |
| B | 0.4345 ± 0.0482 | 3.8265 ± 0.0539 |
| C | 0.4912 ± 0.0525 | 3.8370 ± 0.0501 |
| D | 0.4128 ± 0.0254 | 3.8089 ± 0.0730 |

D had the lowest mean final training and validation loss, but validation ranges overlapped considerably.

## 9. Tiny memorization benchmark

The 16-record benchmark used the same architecture, shared vocabulary, targets, learning rate, batch size and first 16 records of the main training subset. It compared A and D in seeds 1729, 2718, and 31415.

| Condition | Seed | Final train loss | TF token | TF exact | Greedy exact |
|---|---|---:|---:|---:|---:|
| A | 1729 | 0.0840 | 100% | 16/16 | 16/16 |
| A | 2718 | 0.1233 | 100% | 16/16 | 16/16 |
| A | 31415 | 0.0993 | 100% | 16/16 | 16/16 |
| D | 1729 | 0.0707 | 100% | 16/16 | 16/16 |
| D | 2718 | 0.1410 | 99.12% | 15/16 | 14/16 |
| D | 31415 | 0.0583 | 100% | 16/16 | 16/16 |

Both representations can memorize the tiny mapping. This benchmark does not establish generalization. D was slightly worse in seed 2718, so compact semantic serialization did not uniformly improve memorization.

## 10. Representative outputs

Seed 4242, training examples:

| Condition | Input/reference | Generated |
|---|---|---|
| A | Leila is a farmer. | `The results the book.` |
| B | Leila is a farmer. | `The results support the book.` |
| C | Leila is a farmer. | `The results the book.` |
| D | Leila is a farmer. | `The results support the roof is a.` |

For the second basic assertion:

| Condition | Reference | Generated |
|---|---|---|
| A | The key is dry. | `The results the book.` |
| B | The key is dry. | `The results support the book.` |
| C | The key is dry. | `The results support the book.` |
| D | The key is dry. | `The results support the office.` |

For the third basic assertion:

| Condition | Reference | Generated |
|---|---|---|
| A | The wall is safe. | `The results the book.` |
| B | The wall is safe. | `The results support the book.` |
| C | The wall is safe. | `The results support the book.` |
| D | The wall is safe. | `The results support the package.` |

These are grammatical-function fragments, not meaningful translations tied to the four source records. Compact conditions sometimes choose less generic words, but not source-specific words that match the references.

## 11. Answers to the seven experimental questions

1. **Does compact serialization improve with source content held constant?** It produced a small non-significant improvement with full content and a repeated larger improvement with semantic-only content. Compact syntax is supported, most strongly when noise is removed.
2. **Does removing metadata/duplicate target text improve with serialization held constant?** Production-style removal had no overall benefit. Compact removal improved teacher-forced accuracy by 5.29 points. The interaction prevents a serialization-only interpretation.
3. **Are effects consistent across seeds?** D exceeded C in every seed. Compact B exceeded A in three seeds and lost slightly in two. Thus semantic compact improvement was consistent, format-only improvement was not.
4. **Is there an interaction?** Confirmed: compact improvement was substantially larger after metadata and duplicate text were removed; estimated interaction +6.13 points.
5. **Does compact improve entity/content prediction specifically?** With semantic compact D, entity accuracy improved versus C/A/B and content accuracy improved versus each mean. This is supported across seeds, though variation remains substantial.
6. **Does teacher-forced improvement reach free-running generation?** No reliable generalization occurred. D produced only one exact teacher-forced and one exact greedy record in aggregate seed totals; the improvement remained mainly in token prediction.
7. **Does any condition produce meaningfully better translations?** No. All four still produced generic or partially generic outputs, and semantic generation remained unresolved.

## 12. Limitations

- Main subset: 48 train and 16 validation records, three/four category selection limitations.
- First English variant only for each record.
- 60 epochs is not the 100 epochs used by some prior memorization diagnostics.
- Five seeds demonstrate consistency but not full distributional certainty.
- The compact-full condition is longer in characters than compact-semantic; character length and syntax co-vary in that comparison.
- Metrics rely on fixed entity/content/grammar token lists and may classify inflected forms inconsistently.
- Exact sequence success in B/D is sparse and cannot establish superior generation.
- Best-validation checkpoints are different epochs; fixed-epoch comparisons were not included.
- EOS rate occasionally differed from 100% across B/C; aggregate standard deviations remain small.
- Tiny benchmark used only A and D and only 3 seeds, as requested in priority order.

## 13. Conclusions by evidence class

### Confirmed

- All four representations preserve the same underlying records and same split membership.
- A/B preserve full `eru_input`; C/D preserve only `act/reified`.
- A combined shared source vocabulary had 281 entries and zero experimental unknown tokens.
- C/D remove only nonsemantic corpus fields from the production source.
- Exact sequence reproduction remained near zero at 48 records.
- EOS and punctuation were learned reasonably across all conditions.

### Supported by repeated evidence

- D consistently outperformed C in teacher-forced accuracy.
- Compact semantic serialization improved entity and semantic-content prediction relative to production semantic style in aggregate.
- Compact and semantic-only effects interact.

### Suggestive

- Compact syntax may help because it avoids verbose structural punctuation, but this has not been isolated cleanly in the full-content case.
- Source simplification may be useful only after meaningfully reducing source length or redundant fields.
- The best next candidate is a clean compact semantic representation rather than production compact full.

### Not demonstrated

- Any condition demonstrates semantically reliable generation.
- Compact syntax alone explains prior minimal improvement.
- Removing metadata alone improves production-style representation.
- Source representation alone solves autoregressive error.
- A production implementation change is now justified.

## 14. Recommendation

Do **not implement any representation in production yet**. The strongest measured candidate is D, but its 48-record advantage remains mostly a teacher-forced token-level effect and only marginally reaches exact generation.

Next experiment:

1. Run A, C, and D at 100 epochs with additional seeds.
2. Construct compact syntax variants with identical source-token counts or normalized padding to isolate syntax from sequence length.
3. Compare fixed-epoch checkpoints rather than best-validation checkpoints.
4. Add held-out semantic category and unseen entity/predicate groups.
5. Measure an aligned entity/predicate classifier independently of target token classification.
6. If D remains superior on held-out teacher-forced semantic tokens without initialization or length artifacts, then move to capacity/training-methodology experiments with a production representation candidate already isolated.

Temporary artifacts: `/tmp/factorial_ablation.py` and `/tmp/factorial_ablation_results.json`. No production source, dataset, tokenizer, or checkpoint was modified.
