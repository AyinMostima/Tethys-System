"""
JSON serialization helpers for the Tethys API.

These are shared across multiple routers (batch, analysis, sites, projects)
to normalize pandas/numpy types for JSON responses.
"""
from __future__ import annotations

import math
from typing import Any


def json_safe_value(v: Any, max_str_len: int = 2000) -> Any:
    """Normalize a single cell value for JSON serialization.

    Converts pandas/numpy scalar types, clamps long strings, and provides
    human-readable placeholders for complex types (arrays, dicts, etc.).

    Parameters
    ----------
    v : Any
        The raw value from a pandas DataFrame cell.
    max_str_len : int
        Maximum characters to retain for string values before truncation.

    Returns
    -------
    JSON-serializable primitive (None, bool, int, float, str).
    """
    if v is None:
        return None

    # pandas may pass NaN/NaT as float('nan')
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None

    # Deferred pandas import (only when actually called)
    try:
        import pandas as pd
        if pd.isna(v):
            return None
    except (ImportError, TypeError, ValueError):
        pass

    if isinstance(v, (bool, int, float, str)):
        if isinstance(v, str) and len(v) > max_str_len:
            return v[:max_str_len] + "..."
        return v

    if isinstance(v, bytes):
        if len(v) > max_str_len:
            return f"[bytes len={len(v)}]"
        try:
            s = v.decode("utf-8", errors="replace")
            return s[:max_str_len] + "..." if len(s) > max_str_len else s
        except Exception:
            return f"[bytes len={len(v)}]"

    # numpy scalar types
    try:
        import numpy as np
        if isinstance(v, (np.integer, np.floating, np.bool_)):
            return v.item()
        if isinstance(v, np.ndarray):
            try:
                return f"[ndarray shape={tuple(v.shape)} dtype={str(v.dtype)}]"
            except Exception:
                return "[ndarray]"
    except ImportError:
        pass

    if isinstance(v, (list, tuple)):
        try:
            tname = "list" if isinstance(v, list) else "tuple"
            return f"[{tname} len={len(v)}]"
        except Exception:
            return "[sequence]"

    if isinstance(v, dict):
        try:
            return f"[dict keys={len(v)}]"
        except Exception:
            return "[dict]"

    s = str(v)
    return s[:max_str_len] + "..." if len(s) > max_str_len else s
