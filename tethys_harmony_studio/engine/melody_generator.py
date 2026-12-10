"""
Fourier-Balance-Constrained Melody & Variation Generator for Tethys Harmony Studio.

Constructs repeatable, musically coherent lead melodies, bass lines, and harmonic
accompaniments that either preserve the exact Quinn/Amiot Fourier Balance profile
F(12, 1..6) of an analyzed audio recording or apply controlled symmetry/morphing
variations (transposition, inversion, homometric Z-variation, or balance morphing).

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music, 44(2), 114-158.
    - Amiot, E. (2016). Music Through Fourier Space: Discrete Fourier Transform in Music Theory.
      Springer. (Prop. 1.12: Transposition/Inversion DFT magnitude invariance; Ch. 2: Homometric sets).
    - Huron, D. (2006). Sweet Anticipation: Music and the Psychology of Expectation. MIT Press.
      (Pitch proximity principle and arch melodic contour bias).
    - Lerdahl, F. (2001). Tonal Pitch Space. Oxford University Press.
    - Tymoczko, D. (2011). A Geometry of Music. Oxford University Press.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import minimize

from tethys_system.constants.fourier_balances import FOURIER_BALANCES
from tethys_system.core.fourier_balance import (
    _trig_mats,
    compute_h_metrics,
    normalize_by_theoretical_max,
    scalar_forces,
)
from tethys_system.core.pcset_backend import normalize_pc_vector, rotate_pc

from tethys_harmony_studio.config.scales_and_modes import PITCH_CLASS_NAMES, pcs_to_note_names
from tethys_harmony_studio.engine.fourier_tracker import analyze_single_pc_vector_fourier
from tethys_harmony_studio.engine.tonality_tracker import (
    FourierCompositionAdvisor,
    chord_label_to_pcs,
    recognize_window_key_and_mode,
)
from tethys_harmony_studio.exporters.midi_exporter import build_chord_voicing


VariationMode = Literal[
    "iso_balance_exact",
    "transposed_inverted",
    "homometric_z_variation",
    "balance_morph",
]

ContourShape = Literal["arch", "wave", "ascending", "descending", "call_response"]
RhythmStyle = Literal["lyrical", "syncopated", "arpeggiated", "ostinato"]

_SIN_MAT_12, _COS_MAT_12 = _trig_mats((1, 2, 3, 4, 5, 6))
_MAX_FORCES_12 = np.array(
    [FOURIER_BALANCES[b].max_force_lw for b in range(1, 7)],
    dtype=np.float64,
)

# Normalized rhythmic onset/duration templates inside a normalized [0, 1] beat grid
RHYTHM_TEMPLATES: Dict[str, List[List[Tuple[float, float, float]]]] = {
    # Each entry: (start_frac, dur_frac, metric_strength in [0..1])
    "lyrical": [
        [(0.00, 0.25, 1.0), (0.25, 0.25, 0.5), (0.50, 0.35, 0.8), (0.85, 0.15, 0.4)],
        [(0.00, 0.375, 1.0), (0.375, 0.125, 0.4), (0.50, 0.25, 0.8), (0.75, 0.20, 0.5)],
        [(0.00, 0.25, 1.0), (0.25, 0.125, 0.4), (0.375, 0.125, 0.5), (0.50, 0.25, 0.8), (0.75, 0.25, 0.5)],
    ],
    "syncopated": [
        [(0.00, 0.1875, 1.0), (0.1875, 0.1875, 0.6), (0.375, 0.25, 0.85), (0.625, 0.125, 0.4), (0.75, 0.20, 0.7)],
        [(0.00, 0.125, 1.0), (0.125, 0.25, 0.75), (0.375, 0.125, 0.5), (0.50, 0.1875, 0.85), (0.6875, 0.25, 0.6)],
    ],
    "arpeggiated": [
        [(i * 0.125, 0.12, 1.0 if i % 4 == 0 else (0.75 if i % 2 == 0 else 0.45)) for i in range(8)],
        [(i * 0.1667, 0.155, 1.0 if i % 3 == 0 else 0.55) for i in range(6)],
    ],
    "ostinato": [
        [(0.00, 0.16, 1.0), (0.167, 0.16, 0.5), (0.333, 0.16, 0.7), (0.50, 0.16, 0.9), (0.667, 0.16, 0.5), (0.833, 0.15, 0.6)],
        [(0.00, 0.20, 1.0), (0.25, 0.20, 0.65), (0.50, 0.20, 0.85), (0.75, 0.20, 0.6)],
    ],
}


def midi_to_note_name(midi_note: int) -> str:
    """Convert a MIDI note number (0..127) into scientific pitch notation (e.g., 60 -> 'C4')."""
    n = int(midi_note)
    pc = n % 12
    octave = (n // 12) - 1
    return f"{PITCH_CLASS_NAMES[pc]}{octave}"


def invert_pc_vector(v: np.ndarray, axis: int = 0) -> np.ndarray:
    """
    Invert a 12-D pitch-class weight vector around pitch-class axis `axis`:
        I_axis(p) = (axis - p) mod 12.

    References:
        - Amiot, E. (2016). Music Through Fourier Space. Springer, Prop. 1.12.

    Equations (ASCII):
        v_inv[(axis - p) mod 12] = v[p]   for p = 0..11
        |F_{12, b}(v_inv)| == |F_{12, b}(v)|  for all b = 1..6

    Parameters:
        v (np.ndarray): 12-D pitch-class weight vector.
        axis (int): Inversion sum index in 0..11.

    Returns:
        np.ndarray: Inverted 12-D pitch-class vector with identical DFT magnitudes.
    """
    arr = np.asarray(v, dtype=np.float64).ravel()
    if arr.shape[0] != 12:
        raise ValueError(f"Expected 12-element vector, got shape {arr.shape}")
    out = np.zeros(12, dtype=np.float64)
    ax = int(axis) % 12
    for p in range(12):
        out[(ax - p) % 12] = arr[p]
    return out


def _forces_norm_vec_from_raw(v: np.ndarray) -> np.ndarray:
    """Fast vectorized normalized Fourier Balance vector F_{12, 1..6, norm} from raw PC weights."""
    norm2 = float(np.linalg.norm(v, ord=2))
    if norm2 <= 1e-12:
        return np.zeros(6, dtype=np.float64)
    w = v / norm2
    x = _SIN_MAT_12 @ w
    y = _COS_MAT_12 @ w
    return np.sqrt(x * x + y * y) / _MAX_FORCES_12


def optimize_pc_distribution_for_balance(
    target_forces_norm: Sequence[float],
    *,
    init_weights: Optional[Sequence[float]] = None,
    avoid_weights: Optional[Sequence[float]] = None,
    diversity_weight: float = 0.0,
    seed: int = 42,
    max_iter: int = 80,
) -> np.ndarray:
    """
    Solve the continuous Inverse Fourier Balance problem: find a non-negative 12-D
    pitch-class weight distribution w >= 0 (||w||_2 = 1) whose normalized Fourier
    balance vector F_{12, 1..6, norm}(w) closely matches `target_forces_norm`.

    When `avoid_weights` and `diversity_weight > 0` are supplied, searches for a
    homometric / Z-related alternative pitch-class set that achieves the same
    Fourier balance magnitudes while diverging from the original pitch classes.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer (Ch. 2: Phase retrieval
          and homometric / Z-related pitch-class distributions).

    Equations (ASCII):
        w(v) = v / ||v||_2,   v >= 0
        F_norm(w)_b = sqrt((S_b . w)^2 + (C_b . w)^2) / M_b    for b = 1..6
        Objective:
            min_{v >= 0}  sum_{b=1}^{6} (F_norm(w(v))_b - F*_b)^2
                        + lambda_div * (w(v) . w_avoid)^2

    Parameters:
        target_forces_norm (Sequence[float]): Desired 6-D normalized forces [F1..F6].
        init_weights (Optional[Sequence[float]]): Optional starting 12-D vector.
        avoid_weights (Optional[Sequence[float]]): Optional 12-D profile to diverge from.
        diversity_weight (float): Penalty weight on overlap with `avoid_weights`.
        seed (int): Random seed for reproducible initialization / multi-start search.
        max_iter (int): Maximum L-BFGS-B iterations.

    Returns:
        np.ndarray: Optimized L2-normalized non-negative 12-D pitch-class weight vector.
    """
    tgt = np.clip(np.asarray(target_forces_norm, dtype=np.float64).ravel()[:6], 0.0, 1.0)
    rng = np.random.default_rng(int(seed))

    avoid_u: Optional[np.ndarray] = None
    if avoid_weights is not None and diversity_weight > 0.0:
        av = np.maximum(0.0, np.asarray(avoid_weights, dtype=np.float64).ravel()[:12])
        an = float(np.linalg.norm(av, ord=2))
        if an > 1e-12:
            avoid_u = av / an

    def _loss(v: np.ndarray) -> float:
        v_pos = np.maximum(0.0, v)
        n2 = float(np.linalg.norm(v_pos, ord=2))
        if n2 <= 1e-12:
            return 10.0
        w = v_pos / n2
        f_cur = _forces_norm_vec_from_raw(w)
        err = float(np.sum((f_cur - tgt) ** 2))
        if avoid_u is not None:
            ov = float(np.dot(w, avoid_u))
            err += float(diversity_weight) * (ov * ov)
        return err

    starts: List[np.ndarray] = []
    if init_weights is not None and diversity_weight <= 1e-9:
        iw = np.maximum(1e-4, np.asarray(init_weights, dtype=np.float64).ravel()[:12])
        starts.append(iw / max(1e-12, float(np.linalg.norm(iw))))
    # Add seeded random starts to escape local minima (especially for homometric search)
    n_random = 3 if diversity_weight > 0.0 else 1
    for _ in range(n_random):
        r_vec = rng.uniform(0.05, 1.0, size=12)
        if avoid_u is not None:
            # Bias initialization away from avoid_u for stronger homometric contrast
            r_vec = np.maximum(0.02, r_vec * (1.15 - avoid_u))
        starts.append(r_vec / float(np.linalg.norm(r_vec)))

    best_w = starts[0]
    best_val = _loss(best_w)
    bounds = [(0.0, None)] * 12

    for x0 in starts:
        res = minimize(
            _loss,
            x0,
            method="L-BFGS-B",
            bounds=bounds,
            options={"maxiter": int(max_iter), "ftol": 1e-10},
        )
        cand = np.maximum(0.0, res.x)
        cn = float(np.linalg.norm(cand, ord=2))
        if cn > 1e-12:
            cand_u = cand / cn
            val = _loss(cand_u)
            if val < best_val:
                best_val = val
                best_w = cand_u

    return best_w


def _contour_target_midi(
    progress: float,
    shape: ContourShape,
    low_midi: int,
    high_midi: int,
    phrase_idx: int,
) -> float:
    """Compute melodic contour pitch target (in MIDI) at normalized phrase progress in [0, 1]."""
    u = max(0.0, min(1.0, float(progress)))
    span = float(max(6, high_midi - low_midi))
    mid = 0.5 * float(low_midi + high_midi)

    if shape == "arch":
        # Huron (2006) classic melodic arch peaking near golden section (u ~ 0.62)
        return float(low_midi) + 0.18 * span + 0.72 * span * math.sin(math.pi * (u ** 0.85))
    if shape == "ascending":
        return float(low_midi) + (0.15 + 0.75 * u) * span
    if shape == "descending":
        return float(high_midi) - (0.15 + 0.75 * u) * span
    if shape == "wave":
        return mid + 0.38 * span * math.sin(2.0 * math.pi * u + (phrase_idx % 2) * math.pi * 0.5)
    # call_response: antecedent rises toward half cadence, consequent arches down to resolution
    if phrase_idx % 2 == 0:
        return float(low_midi) + (0.25 + 0.60 * math.sin(0.65 * math.pi * u)) * span
    return float(low_midi) + (0.75 - 0.55 * u) * span


def _extract_target_forces_6d(win: Dict[str, Any]) -> np.ndarray:
    """Extract a 6-element normalized Fourier Balance array from a window dictionary."""
    fn = win.get("forces_norm", {})
    return np.array(
        [
            float(fn.get(b, fn.get(str(b), win.get(f"F12_{b}_norm", 0.0))) or 0.0)
            for b in range(1, 7)
        ],
        dtype=np.float64,
    )


def verify_melody_fourier_balance(
    source_windows: Sequence[Dict[str, Any]],
    melody_notes: Sequence[Dict[str, Any]],
    chord_events: Sequence[Dict[str, Any]],
    bass_notes: Sequence[Dict[str, Any]],
    target_forces_per_window: Optional[Sequence[np.ndarray]] = None,
) -> Dict[str, Any]:
    """
    Independently compute the realized Fourier Balance F(12, 1..6) of the generated
    Lead Melody and Full Arrangement per window via tethys_system.core.fourier_balance
    and quantify exact fidelity against the source (or morphed target) Fourier profile.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.

    Equations (ASCII):
        h_mel[k, p]   = sum_{n in Mel(k), pc(n)=p} dur(n) * (vel(n) / 127)
        h_full[k, p]  = h_mel[k, p] + 0.55 * h_chord[k, p] + 0.35 * h_bass[k, p]
        F_hat[k]      = normalize_by_theoretical_max(scalar_forces(L2(h[k])))
        RMSE          = sqrt(mean((F_hat - F_target)^2))
        Fidelity_pct  = 100 * clip(1 - RMSE / 0.5, 0, 1)
        CosineSim     = (F_hat . F_target) / (||F_hat||_2 * ||F_target||_2)

    Parameters:
        source_windows (Sequence[Dict[str, Any]]): Original analyzed window dicts.
        melody_notes (Sequence[Dict[str, Any]]): Generated lead melody notes.
        chord_events (Sequence[Dict[str, Any]]): Generated harmonic pad chord events.
        bass_notes (Sequence[Dict[str, Any]]): Generated bass notes.
        target_forces_per_window (Optional[Sequence[np.ndarray]]): Target 6-D forces per window.

    Returns:
        Dict[str, Any]: Global and per-window Fourier Balance verification metrics.
    """
    n_win = len(source_windows)
    mel_by_win: Dict[int, List[Dict[str, Any]]] = {i: [] for i in range(n_win)}
    chord_by_win: Dict[int, List[Dict[str, Any]]] = {i: [] for i in range(n_win)}
    bass_by_win: Dict[int, List[Dict[str, Any]]] = {i: [] for i in range(n_win)}

    for note in melody_notes:
        wi = int(note.get("window_index", note.get("window_id", 0)))
        if wi in mel_by_win:
            mel_by_win[wi].append(note)
    for ch in chord_events:
        wi = int(ch.get("window_index", ch.get("window_id", 0)))
        if wi in chord_by_win:
            chord_by_win[wi].append(ch)
    for bn in bass_notes:
        wi = int(bn.get("window_index", bn.get("window_id", 0)))
        if wi in bass_by_win:
            bass_by_win[wi].append(bn)

    per_window_verif: List[Dict[str, Any]] = []
    rmses_mel: List[float] = []
    rmses_arr: List[float] = []
    cos_mel: List[float] = []
    cos_arr: List[float] = []
    hd_errs: List[float] = []

    global_src_pc = np.zeros(12, dtype=np.float64)
    global_mel_pc = np.zeros(12, dtype=np.float64)
    global_arr_pc = np.zeros(12, dtype=np.float64)

    for idx, sw in enumerate(source_windows):
        src_f = (
            np.asarray(target_forces_per_window[idx], dtype=np.float64)
            if target_forces_per_window is not None and idx < len(target_forces_per_window)
            else _extract_target_forces_6d(sw)
        )
        src_pc = np.asarray(sw.get("pc_weights_l1", sw.get("pc_weights_norm", np.ones(12))), dtype=np.float64)[:12]
        global_src_pc += np.maximum(0.0, src_pc)

        h_mel = np.zeros(12, dtype=np.float64)
        for n in mel_by_win[idx]:
            pc = int(n["pc"]) % 12
            w_ev = float(n["duration_sec"]) * (float(n.get("velocity", 88)) / 100.0)
            h_mel[pc] += max(1e-4, w_ev)

        h_ch = np.zeros(12, dtype=np.float64)
        for ch in chord_by_win[idx]:
            dur_c = float(ch.get("duration_sec", 1.0))
            for mn, mv in zip(ch.get("midi_notes", []), ch.get("velocities", [])):
                h_ch[int(mn) % 12] += dur_c * (float(mv) / 100.0)

        h_bs = np.zeros(12, dtype=np.float64)
        for bn in bass_by_win[idx]:
            h_bs[int(bn["pc"]) % 12] += float(bn["duration_sec"]) * (float(bn.get("velocity", 80)) / 100.0)

        h_arr = h_mel + 0.45 * h_ch + 0.25 * h_bs
        global_mel_pc += h_mel
        global_arr_pc += h_arr

        mel_raw_dict = scalar_forces(normalize_pc_vector(h_mel, mode="l2"))
        mel_norm_dict = normalize_by_theoretical_max(mel_raw_dict)
        mel_f = np.array([float(mel_norm_dict[b]) for b in range(1, 7)], dtype=np.float64)

        arr_raw_dict = scalar_forces(normalize_pc_vector(h_arr, mode="l2"))
        arr_norm_dict = normalize_by_theoretical_max(arr_raw_dict)
        arr_f = np.array([float(arr_norm_dict[b]) for b in range(1, 7)], dtype=np.float64)

        rmse_m = float(np.sqrt(np.mean((mel_f - src_f) ** 2)))
        rmse_a = float(np.sqrt(np.mean((arr_f - src_f) ** 2)))

        denom_m = float(np.linalg.norm(mel_f) * np.linalg.norm(src_f))
        c_m = float(np.dot(mel_f, src_f) / denom_m) if denom_m > 1e-12 else 1.0
        denom_a = float(np.linalg.norm(arr_f) * np.linalg.norm(src_f))
        c_a = float(np.dot(arr_f, src_f) / denom_a) if denom_a > 1e-12 else 1.0

        hd_src = float(src_f[4] - src_f[3])
        hd_mel = float(mel_f[4] - mel_f[3])
        hd_arr = float(arr_f[4] - arr_f[3])

        rmses_mel.append(rmse_m)
        rmses_arr.append(rmse_a)
        cos_mel.append(c_m)
        cos_arr.append(c_a)
        hd_errs.append(abs(hd_mel - hd_src))

        per_window_verif.append({
            "window_index": idx,
            "window_id": int(sw.get("window_id", idx)),
            "start_sec": round(float(sw.get("start_sec", 0.0)), 4),
            "end_sec": round(float(sw.get("end_sec", 0.0)), 4),
            "target_forces_norm": {b: round(float(src_f[b - 1]), 4) for b in range(1, 7)},
            "melody_forces_norm": {b: round(float(mel_f[b - 1]), 4) for b in range(1, 7)},
            "arrangement_forces_norm": {b: round(float(arr_f[b - 1]), 4) for b in range(1, 7)},
            "melody_rmse": round(rmse_m, 4),
            "arrangement_rmse": round(rmse_a, 4),
            "melody_cosine_sim": round(c_m, 4),
            "arrangement_cosine_sim": round(c_a, 4),
            "h_delta_target": round(hd_src, 4),
            "h_delta_melody": round(hd_mel, 4),
            "h_delta_arrangement": round(hd_arr, 4),
        })

    mean_rmse_mel = float(np.mean(rmses_mel)) if rmses_mel else 0.0
    mean_rmse_arr = float(np.mean(rmses_arr)) if rmses_arr else 0.0
    mean_cos_mel = float(np.mean(cos_mel)) if cos_mel else 1.0
    mean_cos_arr = float(np.mean(cos_arr)) if cos_arr else 1.0

    # Global mean target vs melody 6D forces for summary radar/bar display
    if per_window_verif:
        mean_tgt_6d = [
            round(float(np.mean([pv["target_forces_norm"][b] for pv in per_window_verif])), 4)
            for b in range(1, 7)
        ]
        mean_mel_6d = [
            round(float(np.mean([pv["melody_forces_norm"][b] for pv in per_window_verif])), 4)
            for b in range(1, 7)
        ]
        mean_arr_6d = [
            round(float(np.mean([pv["arrangement_forces_norm"][b] for pv in per_window_verif])), 4)
            for b in range(1, 7)
        ]
    else:
        mean_tgt_6d = [0.0] * 6
        mean_mel_6d = [0.0] * 6
        mean_arr_6d = [0.0] * 6

    fidelity_mel_pct = round(100.0 * max(0.0, min(1.0, 1.0 - mean_rmse_mel)), 2)
    fidelity_arr_pct = round(100.0 * max(0.0, min(1.0, 1.0 - mean_rmse_arr)), 2)

    return {
        "mean_melody_rmse": round(mean_rmse_mel, 4),
        "mean_arrangement_rmse": round(mean_rmse_arr, 4),
        "melody_fidelity_pct": fidelity_mel_pct,
        "arrangement_fidelity_pct": fidelity_arr_pct,
        "melody_cosine_similarity": round(mean_cos_mel, 4),
        "arrangement_cosine_similarity": round(mean_cos_arr, 4),
        "mean_h_delta_error": round(float(np.mean(hd_errs)), 4) if hd_errs else 0.0,
        "global_target_forces_6d": mean_tgt_6d,
        "global_melody_forces_6d": mean_mel_6d,
        "global_arrangement_forces_6d": mean_arr_6d,
        "per_window": per_window_verif,
    }


def generate_fourier_constrained_melody(
    windows: Sequence[Dict[str, Any]],
    *,
    variation_mode: VariationMode = "iso_balance_exact",
    seed: int = 1,
    contour: ContourShape = "arch",
    rhythm_style: RhythmStyle = "lyrical",
    bpm: float = 120.0,
    transpose_semitones: int = 0,
    invert_harmony: bool = False,
    register_low_midi: int = 60,
    register_high_midi: int = 81,
    density_scale: float = 1.0,
    voicing_mode: str = "drop_2_voice_leading",
    morph_deltas: Optional[Dict[int, float]] = None,
    max_windows: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Generate a complete, repeatable musical composition (Lead Melody + Voiced Chords +
    Bass Line + Creative Guide + Fourier Balance Verification) constrained to match
    (or intentionally morph) the input song's window-by-window Fourier Balance profile.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.
        - Huron, D. (2006). Sweet Anticipation. MIT Press.

    Equations (ASCII):
        Per window k, target normalized Fourier vector F*_k in [0, 1]^6:
            - iso_balance_exact:      F*_k = F_source(k),  w*_k = w_source(k)
            - transposed_inverted:    w*_k = I(T_s(w_source(k))),  |F*_k| == |F_source(k)|
            - homometric_z_variation: w*_k = argmin_w (||F_norm(w) - F_source(k)||^2 + lam*(w.w_src)^2)
            - balance_morph:          F*_k = clip(F_source(k) + delta_F, 0, 1), w*_k = inverse_DFT(F*_k)
        At each melodic slot i with duration d_i, select MIDI pitch m maximizing:
            Score(m) = -3.8 * ||F_norm(h_curr + d_i * e_{m mod 12}) - F*_k||_2
                     + 1.6 * max(0, p*_{m mod 12} - p_curr_{m mod 12})
                     + 0.42 * exp(-|m - m_prev| / 4.5)
                     + 0.30 * exp(-|m - m_contour(u_i)| / 6.5)
                     + 0.22 * I(strong_beat and pc in chord_or_scale)
                     + noise(seed)

    Parameters:
        windows (Sequence[Dict[str, Any]]): Analyzed time windows from source audio.
        variation_mode (VariationMode): Generation strategy.
        seed (int): Random seed for repeatable variations (different seeds => fresh melodies).
        contour (ContourShape): Melodic phrase contour ('arch', 'wave', 'ascending', 'descending', 'call_response').
        rhythm_style (RhythmStyle): Rhythmic texture ('lyrical', 'syncopated', 'arpeggiated', 'ostinato').
        bpm (float): Reference compositional tempo in BPM.
        transpose_semitones (int): Semitone shift for 'transposed_inverted' or global shift.
        invert_harmony (bool): Apply pitch-class inversion I_0 (preserves DFT magnitudes identically).
        register_low_midi (int): Lowest MIDI pitch for lead melody (default C4 = 60).
        register_high_midi (int): Highest MIDI pitch for lead melody (default A5 = 81).
        density_scale (float): Rhythmic density multiplier in [0.5, 2.0].
        voicing_mode (str): Chord accompaniment voicing strategy.
        morph_deltas (Optional[Dict[int, float]]): Optional {b: delta} shifts for balance_morph mode.
        max_windows (Optional[int]): Optional cap on number of windows to compose.

    Returns:
        Dict[str, Any]: Full composition dictionary with 'lead_melody', 'chord_events',
            'bass_line', 'verification', 'creative_guide', and 'window_blueprint'.
    """
    src_windows = list(windows[: int(max_windows)]) if max_windows else list(windows)
    if not src_windows:
        raise ValueError("Cannot generate melody from an empty window list.")

    rng = np.random.default_rng(int(seed) * 7919 + 17)
    low_m = max(48, min(72, int(register_low_midi)))
    high_m = max(low_m + 10, min(92, int(register_high_midi)))
    bpm_val = max(40.0, min(220.0, float(bpm)))
    dens = max(0.5, min(2.0, float(density_scale)))

    # Normalize morph deltas cleanly
    deltas_6 = np.zeros(6, dtype=np.float64)
    if morph_deltas:
        for b_key, dv in morph_deltas.items():
            bi = int(b_key)
            if 1 <= bi <= 6:
                deltas_6[bi - 1] = float(dv)

    # Effective transposition / inversion
    eff_shift = int(transpose_semitones) % 12
    if variation_mode == "transposed_inverted" and eff_shift == 0 and not invert_harmony:
        # Pick a musical non-zero circle-of-fifths transposition deterministically from seed
        fifth_shifts = [7, 5, 2, 9, 4, 10, 3, 8]
        eff_shift = fifth_shifts[int(seed) % len(fifth_shifts)]

    # Build contiguous non-overlapping compositional timeline matching source audio span
    comp_spans: List[Tuple[float, float]] = []
    n_src = len(src_windows)
    for idx, sw in enumerate(src_windows):
        s_sec = float(sw.get("sequence_start_sec", sw.get("start_sec", idx * 2.0)))
        if idx + 1 < n_src:
            next_s = float(src_windows[idx + 1].get("sequence_start_sec", src_windows[idx + 1].get("start_sec", s_sec + 2.0)))
            e_sec = next_s if next_s > s_sec + 0.15 else float(sw.get("sequence_end_sec", sw.get("end_sec", s_sec + 2.0)))
        else:
            e_sec = float(sw.get("sequence_end_sec", sw.get("end_sec", s_sec + 2.0)))
        if e_sec <= s_sec + 0.1:
            e_sec = s_sec + 2.0
        comp_spans.append((s_sec, e_sec))

    # Re-anchor timeline to start at 0.0 for clean playback and export
    t_origin = comp_spans[0][0] if comp_spans else 0.0
    comp_spans = [(max(0.0, s - t_origin), max(0.1, e - t_origin)) for s, e in comp_spans]
    total_duration_sec = comp_spans[-1][1] if comp_spans else 0.0

    # Musical phrase form labels (A, A', B, A'' repeating every 4 windows)
    form_cycle = ["A (Theme)", "A' (Answer)", "B (Contrast)", "A'' (Return)"]
    rhythm_bank = RHYTHM_TEMPLATES.get(rhythm_style, RHYTHM_TEMPLATES["lyrical"])

    lead_melody: List[Dict[str, Any]] = []
    chord_events: List[Dict[str, Any]] = []
    bass_line: List[Dict[str, Any]] = []
    window_blueprint: List[Dict[str, Any]] = []
    target_forces_list: List[np.ndarray] = []

    prev_midi: int = (low_m + high_m) // 2
    prev_chord_midis: Optional[List[int]] = None
    motif_intervals_a: Optional[List[int]] = None
    note_id_counter = 0

    for idx, sw in enumerate(src_windows):
        s_sec, e_sec = comp_spans[idx]
        win_dur = max(0.25, e_sec - s_sec)
        phrase_label = form_cycle[idx % 4]

        # 1. Determine target 6-D Fourier Balance and target 12-D pitch-class profile
        src_forces_6d = _extract_target_forces_6d(sw)
        src_pc_raw = np.asarray(
            sw.get("pc_weights_norm", sw.get("pc_weights_l1", np.ones(12))),
            dtype=np.float64,
        )[:12]
        if float(np.linalg.norm(src_pc_raw)) <= 1e-12:
            src_pc_raw = np.ones(12, dtype=np.float64)

        if variation_mode == "transposed_inverted":
            w_mod = rotate_pc(src_pc_raw, eff_shift) if eff_shift != 0 else src_pc_raw.copy()
            if invert_harmony:
                w_mod = invert_pc_vector(w_mod, axis=(eff_shift * 2) % 12)
            target_w = normalize_pc_vector(w_mod, mode="l2")
            target_forces_6d = _forces_norm_vec_from_raw(target_w)
        elif variation_mode == "homometric_z_variation":
            # Find alternative pitch-class distribution with SAME Fourier Balance magnitudes
            target_forces_6d = src_forces_6d.copy()
            target_w = optimize_pc_distribution_for_balance(
                target_forces_6d,
                avoid_weights=src_pc_raw,
                diversity_weight=0.14,
                seed=int(seed) * 101 + idx * 17,
            )
        elif variation_mode == "balance_morph":
            # Apply user morphing deltas smoothly (with optional gentle arch modulation)
            morph_factor = 0.75 + 0.25 * math.sin(math.pi * (idx + 0.5) / max(1, n_src))
            target_forces_6d = np.clip(src_forces_6d + deltas_6 * morph_factor, 0.02, 0.98)
            target_w = optimize_pc_distribution_for_balance(
                target_forces_6d,
                init_weights=src_pc_raw,
                diversity_weight=0.0,
                seed=int(seed) * 131 + idx * 19,
            )
        else:
            # iso_balance_exact: preserve exact Fourier Balance of source window
            w_mod = rotate_pc(src_pc_raw, eff_shift) if eff_shift != 0 else src_pc_raw.copy()
            if invert_harmony:
                w_mod = invert_pc_vector(w_mod, axis=0)
            target_w = normalize_pc_vector(w_mod, mode="l2")
            # Re-verify target forces directly on target_w (and refine if source used frame_robust median)
            direct_f = _forces_norm_vec_from_raw(target_w)
            if float(np.sqrt(np.mean((direct_f - src_forces_6d) ** 2))) > 0.04:
                target_w = optimize_pc_distribution_for_balance(
                    src_forces_6d,
                    init_weights=target_w,
                    diversity_weight=0.0,
                    seed=int(seed) * 97 + idx * 13,
                )
                target_forces_6d = src_forces_6d.copy()
            else:
                target_forces_6d = src_forces_6d.copy()

        target_forces_list.append(target_forces_6d)
        target_p_l1 = normalize_pc_vector(target_w, mode="l1")

        # 2. Derive window's musical harmony, key, and Fourier-recommended scale on target_w
        f_info = analyze_single_pc_vector_fourier(target_w, norm="l2")
        ton_info = recognize_window_key_and_mode(target_w)
        # Determine best chord matching target_w
        if sw.get("chord_override"):
            # Chord planned by the caller on this window's final target (engine/chord_markov.py).
            win_chord = str(sw["chord_override"])
        elif variation_mode == "iso_balance_exact" and eff_shift == 0 and not invert_harmony:
            win_chord = str(sw.get("hmm_chord", "C"))
        else:
            t_pc = int(ton_info.get("key_tonic_pc", 0))
            is_min = str(ton_info.get("key_mode", "major")).lower().startswith("min")
            win_chord = PITCH_CLASS_NAMES[t_pc] + ("m" if is_min else "")

        advisor = FourierCompositionAdvisor.recommend_for_window(f_info, ton_info, win_chord)
        chord_pcs = set(chord_label_to_pcs(win_chord))
        scale_pcs = set(int(p) % 12 for p in advisor.get("recommended_pcs", ton_info.get("church_mode_pcs", [0, 2, 4, 5, 7, 9, 11])))
        # Also allow the top-6 salient pitch classes of target_w so exact Fourier matching is never artificially starved
        top_target_pcs = set(int(p) for p in np.argsort(target_p_l1)[::-1][:6] if target_p_l1[p] > 0.04)
        allowed_pcs = scale_pcs | chord_pcs | top_target_pcs

        # 3. Build rhythmic grid for this window
        # Scale number of sub-bars cleanly with window duration and density_scale
        beats_in_win = win_dur * (bpm_val / 60.0)
        n_cycles = max(1, min(4, int(round((beats_in_win / 4.0) * dens))))
        cycle_dur = win_dur / float(n_cycles)

        slots: List[Tuple[float, float, float]] = []
        for cyc in range(n_cycles):
            # Reuse rhythmic pattern on A / A'' for motivic unity, contrast on B
            if idx % 4 == 2 and len(rhythm_bank) > 1:
                pat = rhythm_bank[(int(seed) + 1) % len(rhythm_bank)]
            else:
                pat = rhythm_bank[(int(seed) + cyc) % len(rhythm_bank)]
            c_start = s_sec + cyc * cycle_dur
            for st_f, du_f, strength in pat:
                ev_s = c_start + st_f * cycle_dur
                ev_d = max(0.08, du_f * cycle_dur * 0.94)
                if ev_s + ev_d > e_sec:
                    ev_d = max(0.06, e_sec - ev_s)
                if ev_d >= 0.06:
                    slots.append((ev_s, ev_d, strength))

        # 4. Fourier-Balance-Guided Melodic Pitch Selection inside this window
        h_win = np.zeros(12, dtype=np.float64)
        win_melody_notes: List[Dict[str, Any]] = []
        candidate_midis = [m for m in range(low_m, high_m + 1) if (m % 12) in allowed_pcs]
        if not candidate_midis:
            candidate_midis = list(range(low_m, high_m + 1))

        # Slight variation temperature so different seeds yield distinct yet faithful melodies
        jitter_amp = 0.085 if variation_mode == "iso_balance_exact" else 0.14
        motif_step_idx = 0

        for s_idx, (ev_s, ev_d, strength) in enumerate(slots):
            # Subtle phrase breathing rest at end of 4-window cadence
            if s_idx == len(slots) - 1 and (idx % 4 == 3) and len(slots) >= 4:
                continue

            u_prog = float(s_idx) / float(max(1, len(slots) - 1))
            contour_m = _contour_target_midi(u_prog, contour, low_m, high_m, idx)

            # Optional motivic echo from phrase A on phrase A' / A''
            motif_target_m: Optional[int] = None
            if (idx % 4 in (1, 3)) and motif_intervals_a and motif_step_idx < len(motif_intervals_a):
                motif_target_m = int(np.clip(prev_midi + motif_intervals_a[motif_step_idx], low_m, high_m))
                motif_step_idx += 1

            h_sum = float(np.sum(h_win))
            p_curr = (h_win / h_sum) if h_sum > 1e-12 else np.zeros(12, dtype=np.float64)

            best_m = candidate_midis[0]
            best_score = -1e9

            # Precompute Fourier balance error for each unique pitch class in candidate_midis
            unique_cand_pcs = sorted(set(m % 12 for m in candidate_midis))
            pc_fb_scores: Dict[int, float] = {}
            for pc in unique_cand_pcs:
                h_trial = h_win.copy()
                h_trial[pc] += ev_d * (0.75 + 0.25 * strength)
                f_trial = _forces_norm_vec_from_raw(h_trial)
                fb_err = float(np.linalg.norm(f_trial - target_forces_6d, ord=2))
                deficit = max(0.0, float(target_p_l1[pc] - p_curr[pc]))
                # Strong-beat anchoring to chord/top-weight tones
                anchor = 0.0
                if strength >= 0.8:
                    if pc in chord_pcs:
                        anchor += 0.22
                    elif pc in scale_pcs:
                        anchor += 0.10
                else:
                    if pc in scale_pcs:
                        anchor += 0.08
                pc_fb_scores[pc] = -3.8 * fb_err + 1.65 * deficit + anchor

            for m in candidate_midis:
                pc = m % 12
                step_dist = abs(m - prev_midi)
                # Huron (2006) pitch proximity with mild penalty on exact repeated monotone > 1 step
                if step_dist == 0:
                    prox = 0.16
                elif step_dist <= 4:
                    prox = 0.44 * math.exp(-step_dist / 5.0)
                else:
                    prox = 0.34 * math.exp(-step_dist / 4.2)

                cont_score = 0.30 * math.exp(-abs(m - contour_m) / 6.5)
                motif_bonus = (
                    0.26 * math.exp(-abs(m - motif_target_m) / 2.5)
                    if motif_target_m is not None
                    else 0.0
                )
                noise = float(rng.normal(0.0, jitter_amp))
                sc = pc_fb_scores[pc] + prox + cont_score + motif_bonus + noise
                if sc > best_score:
                    best_score = sc
                    best_m = m

            vel = int(np.clip(round(68 + 34 * strength + rng.integers(-5, 6)), 52, 114))
            chosen_pc = best_m % 12
            h_win[chosen_pc] += ev_d * (float(vel) / 100.0)

            role = (
                "chord_tone"
                if chosen_pc in chord_pcs
                else ("scale_tone" if chosen_pc in scale_pcs else "color_tone")
            )
            note_ev = {
                "note_id": note_id_counter,
                "window_index": idx,
                "window_id": int(sw.get("window_id", idx)),
                "start_sec": round(ev_s, 4),
                "end_sec": round(ev_s + ev_d, 4),
                "duration_sec": round(ev_d, 4),
                "midi": int(best_m),
                "pc": int(chosen_pc),
                "pitch_name": midi_to_note_name(best_m),
                "velocity": vel,
                "metric_strength": round(float(strength), 2),
                "role": role,
                "phrase": phrase_label,
            }
            win_melody_notes.append(note_ev)
            lead_melody.append(note_ev)
            prev_midi = best_m
            note_id_counter += 1

        # Record phrase A's melodic interval motif for subsequent A' / A'' thematic coherence
        if idx == 0 and len(win_melody_notes) >= 2:
            motif_intervals_a = [
                win_melody_notes[j]["midi"] - win_melody_notes[j - 1]["midi"]
                for j in range(1, min(6, len(win_melody_notes)))
            ]

        # 5. Voiced Chord Accompaniment & Bass Line for this window
        voiced = build_chord_voicing(
            chord_label=win_chord,
            voicing_mode=voicing_mode,
            prev_midi_notes=prev_chord_midis,
            pc_weights=target_p_l1.tolist(),
            base_octave=3,
        )
        ch_midis = [n for n, _ in voiced]
        ch_vels = [max(42, int(v * 0.78)) for _, v in voiced]
        prev_chord_midis = ch_midis

        chord_events.append({
            "window_index": idx,
            "window_id": int(sw.get("window_id", idx)),
            "start_sec": round(s_sec, 4),
            "end_sec": round(e_sec, 4),
            "duration_sec": round(win_dur, 4),
            "chord_label": win_chord,
            "midi_notes": ch_midis,
            "note_names": [midi_to_note_name(m) for m in ch_midis],
            "velocities": ch_vels,
            "F4_norm": round(float(target_forces_6d[3]), 4),
            "F5_norm": round(float(target_forces_6d[4]), 4),
        })

        # Bass note (Octave 2: C2=36..B2=47) with gentle half-window fifth movement on longer windows
        root_pc = chord_label_to_pcs(win_chord)[0]
        fifth_pc = (root_pc + 7) % 12
        bass_root_midi = 36 + root_pc
        if bass_root_midi < 38:
            bass_root_midi += 12  # Keep resonant low cello/piano bass register
        if win_dur >= 2.2:
            half_d = win_dur * 0.5
            bass_line.append({
                "window_index": idx,
                "window_id": int(sw.get("window_id", idx)),
                "start_sec": round(s_sec, 4),
                "end_sec": round(s_sec + half_d, 4),
                "duration_sec": round(half_d, 4),
                "midi": int(bass_root_midi),
                "pc": int(root_pc),
                "pitch_name": midi_to_note_name(bass_root_midi),
                "velocity": 78,
            })
            bass_fifth_midi = 36 + fifth_pc
            if abs(bass_fifth_midi - bass_root_midi) > 7:
                bass_fifth_midi += 12 if bass_fifth_midi < bass_root_midi else -12
            bass_line.append({
                "window_index": idx,
                "window_id": int(sw.get("window_id", idx)),
                "start_sec": round(s_sec + half_d, 4),
                "end_sec": round(e_sec, 4),
                "duration_sec": round(win_dur - half_d, 4),
                "midi": int(bass_fifth_midi),
                "pc": int(fifth_pc),
                "pitch_name": midi_to_note_name(bass_fifth_midi),
                "velocity": 70,
            })
        else:
            bass_line.append({
                "window_index": idx,
                "window_id": int(sw.get("window_id", idx)),
                "start_sec": round(s_sec, 4),
                "end_sec": round(e_sec, 4),
                "duration_sec": round(win_dur, 4),
                "midi": int(bass_root_midi),
                "pc": int(root_pc),
                "pitch_name": midi_to_note_name(bass_root_midi),
                "velocity": 78,
            })

        window_blueprint.append({
            "window_index": idx,
            "window_id": int(sw.get("window_id", idx)),
            "start_sec": round(s_sec, 4),
            "end_sec": round(e_sec, 4),
            "duration_sec": round(win_dur, 4),
            "phrase": phrase_label,
            "key_name": ton_info.get("key_name", "C Major"),
            "key_tonic": ton_info.get("key_tonic", "C"),
            "key_tonic_pc": int(ton_info.get("key_tonic_pc", 0)),
            "key_mode": ton_info.get("key_mode", "major"),
            "church_mode": ton_info.get("church_mode", "C Ionian"),
            "chord": win_chord,
            "recommended_scale": advisor.get("recommended_scale_name", ""),
            "recommended_notes": advisor.get("recommended_notes", []),
            "suggested_extensions": advisor.get("Suggested_Extensions", []),
            "orchestration_advice": advisor.get("orchestration_advice", ""),
            "note_count": len(win_melody_notes),
            "target_forces_norm": {b: round(float(target_forces_6d[b - 1]), 4) for b in range(1, 7)},
            "target_pc_weights_l1": np.round(target_p_l1, 5).tolist(),
            "H_delta_target": round(float(target_forces_6d[4] - target_forces_6d[3]), 4),
        })

    # 6. Independent Fourier Balance Fidelity Verification
    verification = verify_melody_fourier_balance(
        source_windows=src_windows,
        melody_notes=lead_melody,
        chord_events=chord_events,
        bass_notes=bass_line,
        target_forces_per_window=target_forces_list,
    )

    # 7. Detailed Creative Assistance Guide
    all_midis = [n["midi"] for n in lead_melody] or [60]
    intervals = [abs(all_midis[i] - all_midis[i - 1]) for i in range(1, len(all_midis))]
    stepwise_pct = (
        round(100.0 * sum(1 for iv in intervals if iv <= 2) / float(len(intervals)), 1)
        if intervals
        else 100.0
    )
    avg_interval = round(float(np.mean(intervals)), 2) if intervals else 0.0
    mean_f5 = float(verification["global_melody_forces_6d"][4])
    mean_f4 = float(verification["global_melody_forces_6d"][3])
    mean_f6 = float(verification["global_melody_forces_6d"][5])

    if mean_f6 >= max(mean_f5, mean_f4) and mean_f6 >= 0.30:
        suggested_lead_inst = "Celesta, harp, or solo flute (whole-tone color)"
    elif mean_f4 > mean_f5 + 0.05:
        suggested_lead_inst = "Solo Woodwind, muted brass, or analog synth lead (octatonic tension)"
    else:
        suggested_lead_inst = "Concert Grand Piano, solo violin, or Rhodes electric piano (diatonic clarity)"

    creative_guide = {
        "variation_mode": variation_mode,
        "seed": int(seed),
        "contour": contour,
        "rhythm_style": rhythm_style,
        "bpm": bpm_val,
        "transpose_semitones": eff_shift,
        "invert_harmony": bool(invert_harmony),
        "total_duration_sec": round(total_duration_sec, 3),
        "n_windows": len(src_windows),
        "n_melody_notes": len(lead_melody),
        "pitch_range": f"{midi_to_note_name(min(all_midis))} - {midi_to_note_name(max(all_midis))}",
        "lowest_midi": int(min(all_midis)),
        "highest_midi": int(max(all_midis)),
        "stepwise_motion_pct": stepwise_pct,
        "mean_melodic_interval_semitones": avg_interval,
        "notes_per_second": round(len(lead_melody) / max(0.1, total_duration_sec), 2),
        "chord_progression": [wb["chord"] for wb in window_blueprint],
        "phrase_form": [wb["phrase"] for wb in window_blueprint],
        "recommended_lead_instrument": suggested_lead_inst,
        "mixing_recipe": {
            "lead_melody_db": "0.0 dB (center pan, light stereo delay and reverb)",
            "harmonic_pad_db": "-6.5 dB (wide stereo, CC74 low-pass cutoff tracks F4 tension)",
            "bass_foundation_db": "-3.5 dB (mono center, clean low octave)",
            "duet_blend_tip": "Set the synthesized arrangement 4 dB below the source recording for clear acoustic blend.",
        },
        "balance_summary_note": (
            f"The lead melody matches the target Fourier balance with {verification['melody_fidelity_pct']:.1f}% fidelity "
            f"(cosine {verification['melody_cosine_similarity']:.3f}, RMSE {verification['mean_melody_rmse']:.4f}). "
            f"The full arrangement reaches {verification['arrangement_fidelity_pct']:.1f}%."
        ),
    }

    return {
        "composition_id": f"comp_{variation_mode}_s{int(seed)}",
        "parameters": {
            "variation_mode": variation_mode,
            "seed": int(seed),
            "contour": contour,
            "rhythm_style": rhythm_style,
            "bpm": bpm_val,
            "transpose_semitones": eff_shift,
            "invert_harmony": bool(invert_harmony),
            "register_low_midi": low_m,
            "register_high_midi": high_m,
            "density_scale": dens,
            "voicing_mode": voicing_mode,
            "morph_deltas": {int(b + 1): round(float(deltas_6[b]), 4) for b in range(6)},
        },
        "total_duration_sec": round(total_duration_sec, 4),
        "lead_melody": lead_melody,
        "chord_events": chord_events,
        "bass_line": bass_line,
        "window_blueprint": window_blueprint,
        "verification": verification,
        "creative_guide": creative_guide,
    }


def generate_variation_batch(
    windows: Sequence[Dict[str, Any]],
    *,
    n_variations: int = 3,
    base_seed: int = 1,
    variation_mode: VariationMode = "iso_balance_exact",
    bpm: float = 120.0,
    morph_deltas: Optional[Dict[int, float]] = None,
) -> List[Dict[str, Any]]:
    """
    Generate a diverse batch of distinct musical variations sharing the same
    Fourier Balance profile across contrasting contours and rhythmic textures.
    """
    presets: List[Tuple[ContourShape, RhythmStyle]] = [
        ("arch", "lyrical"),
        ("wave", "syncopated"),
        ("call_response", "arpeggiated"),
        ("ascending", "ostinato"),
    ]
    out: List[Dict[str, Any]] = []
    count = max(1, min(6, int(n_variations)))
    for i in range(count):
        c_shape, r_style = presets[i % len(presets)]
        comp = generate_fourier_constrained_melody(
            windows,
            variation_mode=variation_mode,
            seed=int(base_seed) + i,
            contour=c_shape,
            rhythm_style=r_style,
            bpm=bpm,
            morph_deltas=morph_deltas,
        )
        out.append(comp)
    return out
