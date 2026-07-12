# tethys_system/utils/run_meta.py
"""
Run metadata utilities for output traceability.

Provides run_id, config_hash, and code_version for reproducibility auditing.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


def config_hash(cfg_dict: Dict[str, Any]) -> str:
    """
    Generate a short hash of the configuration for traceability.

    Args:
        cfg_dict: Configuration dictionary

    Returns:
        16-character hex hash of the config
    """
    s = json.dumps(cfg_dict, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(s).hexdigest()[:16]


def git_commit_short(cwd: Optional[str] = None) -> str:
    """
    Get the short git commit hash of the current repository.

    Args:
        cwd: Working directory (defaults to current)

    Returns:
        Short commit hash or 'nogit' if not in a git repo
    """
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd or os.getcwd(),
            stderr=subprocess.DEVNULL
        )
        return out.decode("utf-8").strip()
    except Exception:
        return "nogit"


def new_run_id() -> str:
    """
    Generate a new unique run ID based on UTC timestamp.

    Returns:
        Run ID in format YYYYMMDDTHHMMSSZ
    """
    return datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")


def config_to_dict(cfg: Any) -> Dict[str, Any]:
    """
    Convert a config object to a dictionary.

    Args:
        cfg: Config object (may be SimpleNamespace-like or dict)

    Returns:
        Configuration as a dictionary
    """
    if isinstance(cfg, dict):
        return {k: _serialize_value(v) for k, v in cfg.items()}
    if hasattr(cfg, '__dict__'):
        result = {}
        for key, value in cfg.__dict__.items():
            result[key] = _serialize_value(value)
        return result
    return {}


def _serialize_value(value: Any) -> Any:
    """Serialize a value for JSON compatibility."""
    # Handle Path objects
    if isinstance(value, Path):
        return str(value)
    # Handle nested config objects
    if hasattr(value, '__dict__') and not isinstance(value, type):
        return config_to_dict(value)
    # Handle lists
    if isinstance(value, list):
        return [_serialize_value(v) for v in value]
    # Handle dicts
    if isinstance(value, dict):
        return {k: _serialize_value(v) for k, v in value.items()}
    # Return as-is for primitives
    return value


def add_traceability_columns(df, cfg: Any, run_id: Optional[str] = None):
    """
    Add traceability columns to a DataFrame.

    Args:
        df: pandas DataFrame to modify (in-place)
        cfg: Configuration object
        run_id: Optional pre-generated run_id (will generate if None)

    Returns:
        The modified DataFrame
    """
    if run_id is None:
        run_id = new_run_id()
    
    cfg_dict = config_to_dict(cfg)
    cfg_h = config_hash(cfg_dict)
    code_ver = git_commit_short()

    df["run_id"] = run_id
    df["config_hash"] = cfg_h
    df["code_version"] = code_ver

    return df
