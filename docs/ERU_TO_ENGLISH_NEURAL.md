# Eru → English neural translator

## Architecture decision

The initial model is an attentional sequence-to-sequence GRU: a bidirectional GRU
encodes a deterministic, lossless serialization of the structured Eru input and a
unidirectional GRU decoder emits English tokens. It is small, CPU trainable, and
implemented entirely in PyTorch with randomly initialized parameters.

A bidirectional attention encoder was chosen instead of the existing fixed toy
classifier because this task requires variable-length structured input and
variable-length output. A Transformer would require more memory and tuning on the
available hardware; a Transformer is a future replacement, not a prerequisite.

## Input and output

`eru_input` is serialized deterministically by sorting object keys and representing
nested objects, arrays, predicates, and entities as structural tokens. No semantic
record is modified. English is tokenized with a corpus-built vocabulary that
preserves words, capitalization, numbers, and punctuation.

Multiple English variants are expanded into separate training presentations. Their
source semantic identity must remain in one source split.

## Random initialization

The vocabulary is created only from training text. The embeddings and all GRU,
attention, and output weights are initialized by PyTorch from the configured seed.
No pretrained embedding, checkpoint, tokenizer, or language model is loaded for
training.

## Training

```bash
./.venv/bin/python -m eru.neural.eru_to_english_seq2seq \
  --epochs 3 --batch-size 128
```

For a CPU smoke run:

```bash
./.venv/bin/python -m eru.neural.eru_to_english_seq2seq \
  --limit 512 --epochs 1 --batch-size 32
```

`--limit` should be used only on corpus-order records for a pipeline smoke test;
full training loads every English variant. Checkpoints contain architecture,
vocabularies, weights, losses, seed, parameter count, and dataset metadata.

## Inference

```python
from eru.neural.eru_to_english_seq2seq import EruToEnglishTranslator

translator = EruToEnglishTranslator("eru/neural/checkpoints/eru_to_english_variants.pt")
print(translator.translate({
    "act": "ASSERTION",
    "reified": {"form": "single", "statements": [
        {"subject": "Alice", "predicate": "LIKES", "object": "Bob"}
    ]},
}))
```

Inference only generates English. It does not assert truth, edit knowledge, or run
Eru reasoning.

## Evaluation limits

Loss, exact-match, and BLEU-1 metrics establish only surface behavior; they do not
prove semantic or natural-language quality. Generated output is syntactic model
output, not a symbolic truth decision. Held-out and manual inspection are provided
by a separate evaluation module:

```bash
./.venv/bin/python -m eru.neural.eru_to_english_evaluation \
  --checkpoint eru/neural/checkpoints/eru_to_english.pt --output evaluation.json
```

Validation should include manual inspections of negation, nesting, modality,
temporality, attitude, questions, commands, and held-out combinations.

A completed development smoke run trained 512 corpus-order training records plus
128 validation records for one epoch. It used 138,811 parameters, source and target
vocabularies of 407 and 251 tokens, and reached training loss 5.0032 and validation
loss 4.2174. This is a pipeline baseline, not an accuracy claim. The saved smoke
checkpoint is at `eru/neural/checkpoints/eru_to_english_variants_smoke.pt`; it is
trainable-source data overfit-prone and should not be presented as a translation
quality result.

## Hardware

The defaults use embedding size 64 and encoder width 32 and are suitable as an
initial CPU experiment on modest systems. Batch size, dimensions, dropout, epoch,
and patience are configurable. GPU acceleration can be added later; it is not
required or assumed.
