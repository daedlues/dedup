"""Unit tests for non-destructive keep/review recommendations."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from dedup.models import DuplicateGroup
from dedup.recommend import apply_recommendations, recommend_for_group


def _make_group(files: tuple[Path, ...]) -> DuplicateGroup:
    return DuplicateGroup(
        size=10,
        sha256="b" * 64,
        files=files,
        verified=True,
    )


def test_recommend_oldest_and_newest(tmp_path: Path) -> None:
    older = tmp_path / "b_older.txt"
    newer = tmp_path / "a_newer.txt"
    older.write_bytes(b"0123456789")
    newer.write_bytes(b"0123456789")
    os.utime(older, (1_000_000, 1_000_000))
    os.utime(newer, (2_000_000, 2_000_000))

    group = _make_group((newer, older))

    rec_oldest = recommend_for_group(group, "oldest", tmp_path)
    assert rec_oldest is not None
    assert rec_oldest.keep == older
    assert rec_oldest.review_candidates == (newer,)

    rec_newest = recommend_for_group(group, "newest", tmp_path)
    assert rec_newest is not None
    assert rec_newest.keep == newer
    assert rec_newest.review_candidates == (older,)


def test_recommend_shortest_path(tmp_path: Path) -> None:
    deep = tmp_path / "a" / "b" / "file.txt"
    deep.parent.mkdir(parents=True)
    deep.write_bytes(b"0123456789")
    shallow = tmp_path / "file.txt"
    shallow.write_bytes(b"0123456789")

    group = _make_group((deep, shallow))
    updated = apply_recommendations([group], "shortest-path", tmp_path)

    assert updated[0].recommendation is not None
    assert updated[0].recommendation.keep == shallow
    assert updated[0].recommendation.review_candidates == (deep,)


def test_recommend_none_and_invalid_strategy(tmp_path: Path) -> None:
    f1 = tmp_path / "1.txt"
    f2 = tmp_path / "2.txt"
    f1.write_bytes(b"0123456789")
    f2.write_bytes(b"0123456789")
    group = _make_group((f1, f2))

    assert apply_recommendations([group], "none", tmp_path) == [group]

    with pytest.raises(ValueError, match="Unknown recommendation strategy"):
        apply_recommendations([group], "delete-all", tmp_path)
