"""Footprint Finder AI - OSINT username footprint scanner + privacy audit."""
from .scanner import available_categories, load_sites, normalize_username, scan
from .scoring import compute_scores, recommendations
from .report import build_report

__all__ = [
    "available_categories", "load_sites", "normalize_username", "scan",
    "compute_scores", "recommendations", "build_report",
]
__version__ = "1.0.0"
