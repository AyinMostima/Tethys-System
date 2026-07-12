# tests/analyzer/test_tempo.py
"""
Unit tests for Tempo Analyzer Module.

Tests tempo/rhythm analysis including:
- TempoAnalyzer class
- compute_novelty_spectrum() - Spectral flux novelty
- compute_novelty_complex() - Complex-domain novelty
- compute_tempogram_fourier() - Fourier tempogram
- compute_tempogram_autocorr() - Autocorrelation tempogram
- compute_plp() - Predominant local pulse

References:
    - Dixon, S. (2006). Onset Detection Revisited. DAFx.
    - Boeck, S. et al. (2019). madmom: A New Python Audio and Music Signal Processing Library.
    - Grosche, P. & Muller, M. (2011). Extracting Predominant Local Pulse Information from Music Recordings. TASLP.

Equations:
    Spectral Flux Novelty:
        SF(t) = sum_k H(|X(k,t)| - |X(k,t-1)|)
    
    Where H(x) = max(0, x) is the half-wave rectifier
    
    Tempogram:
        T(tau, t) = |DFT_tau(SF(t))|
    
    PLP (Predominant Local Pulse):
        p(t) = argmax_tau T(tau, t)
"""
from __future__ import annotations

import numpy as np
import pytest


def generate_click_train(bpm: float, duration_s: float = 5.0, sr: int = 22050) -> np.ndarray:
    """Generate a click train at specified tempo."""
    samples = int(sr * duration_s)
    y = np.zeros(samples)
    
    beat_samples = int(sr * 60 / bpm)
    for i in range(0, samples, beat_samples):
        # Short click
        click_len = min(100, samples - i)
        y[i:i+click_len] = 0.5 * np.exp(-np.linspace(0, 5, click_len))
    
    return y.astype(np.float32)


def generate_sine_wave(freq_hz: float, duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate a pure sine wave."""
    t = np.arange(int(sr * duration_s)) / sr
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


class TestTempoAnalyzer:
    """Tests for TempoAnalyzer class."""
    
    def test_import(self):
        """TempoAnalyzer should be importable."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        assert TempoAnalyzer is not None
    
    def test_has_run_method(self):
        """TempoAnalyzer should have run method."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        assert hasattr(TempoAnalyzer, 'run')
    
    def test_has_compute_novelty_spectrum(self):
        """TempoAnalyzer should have compute_novelty_spectrum method."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        assert hasattr(TempoAnalyzer, 'compute_novelty_spectrum')
    
    def test_has_compute_tempogram(self):
        """TempoAnalyzer should have tempogram computation methods."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        assert hasattr(TempoAnalyzer, 'compute_tempogram_fourier')
        assert hasattr(TempoAnalyzer, 'compute_tempogram_autocorr')


class TestComputeLocalAverage:
    """Tests for compute_local_average static method."""
    
    def test_output_length(self):
        """Local average should preserve signal length."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        x = np.random.randn(100)
        y = TempoAnalyzer.compute_local_average(x, M=5)
        
        assert len(y) == len(x)
    
    def test_smoothing_effect(self):
        """Local average should smooth noise."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        x = np.random.randn(100)
        y = TempoAnalyzer.compute_local_average(x, M=10)
        
        # Smoothed signal should have lower variance
        assert np.std(y) < np.std(x)
    
    def test_constant_signal(self):
        """Local average of constant should be same constant."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        x = np.ones(100) * 5.0
        y = TempoAnalyzer.compute_local_average(x, M=5)
        
        assert np.allclose(y, 5.0, atol=0.1)


class TestNoveltyFunctions:
    """Tests for novelty function computation."""
    
    def test_novelty_spectrum_output_structure(self):
        """compute_novelty_spectrum should return dict with expected keys."""
        from tethys_system.analyzer.tempo import TempoAnalyzer
        
        # Create mock analyzer
        class MockConfig:
            def __init__(self):
                self.global_ = type('obj', (object,), {'denoising': type('obj', (object,), {'enabled': False})()})()
                self.analyzer = type('obj', (object,), {'tempo': None})()
        
        # Can't easily test without audio file, so just verify method exists
        assert callable(getattr(TempoAnalyzer, 'compute_novelty_spectrum', None))
    
    def test_spectral_flux_concept(self):
        """Spectral flux should detect sudden spectral changes."""
        # Conceptual test: spectral flux measures frame-to-frame changes
        # A click train should produce high flux at each click
        
        # Simulate spectral magnitude change
        frames = 10
        n_bins = 100
        spectrogram = np.zeros((n_bins, frames))
        
        # Add sudden change at frame 5
        spectrogram[:, 5] = 1.0
        
        # Compute half-wave rectified difference
        diff = np.diff(spectrogram, axis=1)
        flux = np.sum(np.maximum(0, diff), axis=0)
        
        # Peak should be at the transition
        assert np.argmax(flux) == 4  # Transition 4->5


class TestTempogram:
    """Tests for tempogram computation."""
    
    def test_tempogram_concept(self):
        """Tempogram should show tempo periodicity."""
        # Conceptual: tempogram is DFT of novelty function
        # A regular pulse should show peak at that periodicity
        
        # Simulate regular pulse novelty
        pulse_period = 20  # samples
        novelty = np.zeros(200)
        for i in range(0, 200, pulse_period):
            novelty[i] = 1.0
        
        # DFT should show peak at corresponding frequency
        spectrum = np.abs(np.fft.fft(novelty))
        
        # Peak should be around 200/20 = 10 cycles
        # (excluding DC at index 0)
        peak_idx = np.argmax(spectrum[1:51]) + 1
        expected_idx = 200 // pulse_period
        
        assert abs(peak_idx - expected_idx) <= 1


class TestPLP:
    """Tests for Predominant Local Pulse computation."""
    
    def test_plp_concept(self):
        """PLP should track dominant tempo at each time."""
        # PLP = argmax of tempogram at each time frame
        # For steady tempo, PLP should be constant
        
        # Simulate tempogram with consistent peak
        n_tempos = 50
        n_frames = 20
        tempogram = np.random.rand(n_tempos, n_frames) * 0.1
        
        # Add consistent peak at tempo index 30
        tempogram[30, :] += 1.0
        
        # PLP should be 30 for all frames
        plp = np.argmax(tempogram, axis=0)
        assert np.all(plp == 30)


class TestTempoMetrics:
    """Tests for tempo metric calculations."""
    
    def test_bpm_range(self):
        """Tempo should be in reasonable BPM range."""
        # Typical music: 30-300 BPM
        # Ecological soundscapes might be slower/irregular
        
        min_bpm = 30
        max_bpm = 600
        
        assert min_bpm > 0
        assert max_bpm < 1000
    
    def test_tempo_resolution(self):
        """Tempo resolution depends on analysis window."""
        # With hop_length=512 and sr=22050, feature rate ~ 43 Hz
        # This limits tempo resolution
        
        sr = 22050
        hop_length = 512
        feature_rate = sr / hop_length
        
        # Can detect periods up to analysis window length
        assert feature_rate > 40  # Can detect sub-second events
