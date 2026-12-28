# Portable snapshot format, revision 1

A .rjuice file describes one indexed build. The writer and importer live in [snapshots.py](../src/snapshots.py). [Synthetic tests](../tests/test_snapshots.py) cover all four editions, including multi-section documents and damaged packages.

## Envelope

All integers use little-endian byte order. JSON uses UTF-8. Start with eight magic bytes `52 4A 55 49 43 45 00 01`. Each frame starts with a one-byte ASCII tag and an unsigned 32-bit payload length. The stream ends with a raw 32-byte SHA-256 of every preceding byte, including magic and frame headers. Reject trailing bytes. This checksum detects corruption. It carries no signature.

| Order | Tag | Payload | Editions |
| --- | --- | --- | --- |
| 1 | H | One JSON object with label, tier, parser version string and indexed file count | All |
| 2 | O | Zstandard block of definition records | All |
| 3 | E | Zstandard block of dependency records | All |
| 4 | R | Zstandard block of structured rewards | All |
| 5 | F | Zstandard block of binary inventory records | Standard and above |
| 6 | D | One document section with its original zlib payload | Research and Full Text |
| 7 | Z | One JSON object counting records in each enabled section | All |

A data tag may repeat. Empty sections have zero records and no frames. The footer keys in frame order are `objects`, `edges`, `rewards`, `files` and `texts`. Omit keys for unsupported sections. The last count is the number of text sections, including one per ordinary document. The header key `parser` identifies the original scan, which can predate the exporter. Edition names are case-sensitive.

## Records

O, E and R use newline-terminated JSON arrays. Each record fits in one block.

- O contains relative path, display name, category, UID, hexadecimal file SHA-256, named numeric fields and a technical object. A numeric field holds a three-element array containing the raw decimal string, a percentage flag and a one-based line number. Technical fields are empty below Research.
- E contains relative source path, link kind, target ID or reference, and source line.
- R contains relative path, display name, category and structured data. A file can contain multiple rewards. Preserve their order. The browser groups them by path for comparison.
- F contains a NUL-terminated UTF-8 relative path, unsigned 64-bit size, one byte of type and 32 raw file digest bytes. Research and Full Text append a signed 64-bit scan timestamp in .NET ticks. T denotes indexed text, B binary or empty, L large binary, P hash only and ! unreadable. Ignore the digest on unreadable entries.
- D starts with the 32-byte original file digest, unsigned 32-bit zero-based section number and a one-byte final flag (0 or 1). The rest is zlib-compressed UTF-8 text. Sections for each digest are consecutive. The original file digest identifies content before text decoding and encoding conversion. Shared documents appear once.

## Reader boundaries

Treat imported strings as data. Never evaluate them, open a path from a record or execute contributed database statements. The app builds fresh SQLite tables inside a private staging directory. A successful import publishes the cache under the package digest. Unknown revisions, invalid paths, wrong counts, incomplete sections and corrupt checksums fail the import. The initial limits include a 4 KiB header, 32 MiB decoded Zstandard blocks, 48 MiB decoded text sections and 50 million records per section type. See the implementation for disk and aggregate limits.

Keep the original packages for future imports. The locally generated cache is disposable. [User guide](README.md#portable-snapshots) · [Privacy](../PRIVACY.md#portable-snapshots)
