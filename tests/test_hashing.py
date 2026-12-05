"""Unit tests for chunked hashing and byte-for-byte duplicate verification."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import dedup.hashing as hashing
from dedup.hashing import files_are_identical, find_duplicates, hash_file
from dedup.models import ScanConfig
from dedup.scanner import discover_files, group_by_size


def test_identical_content_different_names_detected(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_bytes(b"duplicate payload")
    (tmp_path / "beta.bin").write_bytes(b"duplicate payload")

    config = ScanConfig(root=tmp_path)
    discovery = discover_files(config)
    groups, warnings = find_duplicates(group_by_size(discovery.entries), config)

    assert warnings == []
    assert len(groups) == 1
    assert [p.name for p in groups[0].files] == ["alpha.txt", "beta.bin"]
    assert groups[0].verified is True
    assert groups[0].reclaimable_bytes == len(b"duplicate payload")


def test_same_name_different_content_not_grouped(tmp_path: Path) -> None:
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    (dir_a / "notes.txt").write_bytes(b"content one")
    (dir_b / "notes.txt").write_bytes(b"content two")

    config = ScanConfig(root=tmp_path)
    discovery = discover_files(config)
    groups, warnings = find_duplicates(group_by_size(discovery.entries), config)

    assert warnings == []
    assert groups == []


def test_large_multichunk_files_differing_at_tail_not_grouped(
    tmp_path: Path,
) -> None:
    prefix = b"A" * 100_000
    (tmp_path / "file1.bin").write_bytes(prefix + b"1")
    (tmp_path / "file2.bin").write_bytes(prefix + b"2")
    (tmp_path / "file3.bin").write_bytes(prefix + b"1")

    config = ScanConfig(root=tmp_path, chunk_size=8192)
    discovery = discover_files(config)
    groups, warnings = find_duplicates(group_by_size(discovery.entries), config)

    assert warnings == []
    assert len(groups) == 1
    assert [p.name for p in groups[0].files] == ["file1.bin", "file3.bin"]


def test_verify_bytes_separates_simulated_hash_collision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "x.bin").write_bytes(b"aaaa")
    (tmp_path / "y.bin").write_bytes(b"bbbb")
    (tmp_path / "z.bin").write_bytes(b"aaaa")

    monkeypatch.setattr(hashing, "hash_file", lambda _p, chunk_size=65536: "fakehash")

    config = ScanConfig(root=tmp_path, verify_bytes=True)
    discovery = discover_files(config)
    groups, warnings = find_duplicates(group_by_size(discovery.entries), config)

    assert warnings == []
    assert len(groups) == 1
    assert [p.name for p in groups[0].files] == ["x.bin", "z.bin"]


def test_unreadable_file_during_hashing_warns_without_crashing(
    tmp_path: Path,
) -> None:
    good_a = tmp_path / "a.txt"
    good_b = tmp_path / "b.txt"
    locked = tmp_path / "locked.txt"
    good_a.write_bytes(b"12345")
    good_b.write_bytes(b"12345")
    locked.write_bytes(b"12345")
    locked.chmod(0o000)

    try:
        if os.geteuid() == 0:
            pytest.skip("Root user bypasses chmod 000 permission checks")
        config = ScanConfig(root=tmp_path)
        discovery = discover_files(config)
        groups, warnings = find_duplicates(group_by_size(discovery.entries), config)

        assert len(groups) == 1
        assert [p.name for p in groups[0].files] == ["a.txt", "b.txt"]
        assert len(warnings) == 1
        assert warnings[0].stage == "hash"
        assert warnings[0].path == locked.resolve()
    finally:
        locked.chmod(0o600)


def test_files_are_identical_and_chunk_validation(tmp_path: Path) -> None:
    f1 = tmp_path / "1.bin"
    f2 = tmp_path / "2.bin"
    f3 = tmp_path / "3.bin"
    f1.write_bytes(b"hello world")
    f2.write_bytes(b"hello world")
    f3.write_bytes(b"hello worl!")

    assert files_are_identical(f1, f2, chunk_size=4) is True
    assert files_are_identical(f1, f3, chunk_size=4) is False

    with pytest.raises(ValueError):
        hash_file(f1, chunk_size=0)
    with pytest.raises(ValueError):
        files_are_identical(f1, f2, chunk_size=-1)
