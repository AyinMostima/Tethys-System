"""
MusicXML 3.1 Compositional Lead Sheet Exporter.

Generates standard MusicXML 3.1 (<score-partwise version="3.1">) files with:
    - Grand Staff (Treble Clef Staff 1: Recommended Scale / Active Pitch Motif;
      Bass Clef Staff 2: Voiced Chord Progression)
    - Measure-level <harmony> symbols (<root-step>, <root-alter>, <kind>)
    - Measure-level <direction><words> annotations with window time range,
      Fourier Balances (F5, F4, dH), Neo-Riemannian P/L/R, and scale name.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import xml.etree.ElementTree as ET

from tethys_harmony_studio.engine.tonality_tracker import parse_chord_to_pcs


# Pitch class (0..11) to MusicXML (step, alter)
PC_TO_STEP_ALTER: Dict[int, Tuple[str, int]] = {
    0: ("C", 0),
    1: ("C", 1),
    2: ("D", 0),
    3: ("E", -1),
    4: ("E", 0),
    5: ("F", 0),
    6: ("F", 1),
    7: ("G", 0),
    8: ("A", -1),
    9: ("A", 0),
    10: ("B", -1),
    11: ("B", 0),
}

# Key tonic pitch class + mode -> fifths (-7..+7)
MAJOR_PC_TO_FIFTHS: Dict[int, int] = {
    0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6,
    5: -1, 10: -2, 3: -3, 8: -4, 1: -5,
}


def _append_note_element(
    measure_el: ET.Element,
    pc: int,
    octave: int,
    duration: int,
    note_type: str,
    staff: int,
    voice: int,
    is_chord_tone: bool = False,
) -> None:
    """Append a valid MusicXML <note> element to `measure_el`."""
    note_el = ET.SubElement(measure_el, "note")
    if is_chord_tone:
        ET.SubElement(note_el, "chord")
    pitch_el = ET.SubElement(note_el, "pitch")
    step_str, alter_val = PC_TO_STEP_ALTER.get(int(pc) % 12, ("C", 0))
    ET.SubElement(pitch_el, "step").text = step_str
    if alter_val != 0:
        ET.SubElement(pitch_el, "alter").text = str(alter_val)
    ET.SubElement(pitch_el, "octave").text = str(int(octave))
    ET.SubElement(note_el, "duration").text = str(int(duration))
    ET.SubElement(note_el, "voice").text = str(int(voice))
    ET.SubElement(note_el, "type").text = note_type
    if alter_val == 1:
        ET.SubElement(note_el, "accidental").text = "sharp"
    elif alter_val == -1:
        ET.SubElement(note_el, "accidental").text = "flat"
    ET.SubElement(note_el, "staff").text = str(int(staff))


def export_windows_to_musicxml(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    title: str = "Tethys Soundscape Harmonic Lead Sheet",
    composer: str = "Tethys Harmony Studio (Quinn/Lewin Fourier Balance)",
) -> str:
    """
    Export analyzed time windows into a standard MusicXML 3.1 (<score-partwise>) document.

    References:
        - W3C Music Notation Community Group (2017). MusicXML 3.1 Specification.
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.

    Equations (ASCII):
        - Divisions per quarter note = 4 (16 divisions per 4/4 measure)
        - Staff 1 (Treble, Voice 1): 4 quarter notes from recommended scale / active PCs
        - Staff 2 (Bass, Voice 2): Whole-note chord triad (duration = 16)

    Parameters:
        windows (Sequence[Dict[str, Any]]): Window dictionaries from analysis or Composition Basket.
        output_path (Optional[Union[str, Path]]): Destination .musicxml path if writing to disk.
        title (str): Work title in MusicXML header.
        composer (str): Creator/composer credit in MusicXML header.

    Returns:
        str: Complete UTF-8 XML string of the MusicXML 3.1 score.
    """
    score = ET.Element("score-partwise", version="3.1")

    work_el = ET.SubElement(score, "work")
    ET.SubElement(work_el, "work-title").text = str(title)

    ident_el = ET.SubElement(score, "identification")
    creator_el = ET.SubElement(ident_el, "creator", type="composer")
    creator_el.text = str(composer)

    part_list = ET.SubElement(score, "part-list")
    score_part = ET.SubElement(part_list, "score-part", id="P1")
    ET.SubElement(score_part, "part-name").text = "Soundscape Harmonic Sketch"

    part_el = ET.SubElement(score, "part", id="P1")
    divisions = 4  # 4 divisions per quarter note -> 16 per 4/4 measure
    prev_fifths: Optional[int] = None
    prev_mode_str: Optional[str] = None
    prev_bass_midis: Optional[List[int]] = None

    for idx, w in enumerate(windows):
        measure_num = idx + 1
        m_el = ET.SubElement(part_el, "measure", number=str(measure_num))

        key_tonic_pc = int(w.get("key_tonic_pc", 0) or 0)
        key_mode = str(w.get("key_mode", "major")).lower()
        mode_str = "minor" if key_mode.startswith("min") else "major"
        rel_maj_pc = (key_tonic_pc + 3) % 12 if mode_str == "minor" else key_tonic_pc
        fifths = MAJOR_PC_TO_FIFTHS.get(rel_maj_pc, 0)

        if idx == 0:
            attr_el = ET.SubElement(m_el, "attributes")
            ET.SubElement(attr_el, "divisions").text = str(divisions)
            key_el = ET.SubElement(attr_el, "key")
            ET.SubElement(key_el, "fifths").text = str(fifths)
            ET.SubElement(key_el, "mode").text = mode_str

            time_el = ET.SubElement(attr_el, "time")
            ET.SubElement(time_el, "beats").text = "4"
            ET.SubElement(time_el, "beat-type").text = "4"

            ET.SubElement(attr_el, "staves").text = "2"

            clef1 = ET.SubElement(attr_el, "clef", number="1")
            ET.SubElement(clef1, "sign").text = "G"
            ET.SubElement(clef1, "line").text = "2"

            clef2 = ET.SubElement(attr_el, "clef", number="2")
            ET.SubElement(clef2, "sign").text = "F"
            ET.SubElement(clef2, "line").text = "4"
        elif fifths != prev_fifths or mode_str != prev_mode_str:
            attr_el = ET.SubElement(m_el, "attributes")
            key_el = ET.SubElement(attr_el, "key")
            ET.SubElement(key_el, "fifths").text = str(fifths)
            ET.SubElement(key_el, "mode").text = mode_str

        prev_fifths = fifths
        prev_mode_str = mode_str

        # 1. Direction annotation (<direction><direction-type><words>)
        s_sec = float(w.get("sequence_start_sec", w.get("start_sec", idx * 2.0)))
        e_sec = float(w.get("sequence_end_sec", w.get("end_sec", s_sec + 2.0)))
        f_norm = w.get("forces_norm", {})
        f5 = float(f_norm.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f4 = float(f_norm.get(4, w.get("F12_4_norm", 0.0)) or 0.0)
        h_delta = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5 - f4))
        plr_str = str(w.get("plr_from_prev") or "-")
        adv = w.get("advisor", {})
        scale_name = str(adv.get("recommended_scale_name", w.get("church_mode", "C Ionian")))

        dir_el = ET.SubElement(m_el, "direction", placement="above")
        dir_type = ET.SubElement(dir_el, "direction-type")
        words_el = ET.SubElement(dir_type, "words")
        words_el.text = (
            f"W{int(w.get('window_id', idx)):02d} ({s_sec:.1f}-{e_sec:.1f}s) | "
            f"F5:{f5:.2f} F4:{f4:.2f} dH:{h_delta:+.2f} | PLR:{plr_str} | {scale_name}"
        )

        # 2. Harmony element (<harmony>)
        chord_label = str(w.get("hmm_chord") or w.get("med_chord") or w.get("median_chord") or "C")
        root_pc, quality, chord_pcs = parse_chord_to_pcs(chord_label)
        if root_pc is None:
            root_pc = key_tonic_pc
            quality = mode_str
            chord_pcs = [root_pc, (root_pc + (3 if quality == "minor" else 4)) % 12, (root_pc + 7) % 12]

        harm_el = ET.SubElement(m_el, "harmony")
        root_el = ET.SubElement(harm_el, "root")
        r_step, r_alter = PC_TO_STEP_ALTER.get(root_pc % 12, ("C", 0))
        ET.SubElement(root_el, "root-step").text = r_step
        if r_alter != 0:
            ET.SubElement(root_el, "root-alter").text = str(r_alter)
        ET.SubElement(harm_el, "kind").text = "minor" if quality == "minor" else "major"

        # 3. Staff 1 (Treble): 4 quarter notes from recommended scale / active PCs
        pcset_dict = w.get("pcset_theory") or {}
        scale_pcs = list(
            adv.get("recommended_pcs")
            or pcset_dict.get("active_pcs")
            or w.get("active_pcs")
            or chord_pcs
        )
        if not scale_pcs:
            scale_pcs = list(chord_pcs)
        while len(scale_pcs) < 4:
            scale_pcs.append(scale_pcs[len(scale_pcs) % len(chord_pcs)])

        for q_idx in range(4):
            spc = int(scale_pcs[q_idx]) % 12
            oct_num = 4 if spc >= 2 else 5
            _append_note_element(
                m_el,
                pc=spc,
                octave=oct_num,
                duration=divisions,
                note_type="quarter",
                staff=1,
                voice=1,
                is_chord_tone=False,
            )

        # 4. Backup 1 full measure (16 divisions) to write Staff 2 (Bass chord with parsimonious voice leading)
        backup_el = ET.SubElement(m_el, "backup")
        ET.SubElement(backup_el, "duration").text = str(4 * divisions)

        bass_midis: List[int] = []
        for c_idx, c_pc in enumerate(chord_pcs):
            pc_mod = int(c_pc) % 12
            if prev_bass_midis and c_idx < len(prev_bass_midis):
                ref_m = prev_bass_midis[c_idx]
                cands = [m for m in range(43, 65) if (m % 12) == pc_mod]
                chosen_m = min(cands, key=lambda m: abs(m - ref_m)) if cands else (48 + pc_mod)
            else:
                oct_bass = 3 if c_idx == 0 else (3 if pc_mod >= (chord_pcs[0] % 12) else 4)
                chosen_m = 12 * (oct_bass + 1) + pc_mod
            bass_midis.append(chosen_m)
        bass_midis = sorted(set(bass_midis))
        prev_bass_midis = bass_midis

        for c_idx, m_num in enumerate(bass_midis):
            oct_val = (m_num // 12) - 1
            _append_note_element(
                m_el,
                pc=m_num % 12,
                octave=oct_val,
                duration=4 * divisions,
                note_type="whole",
                staff=2,
                voice=2,
                is_chord_tone=(c_idx > 0),
            )

    xml_body = ET.tostring(score, encoding="unicode")
    full_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" '
        '"http://www.musicxml.org/dtds/partwise.dtd">\n'
        + xml_body
    )

    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(full_xml, encoding="utf-8")

    return full_xml


def export_composition_to_musicxml(
    composition: Dict[str, Any],
    output_path: Optional[Union[str, Path]] = None,
    title: str = "Tethys Fourier-Constrained Lead Melody & Accompaniment",
    composer: str = "Tethys Harmony Studio (Quinn/Amiot Fourier Composer)",
) -> str:
    """
    Export a generated Fourier-constrained composition into a MusicXML 3.1 Grand Staff
    Lead Sheet where Staff 1 (Treble) contains the actual generated Lead Melody pitches
    and Staff 2 (Bass) contains the voiced chord accompaniment + harmony symbols.
    """
    score = ET.Element("score-partwise", version="3.1")
    work_el = ET.SubElement(score, "work")
    ET.SubElement(work_el, "work-title").text = str(title)
    ident_el = ET.SubElement(score, "identification")
    ET.SubElement(ident_el, "creator", type="composer").text = str(composer)

    part_list = ET.SubElement(score, "part-list")
    sp = ET.SubElement(part_list, "score-part", id="P1")
    ET.SubElement(sp, "part-name").text = "Lead Melody & Harmonic Bed"

    part_el = ET.SubElement(score, "part", id="P1")
    divisions = 4  # 16 divisions per 4/4 measure

    mel_by_win: Dict[int, List[Dict[str, Any]]] = {}
    for n in composition.get("lead_melody", []):
        wi = int(n.get("window_index", 0))
        mel_by_win.setdefault(wi, []).append(n)

    chords_by_win: Dict[int, Dict[str, Any]] = {
        int(c.get("window_index", i)): c
        for i, c in enumerate(composition.get("chord_events", []))
    }

    for idx, wb in enumerate(composition.get("window_blueprint", [])):
        m_el = ET.SubElement(part_el, "measure", number=str(idx + 1))
        key_tonic_pc = int(wb.get("key_tonic_pc", 0) or 0)
        mode_str = "minor" if str(wb.get("key_mode", "major")).lower().startswith("min") else "major"
        rel_maj = (key_tonic_pc + 3) % 12 if mode_str == "minor" else key_tonic_pc
        fifths = MAJOR_PC_TO_FIFTHS.get(rel_maj, 0)

        if idx == 0:
            attr_el = ET.SubElement(m_el, "attributes")
            ET.SubElement(attr_el, "divisions").text = str(divisions)
            key_el = ET.SubElement(attr_el, "key")
            ET.SubElement(key_el, "fifths").text = str(fifths)
            ET.SubElement(key_el, "mode").text = mode_str
            time_el = ET.SubElement(attr_el, "time")
            ET.SubElement(time_el, "beats").text = "4"
            ET.SubElement(time_el, "beat-type").text = "4"
            ET.SubElement(attr_el, "staves").text = "2"
            c1 = ET.SubElement(attr_el, "clef", number="1")
            ET.SubElement(c1, "sign").text = "G"
            ET.SubElement(c1, "line").text = "2"
            c2 = ET.SubElement(attr_el, "clef", number="2")
            ET.SubElement(c2, "sign").text = "F"
            ET.SubElement(c2, "line").text = "4"

        tf = wb.get("target_forces_norm", {})
        f5 = float(tf.get(5, tf.get("5", 0.0)))
        f4 = float(tf.get(4, tf.get("4", 0.0)))
        dir_el = ET.SubElement(m_el, "direction", placement="above")
        dt = ET.SubElement(dir_el, "direction-type")
        ET.SubElement(dt, "words").text = (
            f"W{int(wb['window_id']):02d} {wb['phrase']} | F5:{f5:.2f} F4:{f4:.2f} | {wb.get('recommended_scale', '')}"
        )

        chord_label = str(wb.get("chord", "C"))
        root_pc, quality, chord_pcs = parse_chord_to_pcs(chord_label)
        if root_pc is None:
            root_pc, quality, chord_pcs = key_tonic_pc, mode_str, [0, 4, 7]
        harm_el = ET.SubElement(m_el, "harmony")
        root_el = ET.SubElement(harm_el, "root")
        rs, ra = PC_TO_STEP_ALTER.get(root_pc % 12, ("C", 0))
        ET.SubElement(root_el, "root-step").text = rs
        if ra != 0:
            ET.SubElement(root_el, "root-alter").text = str(ra)
        ET.SubElement(harm_el, "kind").text = "minor" if quality == "minor" else "major"

        # Staff 1: Generated Lead Melody notes quantized cleanly across 16 measure divisions
        win_notes = mel_by_win.get(idx, [])[:8]
        if not win_notes:
            win_notes = [{"midi": 60 + chord_pcs[0]}]
        n_m = len(win_notes)
        base_div = max(1, 16 // n_m)
        rem_div = 16 - base_div * n_m
        type_map = {1: "16th", 2: "eighth", 4: "quarter", 8: "half", 16: "whole"}
        for n_i, n_ev in enumerate(win_notes):
            dur_d = base_div + (rem_div if n_i == n_m - 1 else 0)
            note_t = type_map.get(dur_d, "quarter" if dur_d >= 3 else "eighth")
            m_val = int(n_ev["midi"])
            _append_note_element(
                m_el,
                pc=m_val % 12,
                octave=(m_val // 12) - 1,
                duration=dur_d,
                note_type=note_t,
                staff=1,
                voice=1,
                is_chord_tone=False,
            )

        backup_el = ET.SubElement(m_el, "backup")
        ET.SubElement(backup_el, "duration").text = "16"

        ch_ev = chords_by_win.get(idx)
        bass_midis = list(ch_ev["midi_notes"]) if (ch_ev and ch_ev.get("midi_notes")) else [48 + p for p in chord_pcs]
        for c_i, m_val in enumerate(bass_midis[:4]):
            _append_note_element(
                m_el,
                pc=int(m_val) % 12,
                octave=(int(m_val) // 12) - 1,
                duration=16,
                note_type="whole",
                staff=2,
                voice=2,
                is_chord_tone=(c_i > 0),
            )

    xml_body = ET.tostring(score, encoding="unicode")
    full_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" '
        '"http://www.musicxml.org/dtds/partwise.dtd">\n'
        + xml_body
    )
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(full_xml, encoding="utf-8")
    return full_xml
