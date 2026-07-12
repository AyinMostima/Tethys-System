# tests/analyzer/test_multi_tuning.py
"""
End-to-end tests for multi-tuning parallel output in HarmonicTopologyAnalyzer.

Verifies:
1. 12-TET primary: individual columns per balance (F12_b_raw_12tet)
2. Non-12-TET: compressed dict columns (forces_raw_just, forces_raw_24tet)
3. H-metrics only for 12-TET
4. Backward compat: no tuning_systems -> single 12-TET
"""
from __future__ import annotations

import json
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest


def _synth_audio(sr: int = 22050, duration: float = 2.0):
    """A-major chord: A=440Hz, C#=554Hz, E=660Hz."""
    t = np.linspace(0, duration, int(sr * duration), endpoint=False)
    y = np.sin(2 * np.pi * 440 * t) + 0.7 * np.sin(2 * np.pi * 554 * t) + 0.5 * np.sin(2 * np.pi * 660 * t)
    y = y.astype(np.float32) / np.max(np.abs(y))
    return y, sr


def _make_analyzer(tuning_systems=None, extra_ht=None):
    """Build HarmonicTopologyAnalyzer with a mock config."""
    from tethys_system.analyzer.harmonic_topology_analyzer import HarmonicTopologyAnalyzer

    ht_cfg = {"enabled": True}
    if tuning_systems is not None:
        ht_cfg["tuning_systems"] = tuning_systems
    if extra_ht:
        ht_cfg.update(extra_ht)

    cfg = {
        "analyzer": {"harmonic_topology": ht_cfg},
        "global": {"denoising": {"enabled": False}},
    }
    return HarmonicTopologyAnalyzer(audio_path="test.wav", config=cfg)


class TestMultiTuningOutput:
    """Tests for multi-tuning parallel output."""

    @pytest.fixture(autouse=True)
    def _patch_audio(self):
        y, sr = _synth_audio()
        with patch(
            "tethys_system.utils.audio.load_audio",
            return_value=(y, sr),
        ):
            yield

    def test_single_system_no_suffix(self):
        """Single-system (no tuning_systems) -> no suffix on columns."""
        analyzer = _make_analyzer(tuning_systems=None)
        df = analyzer.run()

        # Should have unsuffixed columns (backward compat)
        assert "F12_5_raw" in df.columns, f"Missing F12_5_raw. Got: {list(df.columns)}"
        assert "F12_5_norm" in df.columns
        # Should NOT have suffixed columns
        assert "F12_5_raw_12tet" not in df.columns

    def test_multi_system_12tet_individual_cols(self):
        """12-TET in multi-system -> suffixed individual columns."""
        ts = [
            {"name": "12tet", "tuning": "12tet", "n_pitch_classes": 12, "balances": [1, 3, 4, 5]},
            {"name": "just", "tuning": "just", "n_pitch_classes": 12, "balances": [1, 3, 4, 5]},
        ]
        analyzer = _make_analyzer(tuning_systems=ts)
        df = analyzer.run()

        # 12-TET should have individual suffixed columns
        for b in [1, 3, 4, 5]:
            assert f"F12_{b}_raw_12tet" in df.columns, f"Missing F12_{b}_raw_12tet"
            assert f"F12_{b}_norm_12tet" in df.columns

    def test_multi_system_nontet_compressed(self):
        """Non-12-TET -> compressed dict columns."""
        ts = [
            {"name": "12tet", "tuning": "12tet", "n_pitch_classes": 12, "balances": [1, 5]},
            {"name": "just", "tuning": "just", "n_pitch_classes": 12, "balances": [1, 3, 4, 5]},
            {"name": "24tet", "tuning": "24tet", "n_pitch_classes": 24, "balances": [1, 6, 8, 10, 12]},
        ]
        analyzer = _make_analyzer(tuning_systems=ts)
        df = analyzer.run()

        # Just -> compressed dict
        assert "forces_raw_just" in df.columns
        assert "forces_norm_just" in df.columns
        just_raw = json.loads(df["forces_raw_just"].iloc[0])
        assert "5" in just_raw, f"Missing key '5' in just_raw: {just_raw}"

        # 24-TET -> compressed dict
        assert "forces_raw_24tet" in df.columns
        tet24_raw = json.loads(df["forces_raw_24tet"].iloc[0])
        assert "10" in tet24_raw, f"Missing key '10' in 24tet_raw: {tet24_raw}"
        assert "n_pitch_classes_24tet" in df.columns
        assert df["n_pitch_classes_24tet"].iloc[0] == 24

    def test_h_metrics_only_for_12tet(self):
        """H-metrics (H_F5_norm, H_delta_norm) should only exist for 12-TET."""
        ts = [
            {"name": "12tet", "tuning": "12tet", "n_pitch_classes": 12, "balances": [1, 3, 4, 5]},
            {"name": "24tet", "tuning": "24tet", "n_pitch_classes": 24, "balances": [1, 6, 10]},
        ]
        analyzer = _make_analyzer(tuning_systems=ts)
        df = analyzer.run()

        # H-metrics for 12-TET
        h_cols = [c for c in df.columns if c.startswith("H_") and "12tet" in c]
        assert len(h_cols) > 0, f"No H-metric columns found for 12-TET"

        # No H-metrics for 24-TET
        h_24_cols = [c for c in df.columns if c.startswith("H_") and "24tet" in c]
        assert len(h_24_cols) == 0, f"Unexpected H-metric columns for 24-TET: {h_24_cols}"

    def test_reliability_flag_for_12tet(self):
        """Reliability flag should be present for 12-TET primary."""
        ts = [
            {"name": "12tet", "tuning": "12tet", "n_pitch_classes": 12, "balances": [1, 4, 5]},
        ]
        analyzer = _make_analyzer(tuning_systems=ts)
        df = analyzer.run()

        # Should not have suffix (single system)
        assert "reliability_flag" in df.columns or "reliability_flag_12tet" in df.columns

    def test_backward_compat_legacy_balances(self):
        """Legacy config with only 'balances' field (no tuning_systems) still works."""
        analyzer = _make_analyzer(tuning_systems=None, extra_ht={"balances": [1, 3, 5]})
        df = analyzer.run()

        assert "F12_1_raw" in df.columns
        assert "F12_3_raw" in df.columns
        assert "F12_5_raw" in df.columns
        # balance 4 should NOT be present (not in config)
        assert "F12_4_raw" not in df.columns

    def test_forces_values_are_finite(self):
        """All force values should be finite numbers."""
        ts = [
            {"name": "12tet", "tuning": "12tet", "n_pitch_classes": 12, "balances": [1, 3, 4, 5]},
            {"name": "just", "tuning": "just", "n_pitch_classes": 12, "balances": [1, 5]},
        ]
        analyzer = _make_analyzer(tuning_systems=ts)
        df = analyzer.run()

        # 12-TET individual columns
        for b in [1, 3, 4, 5]:
            val = df[f"F12_{b}_raw_12tet"].iloc[0]
            assert np.isfinite(val), f"F12_{b}_raw_12tet is not finite: {val}"

        # Just compressed dict
        just_raw = json.loads(df["forces_raw_just"].iloc[0])
        for k, v in just_raw.items():
            assert np.isfinite(v), f"forces_raw_just[{k}] is not finite: {v}"
