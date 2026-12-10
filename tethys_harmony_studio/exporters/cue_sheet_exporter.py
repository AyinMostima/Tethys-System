"""
Composer Tonality & Fourier Balance Cue Sheet Exporter (.xlsx, .csv, .json, .md).

Generates a 4-Sheet Excel Workbook via pandas + openpyxl:
    - Sheet 1: Window_Timeline_CueSheet
    - Sheet 2: Global_And_MultiAudio_Summary
    - Sheet 3: Multi_Tuning_Comparison
    - Sheet 4: Composition_Progression_Guide
And also exports CSV, JSON, and Markdown formats.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd


def build_cue_sheet_dataframes(
    windows: Sequence[Dict[str, Any]],
    global_summary: Optional[Dict[str, Any]] = None,
    multi_audio_summaries: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, pd.DataFrame]:
    """
    Construct the 4 structured DataFrames for the Composer Cue Sheet Workbook.

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
        - Cohn, R. (1998). Introduction to Neo-Riemannian theory. Journal of Music Theory.
        - Forte, A. (1973). The Structure of Atonal Music. Yale University Press.

    Equations (ASCII):
        CC1  = round(F5_norm * 127)
        CC11 = round(clip((H_delta_norm + 1) / 2, 0, 1) * 127)
        CC74 = round(F4_norm * 127)
        CC71 = round(F6_norm * 127)

    Parameters:
        windows (Sequence[Dict[str, Any]]): Analyzed window dictionaries.
        global_summary (Optional[Dict[str, Any]]): Global Fourier + Tonality summary dict.
        multi_audio_summaries (Optional[Sequence[Dict[str, Any]]]): Optional list of per-audio summaries.

    Returns:
        Dict[str, pd.DataFrame]: Mapping of sheet name to DataFrame for all 4 sheets.
    """
    rows_s1: List[Dict[str, Any]] = []
    rows_s3: List[Dict[str, Any]] = []
    rows_s4: List[Dict[str, Any]] = []

    for idx, w in enumerate(windows):
        wid = int(w.get("window_id", idx))
        s_sec = float(w.get("sequence_start_sec", w.get("start_sec", 0.0)))
        e_sec = float(w.get("sequence_end_sec", w.get("end_sec", 0.0)))
        dur_sec = float(w.get("duration_sec", max(0.0, e_sec - s_sec)))

        f_raw = w.get("forces_raw", {})
        f_norm = w.get("forces_norm", {})
        phases = w.get("theta_deg") or w.get("phases_deg") or {}
        sem = w.get("semantics", {})
        adv = w.get("advisor", {})
        vl = w.get("voice_leading") or w.get("voice_leading_from_prev") or {}
        pcset = w.get("pcset_theory", {})

        f1_n = float(f_norm.get(1, w.get("F12_1_norm", 0.0)) or 0.0)
        f2_n = float(f_norm.get(2, w.get("F12_2_norm", 0.0)) or 0.0)
        f3_n = float(f_norm.get(3, w.get("F12_3_norm", 0.0)) or 0.0)
        f4_n = float(f_norm.get(4, w.get("F12_4_norm", 0.0)) or 0.0)
        f5_n = float(f_norm.get(5, w.get("F12_5_norm", 0.0)) or 0.0)
        f6_n = float(f_norm.get(6, w.get("F12_6_norm", 0.0)) or 0.0)
        h_delta_n = float(w.get("H_delta_norm") if w.get("H_delta_norm") is not None else (f5_n - f4_n))

        thp_val = w.get("THP_score") if "THP_score" in w else w.get("THP")
        tmi_val = w.get("TMI_score") if "TMI_score" in w else w.get("TMI", 0.0)
        ent_val = w.get("fourier_balance_entropy") if "fourier_balance_entropy" in w else w.get("balance_entropy", 0.0)
        q_gate_val = str(w.get("reliability_flag") or w.get("quality_gate") or "RELIABLE")
        med_chord_val = str(w.get("med_chord") or w.get("median_chord") or w.get("hmm_chord") or "C")
        active_notes_list = pcset.get("active_notes") or w.get("active_pc_notes") or []
        forte_desc = str(pcset.get("forte_description") or pcset.get("forte_name") or "")
        audio_name_val = str(w.get("source_file_name") or w.get("source_audio_name") or "Current_Audio")
        h_f5_val = w.get("H_F5_norm") if w.get("H_F5_norm") is not None else (w.get("H_F5") or f5_n)
        h_f4_val = w.get("H_F4_norm") if w.get("H_F4_norm") is not None else (w.get("H_F4") or f4_n)

        row1 = {
            "Window_ID": wid,
            "Audio_Name": audio_name_val,
            "Start_Sec": round(s_sec, 3),
            "End_Sec": round(e_sec, 3),
            "Duration_Sec": round(dur_sec, 3),
            "Quality_Gate": q_gate_val,
            "THP": round(float(thp_val), 4) if thp_val is not None else None,
            "TMI": round(float(tmi_val or 0.0), 4),
            "Key_Name": str(w.get("key_name", "C Major")),
            "Key_Confidence": round(float(w.get("key_confidence", 0.0) or 0.0), 4),
            "Church_Mode": str(w.get("church_mode", "C Ionian")),
            "Pentatonic_Mode": str(w.get("pentatonic_mode", "C Gong")),
            "HMM_Chord": str(w.get("hmm_chord", "C")),
            "Median_Chord": med_chord_val,
            "PLR_Transform": str(w.get("plr_from_prev") or "-"),
            "F12_1_raw": round(float(f_raw.get(1, w.get("F12_1_raw", 0.0)) or 0.0), 4),
            "F12_2_raw": round(float(f_raw.get(2, w.get("F12_2_raw", 0.0)) or 0.0), 4),
            "F12_3_raw": round(float(f_raw.get(3, w.get("F12_3_raw", 0.0)) or 0.0), 4),
            "F12_4_raw": round(float(f_raw.get(4, w.get("F12_4_raw", 0.0)) or 0.0), 4),
            "F12_5_raw": round(float(f_raw.get(5, w.get("F12_5_raw", 0.0)) or 0.0), 4),
            "F12_6_raw": round(float(f_raw.get(6, w.get("F12_6_raw", 0.0)) or 0.0), 4),
            "F12_1_norm": round(f1_n, 4),
            "F12_2_norm": round(f2_n, 4),
            "F12_3_norm": round(f3_n, 4),
            "F12_4_norm": round(f4_n, 4),
            "F12_5_norm": round(f5_n, 4),
            "F12_6_norm": round(f6_n, 4),
            "H_F5": round(float(h_f5_val), 4),
            "H_F4": round(float(h_f4_val), 4),
            "H_delta_norm": round(h_delta_n, 4),
            "Balance_Entropy": round(float(ent_val or 0.0), 4),
            "Theta_1_deg": round(float(phases.get(1, phases.get("1", w.get("theta_1_deg", 0.0))) or 0.0), 2),
            "Theta_2_deg": round(float(phases.get(2, phases.get("2", w.get("theta_2_deg", 0.0))) or 0.0), 2),
            "Theta_3_deg": round(float(phases.get(3, phases.get("3", w.get("theta_3_deg", 0.0))) or 0.0), 2),
            "Theta_4_deg": round(float(phases.get(4, phases.get("4", w.get("theta_4_deg", 0.0))) or 0.0), 2),
            "Theta_5_deg": round(float(phases.get(5, phases.get("5", w.get("theta_5_deg", 0.0))) or 0.0), 2),
            "Theta_6_deg": round(float(phases.get(6, phases.get("6", w.get("theta_6_deg", 0.0))) or 0.0), 2),
            "F5_Tonal_Axis": str(sem.get("f5_tonal_axis_note", "C")),
            "F4_Octatonic_Mode": str(sem.get("f4_octatonic_mode", "OCT_0_1")),
            "F6_WholeTone_Polarity": str(sem.get("f6_wholetone_polarity", "WT_0")),
            "Recommended_Scale_Family": str(adv.get("recommended_family", "")),
            "Recommended_Scale_Name": str(adv.get("recommended_scale_name", "")),
            "Recommended_Scale_Notes": ", ".join(adv.get("recommended_notes", [])),
            "Suggested_Extensions": ", ".join(adv.get("Suggested_Extensions", [])),
            "Active_Pitch_Classes": ", ".join(active_notes_list),
            "Forte_Number": str(pcset.get("forte_number", "")),
            "Forte_Name": forte_desc,
            "ICV": str(pcset.get("icv", [])),
            "Common_Tones_From_Prev": ", ".join(vl.get("common_tones_notes", [])),
            "Voice_Leading_L1_Semitones": int(vl.get("l1_semitone_distance", 0) or 0),
            "Orchestration_Advice": str(adv.get("orchestration_advice", "")),
        }
        rows_s1.append(row1)

        # Sheet 3: Multi-Tuning Comparison
        mt = w.get("multi_tuning") or {}
        if mt:
            for t_key, t_info in mt.items():
                rows_s3.append({
                    "Window_ID": wid,
                    "Start_Sec": round(s_sec, 3),
                    "End_Sec": round(e_sec, 3),
                    "Tuning_System": str(t_key),
                    "F12_5_norm": round(float(t_info.get("F12_5_norm", 0.0) or 0.0), 4),
                    "F12_4_norm": round(float(t_info.get("F12_4_norm", 0.0) or 0.0), 4),
                    "F12_6_norm": round(float(t_info.get("F12_6_norm", 0.0) or 0.0), 4),
                    "H_delta_norm": round(float(t_info.get("H_delta_norm", 0.0) or 0.0), 4),
                    "Dominant_Balance_b": int(t_info.get("dominant_balance_b", 5) or 5),
                })
        else:
            rows_s3.append({
                "Window_ID": wid,
                "Start_Sec": round(s_sec, 3),
                "End_Sec": round(e_sec, 3),
                "Tuning_System": "12tet",
                "F12_5_norm": round(f5_n, 4),
                "F12_4_norm": round(f4_n, 4),
                "F12_6_norm": round(f6_n, 4),
                "H_delta_norm": round(h_delta_n, 4),
                "Dominant_Balance_b": int(sem.get("dominant_balance_b", 5) or 5),
            })

        # Sheet 4: Composition Progression & Synth CC Mapping Guide
        rows_s4.append({
            "Step": idx + 1,
            "Window_ID": wid,
            "Time_Range_Sec": f"{s_sec:.2f}s - {e_sec:.2f}s",
            "Key_And_Mode": f"{w.get('key_name', 'C Major')} / {w.get('church_mode', 'C Ionian')}",
            "Chord": str(w.get("hmm_chord", "C")),
            "PLR_From_Prev": str(w.get("plr_from_prev") or "-"),
            "Common_Tones": ", ".join(vl.get("common_tones_notes", [])),
            "Voice_Moves": "; ".join(
                f"{m['from_note']} to {m['to_note']} ({m['semitones']:+d})"
                for m in vl.get("voice_moves", [])
                if m.get("semitones", 0) != 0
            ) or "Hold",
            "Recommended_Scale": str(adv.get("recommended_scale_name", "")),
            "Scale_Notes": ", ".join(adv.get("recommended_notes", [])),
            "CC1_ModWheel_F5": int(np.clip(round(f5_n * 127.0), 0, 127)),
            "CC11_Expression_dH": int(np.clip(round(np.clip((h_delta_n + 1.0) * 0.5, 0.0, 1.0) * 127.0), 0, 127)),
            "CC74_Cutoff_F4": int(np.clip(round(f4_n * 127.0), 0, 127)),
            "CC71_Resonance_F6": int(np.clip(round(f6_n * 127.0), 0, 127)),
            "Orchestration_Cue": str(adv.get("orchestration_advice", "")),
        })

    # Sheet 2: Global & Multi-Audio Summary
    rows_s2: List[Dict[str, Any]] = []
    if multi_audio_summaries:
        for s_item in multi_audio_summaries:
            rows_s2.append(dict(s_item))
    elif global_summary:
        flat_summary = {"Audio_Scope": "Primary_Audio"}
        for k, v in global_summary.items():
            if isinstance(v, (dict, list)):
                flat_summary[k] = json.dumps(v)
            else:
                flat_summary[k] = v
        rows_s2.append(flat_summary)
    else:
        f5_vals = [r["F12_5_norm"] for r in rows_s1] or [0.0]
        f4_vals = [r["F12_4_norm"] for r in rows_s1] or [0.0]
        hd_vals = [r["H_delta_norm"] for r in rows_s1] or [0.0]
        rows_s2.append({
            "Audio_Scope": "Primary_Audio",
            "Window_Count": len(rows_s1),
            "F12_5_norm_Mean": round(float(np.mean(f5_vals)), 4),
            "F12_5_norm_Median": round(float(np.median(f5_vals)), 4),
            "F12_4_norm_Mean": round(float(np.mean(f4_vals)), 4),
            "F12_4_norm_Median": round(float(np.median(f4_vals)), 4),
            "H_delta_norm_Mean": round(float(np.mean(hd_vals)), 4),
            "Dominant_Key": rows_s1[0]["Key_Name"] if rows_s1 else "C Major",
        })

    return {
        "Window_Timeline_CueSheet": pd.DataFrame(rows_s1),
        "Global_And_MultiAudio_Summary": pd.DataFrame(rows_s2),
        "Multi_Tuning_Comparison": pd.DataFrame(rows_s3),
        "Composition_Progression_Guide": pd.DataFrame(rows_s4),
    }


def export_cue_sheet_excel(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    global_summary: Optional[Dict[str, Any]] = None,
    multi_audio_summaries: Optional[Sequence[Dict[str, Any]]] = None,
) -> bytes:
    """
    Export the 4-Sheet Composer Cue Sheet to an Excel (.xlsx) workbook.

    Parameters:
        windows (Sequence[Dict[str, Any]]): Window dictionaries.
        output_path (Optional[Union[str, Path]]): Destination .xlsx path if saving to disk.
        global_summary (Optional[Dict[str, Any]]): Global summary metrics.
        multi_audio_summaries (Optional[Sequence[Dict[str, Any]]]): Multi-audio summary rows.

    Returns:
        bytes: Binary content of the .xlsx workbook.
    """
    sheets = build_cue_sheet_dataframes(
        windows=windows,
        global_summary=global_summary,
        multi_audio_summaries=multi_audio_summaries,
    )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for sheet_name, df in sheets.items():
            df.to_excel(writer, sheet_name=sheet_name, index=False)

    xlsx_bytes = buf.getvalue()
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(xlsx_bytes)
    return xlsx_bytes


def export_cue_sheet_csv(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
) -> str:
    """Export the primary Window_Timeline_CueSheet table to UTF-8 CSV."""
    sheets = build_cue_sheet_dataframes(windows=windows)
    csv_str = sheets["Window_Timeline_CueSheet"].to_csv(index=False, lineterminator="\n")
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(csv_str, encoding="utf-8")
    return csv_str


def export_cue_sheet_json(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    global_summary: Optional[Dict[str, Any]] = None,
) -> str:
    """Export all 4 cue-sheet tables and full metadata to structured UTF-8 JSON."""
    sheets = build_cue_sheet_dataframes(windows=windows, global_summary=global_summary)
    payload = {
        sheet_name: df.to_dict(orient="records")
        for sheet_name, df in sheets.items()
    }
    json_str = json.dumps(payload, indent=2, ensure_ascii=True)
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json_str, encoding="utf-8")
    return json_str


def export_cue_sheet_markdown(
    windows: Sequence[Dict[str, Any]],
    output_path: Optional[Union[str, Path]] = None,
    title: str = "Tethys Harmony Studio Fourier Balance Cue Sheet",
) -> str:
    """Export a clean Markdown compositional report with tables and orchestration notes."""
    sheets = build_cue_sheet_dataframes(windows=windows)
    prog_df = sheets["Composition_Progression_Guide"]

    lines = [
        f"# {title}",
        "",
        "## 1. Compositional Progression and Fourier Balance Summary",
        "",
        "| Step | Time Range | Key / Mode | Chord | PLR | Common Tones | Recommended Scale | CC1 (F5) | CC74 (F4) |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for _, row in prog_df.iterrows():
        lines.append(
            f"| {row['Step']} | {row['Time_Range_Sec']} | {row['Key_And_Mode']} | "
            f"**{row['Chord']}** | `{row['PLR_From_Prev']}` | {row['Common_Tones']} | "
            f"{row['Recommended_Scale']} ({row['Scale_Notes']}) | {row['CC1_ModWheel_F5']} | {row['CC74_Cutoff_F4']} |"
        )

    lines.extend(["", "## 2. Window Orchestration and Scale Notes", ""])
    for _, row in prog_df.iterrows():
        lines.append(
            f"- **Step {row['Step']} ({row['Time_Range_Sec']})**, `{row['Chord']}` in *{row['Key_And_Mode']}*. "
            f"{row['Orchestration_Cue']} (Voice leading `{row['Voice_Moves']}`)"
        )

    md_str = "\n".join(lines) + "\n"
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md_str, encoding="utf-8")
    return md_str
