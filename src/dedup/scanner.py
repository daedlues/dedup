"""Read-only filesystem discovery and size-based pre-filtering."""

from __future__ import annotations

import os
import stat
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .models import FileEntry, ScanConfig, ScanWarning


@dataclass(frozen=True)
class DiscoveryResult:
    """Output of the read-only file discovery stage."""

    entries: list[FileEntry]
    warnings: list[ScanWarning]
    files_skipped: int


def _normalize_exclusions(
    exclude_dirs: Iterable[str],
) -> tuple[set[str], set[str]]:
    """Split exclusions into bare directory names and normalized relative paths."""
    names: set[str] = set()
    rel_paths: set[str] = set()

    for raw in exclude_dirs:
        cleaned = raw.strip().replace("\\", "/")
        while cleaned.startswith("./"):
            cleaned = cleaned[2:]
        cleaned = cleaned.strip("/")
        if not cleaned:
            continue
        if "/" in cleaned:
            rel_paths.add(str(PurePosixPath(cleaned)))
        else:
            names.add(cleaned)

    return names, rel_paths


def _is_excluded_dir(
    dir_path: Path,
    root: Path,
    exclude_names: set[str],
    exclude_rel_paths: set[str],
) -> bool:
    """Return True if a directory matches any exclusion rule."""
    if dir_path.name in exclude_names:
        return True
    if exclude_rel_paths:
        rel_posix = dir_path.relative_to(root).as_posix()
        if rel_posix in exclude_rel_paths:
            return True
    return False


def discover_files(
    config: ScanConfig,
    progress_callback: Callable[[int], None] | None = None,
) -> DiscoveryResult:
    """Recursively enumerate regular files read-only under config.root.

    Unreadable subdirectories and files are recorded as warnings rather than
    aborting the scan.
    """
    root = config.root.resolve()
    if not root.exists():
        raise FileNotFoundError(f"Directory does not exist: {config.root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {config.root}")

    # Fail fast with a clear error if the root directory itself cannot be read.
    with os.scandir(root):
        pass

    exclude_names, exclude_rel_paths = _normalize_exclusions(config.exclude_dirs)
    entries: list[FileEntry] = []
    warnings: list[ScanWarning] = []
    files_skipped = 0
    seen_inodes: dict[tuple[int, int], Path] = {}
    stat_fn = os.stat if config.follow_symlinks else os.lstat

    def on_walk_error(exc: OSError) -> None:
        failed_path = Path(exc.filename) if exc.filename else root
        warnings.append(
            ScanWarning(
                path=failed_path,
                stage="discover",
                message=exc.strerror or str(exc),
            )
        )

    for dirpath_str, dirnames, filenames in os.walk(
        root,
        topdown=True,
        onerror=on_walk_error,
        followlinks=config.follow_symlinks,
    ):
        current_dir = Path(dirpath_str)

        # Prune excluded subdirectories in-place so os.walk does not descend.
        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            candidate = current_dir / dirname
            if _is_excluded_dir(candidate, root, exclude_names, exclude_rel_paths):
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs

        for filename in sorted(filenames):
            file_path = current_dir / filename
            try:
                st = stat_fn(file_path)
            except OSError as exc:
                files_skipped += 1
                warnings.append(
                    ScanWarning(
                        path=file_path,
                        stage="stat",
                        message=exc.strerror or str(exc),
                    )
                )
                continue

            if not stat.S_ISREG(st.st_mode):
                files_skipped += 1
                continue

            if st.st_size < config.min_size:
                files_skipped += 1
                continue

            if st.st_ino != 0:
                inode_key = (st.st_dev, st.st_ino)
                existing = seen_inodes.get(inode_key)
                if existing is not None:
                    files_skipped += 1
                    warnings.append(
                        ScanWarning(
                            path=file_path,
                            stage="discover",
                            message=f"Skipped hard link to {existing}",
                        )
                    )
                    continue
                seen_inodes[inode_key] = file_path

            entries.append(
                FileEntry(
                    path=file_path,
                    size=st.st_size,
                    dev=st.st_dev,
                    ino=st.st_ino,
                )
            )
            if progress_callback is not None and len(entries) % 100 == 0:
                progress_callback(len(entries))

    if progress_callback is not None:
        progress_callback(len(entries))

    return DiscoveryResult(
        entries=entries,
        warnings=warnings,
        files_skipped=files_skipped,
    )


def group_by_size(entries: Iterable[FileEntry]) -> dict[int, list[FileEntry]]:
    """Group files by byte size and discard unique-size buckets."""
    buckets: dict[int, list[FileEntry]] = defaultdict(list)
    for entry in entries:
        buckets[entry.size].append(entry)
    return {size: group for size, group in buckets.items() if len(group) >= 2}
