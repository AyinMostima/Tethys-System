# tests/core/test_temporal_event.py
"""
Unit tests for Temporal Event Analysis Module.

Tests the core T (Eventfulness) metric computation including:
- spectral_flux_novelty() - Spectral flux onset detection
- pick_peaks() - Peak detection with adaptive threshold
- event_density() - Events per second calculation
- envelope_features() - Hilbert envelope for negative control

References:
    - Muller, M. (2015). Fundamentals of Music Processing. Springer.
    - Bello, J. P. et al. (2005). A Tutorial on Onset Detection in Music Signals.
    - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.

Equations:
    Spectral Flux Novelty:
        S[k,t] = |STFT(x)|^2  (power spectrogram)
        S_log[k,t] = log(1 + gamma * S[k,t])  (log compression)
        dS[k,t] = S_log[k,t] - S_log[k,t-1]  (temporal difference)
        dS_hw[k,t] = max(0, dS[k,t])  (half-wave rectification)
        nov[t] = sum_k dS_hw[k,t]  (sum over frequency)
    
    Event Density:
        T = N_peaks / duration_sec  (events per second)
"""
from __future__ import annotations

import numpy as np
import pytest


# Signal generators for testing
def generate_sine_wave(freq_hz: float, duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate a pure sine wave."""
    t = np.arange(int(sr * duration_s)) / sr
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


def generate_pulse_train(rate_hz: float, duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate clicks at regular intervals."""
    n_samples = int(sr * duration_s)
    samples_per_pulse = int(sr / rate_hz)
    y = np.zeros(n_samples, dtype=np.float32)
    for i in range(0, n_samples, samples_per_pulse):
        end = min(i + 50, n_samples)
        y[i:end] = 1.0
    return y


def generate_silence(duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate silence (zeros)."""
    return np.zeros(int(sr * duration_s), dtype=np.float32)


def generate_white_noise(duration_s: float, sr: int = 22050, seed: int = 42) -> np.ndarray:
    """Generate white noise."""
    rng = np.random.default_rng(seed)
    return (0.3 * rng.standard_normal(int(sr * duration_s))).astype(np.float32)


class TestNoveltyParams:
    """Tests for NoveltyParams dataclass."""
    
    def test_default_values(self):
        """NoveltyParams should have sensible defaults."""
        from tethys_system.core.temporal_event import NoveltyParams
        
        p = NoveltyParams()
        
        assert p.power == 2.0
        assert p.log_gamma == 10.0
        assert p.smooth_frames == 3
        assert p.normalize is True
    
    def test_custom_values(self):
        """NoveltyParams should accept custom values."""
        from tethys_system.core.temporal_event import NoveltyParams
        from tethys_system.core.pcset_backend import STFTParams
        
        stft = STFTParams(n_fft=4096, hop_length=512)
        p = NoveltyParams(stft=stft, power=1.0, log_gamma=100.0)
        
        assert p.stft.n_fft == 4096
        assert p.power == 1.0
        assert p.log_gamma == 100.0


class TestPeakPickingParams:
    """Tests for PeakPickingParams dataclass."""
    
    def test_default_height_method(self):
        """Default height method should be 'mean'."""
        from tethys_system.core.temporal_event import PeakPickingParams
        
        pp = PeakPickingParams()
        
        assert pp.height_method == "mean"
    
    def test_all_height_methods(self):
        """All height methods should be valid."""
        from tethys_system.core.temporal_event import PeakPickingParams
        
        for method in ["mean", "median", "p75", "mad", "fixed"]:
            pp = PeakPickingParams(height_method=method)
            assert pp.height_method == method


class TestSpectralFluxNovelty:
    """
    Tests for spectral_flux_novelty function.
    
    Reference: Muller (2015) Section 6.1.2 - Spectral-Based Novelty
    """
    
    def test_output_shape(self):
        """Output should be 1D array with feature_rate."""
        from tethys_system.core.temporal_event import spectral_flux_novelty, NoveltyParams
        
        y = generate_sine_wave(440.0, 2.0)
        nov, fr = spectral_flux_novelty(y, 22050, NoveltyParams())
        
        assert isinstance(nov, np.ndarray)
        assert nov.ndim == 1
        assert len(nov) > 0
        assert fr > 0
    
    def test_normalized_range(self):
        """With normalize=True, output should be in [0, 1]."""
        from tethys_system.core.temporal_event import spectral_flux_novelty, NoveltyParams
        
        y = generate_pulse_train(4.0, 5.0)
        nov, _ = spectral_flux_novelty(y, 22050, NoveltyParams(normalize=True))
        
        assert np.min(nov) >= 0.0
        assert np.max(nov) <= 1.0
    
    def test_silence_low_novelty(self):
        """Silence should have very low novelty values."""
        from tethys_system.core.temporal_event import spectral_flux_novelty, NoveltyParams
        
        y = generate_silence(2.0)
        nov, _ = spectral_flux_novelty(y, 22050, NoveltyParams())
        
        # Silence should have minimal novelty
        assert np.max(nov) < 0.01 or np.all(nov == 0)
    
    def test_pulse_train_periodic_peaks(self):
        """Pulse train should create periodic novelty peaks."""
        from tethys_system.core.temporal_event import spectral_flux_novelty, NoveltyParams
        
        y = generate_pulse_train(4.0, 5.0)
        nov, fr = spectral_flux_novelty(y, 22050, NoveltyParams(normalize=False))
        
        # Find peaks in novelty
        from scipy.signal import find_peaks
        peaks, _ = find_peaks(nov, height=np.mean(nov))
        
        # Should have roughly 4 Hz * 5 s = 20 peaks (with tolerance)
        assert 10 <= len(peaks) <= 30
    
    def test_feature_rate_calculation(self):
        """Feature rate should equal sr / hop_length."""
        from tethys_system.core.temporal_event import spectral_flux_novelty, NoveltyParams
        from tethys_system.core.pcset_backend import STFTParams
        
        sr = 22050
        hop_length = 512
        stft = STFTParams(hop_length=hop_length)
        p = NoveltyParams(stft=stft)
        
        y = generate_sine_wave(440.0, 1.0, sr)
        _, fr = spectral_flux_novelty(y, sr, p)
        
        expected_fr = sr / hop_length
        assert abs(fr - expected_fr) < 0.1


class TestHeightFunction:
    """Tests for _height threshold computation."""
    
    def test_mean_height(self):
        """Mean method should return array mean."""
        from tethys_system.core.temporal_event import _height
        
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        h = _height(x, "mean", None)
        
        assert abs(h - 3.0) < 1e-6
    
    def test_median_height(self):
        """Median method should return array median."""
        from tethys_system.core.temporal_event import _height
        
        x = np.array([1.0, 2.0, 100.0, 4.0, 5.0])
        h = _height(x, "median", None)
        
        assert abs(h - 4.0) < 1e-6
    
    def test_mad_height(self):
        """MAD method should return median + 3*MAD."""
        from tethys_system.core.temporal_event import _height
        
        x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        h = _height(x, "mad", None)
        
        # median = 3.0, MAD = median(|x - median|) = median([2,1,0,1,2]) = 1.0
        # height = 3.0 + 3.0 * 1.0 = 6.0
        assert abs(h - 6.0) < 1e-6
    
    def test_fixed_height(self):
        """Fixed method should return the specified value."""
        from tethys_system.core.temporal_event import _height
        
        h = _height(np.array([1, 2, 3]), "fixed", 0.5)
        
        assert abs(h - 0.5) < 1e-6
    
    def test_fixed_requires_value(self):
        """Fixed method should raise if no value provided."""
        from tethys_system.core.temporal_event import _height
        
        with pytest.raises(ValueError, match="height_fixed required"):
            _height(np.array([1, 2, 3]), "fixed", None)
    
    def test_invalid_method(self):
        """Invalid method should raise ValueError."""
        from tethys_system.core.temporal_event import _height
        
        with pytest.raises(ValueError, match="Unknown height_method"):
            _height(np.array([1, 2, 3]), "invalid", None)


class TestPickPeaks:
    """Tests for pick_peaks function using librosa.util.peak_pick."""
    
    def test_no_peaks_in_constant(self):
        """Constant signal should have no peaks."""
        from tethys_system.core.temporal_event import pick_peaks, PeakPickingParams
        
        nov = np.ones(100)
        peaks = pick_peaks(nov, 100.0, PeakPickingParams())
        
        assert len(peaks) == 0
    
    def test_single_peak(self):
        """Single spike should be detected as one peak."""
        from tethys_system.core.temporal_event import pick_peaks, PeakPickingParams
        
        nov = np.zeros(100)
        nov[50] = 1.0
        
        peaks = pick_peaks(nov, 100.0, PeakPickingParams(height_method="mean"))
        
        assert len(peaks) == 1
        assert peaks[0] == 50
    
    def test_min_distance_enforced(self):
        """Peaks closer than min_distance should be filtered."""
        from tethys_system.core.temporal_event import pick_peaks, PeakPickingParams
        
        nov = np.zeros(100)
        # Two peaks very close together
        nov[25] = 1.0
        nov[27] = 0.9
        # One peak far away
        nov[75] = 1.0
        
        # With 0.5s min distance at 100Hz = 50 frames
        pp = PeakPickingParams(min_distance_sec=0.5, height_method="mean")
        peaks = pick_peaks(nov, 100.0, pp)
        
        # Should get at most 2 peaks (25 and 75, or 27 and 75)
        assert len(peaks) <= 2


class TestEventDensity:
    """Tests for event_density function."""
    
    def test_density_calculation(self):
        """Event density should be N_peaks / duration."""
        from tethys_system.core.temporal_event import event_density
        
        peaks = np.array([10, 30, 50, 70, 90])  # 5 peaks
        duration = 2.0  # 2 seconds
        
        density = event_density(peaks, duration)
        
        # 5 peaks / 2 seconds = 2.5 events/s
        assert abs(density - 2.5) < 1e-6
    
    def test_zero_peaks(self):
        """Zero peaks should give zero density."""
        from tethys_system.core.temporal_event import event_density
        
        peaks = np.array([])
        density = event_density(peaks, 2.0)
        
        assert density == 0.0
    
    def test_zero_duration_handled(self):
        """Zero duration should not crash (return nan or inf)."""
        from tethys_system.core.temporal_event import event_density
        
        peaks = np.array([1, 2, 3])
        density = event_density(peaks, 0.0)
        
        # Should be inf or nan, not crash
        assert np.isinf(density) or np.isnan(density)


class TestNoveltyEnergy:
    """Tests for novelty_energy function."""
    
    def test_l1_energy(self):
        """Power=1 should give L1 norm / duration."""
        from tethys_system.core.temporal_event import novelty_energy
        
        nov = np.array([0.1, 0.2, 0.3, 0.2, 0.1])
        duration = 1.0
        
        energy = novelty_energy(nov, duration, power=1.0)
        
        # L1 = sum = 0.9, divided by duration = 0.9
        assert abs(energy - 0.9) < 1e-6
    
    def test_l2_energy(self):
        """Power=2 should give L2^2 sum / duration."""
        from tethys_system.core.temporal_event import novelty_energy
        
        nov = np.array([1.0, 0.0, 1.0])
        duration = 1.0
        
        energy = novelty_energy(nov, duration, power=2.0)
        
        # L2^2 = 1 + 0 + 1 = 2
        assert abs(energy - 2.0) < 1e-6


class TestEnvelopeFeatures:
    """Tests for envelope_features (Hilbert envelope)."""
    
    def test_output_types(self):
        """Should return (std, cv) as floats."""
        from tethys_system.core.temporal_event import envelope_features
        
        y = generate_sine_wave(440.0, 1.0)
        std, cv = envelope_features(y)
        
        assert isinstance(std, float)
        assert isinstance(cv, float)
    
    def test_silence_low_std(self):
        """Silence should have near-zero envelope std."""
        from tethys_system.core.temporal_event import envelope_features
        
        y = generate_silence(1.0)
        std, cv = envelope_features(y)
        
        assert std < 1e-6
    
    def test_sine_wave_stable_envelope(self):
        """Pure sine should have low envelope variability."""
        from tethys_system.core.temporal_event import envelope_features
        
        y = generate_sine_wave(440.0, 1.0)
        std, cv = envelope_features(y)
        
        # Pure sine has constant envelope, so std should be low relative to mean
        assert cv < 1.0  # CV < 100%
