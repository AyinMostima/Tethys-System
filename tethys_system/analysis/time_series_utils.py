# tethys_system/analysis/time_series_utils.py
"""
Time Series Comparison Utilities for Sensitivity Analysis

Provides DTW (Dynamic Time Warping) and other time series comparison methods
for evaluating sensitivity of temporal features.

References:
    - Sakoe, H. & Chiba, S. (1978). Dynamic programming algorithm optimization 
      for spoken word recognition.
    - Berndt, D. & Clifford, J. (1994). Using dynamic time warping to find 
      patterns in time series.

Mathematical Background:
    DTW finds the optimal alignment between two time series by computing
    the minimum-cost warping path through a cost matrix.
    
    Given sequences X = (x_1, ..., x_n) and Y = (y_1, ..., y_m):
    
    Cost matrix: C[i,j] = d(x_i, y_j)  where d is the distance function
    
    DTW distance: D[i,j] = C[i,j] + min(D[i-1,j], D[i,j-1], D[i-1,j-1])
    
    Final DTW distance = D[n,m]
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np


def dtw_distance(
    x: np.ndarray,
    y: np.ndarray,
    distance_metric: str = "euclidean"
) -> Tuple[float, np.ndarray]:
    """
    Compute DTW distance between two time series (manual implementation).
    
    Dynamic Time Warping allows non-linear alignment of time series,
    detecting pattern similarity even with time shifts/stretches.
    
    Algorithm:
        1. Build cost matrix C[i,j] = distance(x[i], y[j])
        2. Compute cumulative cost matrix D using dynamic programming:
           D[i,j] = C[i,j] + min(D[i-1,j], D[i,j-1], D[i-1,j-1])
        3. DTW distance = D[n-1, m-1]
    
    Args:
        x: First time series (1D array)
        y: Second time series (1D array)
        distance_metric: "euclidean" or "squared"
    
    Returns:
        Tuple of (dtw_distance, cumulative_cost_matrix)
    """
    n, m = len(x), len(y)
    
    if n == 0 or m == 0:
        return float("inf"), np.array([[]])
    
    # Build cost matrix
    if distance_metric == "euclidean":
        cost = np.abs(np.subtract.outer(x, y))
    elif distance_metric == "squared":
        cost = np.square(np.subtract.outer(x, y))
    else:
        cost = np.abs(np.subtract.outer(x, y))
    
    # Compute cumulative cost matrix using dynamic programming
    D = np.full((n, m), np.inf)
    D[0, 0] = cost[0, 0]
    
    # First column
    for i in range(1, n):
        D[i, 0] = D[i-1, 0] + cost[i, 0]
    
    # First row
    for j in range(1, m):
        D[0, j] = D[0, j-1] + cost[0, j]
    
    # Fill the rest
    for i in range(1, n):
        for j in range(1, m):
            D[i, j] = cost[i, j] + min(D[i-1, j], D[i, j-1], D[i-1, j-1])
    
    return float(D[n-1, m-1]), D


def dtw_distance_fast(
    x: np.ndarray,
    y: np.ndarray,
    window: Optional[int] = None
) -> float:
    """
    Fast DTW with optional Sakoe-Chiba band constraint.
    
    The band constraint limits the warping path to stay within
    a diagonal band of width 'window', reducing complexity from
    O(nm) to O(n * window).
    
    Args:
        x: First time series
        y: Second time series
        window: Maximum allowed warping distance (None = no constraint)
    
    Returns:
        DTW distance
    """
    n, m = len(x), len(y)
    
    if n == 0 or m == 0:
        return float("inf")
    
    if window is None:
        window = max(n, m)
    
    # Ensure window is large enough
    window = max(window, abs(n - m))
    
    # Initialize with infinity
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0
    
    for i in range(1, n + 1):
        # Sakoe-Chiba band
        j_start = max(1, i - window)
        j_end = min(m + 1, i + window + 1)
        
        for j in range(j_start, j_end):
            cost = abs(x[i-1] - y[j-1])
            D[i, j] = cost + min(D[i-1, j], D[i, j-1], D[i-1, j-1])
    
    return float(D[n, m])


def normalize_time_series(
    ts: np.ndarray,
    method: str = "zscore"
) -> np.ndarray:
    """
    Normalize time series for comparison.
    
    Args:
        ts: Input time series
        method: Normalization method
            - "zscore": Z-score standardization (mean=0, std=1)
            - "minmax": Min-max scaling to [0, 1]
            - "none": No normalization
    
    Returns:
        Normalized time series
    """
    ts = np.asarray(ts, dtype=np.float64)
    
    if method == "zscore":
        mean = np.mean(ts)
        std = np.std(ts)
        if std > 1e-10:
            return (ts - mean) / std
        return ts - mean
    
    elif method == "minmax":
        min_val = np.min(ts)
        max_val = np.max(ts)
        if max_val - min_val > 1e-10:
            return (ts - min_val) / (max_val - min_val)
        return np.zeros_like(ts)
    
    else:
        return ts


def compare_time_series_dtw(
    baseline_ts: np.ndarray,
    variant_ts: np.ndarray,
    normalization: str = "zscore",
    use_fast: bool = True,
    window_ratio: float = 0.1
) -> Dict[str, float]:
    """
    Compare two time series using DTW.
    
    Args:
        baseline_ts: Baseline time series
        variant_ts: Variant time series
        normalization: "zscore", "minmax", or "none"
        use_fast: Use fast DTW with band constraint
        window_ratio: Band width as ratio of sequence length
    
    Returns:
        Dictionary with DTW distance and similarity metrics
    """
    # Convert to numpy arrays
    baseline_ts = np.asarray(baseline_ts, dtype=np.float64)
    variant_ts = np.asarray(variant_ts, dtype=np.float64)
    
    # Handle empty arrays
    if len(baseline_ts) == 0 or len(variant_ts) == 0:
        return {
            "dtw_distance": float("nan"),
            "dtw_similarity": float("nan"),
            "dtw_normalized_distance": float("nan"),
        }
    
    # Normalize
    baseline_norm = normalize_time_series(baseline_ts, normalization)
    variant_norm = normalize_time_series(variant_ts, normalization)
    
    # Compute DTW distance
    if use_fast:
        window = int(max(len(baseline_norm), len(variant_norm)) * window_ratio)
        window = max(window, 5)  # Minimum window
        distance = dtw_distance_fast(baseline_norm, variant_norm, window)
    else:
        distance, _ = dtw_distance(baseline_norm, variant_norm)
    
    # Normalize distance by path length
    path_length = len(baseline_norm) + len(variant_norm)
    normalized_distance = distance / path_length if path_length > 0 else 0.0
    
    # Convert to similarity (0 = identical, higher = more different)
    # Using exponential decay for similarity
    similarity = np.exp(-normalized_distance)
    
    return {
        "dtw_distance": float(distance),
        "dtw_normalized_distance": float(normalized_distance),
        "dtw_similarity": float(similarity),
    }


def compare_time_series_correlation(
    baseline_ts: np.ndarray,
    variant_ts: np.ndarray
) -> Dict[str, float]:
    """
    Compare two time series using Pearson correlation.
    
    Args:
        baseline_ts: Baseline time series
        variant_ts: Variant time series
    
    Returns:
        Dictionary with correlation metrics
    """
    baseline_ts = np.asarray(baseline_ts, dtype=np.float64)
    variant_ts = np.asarray(variant_ts, dtype=np.float64)
    
    # Ensure same length
    min_len = min(len(baseline_ts), len(variant_ts))
    if min_len < 2:
        return {"correlation": float("nan"), "mse": float("nan")}
    
    baseline_ts = baseline_ts[:min_len]
    variant_ts = variant_ts[:min_len]
    
    # Correlation
    corr = np.corrcoef(baseline_ts, variant_ts)[0, 1]
    if np.isnan(corr):
        corr = 0.0
    
    # MSE
    mse = float(np.mean((baseline_ts - variant_ts) ** 2))
    
    # RMSE
    rmse = float(np.sqrt(mse))
    
    # MAE
    mae = float(np.mean(np.abs(baseline_ts - variant_ts)))
    
    return {
        "correlation": float(corr),
        "mse": mse,
        "rmse": rmse,
        "mae": mae,
    }


def compare_time_series(
    baseline_ts: np.ndarray,
    variant_ts: np.ndarray,
    method: str = "dtw",
    normalization: str = "zscore"
) -> Dict[str, float]:
    """
    Compare two time series using specified method.
    
    Args:
        baseline_ts: Baseline time series
        variant_ts: Variant time series
        method: Comparison method ("dtw", "correlation", "all")
        normalization: Normalization method for DTW
    
    Returns:
        Dictionary with comparison metrics
    """
    results = {}
    
    if method in ("dtw", "all"):
        dtw_results = compare_time_series_dtw(
            baseline_ts, variant_ts, normalization
        )
        results.update(dtw_results)
    
    if method in ("correlation", "all"):
        corr_results = compare_time_series_correlation(baseline_ts, variant_ts)
        results.update(corr_results)
    
    return results


def compare_time_series_batch(
    baseline_dict: Dict[str, Any],
    variant_dict: Dict[str, Any],
    ts_column_prefixes: List[str],
    method: str = "dtw"
) -> Dict[str, float]:
    """
    Batch compare multiple time series columns.
    
    Args:
        baseline_dict: Baseline results dictionary
        variant_dict: Variant results dictionary
        ts_column_prefixes: List of column prefixes to compare
            e.g., ["tempogram", "dissonance_over_time", "novelty"]
        method: Comparison method
    
    Returns:
        Dictionary with comparison results for each time series
    """
    results = {}
    
    for prefix in ts_column_prefixes:
        # Look for columns matching the prefix
        for key in baseline_dict.keys():
            if not key.startswith(prefix):
                continue
            if key not in variant_dict:
                continue
            
            baseline_val = baseline_dict[key]
            variant_val = variant_dict[key]
            
            # Check if values are arrays
            if not isinstance(baseline_val, (np.ndarray, list)):
                continue
            if not isinstance(variant_val, (np.ndarray, list)):
                continue
            
            baseline_arr = np.array(baseline_val)
            variant_arr = np.array(variant_val)
            
            if len(baseline_arr) < 2 or len(variant_arr) < 2:
                continue
            
            # Compare
            metrics = compare_time_series(baseline_arr, variant_arr, method)
            
            # Add column prefix
            for metric_name, value in metrics.items():
                results[f"{key}_{metric_name}"] = value
    
    return results


def compute_event_timing_similarity(
    baseline_events: List[float],
    variant_events: List[float],
    tolerance_sec: float = 0.1
) -> Dict[str, float]:
    """
    Compare event timing between baseline and variant.
    
    Useful for comparing detected peaks, onsets, or other temporal events.
    
    Args:
        baseline_events: Event times in baseline (seconds)
        variant_events: Event times in variant (seconds)
        tolerance_sec: Maximum time difference to consider a match
    
    Returns:
        Dictionary with event timing metrics
    """
    if not baseline_events or not variant_events:
        return {
            "event_precision": float("nan"),
            "event_recall": float("nan"),
            "event_f1": float("nan"),
            "event_count_delta": len(variant_events) - len(baseline_events),
        }
    
    baseline_events = sorted(baseline_events)
    variant_events = sorted(variant_events)
    
    # Count matches (each event can only match once)
    matched_baseline = set()
    matched_variant = set()
    
    for i, v_event in enumerate(variant_events):
        for j, b_event in enumerate(baseline_events):
            if j in matched_baseline:
                continue
            if abs(v_event - b_event) <= tolerance_sec:
                matched_baseline.add(j)
                matched_variant.add(i)
                break
    
    n_matches = len(matched_baseline)
    n_baseline = len(baseline_events)
    n_variant = len(variant_events)
    
    # Precision: of detected events, how many are correct?
    precision = n_matches / n_variant if n_variant > 0 else 0.0
    
    # Recall: of true events, how many were detected?
    recall = n_matches / n_baseline if n_baseline > 0 else 0.0
    
    # F1 score
    if precision + recall > 0:
        f1 = 2 * precision * recall / (precision + recall)
    else:
        f1 = 0.0
    
    return {
        "event_precision": float(precision),
        "event_recall": float(recall),
        "event_f1": float(f1),
        "event_count_delta": n_variant - n_baseline,
        "event_match_count": n_matches,
    }
