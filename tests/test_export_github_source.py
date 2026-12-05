import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.export_github_source import export_source


class SourceExportTests(unittest.TestCase):
    def test_allowlist_excludes_assets_history_fixtures_and_backups(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "input"
            files = (
                "README.md", "LICENSE", "src/master128/Makefile", "src/master128/runtime.s",
                "tools/converter.py", "tests/test_example.py", "docs/using.md",
                "attached_assets/original.BIN", ".agents/memory/MEMORY.md",
                ".git/config", ".replit", "generated-artifacts/DAADRUN",
                "docs/fixtures/test.ssd", "docs/screenshot.png",
                "src/master128/.README.md.backup~", "tools/__pycache__/x.pyc",
            )
            for name in files:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("example\n")
            destination = Path(temporary) / "output"
            manifest = export_source(root, destination)
            self.assertEqual({item["path"] for item in manifest["files"]}, {
                ".gitignore", "README.md", "LICENSE", "src/master128/Makefile",
                "src/master128/runtime.s", "tools/converter.py",
                "tests/test_example.py", "docs/using.md",
            })

    def test_public_ignore_rules_against_git(self):
        git_dir = Path(__file__).resolve().parents[1] / ".git"
        if not shutil.which("git") or not git_dir.is_dir():
            self.skipTest("A Git checkout is required for the Git-ignore rule check")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "input"
            root.mkdir()
            destination = Path(temporary) / "output"
            export_source(root, destination)
            allowed = ("README.md", "LICENSE", "src/master128/runtime.s", "docs/using.md",
                       "tools/converter.py", "tests/__init__.py")
            excluded = ("attached_assets/original.BIN", ".agents/memory/MEMORY.md",
                        "generated-artifacts/DAADRUN", "docs/fixtures/test.ssd",
                        "docs/screenshot.png", "src/master128/.README.md.backup~")
            result = subprocess.run(
                ["git", "--git-dir", str(git_dir), "--work-tree", str(destination),
                 "-c", "core.excludesFile=/dev/null", "check-ignore",
                 "--no-index", "--stdin"],
                input="\n".join(allowed + excluded) + "\n", text=True,
                capture_output=True, cwd=destination,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(set(result.stdout.splitlines()), set(excluded))

    def test_nonempty_destination_is_not_silently_reused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, destination = Path(temporary) / "input", Path(temporary) / "output"
            root.mkdir()
            export_source(root, destination)
            with self.assertRaisesRegex(ValueError, "empty"):
                export_source(root, destination)

    def test_symlinks_and_binary_content_are_rejected(self):
        for binary in (False, True):
            with self.subTest(binary=binary), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary) / "input"
                root.mkdir()
                if binary:
                    (root / "README.md").write_bytes(b"text\0binary")
                else:
                    outside = Path(temporary) / "outside"
                    outside.write_text("not a source input")
                    (root / "README.md").symlink_to(outside)
                with self.assertRaises(ValueError):
                    export_source(root, Path(temporary) / "output")


if __name__ == "__main__":
    unittest.main()
