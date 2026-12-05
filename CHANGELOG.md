# Changelog

All notable changes to this project will be documented in this file.

## [0.2.0] - 2026-12-05

### Added
- **Silver:** Glob ignore patterns (`--ignore`, `--ignore-file`) matching filenames and relative paths, plus configurable symbolic-link policy (`--symlinks skip|follow`) with directory symlink cycle detection.
- **Gold:** Standalone, zero-dependency HTML5 report export (`--format html`) with dark/light theme support and strict HTML escaping, plus non-destructive keep/review recommendations (`--recommend oldest|newest|shortest-path`) surfaced across text, JSON, CSV, and HTML outputs.
- **Platinum:** Strictly read-only Tkinter desktop GUI (`dedup-gui` / `python -m dedup.gui`) with background scanning, group inspection, recommendation display, warnings list, and multi-format report export.

## [0.1.0] - 2026-12-04

### Added
- Read-only recursive directory scanner with directory exclusion support (`--exclude`), symlink skipping, hard-link deduplication, and non-fatal warning capture.
- Size-based pre-filtering, 4 KiB prefix hashing, streaming chunked SHA-256 fingerprinting, and byte-for-byte duplicate verification (`--no-verify` to opt out).
- Human-readable text report with reclaimable space estimates, scan duration, and warnings.
- Structured JSON and CSV exporters (`--format json|csv`, `--output PATH`).
- Console script entry point (`dedup`) alongside `python -m dedup`.
- Comprehensive unit and end-to-end integration test suite (including read-only guarantee verification).
