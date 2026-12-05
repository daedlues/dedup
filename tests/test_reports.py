"""Unit tests for text reporting and JSON/CSV exporters."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from dedup.models import (
    DuplicateGroup,
    GroupRecommendation,
    ScanReport,
    ScanStats,
    ScanWarning,
)
from dedup.reports import (
    export_csv,
    export_html,
    export_json,
    format_bytes,
    render_html_report,
    render_text_report,
)


def _sample_report(root: Path) -> ScanReport:
    group = DuplicateGroup(
        size=2048,
        sha256="a" * 64,
        files=(root / "dir a" / "file,1.txt", root / "copy.txt"),
        verified=True,
    )
    warning = ScanWarning(
        path=root / "secret.txt",
        stage="hash",
        message="Permission denied",
    )
    stats = ScanStats(
        files_scanned=5,
        files_skipped=1,
        bytes_scanned=8192,
        candidate_groups=1,
        duration_seconds=0.1234,
    )
    return ScanReport(
        root=root,
        groups=(group,),
        warnings=(warning,),
        stats=stats,
    )


def test_format_bytes() -> None:
    assert format_bytes(0) == "0 B"
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024) == "1.00 KiB"
    assert format_bytes(1024 * 1024 * 2) == "2.00 MiB"


def test_render_text_report_with_duplicates_and_warnings(tmp_path: Path) -> None:
    report = _sample_report(tmp_path)
    text = render_text_report(report)

    assert "Duplicate File Report" in text
    assert "Duplicate groups: 1 (1 redundant files)" in text
    assert "2.00 KiB (2,048 bytes)" in text
    assert "byte-verified" in text
    assert "copy.txt" in text
    assert "Warnings (1):" in text
    assert "Permission denied" in text
    assert "No files were modified or deleted." in text


def test_render_text_report_no_duplicates(tmp_path: Path) -> None:
    empty = ScanReport(
        root=tmp_path,
        groups=(),
        warnings=(),
        stats=ScanStats(
            files_scanned=2,
            files_skipped=0,
            bytes_scanned=100,
            candidate_groups=0,
            duration_seconds=0.01,
        ),
    )
    text = render_text_report(empty)
    assert "No duplicate files found." in text


def test_export_json_round_trip(tmp_path: Path) -> None:
    report = _sample_report(tmp_path)
    out_file = tmp_path / "out" / "report.json"
    export_json(report, out_file)

    parsed = json.loads(out_file.read_text(encoding="utf-8"))
    assert parsed["read_only"] is True
    assert parsed["summary"]["duplicate_groups"] == 1
    assert parsed["summary"]["total_reclaimable_bytes"] == 2048
    assert len(parsed["groups"]) == 1
    assert parsed["groups"][0]["verified"] is True
    assert len(parsed["warnings"]) == 1


def test_export_csv_handles_commas_and_spaces(tmp_path: Path) -> None:
    report = _sample_report(tmp_path)
    buffer = io.StringIO()
    export_csv(report, buffer)

    rows = list(csv.reader(io.StringIO(buffer.getvalue())))
    assert rows[0] == [
        "group_id",
        "size_bytes",
        "reclaimable_bytes",
        "sha256",
        "verified",
        "path",
    ]
    assert len(rows) == 3
    assert rows[1][0] == "1"
    assert rows[1][1] == "2048"
    assert rows[1][4] == "true"
    assert rows[1][5].endswith("file,1.txt")


def test_reports_include_recommendations_and_html_escapes_special_chars(
    tmp_path: Path,
) -> None:
    keep_file = tmp_path / "keep.txt"
    weird_file = tmp_path / "<script>alert(1)</script>.txt"
    rec = GroupRecommendation(
        strategy="shortest-path",
        keep=keep_file,
        review_candidates=(weird_file,),
        reason="Shortest relative path depth and length",
    )
    group = DuplicateGroup(
        size=128,
        sha256="c" * 64,
        files=(keep_file, weird_file),
        verified=True,
        recommendation=rec,
    )
    report = ScanReport(
        root=tmp_path,
        groups=(group,),
        warnings=(),
        stats=ScanStats(
            files_scanned=2,
            files_skipped=0,
            bytes_scanned=256,
            candidate_groups=1,
            duration_seconds=0.02,
        ),
    )

    text = render_text_report(report)
    assert "[KEEP] keep.txt" in text
    assert "[REVIEW]" in text

    json_buf = io.StringIO()
    export_json(report, json_buf)
    parsed = json.loads(json_buf.getvalue())
    assert parsed["groups"][0]["recommendation"]["strategy"] == "shortest-path"
    assert parsed["groups"][0]["recommendation"]["keep"] == str(keep_file)

    csv_buf = io.StringIO()
    export_csv(report, csv_buf)
    rows = list(csv.reader(io.StringIO(csv_buf.getvalue())))
    assert rows[0][-1] == "recommendation"
    assert rows[1][-1] == "keep"
    assert rows[2][-1] == "review"

    html_doc = render_html_report(report)
    assert "<!DOCTYPE html>" in html_doc
    assert "badge-keep" in html_doc
    assert "badge-review" in html_doc
    assert "<script>alert(1)</script>" not in html_doc
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_doc

    html_out = tmp_path / "report.html"
    export_html(report, html_out)
    assert html_out.read_text(encoding="utf-8") == html_doc
