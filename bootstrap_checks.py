"""Install missing dependencies synchronously, then launch in a fresh process."""
import subprocess
import sys
from pathlib import Path


def main():
    folder = Path(__file__).resolve().parent
    for package in ("openpyxl", "pypdfium2", "PIL"):
        check = subprocess.run(
            [sys.executable, "-c", f"import {package}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if check.returncode:
            print(f"Installing {package}. Please keep this window open...", flush=True)
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--no-input",
                 "--disable-pip-version-check", "--progress-bar", "off",
                 "--timeout", "30", "--retries", "2", "Pillow" if package == "PIL" else package],
                check=True, stdin=subprocess.DEVNULL,
            )
            subprocess.run(
                [sys.executable, "-c", f"import {package}"], check=True,
                stdin=subprocess.DEVNULL,
            )
    print("Dependencies ready. Opening the receipt list confirmation dialog...", flush=True)
    return subprocess.run(
        [sys.executable, str(folder / "launch_checks_receipt_list.py")],
        cwd=folder,
    ).returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Setup failed: {error}", file=sys.stderr, flush=True)
        raise SystemExit(1)
