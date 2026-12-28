<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="src/assets/rejuice/Logo-DarkBG.png">
    <img alt=".rejuice" src="src/assets/rejuice/Logo-LightBG.png" width="300">
  </picture>
</p>

<h1 align="center">Game Files Inspector for The Division 2</h1>
<p align="center">Compare two extracted builds, follow the evidence and share the changes.</p>
<p align="center"><b>Windows x64 · 0.9.6 Community Beta · Offline analysis · GPL-3.0-only</b></p>
<p align="center">
  <a href="https://github.com/laurojillian/rejuice/releases/tag/v0.9.6">Download</a> ·
  <a href="BUILD.md">Verify or build</a> ·
  <a href="docs/README.md">User guide</a> ·
  <a href="PRIVACY.md">Privacy</a> ·
  <a href="ROADMAP.md">Roadmap</a>
</p>

## New in 0.9.6 · Portable snapshots

Open **Snapshots** to inspect a single build or compare two .rjuice files offline, even on a fresh PC. **Export build** saves one side of a Game Files comparison. Choose **Community** for definitions and rewards, **Standard** for file comparisons, **Research** for definition text or **Full Text** for all indexed text.

[Snapshot guide](docs/README.md#portable-snapshots) · [Binary format](docs/Snapshot-Format.md) · [Check what you share](PRIVACY.md#portable-snapshots)

## In-place updates

Close .rejuice, run the **Setup** download and check the detected folder and version. Click **Update .rejuice** to keep using that folder. Existing workspaces and settings stay where they are. [How Setup finds your installation](docs/README.md#updating-an-installed-copy)

## Update Manager

Choose **Keep offline** or enable GitHub update notifications. Under **Updates**, check manually, pick a daily or weekly schedule and optionally download the matching Setup or Portable package. Installation is always manual. [Update guide](docs/README.md#update-manager)

**Coming from 0.9.3 or earlier?** Download Setup from GitHub. From 0.9.4 onward, you can also check for releases under **Updates**.

## Local game icons

The **Schematics** and **Item folder** reports now show the icon referenced by each layout. A changed image can be compared side by side. Export Studio also includes unchanged schematics under **All definitions**. Keep the matching `images` directory beside each `raw_files` directory. [How icon lookup works](docs/README.md#local-game-icons)

## Afterburn from PTS to Spearfall

![Research and Export Studio showing Afterburn on the Loaded for Bear exotic gloves](screenshots/Afterburn-Studio.png)

These screenshots show a saved **Year 8 Season 4 PTS → Spearfall** comparison in .rejuice 0.9.2. The base damage per stack rose from **13% to 85%** of weapon damage, while the cap fell from **30 to 20 stacks**. The PvP values stayed at 25% per stack and 10 stacks.

### What changes at 20 stacks?

At the same 20 stacks, the exported values give **260%** of weapon damage on PTS and **1,700%** in Spearfall. PTS could reach **390%** at its own cap of 30. The chart models the client values. Actual damage in a live session requires separate testing.

![Afterburn balance report with before and after values, both stack caps and the damage curve at 20 stacks](screenshots/Afterburn-Balance.png)

<details>
<summary><strong>See a linked gear set change · Apex Protocol</strong></summary>

The gear set definition stayed the same. Its linked four-piece talent, **Apex Engine**, changed from 100 required hit stacks to 50. The bonus duration doubled from 30 to 60 seconds.

![Apex Protocol comparison showing 15 seconds remaining in Spearfall after the PTS bonus has expired](screenshots/Apex-Protocol.png)

</details>

<details>
<summary><strong>See a PNG exported from Studio · Four talents in one roundup</strong></summary>

![Studio roundup comparing Afterburn, Apex Predator, Crowd Control and Critical Measures across the two builds](screenshots/Talent-Roundup.png)

</details>

## Your first comparison

<details>
<summary>Show the dashboard with example folder paths</summary>

![Comparison dashboard with two example export paths](screenshots/Dashboard.png)

</details>

1. **Get the Windows build.** Verify the [release files](BUILD.md#verify-a-download). Run Setup for an installed copy or extract the entire portable ZIP into a writable folder. Both include the required runtimes. Windows may warn about unsigned executables.
2. **Bring two matching exports.** Drop the older folder on **A** and the newer one on **B**. Two matching `raw_files` directories are a good starting point. Packed SDF archives require separate extraction. The game and its assets are not included.
3. **Choose Game Files → Estimate size → Start comparison.** Check folder coverage first. If you omitted audio on one side, those files can appear as additions or removals. Disable incremental mode for a fresh hash if files may have retained their size and timestamps.
4. **Open a history entry.** Search for a file or inspect Analysis. Follow linked definitions and review the underlying evidence before sharing an interpretation.

**Already using .rejuice?** Back up your workspace. For an installed copy, use **Update .rejuice** in Setup. Extract Portable into a fresh folder. If your history appears empty, check **Workspace → Open existing Data folder** before rescanning. Keep portable Data folders separate from program updates. [Workspace guide](docs/README.md#keep-your-history-across-updates)

## What can I investigate?

| Question | Where to start |
| --- | --- |
| Which files were added, removed or changed? | Game Files compares hashes and indexes searchable text, paths and references. |
| Did a talent change directly or through a linked file? | Analysis shows before and after values, linked changes and likely player impact. |
| Which items and blueprints are new? | Explore item names, set associations and source evidence when available. |
| What can a reward contain? | Follow loot tables, groups, item lists and reward links. A weight is not a guaranteed drop rate. |
| When did a value first change or return? | Version history, file watches and the timeline connect multiple comparisons. |
| Can I share just my findings? | Export selected cards, roundups, notes and structured data in Research & Export Studio. |

## Inspect the code

The application runs locally without an account. Python and Tk provide the desktop interface. A .NET reader streams file metadata, hashes and text into local SQLite indexes. Reports open locally in your browser. Workspaces and exported files can contain private paths and source excerpts. Review them before sharing.

- [Feature overview](docs/Overview.md) · [Storage and privacy](PRIVACY.md) · [Security reporting](SECURITY.md)
- [Build and test](BUILD.md) · [Architecture and contributions](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
- [Report an issue or suggest a feature](https://github.com/laurojillian/rejuice/issues/new/choose)

## License and independence

Copyright 2026 .rejuice contributors. Distributed under [GNU GPL version 3 only](LICENSE), without warranty. See [third-party notices and branding](THIRD_PARTY.md).

.rejuice is an independent community project. Ubisoft and Massive Entertainment do not sponsor or endorse it. Game imagery appears in the example screenshots and exported roundup. No game files are bundled with the app. Use only inputs you have permission to access and share.
