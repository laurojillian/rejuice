# .rejuice 0.9.2
**Game Files Inspector for The Division 2 · Windows x64 · Community Beta**

Compare two extracted builds, trace a changed value to its source and review its likely effect on players. The app runs offline. It needs no account, service or game client. It never writes to the selected source folders.

## Choose a Windows build

- **Setup** — Run `Rejuice-0.9.2-Setup-Win64.exe`. The suggested program folder is `C:\Program Files\Rejuice`. Type a different local path or click **Browse** to select the exact folder. Use a new or empty folder. Windows may ask for administrator approval to install program files. For installation without elevation, choose a writable folder outside Program Files. Setup places `Rejuice.exe` directly inside it. The Start menu and desktop shortcuts are both selected by default. Clear either option if you prefer, then click **Install .rejuice**. Changing the program location leaves your existing workspace in place.
- **Portable** — Extract the entire ZIP into a new writable local folder and open `Rejuice.exe`. Keep the `_rejuice` folder next to it. Copying the executable alone will not work.

Both editions include the runtimes and reader. Neither includes game files, personal indexes or saved comparisons. The executables are unsigned. Compare the SHA-256 digest with the supplied checksum list before installing.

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

## Changes in 0.9.2

This open source release uses a .NET 10 reader and starts with empty export fields in a fresh workspace. See the [public repository](https://github.com/laurojillian/rejuice) for source, license information and build instructions.

## Changes in 0.9.1

The Revision folder icon and custom wordmark appear in the launcher, installer and reports. The Ridgeline header follows the selected comparison. Installed workspaces persist outside the program folder. An unavailable linked workspace now prompts for reconnection. Mismatched source coverage prompts for review before a full comparison.

## Local check

Run `Rejuice.exe --self-test`. The app uses temporary synthetic data and writes `Rejuice-Self-Test.json` under `%LOCALAPPDATA%\Rejuice` for installed copies or next to the portable executable. It checks indexing, analysis, search, images, reports and a backup round trip. Keep diagnostic files private.

This is an independent community project. It is not affiliated with Ubisoft or Massive Entertainment.
