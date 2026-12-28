"""Command-line entry point for the ELR-based English translator."""

from .ace_pipeline import main


if __name__ == "__main__":
    raise SystemExit(main())
