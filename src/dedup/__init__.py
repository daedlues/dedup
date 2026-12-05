"""Read-only Duplicate File Finder package."""

from __future__ import annotations

from .cli import run_scan
from .models import DuplicateGroup, ScanConfig, ScanReport, ScanStats, ScanWarning

__version__ = "0.1.0"

__all__ = [
    "DuplicateGroup",
    "ScanConfig",
    "ScanReport",
    "ScanStats",
    "ScanWarning",
    "__version__",
    "run_scan",
]
