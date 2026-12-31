import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_scheduled_update as runner


class ScheduledUpdateTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.repository = Path(self.temporary.name) / "source"
        self.repository.mkdir()
        self.git("init", "--quiet")
        for name in runner.DATA_FILES:
            path = self.repository / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("original data\n")
        (self.repository / "update_posts.py").write_text("raise RuntimeError('untrusted')\n")
        (self.repository / "yaml.py").write_text("raise RuntimeError('untrusted import')\n")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.com",
                 "commit", "--quiet", "-m", "fixture")

    def git(self, *arguments, cwd=None):
        return subprocess.check_output(
            ["git", *arguments], cwd=cwd or self.repository, text=True
        )

    def clone(self):
        checkout = Path(self.temporary.name) / "checkout"
        self.git("clone", "--quiet", "--no-checkout", str(self.repository), str(checkout))
        return checkout

    def test_only_data_is_materialized_and_commit_preserves_repository_code(self):
        checkout = self.clone()
        runner.load_data(checkout)
        files = {
            str(path.relative_to(checkout))
            for path in checkout.rglob("*")
            if path.is_file() and ".git" not in path.relative_to(checkout).parts
        }
        self.assertEqual(files, set(runner.DATA_FILES))
        (checkout / "_data/posts.yml").write_text("updated data\n")
        self.git("add", "--", *runner.OUTPUT_FILES, cwd=checkout)
        changed = self.git("diff", "--cached", "--name-only", cwd=checkout)
        self.assertEqual(changed.strip(), "_data/posts.yml")
        self.assertEqual(
            self.git("show", ":update_posts.py", cwd=checkout),
            "raise RuntimeError('untrusted')\n",
        )

    def test_symlink_data_is_rejected_without_writing_its_target(self):
        path = self.repository / "_data/posts.yml"
        path.unlink()
        path.symlink_to("/tmp/outside-website-checkout")
        self.git("add", "_data/posts.yml")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.com",
                 "commit", "--quiet", "-m", "symlink")
        checkout = self.clone()
        with self.assertRaisesRegex(RuntimeError, "non-regular data file"):
            runner.load_data(checkout)
        self.assertFalse((checkout / "_data/posts.yml").exists())

    def test_download_directory_cannot_enter_python_import_path(self):
        checkout = Path(self.temporary.name) / "checkout"
        with patch.dict(os.environ, {"PYTHONPATH": f":{checkout}:.:/trusted/modules:"}):
            environment = runner.updater_environment(checkout)
        paths = environment["PYTHONPATH"].split(os.pathsep)
        self.assertNotIn("", paths)
        self.assertNotIn(str(checkout), paths)
        self.assertTrue(all(Path(path).is_absolute() for path in paths))
        self.assertIn("/trusted/modules", paths)
        self.assertEqual(environment["PYTHONSAFEPATH"], "1")


if __name__ == "__main__":
    unittest.main()
