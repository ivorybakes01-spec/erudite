"""Eru-to-English translation using a separately trained classifier."""

from __future__ import annotations

from pathlib import Path

import torch

from eru.neural.dataset import FRAME_BY_KEY
from eru.neural.model import (
    MIN_CONFIDENCE,
    MIN_MARGIN,
    LoadedModel,
    load_checkpoint,
)
from eru.neural.representation import EruRepresentation, RepresentationError
from eru.neural.training import E2S_CHECKPOINT


class EruToEnglishTranslator:
    def __init__(
        self,
        checkpoint: str | Path = E2S_CHECKPOINT,
        *,
        loaded: LoadedModel | None = None,
    ) -> None:
        self.loaded = loaded or load_checkpoint(checkpoint)

    def translate(
        self,
        representation: EruRepresentation | str,
    ) -> tuple[str | None, float, str | None]:
        try:
            decoded = (
                EruRepresentation.deserialize(representation)
                if isinstance(representation, str)
                else EruRepresentation.deserialize(representation.serialize())
            )
        except RepresentationError as error:
            return None, 0.0, str(error)

        frame_key = next(
            (
                key
                for key, frame in FRAME_BY_KEY.items()
                if frame.representation == decoded
            ),
            None,
        )
        if frame_key is None:
            return None, 0.0, "valid Eru structure is outside the trained toy dataset"

        encoded = self.loaded.vocabulary.encode(decoded.serialize())
        token_ids = torch.tensor(encoded, dtype=torch.long)
        offsets = torch.tensor([0], dtype=torch.long)
        with torch.no_grad():
            probabilities = torch.softmax(
                self.loaded.model(token_ids, offsets)[0], dim=0
            )
        values, indices = torch.topk(probabilities, min(2, probabilities.numel()))
        class_index = int(indices[0])
        confidence = float(values[0])
        margin = confidence - float(values[1]) if len(values) > 1 else confidence
        if confidence < MIN_CONFIDENCE or margin < MIN_MARGIN:
            return (
                None,
                confidence,
                f"uncertain neural prediction (confidence={confidence:.3f}, "
                f"margin={margin:.3f})",
            )
        if class_index >= len(self.loaded.labels):
            return None, confidence, "invalid output class"
        predicted_key = self.loaded.labels[class_index]
        if predicted_key != frame_key or predicted_key not in FRAME_BY_KEY:
            return None, confidence, "predicted sentence did not validate against input Eru"
        return FRAME_BY_KEY[predicted_key].canonical_english, confidence, None
