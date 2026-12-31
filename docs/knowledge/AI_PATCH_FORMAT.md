# AI File Bundle Applier

This small standard-library tool lets an assistant provide a complete set of file contents and lets you apply them to the current Erudite working tree by path. It does **not** push, commit, stage, reset, or otherwise run Git commands.

## Bundle format

Save the assistant's JSON output as a UTF-8 file, for example `/tmp/eru-change.json`:

```json
{
  "format": "erudite-file-bundle-v1",
  "files": [
    {
      "path": "docs/example.md",
      "content": "# Example\n\nComplete file contents go here.\n"
    },
    {
      "path": "eru/example.py",
      "content": "VALUE = 42\n"
    }
  ]
}
```

Each entry is a complete file replacement or creation, not a diff. Paths are relative to the repository root. The bundle must contain unique paths.

## Use

From the repository root:

```bash
python tools/apply_ai_patch.py /tmp/eru-change.json
python tools/apply_ai_patch.py /tmp/eru-change.json --apply
```

The first command is preview-only. The second applies the bundle. Existing files are protected by default; to intentionally replace one or more existing files, add `--overwrite`:

```bash
python tools/apply_ai_patch.py /tmp/eru-change.json --apply --overwrite
```

After applying, inspect the diff and run the relevant tests yourself:

```bash
git status --short
git diff --check
git diff
```

Only then decide whether to commit or push. The tool never performs those actions.

## Safety properties

- UTF-8 JSON only; no shell commands or executable patch instructions.
- Paths must be relative and remain inside the repository.
- Rejects parent traversal, Git metadata paths, symlink targets, duplicate paths, and non-text contents.
- Preflights the entire bundle before writing.
- Stages file contents before replacing destinations.
- Preview is the default; writing requires `--apply`.
- Existing files require the additional `--overwrite` flag.
- No deletion operation exists.

This is a deliberately small file writer, not a merge engine. When a bundle replaces a file, its `content` must contain the entire intended final file.
