# .rejuice – The Division 2 Game Data Analysis Suite

**Current Version: 0.9.6 – Community Beta**

### Portable snapshots

Open **Snapshots** to import one build or compare two .rjuice files without the original export folders. Export each side of a saved Game Files comparison separately. Community contains structured definitions, links and rewards. Standard adds the file inventory, Research adds definition text and technical fields, and Full Text includes every indexed text section. See the [user guide](README.md#portable-snapshots) for coverage, storage and sharing limits.

### Local game icons

Schematic reports now read each icon from its own export. The item list, the before and after comparison, and the Export Studio preview use locally resolved images. Keep the images folder with each build.

### Open Source Release

The Windows installer and portable edition share a public build recipe, synthetic tests and a versioned source tree. Choose your export folders explicitly on first launch.

### What changed in 0.9.1

The folder icon uses minus and plus for removed and added files. Select any history row to see its counts and source labels. The installer and the portable build keep separate workspaces by default. When folder coverage differs, review the warning before treating missing files as patch changes.

I've been working on a project called **.rejuice**, a dedicated data mining and game file analysis tool for The Division 2.

I thought you might be interested in it, especially if you're already working with extracted game files, investigating upcoming content, analyzing balancing changes or researching loot tables and reward systems.

The main idea behind .rejuice is to automate a significant portion of the manual work involved in data mining The Division 2.

Whenever Ubisoft releases a new update, PTS build, hotfix or season, there are potentially millions of files to compare. Finding meaningful changes manually can be extremely time-consuming, particularly when information is distributed across multiple interconnected files.

.rejuice is designed to make that entire process considerably easier, faster and more accessible.

The application runs entirely locally on your computer.

- No cloud processing
- No external database
- No account required
- No telemetry
- No internet connection required for analysis
- No interaction with the running game
- No modification of original game files

Game data is processed and stored locally. Updates can check public GitHub releases on demand or daily or weekly with your permission. Automatic downloads are optional. Installation remains manual.

---

## 1. Complete Game File Comparison

The core functionality of .rejuice is the ability to compare two different extracted versions of The Division 2.

For example, you could compare:

- PTS versus Official Release
- Previous Season versus Current Season
- Pre-Patch versus Post-Patch
- Before and after a hotfix
- Two completely different game versions
- Different PTS iterations

You simply select two extracted directories.

**Version A — Previous Build**
**Version B — Latest Build**

.rejuice recursively scans both directories and creates a searchable local database.

Each file is classified into one of the following categories:

- **Unchanged** – Identical content in both versions.
- **Changed** – The file exists in both versions but its content has changed.
- **A Only** – The file only exists in the earlier version.
- **B Only** – The file only exists in the newer version.
- **Unresolved** – Files that could not be processed correctly.

The comparison uses SHA-256 hashes to identify content differences.

You can compare complete extracted game directories or individual folders, depending on what you're interested in researching.

Supported export directories include:

- Raw Files
- Images
- Materials
- Models
- Sounds

Binary files are included in the comparison, although detailed content analysis depends on the individual file format.

---

## 2. Advanced Game File Search

Once the game files have been indexed, .rejuice provides a dedicated search engine for the extracted data.

You can search for:

- File names
- File paths
- Internal item names
- Talent names
- Text content
- Keywords
- Unique identifiers (UIDs)
- File references
- SHA-256 hashes
- Specific file extensions

Search results can be filtered by version, directory, file type and change status.

For example, you could search for **Afterburn**, restrict the results to changed files and immediately investigate which definitions were modified between the PTS and the official release.

You can also compare text files side by side, inspect individual lines and navigate between related definitions.

Frequently used searches and filter combinations can be saved for future investigations.

---

## 3. Automatic Balance Change Detection

This is personally one of my favorite features.

.rejuice can automatically identify and visualize balancing changes across supported game definitions, including:

- Gear Sets
- Brand Sets
- Named Items
- Exotic Equipment
- Weapons
- Weapon Talents
- Gear Talents
- Attributes
- Prototype Schematics
- Linked Gameplay Modifiers

Instead of manually comparing hundreds of lines of internal configuration data, .rejuice extracts recognized gameplay values and presents them in a readable comparison.

### Example – Afterburn

During my comparison between the Year 8 Season 4 PTS and the official Spearfall release, .rejuice identified the following changes to the Afterburn talent.

**Afterburn – Loaded for Bear**

| Attribute | PTS | Live | Change |
|---|---:|---:|---:|
| Weapon Damage per Stack | 13% | 85% | +72 pp |
| Maximum Stacks | 30 | 20 | −10 |
| PvP Damage per Stack | 25% | 25% | Unchanged |
| PvP Maximum Stacks | 20 | 20 | Unchanged |

The theoretical maximum damage contribution at full stacks changed accordingly.

- **PTS:** 30 × 13% = 390%
- **Live:** 20 × 85% = 1,700%

This is a theoretical calculation based on the extracted values. Actual damage can depend on additional gameplay mechanics.

.rejuice also distinguishes between standard gameplay values and recognized PvP-specific overrides.

Other supported values include:

- Damage modifiers
- Critical hit modifiers
- Stack limits
- Effect durations
- Cooldowns
- Effect radii
- Percentage-based bonuses
- Backpack talent modifiers
- Status effect values

Where supported, .rejuice automatically converts internal decimal values into readable percentages and displays the differences using comparison charts.

---

## 4. Automatic Detection of Linked File Changes

One of the biggest challenges in Division 2 data mining is that an item's main definition doesn't necessarily contain all its gameplay values.

A gear set might reference a talent, which references another modifier, which contains the actual numerical values.

This means that a gear set can appear completely unchanged when comparing its primary definition, even though its gameplay behavior has changed significantly.

.rejuice can identify supported relationships between these files and highlight indirect changes.

For example:

**Hunter's Fury**

- Gear Set Definition → Unchanged
- Linked Talent → Apex Predator
- Disorient Radius → Changed
- Previous Value → 5 meters
- New Value → 10 meters

.rejuice can associate that change with the corresponding gear set.

You can also explore incoming and outgoing references through an interactive relationship graph.

This makes it considerably easier to understand how different game definitions interact with each other.

---

## 5. Player Impact Analysis

Another feature I've implemented is called **Player Impact**.

The purpose of this feature is to explain what a technical change could actually mean for players.

For example, imagine an item classification changing from:

`Brand_U`

to:

`Named_Brand_U`

For most players, that information alone doesn't explain much.

.rejuice can investigate the associated classifications and supported loot filters to determine whether the change affects the item's eligibility for certain reward or loot categories.

Depending on the available evidence, .rejuice can identify potential implications for:

- Loot pool eligibility
- Item classification
- Gear Set membership
- Named Item recognition
- Reward eligibility
- Crafting requirements
- Talent behavior
- Gameplay balancing

The system distinguishes between verified configuration changes, expected behavior, possible effects and changes whose gameplay consequences remain unclear.

This is particularly useful when investigating undocumented changes or internal adjustments that aren't immediately visible in-game.

---

## 6. Patch Intelligence

Patch Intelligence automatically organizes detected changes into meaningful categories.

These include:

- Balance Changes
- New Content
- Key Changes
- Loot and Reward Changes
- Recurring Flags
- Presentation Changes
- Technical Changes
- Linked Changes

.rejuice can also assign review priorities to help identify potentially important findings.

### Priority Levels

- **Critical** – Potential major talent reworks.
- **High** – Significant balancing and equipment changes.
- **Medium** – Rewards, activities and NPC-related changes.
- **Low** – Minor presentation-related adjustments.
- **Technical** – Internal flags and configuration changes.

Recognized balance changes can also be classified as:

- Buff
- Nerf
- Mixed
- Changed

### Official Patch Notes Comparison

You can import official patch notes and compare supported statements against the actual extracted game data.

.rejuice can identify:

- Changes that match the supplied patch notes.
- Values that differ from the announced changes.
- Changes mentioned without verifiable numerical values.
- Potentially undocumented changes.
- Changes that cannot be verified through the available files.

This could be particularly interesting when investigating potential **shadow buffs, shadow nerfs or undocumented gameplay adjustments**.

Of course, server-side changes may never appear in the client files, so individual findings still require verification.

---

## 7. Advanced Loot & Reward Analysis

.rejuice includes a dedicated **Loot Explorer** for investigating the game's loot distribution and reward systems.

The system can analyze supported relationships between:

- Loot Tables
- Loot Groups
- Reward Groups
- Item Pools
- Item Tags
- Inclusion Filters
- Exclusion Filters
- Quality Restrictions
- Difficulty Conditions
- Reward Definitions
- Individual Loot Weights

You can investigate how an item is connected to different loot sources and compare those relationships between game versions.

For example, you could research whether a particular item:

- Has been added to a loot pool.
- Has been removed from a loot pool.
- Is excluded by a specific filter.
- Is eligible for a particular cache.
- Is associated with a specific activity.
- Has received changes to its configured loot weight.
- Is referenced by a new reward definition.

The system also distinguishes between the probability of rolling a loot group and the probability of receiving a specific item from that group.

A 100% chance to roll a reward group does not automatically guarantee a particular item.

Wherever possible, .rejuice provides the underlying source evidence so you can verify the findings yourself.

---

## 8. Blueprint & Schematic Analysis

.rejuice originally started as a specialized tool for analyzing Prototype Schematics, so this is another area with dedicated functionality.

### Blueprint Analysis

For supported blueprints, .rejuice can identify:

- Blueprint Name
- Crafted Item
- Gear Set or Brand Set
- Associated Equipment
- Crafting Requirements
- Required Item Ownership
- Acquisition Sources
- Season Reward References
- Cache Eligibility
- Changes between individual versions

For example, if a new blueprint appears for a particular gear piece, .rejuice can follow its references to determine which item it creates and which Gear Set or Brand Set it belongs to.

Where reliable evidence is available, .rejuice can also identify acquisition sources such as:

- Seasonal Reward Tracks
- Reconstructed Caches
- Descent-related loot pools
- Supported Season Journey rewards

### Prototype Schematic Analysis

The application can compare:

- Schematic layouts
- Individual attributes
- Attribute assignments
- Attribute values
- Expertise-related information
- Added or removed effects
- Modified references
- Structural changes

This makes it much easier to investigate changes affecting the Prototype equipment system across different updates.

---

## 9. New Content Discovery

Whenever a new game update is released, .rejuice can automatically identify newly introduced definitions.

This can include:

- Exotic Weapons
- Exotic Gear
- Named Items
- Gear Sets
- Brand Sets
- Talents
- Blueprints
- Schematics
- Cosmetics
- Apparel
- NPCs
- Bounties
- Event-related definitions
- Reward definitions
- Internal gameplay configurations

This is particularly interesting when researching upcoming seasonal content, future events or previously undiscovered additions.

A newly introduced definition is treated as evidence that the content exists in that particular export. Its actual release or availability in-game still needs confirmation.

---

## 10. NPC & Bounty Intelligence

.rejuice can investigate newly discovered NPCs and bounty definitions and follow available references to associated rewards.

Depending on the information contained in the game files, you can inspect:

- NPC names
- Internal identifiers
- Bounty names
- Activity descriptions
- Difficulty-related rewards
- Associated loot tables
- Reward groups
- Reward conditions
- Configured reward weights
- Related event definitions

This allows you to investigate newly introduced encounters and their potential rewards before or during an event.

The application provides source references wherever possible, allowing you to distinguish between confirmed configuration data and potential interpretations.

---

## 11. Cosmetic & Image Explorer

If the corresponding image files have been extracted, .rejuice can automatically resolve supported cosmetic and item-related image references.

This includes:

- Apparel items
- Outfits
- Cosmetic bundles
- Masks
- Weapon skins
- Gear appearances
- Talent icons
- Equipment icons
- Preview textures

You can inspect images directly inside the application, compare available images between versions, zoom in, pan around and open the original extracted image.

This is especially useful when investigating upcoming apparel events or unreleased cosmetics.

---

## 12. Version History & Timeline

.rejuice maintains a persistent local version history.

Every completed Game Files analysis can be added to a chronological timeline.

For example:

- Year 8 Season 4 PTS
- Year 8 Season 4 – Spearfall
- Year 8 Season 4.1 – Polar Light
- Subsequent Hotfixes
- Future Seasonal Updates

You can compare different points in time, including versions that aren't directly consecutive.

The timeline allows you to investigate:

- When an item first appeared in your exports.
- When a talent was modified.
- How individual values evolved.
- Whether a previous adjustment was reverted.
- Whether content disappeared and later returned.
- Which definitions remained unchanged across multiple updates.

Supported numerical values can also be visualized through historical charts.

### Watchlist

You can create your own watchlist for:

- Specific Items
- Talents
- Schematics
- Gear Sets
- Internal Identifiers
- Individual Files
- Categories
- Tags
- File Paths

When a new version is analyzed, .rejuice can highlight changes affecting your watched entries.

This is particularly useful if you're regularly researching a specific part of the game.

---

## 13. Research & Export Studio

One of the latest major additions is the **Research & Export Studio**.

This feature is designed to make it easier for data miners, content creators, Wiki maintainers and community members to organize and share their findings.

### Advanced Research Filters

You can combine multiple search criteria, including:

- Item Type
- Change Status
- Player Impact
- Buffs and Nerfs
- PvE or PvP Context
- Loot Source
- Season
- First Appearance
- Expertise
- Gear Set
- Priority
- Internal Identifiers

You can save frequently used filters and select multiple findings across different search results.

### Visual Change Cards

.rejuice can automatically generate shareable PNG graphics containing:

- Item or Talent Name
- Original Game Icon
- Gear Set or Brand Set
- Previous Values
- New Values
- Numerical Differences
- Percentage Point Changes
- Comparison Bars
- Player Impact
- Compared Game Versions
- Custom Branding
- Custom Watermarks

There are currently two primary layouts.

**Detail Cards**

A dedicated graphic explaining the changes to an individual item, talent or game definition.

**Roundup Cards**

A combined graphic summarizing multiple changes, such as several Gear Set adjustments introduced in the same update.

Supported layouts include:

- 16:9 Landscape
- 4:5 Portrait
- Custom Resolutions
- Up to 4K Resolution
- Batch PNG Exports
- ZIP Archives

This makes it possible to create visual patch notes directly from the analyzed game data.

### Additional Export Formats

- JSON
- CSV
- Excel (XLSX)
- Markdown
- HTML
- PNG
- Discord-ready summaries
- Reddit-ready patch notes

The application can also compare existing local Wiki datasets against extracted game definitions and highlight potentially outdated, missing or inconsistent information.

All exports are generated locally.

---

## 14. Performance & Database Management

The Division 2 can contain several million extracted files, so performance and storage management have been major development priorities.

### Incremental Indexing

.rejuice can reuse previously indexed information when the file path, size and modification timestamp match an earlier scan.

Unchanged files can reuse their existing hashes and indexed text, considerably reducing unnecessary file processing.

A complete rehash is also available for situations where file timestamps may have been preserved despite changes.

### Additional Performance Features

- Configurable reader thread count
- Configurable memory budget
- Optimized SQLite databases
- Automatic duplicate detection for indexed text
- Compressed definition storage
- Pause and Resume
- Interrupted scan recovery
- Estimated remaining time
- Pre-scan disk space estimation
- Local database compression
- Database backup and restoration
- Saved scan profiles
- Drag & Drop support
- Keyboard shortcuts
- Favorites

Older comparison indexes can be compressed to reclaim disk space and restored when needed.

### Real-World Performance Test

These figures come from the earlier 0.9.0 indexing run on the Year 8 Season 4 PTS and Spearfall exports. They are a reference for sizing a scan.

The test included both complete `raw_files` directories.

| Benchmark | Result |
|---|---:|
| Total Files | 4,512,152 |
| Total Source Data | 110.51 GB |
| Reused Files | 4,512,126 |
| Files Requiring Fresh Reading | 26 |
| Incremental Indexing Time | 8 min 37 sec |
| File Index Size | 6.57 GB |
| Analyzed Game Definitions | 134,847 |
| Changed File Paths | 165,925 |
| Newly Added File Paths | 5,738 |
| Removed File Paths | 2,192 |
| Read Errors | 0 |

The previous and newly generated analysis results were also compared to verify that the optimized processing produced identical definition data.

Naturally, performance depends on your hardware, storage device, export size and whether an existing index is available.

A completely fresh scan will generally take longer.

---

## 15. What You'll Need

.rejuice is currently distributed as a standalone Windows application.

### System Requirements

- 64-bit Windows
- Sufficient local storage
- Your own extracted Division 2 game files

There are two available versions:

**Portable Edition**

Simply extract the ZIP archive and launch `Rejuice.exe`.

**Installer Edition**

Run Rejuice-0.9.6-Setup-Win64.exe to install for your Windows account. To update an installed copy, close .rejuice, confirm the detected folder and click Update .rejuice. For new installations, Setup suggests C:\Program Files\Rejuice. Enter a different path or use Browse to choose the exact new or empty program folder. Windows may request permission to install there. The Start menu and desktop shortcuts are both selected by default. Your saved comparisons stay in place. The installed app stores its data in %LOCALAPPDATA%\Rejuice\Data, outside the program folder. You can reopen a previous Data folder from Workspace. The portable app uses its own Data folder unless you link one.

The application includes its required runtimes and dependencies.

You don't need to install Python or manually configure additional libraries.

The free space needed for indexes depends on your files. Use Estimate size before scanning.

### Game File Extraction

.rejuice currently works with already extracted game files.

Use your own extracted folders. Start with two matching raw_files folders or two complete exports.

Direct SDF archive support is currently outside the implemented feature set.

If you're primarily interested in gameplay changes, balancing, items and loot tables, you can leave the audio files out of both exports to save a considerable amount of disk space.

I would recommend keeping the following folders where available:

- `raw_files`
- `images`
- `materials`
- `models`

The `raw_files` directory is the most important one for gameplay analysis. The `images` directory is particularly useful for cosmetic previews and visual exports.

---

## 16. Current Development Status

**.rejuice 0.9.6 – Community Beta**

The application is already functional and has been tested against real Division 2 exports containing millions of files.

The following checks span the 0.9 beta series.

- Automated regression tests
- Full-scale game file indexing
- Incremental indexing verification
- Database integrity checks
- Interrupted scan recovery tests
- Backup and restoration tests
- Automated desktop interface tests
- PNG and spreadsheet export tests
- Standalone Windows application tests
- Portable and installer package verification

The next major milestone is **Version 1.0 – Stable Release**.

Before reaching that milestone, I'd like to gather feedback from other people who are actively involved in Division 2 data mining and test the application across different computers, export structures and game versions.

---

## 17. Potential Future Features

There are several additional features I'm considering for future versions.

- Direct SDF archive analysis
- 3D model viewer
- Audio Explorer
- Custom analysis rules
- Community-developed plugins
- Additional game-specific data parsers
- More advanced loot probability calculations
- Expanded historical analysis
- Optional local AI-assisted interpretation

These are potential future developments and aren't included in the current beta.

---

## Why I'm Building .rejuice

Ultimately, my goal is to create a comprehensive research environment specifically designed for The Division 2 data mining community.

I want to make it possible to go from a completely new game update to a structured, searchable and visually understandable overview of everything that has changed.

Ideally, whenever a new update becomes available, the workflow would be relatively simple.

1. Download the latest game update.
2. Extract the game files.
3. Open .rejuice.
4. Select the previous and current exports.
5. Start the comparison.
6. Review automatically detected changes.
7. Investigate interesting findings and their supporting references.
8. Compare the results against official patch notes.
9. Export the findings as graphics, spreadsheets or community posts.
10. Add the new version to the historical timeline.

Everything remains under your control, and every supported finding can be investigated further using the available source evidence.

The most important thing to remember is that extracted client data doesn't always represent actual live-game behavior. Server-side configurations, event activation, hidden conditions and unreleased content can all affect the final outcome.

.rejuice is designed to help investigate those differences while keeping the underlying evidence accessible.

I'd be really interested in hearing your thoughts on it, especially from a data miner's perspective.

If you're interested, I can send you the current Community Beta so you can test it with your own extracted game files.

I'd particularly appreciate feedback on features you would find useful, anything that's currently missing, and whether .rejuice could simplify your existing data mining workflow.

**.rejuice – The Division 2 Game Data Analysis Suite**
*Community Beta 0.9.6 | Windows x64 | Local analysis | Optional updates | English*
