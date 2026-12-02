"""Patch Paradox: exhaustive, offline JSON Patch order auditing."""

from .config import ResourceLimitError, ScenarioError, load_scenario, validate_scenario
from .patch import PatchFailure, apply_patch
from .reports import render
from .search import audit, replay

__all__ = [
    "PatchFailure",
    "ResourceLimitError",
    "ScenarioError",
    "apply_patch",
    "audit",
    "load_scenario",
    "render",
    "replay",
    "validate_scenario",
]

__version__ = "0.1.0"
