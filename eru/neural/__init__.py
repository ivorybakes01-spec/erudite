"""Optional, deliberately small neural language translators for Eru."""

from eru.neural.representation import (
    ArgumentValue,
    EruRepresentation,
    RepresentationError,
)
from eru.neural.translator_contract import (
    TranslatorEdge,
    TranslatorOutput,
    TranslatorValidation,
    parse_translator_output,
)

__all__ = [
    "ArgumentValue",
    "EruRepresentation",
    "RepresentationError",
    "TranslatorEdge",
    "TranslatorOutput",
    "TranslatorValidation",
    "parse_translator_output",
]
