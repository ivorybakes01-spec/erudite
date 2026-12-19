"""The tiny shared classifier architecture and checkpoint helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from torch import nn

from eru.neural.vocabulary import Vocabulary


EMBEDDING_DIM = 16
HIDDEN_DIM = 32
MIN_CONFIDENCE = 0.55
MIN_MARGIN = 0.10


class TinyClassifier(nn.Module):
    """Mean token embedding followed by one small hidden layer."""

    def __init__(
        self,
        vocabulary_size: int,
        class_count: int,
        embedding_dim: int = EMBEDDING_DIM,
        hidden_dim: int = HIDDEN_DIM,
    ) -> None:
        super().__init__()
        self.embedding = nn.EmbeddingBag(
            vocabulary_size,
            embedding_dim,
            mode="mean",
            padding_idx=0,
        )
        self.hidden = nn.Linear(embedding_dim, hidden_dim)
        self.activation = nn.ReLU()
        self.output = nn.Linear(hidden_dim, class_count)

    def forward(self, token_ids: torch.Tensor, offsets: torch.Tensor) -> torch.Tensor:
        embedded = self.embedding(token_ids, offsets)
        return self.output(self.activation(self.hidden(embedded)))


def count_parameters(model: nn.Module) -> int:
    return sum(parameter.numel() for parameter in model.parameters())


def save_checkpoint(
    path: str | Path,
    model: TinyClassifier,
    vocabulary: Vocabulary,
    labels: tuple[str, ...],
) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "format_version": 1,
            "vocabulary": list(vocabulary.tokens),
            "labels": list(labels),
            "embedding_dim": EMBEDDING_DIM,
            "hidden_dim": HIDDEN_DIM,
            "state_dict": model.state_dict(),
        },
        target,
    )


@dataclass
class LoadedModel:
    model: TinyClassifier
    vocabulary: Vocabulary
    labels: tuple[str, ...]


def load_checkpoint(path: str | Path) -> LoadedModel:
    checkpoint: Any = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(checkpoint, dict) or checkpoint.get("format_version") != 1:
        raise ValueError("unsupported neural checkpoint format")
    vocabulary = Vocabulary(tuple(checkpoint["vocabulary"]))
    labels = tuple(checkpoint["labels"])
    embedding_dim = int(checkpoint["embedding_dim"])
    hidden_dim = int(checkpoint["hidden_dim"])
    model = TinyClassifier(
        len(vocabulary.tokens),
        len(labels),
        embedding_dim,
        hidden_dim,
    )
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    return LoadedModel(model, vocabulary, labels)
