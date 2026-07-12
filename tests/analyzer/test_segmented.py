# tests/analyzer/test_segmented.py
"""
Unit tests for the SegmentedAnalyzer (per-segment metrics payload).

Design scope:
  - Verifies output structure: full-record metrics + per-segment dict.
  - Ensures segment-level metric selection and overrides are respected.
  - Avoids downstream statistical modeling (handled elsewhere).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Dict, Any

import pandas as pd


def _to_namespace(obj: Any) -> Any:
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: _to_namespace(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [_to_namespace(v) for v in obj]
    return obj


def _minimal_segmented_config(**segmented_overrides) -> Dict[str, Any]:
    """Build a minimal config dict for SegmentedAnalyzer tests."""
    cfg: Dict[str, Any] = {
        "global_": {"gain": 1.0, "vadc": 5.0, "sensitivity": -35.0},
        "analyzer": {
            "segmented": {
                "enabled": True,
                "compute": {"full_record": True, "per_segment": True},
                "segmentation": {
                    "method": "fixed_window",
                    "fixed_window_sec": 1.0,
                    "fixed_hop_sec": 1.0,
                    "min_segment_sec": 0.1,
                    "max_segments": 10,
                },
                "segment_analyzers": {
                    "harmonic_topology": True,
                    "acoustic": True,
                    "eventfulness": True,
                },
                "output": {"include_summary": True, "summary_method": "weighted"},
                # External metric overrides (does not affect the main analyzer sections).
                "metric_overrides": {
                    "harmonic_topology": {"balances": [5]},
                    "acoustic": {"include_per_bin_indices": False},
                },
            },
            # Base analyzer configs (used as inheritance targets by SegmentedAnalyzer).
            "harmonic_topology": {
                "enabled": True,
                "stft": {"n_fft": 1024, "hop_length": 512, "window": "hann", "center": False},
                "aggregation": "frame_robust",
                "norm": "l2",
            },
            "acoustic": {
                "enabled": True,
                "include_per_bin_indices": False,
                "spectrogram": {"window": "hann", "nperseg": 256, "noverlap_ratio": 0.5},
                "frequency_limits": {"low": [0, 2000], "mid": [2000, 11000], "high": [11000, 20000]},
            },
            "eventfulness": {
                "enabled": True,
                "novelty": {
                    "stft": {"n_fft": 512, "hop_length": 64, "window": "hann", "center": False},
                    "frontend": "log",
                },
                "peaks": {"height_method": "mean", "height_scale": 1.0, "min_distance_sec": 0.1},
            },
        },
    }

    # Allow test cases to override any nested segmented fields.
    if segmented_overrides:
        cfg["analyzer"]["segmented"].update(segmented_overrides)
    return cfg


def test_segmented_analyzer_outputs_full_and_segments(silent_audio_file):
    from tethys_system.analyzer.segmented import SegmentedAnalyzer

    cfg = _minimal_segmented_config()
    df = SegmentedAnalyzer(str(silent_audio_file), cfg).run()

    assert isinstance(df, pd.DataFrame)
    assert "segmented_metrics" in df.columns

    payload = df.iloc[0]["segmented_metrics"]
    assert isinstance(payload, dict)
    assert "full_record" in payload
    assert "segments" in payload

    full = payload["full_record"]
    assert isinstance(full, dict)
    assert "metrics" in full

    metrics = full["metrics"]
    assert set(["harmonic_topology", "acoustic", "eventfulness"]).issubset(set(metrics.keys()))

    # Override balances=[5] should remove F12_4_raw from the force outputs.
    ht = metrics["harmonic_topology"]
    assert "F12_5_raw" in ht
    assert "F12_4_raw" not in ht

    segments = payload["segments"]
    assert isinstance(segments, list)
    assert len(segments) >= 1


def test_segmented_analyzer_can_output_intervals_without_metrics(silent_audio_file):
    from tethys_system.analyzer.segmented import SegmentedAnalyzer

    cfg = _minimal_segmented_config(compute={"full_record": True, "per_segment": False})
    df = SegmentedAnalyzer(str(silent_audio_file), cfg).run()

    payload = df.iloc[0]["segmented_metrics"]
    assert payload["full_record"]  # still computed
    assert len(payload["segments"]) >= 1
    assert all(seg.get("metrics", None) == {} for seg in payload["segments"])


def test_segmented_analyzer_records_unsupported_analyzers(silent_audio_file):
    from tethys_system.analyzer.segmented import SegmentedAnalyzer

    cfg = _minimal_segmented_config()
    cfg["analyzer"]["segmented"]["segment_analyzers"] = {
        "harmonic_topology": True,
        "acoustic": True,
        "dissonance": True,  # not supported yet at segment level
    }

    df = SegmentedAnalyzer(str(silent_audio_file), cfg).run()
    payload = df.iloc[0]["segmented_metrics"]
    assert "meta" in payload
    assert "unsupported_analyzers" in payload["meta"]
    assert "dissonance" in payload["meta"]["unsupported_analyzers"]


def test_segmented_analyzer_respects_dict_style_analyzer_selection_on_namespace_config(silent_audio_file):
    from tethys_system.analyzer.segmented import SegmentedAnalyzer

    cfg = _minimal_segmented_config()
    cfg["analyzer"]["segmented"]["segment_analyzers"] = {
        "harmonic_topology": False,
        "acoustic": False,
        "eventfulness": True,
    }

    ns_cfg = _to_namespace(cfg)
    df = SegmentedAnalyzer(str(silent_audio_file), ns_cfg).run()
    payload = df.iloc[0]["segmented_metrics"]

    assert payload["segment_analyzers"] == ["eventfulness"]
    assert len(payload["segments"]) >= 1
    assert "eventfulness" in payload["segments"][0]["metrics"]
    assert "acoustic" not in payload["segments"][0]["metrics"]
    assert "harmonic_topology" not in payload["segments"][0]["metrics"]


def test_segmented_analyzer_outputs_chord_metrics_when_enabled(silent_audio_file):
    from tethys_system.analyzer.segmented import SegmentedAnalyzer

    cfg = _minimal_segmented_config()
    cfg["analyzer"]["segmented"]["segment_analyzers"] = {"chord": True}

    df = SegmentedAnalyzer(str(silent_audio_file), cfg).run()
    payload = df.iloc[0]["segmented_metrics"]

    assert payload["segment_analyzers"] == ["chord"]
    assert "full_record" in payload
    assert "chord" in payload["full_record"]["metrics"]
    assert "chord_hist_24_json" in payload["full_record"]["metrics"]["chord"]
    assert len(payload["segments"]) >= 1
    assert "chord" in payload["segments"][0]["metrics"]
