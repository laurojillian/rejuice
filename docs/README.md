# .rejuice 0.9.6
**Game Files Inspector for The Division 2 · Windows x64 · Community Beta**

Compare two extracted builds, trace a changed value to its source and review its likely effect on players. The app runs offline. It needs no account, service or game client. It never writes to the selected source folders.

## Portable snapshots

Open **Snapshots** beside the History controls, even in an empty workspace. A snapshot holds one build. The library works offline with no local game installation or extracted files.

| Edition | What you can inspect |
| --- | --- |
| Community | Analyzed definitions, selected numeric fields, IDs, dependency links, resolved loot and blueprints |
| Standard | Everything in Community plus every indexed relative path, byte size, file type and available SHA-256 |
| Research | Everything in Standard plus timestamps, technical fields, icon and sprite references and indexed text for analyzed definitions |
| Full Text | Everything in Research plus the remaining indexed text, including large documents stored in sections |

**Create a file.** Choose **Export build** and select a saved Game Files comparison. Restore archived indexes under **Versions & storage** first. The first export can build the analysis cache. Choose A or B, edit the shared label, pick the edition and click **Save .rjuice**. Use a new filename. Repeat for the other side if needed. The snapshot reflects the saved scan, including any gaps or reused hashes. It never needs a fresh scan of the original folders.

**Open or compare.** Click **Import .rjuice** and review the build label, edition and size. Import only trusted files. Select A alone to browse or select B to compare. Click **Search** to list results. Select a row for **Overview**, **Links**, **Loot & rewards** or **Source** where available. Use **Swap** to reverse the comparison. The A and B selectors show the first seven characters of each package checksum to distinguish builds.

- **Definitions** searches names, categories, IDs and paths. Numeric changes use selected single-root gameplay definitions and skip ambiguous fields. PP means percentage points. Values describe configuration. Confirm live behavior separately.
- **Files** compares paths by file content hash. A missing hash appears as Unknown for matching paths. A move can appear as A only and B only. Compare similar extraction coverage to avoid mistaking skipped folders for changes.
- **Loot & rewards** compares the structured reward data for each path, including resolved links. This can change when a referenced file changes. Search for a set name, blueprint, shared list or reward field. Check the original file status under Definitions.
- **Indexed text** searches for a literal phrase inside individual indexed sections. It can take longer on large packages. Source shows a first match and the section number. Type a section number starting at 1 and click **Go** to inspect another block. Use the arrows in the detail pane to page within longer results.
- Mixed editions use shared search capabilities. For example, Community plus Research supports definitions and rewards. Research plus Full Text searches the text of analyzed definitions. A standalone snapshot has its own browser. It does not activate the original scan, timeline, interactive Analysis or Export Studio.

**Storage and sharing.** Keep the original .rjuice files separately. The app builds disposable local SQLite caches under Data/PortableSnapshots. Allow several times the package size and extra temporary space. **Remove A** deletes only the selected cache after confirmation. Identical packages reuse the same cache. Workspace backups exclude these caches.

The binary format has a versioned header, bounded compressed blocks, record counts and a SHA-256 checksum. The checksum detects damage. It cannot establish authorship. Packages contain no original media, workspace configuration, absolute scan roots, personal notes or comparison history. Your label, relative paths and fields can identify private content. Research and Full Text carry game text and may include sensitive strings from indexed sources. Packages are unencrypted. Review content and permissions before sharing.

## Choose a Windows build

- **Setup** — Run `Rejuice-0.9.6-Setup-Win64.exe`. For a first installation the suggested program folder is `C:\Program Files\Rejuice`. Type a different local path or click **Browse** to select the exact folder. Use a new or empty folder for a first installation. Windows may ask for administrator approval to install program files. For installation without elevation, choose a writable folder outside Program Files. Setup places `Rejuice.exe` directly inside it. The Start menu and desktop shortcuts are both selected by default. Clear either option if you prefer, then click **Install .rejuice**. Changing the program location leaves your existing workspace in place.
- **Portable** — Extract the entire ZIP into a new writable local folder and open `Rejuice.exe`. Keep the `_rejuice` folder next to it. Copying the executable alone will not work.

Both editions include the runtimes and reader. Neither includes game files, personal indexes or saved comparisons. The executables are unsigned. Compare the SHA-256 digest with the supplied checksum list before installing.

## Updating an installed copy

1. Finish any active work, back up your workspace and close .rejuice. Start Setup. Check the displayed version and program folder, especially if you have several installations.
2. Setup checks the folder passed by the app, running copies, the last saved location, Start menu and desktop shortcuts, and common Program Files locations. The installer recognizes both Rejuice and .rejuice folders. If a custom installation predates saved locations and has no shortcut, click **Browse** and choose its existing program folder once.
3. Click **Update .rejuice**. Approve Windows permission requests for protected folders. Existing shortcut choices are respected. **Repair .rejuice** restores the same version. Installing over a newer version is blocked.
4. Setup verifies and stages the package, replaces changed program files and publishes the executable last. Files outside the package remain untouched. If a file is locked, close the app and retry. Setup attempts to restore replaced files on failure. If Windows interrupts the process, rerun the same installer. Keep any recovery folder mentioned in an error.

A valid installed copy needs its original Rejuice.exe, installed.flag and bundled reader. Portable folders and unrelated nonempty folders are excluded. Your installed workspace, linked workspace selection, settings and databases remain in place.

## Update Manager

1. On first launch choose **Keep offline** or **Enable checks**. Closing that prompt keeps automatic checks off. **Updates → Check for updates now** works either way. No account is needed for either action.
2. Set daily or weekly checks while the app is running. **Include Community Beta releases** defaults on in 0.x. Turn it off to wait for regular releases starting with 1.0. Both channels receive regular releases. **Skip this version** suppresses automatic notifications for one tag. Manual checks still show it. **Remind me later** postpones the next automatic check for a day.
3. **Download Setup** or **Download Portable** saves the matching package to Windows Downloads. Automatic downloading is a separate opt-in for scheduled checks. Manual checks always wait for your download click. Downloads require a local folder that supports the Windows Internet security marker. Use **View on GitHub** if unavailable.
4. The app checks the GitHub asset size and SHA-256, then checks the saved file. It also matches the public GitHub attestation record to the file, repository, tag and release workflow. This metadata check relies on GitHub over HTTPS. For independent cryptographic verification use **Verify signature** with an authenticated GitHub CLI installed under Program Files, or [verify from the command line](../BUILD.md#verify-a-download).
5. Back up your workspace. **Open Downloads** lets you start Setup yourself or extract Portable into a fresh folder. After a successful CLI signature check the installed edition can also start Setup with your confirmation. Installation never starts automatically. Close .rejuice before clicking **Update .rejuice**. See [Updating an installed copy](#updating-an-installed-copy).

Opening Updates makes no request by itself. Offline analysis continues if GitHub is unreachable. Versions before 0.9.4 need a manual download to upgrade. See [privacy](../PRIVACY.md) for request details.

## Keep your history across updates

| Edition | Default workspace |
| --- | --- |
| Installed | `%LOCALAPPDATA%\Rejuice\Data` |
| Portable | `Data` beside `Rejuice.exe` |

**Workspace** shows the actual path. A folder you linked manually takes priority over the default. The installed edition keeps that preference between versions. Keep `installed.flag` in the program folder.

1. Before updating, close other instances and use **Workspace → Back up workspace**. Keep the ZIP private. Back up your original extracted folders separately.
2. Open the installed edition. If you already have a workspace at the default path, saved comparisons appear in **History**. Select one to check the source labels, counts and index.
3. For an older or portable installation, choose **Workspace → Open existing Data folder** and select the whole original Data directory. To work on a copy, use **Restore trusted backup to a new folder** instead. Never merge individual database files from two workspaces.
4. If a linked drive is unavailable, reconnect it or choose another existing Data folder. Cancel leaves the link unchanged. If history looks empty, check the active path and clear history filters before rescanning.

Earlier 0.9 databases, index packs and backups keep their internal file names for compatibility. Avoid renaming them. Browser presets may be tied to the local file location. Existing reports retain their original contents until regenerated.

To remove the installed program, close it, verify your backup and remove the program folder and shortcuts. This per-user setup uses folder installation. Keep the separate workspace. For a portable copy, move or back up its Data folder first.

## First comparison

1. Set **A** to the earlier build and **B** to the later build. Drop two matching `raw_files` folders on the input fields or use **Detect exports**. For textures, models and other media, select equivalent season folders. Packed SDF archives require extraction first.
2. Check the detected folder order. An omitted directory can look like thousands of removals. The coverage warning compares known top-level folders. It cannot prove two exports are complete.
3. Select **Game Files** and **Estimate size**. Indexes, cached analysis and backups need additional local storage. **Incremental** reuses files by path, size and modification time. Disable it for fresh hashes if timestamps may have been preserved.
4. Choose **Start comparison**. Keep the source folders unchanged. Use **Pause** or **Recovery** if necessary. After the inventory phase a cancelled Game Files scan can keep a local checkpoint.
5. Select a row in **History**. The header shows the selected comparison. **Added** means present only in B, **removed** means present only in A. An unavailable or unreadable file needs separate review.

## Research and export

- **Search index** searches file paths, indexed text, references and hashes. Binary contents are compared by hash. Keep the originals for media previews.
- **Analysis** groups balance changes, new definitions, linked changes, blueprints, rewards and loot. Player impact explains likely consequences. Configuration alone cannot establish live availability, server settings or actual drop rates.
- **Versions & storage** manages version history, watched entries and compressed indexes. Restore a packed index before searching it.
- **Research & Export Studio** prepares graphics, roundups, structured data and drafts locally. Check private paths, source excerpts, notes and filenames before sharing an export. Nothing is posted automatically.

See [Feature overview](Overview.md) for examples and [Desktop guide](Community-Beta.txt) for recovery, limits and shortcuts.

## Local game icons

Keep the matching images and sprite metadata in their original export folders. For a typical export the structure is as follows.

```text
Season/
  raw_files/
    hunter/game system data/juice/item/
    hunter/ui/spritesheets/
  images/
    baked/ui/spritesheets/
```

- **Schematics / Item folder** reads each layout's direct icon or the exact sprite ID and coordinates in its referenced .spritesheet.decompiled file. Both sides resolve separately. Open a row to compare different previews. The list shows B, or A for a removed layout.
- **Game Files** uses the matching index and local textures for Analysis, Images, balance charts and Export Studio. Choose **All definitions** in Studio to include unchanged schematics. Open Studio from a selected definition to include its preview even when that entry has no changes.
- A generic sprite can be the correct icon for several kinds of schematic. Single-channel red masks are rendered white with transparent backgrounds. A missing, ambiguous or unreadable image may leave a row without an icon. Studio uses initials on cards if no image is available.
- Saved HTML reports include resolved images and can be reopened offline. Existing reports retain their original contents. To refresh a Schematics report, use **Reuse sources**, check the profile and start a new comparison. For an existing Game Files comparison, reopen **Export Studio** from Analysis. If you added sprite metadata to raw_files after indexing, run a new comparison to index it.

## Changes in 0.9.2

This open source release uses a .NET 10 reader and starts with empty export fields in a fresh workspace. See the [public repository](https://github.com/laurojillian/rejuice) for source, license information and build instructions.

## Changes in 0.9.1

The Revision folder icon and custom wordmark appear in the launcher, installer and reports. The Ridgeline header follows the selected comparison. Installed workspaces persist outside the program folder. An unavailable linked workspace now prompts for reconnection. Mismatched source coverage prompts for review before a full comparison.

## Local check

Run `Rejuice.exe --self-test`. The app uses temporary synthetic data and writes `Rejuice-Self-Test.json` under `%LOCALAPPDATA%\Rejuice` for installed copies or next to the portable executable. It checks indexing, analysis, search, images, reports and a backup round trip. Keep diagnostic files private.

This is an independent community project. It is not affiliated with Ubisoft or Massive Entertainment.
