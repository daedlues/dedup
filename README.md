# dedup

**dedup** is a read-only duplicate file finder for the command line and desktop. It scans a folder recursively, groups files with identical contents—even when they have different names—and estimates how much disk space you could reclaim.

By design, `dedup` never deletes, moves, renames, or modifies your files. It only reads them so you can safely review duplicate groups before deciding what to clean up on your own.

## Features

- **Matches by content, not filename:** Finds identical copies regardless of file name and ignores files that merely share the same name with different contents.
- **Read-only and safe:** Never alters your files; unreadable folders or files are reported as warnings without stopping the scan.
- **Flexible filtering:** Skip specific folders, ignore files matching wildcard patterns, load ignore lists from a file, or control whether symbolic links are followed.
- **Helpful reports:** View results directly in your terminal or export them as standalone HTML, JSON, or CSV files.
- **Advisory recommendations:** Optionally mark one copy to keep and others to review based on oldest file, newest file, or shortest path.
- **Desktop reviewer included:** Inspect duplicate groups and export reports from a simple built-in window if you prefer a visual interface.

## Requirements

- Python 3.10 or newer
- No third-party packages required (uses only the Python standard library; `tkinter` is needed only for the desktop interface)

## Installation

Clone or download the repository, then install `dedup` with `pip`:

```bash
git clone <repository-url>
cd dedup
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

After installation, both `dedup` (command-line tool) and `dedup-gui` (desktop reviewer) are available in your terminal. You can also run them as modules with `python -m dedup` and `python -m dedup.gui`.

## Quick Start

Scan a folder and print a human-readable report:

```bash
dedup /path/to/folder
```

Or launch the read-only desktop reviewer:

```bash
dedup-gui /path/to/folder
```

## Examples

Exclude specific folders and ignore temporary files:

```bash
dedup ~/Documents --exclude .git --exclude node_modules --ignore "*.tmp" --ignore "logs/*.log"
```

Load ignore patterns from a text file (one pattern per line, `#` for comments):

```bash
dedup ~/Documents --ignore-file .dedupignore
```

Generate a standalone HTML report with keep/review recommendations:

```bash
dedup ~/Photos --recommend shortest-path --format html --output duplicates.html
```

Export results to JSON or CSV for spreadsheets or scripts:

```bash
dedup ~/Photos --format json --output duplicates.json
dedup ~/Photos --format csv --output duplicates.csv
```

Include empty (0-byte) files or follow symbolic links safely:

```bash
dedup ~/Projects --min-size 0 --symlinks follow
```

Run `dedup --help` at any time to see all available options and defaults.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
