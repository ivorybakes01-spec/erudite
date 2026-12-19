# Eru → English matched-vocabulary multi-seed representation report

## 1. Executive summary

This isolated experiment tested whether source simplification remains beneficial after controlling for source vocabulary size and model dimensions across five seeds. The answer is **not conclusively**: compact serialization showed repeated improvements in teacher-forced and some semantic metrics, but exact memorization remained near zero and differences from the existing/canonical representations were confounded with serialization-specific tokenization and individual outcomes.

Confirmed or repeatedly supported findings:

- A shared source vocabulary of 281 tokens represented all existing, canonical, and minimal source variants. Unknown source tokens were zero in the 48-record experimental subset.
- All conditions used the same source embedding dimensions, target vocabulary (182 tokens), architecture, dimensions, optimizer, and per-seed initialization shape.
- Compact serialization improved mean teacher-forced token accuracy from 49.31% (existing) and 48.47% (canonical) to 55.79%.
- Compact serialization improved mean entity accuracy to 22.0% versus 12.67% existing and 10.67% canonical. Content accuracy improved to 27.56% versus 20.44% existing and 20.89% canonical.
- These improvements were supported in four or five seeds, but exact sequence accuracy stayed effectively zero.
- EOS prediction was approximately or exactly 100% in every condition. Punctuation accuracy was similar across representations (87.6% mean in all three).
- Validation loss was slightly better for compact (3.8089) than existing/canonical (3.8357/3.8370), but the difference was small relative to seed variation and did not reliably separate semantic quality from chance.
- A separate 16-record teacher-forced benchmark fully memorized the subset in three seeds, including 100% teacher-forced exact accuracy and 100% greedy exact accuracy. Thus the smaller architecture can memorize very small mappings when trained to convergence under these conditions.

## 2. Previous experiment verification

The previous `/tmp/eru_source_ablation.py` used production serialization, canonical `act + reified`, and compact `act/reified` serializers. It built a separate source vocabulary for each representation and initialized a differently-sized source embedding. It also used an isolated local greedy loop that fed the same generic decoder transitions as production, but implemented stopping and feedback separately rather than calling `greedy_decode()`.

This yielded vocabulary, embedding-size, and initialization differences in addition to representation. The current experiment corrects all three experimental deficiencies:

- one combined 281-token source vocabulary;
- identical source embedding shape;
- identical model parameter shape;
- production `greedy_decode()` for generation;
- five independent seeds;
- a larger 48-record training subset.

## 3. Dataset and matched vocabulary

### Subset selection

The training subset contained 48 records: four from each of 12 available semantic categories. The validation subset contained 16 records selected across 12 available categories.

Training categories:

```text
basic_assertions: 4
question: 4
command: 4
multi_statement: 4
negation: 4
temporal: 4
modal: 4
attitude: 4
attribution: 4
context: 4
conditional: 4
adversarial/minimal_pairs: 4
```

Validation categories included five basic assertions and one record from each of the remaining represented categories.

### Vocabulary verification

| Item | Value |
|---|---:|
| Shared source vocabulary size | 281 |
| Target vocabulary size | 182 |
| Experimental source strings | train + validation × three representations |
| Source UNK tokens in the experimental subset | 0 |
| Source padding fraction reported by source statistics | 0% |

All tokens appearing in all three representations were present in the shared vocabulary. Padding was not introduced because these source batches contained no padding in the reported subset-length calculation; unknown and padding handling remained the production IDs.

All representations retained `act`, nested statement structure, predicate identity, subject/object identity, list structure, and structural labels. Existing retained metadata and duplicate corpus target text; canonical removed those fields; compact used label/value delimiters instead of production braces and `=` structure.

## 4. Source statistics

| Representation | Mean chars | Median chars | Mean production tokens | Median production tokens | Source vocab | UNK |
|---|---:|---:|---:|---:|---:|---:|
| Existing | 378.69 | 350 | 86.96 | 81 | 281 shared | 0 |
| Canonical | 156.25 | 146 | 35.29 | 32 | 281 shared | 0 |
| Minimal | 127.50 | 119 | 28.96 | 26 | 281 shared | 0 |

The existing source is 2.42× the mean character length of canonical and 2.97× the minimal mean character length. Canonical is approximately 2.46× the production-token count of minimal in this subset.

## 5. Per-seed and aggregate training metrics

### Teacher-forced and semantic accuracy

| Representation | Seed | TF token | TF exact /48 | Auto exact /48 | Entity | Content | Grammar | Punctuation | EOS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Existing | 1729 | 42.33% | 0 | 0 | 13.33% | 8.89% | 53.44% | 82.00% | 100% |
| Existing | 2718 | 58.91% | 0 | 0 | 23.33% | 35.56% | 76.34% | 94.00% | 100% |
| Existing | 31415 | 46.04% | 0 | 0 | 10.00% | 13.33% | 59.54% | 82.00% | 100% |
| Existing | 4242 | 40.59% | 0 | 0 | 0.00% | 8.89% | 51.15% | 82.00% | 100% |
| Existing | 8675309 | 58.66% | 0 | 0 | 16.67% | 35.56% | 76.34% | 94.00% | 100% |
| Canonical | 1729 | 49.26% | 0 | 0 | 16.67% | 13.33% | 64.89% | 82.00% | 95.83% |
| Canonical | 2718 | 57.67% | 0 | 0 | 16.67% | 37.78% | 76.34% | 94.00% | 100% |
| Canonical | 31415 | 38.12% | 0 | 0 | 0.00% | 8.89% | 48.09% | 82.00% | 100% |
| Canonical | 4242 | 40.59% | 0 | 0 | 0.00% | 8.89% | 50.38% | 82.00% | 100% |
| Canonical | 8675309 | 56.68% | 0 | 0 | 20.00% | 35.56% | 69.47% | 94.00% | 95.83% |
| Minimal | 1729 | 45.30% | 0 | 0 | 13.33% | 8.89% | 61.07% | 82.00% | 100% |
| Minimal | 2718 | 61.14% | 0 | 0 | 26.67% | 35.56% | 77.10% | 94.00% | 100% |
| Minimal | 31415 | 52.48% | 0 | 0 | 20.00% | 13.33% | 67.94% | 82.00% | 100% |
| Minimal | 4242 | 65.10% | 1 | 1 | 30.00% | 44.44% | 83.97% | 94.00% | 100% |
| Minimal | 8675309 | 54.95% | 0 | 1 | 20.00% | 35.56% | 71.76% | 94.00% | 100% |

### Aggregate

| Representation | TF token mean ± SD | TF exact mean | Auto exact mean | Entity mean ± SD | Content mean ± SD | Grammar mean ± SD | Punctuation mean ± SD | EOS mean ± SD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Existing | 49.31 ± 7.94% | 0 | 0 | 12.67 ± 7.72% | 20.44 ± 12.44% | 63.36 ± 10.95% | 87.60 ± 5.28% | 100.0 ± 0% |
| Canonical | 48.47 ± 8.02% | 0 | 0 | 10.67 ± 8.79% | 20.89 ± 13.00% | 61.83 ± 10.93% | 88.00 ± 5.06% | 99.17 ± 1.67% |
| Minimal | 55.79 ± 6.89% | 0.4167% | 0.8333% | 22.00 ± 5.81% | 27.56 ± 13.88% | 72.37 ± 7.81% | 87.60 ± 4.27% | 100.0 ± 0% |

The compact TF-exact mean corresponds to one exact sequence across all 240 training evaluation instances (5 runs × 48), while autoregressive exact counts two across all instances. Existing and canonical had zero exact sequences.

### Loss, gradients, and timing

| Representation | Final train loss mean ± SD | Min validation loss mean ± SD | Best epoch range | Mean gradient norm | Duration/run |
|---|---:|---:|---:|---:|---:|
| Existing | 0.4725 ± 0.0398 | 3.8357 ± 0.0607 | variable | 9.42 | ~44.5 s |
| Canonical | 0.4912 ± 0.0525 | 3.8370 ± 0.0501 | variable | 8.13 | ~27.1 s |
| Minimal | 0.4128 ± 0.0254 | 3.8089 ± 0.0730 | variable | 9.03 | ~24.9 s |

Minimal had the lowest mean final training loss and validation loss. Seed variation in validation loss was 3.701–3.891, so this advantage is suggestive rather than definitive.

## 6. Statistical consistency

Minimal exceeded existing teacher-forced token accuracy in all five seeds. It exceeded canonical in all five seeds. Minimal entity accuracy exceeded existing in four of five seeds, canonical in four of five; equal cases occurred rather than reversals. Minimal content accuracy was equal to or above existing/canonical in every seed.

Because improvements may also result from label serialization and shortened sequences, this is evidence of a representation-associated effect, not proof that compactness alone caused it.

## 7. Memorization benchmark

Sixteen distinct records selected from the 48-record training subset were trained to 100 epochs in three seeds using the existing serialization, shared vocabulary, and unchanged architecture.

| Seed | Initial training loss | Final training loss | Teacher token | TF exact | Auto exact | Entity | Content |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1729 | 5.1858 | 0.0840 | 100% | 16/16 | 16/16 | 100% | 100% |
| 2718 | 5.2028 | 0.1233 | 100% | 16/16 | 16/16 | 100% | 100% |
| 31415 | 5.2436 | 0.0993 | 100% | 16/16 | 16/16 | 100% | 100% |

This benchmark differs importantly from the earlier tiny probe: it used the same 281-token shared vocabulary in place of production-vocabulary-only initialization and trained the final epoch state rather than restoring the best-validation checkpoint. It confirms that the architecture is capable of memorizing a tiny mapping under sufficient exposure. It does not establish translation generalization.

## 8. Autoregressive generation

| Representation | Mean generated length | EOS termination rate | Repetition rate | Representative outputs |
|---|---:|---:|---:|---|
| Existing | 4.0–5.2 across seeds | 100% | 0.0% | `The results the book.` |
| Canonical | 4.0–4.8 across seeds | 100% | 0.0–0.9% | `The results the book.` |
| Minimal | 4.2–5.8 across seeds | 100% | 0.0–0.7% | `The results support the roof is a.` |

Representative seed 4242 outputs:

| Reference | Existing output | Canonical output | Minimal output |
|---|---|---|---|
| Leila is a farmer. | The results the book. | The results the book. | The results support the roof is a. |
| The key is dry. | The results the book. | The results the book. | The results support the office. |
| The wall is safe. | The results the book. | The results the book. | The results support the package. |
| The cat is behind the shelf. | The results the book. | The results the book. | The results support the package. |

EOS termination was consistently strong. Repetition was not a severe visible failure at this training scale, despite weak semantic contents. Existing and canonical generation remained generic across records.

## 9. Per-position behavior

The aggregate run data confirms the same overall failure pattern:

- EOS is uniformly learned across representations.
- Punctuation remains highly stable around 82–94%.
- Grammar/function words are better than semantic entities but vary strongly by seed.
- Entity and content accuracy remain far below teacher-forced function-word accuracy.
- Compact improves semantic positions without converting those gains into exact sequences consistently.

Per-position and structural operator buckets were saved for each run in `/tmp/matched_ablation_results.json`; they are not separately tabulated here because the experimental structural-token classifier produced very sparse totals (0–0.4 across runs) and would overstate evidence from function-word overlap.

## 10. Limitations

- Only 48 training and 16 validation records, not the full 69,708-record corpus.
- All variants in an underlying record were not separately expanded in the subset; variant count was fixed at the first English target.
- Seeded initialization was matched by architecture and tensor shape, but representation-specific token meanings still changed source embeddings assigned to each ID.
- The smallest source representations save sequence time, introducing a sequence length/serialization-tokenization confound.
- The structural/operator target classifier was deliberately sparse because target-language structural operators do not form a clean corpus-independent set. It therefore gives weak evidence.
- Validation was category-selected rather than fully record-group split verified across every underlying variant.
- Training lasted 60 epochs, unlike the longer prior 100-epoch ablation.
- The tiny benchmark was run only on the existing representation, not all three representations, and used final-epoch rather than best-validation restoration.
- Larger target vocabulary from the combined subset (182 tokens) reduced confidence for exact semantic sequence reproduction.

## 11. Conclusions by evidence class

### Confirmed

- A shared vocabulary is possible without unknown or padding loss in these experimental sources.
- Existing and canonical representations had 281-token shared source models with zero exact sequences across all seeds.
- EOS prediction is learned reliably.
- Punctuation accuracy is similar across representations.
- The architecture can exactly memorize 16 training records in at least three seeds under final-epoch training.

### Supported by repeated evidence

- Compact serialization consistently improves teacher-forced token accuracy across five seeds.
- Compact serialization generally improves entity and content accuracy independently of punctuation/EOS improvements.
- Compact source shortening correlates with lower mean final training loss and lower mean validation loss.

### Suggestive

- Compact serialization makes semantics easier for the existing architecture in this tiny subset.
- Canonical serialization removes metadata/noise but does not demonstrate a clear advantage over existing representation once vocabulary and initialization are controlled.
- Existing source length may contribute to lower semantic accuracy, but the effect has not been isolated from compact delimiter tokenization.

### Not demonstrated

- Compact serialization reliably produces translation-quality generation.
- Source simplification alone enables exact memorization at the 48-record scale.
- Canonical representation is superior on validation loss after seed variation.
- Shorter source length alone explains improved semantic accuracy.
- Source representation is the dominant cause of full-corpus failure.

## 12. Recommendation

The controlled evidence shifts the conclusion from “compact serialization may help” toward **moderate evidence that compact serialization helps semantic-token learning in this architecture**, but it does not support production source changes as a proven fix.

Recommended next steps:

1. Run existing versus compact with a *fixed source tokenization policy* but only structural serialization changed, to isolate delimiter syntax from vocabulary.
2. Repeat the 48-record experiment on 100 epochs and at least five additional seeds.
3. Test a padded fixed-length or common source representation so sequence length and padding are controlled explicitly.
4. Run the compact representation at 16-record tiny scale for a direct memorization comparison.
5. Move to capacity/training-methodology experiments only if compact gains still survive repeated matched-tokenization trials.
6. Evaluate held-out records, not just training memorization, before changing production code.

Temporary data are in `/tmp/matched_ablation_results.json`; the experimental script is `/tmp/matched_ablation.py`. No production source, dataset, tokenizer, or checkpoint was modified.
