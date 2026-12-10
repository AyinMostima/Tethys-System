"""
Phase 2 Unit Tests: Five-Mode Time Window Slicer & Full-Dimensional Fourier Tracker.

Tests:
    1. test_all_five_window_modes
    2. test_fourier_balance_theoretical_prototypes
    3. test_fourier_phasor_angles_and_semantics
    4. test_multi_tuning_parallel_comparison
    5. test_sliding_window_reaggregation_latency
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest

from tethys_system.constants.fourier_balances import FOURIER_BALANCES
from tethys_system.core.fourier_balance import normalize_by_theoretical_max, scalar_forces
from tethys_system.core.pcset_backend import normalize_pc_vector
from tethys_system.postprocess.segment_background_bird import BirdEvent

from tethys_harmony_studio.engine.audio_cache import AudioCacheManager
from tethys_harmony_studio.engine.window_slicer import slice_time_windows
from tethys_harmony_studio.engine.fourier_tracker import (
    analyze_single_pc_vector_fourier,
    analyze_windows_fourier,
    compute_multi_tuning_comparison,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DATA_DIR = REPO_ROOT / "examples" / "data"


def _get_sample_wav() -> Path:
    wavs = sorted(EXAMPLES_DATA_DIR.glob("*.wav"))
    assert len(wavs) > 0
    return wavs[0]


def test_all_five_window_modes():
    """Verify all 5 time window slicing modes produce monotonic, in-bound intervals."""
    sample_wav = _get_sample_wav()
    manager = AudioCacheManager()
    entry = manager.load_and_cache(str(sample_wav))

    # 1. fixed_sliding
    win_fixed = slice_time_windows(entry, mode="fixed_sliding", window_sec=4.0, hop_sec=2.0)
    assert len(win_fixed) >= 1

    # 2. beat_aligned
    win_beat = slice_time_windows(entry, mode="beat_aligned", beats_per_window=4, beat_hop=4)
    assert len(win_beat) >= 1

    # 3a. event_adaptive (novelty_peaks)
    win_event_nov = slice_time_windows(
        entry, mode="event_adaptive", event_sub_mode="novelty_peaks", min_window_sec=1.0, max_window_sec=8.0
    )
    assert len(win_event_nov) >= 1

    # 3b. event_adaptive (birdnet_segments, including early offset < min_window_sec)
    mock_birds = [
        BirdEvent(start_time=0.25, end_time=1.4, species="Turdus merula", confidence=0.85),
        BirdEvent(start_time=5.0, end_time=7.0, species="Parus major", confidence=0.92),
    ]
    win_event_bird = slice_time_windows(
        entry,
        mode="event_adaptive",
        event_sub_mode="birdnet_segments",
        bird_events=mock_birds,
        min_window_sec=1.0,
        max_window_sec=10.0,
    )
    assert len(win_event_bird) >= 2
    assert sum(1 for w in win_event_bird if w.segment_type == "bird") >= 2

    # 4. harmonic_change_adaptive (HCDF)
    win_hcdf = slice_time_windows(
        entry, mode="harmonic_change_adaptive", smoothing_sigma_frames=3.0, peak_prominence=0.1
    )
    assert len(win_hcdf) >= 1

    # 5. custom_intervals
    dur = entry.duration_sec
    cust_in = [(0.2, min(2.0, dur * 0.4)), (min(2.5, dur * 0.5), min(5.0, dur * 0.9))]
    win_cust = slice_time_windows(entry, mode="custom_intervals", custom_intervals=cust_in)
    assert len(win_cust) == 2

    for mode_list in (win_fixed, win_beat, win_event_nov, win_event_bird, win_hcdf, win_cust):
        prev_start = -1.0
        for w in mode_list:
            assert w.start_sec >= prev_start - 1e-6
            assert w.end_sec > w.start_sec
            assert w.duration_sec > 0.0
            assert 0 <= w.frame_start < w.frame_end <= entry.n_frames
            prev_start = w.start_sec

    print("[OK] test_all_five_window_modes passed")


def test_fourier_balance_theoretical_prototypes():
    """Verify F(12, b) raw and normalized forces on all 6 canonical prototype pc-sets."""
    for b, meta in FOURIER_BALANCES.items():
        pc_vec = np.zeros(12, dtype=np.float64)
        for pc in meta.prototype_pcset:
            pc_vec[pc % 12] = 1.0

        res = analyze_single_pc_vector_fourier(pc_vec, norm="l2")

        w_l2 = normalize_pc_vector(pc_vec, mode="l2")
        expected_raw = scalar_forces(w_l2)
        expected_norm = normalize_by_theoretical_max(expected_raw)

        for k in range(1, 7):
            assert abs(res["forces_raw"][k] - expected_raw[k]) < 1e-5
            assert abs(res["forces_norm"][k] - expected_norm[k]) < 1e-5

        # Prototype pcset for balance b must dominate all 6 normalized balances
        assert res["semantics"]["dominant_balance_b"] == b, (
            f"Expected dominant balance {b} for prototype {meta.prototype_pcset}, "
            f"got {res['semantics']['dominant_balance_b']} with forces {res['forces_norm']}"
        )

    print("[OK] test_fourier_balance_theoretical_prototypes passed")


def test_fourier_phasor_angles_and_semantics():
    """Verify phase angles theta_6 (WT_0 vs WT_1), theta_4 (diminished/octatonic axes), and white noise gating."""
    # 1. Even Whole-Tone WT_0 vs Odd Whole-Tone WT_1
    wt0 = np.zeros(12)
    wt0[[0, 2, 4, 6, 8, 10]] = 1.0
    wt1 = np.zeros(12)
    wt1[[1, 3, 5, 7, 9, 11]] = 1.0

    res_wt0 = analyze_single_pc_vector_fourier(wt0)
    res_wt1 = analyze_single_pc_vector_fourier(wt1)

    assert abs(res_wt0["theta_deg"][6] - 0.0) < 1e-6
    assert abs(res_wt1["theta_deg"][6] - 180.0) < 1e-6
    assert abs(res_wt1["theta_deg"][6] - res_wt0["theta_deg"][6] - 180.0) < 1e-6
    assert res_wt0["semantics"]["f6_wholetone_polarity"] == "WT_0"
    assert res_wt1["semantics"]["f6_wholetone_polarity"] == "WT_1"

    # 2. Three Diminished 7th chords separated by 120 degrees on b=4
    dim0 = np.zeros(12)
    dim0[[0, 3, 6, 9]] = 1.0
    dim1 = np.zeros(12)
    dim1[[1, 4, 7, 10]] = 1.0
    dim2 = np.zeros(12)
    dim2[[2, 5, 8, 11]] = 1.0

    r_d0 = analyze_single_pc_vector_fourier(dim0)
    r_d1 = analyze_single_pc_vector_fourier(dim1)
    r_d2 = analyze_single_pc_vector_fourier(dim2)

    assert abs(r_d0["theta_deg"][4] - 0.0) < 1e-4
    assert abs(r_d1["theta_deg"][4] - 120.0) < 1e-4
    assert abs(r_d2["theta_deg"][4] - (-120.0)) < 1e-4
    assert r_d0["semantics"]["f4_diminished_axis"] == "DIM_0"
    assert r_d1["semantics"]["f4_diminished_axis"] == "DIM_1"
    assert r_d2["semantics"]["f4_diminished_axis"] == "DIM_2"

    # 3. Three Messiaen Octatonic scales separated by 120 degrees on b=4
    oct01 = np.zeros(12)
    oct01[[0, 1, 3, 4, 6, 7, 9, 10]] = 1.0
    oct12 = np.zeros(12)
    oct12[[1, 2, 4, 5, 7, 8, 10, 11]] = 1.0
    oct02 = np.zeros(12)
    oct02[[0, 2, 3, 5, 6, 8, 9, 11]] = 1.0

    assert analyze_single_pc_vector_fourier(oct01)["semantics"]["f4_octatonic_mode"] == "OCT_0_1"
    assert analyze_single_pc_vector_fourier(oct12)["semantics"]["f4_octatonic_mode"] == "OCT_1_2"
    assert analyze_single_pc_vector_fourier(oct02)["semantics"]["f4_octatonic_mode"] == "OCT_0_2"

    # 4. White noise quality gating test
    rng = np.random.default_rng(12345)
    sr = 22050
    white_noise = rng.normal(0.0, 0.3, size=sr * 4)
    manager = AudioCacheManager()
    noise_entry = manager.load_from_waveform(white_noise, sr, file_name="white_noise.wav")
    noise_wins = slice_time_windows(noise_entry, mode="fixed_sliding", window_sec=4.0, hop_sec=4.0)
    noise_res = analyze_windows_fourier(
        noise_entry,
        noise_wins,
        spectral_flatness_threshold=0.5,  # White noise power spectrum has SF ~ 0.56 (Euler-Mascheroni exp(-gamma))
    )
    w0 = noise_res["windows"][0]
    assert w0["reliability_flag"] == "NOISE_DOMINATED"
    assert w0["gating_passed"] is False
    assert w0["THP_score"] is None

    # Also verify direct high spectral_flatness call with default 0.8 threshold and strict JSON safety
    direct_noise = analyze_single_pc_vector_fourier(np.ones(12), spectral_flatness=0.92)
    assert direct_noise["reliability_flag"] == "NOISE_DOMINATED"
    assert direct_noise["gating_passed"] is False
    assert direct_noise["THP_score"] is None
    assert json.dumps(noise_res, allow_nan=False)
    assert json.dumps(direct_noise, allow_nan=False)
    assert "forces_mad" in w0 and len(w0["forces_mad"]) == 6

    print("[OK] test_fourier_phasor_angles_and_semantics passed")


def test_multi_tuning_parallel_comparison():
    """Verify multi-tuning Fourier comparison across 12tet, 24tet, just, and pythagorean."""
    sample_wav = _get_sample_wav()
    manager = AudioCacheManager()
    entry = manager.load_and_cache(str(sample_wav))

    comp = compute_multi_tuning_comparison(entry, f_start=0, f_end=min(50, entry.n_frames))
    for t_key, expected_pcs in [("12tet", 12), ("24tet", 24), ("just", 12), ("pythagorean", 12)]:
        assert t_key in comp
        item = comp[t_key]
        assert item["n_pitch_classes"] == expected_pcs
        assert len(item["pc_weights_norm"]) == expected_pcs
        assert len(item["forces_norm_6d"]) == 6
        for b in range(1, 7):
            assert np.isfinite(item["forces_norm_6d"][b])
        assert np.isfinite(item["H_delta_norm"])

    print("[OK] test_multi_tuning_parallel_comparison passed")


def test_sliding_window_reaggregation_latency():
    """Verify 60-window re-slicing and full Fourier tracking on a 60s cached audio completes in < 30 ms."""
    sr = 22050
    duration = 60.0
    t = np.linspace(0.0, duration, int(sr * duration), endpoint=False)
    # Create evolving harmonic progression over 60 seconds
    y = (
        0.35 * np.sin(2.0 * np.pi * 261.63 * t)
        + 0.25 * np.sin(2.0 * np.pi * 329.63 * t)
        + 0.25 * np.sin(2.0 * np.pi * 392.00 * t)
    )
    manager = AudioCacheManager()
    entry = manager.load_from_waveform(y, sr, file_name="bench_60s.wav")

    t0 = time.perf_counter()
    wins = slice_time_windows(entry, mode="fixed_sliding", window_sec=2.0, hop_sec=1.0)
    res = analyze_windows_fourier(entry, wins, aggregation="frame_robust")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert len(res["windows"]) >= 59
    assert elapsed_ms < 30.0, f"Expected 60-window re-aggregation < 30 ms, got {elapsed_ms:.2f} ms"
    print(f"[OK] test_sliding_window_reaggregation_latency passed ({len(res['windows'])} windows in {elapsed_ms:.2f} ms)")
