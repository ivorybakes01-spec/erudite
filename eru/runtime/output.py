"""Minimal, modular output-generation foundation for Eru.

The module is intentionally small and explicit: a response is a structured
object, rules describe how text and structure may change, and a transformation
pipeline applies those rules in a controlled order. The design keeps semantic
references separate from realization and records the audit trail so future
rendering or reasoning layers can inspect what changed.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterable, Mapping


class OutputError(ValueError):
    """Raised when a transformation cannot be applied safely."""


class ScopePolicy(str, Enum):
    TEXT_ONLY = "TEXT_ONLY"
    TEXT_AND_QUOTES = "TEXT_AND_QUOTES"
    ALL_TEXT = "ALL_TEXT"


@dataclass(frozen=True)
class RuleScope:
    text: bool = True
    quoted_text: bool = False
    code: bool = False
    metadata: bool = False
    semantic_reference: bool = False
    identifiers: bool = False
    audit_records: bool = False

    def is_eligible(self, *, target: str) -> bool:
        if target in {"text", "body", "content"}:
            return self.text
        if target in {"quoted_text", "quote"}:
            return self.quoted_text
        if target in {"code", "source_code"}:
            return self.code
        if target in {"metadata", "meta"}:
            return self.metadata
        if target in {"semantic_reference", "reference"}:
            return self.semantic_reference
        if target in {"identifier", "id"}:
            return self.identifiers
        if target in {"audit", "audit_record"}:
            return self.audit_records
        return False


@dataclass
class TransformationAudit:
    transformation_id: str
    transformation_version: str
    input_version: int
    output_version: int
    changed_blocks: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()
    validation: list[str] | None = None
    errors: tuple[str, ...] = ()
    status: str = "applied"


@dataclass
class ResponseBlock:
    block_id: str
    kind: str = "text"
    text: str = ""
    semantic_reference: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    status: str = "UNKNOWN"
    confidence: float = 0.0
    uncertain: bool = False
    evidence: tuple[str, ...] = ()
    contradictions: tuple[str, ...] = ()

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not self.block_id:
            issues.append("block_id must not be empty")
        if not self.kind:
            issues.append(f"block {self.block_id!r} has empty kind")
        if self.semantic_reference is not None and not isinstance(self.semantic_reference, str):
            issues.append(f"block {self.block_id!r} has a non-string semantic_reference")
        if not self.status:
            issues.append(f"block {self.block_id!r} has empty status")
        if not 0.0 <= self.confidence <= 1.0:
            issues.append(f"block {self.block_id!r} has invalid confidence: {self.confidence!r}")
        return issues

    def to_dict(self) -> dict[str, Any]:
        return {
            "block_id": self.block_id,
            "kind": self.kind,
            "text": self.text,
            "semantic_reference": self.semantic_reference,
            "metadata": deepcopy(self.metadata),
            "status": self.status,
            "confidence": self.confidence,
            "uncertain": self.uncertain,
            "evidence": list(self.evidence),
            "contradictions": list(self.contradictions),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResponseBlock":
        return cls(
            block_id=str(payload.get("block_id", "")),
            kind=str(payload.get("kind", "text")),
            text=str(payload.get("text", "")),
            semantic_reference=payload.get("semantic_reference"),
            metadata=deepcopy(dict(payload.get("metadata", {}))),
            status=str(payload.get("status", "UNKNOWN")),
            confidence=float(payload.get("confidence", 0.0)),
            uncertain=bool(payload.get("uncertain", False)),
            evidence=tuple(str(item) for item in payload.get("evidence", ())),
            contradictions=tuple(str(item) for item in payload.get("contradictions", ())),
        )

    def render_with_status(self) -> str:
        text = self.text.strip()
        if not text:
            return text
        status = self.status.upper()
        payload = [text]
        show_status = (
            self.uncertain
            or self.status not in {"", "UNKNOWN"}
            or bool(self.evidence)
            or bool(self.contradictions)
            or self.confidence > 0.0
        )
        if show_status:
            payload.append(f"[status={status}; confidence={self.confidence:.2f}]")
        return " ".join(payload)


@dataclass
class ResponseDocument:
    blocks: list[ResponseBlock] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    version: int = 1

    def add_block(self, block: ResponseBlock) -> None:
        if any(existing.block_id == block.block_id for existing in self.blocks):
            raise ValueError(f"duplicate block_id: {block.block_id}")
        self.blocks.append(block)

    def replace_block(self, block_id: str, block: ResponseBlock) -> None:
        for index, existing in enumerate(self.blocks):
            if existing.block_id == block_id:
                self.blocks[index] = block
                return
        raise KeyError(f"unknown block_id: {block_id}")

    def remove_block(self, block_id: str) -> ResponseBlock:
        for index, block in enumerate(self.blocks):
            if block.block_id == block_id:
                del self.blocks[index]
                return block
        raise KeyError(f"unknown block_id: {block_id}")

    def reorder_block(self, block_id: str, new_index: int) -> None:
        current = next((idx for idx, block in enumerate(self.blocks) if block.block_id == block_id), None)
        if current is None:
            raise KeyError(f"unknown block_id: {block_id}")
        block = self.blocks.pop(current)
        self.blocks.insert(max(0, min(new_index, len(self.blocks))), block)

    def set_text(self, block_id: str, text: str) -> None:
        for block in self.blocks:
            if block.block_id == block_id:
                block.text = text
                return
        raise KeyError(f"unknown block_id: {block_id}")

    def attach_reference(self, block_id: str, semantic_reference: str | None) -> None:
        for block in self.blocks:
            if block.block_id == block_id:
                block.semantic_reference = semantic_reference
                return
        raise KeyError(f"unknown block_id: {block_id}")

    def validate(self) -> list[str]:
        issues: list[str] = []
        seen: set[str] = set()
        for block in self.blocks:
            block_issues = block.validate()
            if block_issues:
                issues.extend(block_issues)
            if block.block_id in seen:
                issues.append(f"duplicate block_id: {block.block_id}")
            seen.add(block.block_id)
        for block in self.blocks:
            ref = block.semantic_reference
            if ref is None:
                continue
            if ref in seen:
                continue
            if ref.startswith(("fact:", "proposition:", "concept:", "event:")):
                continue
            issues.append(f"block {block.block_id!r} references missing semantic target {ref!r}")
        return issues

    def render(self) -> str:
        return " ".join(block.render_with_status() for block in self.blocks if block.text)

    def snapshot(self) -> "ResponseDocument":
        return ResponseDocument.from_dict(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "blocks": [block.to_dict() for block in self.blocks],
            "metadata": deepcopy(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResponseDocument":
        blocks = [ResponseBlock.from_dict(block) for block in payload.get("blocks", [])]
        document = cls(blocks=blocks, metadata=deepcopy(dict(payload.get("metadata", {}))))
        document.version = int(payload.get("version", document.version))
        return document


class ResponseRenderer:
    """Deterministic, non-semantic realization of a response model."""

    def render(self, document: ResponseDocument) -> str:
        if not isinstance(document, ResponseDocument):
            raise TypeError("document must be a ResponseDocument")
        return document.render()


@dataclass
class OutputRule:
    identifier: str
    description: str
    kind: str = "text"
    active: bool = True
    priority: int = 0
    order: int = 0
    scope_policy: str | ScopePolicy = ScopePolicy.TEXT_ONLY
    persist_scope: str = "response"
    parameters: dict[str, Any] = field(default_factory=dict)
    handler: Callable[[str, dict[str, Any]], str] | None = None
    valid: bool = True
    validated: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not self.identifier:
            issues.append("rule identifier must not be empty")
        if self.kind not in {"text", "structural", "formatting", "semantic", "constraint"}:
            issues.append(f"unsupported rule kind: {self.kind!r}")
        if self.handler is None and self.kind == "text" and "target" not in self.parameters:
            issues.append("text rules require a target parameter")
        return issues

    def is_active(self) -> bool:
        return self.active and self.valid


class RuleManager:
    def __init__(self, rules: Iterable[OutputRule] | None = None) -> None:
        self._rules: dict[str, OutputRule] = {}
        for rule in rules or ():
            self.register(rule)

    def register(self, rule: OutputRule) -> OutputRule:
        if rule.identifier in self._rules:
            raise ValueError(f"duplicate rule identifier: {rule.identifier}")
        self._rules[rule.identifier] = rule
        return rule

    def get(self, identifier: str) -> OutputRule:
        return self._rules[identifier]

    def remove(self, identifier: str) -> OutputRule:
        rule = self._rules.pop(identifier)
        return rule

    def activate(self, identifier: str) -> OutputRule:
        rule = self._rules[identifier]
        self._rules[identifier] = OutputRule(**{**rule.__dict__, "active": True})
        return self._rules[identifier]

    def deactivate(self, identifier: str) -> OutputRule:
        rule = self._rules[identifier]
        self._rules[identifier] = OutputRule(**{**rule.__dict__, "active": False})
        return self._rules[identifier]

    def iter_active(self, rule_ids: Iterable[str] | None = None) -> list[OutputRule]:
        ordered = sorted(
            self._rules.values(),
            key=lambda rule: (rule.priority, rule.order, rule.identifier),
        )
        if rule_ids is None:
            return [rule for rule in ordered if rule.active and rule.valid]
        selected = {rule_id for rule_id in rule_ids}
        return [rule for rule in ordered if rule.identifier in selected and rule.active and rule.valid]

    def to_dict(self) -> dict[str, Any]:
        return {identifier: {
            "identifier": rule.identifier,
            "description": rule.description,
            "kind": rule.kind,
            "active": rule.active,
            "priority": rule.priority,
            "order": rule.order,
            "scope_policy": rule.scope_policy.value if isinstance(rule.scope_policy, ScopePolicy) else str(rule.scope_policy),
            "persist_scope": rule.persist_scope,
            "parameters": deepcopy(rule.parameters),
            "valid": rule.valid,
            "validated": rule.validated,
            "metadata": deepcopy(rule.metadata),
        } for identifier, rule in self._rules.items()}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RuleManager":
        rules = []
        for value in payload.values():
            policy = value.get("scope_policy", ScopePolicy.TEXT_ONLY.value)
            if isinstance(policy, ScopePolicy):
                scope = policy
            else:
                scope = ScopePolicy(policy)
            rules.append(
                OutputRule(
                    identifier=str(value.get("identifier", "")),
                    description=str(value.get("description", "")),
                    kind=str(value.get("kind", "text")),
                    active=bool(value.get("active", True)),
                    priority=int(value.get("priority", 0)),
                    order=int(value.get("order", 0)),
                    scope_policy=scope,
                    persist_scope=str(value.get("persist_scope", "response")),
                    parameters=deepcopy(dict(value.get("parameters", {}))),
                    valid=bool(value.get("valid", True)),
                    validated=bool(value.get("validated", False)),
                    metadata=deepcopy(dict(value.get("metadata", {}))),
                )
            )
        return cls(rules)


@dataclass
class PipelineResult:
    original: ResponseDocument
    current: ResponseDocument
    records: list[TransformationAudit]

    def validate(self) -> list[str]:
        return self.current.validate()


class OutputTransformation:
    """Base transformation class for reusable output operations."""

    version: str = "1.0"
    description: str = ""

    def can_apply(self, document: ResponseDocument, rule: OutputRule) -> bool:
        return bool(rule.active and rule.valid and document is not None)

    def apply(self, document: ResponseDocument, rule: OutputRule) -> TransformationAudit:
        raise NotImplementedError


class TextRuleTransformation(OutputTransformation):
    """Generic text transformation that operates on block text only."""

    version = "1.0"
    description = "apply a text rule to block text segments"

    def can_apply(self, document: ResponseDocument, rule: OutputRule) -> bool:
        if not super().can_apply(document, rule):
            return False
        return rule.kind == "text"

    def apply(self, document: ResponseDocument, rule: OutputRule) -> TransformationAudit:
        if not self.can_apply(document, rule):
            raise OutputError(f"rule {rule.identifier!r} cannot apply to this document")
        input_version = document.version
        changed_blocks: list[str] = []
        for block in document.blocks:
            if not isinstance(block.text, str) or not block.text:
                continue
            original_text = block.text
            if rule.handler is not None:
                result_text = rule.handler(original_text, rule.parameters)
            else:
                target = str(rule.parameters.get("target", "a"))
                insert = str(rule.parameters.get("insert", "1"))
                result_text = self._insert_before_char(original_text, target, insert)
            if result_text != original_text:
                block.text = result_text
                changed_blocks.append(block.block_id)
        document.version += 1
        return TransformationAudit(
            transformation_id=self.__class__.__name__,
            transformation_version=self.version,
            input_version=input_version,
            output_version=document.version,
            changed_blocks=tuple(changed_blocks),
            rules=(rule.identifier,),
            validation=document.validate(),
            status="applied" if changed_blocks else "skipped",
        )

    @staticmethod
    def _insert_before_char(text: str, target: str, insert: str) -> str:
        if target != "a":
            return text
        result: list[str] = []
        for char in text:
            if char == target:
                result.append(insert)
            result.append(char)
        return "".join(result)


class StructuralTransformation(OutputTransformation):
    """Simple structural transformation for adding, reordering, or removing blocks."""

    version = "1.0"
    description = "modify block ordering or structure"

    def can_apply(self, document: ResponseDocument, rule: OutputRule) -> bool:
        if not super().can_apply(document, rule):
            return False
        return rule.kind == "structural"

    def apply(self, document: ResponseDocument, rule: OutputRule) -> TransformationAudit:
        if not self.can_apply(document, rule):
            raise OutputError(f"rule {rule.identifier!r} cannot apply to this document")
        if "block_id" not in rule.parameters:
            raise OutputError(f"rule {rule.identifier!r} requires a block_id parameter")
        block_id = str(rule.parameters["block_id"])
        operation = str(rule.parameters.get("operation", "reorder"))
        input_version = document.version
        changed_blocks: list[str] = []
        if operation == "reorder":
            target_index = int(rule.parameters.get("index", 0))
            document.reorder_block(block_id, target_index)
            changed_blocks.append(block_id)
        elif operation == "remove":
            document.remove_block(block_id)
            changed_blocks.append(block_id)
        elif operation == "append":
            block = ResponseBlock(
                block_id=str(rule.parameters.get("new_block_id", f"{block_id}_copy")),
                kind=str(rule.parameters.get("kind", "text")),
                text=str(rule.parameters.get("text", "")),
                semantic_reference=rule.parameters.get("semantic_reference"),
                metadata=deepcopy(rule.parameters.get("metadata", {})),
            )
            document.add_block(block)
            changed_blocks.append(block.block_id)
        else:
            raise OutputError(f"unsupported structural operation: {operation!r}")
        document.version += 1
        return TransformationAudit(
            transformation_id=self.__class__.__name__,
            transformation_version=self.version,
            input_version=input_version,
            output_version=document.version,
            changed_blocks=tuple(changed_blocks),
            rules=(rule.identifier,),
            validation=document.validate(),
            status="applied",
        )


class OutputPipeline:
    """Apply one or more rules in priority order and return an auditable result."""

    def __init__(self, rules: RuleManager | Iterable[OutputRule] | None = None) -> None:
        if isinstance(rules, RuleManager):
            self.rule_manager = rules
        else:
            self.rule_manager = RuleManager(rules)

    def apply(self, document: ResponseDocument, rule_ids: Iterable[str] | None = None) -> PipelineResult:
        working = document.snapshot()
        original = document.snapshot()
        records: list[TransformationAudit] = []
        for rule in self.rule_manager.iter_active(rule_ids):
            if rule.kind == "text":
                transformation = TextRuleTransformation()
            elif rule.kind == "structural":
                transformation = StructuralTransformation()
            else:
                continue
            try:
                audit = transformation.apply(working, rule)
            except OutputError as exc:
                records.append(
                    TransformationAudit(
                        transformation_id=rule.identifier,
                        transformation_version="rejected",
                        input_version=working.version,
                        output_version=working.version,
                        changed_blocks=(),
                        rules=(rule.identifier,),
                        validation=working.validate(),
                        errors=(str(exc),),
                        status="rejected",
                    )
                )
                continue
            records.append(audit)
            if audit.validation:
                working = original.snapshot()
                break
        return PipelineResult(original=original, current=working, records=records)

    def register(self, rule: OutputRule) -> OutputRule:
        return self.rule_manager.register(rule)


ResponseModel = ResponseDocument
OutputModel = ResponseDocument
ResponseBuilder = ResponseDocument
ResponseRule = OutputRule
Transformation = OutputTransformation

__all__ = [
    "OutputError",
    "ScopePolicy",
    "RuleScope",
    "TransformationAudit",
    "ResponseBlock",
    "ResponseDocument",
    "ResponseModel",
    "OutputModel",
    "ResponseBuilder",
    "ResponseRenderer",
    "OutputRule",
    "ResponseRule",
    "RuleManager",
    "OutputTransformation",
    "Transformation",
    "TextRuleTransformation",
    "StructuralTransformation",
    "OutputPipeline",
    "PipelineResult",
]
