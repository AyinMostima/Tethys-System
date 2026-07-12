# tests/analysis/test_sensitivity_modules.py
"""
Comprehensive tests for sensitivity analysis modules.

Tests cover:
- parameter_registry.py: PARAMETER_REGISTRY, validate_parameter_value
- index_registry.py: INDEX_CATEGORIES, get_indices_by_config
- sensitivity_computer.py: VariantConfigBuilder, UnifiedMetricsComputer
- sensitivity_validator.py: validate_sensitivity_config
- ml_sensitivity.py: BirdNET/YAMNet metrics
- time_series_utils.py: DTW implementation
- sensitivity_rating.py: StabilityRater
- sensitivity_dashboard.py: Dashboard generation
"""
import pytest
import numpy as np
import pandas as pd
from unittest.mock import MagicMock


# =============================================================================
# Parameter Registry Tests
# =============================================================================

class TestParameterRegistry:
    """Tests for parameter_registry.py"""
    
    def test_registry_structure(self):
        """Test PARAMETER_REGISTRY has expected structure."""
        from tethys_system.analysis.parameter_registry import PARAMETER_REGISTRY
        
        # Should have multiple analyzers
        assert len(PARAMETER_REGISTRY) >= 9
        
        # Key analyzers should exist
        expected_analyzers = [
            "acoustic", "harmonic_topology", "eventfulness",
            "chord", "tempo", "dissonance", "birdnet", "yamnet", "tonnetz"
        ]
        for analyzer in expected_analyzers:
            assert analyzer in PARAMETER_REGISTRY, f"{analyzer} not in registry"
    
    def test_parameter_spec_structure(self):
        """Test parameter specs have required fields."""
        from tethys_system.analysis.parameter_registry import PARAMETER_REGISTRY
        
        for analyzer, params in PARAMETER_REGISTRY.items():
            for param_path, spec in params.items():
                assert "type" in spec, f"{analyzer}.{param_path} missing type"
                assert "range" in spec, f"{analyzer}.{param_path} missing range"
                assert "default" in spec, f"{analyzer}.{param_path} missing default"
                assert spec["type"] in ("int", "float", "str"), f"Invalid type: {spec['type']}"
    
    def test_get_parameter_spec(self):
        """Test get_parameter_spec function."""
        from tethys_system.analysis.parameter_registry import get_parameter_spec
        
        # Valid parameter
        spec = get_parameter_spec("acoustic", "spectrogram.nperseg")
        assert spec is not None
        assert spec["type"] == "int"
        
        # Invalid parameter
        spec = get_parameter_spec("acoustic", "nonexistent.param")
        assert spec == {}
    
    def test_validate_parameter_value_int(self):
        """Test int validation."""
        from tethys_system.analysis.parameter_registry import validate_parameter_value
        
        # Valid int value (in range)
        assert validate_parameter_value("acoustic", "spectrogram.nperseg", 1024) is True
        
        # Invalid int value (not in range)
        assert validate_parameter_value("acoustic", "spectrogram.nperseg", 999) is False
        
        # Float that rounds to valid int
        assert validate_parameter_value("acoustic", "spectrogram.nperseg", 1024.0) is True
    
    def test_validate_parameter_value_float(self):
        """Test float validation."""
        from tethys_system.analysis.parameter_registry import validate_parameter_value
        
        # Valid float
        assert validate_parameter_value("acoustic", "spectrogram.noverlap_ratio", 0.5) is True
        
        # Invalid float
        assert validate_parameter_value("acoustic", "spectrogram.noverlap_ratio", 0.123) is False
    
    def test_validate_parameter_value_str(self):
        """Test str validation."""
        from tethys_system.analysis.parameter_registry import validate_parameter_value
        
        assert validate_parameter_value("acoustic", "spectrogram.window", "hann") is True
        assert validate_parameter_value("acoustic", "spectrogram.window", "invalid") is False


# =============================================================================
# Index Registry Tests
# =============================================================================

class TestIndexRegistry:
    """Tests for index_registry.py"""
    
    def test_index_categories_structure(self):
        """Test INDEX_CATEGORIES has expected structure."""
        from tethys_system.analysis.index_registry import INDEX_CATEGORIES
        
        assert len(INDEX_CATEGORIES) >= 16
        
        # Key categories
        expected_cats = [
            "harmonic_topology", "temporal_event", "soundscape_core",
            "entropy", "complexity", "birdnet", "yamnet"
        ]
        for cat in expected_cats:
            assert cat in INDEX_CATEGORIES, f"{cat} not in categories"
    
    def test_get_all_indices(self):
        """Test get_all_indices returns unique indices."""
        from tethys_system.analysis.index_registry import get_all_indices
        
        indices = get_all_indices()
        assert len(indices) > 50  # Should have many indices
        assert len(indices) == len(set(indices))  # All unique
    
    def test_get_indices_by_config_include(self):
        """Test get_indices_by_config with include list."""
        from tethys_system.analysis.index_registry import get_indices_by_config
        
        # Using dict config
        cfg = {"include": ["NDSI", "ACI", "BI"]}
        result = get_indices_by_config(cfg)
        assert result == ["NDSI", "ACI", "BI"]
    
    def test_get_indices_by_config_categories(self):
        """Test get_indices_by_config with use_categories."""
        from tethys_system.analysis.index_registry import get_indices_by_config
        
        cfg = {"use_categories": ["entropy"]}
        result = get_indices_by_config(cfg)
        assert "Hf" in result
        assert "Ht" in result
    
    def test_get_indices_by_config_validate(self):
        """Test validation warning for unknown indices."""
        import warnings
        from tethys_system.analysis.index_registry import get_indices_by_config
        
        cfg = {"include": ["NDSI", "UNKNOWN_INDEX"]}
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            result = get_indices_by_config(cfg, validate=True)
            # Should have warning about unknown index
            assert len(w) >= 1
    
    def test_get_category_for_index(self):
        """Test get_category_for_index."""
        from tethys_system.analysis.index_registry import get_category_for_index
        
        assert get_category_for_index("NDSI") == "soundscape_core"
        assert get_category_for_index("unknown") == "unknown"


# =============================================================================
# Sensitivity Computer Tests
# =============================================================================

class TestSensitivityComputer:
    """Tests for sensitivity_computer.py"""
    
    def test_variant_config_builder_deep_copy(self):
        """Test VariantConfigBuilder deep copies config."""
        from tethys_system.analysis.sensitivity_computer import VariantConfigBuilder
        
        # Create simple config object
        class Config:
            pass
        
        cfg = Config()
        cfg.value = 1
        cfg.nested = Config()
        cfg.nested.value = 2
        cfg.list_val = [1, 2, 3]
        
        builder = VariantConfigBuilder(cfg)
        variant = builder.build_variant({"value": 10})
        
        # Original should be unchanged
        assert cfg.value == 1
        # Variant should have new value
        assert variant.value == 10
    
    def test_variant_config_builder_set_nested(self):
        """Test setting nested values."""
        from tethys_system.analysis.sensitivity_computer import VariantConfigBuilder
        
        class Config:
            pass
        
        cfg = Config()
        cfg.analyzer = Config()
        cfg.analyzer.acoustic = Config()
        cfg.analyzer.acoustic.nperseg = 512
        
        builder = VariantConfigBuilder(cfg)
        variant = builder.build_variant({"analyzer.acoustic.nperseg": 1024})
        
        assert variant.analyzer.acoustic.nperseg == 1024
        assert cfg.analyzer.acoustic.nperseg == 512  # Original unchanged
    
    def test_variant_config_builder_strict_mode(self):
        """Test strict mode for non-existent paths."""
        from tethys_system.analysis.sensitivity_computer import VariantConfigBuilder
        
        class Config:
            pass
        
        cfg = Config()
        
        # _set_nested_value with strict=True should return False for non-existent path
        result = VariantConfigBuilder._set_nested_value(cfg, "nonexistent.path", 1, strict=True)
        assert result is False
    
    def test_analyzer_name_map(self):
        """Test ANALYZER_NAME_MAP has all analyzers."""
        from tethys_system.analysis.sensitivity_computer import ANALYZER_NAME_MAP
        
        expected = {
            "HarmonicTopologyAnalyzer": "harmonic_topology",
            "AcousticAnalyzer": "acoustic",
            "BirdNetAnalyzer": "birdnet",
        }
        for cls_name, cfg_name in expected.items():
            assert ANALYZER_NAME_MAP.get(cls_name) == cfg_name


# =============================================================================
# Sensitivity Validator Tests
# =============================================================================

class TestSensitivityValidator:
    """Tests for sensitivity_validator.py"""
    
    def test_validate_empty_config(self):
        """Test validation with empty config."""
        from tethys_system.analysis.sensitivity_validator import validate_sensitivity_config
        
        errors, warnings = validate_sensitivity_config(None)
        assert len(errors) == 0
    
    def test_validate_invalid_method(self):
        """Test validation catches invalid method."""
        from tethys_system.analysis.sensitivity_validator import validate_sensitivity_config
        
        class MockConfig:
            method = "invalid_method"
        
        errors, warnings = validate_sensitivity_config(MockConfig())
        assert any("invalid" in e.lower() or "method" in e.lower() for e in errors)
    
    def test_check_and_warn(self):
        """Test check_and_warn returns boolean."""
        from tethys_system.analysis.sensitivity_validator import check_and_warn
        
        result = check_and_warn(None)
        assert isinstance(result, bool)


# =============================================================================
# ML Sensitivity Tests
# =============================================================================

class TestMLSensitivity:
    """Tests for ml_sensitivity.py"""
    
    def test_birdnet_jaccard_identical(self):
        """Test Jaccard similarity for identical results."""
        from tethys_system.analysis.ml_sensitivity import compute_birdnet_sensitivity_metrics
        
        result = {
            "bird_1": "Robin", "confidence_1": 0.9,
            "bird_2": "Sparrow", "confidence_2": 0.8,
        }
        
        metrics = compute_birdnet_sensitivity_metrics(result, result)
        assert metrics["species_jaccard"] == 1.0
        assert metrics["top_species_match"] == 1.0
        assert metrics["n_new_species"] == 0
        assert metrics["n_lost_species"] == 0
    
    def test_birdnet_jaccard_different(self):
        """Test Jaccard similarity for different results."""
        from tethys_system.analysis.ml_sensitivity import compute_birdnet_sensitivity_metrics
        
        baseline = {"bird_1": "Robin", "bird_2": "Sparrow"}
        variant = {"bird_1": "Robin", "bird_2": "Crow"}
        
        metrics = compute_birdnet_sensitivity_metrics(baseline, variant)
        # Intersection = {Robin}, Union = {Robin, Sparrow, Crow}
        assert metrics["species_jaccard"] == 1/3
        assert metrics["top_species_match"] == 1.0
        assert metrics["n_new_species"] == 1
        assert metrics["n_lost_species"] == 1
    
    def test_birdnet_empty_results(self):
        """Test with empty results."""
        from tethys_system.analysis.ml_sensitivity import compute_birdnet_sensitivity_metrics
        
        metrics = compute_birdnet_sensitivity_metrics({}, {})
        assert metrics["species_jaccard"] == 1.0  # Both empty = identical
        assert metrics["n_new_species"] == 0
    
    def test_yamnet_metrics(self):
        """Test YAMNet sensitivity metrics."""
        from tethys_system.analysis.ml_sensitivity import compute_yamnet_sensitivity_metrics
        
        baseline = {"yamnet_top_class": "Bird", "yamnet_top_score": 0.9}
        variant = {"yamnet_top_class": "Bird", "yamnet_top_score": 0.85}
        
        metrics = compute_yamnet_sensitivity_metrics(baseline, variant)
        assert metrics["top_class_match"] == 1.0
        assert metrics["score_mean_delta"] < 0  # Decreased


# =============================================================================
# Time Series Utils Tests
# =============================================================================

class TestTimeSeriesUtils:
    """Tests for time_series_utils.py"""
    
    def test_dtw_identical(self):
        """Test DTW distance for identical sequences."""
        from tethys_system.analysis.time_series_utils import dtw_distance
        
        x = np.array([1, 2, 3, 4, 5])
        dist, _ = dtw_distance(x, x)
        assert dist == 0.0
    
    def test_dtw_simple(self):
        """Test DTW with simple difference."""
        from tethys_system.analysis.time_series_utils import dtw_distance
        
        x = np.array([1, 2, 3, 4, 5])
        y = np.array([1, 2, 3, 4, 6])  # Last element differs by 1
        
        dist, _ = dtw_distance(x, y)
        assert dist == 1.0
    
    def test_dtw_fast_vs_full(self):
        """Test fast DTW approximates full DTW."""
        from tethys_system.analysis.time_series_utils import dtw_distance, dtw_distance_fast
        
        np.random.seed(42)
        x = np.random.randn(50)
        y = np.random.randn(50)
        
        full_dist, _ = dtw_distance(x, y)
        fast_dist = dtw_distance_fast(x, y, window=10)
        
        # Fast should be close to full (upper bound)
        assert fast_dist >= full_dist - 1e-6
    
    def test_compare_time_series_dtw(self):
        """Test compare_time_series_dtw output structure."""
        from tethys_system.analysis.time_series_utils import compare_time_series_dtw
        
        x = np.array([1, 2, 3, 4, 5])
        y = np.array([1, 2, 3, 4, 5])
        
        result = compare_time_series_dtw(x, y)
        assert "dtw_distance" in result
        assert "dtw_similarity" in result
        assert result["dtw_similarity"] == 1.0  # Identical
    
    def test_normalize_time_series(self):
        """Test time series normalization."""
        from tethys_system.analysis.time_series_utils import normalize_time_series
        
        x = np.array([0, 5, 10])
        
        # Z-score
        z = normalize_time_series(x, "zscore")
        assert np.abs(np.mean(z)) < 1e-10
        assert np.abs(np.std(z) - 1.0) < 1e-10
        
        # Min-max
        mm = normalize_time_series(x, "minmax")
        assert mm[0] == 0.0
        assert mm[-1] == 1.0
    
    def test_event_timing_similarity(self):
        """Test event timing comparison."""
        from tethys_system.analysis.time_series_utils import compute_event_timing_similarity
        
        baseline = [1.0, 2.0, 3.0]
        variant = [1.05, 2.05, 3.05]  # All within tolerance
        
        result = compute_event_timing_similarity(baseline, variant, tolerance_sec=0.1)
        assert result["event_precision"] == 1.0
        assert result["event_recall"] == 1.0
        assert result["event_f1"] == 1.0


# =============================================================================
# Sensitivity Rating Tests
# =============================================================================

class TestSensitivityRating:
    """Tests for sensitivity_rating.py"""
    
    def test_rate_variant_excellent(self):
        """Test Excellent rating."""
        from tethys_system.analysis.sensitivity_rating import StabilityRater
        
        rating = StabilityRater.rate_variant(corr=0.99, mad=0.01, baseline_mean=1.0)
        assert rating == "Excellent"
    
    def test_rate_variant_good(self):
        """Test Good rating."""
        from tethys_system.analysis.sensitivity_rating import StabilityRater
        
        rating = StabilityRater.rate_variant(corr=0.96, mad=0.05, baseline_mean=1.0)
        assert rating == "Good"
    
    def test_rate_variant_marginal(self):
        """Test Marginal rating."""
        from tethys_system.analysis.sensitivity_rating import StabilityRater
        
        rating = StabilityRater.rate_variant(corr=0.91, mad=0.12, baseline_mean=1.0)
        assert rating == "Marginal"
    
    def test_rate_variant_poor(self):
        """Test Poor rating."""
        from tethys_system.analysis.sensitivity_rating import StabilityRater
        
        rating = StabilityRater.rate_variant(corr=0.5, mad=0.5, baseline_mean=1.0)
        assert rating == "Poor"
    
    def test_rate_dataframe(self):
        """Test rating a DataFrame."""
        from tethys_system.analysis.sensitivity_rating import StabilityRater
        
        df = pd.DataFrame({
            "variant_id": ["V1", "V2"],
            "metric_corr": [0.99, 0.85],
            "metric_mad": [0.01, 0.2],
        })
        
        result = StabilityRater.rate_dataframe(df, metrics=["metric"])
        assert "metric_rating" in result.columns
        assert result["metric_rating"].iloc[0] == "Excellent"
        assert result["metric_rating"].iloc[1] == "Poor"
    
    def test_generate_rating_summary(self):
        """Test rating summary generation."""
        from tethys_system.analysis.sensitivity_rating import StabilityRater
        
        df = pd.DataFrame({
            "variant_id": ["V1", "V2", "V3"],
            "metric_rating": ["Excellent", "Good", "Poor"],
        })
        
        summary = StabilityRater.generate_rating_summary(df, metrics=["metric"])
        assert summary["metric"]["Excellent"] == 1
        assert summary["metric"]["Good"] == 1
        assert summary["metric"]["Poor"] == 1


# =============================================================================
# Configuration JSON Tests
# =============================================================================

class TestConfigurationJSON:
    """Test that all new options can be configured via JSON."""
    
    def test_sensitivity_config_schema(self):
        """Test sensitivity config can be parsed from JSON-like dict."""
        from tethys_system.analysis.index_registry import get_indices_by_config
        
        # Simulate JSON config
        config = {
            "indices": {
                "include": ["NDSI", "ACI"],
                "use_categories": ["entropy"]
            },
            "parameter_grid": {
                "acoustic": {
                    "spectrogram.nperseg": [512, 1024, 2048]
                }
            },
            "ts_statistics": "full",
            "include_duration": True,
            "validate": True
        }
        
        # Test indices parsing
        indices = get_indices_by_config(config["indices"])
        assert "NDSI" in indices
        assert "ACI" in indices
    
    def test_ts_statistics_options(self):
        """Test ts_statistics config options are valid."""
        from tethys_system.analysis.sensitivity_computer import TS_STATISTICS_LEVELS
        
        # All JSON-configurable options
        valid_options = ["minimal", "basic", "full"]
        for opt in valid_options:
            assert opt in TS_STATISTICS_LEVELS
    
    def test_rating_thresholds_configurable(self):
        """Test rating thresholds can be accessed."""
        from tethys_system.analysis.sensitivity_rating import StabilityRater
        
        # Verify thresholds are defined
        assert "Excellent" in StabilityRater.RATINGS
        assert "Good" in StabilityRater.RATINGS
        assert "Marginal" in StabilityRater.RATINGS
        assert "Poor" in StabilityRater.RATINGS


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
