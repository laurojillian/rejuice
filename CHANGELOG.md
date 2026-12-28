# Changelog

## 0.9.6 · Portable snapshots

- Export one side of a saved Game Files comparison as a standalone .rjuice file in Community, Standard, Research or Full Text edition.
- Import trusted builds in a fresh workspace, browse offline, compare values and hashes, inspect dependencies, follow structured rewards and search indexed text.
- Validate bounded blocks, counts and checksums. Stage imports in isolated caches, preserve existing data and remove individual imports on demand.

## 0.9.5 · In-place updates

- Detect installed copies from the app, the saved path, shortcuts and standard folders. Show both versions before confirmation.
- Stage the verified package, replace changed program files in place and roll back replacements on errors. Preserve workspaces, database files and preferences.
- Refresh matching shortcuts without adding another version number. Block downgrades and avoid updating a running copy or a portable folder.

## 0.9.4 · Update Manager

- Choose offline mode or opt in to daily or weekly GitHub checks. Check on demand, view the release, skip a version or snooze for a day.
- Select regular releases only or include Community Betas. Both channels receive regular releases starting with 1.0.
- Optionally download the matching Windows package. Validate its size, GitHub SHA-256 digest and public build record, with additional signature verification available via GitHub CLI.
- Preserve existing files and require explicit action to install. Setup suggests a versioned folder when the default already contains Rejuice.exe.

## 0.9.3 · Local Game Icons

- Resolve schematic images from each export's own icon references and sprite coordinates. Embed unique PNGs in the offline Schematics and Item folder reports and show differing previews side by side.
- Reuse images within one report, preserve color illustrations and turn red coverage masks into white icons with transparency.
- Show thumbnails in Export Studio and include icons for unchanged schematics and the selected definition. Never substitute an older build's icon for a missing newer preview.
- Existing databases and reports remain compatible. Start a new Schematics comparison or reopen Studio to refresh the images.

## 0.9.2 · Open Source Release

- Published build instructions, the Windows installer source, the .NET reader and the desktop application under GPL-3.0-only.
- Added Windows automation for testing, portable packaging, installer payload verification, hashes and release provenance.
- Replaced developer-specific startup folders with empty inputs. Use Detect exports or drop two local folders. Saved comparisons still restore their original selections.
- Moved the reader to .NET 10. New Game Files scans treat .env variants as hash-only, including when reusing an existing index.
- Separated synthetic tests and screenshots from personal workspaces. Removed optional schematic artwork of uncertain origin.
- Preserved previous workspace names, index packs and backup formats. Reports already saved on disk retain their original contents.

## 0.9.1 · Community Beta

Introduced the .rejuice identity, workspace reconnection, coverage warnings and a choice of install directory with optional shortcuts.

## Earlier beta milestones

Added full export comparison, cross-file analysis, player impact, incremental indexing, loot and reward analysis, version history, storage management, and Research & Export Studio.
