"""Training loop for the isolated communicative-act classifier."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import random
import time
from typing import Sequence

import torch
from torch import nn
from torch.nn.utils.rnn import pad_sequence

from eru.neural.act_dataset import ACTS, ACT_INDEX, ActExample, examples_for
from eru.neural.act_model import (
    CHECKPOINT,
    CONFIDENCE_THRESHOLD,
    HIDDEN_SIZE,
    EMBEDDING_SIZE,
    ActSequenceClassifier,
    count_act_parameters,
    save_act_checkpoint,
)
from eru.neural.vocabulary import Vocabulary


DEFAULT_EPOCHS = 20
DEFAULT_BATCH_SIZE = 128
DEFAULT_LEARNING_RATE = 0.002
DEFAULT_SEED = 1729


@dataclass(frozen=True)
class ActTrainingResult:
    model: ActSequenceClassifier
    vocabulary: Vocabulary
    labels: tuple[str, ...]
    training_losses: tuple[float, ...]
    validation_losses: tuple[float, ...]
    best_epoch: int
    elapsed_seconds: float


def _encode_rows(
    examples: Sequence[ActExample],
    vocabulary: Vocabulary,
) -> tuple[list[torch.Tensor], torch.Tensor]:
    sequences = [
        torch.tensor(vocabulary.encode(example.text), dtype=torch.long)
        for example in examples
    ]
    labels = torch.tensor(
        [ACT_INDEX[example.communicative_act] for example in examples],
        dtype=torch.long,
    )
    return sequences, labels


def _collate(
    sequences: Sequence[torch.Tensor],
    labels: torch.Tensor,
    indices: torch.Tensor,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    rows = [sequences[int(index)] for index in indices]
    lengths = torch.tensor([len(row) for row in rows], dtype=torch.long)
    padded = pad_sequence(rows, batch_first=True, padding_value=0)
    return padded, lengths, labels[indices]


def _validation_loss(
    model: ActSequenceClassifier,
    sequences: Sequence[torch.Tensor],
    labels: torch.Tensor,
    *,
    batch_size: int,
) -> float:
    model.eval()
    total_loss = 0.0
    total_examples = 0
    with torch.no_grad():
        for start in range(0, len(sequences), batch_size):
            indices = torch.arange(start, min(start + batch_size, len(sequences)))
            token_ids, lengths, targets = _collate(sequences, labels, indices)
            logits = model(token_ids, lengths)
            loss = nn.functional.cross_entropy(logits, targets, reduction="sum")
            total_loss += float(loss)
            total_examples += len(indices)
    return total_loss / max(1, total_examples)


def train_act_classifier(
    train_examples: Sequence[ActExample] | None = None,
    validation_examples: Sequence[ActExample] | None = None,
    *,
    epochs: int = DEFAULT_EPOCHS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    learning_rate: float = DEFAULT_LEARNING_RATE,
    seed: int = DEFAULT_SEED,
    patience: int = 5,
) -> ActTrainingResult:
    """Train using only explicit train and validation examples."""
    train_rows = tuple(train_examples if train_examples is not None else examples_for("train"))
    validation_rows = tuple(
        validation_examples
        if validation_examples is not None
        else examples_for("validation")
    )
    if not train_rows:
        raise ValueError("training data must not be empty")
    if not validation_rows:
        raise ValueError("validation data must not be empty")
    if any(row.split == "test" for row in (*train_rows, *validation_rows)):
        raise ValueError("test examples cannot be used for optimization")
    if any(row.split != "train" for row in train_rows):
        raise ValueError("training examples must come from the train split")
    if any(row.split != "validation" for row in validation_rows):
        raise ValueError("validation examples must come from the validation split")
    if epochs <= 0 or batch_size <= 0 or patience <= 0:
        raise ValueError("epochs, batch size, and patience must be positive")

    torch.set_num_threads(1)
    torch.manual_seed(seed)
    random.seed(seed)
    rng = torch.Generator().manual_seed(seed)
    vocabulary = Vocabulary.from_texts(tuple(row.text for row in train_rows))
    train_sequences, train_labels = _encode_rows(train_rows, vocabulary)
    validation_sequences, validation_labels = _encode_rows(
        validation_rows, vocabulary
    )
    model = ActSequenceClassifier(
        len(vocabulary.tokens),
        len(ACTS),
        EMBEDDING_SIZE,
        HIDDEN_SIZE,
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    best_state = {
        key: value.detach().clone()
        for key, value in model.state_dict().items()
    }
    best_validation = float("inf")
    best_epoch = 0
    stale_epochs = 0
    training_losses: list[float] = []
    validation_losses: list[float] = []
    started = time.perf_counter()

    for epoch in range(1, epochs + 1):
        model.train()
        order = torch.randperm(len(train_sequences), generator=rng)
        epoch_loss = 0.0
        seen = 0
        for start in range(0, len(order), batch_size):
            indices = order[start:start + batch_size]
            token_ids, lengths, targets = _collate(
                train_sequences, train_labels, indices
            )
            optimizer.zero_grad(set_to_none=True)
            logits = model(token_ids, lengths)
            loss = nn.functional.cross_entropy(logits, targets)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            batch_count = len(indices)
            epoch_loss += float(loss.detach()) * batch_count
            seen += batch_count
        training_losses.append(epoch_loss / max(1, seen))

        validation_loss = _validation_loss(
            model,
            validation_sequences,
            validation_labels,
            batch_size=batch_size,
        )
        validation_losses.append(validation_loss)
        if validation_loss < best_validation:
            best_validation = validation_loss
            best_epoch = epoch
            best_state = {
                key: value.detach().clone()
                for key, value in model.state_dict().items()
            }
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= patience:
                break

    model.load_state_dict(best_state)
    model.eval()
    return ActTrainingResult(
        model=model,
        vocabulary=vocabulary,
        labels=ACTS,
        training_losses=tuple(training_losses),
        validation_losses=tuple(validation_losses),
        best_epoch=best_epoch,
        elapsed_seconds=time.perf_counter() - started,
    )


def save_training_result(
    result: ActTrainingResult,
    checkpoint: str | Path = CHECKPOINT,
) -> Path:
    target = Path(checkpoint)
    save_act_checkpoint(target, result.model, result.vocabulary, result.labels,
                        confidence_threshold=CONFIDENCE_THRESHOLD)
    return target


def count_parameters(result: ActTrainingResult) -> int:
    return count_act_parameters(result.model)
