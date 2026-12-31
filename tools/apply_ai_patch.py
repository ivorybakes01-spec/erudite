#!/usr/bin/env python3
"""Safely apply an Erudite AI file bundle (JSON) inside this repository."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any


class PatchError(ValueError):
    """The patch bundle is malformed or unsafe."""


def load_bundle(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PatchError(f"cannot read valid UTF-8 JSON bundle: {exc}") from exc
    if not isinstance(data, dict) or set(data) != {"format", "files"}:
        raise PatchError("bundle must contain exactly 'format' and 'files'")
    if data["format"] != "erudite-file-bundle-v1":
        raise PatchError("unsupported bundle format; expected erudite-file-bundle-v1")
    if not isinstance(data["files"], list) or not data["files"]:
        raise PatchError("'files' must be a non-empty list")
    return data


def _safe_target(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise PatchError("every file needs a non-empty relative path")
    rel = Path(relative)
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise PatchError(f"unsafe path: {relative!r}")
    if rel.parts[0] == ".git":
        raise PatchError("patches may not modify Git metadata")
    target = root / rel
    current = root
    for part in rel.parts[:-1]:
        current = current / part
        if current.is_symlink():
            raise PatchError(f"symlink directory is not allowed: {relative!r}")
    if target.is_symlink():
        raise PatchError(f"symlink target is not allowed: {relative!r}")
    resolved = target.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PatchError(f"path escapes repository: {relative!r}") from exc
    return target


def prepare_changes(root: Path, bundle: dict[str, Any], overwrite: bool = False):
    """Validate a bundle and resolve its proposed file changes."""
    if not isinstance(bundle, dict) or set(bundle) != {"format", "files"}:
        raise PatchError("bundle must contain exactly 'format' and 'files'")
    if bundle["format"] != "erudite-file-bundle-v1":
        raise PatchError("unsupported bundle format; expected erudite-file-bundle-v1")
    if not isinstance(bundle["files"], list) or not bundle["files"]:
        raise PatchError("'files' must be a non-empty list")

    root = root.resolve()
    changes = []
    seen = set()
    for index, item in enumerate(bundle["files"], start=1):
        if not isinstance(item, dict) or set(item) != {"path", "content"}:
            raise PatchError(f"files[{index - 1}] must contain exactly 'path' and 'content'")
        relative, content = item["path"], item["content"]
        target = _safe_target(root, relative)
        if relative in seen:
            raise PatchError(f"duplicate path in bundle: {relative}")
        seen.add(relative)
        if not isinstance(content, str):
            raise PatchError(f"content for {relative!r} must be text")
        if target.exists() and not target.is_file():
            raise PatchError(f"target is not a regular file: {relative}")
        if target.exists() and not overwrite:
            raise PatchError(f"file already exists: {relative} (use --overwrite deliberately)")
        changes.append((relative, target, content))
    return changes


def apply_changes(changes):
    """Stage all contents first, then atomically replace each destination."""
    staged = []
    try:
        for relative, target, content in changes:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=".eru-patch-", dir=str(target.parent))
            temp_path = Path(name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
                stream.write(content)
                if content and not content.endswith("\n"):
                    stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            staged.append((relative, target, temp_path))
        for _, target, temp_path in staged:
            os.replace(temp_path, target)
    finally:
        for _, _, temp_path in staged:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Preview or apply a JSON file bundle to the Erudite working tree."
    )
    parser.add_argument("bundle", type=Path, help="UTF-8 JSON bundle file")
    parser.add_argument("--apply", action="store_true", help="write the files (default is preview only)")
    parser.add_argument("--overwrite", action="store_true", help="allow replacing existing files")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parents[1]
    try:
        bundle = load_bundle(args.bundle)
        changes = prepare_changes(root, bundle, overwrite=args.overwrite)
        print(f"Repository: {root}")
        print(f"Files in bundle: {len(changes)}")
        for relative, target, content in changes:
            action = "REPLACE" if target.exists() else "CREATE"
            print(f"  {action:7} {relative} ({len(content.encode('utf-8'))} bytes)")
        if not args.apply:
            print("PREVIEW ONLY — no files changed. Add --apply to write.")
            return 0
        apply_changes(changes)
        print(f"APPLIED — wrote {len(changes)} file(s). No Git commands were run.")
        return 0
    except PatchError as exc:
        parser.error(str(exc))
    except OSError as exc:
        parser.error(f"file operation failed: {exc}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
