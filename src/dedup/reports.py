"""Human-readable reporting and structured CSV/JSON/HTML exporters."""

from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any, TextIO

from .models import DuplicateGroup, ScanReport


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


def _file_recommendation_label(group: DuplicateGroup, file_path: Path) -> str:
    """Return 'keep', 'review', or '' for a file in a duplicate group."""
    if group.recommendation is None:
        return ""
    return "keep" if file_path == group.recommendation.keep else "review"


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
            if group.recommendation is not None:
                lines.append(
                    f"  Recommendation ({group.recommendation.strategy}): "
                    f"{group.recommendation.reason}"
                )
            for file_path in group.files:
                label = _file_recommendation_label(group, file_path)
                tag = f"[{label.upper()}] " if label else ""
                lines.append(f"  - {tag}{_display_path(file_path, report.root)}")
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
    groups_payload: list[dict[str, Any]] = []
    for index, group in enumerate(report.groups, start=1):
        entry: dict[str, Any] = {
            "group_id": index,
            "size_bytes": group.size,
            "reclaimable_bytes": group.reclaimable_bytes,
            "sha256": group.sha256,
            "verified": group.verified,
            "files": [str(path) for path in group.files],
        }
        if group.recommendation is not None:
            entry["recommendation"] = {
                "strategy": group.recommendation.strategy,
                "keep": str(group.recommendation.keep),
                "review_candidates": [
                    str(path) for path in group.recommendation.review_candidates
                ],
                "reason": group.recommendation.reason,
            }
        groups_payload.append(entry)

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
        "groups": groups_payload,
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
    has_recommendations = any(
        group.recommendation is not None for group in report.groups
    )
    header = [
        "group_id",
        "size_bytes",
        "reclaimable_bytes",
        "sha256",
        "verified",
        "path",
    ]
    if has_recommendations:
        header.append("recommendation")

    def _write_rows(stream: TextIO) -> None:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        for index, group in enumerate(report.groups, start=1):
            for file_path in group.files:
                row = [
                    index,
                    group.size,
                    group.reclaimable_bytes,
                    group.sha256,
                    str(group.verified).lower(),
                    str(file_path),
                ]
                if has_recommendations:
                    row.append(_file_recommendation_label(group, file_path))
                writer.writerow(row)

    if isinstance(destination, Path):
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", encoding="utf-8", newline="") as handle:
            _write_rows(handle)
    else:
        _write_rows(destination)


def render_html_report(report: ScanReport) -> str:
    """Render a self-contained, zero-dependency HTML5 duplicate report."""
    esc = html.escape
    root_escaped = esc(str(report.root), quote=True)

    group_sections: list[str] = []
    if not report.groups:
        group_sections.append(
            '<section class="card empty-state">'
            "<p>No duplicate files found.</p>"
            "</section>"
        )
    else:
        for index, group in enumerate(report.groups, start=1):
            status = "byte-verified" if group.verified else "hash-matched"
            rec_html = ""
            if group.recommendation is not None:
                rec_html = (
                    '<div class="rec-note">'
                    f"<strong>Recommendation ({esc(group.recommendation.strategy)}):"
                    f"</strong> {esc(group.recommendation.reason)}"
                    "</div>"
                )
            file_items: list[str] = []
            for file_path in group.files:
                label = _file_recommendation_label(group, file_path)
                badge = ""
                if label == "keep":
                    badge = '<span class="badge badge-keep">KEEP</span> '
                elif label == "review":
                    badge = '<span class="badge badge-review">REVIEW</span> '
                rel_display = esc(_display_path(file_path, report.root))
                full_display = esc(str(file_path), quote=True)
                file_items.append(
                    f'<li title="{full_display}">{badge}<code>{rel_display}</code></li>'
                )

            group_sections.append(
                '<section class="card group">'
                '<div class="group-header">'
                f"<h2>Group {index}</h2>"
                '<div class="group-meta">'
                f"<span>{len(group.files)} files</span>"
                f"<span>{esc(format_bytes(group.size))} each</span>"
                f"<span><strong>{esc(format_bytes(group.reclaimable_bytes))}</strong>"
                " reclaimable</span>"
                f'<span class="badge badge-status">{esc(status)}</span>'
                "</div>"
                "</div>"
                f'<div class="hash">SHA-256: <code>{esc(group.sha256)}</code></div>'
                f"{rec_html}"
                f'<ul class="file-list">{"".join(file_items)}</ul>'
                "</section>"
            )

    warnings_html = ""
    if report.warnings:
        warning_items = "".join(
            "<li>"
            f'<span class="badge badge-warn">{esc(w.stage)}</span> '
            f"<code>{esc(str(w.path))}</code>: {esc(w.message)}"
            "</li>"
            for w in report.warnings
        )
        warnings_html = (
            '<section class="card warnings">'
            f"<h2>Warnings ({len(report.warnings)})</h2>"
            f"<ul>{warning_items}</ul>"
            "</section>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Duplicate File Report - {root_escaped}</title>
  <style>
    :root {{
      --bg: #f8fafc;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --border: #e2e8f0;
      --accent: #2563eb;
      --keep-bg: #dcfce7;
      --keep-fg: #166534;
      --review-bg: #fef3c7;
      --review-fg: #92400e;
      --warn-bg: #fee2e2;
      --warn-fg: #991b1b;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0f172a;
        --card: #1e293b;
        --text: #f1f5f9;
        --muted: #94a3b8;
        --border: #334155;
        --accent: #60a5fa;
        --keep-bg: #14532d;
        --keep-fg: #bbf7d0;
        --review-bg: #78350f;
        --review-fg: #fde68a;
        --warn-bg: #7f1d1d;
        --warn-fg: #fecaca;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 2rem 1rem;
    }}
    main {{ max-width: 960px; margin: 0 auto; }}
    h1 {{ margin: 0 0 0.25rem; font-size: 1.75rem; }}
    h2 {{ margin: 0; font-size: 1.15rem; }}
    .subtitle {{ color: var(--muted); margin-bottom: 1rem; word-break: break-all; }}
    .banner {{
      background: var(--card);
      border: 1px solid var(--border);
      border-left: 4px solid var(--accent);
      padding: 0.75rem 1rem;
      border-radius: 6px;
      margin-bottom: 1.5rem;
      font-size: 0.95rem;
    }}
    .stats {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 0.75rem;
      margin-bottom: 1.5rem;
    }}
    .stat {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.9rem 1rem;
    }}
    .stat-label {{ font-size: 0.8rem; color: var(--muted); text-transform: uppercase; }}
    .stat-value {{ font-size: 1.25rem; font-weight: 600; margin-top: 0.2rem; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 1rem 1.25rem;
      margin-bottom: 1rem;
    }}
    .group-header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
      margin-bottom: 0.5rem;
    }}
    .group-meta {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      font-size: 0.9rem;
      color: var(--muted);
      align-items: center;
    }}
    .hash {{
      font-size: 0.82rem;
      color: var(--muted);
      margin-bottom: 0.5rem;
      word-break: break-all;
    }}
    .rec-note {{
      font-size: 0.88rem;
      color: var(--muted);
      margin-bottom: 0.6rem;
    }}
    .file-list {{
      list-style: none;
      padding: 0;
      margin: 0;
    }}
    .file-list li {{
      padding: 0.3rem 0;
      border-top: 1px solid var(--border);
      word-break: break-all;
    }}
    .badge {{
      display: inline-block;
      padding: 0.1rem 0.45rem;
      border-radius: 4px;
      font-size: 0.75rem;
      font-weight: 600;
    }}
    .badge-keep {{ background: var(--keep-bg); color: var(--keep-fg); }}
    .badge-review {{ background: var(--review-bg); color: var(--review-fg); }}
    .badge-warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .badge-status {{ background: var(--border); color: var(--text); }}
    .warnings ul {{ margin: 0.5rem 0 0; padding-left: 1.25rem; }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.9em;
    }}
  </style>
</head>
<body>
  <main>
    <h1>Duplicate File Report</h1>
    <div class="subtitle">Root: <code>{root_escaped}</code></div>
    <div class="banner">
      <strong>Read-only scan:</strong> No files were modified, moved, or deleted.
      Review duplicate groups independently before taking any manual action.
    </div>
    <div class="stats">
      <div class="stat">
        <div class="stat-label">Files Scanned</div>
        <div class="stat-value">{report.stats.files_scanned:,}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Duplicate Groups</div>
        <div class="stat-value">
          {len(report.groups):,} ({report.total_duplicate_files:,} redundant)
        </div>
      </div>
      <div class="stat">
        <div class="stat-label">Reclaimable Space</div>
        <div class="stat-value">
          {esc(format_bytes(report.total_reclaimable_bytes))}
        </div>
      </div>
      <div class="stat">
        <div class="stat-label">Scan Duration</div>
        <div class="stat-value">{report.stats.duration_seconds:.3f}s</div>
      </div>
    </div>
    {"".join(group_sections)}
    {warnings_html}
  </main>
</body>
</html>
"""


def export_html(report: ScanReport, destination: TextIO | Path) -> None:
    """Write a standalone HTML report to a stream or file path."""
    payload = render_html_report(report)
    if isinstance(destination, Path):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(payload, encoding="utf-8")
    else:
        destination.write(payload)
