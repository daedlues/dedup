"""Human-readable reporting and structured CSV/JSON exporters."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, TextIO

from .models import ScanReport


def format_bytes(num_bytes: int) -> str:
    """Format a byte count using binary IEC units (B, KiB, MiB, ...)."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KiB", "MiB", "GiB", "TiB", "PiB"):
        value /= 1024.0
        if value < 1024.0 or unit == "PiB":
            return f"{value:.2f} {unit}"
    return f"{num_bytes} B"


def _display_path(path: Path, root: Path) -> str:
    """Render path relative to root when possible for cleaner human reports."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def render_text_report(report: ScanReport) -> str:
    """Render a human-readable summary of duplicate groups and warnings."""
    lines: list[str] = [
        "Duplicate File Report",
        "=====================",
        f"Root: {report.root}",
        (
            f"Files scanned: {report.stats.files_scanned} "
            f"(skipped: {report.stats.files_skipped})"
        ),
        (
            f"Duplicate groups: {len(report.groups)} "
            f"({report.total_duplicate_files} redundant files)"
        ),
        (
            f"Estimated reclaimable space: "
            f"{format_bytes(report.total_reclaimable_bytes)} "
            f"({report.total_reclaimable_bytes:,} bytes)"
        ),
        f"Scan duration: {report.stats.duration_seconds:.3f}s",
        "",
    ]

    if not report.groups:
        lines.append("No duplicate files found.")
    else:
        for index, group in enumerate(report.groups, start=1):
            status = "byte-verified" if group.verified else "hash-matched"
            lines.append(
                f"Group {index}: {len(group.files)} files | "
                f"{format_bytes(group.size)} each | "
                f"{format_bytes(group.reclaimable_bytes)} reclaimable "
                f"[{status}]"
            )
            lines.append(f"  SHA-256: {group.sha256}")
            for file_path in group.files:
                lines.append(f"  - {_display_path(file_path, report.root)}")
            lines.append("")

    if report.warnings:
        lines.append(f"Warnings ({len(report.warnings)}):")
        for warning in report.warnings:
            lines.append(f"  - [{warning.stage}] {warning.path}: {warning.message}")
        lines.append("")

    lines.append("Read-only scan complete. No files were modified or deleted.")
    return "\n".join(lines) + "\n"


def report_to_dict(report: ScanReport) -> dict[str, Any]:
    """Convert a ScanReport into a JSON-serializable dictionary."""
    return {
        "root": str(report.root),
        "read_only": True,
        "summary": {
            "files_scanned": report.stats.files_scanned,
            "files_skipped": report.stats.files_skipped,
            "bytes_scanned": report.stats.bytes_scanned,
            "candidate_groups": report.stats.candidate_groups,
            "duplicate_groups": len(report.groups),
            "redundant_files": report.total_duplicate_files,
            "total_reclaimable_bytes": report.total_reclaimable_bytes,
            "duration_seconds": round(report.stats.duration_seconds, 6),
        },
        "groups": [
            {
                "group_id": index,
                "size_bytes": group.size,
                "reclaimable_bytes": group.reclaimable_bytes,
                "sha256": group.sha256,
                "verified": group.verified,
                "files": [str(path) for path in group.files],
            }
            for index, group in enumerate(report.groups, start=1)
        ],
        "warnings": [
            {
                "path": str(warning.path),
                "stage": warning.stage,
                "message": warning.message,
            }
            for warning in report.warnings
        ],
    }


def export_json(report: ScanReport, destination: TextIO | Path) -> None:
    """Write a ScanReport as formatted JSON to a stream or file path."""
    payload = json.dumps(report_to_dict(report), indent=2) + "\n"
    if isinstance(destination, Path):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(payload, encoding="utf-8")
    else:
        destination.write(payload)


def export_csv(report: ScanReport, destination: TextIO | Path) -> None:
    """Write duplicate groups as flat CSV rows to a stream or file path."""
    header = [
        "group_id",
        "size_bytes",
        "reclaimable_bytes",
        "sha256",
        "verified",
        "path",
    ]

    def _write_rows(stream: TextIO) -> None:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        for index, group in enumerate(report.groups, start=1):
            for file_path in group.files:
                writer.writerow(
                    [
                        index,
                        group.size,
                        group.reclaimable_bytes,
                        group.sha256,
                        str(group.verified).lower(),
                        str(file_path),
                    ]
                )

    if isinstance(destination, Path):
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8", newline="") as handle:
            _write_rows(handle)
    else:
        _write_rows(destination)
