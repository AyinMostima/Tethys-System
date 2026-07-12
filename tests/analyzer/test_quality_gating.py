# tests/analyzer/test_quality_gating.py
"""
Unit tests for quality gating and THP/TMI output.

Tests the reliability metrics and gating logic in the
HarmonicTopologyAnalyzer.

References:
    - Sensitivity Analysis Report (2026-01-22): Quality gating required
      due to FRAGILE metrics at 40dB SNR.
"""
from __future__ import annotations

import numpy as np
import pytest


class TestReliabilityMetrics:
    """Tests for compute_reliability_metrics."""
    
    def test_reliable_signal(self):
        """Signal with low flatness and high topK_mass should be RELIABLE."""
        from tethys_system.core.fourier_balance import compute_reliability_metrics
        
        result = compute_reliability_metrics(
            spectral_flatness=0.3,
            topk_mass=0.7,
            spectral_flatness_threshold=0.8,
            topk_mass_threshold=0.4,
        )
        
        assert result["reliability_flag"] == "RELIABLE"
        assert result["gating_passed"] is True
        assert result["rejection_reason"] is None
    
    def test_noise_dominated(self):
        """High spectral flatness should be NOISE_DOMINATED."""
        from tethys_system.core.fourier_balance import compute_reliability_metrics
        
        result = compute_reliability_metrics(
            spectral_flatness=0.9,  # Very flat = noise-like
            topk_mass=0.7,
            spectral_flatness_threshold=0.8,
            topk_mass_threshold=0.4,
        )
        
        assert result["reliability_flag"] == "NOISE_DOMINATED"
        assert result["gating_passed"] is False
        assert "spectral_flatness" in result["rejection_reason"]
    
    def test_unreliable_low_concentration(self):
        """Low topK_mass should be UNRELIABLE."""
        from tethys_system.core.fourier_balance import compute_reliability_metrics
        
        result = compute_reliability_metrics(
            spectral_flatness=0.3,
            topk_mass=0.2,  # Low concentration = no clear tonal structure
            spectral_flatness_threshold=0.8,
            topk_mass_threshold=0.4,
        )
        
        assert result["reliability_flag"] == "UNRELIABLE"
        assert result["gating_passed"] is False
        assert "topk_mass" in result["rejection_reason"]
    
    def test_reliability_score_range(self):
        """Reliability score should be in [0, 1]."""
        from tethys_system.core.fourier_balance import compute_reliability_metrics
        
        for sf in [0.0, 0.3, 0.5, 0.8, 1.0]:
            for tm in [0.0, 0.2, 0.5, 0.8, 1.0]:
                result = compute_reliability_metrics(
                    spectral_flatness=sf,
                    topk_mass=tm,
                )
                score = result["reliability_score"]
                assert 0 <= score <= 1, f"Score {score} out of range for sf={sf}, tm={tm}"


class TestRobustHMetrics:
    """Tests for compute_h_metrics_robust."""
    
    def test_output_keys(self):
        """Should return all expected robust metric keys."""
        from tethys_system.core.fourier_balance import compute_h_metrics_robust
        
        # Create mock forces time series
        forces_ts = {
            4: np.random.rand(100),
            5: np.random.rand(100),
        }
        
        result = compute_h_metrics_robust(forces_ts)
        
        expected_keys = [
            "H_F5_median", "H_F4_median", "H_delta_median",
            "H_F5_trimmed", "H_F4_trimmed", "H_delta_trimmed",
            "H_F5_iqr", "H_F4_iqr",
            "H_F5_mad", "H_F4_mad",
        ]
        
        for key in expected_keys:
            assert key in result, f"Missing key: {key}"
    
    def test_median_vs_mean_outlier_robustness(self):
        """Median should be robust to outliers."""
        from tethys_system.core.fourier_balance import compute_h_metrics_robust
        
        # Create forces with outlier
        base = np.ones(100) * 0.5
        with_outlier = base.copy()
        with_outlier[50] = 100.0  # Huge outlier
        
        forces_no_outlier = {4: base.copy(), 5: base.copy()}
        forces_with_outlier = {4: with_outlier.copy(), 5: base.copy()}
        
        result_no = compute_h_metrics_robust(forces_no_outlier)
        result_with = compute_h_metrics_robust(forces_with_outlier)
        
        # Median should be similar even with outlier
        assert np.isclose(result_no["H_F4_median"], result_with["H_F4_median"], atol=0.1)
    
    def test_empty_time_series(self):
        """Empty time series should return NaN."""
        from tethys_system.core.fourier_balance import compute_h_metrics_robust
        
        forces_ts = {4: np.array([]), 5: np.array([])}
        result = compute_h_metrics_robust(forces_ts)
        
        assert np.isnan(result["H_F5_median"])
        assert np.isnan(result["H_F4_median"])


class TestHarmonicTopologyAnalyzerV2:
    """Integration tests for HarmonicTopologyAnalyzer v2.0."""
    
    def test_output_contains_thp_tmi(self):
        """Output should contain THP and TMI columns."""
        from tethys_system.analyzer.harmonic_topology_analyzer import HarmonicTopologyAnalyzer
        import tempfile
        import os
        
        # Create a simple test audio file
        sr = 22050
        duration = 1.0
        t = np.linspace(0, duration, int(sr * duration))
        # Pure tone at 440 Hz (A4)
        y = np.sin(2 * np.pi * 440 * t).astype(np.float32)
        
        # Save to temp file
        import scipy.io.wavfile as wavfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            temp_path = f.name
        
        try:
            wavfile.write(temp_path, sr, y)
            
            # Create minimal config
            config = {
                "analyzer": {
                    "harmonic_topology": {
                        "enabled": True,
                        "norm": "l2",
                        "aggregation": "frame_robust",
                    }
                }
            }
            
            analyzer = HarmonicTopologyAnalyzer(temp_path, config)
            result = analyzer.run()
            
            # Check required columns exist
            assert "THP_score" in result.columns
            assert "TMI_score" in result.columns
            assert "reliability_flag" in result.columns
            assert "topK_mass" in result.columns
            assert "spectral_flatness" in result.columns
            
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
