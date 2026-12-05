"""Command-line interface and scan pipeline orchestration for dedup."""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from .hashing import find_duplicates
from .models import ScanConfig, ScanReport, ScanStats
from .reports import export_csv, export_json, format_bytes, render_text_report
from .scanner import discover_files, group_by_size


def run_scan(
    config: ScanConfig,
    *,
    show_progress: bool = False,
    progress_stream: TextIO | None = None,
) -> ScanReport:
    """Execute the full read-only duplicate detection pipeline."""
    start = time.perf_counter()
    stream = progress_stream if show_progress else None

    def on_discover(count: int) -> None:
        if stream is not None:
            stream.write(f"\rDiscovering files... {count} found")
            stream.flush()

    def on_hash(done: int, total: int) -> None:
        if stream is not None and total > 0:
            stream.write(f"\rFingerprinting candidates... {done}/{total}")
            stream.flush()

    discovery = discover_files(config, progress_callback=on_discover)
    size_groups = group_by_size(discovery.entries)
    groups, hash_warnings = find_duplicates(
        size_groups,
        config,
        progress_callback=on_hash,
    )

    if stream is not None:
        stream.write("\r" + " " * 60 + "\r")
        stream.flush()

    duration = time.perf_counter() - start
    all_warnings = tuple(discovery.warnings + hash_warnings)
    stats = ScanStats(
        files_scanned=len(discovery.entries),
        files_skipped=discovery.files_skipped,
        bytes_scanned=sum(entry.size for entry in discovery.entries),
        candidate_groups=len(size_groups),
        duration_seconds=duration,
    )
    return ScanReport(
        root=config.root.resolve(),
        groups=tuple(groups),
        warnings=all_warnings,
        stats=stats,
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the dedup CLI."""
    parser = argparse.ArgumentParser(
        prog="dedup",
        description=(
            "Read-only duplicate file finder. Scans a directory recursively, "
            "identifies content-identical files, and reports reclaimable space "
            "without modifying or deleting any files."
        ),
    )
    parser.add_argument(
        "directory",
        type=Path,
        help="Source directory to scan recursively (read-only).",
    )
    parser.add_argument(
        "-e",
        "--exclude",
        action="append",
        default=[],
        metavar="DIR",
        help=(
            "Directory name or relative path to exclude "
            "(may be specified multiple times)."
        ),
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json", "csv"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        metavar="PATH",
        help="Write the report to PATH instead of standard output.",
    )
    parser.add_argument(
        "--min-size",
        type=int,
        default=1,
        metavar="BYTES",
        help=(
            "Minimum file size in bytes to include "
            "(default: 1; pass 0 to include empty files)."
        ),
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip byte-for-byte verification after SHA-256 matching.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=65536,
        metavar="BYTES",
        help="Read buffer size in bytes for hashing/comparison (default: 65536).",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable progress indicator output on stderr.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning a POSIX exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.min_size < 0:
        parser.error("--min-size must be 0 or greater")
    if args.chunk_size <= 0:
        parser.error("--chunk-size must be a positive integer")

    config = ScanConfig(
        root=args.directory,
        exclude_dirs=tuple(args.exclude),
        min_size=args.min_size,
        follow_symlinks=False,
        verify_bytes=not args.no_verify,
        chunk_size=args.chunk_size,
    )

    show_progress = (not args.no_progress) and sys.stderr.isatty()

    try:
        report = run_scan(
            config,
            show_progress=show_progress,
            progress_stream=sys.stderr,
        )
    except (FileNotFoundError, NotADirectoryError, PermissionError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        if args.format == "text":
            rendered = render_text_report(report)
            if args.output is not None:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(rendered, encoding="utf-8")
            else:
                sys.stdout.write(rendered)
        elif args.format == "json":
            export_json(report, args.output if args.output is not None else sys.stdout)
        elif args.format == "csv":
            export_csv(report, args.output if args.output is not None else sys.stdout)
    except OSError as exc:
        print(f"Error writing output: {exc}", file=sys.stderr)
        return 1

    if args.output is not None:
        print(
            f"Wrote {args.format} report to {args.output} "
            f"({len(report.groups)} duplicate groups, "
            f"{format_bytes(report.total_reclaimable_bytes)} reclaimable).",
            file=sys.stderr,
        )

    return 0
