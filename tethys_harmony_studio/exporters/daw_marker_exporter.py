"""
DAW Timeline Regions & Markers Exporter (Reaper, Adobe Audition, and Plain Text/JSON).

Supports:
    1. Reaper Regions/Markers CSV (*_reaper_regions.csv):
       Columns: #,Name,Start,End,Length,Color (#RRGGBB encoded from Circle of Fifths or H_delta)
    2. Adobe Audition / Premiere Marker CSV (*_audition_markers.csv):
       Tab-separated columns: Name\tStart\tDuration\tTime Format\tType\tDescription
    3. Universal Timeline Cues TXT (*_timeline_cues.txt)
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from tethys_harmony_studio.ui.theme import get_h_delta_color, get_pitch_class_color


def _format_sec_to_mmss(sec: float) -> str:
    """Format seconds as M:SS.mmm for Adobe Audition decimal time format."""
    s_val = max(0.0, float(sec))
    mins = int(s_val // 60.0)
    rem = s_val - 60.0 * mins
    return f"{mins}:{rem:06.3f}"


def export_reaper_regions_csv(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    color_mode: str = "circle_of_fifths",
) -> str:
    """
    Export analyzed time windows to Reaper Regions/Markers CSV format with #RRGGBB colors.

    References:
        - Cockos Incorporated (2023). REAPER User Guide: Importing and Exporting Markers/Regions.

    Equations (ASCII):
        Length = max(0.001, End - Start)
        Color  = CircleOfFifthsHex(key_tonic_pc)  or  HDeltaGradientHex(H_delta_norm)

    Parameters:
        windows (Sequence[Dict[str, Any]]): Window dictionaries.
        output_path (Optional[Union[str, Path]]): Destination CSV path if saving to disk.
        color_mode (str): 'circle_of_fifths' or 'h_delta'.

    Returns:
        str: CSV content string.
    """
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["#", "Name", "Start", "End", "Length", "Color"])

    for idx, w in enumerate(windows):
        wid = int(w.get("window_id", idx))
        region_id = f"R{idx + 1}"
        s_sec = float(w.get("sequence_start_sec", w.get("start_sec", 0.0)))
        e_sec = float(w.get("sequence_end_sec", w.get("end_sec", s_sec + 1.0)))
        length_sec = max(0.001, e_sec - s_sec)

        key_name = str(w.get("key_name", "C Major"))
        church_mode = str(w.get("church_mode", "C Ionian"))
        chord_label = str(w.get("hmm_chord", "C"))
        f_norm = w.get("forces_norm", {})
        f5 = float(f_norm.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f4 = float(f_norm.get(4, w.get("F12_4_norm", 0.0)) or 0.0)
        h_delta = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5 - f4))

        name_str = (
            f"W{wid:02d} | {key_name} ({church_mode}) | "
            f"Chord: {chord_label} | F5:{f5:.2f} dH:{h_delta:+.2f}"
        )

        if str(color_mode).lower() == "h_delta":
            color_hex = get_h_delta_color(h_delta)
        else:
            tonic_pc = int(w.get("key_tonic_pc", 0) or 0)
            color_hex = get_pitch_class_color(tonic_pc)

        writer.writerow([
            region_id,
            name_str,
            f"{s_sec:.3f}",
            f"{e_sec:.3f}",
            f"{length_sec:.3f}",
            color_hex,
        ])

    content = buf.getvalue()
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(content, encoding="utf-8")
    return content


def export_audition_markers_csv(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
) -> str:
    """
    Export analyzed time windows to Adobe Audition / Premiere Tab-delimited Marker CSV.

    Parameters:
        windows (Sequence[Dict[str, Any]]): Window dictionaries.
        output_path (Optional[Union[str, Path]]): Destination CSV path if saving to disk.

    Returns:
        str: Tab-delimited CSV content string.
    """
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(["Name", "Start", "Duration", "Time Format", "Type", "Description"])

    for idx, w in enumerate(windows):
        wid = int(w.get("window_id", idx))
        s_sec = float(w.get("sequence_start_sec", w.get("start_sec", 0.0)))
        e_sec = float(w.get("sequence_end_sec", w.get("end_sec", s_sec + 1.0)))
        dur_sec = max(0.001, e_sec - s_sec)

        key_name = str(w.get("key_name", "C Major"))
        chord_label = str(w.get("hmm_chord", "C"))
        adv = w.get("advisor", {})
        scale_name = str(adv.get("recommended_scale_name", w.get("church_mode", "C Ionian")))
        advice = str(adv.get("orchestration_advice", ""))
        f_norm = w.get("forces_norm", {})
        f5 = float(f_norm.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f4 = float(f_norm.get(4, w.get("F12_4_norm", 0.0)) or 0.0)

        name_str = f"W{wid:02d}_{key_name}_{chord_label}"
        desc_str = f"Scale: {scale_name} | F5={f5:.2f}, F4={f4:.2f} | {advice}"

        writer.writerow([
            name_str,
            _format_sec_to_mmss(s_sec),
            _format_sec_to_mmss(dur_sec),
            "decimal",
            "Cue",
            desc_str,
        ])

    content = buf.getvalue()
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(content, encoding="utf-8")
    return content


def export_timeline_cues_txt(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
) -> str:
    """Export human-readable composer cue timeline text."""
    lines = [
        "# Tethys Harmony Studio Timeline Harmonic and Fourier Balance Cues",
        "# Format: [Start - End] | Key & Mode | Chord (PLR) | F5 / F4 / dH | Recommended Scale",
        "-" * 92,
    ]
    for idx, w in enumerate(windows):
        wid = int(w.get("window_id", idx))
        s_sec = float(w.get("start_sec", 0.0))
        e_sec = float(w.get("end_sec", s_sec + 1.0))
        key_name = str(w.get("key_name", "C Major"))
        church_mode = str(w.get("church_mode", "C Ionian"))
        chord_label = str(w.get("hmm_chord", "C"))
        plr_str = str(w.get("plr_from_prev") or "-")
        f_norm = w.get("forces_norm", {})
        f5 = float(f_norm.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f4 = float(f_norm.get(4, w.get("F12_4_norm", 0.0)) or 0.0)
        h_delta = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5 - f4))
        adv = w.get("advisor", {})
        scale_name = str(adv.get("recommended_scale_name", church_mode))
        lines.append(
            f"W{wid:02d} [{s_sec:06.2f}s - {e_sec:06.2f}s] | {key_name} ({church_mode}) | "
            f"{chord_label} ({plr_str}) | F5={f5:.2f} F4={f4:.2f} dH={h_delta:+.2f} | {scale_name}"
        )

    content = "\n".join(lines) + "\n"
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(content, encoding="utf-8")
    return content


def export_timeline_cues_json(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    color_mode: str = "circle_of_fifths",
) -> str:
    """Export structured JSON timeline cue markers for universal DAW/script ingestion."""
    cues: List[Dict[str, Any]] = []
    for idx, w in enumerate(windows):
        wid = int(w.get("window_id", idx))
        s_sec = float(w.get("sequence_start_sec", w.get("start_sec", 0.0)))
        e_sec = float(w.get("sequence_end_sec", w.get("end_sec", s_sec + 1.0)))
        f_norm = w.get("forces_norm", {})
        f5 = float(f_norm.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f4 = float(f_norm.get(4, w.get("F12_4_norm", 0.0)) or 0.0)
        h_delta = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5 - f4))
        color_hex = (
            get_h_delta_color(h_delta)
            if str(color_mode).lower() == "h_delta"
            else get_pitch_class_color(int(w.get("key_tonic_pc", 0) or 0))
        )
        adv = w.get("advisor", {})
        cues.append({
            "index": idx + 1,
            "window_id": wid,
            "start_sec": round(s_sec, 4),
            "end_sec": round(e_sec, 4),
            "duration_sec": round(max(0.001, e_sec - s_sec), 4),
            "timecode_start": _format_sec_to_mmss(s_sec),
            "key_name": str(w.get("key_name", "C Major")),
            "church_mode": str(w.get("church_mode", "C Ionian")),
            "chord": str(w.get("hmm_chord", "C")),
            "plr": str(w.get("plr_from_prev") or "-"),
            "F5_norm": round(f5, 4),
            "F4_norm": round(f4, 4),
            "H_delta_norm": round(h_delta, 4),
            "recommended_scale": str(adv.get("recommended_scale_name", "")),
            "color": color_hex,
        })

    json_str = json.dumps({"cues": cues}, indent=2, ensure_ascii=True)
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json_str, encoding="utf-8")
    return json_str
