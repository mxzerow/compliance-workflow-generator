"""Cached loaders for YAML configuration files injected into agent prompts."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

# Canonical paths relative to the agents package root
_AGENTS_ROOT = Path(__file__).parent.parent  # agents/
_TAXONOMY_PATH = _AGENTS_ROOT / "hr_taxonomy.yaml"
_POLICY_PATH = _AGENTS_ROOT / "policies" / "baseline.yaml"


@lru_cache(maxsize=1)
def load_taxonomy_yaml() -> str:
    """Return the full contents of agents/hr_taxonomy.yaml as a string.

    Cached after first call — file is read once per process lifetime.

    Raises:
        FileNotFoundError: If hr_taxonomy.yaml is missing.
    """
    if not _TAXONOMY_PATH.exists():
        raise FileNotFoundError(f"HR taxonomy not found: {_TAXONOMY_PATH}")
    return _TAXONOMY_PATH.read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def load_baseline_policy() -> str:
    """Return the full contents of agents/policies/baseline.yaml as a string.

    Cached after first call — file is read once per process lifetime.

    Raises:
        FileNotFoundError: If baseline.yaml is missing.
    """
    if not _POLICY_PATH.exists():
        raise FileNotFoundError(f"Baseline policy not found: {_POLICY_PATH}")
    return _POLICY_PATH.read_text(encoding="utf-8")
