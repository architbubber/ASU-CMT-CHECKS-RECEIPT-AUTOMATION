# CMT Checks Receipt Automation
Developed by Archit Bubber.

## Initial setup
Extract this package into a permanent local folder, not your checks folder.
Install Python 3 with Tkinter and the native Codex CLI, then run codex login.
Double-click run_checks_receipt_list.bat. The launcher creates its local venv.
If Git is missing it attempts installation using winget. Windows and workplace
approval requirements are not bypassed. If installation fails or winget is
missing, it launches the local app. A Git installer prompt may require action.
Python and Codex installation remain prerequisites; they are not installed here.

## Publish updates
Upload this package's extracted contents (not the ZIP itself) to the ROOT of:
https://github.com/architbubber/ASU-CMT-CHECKS-RECEIPT-AUTOMATION

Use branch main. Each valid commit to main becomes the next startup release.
Test before publishing. The four required runtime files must stay at the root:
create_checks_receipt_list.py, receipt_codex_vision.py,
launch_checks_receipt_list.py, bootstrap_checks.py.

On startup the launcher fetches main into a temporary private Git repository,
installs only those four allowlisted files into a versioned folder, validates
Python syntax, and launches the app in a fresh process. Existing active batches
are not interrupted. If the updated app exits with an error, the launcher
restarts the previous local version. This does not detect incorrect financial
outputs or guarantee rollback for a release that exits successfully.

The BAT launcher, app_updater.py, configuration and venv stay stable at the
installation root and are NOT remotely overwritten. Changes to the updater or
launcher require distributing a new ZIP. Saved folder preferences are kept at
the installation root. Financial files are never uploaded by the updater.
The receipt reader still sends check images to Codex as approved by the user.

## Codex model for receipt processing
Each receipt-reading call to Codex explicitly requests GPT-6.2 Sol
(`gpt-6.2-sol`) with `low` reasoning. The settings are defined by
`CODEX_MODEL` and `CODEX_REASONING_EFFORT` in `receipt_codex_vision.py`.
To change them for the team, publish that file to main; existing installations
with auto-update enabled pick up the change on the next successful startup update.
The app does not edit the user's Codex configuration or change other sessions.
At startup the console shows the model in the user's CLI config, when set,
alongside the app's requested model and reasoning effort. The user value does
not reflect a model selected in a separate desktop session. Reading the user
value requires Python 3.11+ or the optional `tomli` package on older Python.
Each user still needs a CLI and account/workspace that can use the pinned model.
Failed requests remain in Manual Review; the app does not retry with a different
model. Pinning removes one source of variation but does not guarantee identical
outputs across runs.

Repository and branch live in update_config.json. Set auto_update to false to
use the last successful local version without contacting GitHub.
If the repo is empty, private, unreachable, or lacks valid runtime files,
startup uses the bundled/last working version. Public repos need no login.
If a crash leaves .update-launch.lock behind, first confirm no app is running,
then remove that empty lock folder before restarting.

## Trust
Auto-updates execute code committed to your configured GitHub repository.
HTTPS and Git commit identities are used, but this implementation does NOT
verify an independent publisher signature. Protect your account with MFA and
restrict writes to main. Review code before committing. Never commit financial
documents, checks, settings, tokens, or customer data; .gitignore is only a
guardrail. Use this workflow only with the appropriate team/IT authorization.
No repository was published or modified while building this package.

## Testing
Run python test_updater.py. Tests cover local Git archive installation,
incomplete and invalid releases, offline startup, update activation, rollback,
and preservation of settings. They do not contact GitHub.
Receipt tests use simulated Codex responses. Tests were run on Linux; native
Windows Git installation and live updates from the supplied repository have
not been verified in this environment.
