# tethys_system/utils/traceability.py
"""
Output Traceability Utilities.

Provides functions for generating reproducibility metadata to be included
in all analysis outputs, supporting full experimental provenance.

Outputs:
    - run_id: UUID-based unique identifier for each run
    - config_hash: SHA256 hash of configuration for detecting changes
    - code_version: Git commit hash or package version

References:
    - Manuscript requirement: "run_id, config_hash, run info for traceability"
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


def generate_run_id(prefix: str = "tethys") -> str:
    """
    Generate a unique run identifier.
    
    Format: {prefix}_{timestamp}_{short_uuid}
    Example: tethys_20260113_153245_a1b2c3d4
    
    Returns
    -------
    str
        Unique run ID
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    short_uuid = uuid.uuid4().hex[:8]
    return f"{prefix}_{timestamp}_{short_uuid}"


def compute_config_hash(config: Any, algorithm: str = "sha256") -> str:
    """
    Compute hash of configuration for change detection.
    
    Parameters
    ----------
    config : Any
        Configuration object (dict, SimpleNamespace, or similar)
    algorithm : str
        Hash algorithm (default: sha256)
        
    Returns
    -------
    str
        Hex digest of configuration hash (first 16 chars)
    """
    # Convert config to stable JSON representation
    if hasattr(config, "__dict__"):
        config_dict = _namespace_to_dict(config)
    elif isinstance(config, dict):
        config_dict = config
    else:
        config_dict = {"raw": str(config)}
    
    # Sort keys for deterministic hashing
    config_json = json.dumps(config_dict, sort_keys=True, default=str)
    
    hasher = hashlib.new(algorithm)
    hasher.update(config_json.encode("utf-8"))
    
    return hasher.hexdigest()[:16]


def _namespace_to_dict(obj: Any) -> Dict[str, Any]:
    """Recursively convert SimpleNamespace to dict."""
    if hasattr(obj, "__dict__"):
        return {k: _namespace_to_dict(v) for k, v in obj.__dict__.items() 
                if not k.startswith("_")}
    elif isinstance(obj, dict):
        return {k: _namespace_to_dict(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [_namespace_to_dict(item) for item in obj]
    else:
        return obj


def get_code_version() -> str:
    """
    Get current code version from git or package.
    
    Attempts (in order):
        1. Git commit hash (if in repository)
        2. Package version (from __version__)
        3. Fallback: "unknown"
        
    Returns
    -------
    str
        Version string (git hash or version number)
    """
    # Try git first
    git_hash = _get_git_hash()
    if git_hash:
        return git_hash
    
    # Try package version
    try:
        from tethys_system import __version__
        return str(__version__)
    except (ImportError, AttributeError):
        pass
    
    return "unknown"


def _get_git_hash() -> Optional[str]:
    """Get git commit hash if in repository."""
    import subprocess
    
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short=8", "HEAD"],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent.parent.parent,
            timeout=5
        )
        if result.returncode != 0:
            return None
        commit = result.stdout.strip()

        # A bare commit hash claims the results are reproducible by checking it
        # out. That is only true if the working tree is clean -- otherwise every
        # row is stamped with a commit that does not contain the code that
        # produced it. Mark a dirty tree the conventional way.
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent.parent.parent,
            timeout=5,
        )
        if status.returncode == 0 and status.stdout.strip():
            return f"{commit}-dirty"
        return commit
    except Exception:
        pass

    return None


def get_traceability_metadata(config: Any = None) -> Dict[str, str]:
    """
    Get complete traceability metadata for output records.
    
    Parameters
    ----------
    config : Any, optional
        Configuration object for hashing
        
    Returns
    -------
    Dict with run_id, config_hash, code_version, timestamp
    """
    return {
        "run_id": generate_run_id(),
        "config_hash": compute_config_hash(config) if config else "none",
        "code_version": get_code_version(),
        "timestamp": datetime.now().isoformat()
    }


def add_traceability_to_df(df, config: Any = None) -> None:
    """
    Add traceability columns to a DataFrame in-place.
    
    Parameters
    ----------
    df : pd.DataFrame
        DataFrame to modify
    config : Any, optional
        Configuration for hashing
    """
    meta = get_traceability_metadata(config)
    for key, value in meta.items():
        df[key] = value
