# tests/core/test_fourier_balance_core.py
"""
Unit tests for Fourier Balance Core Computation Kernel.

Tests the H (Harmonic Topology) metric computation including:
- scalar_forces() - DFT coefficient magnitude
- scalar_forces_time_series() - Time-varying forces
- normalize_by_theoretical_max() - Normalization
- compute_h_metrics() - Paper-facing H metrics

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
    - Amiot, E. (2016). Music Through Fourier Space. Springer.

Equations:
    Fourier Balance Force:
        X_b = sum_{p=0}^{11} w_p * sin(pi * p * b / 6)
        Y_b = sum_{p=0}^{11} w_p * cos(pi * p * b / 6)
        F_b(w) = sqrt(X_b^2 + Y_b^2)
    
    Primary Consonance: F(12,5) - Diatonicness
    High Dissonance: F(12,4) - Diminished-Octatonic
"""
from __future__ import annotations

import numpy as np
import pytest


# Prototype pitch class sets for testing
def major_triad_c():
    """C major triad: C, E, G = PCs 0, 4, 7."""
    v = np.zeros(12, dtype=np.float64)
    v[[0, 4, 7]] = 1.0
    return v


def minor_triad_a():
    """A minor triad: A, C, E = PCs 9, 0, 4."""
    v = np.zeros(12, dtype=np.float64)
    v[[9, 0, 4]] = 1.0
    return v


def chromatic_cluster():
    """Chromatic cluster: C, C#, D = PCs 0, 1, 2."""
    v = np.zeros(12, dtype=np.float64)
    v[[0, 1, 2]] = 1.0
    return v


def whole_tone_scale():
    """Whole-tone scale: C, D, E, F#, G#, A# = PCs 0, 2, 4, 6, 8, 10."""
    v = np.zeros(12, dtype=np.float64)
    v[[0, 2, 4, 6, 8, 10]] = 1.0
    return v


def uniform_distribution():
    """All 12 pitch classes equally weighted."""
    return np.ones(12, dtype=np.float64) / 12


class TestScalarForces:
    """Tests for scalar_forces function."""
    
    def test_output_structure(self):
        """Should return dict with balance keys."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        forces = scalar_forces(major_triad_c())
        
        assert isinstance(forces, dict)
        assert 5 in forces  # Primary consonance
        assert 4 in forces  # High dissonance
        for b in range(1, 7):
            assert b in forces
    
    def test_nonnegative_forces(self):
        """All forces should be non-negative."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        forces = scalar_forces(major_triad_c())
        
        for b, f in forces.items():
            assert f >= 0, f"Force F_{b} should be >= 0, got {f}"
    
    def test_major_triad_high_f5(self):
        """Major triad should have high F(12,5) (diatonicness)."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        forces = scalar_forces(major_triad_c())
        
        # F5 should be among the highest for diatonic sets
        assert forces[5] > forces[1], "F5 > F1 for major triad"
    
    def test_chromatic_cluster_high_f1(self):
        """Chromatic cluster should have high F(12,1)."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        forces = scalar_forces(chromatic_cluster())
        
        # F1 (chromaticness) should be high for chromatic clusters
        assert forces[1] > 0
    
    def test_whole_tone_high_f6(self):
        """Whole-tone scale should have high F(12,6)."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        forces = scalar_forces(whole_tone_scale())
        
        # F6 (whole-tone) should be maximal for whole-tone scale
        # It should be higher than most other balances
        assert forces[6] > forces[1]
        assert forces[6] > forces[3]
    
    def test_uniform_low_forces(self):
        """Uniform distribution should have low forces."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        forces = scalar_forces(uniform_distribution())
        
        # Uniform distribution should have near-zero forces
        for b, f in forces.items():
            assert f < 0.5, f"Uniform should have low F_{b}, got {f}"
    
    def test_custom_balances(self):
        """Should work with subset of balances."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        forces = scalar_forces(major_triad_c(), balances=(4, 5))
        
        assert len(forces) == 2
        assert 4 in forces
        assert 5 in forces
        assert 1 not in forces


class TestScalarForcesTimeSeries:
    """Tests for scalar_forces_time_series function."""
    
    def test_output_shape(self):
        """Should return dict of arrays with same time length."""
        from tethys_system.core.fourier_balance import scalar_forces_time_series
        
        T = 10
        weights_ts = np.random.rand(12, T)
        forces_ts = scalar_forces_time_series(weights_ts)
        
        for b, f_ts in forces_ts.items():
            assert f_ts.shape == (T,), f"F_{b} should have shape ({T},)"
    
    def test_consistent_with_single(self):
        """Each time frame should match scalar_forces result."""
        from tethys_system.core.fourier_balance import scalar_forces, scalar_forces_time_series
        
        weights_ts = np.random.rand(12, 5)
        forces_ts = scalar_forces_time_series(weights_ts)
        
        for t in range(5):
            forces_single = scalar_forces(weights_ts[:, t])
            for b in range(1, 7):
                assert abs(forces_ts[b][t] - forces_single[b]) < 1e-10


class TestNormalizeByTheoreticalMax:
    """Tests for normalize_by_theoretical_max function."""
    
    def test_normalization_range(self):
        """Normalized forces should be in [0, ~1]."""
        from tethys_system.core.fourier_balance import scalar_forces, normalize_by_theoretical_max
        
        forces = scalar_forces(major_triad_c())
        forces_norm = normalize_by_theoretical_max(forces)
        
        for b, f in forces_norm.items():
            assert 0 <= f <= 2.0, f"Normalized F_{b} out of reasonable range: {f}"
    
    def test_preserves_keys(self):
        """Should preserve all balance keys."""
        from tethys_system.core.fourier_balance import scalar_forces, normalize_by_theoretical_max
        
        forces = scalar_forces(major_triad_c())
        forces_norm = normalize_by_theoretical_max(forces)
        
        assert forces.keys() == forces_norm.keys()


class TestComputeHMetrics:
    """Tests for compute_h_metrics function."""
    
    def test_output_keys(self):
        """Should return all expected H metric keys."""
        from tethys_system.core.fourier_balance import scalar_forces, compute_h_metrics
        
        forces = scalar_forces(major_triad_c())
        h = compute_h_metrics(forces)
        
        # H_F5_raw/H_F4_raw removed (duplicate F12_5_raw/F12_4_raw)
        assert "H_F5_raw" not in h
        assert "H_F4_raw" not in h
        assert "H_F5_norm" in h
        assert "H_F4_norm" in h
        assert "H_delta_norm" in h
    
    def test_delta_calculation(self):
        """H_delta_norm should be F5_norm - F4_norm."""
        from tethys_system.core.fourier_balance import scalar_forces, compute_h_metrics
        
        forces = scalar_forces(major_triad_c())
        h = compute_h_metrics(forces)
        
        expected = h["H_F5_norm"] - h["H_F4_norm"]
        assert abs(h["H_delta_norm"] - expected) < 1e-10
    
    def test_major_triad_positive_delta(self):
        """Major triad should have positive H_delta (more diatonic than diminished)."""
        from tethys_system.core.fourier_balance import scalar_forces, compute_h_metrics
        
        forces = scalar_forces(major_triad_c())
        h = compute_h_metrics(forces)
        
        # Major triads are diatonic, so F5 > F4
        assert h["H_delta_norm"] > 0, "Major triad should have positive H_delta"
    
    def test_zscore_option(self):
        """zscore_over_balances should add H_delta_z key."""
        from tethys_system.core.fourier_balance import scalar_forces, compute_h_metrics
        
        forces = scalar_forces(major_triad_c())
        h = compute_h_metrics(forces, zscore_over_balances=True)
        
        assert "H_delta_z" in h
        assert isinstance(h["H_delta_z"], float)


class TestInputValidation:
    """Tests for input validation."""
    
    def test_wrong_shape_raises(self):
        """Non-12 length vector should raise ValueError."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        with pytest.raises(ValueError, match="Expected shape"):
            scalar_forces(np.ones(10))
    
    def test_3d_array_raises(self):
        """3D array should raise ValueError."""
        from tethys_system.core.fourier_balance import scalar_forces
        
        with pytest.raises(ValueError, match="must be 1D or 2D"):
            scalar_forces(np.ones((12, 5, 3)))
