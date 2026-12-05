"""Read-only Duplicate File Finder package."""

from __future__ import annotations

from .cli import run_scan
from .models import (
    DuplicateGroup,
    GroupRecommendation,
    ScanConfig,
    ScanReport,
    ScanStats,
    ScanWarning,
)
from .recommend import apply_recommendations

__version__ = "0.2.0"

__all__ = [
    "DuplicateGroup",
    "GroupRecommendation",
    "ScanConfig",
    "ScanReport",
    "ScanStats",
    "ScanWarning",
    "__version__",
    "apply_recommendations",
    "run_scan",
]
