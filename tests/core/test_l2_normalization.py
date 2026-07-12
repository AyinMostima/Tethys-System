# tests/core/test_l2_normalization.py
"""
Unit tests for L2 normalization and quality gating functions.

Tests the new functions added to pcset_backend.py:
- normalize_pc_vector with mode="l2"
- compute_spectral_flatness
- compute_topk_mass

References:
    - Sensitivity Analysis Report (2026-01-22): L2 recommended over max/l1
"""
from __future__ import annotations

import numpy as np
import pytest


class TestNormalizePCVectorL2:
    """Tests for L2 normalization in normalize_pc_vector."""
    
    def test_l2_norm_unit_length(self):
        """L2 normalized vector should have unit length."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.array([3.0, 4.0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        v_norm = normalize_pc_vector(v, mode="l2")
        
        # L2 norm should be 1.0
        assert np.isclose(np.linalg.norm(v_norm, ord=2), 1.0, atol=1e-10)
    
    def test_l2_preserves_proportions(self):
        """L2 normalization should preserve relative proportions."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.array([1.0, 2.0, 3.0, 4.0, 0, 0, 0, 0, 0, 0, 0, 0])
        v_norm = normalize_pc_vector(v, mode="l2")
        
        # Ratios should be preserved
        assert np.isclose(v_norm[1] / v_norm[0], 2.0, atol=1e-10)
        assert np.isclose(v_norm[2] / v_norm[0], 3.0, atol=1e-10)
        assert np.isclose(v_norm[3] / v_norm[0], 4.0, atol=1e-10)
    
    def test_l2_zero_vector(self):
        """Zero vector should return zero vector."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.zeros(12)
        v_norm = normalize_pc_vector(v, mode="l2")
        
        np.testing.assert_array_equal(v_norm, np.zeros(12))
    
    def test_l2_vs_max_difference(self):
        """L2 and max should give different results."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.array([1.0, 2.0, 3.0, 4.0, 0, 0, 0, 0, 0, 0, 0, 0])
        v_l2 = normalize_pc_vector(v, mode="l2")
        v_max = normalize_pc_vector(v, mode="max")
        
        # They should differ
        assert not np.allclose(v_l2, v_max)
        
        # Max should have max value = 1.0
        assert np.isclose(np.max(v_max), 1.0)
        
        # L2 should have L2 norm = 1.0
        assert np.isclose(np.linalg.norm(v_l2, ord=2), 1.0)
    
    def test_invalid_mode_raises(self):
        """Invalid mode should raise ValueError."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.ones(12)
        with pytest.raises(ValueError, match="Unknown normalization mode"):
            normalize_pc_vector(v, mode="invalid")


class TestSpectralFlatness:
    """Tests for compute_spectral_flatness."""
    
    def test_uniform_spectrum(self):
        """Uniform (flat) spectrum should have flatness close to 1."""
        from tethys_system.core.pcset_backend import compute_spectral_flatness
        
        spectrum = np.ones(100)
        sf = compute_spectral_flatness(spectrum)
        
        assert np.isclose(sf, 1.0, atol=0.01)
    
    def test_peaky_spectrum(self):
        """Peaky (tonal) spectrum should have low flatness."""
        from tethys_system.core.pcset_backend import compute_spectral_flatness
        
        # Single peak
        spectrum = np.zeros(100)
        spectrum[50] = 100.0
        sf = compute_spectral_flatness(spectrum)
        
        # Should be very low
        assert sf < 0.1
    
    def test_empty_spectrum(self):
        """Empty spectrum should return 0."""
        from tethys_system.core.pcset_backend import compute_spectral_flatness
        
        spectrum = np.array([])
        sf = compute_spectral_flatness(spectrum)
        
        assert sf == 0.0
    
    def test_range_bounded(self):
        """Spectral flatness should be in [0, 1]."""
        from tethys_system.core.pcset_backend import compute_spectral_flatness
        
        for _ in range(10):
            spectrum = np.random.rand(100) * 100
            sf = compute_spectral_flatness(spectrum)
            assert 0 <= sf <= 1.0


class TestTopKMass:
    """Tests for compute_topk_mass."""
    
    def test_single_dominant_pc(self):
        """Single dominant PC should have topK_mass close to 1."""
        from tethys_system.core.pcset_backend import compute_topk_mass
        
        v = np.zeros(12)
        v[0] = 100.0
        mass = compute_topk_mass(v, k=1)
        
        assert np.isclose(mass, 1.0, atol=1e-10)
    
    def test_uniform_distribution(self):
        """Uniform distribution should have topK_mass = k/12."""
        from tethys_system.core.pcset_backend import compute_topk_mass
        
        v = np.ones(12)
        
        mass_k1 = compute_topk_mass(v, k=1)
        mass_k3 = compute_topk_mass(v, k=3)
        
        assert np.isclose(mass_k1, 1/12, atol=1e-10)
        assert np.isclose(mass_k3, 3/12, atol=1e-10)
    
    def test_zero_vector(self):
        """Zero vector should return 0."""
        from tethys_system.core.pcset_backend import compute_topk_mass
        
        v = np.zeros(12)
        mass = compute_topk_mass(v, k=3)
        
        assert mass == 0.0
    
    def test_major_triad_concentrated(self):
        """Major triad (3 notes) should have high topK_mass for k=3."""
        from tethys_system.core.pcset_backend import compute_topk_mass
        
        # C major: C, E, G = PCs 0, 4, 7
        v = np.zeros(12)
        v[[0, 4, 7]] = 1.0
        
        mass = compute_topk_mass(v, k=3)
        
        # All mass in top 3
        assert np.isclose(mass, 1.0, atol=1e-10)
    
    def test_wrong_shape_raises(self):
        """Non-1D input should raise ValueError."""
        from tethys_system.core.pcset_backend import compute_topk_mass
        
        with pytest.raises(ValueError, match="Expected 1-D"):
            compute_topk_mass(np.ones((3, 4)), k=3)
    
    def test_arbitrary_n_accepted(self):
        """Arbitrary N length vectors should be accepted (multi-tuning support)."""
        from tethys_system.core.pcset_backend import compute_topk_mass
        
        # 24-TET (24 pitch classes)
        v24 = np.zeros(24)
        v24[0] = 10.0
        mass = compute_topk_mass(v24, k=3)
        assert np.isclose(mass, 1.0, atol=1e-10)
        
        # 10-element vector also valid
        v10 = np.ones(10)
        mass = compute_topk_mass(v10, k=3)
        assert np.isclose(mass, 3/10, atol=1e-10)
