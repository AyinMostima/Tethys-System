"""
Multi-Layer Tonality, Mode, Chord, Neo-Riemannian Tonnetz, Forte Set Theory,
and Fourier-Driven Compositional Advisor Engine.

Reuses tethys_system.analyzer.chord, tethys_system.analyzer.tonnetz, and
tethys_system.core.pcset_backend to translate Fourier balance and chroma
distributions into actionable music theory and compositional data.

References:
    - Krumhansl, C. L. (1990). Cognitive Foundations of Musical Pitch. Oxford University Press.
    - Temperley, D. (1999). What's key for key? Music Perception, 17(1), 65-100.
    - Oudre, L., Grenier, Y., & Fevotte, C. (2009). Template-based chord recognition. ISMIR.
    - Cohn, R. (1998). Introduction to Neo-Riemannian theory. Journal of Music Theory, 42(2), 167-180.
    - Forte, A. (1973). The Structure of Atonal Music. Yale University Press.
    - Tymoczko, D. (2011). A Geometry of Music. Oxford University Press.
"""
from __future__ import annotations

import itertools
import math
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from tethys_system.analyzer.chord import (
    CHORD_LABELS,
    CHROMA_LABELS,
    ChordAnalyzer,
    calculate_frame_threshold,
    generate_chord_templates,
    parse_chord_label,
)
from tethys_system.analyzer.tonnetz import TonnetzAnalyzer
from tethys_system.core.pcset_backend import normalize_pc_vector, rotate_pc

from tethys_harmony_studio.config.scales_and_modes import (
    CHURCH_MODE_SPECS,
    FORTE_PRIME_CATALOG,
    KK_MAJOR_PROFILE,
    KK_MINOR_PROFILE,
    PENTATONIC_MODE_SPECS,
    PITCH_CLASS_NAMES,
    TEMPERLEY_MAJOR_PROFILE,
    TEMPERLEY_MINOR_PROFILE,
    pcs_to_note_names,
)
from tethys_harmony_studio.engine.audio_cache import CachedAudioFeatures
from tethys_harmony_studio.engine.fourier_tracker import (
    HEXATONIC_SYSTEMS,
    OCTATONIC_COLLECTIONS,
    analyze_single_pc_vector_fourier,
)
from tethys_harmony_studio.engine.window_slicer import TimeWindow


def _pearson_corr(x: np.ndarray, y: np.ndarray) -> float:
    """
    Compute Pearson correlation coefficient between two 1D vectors.

    Equations (ASCII):
        r(x, y) = sum((x - mean(x)) * (y - mean(y))) / (||x - mean(x)||_2 * ||y - mean(y)||_2)
    """
    xm = x - np.mean(x)
    ym = y - np.mean(y)
    denom = float(np.linalg.norm(xm) * np.linalg.norm(ym))
    if denom <= 1e-12:
        return 0.0
    return float(np.dot(xm, ym) / denom)


def recognize_window_key_and_mode(
    pc_weights: np.ndarray,
    *,
    profile_model: str = "krumhansl_temperley_ensemble",
) -> Dict[str, Any]:
    """
    Recognize the dominant Western Key (24 Major/Minor), Diatonic Church Mode (7 modes x 12 roots),
    and East Asian Pentatonic Mode (5 modes x 12 roots) from a 12-D pitch-class vector.

    References:
        - Krumhansl, C. L. (1990). Cognitive Foundations of Musical Pitch. OUP.
        - Temperley, D. (1999). What's key for key? Music Perception, 17(1), 65-100.

    Equations (ASCII):
        r_key(root, mode) = 0.5 * corr(w, rotate(KK_mode, root))
                          + 0.5 * corr(w, rotate(Temp_mode, root))
        score_mode(root, M) = dot(w_unit, T_{root, M})

    Parameters:
        pc_weights (np.ndarray): 12-D pitch-class weight vector.
        profile_model (str): 'krumhansl', 'temperley', or 'krumhansl_temperley_ensemble'.

    Returns:
        Dict[str, Any]: Recognized key, church mode, pentatonic mode, and top candidates.
    """
    w = np.asarray(pc_weights, dtype=np.float64).ravel()
    if w.shape[0] != 12 or float(np.sum(w)) <= 1e-12:
        return {
            "key_name": "C Major",
            "key_tonic": "C",
            "key_tonic_pc": 0,
            "key_mode": "major",
            "key_confidence": 0.0,
            "top_keys": [],
            "church_mode": "C Ionian",
            "church_mode_tonic": "C",
            "church_mode_type": "Ionian",
            "church_mode_pcs": [0, 2, 4, 5, 7, 9, 11],
            "church_mode_notes": ["C", "D", "E", "F", "G", "A", "B"],
            "church_mode_confidence": 0.0,
            "pentatonic_mode": "C Gong",
            "pentatonic_tonic": "C",
            "pentatonic_type": "Gong",
            "pentatonic_pcs": [0, 2, 4, 7, 9],
            "pentatonic_notes": ["C", "D", "E", "G", "A"],
            "pentatonic_confidence": 0.0,
        }

    w_l2 = normalize_pc_vector(w, mode="l2")
    kk_maj = np.asarray(KK_MAJOR_PROFILE, dtype=np.float64)
    kk_min = np.asarray(KK_MINOR_PROFILE, dtype=np.float64)
    tp_maj = np.asarray(TEMPERLEY_MAJOR_PROFILE, dtype=np.float64)
    tp_min = np.asarray(TEMPERLEY_MINOR_PROFILE, dtype=np.float64)

    # 1. 24 Major/Minor Key correlation
    key_candidates: List[Dict[str, Any]] = []
    for root in range(12):
        note = PITCH_CLASS_NAMES[root]
        for mode_label, kk_prof, tp_prof in [
            ("major", np.roll(kk_maj, root), np.roll(tp_maj, root)),
            ("minor", np.roll(kk_min, root), np.roll(tp_min, root)),
        ]:
            r_kk = _pearson_corr(w_l2, kk_prof)
            r_tp = _pearson_corr(w_l2, tp_prof)
            if profile_model == "krumhansl":
                score = r_kk
            elif profile_model == "temperley":
                score = r_tp
            else:
                score = 0.5 * r_kk + 0.5 * r_tp

            # Slight bonus if root is the strongest pitch class and triad third matches
            third_pc = (root + (4 if mode_label == "major" else 3)) % 12
            fifth_pc = (root + 7) % 12
            triad_support = 0.08 * (w_l2[root] + 0.6 * w_l2[third_pc] + 0.5 * w_l2[fifth_pc])
            total_score = float(score + triad_support)

            key_candidates.append({
                "key_name": f"{note} {'Major' if mode_label == 'major' else 'Minor'}",
                "key_tonic": note,
                "key_tonic_pc": int(root),
                "key_mode": mode_label,
                "confidence": round(float(np.clip(score, -1.0, 1.0)), 4),
                "_rank_score": total_score,
            })

    key_candidates.sort(key=lambda x: x["_rank_score"], reverse=True)
    best_key = key_candidates[0]
    top_keys = [
        {k: v for k, v in cand.items() if not k.startswith("_")}
        for cand in key_candidates[:3]
    ]

    # 2. 7 Diatonic Church Modes (84 templates)
    church_order = ["Ionian", "Lydian", "Mixolydian", "Dorian", "Aeolian", "Phrygian", "Locrian"]
    best_church: Optional[Dict[str, Any]] = None
    best_church_score = -1e9

    for m_idx, mode_name in enumerate(church_order):
        spec = CHURCH_MODE_SPECS[mode_name]
        intervals = spec["intervals"]
        weights_map = spec["weights"]
        tie_bonus = (len(church_order) - m_idx) * 1e-4

        for root in range(12):
            tmpl = np.full(12, -0.35, dtype=np.float64)
            pcs = [(root + iv) % 12 for iv in intervals]
            for iv in intervals:
                tmpl[(root + iv) % 12] = float(weights_map.get(iv, 1.0))
            tmpl_norm = tmpl / np.linalg.norm(tmpl)
            sc = float(np.dot(w_l2, tmpl_norm)) + tie_bonus
            if sc > best_church_score:
                best_church_score = sc
                best_church = {
                    "church_mode": f"{PITCH_CLASS_NAMES[root]} {mode_name}",
                    "church_mode_tonic": PITCH_CLASS_NAMES[root],
                    "church_mode_tonic_pc": int(root),
                    "church_mode_type": mode_name,
                    "church_mode_pcs": pcs,
                    "church_mode_notes": pcs_to_note_names(pcs),
                    "church_mode_confidence": round(float(np.clip(sc, 0.0, 1.0)), 4),
                }

    # 3. 5 East Asian Pentatonic Modes (60 templates)
    pent_order = ["Gong", "Yu", "Zhi", "Shang", "Jue"]
    best_pent: Optional[Dict[str, Any]] = None
    best_pent_score = -1e9

    for p_idx, p_name in enumerate(pent_order):
        spec = PENTATONIC_MODE_SPECS[p_name]
        intervals = spec["intervals"]
        weights_map = spec["weights"]
        tie_bonus = (len(pent_order) - p_idx) * 1e-4

        for root in range(12):
            tmpl = np.full(12, -0.30, dtype=np.float64)
            pcs = [(root + iv) % 12 for iv in intervals]
            for iv in intervals:
                tmpl[(root + iv) % 12] = float(weights_map.get(iv, 1.0))
            tmpl_norm = tmpl / np.linalg.norm(tmpl)
            sc = float(np.dot(w_l2, tmpl_norm)) + tie_bonus
            if sc > best_pent_score:
                best_pent_score = sc
                best_pent = {
                    "pentatonic_mode": f"{PITCH_CLASS_NAMES[root]} {p_name}",
                    "pentatonic_tonic": PITCH_CLASS_NAMES[root],
                    "pentatonic_tonic_pc": int(root),
                    "pentatonic_type": p_name,
                    "pentatonic_pcs": pcs,
                    "pentatonic_notes": pcs_to_note_names(pcs),
                    "pentatonic_confidence": round(float(np.clip(sc, 0.0, 1.0)), 4),
                }

    out = {
        "key_name": best_key["key_name"],
        "key_tonic": best_key["key_tonic"],
        "key_tonic_pc": best_key["key_tonic_pc"],
        "key_mode": best_key["key_mode"],
        "key_confidence": best_key["confidence"],
        "top_keys": top_keys,
    }
    if best_church:
        out.update(best_church)
    if best_pent:
        out.update(best_pent)
    return out


def analyze_pcset_theory(active_pcs: Sequence[int]) -> Dict[str, Any]:
    """
    Compute Allen Forte (1973) Pitch-Class Set Theory metrics for a set of active
    pitch classes: Normal Form, Prime Form, Forte Set Name, and 6-D Interval Class Vector (ICV).

    References:
        - Forte, A. (1973). The Structure of Atonal Music. Yale University Press.
        - Rahn, J. (1980). Basic Atonal Theory. Longman.

    Equations (ASCII):
        - Interval Class between p and q:
            ic(p, q) = min((q - p) mod 12, (p - q) mod 12) in {1..6}
        - Interval Class Vector:
            ICV[k - 1] = count_{p < q in S} (ic(p, q) == k)   for k = 1..6
        - Prime Form:
            Minimal lexicographic zero-based normal form over all T_n(S) and T_n I(S).

    Parameters:
        active_pcs (Sequence[int]): Active pitch classes (0..11).

    Returns:
        Dict[str, Any]: Dictionary containing 'active_pcs', 'active_notes',
            'cardinality', 'normal_form', 'prime_form', 'forte_number',
            'forte_description', and 'icv'.
    """
    unique_pcs = sorted(set(int(p) % 12 for p in active_pcs))
    k = len(unique_pcs)
    if k == 0:
        return {
            "active_pcs": [],
            "active_notes": [],
            "cardinality": 0,
            "normal_form": [],
            "prime_form": [],
            "forte_number": "0-1",
            "forte_description": "Empty Set (Silence)",
            "icv": [0, 0, 0, 0, 0, 0],
        }

    # 1. Compute 6-D Interval Class Vector (ICV)
    icv = [0, 0, 0, 0, 0, 0]
    for i in range(k):
        for j in range(i + 1, k):
            diff = (unique_pcs[j] - unique_pcs[i]) % 12
            ic = min(diff, 12 - diff)
            if 1 <= ic <= 6:
                icv[ic - 1] += 1

    # 2. Normal Form helper (most compact rotation packed to the left)
    def _best_zero_shifted_rotations(pcs_list: List[int]) -> Tuple[List[int], List[int]]:
        n = len(pcs_list)
        if n == 1:
            return [0], list(pcs_list)
        candidates: List[Tuple[Tuple[int, ...], List[int], List[int]]] = []
        for r in range(n):
            rot = [pcs_list[(r + idx) % n] for idx in range(n)]
            base = rot[0]
            zeroed = [(p - base) % 12 for p in rot]
            # Rahn compactness key: outer span first, then inner spans from right to left
            key_tuple = tuple(zeroed[-1::-1])
            candidates.append((key_tuple, zeroed, rot))
        candidates.sort(key=lambda item: item[0])
        return candidates[0][1], candidates[0][2]

    norm_zeroed, normal_form = _best_zero_shifted_rotations(unique_pcs)
    inv_pcs = sorted((12 - p) % 12 for p in unique_pcs)
    inv_zeroed, _ = _best_zero_shifted_rotations(inv_pcs)

    prime_tuple = tuple(min(norm_zeroed, inv_zeroed, key=lambda arr: tuple(arr[-1::-1])))
    prime_form = list(prime_tuple)

    if prime_tuple in FORTE_PRIME_CATALOG:
        forte_num, forte_desc = FORTE_PRIME_CATALOG[prime_tuple]
    elif k == 12:
        forte_num, forte_desc = ("12-1", "Chromatic Aggregate")
    else:
        forte_num = f"{k}-[{''.join(str(x) if x < 10 else ('T' if x == 10 else 'E') for x in prime_form)}]"
        forte_desc = f"{k}-Note Pitch-Class Collection"

    return {
        "active_pcs": unique_pcs,
        "active_notes": pcs_to_note_names(unique_pcs),
        "cardinality": k,
        "normal_form": normal_form,
        "prime_form": prime_form,
        "forte_number": forte_num,
        "forte_description": forte_desc,
        "icv": icv,
    }


def identify_neo_riemannian_plr(chord1_label: str, chord2_label: str) -> Dict[str, str]:
    """
    Identify canonical Neo-Riemannian P/L/R and functional transformations between
    two major/minor triads.

    References:
        - Cohn, R. (1998). Introduction to Neo-Riemannian theory: a survey and a
          historical perspective. Journal of Music Theory, 42(2), 167-180.
        - Tymoczko, D. (2011). A Geometry of Music. Oxford University Press.

    Equations (ASCII):
        For triad T_1 = (r_1, q_1) and T_2 = (r_2, q_2), delta = (r_2 - r_1) mod 12:
        - Identical: (delta == 0 and q_1 == q_2) -> "ID"
        - Parallel (P): (delta == 0 and q_1 != q_2) -> "P"
        - Relative (R):
            (q_1 == major, q_2 == minor, delta == 9) or
            (q_1 == minor, q_2 == major, delta == 3) -> "R"
        - Leading-Tone Exchange (L):
            (q_1 == major, q_2 == minor, delta == 4) or
            (q_1 == minor, q_2 == major, delta == 8) -> "L"

    Parameters:
        chord1_label (str): First chord label (e.g., 'C', 'Am').
        chord2_label (str): Second chord label (e.g., 'Am', 'F').

    Returns:
        Dict[str, str]: Dictionary with 'op' (short code) and 'description'.
    """
    r1, q1 = parse_chord_label(chord1_label)
    r2, q2 = parse_chord_label(chord2_label)
    if r1 is None or r2 is None:
        return {"op": "-", "description": "Unknown transition"}

    delta = (r2 - r1) % 12
    if delta == 0 and q1 == q2:
        return {"op": "=", "description": "Static harmony (chord sustained)"}
    if delta == 0 and q1 != q2:
        return {"op": "P", "description": "Parallel (same root, mode switch)"}

    if q1 == "major" and q2 == "minor":
        if delta == 9:
            return {"op": "R", "description": "Relative (major to relative minor, e.g. C to Am)"}
        if delta == 4:
            return {"op": "L", "description": "Leading-tone exchange (e.g. C to Em)"}
        if delta == 1:
            return {"op": "S", "description": "Slide (shared third, e.g. C to C#m)"}
        if delta == 5:
            return {"op": "N", "description": "Nebenverwandt (minor subdominant, e.g. C to Fm)"}
        if delta == 8:
            return {"op": "H", "description": "Hexatonic pole (chromatic opposite, e.g. C to G#m)"}
        if delta == 2:
            return {"op": "PR", "description": "Compound PR (stepwise supertonic, e.g. C to Dm)"}

    if q1 == "minor" and q2 == "major":
        if delta == 3:
            return {"op": "R", "description": "Relative (minor to relative major, e.g. Am to C)"}
        if delta == 8:
            return {"op": "L", "description": "Leading-tone exchange (e.g. Am to F)"}
        if delta == 11:
            return {"op": "S", "description": "Slide (shared third, e.g. C#m to C)"}
        if delta == 7:
            return {"op": "N", "description": "Nebenverwandt (major dominant, e.g. Fm to C)"}
        if delta == 4:
            return {"op": "H", "description": "Hexatonic pole (e.g. G#m to C)"}
        if delta == 10:
            return {"op": "RP", "description": "Compound RP (e.g. Dm to C)"}

    if q1 == "major" and q2 == "major":
        if delta == 7:
            return {"op": "D", "description": "Dominant fifth (RL, e.g. C to G)"}
        if delta == 5:
            return {"op": "SD", "description": "Subdominant fourth (LR, e.g. C to F)"}
        if delta == 4:
            return {"op": "LP", "description": "Major-third chromatic mediant (LP, e.g. C to E)"}
        if delta == 8:
            return {"op": "PL", "description": "Flat-sixth chromatic mediant (PL, e.g. C to G#)"}
        if delta == 3:
            return {"op": "PR", "description": "Minor-third mediant (PR, e.g. C to D#)"}
        if delta == 9:
            return {"op": "RP", "description": "Major-sixth mediant (RP, e.g. C to A)"}

    if q1 == "minor" and q2 == "minor":
        if delta == 7:
            return {"op": "D", "description": "Minor dominant fifth (LR, e.g. Am to Em)"}
        if delta == 5:
            return {"op": "SD", "description": "Minor subdominant fourth (RL, e.g. Am to Dm)"}
        if delta == 4:
            return {"op": "PL", "description": "Major-third minor mediant (PL, e.g. Am to C#m)"}
        if delta == 8:
            return {"op": "LP", "description": "Flat-sixth minor mediant (LP, e.g. Am to Fm)"}
        if delta == 3:
            return {"op": "RP", "description": "Minor-third minor mediant (RP, e.g. Am to Cm)"}
        if delta == 9:
            return {"op": "PR", "description": "Major-sixth minor mediant (PR, e.g. Am to F#m)"}

    return {"op": f"T{delta}", "description": f"Transposition by +{delta} semitones"}


def chord_label_to_pcs(chord_label: str) -> List[int]:
    """Return the 3 triad pitch classes [root, third, fifth] for a chord label."""
    root_pc, quality = parse_chord_label(chord_label)
    if root_pc is None:
        return [0, 4, 7]
    third_pc = (root_pc + (3 if quality == "minor" else 4)) % 12
    fifth_pc = (root_pc + 7) % 12
    return [int(root_pc), int(third_pc), int(fifth_pc)]


def parse_chord_to_pcs(chord_label: str) -> Tuple[Optional[int], str, List[int]]:
    """Return (root_pc, quality, pcs) for a chord label."""
    root_pc, quality = parse_chord_label(chord_label)
    if root_pc is None:
        return None, "none", []
    return root_pc, quality, chord_label_to_pcs(chord_label)


def compute_parsimonious_voice_leading(
    chord1_pcs: Sequence[int],
    chord2_pcs: Sequence[int],
) -> Dict[str, Any]:
    """
    Compute the minimal-work (L1 Manhattan semitone distance) voice-leading path
    and common tones between two pitch-class sets (triads or tetrachords).

    References:
        - Tymoczko, D. (2006). The Geometry of Musical Chords. Science, 313(5783), 72-74.
        - Cohn, R. (1996). Maximally smooth cycles. Music Analysis, 15(1), 9-40.

    Equations (ASCII):
        d_circ(p, q) = ((q - p + 6) mod 12) - 6   in [-6, +6]
        L1(A, B)     = min_{pi in Sym} sum_{i} |d_circ(A_i, B_{pi(i)})|

    Parameters:
        chord1_pcs (Sequence[int]): Source chord pitch classes.
        chord2_pcs (Sequence[int]): Target chord pitch classes.

    Returns:
        Dict[str, Any]: Common tones, minimal L1 semitone distance, and per-voice moves.
    """
    pcs1 = [int(p) % 12 for p in chord1_pcs]
    pcs2 = [int(p) % 12 for p in chord2_pcs]
    if not pcs1 or not pcs2:
        return {
            "common_tones_pcs": [],
            "common_tones_notes": [],
            "n_common_tones": 0,
            "l1_semitone_distance": 0,
            "voice_moves": [],
            "summary": "No voice movement",
        }

    set1 = set(pcs1)
    set2 = set(pcs2)
    common_pcs = [p for p in pcs1 if p in set2]
    common_notes = pcs_to_note_names(common_pcs)

    # Match equal-sized lists via permutation minimization
    n = min(len(pcs1), len(pcs2))
    src = pcs1[:n]
    tgt = pcs2[:n]

    best_dist = 999
    best_moves: List[Dict[str, Any]] = []

    for perm in itertools.permutations(tgt):
        total_d = 0
        moves: List[Dict[str, Any]] = []
        for p_from, p_to in zip(src, perm):
            diff = ((p_to - p_from + 6) % 12) - 6
            if diff == -6 and p_to > p_from:
                diff = 6
            total_d += abs(diff)
            moves.append({
                "from_pc": int(p_from),
                "from_note": PITCH_CLASS_NAMES[p_from],
                "to_pc": int(p_to),
                "to_note": PITCH_CLASS_NAMES[p_to],
                "semitones": int(diff),
            })
        if total_d < best_dist:
            best_dist = total_d
            best_moves = moves

    non_zero_moves = [
        f"{m['from_note']}->{m['to_note']} ({m['semitones']:+d})"
        for m in best_moves if m["semitones"] != 0
    ]
    summary_str = ", ".join(non_zero_moves) if non_zero_moves else "All voices held (0 semitones)"

    return {
        "common_tones_pcs": common_pcs,
        "common_tones_notes": common_notes,
        "n_common_tones": len(common_pcs),
        "l1_semitone_distance": int(best_dist),
        "voice_moves": best_moves,
        "summary": summary_str,
    }


class FourierCompositionAdvisor:
    """
    Translates Quinn/Amiot Fourier balance magnitudes (F_1..F_6), net consonance (H_delta),
    phase angles (theta_1..theta_6), and modal profiles into concrete scales, chord
    extensions, and orchestration guidelines for composers.
    """

    @staticmethod
    def recommend_for_window(
        fourier_win: Dict[str, Any],
        tonality_info: Dict[str, Any],
        chord_label: str,
    ) -> Dict[str, Any]:
        """
        Generate phase-locked scale, harmony, and orchestration recommendations for one window.

        References:
            - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
            - Amiot, E. (2016). Music Through Fourier Space. Springer.
            - Messiaen, O. (1944). Technique de mon langage musical. Leduc.
            - Cohn, R. (1996). Maximally smooth cycles, hexatonic systems. Music Analysis.

        Equations (ASCII):
            Selection Decision Tree:
            1. If F6_norm == max_b(F_b_norm) and F6_norm >= 0.50:
                 -> Messiaen Mode 1 (Whole-Tone WT_0 or WT_1 locked by theta_6)
            2. Else if (F4_norm == max_b(F_b_norm) and F4_norm >= 0.45) or H_delta_norm <= -0.10:
                 -> Messiaen Mode 2 (Octatonic OCT_0_1 / OCT_1_2 / OCT_0_2 locked by theta_4)
            3. Else if F3_norm == max_b(F_b_norm) and F3_norm >= 0.50:
                 -> Cohn Hexatonic Scale (locked by theta_3)
            4. Else if F5_norm >= 0.40 or H_delta_norm >= 0.08:
                 -> If F2_norm < 0.25: Pentatonic Mode; Else: Diatonic Church Mode
            5. Else if F2_norm >= F1_norm:
                 -> Bartok Acoustic / Polarity Axis Collection
            6. Else:
                 -> Ligeti / Lutoslawski Chromatic Cluster Span
        """
        f_norm = fourier_win.get("forces_norm", {})
        f1 = float(f_norm.get(1, fourier_win.get("F12_1_norm", 0.0)))
        f2 = float(f_norm.get(2, fourier_win.get("F12_2_norm", 0.0)))
        f3 = float(f_norm.get(3, fourier_win.get("F12_3_norm", 0.0)))
        f4 = float(f_norm.get(4, fourier_win.get("F12_4_norm", 0.0)))
        f5 = float(f_norm.get(5, fourier_win.get("F12_5_norm", 0.0)))
        f6 = float(f_norm.get(6, fourier_win.get("F12_6_norm", 0.0)))
        h_delta = float(fourier_win.get("H_delta_norm") or (f5 - f4))
        sem = fourier_win.get("semantics", {})
        dom_b = int(sem.get("dominant_balance_b", 5))

        if (dom_b == 6 and f6 >= 0.25) or (f6 >= 0.35 and f6 > f5 and f6 > f4):
            wt_pol = sem.get("f6_wholetone_polarity", "WT_0")
            wt_pcs = list(sem.get("f6_wholetone_pcs", [0, 2, 4, 6, 8, 10]))
            wt_notes = pcs_to_note_names(wt_pcs)
            root_note = wt_notes[0]
            wt_label = "the even whole-tone collection" if wt_pol == "WT_0" else "the odd whole-tone collection"
            return {
                "recommended_family": "Whole-Tone (Messiaen Mode 1)",
                "recommended_scale_name": f"{wt_pol} Whole-Tone Scale ({root_note} Whole-Tone)",
                "recommended_pcs": wt_pcs,
                "recommended_notes": wt_notes,
                "Suggested_Extensions": [f"{root_note}7(#5)", f"{root_note}9(#11)", f"{wt_notes[2]}+"],
                "orchestration_advice": (
                    f"Strong F6 whole-tone balance ({f6:.2f}) aligned with {wt_label}. "
                    "Suits harp, celesta, flute, and muted strings in a Debussy or Messiaen style."
                ),
            }

        if (dom_b == 4 and f4 >= 0.25) or (h_delta <= -0.08 and f4 >= 0.22):
            oct_mode = sem.get("f4_octatonic_mode", "OCT_0_1")
            oct_info = OCTATONIC_COLLECTIONS.get(oct_mode, OCTATONIC_COLLECTIONS["OCT_0_1"])
            oct_pcs = list(oct_info["pcs"])
            oct_notes = list(oct_info["notes"])
            dim_pcs = sem.get("f4_diminished_pcs", [0, 3, 6, 9])
            axis_triads = [f"{PITCH_CLASS_NAMES[p]}" for p in dim_pcs] + [
                f"{PITCH_CLASS_NAMES[p]}m" for p in dim_pcs
            ]
            return {
                "recommended_family": "Octatonic (Messiaen Mode 2)",
                "recommended_scale_name": oct_info["name"],
                "recommended_pcs": oct_pcs,
                "recommended_notes": oct_notes,
                "Suggested_Extensions": axis_triads[:4],
                "orchestration_advice": (
                    f"Strong F4 octatonic and diminished tension ({f4:.2f}, dH={h_delta:+.2f}). "
                    f"Layer tritone-related triads ({axis_triads[0]} and {axis_triads[2]}) "
                    "in brass or woodwinds in a Stravinsky or Rimsky-Korsakov style."
                ),
            }

        if (dom_b == 3 and f3 >= 0.25) or (f3 >= 0.35 and f3 > f5):
            hex_mode = sem.get("f3_hexatonic_mode", "HEX_0_1")
            hex_info = HEXATONIC_SYSTEMS.get(hex_mode, HEXATONIC_SYSTEMS["HEX_0_1"])
            hex_pcs = list(hex_info["pcs"])
            hex_notes = list(hex_info["notes"])
            aug_axis = sem.get("f3_augmented_axis", "C+")
            return {
                "recommended_family": "Hexatonic (Cohn Augmented System)",
                "recommended_scale_name": hex_info["name"],
                "recommended_pcs": hex_pcs,
                "recommended_notes": hex_notes,
                "Suggested_Extensions": [aug_axis, f"{hex_notes[0]}maj7(#5)", f"{hex_notes[1]}m(maj7)"],
                "orchestration_advice": (
                    f"Strong F3 augmented symmetry ({f3:.2f}) along the {aug_axis} axis. "
                    "Use Neo-Riemannian LP or PL major-third chromatic mediant moves."
                ),
            }

        if dom_b == 5 or f5 >= 0.22 or h_delta >= 0.05:
            if f2 < 0.25 and tonality_info.get("pentatonic_confidence", 0.0) >= 0.65:
                p_name = tonality_info.get("pentatonic_mode", "C Gong")
                p_pcs = list(tonality_info.get("pentatonic_pcs", [0, 2, 4, 7, 9]))
                p_notes = list(tonality_info.get("pentatonic_notes", ["C", "D", "E", "G", "A"]))
                return {
                    "recommended_family": "Anhemitonic Pentatonic",
                    "recommended_scale_name": f"{p_name} Pentatonic",
                    "recommended_pcs": p_pcs,
                    "recommended_notes": p_notes,
                    "Suggested_Extensions": [f"{chord_label}(add9)", f"{chord_label}sus2", f"{chord_label}6/9"],
                    "orchestration_advice": (
                        f"Strong F5 fifth consonance ({f5:.2f}) with low semitone roughness (F2={f2:.2f}). "
                        "Pair open-fifth horn or cello drones with pentatonic woodwind voicings."
                    ),
                }

            c_name = tonality_info.get("church_mode", "C Ionian")
            c_pcs = list(tonality_info.get("church_mode_pcs", [0, 2, 4, 5, 7, 9, 11]))
            c_notes = list(tonality_info.get("church_mode_notes", ["C", "D", "E", "F", "G", "A", "B"]))
            return {
                "recommended_family": "Diatonic Church Mode",
                "recommended_scale_name": c_name,
                "recommended_pcs": c_pcs,
                "recommended_notes": c_notes,
                "Suggested_Extensions": [chord_label, f"{chord_label}maj9", f"{chord_label}add11"],
                "orchestration_advice": (
                    f"Diatonic F5 consonance ({f5:.2f}, dH={h_delta:+.2f}) centered on {c_name}. "
                    "Suits warm harmonic pads, diatonic counterpoint, and open triadic voicings."
                ),
            }

        if f2 >= f1:
            root_pc = int(tonality_info.get("key_tonic_pc", 0))
            # Bartok acoustic scale (Lydian Dominant: 0, 2, 4, 6, 7, 9, 10)
            ac_pcs = [(root_pc + iv) % 12 for iv in (0, 2, 4, 6, 7, 9, 10)]
            ac_notes = pcs_to_note_names(ac_pcs)
            return {
                "recommended_family": "Bartok Acoustic / Tritone Axis",
                "recommended_scale_name": f"{PITCH_CLASS_NAMES[root_pc]} Acoustic (Lydian Dominant)",
                "recommended_pcs": ac_pcs,
                "recommended_notes": ac_notes,
                "Suggested_Extensions": [f"{PITCH_CLASS_NAMES[root_pc]}7(#11)", f"{PITCH_CLASS_NAMES[(root_pc + 6) % 12]}7"],
                "orchestration_advice": (
                    f"High F2 tritone and minor-second tension ({f2:.2f}). "
                    "Pair with Bartok acoustic overtone voicings or tritone-axis counterpoint."
                ),
            }

        # Default F1 Chromatic cluster
        root_pc = int(tonality_info.get("key_tonic_pc", 0))
        cl_pcs = [(root_pc + iv) % 12 for iv in range(6)]
        cl_notes = pcs_to_note_names(cl_pcs)
        return {
            "recommended_family": "Chromatic Cluster (F1 Dominant)",
            "recommended_scale_name": f"{PITCH_CLASS_NAMES[root_pc]} Hexachordal Cluster",
            "recommended_pcs": cl_pcs,
            "recommended_notes": cl_notes,
            "Suggested_Extensions": ["Cluster [0,1,2,3,4,5]"],
            "orchestration_advice": (
                f"High F1 chromatic density ({f1:.2f}). "
                "Suits Ligeti-style micropolyphonic string layers or unpitched percussion."
            ),
        }


# Precompute 2D Tonnetz coordinates directly reusing TonnetzAnalyzer
def _build_tonnetz_2d_positions() -> Tuple[Dict[int, np.ndarray], Dict[str, np.ndarray]]:
    """
    Build the exact 2D Tonnetz pitch-class and triad coordinates by directly
    invoking TonnetzAnalyzer's canonical coordinate and triad setup methods.

    References:
        - Cohn, R. (1998). Introduction to Neo-Riemannian theory. JMT.
        - TonnetzAnalyzer._setup_tonnetz_coordinates in tethys_system/analyzer/tonnetz.py.

    Equations (ASCII):
        u = [1.0, 0.0],  v = [0.5, sqrt(3)/2]
        pos(col, row) = (col - 2) * u + (row - 2) * v
        centroid(triad) = (pos(r) + pos(t) + pos(f)) / 3
    """
    ta = TonnetzAnalyzer.__new__(TonnetzAnalyzer)
    ta._setup_note_names()
    ta._setup_tonnetz_coordinates()
    ta._setup_chord_mappings()

    pc_pos: Dict[int, np.ndarray] = {
        int(pc): np.asarray(pos, dtype=np.float64)
        for pc, pos in ta.pc_positions.items()
    }
    triad_pos: Dict[str, np.ndarray] = {}
    for info in ta.major_triads.values():
        triad_pos[str(info["symbol"])] = np.asarray(info["centroid"], dtype=np.float64)
    for info in ta.minor_triads.values():
        triad_pos[str(info["symbol"])] = np.asarray(info["centroid"], dtype=np.float64)

    return pc_pos, triad_pos


TONNETZ_PC_POSITIONS, TONNETZ_TRIAD_POSITIONS = _build_tonnetz_2d_positions()


def analyze_windows_tonality_and_harmony(
    cache_entry: CachedAudioFeatures,
    windows: Sequence[TimeWindow],
    fourier_result: Dict[str, Any],
    *,
    chord_template_decay: float = 0.6,
    hmm_self_transition_prob: float = 0.92,
    active_pitch_threshold_method: str = "adaptive_std",
    active_pitch_threshold_param: float = 0.85,
    semitone_shift: int = 0,
) -> Dict[str, Any]:
    """
    Enrich each TimeWindow in fourier_result with:
        1. Western 24-Key, 7-Church-Mode, and 5-Pentatonic-Mode recognition
        2. Dual-Track Chord Recognition (HMM Viterbi & Median Filter via ChordAnalyzer)
        3. Active Pitch-Class Set extraction, Forte Prime Form, and 6-D ICV
        4. Neo-Riemannian Tonnetz 2D centroid path and P/L/R transformations
        5. Parsimonious voice-leading paths & common tones between consecutive windows
        6. Fourier-driven modern scale & orchestration recommendations

    Parameters:
        cache_entry (CachedAudioFeatures): Cached audio features.
        windows (Sequence[TimeWindow]): Time windows.
        fourier_result (Dict[str, Any]): Output of analyze_windows_fourier.

    Returns:
        Dict[str, Any]: Enriched 'windows', 'global_summary', and 'tonnetz_lattice'.
    """
    chroma_raw = cache_entry.get_chroma("12tet")
    shift = int(semitone_shift) % 12
    if shift != 0:
        chroma_shifted = np.roll(chroma_raw, shift=shift, axis=0)
    else:
        chroma_shifted = chroma_raw

    T = chroma_shifted.shape[1]
    templates = generate_chord_templates(a=float(chord_template_decay), nonchord=False)

    if T > 0:
        hmm_params = {
            "self_transition_prob": float(hmm_self_transition_prob),
            "observation_method": "softmax",
            "observation_temperature": 1.0,
            "initial_distribution": "uniform",
        }
        hmm_indices, hmm_probs = ChordAnalyzer._track_chord_recognition(
            chroma_shifted,
            templates,
            cache_entry.hop_length,
            cache_entry.sr,
            use_hmm=True,
            hmm_params=hmm_params,
        )
        med_indices, _ = ChordAnalyzer._track_chord_recognition(
            chroma_shifted,
            templates,
            cache_entry.hop_length,
            cache_entry.sr,
            use_hmm=False,
            hmm_params=None,
            post_smooth_window=min(11, max(1, (T // 4) | 1)),
        )
    else:
        hmm_indices = np.zeros(0, dtype=int)
        med_indices = np.zeros(0, dtype=int)
        hmm_probs = np.zeros((24, 0), dtype=np.float64)

    # Pre-build 24x2 triad centroid matrix for fast weighted Tonnetz centroid calculation
    triad_pos_mat = np.zeros((24, 2), dtype=np.float64)
    for r in range(12):
        triad_pos_mat[r] = TONNETZ_TRIAD_POSITIONS[PITCH_CLASS_NAMES[r]]
        triad_pos_mat[12 + r] = TONNETZ_TRIAD_POSITIONS[PITCH_CLASS_NAMES[r] + "m"]

    enriched_windows: List[Dict[str, Any]] = []
    prev_chord_label: Optional[str] = None
    prev_chord_pcs: Optional[List[int]] = None
    plr_sequence: List[str] = []
    centroids_list: List[List[float]] = []

    fourier_wins = fourier_result.get("windows", [])
    for idx, (win, f_win) in enumerate(zip(windows, fourier_wins)):
        s = win.frame_start
        e = win.frame_end
        v_raw = np.asarray(f_win.get("pc_weights_raw", np.zeros(12)), dtype=np.float64)

        # 1. Key, Church Mode, and Pentatonic Mode recognition
        tonality = recognize_window_key_and_mode(v_raw)

        # 2. Window-level HMM and Median chord recognition
        # Combine frame-level HMM majority vote with window template similarity
        w_unit = normalize_pc_vector(v_raw, mode="l2")
        win_chord_sim = templates.T @ w_unit  # (24,)

        if e > s and len(hmm_indices) >= e:
            hmm_slice = hmm_indices[s:e]
            med_slice = med_indices[s:e]
            hmm_counter = Counter(int(x) for x in hmm_slice)
            med_counter = Counter(int(x) for x in med_slice)
            hmm_top_idx, hmm_top_cnt = hmm_counter.most_common(1)[0]
            med_top_idx, _ = med_counter.most_common(1)[0]

            # If window template similarity strongly favors a clear triad (e.g. clean chord segment),
            # ensure consistent recognition
            direct_best_idx = int(np.argmax(win_chord_sim))
            if win_chord_sim[direct_best_idx] > win_chord_sim[hmm_top_idx] + 0.08:
                hmm_top_idx = direct_best_idx

            hmm_chord = CHORD_LABELS[hmm_top_idx]
            med_chord = CHORD_LABELS[med_top_idx]
            dom_ratio = float(hmm_top_cnt) / float(len(hmm_slice))

            # Reduced chord progression inside the window
            reduced_prog: List[str] = []
            for c_idx in hmm_slice:
                lbl = CHORD_LABELS[int(c_idx)]
                if not reduced_prog or reduced_prog[-1] != lbl:
                    reduced_prog.append(lbl)
        else:
            best_idx = int(np.argmax(win_chord_sim))
            hmm_chord = CHORD_LABELS[best_idx]
            med_chord = CHORD_LABELS[best_idx]
            dom_ratio = 1.0
            reduced_prog = [hmm_chord]

        chord_pcs = chord_label_to_pcs(hmm_chord)
        chord_notes = pcs_to_note_names(chord_pcs)

        # 3. Active Pitch-Class Set extraction & Forte / ICV analysis
        thresh = calculate_frame_threshold(
            w_unit,
            method=active_pitch_threshold_method,
            param=active_pitch_threshold_param,
        )
        active_pcs = [int(p) for p in np.where(w_unit >= max(1e-6, thresh))[0]]
        if not active_pcs:
            active_pcs = [int(np.argmax(w_unit))]
        pcset_theory = analyze_pcset_theory(active_pcs)

        # 4. Neo-Riemannian P/L/R transformation & voice leading from previous window
        if prev_chord_label is not None and prev_chord_pcs is not None:
            plr_info = identify_neo_riemannian_plr(prev_chord_label, hmm_chord)
            vl_info = compute_parsimonious_voice_leading(prev_chord_pcs, chord_pcs)
            if plr_info["op"] not in ("=", "-"):
                plr_sequence.append(plr_info["op"])
        else:
            plr_info = {"op": "START", "description": "Opening window"}
            vl_info = compute_parsimonious_voice_leading(chord_pcs, chord_pcs)

        prev_chord_label = hmm_chord
        prev_chord_pcs = chord_pcs

        # 5. 2D Tonnetz weighted centroid for this window
        sim_pos = np.maximum(0.0, win_chord_sim)
        sim_sum = float(np.sum(sim_pos))
        if sim_sum > 1e-12:
            centroid_xy = (triad_pos_mat.T @ sim_pos) / sim_sum
        else:
            centroid_xy = TONNETZ_TRIAD_POSITIONS.get(hmm_chord, np.zeros(2))
        c_list = [round(float(centroid_xy[0]), 4), round(float(centroid_xy[1]), 4)]
        centroids_list.append(c_list)

        # 6. Fourier Composition Advisor recommendation
        advisor_rec = FourierCompositionAdvisor.recommend_for_window(f_win, tonality, hmm_chord)

        merged = dict(f_win)
        merged.update(tonality)
        merged.update({
            "hmm_chord": hmm_chord,
            "med_chord": med_chord,
            "chord_pcs": chord_pcs,
            "chord_notes": chord_notes,
            "chord_dominant_ratio": round(dom_ratio, 4),
            "window_chord_chain": reduced_prog,
            "plr_from_prev": plr_info["op"],
            "plr_description": plr_info["description"],
            "voice_leading": vl_info,
            "active_pcs": pcset_theory["active_pcs"],
            "active_pc_notes": pcset_theory["active_notes"],
            "pcset_theory": pcset_theory,
            "tonnetz_centroid": c_list,
            "tonnetz_x": c_list[0],
            "tonnetz_y": c_list[1],
            "advisor": advisor_rec,
        })
        enriched_windows.append(merged)

    # Compute global Tonnetz trajectory metrics
    hull_points: List[List[float]] = []
    if len(centroids_list) >= 2:
        c_arr = np.asarray(centroids_list, dtype=np.float64)
        diffs = np.diff(c_arr, axis=0)
        path_length = float(np.sum(np.linalg.norm(diffs, axis=1)))
        mean_c = np.mean(c_arr, axis=0)
        stability = float(np.std(np.linalg.norm(c_arr - mean_c, axis=1)))
        if len(c_arr) >= 3:
            try:
                hull = ConvexHull(c_arr)
                tonal_area = float(hull.volume)
                verts = list(hull.vertices)
                hull_points = [
                    [round(float(c_arr[v, 0]), 4), round(float(c_arr[v, 1]), 4)]
                    for v in verts + [verts[0]]
                ]
            except QhullError:
                tonal_area = float(np.sum(np.var(c_arr, axis=0)))
        else:
            tonal_area = float(np.sum(np.var(c_arr, axis=0)))
    else:
        path_length = 0.0
        stability = 0.0
        tonal_area = 0.0

    # Global key and mode on total chroma
    T_total = cache_entry.n_frames
    v_total = cache_entry.get_window_chroma_sum(0, T_total, "12tet")
    if shift != 0:
        v_total = rotate_pc(v_total, shift)
    global_tonality = recognize_window_key_and_mode(v_total)

    global_summary = dict(fourier_result.get("global_summary", {}))
    global_summary.update(global_tonality)
    global_summary.update({
        "tonnetz_path_length": round(path_length, 4),
        "tonnetz_centroid_stability": round(stability, 4),
        "tonnetz_tonal_area": round(tonal_area, 4),
        "plr_sequence": plr_sequence,
        "plr_counts": dict(Counter(plr_sequence)),
        "dominant_chord_distribution": dict(Counter(w["hmm_chord"] for w in enriched_windows)),
    })

    # Static Tonnetz lattice layout for frontend View 5 rendering
    lattice_nodes = [
        {
            "pc": int(pc),
            "note": PITCH_CLASS_NAMES[pc],
            "x": round(float(pos[0]), 4),
            "y": round(float(pos[1]), 4),
        }
        for pc, pos in TONNETZ_PC_POSITIONS.items()
    ]
    lattice_triads = [
        {
            "label": lbl,
            "x": round(float(pos[0]), 4),
            "y": round(float(pos[1]), 4),
        }
        for lbl, pos in TONNETZ_TRIAD_POSITIONS.items()
    ]

    return {
        "windows": enriched_windows,
        "global_summary": global_summary,
        "tonnetz_lattice": {
            "nodes": lattice_nodes,
            "triads": lattice_triads,
            "trajectory": centroids_list,
            "convex_hull": hull_points,
        },
    }
