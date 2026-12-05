"""Core immutable data models for the Duplicate File Finder."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScanConfig:
    """Configuration controlling a read-only duplicate scan."""

    root: Path
    exclude_dirs: tuple[str, ...] = ()
    min_size: int = 1
    follow_symlinks: bool = False
    verify_bytes: bool = True
    chunk_size: int = 65536


@dataclass(frozen=True)
class FileEntry:
    """Metadata for a single discovered regular file."""

    path: Path
    size: int
    dev: int
    ino: int


@dataclass(frozen=True)
class ScanWarning:
    """Non-fatal issue encountered during scanning, hashing, or verification."""

    path: Path
    stage: str
    message: str


@dataclass(frozen=True)
class DuplicateGroup:
    """A group of two or more content-identical files."""

    size: int
    sha256: str
    files: tuple[Path, ...]
    verified: bool

    @property
    def reclaimable_bytes(self) -> int:
        """Bytes that could be reclaimed if only one copy were kept."""
        return self.size * max(0, len(self.files) - 1)


@dataclass(frozen=True)
class ScanStats:
    """Summary metrics for a completed scan."""

    files_scanned: int
    files_skipped: int
    bytes_scanned: int
    candidate_groups: int
    duration_seconds: float


@dataclass(frozen=True)
class ScanReport:
    """Complete result of a read-only duplicate scan."""

    root: Path
    groups: tuple[DuplicateGroup, ...]
    warnings: tuple[ScanWarning, ...]
    stats: ScanStats

    @property
    def total_duplicate_files(self) -> int:
        """Number of redundant file copies across all duplicate groups."""
        return sum(max(0, len(group.files) - 1) for group in self.groups)

    @property
    def total_reclaimable_bytes(self) -> int:
        """Total bytes reclaimable across all duplicate groups."""
        return sum(group.reclaimable_bytes for group in self.groups)
