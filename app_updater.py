"""Stable startup updater; financial data is never part of an update."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
FILES = ("create_checks_receipt_list.py", "receipt_codex_vision.py",
         "launch_checks_receipt_list.py", "bootstrap_checks.py")


def run(args):
    return subprocess.run(args, check=True, capture_output=True, timeout=60,
                          env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))


def locate_git():
    git = shutil.which("git")
    if git:
        return git
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if base:
                for part in ("Git/cmd/git.exe", "Programs/Git/cmd/git.exe"):
                    candidate = Path(base) / part
                    if candidate.is_file():
                        return str(candidate)
    return None


def ensure_git():
    git = locate_git()
    if git:
        return git
    if os.name == "nt" and shutil.which("winget"):
        print("Installing missing Git. Approve Windows prompts if requested.", flush=True)
        try:
            subprocess.run(["winget", "install", "--id", "Git.Git", "--exact",
                            "--source", "winget"], timeout=300, check=True)
        except (OSError, subprocess.SubprocessError):
            print("Git installation unavailable. Using local app.", flush=True)
        return locate_git()
    print("Git unavailable. Using local app.", flush=True)
    return None


def atomic_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as stream:
        json.dump(data, stream)
        temporary = Path(stream.name)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def stage_release(git, repo, commit, releases):
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise ValueError("Invalid commit")
    destination = releases / commit
    if destination.is_dir():
        return destination
    archive = run([git, "-C", str(repo), "archive", "--format=zip", commit]).stdout
    with tempfile.TemporaryDirectory(prefix="stage-", dir=releases) as temporary:
        stage = Path(temporary)
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            for name in FILES:
                info = package.getinfo(name)
                if info.file_size > 2_000_000 or (info.external_attr >> 16 & 0o170000) == 0o120000:
                    raise ValueError("Invalid release file")
                content = package.read(name)
                compile(content, name, "exec")
                (stage / name).write_bytes(content)
        stage.rename(destination)
    return destination


def select_release(root, git, repository, branch):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Repository must be owner/name")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", branch) or ".." in branch:
        raise ValueError("Invalid branch")
    updates = root / ".updates"
    releases = updates / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fetch-", dir=updates) as temporary:
        repo = Path(temporary)
        run([git, "init", "--bare", str(repo)])
        run([git, "-C", str(repo), "fetch", "--depth=1", "--no-tags",
             "https://github.com/" + repository + ".git", "refs/heads/" + branch])
        commit = run([git, "-C", str(repo), "rev-parse", "FETCH_HEAD"]).stdout.decode().strip()
        return commit, stage_release(git, repo, commit, releases)


def main():
    lock = ROOT / ".update-launch.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        print("App already running. If a previous run crashed and no app is running, "
              "remove .update-launch.lock and retry.", flush=True)
        return 1
    try:
        state_path = ROOT / ".updates" / "state.json"
        state = {}
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                state = {}
        except (OSError, ValueError):
            pass
        selected = ROOT
        last = state.get("current", "")
        if isinstance(last, str) and re.fullmatch(r"[0-9a-f]{40,64}", last):
            candidate = ROOT / ".updates" / "releases" / last
            if all((candidate / name).is_file() for name in FILES):
                selected = candidate
        previous, commit = selected, None
        try:
            config = json.loads((ROOT / "update_config.json").read_text(encoding="utf-8"))
            if config.get("auto_update", True):
                git = ensure_git()
                if git:
                    print("Checking GitHub for updates...", flush=True)
                    revision, candidate = select_release(ROOT, git, config["repository"], config.get("branch", "main"))
                    if revision != state.get("failed"):
                        selected, commit = candidate, revision
                        print("Launching updated release." if selected != previous else "App is up to date.", flush=True)
        except Exception as error:
            print("Update unavailable or invalid; using local app. " + type(error).__name__, flush=True)
        env = dict(os.environ, CMT_SETTINGS_PATH=str(ROOT / "checks_receipt_list_settings.json"))
        def launch(folder):
            return subprocess.run([sys.executable, "-u", str(folder / "bootstrap_checks.py")],
                                  cwd=folder, env=env).returncode
        code = launch(selected)
        if code and selected != previous:
            print("Updated app failed. Restarting previous version.", flush=True)
            atomic_json(state_path, dict(state, failed=commit))
            return launch(previous)
        if code == 0 and commit:
            atomic_json(state_path, {"current": commit, "previous": last})
        return code
    finally:
        lock.rmdir()


if __name__ == "__main__":
    raise SystemExit(main())
