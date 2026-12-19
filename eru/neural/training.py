"""Train two independent, tiny translation classifiers."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import torch
from torch import nn

from eru.neural.dataset import (
    EXAMPLES,
    FRAME_BY_KEY,
    FRAME_INDEX,
    FRAMES,
    examples_for,
)
from eru.neural.model import (
    TinyClassifier,
    count_parameters,
    save_checkpoint,
)
from eru.neural.vocabulary import Vocabulary


CHECKPOINT_DIR = Path(__file__).with_name("checkpoints")
E2E_CHECKPOINT = CHECKPOINT_DIR / "english_to_eru.pt"
E2S_CHECKPOINT = CHECKPOINT_DIR / "eru_to_english.pt"
DEFAULT_EPOCHS = 160
DEFAULT_LEARNING_RATE = 0.025


@dataclass(frozen=True)
class TrainingResult:
    model: TinyClassifier
    vocabulary: Vocabulary
    labels: tuple[str, ...]
    train_losses: tuple[float, ...]
    validation_losses: tuple[float, ...]
    best_epoch: int


def _batch(
    texts: Sequence[str],
    labels: Sequence[int],
    vocabulary: Vocabulary,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    encoded = [vocabulary.encode(text) for text in texts]
    offsets = [0]
    for row in encoded[:-1]:
        offsets.append(offsets[-1] + len(row))
    token_ids = torch.tensor(
        [token for row in encoded for token in row],
        dtype=torch.long,
    )
    return (
        token_ids,
        torch.tensor(offsets, dtype=torch.long),
        torch.tensor(labels, dtype=torch.long),
    )


def _loss(
    model: TinyClassifier,
    texts: Sequence[str],
    labels: Sequence[int],
    vocabulary: Vocabulary,
) -> float:
    token_ids, offsets, targets = _batch(texts, labels, vocabulary)
    with torch.no_grad():
        return float(nn.functional.cross_entropy(model(token_ids, offsets), targets))


def train_classifier(
    train_texts: Sequence[str],
    train_labels: Sequence[int],
    validation_texts: Sequence[str],
    validation_labels: Sequence[int],
    labels: tuple[str, ...],
    *,
    epochs: int = DEFAULT_EPOCHS,
    learning_rate: float = DEFAULT_LEARNING_RATE,
    seed: int = 17,
) -> TrainingResult:
    if not train_texts or len(train_texts) != len(train_labels):
        raise ValueError("training examples and labels must be non-empty and aligned")
    if len(validation_texts) != len(validation_labels):
        raise ValueError("validation examples and labels must be aligned")
    if epochs <= 0:
        raise ValueError("epochs must be positive")

    torch.manual_seed(seed)
    vocabulary = Vocabulary.from_texts(tuple(train_texts))
    model = TinyClassifier(len(vocabulary.tokens), len(labels))
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    token_ids, offsets, targets = _batch(train_texts, train_labels, vocabulary)
    train_losses: list[float] = []
    validation_losses: list[float] = []
    best_state = copy.deepcopy(model.state_dict())
    best_validation_loss = float("inf")
    best_epoch = 0

    for epoch in range(1, epochs + 1):
        model.train()
        optimizer.zero_grad()
        logits = model(token_ids, offsets)
        loss = nn.functional.cross_entropy(logits, targets)
        loss.backward()
        optimizer.step()
        train_losses.append(float(loss.detach()))

        model.eval()
        validation_loss = (
            _loss(model, validation_texts, validation_labels, vocabulary)
            if validation_texts
            else train_losses[-1]
        )
        validation_losses.append(validation_loss)
        if validation_loss < best_validation_loss:
            best_validation_loss = validation_loss
            best_epoch = epoch
            best_state = copy.deepcopy(model.state_dict())

    model.load_state_dict(best_state)
    model.eval()
    return TrainingResult(
        model,
        vocabulary,
        labels,
        tuple(train_losses),
        tuple(validation_losses),
        best_epoch,
    )


def _train_english_to_eru(epochs: int) -> TrainingResult:
    train = examples_for("train")
    validation = examples_for("validation")
    return train_classifier(
        [example.english for example in train],
        [FRAME_INDEX[example.frame_key] for example in train],
        [example.english for example in validation],
        [FRAME_INDEX[example.frame_key] for example in validation],
        tuple(frame.key for frame in FRAMES),
        epochs=epochs,
        seed=17,
    )


def _train_eru_to_english(epochs: int) -> TrainingResult:
    train = examples_for("train")
    validation = examples_for("validation")
    return train_classifier(
        [
            FRAME_BY_KEY[example.frame_key].representation.serialize()
            for example in train
        ],
        [FRAME_INDEX[example.frame_key] for example in train],
        [
            FRAME_BY_KEY[example.frame_key].representation.serialize()
            for example in validation
        ],
        [FRAME_INDEX[example.frame_key] for example in validation],
        tuple(frame.key for frame in FRAMES),
        epochs=epochs,
        seed=29,
    )


def _report(name: str, result: TrainingResult, checkpoint: Path) -> None:
    epochs = len(result.train_losses)
    checkpoints = sorted({1, epochs, *range(20, epochs + 1, 20)})
    print(f"{name}")
    for epoch in checkpoints:
        print(
            f"Epoch {epoch}/{epochs} "
            f"loss: {result.train_losses[epoch - 1]:.4f} "
            f"validation: {result.validation_losses[epoch - 1]:.4f}"
        )
    print(
        f"best validation: {result.validation_losses[result.best_epoch - 1]:.4f} "
        f"at epoch {result.best_epoch}/{epochs}"
    )
    print(
        f"parameters: {count_parameters(result.model)}; "
        f"vocabulary: {len(result.vocabulary.tokens)}; "
        f"checkpoint: {checkpoint}"
    )
    save_checkpoint(checkpoint, result.model, result.vocabulary, result.labels)


def train_both(
    *,
    epochs: int = DEFAULT_EPOCHS,
    checkpoint_dir: str | Path = CHECKPOINT_DIR,
) -> tuple[TrainingResult, TrainingResult]:
    torch.set_num_threads(1)
    target_dir = Path(checkpoint_dir)
    english_to_eru_path = target_dir / E2E_CHECKPOINT.name
    eru_to_english_path = target_dir / E2S_CHECKPOINT.name

    print("Training English → Eru")
    english_to_eru = _train_english_to_eru(epochs)
    _report("English → Eru complete", english_to_eru, english_to_eru_path)

    print("Training Eru → English")
    eru_to_english = _train_eru_to_english(epochs)
    _report("Eru → English complete", eru_to_english, eru_to_english_path)
    print(
        "Dataset: "
        f"{len(examples_for('train'))} train / "
        f"{len(examples_for('validation'))} validation / "
        f"{len(examples_for('test'))} test; "
        f"{len(EXAMPLES)} examples total. Test examples were not trained."
    )
    return english_to_eru, eru_to_english


def main() -> None:
    train_both()


if __name__ == "__main__":
    main()
