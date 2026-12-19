# Eru → English: training alignment and memorization investigation

## 1. Executive summary

Read-only diagnostic evidence indicates that the decoder shift, padding mask, loss reduction, and EOS inclusion are aligned correctly. No implementation defect was confirmed in those core mechanics. The `0.0418` tiny-subset training loss therefore does not imply successful sequence memorization.

Confirmed findings:

- `make_batch()` correctly constructs decoder input as `<BOS> + target without its final token` and target as `encoded target + <EOS>`.
- Padding is excluded by `ignore_index=<PAD>` in token loss and validation token averaging.
- Teacher-forced token accuracy was only `61/105` on the 16-example probe checkpoint (`58.1%`), and exact teacher-forced sequence accuracy was `0/16`.
- Autoregressive greedy exact accuracy was also `0/16`, and the first prediction diverged immediately or at position 2 in every example.
- All 16 training targets place EOS correctly; teacher forcing predicted EOS at all actual EOS positions, with an average EOS probability of `0.8784` there. However, free-running early/premature EOS did not recover meaningful content.
- Gradients are nonzero in all 19 tensor parameters in a representative batch, so this was not a dead-gradient result.
- The smoke probe source representation contains not only semantic fields but large metadata and `target`, and is potentially dominated by redundant structural text. This is an alignment limitation, not confirmed corruption.

Primary diagnosis: **insufficient target learning / representation alignment combined with autoregressive exposure, rather than a confirmed shifted-target or padding-loss defect.**

---

## 2. Training-target alignment

### Dataset loading

`load_dataset()` reads variant records and constructs one source string using `serialize_eru_input(row["eru_input"])`. Each target is one configured English variant.

`serialize_eru_input()` recursively emits deterministic structural tokens, including sorted dictionary keys, but only uppercases string leaf values. The variant dataset's first record contains:

```text
eru_input keys:
act, category, group_id, id, reified, split, target
```

Thus the neural source also serializes the corpus `target` text containing the complete ACT/GRAPH/REIFIED representation. This duplicates ACT and reified information and adds metadata.

### Actual example trace

For `eru-00001`, the reference target is:

```text
Leila is a farmer .
```

Vocabulary IDs in the tiny probe:

```text
Target IDs:      [6, 30, 10, 27, 4, 3]
Target strings:  Leila is a farmer . <EOS>
Decoder IDs:     [2, 6, 30, 10, 27, 4]
Decoder strings: <BOS> Leila is a farmer .
```

This is exactly one-token shifted:

| Decoder position | Decoder input | Predicted target |
|---|---|---|
| 0 | `<BOS>` | `Leila` |
| 1 | `Leila` | `is` |
| 2 | `is` | `a` |
| 3 | `a` | `farmer` |
| 4 | `farmer` | `.` |
| 5 | `.` | `<EOS>` |

Source ID/token trace began with:

```text
[2, 87, 26, 24, 27, 38, 24, 30, 28, 54, 24, ...]
[<BOS>, {, ACT, =, ASSERTION, CATEGORY, =, BASIC, ...]
```

The actual serialization also includes the full corpus `target` field, `category`, `id`, and `split` after the semantic claim. It is therefore much longer and noisier than the canonical `reified` structure alone.

### Alignment verdict

**Confirmed:**

- Decoder input and target are shifted exactly one position.
- BOS is used only at position zero of decoder input.
- EOS is appended to every target and is trained as a target token.
- Padding receives `ignore_index=0` in cross entropy.
- No silent source/target truncation is implemented in training batches.

No alignment defect was demonstrated.

---

## 3. Loss and optimization

### Loss mechanics

For each batch, the implementation computes:

```python
loss = cross_entropy(
    logits.reshape(-1, logits.shape[-1]),
    target.reshape(-1),
    ignore_index=PAD_ID,
    reduction="sum",
)
```

The training loop then divides accumulated batch loss by the number of non-PAD target positions:

```text
reported epoch loss = sum cross-entropy loss / number of non-PAD target tokens
```

The validation path uses the same total-sum behavior and averages by non-PAD target count.

A representative 16-record batch had:

```text
logit shape:       (16, 8, 48)
target shape:      (16, 8)
non-PAD tokens:    105
summed loss:       408.0152
mean token loss:   3.8859
```

This agrees with epoch-one loss in the 16-record probe (`3.8876`).

### Optimization

- Optimizer: AdamW.
- Learning rate in probe: `0.003`.
- Gradient clipping: global norm 1.0.
- Gradients are propagated into encoder, decoder, embeddings, output, and attention.

Representative initial-batch gradient norms:

| Component group | Gradient norm |
|---|---:|
| Encoder/source path | 14.44 |
| Decoder/target path | 30.20 |
| Output/attention path | 51.42 |

All 19 parameter tensors had nonzero gradients.

### Interpretation

Low reported loss can coexist with incorrect greedy output because token-level loss does not evaluate a complete generated sequence, and earlier token errors can be masked by teacher forcing. It may also average over mostly easy tokens; a low loss on easy tokens can coexist with failures on entities, predicates, and first-content positions.

---

## 4. Tiny-subset memorization probe

### Setup

The probe used 16 unique corpus records, first variants only, existing architecture, temporary checkpoint `/tmp/eru_tiny_probe.pt`, seed `1729`, dimensions `32/16`, learning rate `0.003`, batch size `16`, and up to 100 epochs.

### Training result

| Metric | Epoch 1 | Epoch 37 | Epoch 100 |
|---|---:|---:|---:|
| Training loss | 3.8876 | 1.6232 | 0.0418 |
| Validation loss | 3.8445 | 2.7786 minimum | 3.9390 |

The training implementation restored the best-validation model state at epoch 37; the temporary file was saved from that result object, so `/tmp/eru_tiny_probe.pt` represents the restored epoch-37 state, while loss arrays include the full run through epoch 100.

### Memorization measures

Using the epoch-37 restored checkpoint:

```text
Teacher-forced exact sequences:  0 / 16
Teacher-forced token accuracy:   61 / 105 = 58.10%
Autoregressive greedy exact:      0 / 16
EOS accuracy under teacher forcing: 16 / 16
```

Representative outputs:

| ID | Correct target | Teacher-forced greedy sequence | Free-running greedy |
|---|---|---|---|
| `eru-00001` | `Leila is a farmer.` | `The is a..` | `The is a.` |
| `eru-00002` | `The key is dry.` | `The is is a.` | `The is a.` |
| `eru-00006` | `Sam likes the eagle.` | `The is is..` | `The is a.` |
| `eru-00016` | `The server is a machine.` | `The is is a..` | `The is a.` |

**Confirmed:** The existing model does not memorize the tiny training set in exact teacher-forced or free-running terms.

---

## 5. Per-position accuracy

Using only actual target tokens, excluding padding:

| Position | Correct | Examples | Accuracy |
|---|---:|---:|---:|
| 1 | 12 | 16 | 75.0% |
| 2 | 1 | 16 | 6.25% |
| 3 | 12 | 16 | 75.0% |
| 4 | 3 | 16 | 18.75% |
| 5 | 11 | 16 | 68.75% |
| 6 | 13 | 16 | 81.25% |
| 7 | 6 | 6 | 100% |
| 8 | 3 | 3 | 100% |

### First-position, semantic-token and punctuation categories

| Category | Correct | Total | Accuracy |
|---|---:|---:|---:|
| Entity/reference tokens | 0 | 15 | 0% |
| Predicate/content tokens (broad classification) | 0 | 24 | 0% |
| Punctuation | 16 | 16 | 100% |
| EOS | 16 | 16 | 100% |

Errors are strongly concentrated at position 2 and later semantic content. Position 1 is mostly learned as `The`, while EOS and punctuation are learned robustly by this checkpoint.

---

## 6. Autoregressive divergence analysis

The first teacher-forced or free-running divergence happened at:

| First divergence position | Count |
|---|---:|
| 0 | 6 |
| 1 | 10 |

Both teacher forcing and free-running generation diverged from target at the same initial positions for every example. This means weak beginning-token decisions propagate immediately into generic continuation behavior.

Representative records:

- `eru-00001`: target starts `Leila`, teacher-forced and greedy predict `The`; divergence at position 1.
- `eru-00002`: target starts `The`, both predicted initial content correctly, but position 2 target `key` versus predicted `is`; divergence at position 2.
- `eru-00006`: target begins `Sam`, both predict `The`; divergence at position 1.

All 16 outputs collapsed to `The is a.` under the free-running probe. Thus autoregressive behavior observed in this checkpoint is not evidence of gradual drift: generation enters a generic attractor almost immediately.

---

## 7. EOS investigation

### Confirmed behavior

- Every one of the 16 targets had one EOS token.
- The EOS ID appeared at target positions 6–8 depending on target length, so EOS is included in loss.
- Padding is separate from EOS and is ignored.
- Teacher-forced EOS accuracy was `16/16`.
- Average EOS probability at actual EOS positions was `0.8784`.
- The highest EOS probability over positions for each sequence averaged `0.8784`, indicating EOS is strongly concentrated near its target position rather than early across the sequence.
- Free-running generation stopped internally through EOS in all 16 examples in the probe and smoke decoder.

### Caution

EOS stopping is measured by teacher-forced decoder states in the probe. The generated strings themselves were generic and punctuation-abbreviated. A high EOS probability is evidence of pattern memorization, but not of meaningful completion.

---

## 8. Confirmed defects and limitations

### Confirmed implementation defects

No defect in the core target alignment, loss padding, EOS inclusion, clipping, or gradient path was demonstrated.

### Confirmed limitations

- Source serialization includes the `target` text, metadata, and duplicated semantic data.
- `eru_input` is serialized, not structurally encoded.
- `target` loss is token-level; the 16-record probe does not prove sequence memorization.
- Validation in this probe is another distribution seen in source construction, not an independent memorization control.
- Existing punctuation/EOS token frequency can dominate sequence-level learning.

### Suspected limitations

- `target` and metadata length can dilute attention over semantic distinctions.
- Full source serialization may make attention encoding and entity discrimination difficult at small scale.
- Teacher forcing feedback mismatch is a likely cause of the abrupt generic collapse.

### Not demonstrated

- Fundamental decoder gradient failure.
- Padding leakage into loss.
- Incorrect BOS/EOS placement.
- Source/target mis-shift.
- Optimizer or clipping preventing learning at the tensor level.

---

## 9. Recommendations for the next investigation

The next probe should isolate representation and decoding from optimization, without changing project files.

1. **Canonical-source probe**: serialize only canonical `act` and `reified`, with `id`, `category`, `target`, and `split` excluded.
2. **Shared duplicate-source control**: train on the exact same 16 source inputs with unique targets unchanged, so source serialization length is held constant.
3. **Full teacher-forced expected sequence**: measure content, position, EOS, and exact sequence using one consistent script.
4. **Scheduled-sampling diagnostic**: not as a fix, but to quantify whether autoregressive exposure accounts for collapse. This should be temporary and outside project code if feasible.
5. **Input sensitivity after canonical-source probe**: compare `LEILA`/`HANA` and predicates under controlled representation to separate encoder encoding from overlarge serialized fields.

Each hypothesis should be tested by training the same tiny set and reporting before/after teacher-forced token accuracy, exact sequence accuracy, EOS accuracy, greedy exact accuracy, and first divergence position.
