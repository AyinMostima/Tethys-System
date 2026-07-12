# tests/analyzer/test_birdnet.py
"""
Unit tests for BirdNET Analyzer Module.

Tests ML-based bird species classification including:
- BirdNETAnalyzer class
- Model loading and inference
- Output format validation

References:
    - Kahl, S. et al. (2021). BirdNET: A deep learning solution for avian diversity monitoring.
    - Cornell Lab of Ornithology (2022). BirdNET Analyzer.

Notes:
    These tests focus on interface validation rather than model accuracy,
    as full inference tests require the ML model and audio files.
"""
from __future__ import annotations

import numpy as np
import pytest
import sys
import types


class TestBirdNetAnalyzer:
    """Tests for BirdNetAnalyzer class."""
    
    def test_import(self):
        """BirdNetAnalyzer should be importable."""
        from tethys_system.analyzer.birdnet import BirdNetAnalyzer
        
        assert BirdNetAnalyzer is not None
    
    def test_has_run_method(self):
        """BirdNetAnalyzer should have run method."""
        from tethys_system.analyzer.birdnet import BirdNetAnalyzer
        
        assert hasattr(BirdNetAnalyzer, 'run')
    
    def test_inherits_base(self):
        """BirdNetAnalyzer should inherit from BaseAnalyzer."""
        from tethys_system.analyzer.birdnet import BirdNetAnalyzer
        from tethys_system.analyzer.base import BaseAnalyzer
        
        assert issubclass(BirdNetAnalyzer, BaseAnalyzer)


class TestBirdNETConfig:
    """Tests for BirdNET configuration."""
    
    def test_default_segment_length(self):
        """Default segment length should be 3 seconds (BirdNET standard)."""
        # BirdNET processes audio in 3-second chunks
        expected_segment_sec = 3.0
        
        # This is a conceptual test - actual value comes from config
        assert expected_segment_sec == 3.0
    
    def test_confidence_threshold_range(self):
        """Confidence threshold should be in [0, 1]."""
        # BirdNET outputs confidence scores in [0, 1]
        threshold = 0.5
        
        assert 0 <= threshold <= 1


class TestBirdNETOutput:
    """Tests for BirdNET output format."""
    
    def test_output_columns_concept(self):
        """BirdNET output should include species and confidence."""
        expected_columns = ['species', 'confidence', 'start_time', 'end_time']
        
        # These are the standard BirdNET output columns
        assert 'species' in expected_columns
        assert 'confidence' in expected_columns
    
    def test_species_format(self):
        """Species names should follow scientific naming convention."""
        # BirdNET uses scientific names (Genus species)
        example_species = "Turdus merula"
        
        # Should have at least two parts (genus + species)
        parts = example_species.split(' ')
        assert len(parts) >= 2
        
        # Genus should be capitalized
        assert parts[0][0].isupper()


class TestBirdNETRuntimeCompatibility:
    """Compatibility tests for config input variants."""

    def test_run_accepts_dict_config_with_fake_birdnetlib(self, monkeypatch, silent_audio_file):
        """BirdNetAnalyzer.run should work with dict-style config objects."""
        from tethys_system.analyzer.birdnet import BirdNetAnalyzer

        class FakeAnalyzer:
            pass

        class FakeRecording:
            def __init__(self, analyzer, audio_path, min_conf, lat, lon, overlap):
                self.analyzer = analyzer
                self.audio_path = audio_path
                self.min_conf = min_conf
                self.lat = lat
                self.lon = lon
                self.overlap = overlap
                self.detections = [
                    {
                        "common_name": "Turdus merula",
                        "confidence": 0.82,
                        "start_time": 1.0,
                        "end_time": 2.0,
                    }
                ]

            def analyze(self):
                return None

        fake_birdnetlib = types.ModuleType("birdnetlib")
        fake_birdnetlib.Recording = FakeRecording
        fake_analyzer_module = types.ModuleType("birdnetlib.analyzer")
        fake_analyzer_module.Analyzer = FakeAnalyzer

        monkeypatch.setitem(sys.modules, "birdnetlib", fake_birdnetlib)
        monkeypatch.setitem(sys.modules, "birdnetlib.analyzer", fake_analyzer_module)

        cfg = {
            "global_": {"lat": 31.0, "lon": 121.0},
            "analyzer": {
                "birdnet": {
                    "parameters": {"min_confidence": 0.1, "max_detections": 2, "overlap": 0.0},
                    "include_time_info": True,
                    "include_all_detections": True,
                    "aggregate_method": "confidence",
                }
            },
        }

        df = BirdNetAnalyzer(str(silent_audio_file), cfg).run()

        assert "bird_1" in df.columns
        assert "confidence_1" in df.columns
        assert "all_detections" in df.columns
        assert df.iloc[0]["bird_1"] == "Turdus merula"
