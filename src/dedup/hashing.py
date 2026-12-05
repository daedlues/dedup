"""Chunked file fingerprinting and byte-for-byte duplicate verification."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from .models import DuplicateGroup, FileEntry, ScanConfig, ScanWarning

PREFIX_BYTES = 4096


def hash_file_prefix(path: Path, prefix_bytes: int = PREFIX_BYTES) -> str:
    """Compute a SHA-256 digest of the first `prefix_bytes` of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        data = handle.read(prefix_bytes)
        digest.update(data)
    return digest.hexdigest()


def hash_file(path: Path, chunk_size: int = 65536) -> str:
    """Compute a full streaming SHA-256 digest using fixed-size chunks."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def files_are_identical(
    path_a: Path,
    path_b: Path,
    chunk_size: int = 65536,
) -> bool:
    """Compare two files byte-for-byte in chunks (strictly read-only)."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    with path_a.open("rb") as handle_a, path_b.open("rb") as handle_b:
        while True:
            chunk_a = handle_a.read(chunk_size)
            chunk_b = handle_b.read(chunk_size)
            if chunk_a != chunk_b:
                return False
            if not chunk_a:
                return True


def _partition_verified(
    entries: list[FileEntry],
    chunk_size: int,
    warnings: list[ScanWarning],
) -> list[list[FileEntry]]:
    """Partition hash-matching files into byte-identical clusters."""
    clusters: list[list[FileEntry]] = []

    for entry in entries:
        placed = False
        for cluster in clusters:
            representative = cluster[0]
            try:
                identical = files_are_identical(
                    representative.path,
                    entry.path,
                    chunk_size=chunk_size,
                )
            except OSError as exc:
                failed = Path(exc.filename) if exc.filename else entry.path
                warnings.append(
                    ScanWarning(
                        path=failed,
                        stage="verify",
                        message=exc.strerror or str(exc),
                    )
                )
                placed = True
                break
            if identical:
                cluster.append(entry)
                placed = True
                break
        if not placed:
            clusters.append([entry])

    return [cluster for cluster in clusters if len(cluster) >= 2]


def find_duplicates(
    size_groups: dict[int, list[FileEntry]],
    config: ScanConfig,
    progress_callback: Callable[[int, int], None] | None = None,
) -> tuple[list[DuplicateGroup], list[ScanWarning]]:
    """Identify content-identical duplicate groups from size-grouped candidates."""
    warnings: list[ScanWarning] = []
    groups: list[DuplicateGroup] = []

    total_candidates = sum(len(entries) for entries in size_groups.values())
    processed = 0

    for size, entries in size_groups.items():
        if size > PREFIX_BYTES:
            prefix_buckets_map: dict[str, list[FileEntry]] = defaultdict(list)
            for entry in entries:
                try:
                    prefix_digest = hash_file_prefix(entry.path)
                except OSError as exc:
                    warnings.append(
                        ScanWarning(
                            path=entry.path,
                            stage="hash",
                            message=exc.strerror or str(exc),
                        )
                    )
                    processed += 1
                    continue
                prefix_buckets_map[prefix_digest].append(entry)
            prefix_buckets = [
                bucket for bucket in prefix_buckets_map.values() if len(bucket) >= 2
            ]
            # Account for candidates eliminated at the prefix stage.
            eliminated = sum(
                len(bucket)
                for bucket in prefix_buckets_map.values()
                if len(bucket) < 2
            )
            processed += eliminated
            if progress_callback is not None and eliminated:
                progress_callback(processed, total_candidates)
        else:
            prefix_buckets = [entries]

        for bucket in prefix_buckets:
            full_hash_map: dict[str, list[FileEntry]] = defaultdict(list)
            for entry in bucket:
                try:
                    full_digest = hash_file(entry.path, chunk_size=config.chunk_size)
                except OSError as exc:
                    warnings.append(
                        ScanWarning(
                            path=entry.path,
                            stage="hash",
                            message=exc.strerror or str(exc),
                        )
                    )
                else:
                    full_hash_map[full_digest].append(entry)
                processed += 1
                if progress_callback is not None and (
                    processed % 25 == 0 or processed == total_candidates
                ):
                    progress_callback(processed, total_candidates)

            for digest, matching_entries in full_hash_map.items():
                if len(matching_entries) < 2:
                    continue
                if config.verify_bytes:
                    clusters = _partition_verified(
                        matching_entries,
                        chunk_size=config.chunk_size,
                        warnings=warnings,
                    )
                else:
                    clusters = [matching_entries]

                for cluster in clusters:
                    sorted_paths = tuple(sorted(e.path for e in cluster))
                    groups.append(
                        DuplicateGroup(
                            size=size,
                            sha256=digest,
                            files=sorted_paths,
                            verified=config.verify_bytes,
                        )
                    )

    groups.sort(key=lambda g: (-g.reclaimable_bytes, -g.size, str(g.files[0])))
    return groups, warnings
