"""
Fourier Balance Core Computation Kernel

Vectorized implementation of Fourier scalar forces F(12,b) for b=1..6.
This is the single canonical implementation - all other modules should
import from here rather than implementing their own calculations.

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
    - Amiot, E. (2016). Music Through Fourier Space. Springer.

Equations:
    For a pitch-class distribution w = [w_0, ..., w_11]:
    
    X_b = sum_{p=0}^{11} w_p * sin(pi * p * b / 6)
    Y_b = sum_{p=0}^{11} w_p * cos(pi * p * b / 6)
    F_b(w) = sqrt(X_b^2 + Y_b^2)
    
    The magnitude F_b measures how strongly w resonates with the b-th balance.
    
Parameters:
    - b: Balance index (1-6)
    - w_p: Weight for pitch class p (energy, count, or probability)
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Dict, Iterable, Optional, Tuple

import numpy as np

from tethys_system.constants.fourier_balances import (
    FOURIER_BALANCES,
    HIGH_DISSONANCE_B,
    PRIMARY_CONSONANCE_B,
)


@lru_cache(maxsize=8)
def _trig_mats(balances: Tuple[int, ...] = (1, 2, 3, 4, 5, 6)) -> Tuple[np.ndarray, np.ndarray]:
    """
    Precompute sin/cos matrices for balances over 12 pitch classes.

    Returns
    -------
    sin_mat, cos_mat : shape (B, 12)
    """
    pcs = np.arange(12, dtype=np.float64)
    sin_rows, cos_rows = [], []
    for b in balances:
        angle = (math.pi / 6.0) * pcs * float(b)  # pi * p * b / 6
        sin_rows.append(np.sin(angle))
        cos_rows.append(np.cos(angle))
    return np.stack(sin_rows, axis=0), np.stack(cos_rows, axis=0)


def _as_2d(w: np.ndarray) -> np.ndarray:
    """Force weights array into shape (12, T)."""
    w = np.asarray(w, dtype=np.float64)
    if w.ndim == 1:
        if w.shape[0] != 12:
            raise ValueError(f"Expected shape (12,), got {w.shape}")
        return w[:, None]
    if w.ndim == 2:
        if w.shape[0] != 12:
            raise ValueError(f"Expected shape (12,T), got {w.shape}")
        return w
    raise ValueError(f"weights must be 1D or 2D, got ndim={w.ndim}")


def scalar_forces(weights: np.ndarray, balances: Iterable[int] = (1, 2, 3, 4, 5, 6),
                  counts: Optional[np.ndarray] = None) -> Dict[int, float]:
    """
    Compute F(12,b) for a single 12-D weight vector.

    weights: (12,)
    counts:  optional (12,), effective mass = weights * counts
    """
    b_list = tuple(int(b) for b in balances)
    w = _as_2d(weights)  # (12,1)
    if counts is not None:
        c = _as_2d(counts)
        w = w * c

    sin_mat, cos_mat = _trig_mats(b_list)  # (B,12)
    x = sin_mat @ w  # (B,1)
    y = cos_mat @ w  # (B,1)
    f = np.sqrt(x[:, 0] ** 2 + y[:, 0] ** 2)
    return {b: float(f[i]) for i, b in enumerate(b_list)}


# =============================================================================
# Generalized F(N,b) Implementation
# =============================================================================
# References:
#     - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
#     - Amiot, E. (2016). Music Through Fourier Space. Springer.
#
# Equation:
#     F_{N,b}(w) = | Σ_{p=0}^{N-1} w_p × e^{-2πi×p×b/N} |
#                = sqrt( (Σ w_p×sin(2π×p×b/N))² + (Σ w_p×cos(2π×p×b/N))² )
#
# Parameters:
#     - N (n_pitch_classes): Number of pitch classes in the chromatic universe
#     - b: Balance index, valid range 1 ≤ b ≤ N/2
#     - w_p: Weight for pitch class p
# =============================================================================

@lru_cache(maxsize=16)
def _trig_mats_general(n_pc: int, balances: Tuple[int, ...]) -> Tuple[np.ndarray, np.ndarray]:
    """
    Precompute sin/cos matrices for generalized N-TET system.
    
    For N pitch classes, the angle for pitch class p and balance b is:
        theta = 2 * pi * p * b / N
    
    Parameters
    ----------
    n_pc : int
        Number of pitch classes (e.g., 12, 24)
    balances : Tuple[int, ...]
        Balance indices to compute
    
    Returns
    -------
    sin_mat, cos_mat : shape (B, N)
    """
    pcs = np.arange(n_pc, dtype=np.float64)
    sin_rows, cos_rows = [], []
    for b in balances:
        angle = (2.0 * math.pi / n_pc) * pcs * float(b)
        sin_rows.append(np.sin(angle))
        cos_rows.append(np.cos(angle))
    return np.stack(sin_rows, axis=0), np.stack(cos_rows, axis=0)


def _as_2d_general(w: np.ndarray, n_pc: int) -> np.ndarray:
    """Force weights array into shape (N, T) for N pitch classes."""
    w = np.asarray(w, dtype=np.float64)
    if w.ndim == 1:
        if w.shape[0] != n_pc:
            raise ValueError(f"Expected shape ({n_pc},), got {w.shape}")
        return w[:, None]
    if w.ndim == 2:
        if w.shape[0] != n_pc:
            raise ValueError(f"Expected shape ({n_pc},T), got {w.shape}")
        return w
    raise ValueError(f"weights must be 1D or 2D, got ndim={w.ndim}")


def scalar_forces_general(
    weights: np.ndarray,
    n_pitch_classes: int = 12,
    balances: Optional[Iterable[int]] = None,
    counts: Optional[np.ndarray] = None,
) -> Dict[int, float]:
    """
    Compute F(N,b) for a generalized N-TET system.
    
    This is the generalized version of scalar_forces() that supports
    arbitrary chromatic universes (N pitch classes).
    
    Parameters
    ----------
    weights : np.ndarray
        Shape (N,) weight vector for N pitch classes
    n_pitch_classes : int
        Number of pitch classes N (default 12 for backward compatibility)
    balances : Iterable[int], optional
        Balance indices to compute. Default: 1 to N/2
    counts : np.ndarray, optional
        Optional (N,) count vector for weighted calculation
    
    Returns
    -------
    Dict[int, float]
        Mapping from balance index b to force value F(N,b)
    
    Examples
    --------
    >>> # 12-TET (equivalent to scalar_forces)
    >>> w = np.array([1,0,0,0,1,0,0,1,0,0,0,0])  # C major triad
    >>> scalar_forces_general(w, 12, [4, 5])
    {4: ..., 5: ...}
    
    >>> # 24-TET (quarter-tone)
    >>> w24 = np.zeros(24); w24[[0, 8, 14]] = 1  # Approximate C-E-G in 24-TET
    >>> scalar_forces_general(w24, 24, [8, 10])
    {8: ..., 10: ...}
    """
    n_pc = int(n_pitch_classes)
    if n_pc < 2:
        raise ValueError(f"n_pitch_classes must be >= 2, got {n_pc}")
    
    # Default balances: 1 to N/2
    if balances is None:
        max_b = n_pc // 2
        b_list = tuple(range(1, max_b + 1))
    else:
        b_list = tuple(int(b) for b in balances)
    
    # Validate balance range
    max_valid_b = n_pc // 2
    for b in b_list:
        if b < 1 or b > max_valid_b:
            raise ValueError(f"Balance b={b} out of range [1, {max_valid_b}] for N={n_pc}")
    
    w = _as_2d_general(weights, n_pc)  # (N, 1)
    if counts is not None:
        c = _as_2d_general(counts, n_pc)
        w = w * c
    
    sin_mat, cos_mat = _trig_mats_general(n_pc, b_list)  # (B, N)
    x = sin_mat @ w  # (B, 1)
    y = cos_mat @ w  # (B, 1)
    f = np.sqrt(x[:, 0] ** 2 + y[:, 0] ** 2)
    
    return {b: float(f[i]) for i, b in enumerate(b_list)}


def scalar_forces_general_time_series(
    weights_ts: np.ndarray,
    n_pitch_classes: int = 12,
    balances: Optional[Iterable[int]] = None,
    counts_ts: Optional[np.ndarray] = None,
) -> Dict[int, np.ndarray]:
    """
    Compute F(N,b)(t) time series for generalized N-TET system.
    
    Parameters
    ----------
    weights_ts : np.ndarray
        Shape (N, T) weight matrix for N pitch classes over T frames
    n_pitch_classes : int
        Number of pitch classes N
    balances : Iterable[int], optional
        Balance indices to compute. Default: 1 to N/2
    counts_ts : np.ndarray, optional
        Optional (N, T) count matrix
    
    Returns
    -------
    Dict[int, np.ndarray]
        Mapping from balance index b to force time series F(N,b)(t)
    """
    n_pc = int(n_pitch_classes)
    if n_pc < 2:
        raise ValueError(f"n_pitch_classes must be >= 2, got {n_pc}")
    
    if balances is None:
        max_b = n_pc // 2
        b_list = tuple(range(1, max_b + 1))
    else:
        b_list = tuple(int(b) for b in balances)
    
    w = _as_2d_general(weights_ts, n_pc)  # (N, T)
    if counts_ts is not None:
        c = _as_2d_general(counts_ts, n_pc)
        w = w * c
    
    sin_mat, cos_mat = _trig_mats_general(n_pc, b_list)  # (B, N)
    x = sin_mat @ w  # (B, T)
    y = cos_mat @ w
    f = np.sqrt(x ** 2 + y ** 2)
    
    return {b: f[i, :].astype(np.float64) for i, b in enumerate(b_list)}


def scalar_forces_time_series(weights_ts: np.ndarray, balances: Iterable[int] = (1, 2, 3, 4, 5, 6),
                              counts_ts: Optional[np.ndarray] = None) -> Dict[int, np.ndarray]:
    """
    Compute F(12,b)(t) for weights time series.

    weights_ts: (12, T)
    counts_ts:  optional (12, T)
    """
    b_list = tuple(int(b) for b in balances)
    w = _as_2d(weights_ts)  # (12,T)
    if counts_ts is not None:
        c = _as_2d(counts_ts)

        w = w * c

    sin_mat, cos_mat = _trig_mats(b_list)  # (B,12)
    x = sin_mat @ w  # (B,T)
    y = cos_mat @ w
    f = np.sqrt(x ** 2 + y ** 2)
    return {b: f[i, :].astype(np.float64) for i, b in enumerate(b_list)}


def normalize_by_theoretical_max(forces: Dict[int, float]) -> Dict[int, float]:
    """Normalize each b by the maximal force from SI (makes balances comparable)."""
    out: Dict[int, float] = {}
    for b, v in forces.items():
        max_v = FOURIER_BALANCES[int(b)].max_force_lw
        out[int(b)] = float(v) / float(max_v) if max_v > 0 else float("nan")
    return out


def compute_h_metrics(forces_raw: Dict[int, float], zscore_over_balances: bool = False) -> Dict[str, float]:
    """
    Derive paper-facing H metrics.

    Returns:
    - H_F5_norm/H_F4_norm: normalized by theoretical maxima
    - H_delta_norm: normed difference (F5_norm - F4_norm)
    - H_delta_z: optional within-window z-scored difference
    
    Note: H_F5_raw/H_F4_raw removed as they duplicate F12_5_raw/F12_4_raw
    in the analyzer output.
    """
    f_raw = {int(k): float(v) for k, v in forces_raw.items()}
    f_norm = normalize_by_theoretical_max(f_raw)

    f5_raw = f_raw.get(PRIMARY_CONSONANCE_B, float("nan"))
    f4_raw = f_raw.get(HIGH_DISSONANCE_B, float("nan"))
    f5_norm = f_norm.get(PRIMARY_CONSONANCE_B, float("nan"))
    f4_norm = f_norm.get(HIGH_DISSONANCE_B, float("nan"))

    out = {
        "H_F5_norm": float(f5_norm),
        "H_F4_norm": float(f4_norm),
        "H_delta_norm": float(f5_norm - f4_norm),
    }

    if zscore_over_balances:
        vec = np.array([f_norm[b] for b in range(1, 7)], dtype=np.float64)
        mu = float(np.mean(vec))
        sd = float(np.std(vec, ddof=0))
        if sd > 0:
            z = (vec - mu) / sd
            out["H_delta_z"] = float(z[PRIMARY_CONSONANCE_B - 1] - z[HIGH_DISSONANCE_B - 1])
        else:
            out["H_delta_z"] = float("nan")

    return out


def compute_h_metrics_robust(forces_ts: Dict[int, np.ndarray], 
                              trim_ratio: float = 0.1) -> Dict[str, float]:
    """
    Compute robust H metrics from frame-level forces time series.
    
    This function addresses the issue of global_sum being dominated by
    transient events (e.g., sudden horn, clapping) by using robust
    statistical aggregation.
    
    References:
        - Sensitivity Analysis Report (2026-01-22): global_sum aggregation
          is unstable; median/trimmed mean recommended.
    
    Parameters
    ----------
    forces_ts : Dict[int, np.ndarray]
        Time series of F(12,b) for each balance, shape (T,) per balance.
        Obtained from scalar_forces_time_series().
    trim_ratio : float
        Fraction to trim from each end for trimmed mean (default 0.1 = 10%).
    
    Returns
    -------
    Dict[str, float]
        Robust H metrics including:
        - H_F5_median, H_F4_median: Median of frame-level forces
        - H_delta_median: Difference of medians
        - H_F5_trimmed, H_F4_trimmed: Trimmed means
        - H_delta_trimmed: Difference of trimmed means
        - H_F5_iqr, H_F4_iqr: Interquartile ranges (stability indicators)
        - H_F5_mad, H_F4_mad: Median absolute deviations
    """
    from scipy import stats as sp_stats
    
    def _safe_median(arr: np.ndarray) -> float:
        if len(arr) == 0:
            return float("nan")
        return float(np.median(arr))
    
    def _safe_iqr(arr: np.ndarray) -> float:
        if len(arr) < 4:
            return float("nan")
        return float(sp_stats.iqr(arr))
    
    def _safe_mad(arr: np.ndarray) -> float:
        if len(arr) == 0:
            return float("nan")
        med = np.median(arr)
        return float(np.median(np.abs(arr - med)))
    
    def _safe_trimmed_mean(arr: np.ndarray, ratio: float) -> float:
        if len(arr) < 4:
            return float(np.mean(arr)) if len(arr) > 0 else float("nan")
        return float(sp_stats.trim_mean(arr, ratio))
    
    # Get frame-level forces for primary consonance (b=5) and high dissonance (b=4)
    f5_ts = forces_ts.get(PRIMARY_CONSONANCE_B, np.array([]))
    f4_ts = forces_ts.get(HIGH_DISSONANCE_B, np.array([]))
    
    # Normalize by theoretical max for each frame
    max_f5 = FOURIER_BALANCES[PRIMARY_CONSONANCE_B].max_force_lw
    max_f4 = FOURIER_BALANCES[HIGH_DISSONANCE_B].max_force_lw
    
    f5_norm_ts = f5_ts / max_f5 if max_f5 > 0 else f5_ts
    f4_norm_ts = f4_ts / max_f4 if max_f4 > 0 else f4_ts
    
    # Robust statistics
    out = {
        # Median-based metrics
        "H_F5_median": _safe_median(f5_norm_ts),
        "H_F4_median": _safe_median(f4_norm_ts),
        "H_delta_median": _safe_median(f5_norm_ts) - _safe_median(f4_norm_ts),
        
        # Trimmed mean-based metrics
        "H_F5_trimmed": _safe_trimmed_mean(f5_norm_ts, trim_ratio),
        "H_F4_trimmed": _safe_trimmed_mean(f4_norm_ts, trim_ratio),
        "H_delta_trimmed": (_safe_trimmed_mean(f5_norm_ts, trim_ratio) - 
                           _safe_trimmed_mean(f4_norm_ts, trim_ratio)),
        
        # Stability indicators
        "H_F5_iqr": _safe_iqr(f5_norm_ts),
        "H_F4_iqr": _safe_iqr(f4_norm_ts),
        "H_F5_mad": _safe_mad(f5_norm_ts),
        "H_F4_mad": _safe_mad(f4_norm_ts),
    }
    
    return out


def compute_reliability_metrics(
    spectral_flatness: float,
    topk_mass: float,
    spectral_flatness_threshold: float = 0.8,
    topk_mass_threshold: float = 0.4,
) -> Dict[str, any]:
    """
    Compute reliability metrics for quality gating.
    
    This function determines whether the H metrics are reliable based on
    signal quality indicators. If the signal is noise-dominated or lacks
    tonal structure, THP output should be suppressed.
    
    References:
        - Sensitivity Analysis Report (2026-01-22): F12/H metrics marked as
          FRAGILE at 40dB SNR; quality gating required for robustness.
    
    Gating Logic:
        - If spectral_flatness >= threshold: signal is noise-like -> UNRELIABLE
        - If topk_mass < threshold: no concentrated tonal structure -> UNRELIABLE
        - Otherwise: RELIABLE
    
    Parameters
    ----------
    spectral_flatness : float
        Wiener entropy of spectrum, in [0, 1]. Higher = more noise-like.
    topk_mass : float
        Concentration of top-K pitch classes, in [0, 1]. Higher = more tonal.
    spectral_flatness_threshold : float
        Maximum spectral flatness for reliability (default 0.8).
    topk_mass_threshold : float
        Minimum topK mass for reliability (default 0.4).
    
    Returns
    -------
    Dict[str, any]
        - reliability_flag: "RELIABLE", "UNRELIABLE", or "NOISE_DOMINATED"
        - reliability_score: float in [0, 1], higher = more reliable
        - gating_passed: bool, True if output should be used
        - rejection_reason: str or None, explains why rejected
    """
    # Determine reliability flag
    if spectral_flatness >= spectral_flatness_threshold:
        flag = "NOISE_DOMINATED"
        reason = f"spectral_flatness ({spectral_flatness:.3f}) >= threshold ({spectral_flatness_threshold})"
        gating_passed = False
    elif topk_mass < topk_mass_threshold:
        flag = "UNRELIABLE"
        reason = f"topk_mass ({topk_mass:.3f}) < threshold ({topk_mass_threshold})"
        gating_passed = False
    else:
        flag = "RELIABLE"
        reason = None
        gating_passed = True
    
    # Compute reliability score (continuous measure)
    # Higher spectral flatness -> lower reliability
    # Higher topK mass -> higher reliability
    flatness_score = max(0.0, 1.0 - spectral_flatness / spectral_flatness_threshold)
    mass_score = min(1.0, topk_mass / topk_mass_threshold) if topk_mass_threshold > 0 else 0.0
    reliability_score = 0.5 * flatness_score + 0.5 * mass_score
    
    return {
        "reliability_flag": flag,
        "reliability_score": float(reliability_score),
        "gating_passed": gating_passed,
        "rejection_reason": reason,
    }

