"""
Section Composer for Tethys Harmony Studio (Composer Studio page).

Orchestration layer only: it turns a user-defined plan of sections (a time range
of an analysed recording, or a hand-built pitch-class distribution) into the
window list expected by the existing melody generator, calls that generator once
per section, and stitches the results into one composition.

No Fourier balance law is implemented here. Every balance value comes from
`analyze_single_pc_vector_fourier`, every inverse solution from
`optimize_pc_distribution_for_balance`, every note from
`generate_fourier_constrained_melody`, and the final check from
`verify_melody_fourier_balance`.

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music, 44(2), 114-158.
    - Amiot, E. (2016). Music Through Fourier Space. Springer.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from tethys_system.core.pcset_backend import normalize_pc_vector, rotate_pc

from tethys_harmony_studio.config.scales_and_modes import PITCH_CLASS_NAMES
from tethys_harmony_studio.engine.chord_markov import describe_progression, plan_chords
from tethys_harmony_studio.engine.fourier_tracker import analyze_single_pc_vector_fourier
from tethys_harmony_studio.engine.melody_generator import (
    generate_fourier_constrained_melody,
    midi_to_note_name,
    optimize_pc_distribution_for_balance,
    verify_melody_fourier_balance,
)
from tethys_harmony_studio.engine.tonality_tracker import (
    FourierCompositionAdvisor,
    analyze_pcset_theory,
    recognize_window_key_and_mode,
)


SECTION_KINDS = ("follow", "average", "manual")
MAX_TOTAL_DURATION_SEC = 600.0
MAX_TOTAL_PHRASES = 400
# A pitch class counts as "present" in the set-class readout when it carries at
# least this share of the largest weight (display threshold, not a model parameter).
ACTIVE_PC_RELATIVE_THRESHOLD = 0.25


def _forces_dict_to_vec(forces: Dict[Any, Any]) -> np.ndarray:
    """Read a {1..6: value} dictionary (int or str keys) into a 6-element array."""
    return np.array(
        [float(forces.get(b, forces.get(str(b), 0.0)) or 0.0) for b in range(1, 7)],
        dtype=np.float64,
    )


def _chord_from_key(ton_info: Dict[str, Any]) -> str:
    """Tonic triad label of a recognised key (same rule the melody generator applies)."""
    t_pc = int(ton_info.get("key_tonic_pc", 0))
    is_min = str(ton_info.get("key_mode", "major")).lower().startswith("min")
    return PITCH_CLASS_NAMES[t_pc] + ("m" if is_min else "")


def summarize_time_range(
    windows: Sequence[Dict[str, Any]],
    start_sec: float,
    end_sec: float,
) -> Dict[str, Any]:
    """
    Summarise the Fourier balance of an analysed recording inside one time range.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.

    Equations (ASCII):
        o_k      = max(0, min(e_k, t1) - max(s_k, t0))          overlap of window k [s]
        F_mean_b = sum_k o_k * F_norm_b(k) / sum_k o_k          b = 1..6
        p_pool   = sum_k o_k * p_k / sum_k o_k                  p_k = L1 pitch-class weights
        H_delta  = F_mean_5 - F_mean_4
        If no window overlaps [t0, t1], the window whose centre is nearest to
        (t0 + t1) / 2 is used with o_k = 1.

    Parameters:
        windows: analysed window dictionaries (need start_sec, end_sec, forces_norm,
            pc_weights_l1; hmm_chord is optional).
        start_sec (t0), end_sec (t1): range limits in seconds of the recording.

    Returns:
        Dict with the mean balance, the pooled pitch-class weights, the balance of
        the pooled weights, the recognised key, the most covered chord and the ids
        of the windows used.
    """
    if not windows:
        raise ValueError("No analysed windows available for this recording.")
    t0 = float(min(start_sec, end_sec))
    t1 = float(max(start_sec, end_sec))

    overlaps: List[Tuple[int, float]] = []
    for idx, win in enumerate(windows):
        s_k = float(win.get("start_sec", 0.0))
        e_k = float(win.get("end_sec", s_k))
        o_k = min(e_k, t1) - max(s_k, t0)
        if o_k > 1e-9:
            overlaps.append((idx, o_k))
    if not overlaps:
        mid = 0.5 * (t0 + t1)
        nearest = min(
            range(len(windows)),
            key=lambda i: abs(0.5 * (float(windows[i].get("start_sec", 0.0)) + float(windows[i].get("end_sec", 0.0))) - mid),
        )
        overlaps = [(nearest, 1.0)]

    total_o = float(sum(o for _, o in overlaps))
    f_acc = np.zeros(6, dtype=np.float64)
    p_acc = np.zeros(12, dtype=np.float64)
    chord_cover: Dict[str, float] = {}
    for idx, o_k in overlaps:
        win = windows[idx]
        f_acc += o_k * _forces_dict_to_vec(win.get("forces_norm", {}))
        p_k = np.asarray(win.get("pc_weights_l1", win.get("pc_weights_norm", np.ones(12))), dtype=np.float64)[:12]
        p_acc += o_k * np.maximum(0.0, p_k)
        label = str(win.get("hmm_chord", "") or "")
        if label:
            chord_cover[label] = chord_cover.get(label, 0.0) + o_k

    f_mean = f_acc / total_o
    p_pool = p_acc / total_o
    if float(np.sum(p_pool)) <= 1e-12:
        p_pool = np.ones(12, dtype=np.float64) / 12.0

    pooled = analyze_single_pc_vector_fourier(p_pool, norm="l2")
    ton = recognize_window_key_and_mode(p_pool)
    chord = max(chord_cover, key=chord_cover.get) if chord_cover else _chord_from_key(ton)

    return {
        "start_sec": round(t0, 4),
        "end_sec": round(t1, 4),
        "duration_sec": round(t1 - t0, 4),
        "n_windows": len(overlaps),
        "window_ids": [int(windows[i].get("window_id", i)) for i, _ in overlaps],
        "forces_norm": {b: round(float(f_mean[b - 1]), 6) for b in range(1, 7)},
        "H_delta_norm": round(float(f_mean[4] - f_mean[3]), 6),
        "pc_weights_l1": np.round(normalize_pc_vector(p_pool, mode="l1"), 6).tolist(),
        "pooled_forces_norm": pooled["forces_norm"],
        "key_name": ton.get("key_name", ""),
        "key_confidence": ton.get("key_confidence", 0.0),
        "church_mode": ton.get("church_mode", ""),
        "chord": chord,
    }


def probe_balance(
    pc_weights: Optional[Sequence[float]] = None,
    target_forces_norm: Optional[Sequence[float]] = None,
    *,
    rotate_semitones: int = 0,
    seed: int = 1,
) -> Dict[str, Any]:
    """
    Interactive balance probe used by the Balance Lab.

    Forward direction (only `pc_weights`): report the Fourier balance of a 12-D
    pitch-class distribution. Inverse direction (`target_forces_norm` given): ask the
    existing solver for a distribution whose balance is closest to the target,
    starting from `pc_weights` when supplied, then report how close it got.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer (Prop. 1.12:
          transposition changes phases only, never magnitudes).

    Equations (ASCII):
        inverse:  w* = argmin_{w >= 0} sum_b (F_norm_b(w) - F_target_b)^2     (existing solver)
        rotate:   w_rot[(p + s) mod 12] = w[p]                                (|F_b| unchanged)
        residual: RMSE = sqrt(mean_b (F_norm_b(w_rot) - F_target_b)^2)

    Parameters:
        pc_weights: 12 non-negative pitch-class weights (C..B); any scale.
        target_forces_norm: six target values F1..F6 on the normalised scale.
        rotate_semitones (s): transposition in semitones, 0..11.
        seed: seed of the solver's random start.

    Returns:
        Dict with the distribution, its six magnitudes and phases, H metrics, key,
        recommended scale, set class and, in the inverse direction, the residual.
    """
    target: Optional[np.ndarray] = None
    if target_forces_norm is not None:
        target = np.clip(np.asarray(target_forces_norm, dtype=np.float64).ravel()[:6], 0.0, 1.0)
        if target.shape[0] != 6:
            raise ValueError("target_forces_norm needs six values (F1..F6).")

    w_in: Optional[np.ndarray] = None
    if pc_weights is not None:
        w_in = np.maximum(0.0, np.asarray(pc_weights, dtype=np.float64).ravel()[:12])
        if w_in.shape[0] != 12:
            raise ValueError("pc_weights needs twelve values (C..B).")
        if float(np.sum(w_in)) <= 1e-12:
            w_in = None

    if target is not None:
        w = optimize_pc_distribution_for_balance(target, init_weights=w_in, seed=int(seed))
    elif w_in is not None:
        w = w_in
    else:
        raise ValueError("Give pc_weights, target_forces_norm, or both.")

    shift = int(rotate_semitones) % 12
    if shift:
        w = rotate_pc(w, shift)

    info = analyze_single_pc_vector_fourier(w, norm="l2")
    ton = recognize_window_key_and_mode(w)
    chord = _chord_from_key(ton)
    advisor = FourierCompositionAdvisor.recommend_for_window(info, ton, chord)

    w_l1 = np.asarray(info["pc_weights_l1"], dtype=np.float64)
    peak = float(np.max(w_l1)) if w_l1.size else 0.0
    active = [int(p) for p in range(12) if peak > 0 and w_l1[p] >= ACTIVE_PC_RELATIVE_THRESHOLD * peak]
    set_class = analyze_pcset_theory(active)

    achieved = _forces_dict_to_vec(info["forces_norm"])
    out: Dict[str, Any] = {
        "pc_weights_l1": info["pc_weights_l1"],
        "forces_norm": info["forces_norm"],
        "forces_raw": info["forces_raw"],
        "theta_deg": info["theta_deg"],
        "H_delta_norm": round(float(achieved[4] - achieved[3]), 6),
        "fourier_balance_entropy": info.get("fourier_balance_entropy"),
        "dominant_balance_b": info["semantics"].get("dominant_balance_b"),
        "dominant_balance_name": info["semantics"].get("dominant_balance_name"),
        "f5_tonal_axis_note": info["semantics"].get("f5_tonal_axis_note"),
        "key_name": ton.get("key_name", ""),
        "key_confidence": ton.get("key_confidence", 0.0),
        "church_mode": ton.get("church_mode", ""),
        "pentatonic_mode": ton.get("pentatonic_mode", ""),
        "chord": chord,
        "recommended_family": advisor.get("recommended_family", ""),
        "recommended_scale_name": advisor.get("recommended_scale_name", ""),
        "recommended_notes": advisor.get("recommended_notes", []),
        "active_pcs": active,
        "active_notes": [PITCH_CLASS_NAMES[p] for p in active],
        "prime_form": set_class.get("prime_form", []),
        "forte_number": set_class.get("forte_number", ""),
        "interval_class_vector": set_class.get("icv", []),
        "rotate_semitones": shift,
    }
    if target is not None:
        out["target_forces_norm"] = {b: round(float(target[b - 1]), 6) for b in range(1, 7)}
        out["target_rmse"] = round(float(np.sqrt(np.mean((achieved - target) ** 2))), 6)
    return out


def _phrase_count(duration_sec: float, phrase_sec: float) -> int:
    """Number of equal phrases that best fills a section (at least one)."""
    return max(1, int(round(float(duration_sec) / max(0.25, float(phrase_sec)))))


def build_section_windows(
    section: Dict[str, Any],
    source_windows: Optional[Sequence[Dict[str, Any]]],
    *,
    window_id_offset: int = 0,
    glide_to_forces: Optional[np.ndarray] = None,
    seed: int = 1,
) -> List[Dict[str, Any]]:
    """
    Expand one section of the plan into generator-ready phrase windows.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Amiot, E. (2016). Music Through Fourier Space. Springer.

    Equations (ASCII):
        n   = max(1, round(D / d))                 phrases in the section
        d'  = D / n                                 phrase length [s]
        phrase j occupies [j * d', (j + 1) * d'] on the section clock, j = 0..n-1
        follow : source range [t0 + j * L / n, t0 + (j + 1) * L / n] -> summarize_time_range
        average: source range [t0, t1] for every phrase               -> summarize_time_range
        manual : the supplied pitch-class distribution for every phrase
        glide  : F_target(j) = (1 - u_j) * F_own(j) + u_j * F_next,  u_j = j / n,
                 then the existing inverse solver, started from the phrase's own
                 distribution, supplies pitch-class weights for F_target(j).
        The glide is a linear blend of the six magnitudes chosen for a smooth
        hand-over between sections; it is a design choice, not a published law, and
        the achieved balance is reported by the generator's own verification.

    Parameters:
        section: plan entry with kind ('follow' | 'average' | 'manual'), duration_sec (D),
            phrase_sec (d), start_sec (t0), end_sec (t1, L = t1 - t0), pc_weights
            (manual only), rotate_semitones and transition ('hold' | 'glide').
        source_windows: analysed windows of the source recording (follow / average).
        window_id_offset: first window id of this section in the whole piece.
        glide_to_forces: first target of the next section (six values) or None.
        seed: seed handed to the inverse solver when a glide needs it.

    Returns:
        List of window dictionaries on a section clock starting at 0 s.
    """
    kind = str(section.get("kind", "manual"))
    if kind not in SECTION_KINDS:
        raise ValueError(f"Unknown section kind: {kind}")
    dur = float(section.get("duration_sec", 8.0))
    n_phr = _phrase_count(dur, float(section.get("phrase_sec", 4.0)))
    d_phr = dur / float(n_phr)

    profiles: List[Tuple[np.ndarray, np.ndarray, str]] = []  # (forces 6-D, pc L1 12-D, chord)
    if kind == "manual":
        raw = section.get("pc_weights")
        if raw is None:
            raise ValueError("A manual section needs pc_weights.")
        w = np.maximum(0.0, np.asarray(raw, dtype=np.float64).ravel()[:12])
        if w.shape[0] != 12 or float(np.sum(w)) <= 1e-12:
            raise ValueError("A manual section needs twelve pitch-class weights with a positive sum.")
        shift = int(section.get("rotate_semitones", 0)) % 12
        if shift:
            w = rotate_pc(w, shift)
        info = analyze_single_pc_vector_fourier(w, norm="l2")
        chord = _chord_from_key(recognize_window_key_and_mode(w))
        f_vec = _forces_dict_to_vec(info["forces_norm"])
        p_l1 = np.asarray(info["pc_weights_l1"], dtype=np.float64)
        profiles = [(f_vec, p_l1, chord)] * n_phr
    else:
        if not source_windows:
            raise ValueError("This section needs an analysed source recording.")
        t0 = float(section.get("start_sec", 0.0))
        t1 = float(section.get("end_sec", t0))
        if t1 - t0 < 0.05:
            raise ValueError("The source range of a section must be longer than 0.05 s.")
        if kind == "average":
            summ = summarize_time_range(source_windows, t0, t1)
            one = (
                _forces_dict_to_vec(summ["forces_norm"]),
                np.asarray(summ["pc_weights_l1"], dtype=np.float64),
                str(summ["chord"]),
            )
            profiles = [one] * n_phr
        else:
            step = (t1 - t0) / float(n_phr)
            for j in range(n_phr):
                summ = summarize_time_range(source_windows, t0 + j * step, t0 + (j + 1) * step)
                profiles.append((
                    _forces_dict_to_vec(summ["forces_norm"]),
                    np.asarray(summ["pc_weights_l1"], dtype=np.float64),
                    str(summ["chord"]),
                ))

    glide = str(section.get("transition", "hold")) == "glide" and glide_to_forces is not None
    out: List[Dict[str, Any]] = []
    for j, (f_vec, p_l1, chord) in enumerate(profiles):
        if glide and j > 0:
            u_j = float(j) / float(n_phr)
            f_vec = (1.0 - u_j) * f_vec + u_j * np.asarray(glide_to_forces, dtype=np.float64)
            w_new = optimize_pc_distribution_for_balance(f_vec, init_weights=p_l1, seed=int(seed) + j)
            p_l1 = normalize_pc_vector(w_new, mode="l1")
            chord = _chord_from_key(recognize_window_key_and_mode(p_l1))
        s_sec = j * d_phr
        e_sec = (j + 1) * d_phr
        out.append({
            "window_id": int(window_id_offset + j),
            "start_sec": round(s_sec, 4),
            "end_sec": round(e_sec, 4),
            "sequence_start_sec": round(s_sec, 4),
            "sequence_end_sec": round(e_sec, 4),
            "forces_norm": {b: round(float(f_vec[b - 1]), 6) for b in range(1, 7)},
            "pc_weights_l1": np.round(p_l1, 6).tolist(),
            "pc_weights_norm": np.round(normalize_pc_vector(p_l1, mode="l2"), 6).tolist(),
            "hmm_chord": chord,
        })
    return out


def compose_sections(
    sections: Sequence[Dict[str, Any]],
    source_windows_by_audio: Dict[str, Sequence[Dict[str, Any]]],
    *,
    bpm: float = 120.0,
    seed: int = 1,
    voicing_mode: str = "drop_2_voice_leading",
    chord_model: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Generate one multi-section composition from a section plan.

    Each section is expanded by `build_section_windows`, composed by the existing
    `generate_fourier_constrained_melody` with that section's own settings, shifted
    to its place on the piece clock, and the whole piece is then checked once by the
    existing `verify_melody_fourier_balance`.

    Equations (ASCII):
        T_i     = sum_{m < i} D_m                    start of section i on the piece clock [s]
        t_piece = T_i + t_section                    applied to every note, chord and bass event
        seed_i  = seed + i                           distinct, repeatable seed per section

    Optional chord planning (chord_model given). The piece is composed twice:
        pass 1  as without a chord model; it yields the final target pitch-class
                distribution w_t of every phrase (after transposition, inversion,
                morphing and glides) and the baseline chords;
        plan    c_1..c_T = plan_chords(w_1..w_T, table, weight, decode)   (chord_markov.py),
                one chain over the whole piece, so section boundaries follow the table too;
        pass 2  the same sections with chord c_t given to phrase t. Targets are unchanged;
                the chord sets the accompaniment, the bass and the chord tones the melody
                prefers on strong beats.

    Parameters:
        sections: plan entries (see `build_section_windows`) with the per-section
            generator settings variation_mode, contour, rhythm_style,
            transpose_semitones, invert_harmony, register_low_midi, register_high_midi,
            density_scale and morph deltas delta_f3..delta_f6.
        source_windows_by_audio: analysed windows per audio_id for follow / average sections.
        bpm: tempo of the piece in beats per minute.
        seed: base random seed.
        voicing_mode: chord voicing strategy of the accompaniment.
        chord_model: None, or a dictionary with 'table' (2 x 12 x 2 relative transition
            table), 'weight' (exponent of the table, dimensionless), 'decode'
            ('best' or 'sample') and 'info' (settings echoed into the result).

    Returns:
        Composition dictionary in the generator's own format, extended by a
        'sections' list with per-section targets, results and fidelity, and by
        'chord_plan' when a chord model was used.
    """
    plan = list(sections)
    if not plan:
        raise ValueError("The section plan is empty.")
    total = float(sum(float(s.get("duration_sec", 0.0)) for s in plan))
    if total > MAX_TOTAL_DURATION_SEC + 1e-6:
        raise ValueError(f"Total length {total:.1f} s exceeds the {MAX_TOTAL_DURATION_SEC:.0f} s limit.")
    n_total = sum(_phrase_count(float(s.get("duration_sec", 8.0)), float(s.get("phrase_sec", 4.0))) for s in plan)
    if n_total > MAX_TOTAL_PHRASES:
        raise ValueError(f"The plan needs {n_total} phrases; the limit is {MAX_TOTAL_PHRASES}. Use longer phrases.")

    def _source_of(sec: Dict[str, Any]) -> Optional[Sequence[Dict[str, Any]]]:
        if str(sec.get("kind", "manual")) == "manual":
            return None
        aid = sec.get("audio_id")
        if not aid or aid not in source_windows_by_audio:
            raise ValueError(f"Section '{sec.get('name', '')}' refers to a recording that is not loaded.")
        return source_windows_by_audio[aid]

    # First target of every section, needed for glides into the next section.
    first_targets: List[np.ndarray] = []
    for i, sec in enumerate(plan):
        head = build_section_windows({**sec, "transition": "hold"}, _source_of(sec), seed=int(seed) + i)
        first_targets.append(_forces_dict_to_vec(head[0]["forces_norm"]))

    lead: List[Dict[str, Any]] = []
    chords: List[Dict[str, Any]] = []
    bass: List[Dict[str, Any]] = []
    blueprint: List[Dict[str, Any]] = []
    all_windows: List[Dict[str, Any]] = []
    targets: List[np.ndarray] = []
    section_meta: List[Dict[str, Any]] = []
    t_cursor = 0.0
    win_cursor = 0
    note_cursor = 0

    def _section_windows(i: int, sec: Dict[str, Any], offset: int) -> List[Dict[str, Any]]:
        return build_section_windows(
            sec,
            _source_of(sec),
            window_id_offset=offset,
            glide_to_forces=first_targets[i + 1] if i + 1 < len(plan) else None,
            seed=int(seed) + i,
        )

    def _compose_section(i: int, sec: Dict[str, Any], wins: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        return generate_fourier_constrained_melody(
            wins,
            variation_mode=str(sec.get("variation_mode", "iso_balance_exact")),  # type: ignore[arg-type]
            seed=int(seed) + i,
            contour=str(sec.get("contour", "arch")),  # type: ignore[arg-type]
            rhythm_style=str(sec.get("rhythm_style", "lyrical")),  # type: ignore[arg-type]
            bpm=float(bpm),
            transpose_semitones=int(sec.get("transpose_semitones", 0)),
            invert_harmony=bool(sec.get("invert_harmony", False)),
            register_low_midi=int(sec.get("register_low_midi", 60)),
            register_high_midi=int(sec.get("register_high_midi", 81)),
            density_scale=float(sec.get("density_scale", 1.0)),
            voicing_mode=voicing_mode,
            morph_deltas={b: float(sec.get(f"delta_f{b}", 0.0)) for b in (3, 4, 5, 6)},
        )

    # Optional chord planning: pass 1 gives the phrase targets, the plan gives the chords.
    planned: Optional[Dict[str, Any]] = None
    baseline: Optional[Dict[str, Any]] = None
    if chord_model is not None:
        table = np.asarray(chord_model["table"], dtype=np.float64)
        pc_targets: List[List[float]] = []
        base_chords: List[str] = []
        base_rmse: List[float] = []
        offset = 0
        for i, sec in enumerate(plan):
            wins0 = _section_windows(i, sec, offset)
            part0 = _compose_section(i, sec, wins0)
            for wb in part0["window_blueprint"]:
                pc_targets.append(list(wb["target_pc_weights_l1"]))
                base_chords.append(str(wb["chord"]))
            base_rmse.extend([float(part0["verification"]["mean_melody_rmse"])] * len(wins0))
            offset += len(wins0)
        planned = plan_chords(
            np.asarray(pc_targets, dtype=np.float64),
            table,
            weight=float(chord_model.get("weight", 1.0)),
            decode=str(chord_model.get("decode", "best")),
            seed=int(seed),
        )
        planned.update(describe_progression(planned["chords"], table))
        mean_base = float(np.mean(base_rmse)) if base_rmse else 0.0
        baseline = {
            "chords": base_chords,
            # Same reading of the error as the per-section fidelity below.
            "melody_fidelity_pct": round(100.0 * max(0.0, min(1.0, 1.0 - mean_base)), 2),
            **describe_progression(base_chords, table),
        }

    for i, sec in enumerate(plan):
        wins = _section_windows(i, sec, win_cursor)
        if planned is not None:
            for j, w in enumerate(wins):
                w["chord_override"] = planned["chords"][win_cursor + j]
        part = _compose_section(i, sec, wins)

        name = str(sec.get("name") or f"Section {i + 1}")
        for ev_list, bucket in ((part["lead_melody"], lead), (part["chord_events"], chords), (part["bass_line"], bass)):
            for ev in ev_list:
                item = dict(ev)
                item["start_sec"] = round(float(ev["start_sec"]) + t_cursor, 4)
                item["end_sec"] = round(float(ev["end_sec"]) + t_cursor, 4)
                item["window_index"] = int(ev["window_index"]) + win_cursor
                item["section_index"] = i
                if "note_id" in item:
                    item["note_id"] = int(ev["note_id"]) + note_cursor
                bucket.append(item)
        for wb in part["window_blueprint"]:
            item = dict(wb)
            item["start_sec"] = round(float(wb["start_sec"]) + t_cursor, 4)
            item["end_sec"] = round(float(wb["end_sec"]) + t_cursor, 4)
            item["window_index"] = int(wb["window_index"]) + win_cursor
            item["section_index"] = i
            item["section_name"] = name
            if planned is not None:
                item["chord_motion_class"] = planned["motion_classes"][item["window_index"]]
                item["chord_fit"] = planned["fit"][item["window_index"]]
            blueprint.append(item)
            targets.append(_forces_dict_to_vec(wb["target_forces_norm"]))
        for w in wins:
            item = dict(w)
            item["start_sec"] = round(float(w["start_sec"]) + t_cursor, 4)
            item["end_sec"] = round(float(w["end_sec"]) + t_cursor, 4)
            item["sequence_start_sec"] = item["start_sec"]
            item["sequence_end_sec"] = item["end_sec"]
            all_windows.append(item)

        # Pitch-class shares of this section's melody (display and prompt text only).
        # Same event weight as verify_melody_fourier_balance (melody_generator.py):
        #   h[p]     = sum_{n : pc(n) = p} dur(n) * vel(n) / 100
        #   share[p] = h[p] / sum_q h[q]
        # dur(n): note duration in seconds; vel(n): MIDI velocity (0..127); share: dimensionless.
        h_mel = np.zeros(12, dtype=np.float64)
        for n in part["lead_melody"]:
            h_mel[int(n["pc"]) % 12] += float(n["duration_sec"]) * (float(n.get("velocity", 88)) / 100.0)
        mel_shares = (h_mel / float(h_mel.sum())) if float(h_mel.sum()) > 0.0 else h_mel

        sec_dur = float(part["total_duration_sec"])
        section_meta.append({
            "melody_pc_weights_l1": np.round(mel_shares, 4).tolist(),
            "index": i,
            "name": name,
            "kind": str(sec.get("kind", "manual")),
            "audio_id": sec.get("audio_id"),
            "source_start_sec": sec.get("start_sec"),
            "source_end_sec": sec.get("end_sec"),
            "start_sec": round(t_cursor, 4),
            "end_sec": round(t_cursor + sec_dur, 4),
            "duration_sec": round(sec_dur, 4),
            "first_window_index": win_cursor,
            "n_phrases": len(wins),
            "transition": str(sec.get("transition", "hold")),
            "parameters": part["parameters"],
            "chords": [wb["chord"] for wb in part["window_blueprint"]],
            "keys": [wb["key_name"] for wb in part["window_blueprint"]],
            "n_melody_notes": len(part["lead_melody"]),
            "pitch_range": part["creative_guide"]["pitch_range"],
            "recommended_lead_instrument": part["creative_guide"]["recommended_lead_instrument"],
        })
        note_cursor += len(part["lead_melody"])
        win_cursor += len(wins)
        t_cursor += sec_dur

    verification = verify_melody_fourier_balance(
        source_windows=all_windows,
        melody_notes=lead,
        chord_events=chords,
        bass_notes=bass,
        target_forces_per_window=targets,
    )

    # Per-section view of the whole-piece verification (plain means over the section's phrases).
    for meta in section_meta:
        rows = verification["per_window"][meta["first_window_index"]: meta["first_window_index"] + meta["n_phrases"]]
        if not rows:
            continue
        meta["target_forces_norm"] = {
            b: round(float(np.mean([r["target_forces_norm"][b] for r in rows])), 4) for b in range(1, 7)
        }
        meta["melody_forces_norm"] = {
            b: round(float(np.mean([r["melody_forces_norm"][b] for r in rows])), 4) for b in range(1, 7)
        }
        mean_rmse = float(np.mean([r["melody_rmse"] for r in rows]))
        meta["melody_rmse"] = round(mean_rmse, 4)
        meta["melody_fidelity_pct"] = round(100.0 * max(0.0, min(1.0, 1.0 - mean_rmse)), 2)
        meta["H_delta_target"] = round(float(np.mean([r["h_delta_target"] for r in rows])), 4)

    all_midis = [int(n["midi"]) for n in lead] or [60]
    creative_guide = {
        "variation_mode": "sectional",
        "seed": int(seed),
        "bpm": float(bpm),
        "total_duration_sec": round(t_cursor, 3),
        "n_sections": len(section_meta),
        "n_windows": len(all_windows),
        "n_melody_notes": len(lead),
        "pitch_range": f"{midi_to_note_name(min(all_midis))} - {midi_to_note_name(max(all_midis))}",
        "lowest_midi": int(min(all_midis)),
        "highest_midi": int(max(all_midis)),
        "notes_per_second": round(len(lead) / max(0.1, t_cursor), 2),
        "chord_progression": [wb["chord"] for wb in blueprint],
        "phrase_form": [wb["phrase"] for wb in blueprint],
        "section_names": [m["name"] for m in section_meta],
        "balance_summary_note": (
            f"The lead melody matches the target Fourier balance with {verification['melody_fidelity_pct']:.1f}% fidelity "
            f"(cosine {verification['melody_cosine_similarity']:.3f}, RMSE {verification['mean_melody_rmse']:.4f}). "
            f"The full arrangement reaches {verification['arrangement_fidelity_pct']:.1f}%."
        ),
    }

    chord_plan: Optional[Dict[str, Any]] = None
    if planned is not None and baseline is not None and chord_model is not None:
        chord_plan = {
            "model": dict(chord_model.get("info", {})),
            "weight": float(chord_model.get("weight", 1.0)),
            "decode": str(chord_model.get("decode", "best")),
            **planned,
            "baseline": baseline,
        }

    return {
        "chord_plan": chord_plan,
        "composition_id": f"comp_sections_s{int(seed)}",
        "parameters": {
            "variation_mode": "sectional",
            "seed": int(seed),
            "bpm": float(bpm),
            "voicing_mode": voicing_mode,
            "n_sections": len(section_meta),
        },
        "total_duration_sec": round(t_cursor, 4),
        "lead_melody": lead,
        "chord_events": chords,
        "bass_line": bass,
        "window_blueprint": blueprint,
        "verification": verification,
        "creative_guide": creative_guide,
        "sections": section_meta,
    }
