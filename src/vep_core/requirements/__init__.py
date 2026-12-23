"""Gereksinim sistemi: tasarım kontrolleri, analiz kaydından ayrı ve izlenebilir (docs/GEREKSINIMLER.md)."""

from .catalog import REQUIREMENTS, requirement
from .evaluate import evaluate, save_report
from .model import Basis, Bound, Requirement, RequirementReport, RequirementResult, Status

__all__ = [
    "REQUIREMENTS",
    "Basis",
    "Bound",
    "Requirement",
    "RequirementReport",
    "RequirementResult",
    "Status",
    "evaluate",
    "requirement",
    "save_report",
]
