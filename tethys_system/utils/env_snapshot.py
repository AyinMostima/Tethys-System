"""
Environment Snapshot Utilities

Captures runtime environment information for reproducibility.
This includes Python version, OS, and key dependency versions.

References:
    - Review Document (2026-01-23): Environment snapshot required for
      reproducibility across different systems.

Usage:
    from tethys_system.utils.env_snapshot import capture_environment
    env_info = capture_environment()
    # Save to run_env.json
"""
from __future__ import annotations

import json
import os
import platform
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


def get_package_version(package_name: str) -> Optional[str]:
    """
    Get the version of an installed package.
    
    Parameters
    ----------
    package_name : str
        Name of the package.
    
    Returns
    -------
    Optional[str]
        Version string, or None if not installed.
    """
    try:
        import importlib.metadata
        return importlib.metadata.version(package_name)
    except Exception:
        try:
            # Fallback for older Python
            import pkg_resources
            return pkg_resources.get_distribution(package_name).version
        except Exception:
            return None


def capture_environment() -> Dict[str, Any]:
    """
    Capture current runtime environment information.
    
    Returns
    -------
    Dict[str, Any]
        Environment snapshot including:
        - timestamp
        - python_version
        - os_info
        - dependencies (key packages with versions)
    """
    # Key dependencies for audio analysis
    key_packages = [
        "librosa",
        "numpy",
        "scipy",
        "pandas",
        "torch",
        "torchaudio",
        "soundfile",
        "maad",
        "scikit-learn",
        "tflite-runtime",
    ]
    
    dependencies = {}
    for pkg in key_packages:
        version = get_package_version(pkg)
        if version:
            dependencies[pkg] = version
    
    return {
        "timestamp": datetime.now().isoformat(),
        "python_version": sys.version,
        "python_executable": sys.executable,
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "processor": platform.processor(),
        },
        "dependencies": dependencies,
        "environment_variables": {
            "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
            "CONDA_DEFAULT_ENV": os.environ.get("CONDA_DEFAULT_ENV", ""),
        },
    }


def save_environment_snapshot(
    output_dir: str,
    filename: str = "run_env.json",
    extra_info: Optional[Dict[str, Any]] = None,
) -> Path:
    """
    Save environment snapshot to a JSON file.
    
    Parameters
    ----------
    output_dir : str
        Directory to save the snapshot.
    filename : str
        Filename for the snapshot.
    extra_info : dict, optional
        Additional information to include.
    
    Returns
    -------
    Path
        Path to the saved file.
    """
    env_info = capture_environment()
    
    if extra_info:
        env_info["extra"] = extra_info
    
    output_path = Path(output_dir) / filename
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(env_info, f, indent=2, ensure_ascii=False)
    
    return output_path


def format_environment_summary(env_info: Dict[str, Any]) -> str:
    """
    Format environment info as a human-readable summary.
    
    Parameters
    ----------
    env_info : dict
        Environment info from capture_environment().
    
    Returns
    -------
    str
        Formatted summary string.
    """
    lines = [
        "=== Environment Snapshot ===",
        f"Timestamp: {env_info.get('timestamp', 'N/A')}",
        f"Python: {env_info.get('python_version', 'N/A').split()[0]}",
        f"Platform: {env_info.get('platform', {}).get('system', 'N/A')} "
        f"{env_info.get('platform', {}).get('release', '')}",
        "",
        "Key Dependencies:",
    ]
    
    deps = env_info.get("dependencies", {})
    for pkg, version in sorted(deps.items()):
        lines.append(f"  {pkg}: {version}")
    
    return "\n".join(lines)
