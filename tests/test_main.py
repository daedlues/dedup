"""End-to-end integration tests for the dedup CLI and read-only guarantees."""

from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from dedup.cli import main


def _populate_fixture_tree(root: Path) -> None:
    (root / "orig.txt").write_bytes(b"identical payload 12345")
    nested = root / "nested"
    nested.mkdir()
    (nested / "renamed_copy.bin").write_bytes(b"identical payload 12345")
    (nested / "orig.txt").write_bytes(b"same name different data")

    ignored = root / "ignored_dir"
    ignored.mkdir()
    (ignored / "should_ignore.txt").write_bytes(b"identical payload 12345")


def _snapshot_tree(root: Path) -> dict[str, tuple[int, bytes]]:
    snapshot: dict[str, tuple[int, bytes]] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = str(path.relative_to(root))
            snapshot[rel] = (path.stat().st_mtime_ns, path.read_bytes())
    return snapshot


def test_cli_text_report_and_read_only_guarantee(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _populate_fixture_tree(tmp_path)
    before = _snapshot_tree(tmp_path)

    exit_code = main([str(tmp_path), "--exclude", "ignored_dir", "--no-progress"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Duplicate groups: 1 (1 redundant files)" in captured.out
    assert "orig.txt" in captured.out
    assert "renamed_copy.bin" in captured.out
    assert "should_ignore.txt" not in captured.out
    assert "No files were modified or deleted." in captured.out

    after = _snapshot_tree(tmp_path)
    assert after == before


def test_cli_json_export_to_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    _populate_fixture_tree(scan_dir)
    json_out = tmp_path / "reports" / "dups.json"

    exit_code = main(
        [
            str(scan_dir),
            "-e",
            "ignored_dir",
            "-f",
            "json",
            "-o",
            str(json_out),
            "--no-progress",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == ""
    assert "Wrote json report" in captured.err

    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert data["summary"]["duplicate_groups"] == 1
    assert data["summary"]["total_reclaimable_bytes"] == len(b"identical payload 12345")
    assert len(data["groups"][0]["files"]) == 2


def test_cli_csv_export_to_stdout(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _populate_fixture_tree(tmp_path)

    exit_code = main(
        [
            str(tmp_path),
            "--exclude",
            "ignored_dir",
            "--format",
            "csv",
            "--no-progress",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    rows = list(csv.reader(io.StringIO(captured.out)))
    assert rows[0][0] == "group_id"
    assert len(rows) == 3  # header + 2 duplicate files


def test_cli_invalid_directory_returns_nonzero(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing = tmp_path / "missing_dir"
    exit_code = main([str(missing)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Error:" in captured.err


def test_module_entrypoint_runs_cleanly(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_bytes(b"hello")
    (tmp_path / "b.txt").write_bytes(b"hello")

    proc = subprocess.run(
        [sys.executable, "-m", "dedup", str(tmp_path), "--no-progress"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "Duplicate groups: 1" in proc.stdout


def test_cli_ignore_patterns_and_ignore_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scan_dir = tmp_path / "scan"
    scan_dir.mkdir()
    (scan_dir / "a.txt").write_bytes(b"same content")
    (scan_dir / "b.tmp").write_bytes(b"same content")
    (scan_dir / "c.bak").write_bytes(b"same content")

    ignore_file = tmp_path / ".dedupignore"
    ignore_file.write_text("*.bak\n", encoding="utf-8")

    exit_code = main(
        [
            str(scan_dir),
            "--ignore",
            "*.tmp",
            "--ignore-file",
            str(ignore_file),
            "--no-progress",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "No duplicate files found." in captured.out


def test_cli_symlinks_follow_detects_external_duplicate(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scan_dir = tmp_path / "scan"
    ext_dir = tmp_path / "ext"
    scan_dir.mkdir()
    ext_dir.mkdir()
    (scan_dir / "a.txt").write_bytes(b"duplicate via link")
    ext_file = ext_dir / "b.txt"
    ext_file.write_bytes(b"duplicate via link")
    (scan_dir / "linked.txt").symlink_to(ext_file)

    exit_code = main([str(scan_dir), "--symlinks", "follow", "--no-progress"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Duplicate groups: 1 (1 redundant files)" in captured.out


def test_cli_html_export_with_recommendations_is_read_only(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    _populate_fixture_tree(scan_dir)
    before = _snapshot_tree(scan_dir)
    html_out = tmp_path / "report.html"

    exit_code = main(
        [
            str(scan_dir),
            "--exclude",
            "ignored_dir",
            "--recommend",
            "shortest-path",
            "--format",
            "html",
            "--output",
            str(html_out),
            "--no-progress",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Wrote html report" in captured.err
    html_text = html_out.read_text(encoding="utf-8")
    assert "Duplicate File Report" in html_text
    assert "badge-keep" in html_text
    assert "badge-review" in html_text
    assert _snapshot_tree(scan_dir) == before
