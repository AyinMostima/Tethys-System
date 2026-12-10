"""
Phase 4 Unit Tests: Compositional Export Suite & DAW Integration.

Tests:
    1. test_midi_multitrack_and_cc_export
    2. test_musicxml_valid_structure
    3. test_daw_markers_reaper_and_audition
    4. test_cue_sheet_excel_json_markdown
    5. test_stem_slicer_wav_export
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

import mido
import numpy as np
import openpyxl
import pytest
import soundfile as sf

from tethys_harmony_studio.engine.audio_cache import AudioCacheManager
from tethys_harmony_studio.engine.composition_basket import CompositionBasket
from tethys_harmony_studio.engine.window_slicer import slice_time_windows
from tethys_harmony_studio.engine.fourier_tracker import analyze_windows_fourier
from tethys_harmony_studio.engine.tonality_tracker import analyze_windows_tonality_and_harmony
from tethys_harmony_studio.exporters.midi_exporter import export_windows_to_midi
from tethys_harmony_studio.exporters.musicxml_exporter import export_windows_to_musicxml
from tethys_harmony_studio.exporters.daw_marker_exporter import (
    export_audition_markers_csv,
    export_reaper_regions_csv,
    export_timeline_cues_json,
    export_timeline_cues_txt,
)
from tethys_harmony_studio.exporters.cue_sheet_exporter import (
    export_cue_sheet_csv,
    export_cue_sheet_excel,
    export_cue_sheet_json,
    export_cue_sheet_markdown,
)
from tethys_harmony_studio.exporters.stem_slicer import (
    export_basket_stems_to_zip,
    export_window_stems_to_dir,
    export_window_stems_to_zip,
)


@pytest.fixture(scope="module")
def sample_analyzed_session():
    """Load real sample audio and run full multi-tuning Fourier + Tonality window analysis."""
    sample_wav = Path("examples/data/S4A16359_20220609_043000.wav")
    manager = AudioCacheManager()
    if sample_wav.exists():
        entry = manager.load_and_cache(sample_wav)
    else:
        sr = 22050
        t = np.linspace(0.0, 8.0, sr * 8, endpoint=False)
        y = 0.4 * np.sin(2 * np.pi * 261.63 * t) + 0.3 * np.sin(2 * np.pi * 329.63 * t)
        entry = manager.load_from_waveform(y, sr, file_name="synthetic_sample.wav")

    windows = slice_time_windows(entry, mode="fixed_sliding", window_sec=2.5, hop_sec=2.5)
    windows = windows[:4]
    f_res = analyze_windows_fourier(entry, windows, include_multi_tuning=True)
    full_res = analyze_windows_tonality_and_harmony(entry, windows, f_res)
    return entry, full_res


def test_midi_multitrack_and_cc_export(sample_analyzed_session, tmp_path):
    """Verify 5-track Format-1 MIDI export across all 4 voicing modes and CC automation validity."""
    _, full_res = sample_analyzed_session
    win_list = full_res["windows"]

    for v_mode in ("close_triad", "open_fifth_cinematic", "drop_2_voice_leading", "fourier_weighted"):
        mid_path = tmp_path / f"test_{v_mode}.mid"
        raw_bytes = export_windows_to_midi(
            win_list,
            output_path=mid_path,
            bpm=120.0,
            voicing_mode=v_mode,
            scale_guide_mode="arpeggio",
        )
        assert mid_path.exists() and len(raw_bytes) > 100

        mid_obj = mido.MidiFile(file=io.BytesIO(raw_bytes))
        assert mid_obj.type == 1
        assert len(mid_obj.tracks) == 5

        # Track 0 must contain markers matching window count
        markers = [msg.text for msg in mid_obj.tracks[0] if msg.type == "marker"]
        assert len(markers) == len(win_list)
        assert markers[0].startswith("W00 [")

        # Tracks 1, 2, 3 must have balanced note_on / note_off pairs (no hanging notes)
        for t_idx in (1, 2, 3):
            active_notes = set()
            note_on_count = 0
            for msg in mid_obj.tracks[t_idx]:
                if msg.type == "note_on" and msg.velocity > 0:
                    active_notes.add((msg.channel, msg.note))
                    note_on_count += 1
                elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                    active_notes.discard((msg.channel, msg.note))
            assert note_on_count > 0, f"Track {t_idx} had no note_on events"
            assert len(active_notes) == 0, f"Track {t_idx} left hanging notes: {active_notes}"

        # Track 4 must contain CC 1, 11, 74, 71, 73 within 0..127
        cc_msgs = [msg for msg in mid_obj.tracks[4] if msg.type == "control_change"]
        assert len(cc_msgs) >= len(win_list) * 5
        seen_controls = {msg.control for msg in cc_msgs}
        assert {1, 11, 74, 71, 73}.issubset(seen_controls)
        for msg in cc_msgs:
            assert 0 <= msg.value <= 127

    # Verify CompositionBasket items from identical original timestamps export sequentially (non-overlapping)
    basket = CompositionBasket()
    basket.add_window("a1", "clip1.wav", win_list[0], semitone_shift=0)
    basket.add_window("a1", "clip1.wav", win_list[0], semitone_shift=5)
    b_mid_bytes = export_windows_to_midi(basket.get_summary()["items"], bpm=120.0)
    b_mid = mido.MidiFile(file=io.BytesIO(b_mid_bytes))
    marker_ticks = []
    acc_t = 0
    for msg in b_mid.tracks[0]:
        acc_t += msg.time
        if msg.type == "marker":
            marker_ticks.append(acc_t)
    assert len(marker_ticks) == 2 and marker_ticks[1] > marker_ticks[0]

    print("[OK] test_midi_multitrack_and_cc_export passed")


def test_musicxml_valid_structure(sample_analyzed_session, tmp_path):
    """Verify exported .musicxml parses cleanly and has matching measures, <harmony>, <direction>, and <note>."""
    _, full_res = sample_analyzed_session
    win_list = full_res["windows"]
    xml_path = tmp_path / "test_score.musicxml"

    xml_str = export_windows_to_musicxml(win_list, output_path=xml_path)
    assert xml_path.exists() and len(xml_str) > 200

    root = ET.fromstring(xml_str)
    assert root.tag == "score-partwise"
    measures = root.findall(".//part/measure")
    assert len(measures) == len(win_list)

    for m in measures:
        assert m.find("harmony") is not None
        assert m.find("direction") is not None
        notes = m.findall("note")
        assert len(notes) >= 5  # 4 treble quarter notes + bass chord notes

    print("[OK] test_musicxml_valid_structure passed")


def test_daw_markers_reaper_and_audition(sample_analyzed_session, tmp_path):
    """Verify Reaper #RRGGBB regions CSV, Adobe Audition Tab CSV, and TXT timeline cues."""
    _, full_res = sample_analyzed_session
    win_list = full_res["windows"]

    reaper_path = tmp_path / "reaper_regions.csv"
    reaper_csv = export_reaper_regions_csv(win_list, output_path=reaper_path, color_mode="circle_of_fifths")
    rows = list(csv.reader(io.StringIO(reaper_csv)))
    assert rows[0] == ["#", "Name", "Start", "End", "Length", "Color"]
    assert len(rows) == len(win_list) + 1

    hex_re = re.compile(r"^#[0-9A-Fa-f]{6}$")
    for idx, row in enumerate(rows[1:]):
        assert row[0] == f"R{idx + 1}"
        assert abs(float(row[2]) - float(win_list[idx]["start_sec"])) < 1e-2
        assert abs(float(row[3]) - float(win_list[idx]["end_sec"])) < 1e-2
        assert hex_re.match(row[5]), f"Invalid hex color: {row[5]}"

    aud_path = tmp_path / "audition_markers.csv"
    aud_csv = export_audition_markers_csv(win_list, output_path=aud_path)
    aud_rows = list(csv.reader(io.StringIO(aud_csv), delimiter="\t"))
    assert aud_rows[0] == ["Name", "Start", "Duration", "Time Format", "Type", "Description"]
    assert len(aud_rows) == len(win_list) + 1

    txt_path = tmp_path / "cues.txt"
    txt_str = export_timeline_cues_txt(win_list, output_path=txt_path)
    assert "W00" in txt_str and txt_path.exists()

    cues_json_path = tmp_path / "cues.json"
    cues_json_str = export_timeline_cues_json(win_list, output_path=cues_json_path)
    cues_parsed = json.loads(cues_json_str)
    assert len(cues_parsed["cues"]) == len(win_list) and cues_json_path.exists()

    print("[OK] test_daw_markers_reaper_and_audition passed")


def test_cue_sheet_excel_json_markdown(sample_analyzed_session, tmp_path):
    """Verify 4-sheet .xlsx workbook, .csv, .json, and .md cue sheet exports."""
    _, full_res = sample_analyzed_session
    win_list = full_res["windows"]
    summary = full_res["global_summary"]

    xlsx_path = tmp_path / "cue_sheet.xlsx"
    xlsx_bytes = export_cue_sheet_excel(win_list, output_path=xlsx_path, global_summary=summary)
    assert xlsx_path.exists() and len(xlsx_bytes) > 1000

    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    expected_sheets = [
        "Window_Timeline_CueSheet",
        "Global_And_MultiAudio_Summary",
        "Multi_Tuning_Comparison",
        "Composition_Progression_Guide",
    ]
    assert wb.sheetnames == expected_sheets
    for s_name in expected_sheets:
        ws = wb[s_name]
        assert ws.max_row >= 2 and ws.max_column >= 5

    csv_path = tmp_path / "cue_sheet.csv"
    csv_str = export_cue_sheet_csv(win_list, output_path=csv_path)
    assert "Recommended_Scale_Name" in csv_str

    json_path = tmp_path / "cue_sheet.json"
    json_str = export_cue_sheet_json(win_list, output_path=json_path, global_summary=summary)
    parsed = json.loads(json_str)
    assert set(expected_sheets).issubset(parsed.keys())
    assert len(parsed["Window_Timeline_CueSheet"]) == len(win_list)
    # Verify real populated fields (no silent empty/zero fallback mismatches)
    first_row = parsed["Window_Timeline_CueSheet"][0]
    assert first_row["Active_Pitch_Classes"] != ""
    assert first_row["Forte_Name"] != ""
    assert first_row["TMI"] > 0.0
    assert first_row["Balance_Entropy"] > 0.0
    assert first_row["Quality_Gate"] in ("RELIABLE", "UNRELIABLE", "NOISE_DOMINATED")

    md_path = tmp_path / "cue_sheet.md"
    md_str = export_cue_sheet_markdown(win_list, output_path=md_path)
    assert "## 1. Compositional Progression" in md_str

    print("[OK] test_cue_sheet_excel_json_markdown passed")


def test_stem_slicer_wav_export(sample_analyzed_session, tmp_path):
    """Verify .wav stem slicing and .zip bundling match window durations and apply cosine fades."""
    entry, full_res = sample_analyzed_session
    win_list = full_res["windows"]

    stems_dir = tmp_path / "stems"
    paths = export_window_stems_to_dir(
        entry.y,
        entry.sr,
        win_list,
        output_dir=stems_dir,
        audio_name=entry.file_name,
        fade_ms=10.0,
    )
    assert len(paths) == len(win_list)

    for idx, p in enumerate(paths):
        assert p.exists()
        assert "_Key-" in p.name and "_Chord-" in p.name and "_F5-" in p.name
        y_seg, sr_seg = sf.read(str(p))
        assert sr_seg == entry.sr
        expected_samples = int(round(win_list[idx]["duration_sec"] * entry.sr))
        assert abs(len(y_seg) - expected_samples) <= 2
        # Cosine fade-in/out ensures zero endpoints (no boundary clicks)
        assert abs(float(y_seg[0])) < 1e-4
        assert abs(float(y_seg[-1])) < 1e-4

    zip_path = tmp_path / "stems.zip"
    zip_bytes = export_window_stems_to_zip(
        entry.y,
        entry.sr,
        win_list,
        output_zip_path=zip_path,
        audio_name=entry.file_name,
    )
    assert zip_path.exists()
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = zf.namelist()
        assert len(names) == len(win_list)

    # Verify cross-audio CompositionBasket stem zipping with shift token
    basket = CompositionBasket()
    basket.add_window(entry.audio_id, entry.file_name, win_list[0], semitone_shift=3)
    b_zip = export_basket_stems_to_zip(
        {entry.audio_id: entry},
        basket.get_summary()["items"],
    )
    with zipfile.ZipFile(io.BytesIO(b_zip), "r") as zf:
        b_names = zf.namelist()
        assert len(b_names) == 1 and "_Shift+3st.wav" in b_names[0]

    print("[OK] test_stem_slicer_wav_export passed")
