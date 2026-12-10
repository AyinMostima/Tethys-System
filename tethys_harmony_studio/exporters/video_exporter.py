"""
Synchronized Audiovisual MP4 Video Renderer for Tethys Harmony Studio.

Renders a Full-HD (1920x1080 or configurable resolution) H.264 + AAC MP4 video
that animates all 6 linked harmonic/Fourier views in real time synchronized with:
    1. The original soundscape audio waveform, and
    2. An optional synthesized Warm Harmonic Pad + Recommended Scale Arpeggio
       audio layer shaped by the window's Fourier balances (F5 consonance,
       F4 filter cutoff tension, and parsimonious voice-leading chords).
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf

from tethys_harmony_studio.config.scales_and_modes import (
    CIRCLE_OF_FIFTHS_ORDER,
    PITCH_CLASS_NAMES,
)
from tethys_harmony_studio.engine.audio_cache import CachedAudioFeatures
from tethys_harmony_studio.exporters.midi_exporter import build_chord_voicing
from tethys_harmony_studio.ui.plots_builder import build_six_views_payload
from tethys_harmony_studio.ui.theme import (
    FOURIER_BALANCE_COLORS,
    FOURIER_BALANCE_LABELS,
    get_theme,
)


DEFAULT_FFMPEG_PATHS: Tuple[str, ...] = (
    r"C:\ffmpeg\bin\ffmpeg.exe",
    "/usr/bin/ffmpeg",
    "/usr/local/bin/ffmpeg",
    "ffmpeg",
)


def find_ffmpeg_executable() -> str:
    """Locate the system ffmpeg executable via FFMPEG_PATH, PATH, or standard directories."""
    env_override = os.environ.get("FFMPEG_PATH", "").strip()
    if env_override and Path(env_override).is_file():
        return str(Path(env_override))
    which_p = shutil.which("ffmpeg")
    if which_p:
        return which_p
    for cand in DEFAULT_FFMPEG_PATHS:
        if Path(cand).is_file():
            return str(Path(cand))
    raise FileNotFoundError("FFmpeg executable not found on PATH or standard locations.")


def synthesize_harmonic_accompaniment_track(
    windows: Sequence[Dict[str, Any]],
    duration_sec: float,
    sr: int,
    voicing_mode: str = "drop_2_voice_leading",
    include_scale_arpeggio: bool = True,
) -> np.ndarray:
    """
    Synthesize a stereo harmonic accompaniment waveform (Warm Analog Pad + Gentle
    Harmonic Bell Scale Arpeggio) aligned to the analyzed time windows.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Sethares, W. (2005). Tuning, Timbre, Spectrum, Scale. Springer.

    Equations (ASCII):
        - Pitch frequency:
            f(n_midi) = 440.0 * 2^((n_midi - 69) / 12)
        - Warm Pad Voice (F4-weighted harmonic brightness):
            brightness(w) = clip(0.25 + 0.75 * F4_norm(w), 0.2, 1.0)
            s_pad(t) = sum_{h=1}^{4} (brightness^h / h) * sin(2*pi*h*f*t + detune_h)
        - Cosine ADSR Window Envelope:
            env(t) = sin(pi * clip(t / attack, 0, 1) / 2) * sin(pi * clip((dur - t) / release, 0, 1) / 2)

    Parameters:
        windows (Sequence[Dict[str, Any]]): Analyzed window dictionaries.
        duration_sec (float): Total audio duration to render in seconds.
        sr (int): Sample rate in Hz.
        voicing_mode (str): Chord voicing mode ('drop_2_voice_leading', etc.).
        include_scale_arpeggio (bool): Whether to add soft recommended scale arpeggio notes.

    Returns:
        np.ndarray: Stereo float32 array of shape (N_samples, 2).
    """
    n_total = max(1, int(round(float(duration_sec) * int(sr))))
    stereo_out = np.zeros((n_total, 2), dtype=np.float64)
    prev_notes: Optional[List[int]] = None

    for w in windows:
        s_sec = float(w.get("start_sec", 0.0))
        e_sec = float(w.get("end_sec", 0.0))
        if s_sec >= duration_sec or e_sec <= s_sec:
            continue
        e_clamped = min(float(duration_sec), e_sec)
        i0 = max(0, min(n_total, int(round(s_sec * sr))))
        i1 = max(i0 + 1, min(n_total, int(round(e_clamped * sr))))
        seg_len = i1 - i0
        if seg_len < 16:
            continue

        t_local = np.arange(seg_len, dtype=np.float64) / float(sr)
        seg_dur = float(seg_len) / float(sr)

        fn = w.get("forces_norm", {})
        f4 = float(fn.get(4, fn.get("4", w.get("F12_4_norm", 0.3))) or 0.3)
        f5 = float(fn.get(5, fn.get("5", w.get("F12_5_norm", 0.4))) or 0.4)
        brightness = np.clip(0.25 + 0.70 * f4, 0.2, 1.0)
        pad_gain = 0.09 * (0.7 + 0.3 * np.clip(f5, 0.0, 1.0))

        chord_label = str(w.get("hmm_chord", "C"))
        pc_weights = w.get("pc_weights_l1", [1.0] * 12)
        voiced = build_chord_voicing(
            chord_label=chord_label,
            voicing_mode=voicing_mode,
            prev_midi_notes=prev_notes,
            pc_weights=pc_weights,
            base_octave=4,
        )
        if voiced:
            prev_notes = [n for n, _ in voiced]

        # Smooth fade-in (0.18s) and fade-out (0.25s) envelope
        att_samples = min(seg_len // 2, max(1, int(0.18 * sr)))
        rel_samples = min(seg_len // 2, max(1, int(0.25 * sr)))
        env = np.ones(seg_len, dtype=np.float64)
        env[:att_samples] = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, att_samples)))
        env[-rel_samples:] *= 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, rel_samples)))

        seg_L = np.zeros(seg_len, dtype=np.float64)
        seg_R = np.zeros(seg_len, dtype=np.float64)

        for v_idx, (midi_note, vel) in enumerate(voiced):
            freq = 440.0 * (2.0 ** ((float(midi_note) - 69.0) / 12.0))
            vel_scale = (float(vel) / 100.0) * pad_gain / max(1.0, math.sqrt(len(voiced)))
            pan = 0.35 + 0.30 * ((v_idx % 3) / 2.0)  # Gentle stereo spread
            # Detuned chorus harmonics
            sig_L = (
                np.sin(2.0 * np.pi * (freq * 0.9985) * t_local)
                + 0.45 * brightness * np.sin(2.0 * np.pi * (2.0 * freq * 1.001) * t_local)
                + 0.20 * (brightness ** 2) * np.sin(2.0 * np.pi * (3.0 * freq) * t_local)
            )
            sig_R = (
                np.sin(2.0 * np.pi * (freq * 1.0015) * t_local + 0.2)
                + 0.45 * brightness * np.sin(2.0 * np.pi * (2.0 * freq * 0.999) * t_local + 0.4)
                + 0.20 * (brightness ** 2) * np.sin(2.0 * np.pi * (3.0 * freq) * t_local + 0.6)
            )
            seg_L += vel_scale * (1.0 - pan * 0.4) * sig_L * env
            seg_R += vel_scale * (0.6 + pan * 0.4) * sig_R * env

        # Optional soft scale arpeggio bell notes across the window
        if include_scale_arpeggio and seg_dur >= 0.8:
            adv = w.get("advisor", {})
            scale_pcs = list(adv.get("recommended_pcs", w.get("church_mode_pcs", [0, 2, 4, 7, 9])))
            if scale_pcs:
                n_notes = min(len(scale_pcs), 8)
                note_step = seg_len // max(1, n_notes)
                for s_idx in range(n_notes):
                    n0 = s_idx * note_step
                    n1 = min(seg_len, n0 + max(8, int(0.45 * sr)))
                    if n1 <= n0 + 8:
                        continue
                    t_bell = np.arange(n1 - n0, dtype=np.float64) / float(sr)
                    pc_val = int(scale_pcs[s_idx]) % 12
                    midi_bell = 72 + pc_val
                    f_bell = 440.0 * (2.0 ** ((float(midi_bell) - 69.0) / 12.0))
                    bell_env = np.exp(-5.5 * t_bell) * np.minimum(1.0, t_bell / 0.008)
                    bell_wave = 0.032 * bell_env * (
                        np.sin(2.0 * np.pi * f_bell * t_bell)
                        + 0.30 * np.sin(2.0 * np.pi * (2.0 * f_bell) * t_bell)
                    )
                    seg_L[n0:n1] += bell_wave * (0.7 if (s_idx % 2 == 0) else 0.4)
                    seg_R[n0:n1] += bell_wave * (0.4 if (s_idx % 2 == 0) else 0.7)

        stereo_out[i0:i1, 0] += seg_L
        stereo_out[i0:i1, 1] += seg_R

    return np.clip(stereo_out, -0.98, 0.98).astype(np.float32)


def _circular_interp_deg(deg0: float, deg1: float, alpha: float) -> float:
    """Shortest-arc circular interpolation between two angles in degrees."""
    diff = ((float(deg1) - float(deg0) + 180.0) % 360.0) - 180.0
    return (float(deg0) + float(alpha) * diff) % 360.0


def export_synchronized_mp4_video(
    cache_entry: CachedAudioFeatures,
    analysis_result: Dict[str, Any],
    output_path: Union[str, Path],
    *,
    max_duration_sec: Optional[float] = 24.0,
    fps: int = 25,
    width: int = 1920,
    height: int = 1080,
    theme_name: str = "abyssal_dark",
    mix_synth_pad: bool = True,
    synth_mix_gain: float = 0.45,
    multi_audio_entries: Optional[Sequence[Tuple[str, str, Dict[str, Any]]]] = None,
) -> Path:
    """
    Render a synchronized Full-HD H.264 + AAC MP4 video of the Tethys Harmony Studio
    6-View Workstation with smooth frame-interpolated Fourier Radar, rotating Phasor
    Compass, Tonnetz path, and mixed original + synthesized harmonic audio.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.

    Equations (ASCII):
        - Frame timestamp:
            t_k = k / fps   for k = 0 .. N_frames - 1
        - Intra-window smooth interpolation factor:
            alpha(t_k) = clip((t_k - w_curr.center) / (w_next.center - w_curr.center), 0, 1)
            F_b(t_k)   = (1 - alpha) * F_b(w_curr) + alpha * F_b(w_next)
            theta_b(t_k) = circular_interp(theta_b(w_curr), theta_b(w_next), alpha)

    Parameters:
        cache_entry (CachedAudioFeatures): Cached audio features.
        analysis_result (Dict[str, Any]): Full window analysis result.
        output_path (Union[str, Path]): Target .mp4 file path.
        max_duration_sec (Optional[float]): Maximum video duration in seconds (None = full audio).
        fps (int): Video frame rate in frames per second (default 25).
        width (int): Video width in pixels (default 1920).
        height (int): Video height in pixels (default 1080).
        theme_name (str): 'abyssal_dark' or 'manuscript_light'.
        mix_synth_pad (bool): Whether to blend synthesized harmonic pad + scale arpeggio into audio.
        synth_mix_gain (float): Gain for the synthesized harmonic layer.
        multi_audio_entries (Optional[Sequence[Tuple[str, str, Dict[str, Any]]]]): Multi-audio list.

    Returns:
        Path: Path to the generated .mp4 video file.
    """
    ffmpeg_exe = find_ffmpeg_executable()
    out_p = Path(output_path).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)

    render_dur = float(cache_entry.duration_sec)
    if max_duration_sec is not None and max_duration_sec > 0.0:
        render_dur = min(render_dur, float(max_duration_sec))
    render_dur = max(0.5, render_dur)

    all_windows = list(analysis_result.get("windows", []))
    windows = [w for w in all_windows if float(w.get("start_sec", 0.0)) < render_dur]
    if not windows and all_windows:
        windows = [all_windows[0]]

    # 1. Prepare synchronized stereo audio file (Original + Synthesized Harmony)
    sr = int(cache_entry.sr)
    n_samples = min(len(cache_entry.waveform), int(round(render_dur * sr)))
    orig_mono = np.asarray(cache_entry.waveform[:n_samples], dtype=np.float32)
    orig_peak = float(np.max(np.abs(orig_mono))) if orig_mono.size > 0 else 1.0
    if orig_peak > 1e-6:
        orig_norm = (orig_mono / orig_peak) * 0.72
    else:
        orig_norm = orig_mono
    stereo_mix = np.column_stack([orig_norm, orig_norm])

    if mix_synth_pad and windows:
        synth_stereo = synthesize_harmonic_accompaniment_track(
            windows=windows,
            duration_sec=float(n_samples) / float(sr),
            sr=sr,
            voicing_mode="drop_2_voice_leading",
            include_scale_arpeggio=True,
        )
        m_len = min(len(stereo_mix), len(synth_stereo))
        stereo_mix[:m_len, :] = np.clip(
            stereo_mix[:m_len, :] + float(synth_mix_gain) * synth_stereo[:m_len, :],
            -0.98,
            0.98,
        )

    tmp_wav = Path(tempfile.mktemp(suffix="_tethys_audio.wav"))
    sf.write(str(tmp_wav), stereo_mix, sr, subtype="PCM_16")

    # 2. Build static base figure (1920x1080 via 19.2 x 10.8 inches at 100 DPI)
    theme = get_theme(theme_name)
    f_colors = theme["fourier_colors"]
    payload = build_six_views_payload(
        cache_entry=cache_entry,
        analysis_result=analysis_result,
        selected_window_id=0,
        multi_audio_entries=multi_audio_entries,
        max_chroma_cols=360,
    )

    dpi = 100
    fig = plt.figure(
        figsize=(width / float(dpi), height / float(dpi)),
        dpi=dpi,
        facecolor=theme["bg_primary"],
    )
    # Leave top 11% for the live Digital HUD Header
    gs = fig.add_gridspec(
        3, 3,
        left=0.045, right=0.98, top=0.86, bottom=0.055,
        hspace=0.36, wspace=0.24,
        width_ratios=[1.35, 0.85, 0.85],
    )

    def _style_ax(ax: Any, title: str) -> None:
        ax.set_facecolor(theme["bg_secondary"])
        ax.set_title(title, color=theme["text_primary"], fontsize=10.5, fontweight="bold", pad=6, loc="left")
        ax.tick_params(colors=theme["text_secondary"], labelsize=8)
        for spine in ax.spines.values():
            spine.set_color(theme["border_color"])
        ax.grid(True, color=theme["grid_color"], alpha=0.45, linestyle="--", linewidth=0.6)

    # Top HUD Banner Text Artists
    hud_title = fig.text(
        0.045, 0.955,
        f"TETHYS HARMONY STUDIO  |  {cache_entry.file_name}  |  Fourier Balance F(12, 1..6)",
        color=theme["accent_cyan"],
        fontsize=13,
        fontweight="bold",
    )
    hud_clock = fig.text(
        0.74, 0.955,
        "TIME: 00:00.00 / 00:00.00  |  WIN: W00",
        color=theme["accent_amber"],
        fontsize=12.5,
        fontweight="bold",
        family="monospace",
    )
    hud_metrics = fig.text(
        0.045, 0.922,
        "Key: --  |  Mode: --  |  Chord: --  |  F5: --  F4: --  dH: --  |  Recommended Scale: --",
        color=theme["text_primary"],
        fontsize=10.5,
        fontweight="bold",
    )
    hud_advice = fig.text(
        0.045, 0.892,
        "Orchestration Cue: --",
        color=theme["text_secondary"],
        fontsize=9.5,
    )

    # Panel 1 (Row 0, Col 0): Waveform Envelope + Window Regions + Playhead
    ax_wav = fig.add_subplot(gs[0, 0])
    _style_ax(ax_wav, "1. Waveform Envelope and Time Windows")
    l0 = payload["view1_waveform_chroma"]["waveform_l0"]
    t_wav = np.asarray(l0.get("times", []), dtype=np.float64)
    mask_wav = t_wav <= render_dur
    if np.any(mask_wav):
        tw = t_wav[mask_wav]
        w_min = np.asarray(l0.get("min", []), dtype=np.float64)[mask_wav]
        w_max = np.asarray(l0.get("max", []), dtype=np.float64)[mask_wav]
        w_rms = np.asarray(l0.get("rms", []), dtype=np.float64)[mask_wav]
        ax_wav.fill_between(tw, w_min, w_max, color=theme["waveform_minmax"], alpha=0.50)
        ax_wav.plot(tw, w_rms, color=theme["waveform_rms"], linewidth=1.1)
        ax_wav.plot(tw, -w_rms, color=theme["waveform_rms"], linewidth=0.9, alpha=0.7)
    for w_card in payload["view1_waveform_chroma"]["windows"]:
        if w_card["start_sec"] < render_dur:
            ax_wav.axvline(w_card["start_sec"], color=w_card["key_color"], alpha=0.35, linestyle=":", linewidth=0.8)
    ax_wav.set_xlim(0.0, render_dur)
    ax_wav.set_ylim(-1.05, 1.05)
    ax_wav.set_ylabel("Amplitude", color=theme["text_secondary"], fontsize=8)
    win_span_wav = ax_wav.axvspan(0.0, 0.1, color=theme["accent_cyan"], alpha=0.16)
    playhead_wav = ax_wav.axvline(0.0, color=theme["playhead"], linewidth=2.2, zorder=10)

    # Panel 2 (Row 1, Col 0): Fourier Balance F(12, 1..6) Evolution & H_delta Arc
    ax_four = fig.add_subplot(gs[1, 0])
    _style_ax(ax_four, "2. Fourier Balance F(12, 1..6) and dH")
    t_win_all = np.asarray(payload["view2_fourier_evolution"]["window_centers_sec"], dtype=np.float64)
    mask_win = t_win_all <= render_dur
    if np.any(mask_win):
        tw_c = t_win_all[mask_win]
        for b in (5, 4, 6, 3, 2, 1):
            yb = np.asarray(payload["view2_fourier_evolution"]["forces_norm"][f"F{b}"], dtype=np.float64)[mask_win]
            ax_four.plot(
                tw_c, yb,
                color=f_colors[b],
                linewidth=2.2 if b in (4, 5, 6) else 1.2,
                marker="o", markersize=4.0,
                label=FOURIER_BALANCE_LABELS[b],
            )
        hd_arr = np.asarray(payload["view2_fourier_evolution"]["h_delta_norm"], dtype=np.float64)[mask_win]
        ax_four.fill_between(tw_c, 0.0, hd_arr, where=(hd_arr >= 0), color=theme["accent_cyan"], alpha=0.22)
        ax_four.fill_between(tw_c, 0.0, hd_arr, where=(hd_arr < 0), color=theme["accent_coral"], alpha=0.22)
    ax_four.axhline(0.0, color=theme["border_color"], linewidth=0.9)
    ax_four.set_xlim(0.0, render_dur)
    ax_four.set_ylim(-0.35, 0.85)
    ax_four.set_ylabel("Force / dH", color=theme["text_secondary"], fontsize=8)
    ax_four.legend(loc="upper right", fontsize=7, ncol=3, framealpha=0.55)
    playhead_four = ax_four.axvline(0.0, color=theme["playhead"], linewidth=2.2, zorder=10)

    # Panel 3 (Row 2, Col 0): 12-PC Chroma Spectrogram & Chord Progression
    ax_chr = fig.add_subplot(gs[2, 0])
    _style_ax(ax_chr, "3. 12-Pitch-Class Chroma and HMM Chords")
    c_mat = np.asarray(payload["view1_waveform_chroma"]["chroma_matrix"], dtype=np.float64)
    c_times = np.asarray(payload["view1_waveform_chroma"]["chroma_times"], dtype=np.float64)
    mask_chr = c_times <= render_dur
    if c_mat.size > 0 and np.any(mask_chr):
        ct_sub = c_times[mask_chr]
        cm_sub = c_mat[:, mask_chr]
        extent = [0.0, float(ct_sub[-1]) if ct_sub.size > 1 else render_dur, -0.5, 11.5]
        ax_chr.imshow(cm_sub, aspect="auto", origin="lower", extent=extent, cmap="magma")
        ax_chr.set_yticks(range(12))
        ax_chr.set_yticklabels(PITCH_CLASS_NAMES, fontsize=7.5)
    for w_card in payload["view1_waveform_chroma"]["windows"]:
        if w_card["start_sec"] < render_dur:
            cx_mid = 0.5 * (w_card["start_sec"] + min(render_dur, w_card["end_sec"]))
            ax_chr.text(
                cx_mid, 10.6,
                f"{w_card['hmm_chord']}",
                color="#FFFFFF", fontsize=7.5, fontweight="bold", ha="center",
                bbox=dict(boxstyle="round,pad=0.15", facecolor=w_card["key_color"], alpha=0.75, edgecolor="none"),
            )
    ax_chr.set_xlim(0.0, render_dur)
    ax_chr.set_xlabel("Time (s)", color=theme["text_secondary"], fontsize=8)
    ax_chr.set_ylabel("Pitch Class", color=theme["text_secondary"], fontsize=8)
    playhead_chr = ax_chr.axvline(0.0, color=theme["playhead"], linewidth=2.2, zorder=10)

    # Panel 4A (Row 0..1, Col 1): Dynamic Hexagonal Fourier Balance Radar
    ax_rad = fig.add_subplot(gs[0:2, 1], projection="polar")
    ax_rad.set_facecolor(theme["bg_secondary"])
    ax_rad.set_title(
        "4A. Hexagonal Fourier Radar F(12, 1..6)",
        color=theme["text_primary"], fontsize=10.5, fontweight="bold", pad=12,
    )
    angles6 = np.linspace(0.0, 2.0 * np.pi, 6, endpoint=False).tolist()
    angles6_closed = angles6 + [angles6[0]]
    glb_r = payload["view4_radar_and_compass"]["global_mean_forces_6d"]
    ax_rad.plot(
        angles6_closed, glb_r + [glb_r[0]],
        color=theme["accent_amber"], linestyle="--", linewidth=1.6, label="Global Mean",
    )
    (radar_line,) = ax_rad.plot(
        angles6_closed, glb_r + [glb_r[0]],
        color=theme["accent_cyan"], linewidth=2.6, marker="o", markersize=5, label="Live Window",
    )
    ax_rad.set_ylim(0.0, 0.75)
    ax_rad.set_xticks(angles6)
    ax_rad.set_xticklabels([FOURIER_BALANCE_LABELS[b] for b in range(1, 7)], color=theme["text_primary"], fontsize=8)
    ax_rad.tick_params(colors=theme["text_secondary"], labelsize=7)
    ax_rad.grid(True, color=theme["grid_color"], alpha=0.55)
    ax_rad.legend(loc="upper right", bbox_to_anchor=(1.22, 1.12), fontsize=7.5)

    # Panel 4B (Row 0..1, Col 2): Quinn/Amiot 12-PC Phasor Compass
    ax_cmp = fig.add_subplot(gs[0:2, 2], projection="polar")
    ax_cmp.set_facecolor(theme["bg_secondary"])
    ax_cmp.set_title(
        "4B. 12-Pitch-Class Phasor Compass",
        color=theme["text_primary"], fontsize=10.5, fontweight="bold", pad=12,
    )
    ax_cmp.set_theta_zero_location("N")
    ax_cmp.set_theta_direction(-1)
    angles12 = np.linspace(0.0, 2.0 * np.pi, 12, endpoint=False)
    angles12_closed = np.append(angles12, angles12[0])
    fifths_labels = [PITCH_CLASS_NAMES[pc] for pc in CIRCLE_OF_FIFTHS_ORDER]
    ax_cmp.set_xticks(angles12)
    ax_cmp.set_xticklabels(fifths_labels, color=theme["text_primary"], fontsize=9, fontweight="bold")
    ax_cmp.set_ylim(0.0, 0.70)
    ax_cmp.tick_params(colors=theme["text_secondary"], labelsize=7)
    ax_cmp.grid(True, color=theme["grid_color"], alpha=0.50)

    (compass_pc_line,) = ax_cmp.plot(
        angles12_closed, np.zeros(13),
        color=theme["accent_purple"], linewidth=1.6, alpha=0.75, label="PC Energy (Fifths)",
    )
    phasor_lines: Dict[int, Any] = {}
    for b in (5, 4, 6, 3):
        (p_ln,) = ax_cmp.plot(
            [0.0, 0.0], [0.0, 0.0],
            color=f_colors[b],
            linewidth=3.0 if b in (4, 5) else 2.0,
            marker="o", markersize=6 if b in (4, 5) else 4.5,
            label=f"Phasor F{b}",
        )
        phasor_lines[b] = p_ln
    ax_cmp.legend(loc="upper right", bbox_to_anchor=(1.25, 1.12), fontsize=7)

    # Panel 5 (Row 2, Col 1): Neo-Riemannian Tonnetz 2D Lattice Trajectory
    ax_ton = fig.add_subplot(gs[2, 1])
    _style_ax(ax_ton, "5. Neo-Riemannian Tonnetz Lattice Path")
    traj = payload["view5_tonnetz_lattice"]["trajectory"]
    if traj:
        tx_all = [p["x"] for p in traj]
        ty_all = [p["y"] for p in traj]
        ax_ton.plot(tx_all, ty_all, color=theme["accent_purple"], linewidth=1.4, alpha=0.45)
        ax_ton.scatter(tx_all, ty_all, color=theme["accent_purple"], s=28, alpha=0.55)
        ax_ton.set_xlim(min(tx_all) - 0.8, max(tx_all) + 0.8)
        ax_ton.set_ylim(min(ty_all) - 0.8, max(ty_all) + 0.8)
    (tonnetz_trail_line,) = ax_ton.plot([], [], color=theme["accent_cyan"], linewidth=2.4)
    (tonnetz_active_pt,) = ax_ton.plot([], [], marker="o", markersize=10, color=theme["accent_amber"])
    ax_ton.set_xlabel("Tonnetz Fifth Axis (x)", color=theme["text_secondary"], fontsize=8)
    ax_ton.set_ylabel("Major-Third Axis (y)", color=theme["text_secondary"], fontsize=8)

    # Panel 6 (Row 2, Col 2): Multi-Audio (F5, F4) Phase Space & 95% Confidence Ellipse
    ax_ps = fig.add_subplot(gs[2, 2])
    _style_ax(ax_ps, "6. Consonance vs. Tension Map (F5 vs. F4)")
    ax_ps.plot([0, 0.8], [0, 0.8], linestyle="--", color=theme["text_muted"], linewidth=1.0, label="dH = 0")
    for trk in payload["view6_multi_audio_phase_space"]["tracks"]:
        ax_ps.scatter(trk["f5_points"], trk["f4_points"], color=trk["color"], s=24, alpha=0.65, label=trk["file_name"][:18])
        el = trk["ellipse"]
        if el["points_x"]:
            ax_ps.plot(el["points_x"], el["points_y"], color=trk["color"], linestyle="-.", linewidth=1.2, alpha=0.8)
    (ps_active_pt,) = ax_ps.plot([], [], marker="*", markersize=14, color=theme["accent_amber"], zorder=10)
    ax_ps.set_xlim(0.0, 0.75)
    ax_ps.set_ylim(0.0, 0.75)
    ax_ps.set_xlabel("F(12, 5) Consonance", color=theme["text_secondary"], fontsize=8)
    ax_ps.set_ylabel("F(12, 4) Tension", color=theme["text_secondary"], fontsize=8)
    ax_ps.legend(loc="upper right", fontsize=6.5)

    # 3. Launch FFmpeg pipe to encode H.264 MP4 + AAC audio
    fig.canvas.draw()
    rgba_buf = np.asarray(fig.canvas.buffer_rgba())
    actual_h, actual_w, _ = rgba_buf.shape

    ffmpeg_cmd = [
        ffmpeg_exe,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{actual_w}x{actual_h}",
        "-r", str(int(fps)),
        "-i", "-",
        "-i", str(tmp_wav),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(out_p),
    ]

    proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    n_frames = max(1, int(round(render_dur * int(fps))))
    win_centers = [0.5 * (float(w["start_sec"]) + float(w["end_sec"])) for w in windows]

    try:
        for f_idx in range(n_frames):
            t_cur = float(f_idx) / float(fps)

            # Locate current window and next window for smooth interpolation
            w_idx = 0
            for i, w in enumerate(windows):
                if t_cur >= float(w["start_sec"]):
                    w_idx = i
                else:
                    break
            w_curr = windows[w_idx]
            w_next = windows[min(len(windows) - 1, w_idx + 1)]

            c0 = win_centers[w_idx]
            c1 = win_centers[min(len(windows) - 1, w_idx + 1)]
            if c1 > c0 and t_cur > c0:
                alpha = float(np.clip((t_cur - c0) / (c1 - c0), 0.0, 1.0))
            else:
                alpha = 0.0

            # Update playheads & active window span
            playhead_wav.set_xdata([t_cur, t_cur])
            playhead_four.set_xdata([t_cur, t_cur])
            playhead_chr.set_xdata([t_cur, t_cur])
            win_span_wav.set_xy([
                [float(w_curr["start_sec"]), -1.05],
                [float(w_curr["start_sec"]), 1.05],
                [float(w_curr["end_sec"]), 1.05],
                [float(w_curr["end_sec"]), -1.05],
                [float(w_curr["start_sec"]), -1.05],
            ])

            # Smoothly interpolate 6D Fourier balance forces for Radar & Phase Space
            fn0 = w_curr.get("forces_norm", {})
            fn1 = w_next.get("forces_norm", {})
            interp_f6 = []
            for b in range(1, 7):
                v0 = float(fn0.get(b, fn0.get(str(b), w_curr.get(f"F12_{b}_norm", 0.0))) or 0.0)
                v1 = float(fn1.get(b, fn1.get(str(b), w_next.get(f"F12_{b}_norm", 0.0))) or 0.0)
                interp_f6.append((1.0 - alpha) * v0 + alpha * v1)
            radar_line.set_ydata(interp_f6 + [interp_f6[0]])

            # Smoothly interpolate 12-PC energy around Circle of Fifths & Phasor angles
            pc0 = np.asarray(w_curr.get("pc_weights_norm", [0.0] * 12), dtype=np.float64)
            pc1 = np.asarray(w_next.get("pc_weights_norm", [0.0] * 12), dtype=np.float64)
            pc_interp = (1.0 - alpha) * pc0 + alpha * pc1
            fifths_vals = [float(pc_interp[pc]) for pc in CIRCLE_OF_FIFTHS_ORDER]
            compass_pc_line.set_ydata(fifths_vals + [fifths_vals[0]])

            th0 = w_curr.get("theta_deg", w_curr.get("phases_deg", {}))
            th1 = w_next.get("theta_deg", w_next.get("phases_deg", {}))
            for b, p_ln in phasor_lines.items():
                deg0 = float(th0.get(b, th0.get(str(b), w_curr.get(f"theta_{b}_deg", 0.0))) or 0.0)
                deg1 = float(th1.get(b, th1.get(str(b), w_next.get(f"theta_{b}_deg", 0.0))) or 0.0)
                deg_cur = _circular_interp_deg(deg0, deg1, alpha)
                rad_cur = math.radians(deg_cur)
                mag_cur = interp_f6[b - 1]
                p_ln.set_xdata([0.0, rad_cur])
                p_ln.set_ydata([0.0, mag_cur])

            # Update Tonnetz active point & trail
            tx0 = float(w_curr.get("tonnetz_x", 0.0) or 0.0)
            ty0 = float(w_curr.get("tonnetz_y", 0.0) or 0.0)
            tx1 = float(w_next.get("tonnetz_x", tx0) or tx0)
            ty1 = float(w_next.get("tonnetz_y", ty0) or ty0)
            tx_cur = (1.0 - alpha) * tx0 + alpha * tx1
            ty_cur = (1.0 - alpha) * ty0 + alpha * ty1
            trail_x = [float(windows[i].get("tonnetz_x", 0.0) or 0.0) for i in range(w_idx + 1)] + [tx_cur]
            trail_y = [float(windows[i].get("tonnetz_y", 0.0) or 0.0) for i in range(w_idx + 1)] + [ty_cur]
            tonnetz_trail_line.set_data(trail_x, trail_y)
            tonnetz_active_pt.set_data([tx_cur], [ty_cur])

            # Update Phase Space active star
            ps_active_pt.set_data([interp_f6[4]], [interp_f6[3]])

            # Update HUD Text
            f5_cur = interp_f6[4]
            f4_cur = interp_f6[3]
            hd_cur = f5_cur - f4_cur
            adv = w_curr.get("advisor", {})
            scale_name = str(adv.get("recommended_scale_name", w_curr.get("church_mode", "C Ionian")))
            scale_notes = ", ".join(adv.get("recommended_notes", [])[:7])
            plr_str = str(w_curr.get("plr_from_prev") or "-")

            hud_clock.set_text(
                f"TIME: {t_cur:05.2f}s / {render_dur:05.2f}s  |  "
                f"WIN: W{int(w_curr.get('window_id', w_idx)):02d} [{w_curr.get('quality_gate', 'RELIABLE')}]"
            )
            hud_metrics.set_text(
                f"Key: {w_curr.get('key_name', 'C Major')} ({w_curr.get('church_mode', 'C Ionian')})  |  "
                f"Chord: {w_curr.get('hmm_chord', 'C')} (PLR: {plr_str})  |  "
                f"F5: {f5_cur:.3f}   F4: {f4_cur:.3f}   dH: {hd_cur:+.3f}  |  "
                f"Scale: {scale_name} [{scale_notes}]"
            )
            hud_advice.set_text(f"Orchestration Cue: {adv.get('orchestration_advice', '')}")

            fig.canvas.draw()
            rgb_frame = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].tobytes()
            if proc.stdin is not None:
                proc.stdin.write(rgb_frame)
    finally:
        plt.close(fig)
        if proc.stdin is not None:
            proc.stdin.close()
        stderr_bytes = proc.stderr.read() if proc.stderr is not None else b""
        ret = proc.wait()
        if tmp_wav.exists():
            try:
                tmp_wav.unlink()
            except OSError:
                pass
        if ret != 0:
            raise RuntimeError(f"FFmpeg video encoding failed (exit {ret}): {stderr_bytes.decode('utf-8', errors='replace')}")

    return out_p
