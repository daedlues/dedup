# dedup — Read-Only Duplicate File Finder

A strictly **read-only** Python CLI and desktop GUI tool that recursively scans a folder, identifies content-identical files (even with different names), and reports duplicate groups and estimated reclaimable space.

> **Safety guarantee:** `dedup` never deletes, moves, renames, or modifies any files. It only reads file metadata and contents to generate reports and advisory recommendations.

## Features

- **Content-based detection:** Matches identical files regardless of filename, and never treats same-name files with different contents as duplicates.
- **Multi-stage pipeline:** Size pre-filtering -> 4 KiB prefix hash -> chunked SHA-256 -> byte-for-byte verification (enabled by default).
- **Fault-tolerant scanning:** Unreadable files/directories, broken symlinks, and permission errors are recorded as warnings without crashing.
- **Directory exclusions & glob ignore patterns:** Exclude folders by name or relative path (`--exclude`), ignore files/paths via glob patterns (`--ignore`, `--ignore-file`).
- **Symlink & hard-link safe:** Skips symlinks by default (`--symlinks skip`), or follows them safely with cycle detection (`--symlinks follow`); deduplicates hard links sharing `(st_dev, st_ino)`.
- **Multiple output formats:** Human-readable text, JSON, CSV, and self-contained HTML (`--format text|json|csv|html`).
- **Non-destructive recommendations:** Advisory `KEEP` / `REVIEW` suggestions (`--recommend oldest|newest|shortest-path`) without ever deleting anything.
- **Read-only desktop GUI:** Built-in `tkinter` reviewer (`dedup-gui` or `python -m dedup.gui`) for inspecting duplicate groups and exporting reports.
- **Zero runtime dependencies:** Uses only the Python `>=3.10` standard library.

## Setup

```bash
cd ~/Projects/dedup

python3 -m venv .venv
source .venv/bin/activate

python -m pip install -e ".[dev]"
```

## CLI Usage

Run via `dedup` or `python -m dedup`:

```bash
# Human-readable report
dedup /path/to/folder

# Exclude folders and ignore glob patterns
dedup /path/to/folder --exclude .git --exclude node_modules --ignore "*.tmp" --ignore "logs/*.log"

# Load ignore patterns from a file (e.g. .dedupignore)
dedup /path/to/folder --ignore-file .dedupignore

# Follow symbolic links safely (with cycle detection)
dedup /path/to/folder --symlinks follow

# Export standalone HTML report with non-destructive keep/review recommendations
dedup /path/to/folder --recommend shortest-path --format html --output report.html

# Export JSON or CSV to a file
dedup /path/to/folder --format json --output duplicates.json
dedup /path/to/folder --format csv --output duplicates.csv

# Include 0-byte (empty) files
dedup /path/to/folder --min-size 0
```

### CLI Options

| Flag | Default | Description |
| --- | --- | --- |
| `directory` | *(required)* | Source directory to scan recursively (read-only). |
| `-e`, `--exclude DIR` | *(none)* | Directory name or relative path to exclude (repeatable). |
| `-i`, `--ignore PATTERN` | *(none)* | Glob pattern for files or relative paths to ignore (repeatable). |
| `--ignore-file PATH` | *(none)* | Load additional glob ignore patterns from `PATH` (one per line). |
| `--symlinks` | `skip` | Symbolic-link policy: `skip` or `follow` (with cycle detection). |
| `-f`, `--format` | `text` | Output format: `text`, `json`, `csv`, or `html`. |
| `--recommend` | `none` | Non-destructive keep/review strategy: `none`, `oldest`, `newest`, `shortest-path`. |
| `-o`, `--output PATH` | stdout | Write report to `PATH` instead of stdout. |
| `--min-size BYTES` | `1` | Minimum file size in bytes (`0` includes empty files). |
| `--no-verify` | `false` | Skip byte-for-byte verification after SHA-256 match. |
| `--chunk-size BYTES` | `65536` | Read buffer size in bytes. |
| `--no-progress` | `false` | Disable stderr progress indicator. |

## Desktop GUI (Read-Only Reviewer)

Launch the Tkinter desktop reviewer to inspect duplicate groups interactively and export reports:

```bash
dedup-gui /path/to/folder
# or
python -m dedup.gui /path/to/folder
```

## Development

```bash
pytest -v
ruff check src tests
```
