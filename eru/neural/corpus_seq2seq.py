"""Train and run English-to-Eru sequence translation on the v1.1 corpus."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import random
import re
from typing import Any, Sequence

import torch
from torch import nn
from torch.nn.utils.rnn import pad_sequence


DATA_DIR = Path(__file__).resolve().parents[2] / "englisheruneural"
CHECKPOINT = Path(__file__).with_name("checkpoints") / "english_to_eru_corpus.pt"
SPECIAL_TOKENS = ("<PAD>", "<UNK>", "<BOS>", "<EOS>")
PAD_ID, UNK_ID, BOS_ID, EOS_ID = range(len(SPECIAL_TOKENS))
SPLITS = {"train", "val", "test"}
_TOKEN_PATTERN = re.compile(r"\s+|[A-Za-z0-9_]+|[^\w\s]", re.UNICODE)


def tokenize(text: str) -> tuple[str, ...]:
    """Split text while retaining every whitespace and punctuation character."""
    return tuple(_TOKEN_PATTERN.findall(text))


@dataclass(frozen=True)
class CorpusExample:
    record_id: str
    category: str
    group_id: str | None
    split: str
    english: str
    target: str


@dataclass(frozen=True)
class Vocabulary:
    tokens: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.tokens[: len(SPECIAL_TOKENS)] != SPECIAL_TOKENS:
            raise ValueError("vocabulary must start with the required special tokens")
        if len(set(self.tokens)) != len(self.tokens):
            raise ValueError("vocabulary tokens must be unique")

    @classmethod
    def from_texts(cls, texts: Sequence[str]) -> Vocabulary:
        observed = sorted({token for text in texts for token in tokenize(text)})
        return cls((*SPECIAL_TOKENS, *(token for token in observed if token not in SPECIAL_TOKENS)))

    @property
    def token_to_id(self) -> dict[str, int]:
        return {token: index for index, token in enumerate(self.tokens)}

    def encode(self, text: str) -> list[int]:
        token_ids = self.token_to_id
        return [token_ids.get(token, UNK_ID) for token in tokenize(text)] or [UNK_ID]

    def decode(self, token_ids: Sequence[int]) -> str:
        return "".join(
            self.tokens[index]
            for index in token_ids
            if index not in {PAD_ID, BOS_ID, EOS_ID}
        )


def load_corpus(data_dir: str | Path = DATA_DIR) -> tuple[CorpusExample, ...]:
    """Load all JSONL examples and reject malformed or duplicate records."""
    root = Path(data_dir)
    examples: list[CorpusExample] = []
    seen_ids: set[str] = set()
    seen_english: set[str] = set()

    for path in sorted(root.glob("*.jsonl")):
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as error:
                    raise ValueError(f"{path}:{line_number}: invalid JSON: {error.msg}") from error
                if not isinstance(row, dict):
                    raise ValueError(f"{path}:{line_number}: each record must be an object")
                required = {"id", "category", "split", "english", "target", "act", "reified"}
                missing = required - row.keys()
                if missing:
                    raise ValueError(
                        f"{path}:{line_number}: missing fields: {', '.join(sorted(missing))}"
                    )
                if row["split"] not in SPLITS:
                    raise ValueError(f"{path}:{line_number}: unsupported split {row['split']!r}")
                if not isinstance(row["english"], str) or not row["english"].strip():
                    raise ValueError(f"{path}:{line_number}: English input must be non-empty text")
                if not isinstance(row["target"], str) or not row["target"].strip():
                    raise ValueError(f"{path}:{line_number}: target must be non-empty text")
                record_id = str(row["id"])
                english = row["english"]
                if record_id in seen_ids:
                    raise ValueError(f"{path}:{line_number}: duplicate record id {record_id!r}")
                if english in seen_english:
                    raise ValueError(f"{path}:{line_number}: duplicate English input {english!r}")
                seen_ids.add(record_id)
                seen_english.add(english)
                examples.append(
                    CorpusExample(
                        record_id=record_id,
                        category=str(row["category"]),
                        group_id=None if row.get("group_id") is None else str(row["group_id"]),
                        split=str(row["split"]),
                        english=english,
                        target=row["target"],
                    )
                )

    if not examples:
        raise ValueError(f"no JSONL dataset records found in {root}")
    if {example.split for example in examples} != SPLITS:
        raise ValueError("corpus must contain train, val, and test examples")
    return tuple(examples)


class CorpusSeq2Seq(nn.Module):
    """Attentional GRU encoder-decoder with a source-token copy distribution."""

    def __init__(
        self,
        source_vocab_size: int,
        target_vocab_size: int,
        *,
        model_dim: int = 64,
        encoder_hidden_dim: int = 32,
        dropout: float = 0.1,
        max_length: int = 512,
        source_to_target: Sequence[int] | None = None,
    ) -> None:
        super().__init__()
        self.model_dim = model_dim
        self.encoder_hidden_dim = encoder_hidden_dim
        self.dropout_probability = dropout
        self.max_length = max_length
        self.source_embedding = nn.Embedding(source_vocab_size, model_dim, padding_idx=PAD_ID)
        copy_ids = (
            list(source_to_target)
            if source_to_target is not None
            else [PAD_ID] * source_vocab_size
        )
        if len(copy_ids) != source_vocab_size:
            raise ValueError("source_to_target must align with the source vocabulary")
        self.register_buffer("source_to_target", torch.tensor(copy_ids, dtype=torch.long))
        self.encoder = nn.GRU(
            model_dim,
            encoder_hidden_dim,
            batch_first=True,
            bidirectional=True,
        )
        encoded_dim = encoder_hidden_dim * 2
        self.key_projection = nn.Linear(encoded_dim, model_dim, bias=False)
        self.target_embedding = nn.Embedding(target_vocab_size, model_dim, padding_idx=PAD_ID)
        self.initial_hidden = nn.Linear(encoded_dim, model_dim)
        self.decoder = nn.GRU(model_dim + encoded_dim, model_dim, batch_first=True)
        self.dropout = nn.Dropout(dropout)
        self.output = nn.Linear(model_dim + encoded_dim, target_vocab_size)
        self.generate_gate = nn.Linear(model_dim * 2 + encoded_dim, 1)

    def encode_source(
        self,
        source: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        padding_mask = source.eq(PAD_ID)
        embedded = self.dropout(self.source_embedding(source))
        encoded, final_hidden = self.encoder(embedded)
        keys = self.key_projection(encoded)
        summary = torch.cat((final_hidden[-2], final_hidden[-1]), dim=-1)
        hidden = torch.tanh(self.initial_hidden(summary)).unsqueeze(0)
        return encoded, keys, padding_mask, hidden

    def decode_step(
        self,
        previous_tokens: torch.Tensor,
        hidden: torch.Tensor,
        encoded: torch.Tensor,
        keys: torch.Tensor,
        source: torch.Tensor,
        source_padding_mask: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        query = hidden[-1]
        scores = torch.bmm(keys, query.unsqueeze(-1)).squeeze(-1)
        scores = scores / self.model_dim**0.5
        scores = scores.masked_fill(source_padding_mask, float("-inf"))
        attention = torch.softmax(scores, dim=-1)
        context = torch.bmm(attention.unsqueeze(1), encoded)
        embedded = self.dropout(self.target_embedding(previous_tokens)).unsqueeze(1)
        decoder_input = torch.cat((embedded, context), dim=-1)
        decoded, next_hidden = self.decoder(decoder_input, hidden)
        decoded = decoded[:, 0]
        context_vector = context[:, 0]
        embedded_vector = embedded[:, 0]
        generated = torch.softmax(
            self.output(torch.cat((decoded, context_vector), dim=-1)),
            dim=-1,
        )

        return self._mix_copy_and_generate(
            generated,
            attention,
            decoded,
            context_vector,
            embedded_vector,
            source,
            source_padding_mask,
        ), next_hidden

    def _mix_copy_and_generate(
        self,
        generated: torch.Tensor,
        attention: torch.Tensor,
        decoded: torch.Tensor,
        context: torch.Tensor,
        embedded: torch.Tensor,
        source: torch.Tensor,
        source_padding_mask: torch.Tensor,
    ) -> torch.Tensor:
        copy_ids = self.source_to_target[source]
        copy_mask = copy_ids.ne(PAD_ID) & ~source_padding_mask
        copy_attention = attention * copy_mask
        copy_total = copy_attention.sum(dim=-1, keepdim=True)
        copy_attention = copy_attention / copy_total.clamp_min(1e-8)
        copied = generated.new_zeros(generated.shape)
        copied.scatter_add_(1, copy_ids, copy_attention)
        gate_input = torch.cat((decoded, context, embedded), dim=-1)
        generate_gate = torch.sigmoid(self.generate_gate(gate_input))
        generate_gate = torch.where(copy_total > 0, generate_gate, 1.0)
        probabilities = generate_gate * generated + (1 - generate_gate) * copied
        return probabilities.clamp_min(1e-8).log()

    def forward(self, source: torch.Tensor, decoder_input: torch.Tensor) -> torch.Tensor:
        if decoder_input.shape[1] > self.max_length:
            raise ValueError("target sequence exceeds the configured maximum length")
        encoded, keys, source_padding_mask, hidden = self.encode_source(source)
        outputs: list[torch.Tensor] = []
        for time_index in range(decoder_input.shape[1]):
            log_probabilities, hidden = self.decode_step(
                decoder_input[:, time_index],
                hidden,
                encoded,
                keys,
                source,
                source_padding_mask,
            )
            outputs.append(log_probabilities)
        return torch.stack(outputs, dim=1)


@dataclass(frozen=True)
class TrainingResult:
    model: CorpusSeq2Seq
    source_vocabulary: Vocabulary
    target_vocabulary: Vocabulary
    training_losses: tuple[float, ...]
    validation_losses: tuple[float, ...]
    best_epoch: int
    parameter_count: int


def _make_batch(
    examples: Sequence[CorpusExample],
    source_vocabulary: Vocabulary,
    target_vocabulary: Vocabulary,
    indices: Sequence[int],
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    source_rows = [
        torch.tensor(
            [BOS_ID, *source_vocabulary.encode(examples[index].english), EOS_ID],
            dtype=torch.long,
        )
        for index in indices
    ]
    target_tokens = [
        [*target_vocabulary.encode(examples[index].target), EOS_ID]
        for index in indices
    ]
    target_rows = [torch.tensor(tokens, dtype=torch.long) for tokens in target_tokens]
    decoder_rows = [
        torch.tensor([BOS_ID, *tokens[:-1]], dtype=torch.long)
        for tokens in target_tokens
    ]
    source = pad_sequence(source_rows, batch_first=True, padding_value=PAD_ID)
    target = pad_sequence(target_rows, batch_first=True, padding_value=PAD_ID)
    decoder_input = pad_sequence(decoder_rows, batch_first=True, padding_value=PAD_ID)
    return source, decoder_input, target


def _source_to_target_map(
    source_vocabulary: Vocabulary,
    target_vocabulary: Vocabulary,
) -> tuple[int, ...]:
    target_ids = target_vocabulary.token_to_id
    mapping = [PAD_ID] * len(source_vocabulary.tokens)
    for source_id, token in enumerate(source_vocabulary.tokens):
        if source_id < len(SPECIAL_TOKENS):
            continue
        target_id = target_ids.get(token.upper(), target_ids.get(token, PAD_ID))
        mapping[source_id] = target_id
    return tuple(mapping)


def _evaluate_loss(
    model: CorpusSeq2Seq,
    examples: Sequence[CorpusExample],
    source_vocabulary: Vocabulary,
    target_vocabulary: Vocabulary,
    *,
    batch_size: int,
) -> float:
    model.eval()
    total_loss = 0.0
    token_count = 0
    with torch.no_grad():
        for start in range(0, len(examples), batch_size):
            indices = range(start, min(start + batch_size, len(examples)))
            source, decoder_input, expected = _make_batch(
                examples, source_vocabulary, target_vocabulary, indices
            )
            logits = model(source, decoder_input)
            loss = nn.functional.cross_entropy(
                logits.reshape(-1, logits.shape[-1]),
                expected.reshape(-1),
                ignore_index=PAD_ID,
                reduction="sum",
            )
            total_loss += float(loss)
            token_count += int(expected.ne(PAD_ID).sum())
    return total_loss / max(token_count, 1)


def train(
    examples: Sequence[CorpusExample] | None = None,
    *,
    epochs: int = 15,
    batch_size: int = 128,
    learning_rate: float = 0.001,
    dropout: float = 0.1,
    weight_decay: float = 0.01,
    patience: int = 4,
    seed: int = 1729,
) -> TrainingResult:
    """Train only on train rows and select weights using the validation split."""
    rows = tuple(examples if examples is not None else load_corpus())
    train_rows = tuple(example for example in rows if example.split == "train")
    validation_rows = tuple(example for example in rows if example.split == "val")
    if not train_rows or not validation_rows:
        raise ValueError("training and validation splits must both be non-empty")
    if epochs <= 0 or batch_size <= 0 or patience <= 0:
        raise ValueError("epochs, batch_size, and patience must be positive")
    if not 0.0 <= dropout < 1.0 or weight_decay < 0.0:
        raise ValueError("dropout must be in [0, 1) and weight_decay must be non-negative")

    group_splits: dict[str, set[str]] = {}
    for example in rows:
        if example.group_id:
            group_splits.setdefault(example.group_id, set()).add(example.split)
    if any(len(splits) > 1 for splits in group_splits.values()):
        raise ValueError("a grouped minimal-pair family crosses dataset splits")

    torch.set_num_threads(1)
    torch.manual_seed(seed)
    random.seed(seed)
    shuffle_generator = torch.Generator().manual_seed(seed)
    source_vocabulary = Vocabulary.from_texts([row.english for row in train_rows])
    target_vocabulary = Vocabulary.from_texts([row.target for row in train_rows])
    model = CorpusSeq2Seq(
        len(source_vocabulary.tokens),
        len(target_vocabulary.tokens),
        source_to_target=_source_to_target_map(source_vocabulary, target_vocabulary),
        dropout=dropout,
    )
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=learning_rate, weight_decay=weight_decay
    )

    training_losses: list[float] = []
    validation_losses: list[float] = []
    best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
    best_validation = float("inf")
    best_epoch = 0
    stale_epochs = 0

    for epoch in range(1, epochs + 1):
        model.train()
        shuffled = torch.randperm(len(train_rows), generator=shuffle_generator).tolist()
        order: list[int] = []
        pool_size = batch_size * 16
        for pool_start in range(0, len(shuffled), pool_size):
            pool = shuffled[pool_start : pool_start + pool_size]
            pool.sort(
                key=lambda index: max(
                    len(tokenize(train_rows[index].english)),
                    len(tokenize(train_rows[index].target)),
                )
            )
            order.extend(pool)
        epoch_loss = 0.0
        epoch_tokens = 0
        for start in range(0, len(order), batch_size):
            indices = order[start : start + batch_size]
            source, decoder_input, expected = _make_batch(
                train_rows, source_vocabulary, target_vocabulary, indices
            )
            optimizer.zero_grad(set_to_none=True)
            logits = model(source, decoder_input)
            loss = nn.functional.cross_entropy(
                logits.reshape(-1, logits.shape[-1]),
                expected.reshape(-1),
                ignore_index=PAD_ID,
            )
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            valid_tokens = int(expected.ne(PAD_ID).sum())
            epoch_loss += float(loss.detach()) * valid_tokens
            epoch_tokens += valid_tokens

        training_loss = epoch_loss / max(epoch_tokens, 1)
        validation_loss = _evaluate_loss(
            model,
            validation_rows,
            source_vocabulary,
            target_vocabulary,
            batch_size=batch_size,
        )
        training_losses.append(training_loss)
        validation_losses.append(validation_loss)
        print(
            f"Epoch {epoch}/{epochs} "
            f"train_loss={training_loss:.4f} val_loss={validation_loss:.4f}",
            flush=True,
        )
        if validation_loss < best_validation:
            best_validation = validation_loss
            best_epoch = epoch
            best_state = {
                key: value.detach().clone() for key, value in model.state_dict().items()
            }
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= patience:
                print("Stopping early: validation loss did not improve.", flush=True)
                break

    model.load_state_dict(best_state)
    model.eval()
    return TrainingResult(
        model=model,
        source_vocabulary=source_vocabulary,
        target_vocabulary=target_vocabulary,
        training_losses=tuple(training_losses),
        validation_losses=tuple(validation_losses),
        best_epoch=best_epoch,
        parameter_count=sum(parameter.numel() for parameter in model.parameters()),
    )


def save_checkpoint(
    result: TrainingResult,
    path: str | Path = CHECKPOINT,
) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "format_version": 1,
            "model_config": {
                "source_vocab_size": len(result.source_vocabulary.tokens),
                "target_vocab_size": len(result.target_vocabulary.tokens),
                "model_dim": result.model.model_dim,
                "max_length": result.model.max_length,
                "encoder_hidden_dim": result.model.encoder_hidden_dim,
                "dropout": result.model.dropout_probability,
            },
            "source_vocabulary": list(result.source_vocabulary.tokens),
            "target_vocabulary": list(result.target_vocabulary.tokens),
            "state_dict": result.model.state_dict(),
            "best_epoch": result.best_epoch,
            "training_losses": list(result.training_losses),
            "validation_losses": list(result.validation_losses),
            "parameter_count": result.parameter_count,
        },
        target,
    )
    return target


class EnglishToEruCorpusTranslator:
    """Greedy decoder for a checkpoint trained on the 20k JSONL corpus."""

    def __init__(self, checkpoint: str | Path = CHECKPOINT) -> None:
        payload: Any = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if not isinstance(payload, dict) or payload.get("format_version") != 1:
            raise ValueError("unsupported English-to-Eru corpus checkpoint")
        config = payload["model_config"]
        self.source_vocabulary = Vocabulary(tuple(payload["source_vocabulary"]))
        self.target_vocabulary = Vocabulary(tuple(payload["target_vocabulary"]))
        self.model = CorpusSeq2Seq(**config)
        self.model.load_state_dict(payload["state_dict"])
        self.model.eval()

    def translate(self, english: str, *, max_tokens: int = 160) -> str:
        if not english.strip():
            raise ValueError("English input must not be empty")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        source = torch.tensor(
            [[BOS_ID, *self.source_vocabulary.encode(english), EOS_ID]],
            dtype=torch.long,
        )
        with torch.no_grad():
            length = min(max_tokens, self.model.max_length)
            generated = _beam_decode(self.model, source, max_tokens=length)[0]
        if EOS_ID not in generated:
            raise RuntimeError(
                f"model did not finish its translation within {length} output tokens"
            )
        eos_index = generated.index(EOS_ID)
        return self.target_vocabulary.decode(generated[:eos_index])

    def translate_structured(self, english: str, *, max_tokens: int = 160):
        """Translate and validate through the typed neural-to-symbolic boundary."""
        from eru.neural.translator_contract import parse_translator_output

        return parse_translator_output(english, self.translate(english, max_tokens=max_tokens))


def _beam_decode(
    model: CorpusSeq2Seq,
    source: torch.Tensor,
    *,
    max_tokens: int,
    beam_size: int = 4,
) -> list[list[int]]:
    if beam_size <= 0:
        raise ValueError("beam_size must be positive")
    batch_size = source.shape[0]
    encoded, keys, source_padding_mask, hidden = model.encode_source(source)
    encoded_dim = encoded.shape[-1]
    hidden_dim = hidden.shape[-1]
    source_length = source.shape[1]
    encoded = encoded.unsqueeze(1).expand(-1, beam_size, -1, -1).reshape(
        batch_size * beam_size, source_length, encoded_dim
    )
    keys = keys.unsqueeze(1).expand(-1, beam_size, -1, -1).reshape(
        batch_size * beam_size, source_length, -1
    )
    source_padding_mask = source_padding_mask.unsqueeze(1).expand(
        -1, beam_size, -1
    ).reshape(batch_size * beam_size, source_length)
    source = source.unsqueeze(1).expand(-1, beam_size, -1).reshape(
        batch_size * beam_size, source_length
    )
    hidden = hidden.unsqueeze(2).expand(-1, -1, beam_size, -1).reshape(
        1, batch_size * beam_size, hidden_dim
    )
    previous_tokens = torch.full(
        (batch_size * beam_size,),
        BOS_ID,
        dtype=torch.long,
        device=source.device,
    )
    scores = torch.full(
        (batch_size, beam_size),
        float("-inf"),
        device=source.device,
    )
    scores[:, 0] = 0.0
    finished = torch.zeros(
        (batch_size, beam_size),
        dtype=torch.bool,
        device=source.device,
    )
    lengths = torch.zeros((batch_size, beam_size), dtype=torch.long, device=source.device)
    sequences = torch.empty(
        (batch_size, beam_size, 0),
        dtype=torch.long,
        device=source.device,
    )

    for _ in range(max_tokens):
        probabilities, hidden = model.decode_step(
            previous_tokens,
            hidden,
            encoded,
            keys,
            source,
            source_padding_mask,
        )
        probabilities = probabilities.reshape(batch_size, beam_size, -1)
        probabilities[:, :, PAD_ID] = float("-inf")
        probabilities[:, :, UNK_ID] = float("-inf")
        probabilities[:, :, BOS_ID] = float("-inf")
        if finished.any():
            probabilities = probabilities.masked_fill(
                finished.unsqueeze(-1),
                float("-inf"),
            )
            probabilities[:, :, EOS_ID] = torch.where(
                finished,
                torch.zeros_like(scores),
                probabilities[:, :, EOS_ID],
            )
        candidates = scores.unsqueeze(-1) + probabilities
        scores, selected = candidates.flatten(1).topk(beam_size, dim=-1)
        parent_beams = selected // probabilities.shape[-1]
        next_tokens = selected % probabilities.shape[-1]

        if sequences.shape[-1]:
            sequences = sequences.gather(
                1,
                parent_beams.unsqueeze(-1).expand(-1, -1, sequences.shape[-1]),
            )
        sequences = torch.cat((sequences, next_tokens.unsqueeze(-1)), dim=-1)
        parent_finished = finished.gather(1, parent_beams)
        lengths = lengths.gather(1, parent_beams) + (~parent_finished).long()
        finished = parent_finished | next_tokens.eq(EOS_ID)
        hidden = hidden.reshape(1, batch_size, beam_size, hidden_dim).gather(
            2,
            parent_beams.reshape(1, batch_size, beam_size, 1).expand(
                1, batch_size, beam_size, hidden_dim
            ),
        ).reshape(1, batch_size * beam_size, hidden_dim)
        previous_tokens = next_tokens.reshape(-1)
        if bool(finished.all()):
            break

    normalized_scores = scores / (((5 + lengths.float()) / 6) ** 0.6)
    best = normalized_scores.argmax(dim=-1)
    output: list[list[int]] = []
    for row_index, beam_index in enumerate(best.tolist()):
        output.append(sequences[row_index, beam_index].tolist())
    return output


def evaluate_test_split(
    result: TrainingResult,
    examples: Sequence[CorpusExample],
    *,
    batch_size: int = 128,
) -> dict[str, float]:
    """Report generated token accuracy and exact-match on held-out test data."""
    test_rows = tuple(example for example in examples if example.split == "test")
    if not test_rows:
        raise ValueError("test split must be non-empty")
    result.model.eval()
    correct = 0
    token_count = 0
    exact = 0
    with torch.no_grad():
        for start in range(0, len(test_rows), batch_size):
            batch = test_rows[start : start + batch_size]
            indices = range(len(batch))
            source, _, expected = _make_batch(
                batch,
                result.source_vocabulary,
                result.target_vocabulary,
                indices,
            )
            predictions = _beam_decode(
                result.model,
                source,
                max_tokens=min(160, result.model.max_length),
            )
            for predicted, target in zip(predictions, expected.tolist()):
                target = [token for token in target if token != PAD_ID]
                if EOS_ID in predicted:
                    predicted = predicted[: predicted.index(EOS_ID) + 1]
                correct += sum(
                    int(predicted[index] == target[index])
                    for index in range(min(len(predicted), len(target)))
                )
                token_count += max(len(predicted), len(target))
                exact += int(predicted == target)
    return {
        "test_examples": float(len(test_rows)),
        "token_accuracy": correct / max(token_count, 1),
        "exact_match": exact / len(test_rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--patience", type=int, default=4)
    parser.add_argument("--translate", help="translate one English sentence using the checkpoint")
    args = parser.parse_args()

    if args.translate is not None:
        print(EnglishToEruCorpusTranslator(args.checkpoint).translate(args.translate))
        return

    examples = load_corpus(args.data_dir)
    split_counts = Counter(example.split for example in examples)
    category_counts = Counter(example.category for example in examples)
    print(
        f"Loaded {len(examples)} records: "
        f"train={split_counts['train']}, val={split_counts['val']}, "
        f"test={split_counts['test']}"
    )
    print("Categories: " + ", ".join(f"{key}={value}" for key, value in sorted(category_counts.items())))
    result = train(
        examples,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        patience=args.patience,
    )
    checkpoint = save_checkpoint(result, args.checkpoint)
    metrics = evaluate_test_split(result, examples, batch_size=args.batch_size)
    print(
        f"Best epoch: {result.best_epoch}; parameters: {result.parameter_count}; "
        f"checkpoint: {checkpoint}"
    )
    print(
        "Held-out test: "
        f"token_accuracy={metrics['token_accuracy']:.4f}, "
        f"exact_match={metrics['exact_match']:.4f}"
    )
    translator = EnglishToEruCorpusTranslator(checkpoint)
    for example in (examples[0], next(row for row in examples if row.split == "test")):
        print(f"\nENGLISH: {example.english}\n{translator.translate(example.english)}")


if __name__ == "__main__":
    main()
