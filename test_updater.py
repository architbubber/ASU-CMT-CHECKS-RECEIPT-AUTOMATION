"""Local tests: never contact GitHub or run remotely supplied code."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import app_updater as app


class UpdaterTests(unittest.TestCase):
    def test_git_release(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            repo, releases = root / "repo", root / "releases"
            releases.mkdir()
            git = shutil.which("git")
            app.run([git, "init", str(repo)])
            for name in app.FILES:
                (repo / name).write_text("VALUE = 1\n", encoding="utf-8")
            (repo / "private.xlsx").write_bytes(b"not app data")
            app.run([git, "-C", str(repo), "add", "."])
            app.run([git, "-C", str(repo), "-c", "user.name=Test", "-c",
                     "user.email=test@example.invalid", "commit", "-m", "initial"])
            commit = app.run([git, "-C", str(repo), "rev-parse", "HEAD"]).stdout.decode().strip()
            staged = app.stage_release(git, repo, commit, releases)
            self.assertEqual(set(p.name for p in staged.iterdir()), set(app.FILES))
            self.assertEqual(app.stage_release(git, repo, commit, releases), staged)

    def test_reject_invalid_release(self):
        for content in (b"bad syntax ???", None):
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as z:
                for n in app.FILES:
                    if content is not None or n != app.FILES[0]:
                        z.writestr(n, content if n == app.FILES[0] else b"PASS = True")
            with tempfile.TemporaryDirectory() as d, patch.object(app, "run") as run:
                run.return_value.stdout = archive.getvalue()
                with self.assertRaises((SyntaxError, KeyError)):
                    app.stage_release("git", Path(d), "a"*40, Path(d))
                self.assertFalse((Path(d)/("a"*40)).exists())

    def test_launch_offline_and_update_and_rollback(self):
        for mode in ("offline", "update", "rollback", "disabled"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as scratch:
                root = Path(scratch)
                (root / "update_config.json").write_text(json.dumps(
                    dict(repository="owner/repo", auto_update=mode != "disabled")), encoding="utf-8")
                (root / ".updates").mkdir()
                target = root / ".updates" / "releases" / ("a"*40)
                target.mkdir(parents=True)
                (root / "checks_receipt_list_settings.json").write_text("preserve")
                with patch.object(app, "ROOT", root), patch.object(app, "ensure_git", return_value="git"), patch.object(app, "select_release") as select, patch.object(app.subprocess, "run") as run:
                    if mode == "offline":
                        select.side_effect = OSError("offline")
                    else:
                        select.return_value = ("a"*40, target)
                    run.side_effect = [subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], 0)] if mode == "rollback" else [subprocess.CompletedProcess([], 0)]
                    self.assertEqual(app.main(), 0)
                    if mode == "rollback":
                        self.assertEqual(run.call_count, 2)
                        self.assertEqual(run.call_args.kwargs["cwd"], root)
                    if mode == "disabled":
                        select.assert_not_called()
                    self.assertFalse((root / ".update-launch.lock").exists())
                    self.assertEqual((root / "checks_receipt_list_settings.json").read_text(), "preserve")


if __name__ == "__main__":
    unittest.main()
