"""Tokenization and a small, deterministic word vocabulary."""

from __future__ import annotations

from dataclasses import dataclass
import re


_TOKEN_PATTERN = re.compile(r"[a-z]+(?:'[a-z]+)?|[0-9]+|[^\w\s]", re.IGNORECASE)
UNKNOWN_TOKEN = "<UNK>"


def tokenize(text: str) -> tuple[str, ...]:
    """Split text into lowercase tokens with a few regular English inflections normalized."""
    return tuple(_normalize_token(token.lower()) for token in _TOKEN_PATTERN.findall(text))


def _normalize_token(token: str) -> str:
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        stem = token[:-3]
        if len(stem) > 2 and stem[-1] == stem[-2]:
            stem = stem[:-1]
        if stem.endswith("y"):
            return stem
        if stem.endswith("i"):
            return stem[:-1] + "y"
        return stem
    if len(token) > 4 and token.endswith("ees"):
        return token[:-1]
    if len(token) > 4 and token.endswith(("ches", "shes", "xes", "zes", "sses")):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


@dataclass(frozen=True)
class Vocabulary:
    tokens: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.tokens or self.tokens[0] != UNKNOWN_TOKEN:
            raise ValueError(f"the first vocabulary token must be {UNKNOWN_TOKEN}")
        if len(set(self.tokens)) != len(self.tokens):
            raise ValueError("vocabulary tokens must be unique")

    @classmethod
    def from_texts(cls, texts: list[str] | tuple[str, ...]) -> Vocabulary:
        words = sorted({token for text in texts for token in tokenize(text)})
        return cls((UNKNOWN_TOKEN, *words))

    @property
    def token_to_id(self) -> dict[str, int]:
        return {token: index for index, token in enumerate(self.tokens)}

    def unknown_tokens(self, text: str) -> tuple[str, ...]:
        known = set(self.tokens)
        return tuple(dict.fromkeys(token for token in tokenize(text) if token not in known))

    def encode(self, text: str) -> list[int]:
        token_ids = self.token_to_id
        return [token_ids.get(token, 0) for token in tokenize(text)] or [0]
