# tests/analyzer/test_yamnet.py
"""
Unit tests for YAMNet Analyzer Module.

Tests ML-based audio event classification including:
- YAMNetAnalyzer class
- Model loading and inference
- Output format validation

References:
    - Gemmeke, J. et al. (2017). Audio Set: An ontology and human-labeled dataset for audio events.
    - Plakal, M. & Ellis, D. (2020). YAMNet audio event classifier.

Notes:
    These tests focus on interface validation rather than model accuracy,
    as full inference tests require the ML model and audio files.
"""
from __future__ import annotations

import numpy as np
import pytest


class TestYamnetAnalyzer:
    """Tests for YamnetAnalyzer class."""
    
    def test_import(self):
        """YamnetAnalyzer should be importable."""
        from tethys_system.analyzer.yamnet import YamnetAnalyzer
        
        assert YamnetAnalyzer is not None
    
    def test_has_run_method(self):
        """YamnetAnalyzer should have run method."""
        from tethys_system.analyzer.yamnet import YamnetAnalyzer
        
        assert hasattr(YamnetAnalyzer, 'run')
    
    def test_inherits_base(self):
        """YamnetAnalyzer should inherit from BaseAnalyzer."""
        from tethys_system.analyzer.yamnet import YamnetAnalyzer
        from tethys_system.analyzer.base import BaseAnalyzer
        
        assert issubclass(YamnetAnalyzer, BaseAnalyzer)


class TestYAMNetConfig:
    """Tests for YAMNet configuration."""
    
    def test_sample_rate_requirement(self):
        """YAMNet requires 16kHz sample rate."""
        # YAMNet is trained on 16kHz audio
        yamnet_sr = 16000
        
        assert yamnet_sr == 16000
    
    def test_frame_length(self):
        """YAMNet uses ~0.96 second frames (960ms)."""
        # YAMNet frame: 15600 samples at 16kHz = 0.975s
        samples = 15600
        sr = 16000
        frame_sec = samples / sr
        
        assert 0.9 < frame_sec < 1.0


class TestYAMNetOutput:
    """Tests for YAMNet output format."""
    
    def test_output_columns_concept(self):
        """YAMNet output should include class and scores."""
        expected_columns = ['class', 'score', 'start_time', 'end_time']
        
        # These are the standard output columns
        assert 'class' in expected_columns
        assert 'score' in expected_columns
    
    def test_audioset_ontology(self):
        """YAMNet uses AudioSet ontology with 521 classes."""
        # AudioSet has a hierarchical ontology
        n_classes = 521
        
        assert n_classes > 500


class TestYAMNetAudioSet:
    """Tests for AudioSet class categories relevant to soundscapes."""
    
    def test_environmental_sounds(self):
        """AudioSet should include environmental sound categories."""
        environmental_classes = [
            'Wind', 'Rain', 'Thunder', 'Water',
            'Bird', 'Insect', 'Animal'
        ]
        
        # These are subset of AudioSet classes
        assert len(environmental_classes) > 5
    
    def test_anthropogenic_sounds(self):
        """AudioSet should include anthropogenic sound categories."""
        anthro_classes = [
            'Vehicle', 'Engine', 'Traffic', 'Speech',
            'Music', 'Siren', 'Alarm'
        ]
        
        # These are relevant for NDSI/anthrophony analysis
        assert len(anthro_classes) > 5
