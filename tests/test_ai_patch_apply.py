import json
import tempfile
import unittest
from pathlib import Path

from tools.apply_ai_patch import PatchError, apply_changes, load_bundle, prepare_changes


class ApplyAIPatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()

    def tearDown(self):
        self.temp.cleanup()

    def bundle(self, files):
        return {"format": "erudite-file-bundle-v1", "files": files}

    def test_creates_multiple_files(self):
        changes = prepare_changes(self.root, self.bundle([
            {"path": "docs/a.md", "content": "alpha"},
            {"path": "src/b.py", "content": "VALUE = 1"},
        ]))
        apply_changes(changes)
        self.assertEqual((self.root / "docs/a.md").read_text(), "alpha\n")
        self.assertEqual((self.root / "src/b.py").read_text(), "VALUE = 1\n")

    def test_existing_file_is_protected_without_overwrite(self):
        target = self.root / "keep.txt"
        target.write_text("original")
        with self.assertRaisesRegex(PatchError, "already exists"):
            prepare_changes(self.root, self.bundle([
                {"path": "keep.txt", "content": "replacement"}
            ]))

    def test_explicit_overwrite_replaces_file(self):
        target = self.root / "keep.txt"
        target.write_text("original")
        changes = prepare_changes(self.root, self.bundle([
            {"path": "keep.txt", "content": "replacement"}
        ]), overwrite=True)
        apply_changes(changes)
        self.assertEqual(target.read_text(), "replacement\n")

    def test_rejects_parent_traversal(self):
        with self.assertRaisesRegex(PatchError, "unsafe path"):
            prepare_changes(self.root, self.bundle([
                {"path": "../escape.txt", "content": "no"}
            ]))

    def test_rejects_absolute_path(self):
        with self.assertRaisesRegex(PatchError, "unsafe path"):
            prepare_changes(self.root, self.bundle([
                {"path": str(self.root / "escape.txt"), "content": "no"}
            ]))

    def test_rejects_git_metadata(self):
        with self.assertRaisesRegex(PatchError, "Git metadata"):
            prepare_changes(self.root, self.bundle([
                {"path": ".git/config", "content": "no"}
            ]))

    def test_rejects_duplicate_paths(self):
        with self.assertRaisesRegex(PatchError, "duplicate path"):
            prepare_changes(self.root, self.bundle([
                {"path": "same.txt", "content": "one"},
                {"path": "same.txt", "content": "two"},
            ]))

    def test_rejects_non_text_content(self):
        with self.assertRaisesRegex(PatchError, "must be text"):
            prepare_changes(self.root, self.bundle([
                {"path": "bad.txt", "content": 123}
            ]))

    def test_rejects_symlink_target(self):
        real = self.root / "real.txt"
        real.write_text("safe")
        link = self.root / "link.txt"
        link.symlink_to(real)
        with self.assertRaisesRegex(PatchError, "symlink"):
            prepare_changes(self.root, self.bundle([
                {"path": "link.txt", "content": "unsafe"}
            ]))

    def test_rejects_unknown_bundle_format(self):
        with self.assertRaisesRegex(PatchError, "unsupported bundle format"):
            prepare_changes(self.root, {"format": "other", "files": [
                {"path": "x", "content": "y"}
            ]})

    def test_rejects_missing_bundle_fields(self):
        with self.assertRaisesRegex(PatchError, "exactly 'format' and 'files'"):
            prepare_changes(self.root, {"files": [
                {"path": "x", "content": "y"}
            ]})

    def test_rejects_empty_file_list(self):
        with self.assertRaisesRegex(PatchError, "non-empty list"):
            prepare_changes(self.root, self.bundle([]))

    def test_loads_json_bundle(self):
        path = self.root / "bundle.json"
        path.write_text(json.dumps(self.bundle([
            {"path": "a.txt", "content": "A"}
        ])), encoding="utf-8")
        loaded = load_bundle(path)
        self.assertEqual(loaded["files"][0]["path"], "a.txt")


if __name__ == "__main__":
    unittest.main()
