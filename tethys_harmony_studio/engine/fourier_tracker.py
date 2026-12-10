"""
Full-Dimensional Fourier Balance & Complex Phasor Tracking Engine.

Reuses tethys_system.core.fourier_balance, tethys_system.core.pcset_backend,
and tethys_system.constants.fourier_balances to compute per-window and
global Fourier balance magnitudes F(12, 1..6), theoretical-max normalized
forces, H_delta_norm net consonance, robust statistics (median/IQR/MAD),
quality gating (THP/TMI), complex phase angles theta_b, angular velocities
omega_b, Fourier balance entropy, and 4-tuning comparisons.

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music, 44(2), 114-158.
    - Amiot, E. (2016). Music Through Fourier Space: Discrete Fourier Transform in Music Theory. Springer.
    - Lewin, D. (2001). Special cases of the interval function between pitch-class sets X and Y. JMT.
    - Cohn, R. (1996). Maximally smooth cycles, hexatonic systems, and the analysis of
      Late-Romantic triadic progressions. Music Analysis, 15(1), 9-40.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

import numpy as np

from tethys_system.constants.fourier_balances import (
    FOURIER_BALANCES,
    HIGH_DISSONANCE_B,
    PRIMARY_CONSONANCE_B,
)
from tethys_system.core.fourier_balance import (
    _trig_mats,
    _trig_mats_general,
    compute_h_metrics,
    compute_h_metrics_robust,
    compute_reliability_metrics,
    normalize_by_theoretical_max,
    scalar_forces,
    scalar_forces_general,
)
from tethys_system.core.pcset_backend import (
    compute_topk_mass,
    normalize_pc_vector,
    rotate_pc,
)
from tethys_harmony_studio.engine.audio_cache import CachedAudioFeatures
from tethys_harmony_studio.engine.window_slicer import TimeWindow


PITCH_CLASS_NAMES: Tuple[str, ...] = (
    "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"
)

# Precompute canonical b=5 phase angles (in radians) for single pitch classes 0..11
_B5_PC_ANGLES_RAD: np.ndarray = np.array(
    [math.atan2(math.sin(5.0 * math.pi * p / 6.0), math.cos(5.0 * math.pi * p / 6.0)) for p in range(12)],
    dtype=np.float64,
)

# Canonical symmetric collections for phase-angle decoding
OCTATONIC_COLLECTIONS: Dict[str, Dict[str, Any]] = {
    "OCT_0_1": {
        "name": "Octatonic Mode (0,1) [C-C#-D#-E-F#-G-A-A#]",
        "center_deg": 60.0,
        "pcs": [0, 1, 3, 4, 6, 7, 9, 10],
        "notes": ["C", "C#", "D#", "E", "F#", "G", "A", "A#"],
    },
    "OCT_1_2": {
        "name": "Octatonic Mode (1,2) [C#-D-E-F-G-G#-A#-B]",
        "center_deg": 180.0,
        "pcs": [1, 2, 4, 5, 7, 8, 10, 11],
        "notes": ["C#", "D", "E", "F", "G", "G#", "A#", "B"],
    },
    "OCT_0_2": {
        "name": "Octatonic Mode (0,2) [C-D-D#-F-F#-G#-A-B]",
        "center_deg": -60.0,
        "pcs": [0, 2, 3, 5, 6, 8, 9, 11],
        "notes": ["C", "D", "D#", "F", "F#", "G#", "A", "B"],
    },
}

DIMINISHED_AXES: Dict[str, Dict[str, Any]] = {
    "DIM_0": {"center_deg": 0.0, "pcs": [0, 3, 6, 9], "notes": ["C", "D#", "F#", "A"]},
    "DIM_1": {"center_deg": 120.0, "pcs": [1, 4, 7, 10], "notes": ["C#", "E", "G", "A#"]},
    "DIM_2": {"center_deg": -120.0, "pcs": [2, 5, 8, 11], "notes": ["D", "F", "G#", "B"]},
}

AUGMENTED_AXES: Dict[str, Dict[str, Any]] = {
    "C+": {"center_deg": 0.0, "pcs": [0, 4, 8], "notes": ["C", "E", "G#"]},
    "C#+": {"center_deg": 90.0, "pcs": [1, 5, 9], "notes": ["C#", "F", "A"]},
    "D+": {"center_deg": 180.0, "pcs": [2, 6, 10], "notes": ["D", "F#", "A#"]},
    "Eb+": {"center_deg": -90.0, "pcs": [3, 7, 11], "notes": ["D#", "G", "B"]},
}

HEXATONIC_SYSTEMS: Dict[str, Dict[str, Any]] = {
    "HEX_0_1": {
        "name": "Northern Hexatonic [C-C#-E-F-G#-A]",
        "center_deg": 45.0,
        "pcs": [0, 1, 4, 5, 8, 9],
        "notes": ["C", "C#", "E", "F", "G#", "A"],
    },
    "HEX_1_2": {
        "name": "Eastern Hexatonic [C#-D-F-F#-A-A#]",
        "center_deg": 135.0,
        "pcs": [1, 2, 5, 6, 9, 10],
        "notes": ["C#", "D", "F", "F#", "A", "A#"],
    },
    "HEX_2_3": {
        "name": "Southern Hexatonic [D-D#-F#-G-A#-B]",
        "center_deg": -135.0,
        "pcs": [2, 3, 6, 7, 10, 11],
        "notes": ["D", "D#", "F#", "G", "A#", "B"],
    },
    "HEX_3_0": {
        "name": "Western Hexatonic [C-D#-E-G-G#-B]",
        "center_deg": -45.0,
        "pcs": [0, 3, 4, 7, 8, 11],
        "notes": ["C", "D#", "E", "G", "G#", "B"],
    },
}


def _angular_diff_deg(a_deg: float, b_deg: float) -> float:
    """
    Compute shortest signed circular angle difference (a - b) in degrees within (-180, 180].

    Equations (ASCII):
        diff = ((a - b + 180.0) mod 360.0) - 180.0
        if diff == -180.0: diff = 180.0
    """
    d = (float(a_deg) - float(b_deg) + 180.0) % 360.0 - 180.0
    if abs(d + 180.0) < 1e-9:
        return 180.0
    return float(d)


def compute_fourier_phasors_12(weights: np.ndarray) -> Dict[str, Any]:
    """
    Compute full complex Fourier balance phasors (X_b, Y_b), magnitudes F(12, b),
    normalized forces F_norm(12, b), and phase angles theta_b for a 12-TET weight vector.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.

    Equations (ASCII):
        X_b(w)     = sum_{p=0}^{11} w_p * sin(2 * pi * p * b / 12)
        Y_b(w)     = sum_{p=0}^{11} w_p * cos(2 * pi * p * b / 12)
        F_b(w)     = sqrt(X_b(w)^2 + Y_b(w)^2)
        theta_b(w) = atan2(X_b(w), Y_b(w)) in (-pi, pi]

    Parameters:
        weights (np.ndarray): 12-D pitch-class weight vector.

    Returns:
        Dict[str, Any]: Dictionary containing 'forces_raw', 'forces_norm',
            'phasor_x', 'phasor_y', 'theta_rad', and 'theta_deg'.
    """
    w = np.asarray(weights, dtype=np.float64).ravel()
    if w.shape[0] != 12:
        raise ValueError(f"Expected 12-element pitch class vector, got shape {w.shape}")

    forces_raw = scalar_forces(w, balances=(1, 2, 3, 4, 5, 6))
    forces_norm = normalize_by_theoretical_max(forces_raw)

    sin_mat, cos_mat = _trig_mats((1, 2, 3, 4, 5, 6))
    x_vec = sin_mat @ w
    y_vec = cos_mat @ w

    phasor_x: Dict[int, float] = {}
    phasor_y: Dict[int, float] = {}
    theta_rad: Dict[int, float] = {}
    theta_deg: Dict[int, float] = {}

    for i, b in enumerate((1, 2, 3, 4, 5, 6)):
        xv = float(x_vec[i])
        yv = float(y_vec[i])
        if abs(xv) < 1e-12:
            xv = 0.0
        if abs(yv) < 1e-12:
            yv = 0.0
        ang_rad = math.atan2(xv, yv)
        ang_deg = math.degrees(ang_rad)
        if abs(ang_deg + 180.0) < 1e-9:
            ang_deg = 180.0
            ang_rad = math.pi
        phasor_x[b] = xv
        phasor_y[b] = yv
        theta_rad[b] = float(ang_rad)
        theta_deg[b] = float(ang_deg)

    return {
        "forces_raw": forces_raw,
        "forces_norm": forces_norm,
        "phasor_x": phasor_x,
        "phasor_y": phasor_y,
        "theta_rad": theta_rad,
        "theta_deg": theta_deg,
    }


def decode_phasor_semantics(
    forces_norm: Dict[int, float],
    theta_deg: Dict[int, float],
) -> Dict[str, Any]:
    """
    Decode the musical theory semantics of the 6 Fourier balance phase angles theta_1..theta_6.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer, Ch. 3.
        - Cohn, R. (1996). Maximally smooth cycles, hexatonic systems. Music Analysis.

    Equations (ASCII):
        - b=6 (Whole-tone polarity):
            Y_6 = sum_{p even} w_p - sum_{p odd} w_p
            |theta_6| <= 90 deg  => WT_0 {0,2,4,6,8,10}
            |theta_6| >  90 deg  => WT_1 {1,3,5,7,9,11}
        - b=4 (Diminished / Octatonic axis):
            DIM_0 at 0 deg, DIM_1 at +120 deg, DIM_2 at -120 deg
            OCT_0_1 at +60 deg, OCT_1_2 at 180 deg, OCT_0_2 at -60 deg
        - b=3 (Augmented / Hexatonic axis):
            C+ at 0 deg, C#+ at +90 deg, D+ at 180 deg, Eb+ at -90 deg
        - b=5 (Circle-of-Fifths tonal axis):
            pc_axis = argmin_{p in 0..11} |theta_5 - atan2(sin(5*pi*p/6), cos(5*pi*p/6))|

    Parameters:
        forces_norm (Dict[int, float]): Theoretical-max normalized forces for b=1..6.
        theta_deg (Dict[int, float]): Phase angles in degrees for b=1..6.

    Returns:
        Dict[str, Any]: Decoded semantic descriptors for each balance axis.
    """
    # 1. Dominant balance b in {1..6}
    dom_b = max(range(1, 7), key=lambda b: float(forces_norm.get(b, 0.0)))
    dom_meta = FOURIER_BALANCES[dom_b]

    # 2. b=5 Circle of Fifths axis note
    th5_rad = math.radians(float(theta_deg.get(5, 0.0)))
    best_pc5 = 0
    best_dist5 = 1e9
    for pc in range(12):
        diff = abs(math.atan2(math.sin(th5_rad - _B5_PC_ANGLES_RAD[pc]), math.cos(th5_rad - _B5_PC_ANGLES_RAD[pc])))
        if diff < best_dist5:
            best_dist5 = diff
            best_pc5 = pc

    # 3. b=6 Whole-tone polarity (WT_0 vs WT_1)
    th6 = float(theta_deg.get(6, 0.0))
    if abs(_angular_diff_deg(th6, 0.0)) <= 90.0:
        wt_polarity = "WT_0"
        wt_pcs = [0, 2, 4, 6, 8, 10]
        wt_notes = ["C", "D", "E", "F#", "G#", "A#"]
    else:
        wt_polarity = "WT_1"
        wt_pcs = [1, 3, 5, 7, 9, 11]
        wt_notes = ["C#", "D#", "F", "G", "A", "B"]

    # 4. b=4 Diminished 7th axis and Messiaen Octatonic Mode 2
    th4 = float(theta_deg.get(4, 0.0))
    best_dim_key = min(
        DIMINISHED_AXES.keys(),
        key=lambda k: abs(_angular_diff_deg(th4, DIMINISHED_AXES[k]["center_deg"])),
    )
    best_oct_key = min(
        OCTATONIC_COLLECTIONS.keys(),
        key=lambda k: abs(_angular_diff_deg(th4, OCTATONIC_COLLECTIONS[k]["center_deg"])),
    )

    # 5. b=3 Augmented triad axis and Cohn Hexatonic system
    th3 = float(theta_deg.get(3, 0.0))
    best_aug_key = min(
        AUGMENTED_AXES.keys(),
        key=lambda k: abs(_angular_diff_deg(th3, AUGMENTED_AXES[k]["center_deg"])),
    )
    best_hex_key = min(
        HEXATONIC_SYSTEMS.keys(),
        key=lambda k: abs(_angular_diff_deg(th3, HEXATONIC_SYSTEMS[k]["center_deg"])),
    )

    return {
        "dominant_balance_b": int(dom_b),
        "dominant_balance_name": dom_meta.short_name,
        "dominant_balance_description": dom_meta.description,
        "f5_tonal_axis_pc": int(best_pc5),
        "f5_tonal_axis_note": PITCH_CLASS_NAMES[best_pc5],
        "f6_wholetone_polarity": wt_polarity,
        "f6_wholetone_pcs": wt_pcs,
        "f6_wholetone_notes": wt_notes,
        "f4_diminished_axis": best_dim_key,
        "f4_diminished_pcs": DIMINISHED_AXES[best_dim_key]["pcs"],
        "f4_diminished_notes": DIMINISHED_AXES[best_dim_key]["notes"],
        "f4_octatonic_mode": best_oct_key,
        "f4_octatonic_name": OCTATONIC_COLLECTIONS[best_oct_key]["name"],
        "f4_octatonic_pcs": OCTATONIC_COLLECTIONS[best_oct_key]["pcs"],
        "f4_octatonic_notes": OCTATONIC_COLLECTIONS[best_oct_key]["notes"],
        "f3_augmented_axis": best_aug_key,
        "f3_augmented_pcs": AUGMENTED_AXES[best_aug_key]["pcs"],
        "f3_augmented_notes": AUGMENTED_AXES[best_aug_key]["notes"],
        "f3_hexatonic_mode": best_hex_key,
        "f3_hexatonic_name": HEXATONIC_SYSTEMS[best_hex_key]["name"],
        "f3_hexatonic_pcs": HEXATONIC_SYSTEMS[best_hex_key]["pcs"],
        "f3_hexatonic_notes": HEXATONIC_SYSTEMS[best_hex_key]["notes"],
    }


def compute_fourier_balance_entropy(forces_norm: Dict[int, float]) -> Tuple[float, float]:
    """
    Compute normalized Shannon entropy E_FB in [0, 1] and dominance ratio
    across the 6 normalized Fourier balances F_{12, 1..6, norm}.

    References:
        - Shannon, C. E. (1948). A Mathematical Theory of Communication. Bell System Tech. J.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.

    Equations (ASCII):
        p_b  = F_{12, b, norm} / sum_{j=1}^{6} F_{12, j, norm}
        E_FB = - (1 / ln(6)) * sum_{b=1}^{6} p_b * ln(p_b)
        D_FB = max_{b=1..6} p_b

    Parameters:
        forces_norm (Dict[int, float]): Normalized forces for b=1..6.

    Returns:
        Tuple[float, float]: (fourier_balance_entropy, balance_dominance_ratio).
    """
    vals = np.array([max(0.0, float(forces_norm.get(b, 0.0))) for b in range(1, 7)], dtype=np.float64)
    total = float(np.sum(vals))
    if total <= 1e-12:
        return 0.0, 0.0

    p = vals / total
    mask = p > 1e-15
    ent = -float(np.sum(p[mask] * np.log(p[mask]))) / math.log(6.0)
    dom_ratio = float(np.max(p))
    return float(np.clip(ent, 0.0, 1.0)), dom_ratio


def analyze_single_pc_vector_fourier(
    pc_weights_raw: np.ndarray,
    *,
    norm: Literal["l2", "l1", "max"] = "l2",
    semitone_shift: int = 0,
    spectral_flatness: float = 0.1,
    spectral_flatness_threshold: float = 0.8,
    topk_mass_threshold: float = 0.4,
    topk: int = 3,
    h_delta_zscore: bool = True,
) -> Dict[str, Any]:
    """
    Analyze a single 12-D pitch-class weight vector (e.g., theoretical prototype or synthetic chord)
    and return the full Fourier balance, phasor, H-metric, and reliability dictionary.
    """
    v_raw = np.asarray(pc_weights_raw, dtype=np.float64).ravel()
    if semitone_shift != 0:
        v_raw = rotate_pc(v_raw, int(semitone_shift))

    w_norm = normalize_pc_vector(v_raw, mode=norm)
    w_l1 = normalize_pc_vector(v_raw, mode="l1")

    phasor_info = compute_fourier_phasors_12(w_norm)
    forces_raw = phasor_info["forces_raw"]
    forces_norm = phasor_info["forces_norm"]
    theta_deg = phasor_info["theta_deg"]
    theta_rad = phasor_info["theta_rad"]

    h_metrics = compute_h_metrics(forces_raw, zscore_over_balances=h_delta_zscore)
    semantics = decode_phasor_semantics(forces_norm, theta_deg)
    fb_entropy, fb_dom = compute_fourier_balance_entropy(forces_norm)

    topk_mass = compute_topk_mass(v_raw, k=topk)
    rel = compute_reliability_metrics(
        spectral_flatness=float(spectral_flatness),
        topk_mass=float(topk_mass),
        spectral_flatness_threshold=float(spectral_flatness_threshold),
        topk_mass_threshold=float(topk_mass_threshold),
    )

    out: Dict[str, Any] = {
        "pc_weights_norm": np.round(w_norm, 6).tolist(),
        "pc_weights_l1": np.round(w_l1, 6).tolist(),
        "forces_raw": {int(b): round(float(forces_raw[b]), 6) for b in range(1, 7)},
        "forces_norm": {int(b): round(float(forces_norm[b]), 6) for b in range(1, 7)},
        "phasor_x": {int(b): round(float(phasor_info["phasor_x"][b]), 6) for b in range(1, 7)},
        "phasor_y": {int(b): round(float(phasor_info["phasor_y"][b]), 6) for b in range(1, 7)},
        "theta_rad": {int(b): round(float(theta_rad[b]), 6) for b in range(1, 7)},
        "theta_deg": {int(b): round(float(theta_deg[b]), 4) for b in range(1, 7)},
        "fourier_balance_entropy": round(fb_entropy, 6),
        "balance_dominance_ratio": round(fb_dom, 6),
        "topK_mass": round(float(topk_mass), 6),
        "spectral_flatness": round(float(spectral_flatness), 6),
        "THP_score": round(float(forces_norm[5]), 6) if rel["gating_passed"] else None,
        "TMI_score": round(1.0 - float(spectral_flatness), 6),
        "semantics": semantics,
    }
    for b in range(1, 7):
        out[f"F12_{b}_raw"] = float(forces_raw[b])
        out[f"F12_{b}_norm"] = float(forces_norm[b])
        out[f"theta_{b}_deg"] = float(theta_deg[b])
    for hk, hv in h_metrics.items():
        out[hk] = round(float(hv), 6) if np.isfinite(hv) else None
    out.update(rel)
    return out


def analyze_windows_fourier(
    cache_entry: CachedAudioFeatures,
    windows: Sequence[TimeWindow],
    *,
    aggregation: Literal["global_sum", "frame_mean", "frame_robust"] = "frame_robust",
    norm: Literal["l2", "l1", "max"] = "l2",
    trim_ratio: float = 0.1,
    semitone_shift: int = 0,
    h_delta_zscore: bool = True,
    spectral_flatness_threshold: float = 0.8,
    topk_mass_threshold: float = 0.4,
    topk: int = 3,
    include_multi_tuning: bool = False,
) -> Dict[str, Any]:
    """
    High-speed vectorized evaluation of Fourier balance magnitudes, complex phasors,
    H-metrics, quality gating, and angular velocity across all TimeWindow segments.

    Uses CachedAudioFeatures O(1) prefix sums and precomputed frame-level Fourier
    projections so re-slicing 60+ windows executes in < 15 ms.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.

    Equations (ASCII):
        - global_sum:
            v_win = CumSum[:, f_end] - CumSum[:, f_start]
            w_win = normalize(rotate_pc(v_win, shift), norm)
            F_b   = |DFT_12(w_win)_b|
        - frame_mean:
            F_b   = (F_cumsum[b, f_end] - F_cumsum[b, f_start]) / (f_end - f_start)
        - frame_robust:
            F_b   = median_{t in [f_start, f_end)} F_{b, t}
        - Angular velocity:
            omega_b(k) = angular_diff(theta_b(k), theta_b(k-1)) / delta_t

    Parameters:
        cache_entry (CachedAudioFeatures): Cached audio features instance.
        windows (Sequence[TimeWindow]): Time windows to evaluate.
        aggregation (str): 'global_sum', 'frame_mean', or 'frame_robust'.
        norm (str): Normalization mode ('l2', 'l1', 'max').
        trim_ratio (float): Trim fraction for robust trimmed mean.
        semitone_shift (int): Transposition shift in semitones.

    Returns:
        Dict[str, Any]: Dictionary containing 'windows' (list of per-window dicts)
            and 'global_summary' (full-recording summary metrics).
    """
    ff_cache = cache_entry.get_fourier_frame_series("12tet", norm)
    F_ts_all = ff_cache["F"]          # (6, T)
    F_cum_all = ff_cache["F_cumsum"]  # (6, T+1)

    max_forces_arr = np.array([FOURIER_BALANCES[b].max_force_lw for b in range(1, 7)], dtype=np.float64)
    shift = int(semitone_shift) % 12

    window_results: List[Dict[str, Any]] = []
    prev_f_norm_vec: Optional[np.ndarray] = None
    prev_theta_deg: Optional[Dict[int, float]] = None
    prev_mid_time: Optional[float] = None

    for win in windows:
        s = win.frame_start
        e = win.frame_end
        n_f = max(1, e - s)

        # 1. O(1) chroma sum over window
        v_sum = cache_entry.get_window_chroma_sum(s, e, "12tet")
        if shift != 0:
            v_sum = rotate_pc(v_sum, shift)

        w_norm = normalize_pc_vector(v_sum, mode=norm)
        w_l1 = normalize_pc_vector(v_sum, mode="l1")

        # 2. Phasor angles & global_sum forces from window pitch-class profile
        phasor_info = compute_fourier_phasors_12(w_norm)
        theta_deg = phasor_info["theta_deg"]
        theta_rad = phasor_info["theta_rad"]

        # 3. Magnitude aggregation according to selected mode
        iqr_by_b: Dict[int, float] = {}
        mad_by_b: Dict[int, float] = {}
        if aggregation == "global_sum":
            forces_raw = phasor_info["forces_raw"]
            forces_norm = phasor_info["forces_norm"]
            for b in range(1, 7):
                iqr_by_b[b] = 0.0
                mad_by_b[b] = 0.0
        elif aggregation == "frame_mean":
            f_mean_vec = (F_cum_all[:, e] - F_cum_all[:, s]) / float(n_f)
            forces_raw = {b: float(f_mean_vec[b - 1]) for b in range(1, 7)}
            forces_norm = normalize_by_theoretical_max(forces_raw)
            for b in range(1, 7):
                iqr_by_b[b] = 0.0
                mad_by_b[b] = 0.0
        elif aggregation == "frame_robust":
            f_slice = F_ts_all[:, s:e]  # (6, n_f)
            m_len = f_slice.shape[1]
            if m_len >= 4:
                sorted_f = np.sort(f_slice, axis=1)
                mid = m_len // 2
                q50 = sorted_f[:, mid] if (m_len & 1) else 0.5 * (sorted_f[:, mid - 1] + sorted_f[:, mid])
                q25 = sorted_f[:, m_len // 4]
                q75 = sorted_f[:, (3 * m_len) // 4]
                iqr_vec = (q75 - q25) / max_forces_arr
                abs_dev = np.sort(np.abs(f_slice - q50[:, None]), axis=1)
                mad_raw = abs_dev[:, mid] if (m_len & 1) else 0.5 * (abs_dev[:, mid - 1] + abs_dev[:, mid])
                mad_vec = mad_raw / max_forces_arr
            elif m_len > 0:
                sorted_f = np.sort(f_slice, axis=1)
                mid = m_len // 2
                q50 = sorted_f[:, mid] if (m_len & 1) else 0.5 * (sorted_f[:, mid - 1] + sorted_f[:, mid])
                iqr_vec = np.zeros(6, dtype=np.float64)
                abs_dev = np.sort(np.abs(f_slice - q50[:, None]), axis=1)
                mad_vec = abs_dev[:, mid] / max_forces_arr
            else:
                q50 = np.zeros(6, dtype=np.float64)
                iqr_vec = np.zeros(6, dtype=np.float64)
                mad_vec = np.zeros(6, dtype=np.float64)

            forces_raw = {b: float(q50[b - 1]) for b in range(1, 7)}
            forces_norm = normalize_by_theoretical_max(forces_raw)
            for b in range(1, 7):
                iqr_by_b[b] = float(iqr_vec[b - 1])
                mad_by_b[b] = float(mad_vec[b - 1])
        else:
            raise ValueError(f"Unknown aggregation mode: {aggregation}")

        # 4. H metrics & quality gating
        h_metrics = compute_h_metrics(forces_raw, zscore_over_balances=h_delta_zscore)
        sf = cache_entry.get_window_spectral_flatness(s, e)
        topk_mass = compute_topk_mass(v_sum, k=topk)
        rel = compute_reliability_metrics(
            spectral_flatness=sf,
            topk_mass=topk_mass,
            spectral_flatness_threshold=spectral_flatness_threshold,
            topk_mass_threshold=topk_mass_threshold,
        )

        # 5. Semantics & Fourier entropy
        semantics = decode_phasor_semantics(forces_norm, theta_deg)
        fb_entropy, fb_dom = compute_fourier_balance_entropy(forces_norm)

        # 6. Temporal flux & angular velocity relative to previous window
        curr_f_norm_vec = np.array([forces_norm[b] for b in range(1, 7)], dtype=np.float64)
        mid_time = 0.5 * (win.start_sec + win.end_sec)
        if prev_f_norm_vec is not None and prev_theta_deg is not None and prev_mid_time is not None:
            dt = max(1e-3, mid_time - prev_mid_time)
            f_flux = float(np.linalg.norm(curr_f_norm_vec - prev_f_norm_vec, ord=2))
            omega_deg_per_sec = {
                b: round(_angular_diff_deg(theta_deg[b], prev_theta_deg[b]) / dt, 3)
                for b in range(1, 7)
            }
        else:
            f_flux = 0.0
            omega_deg_per_sec = {b: 0.0 for b in range(1, 7)}

        prev_f_norm_vec = curr_f_norm_vec
        prev_theta_deg = theta_deg
        prev_mid_time = mid_time

        w_dict: Dict[str, Any] = win.to_dict()
        w_dict.update({
            "pc_weights_raw": np.round(v_sum, 6).tolist(),
            "pc_weights_norm": np.round(w_norm, 6).tolist(),
            "pc_weights_l1": np.round(w_l1, 6).tolist(),
            "forces_raw": {int(b): round(float(forces_raw[b]), 6) for b in range(1, 7)},
            "forces_norm": {int(b): round(float(forces_norm[b]), 6) for b in range(1, 7)},
            "forces_iqr": {int(b): round(float(iqr_by_b[b]), 6) for b in range(1, 7)},
            "forces_mad": {int(b): round(float(mad_by_b[b]), 6) for b in range(1, 7)},
            "phasor_x": {int(b): round(float(phasor_info["phasor_x"][b]), 6) for b in range(1, 7)},
            "phasor_y": {int(b): round(float(phasor_info["phasor_y"][b]), 6) for b in range(1, 7)},
            "theta_rad": {int(b): round(float(theta_rad[b]), 6) for b in range(1, 7)},
            "theta_deg": {int(b): round(float(theta_deg[b]), 4) for b in range(1, 7)},
            "omega_deg_per_sec": omega_deg_per_sec,
            "fourier_flux": round(f_flux, 6),
            "fourier_balance_entropy": round(fb_entropy, 6),
            "balance_dominance_ratio": round(fb_dom, 6),
            "topK_mass": round(float(topk_mass), 6),
            "spectral_flatness": round(float(sf), 6),
            "THP_score": round(float(forces_norm[5]), 6) if rel["gating_passed"] else None,
            "TMI_score": round(1.0 - float(sf), 6),
            "semantics": semantics,
        })
        for b in range(1, 7):
            w_dict[f"F12_{b}_raw"] = round(float(forces_raw[b]), 6)
            w_dict[f"F12_{b}_norm"] = round(float(forces_norm[b]), 6)
            w_dict[f"F12_{b}_iqr"] = round(float(iqr_by_b[b]), 6)
            w_dict[f"F12_{b}_mad"] = round(float(mad_by_b[b]), 6)
            w_dict[f"theta_{b}_deg"] = round(float(theta_deg[b]), 4)
        for hk, hv in h_metrics.items():
            w_dict[hk] = round(float(hv), 6) if np.isfinite(hv) else None
        w_dict.update(rel)
        if include_multi_tuning:
            w_dict["multi_tuning"] = compute_multi_tuning_comparison(
                cache_entry, f_start=s, f_end=e, norm=norm
            )

        window_results.append(w_dict)

    # Global full-recording summary
    T_total = cache_entry.n_frames
    v_total = cache_entry.get_window_chroma_sum(0, T_total, "12tet")
    if shift != 0:
        v_total = rotate_pc(v_total, shift)
    global_summary = analyze_single_pc_vector_fourier(
        v_total,
        norm=norm,
        semitone_shift=0,
        spectral_flatness=cache_entry.get_window_spectral_flatness(0, T_total),
        spectral_flatness_threshold=spectral_flatness_threshold,
        topk_mass_threshold=topk_mass_threshold,
        topk=topk,
        h_delta_zscore=h_delta_zscore,
    )
    if T_total > 0:
        forces_ts_dict = {b: F_ts_all[b - 1, :] for b in range(1, 7)}
        robust_global = compute_h_metrics_robust(forces_ts_dict, trim_ratio=trim_ratio)
        for rk, rv in robust_global.items():
            global_summary[rk] = round(float(rv), 6) if np.isfinite(rv) else None

    if window_results:
        mean_f_norm = {
            int(b): round(float(np.mean([w["forces_norm"][b] for w in window_results])), 6)
            for b in range(1, 7)
        }
        max_h_win = max(window_results, key=lambda w: w.get("H_delta_norm") or -999.0)
        min_h_win = min(window_results, key=lambda w: w.get("H_delta_norm") or 999.0)
        global_summary["window_mean_forces_norm"] = mean_f_norm
        global_summary["peak_consonance_window_id"] = int(max_h_win["window_id"])
        global_summary["peak_tension_window_id"] = int(min_h_win["window_id"])
        global_summary["reliable_window_ratio"] = round(
            sum(1 for w in window_results if w.get("gating_passed")) / float(len(window_results)), 4
        )

    return {
        "windows": window_results,
        "global_summary": global_summary,
    }


def compute_multi_tuning_comparison(
    cache_entry: CachedAudioFeatures,
    f_start: Optional[int] = None,
    f_end: Optional[int] = None,
    tunings: Sequence[str] = ("12tet", "24tet", "just", "pythagorean"),
    norm: Literal["l2", "l1", "max"] = "l2",
) -> Dict[str, Dict[str, Any]]:
    """
    Evaluate and compare Fourier balance forces across multiple tuning systems
    (12-TET, 24-TET quarter-tone, 5-limit Just Intonation, 3-limit Pythagorean)
    for a given frame window [f_start, f_end) (or full recording if omitted).

    References:
        - Sethares, W. (2005). Tuning, Timbre, Spectrum, Scale. Springer.
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.

    Equations (ASCII):
        For N-pitch-class tuning T:
            F_{N, b}(w_T) = | sum_{p=0}^{N-1} w_{T, p} * exp(-2*pi*i*p*b / N) |
        For N=24 (24-TET), balance b_24 = 2 * b_12 corresponds to the same
        octave subdivision as b_12 in 12-TET.

    Parameters:
        cache_entry (CachedAudioFeatures): Cached audio features.
        f_start (Optional[int]): Start frame index (defaults to 0).
        f_end (Optional[int]): End frame index (defaults to T).
        tunings (Sequence[str]): Tuning system names to compare.
        norm (str): Normalization mode.

    Returns:
        Dict[str, Dict[str, Any]]: Per-tuning comparison metrics.
    """
    s = 0 if f_start is None else max(0, int(f_start))
    e = cache_entry.n_frames if f_end is None else min(cache_entry.n_frames, int(f_end))

    comparison: Dict[str, Dict[str, Any]] = {}
    for t_name in tunings:
        key = t_name.lower().strip()
        v_sum = cache_entry.get_window_chroma_sum(s, e, tuning=key)
        n_pc = len(v_sum)
        w = normalize_pc_vector(v_sum, mode=norm)
        raw_all = scalar_forces_general(w, n_pitch_classes=n_pc)

        if n_pc == 12:
            norm_12 = normalize_by_theoretical_max(raw_all)
            h_met = compute_h_metrics(raw_all, zscore_over_balances=True)
            equiv_norm = {b: round(float(norm_12[b]), 6) for b in range(1, 7)}
        elif n_pc == 24:
            # Map 24-TET even balances (2, 4, 6, 8, 10, 12) to 12-TET (1..6) for radar overlay,
            # plus report odd quarter-tone balances (1, 3, 5, 7, 9, 11)
            equiv_raw = {b: float(raw_all.get(2 * b, 0.0)) for b in range(1, 7)}
            norm_12 = normalize_by_theoretical_max(equiv_raw)
            h_met = compute_h_metrics(equiv_raw, zscore_over_balances=True)
            equiv_norm = {b: round(float(norm_12[b]), 6) for b in range(1, 7)}
        else:
            max_v = max(raw_all.values()) if raw_all else 1.0
            equiv_norm = {b: round(float(v) / max(1e-12, max_v), 6) for b, v in raw_all.items()}
            h_met = {}

        dom_b = max(range(1, 7), key=lambda b: float(equiv_norm.get(b, 0.0)))
        comparison[key] = {
            "tuning": key,
            "n_pitch_classes": n_pc,
            "pc_weights_norm": np.round(w, 6).tolist(),
            "forces_raw": {int(b): round(float(v), 6) for b, v in raw_all.items()},
            "forces_norm_6d": equiv_norm,
            "F12_4_norm": round(float(equiv_norm.get(4, 0.0)), 6),
            "F12_5_norm": round(float(equiv_norm.get(5, 0.0)), 6),
            "F12_6_norm": round(float(equiv_norm.get(6, 0.0)), 6),
            "H_F5_norm": round(float(h_met.get("H_F5_norm", 0.0)), 6),
            "H_F4_norm": round(float(h_met.get("H_F4_norm", 0.0)), 6),
            "H_delta_norm": round(float(h_met.get("H_delta_norm", 0.0)), 6),
            "dominant_balance_b": int(dom_b),
            "topK_mass": round(float(compute_topk_mass(v_sum, k=3)), 6),
        }

    return comparison
