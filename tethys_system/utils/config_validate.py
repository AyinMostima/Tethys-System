# tethys_system/utils/config_validate.py
"""
Configuration validation and migration utilities.

Ensures config consistency and provides helpful error messages.
"""
from __future__ import annotations

from typing import Any, Dict


class ConfigError(ValueError):
    """Raised when config validation fails."""
    pass


def migrate_and_validate_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """
    Migrate legacy keys and validate minimal required structure.

    Migrations:
    - global -> global_ (Python keyword avoidance)

    Validations:
    - global_ must exist
    - analyzer must exist
    - analysis.sensitivity.enabled must exist if sensitivity section exists

    Args:
        cfg: Raw configuration dictionary

    Returns:
        Migrated configuration dictionary

    Raises:
        ConfigError: If validation fails
    """
    # ---- migrate legacy keys ----
    if "global" in cfg and "global_" not in cfg:
        cfg["global_"] = cfg.pop("global")
        print("[config] migrated 'global' -> 'global_'")

    # ---- minimal validation ----
    if "global_" not in cfg:
        raise ConfigError("Missing required top-level key: global_")

    if "analyzer" not in cfg:
        raise ConfigError("Missing required top-level key: analyzer")

    # Sensitivity is optional, but if present must have enabled flag
    analysis = cfg.get("analysis", {})
    if "sensitivity" in analysis:
        sens = analysis["sensitivity"]
        if "enabled" not in sens:
            raise ConfigError(
                "analysis.sensitivity.enabled is required when analysis.sensitivity exists"
            )

    # Validate essential global_ fields
    global_cfg = cfg["global_"]
    if "device" not in global_cfg:
        global_cfg["device"] = "cpu"
        print("[config] added default: global_.device = 'cpu'")

    if "seed" not in global_cfg:
        global_cfg["seed"] = 42
        print("[config] added default: global_.seed = 42")

    return cfg
