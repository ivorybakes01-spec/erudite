"""Independent, validation-selected predicate verifier for CBit candidates."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import random
from typing import Any, Sequence

import torch
from torch import nn

from eru.neural.corpus_seq2seq import tokenize as sequence_tokenize
from eru.neural.vocabulary import Vocabulary


CHECKPOINT = Path(__file__).with_name("checkpoints") / "english_to_cbit.predicate_guard.pt"
FORMAT_VERSION = 1


class PredicateClassifier(nn.Module):
    """Small bag-of-words classifier used only as an independent disagreement check."""

    def __init__(self, vocabulary_size: int, class_count: int) -> None:
        super().__init__()
        self.embedding = nn.EmbeddingBag(vocabulary_size, 32, mode="mean")
        self.dropout = nn.Dropout(0.3)
        self.hidden = nn.Linear(32, 48)
        self.output_dropout = nn.Dropout(0.3)
        self.output = nn.Linear(48, class_count)

    def forward(self, tokens: torch.Tensor, offsets: torch.Tensor) -> torch.Tensor:
        values = self.dropout(self.embedding(tokens, offsets))
        return self.output(self.output_dropout(torch.relu(self.hidden(values))))


@dataclass(frozen=True)
class PredicateExample:
    english: str
    predicate: str
    split: str
    group_id: str | None = None


@dataclass(frozen=True)
class PredicateTrainingResult:
    model: PredicateClassifier
    vocabulary: Vocabulary
    labels: tuple[str, ...]
    training_losses: tuple[float, ...]
    validation_losses: tuple[float, ...]
    validation_accuracy: float
    best_epoch: int


@dataclass(frozen=True)
class PredicatePrediction:
    predicate: str
    confidence: float
    margin: float


def examples_from_pairs(pairs: Sequence[Any]) -> tuple[PredicateExample, ...]:
    """Project paired CBit supervision onto predicate labels only."""
    from eru.neural.translator_contract import parse_translator_output

    examples: list[PredicateExample] = []
    for pair in pairs:
        parsed = parse_translator_output(pair.english, pair.target)
        if not parsed.accepted or len(parsed.output.cbits) != 1:
            raise ValueError(f"predicate guard needs one valid CBit per row: {pair.record_id}")
        examples.append(PredicateExample(
            pair.english,
            parsed.output.cbits[0].predicate,
            pair.split,
            pair.group_id,
        ))
    return tuple(examples)


def _batch(
    rows: Sequence[PredicateExample],
    vocabulary: Vocabulary,
    labels: tuple[str, ...],
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    token_to_id = vocabulary.token_to_id
    label_to_id = {label: index for index, label in enumerate(labels)}
    encoded = [
        [token_to_id.get(token, 0) for token in _tokens(row.english)]
        for row in rows
    ]
    offsets: list[int] = []
    values: list[int] = []
    for tokens in encoded:
        offsets.append(len(values))
        values.extend(tokens or [0])
    targets = [label_to_id[row.predicate] for row in rows]
    return (
        torch.tensor(values, dtype=torch.long),
        torch.tensor(offsets, dtype=torch.long),
        torch.tensor(targets, dtype=torch.long),
    )


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(token.lower() for token in sequence_tokenize(text) if token.strip())


def _loss(model: PredicateClassifier, rows: Sequence[PredicateExample],
          vocabulary: Vocabulary, labels: tuple[str, ...]) -> tuple[float, float]:
    model.eval()
    losses: list[float] = []
    correct = 0
    with torch.no_grad():
        for start in range(0, len(rows), 512):
            batch = rows[start:start + 512]
            tokens, offsets, targets = _batch(batch, vocabulary, labels)
            logits = model(tokens, offsets)
            losses.append(float(nn.functional.cross_entropy(logits, targets)))
            correct += int(logits.argmax(dim=-1).eq(targets).sum())
    return sum(losses) / max(len(losses), 1), correct / max(len(rows), 1)


def train(
    pairs: Sequence[Any],
    *,
    epochs: int = 40,
    learning_rate: float = 0.003,
    patience: int = 5,
    seed: int = 781,
) -> PredicateTrainingResult:
    examples = examples_from_pairs(pairs)
    train_rows = tuple(row for row in examples if row.split == "train")
    validation_rows = tuple(row for row in examples if row.split == "val")
    if not train_rows or not validation_rows:
        raise ValueError("predicate guard needs train and validation examples")
    group_splits: dict[str, set[str]] = {}
    for row in examples:
        if row.group_id:
            group_splits.setdefault(row.group_id, set()).add(row.split)
    if any(len(splits) > 1 for splits in group_splits.values()):
        raise ValueError("predicate guard group crosses data splits")

    torch.set_num_threads(1)
    torch.manual_seed(seed)
    random.seed(seed)
    vocabulary = Vocabulary.from_texts(tuple(row.english for row in train_rows))
    labels = tuple(sorted({row.predicate for row in train_rows}))
    model = PredicateClassifier(len(vocabulary.tokens), len(labels))
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.02)
    rng = torch.Generator().manual_seed(seed)
    best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
    best_loss = float("inf")
    best_epoch = 0
    stale = 0
    train_losses: list[float] = []
    val_losses: list[float] = []

    for epoch in range(1, epochs + 1):
        model.train()
        order = torch.randperm(len(train_rows), generator=rng).tolist()
        running = 0.0
        seen = 0
        for start in range(0, len(order), 512):
            batch = tuple(train_rows[index] for index in order[start:start + 512])
            tokens, offsets, targets = _batch(batch, vocabulary, labels)
            optimizer.zero_grad(set_to_none=True)
            loss = nn.functional.cross_entropy(model(tokens, offsets), targets)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            running += float(loss.detach()) * len(batch)
            seen += len(batch)
        training_loss = running / max(seen, 1)
        validation_loss, _ = _loss(model, validation_rows, vocabulary, labels)
        train_losses.append(training_loss)
        val_losses.append(validation_loss)
        print(
            f"Predicate guard epoch {epoch}/{epochs} "
            f"train={training_loss:.4f} val={validation_loss:.4f}", flush=True
        )
        if validation_loss < best_loss:
            best_loss = validation_loss
            best_epoch = epoch
            best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                break

    model.load_state_dict(best_state)
    _, validation_accuracy = _loss(model, validation_rows, vocabulary, labels)
    model.eval()
    return PredicateTrainingResult(
        model, vocabulary, labels, tuple(train_losses), tuple(val_losses),
        validation_accuracy, best_epoch,
    )


def save(result: PredicateTrainingResult, path: str | Path = CHECKPOINT) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "format_version": FORMAT_VERSION,
        "model_config": {"vocabulary_size": len(result.vocabulary.tokens), "class_count": len(result.labels)},
        "vocabulary": list(result.vocabulary.tokens),
        "labels": list(result.labels),
        "state_dict": result.model.state_dict(),
        "best_epoch": result.best_epoch,
        "training_losses": list(result.training_losses),
        "validation_losses": list(result.validation_losses),
        "validation_accuracy": result.validation_accuracy,
    }, target)
    return target


class CBitPredicateVerifier:
    def __init__(self, path: str | Path = CHECKPOINT) -> None:
        payload: Any = torch.load(path, map_location="cpu", weights_only=True)
        if not isinstance(payload, dict) or payload.get("format_version") != FORMAT_VERSION:
            raise ValueError("unsupported CBit predicate verifier checkpoint")
        self.vocabulary = Vocabulary(tuple(payload["vocabulary"]))
        self.labels = tuple(payload["labels"])
        self.model = PredicateClassifier(**payload["model_config"])
        self.model.load_state_dict(payload["state_dict"])
        self.model.eval()

    def predict(self, english: str) -> PredicatePrediction:
        tokens, offsets, _ = _batch(
            (PredicateExample(english, self.labels[0], "inference"),),
            self.vocabulary,
            self.labels,
        )
        with torch.no_grad():
            probabilities = torch.softmax(self.model(tokens, offsets)[0], dim=-1)
        values, indices = torch.topk(probabilities, min(2, probabilities.numel()))
        confidence = float(values[0])
        margin = confidence - float(values[1]) if len(values) > 1 else confidence
        return PredicatePrediction(self.labels[int(indices[0])], confidence, margin)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "english_to_cbit_corpus")
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--epochs", type=int, default=40)
    args = parser.parse_args()
    from eru.neural.cbit_supervised_translation import load_pairs

    result = train(load_pairs(args.data_dir), epochs=args.epochs)
    checkpoint = save(result, args.checkpoint)
    print(f"Best epoch={result.best_epoch}; validation predicate accuracy={result.validation_accuracy:.3f}")
    print(f"Checkpoint: {checkpoint}")


if __name__ == "__main__":
    main()
