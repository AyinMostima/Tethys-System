"""
Multi-Track Standard MIDI + Continuous Fourier Balance CC Automation Exporter.

Generates Format-1 (.mid) files via mido with 5 synchronized tracks:
    - Track 0: Conductor & Harmonic Markers (Tempo, Key Signatures, Window Markers)
    - Track 1: Chord Progression Pad (4 Voicing Modes: close_triad,
               open_fifth_cinematic, drop_2_voice_leading, fourier_weighted)
    - Track 2: Fourier Scale Guide (Ghost-note reference scale in block or arpeggio mode)
    - Track 3: Active Pitch Motif Seed (Top-K salient pitch classes rendered as motif)
    - Track 4: Fourier Balance CC Automation (CC1=F5, CC11=H_delta, CC74=F4, CC71=F6, CC73=F1)
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import mido
from mido import Message, MetaMessage, MidiFile, MidiTrack, bpm2tempo
import numpy as np

from tethys_harmony_studio.config.scales_and_modes import PITCH_CLASS_NAMES
from tethys_harmony_studio.engine.tonality_tracker import parse_chord_to_pcs


# Valid standard MIDI key_signature strings supported by mido
VALID_MIDI_KEYS = {
    "C", "G", "D", "A", "E", "B", "F#", "C#",
    "F", "Bb", "Eb", "Ab", "Db", "Gb", "Cb",
    "Am", "Em", "Bm", "F#m", "C#m", "G#m", "D#m", "A#m",
    "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm", "Abm",
}

ENHARMONIC_TO_MIDI_KEY = {
    "C#": "Db",
    "D#": "Eb",
    "G#": "Ab",
    "A#": "Bb",
    "D#m": "Ebm",
    "G#m": "Abm",
    "A#m": "Bbm",
}


def _to_midi_key_signature(tonic: str, mode: str) -> str:
    """Convert pitch-class tonic and mode ('major'/'minor') into a valid mido key_signature string."""
    raw = f"{tonic}{'m' if str(mode).lower().startswith('min') else ''}"
    mapped = ENHARMONIC_TO_MIDI_KEY.get(raw, raw)
    return mapped if mapped in VALID_MIDI_KEYS else "C"


def build_chord_voicing(
    chord_label: str,
    voicing_mode: str = "close_triad",
    prev_midi_notes: Optional[Sequence[int]] = None,
    pc_weights: Optional[Sequence[float]] = None,
    base_octave: int = 4,
) -> List[Tuple[int, int]]:
    """
    Construct MIDI note numbers and velocities for a chord under one of 4 compositional
    voicing strategies.

    References:
        - Tymoczko, D. (2011). A Geometry of Music: Harmony and Counterpoint in the
          Extended Common Practice. Oxford University Press.
        - Levine, M. (1995). The Jazz Theory Book. Sher Music (Drop-2 and open voicings).

    Equations (ASCII):
        - close_triad:
            n_i = 12 * (base_octave + 1) + ((pc_i - root_pc) mod 12) + root_pc_offset
        - open_fifth_cinematic:
            Bass = [root_C2, fifth_G2, root_C3], Upper = [third_E4, fifth_G4, ninth_D5]
        - drop_2_voice_leading:
            Select octave placement of each chord pitch class minimizing
            sum_i |n_i - prev_n_i| within MIDI range [48, 79].
        - fourier_weighted:
            vel_i = clip(round(45 + 70 * (w[pc_i] / max(w))), 40, 115)

    Parameters:
        chord_label (str): Chord symbol ('C', 'Am', etc.).
        voicing_mode (str): One of 'close_triad', 'open_fifth_cinematic',
            'drop_2_voice_leading', 'fourier_weighted'.
        prev_midi_notes (Optional[Sequence[int]]): Previous window's MIDI notes for voice-leading.
        pc_weights (Optional[Sequence[float]]): 12-D pitch-class weights for velocity shaping.
        base_octave (int): Central MIDI octave (4 -> C4 = 60).

    Returns:
        List[Tuple[int, int]]: Sorted list of (midi_note, velocity) pairs.
    """
    root_pc, _, pcs = parse_chord_to_pcs(chord_label)
    if root_pc is None or not pcs:
        # Fallback to active pitch classes or C5 fifth dyad if chord is 'N'
        if pc_weights is not None and len(pc_weights) >= 12:
            w = np.asarray(pc_weights[:12], dtype=np.float64)
            if np.max(w) > 0:
                top_idx = np.argsort(w)[::-1][:3]
                pcs = [int(i) for i in top_idx]
                root_pc = pcs[0]
            else:
                return []
        else:
            return []

    c_base = 12 * (int(base_octave) + 1)  # C4 = 60
    mode = str(voicing_mode).lower().strip()

    # Compute velocities
    w_arr = np.ones(12, dtype=np.float64)
    if pc_weights is not None and len(pc_weights) >= 12:
        w_raw = np.asarray(pc_weights[:12], dtype=np.float64)
        w_max = float(np.max(w_raw))
        if w_max > 1e-12:
            w_arr = w_raw / w_max

    def _vel_for_pc(pc: int, base_vel: int = 82) -> int:
        if mode == "fourier_weighted":
            return int(np.clip(round(45.0 + 70.0 * float(w_arr[pc % 12])), 40, 115))
        return int(np.clip(round(base_vel + 18.0 * float(w_arr[pc % 12] - 0.5)), 48, 110))

    if mode == "open_fifth_cinematic":
        # Deep bass root + fifth in octave 2/3, warm third + fifth + added 9th in octave 4
        r_low = 36 + (root_pc % 12)  # C2..B2
        fifth_pc = pcs[2] if len(pcs) >= 3 else (root_pc + 7) % 12
        third_pc = pcs[1] if len(pcs) >= 2 else (root_pc + 4) % 12
        ninth_pc = (root_pc + 2) % 12
        notes = [
            (r_low, _vel_for_pc(root_pc, 88)),
            (r_low + ((fifth_pc - root_pc) % 12), _vel_for_pc(fifth_pc, 78)),
            (r_low + 12, _vel_for_pc(root_pc, 80)),
            (60 + third_pc, _vel_for_pc(third_pc, 76)),
            (60 + fifth_pc + (12 if fifth_pc < third_pc else 0), _vel_for_pc(fifth_pc, 72)),
            (72 + ninth_pc, _vel_for_pc(ninth_pc, 64)),
        ]
        seen = {}
        for n, v in sorted(notes, key=lambda x: x[0]):
            seen[int(np.clip(n, 24, 96))] = v
        return sorted(seen.items(), key=lambda x: x[0])

    if mode == "drop_2_voice_leading" and prev_midi_notes:
        # Place bass in [43, 55] and upper voices closest to previous upper voices in [55, 79]
        bass_note = 48 + (root_pc % 12)
        if bass_note > 55:
            bass_note -= 12
        upper_prev = [n for n in prev_midi_notes if n >= 53] or [60, 64, 67]
        voiced: Dict[int, int] = {bass_note: _vel_for_pc(root_pc, 84)}
        for idx, pc in enumerate(pcs):
            ref_n = upper_prev[min(idx, len(upper_prev) - 1)]
            # Find MIDI note with n % 12 == pc closest to ref_n in [55, 79]
            candidates = [n for n in range(53, 81) if (n % 12) == (pc % 12)]
            best_n = min(candidates, key=lambda c: abs(c - ref_n))
            voiced[best_n] = _vel_for_pc(pc, 78)
        return sorted(voiced.items(), key=lambda x: x[0])

    # Default 'close_triad' or 'fourier_weighted': bass root in Octave 3 + close triad in Octave 4
    bass_note = 48 + (root_pc % 12)
    root_mid = c_base + (root_pc % 12)
    if root_mid > 67:
        root_mid -= 12
    voiced_map: Dict[int, int] = {bass_note: _vel_for_pc(root_pc, 85)}
    for pc in pcs:
        offset = (pc - root_pc) % 12
        n = root_mid + offset
        voiced_map[int(np.clip(n, 36, 96))] = _vel_for_pc(pc, 80)
    return sorted(voiced_map.items(), key=lambda x: x[0])


def _append_scheduled_events_to_track(
    track: MidiTrack,
    abs_events: List[Tuple[int, int, Any]],
) -> None:
    """
    Convert a list of absolute-tick events (tick, priority, mido_msg) into delta-time
    MIDI messages and append them to `track`.
    """
    abs_events.sort(key=lambda item: (item[0], item[1]))
    last_tick = 0
    for tick, _, msg in abs_events:
        delta = max(0, int(tick) - last_tick)
        track.append(msg.copy(time=delta))
        last_tick = max(last_tick, int(tick))


def export_windows_to_midi(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    bpm: float = 120.0,
    ticks_per_beat: int = 480,
    voicing_mode: str = "drop_2_voice_leading",
    scale_guide_mode: str = "arpeggio",
    top_k_motif: int = 4,
    cc_step_sec: float = 0.10,
) -> bytes:
    """
    Export analyzed time windows (or Composition Basket items) to a 5-track Format-1
    Standard MIDI file (.mid) with continuous Fourier Balance CC automation.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - MIDI Manufacturers Association (1996). Complete MIDI 1.0 Detailed Specification.

    Equations (ASCII):
        - Tick conversion from seconds:
            ticks(t_sec) = round(t_sec * (bpm / 60.0) * ticks_per_beat)
        - Continuous CC mapping (0..127):
            CC1  (Modulation Wheel) = clip(round(F5_norm * 127), 0, 127)
            CC11 (Expression)       = clip(round(((H_delta_norm + 1.0) / 2.0) * 127), 0, 127)
            CC74 (Filter Cutoff)    = clip(round(F4_norm * 127), 0, 127)
            CC71 (Resonance)        = clip(round(F6_norm * 127), 0, 127)
            CC73 (Attack / Cluster) = clip(round(F1_norm * 127), 0, 127)

    Parameters:
        windows (Sequence[Dict[str, Any]]): Window dictionaries from Fourier + Tonality analysis.
        output_path (Optional[Union[str, Path]]): Destination .mid file path if saving to disk.
        bpm (float): Reference tempo in beats per minute (default 120.0 BPM -> 1 beat = 0.5 s).
        ticks_per_beat (int): MIDI PPQ resolution (default 480).
        voicing_mode (str): 'close_triad', 'open_fifth_cinematic', 'drop_2_voice_leading', or 'fourier_weighted'.
        scale_guide_mode (str): 'arpeggio' or 'block'.
        top_k_motif (int): Number of top active pitch classes per window for Track 3.
        cc_step_sec (float): Time step in seconds for interpolated CC automation curves.

    Returns:
        bytes: Complete binary content of the generated Standard MIDI File.
    """
    bpm_val = max(20.0, min(300.0, float(bpm)))
    tpb = max(96, int(ticks_per_beat))
    ticks_per_sec = (bpm_val / 60.0) * float(tpb)

    def sec_to_tick(t_sec: float) -> int:
        return max(0, int(round(float(t_sec) * ticks_per_sec)))

    mid = MidiFile(type=1, ticks_per_beat=tpb)

    t0_conductor = MidiTrack()
    t1_chords = MidiTrack()
    t2_scales = MidiTrack()
    t3_motifs = MidiTrack()
    t4_cc = MidiTrack()

    mid.tracks.extend([t0_conductor, t1_chords, t2_scales, t3_motifs, t4_cc])

    ev_t0: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="00_Conductor_And_Harmonic_Markers", time=0)),
        (0, 1, MetaMessage("set_tempo", tempo=bpm2tempo(bpm_val), time=0)),
    ]
    ev_t1: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name=f"01_Chord_Progression_Pad_{voicing_mode}", time=0)),
        (0, 1, Message("program_change", channel=0, program=89, time=0)),  # Warm Pad
    ]
    ev_t2: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="02_Fourier_Scale_Guide", time=0)),
        (0, 1, Message("program_change", channel=1, program=4, time=0)),   # Electric Piano
    ]
    ev_t3: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="03_Active_Pitch_Motif_Seed", time=0)),
        (0, 1, Message("program_change", channel=2, program=11, time=0)),  # Vibraphone
    ]
    ev_t4: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="04_Fourier_Balance_CC_Automation", time=0)),
    ]

    # Normalize timeline: if windows are from CompositionBasket, lay them out sequentially
    timeline_windows: List[Tuple[float, float, Dict[str, Any]]] = []
    cursor_sec = 0.0
    for idx, w in enumerate(windows):
        dur = float(w.get("duration_sec", float(w.get("end_sec", 1.0)) - float(w.get("start_sec", 0.0))))
        dur = max(0.1, dur)
        is_basket_item = any(k in w for k in ("sequence_index", "basket_item_id", "basket_index"))
        if is_basket_item:
            if "sequence_start_sec" in w and "sequence_end_sec" in w and float(w["sequence_end_sec"]) > float(w["sequence_start_sec"]):
                s_sec = float(w["sequence_start_sec"])
                e_sec = float(w["sequence_end_sec"])
                cursor_sec = max(cursor_sec, e_sec)
            else:
                s_sec = cursor_sec
                e_sec = cursor_sec + dur
                cursor_sec = e_sec
        else:
            s_sec = float(w.get("start_sec", cursor_sec))
            e_sec = float(w.get("end_sec", s_sec + dur))
            if e_sec <= s_sec:
                e_sec = s_sec + dur
            cursor_sec = max(cursor_sec, e_sec)
        timeline_windows.append((s_sec, e_sec, w))

    last_midi_key: Optional[str] = None
    prev_chord_notes: Optional[List[int]] = None

    for idx, (s_sec, e_sec, w) in enumerate(timeline_windows):
        s_tick = sec_to_tick(s_sec)
        e_tick = max(s_tick + 12, sec_to_tick(e_sec))
        dur_ticks = e_tick - s_tick

        wid = int(w.get("window_id", idx))
        key_name = str(w.get("key_name", "C Major"))
        key_tonic = str(w.get("key_tonic", "C"))
        key_mode = str(w.get("key_mode", "major"))
        chord_label = str(w.get("hmm_chord") or w.get("med_chord") or w.get("median_chord") or "C")
        plr_str = str(w.get("plr_from_prev") or "-")

        f_norm = w.get("forces_norm", {})
        f1 = float(f_norm.get(1, w.get("F12_1_norm", 0.0)) or 0.0)
        f4 = float(f_norm.get(4, w.get("F12_4_norm", 0.0)) or 0.0)
        f5 = float(f_norm.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f6 = float(f_norm.get(6, w.get("F12_6_norm", 0.0)) or 0.0)
        h_delta = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5 - f4))

        adv = w.get("advisor", {})
        scale_name = str(adv.get("recommended_scale_name", w.get("church_mode", "C Ionian")))

        # Track 0: Key Signature change & Window Marker
        midi_key = _to_midi_key_signature(key_tonic, key_mode)
        if midi_key != last_midi_key:
            ev_t0.append((s_tick, 2, MetaMessage("key_signature", key=midi_key, time=0)))
            last_midi_key = midi_key

        marker_text = (
            f"W{wid:02d} [{key_name} | {chord_label}({plr_str}) | "
            f"F5={f5:.2f} F4={f4:.2f} dH={h_delta:+.2f} | {scale_name}]"
        )
        ev_t0.append((s_tick, 3, MetaMessage("marker", text=marker_text, time=0)))

        # Track 1: Chord Progression Pad
        pc_weights = w.get("pc_weights_l1", w.get("pc_weights_raw", [1.0] * 12))
        voiced_chord = build_chord_voicing(
            chord_label=chord_label,
            voicing_mode=voicing_mode,
            prev_midi_notes=prev_chord_notes,
            pc_weights=pc_weights,
            base_octave=4,
        )
        if voiced_chord:
            prev_chord_notes = [n for n, _ in voiced_chord]
            note_end_tick = max(s_tick + 4, e_tick - 2)
            for note_num, vel in voiced_chord:
                ev_t1.append((s_tick, 10, Message("note_on", channel=0, note=int(note_num), velocity=int(vel), time=0)))
                ev_t1.append((note_end_tick, 5, Message("note_off", channel=0, note=int(note_num), velocity=0, time=0)))

        # Track 2: Fourier Scale Guide (Octave 5: MIDI 72..83)
        scale_pcs = list(adv.get("recommended_pcs", w.get("church_mode_pcs", [0, 2, 4, 5, 7, 9, 11])))
        if scale_pcs:
            if str(scale_guide_mode).lower() == "block":
                end_t = max(s_tick + 4, e_tick - 2)
                for spc in scale_pcs:
                    n_midi = 72 + (int(spc) % 12)
                    ev_t2.append((s_tick, 10, Message("note_on", channel=1, note=n_midi, velocity=48, time=0)))
                    ev_t2.append((end_t, 5, Message("note_off", channel=1, note=n_midi, velocity=0, time=0)))
            else:
                # Ascending arpeggio across window duration
                n_steps = len(scale_pcs)
                step_ticks = max(4, dur_ticks // n_steps)
                for s_idx, spc in enumerate(scale_pcs):
                    n_start = s_tick + s_idx * step_ticks
                    n_end = min(e_tick - 1, n_start + max(2, step_ticks - 2))
                    if n_end <= n_start:
                        n_end = n_start + 2
                    n_midi = 72 + (int(spc) % 12)
                    ev_t2.append((n_start, 10, Message("note_on", channel=1, note=n_midi, velocity=56, time=0)))
                    ev_t2.append((n_end, 5, Message("note_off", channel=1, note=n_midi, velocity=0, time=0)))

        # Track 3: Active Pitch Motif Seed (Top-K active pitch classes in Octave 5/6)
        w_arr = np.asarray(pc_weights[:12], dtype=np.float64) if len(pc_weights) >= 12 else np.ones(12)
        pcset_dict = w.get("pcset_theory") or {}
        active_pcs = list(pcset_dict.get("active_pcs") or w.get("active_pcs") or [])
        if not active_pcs:
            top_indices = np.argsort(w_arr)[::-1][:max(1, int(top_k_motif))]
            active_pcs = [int(i) for i in top_indices if w_arr[i] > 0]
        else:
            active_pcs = sorted(active_pcs, key=lambda p: float(w_arr[int(p) % 12]), reverse=True)[:max(1, int(top_k_motif))]

        if active_pcs:
            m_steps = len(active_pcs)
            m_step_ticks = max(4, dur_ticks // m_steps)
            for m_idx, m_pc in enumerate(active_pcs):
                m_start = s_tick + m_idx * m_step_ticks
                m_end = min(e_tick - 1, m_start + max(2, m_step_ticks - 2))
                if m_end <= m_start:
                    m_end = m_start + 2
                m_note = 72 + (int(m_pc) % 12)
                rel_w = float(w_arr[int(m_pc) % 12]) / float(max(1e-9, np.max(w_arr)))
                m_vel = int(np.clip(round(55.0 + 50.0 * rel_w), 50, 110))
                ev_t3.append((m_start, 10, Message("note_on", channel=2, note=m_note, velocity=m_vel, time=0)))
                ev_t3.append((m_end, 5, Message("note_off", channel=2, note=m_note, velocity=0, time=0)))

        # Track 4: Continuous CC Automation (interpolated between current window and next window)
        next_w = timeline_windows[idx + 1][2] if (idx + 1) < len(timeline_windows) else w
        nf_norm = next_w.get("forces_norm", {})
        nf1 = float(nf_norm.get(1, next_w.get("F12_1_norm", f1)) or f1)
        nf4 = float(nf_norm.get(4, next_w.get("F12_4_norm", f4)) or f4)
        nf5 = float(nf_norm.get(5, next_w.get("F12_5_norm", f5)) or f5)
        nf6 = float(nf_norm.get(6, next_w.get("F12_6_norm", f6)) or f6)
        nh_delta = float(next_w.get("H_delta_norm") if next_w.get("H_delta_norm") is not None else (nf5 - nf4))

        win_dur_sec = max(0.05, e_sec - s_sec)
        n_cc_points = max(2, min(40, int(round(win_dur_sec / max(0.02, float(cc_step_sec))))))
        for c_idx in range(n_cc_points):
            alpha = float(c_idx) / float(max(1, n_cc_points))
            c_tick = s_tick + int(round(alpha * dur_ticks))
            cur_f5 = (1.0 - alpha) * f5 + alpha * nf5
            cur_f4 = (1.0 - alpha) * f4 + alpha * nf4
            cur_f6 = (1.0 - alpha) * f6 + alpha * nf6
            cur_f1 = (1.0 - alpha) * f1 + alpha * nf1
            cur_hd = (1.0 - alpha) * h_delta + alpha * nh_delta

            cc1_val = int(np.clip(round(cur_f5 * 127.0), 0, 127))
            cc11_val = int(np.clip(round(np.clip((cur_hd + 1.0) * 0.5, 0.0, 1.0) * 127.0), 0, 127))
            cc74_val = int(np.clip(round(cur_f4 * 127.0), 0, 127))
            cc71_val = int(np.clip(round(cur_f6 * 127.0), 0, 127))
            cc73_val = int(np.clip(round(cur_f1 * 127.0), 0, 127))

            ev_t4.append((c_tick, 8, Message("control_change", channel=0, control=1, value=cc1_val, time=0)))
            ev_t4.append((c_tick, 8, Message("control_change", channel=0, control=11, value=cc11_val, time=0)))
            ev_t4.append((c_tick, 8, Message("control_change", channel=0, control=74, value=cc74_val, time=0)))
            ev_t4.append((c_tick, 8, Message("control_change", channel=0, control=71, value=cc71_val, time=0)))
            ev_t4.append((c_tick, 8, Message("control_change", channel=0, control=73, value=cc73_val, time=0)))

    _append_scheduled_events_to_track(t0_conductor, ev_t0)
    _append_scheduled_events_to_track(t1_chords, ev_t1)
    _append_scheduled_events_to_track(t2_scales, ev_t2)
    _append_scheduled_events_to_track(t3_motifs, ev_t3)
    _append_scheduled_events_to_track(t4_cc, ev_t4)

    buf = io.BytesIO()
    mid.save(file=buf)
    midi_bytes = buf.getvalue()

    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(midi_bytes)

    return midi_bytes


def export_composition_to_midi(
    composition: Dict[str, Any],
    output_path: Optional[Union[str, Path]] = None,
    ticks_per_beat: int = 480,
) -> bytes:
    """
    Export a generated Fourier-constrained composition (Lead Melody + Voiced Chords +
    Bass Line + Fourier CC Automation) to a multi-track Format-1 Standard MIDI File.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - MIDI Manufacturers Association (1996). Complete MIDI 1.0 Detailed Specification.

    Equations (ASCII):
        ticks(t_sec) = round(t_sec * (bpm / 60.0) * ticks_per_beat)
        CC1 = round(F5_norm * 127),  CC74 = round(F4_norm * 127),  CC71 = round(F6_norm * 127)

    Parameters:
        composition (Dict[str, Any]): Output of `generate_fourier_constrained_melody`.
        output_path (Optional[Union[str, Path]]): Destination .mid file path if saving to disk.
        ticks_per_beat (int): MIDI PPQ resolution (default 480).

    Returns:
        bytes: Complete binary content of the 5-track Composition MIDI file.
    """
    params = composition.get("parameters", {})
    bpm_val = max(40.0, min(240.0, float(params.get("bpm", 120.0))))
    tpb = max(96, int(ticks_per_beat))
    ticks_per_sec = (bpm_val / 60.0) * float(tpb)

    def sec_to_tick(t_sec: float) -> int:
        return max(0, int(round(float(t_sec) * ticks_per_sec)))

    mid = MidiFile(type=1, ticks_per_beat=tpb)
    t0_cond = MidiTrack()
    t1_lead = MidiTrack()
    t2_chords = MidiTrack()
    t3_bass = MidiTrack()
    t4_cc = MidiTrack()
    mid.tracks.extend([t0_cond, t1_lead, t2_chords, t3_bass, t4_cc])

    ev_t0: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="00_Conductor_And_Phrase_Markers", time=0)),
        (0, 1, MetaMessage("set_tempo", tempo=bpm2tempo(bpm_val), time=0)),
    ]
    ev_t1: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="01_Generated_Lead_Melody", time=0)),
        (0, 1, Message("program_change", channel=0, program=0, time=0)),  # Acoustic Grand Piano
    ]
    ev_t2: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="02_Fourier_Harmonic_Pad", time=0)),
        (0, 1, Message("program_change", channel=1, program=89, time=0)),  # Warm Pad
    ]
    ev_t3: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="03_Bass_Foundation", time=0)),
        (0, 1, Message("program_change", channel=2, program=32, time=0)),  # Acoustic Bass
    ]
    ev_t4: List[Tuple[int, int, Any]] = [
        (0, 0, MetaMessage("track_name", name="04_Fourier_Balance_CC_Automation", time=0)),
    ]

    last_key: Optional[str] = None
    for wb in composition.get("window_blueprint", []):
        s_t = sec_to_tick(float(wb["start_sec"]))
        mk = _to_midi_key_signature(str(wb.get("key_tonic", "C")), str(wb.get("key_mode", "major")))
        if mk != last_key:
            ev_t0.append((s_t, 2, MetaMessage("key_signature", key=mk, time=0)))
            last_key = mk
        tf = wb.get("target_forces_norm", {})
        f5 = float(tf.get(5, tf.get("5", 0.0)))
        f4 = float(tf.get(4, tf.get("4", 0.0)))
        f6 = float(tf.get(6, tf.get("6", 0.0)))
        f1 = float(tf.get(1, tf.get("1", 0.0)))
        hd = float(wb.get("H_delta_target", f5 - f4))
        ev_t0.append((
            s_t,
            3,
            MetaMessage(
                "marker",
                text=f"W{int(wb['window_id']):02d} {wb['phrase']} | {wb['chord']} | F5={f5:.2f} F4={f4:.2f}",
                time=0,
            ),
        ))
        ev_t4.append((s_t, 8, Message("control_change", channel=1, control=1, value=int(np.clip(round(f5 * 127), 0, 127)), time=0)))
        ev_t4.append((s_t, 8, Message("control_change", channel=1, control=11, value=int(np.clip(round(((hd + 1.0) * 0.5) * 127), 0, 127)), time=0)))
        ev_t4.append((s_t, 8, Message("control_change", channel=1, control=74, value=int(np.clip(round(f4 * 127), 0, 127)), time=0)))
        ev_t4.append((s_t, 8, Message("control_change", channel=1, control=71, value=int(np.clip(round(f6 * 127), 0, 127)), time=0)))
        ev_t4.append((s_t, 8, Message("control_change", channel=1, control=73, value=int(np.clip(round(f1 * 127), 0, 127)), time=0)))

    for n in composition.get("lead_melody", []):
        st = sec_to_tick(float(n["start_sec"]))
        et = max(st + 6, sec_to_tick(float(n["end_sec"])) - 2)
        midi_n = int(np.clip(int(n["midi"]), 24, 108))
        vel = int(np.clip(int(n.get("velocity", 90)), 32, 127))
        ev_t1.append((st, 10, Message("note_on", channel=0, note=midi_n, velocity=vel, time=0)))
        ev_t1.append((et, 5, Message("note_off", channel=0, note=midi_n, velocity=0, time=0)))

    for ch in composition.get("chord_events", []):
        st = sec_to_tick(float(ch["start_sec"]))
        et = max(st + 8, sec_to_tick(float(ch["end_sec"])) - 3)
        for mn, mv in zip(ch.get("midi_notes", []), ch.get("velocities", [])):
            note_i = int(np.clip(int(mn), 24, 108))
            vel_i = int(np.clip(int(mv), 30, 120))
            ev_t2.append((st, 10, Message("note_on", channel=1, note=note_i, velocity=vel_i, time=0)))
            ev_t2.append((et, 5, Message("note_off", channel=1, note=note_i, velocity=0, time=0)))

    for bn in composition.get("bass_line", []):
        st = sec_to_tick(float(bn["start_sec"]))
        et = max(st + 8, sec_to_tick(float(bn["end_sec"])) - 3)
        note_i = int(np.clip(int(bn["midi"]), 24, 72))
        vel_i = int(np.clip(int(bn.get("velocity", 78)), 30, 120))
        ev_t3.append((st, 10, Message("note_on", channel=2, note=note_i, velocity=vel_i, time=0)))
        ev_t3.append((et, 5, Message("note_off", channel=2, note=note_i, velocity=0, time=0)))

    _append_scheduled_events_to_track(t0_cond, ev_t0)
    _append_scheduled_events_to_track(t1_lead, ev_t1)
    _append_scheduled_events_to_track(t2_chords, ev_t2)
    _append_scheduled_events_to_track(t3_bass, ev_t3)
    _append_scheduled_events_to_track(t4_cc, ev_t4)

    buf = io.BytesIO()
    mid.save(file=buf)
    raw = buf.getvalue()
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(raw)
    return raw
