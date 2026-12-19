"""Indexed lexical lookup over the standalone native CBit knowledge base."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
import re
from typing import Iterable

from eru.knowledge.core.semantic_core import CBit, Concept, SemanticCore


_PARTS_OF_SPEECH = {
    "noun": "n",
    "verb": "v",
    "adjective": "a",
    "adjective satellite": "s",
    "adverb": "r",
}


def normalize_lexical_form(value: str) -> str:
    """Normalize a lookup key without changing the stored display spelling."""
    return " ".join(re.sub(r"[_\-]+", " ", value).casefold().split())


@dataclass(frozen=True)
class NativeSenseEntry:
    lexical_form: str
    part_of_speech: str
    lexical_concept: Concept
    sense: Concept
    cbit: CBit


class NativeCBitIndex:
    """Build exact and prefix indexes from native ``HAS_SENSE`` CBits once.

    Exact lookup is a normalized dictionary lookup. Prefix suggestions use a
    sorted key list and binary search, avoiding repeated full concept scans.
    The index is a read-only view; it never adds meaning or evidence.
    """

    def __init__(self, core: SemanticCore, cbits: Iterable[CBit]) -> None:
        self._by_lexical_form: dict[str, list[NativeSenseEntry]] = {}
        self._by_pos: dict[str, set[str]] = {}
        for cbit in cbits:
            proposition = cbit.proposition
            if proposition.predicate != "HAS_SENSE":
                continue
            subject_id, sense_id = proposition.subject, proposition.object
            if subject_id is None or sense_id is None:
                continue
            lexical = core.resolve_referent(subject_id)
            sense = core.resolve_referent(sense_id)
            label = getattr(lexical, "label", None)
            if not isinstance(label, str) or " [lexical form, " not in label:
                continue
            term, pos_label = label.rsplit(" [lexical form, ", 1)
            pos_label = pos_label.removesuffix("]")
            part_of_speech = _PARTS_OF_SPEECH.get(pos_label)
            if part_of_speech is None:
                continue
            key = normalize_lexical_form(term)
            if not key:
                continue
            self._by_lexical_form.setdefault(key, []).append(
                NativeSenseEntry(term, part_of_speech, lexical, sense, cbit)
            )
            self._by_pos.setdefault(part_of_speech, set()).add(key)
        for entries in self._by_lexical_form.values():
            entries.sort(key=lambda entry: (
                getattr(entry.sense, "label", "").casefold(),
                str(entry.sense.id),
            ))
        self._keys = tuple(sorted(self._by_lexical_form))
        self._keys_by_pos = {
            part_of_speech: tuple(sorted(keys))
            for part_of_speech, keys in self._by_pos.items()
        }

    def lookup(
        self, term: str, *, part_of_speech: str | None = None
    ) -> tuple[NativeSenseEntry, ...]:
        """Return all matching senses, optionally restricted to a WordNet POS."""
        entries = self._by_lexical_form.get(normalize_lexical_form(term), ())
        if part_of_speech is None:
            return tuple(entries)
        if part_of_speech not in _PARTS_OF_SPEECH.values():
            raise ValueError("part_of_speech must be one of n, v, a, s, or r")
        return tuple(item for item in entries if item.part_of_speech == part_of_speech)

    def suggest(
        self,
        prefix: str,
        *,
        limit: int = 12,
        part_of_speech: str | None = None,
    ) -> tuple[str, ...]:
        """Return sorted matching lexical forms, optionally restricted by POS."""
        key = normalize_lexical_form(prefix)
        if not key or limit < 1:
            return ()
        if part_of_speech is not None and part_of_speech not in _PARTS_OF_SPEECH.values():
            raise ValueError("part_of_speech must be one of n, v, a, s, or r")
        keys = self._keys if part_of_speech is None else self._keys_by_pos.get(part_of_speech, ())
        start = bisect_left(keys, key)
        matches = []
        for position in range(start, len(keys)):
            candidate = keys[position]
            if not candidate.startswith(key):
                break
            matches.append(candidate)
            if len(matches) >= limit:
                break
        return tuple(matches)
