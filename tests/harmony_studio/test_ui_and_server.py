"""
Phase 5 Unit Tests: 60FPS UI Plots Builder, FastAPI Server Lifecycle, and Static Figure Export.

Tests:
    1. test_api_lifecycle_end_to_end
    2. test_static_publication_figure_export
"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from tethys_harmony_studio.engine.audio_cache import AudioCacheManager
from tethys_harmony_studio.engine.window_slicer import slice_time_windows
from tethys_harmony_studio.engine.fourier_tracker import analyze_windows_fourier
from tethys_harmony_studio.engine.tonality_tracker import analyze_windows_tonality_and_harmony
from tethys_harmony_studio.ui.plots_builder import (
    build_six_views_payload,
    export_interactive_html_report,
    export_publication_figure,
)
from tethys_harmony_studio.ui.server import create_app


def test_api_lifecycle_end_to_end():
    """
    End-to-end verification of the FastAPI server lifecycle:
    Conda discovery -> Load sample audio -> All 5 windowing modes -> Multi-audio comparison ->
    Composition Basket add & transpose -> All export endpoints.
    """
    app = create_app()
    client = TestClient(app)

    # 1. Index HTML (Apple Mac gallery design), CSS tokens & Health check
    r_idx = client.get("/")
    assert r_idx.status_code == 200
    assert "Tethys Harmony Studio" in r_idx.text
    assert "canvasWaveformOverlay" in r_idx.text
    assert "canvasMelodyRoll" in r_idx.text
    assert "canvasBalanceCompare" in r_idx.text
    assert "generatedAudioPlayer" in r_idx.text

    r_css = client.get("/static/style.css")
    assert r_css.status_code == 200
    assert "#0066cc" in r_css.text and "#f5f5f7" in r_css.text and "#272729" in r_css.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    # 2. Conda environments & switch
    r_conda = client.get("/api/conda/envs")
    assert r_conda.status_code == 200
    conda_data = r_conda.json()
    assert len(conda_data["environments"]) >= 1
    selected_exe = conda_data["selected_conda_exe"]

    r_sw = client.post("/api/conda/switch", json={"python_exe": selected_exe})
    assert r_sw.status_code == 200
    assert r_sw.json()["status"] == "switched"

    # 3. Example audio listing & loading 2 files
    r_ex = client.get("/api/audio/examples")
    assert r_ex.status_code == 200
    examples = r_ex.json()["examples"]
    assert len(examples) >= 2

    r_load1 = client.post(
        "/api/audio/load",
        json={
            "file_path": examples[0]["relative_path"],
            "window_mode": "fixed_sliding",
            "window_sec": 3.0,
            "hop_sec": 3.0,
            "include_multi_tuning": False,
        },
    )
    assert r_load1.status_code == 200
    payload1 = r_load1.json()
    aid1 = payload1["audio_id"]
    assert payload1["n_windows"] >= 1
    assert "view1_waveform_chroma" in payload1["views"]
    assert "view4_radar_and_compass" in payload1["views"]
    # Verify View 3 active_pcs & median_chord and View 5 non-zero Tonnetz trajectory
    ribbons1 = payload1["views"]["view3_tonality_and_chords"]["ribbons"]
    assert len(ribbons1) >= 1 and len(ribbons1[0]["active_pcs"]) >= 1
    assert ribbons1[0]["median_chord"] != ""
    traj1 = payload1["views"]["view5_tonnetz_lattice"]["trajectory"]
    assert any(abs(p["x"]) > 1e-4 or abs(p["y"]) > 1e-4 for p in traj1)

    r_load2 = client.post(
        "/api/audio/load",
        json={
            "file_path": examples[1]["relative_path"],
            "window_mode": "fixed_sliding",
            "window_sec": 3.0,
            "hop_sec": 3.0,
        },
    )
    assert r_load2.status_code == 200
    aid2 = r_load2.json()["audio_id"]

    # 4. Audio stream & waveform pyramid slice
    r_stream = client.get(f"/api/audio/stream/{aid1}")
    assert r_stream.status_code == 200
    assert len(r_stream.content) > 1000

    r_wf = client.get(f"/api/audio/waveform/{aid1}?t_start=0.0&t_end=5.0&target_points=500")
    assert r_wf.status_code == 200
    assert len(r_wf.json()["times"]) > 0

    # 5. Switch through all 5 windowing modes on aid1
    for w_mode in (
        "fixed_sliding",
        "beat_aligned",
        "event_adaptive",
        "harmonic_change_adaptive",
        "custom_intervals",
    ):
        req_body = {
            "audio_id": aid1,
            "window_mode": w_mode,
            "window_sec": 3.0,
            "hop_sec": 3.0,
            "custom_intervals": [[0.0, 2.5], [2.5, 5.0]] if w_mode == "custom_intervals" else None,
        }
        r_an = client.post("/api/analyze/windows", json=req_body)
        assert r_an.status_code == 200, f"Mode {w_mode} failed: {r_an.text}"
        assert r_an.json()["n_windows"] >= 1

    # 6. Multi-tuning per-window endpoint (distinct windows must use distinct frames) & Multi-audio comparison
    r_mt0 = client.get(f"/api/analyze/multi_tuning/{aid1}/0")
    assert r_mt0.status_code == 200
    assert set(r_mt0.json()["multi_tuning"].keys()) == {"12tet", "24tet", "just", "pythagorean"}
    r_mt1 = client.get(f"/api/analyze/multi_tuning/{aid1}/1")
    assert r_mt1.status_code == 200
    assert r_mt0.json()["multi_tuning"]["12tet"]["pc_weights_norm"] != r_mt1.json()["multi_tuning"]["12tet"]["pc_weights_norm"]

    # 6b. Semitone shift via /api/analyze/windows must shift chords & keys while preserving F5_raw
    r_base = client.post(
        "/api/analyze/windows",
        json={"audio_id": aid1, "window_mode": "fixed_sliding", "window_sec": 3.0, "hop_sec": 3.0, "semitone_shift": 0},
    )
    r_shift = client.post(
        "/api/analyze/windows",
        json={"audio_id": aid1, "window_mode": "fixed_sliding", "window_sec": 3.0, "hop_sec": 3.0, "semitone_shift": 5},
    )
    assert r_base.status_code == 200 and r_shift.status_code == 200
    w_b0 = r_base.json()["analysis"]["windows"][0]
    w_s0 = r_shift.json()["analysis"]["windows"][0]
    assert abs(w_b0["F12_5_raw"] - w_s0["F12_5_raw"]) < 1e-5
    assert (w_b0["key_tonic_pc"] + 5) % 12 == w_s0["key_tonic_pc"]

    r_cmp = client.post("/api/compare/multi", json={"audio_ids": [aid1, aid2]})
    assert r_cmp.status_code == 200
    assert len(r_cmp.json()["tracks"]) == 2

    # 7. Window filtering
    r_flt = client.post(
        "/api/windows/filter",
        json={"audio_id": aid1, "min_f5_norm": 0.05, "reliable_only": False},
    )
    assert r_flt.status_code == 200
    assert r_flt.json()["matched_count"] >= 1

    # 8. Composition Basket add, transpose (+7 semitones), and inspect
    r_badd1 = client.post(
        "/api/basket/add",
        json={"audio_id": aid1, "window_id": 0, "semitone_shift": 0, "user_note": "Intro"},
    )
    assert r_badd1.status_code == 200
    item1_id = r_badd1.json()["added_item"]["basket_item_id"]
    orig_f5 = r_badd1.json()["added_item"]["F12_5_raw"]

    r_badd2 = client.post(
        "/api/basket/add",
        json={"audio_id": aid2, "window_id": 0, "semitone_shift": 0, "user_note": "Bridge"},
    )
    assert r_badd2.status_code == 200

    r_btr = client.post(
        "/api/basket/transpose",
        json={"basket_item_id": item1_id, "semitone_shift": 7},
    )
    assert r_btr.status_code == 200
    shifted_f5 = r_btr.json()["updated_item"]["F12_5_raw"]
    assert abs(orig_f5 - shifted_f5) < 1e-5

    # 9. Verify all export endpoints (both active_audio and basket)
    export_types = [
        "midi",
        "musicxml",
        "reaper_csv",
        "audition_csv",
        "cues_txt",
        "cues_json",
        "excel",
        "csv",
        "json",
        "markdown",
        "stems_zip",
        "figure_png",
        "figure_svg",
        "figure_pdf",
        "report_html",
    ]
    for exp_t in export_types:
        r_exp = client.post(
            f"/api/export/{exp_t}",
            json={
                "source": "active_audio",
                "audio_id": aid1,
                "voicing_mode": "drop_2_voice_leading",
                "bpm": 120.0,
                "theme_name": "abyssal_dark",
                "dpi": 150,
            },
        )
        assert r_exp.status_code == 200, f"Export {exp_t} failed: {r_exp.text}"
        assert len(r_exp.content) > 50, f"Export {exp_t} returned empty payload"

    # Also test exporting the cross-audio Composition Basket to MIDI, MusicXML, Excel, and Stems ZIP
    for basket_exp in ("midi", "musicxml", "excel", "stems_zip"):
        r_bexp = client.post(
            f"/api/export/{basket_exp}",
            json={"source": "basket", "audio_id": aid1, "bpm": 110.0},
        )
        assert r_bexp.status_code == 200
        assert len(r_bexp.content) > 50

    # 10. Fourier-Preserving Melody Composer, Variation Batch & Stereo WAV Synthesis APIs
    r_gen = client.post(
        "/api/compose/generate",
        json={
            "source": "active_audio",
            "audio_id": aid1,
            "variation_mode": "iso_balance_exact",
            "seed": 1,
            "contour": "arch",
            "rhythm_style": "lyrical",
            "bpm": 116.0,
            "max_windows": 4,
        },
    )
    assert r_gen.status_code == 200, f"Compose generate failed: {r_gen.text}"
    comp_data = r_gen.json()
    cid = comp_data["composition_id"]
    assert len(comp_data["lead_melody"]) >= 8
    assert comp_data["verification"]["melody_fidelity_pct"] >= 70.0

    r_batch = client.post(
        "/api/compose/variations",
        json={"source": "active_audio", "audio_id": aid1, "n_variations": 3, "base_seed": 10},
    )
    assert r_batch.status_code == 200
    assert r_batch.json()["n_variations"] == 3

    for mix_m in ("full_arrangement", "melody_solo", "backing_only", "duet_with_source"):
        r_wav = client.get(f"/api/compose/audio/{cid}?lead_timbre=concert_piano&mix_mode={mix_m}&sr=22050")
        assert r_wav.status_code == 200 and r_wav.content[:4] == b"RIFF"

    for c_fmt in ("midi", "musicxml", "wav_full", "json"):
        r_cexp = client.get(f"/api/compose/export/{cid}/{c_fmt}")
        assert r_cexp.status_code == 200 and len(r_cexp.content) > 100

    print("[OK] test_api_lifecycle_end_to_end passed")


def test_static_publication_figure_export(tmp_path):
    """Verify static publication figure export in both abyssal_dark and manuscript_light themes."""
    sample_wav = Path("examples/data/S4A16359_20220609_043000.wav")
    manager = AudioCacheManager()
    entry = manager.load_and_cache(sample_wav)
    windows = slice_time_windows(entry, mode="fixed_sliding", window_sec=3.0, hop_sec=3.0)[:4]
    f_res = analyze_windows_fourier(entry, windows)
    full_res = analyze_windows_tonality_and_harmony(entry, windows, f_res)

    views = build_six_views_payload(entry, full_res, selected_window_id=0)
    assert "view1_waveform_chroma" in views
    assert "view6_multi_audio_phase_space" in views

    for theme_name in ("abyssal_dark", "manuscript_light"):
        png_path = tmp_path / f"fig_{theme_name}.png"
        png_bytes = export_publication_figure(
            entry,
            full_res,
            output_path=png_path,
            fmt="png",
            dpi=300,
            theme_name=theme_name,
        )
        assert png_path.exists() and png_bytes.startswith(b"\x89PNG")

        svg_path = tmp_path / f"fig_{theme_name}.svg"
        svg_bytes = export_publication_figure(
            entry,
            full_res,
            output_path=svg_path,
            fmt="svg",
            dpi=150,
            theme_name=theme_name,
        )
        assert svg_path.exists() and b"<svg" in svg_bytes

        pdf_path = tmp_path / f"fig_{theme_name}.pdf"
        pdf_bytes = export_publication_figure(
            entry,
            full_res,
            output_path=pdf_path,
            fmt="pdf",
            dpi=150,
            theme_name=theme_name,
        )
        assert pdf_path.exists() and pdf_bytes.startswith(b"%PDF")

    html_path = tmp_path / "interactive_report.html"
    html_str = export_interactive_html_report(entry, full_res, output_path=html_path)
    assert html_path.exists() and "<svg" in html_str

    print("[OK] test_static_publication_figure_export passed")


def test_app_port_auto_resolution():
    """Verify resolve_available_port automatically skips occupied ports without crashing."""
    import socket
    from tethys_harmony_studio.app import resolve_available_port

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
        blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy_port = blocker.getsockname()[1]
        chosen = resolve_available_port("127.0.0.1", busy_port)
        assert chosen != busy_port and chosen > busy_port

    print("[OK] test_app_port_auto_resolution passed")
