"""
Phase 1 Unit Tests: Conda Environment Bridge & Multi-Resolution Audio Cache Engine.

Tests:
    1. test_discover_conda_environments
    2. test_audio_cache_waveform_pyramid
    3. test_prefix_sum_chroma_exactness
    4. test_cache_hit_and_invalidation
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest

from tethys_system.core.pcset_backend import compute_spectral_flatness, normalize_pc_vector
from tethys_system.core.fourier_balance import scalar_forces
from tethys_harmony_studio.engine.conda_bridge import (
    CondaBridge,
    DEFAULT_PREFERRED_PYTHON,
    discover_conda_environments,
)
from tethys_harmony_studio.engine.audio_cache import (
    AudioCacheManager,
    build_waveform_pyramid,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DATA_DIR = REPO_ROOT / "examples" / "data"


def _get_sample_wav() -> Path:
    wavs = sorted(EXAMPLES_DATA_DIR.glob("*.wav"))
    assert len(wavs) > 0, "Expected at least one sample .wav file in examples/data"
    return wavs[0]


def test_discover_conda_environments():
    """Verify discovery of the tethys-env Conda environment and health diagnostics."""
    envs = discover_conda_environments()
    assert isinstance(envs, list)
    assert len(envs) >= 1

    tethys_envs = [
        e for e in envs
        if "tethys-env" in e["env_name"].lower()
        or "tethys-env" in e["python_executable"].lower()
    ]
    assert len(tethys_envs) >= 1, f"tethys-env not found in discovered envs: {envs}"
    target_env = tethys_envs[0]
    assert target_env["is_tethys_ready"] is True

    bridge = CondaBridge()
    health = bridge.check_environment_health()
    assert health["status"] == "OK"
    assert health["is_tethys_ready"] is True
    assert health["modules"].get("tethys_system") is True
    assert health["modules"].get("librosa") is True
    assert "device_info" in health and health["device_info"]["cpu_count"] >= 1

    switched = bridge.switch_environment("tethys-env")
    assert switched["is_tethys_ready"] is True

    # Verify warm persistent worker daemon ping & clean shutdown
    worker = bridge.get_warm_worker()
    try:
        pong1 = worker.call("ping")
        pong2 = worker.call("ping")
        assert pong1["pong"] is True
        assert pong1["pid"] == pong2["pid"]
    finally:
        bridge.shutdown_worker()
    print("[OK] test_discover_conda_environments passed")


def test_audio_cache_waveform_pyramid():
    """Verify multi-resolution waveform pyramid L0/L1/L2 bounds and payload size < 100 KB."""
    sample_wav = _get_sample_wav()
    manager = AudioCacheManager()
    entry = manager.load_and_cache(str(sample_wav))

    assert entry.sr > 0
    assert entry.n_samples > 0
    assert entry.duration_sec > 0.0

    for level_key, expected_max_bins in [("L0", 2000), ("L1", 8000), ("L2", 32000)]:
        assert level_key in entry.waveform_pyramid
        pyr = entry.waveform_pyramid[level_key]
        n_bins = pyr["n_bins"]
        assert 0 < n_bins <= expected_max_bins
        assert len(pyr["min_peaks"]) == n_bins
        assert len(pyr["max_peaks"]) == n_bins
        assert len(pyr["rms_envelope"]) == n_bins

        min_arr = np.asarray(pyr["min_peaks"], dtype=np.float64)
        max_arr = np.asarray(pyr["max_peaks"], dtype=np.float64)
        rms_arr = np.asarray(pyr["rms_envelope"], dtype=np.float64)
        assert np.all(min_arr <= max_arr + 1e-6)
        assert np.all(rms_arr >= 0.0)

    overview = entry.get_overview_payload("L0")
    serialized_bytes = len(json.dumps(overview).encode("utf-8"))
    assert serialized_bytes < 100 * 1024, f"Overview payload too large: {serialized_bytes} bytes"
    print(f"[OK] test_audio_cache_waveform_pyramid passed (payload={serialized_bytes} bytes)")


def test_prefix_sum_chroma_exactness():
    """Verify O(1) prefix-sum chroma and spectral flatness against direct slicing across 50 random intervals."""
    sr = 22050
    duration = 12.0
    t = np.linspace(0.0, duration, int(sr * duration), endpoint=False)
    # Synthesize C major triad (C4=261.63, E4=329.63, G4=392.00) + A4=440.0
    y = (
        0.4 * np.sin(2.0 * np.pi * 261.6256 * t)
        + 0.3 * np.sin(2.0 * np.pi * 329.6276 * t)
        + 0.3 * np.sin(2.0 * np.pi * 391.9954 * t)
        + 0.15 * np.sin(2.0 * np.pi * 440.0 * t)
    )

    manager = AudioCacheManager()
    entry = manager.load_from_waveform(y, sr, file_name="synth_test.wav")
    T = entry.n_frames
    assert T > 20

    rng = np.random.default_rng(42)
    chroma_12 = entry.get_chroma("12tet")

    for _ in range(50):
        f_start = int(rng.integers(0, T - 2))
        f_end = int(rng.integers(f_start + 1, T + 1))

        fast_sum = entry.get_window_chroma_sum(f_start, f_end, tuning="12tet")
        direct_sum = np.sum(chroma_12[:, f_start:f_end], axis=1)
        max_err = float(np.max(np.abs(fast_sum - direct_sum)))
        assert max_err < 1e-12, f"Prefix sum error {max_err} >= 1e-12 for [{f_start}, {f_end})"

        fast_sf = entry.get_window_spectral_flatness(f_start, f_end)
        direct_sf = compute_spectral_flatness(entry.S_power[:, f_start:f_end].ravel())
        assert abs(fast_sf - direct_sf) < 1e-12

    # Check multi-tuning lazy caching and unified chroma_backend integration
    for tuning_name, expected_bins in [("12tet", 12), ("24tet", 24), ("just", 12), ("pythagorean", 12)]:
        c_mat = entry.get_chroma(tuning_name)
        assert c_mat.shape == (expected_bins, T)
        w_sum = entry.get_window_chroma_sum(0, T, tuning=tuning_name)
        assert w_sum.shape == (expected_bins,)

    c_unified = entry.get_unified_chroma_librosa()
    assert c_unified.shape[0] == 12 and c_unified.shape[1] > 0

    print("[OK] test_prefix_sum_chroma_exactness passed")


def test_cache_hit_and_invalidation():
    """Verify < 1 ms cache hit and < 15 ms re-aggregation over 100 sliding windows."""
    sample_wav = _get_sample_wav()
    manager = AudioCacheManager()

    # First load (cold)
    entry1 = manager.load_and_cache(str(sample_wav))

    # Second load (warm cache hit)
    t0 = time.perf_counter()
    entry2 = manager.load_and_cache(str(sample_wav))
    hit_ms = (time.perf_counter() - t0) * 1000.0
    assert entry1 is entry2
    assert hit_ms < 1.0, f"Expected cache hit < 1.0 ms, got {hit_ms:.3f} ms"

    # Benchmark 100 sliding windows re-aggregation using prefix sums
    T = entry1.n_frames
    starts = np.linspace(0, max(1, T - 10), 100, dtype=int)
    t_bench0 = time.perf_counter()
    for s in starts:
        e = min(T, s + 10)
        v = entry1.get_window_chroma_sum(int(s), int(e), "12tet")
        w = normalize_pc_vector(v, mode="l2")
        _ = scalar_forces(w)
    bench_ms = (time.perf_counter() - t_bench0) * 1000.0
    assert bench_ms < 15.0, f"Expected 100-window re-aggregation < 15 ms, got {bench_ms:.2f} ms"

    # Invalidate and check
    assert len(manager.list_cached()) == 1
    manager.invalidate(entry1.audio_id)
    assert len(manager.list_cached()) == 0
    print(f"[OK] test_cache_hit_and_invalidation passed (hit={hit_ms:.4f} ms, 100_win={bench_ms:.2f} ms)")
