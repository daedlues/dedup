"""Non-destructive keep/review recommendation engine for duplicate groups.

Strictly read-only: recommendations are advisory only and never delete or
modify any files on disk.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from .models import DuplicateGroup, GroupRecommendation

VALID_STRATEGIES = ("none", "oldest", "newest", "shortest-path")


def _safe_mtime_ns(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def _rel_path_key(path: Path, root: Path) -> tuple[int, int, str]:
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = path
    rel_str = rel.as_posix()
    return (len(rel.parts), len(rel_str), rel_str)


def recommend_for_group(
    group: DuplicateGroup,
    strategy: str,
    root: Path,
) -> GroupRecommendation | None:
    """Compute a non-destructive keep/review recommendation for a group."""
    if strategy not in VALID_STRATEGIES:
        raise ValueError(
            f"Unknown recommendation strategy: {strategy!r}. "
            f"Expected one of {VALID_STRATEGIES}."
        )
    if strategy == "none" or len(group.files) < 2:
        return None

    if strategy == "oldest":
        def key_fn(p: Path) -> tuple[int, int, tuple[int, int, str]]:
            mtime = _safe_mtime_ns(p)
            return (1 if mtime is None else 0, mtime or 0, _rel_path_key(p, root))

        keep = min(group.files, key=key_fn)
        reason = "Oldest modification time (tie-broken by shortest path)"
    elif strategy == "newest":
        def key_fn_newest(p: Path) -> tuple[int, int, tuple[int, int, str]]:
            mtime = _safe_mtime_ns(p)
            return (1 if mtime is None else 0, -(mtime or 0), _rel_path_key(p, root))

        keep = min(group.files, key=key_fn_newest)
        reason = "Newest modification time (tie-broken by shortest path)"
    else:  # shortest-path
        keep = min(group.files, key=lambda p: _rel_path_key(p, root))
        reason = "Shortest relative path depth and length"

    review_candidates = tuple(p for p in group.files if p != keep)
    return GroupRecommendation(
        strategy=strategy,
        keep=keep,
        review_candidates=review_candidates,
        reason=reason,
    )


def apply_recommendations(
    groups: Sequence[DuplicateGroup],
    strategy: str,
    root: Path,
) -> list[DuplicateGroup]:
    """Attach non-destructive recommendations to duplicate groups."""
    if strategy not in VALID_STRATEGIES:
        raise ValueError(
            f"Unknown recommendation strategy: {strategy!r}. "
            f"Expected one of {VALID_STRATEGIES}."
        )
    if strategy == "none":
        return list(groups)
    return [
        replace(group, recommendation=recommend_for_group(group, strategy, root))
        for group in groups
    ]
