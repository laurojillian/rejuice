# Privacy and data flow

.rejuice runs on Windows without a login or a network service. The application does not send telemetry, upload comparisons or check for updates. Build tools download dependencies during setup. Opening a public citation or following a link in your browser may contact an external site.

## What stays on disk

- You select two local folders. The scanner reads names, paths, timestamps, sizes, hashes, file contents and references. Select only the export folders you intend to index.
- A Game Files index can contain compressed, searchable copies of text. Common key and certificate extensions and .env variants receive hash-only treatment in new Game Files scans. This is a limited safeguard. Other text may include secrets. Older indexes and saved reports are unchanged.
- Installed workspaces default to `%LOCALAPPDATA%\Rejuice\Data`. Portable workspaces default to `Data` beside the executable. Source runs use `src/Data`. A linked workspace takes precedence. The link lives in `library.json` in the corresponding state folder.
- Preferences, search history saved by you, profiles, paths, comparison records, reports, indexes and recovery checkpoints live locally. Browsers can store local report preferences. Exports and backups may be outside the workspace.
- The self-test creates synthetic inputs in a temporary directory. The diagnostic JSON may include paths if a check fails.

## Before sharing

Do not publish your workspace, original files, backup ZIPs or diagnostics. Inspect exported content, filenames, screenshots and embedded report data. The local database and exports are not encrypted by .rejuice. Use appropriate Windows permissions and storage protection.

To retire a workspace, close .rejuice and confirm your backup and active path first. Remove only data you intend to discard. Removing the installed program leaves its separate workspace in place. A portable program folder can contain your only data copy.
