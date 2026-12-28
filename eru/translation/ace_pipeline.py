"""End-to-end English text -> ELR -> CBit-draft pipeline.

ACE/ERG performs linguistic analysis. This module coordinates segmentation,
analysis, ELR adaptation, validation, and CBit formatting; it never performs
reasoning, creates evidence, or changes knowledge status.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping

from .ace_erg_adapter import (
    ADAPTER_ID,
    DEFAULT_ANALYZER_ID,
    AnalyzerAlternative,
    adapt_mrs_alternatives,
)
from .elr import (
    ELR_SCHEMA_VERSION,
    ELRDocument,
    SourceSpan,
    ValidationIssue,
    validate_document,
)
from .elr_to_cbit import DocumentFormatting, format_document


@dataclass(frozen=True)
class TextSegment:
    """A trimmed source segment with absolute Unicode-code-point offsets."""

    start: int
    end: int

    def extract(self, text: str) -> str:
        return text[self.start:self.end]

    def to_span(self) -> SourceSpan:
        return SourceSpan(self.start, self.end)


@dataclass(frozen=True)
class ParagraphSegmentation:
    paragraph: TextSegment
    sentences: tuple[TextSegment, ...]


@dataclass(frozen=True)
class TranslationReport:
    """Loss-preserving ELR plus the independent CBit-formatting report."""

    elr: ELRDocument
    formatting: DocumentFormatting | None
    validation_issues: tuple[ValidationIssue, ...]

    @property
    def valid(self) -> bool:
        return not self.validation_issues

    def to_dict(self) -> dict[str, Any]:
        return {
            "elr": self.elr.to_dict(),
            "formatting": _jsonable(self.formatting),
            "validation_issues": _jsonable(self.validation_issues),
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


# These are common sentence-internal abbreviations, not a complete language
# model. The segmenter deliberately avoids guessing at ambiguous punctuation.
_ABBREVIATIONS = {
    "mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.", "st.",
    "vs.", "etc.", "e.g.", "i.e.", "fig.", "no.", "inc.", "ltd.",
}
_CLOSING_PUNCTUATION = "\"'”’)]}"
_SENTENCE_END = re.compile(r"(?P<marks>[.!?]+)(?P<closing>[\"'”’)\]]*)(?=\s+|$)")


def _trim_span(text: str, start: int, end: int) -> TextSegment | None:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return TextSegment(start, end) if start < end else None


def _is_abbreviation_boundary(paragraph_text: str, punctuation_start: int) -> bool:
    prefix = paragraph_text[:punctuation_start + 1].rstrip()
    token_match = re.search(r"([A-Za-z](?:[A-Za-z.]*)\.)$", prefix)
    if not token_match:
        return False
    token = token_match.group(1).lower()
    if token in _ABBREVIATIONS:
        return True
    # Initialisms such as U.S. and single-letter initials are not reliable
    # sentence boundaries without additional context.
    return bool(re.fullmatch(r"(?:[a-z]\.){2,}|[a-z]\.", token))


def _split_sentence_spans(text: str, paragraph: TextSegment) -> tuple[TextSegment, ...]:
    paragraph_text = text[paragraph.start:paragraph.end]
    spans: list[TextSegment] = []
    cursor = 0

    for match in _SENTENCE_END.finditer(paragraph_text):
        marks = match.group("marks")
        punctuation_start = match.start("marks")
        if marks == ".":
            previous = paragraph_text[punctuation_start - 1] if punctuation_start else ""
            following = paragraph_text[match.end():match.end() + 1]
            if previous.isdigit() and following.isdigit():
                continue
            if _is_abbreviation_boundary(paragraph_text, punctuation_start):
                continue

        end = match.end()
        segment = _trim_span(text, paragraph.start + cursor, paragraph.start + end)
        if segment is not None:
            spans.append(segment)
        cursor = end
        while cursor < len(paragraph_text) and paragraph_text[cursor].isspace():
            cursor += 1

    tail = _trim_span(text, paragraph.start + cursor, paragraph.end)
    if tail is not None:
        spans.append(tail)

    if not spans:
        return (paragraph,)
    return tuple(spans)


def segment_document(text: str) -> tuple[ParagraphSegmentation, ...]:
    """Split plain text into paragraphs and conservative sentence spans.

    Blank lines define paragraph boundaries. Terminal punctuation defines
    sentence boundaries; source text and all offsets remain unchanged.
    """
    if not isinstance(text, str):
        raise TypeError("document text must be a string")
    if not text.strip():
        return ()

    paragraph_spans: list[TextSegment] = []
    cursor = 0
    for separator in re.finditer(r"(?:\r?\n[ \t]*){2,}", text):
        paragraph = _trim_span(text, cursor, separator.start())
        if paragraph is not None:
            paragraph_spans.append(paragraph)
        cursor = separator.end()
    final_paragraph = _trim_span(text, cursor, len(text))
    if final_paragraph is not None:
        paragraph_spans.append(final_paragraph)

    return tuple(
        ParagraphSegmentation(
            paragraph=paragraph,
            sentences=_split_sentence_spans(text, paragraph),
        )
        for paragraph in paragraph_spans
    )


def _default_parser_factory(grammar: str, executable: str | None) -> Any:
    try:
        from delphin import ace
    except ImportError as error:
        raise RuntimeError(
            "PyDelphin is required. Install it in the active environment before "
            "running the ACE/ERG text pipeline."
        ) from error
    options: dict[str, Any] = {}
    if executable:
        options["executable"] = executable
    return ace.ACEParser(grammar, **options)


@contextmanager
def _parser_session(
    factory: Callable[[str, str | None], Any],
    grammar: str,
    executable: str | None,
) -> Iterator[Any]:
    parser = factory(grammar, executable)
    enter = getattr(parser, "__enter__", None)
    if callable(enter):
        with parser as active:
            yield active
        return
    try:
        yield parser
    finally:
        close = getattr(parser, "close", None)
        if callable(close):
            close()


def _response_results(response: Any) -> list[Any]:
    results_method = getattr(response, "results", None)
    if callable(results_method):
        return list(results_method())
    if isinstance(response, Mapping):
        results = response.get("results", [])
        return list(results) if isinstance(results, (list, tuple)) else []
    results = getattr(response, "results", None)
    return list(results) if isinstance(results, (list, tuple)) else []


def _result_mrs(result: Any) -> Any:
    mrs_method = getattr(result, "mrs", None)
    if callable(mrs_method):
        mrs = mrs_method()
        if mrs is None:
            raise ValueError("ACE result did not contain a readable MRS.")
        return mrs

    raw_mrs = result.get("mrs") if isinstance(result, Mapping) else None
    if raw_mrs is None:
        raise ValueError("ACE result did not contain an MRS.")
    if not isinstance(raw_mrs, str):
        return raw_mrs

    try:
        from delphin.codecs import simplemrs
    except ImportError as error:
        raise RuntimeError(
            "PyDelphin's SimpleMRS codec is required to decode ACE results."
        ) from error
    return simplemrs.decode(raw_mrs)


def _result_score(result: Any) -> float | None:
    raw_score = result.get("score") if isinstance(result, Mapping) or hasattr(result, "get") else None
    if isinstance(raw_score, bool) or raw_score is None:
        return None
    try:
        return float(raw_score)
    except (TypeError, ValueError):
        return None


def _attempt_record(
    *,
    analyzer_id: str,
    language: str,
    grammar: str,
    outcome: str,
    message: str,
) -> dict[str, Any]:
    diagnostic = {
        "code": "ACE_ANALYZER_ATTEMPT",
        "message": message,
        "severity": "REVIEW_NEEDED",
        "dimension": "ANALYZER",
        "source_spans": [],
    }
    return {
        "analyzer_id": analyzer_id,
        "adapter_id": ADAPTER_ID,
        "language": language,
        "version": None,
        "configuration_reference": grammar,
        "attempt_order": 1,
        "outcome": outcome,
        "diagnostics": [diagnostic],
        "raw_analysis_reference": None,
        "input_context": {
            "scope": "SENTENCE_ONLY",
            "available_sentence_ids": [],
        },
    }


def _adapt_sentence(
    *,
    sentence_id: str,
    source_text: str,
    sentence_span: TextSegment,
    alternatives: list[AnalyzerAlternative],
    language: str,
    grammar: str,
    analyzer_id: str,
    diagnostics: list[dict[str, Any]] | None = None,
    analyzer_outcome: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sentence, metadata = adapt_mrs_alternatives(
        sentence_id=sentence_id,
        source_text=source_text,
        sentence_span=sentence_span.to_span(),
        alternatives=alternatives,
        language=language,
        analyzer_id=analyzer_id,
        configuration_reference=grammar,
    )
    if diagnostics:
        sentence["diagnostics"].extend(diagnostics)
        sentence["analysis_status"] = "PARTIAL" if alternatives else "FAILED"
    if analyzer_outcome is not None:
        failure_code = diagnostics[0].get("code") if diagnostics else None
        message = (
            "ACE returned no parse results for this sentence."
            if failure_code == "ACE_NO_USABLE_PARSE"
            else "The ACE analyzer could not complete this sentence."
        )
        metadata.append(_attempt_record(
            analyzer_id=analyzer_id,
            language=language,
            grammar=grammar,
            outcome=analyzer_outcome,
            message=message,
        ))
    return sentence, metadata


def _failure_diagnostic(code: str, message: str) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "severity": "REVIEW_NEEDED",
        "dimension": "ANALYZER",
        "source_spans": [],
    }


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {field.name: _jsonable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return str(value)


def translate_text(
    text: str,
    *,
    grammar: str | Path,
    ace_executable: str | Path | None = None,
    document_id: str = "document-1",
    language: str = "en",
    analyzer_factory: Callable[[str, str | None], Any] | None = None,
    analyzer_id: str = DEFAULT_ANALYZER_ID,
) -> TranslationReport:
    """Analyze complete plain text with ACE and produce ELR plus CBit drafts.

    Every ACE parse result is preserved as a separate ELR interpretation. No
    parser-ranked alternative is selected or promoted to certainty.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not isinstance(document_id, str) or not document_id.strip():
        raise ValueError("document_id must be non-empty text")
    grammar_path = str(grammar)
    if not grammar_path.strip():
        raise ValueError("grammar must be a non-empty path")
    executable_path = str(ace_executable) if ace_executable is not None else None
    segmentation = segment_document(text)

    paragraphs: list[dict[str, Any]] = []
    document_blocks: list[dict[str, Any]] = []
    sentence_records: list[dict[str, Any]] = []
    analyzer_metadata: list[dict[str, Any]] = []

    sentence_jobs: list[tuple[str, TextSegment]] = []
    for paragraph_index, group in enumerate(segmentation, start=1):
        paragraph_id = f"{document_id}.P{paragraph_index}"
        sentence_ids: list[str] = []
        for sentence_index, sentence_span in enumerate(group.sentences, start=1):
            sentence_id = f"{paragraph_id}.S{sentence_index}"
            sentence_ids.append(sentence_id)
            sentence_jobs.append((sentence_id, sentence_span))
        paragraphs.append({
            "paragraph_id": paragraph_id,
            "source_span": group.paragraph.to_span().to_dict(),
            "sentence_ids": sentence_ids,
        })
        document_blocks.append({
            "block_id": f"{paragraph_id}.BLOCK",
            "block_type": "PARAGRAPH",
            "parent_block_id": None,
            "order": paragraph_index - 1,
            "source_span": group.paragraph.to_span().to_dict(),
            "paragraph_id": paragraph_id,
        })

    parser_factory = analyzer_factory or _default_parser_factory
    processed = 0

    def append_failed(
        sentence_id: str,
        sentence_span: TextSegment,
        code: str,
        message: str,
        outcome: str,
    ) -> None:
        sentence, metadata = _adapt_sentence(
            sentence_id=sentence_id,
            source_text=text,
            sentence_span=sentence_span,
            alternatives=[],
            language=language,
            grammar=grammar_path,
            analyzer_id=analyzer_id,
            diagnostics=[_failure_diagnostic(code, message)],
            analyzer_outcome=outcome,
        )
        sentence_records.append(sentence)
        analyzer_metadata.extend(metadata)

    if sentence_jobs:
        try:
            with _parser_session(parser_factory, grammar_path, executable_path) as parser:
                for sentence_id, sentence_span in sentence_jobs:
                    sentence_text = sentence_span.extract(text)
                    try:
                        response = parser.interact(sentence_text)
                        raw_results = _response_results(response)
                        alternatives: list[AnalyzerAlternative] = []
                        result_diagnostics: list[dict[str, Any]] = []
                        for rank, raw_result in enumerate(raw_results, start=1):
                            try:
                                mrs = _result_mrs(raw_result)
                                score = _result_score(raw_result)
                                alternatives.append(AnalyzerAlternative(
                                    mrs=mrs,
                                    rank=rank,
                                    score=score,
                                    score_scale="ACE" if score is not None else None,
                                ))
                            except Exception as error:
                                result_diagnostics.append(_failure_diagnostic(
                                    "ACE_RESULT_DECODE_ERROR",
                                    f"ACE result {rank} could not be converted to MRS: {error}",
                                ))

                        if not alternatives:
                            message = (
                                result_diagnostics[0]["message"]
                                if result_diagnostics
                                else "ACE returned no parse results for this sentence."
                            )
                            append_failed(
                                sentence_id, sentence_span,
                                "ACE_NO_USABLE_PARSE", message, "FAILED",
                            )
                        else:
                            sentence, metadata = _adapt_sentence(
                                sentence_id=sentence_id,
                                source_text=text,
                                sentence_span=sentence_span,
                                alternatives=alternatives,
                                language=language,
                                grammar=grammar_path,
                                analyzer_id=analyzer_id,
                                diagnostics=result_diagnostics,
                            )
                            sentence_records.append(sentence)
                            analyzer_metadata.extend(metadata)
                            if result_diagnostics:
                                analyzer_metadata.append(_attempt_record(
                                    analyzer_id=analyzer_id,
                                    language=language,
                                    grammar=grammar_path,
                                    outcome="PARTIAL",
                                    message="One or more ACE results could not be decoded; valid alternatives were retained.",
                                ))
                    except Exception as error:
                        append_failed(
                            sentence_id, sentence_span,
                            "ACE_ANALYZER_ERROR",
                            f"ACE failed while analyzing this sentence: {error}",
                            "FAILED",
                        )
                    processed += 1
        except Exception as error:
            # A startup failure (missing ACE, grammar, or PyDelphin) is recorded
            # against every sentence rather than producing a fabricated parse.
            for sentence_id, sentence_span in sentence_jobs[processed:]:
                append_failed(
                    sentence_id, sentence_span,
                    "ACE_STARTUP_ERROR",
                    f"ACE could not be started: {error}",
                    "FAILED",
                )

    document_data = {
        "schema_version": ELR_SCHEMA_VERSION,
        "document_id": document_id,
        "source": {
            "original_text": text,
            "language": language,
        },
        "paragraphs": paragraphs,
        "document_blocks": document_blocks,
        "sentences": sentence_records,
        "document_relationships": [],
        "analyzer_metadata": analyzer_metadata,
    }
    elr_document = ELRDocument.from_dict(document_data)
    validation_issues = tuple(validate_document(elr_document))
    formatting = format_document(elr_document.to_dict()) if not validation_issues else None
    return TranslationReport(elr_document, formatting, validation_issues)


def _cbit_console_label(value: Any) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    if value is None:
        return ""
    if isinstance(value, tuple):
        return "(" + ", ".join(str(item) for item in value) + ")"
    return str(value)


def render_console_report(report: TranslationReport, source_text: str) -> str:
    """Render a compact, CBit-focused view without dumping the full ELR JSON."""
    lines = [
        f"Input: {source_text}",
        f"Analysis: {report.formatting.analysis_status if report.formatting else 'UNAVAILABLE'}",
        f"CBit formatting: {report.formatting.formatting_status if report.formatting else 'UNAVAILABLE'}",
    ]
    if report.validation_issues:
        lines.append(f"ELR validation issues: {len(report.validation_issues)}")
        for issue in report.validation_issues:
            lines.append(f"  - {issue.code}: {issue.message}")
    formatting = report.formatting
    if formatting is None:
        lines.append("No CBit drafts were produced.")
        return "\n".join(lines)
    draft_count = 0
    for sentence in formatting.sentences:
        lines.append(f"\n{sentence.sentence_id}: analysis={sentence.analysis_status}, formatting={sentence.formatting_status}")
        for interpretation in sentence.interpretations:
            lines.append(f"  Interpretation {interpretation.interpretation_id}: {interpretation.status}")
            for cbit in interpretation.cbit_inputs:
                parts = [cbit.subject, cbit.predicate, cbit.object]
                if cbit.extra_role and cbit.extra_value:
                    parts.append(f"{cbit.extra_role}={cbit.extra_value}")
                for field_name in ("modifier", "frequency", "prevalence"):
                    value = getattr(cbit, field_name, None)
                    if value is not None:
                        parts.append(f"{field_name.upper()}={_cbit_console_label(value)}")
                lines.append("    (" + " ".join(parts) + ")")
                draft_count += 1
            for issue in interpretation.issues:
                lines.append(f"    ! {issue.code}: {issue.message}")
    if not draft_count:
        lines.append("\nNo CBit drafts were produced. The ELR may still contain useful linguistic analysis.")
    else:
        lines.append(f"\nCBit drafts produced: {draft_count}")
    return "\n".join(lines)


class _ParserProxy:
    """Keep one ACE parser session alive across interactive input lines."""
    def __init__(self, parser: Any):
        self._parser = parser

    def interact(self, text: str) -> Any:
        return self._parser.interact(text)


def _interactive_main(grammar: str, ace_executable: str | None) -> int:
    print("Eru English-to-CBit translator")
    print("Enter English text; use /quit or Ctrl-D to exit.")
    try:
        with _parser_session(_default_parser_factory, grammar, ace_executable) as parser:
            proxy = _ParserProxy(parser)
            while True:
                try:
                    text = input("\nenglish> ")
                except EOFError:
                    print()
                    break
                if text.strip().lower() in {"/quit", "/exit", ":q"}:
                    break
                if not text.strip():
                    continue
                try:
                    report = translate_text(
                        text,
                        grammar=grammar,
                        ace_executable=ace_executable,
                        analyzer_factory=lambda _grammar, _executable: proxy,
                    )
                    print(render_console_report(report, text))
                except Exception as error:
                    print(f"Translation error: {error}", file=sys.stderr)
    except Exception as error:
        print(f"eru-translate: {error}", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Translate English text into ELR and supported CBit drafts."
    )
    parser.add_argument("text", nargs="?", help="Text to translate.")
    parser.add_argument("--input-file", type=Path, help="UTF-8 plain-text document to translate.")
    parser.add_argument("--grammar", required=True, help="Compiled ERG grammar image.")
    parser.add_argument("--ace", dest="ace_executable", help="Path to the ACE executable.")
    parser.add_argument("--document-id", default="document-1")
    parser.add_argument("--output", type=Path, help="Write the JSON report to this path.")
    parser.add_argument("--summary", action="store_true", help="Print a concise CBit-focused summary instead of JSON.")
    parser.add_argument("--interactive", action="store_true", help="Start a reusable English translation prompt.")
    args = parser.parse_args(argv)
    if args.interactive:
        if args.text is not None or args.input_file is not None or args.output is not None:
            parser.error("--interactive cannot be combined with text, --input-file, or --output")
        if args.summary:
            parser.error("--summary is already used by --interactive")
        return _interactive_main(args.grammar, args.ace_executable)
    if (args.text is None) == (args.input_file is None):
        parser.error("provide exactly one of positional text or --input-file")
    try:
        text = args.input_file.read_text(encoding="utf-8") if args.input_file else args.text
        report = translate_text(
            text, grammar=args.grammar, ace_executable=args.ace_executable,
            document_id=args.document_id,
        )
        if args.summary:
            if args.output:
                parser.error("--summary cannot be combined with --output")
            sys.stdout.write(render_console_report(report, text) + "\n")
        else:
            payload = report.to_json()
            if args.output:
                args.output.write_text(payload + "\n", encoding="utf-8")
            else:
                sys.stdout.write(payload + "\n")
    except Exception as error:
        sys.stderr.write(f"eru-translate: {error}\n")
        return 2
    if not report.valid or report.formatting is None:
        return 2
    if report.formatting.analysis_status == "FAILED":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
