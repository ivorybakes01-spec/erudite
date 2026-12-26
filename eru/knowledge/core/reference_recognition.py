"""General, domain-independent recognition of named and descriptive references.

A catalog entry is explicit knowledge supplied to the recognizer. Matching a
reference identifies a likely referent; it does not assert any proposition
about that referent or claim that the referent exists in the real world.
Ambiguous and unknown inputs remain explicit outcomes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text).casefold()
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_phrase = _normalize(phrase)
    if not normalized_phrase:
        return False
    return f" {normalized_phrase} " in f" {_normalize(text)} "


@dataclass(frozen=True)
class ReferenceEntry:
    """One referent and the explicit ways it may be recognized."""

    reference_id: str
    canonical_name: str
    aliases: tuple[str, ...] = ()
    cues: tuple[str, ...] = ()
    category: str | None = None

    def __post_init__(self) -> None:
        if not self.reference_id.strip():
            raise ValueError("reference_id must not be empty")
        if not self.canonical_name.strip():
            raise ValueError("canonical_name must not be empty")
        if not any(_normalize(alias) for alias in self.aliases):
            raise ValueError("a reference needs at least one non-empty alias")
        if any(not _normalize(alias) for alias in self.aliases):
            raise ValueError("aliases must not be empty")
        if any(not _normalize(cue) for cue in self.cues):
            raise ValueError("cues must not be empty")


@dataclass(frozen=True)
class ReferenceCandidate:
    reference_id: str
    canonical_name: str
    score: int
    matched_aliases: tuple[str, ...]
    matched_cues: tuple[str, ...]


@dataclass(frozen=True)
class ReferenceRecognition:
    status: str
    text: str
    candidates: tuple[ReferenceCandidate, ...]

    @property
    def recognized(self) -> bool:
        return self.status == "RECOGNIZED" and len(self.candidates) == 1

    @property
    def best_match(self) -> ReferenceCandidate | None:
        return self.candidates[0] if self.recognized else None


@dataclass
class ReferenceCatalog:
    """In-memory catalog; callers decide what knowledge is admitted."""

    _entries: dict[str, ReferenceEntry] = field(default_factory=dict)

    def add(self, entry: ReferenceEntry) -> None:
        existing = self._entries.get(entry.reference_id)
        if existing is not None and existing != entry:
            raise ValueError(
                f"reference ID {entry.reference_id!r} already has a different entry"
            )
        self._entries[entry.reference_id] = entry

    def get(self, reference_id: str) -> ReferenceEntry | None:
        return self._entries.get(reference_id)

    def entries(self) -> tuple[ReferenceEntry, ...]:
        return tuple(self._entries[key] for key in sorted(self._entries))


class ReferenceRecognizer:
    """Recognize explicit aliases and combinations of descriptive cues.

    A complete alias is strong evidence. Descriptive recognition requires at
    least two distinct catalog cues by default, so one generic word cannot
    identify a referent by itself. Tied best candidates are AMBIGUOUS.
    """

    def __init__(
        self,
        catalog: ReferenceCatalog,
        *,
        minimum_cue_matches: int = 2,
    ) -> None:
        if minimum_cue_matches < 1:
            raise ValueError("minimum_cue_matches must be at least 1")
        self.catalog = catalog
        self.minimum_cue_matches = minimum_cue_matches

    def recognize(self, text: str) -> ReferenceRecognition:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("recognition text must not be empty")

        candidates: list[ReferenceCandidate] = []
        for entry in self.catalog.entries():
            aliases = tuple(
                alias for alias in entry.aliases if _contains_phrase(text, alias)
            )
            cues = tuple(
                cue for cue in entry.cues if _contains_phrase(text, cue)
            )
            if aliases:
                score = 100 + (10 * len(aliases)) + len(cues)
            elif len(cues) >= self.minimum_cue_matches:
                score = len(cues)
            else:
                continue
            candidates.append(
                ReferenceCandidate(
                    reference_id=entry.reference_id,
                    canonical_name=entry.canonical_name,
                    score=score,
                    matched_aliases=aliases,
                    matched_cues=cues,
                )
            )

        if not candidates:
            return ReferenceRecognition("UNKNOWN", text, ())

        candidates.sort(key=lambda item: (-item.score, item.reference_id))
        best_score = candidates[0].score
        best = tuple(item for item in candidates if item.score == best_score)
        if len(best) > 1:
            return ReferenceRecognition("AMBIGUOUS", text, best)
        return ReferenceRecognition("RECOGNIZED", text, best)
