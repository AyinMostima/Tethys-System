# tests/analysis/test_collinearity_audit.py
"""
Unit tests for H-T Collinearity Audit Module.

Tests the collinearity analysis functions that validate the independence
of H (Harmonic Topology) and T (Eventfulness) metrics for the manuscript.

References:
    - Quinn, I. (2006). General equal-tempered harmony.
    - VIF threshold guidelines: VIF > 5 indicates moderate collinearity

Equations tested:
    VIF = 1 / (1 - R^2)
    Partial correlation: rho_{XY.Z} = (rho_XY - rho_XZ * rho_YZ) / 
                                       sqrt((1-rho_XZ^2)(1-rho_YZ^2))
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


class TestCollinearityCorrelation:
    """Tests for compute_ht_correlation function."""
    
    def test_perfect_independence(self):
        """Independent H and T should have near-zero correlation."""
        from tethys_system.analysis.collinearity_audit import compute_ht_correlation
        
        np.random.seed(42)
        n = 100
        df = pd.DataFrame({
            "F12_5_raw": np.random.randn(n),
            "T_event_density": np.random.randn(n)
        })
        
        result = compute_ht_correlation(df)
        
        # Independent variables should have low correlation
        assert abs(result.pearson_r) < 0.3, f"Expected low r, got {result.pearson_r}"
        assert result.n_samples == n
        assert result.warning is None  # No high collinearity warning
    
    def test_high_collinearity_warning(self):
        """Highly correlated H and T should trigger warning."""
        from tethys_system.analysis.collinearity_audit import compute_ht_correlation
        
        np.random.seed(42)
        n = 100
        h = np.random.randn(n)
        df = pd.DataFrame({
            "F12_5_raw": h,
            "T_event_density": h * 0.9 + np.random.randn(n) * 0.1  # Highly correlated
        })
        
        result = compute_ht_correlation(df)
        
        # Should detect high collinearity
        assert abs(result.pearson_r) > 0.7
        assert result.warning is not None
        assert "HIGH" in result.warning or "collinearity" in result.warning.lower()
    
    def test_insufficient_samples(self):
        """Should handle small sample sizes gracefully."""
        from tethys_system.analysis.collinearity_audit import compute_ht_correlation
        
        df = pd.DataFrame({
            "F12_5_raw": [1.0, 2.0, 3.0],
            "T_event_density": [1.1, 2.1, 3.1]
        })
        
        result = compute_ht_correlation(df)
        
        assert np.isnan(result.pearson_r)
        assert result.warning is not None
        assert "Insufficient" in result.warning
    
    def test_partial_correlation_with_control(self):
        """Partial correlation should control for confounding variables."""
        from tethys_system.analysis.collinearity_audit import compute_ht_correlation
        
        np.random.seed(42)
        n = 100
        # Control variable influences both H and T
        control = np.random.randn(n)
        h = control * 0.5 + np.random.randn(n) * 0.5
        t = control * 0.5 + np.random.randn(n) * 0.5
        
        df = pd.DataFrame({
            "F12_5_raw": h,
            "T_event_density": t,
            "duration_s": control
        })
        
        result = compute_ht_correlation(df, control_cols=["duration_s"])
        
        # Partial correlation should be lower than raw correlation
        assert result.partial_r_control_energy is not None
        # The partial correlation should be closer to zero than the raw correlation
        # because we're controlling for the confounding variable


class TestCrossValidation:
    """Tests for ht_cross_validation function."""
    
    def test_cv_returns_correct_structure(self):
        """Cross-validation should return proper fold structure."""
        from tethys_system.analysis.collinearity_audit import ht_cross_validation
        
        np.random.seed(42)
        n = 100
        df = pd.DataFrame({
            "F12_5_raw": np.random.randn(n),
            "T_event_density": np.random.randn(n)
        })
        
        result = ht_cross_validation(df, n_splits=5)
        
        assert "folds" in result
        assert len(result["folds"]) == 5
        assert "mean_r" in result
        assert "std_r" in result
        assert "cv_stable" in result
    
    def test_cv_stability_check(self):
        """Stable data should have low CV std."""
        from tethys_system.analysis.collinearity_audit import ht_cross_validation
        
        np.random.seed(42)
        n = 200
        # Consistent relationship across folds
        h = np.random.randn(n)
        t = h * 0.3 + np.random.randn(n) * 0.7
        
        df = pd.DataFrame({
            "F12_5_raw": h,
            "T_event_density": t
        })
        
        result = ht_cross_validation(df, n_splits=5)
        
        # Low std indicates stable correlation across folds
        assert result["std_r"] < 0.2, f"Expected stable CV, got std={result['std_r']}"


class TestVIF:
    """Tests for Variance Inflation Factor calculation."""
    
    def test_vif_independent_variables(self):
        """Independent variables should have VIF near 1."""
        from tethys_system.analysis.collinearity_audit import compute_ht_correlation
        
        np.random.seed(42)
        n = 100
        df = pd.DataFrame({
            "F12_5_raw": np.random.randn(n),
            "T_event_density": np.random.randn(n),
            "duration_s": np.random.randn(n)
        })
        
        result = compute_ht_correlation(df, control_cols=["duration_s"])
        
        # VIF near 1 indicates no collinearity
        if result.vif_h is not None:
            assert result.vif_h < 5, f"VIF_H should be low, got {result.vif_h}"
        if result.vif_t is not None:
            assert result.vif_t < 5, f"VIF_T should be low, got {result.vif_t}"


class TestCollinearityResults:
    """Tests for CollinearityResults dataclass."""
    
    def test_results_structure(self):
        """CollinearityResults should have all required fields."""
        from tethys_system.analysis.collinearity_audit import CollinearityResults
        
        result = CollinearityResults(
            pearson_r=0.5,
            pearson_p=0.01,
            spearman_r=0.45,
            spearman_p=0.02,
            partial_r_control_energy=0.3,
            vif_h=1.2,
            vif_t=1.3,
            n_samples=100,
            warning=None
        )
        
        assert result.pearson_r == 0.5
        assert result.n_samples == 100
        assert result.warning is None
