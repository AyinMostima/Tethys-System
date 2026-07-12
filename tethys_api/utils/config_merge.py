"""
Config Merge Utility

Provides a recursive deep-merge function for Tethys analysis configurations.
Used by the batch router to merge base_config, preset, and site_config layers.

Priority order (lowest to highest):
    base_config < site.preset_base < site.site_config < coordinate injection
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict


def deep_merge_config(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge *override* into a deep copy of *base*.

    - Dict values are merged recursively.
    - All other types in *override* replace the corresponding *base* value.
    - Keys present only in *base* are preserved.

    Parameters
    ----------
    base : dict
        The base configuration dictionary.
    override : dict
        The override configuration dictionary whose values take precedence.

    Returns
    -------
    dict
        A new merged dictionary (neither input is mutated).
    """
    merged = deepcopy(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = deep_merge_config(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged
