# Privacy and data flow

.rejuice runs on Windows without a login or a network service. The application does not send telemetry or upload comparisons. GitHub update checks are optional. Build tools download dependencies during setup. Opening a public citation or following a link in your browser may contact an external site.

## Optional update requests

Choose **Keep offline** to disable automatic checks. An explicit manual check or enabled schedule requests public release information from api.github.com. Downloads use the public GitHub attestations API, github.com and GitHub release storage. GitHub can see normal request data including your IP address, the updater user agent and requested assets. The app sends no local paths, index content, comparison data or device ID. Release selection happens locally.

The optional **Verify signature** action runs the installed GitHub CLI only after confirmation. The CLI uses its own credentials and verification services. Opening a release page uses your browser. The updater does not run as a background service.

The state folder stores update preferences, the skipped tag and timing information in updates.json. Packages go to the local Windows Downloads folder. Delete them there when no longer needed.

## What stays on disk

- You select two local folders. The scanner reads names, paths, timestamps, sizes, hashes, file contents and references. Select only the export folders you intend to index.
- A Game Files index can contain compressed, searchable copies of text. Common key and certificate extensions and .env variants receive hash-only treatment in new Game Files scans. This is a limited safeguard. Other text may include secrets. Older indexes and saved reports are unchanged.
- Installed workspaces default to `%LOCALAPPDATA%\Rejuice\Data`. Portable workspaces default to `Data` beside the executable. Source runs use `src/Data`. A linked workspace takes precedence. The link lives in `library.json` in the corresponding state folder.
- Preferences, search history saved by you, profiles, paths, comparison records, reports, indexes and recovery checkpoints live locally. Browsers can store local report preferences. Exports and backups may be outside the workspace.
- The self-test creates synthetic inputs in a temporary directory. The diagnostic JSON may include paths if a check fails.
- After a successful interactive install or update, Setup remembers only the program folder in HKCU\Software\Rejuice under InstallDir. Detection also checks local running copies, standard program folders and matching shortcuts. The updater never sends that location to GitHub.

## Portable snapshots

Export saves one build as a local .rjuice file. Each edition contains a label, relative paths, hashes and structured data. Standard and higher editions expose the full scanned file inventory. Research and Full Text also include technical metadata, timestamps and indexed source text. Even without original media or workspace settings, labels, paths, references and source content may disclose private information. Treat snapshots as unencrypted exports and check your permission to share them. No upload is performed.

Import validates the format, block sizes, counts and package checksum while building a new local cache. A checksum cannot identify the sender. Choose trusted sources only. Caches live in Data/PortableSnapshots and can be removed individually in the Snapshots window. Removing a cache leaves the original package untouched. Keep packages separately from workspace backups.

## Before sharing

Do not publish your workspace, original files, backup ZIPs or diagnostics. Inspect exported content, filenames, screenshots and embedded report data. The local database and exports are not encrypted by .rejuice. Use appropriate Windows permissions and storage protection.

To retire a workspace, close .rejuice and confirm your backup and active path first. Remove only data you intend to discard. Removing the installed program leaves its separate workspace in place. A portable program folder can contain your only data copy.
