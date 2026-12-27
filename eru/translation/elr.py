"""Parser-independent ELR document model and structural validation.

ELR is a lossless linguistic-analysis interchange format. This module deliberately
keeps nested linguistic records as JSON-compatible mappings so new schema fields
and analyzer-specific extensions survive round-tripping without being interpreted.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
from typing import Any, Mapping


ELR_SCHEMA_VERSION = "0.3.0"
SPAN_COORDINATE_SYSTEM = "UNICODE_CODE_POINTS"


@dataclass(frozen=True)
class ValidationIssue:
    """A structural issue found in an ELR document."""

    code: str
    message: str
    path: str


@dataclass(frozen=True)
class SourceSpan:
    """A half-open source range using the declared coordinate system."""

    start: int
    end: int
    coordinate_system: str = SPAN_COORDINATE_SYSTEM

    def __post_init__(self) -> None:
        if (
            isinstance(self.start, bool) or not isinstance(self.start, int)
            or isinstance(self.end, bool) or not isinstance(self.end, int)
        ):
            raise ValueError("span offsets must be integers, not booleans")
        if self.start < 0 or self.end < self.start:
            raise ValueError("span must satisfy 0 <= start <= end")

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "SourceSpan":
        return cls(
            start=value["start"],
            end=value["end"],
            coordinate_system=value["coordinate_system"],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "coordinate_system": self.coordinate_system,
        }


@dataclass
class ELRDocument:
    """Lossless top-level ELR document wrapper.

    Nested records remain mappings matching the JSON schema. Unknown fields are
    retained, not interpreted, and are emitted unchanged by :meth:`to_dict`.
    """

    data: dict[str, Any]

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ELRDocument":
        if not isinstance(value, Mapping):
            raise TypeError("ELR document must be a mapping")
        return cls(data=deepcopy(dict(value)))

    @classmethod
    def from_json(cls, value: str) -> "ELRDocument":
        decoded = json.loads(value)
        if not isinstance(decoded, dict):
            raise ValueError("ELR JSON root must be an object")
        return cls.from_dict(decoded)

    def to_dict(self) -> dict[str, Any]:
        return deepcopy(self.data)

    def to_json(self, *, indent: int | None = 2) -> str:
        return json.dumps(self.data, ensure_ascii=False, indent=indent)

    @property
    def document_id(self) -> str:
        return self.data["document_id"]

    @property
    def original_text(self) -> str:
        return self.data["source"]["original_text"]

    @property
    def language(self) -> str | None:
        return self.data["source"].get("language")

    @property
    def sentences(self) -> list[dict[str, Any]]:
        return self.data["sentences"]

    @property
    def paragraphs(self) -> list[dict[str, Any]]:
        return self.data["paragraphs"]

    @property
    def document_blocks(self) -> list[dict[str, Any]] | None:
        return self.data.get("document_blocks")


def validate_document(document: ELRDocument | Mapping[str, Any]) -> list[ValidationIssue]:
    """Validate document-level invariants without interpreting linguistic content.

    This is intentionally not a replacement for full JSON Schema validation.
    It checks the cross-record invariants that JSON Schema cannot express easily.
    """
    data = document.data if isinstance(document, ELRDocument) else document
    issues: list[ValidationIssue] = []

    def issue(code: str, message: str, path: str) -> None:
        issues.append(ValidationIssue(code, message, path))

    if not isinstance(data, Mapping):
        return [ValidationIssue("DOCUMENT_TYPE", "document root must be an object", "$")]

    required = ("schema_version", "document_id", "source", "paragraphs",
                "sentences", "document_relationships", "analyzer_metadata")
    for key in required:
        if key not in data:
            issue("MISSING_FIELD", f"required field {key!r} is missing", f"$.{key}")

    if data.get("schema_version") != ELR_SCHEMA_VERSION:
        issue("SCHEMA_VERSION", f"expected schema version {ELR_SCHEMA_VERSION!r}",
              "$.schema_version")

    source = data.get("source")
    if not isinstance(source, Mapping):
        issue("SOURCE_TYPE", "source must be an object", "$.source")
        source = {}
    original_text = source.get("original_text")
    if not isinstance(original_text, str):
        issue("SOURCE_TEXT", "source.original_text must be a string",
              "$.source.original_text")
        original_text = None

    def validate_span(value: Any, path: str) -> None:
        if not isinstance(value, Mapping):
            issue("SOURCE_SPAN_TYPE", "source span must be an object", path)
            return
        start = value.get("start")
        end = value.get("end")
        if (
            isinstance(start, bool) or not isinstance(start, int)
            or isinstance(end, bool) or not isinstance(end, int)
        ):
            issue("SOURCE_SPAN_OFFSETS", "span offsets must be integers", path)
            return
        if start < 0 or end < start:
            issue("SOURCE_SPAN_RANGE", "span must satisfy 0 <= start <= end", path)
        elif original_text is not None and end > len(original_text):
            issue("SOURCE_SPAN_BOUNDS", "span exceeds the original source text", path)
        if value.get("coordinate_system") != SPAN_COORDINATE_SYSTEM:
            issue(
                "SOURCE_SPAN_COORDINATES",
                f"coordinate_system must be {SPAN_COORDINATE_SYSTEM!r}",
                path + ".coordinate_system",
            )

    sentences = data.get("sentences", [])
    paragraphs = data.get("paragraphs", [])
    if not isinstance(sentences, list):
        issue("SENTENCES_TYPE", "sentences must be an array", "$.sentences")
        sentences = []
    if not isinstance(paragraphs, list):
        issue("PARAGRAPHS_TYPE", "paragraphs must be an array", "$.paragraphs")
        paragraphs = []

    sentence_ids: list[str] = []
    for index, sentence in enumerate(sentences):
        path = f"$.sentences[{index}]"
        if not isinstance(sentence, Mapping):
            issue("SENTENCE_TYPE", "sentence must be an object", path)
            continue
        validate_span(sentence.get("source_span"), path + ".source_span")
        sentence_id = sentence.get("sentence_id")
        if not isinstance(sentence_id, str) or not sentence_id:
            issue("SENTENCE_ID", "sentence_id must be a non-empty string",
                  path + ".sentence_id")
        else:
            if sentence_id in sentence_ids:
                issue("DUPLICATE_SENTENCE_ID", f"duplicate sentence_id {sentence_id!r}",
                      path + ".sentence_id")
            sentence_ids.append(sentence_id)

    paragraph_ids: set[str] = set()
    membership: list[str] = []
    for index, paragraph in enumerate(paragraphs):
        path = f"$.paragraphs[{index}]"
        if not isinstance(paragraph, Mapping):
            issue("PARAGRAPH_TYPE", "paragraph must be an object", path)
            continue
        validate_span(paragraph.get("source_span"), path + ".source_span")
        paragraph_id = paragraph.get("paragraph_id")
        if not isinstance(paragraph_id, str) or not paragraph_id:
            issue("PARAGRAPH_ID", "paragraph_id must be a non-empty string",
                  path + ".paragraph_id")
        elif paragraph_id in paragraph_ids:
            issue("DUPLICATE_PARAGRAPH_ID", f"duplicate paragraph_id {paragraph_id!r}",
                  path + ".paragraph_id")
        else:
            paragraph_ids.add(paragraph_id)
        members = paragraph.get("sentence_ids")
        if not isinstance(members, list):
            issue("PARAGRAPH_SENTENCES", "sentence_ids must be an array",
                  path + ".sentence_ids")
            continue
        for member in members:
            if not isinstance(member, str):
                issue("PARAGRAPH_SENTENCE_ID", "sentence references must be strings",
                      path + ".sentence_ids")
            else:
                membership.append(member)
                if member not in sentence_ids:
                    issue("UNKNOWN_SENTENCE", f"unknown sentence reference {member!r}",
                          path + ".sentence_ids")
    if len(membership) != len(set(membership)):
        issue("DUPLICATE_PARAGRAPH_MEMBERSHIP",
              "a sentence may belong to exactly one paragraph", "$.paragraphs")
    if set(membership) != set(sentence_ids):
        issue("PARAGRAPH_COVERAGE",
              "paragraphs must reference every sentence exactly once",
              "$.paragraphs")

    blocks = data.get("document_blocks")
    if blocks is not None:
        if not isinstance(blocks, list):
            issue("DOCUMENT_BLOCKS_TYPE", "document_blocks must be an array",
                  "$.document_blocks")
        else:
            block_by_id: dict[str, Mapping[str, Any]] = {}
            paragraph_block_refs: list[str] = []
            for index, block in enumerate(blocks):
                path = f"$.document_blocks[{index}]"
                if not isinstance(block, Mapping):
                    issue("DOCUMENT_BLOCK_TYPE", "block must be an object", path)
                    continue
                validate_span(block.get("source_span"), path + ".source_span")
                block_id = block.get("block_id")
                if not isinstance(block_id, str) or not block_id:
                    issue("BLOCK_ID", "block_id must be a non-empty string",
                          path + ".block_id")
                    continue
                if block_id in block_by_id:
                    issue("DUPLICATE_BLOCK_ID", f"duplicate block_id {block_id!r}",
                          path + ".block_id")
                block_by_id[block_id] = block
                if block.get("block_type") == "PARAGRAPH":
                    paragraph_id = block.get("paragraph_id")
                    if not isinstance(paragraph_id, str):
                        issue("PARAGRAPH_BLOCK_REFERENCE",
                              "PARAGRAPH block requires paragraph_id",
                              path + ".paragraph_id")
                    else:
                        paragraph_block_refs.append(paragraph_id)
                        if paragraph_id not in paragraph_ids:
                            issue("UNKNOWN_PARAGRAPH",
                                  f"unknown paragraph reference {paragraph_id!r}",
                                  path + ".paragraph_id")
                elif "paragraph_id" in block:
                    issue("UNEXPECTED_PARAGRAPH_REFERENCE",
                          "only PARAGRAPH blocks may reference paragraph_id",
                          path + ".paragraph_id")
            if len(paragraph_block_refs) != len(set(paragraph_block_refs)):
                issue("DUPLICATE_PARAGRAPH_BLOCK",
                      "each paragraph must be referenced by exactly one PARAGRAPH block",
                      "$.document_blocks")
            if set(paragraph_block_refs) != paragraph_ids:
                issue("PARAGRAPH_BLOCK_COVERAGE",
                      "every paragraph must be referenced by exactly one PARAGRAPH block",
                      "$.document_blocks")

            sibling_orders: set[tuple[str | None, int]] = set()
            for index, block in enumerate(blocks):
                if not isinstance(block, Mapping):
                    continue
                path = f"$.document_blocks[{index}]"
                parent = block.get("parent_block_id")
                if parent is not None and not isinstance(parent, str):
                    issue("BLOCK_PARENT_TYPE", "parent_block_id must be a string or null",
                          path + ".parent_block_id")
                elif parent is not None and parent not in block_by_id:
                    issue("UNKNOWN_BLOCK_PARENT", f"unknown parent block {parent!r}",
                          path + ".parent_block_id")
                elif isinstance(parent, str) and parent in block_by_id:
                    parent_type = block_by_id[parent].get("block_type")
                    child_type = block.get("block_type")
                    allowed_children = {
                        "LIST": {"LIST_ITEM"},
                        "LIST_ITEM": {"PARAGRAPH", "LIST"},
                        "DIALOGUE": {"DIALOGUE_TURN"},
                        "DIALOGUE_TURN": {"PARAGRAPH"},
                    }
                    if (
                        parent_type in allowed_children
                        and child_type not in allowed_children[parent_type]
                    ):
                        issue(
                            "INVALID_BLOCK_CONTAINMENT",
                            f"{parent_type} cannot contain {child_type!r}",
                            path + ".parent_block_id",
                        )
                order = block.get("order")
                if isinstance(order, bool) or not isinstance(order, int) or order < 0:
                    issue("BLOCK_ORDER", "order must be a non-negative integer",
                          path + ".order")
                else:
                    key = (parent, order)
                    if key in sibling_orders:
                        issue("DUPLICATE_SIBLING_ORDER",
                              "sibling block order values must be unique", path + ".order")
                    sibling_orders.add(key)

            for block_id in block_by_id:
                seen: set[str] = set()
                current: str | None = block_id
                while current is not None and current in block_by_id:
                    if current in seen:
                        issue("BLOCK_CYCLE", "document block hierarchy must be acyclic",
                              "$.document_blocks")
                        break
                    seen.add(current)
                    parent = block_by_id[current].get("parent_block_id")
                    current = parent if isinstance(parent, str) else None

    return issues
