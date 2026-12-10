"""
Six Linked Aesthetic Views Data Builder & Publication-Grade Figure Exporter.

Provides:
    1. `build_six_views_payload`: Builds compact (< 80 KB) JSON payloads for the
       6 linked interactive frontend views:
         - View 1: Multi-Resolution Waveform + 12-PC Chroma Spectrogram + Window Track
         - View 2: Fourier Balance F(12, 1..6) Evolution + H_delta Tension Arc
         - View 3: Circle-of-Fifths Tonality Ribbon + HMM/Median Chords + Active PC Piano Roll
         - View 4: Hexagonal Fourier Radar + Quinn/Amiot 12-PC Phasor Compass
         - View 5: Neo-Riemannian Tonnetz 2D Lattice Path & Convex Hull
         - View 6: Multi-Audio (F5_norm, F4_norm) Topological Phase-Space + 95% Ellipse
    2. `export_publication_figure`: Generates 300/600 DPI PNG, lossless SVG, or PDF
       multi-panel figures in either 'abyssal_dark' or 'manuscript_light' theme.
    3. `export_interactive_html_report`: Generates a standalone single-file interactive
       HTML report containing all window metrics, tables, and embedded SVG plots.
"""
from __future__ import annotations

import base64
import io
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Polygon
import numpy as np

from tethys_harmony_studio.config.scales_and_modes import (
    CIRCLE_OF_FIFTHS_ORDER,
    PITCH_CLASS_NAMES,
)
from tethys_harmony_studio.engine.audio_cache import CachedAudioFeatures
from tethys_harmony_studio.ui.theme import (
    FOURIER_BALANCE_COLORS,
    FOURIER_BALANCE_LABELS,
    QUALITY_STATUS_COLORS,
    get_h_delta_color,
    get_pitch_class_color,
    get_theme,
)


def compute_confidence_ellipse_2d(
    x: Sequence[float],
    y: Sequence[float],
    chi2_val: float = 5.991,
    n_points: int = 48,
) -> Dict[str, Any]:
    """
    Compute the 95% bivariate Gaussian confidence ellipse in the 2D (F5_norm, F4_norm)
    Fourier balance plane via eigenvalue decomposition of the 2x2 covariance matrix.

    References:
        - Johnson, R. A., & Wichern, D. W. (2007). Applied Multivariate Statistical Analysis
          (6th ed.). Pearson. (Section 4.2: The Multivariate Normal Distribution).

    Equations (ASCII):
        mu    = [mean(x), mean(y)]^T
        Sigma = cov(x, y)
        Sigma * v_i = lambda_i * v_i   (lambda_1 >= lambda_2 >= 0)
        width  = 2 * sqrt(chi2_0.95 * lambda_1)
        height = 2 * sqrt(chi2_0.95 * lambda_2)
        angle  = atan2(v_{1, y}, v_{1, x}) * 180 / pi

    Parameters:
        x (Sequence[float]): Horizontal coordinates (F5_norm).
        y (Sequence[float]): Vertical coordinates (F4_norm).
        chi2_val (float): Chi-square critical value for df=2 at 95% confidence (5.991).
        n_points (int): Number of polygon boundary points for frontend rendering.

    Returns:
        Dict[str, Any]: Center, semi-axes, rotation angle (deg), and boundary coordinates.
    """
    xa = np.asarray(x, dtype=np.float64).ravel()
    ya = np.asarray(y, dtype=np.float64).ravel()
    mask = np.isfinite(xa) & np.isfinite(ya)
    xa = xa[mask]
    ya = ya[mask]

    if xa.size == 0:
        return {
            "center_x": 0.0,
            "center_y": 0.0,
            "width": 0.05,
            "height": 0.05,
            "angle_deg": 0.0,
            "points_x": [],
            "points_y": [],
        }

    cx = float(np.mean(xa))
    cy = float(np.mean(ya))
    if xa.size < 3:
        r = 0.04
        theta = np.linspace(0.0, 2.0 * np.pi, n_points, endpoint=True)
        return {
            "center_x": round(cx, 5),
            "center_y": round(cy, 5),
            "width": round(2.0 * r, 5),
            "height": round(2.0 * r, 5),
            "angle_deg": 0.0,
            "points_x": np.round(cx + r * np.cos(theta), 5).tolist(),
            "points_y": np.round(cy + r * np.sin(theta), 5).tolist(),
        }

    cov = np.cov(xa, ya)
    if not np.all(np.isfinite(cov)):
        cov = np.eye(2) * 1e-4

    eigvals, eigvecs = np.linalg.eigh(cov)
    order = np.argsort(eigvals)[::-1]
    eigvals = np.maximum(eigvals[order], 1e-6)
    eigvecs = eigvecs[:, order]

    rx = math.sqrt(float(chi2_val) * float(eigvals[0]))
    ry = math.sqrt(float(chi2_val) * float(eigvals[1]))
    angle_rad = math.atan2(float(eigvecs[1, 0]), float(eigvecs[0, 0]))
    angle_deg = math.degrees(angle_rad)

    theta = np.linspace(0.0, 2.0 * np.pi, n_points, endpoint=True)
    circle = np.vstack([rx * np.cos(theta), ry * np.sin(theta)])
    rot = np.array([
        [math.cos(angle_rad), -math.sin(angle_rad)],
        [math.sin(angle_rad), math.cos(angle_rad)],
    ])
    pts = rot @ circle
    px = np.clip(cx + pts[0, :], 0.0, 1.0)
    py = np.clip(cy + pts[1, :], 0.0, 1.0)

    return {
        "center_x": round(cx, 5),
        "center_y": round(cy, 5),
        "width": round(2.0 * rx, 5),
        "height": round(2.0 * ry, 5),
        "angle_deg": round(angle_deg, 3),
        "points_x": np.round(px, 5).tolist(),
        "points_y": np.round(py, 5).tolist(),
    }


def build_six_views_payload(
    cache_entry: CachedAudioFeatures,
    analysis_result: Dict[str, Any],
    selected_window_id: int = 0,
    multi_audio_entries: Optional[Sequence[Tuple[str, str, Dict[str, Any]]]] = None,
    max_chroma_cols: int = 240,
) -> Dict[str, Any]:
    """
    Assemble the complete 6-view visualization data payload for the 60FPS Web UI.

    Parameters:
        cache_entry (CachedAudioFeatures): Primary audio cache entry.
        analysis_result (Dict[str, Any]): Output of analyze_windows_tonality_and_harmony.
        selected_window_id (int): Currently focused window index.
        multi_audio_entries (Optional[Sequence[Tuple[str, str, Dict[str, Any]]]]):
            Optional list of (audio_id, file_name, analysis_result) for View 6 comparison.
        max_chroma_cols (int): Maximum time columns for downsampled chroma heatmap.

    Returns:
        Dict[str, Any]: Compact JSON-ready dictionary containing views 1..6.
    """
    windows = list(analysis_result.get("windows", []))
    global_summary = dict(analysis_result.get("global_summary", {}))
    tonnetz_global = dict(analysis_result.get("tonnetz_lattice", {}))

    if not windows:
        sel_win: Dict[str, Any] = {}
    else:
        clamped_idx = max(0, min(len(windows) - 1, int(selected_window_id)))
        sel_win = windows[clamped_idx]

    # View 1: Waveform L0/L1 + Downsampled 12-PC Chroma Spectrogram + Window Cards
    l0 = cache_entry.waveform_pyramid.get("L0", {})
    chroma_full = cache_entry.get_chroma("12tet")
    n_frames = chroma_full.shape[1]
    if n_frames > max_chroma_cols and max_chroma_cols > 0:
        step = max(1, n_frames // max_chroma_cols)
        chroma_ds = chroma_full[:, ::step]
        chroma_times = cache_entry.frame_times[::step]
    else:
        chroma_ds = chroma_full
        chroma_times = cache_entry.frame_times

    c_max = float(np.max(chroma_ds)) if chroma_ds.size > 0 else 1.0
    if c_max > 1e-12:
        chroma_norm = np.round(chroma_ds / c_max, 4)
    else:
        chroma_norm = np.zeros_like(chroma_ds)

    view1_windows = []
    for w in windows:
        q_gate = str(w.get("reliability_flag") or w.get("quality_gate") or "RELIABLE")
        tonic_pc = int(w.get("key_tonic_pc", 0) or 0)
        view1_windows.append({
            "window_id": int(w.get("window_id", 0)),
            "start_sec": round(float(w.get("start_sec", 0.0)), 4),
            "end_sec": round(float(w.get("end_sec", 0.0)), 4),
            "duration_sec": round(float(w.get("duration_sec", 0.0)), 4),
            "quality_gate": q_gate,
            "quality_color": QUALITY_STATUS_COLORS.get(q_gate, "#00F5D4"),
            "key_name": str(w.get("key_name", "C Major")),
            "key_color": get_pitch_class_color(tonic_pc),
            "hmm_chord": str(w.get("hmm_chord", "C")),
            "plr": str(w.get("plr_from_prev") or "-"),
        })

    # View 2: Fourier Balance F(12, 1..6) Evolution & H_delta Tension Arc
    win_centers = [round(0.5 * (float(w["start_sec"]) + float(w["end_sec"])), 4) for w in windows]
    forces_series: Dict[str, List[float]] = {f"F{b}": [] for b in range(1, 7)}
    forces_iqr_series: Dict[str, List[float]] = {f"F{b}_iqr": [] for b in range(1, 7)}
    h_delta_series: List[float] = []
    h_delta_colors: List[str] = []

    for w in windows:
        fn = w.get("forces_norm", {})
        for b in range(1, 7):
            val = float(fn.get(b, fn.get(str(b), w.get(f"F12_{b}_norm", 0.0))) or 0.0)
            forces_series[f"F{b}"].append(round(val, 4))
            iqr_val = float(w.get(f"F12_{b}_iqr", 0.0) or 0.0)
            forces_iqr_series[f"F{b}_iqr"].append(round(iqr_val, 4))
        hd = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (forces_series["F5"][-1] - forces_series["F4"][-1]))
        h_delta_series.append(round(hd, 4))
        h_delta_colors.append(get_h_delta_color(hd))

    peak_cons_id = int(global_summary.get("peak_consonance_window_id", 0) or 0)
    peak_tens_id = int(global_summary.get("peak_tension_window_id", 0) or 0)

    # View 3: Tonality Ribbon, Dual-Track Chords, and Active PC Piano Roll
    view3_ribbons = []
    for w in windows:
        tonic_pc = int(w.get("key_tonic_pc", 0) or 0)
        adv = w.get("advisor", {})
        pcset = w.get("pcset_theory") or {}
        active_pcs_list = list(pcset.get("active_pcs") or w.get("active_pcs") or [])
        med_c = str(w.get("med_chord") or w.get("median_chord") or w.get("hmm_chord") or "C")
        view3_ribbons.append({
            "window_id": int(w.get("window_id", 0)),
            "start_sec": round(float(w.get("start_sec", 0.0)), 4),
            "end_sec": round(float(w.get("end_sec", 0.0)), 4),
            "key_name": str(w.get("key_name", "C Major")),
            "church_mode": str(w.get("church_mode", "C Ionian")),
            "pentatonic_mode": str(w.get("pentatonic_mode", "C Gong")),
            "recommended_scale": str(adv.get("recommended_scale_name", "")),
            "key_color": get_pitch_class_color(tonic_pc),
            "hmm_chord": str(w.get("hmm_chord", "C")),
            "median_chord": med_c,
            "plr": str(w.get("plr_from_prev") or "-"),
            "active_pcs": active_pcs_list,
            "pc_weights_l1": list(w.get("pc_weights_l1", [0.0] * 12)),
        })

    # View 4: Selected Window Hexagonal Fourier Radar + 12-PC Phasor Compass
    sel_fn = sel_win.get("forces_norm", {})
    sel_radar_6d = [
        round(float(sel_fn.get(b, sel_fn.get(str(b), sel_win.get(f"F12_{b}_norm", 0.0))) or 0.0), 4)
        for b in range(1, 7)
    ]
    mean_fn = global_summary.get("window_mean_forces_norm", {})
    global_radar_6d = [
        round(float(mean_fn.get(b, mean_fn.get(str(b), global_summary.get(f"F12_{b}_norm", 0.0))) or 0.0), 4)
        for b in range(1, 7)
    ]

    phasor_vectors = []
    sel_theta = sel_win.get("theta_deg", sel_win.get("phases_deg", {}))
    sel_px = sel_win.get("phasor_x", {})
    sel_py = sel_win.get("phasor_y", {})
    for b in range(1, 7):
        mag = sel_radar_6d[b - 1]
        ang_deg = float(sel_theta.get(b, sel_theta.get(str(b), sel_win.get(f"theta_{b}_deg", 0.0))) or 0.0)
        ang_rad = math.radians(ang_deg)
        px_val = float(sel_px.get(b, sel_px.get(str(b), mag * math.sin(ang_rad))) or 0.0)
        py_val = float(sel_py.get(b, sel_py.get(str(b), mag * math.cos(ang_rad))) or 0.0)
        phasor_vectors.append({
            "balance_b": b,
            "label": FOURIER_BALANCE_LABELS[b],
            "color": FOURIER_BALANCE_COLORS[b],
            "magnitude_norm": mag,
            "theta_deg": round(ang_deg, 2),
            "x": round(px_val, 4),
            "y": round(py_val, 4),
        })

    # View 5: Neo-Riemannian Tonnetz 2D Lattice Trajectory
    tonnetz_points = []
    for w in windows:
        centroid = w.get("tonnetz_centroid")
        if isinstance(centroid, (list, tuple)) and len(centroid) >= 2:
            tx = float(centroid[0] or 0.0)
            ty = float(centroid[1] or 0.0)
        else:
            tx = float(w.get("tonnetz_x", 0.0) or 0.0)
            ty = float(w.get("tonnetz_y", 0.0) or 0.0)
        tonnetz_points.append({
            "window_id": int(w.get("window_id", 0)),
            "x": round(tx, 4),
            "y": round(ty, 4),
            "chord": str(w.get("hmm_chord", "C")),
            "key_name": str(w.get("key_name", "C Major")),
            "plr": str(w.get("plr_from_prev") or "-"),
        })

    # View 6: Multi-Audio (F5_norm, F4_norm) Topological Phase-Space
    multi_tracks_view6 = []
    palette_multi = ["#00F5D4", "#FF4D6D", "#FFB703", "#9B5DE5", "#00BBF9", "#FB5607"]
    entries_to_plot = list(multi_audio_entries) if multi_audio_entries else [
        (cache_entry.audio_id, cache_entry.file_name, analysis_result)
    ]
    for idx, (aid, fname, a_res) in enumerate(entries_to_plot):
        w_list = a_res.get("windows", [])
        f5_pts = [
            float(w.get("forces_norm", {}).get(5, w.get("F12_5_norm", 0.0)) or 0.0)
            for w in w_list
        ]
        f4_pts = [
            float(w.get("forces_norm", {}).get(4, w.get("F12_4_norm", 0.0)) or 0.0)
            for w in w_list
        ]
        ellipse_info = compute_confidence_ellipse_2d(f5_pts, f4_pts)
        multi_tracks_view6.append({
            "audio_id": aid,
            "file_name": fname,
            "color": palette_multi[idx % len(palette_multi)],
            "f5_points": [round(v, 4) for v in f5_pts],
            "f4_points": [round(v, 4) for v in f4_pts],
            "window_ids": [int(w.get("window_id", i)) for i, w in enumerate(w_list)],
            "ellipse": ellipse_info,
        })

    return {
        "audio_id": cache_entry.audio_id,
        "file_name": cache_entry.file_name,
        "duration_sec": round(float(cache_entry.duration_sec), 4),
        "selected_window_id": int(sel_win.get("window_id", 0)) if sel_win else 0,
        "view1_waveform_chroma": {
            "waveform_l0": l0,
            "chroma_times": np.round(chroma_times, 3).tolist(),
            "chroma_matrix": chroma_norm.tolist(),
            "pitch_class_labels": list(PITCH_CLASS_NAMES),
            "windows": view1_windows,
        },
        "view2_fourier_evolution": {
            "window_centers_sec": win_centers,
            "forces_norm": forces_series,
            "forces_iqr": forces_iqr_series,
            "h_delta_norm": h_delta_series,
            "h_delta_colors": h_delta_colors,
            "peak_consonance_window_id": peak_cons_id,
            "peak_tension_window_id": peak_tens_id,
            "balance_colors": FOURIER_BALANCE_COLORS,
            "balance_labels": FOURIER_BALANCE_LABELS,
        },
        "view3_tonality_and_chords": {
            "ribbons": view3_ribbons,
            "pitch_class_labels": list(PITCH_CLASS_NAMES),
        },
        "view4_radar_and_compass": {
            "balance_labels": [FOURIER_BALANCE_LABELS[b] for b in range(1, 7)],
            "selected_window_forces_6d": sel_radar_6d,
            "global_mean_forces_6d": global_radar_6d,
            "multi_tuning": sel_win.get("multi_tuning", {}),
            "pc_weights_norm": list(sel_win.get("pc_weights_norm", [0.0] * 12)),
            "pc_weights_l1": list(sel_win.get("pc_weights_l1", [0.0] * 12)),
            "chromatic_order": list(range(12)),
            "circle_of_fifths_order": list(CIRCLE_OF_FIFTHS_ORDER),
            "phasor_vectors": phasor_vectors,
        },
        "view5_tonnetz_lattice": {
            "trajectory": tonnetz_points,
            "lattice_summary": tonnetz_global,
        },
        "view6_multi_audio_phase_space": {
            "tracks": multi_tracks_view6,
        },
    }


def export_publication_figure(
    cache_entry: CachedAudioFeatures,
    analysis_result: Dict[str, Any],
    output_path: Optional[Union[str, Path]] = None,
    fmt: str = "png",
    dpi: int = 300,
    theme_name: str = "manuscript_light",
    selected_window_id: int = 0,
    multi_audio_entries: Optional[Sequence[Tuple[str, str, Dict[str, Any]]]] = None,
) -> bytes:
    """
    Render a 6-panel publication-grade figure covering all 6 linked harmonic views
    into PNG (300/600 DPI), SVG, or PDF format under either 'abyssal_dark' or
    'manuscript_light' theme.

    Parameters:
        cache_entry (CachedAudioFeatures): Cached audio features.
        analysis_result (Dict[str, Any]): Full window analysis result.
        output_path (Optional[Union[str, Path]]): Optional file path to write output.
        fmt (str): Output format: 'png', 'svg', or 'pdf'.
        dpi (int): Resolution in dots per inch (default 300).
        theme_name (str): 'abyssal_dark' or 'manuscript_light'.
        selected_window_id (int): Selected window index for Panel D (Radar/Compass).
        multi_audio_entries (Optional[Sequence[Tuple[str, str, Dict[str, Any]]]]): Multi-audio list.

    Returns:
        bytes: Binary image/vector payload.
    """
    theme = get_theme(theme_name)
    payload = build_six_views_payload(
        cache_entry=cache_entry,
        analysis_result=analysis_result,
        selected_window_id=selected_window_id,
        multi_audio_entries=multi_audio_entries,
    )
    windows = analysis_result.get("windows", [])
    f_colors = theme["fourier_colors"]

    fig = plt.figure(figsize=(16, 10), dpi=max(72, int(dpi)), facecolor=theme["bg_primary"])
    gs = fig.add_gridspec(3, 2, hspace=0.38, wspace=0.25)

    def _style_ax(ax: Any, title: str) -> None:
        ax.set_facecolor(theme["bg_secondary"])
        ax.set_title(title, color=theme["text_primary"], fontsize=10, fontweight="bold", pad=6)
        ax.tick_params(colors=theme["text_secondary"], labelsize=8)
        for spine in ax.spines.values():
            spine.set_color(theme["border_color"])
        ax.grid(True, color=theme["grid_color"], alpha=0.45, linestyle="--", linewidth=0.6)

    # Panel A: Waveform Envelope and Window Boundaries
    ax1 = fig.add_subplot(gs[0, 0])
    _style_ax(ax1, f"A. Waveform Envelope and Time Windows ({cache_entry.file_name})")
    l0 = payload["view1_waveform_chroma"]["waveform_l0"]
    t_wav = np.asarray(l0.get("times", []), dtype=np.float64)
    if t_wav.size > 0:
        w_min = np.asarray(l0.get("min", []), dtype=np.float64)
        w_max = np.asarray(l0.get("max", []), dtype=np.float64)
        w_rms = np.asarray(l0.get("rms", []), dtype=np.float64)
        ax1.fill_between(t_wav, w_min, w_max, color=theme["waveform_minmax"], alpha=0.45, label="Min/Max")
        ax1.plot(t_wav, w_rms, color=theme["waveform_rms"], linewidth=1.0, label="RMS")
    for w_card in payload["view1_waveform_chroma"]["windows"]:
        ax1.axvline(w_card["start_sec"], color=w_card["key_color"], alpha=0.5, linestyle=":", linewidth=0.8)
    ax1.set_xlabel("Time (s)", color=theme["text_secondary"], fontsize=8)
    ax1.set_ylabel("Amplitude", color=theme["text_secondary"], fontsize=8)

    # Panel B: Fourier Balance Evolution F(12, 1..6) and dH
    ax2 = fig.add_subplot(gs[0, 1])
    _style_ax(ax2, "B. Fourier Balance F(12, 1..6) and dH")
    t_win = np.asarray(payload["view2_fourier_evolution"]["window_centers_sec"], dtype=np.float64)
    if t_win.size > 0:
        for b in (5, 4, 6, 3, 2, 1):
            y_b = np.asarray(payload["view2_fourier_evolution"]["forces_norm"][f"F{b}"], dtype=np.float64)
            ax2.plot(
                t_win,
                y_b,
                color=f_colors[b],
                linewidth=1.8 if b in (4, 5, 6) else 1.1,
                marker="o",
                markersize=3.5,
                label=FOURIER_BALANCE_LABELS[b],
            )
        hd_arr = np.asarray(payload["view2_fourier_evolution"]["h_delta_norm"], dtype=np.float64)
        ax2.fill_between(t_win, 0.0, hd_arr, where=(hd_arr >= 0), color=theme["accent_cyan"], alpha=0.18)
        ax2.fill_between(t_win, 0.0, hd_arr, where=(hd_arr < 0), color=theme["accent_coral"], alpha=0.18)
    ax2.set_xlabel("Window Center Time (s)", color=theme["text_secondary"], fontsize=8)
    ax2.set_ylabel("Normalized Force", color=theme["text_secondary"], fontsize=8)
    ax2.legend(loc="upper right", fontsize=6.5, ncol=3, framealpha=0.6)

    # Panel C: 12-PC Chroma Spectrogram and Chord Progression
    ax3 = fig.add_subplot(gs[1, 0])
    _style_ax(ax3, "C. 12-Pitch-Class Chroma Energy and HMM Chords")
    c_mat = np.asarray(payload["view1_waveform_chroma"]["chroma_matrix"], dtype=np.float64)
    c_times = np.asarray(payload["view1_waveform_chroma"]["chroma_times"], dtype=np.float64)
    if c_mat.size > 0 and c_times.size > 0:
        extent = [float(c_times[0]), float(c_times[-1]) if c_times.size > 1 else 1.0, -0.5, 11.5]
        ax3.imshow(
            c_mat,
            aspect="auto",
            origin="lower",
            extent=extent,
            cmap="magma" if theme_name == "abyssal_dark" else "YlGnBu",
        )
        ax3.set_yticks(range(12))
        ax3.set_yticklabels(PITCH_CLASS_NAMES, fontsize=7)
    ax3.set_xlabel("Time (s)", color=theme["text_secondary"], fontsize=8)
    ax3.set_ylabel("Pitch Class", color=theme["text_secondary"], fontsize=8)

    # Panel D: Polar Fourier Balance Radar
    ax4 = fig.add_subplot(gs[1, 1], projection="polar")
    ax4.set_facecolor(theme["bg_secondary"])
    ax4.set_title(
        f"D. Hexagonal Fourier Balance Radar (W{payload['selected_window_id']:02d})",
        color=theme["text_primary"],
        fontsize=10,
        fontweight="bold",
        pad=10,
    )
    angles = np.linspace(0, 2 * np.pi, 6, endpoint=False).tolist()
    angles_closed = angles + [angles[0]]
    sel_r = payload["view4_radar_and_compass"]["selected_window_forces_6d"]
    glb_r = payload["view4_radar_and_compass"]["global_mean_forces_6d"]
    ax4.plot(angles_closed, sel_r + [sel_r[0]], color=theme["accent_cyan"], linewidth=2.0, label="Selected Window")
    ax4.fill(angles_closed, sel_r + [sel_r[0]], color=theme["accent_cyan"], alpha=0.25)
    ax4.plot(angles_closed, glb_r + [glb_r[0]], color=theme["accent_amber"], linestyle="--", linewidth=1.4, label="Global Mean")
    ax4.set_xticks(angles)
    ax4.set_xticklabels([f"F{b}" for b in range(1, 7)], color=theme["text_primary"], fontsize=8)
    ax4.tick_params(colors=theme["text_secondary"], labelsize=7)
    ax4.legend(loc="upper right", bbox_to_anchor=(1.25, 1.1), fontsize=7)

    # Panel E: Neo-Riemannian Tonnetz 2D Path
    ax5 = fig.add_subplot(gs[2, 0])
    _style_ax(ax5, "E. Neo-Riemannian Tonnetz 2D Path")
    lat_sum = payload["view5_tonnetz_lattice"].get("lattice_summary", {})
    lat_nodes = lat_sum.get("nodes", [])
    if lat_nodes:
        nx_vals = [n["x"] for n in lat_nodes]
        ny_vals = [n["y"] for n in lat_nodes]
        ax5.scatter(nx_vals, ny_vals, color=theme["text_muted"], s=18, alpha=0.35, zorder=1)
        for n in lat_nodes:
            ax5.annotate(
                n["note"],
                (n["x"], n["y"]),
                fontsize=6.5,
                color=theme["text_muted"],
                alpha=0.7,
                xytext=(2, 2),
                textcoords="offset points",
            )
    hull_pts = lat_sum.get("convex_hull", [])
    if hull_pts and len(hull_pts) >= 3:
        hx = [pt[0] for pt in hull_pts]
        hy = [pt[1] for pt in hull_pts]
        ax5.fill(hx, hy, color=theme["accent_purple"], alpha=0.10, zorder=1)
        ax5.plot(hx, hy, color=theme["accent_purple"], linestyle=":", linewidth=1.0, alpha=0.65, zorder=1)
    traj = payload["view5_tonnetz_lattice"]["trajectory"]
    if traj:
        tx = [p["x"] for p in traj]
        ty = [p["y"] for p in traj]
        ax5.plot(tx, ty, color=theme["accent_purple"], linewidth=1.6, alpha=0.85, zorder=2)
        ax5.scatter(tx, ty, c=range(len(tx)), cmap="viridis", s=45, zorder=3)
        for p in traj[:12]:
            ax5.annotate(
                f"W{p['window_id']}:{p['chord']}",
                (p["x"], p["y"]),
                fontsize=6.5,
                color=theme["text_primary"],
                xytext=(3, 3),
                textcoords="offset points",
            )
    ax5.set_xlabel("Tonnetz Fifth Axis (x)", color=theme["text_secondary"], fontsize=8)
    ax5.set_ylabel("Tonnetz Major-Third Axis (y)", color=theme["text_secondary"], fontsize=8)

    # Panel F: Consonance vs. Tension Map (F5 vs. F4) and 95% Confidence Ellipse
    ax6 = fig.add_subplot(gs[2, 1])
    _style_ax(ax6, "F. Consonance vs. Tension Map (F5 vs. F4)")
    ax6.plot([0, 1], [0, 1], linestyle="--", color=theme["text_muted"], linewidth=1.0, label="dH = 0")
    for trk in payload["view6_multi_audio_phase_space"]["tracks"]:
        f5_pts = trk["f5_points"]
        f4_pts = trk["f4_points"]
        if f5_pts:
            ax6.scatter(f5_pts, f4_pts, color=trk["color"], s=32, alpha=0.85, label=trk["file_name"])
            el = trk["ellipse"]
            if el["points_x"]:
                ax6.plot(el["points_x"], el["points_y"], color=trk["color"], linestyle="-.", linewidth=1.2, alpha=0.75)
    ax6.set_xlim(0.0, 1.0)
    ax6.set_ylim(0.0, 1.0)
    ax6.set_xlabel("F(12, 5) Diatonic Fifth Force", color=theme["text_secondary"], fontsize=8)
    ax6.set_ylabel("F(12, 4) Octatonic Force", color=theme["text_secondary"], fontsize=8)
    ax6.legend(loc="upper right", fontsize=7)

    fmt_clean = str(fmt).lower().strip().lstrip(".")
    if fmt_clean not in ("png", "svg", "pdf"):
        fmt_clean = "png"

    buf = io.BytesIO()
    fig.savefig(buf, format=fmt_clean, dpi=max(72, int(dpi)), bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    raw_bytes = buf.getvalue()

    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(raw_bytes)

    return raw_bytes


def export_interactive_html_report(
    cache_entry: CachedAudioFeatures,
    analysis_result: Dict[str, Any],
    output_path: Optional[Union[str, Path]] = None,
    theme_name: str = "abyssal_dark",
) -> str:
    """
    Export a standalone single-file HTML report embedding the high-resolution SVG
    multi-panel figure and complete window-by-window compositional cue table.
    """
    svg_bytes = export_publication_figure(
        cache_entry=cache_entry,
        analysis_result=analysis_result,
        fmt="svg",
        dpi=150,
        theme_name=theme_name,
    )
    svg_str = svg_bytes.decode("utf-8", errors="replace")
    theme = get_theme(theme_name)
    windows = analysis_result.get("windows", [])

    rows_html = []
    for w in windows:
        wid = int(w.get("window_id", 0))
        s_sec = float(w.get("start_sec", 0.0))
        e_sec = float(w.get("end_sec", 0.0))
        fn = w.get("forces_norm", {})
        f5 = float(fn.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f4 = float(fn.get(4, w.get("F12_4_norm", 0.0)) or 0.0)
        hd = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5 - f4))
        adv = w.get("advisor", {})
        rows_html.append(
            f"<tr>"
            f"<td>W{wid:02d}</td>"
            f"<td>{s_sec:.2f}s - {e_sec:.2f}s</td>"
            f"<td>{w.get('key_name', 'C Major')} ({w.get('church_mode', 'C Ionian')})</td>"
            f"<td><b>{w.get('hmm_chord', 'C')}</b> ({w.get('plr_from_prev') or '-'})</td>"
            f"<td>{f5:.3f}</td>"
            f"<td>{f4:.3f}</td>"
            f"<td>{hd:+.3f}</td>"
            f"<td>{adv.get('recommended_scale_name', '')}</td>"
            f"<td>{', '.join(adv.get('recommended_notes', []))}</td>"
            f"<td>{adv.get('orchestration_advice', '')}</td>"
            f"</tr>"
        )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Tethys Harmony Studio Report ({cache_entry.file_name})</title>
<style>
  body {{
    background: {theme['bg_primary']};
    color: {theme['text_primary']};
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    margin: 24px;
  }}
  h1, h2 {{ color: {theme['accent_cyan']}; }}
  .figure-box {{
    background: {theme['bg_secondary']};
    border: 1px solid {theme['border_color']};
    border-radius: 10px;
    padding: 16px;
    margin-bottom: 24px;
    overflow-x: auto;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    background: {theme['bg_secondary']};
  }}
  th, td {{
    border: 1px solid {theme['border_color']};
    padding: 8px 10px;
    text-align: left;
  }}
  th {{ background: {theme['bg_panel']}; color: {theme['accent_cyan']}; }}
</style>
</head>
<body>
  <h1>Tethys Harmony Studio Fourier Balance Report</h1>
  <p>Audio file <b>{cache_entry.file_name}</b> | Duration {cache_entry.duration_sec:.2f} s | Windows {len(windows)}</p>
  <div class="figure-box">
    {svg_str}
  </div>
  <h2>Window Harmony and Fourier Balance Cue Table</h2>
  <table>
    <thead>
      <tr>
        <th>Win</th><th>Time</th><th>Key / Mode</th><th>Chord (PLR)</th>
        <th>F5</th><th>F4</th><th>dH</th>
        <th>Recommended Scale</th><th>Scale Notes</th><th>Orchestration Note</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>
</body>
</html>
"""
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(html, encoding="utf-8")
    return html
