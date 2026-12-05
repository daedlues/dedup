"""Unit tests for read-only discovery and size grouping."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from dedup.models import ScanConfig
from dedup.scanner import discover_files, group_by_size, load_ignore_file


def test_discover_recursive_and_exclude_dirs(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_bytes(b"hello")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.txt").write_bytes(b"hello")

    ignored_by_name = tmp_path / ".git"
    ignored_by_name.mkdir()
    (ignored_by_name / "c.txt").write_bytes(b"hello")

    ignored_by_rel = tmp_path / "build" / "cache"
    ignored_by_rel.mkdir(parents=True)
    (ignored_by_rel / "d.txt").write_bytes(b"hello")
    (tmp_path / "build" / "keep.txt").write_bytes(b"world")

    config = ScanConfig(root=tmp_path, exclude_dirs=(".git", "build/cache"))
    result = discover_files(config)

    found_names = sorted(entry.path.name for entry in result.entries)
    assert found_names == ["a.txt", "b.txt", "keep.txt"]
    assert result.warnings == []


def test_empty_files_skipped_by_default_and_included_when_min_size_zero(
    tmp_path: Path,
) -> None:
    (tmp_path / "empty1.txt").write_bytes(b"")
    (tmp_path / "empty2.txt").write_bytes(b"")
    (tmp_path / "nonempty.txt").write_bytes(b"x")

    default_res = discover_files(ScanConfig(root=tmp_path))
    assert [e.path.name for e in default_res.entries] == ["nonempty.txt"]
    assert default_res.files_skipped == 2

    zero_res = discover_files(ScanConfig(root=tmp_path, min_size=0))
    assert len(zero_res.entries) == 3
    assert zero_res.files_skipped == 0


def test_symlinks_skipped_by_default(tmp_path: Path) -> None:
    target = tmp_path / "real.txt"
    target.write_bytes(b"data")
    link = tmp_path / "link.txt"
    link.symlink_to(target)

    result = discover_files(ScanConfig(root=tmp_path, follow_symlinks=False))
    assert [e.path.name for e in result.entries] == ["real.txt"]
    assert result.files_skipped == 1


def test_hard_links_deduplicated_with_warning(tmp_path: Path) -> None:
    first = tmp_path / "a.txt"
    first.write_bytes(b"same inode content")
    second = tmp_path / "b.txt"
    os.link(first, second)

    result = discover_files(ScanConfig(root=tmp_path))
    assert [e.path.name for e in result.entries] == ["a.txt"]
    assert result.files_skipped == 1
    assert len(result.warnings) == 1
    assert result.warnings[0].path == second.resolve()
    assert "hard link" in result.warnings[0].message.lower()


def test_unreadable_subdirectory_produces_warning_without_crashing(
    tmp_path: Path,
) -> None:
    (tmp_path / "ok.txt").write_bytes(b"ok")
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "secret.txt").write_bytes(b"secret")
    locked.chmod(0o000)

    try:
        if os.geteuid() == 0:
            pytest.skip("Root user bypasses chmod 000 permission checks")
        result = discover_files(ScanConfig(root=tmp_path))
        assert [e.path.name for e in result.entries] == ["ok.txt"]
        assert len(result.warnings) == 1
        assert result.warnings[0].stage == "discover"
        assert result.warnings[0].path == locked.resolve()
    finally:
        locked.chmod(0o700)


def test_group_by_size_discards_unique_sizes(tmp_path: Path) -> None:
    (tmp_path / "one.bin").write_bytes(b"1")
    (tmp_path / "two_a.bin").write_bytes(b"ab")
    (tmp_path / "two_b.bin").write_bytes(b"cd")
    (tmp_path / "three.bin").write_bytes(b"xyz")

    result = discover_files(ScanConfig(root=tmp_path))
    groups = group_by_size(result.entries)

    assert list(groups.keys()) == [2]
    assert sorted(e.path.name for e in groups[2]) == ["two_a.bin", "two_b.bin"]


def test_discover_invalid_root_raises(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        discover_files(ScanConfig(root=missing))

    regular_file = tmp_path / "file.txt"
    regular_file.write_bytes(b"abc")
    with pytest.raises(NotADirectoryError):
        discover_files(ScanConfig(root=regular_file))


def test_ignore_patterns_filter_files_and_dirs(tmp_path: Path) -> None:
    (tmp_path / "keep.txt").write_bytes(b"abc")
    (tmp_path / "scratch.tmp").write_bytes(b"abc")
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "app.log").write_bytes(b"abc")
    (logs / "readme.txt").write_bytes(b"abc")
    cache = tmp_path / "cache_v1"
    cache.mkdir()
    (cache / "inside.txt").write_bytes(b"abc")

    config = ScanConfig(
        root=tmp_path,
        ignore_patterns=("*.tmp", "logs/*.log", "cache_*"),
    )
    result = discover_files(config)

    assert sorted(e.path.name for e in result.entries) == ["keep.txt", "readme.txt"]
    assert result.files_skipped == 2


def test_load_ignore_file_skips_comments_and_blanks(tmp_path: Path) -> None:
    ignore_file = tmp_path / ".dedupignore"
    ignore_file.write_text("# comment\n\n  *.tmp  \nlogs/*.log\n", encoding="utf-8")
    assert load_ignore_file(ignore_file) == ("*.tmp", "logs/*.log")


def test_follow_symlinks_external_file_and_broken_link_warning(tmp_path: Path) -> None:
    scan_dir = tmp_path / "scan"
    ext_dir = tmp_path / "external"
    scan_dir.mkdir()
    ext_dir.mkdir()

    (scan_dir / "local.txt").write_bytes(b"same")
    ext_file = ext_dir / "remote.txt"
    ext_file.write_bytes(b"same")
    (scan_dir / "link_to_remote.txt").symlink_to(ext_file)
    (scan_dir / "broken.txt").symlink_to(ext_dir / "does_not_exist.txt")

    result = discover_files(ScanConfig(root=scan_dir, follow_symlinks=True))
    assert sorted(e.path.name for e in result.entries) == [
        "link_to_remote.txt",
        "local.txt",
    ]
    assert len(result.warnings) == 1
    assert result.warnings[0].stage == "stat"
    assert result.warnings[0].path.name == "broken.txt"


def test_follow_symlinks_detects_directory_cycle(tmp_path: Path) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "file.txt").write_bytes(b"payload")
    (sub / "loop").symlink_to(tmp_path)

    result = discover_files(ScanConfig(root=tmp_path, follow_symlinks=True))
    assert [e.path.name for e in result.entries] == ["file.txt"]
    assert any("symlink cycle" in w.message.lower() for w in result.warnings)
