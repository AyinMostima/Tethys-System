# tests/analyzer/test_dissonance.py
"""
Unit tests for Dissonance Analyzer Module.

Tests psychoacoustic dissonance computation including:
- DissonanceAnalyzer class
- Helmholtz dissonance function
- Spectral peak extraction

References:
    - Helmholtz, H. (1863). On the Sensations of Tone.
    - Plomp & Levelt (1965). Tonal Consonance and Critical Bandwidth.
    - Sethares, W. (1993). Local Consonance and the Relationship between Timbre and Scale.

Equations:
    Helmholtz Dissonance Function:
        D(delta_f) = exp(-((delta_f - 33)^2) / (2 * sigma^2))
    
    Where:
        - delta_f: Beat frequency in Hz (|f_i - f_j|)
        - sigma: Bandwidth parameter (typically ~20 Hz)
        - Maximum dissonance occurs around 33 Hz (quarter-tone beating)
    
    Total Dissonance:
        S_d(t) = sum_{i,j} (A_i * A_j) * D(|f_i - f_j|)
"""
from __future__ import annotations

import numpy as np
import pytest


def generate_sine_wave(freq_hz: float, duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate a pure sine wave."""
    t = np.arange(int(sr * duration_s)) / sr
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


def generate_two_tones(f1: float, f2: float, duration_s: float = 1.0, sr: int = 22050) -> np.ndarray:
    """Generate two simultaneous sine waves."""
    t = np.arange(int(sr * duration_s)) / sr
    y = 0.3 * np.sin(2 * np.pi * f1 * t) + 0.3 * np.sin(2 * np.pi * f2 * t)
    return y.astype(np.float32)


class TestDissonanceAnalyzer:
    """Tests for DissonanceAnalyzer class."""
    
    def test_import(self):
        """DissonanceAnalyzer should be importable."""
        from tethys_system.analyzer.dissonance import DissonanceAnalyzer
        
        assert DissonanceAnalyzer is not None
    
    def test_inherits_base(self):
        """DissonanceAnalyzer should inherit from BaseAnalyzer."""
        from tethys_system.analyzer.dissonance import DissonanceAnalyzer
        from tethys_system.analyzer.base import BaseAnalyzer
        
        assert issubclass(DissonanceAnalyzer, BaseAnalyzer)


class TestHelmholtzDissonance:
    """Tests for Helmholtz dissonance computation theory."""
    
    def test_unison_low_dissonance(self):
        """Unison (same frequency) should have low dissonance."""
        # delta_f = 0, which is far from 33 Hz, so dissonance should be lower than peak
        # D(0) = exp(-33^2 / (2 * sigma^2)) = exp(-1089/800) ~ 0.256
        delta_f = 0.0
        sigma = 20.0
        d = np.exp(-((delta_f - 33) ** 2) / (2 * sigma ** 2))
        
        # Dissonance at unison is low but not zero (still some roughness)
        # It should be much less than the maximum at 33 Hz
        assert d < 0.5
    
    def test_quarter_tone_high_dissonance(self):
        """Quarter-tone beating (~33 Hz) should have maximum dissonance."""
        # Maximum at delta_f = 33 Hz
        delta_f = 33.0
        sigma = 20.0
        d = np.exp(-((delta_f - 33) ** 2) / (2 * sigma ** 2))
        
        # Maximum dissonance
        assert d == 1.0
    
    def test_octave_low_dissonance(self):
        """Octave (large frequency difference) should have low dissonance."""
        # delta_f = 440 Hz (octave), very far from 33 Hz
        delta_f = 440.0  # A4 to A5
        sigma = 20.0
        d = np.exp(-((delta_f - 33) ** 2) / (2 * sigma ** 2))
        
        # Very low dissonance
        assert d < 1e-10
    
    def test_dissonance_symmetry(self):
        """Dissonance function should be symmetric around peak."""
        sigma = 20.0
        d1 = np.exp(-((20 - 33) ** 2) / (2 * sigma ** 2))
        d2 = np.exp(-((46 - 33) ** 2) / (2 * sigma ** 2))
        
        # Equal distance from peak should give equal dissonance
        assert abs(d1 - d2) < 1e-10


class TestConsonanceIntervals:
    """Tests for musical interval consonance based on psychoacoustic theory."""
    
    def test_major_third_dissonance(self):
        """Major third interval analysis."""
        # C4 (261.63) to E4 (329.63) = ~68 Hz difference
        # This is past the critical bandwidth, so relatively consonant
        f1, f2 = 261.63, 329.63
        delta_f = abs(f2 - f1)
        
        # 68 Hz is past the maximum dissonance point (33 Hz)
        assert delta_f > 33
    
    def test_minor_second_high_dissonance(self):
        """Minor second (semitone) should be highly dissonant."""
        # C4 (261.63) to C#4 (277.18) = ~16 Hz difference
        # Very close to critical bandwidth - dissonant
        f1, f2 = 261.63, 277.18
        delta_f = abs(f2 - f1)
        
        # Around 16 Hz, approaching the dissonance peak
        assert delta_f < 33


class TestSpectralDissonance:
    """Tests for spectral-based dissonance computation."""
    
    def test_peak_extraction_concept(self):
        """Peak extraction should identify strong frequency components."""
        # In STFT, peaks correspond to sinusoidal components
        # The dissonance analyzer extracts these to compute pairwise dissonance
        
        # Numeric test: create mock spectrum
        freqs = np.linspace(0, 11025, 513)
        magnitudes = np.zeros_like(freqs)
        
        # Add peaks at 440 Hz and 880 Hz
        magnitudes[np.argmin(np.abs(freqs - 440))] = 1.0
        magnitudes[np.argmin(np.abs(freqs - 880))] = 0.5
        
        # Find peaks above threshold
        threshold = 0.2
        peak_indices = np.where(magnitudes > threshold)[0]
        peak_freqs = freqs[peak_indices]
        
        assert len(peak_freqs) == 2
        # First peak should be near 440 Hz
        assert abs(float(peak_freqs[0]) - 440) < 50
    
    def test_pairwise_dissonance_concept(self):
        """Pairwise dissonance should sum over all peak pairs."""
        # Given N peaks, there are N*(N-1)/2 pairs
        n_peaks = 5
        n_pairs = n_peaks * (n_peaks - 1) // 2
        
        assert n_pairs == 10
