"""Headless unit tests for the Platinum read-only desktop GUI helpers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dedup.cli import run_scan
from dedup.gui import (
    build_scan_config_from_inputs,
    export_report_by_format,
    format_group_file_rows,
    format_summary_line,
    parse_comma_list,
)


def test_parse_comma_list() -> None:
    assert parse_comma_list(".git, node_modules , , .venv") == (
        ".git",
        "node_modules",
        ".venv",
    )
    assert parse_comma_list("   ") == ()


def test_build_scan_config_from_inputs_and_validation(tmp_path: Path) -> None:
    cfg = build_scan_config_from_inputs(
        str(tmp_path),
        exclude_raw=".git, build",
        ignore_raw="*.tmp, logs/*.log",
        min_size_raw="0",
        symlink_policy="follow",
        verify_bytes=False,
        recommend_strategy="oldest",
    )
    assert cfg.root == tmp_path
    assert cfg.exclude_dirs == (".git", "build")
    assert cfg.ignore_patterns == ("*.tmp", "logs/*.log")
    assert cfg.min_size == 0
    assert cfg.follow_symlinks is True
    assert cfg.verify_bytes is False
    assert cfg.recommend_strategy == "oldest"

    with pytest.raises(ValueError, match="choose a directory"):
        build_scan_config_from_inputs("   ")
    with pytest.raises(ValueError, match="whole number"):
        build_scan_config_from_inputs(str(tmp_path), min_size_raw="abc")
    with pytest.raises(ValueError, match="0 or greater"):
        build_scan_config_from_inputs(str(tmp_path), min_size_raw="-5")


def test_gui_formatting_and_export_helpers(tmp_path: Path) -> None:
    (tmp_path / "keep.txt").write_bytes(b"gui duplicate payload")
    sub = tmp_path / "nested"
    sub.mkdir()
    (sub / "copy.txt").write_bytes(b"gui duplicate payload")

    cfg = build_scan_config_from_inputs(
        str(tmp_path),
        recommend_strategy="shortest-path",
    )
    report = run_scan(cfg)

    summary = format_summary_line(report)
    assert "1 duplicate groups" in summary
    assert "Reclaimable:" in summary

    rows = format_group_file_rows(report.groups[0], report.root)
    assert ("KEEP", "keep.txt") in rows
    assert ("REVIEW", "nested/copy.txt") in rows

    out_dir = tmp_path / "exports"
    assert export_report_by_format(report, out_dir / "r.txt") == "text"
    assert export_report_by_format(report, out_dir / "r.json") == "json"
    assert export_report_by_format(report, out_dir / "r.csv") == "csv"
    assert export_report_by_format(report, out_dir / "r.html") == "html"

    parsed = json.loads((out_dir / "r.json").read_text(encoding="utf-8"))
    assert parsed["summary"]["duplicate_groups"] == 1
    assert "<!DOCTYPE html>" in (out_dir / "r.html").read_text(encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported export extension"):
        export_report_by_format(report, out_dir / "r.xml")
