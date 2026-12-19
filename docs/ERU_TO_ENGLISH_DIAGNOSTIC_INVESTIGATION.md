# Eru → English diagnostic investigation

## Scope

This report diagnoses three observed failure modes in the existing one-epoch smoke checkpoint and an isolated tiny-subset training probe. No model, training, decoding, dataset, or checkpoint code was changed.

Primary probes:

- Smoke checkpoint: `eru/neural/checkpoints/eru_to_english_variants_smoke.pt`
- Tiny overfit checkpoint: temporary probe `/tmp/eru_tiny_probe.pt`
- Dataset: `data/eru_to_english_variants/dataset.jsonl`

## Executive conclusion

1. **Input sensitivity is present only in numerical probabilities, not in output behavior.** The smoke model changes token probabilities slightly when `LEILA` becomes `HANA` or `IS_A` becomes `HAS_PROPERTY`, but greedy decoding returns the identical repeated-token text for all three inputs.
2. **The training loop can learn the tiny training objective, but decoding does not reproduce the learned mappings.** On 16 unique training records, training loss fell to approximately `0.042`, yet greedy exact-match remained `0/16`. The teacher-forced token prediction accuracy was only `61/105` (`58.1%`), so even the best-seen checkpoint had not fully memorized the examples; nevertheless training can optimize the objective.
3. **Repeated tokens are caused by the learned probability distribution together with uncensored greedy decoding.** The probability peak is usually a generic token rather than EOS. Decoding has no repetition penalty, no coverage term, and no EOS-aware stopping pressure. Suppressing already generated tokens changes the smoke output from `The is the ... the` to `The is the.`, confirming that greedy reuse is decisive once the learned distribution favors repetition.

# 1. Input sensitivity

The base input and two controlled variants were:

```text
base:     subject LEILA; predicate IS_A; object FARMER
variant:  subject HANA;  predicate IS_A; object FARMER
variant:  subject LEILA; predicate HAS_PROPERTY; object FARMER
```

All three generated the same greedy text:

```text
The is the the the the the the the the
```

Numerical token distributions did change. Jensen–Shannon divergence, measured over the 11 generated positions before EOS, was:

| Change | Mean JS divergence | Maximum JS divergence |
|---|---:|---:|
| `LEILA` → `HANA` | `0.0000620` | `0.0000676` |
| `IS_A` → `HAS_PROPERTY` | `0.0000375` | `0.0000415` |

These are tiny changes relative to the model's broadly uncertain distribution. The first-step entropy was approximately `5.344` nats over the target vocabulary, consistent with an initially weakly trained model rather than an English-specific mapping.

### Interpretation

The model is not completely insensitive in a strict numerical sense: encoded-source changes alter logits and probabilities. However, it is effectively insensitive to these semantic changes under greedy decoding because every meaningful ranking below `The/is/the` remains the same and the argmax path is unchanged. This tests a specific symptom of smoke training, not whether the encoder architecture can represent semantics in general.

# 2. Tiny-subset learning behavior

## Setup

One smoke training probe used 16 unique records from the corpus-order training split and 16 unique records from validation, with one English variant presentation per record. The model used the existing architecture with dimension 32, hidden width 16, learning rate `0.003`, and batch size 16.

The 16 training records were `eru-00001` through `eru-00016`, including both simple assertions and different predicates and entities.

## Learning curve

| Metric | Epoch 1 | Epoch 37, best validation | Epoch 100 |
|---|---:|---:|---:|
| Training loss | `3.8876` | approximately epoch-37 training loss not logged in this probe | `0.0418` |
| Validation loss | `3.8445` | `2.7786` minimum | `3.9390` |

The checkpoint used for diagnostics is the best-validation checkpoint at epoch 37 because the training implementation restores the best state after training.

Observed behavior:

- Training loss dropped strongly from about `3.888` to `0.042`.
- Validation loss improved to a minimum of `2.779`, then overfitting worsened.
- Teacher-forced training token accuracy at the best-validation checkpoint was `61/105` (`58.1%`).
- Teacher-forced per-example greedy sequences were still not exact for any of the 16 training records.
- Greedy translation for every one of those 16 examples collapsed to:

```text
The is a.
```

## Representative training probe results

The probe generated the same output for all records, including references ranging from Leila is a farmer to the owl is a bird:

| Record | Reference first variant | Greedy output |
|---|---|---|
| `eru-00001` | Leila is a farmer. | The is a. |
| `eru-00002` | The key is dry. | The is a. |
| `eru-00006` | Sam likes the eagle. | The is a. |
| `eru-00009` | Hana checks the elevator. | The is a. |
| `eru-00016` | The server is a machine. | The is a. |

## What this establishes

There is not evidence of a catastrophic implementation failure that prevents optimization: loss clearly decreased substantially and gradients produced a best-validation checkpoint. However, the training objective and the exact greedy-decoded behavior diverge heavily:

- The model was not able to memorize the tiny set in exact sequence terms.
- Teacher forcing masks exposure to its own decoding errors.
- Validation diverged strongly after the best epoch.
- Constrained small data and many epochs encouraged generic collapse rather than semantic memorization.

This is consistent with a combination of representation/initialization/training and decoding problems, not a proof of only one fundamental fault.

# 3. Token-generation repetition

## Learned probabilities

At the smoke checkpoint, normal greedy decoding begins:

```text
The is the the the the the the the the
```

The first few top choices all have probabilities around 2–4%, with `The`, `is`, and `the` alternating. The decoder does not choose a semantically meaningful continuation; generic vocabulary dominates by a small margin and remains close to other generic choices.

EOS is not strong enough to terminate early. At step 4, for example, `the`, `is`, and `.` are ahead of EOS. EOS only becomes the argmax near step 11, after several repeated lowercase `the` tokens.

## Decoder implementation

The existing greedy implementation always:

- feeds the most recently generated token back into the decoder;
- selects the argmax with no beam search or sampling constraint;
- has no repetition penalty;
- has no n-gram blocking;
- has no coverage vector or EOS length prior.

Thus, two mechanisms interact:

1. **Model probabilities are poorly calibrated toward generic tokens and delay EOS.**
2. **Greedy decoding repeatedly consumes those generic predictions, allowing the state to settle into a repeated-token attractor.**

## Intervention diagnostic

The existing normal output was:

```text
The is the the the the the the the the
```

When generated-token IDs were banned on subsequent decoding steps in an isolated diagnostic copy of the decoding loop, the output changed to:

```text
The is the.
```

This does not prove that “The is the.” is correct; it only isolates the effect. Repetition suppression is sufficient to break the particular attractor, but the resulting output is still outside the reference English and demonstrates that learned scores remain weak.

## Probabilities versus implementation attribution

| Component | Evidence |
|---|---|
| Learned probabilities | Generic tokens stay near or ahead of references; EOS is weak; probability entropy remains high |
| Greedy feedback | Each selected token becomes the next decoder input, allowing repetition to reinforce itself |
| Missing decoding constraints | There is no repeat penalty, n-gram blocker, EOS policy, or length-normalized beam search |

**Conclusion:** repetition is primarily a combination of weak learned probabilities and an implementation with no anti-repetition or EOS policy. The decoding loop is not constructing repetitions by itself; it is faithfully greedy-selecting probabilities that learned repetitions or generic tokens from the poorly trained model.

# Diagnostics that remain healthy-looking

- Source strings are encoded into distinct serialized sequences.
- The tiny model performs enough optimization for training loss to fall below `0.05`.
- The input-change probe shows nonzero output-distribution differences under all three inputs, rather than an entirely disconnected encoder.
- Smoke evaluation is deterministic with `torch.set_num_threads(1)` and seeds.

# Overall assessment

The smoke checkpoint is not providing semantic translation. The tiny overfit probe shows that optimization is functioning but memorization and autoregressive generation remain inadequate, while repeated-token output is reinforced by learned probability and greedy-decoding behavior. Full training, alternative decoding, or corpus redesign should not be inferred from loss alone; these probes demonstrate that teacher-forced loss must be paired with free-running sequence metrics and stopping-token diagnostics.
