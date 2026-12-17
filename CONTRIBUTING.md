# Contributing to .rejuice

1. Read [BUILD.md](BUILD.md) and run the test suite on Windows x64.
2. Start a focused branch. Describe the affected feature and a minimal example in English.
3. Add a regression test with a temporary synthetic fixture. Keep source folders read-only and preserve existing workspaces. Avoid dependencies on a specific game installation, home directory or account.
4. Distinguish observed data from inference. Include counterexamples for ambiguous IDs, missing links and unequal export coverage.
5. Run the tests again and review the exact staged files. Never commit game data, private tool references, workspace state, machine paths or credentials.
6. Open a pull request with the checks performed, compatibility notes and sanitized screenshots for UI changes.

## Source map

- `src/desktop.py`, `dashboard.py`, `analysis_window.py` and `inspector.py` implement the desktop views.
- `src/Reader` contains the read-only .NET scanner. Python owns SQLite transactions and cancellation.
- `src/engine.py`, `catalog.py`, `incremental.py`, `performance.py` and `segments.py` implement indexing and recovery.
- `src/definitions.py`, `insights.py`, `linked.py`, `loot.py` and related modules interpret changes.
- `src/vault.py`, `library.py` and `timeline.py` handle history and storage.
- The HTML and JavaScript files under `src` become local reports. Branding is in `src/assets/rejuice`.
- `installer/Setup.cs` and `scripts` contain the build, installer and release checks.

The Python modules use one import root so the source launcher and PyInstaller load the same files. Keep runtime and test dependencies separate. Submit only work you can license under GPL-3.0-only. Preserve upstream notices and report security issues privately.
