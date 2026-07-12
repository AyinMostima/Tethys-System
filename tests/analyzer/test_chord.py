# tests/analyzer/test_chord.py
"""
Unit tests for Chord Analyzer Module.

Tests chord recognition functionality including:
- parse_chord_label() - Chord label parsing
- generate_chord_templates() - Harmonic template generation
- highpass_filter() / lowpass_filter() - Audio filtering
- ChordAnalyzer integration

References:
    - Harte et al. (2005) - Symbolic Representation of Musical Chords
    - Fujishima (1999) - Realtime Chord Recognition of Musical Sound

Equations:
    Chord Template:
        Major: [1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0] (root, M3, P5)
        Minor: [1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0] (root, m3, P5)
    
    Chord Similarity:
        sim(c, t) = c . t / (||c|| * ||t||)
"""
from __future__ import annotations

import numpy as np
import pytest


class TestParseChordLabel:
    """Tests for parse_chord_label function."""
    
    def test_major_chord(self):
        """C major should return (0, 'major')."""
        from tethys_system.analyzer.chord import parse_chord_label
        
        root, quality = parse_chord_label("C")
        
        assert root == 0
        assert quality == "major"
    
    def test_minor_chord(self):
        """Am should return (9, 'minor')."""
        from tethys_system.analyzer.chord import parse_chord_label
        
        root, quality = parse_chord_label("Am")
        
        assert root == 9
        assert quality == "minor"
    
    def test_sharp_major(self):
        """F# should return (6, 'major')."""
        from tethys_system.analyzer.chord import parse_chord_label
        
        root, quality = parse_chord_label("F#")
        
        assert root == 6
        assert quality == "major"
    
    def test_sharp_minor(self):
        """C#m should return (1, 'minor')."""
        from tethys_system.analyzer.chord import parse_chord_label
        
        root, quality = parse_chord_label("C#m")
        
        assert root == 1
        assert quality == "minor"
    
    def test_all_major_roots(self):
        """All 12 major chords should parse correctly."""
        from tethys_system.analyzer.chord import parse_chord_label, CHROMA_LABELS
        
        for i, label in enumerate(CHROMA_LABELS):
            root, quality = parse_chord_label(label)
            assert root == i
            assert quality == "major"


class TestGenerateChordTemplates:
    """Tests for generate_chord_templates function."""
    
    def test_template_shape(self):
        """Should return (12, 24) matrix for 24 chords (12 major + 12 minor)."""
        from tethys_system.analyzer.chord import generate_chord_templates
        
        templates = generate_chord_templates()
        
        assert templates.shape == (12, 24)
    
    def test_template_with_nonchord(self):
        """With nonchord=True, should return (12, 25) matrix."""
        from tethys_system.analyzer.chord import generate_chord_templates
        
        templates = generate_chord_templates(nonchord=True)
        
        assert templates.shape == (12, 25)
    
    def test_template_nonnegative(self):
        """Template values should be non-negative."""
        from tethys_system.analyzer.chord import generate_chord_templates
        
        templates = generate_chord_templates()
        
        assert np.all(templates >= 0)
    
    def test_template_normalized(self):
        """Each template column should be L2 normalized."""
        from tethys_system.analyzer.chord import generate_chord_templates
        
        templates = generate_chord_templates()
        
        # Each column should have L2 norm = 1
        col_norms = np.linalg.norm(templates, axis=0)
        assert np.allclose(col_norms, 1.0, atol=1e-6)
    
    def test_harmonic_decay_parameter(self):
        """Different 'a' values should give different templates."""
        from tethys_system.analyzer.chord import generate_chord_templates
        
        t1 = generate_chord_templates(a=0.8)
        t2 = generate_chord_templates(a=0.95)
        
        # Different decay should give different templates
        assert not np.allclose(t1, t2)
    
    def test_major_minor_different(self):
        """C major (column 0) and C minor (column 12) should be different."""
        from tethys_system.analyzer.chord import generate_chord_templates
        
        templates = generate_chord_templates()
        
        # C major is column 0, C minor is column 12
        assert not np.allclose(templates[:, 0], templates[:, 12])


class TestFilters:
    """Tests for highpass_filter and lowpass_filter functions."""
    
    def test_highpass_output_length(self):
        """Highpass filter should preserve signal length."""
        from tethys_system.analyzer.chord import highpass_filter
        
        x = np.random.randn(1000)
        y = highpass_filter(x, cutoff=100, fs=22050)
        
        assert len(y) == len(x)
    
    def test_lowpass_output_length(self):
        """Lowpass filter should preserve signal length."""
        from tethys_system.analyzer.chord import lowpass_filter
        
        x = np.random.randn(1000)
        y = lowpass_filter(x, cutoff=5000, fs=22050)
        
        assert len(y) == len(x)
    
    def test_highpass_removes_dc(self):
        """Highpass filter should remove DC component."""
        from tethys_system.analyzer.chord import highpass_filter
        
        # Signal with DC offset
        x = np.ones(1000) + 0.1 * np.random.randn(1000)
        y = highpass_filter(x, cutoff=10, fs=22050)
        
        # DC should be reduced
        assert abs(np.mean(y)) < abs(np.mean(x))
    
    def test_lowpass_smooths_signal(self):
        """Lowpass filter should smooth high-frequency content."""
        from tethys_system.analyzer.chord import lowpass_filter
        
        # High-frequency noise
        fs = 22050
        t = np.arange(1000) / fs
        x = np.sin(2 * np.pi * 10000 * t)  # 10kHz
        y = lowpass_filter(x, cutoff=100, fs=fs)
        
        # High frequency should be attenuated
        assert np.std(y) < np.std(x)


class TestChordAnalyzer:
    """Tests for ChordAnalyzer class."""
    
    def test_import(self):
        """ChordAnalyzer should be importable."""
        from tethys_system.analyzer.chord import ChordAnalyzer
        
        assert ChordAnalyzer is not None
    
    def test_inherits_base(self):
        """ChordAnalyzer should inherit from BaseAnalyzer."""
        from tethys_system.analyzer.chord import ChordAnalyzer
        from tethys_system.analyzer.base import BaseAnalyzer
        
        assert issubclass(ChordAnalyzer, BaseAnalyzer)


class TestCalculateStatistics:
    """Tests for ChordAnalyzer._calculate_statistics method (v2.0 feature)."""
    
    def test_empty_sequence(self):
        """Empty chord sequence should return empty dict."""
        from tethys_system.analyzer.chord import ChordAnalyzer
        
        analyzer = ChordAnalyzer.__new__(ChordAnalyzer)
        result = analyzer._calculate_statistics(
            chord_indices=np.array([]),
            duration_sec=1.0,
            hop_length=2048,
            sample_rate=22050
        )
        
        assert result == {}
    
    def test_single_chord(self):
        """Single chord repeated should have zero entropy."""
        from tethys_system.analyzer.chord import ChordAnalyzer
        
        analyzer = ChordAnalyzer.__new__(ChordAnalyzer)
        # All frames are chord index 0 (C major)
        chord_indices = np.zeros(100, dtype=int)
        result = analyzer._calculate_statistics(
            chord_indices=chord_indices,
            duration_sec=10.0,
            hop_length=2048,
            sample_rate=22050
        )
        
        assert 'change_rate_hz' in result
        assert result['change_rate_hz'] == 0.0  # No changes
        assert result['harmonic_entropy'] == 0.0  # Single chord
        assert result['dominant_chord'] == 'C'
        assert result['dominant_ratio'] == 1.0
        assert result['overall_quality'] == 'Major'
    
    def test_alternating_chords(self):
        """Alternating chords should have high change rate."""
        from tethys_system.analyzer.chord import ChordAnalyzer
        
        analyzer = ChordAnalyzer.__new__(ChordAnalyzer)
        # Alternating between chord 0 and 12 (C major and C minor)
        chord_indices = np.tile([0, 12], 50)
        result = analyzer._calculate_statistics(
            chord_indices=chord_indices,
            duration_sec=10.0,
            hop_length=2048,
            sample_rate=22050
        )
        
        assert result['change_rate_hz'] > 0  # Many changes
        assert result['harmonic_entropy'] > 0  # Two chords => positive entropy
    
    def test_major_dominant(self):
        """Majority major chords should yield Major overall quality."""
        from tethys_system.analyzer.chord import ChordAnalyzer
        
        analyzer = ChordAnalyzer.__new__(ChordAnalyzer)
        # 80 frames of C major (0), 20 frames of A minor (21)
        chord_indices = np.array([0]*80 + [21]*20)
        result = analyzer._calculate_statistics(
            chord_indices=chord_indices,
            duration_sec=10.0,
            hop_length=2048,
            sample_rate=22050
        )
        
        assert result['overall_quality'] == 'Major'
    
    def test_minor_dominant(self):
        """Majority minor chords should yield Minor overall quality."""
        from tethys_system.analyzer.chord import ChordAnalyzer
        
        analyzer = ChordAnalyzer.__new__(ChordAnalyzer)
        # 80 frames of A minor (21), 20 frames of C major (0)
        chord_indices = np.array([21]*80 + [0]*20)
        result = analyzer._calculate_statistics(
            chord_indices=chord_indices,
            duration_sec=10.0,
            hop_length=2048,
            sample_rate=22050
        )
        
        assert result['overall_quality'] == 'Minor'

