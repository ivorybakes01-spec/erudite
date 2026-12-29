"""Intent-aware output planning and guarded composition contracts for Eru.

This module decides what kind of response is requested and how broad it should
be. It does not generate prose by itself and never turns creative material into
factual knowledge. A future language-generation backend can implement the
CompositionBackend protocol and receive an explicit, inspectable OutputPlan.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class OutputIntent(str, Enum):
    DIRECT_ANSWER = "DIRECT_ANSWER"
    EXPLANATION = "EXPLANATION"
    OVERVIEW = "OVERVIEW"
    DETAILED_EXPLANATION = "DETAILED_EXPLANATION"
    COMPREHENSIVE = "COMPREHENSIVE"
    CREATIVE_WRITING = "CREATIVE_WRITING"
    PRACTICAL_WRITING = "PRACTICAL_WRITING"
    STRUCTURED_OUTPUT = "STRUCTURED_OUTPUT"
    CONVERSATIONAL = "CONVERSATIONAL"
    UNCLASSIFIED = "UNCLASSIFIED"


class ContentMode(str, Enum):
    FACTUAL = "FACTUAL"
    CREATIVE = "CREATIVE"
    MIXED = "MIXED"
    SOCIAL = "SOCIAL"


class OutputScope(str, Enum):
    MINIMUM = "MINIMUM"
    STANDARD = "STANDARD"
    DETAILED = "DETAILED"
    COMPREHENSIVE = "COMPREHENSIVE"


class OutputFormat(str, Enum):
    PROSE = "PROSE"
    LIST = "LIST"
    TABLE = "TABLE"
    STEPS = "STEPS"
    STORY = "STORY"
    POEM = "POEM"
    SONG = "SONG"
    LETTER = "LETTER"
    ESSAY = "ESSAY"
    REPORT = "REPORT"
    UNSPECIFIED = "UNSPECIFIED"


class SegmentOrigin(str, Enum):
    FACTUAL = "FACTUAL"
    INVENTED = "INVENTED"
    STRUCTURAL = "STRUCTURAL"


@dataclass(frozen=True)
class OutputRequest:
    text: str
    message_act: str = "QUESTION"
    explicit_intent: OutputIntent | None = None
    explicit_scope: OutputScope | None = None
    explicit_format: OutputFormat | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("text must be non-empty")
        if not isinstance(self.message_act, str) or not self.message_act.strip():
            raise ValueError("message_act must be non-empty")
        if self.explicit_intent is not None and not isinstance(self.explicit_intent, OutputIntent):
            raise TypeError("explicit_intent must be OutputIntent or None")
        if self.explicit_scope is not None and not isinstance(self.explicit_scope, OutputScope):
            raise TypeError("explicit_scope must be OutputScope or None")
        if self.explicit_format is not None and not isinstance(self.explicit_format, OutputFormat):
            raise TypeError("explicit_format must be OutputFormat or None")


@dataclass(frozen=True)
class OutputPlan:
    intent: OutputIntent
    content_mode: ContentMode
    scope: OutputScope
    format: OutputFormat
    rationale: tuple[str, ...]
    constraints: tuple[str, ...]
    composition_required: bool
    generation_backend_required: bool
    factual_knowledge_mutation_allowed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.intent, OutputIntent):
            raise TypeError("intent must be OutputIntent")
        if not isinstance(self.content_mode, ContentMode):
            raise TypeError("content_mode must be ContentMode")
        if not isinstance(self.scope, OutputScope):
            raise TypeError("scope must be OutputScope")
        if not isinstance(self.format, OutputFormat):
            raise TypeError("format must be OutputFormat")
        for name in ("rationale", "constraints"):
            values = getattr(self, name)
            if not isinstance(values, tuple) or any(
                not isinstance(item, str) or not item.strip() for item in values
            ):
                raise ValueError(f"{name} must be a tuple of non-empty strings")
        if not isinstance(self.composition_required, bool):
            raise TypeError("composition_required must be bool")
        if not isinstance(self.generation_backend_required, bool):
            raise TypeError("generation_backend_required must be bool")
        if self.factual_knowledge_mutation_allowed:
            raise ValueError("output composition cannot mutate factual knowledge")

    def explain(self) -> str:
        return "\n".join((
            "OUTPUT PLAN",
            f"Intent: {self.intent.value}",
            f"Content mode: {self.content_mode.value}",
            f"Scope: {self.scope.value}",
            f"Format: {self.format.value}",
            f"Composition required: {self.composition_required}",
            f"Generation backend required: {self.generation_backend_required}",
            "Factual knowledge mutation allowed: False",
            *[f"Rationale: {item}" for item in self.rationale],
            *[f"Constraint: {item}" for item in self.constraints],
        ))


class OutputIntentRecognizer:
    """Conservative keyword/act recognizer; ambiguous requests stay unclassified."""

    CREATIVE_MARKERS = (
        "write a story", "write me a story", "tell me a story", "tell a story", "make up a story", "fiction",
        "write a poem", "make up a poem", "write a song", "make up a song",
        "lyrics", "compose a song", "compose lyrics", "create a story",
        "invent a story", "poem about", "short story", "novel scene", "dialogue between",
        "invent a character", "worldbuild",
    )
    PRACTICAL_MARKERS = (
        "write an email", "write a letter", "draft an email", "draft a letter",
        "write an essay", "write a report", "write instructions",
        "write a description", "write a resume", "write a memo",
    )
    COMPREHENSIVE_MARKERS = (
        "everything about", "every detail", "comprehensive", "in exhaustive detail",
        "as thoroughly as possible", "full deep dive",
    )
    DETAILED_MARKERS = (
        "in detail", "detailed explanation", "explain thoroughly",
        "go into detail", "more detail", "elaborate",
    )
    OVERVIEW_MARKERS = ("tell me about", "overview of", "give me an overview")
    EXPLANATION_MARKERS = ("explain", "why does", "why is", "how does", "how do")
    STRUCTURED_MARKERS = ("make a table", "put this in a table", "bullet list", "list the",
                          "step by step", "steps to", "compare these")

    def recognize(self, request: OutputRequest) -> OutputIntent:
        if request.explicit_intent is not None:
            return request.explicit_intent
        text = request.text.casefold().strip()
        if request.message_act.upper() in {"GREETING", "THANKS", "GOODBYE", "ACKNOWLEDGMENT"}:
            return OutputIntent.CONVERSATIONAL
        if any(marker in text for marker in self.CREATIVE_MARKERS):
            return OutputIntent.CREATIVE_WRITING
        if any(marker in text for marker in self.PRACTICAL_MARKERS):
            return OutputIntent.PRACTICAL_WRITING
        if any(marker in text for marker in self.COMPREHENSIVE_MARKERS):
            return OutputIntent.COMPREHENSIVE
        if any(marker in text for marker in self.DETAILED_MARKERS):
            return OutputIntent.DETAILED_EXPLANATION
        if any(marker in text for marker in self.STRUCTURED_MARKERS):
            return OutputIntent.STRUCTURED_OUTPUT
        if any(marker in text for marker in self.OVERVIEW_MARKERS):
            return OutputIntent.OVERVIEW
        if any(marker in text for marker in self.EXPLANATION_MARKERS):
            return OutputIntent.EXPLANATION
        if request.message_act.upper() == "QUESTION":
            return OutputIntent.DIRECT_ANSWER
        if request.message_act.upper() == "REQUEST":
            if text.startswith(("write ", "write me ", "draft ", "compose ")):
                return OutputIntent.PRACTICAL_WRITING
            return OutputIntent.UNCLASSIFIED
        return OutputIntent.UNCLASSIFIED


class OutputScopeController:
    """Choose the smallest scope that satisfies explicit wording."""

    def select(self, request: OutputRequest, intent: OutputIntent) -> OutputScope:
        if request.explicit_scope is not None:
            return request.explicit_scope
        text = request.text.casefold()
        if intent is OutputIntent.COMPREHENSIVE:
            return OutputScope.COMPREHENSIVE
        if intent is OutputIntent.DETAILED_EXPLANATION:
            return OutputScope.DETAILED
        if intent is OutputIntent.DIRECT_ANSWER:
            return OutputScope.MINIMUM
        if intent is OutputIntent.CONVERSATIONAL:
            return OutputScope.MINIMUM
        if intent in {OutputIntent.CREATIVE_WRITING, OutputIntent.PRACTICAL_WRITING}:
            return OutputScope.STANDARD
        if any(term in text for term in ("briefly", "short answer", "in one sentence")):
            return OutputScope.MINIMUM
        if any(term in text for term in ("in detail", "thoroughly", "elaborate")):
            return OutputScope.DETAILED
        return OutputScope.STANDARD


class OutputPlanner:
    """Produce a plan without composing or asserting any content."""

    def __init__(
        self,
        recognizer: OutputIntentRecognizer | None = None,
        scope_controller: OutputScopeController | None = None,
    ) -> None:
        self.recognizer = recognizer or OutputIntentRecognizer()
        self.scope_controller = scope_controller or OutputScopeController()

    def plan(self, request: OutputRequest) -> OutputPlan:
        if not isinstance(request, OutputRequest):
            raise TypeError("request must be an OutputRequest")
        intent = self.recognizer.recognize(request)
        scope = self.scope_controller.select(request, intent)
        fmt = request.explicit_format or self._format_for(request.text, intent)
        mode = (
            ContentMode.MIXED if "fiction" in request.text.casefold()
            and any(word in request.text.casefold() for word in ("scientific", "historical", "accurate"))
            else ContentMode.CREATIVE if intent is OutputIntent.CREATIVE_WRITING
            else ContentMode.FACTUAL if intent not in {
                OutputIntent.CONVERSATIONAL, OutputIntent.UNCLASSIFIED
            }
            else ContentMode.SOCIAL if intent is OutputIntent.CONVERSATIONAL
            else ContentMode.FACTUAL
        )
        composition_required = intent in {
            OutputIntent.CREATIVE_WRITING, OutputIntent.PRACTICAL_WRITING
        }
        rationale = [f"Recognized request as {intent.value}."]
        rationale.append(f"Selected {scope.value} scope from explicit wording and intent.")
        constraints = [
            "Do not add unrelated material merely because it is connected.",
            "Preserve material uncertainty and evidence limitations.",
            "Presentation choices must not change factual truth status.",
            "Creative inventions must remain separate from factual knowledge.",
            "Do not mutate the factual knowledge base while composing a response.",
        ]
        if mode is ContentMode.CREATIVE:
            constraints.append("Invented content is permitted because creative writing was explicitly requested.")
        if mode is ContentMode.MIXED:
            constraints.append("Clearly distinguish real-world facts from invented story elements.")
        if composition_required:
            constraints.append("A language-generation backend is required to produce the requested artifact.")
        return OutputPlan(
            intent=intent,
            content_mode=mode,
            scope=scope,
            format=fmt,
            rationale=tuple(rationale),
            constraints=tuple(constraints),
            composition_required=composition_required,
            generation_backend_required=composition_required,
        )

    @staticmethod
    def _format_for(text: str, intent: OutputIntent) -> OutputFormat:
        lowered = text.casefold()
        if "song" in lowered or "lyrics" in lowered:
            return OutputFormat.SONG
        if "poem" in lowered:
            return OutputFormat.POEM
        if "story" in lowered or "fiction" in lowered:
            return OutputFormat.STORY
        if "table" in lowered:
            return OutputFormat.TABLE
        if "bullet list" in lowered or "list the" in lowered:
            return OutputFormat.LIST
        if "step by step" in lowered or "steps to" in lowered:
            return OutputFormat.STEPS
        if "email" in lowered or "letter" in lowered:
            return OutputFormat.LETTER
        if "essay" in lowered:
            return OutputFormat.ESSAY
        if "report" in lowered:
            return OutputFormat.REPORT
        if intent is OutputIntent.STRUCTURED_OUTPUT:
            return OutputFormat.LIST
        return OutputFormat.PROSE


@dataclass(frozen=True)
class DraftSegment:
    text: str
    origin: SegmentOrigin
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("segment text must be non-empty")
        if not isinstance(self.origin, SegmentOrigin):
            raise TypeError("origin must be SegmentOrigin")
        if not isinstance(self.evidence_refs, tuple) or any(
            not isinstance(ref, str) or not ref.strip() for ref in self.evidence_refs
        ):
            raise ValueError("evidence_refs must be a tuple of non-empty strings")


@dataclass(frozen=True)
class CompositionDraft:
    segments: tuple[DraftSegment, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.segments, tuple) or any(
            not isinstance(segment, DraftSegment) for segment in self.segments
        ):
            raise TypeError("segments must be a tuple of DraftSegment values")

    def validate_for(self, plan: OutputPlan) -> tuple[str, ...]:
        if not isinstance(plan, OutputPlan):
            raise TypeError("plan must be an OutputPlan")
        issues: list[str] = []
        if not self.segments:
            issues.append("composition draft has no segments")
        for index, segment in enumerate(self.segments):
            if segment.origin is SegmentOrigin.INVENTED and plan.content_mode is ContentMode.FACTUAL:
                issues.append(f"segment {index} is invented but the plan is factual")
            if segment.origin is SegmentOrigin.FACTUAL and not segment.evidence_refs:
                issues.append(f"segment {index} is factual but has no evidence references")
        return tuple(issues)


class CompositionBackend(Protocol):
    """A future generator must return typed segments with explicit origins."""

    def compose(self, request: OutputRequest, plan: OutputPlan) -> CompositionDraft:
        ...


class CompositionBackendUnavailable(RuntimeError):
    """Raised when composition is requested without a configured generator."""


class OutputComposer:
    """Guarded backend adapter; intentionally has no fake built-in language model."""

    def __init__(self, backend: CompositionBackend | None = None) -> None:
        self.backend = backend

    def compose(self, request: OutputRequest, plan: OutputPlan) -> CompositionDraft:
        if not isinstance(request, OutputRequest) or not isinstance(plan, OutputPlan):
            raise TypeError("request and plan must use their declared types")
        if self.backend is None:
            raise CompositionBackendUnavailable(
                "No language-generation backend is configured; the output plan is available, "
                "but a story, song, or other free-form artifact cannot yet be generated by this runtime."
            )
        draft = self.backend.compose(request, plan)
        if not isinstance(draft, CompositionDraft):
            raise TypeError("composition backend must return CompositionDraft")
        issues = draft.validate_for(plan)
        if issues:
            raise ValueError("composition draft failed validation: " + "; ".join(issues))
        return draft


__all__ = [
    "OutputIntent", "ContentMode", "OutputScope", "OutputFormat",
    "SegmentOrigin", "OutputRequest", "OutputPlan", "OutputIntentRecognizer",
    "OutputScopeController", "OutputPlanner", "DraftSegment", "CompositionDraft",
    "CompositionBackend", "CompositionBackendUnavailable", "OutputComposer",
]
