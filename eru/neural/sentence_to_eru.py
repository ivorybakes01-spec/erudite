"""English-to-Eru translation using its own trained classifier."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import torch

from eru.neural.dataset import FRAME_BY_KEY
from eru.neural.model import (
    MIN_CONFIDENCE,
    MIN_MARGIN,
    LoadedModel,
    load_checkpoint,
)
from eru.knowledge.core.semantic_core import CBitSize
from eru.neural.representation import EruRepresentation, RepresentationError
from eru.neural.training import E2E_CHECKPOINT
from eru.neural.vocabulary import tokenize


@dataclass(frozen=True)
class FrameCandidate:
    frame_key: str
    representation: EruRepresentation
    confidence: float


@dataclass(frozen=True)
class EnglishTranslation:
    representation: EruRepresentation | None
    frame_key: str | None
    confidence: float
    failure: str | None = None
    predicted_representation: EruRepresentation | None = None
    candidates: tuple[FrameCandidate, ...] = ()
    normalized_input: str = ""
    tokens: tuple[str, ...] = ()
    unknown_tokens: tuple[str, ...] = ()
    method: str = "neural"

    @property
    def accepted(self) -> bool:
        return self.representation is not None and self.failure is None

    @property
    def resolution_status(self) -> str:
        if not self.accepted:
            return "REJECTED"
        return "PARTIALLY_RESOLVED" if self.unknown_tokens else "FULLY_RESOLVED"


class EnglishToEruTranslator:
    def __init__(
        self,
        checkpoint: str | Path = E2E_CHECKPOINT,
        *,
        loaded: LoadedModel | None = None,
    ) -> None:
        self.loaded = loaded or load_checkpoint(checkpoint)

    def translate(self, sentence: str) -> EnglishTranslation:
        normalized_tokens = tokenize(sentence)
        normalized_input = " ".join(normalized_tokens)
        if not normalized_tokens:
            return EnglishTranslation(
                None,
                None,
                0.0,
                "input sentence is empty",
                normalized_input=normalized_input,
                tokens=normalized_tokens,
            )
        unknown = self.loaded.vocabulary.unknown_tokens(sentence)
        try:
            semantic_representation = EruRepresentation.from_semantic_text(
                sentence,
                unresolved_tokens=unknown,
            )
            size = semantic_representation.cbit_size
        except RepresentationError:
            semantic_representation = None
            size = None
        if size in {CBitSize.QUAD, CBitSize.PENTA} or (
            semantic_representation is not None
            and semantic_representation.predicate in {"BORROW", "PAINT"}
        ):
            return EnglishTranslation(
                semantic_representation,
                "semantic_cbit",
                1.0,
                predicted_representation=semantic_representation,
                normalized_input=normalized_input,
                tokens=normalized_tokens,
                unknown_tokens=unknown,
                method="semantic_parser",
            )
        if unknown:
            return self._predict_with_unknowns(
                sentence,
                normalized_input,
                normalized_tokens,
                unknown,
            )
        return self._predict(sentence, normalized_input, normalized_tokens)

    def _predict_with_unknowns(
        self,
        sentence: str,
        normalized_input: str,
        normalized_tokens: tuple[str, ...],
        unknown_tokens: tuple[str, ...],
    ) -> EnglishTranslation:
        encoded = self.loaded.vocabulary.encode(sentence)
        token_ids = torch.tensor(encoded, dtype=torch.long)
        offsets = torch.tensor([0], dtype=torch.long)
        with torch.no_grad():
            probabilities = torch.softmax(
                self.loaded.model(token_ids, offsets)[0], dim=0
            )
        values, indices = torch.topk(probabilities, min(3, probabilities.numel()))
        class_index = int(indices[0])
        top_key = self.loaded.labels[class_index]
        top_frame = FRAME_BY_KEY.get(top_key)
        candidates = self._candidates(values, indices)
        predicted = None if top_frame is None else top_frame.representation

        group_scores: dict[tuple[str, str, tuple[str, ...]], float] = {}
        for label, probability in zip(
            self.loaded.labels, probabilities.tolist()
        ):
            frame = FRAME_BY_KEY.get(label)
            if frame is None:
                continue
            key = self._structure_key(frame.representation)
            group_scores[key] = group_scores.get(key, 0.0) + probability
        ranked_groups = sorted(
            group_scores.items(),
            key=lambda item: item[1],
            reverse=True,
        )
        confidence = ranked_groups[0][1] if ranked_groups else 0.0
        margin = (
            confidence - ranked_groups[1][1]
            if len(ranked_groups) > 1
            else confidence
        )
        base = {
            "frame_key": top_key,
            "confidence": confidence,
            "candidates": candidates,
            "normalized_input": normalized_input,
            "tokens": normalized_tokens,
            "unknown_tokens": unknown_tokens,
        }

        try:
            parsed = EruRepresentation.from_semantic_text(
                sentence,
                unresolved_tokens=unknown_tokens,
            )
        except RepresentationError as error:
            return EnglishTranslation(
                None,
                failure=f"unsupported or incomplete structure: {error}",
                predicted_representation=predicted,
                **base,
            )

        parsed_key = self._structure_key(parsed)
        top_group = ranked_groups[0][0] if ranked_groups else None
        if top_group != parsed_key:
            return EnglishTranslation(
                None,
                failure="neural structural prediction did not match the "
                "validated semantic parse",
                predicted_representation=predicted,
                **base,
            )
        if confidence < MIN_CONFIDENCE or margin < MIN_MARGIN:
            return EnglishTranslation(
                None,
                failure=f"uncertain neural structural prediction "
                f"(confidence={confidence:.3f}, margin={margin:.3f})",
                predicted_representation=predicted,
                **base,
            )

        represented_unknown = {
            token
            for argument in parsed.arguments
            if argument.lexical_status == "UNRESOLVED"
            for token in tokenize(argument.surface_form or "")
        }
        missing_unknown = set(unknown_tokens) - represented_unknown
        if missing_unknown:
            return EnglishTranslation(
                None,
                failure="could not preserve unknown word(s) in the parsed "
                "arguments: " + ", ".join(sorted(missing_unknown)),
                predicted_representation=predicted,
                **base,
            )
        return EnglishTranslation(
            parsed,
            predicted_representation=parsed,
            **base,
        )

    @staticmethod
    def _structure_key(
        representation: EruRepresentation,
    ) -> tuple[str, str, tuple[str, ...]]:
        return (
            representation.predicate,
            representation.polarity,
            tuple(argument.role for argument in representation.arguments),
        )

    def _candidates(
        self,
        values: torch.Tensor,
        indices: torch.Tensor,
    ) -> tuple[FrameCandidate, ...]:
        candidates: list[FrameCandidate] = []
        for value, index in zip(values, indices):
            label = self.loaded.labels[int(index)]
            frame = FRAME_BY_KEY.get(label)
            if frame is not None:
                candidates.append(
                    FrameCandidate(frame.key, frame.representation, float(value))
                )
        return tuple(candidates)

    def _predict(
        self,
        sentence: str,
        normalized_input: str,
        normalized_tokens: tuple[str, ...],
    ) -> EnglishTranslation:
        encoded = self.loaded.vocabulary.encode(sentence)
        token_ids = torch.tensor(encoded, dtype=torch.long)
        offsets = torch.tensor([0], dtype=torch.long)
        with torch.no_grad():
            probabilities = torch.softmax(
                self.loaded.model(token_ids, offsets)[0], dim=0
            )
        values, indices = torch.topk(probabilities, min(3, probabilities.numel()))
        class_index = int(indices[0])
        confidence = float(values[0])
        margin = confidence - float(values[1]) if len(values) > 1 else confidence
        candidates = tuple(
            FrameCandidate(
                self.loaded.labels[int(index)],
                FRAME_BY_KEY[self.loaded.labels[int(index)]].representation,
                float(value),
            )
            for value, index in zip(values, indices)
            if self.loaded.labels[int(index)] in FRAME_BY_KEY
        )
        if confidence < MIN_CONFIDENCE or margin < MIN_MARGIN:
            uncertain_key = (
                self.loaded.labels[class_index]
                if class_index < len(self.loaded.labels)
                else None
            )
            uncertain_frame = FRAME_BY_KEY.get(uncertain_key or "")
            return EnglishTranslation(
                None,
                uncertain_key,
                confidence,
                f"uncertain neural prediction (confidence={confidence:.3f}, "
                f"margin={margin:.3f})",
                None if uncertain_frame is None else uncertain_frame.representation,
                candidates,
                normalized_input,
                normalized_tokens,
            )
        if class_index >= len(self.loaded.labels):
            return EnglishTranslation(
                None,
                None,
                confidence,
                "invalid output class",
                candidates=candidates,
                normalized_input=normalized_input,
                tokens=normalized_tokens,
            )
        frame_key = self.loaded.labels[class_index]
        frame = FRAME_BY_KEY.get(frame_key)
        if frame is None:
            return EnglishTranslation(
                None,
                frame_key,
                confidence,
                f"unknown output label: {frame_key}",
                candidates=candidates,
                normalized_input=normalized_input,
                tokens=normalized_tokens,
            )
        try:
            validated = EruRepresentation.deserialize(
                frame.representation.serialize()
            )
        except RepresentationError as error:
            return EnglishTranslation(
                None,
                frame_key,
                confidence,
                str(error),
                candidates=candidates,
                normalized_input=normalized_input,
                tokens=normalized_tokens,
            )
        return EnglishTranslation(
            validated,
            frame_key,
            confidence,
            predicted_representation=validated,
            candidates=candidates,
            normalized_input=normalized_input,
            tokens=normalized_tokens,
        )
