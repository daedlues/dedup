# dedup — Read-Only Duplicate File Finder

A strictly **read-only** Python CLI tool that recursively scans a folder, identifies content-identical files (even with different names), and reports duplicate groups and estimated reclaimable space.

> **Safety guarantee:** `dedup` never deletes, moves, renames, or modifies any files. It only reads file metadata and contents to generate reports.

## Features

- **Content-based detection:** Matches identical files regardless of filename, and never treats same-name files with different contents as duplicates.
- **Multi-stage pipeline:** Size pre-filtering -> 4 KiB prefix hash -> chunked SHA-256 -> byte-for-byte verification (enabled by default).
- **Fault-tolerant scanning:** Unreadable files/directories and permission errors are recorded as warnings without crashing.
- **Directory exclusions:** Exclude folders by name (e.g., `.git`, `node_modules`) or relative path (e.g., `build/cache`).
- **Symlink & hard-link safe:** Does not follow symlinks by default, and deduplicates hard links sharing `(st_dev, st_ino)` so reclaimable space is not overstated.
- **Multiple output formats:** Human-readable text, JSON, and CSV (to stdout or `--output PATH`).
- **Zero runtime dependencies:** Uses only the Python `>=3.10` standard library.

## Setup

```bash
cd ~/Projects/dedup

python3 -m venv .venv
source .venv/bin/activate

python -m pip install -e ".[dev]"
```

## Usage

Run via `dedup` or `python -m dedup`:

```bash
# Human-readable report
dedup /path/to/folder

# Exclude specific folders
dedup /path/to/folder --exclude .git --exclude node_modules --exclude build/cache

# Export JSON or CSV to a file
dedup /path/to/folder --format json --output duplicates.json
dedup /path/to/folder --format csv --output duplicates.csv

# Include 0-byte (empty) files
dedup /path/to/folder --min-size 0

# Skip byte-for-byte verification for faster scans on very large files
dedup /path/to/folder --no-verify
```

### CLI Options

| Flag | Default | Description |
| --- | --- | --- |
| `directory` | *(required)* | Source directory to scan recursively (read-only). |
| `-e`, `--exclude DIR` | *(none)* | Directory name or relative path to exclude (repeatable). |
| `-f`, `--format` | `text` | Output format: `text`, `json`, or `csv`. |
| `-o`, `--output PATH` | stdout | Write report to `PATH` instead of stdout. |
| `--min-size BYTES` | `1` | Minimum file size in bytes (`0` includes empty files). |
| `--no-verify` | `false` | Skip byte-for-byte verification after SHA-256 match. |
| `--chunk-size BYTES` | `65536` | Read buffer size in bytes. |
| `--no-progress` | `false` | Disable stderr progress indicator. |

## Development

```bash
pytest -v
ruff check src tests
```
