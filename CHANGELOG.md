# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-04

### Added
- Read-only recursive directory scanner with directory exclusion support (`--exclude`), symlink skipping, hard-link deduplication, and non-fatal warning capture.
- Size-based pre-filtering, 4 KiB prefix hashing, streaming chunked SHA-256 fingerprinting, and byte-for-byte duplicate verification (`--no-verify` to opt out).
- Human-readable text report with reclaimable space estimates, scan duration, and warnings.
- Structured JSON and CSV exporters (`--format json|csv`, `--output PATH`).
- Console script entry point (`dedup`) alongside `python -m dedup`.
- Comprehensive unit and end-to-end integration test suite (including read-only guarantee verification).
