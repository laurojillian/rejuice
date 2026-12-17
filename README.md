<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="src/assets/rejuice/Logo-DarkBG.png">
    <img alt=".rejuice" src="src/assets/rejuice/Logo-LightBG.png" width="300">
  </picture>
</p>

<h1 align="center">Game Files Inspector for The Division 2</h1>
<p align="center">Compare two extracted builds, follow the evidence and share the changes.</p>
<p align="center"><b>Windows x64 · 0.9.2 Community Beta · Offline · GPL-3.0-only</b></p>
<p align="center">
  <a href="https://github.com/laurojillian/rejuice/releases/tag/v0.9.2">Download</a> ·
  <a href="BUILD.md">Verify or build</a> ·
  <a href="docs/README.md">User guide</a> ·
  <a href="PRIVACY.md">Privacy</a> ·
  <a href="ROADMAP.md">Roadmap</a>
</p>

![Comparison dashboard with two example export paths](screenshots/Dashboard.png)

## Your first comparison

1. **Get the Windows build.** Verify the [release files](BUILD.md#verify-a-download). Run Setup for an installed copy or extract the entire portable ZIP into a writable folder. Both include the required runtimes. Windows may warn about unsigned executables.
2. **Bring two matching exports.** Drop the older folder on **A** and the newer one on **B**. Two matching `raw_files` directories are a good starting point. Packed SDF archives require separate extraction. The game and its assets are not included.
3. **Choose Game Files → Estimate size → Start comparison.** Check folder coverage first. If you omitted audio on one side, those files can appear as additions or removals. Disable incremental mode for a fresh hash if files may have retained their size and timestamps.
4. **Open a history entry.** Search for a file or inspect Analysis. Follow linked definitions and review the underlying evidence before sharing an interpretation.

**Already using .rejuice?** Back up your workspace. Install into a new or empty folder. If your history appears empty, check **Workspace → Open existing Data folder** before rescanning. Keep portable Data folders separate from program updates. [Workspace guide](docs/README.md#keep-your-history-across-updates)

## What can I investigate?

| Question | Where to start |
| --- | --- |
| Which files were added, removed or changed? | Game Files compares hashes and indexes searchable text, paths and references. |
| Did a talent change directly or through a linked file? | Analysis shows before and after values, linked changes and likely player impact. |
| Which items and blueprints are new? | Explore item names, set associations and source evidence when available. |
| What can a reward contain? | Follow loot tables, groups, item lists and reward links. A weight is not a guaranteed drop rate. |
| When did a value first change or return? | Version history, file watches and the timeline connect multiple comparisons. |
| Can I share just my findings? | Export selected cards, roundups, notes and structured data in Research & Export Studio. |

![Export Studio showing a fictional talent changing from 2 to 4](screenshots/Export-Studio.png)

Both screenshots use synthetic examples. Client configuration can suggest an effect. Actual availability, server-side settings and gameplay behavior require separate confirmation.

## Inspect the code

The application runs locally without an account. Python and Tk provide the desktop interface. A .NET reader streams file metadata, hashes and text into local SQLite indexes. Reports open locally in your browser. Workspaces and exported files can contain private paths and source excerpts. Review them before sharing.

- [Feature overview](docs/Overview.md) · [Storage and privacy](PRIVACY.md) · [Security reporting](SECURITY.md)
- [Build and test](BUILD.md) · [Architecture and contributions](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
- [Report an issue or suggest a feature](https://github.com/laurojillian/rejuice/issues/new/choose)

## License and independence

Copyright 2026 .rejuice contributors. Distributed under [GNU GPL version 3 only](LICENSE), without warranty. See [third-party notices and branding](THIRD_PARTY.md).

.rejuice is an independent community project. Ubisoft and Massive Entertainment do not sponsor or endorse it. Use only inputs you have permission to access and share.
