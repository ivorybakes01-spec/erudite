"""Small sequence model and confidence-aware inference for Phase 2 acts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from torch import nn
from torch.nn.utils.rnn import pad_sequence

from eru.neural.act_dataset import ACTS
from eru.neural.vocabulary import Vocabulary


EMBEDDING_SIZE = 32
HIDDEN_SIZE = 32
DROPOUT = 0.15
CONFIDENCE_THRESHOLD = 0.60
MARGIN_THRESHOLD = 0.12
CHECKPOINT = Path(__file__).with_name("checkpoints") / "communicative_act.pt"


class ActSequenceClassifier(nn.Module):
    """Bidirectional GRU classifier over token sequences."""

    def __init__(
        self,
        vocabulary_size: int,
        class_count: int = len(ACTS),
        embedding_size: int = EMBEDDING_SIZE,
        hidden_size: int = HIDDEN_SIZE,
        dropout: float = DROPOUT,
    ) -> None:
        super().__init__()
        self.embedding = nn.Embedding(vocabulary_size, embedding_size, padding_idx=0)
        self.encoder = nn.GRU(
            embedding_size,
            hidden_size,
            batch_first=True,
            bidirectional=True,
        )
        self.dropout = nn.Dropout(dropout)
        self.output = nn.Linear(hidden_size * 2, class_count)

    def forward(
        self,
        token_ids: torch.Tensor,
        lengths: torch.Tensor,
    ) -> torch.Tensor:
        embedded = self.embedding(token_ids)
        packed = nn.utils.rnn.pack_padded_sequence(
            embedded,
            lengths.cpu(),
            batch_first=True,
            enforce_sorted=False,
        )
        _, hidden = self.encoder(packed)
        encoded = torch.cat((hidden[-2], hidden[-1]), dim=1)
        return self.output(self.dropout(encoded))


def count_act_parameters(model: nn.Module) -> int:
    return sum(parameter.numel() for parameter in model.parameters())


@dataclass(frozen=True)
class ActPrediction:
    communicative_act: str | None
    confidence: float
    margin: float
    abstained: bool
    probabilities: tuple[tuple[str, float], ...]


@dataclass
class LoadedActModel:
    model: ActSequenceClassifier
    vocabulary: Vocabulary
    labels: tuple[str, ...]
    confidence_threshold: float
    margin_threshold: float

    def _decode(self, probabilities: torch.Tensor) -> ActPrediction:
        sorted_indices = torch.argsort(probabilities, descending=True)
        winner = int(sorted_indices[0])
        confidence = float(probabilities[winner])
        margin = (
            confidence - float(probabilities[int(sorted_indices[1])])
            if len(self.labels) > 1
            else confidence
        )
        abstained = (
            confidence < self.confidence_threshold
            or margin < self.margin_threshold
        )
        ranked = tuple(
            (self.labels[int(index)], float(probabilities[int(index)]))
            for index in sorted_indices
        )
        return ActPrediction(
            None if abstained else self.labels[winner],
            confidence,
            margin,
            abstained,
            ranked,
        )

    def predict(self, text: str) -> ActPrediction:
        return self.predict_many((text,))[0]

    def predict_many(self, texts: tuple[str, ...] | list[str]) -> tuple[ActPrediction, ...]:
        if not texts:
            return ()
        sequences = [
            torch.tensor(self.vocabulary.encode(text), dtype=torch.long)
            for text in texts
        ]
        lengths = torch.tensor([len(row) for row in sequences], dtype=torch.long)
        token_ids = pad_sequence(sequences, batch_first=True, padding_value=0)
        self.model.eval()
        with torch.no_grad():
            probabilities = torch.softmax(self.model(token_ids, lengths), dim=1)
        return tuple(self._decode(row) for row in probabilities)


def save_act_checkpoint(
    path: str | Path,
    model: ActSequenceClassifier,
    vocabulary: Vocabulary,
    labels: tuple[str, ...],
    *,
    confidence_threshold: float = CONFIDENCE_THRESHOLD,
    margin_threshold: float = MARGIN_THRESHOLD,
) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "format_version": 1,
            "vocabulary": list(vocabulary.tokens),
            "labels": list(labels),
            "embedding_size": EMBEDDING_SIZE,
            "hidden_size": HIDDEN_SIZE,
            "dropout": DROPOUT,
            "confidence_threshold": confidence_threshold,
            "margin_threshold": margin_threshold,
            "state_dict": model.state_dict(),
        },
        target,
    )


def load_act_checkpoint(path: str | Path = CHECKPOINT) -> LoadedActModel:
    checkpoint: Any = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(checkpoint, dict) or checkpoint.get("format_version") != 1:
        raise ValueError("unsupported communicative-act checkpoint format")
    labels = tuple(checkpoint["labels"])
    if labels != ACTS:
        raise ValueError(f"checkpoint labels do not match Phase 2 classes: {labels}")
    vocabulary = Vocabulary(tuple(checkpoint["vocabulary"]))
    model = ActSequenceClassifier(
        len(vocabulary.tokens),
        len(labels),
        int(checkpoint["embedding_size"]),
        int(checkpoint["hidden_size"]),
        float(checkpoint["dropout"]),
    )
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    return LoadedActModel(
        model,
        vocabulary,
        labels,
        float(checkpoint["confidence_threshold"]),
        float(checkpoint["margin_threshold"]),
    )
