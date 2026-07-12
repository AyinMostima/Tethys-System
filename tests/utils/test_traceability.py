# tests/utils/test_traceability.py
"""
Unit tests for Output Traceability Utilities.

Tests run_id generation, config hashing, and code version extraction
for reproducibility and provenance tracking.

Reference: Manuscript requirement for run_id, config_hash, run info.
"""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest


class TestRunIdGeneration:
    """Tests for generate_run_id function."""
    
    def test_run_id_format(self):
        """Run ID should have correct format: prefix_timestamp_uuid."""
        from tethys_system.utils.traceability import generate_run_id
        
        run_id = generate_run_id()
        
        parts = run_id.split("_")
        assert len(parts) == 4, f"Expected 4 parts (prefix_date_time_uuid), got {len(parts)}"
        assert parts[0] == "tethys"
        assert len(parts[1]) == 8  # YYYYMMDD
        assert len(parts[2]) == 6  # HHMMSS
        assert len(parts[3]) == 8  # short UUID
    
    def test_run_id_custom_prefix(self):
        """Run ID should accept custom prefix."""
        from tethys_system.utils.traceability import generate_run_id
        
        run_id = generate_run_id(prefix="test")
        
        assert run_id.startswith("test_")
    
    def test_run_id_uniqueness(self):
        """Each run ID should be unique."""
        from tethys_system.utils.traceability import generate_run_id
        
        ids = [generate_run_id() for _ in range(10)]
        
        assert len(set(ids)) == 10, "All run IDs should be unique"


class TestConfigHash:
    """Tests for compute_config_hash function."""
    
    def test_hash_determinism(self):
        """Same config should produce same hash."""
        from tethys_system.utils.traceability import compute_config_hash
        
        config = {"key": "value", "nested": {"a": 1}}
        
        hash1 = compute_config_hash(config)
        hash2 = compute_config_hash(config)
        
        assert hash1 == hash2, "Same config should produce same hash"
    
    def test_hash_different_configs(self):
        """Different configs should produce different hashes."""
        from tethys_system.utils.traceability import compute_config_hash
        
        config1 = {"key": "value1"}
        config2 = {"key": "value2"}
        
        hash1 = compute_config_hash(config1)
        hash2 = compute_config_hash(config2)
        
        assert hash1 != hash2, "Different configs should produce different hashes"
    
    def test_hash_order_independence(self):
        """Dict key order should not affect hash."""
        from tethys_system.utils.traceability import compute_config_hash
        
        config1 = {"a": 1, "b": 2}
        config2 = {"b": 2, "a": 1}
        
        hash1 = compute_config_hash(config1)
        hash2 = compute_config_hash(config2)
        
        assert hash1 == hash2, "Key order should not affect hash"
    
    def test_hash_namespace_config(self):
        """Should handle SimpleNamespace configs."""
        from tethys_system.utils.traceability import compute_config_hash
        
        config = SimpleNamespace(key="value", nested=SimpleNamespace(a=1))
        
        hash_result = compute_config_hash(config)
        
        assert len(hash_result) == 16  # sha256 truncated to 16 chars
        assert all(c in "0123456789abcdef" for c in hash_result)


class TestCodeVersion:
    """Tests for get_code_version function."""
    
    def test_version_returns_string(self):
        """Code version should return a string."""
        from tethys_system.utils.traceability import get_code_version
        
        version = get_code_version()
        
        assert isinstance(version, str)
        assert len(version) > 0
    
    def test_version_not_empty(self):
        """Code version should not be empty."""
        from tethys_system.utils.traceability import get_code_version
        
        version = get_code_version()
        
        # Should return git hash, package version, or "unknown"
        assert version in ["unknown"] or len(version) >= 5


class TestTraceabilityMetadata:
    """Tests for get_traceability_metadata function."""
    
    def test_metadata_structure(self):
        """Metadata should contain all required fields."""
        from tethys_system.utils.traceability import get_traceability_metadata
        
        meta = get_traceability_metadata()
        
        assert "run_id" in meta
        assert "config_hash" in meta
        assert "code_version" in meta
        assert "timestamp" in meta
    
    def test_metadata_with_config(self):
        """Metadata should include config hash when provided."""
        from tethys_system.utils.traceability import get_traceability_metadata
        
        config = {"test": "config"}
        meta = get_traceability_metadata(config)
        
        assert meta["config_hash"] != "none"
        assert len(meta["config_hash"]) == 16
    
    def test_metadata_without_config(self):
        """Metadata should handle missing config."""
        from tethys_system.utils.traceability import get_traceability_metadata
        
        meta = get_traceability_metadata()
        
        assert meta["config_hash"] == "none"


class TestAddTraceabilityToDF:
    """Tests for add_traceability_to_df function."""
    
    def test_adds_columns_to_dataframe(self):
        """Should add traceability columns to DataFrame."""
        import pandas as pd
        from tethys_system.utils.traceability import add_traceability_to_df
        
        df = pd.DataFrame({"data": [1, 2, 3]})
        add_traceability_to_df(df)
        
        assert "run_id" in df.columns
        assert "config_hash" in df.columns
        assert "code_version" in df.columns
        assert "timestamp" in df.columns
    
    def test_all_rows_same_metadata(self):
        """All rows should have the same traceability metadata."""
        import pandas as pd
        from tethys_system.utils.traceability import add_traceability_to_df
        
        df = pd.DataFrame({"data": [1, 2, 3]})
        add_traceability_to_df(df)
        
        # All run_ids should be the same
        assert df["run_id"].nunique() == 1
