"""Translation interfaces and transfer rules for Eru.

The CLI module is intentionally imported lazily: eager imports trigger a
runpy warning when users execute the english_to_cbit module with -m.
"""

__all__ = ["CBit", "make_draft_cbit"]


def __getattr__(name: str):
    if name in __all__:
        from . import english_to_cbit
        return getattr(english_to_cbit, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
