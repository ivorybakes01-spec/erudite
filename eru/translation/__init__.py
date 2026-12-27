"""Translation interfaces, ELR models, and transfer rules for Eru."""

from .ace_erg_adapter import (
    DEFAULT_ERG_ARGUMENT_ROLE_MAPPINGS,
    AnalyzerAlternative,
    adapt_mrs_alternatives,
)
from .elr_to_cbit import (
    FormattedRelationship,
    FormattingAccountingEntry,
    FormattingIssue,
    InterpretationFormatting,
    SentenceFormatting,
    DocumentFormatting,
    format_interpretation,
    format_sentence,
    format_document,
)
from .elr import ELRDocument, SourceSpan, ValidationIssue, validate_document
from .english_to_cbit import CBit, make_draft_cbit

__all__ = [
    "AnalyzerAlternative",
    "DEFAULT_ERG_ARGUMENT_ROLE_MAPPINGS",
    "FormattedRelationship",
    "FormattingAccountingEntry",
    "FormattingIssue",
    "InterpretationFormatting",
    "SentenceFormatting",
    "DocumentFormatting",
    "CBit",
    "ELRDocument",
    "SourceSpan",
    "ValidationIssue",
    "adapt_mrs_alternatives",
    "format_interpretation",
    "format_sentence",
    "format_document",
    "make_draft_cbit",
    "validate_document",
]
