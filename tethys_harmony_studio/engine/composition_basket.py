"""
Cross-Audio Window Query Engine, Compositional Collage Basket, and
Multi-Audio Phase-Space Comparison Module.

Allows composers and researchers to filter time windows by Fourier balance
or tonality criteria, collect windows across recordings into a sequential
CompositionBasket, apply real-time semitone transpositions (preserving
Quinn's Fourier balance magnitude invariance while shifting tonality,
chords, and phase angles), and compute sequence voice-leading smoothness.

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
      (Theorem: |DFT_12(T_s(w))_b| == |DFT_12(w)_b| for all shifts s in Z_12).
    - Amiot, E. (2016). Music Through Fourier Space. Springer.
    - Tymoczko, D. (2011). A Geometry of Music. Oxford University Press.
"""
from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from tethys_system.analyzer.chord import CHORD_LABELS, generate_chord_templates
from tethys_system.core.pcset_backend import normalize_pc_vector, rotate_pc

from tethys_harmony_studio.config.scales_and_modes import PITCH_CLASS_NAMES, pcs_to_note_names
from tethys_harmony_studio.engine.fourier_tracker import analyze_single_pc_vector_fourier
from tethys_harmony_studio.engine.tonality_tracker import (
    FourierCompositionAdvisor,
    TONNETZ_TRIAD_POSITIONS,
    analyze_pcset_theory,
    chord_label_to_pcs,
    compute_parsimonious_voice_leading,
    identify_neo_riemannian_plr,
    recognize_window_key_and_mode,
)


def query_windows_by_criteria(
    windows: Sequence[Dict[str, Any]],
    *,
    min_f5_norm: Optional[float] = None,
    max_f5_norm: Optional[float] = None,
    min_f4_norm: Optional[float] = None,
    max_f4_norm: Optional[float] = None,
    min_f6_norm: Optional[float] = None,
    min_h_delta: Optional[float] = None,
    max_h_delta: Optional[float] = None,
    target_tonic: Optional[str] = None,
    dominant_balance_b: Optional[int] = None,
    reliable_only: bool = False,
) -> List[Dict[str, Any]]:
    """
    Filter a list of analyzed time-window dictionaries by Fourier balance,
    net consonance H_delta_norm, tonal center, and quality gating criteria.

    Equations (ASCII):
        Match(w) = (F5_norm in [min_f5, max_f5])
               and (F4_norm in [min_f4, max_f4])
               and (H_delta_norm in [min_h_delta, max_h_delta])
               and (not reliable_only or w.gating_passed)

    Parameters:
        windows (Sequence[Dict[str, Any]]): List of window analysis dicts.

    Returns:
        List[Dict[str, Any]]: Matching window dicts.
    """
    matched: List[Dict[str, Any]] = []
    tonic_norm = target_tonic.strip().upper() if target_tonic else None

    for w in windows:
        if reliable_only and not bool(w.get("gating_passed", True)):
            continue

        f5 = float(w.get("F12_5_norm", w.get("forces_norm", {}).get(5, 0.0)))
        f4 = float(w.get("F12_4_norm", w.get("forces_norm", {}).get(4, 0.0)))
        f6 = float(w.get("F12_6_norm", w.get("forces_norm", {}).get(6, 0.0)))
        hd = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5 - f4))

        if min_f5_norm is not None and f5 < float(min_f5_norm):
            continue
        if max_f5_norm is not None and f5 > float(max_f5_norm):
            continue
        if min_f4_norm is not None and f4 < float(min_f4_norm):
            continue
        if max_f4_norm is not None and f4 > float(max_f4_norm):
            continue
        if min_f6_norm is not None and f6 < float(min_f6_norm):
            continue
        if min_h_delta is not None and hd < float(min_h_delta):
            continue
        if max_h_delta is not None and hd > float(max_h_delta):
            continue
        if dominant_balance_b is not None:
            dom_b = int(w.get("semantics", {}).get("dominant_balance_b", 0))
            if dom_b != int(dominant_balance_b):
                continue
        if tonic_norm:
            w_tonic = str(w.get("key_tonic", "")).upper()
            w_key = str(w.get("key_name", "")).upper()
            w_chord = str(w.get("hmm_chord", "")).upper()
            if tonic_norm not in (w_tonic, w_key, w_chord) and not w_key.startswith(tonic_norm):
                continue

        matched.append(w)

    return matched


def transpose_window_dict(
    window_dict: Dict[str, Any],
    semitone_shift: int,
    chord_template_decay: float = 0.6,
) -> Dict[str, Any]:
    """
    Transpose a single analyzed window dictionary by `semitone_shift` semitones.

    Demonstrates Quinn's (2006) Fourier Magnitude Transposition Invariance:
        |F_{12, b}(T_s(w))| == |F_{12, b}(w)|  for all b = 1..6,
    while phase angles shift by:
        theta_b(T_s(w)) = (theta_b(w) + 2*pi*b*s / 12) mod 2*pi,
    and key, mode, chord, and active pitch classes shift by +s mod 12.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer, Property 1.12.

    Parameters:
        window_dict (Dict[str, Any]): Source window dictionary.
        semitone_shift (int): Semitone shift in [-11, +11] (or arbitrary int).
        chord_template_decay (float): Oudre (2009) harmonic template decay parameter.

    Returns:
        Dict[str, Any]: New transposed window dictionary.
    """
    out = copy.deepcopy(window_dict)
    s = int(semitone_shift)
    s_mod = s % 12
    out["semitone_shift"] = s

    # Base raw 12-D chroma vector (before any prior shift if stored)
    base_raw = np.asarray(
        out.get("_base_pc_weights_raw", out.get("pc_weights_raw", np.ones(12))),
        dtype=np.float64,
    )
    out["_base_pc_weights_raw"] = base_raw.tolist()

    shifted_raw = rotate_pc(base_raw, s_mod)
    sf = float(out.get("spectral_flatness", 0.1))

    # Recompute Fourier phasors & magnitudes on shifted vector
    f_res = analyze_single_pc_vector_fourier(shifted_raw, norm="l2", spectral_flatness=sf)
    tonality = recognize_window_key_and_mode(shifted_raw)

    # Shift or re-evaluate chord
    base_chord = out.get("_base_hmm_chord", out.get("hmm_chord"))
    out["_base_hmm_chord"] = base_chord
    if base_chord and s_mod != 0:
        from tethys_system.analyzer.chord import parse_chord_label
        r_pc, qual = parse_chord_label(str(base_chord))
        if r_pc is not None:
            new_r = (r_pc + s_mod) % 12
            hmm_chord = PITCH_CLASS_NAMES[new_r] + ("m" if qual == "minor" else "")
        else:
            templates = generate_chord_templates(a=chord_template_decay)
            w_u = normalize_pc_vector(shifted_raw, mode="l2")
            hmm_chord = CHORD_LABELS[int(np.argmax(templates.T @ w_u))]
    elif base_chord:
        hmm_chord = str(base_chord)
    else:
        templates = generate_chord_templates(a=chord_template_decay)
        w_u = normalize_pc_vector(shifted_raw, mode="l2")
        hmm_chord = CHORD_LABELS[int(np.argmax(templates.T @ w_u))]

    # Shift or re-evaluate median chord if available
    base_med = out.get("_base_med_chord", out.get("med_chord"))
    out["_base_med_chord"] = base_med
    med_chord = hmm_chord
    if base_med:
        from tethys_system.analyzer.chord import parse_chord_label
        mr_pc, m_qual = parse_chord_label(str(base_med))
        if mr_pc is not None:
            med_chord = PITCH_CLASS_NAMES[(mr_pc + s_mod) % 12] + ("m" if m_qual == "minor" else "")

    chord_pcs = chord_label_to_pcs(hmm_chord)
    chord_notes = pcs_to_note_names(chord_pcs)

    # Shift active pitch classes
    base_active = out.get(
        "_base_active_pcs",
        out.get("pcset_theory", {}).get("active_pcs", chord_pcs),
    )
    out["_base_active_pcs"] = list(base_active)
    shifted_active = sorted(((int(p) + s_mod) % 12) for p in base_active)
    pcset_theory = analyze_pcset_theory(shifted_active)

    advisor_rec = FourierCompositionAdvisor.recommend_for_window(f_res, tonality, hmm_chord)
    c_pos = TONNETZ_TRIAD_POSITIONS.get(hmm_chord, np.zeros(2))
    cx = round(float(c_pos[0]), 4)
    cy = round(float(c_pos[1]), 4)

    out.update(f_res)
    out.update(tonality)
    out["pc_weights_raw"] = np.round(shifted_raw, 6).tolist()
    out["hmm_chord"] = hmm_chord
    out["med_chord"] = med_chord
    out["chord_pcs"] = chord_pcs
    out["chord_notes"] = chord_notes
    out["active_pcs"] = pcset_theory["active_pcs"]
    out["active_pc_notes"] = pcset_theory["active_notes"]
    out["pcset_theory"] = pcset_theory
    out["advisor"] = advisor_rec
    out["tonnetz_centroid"] = [cx, cy]
    out["tonnetz_x"] = cx
    out["tonnetz_y"] = cy
    return out


class CompositionBasket:
    """
    Interactive Compositional Collage Basket ('Inspiration Basket').

    Stores a sequence of time windows selected from one or multiple audio files,
    supports per-item semitone transposition, and continuously updates inter-item
    Neo-Riemannian P/L/R transformations and parsimonious voice-leading paths.
    """

    def __init__(self) -> None:
        self._items: List[Dict[str, Any]] = []
        self._next_item_id: int = 1

    def add_window(
        self,
        audio_id: str,
        file_name: str,
        window_dict: Dict[str, Any],
        semitone_shift: int = 0,
        user_note: str = "",
    ) -> Dict[str, Any]:
        """Add a time window to the composition basket with optional transposition."""
        item_id = self._next_item_id
        self._next_item_id += 1

        transposed = transpose_window_dict(window_dict, semitone_shift=int(semitone_shift))
        transposed["basket_item_id"] = item_id
        transposed["source_audio_id"] = str(audio_id)
        transposed["source_file_name"] = str(file_name)
        transposed["user_note"] = str(user_note)

        self._items.append(transposed)
        self._recompute_sequence_links()
        return self._items[-1]

    def transpose_item(self, basket_item_id: int, semitone_shift: int) -> Dict[str, Any]:
        """Transpose a specific basket item by `semitone_shift` semitones."""
        for idx, item in enumerate(self._items):
            if int(item.get("basket_item_id", -1)) == int(basket_item_id):
                updated = transpose_window_dict(item, semitone_shift=int(semitone_shift))
                updated["basket_item_id"] = item["basket_item_id"]
                updated["source_audio_id"] = item["source_audio_id"]
                updated["source_file_name"] = item["source_file_name"]
                updated["user_note"] = item.get("user_note", "")
                self._items[idx] = updated
                self._recompute_sequence_links()
                return self._items[idx]
        raise KeyError(f"Basket item ID {basket_item_id} not found.")

    def remove_item(self, basket_item_id: int) -> None:
        """Remove an item from the basket by its basket_item_id."""
        self._items = [
            it for it in self._items if int(it.get("basket_item_id", -1)) != int(basket_item_id)
        ]
        self._recompute_sequence_links()

    def clear(self) -> None:
        """Remove all items from the composition basket."""
        self._items.clear()

    def _recompute_sequence_links(self) -> None:
        """Update sequential start/end times, P/L/R transitions, and voice leading across the basket."""
        cursor_sec = 0.0
        prev_chord: Optional[str] = None
        prev_pcs: Optional[List[int]] = None

        for idx, item in enumerate(self._items):
            dur = float(item.get("duration_sec", 2.0))
            item["sequence_index"] = idx
            item["sequence_start_sec"] = round(cursor_sec, 4)
            item["sequence_end_sec"] = round(cursor_sec + dur, 4)
            cursor_sec += dur

            curr_chord = str(item.get("hmm_chord", "C"))
            curr_pcs = list(item.get("chord_pcs", chord_label_to_pcs(curr_chord)))

            if prev_chord is not None and prev_pcs is not None:
                plr = identify_neo_riemannian_plr(prev_chord, curr_chord)
                vl = compute_parsimonious_voice_leading(prev_pcs, curr_pcs)
            else:
                plr = {"op": "START", "description": "Initial basket item"}
                vl = compute_parsimonious_voice_leading(curr_pcs, curr_pcs)

            item["plr_from_prev"] = plr["op"]
            item["plr_description"] = plr["description"]
            item["voice_leading"] = vl

            prev_chord = curr_chord
            prev_pcs = curr_pcs

    def get_summary(self) -> Dict[str, Any]:
        """Return all basket items and overall sequence smoothness metrics."""
        if not self._items:
            return {
                "n_items": 0,
                "total_duration_sec": 0.0,
                "mean_voice_leading_l1": 0.0,
                "chord_progression": [],
                "plr_progression": [],
                "items": [],
            }

        l1_steps = [
            int(it["voice_leading"]["l1_semitone_distance"])
            for it in self._items[1:]
        ]
        return {
            "n_items": len(self._items),
            "total_duration_sec": round(sum(float(it.get("duration_sec", 0.0)) for it in self._items), 4),
            "mean_voice_leading_l1": round(float(np.mean(l1_steps)), 3) if l1_steps else 0.0,
            "chord_progression": [it["hmm_chord"] for it in self._items],
            "plr_progression": [it["plr_from_prev"] for it in self._items[1:]],
            "items": self._items,
        }


def compare_multi_audio_phase_space(
    sessions: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Compute 2D (F5_norm, F4_norm) harmonic topology phase-space clouds, centroids,
    and 95% confidence ellipses across multiple analyzed audio recordings (View 6).

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Friendly, M., Monette, G., & Fox, J. (2013). Elliptical insights: understanding
          statistical methods through elliptical geometry. Statistical Science, 28(1), 1-39.

    Equations (ASCII):
        Centroid: mu = (mean(F5_norm), mean(F4_norm))
        Covariance: Sigma = cov(F5_norm, F4_norm)
        95% Confidence Ellipse radii: r_i = sqrt(chi2_2(0.95) * lambda_i), where chi2_2(0.95) = 5.991

    Parameters:
        sessions (Sequence[Dict[str, Any]]): List of dicts with 'audio_id', 'file_name', and 'windows'.

    Returns:
        Dict[str, Any]: Multi-audio phase-space comparison payload.
    """
    tracks_out: List[Dict[str, Any]] = []
    chi2_95 = 5.99146

    for sess in sessions:
        aid = str(sess.get("audio_id", "unknown"))
        fname = str(sess.get("file_name", aid))
        wins = sess.get("windows", [])
        if not wins:
            continue

        f5_vals = np.array([float(w.get("F12_5_norm", 0.0)) for w in wins], dtype=np.float64)
        f4_vals = np.array([float(w.get("F12_4_norm", 0.0)) for w in wins], dtype=np.float64)
        hd_vals = f5_vals - f4_vals

        mu_f5 = float(np.mean(f5_vals))
        mu_f4 = float(np.mean(f4_vals))
        mu_hd = float(np.mean(hd_vals))

        # Compute 95% confidence ellipse polygon (36 points)
        ellipse_x: List[float] = []
        ellipse_y: List[float] = []
        if len(f5_vals) >= 3 and (np.std(f5_vals) > 1e-6 or np.std(f4_vals) > 1e-6):
            cov = np.cov( np.vstack([f5_vals, f4_vals]) )
            eigvals, eigvecs = np.linalg.eigh(cov)
            eigvals = np.maximum(eigvals, 1e-6)
            radii = np.sqrt(chi2_95 * eigvals)
            angles = np.linspace(0.0, 2.0 * math.pi, 37)
            circle = np.vstack([radii[0] * np.cos(angles), radii[1] * np.sin(angles)])
            pts = (eigvecs @ circle)
            ellipse_x = np.round(np.clip(mu_f5 + pts[0, :], 0.0, 1.0), 4).tolist()
            ellipse_y = np.round(np.clip(mu_f4 + pts[1, :], 0.0, 1.0), 4).tolist()

        tracks_out.append({
            "audio_id": aid,
            "file_name": fname,
            "n_windows": len(wins),
            "f5_points": np.round(f5_vals, 4).tolist(),
            "f4_points": np.round(f4_vals, 4).tolist(),
            "h_delta_points": np.round(hd_vals, 4).tolist(),
            "window_labels": [str(w.get("label", f"W{i+1:02d}")) for i, w in enumerate(wins)],
            "window_chords": [str(w.get("hmm_chord", "C")) for w in wins],
            "centroid_f5": round(mu_f5, 4),
            "centroid_f4": round(mu_f4, 4),
            "mean_h_delta": round(mu_hd, 4),
            "ellipse_x": ellipse_x,
            "ellipse_y": ellipse_y,
        })

    return {
        "n_tracks": len(tracks_out),
        "tracks": tracks_out,
    }
