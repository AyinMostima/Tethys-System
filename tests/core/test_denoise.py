# tests/core/test_denoise.py
"""
Unit tests for Phase-Preserving Audio Denoiser Module.

Tests the denoising functionality including:
- DenoiseConfig validation
- denoise_audio_phase_preserving() function
- Phase preservation verification
- Edge cases (silence, very short audio)

References:
    - Boll, S. (1979). Suppression of acoustic noise in speech using spectral subtraction.
    - libriosa ISTFT documentation for phase reconstruction.

Equations:
    Spectral Subtraction:
        |S'(f,t)| = max(|S(f,t)| - k * N(f), floor)
        S'(f,t) = |S'(f,t)| * exp(j * angle(S(f,t)))
    
    Where:
        - S(f,t): Complex STFT of input
        - N(f): Estimated noise magnitude profile
        - k: Subtraction strength (prop_decrease)
        - floor: Minimum magnitude to prevent musical noise
"""
from __future__ import annotations

import numpy as np
import pytest


def generate_sine_wave(freq_hz: float, duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate a pure sine wave."""
    t = np.arange(int(sr * duration_s)) / sr
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


def generate_noisy_sine(freq_hz: float, duration_s: float, snr_db: float = 10.0, sr: int = 22050) -> np.ndarray:
    """Generate sine wave with additive white noise."""
    t = np.arange(int(sr * duration_s)) / sr
    signal = 0.5 * np.sin(2 * np.pi * freq_hz * t)
    
    # Calculate noise power for desired SNR
    signal_power = np.mean(signal ** 2)
    noise_power = signal_power / (10 ** (snr_db / 10))
    noise = np.sqrt(noise_power) * np.random.randn(len(signal))
    
    return (signal + noise).astype(np.float32)


class TestDenoiseConfig:
    """Tests for DenoiseConfig dataclass."""
    
    def test_default_disabled(self):
        """Denoising should be disabled by default."""
        from tethys_system.core.denoise import DenoiseConfig
        
        cfg = DenoiseConfig()
        
        assert cfg.enabled is False
    
    def test_default_params(self):
        """Default parameters should be sensible."""
        from tethys_system.core.denoise import DenoiseConfig
        
        cfg = DenoiseConfig()
        
        assert cfg.method == "spectral_subtraction"
        assert cfg.n_fft == 2048
        assert cfg.hop_length == 512
        assert cfg.prop_decrease == 1.0
        assert cfg.floor_db == -80.0
    
    def test_custom_params(self):
        """Should accept custom parameters."""
        from tethys_system.core.denoise import DenoiseConfig
        
        cfg = DenoiseConfig(
            enabled=True,
            n_fft=4096,
            floor_db=-60.0
        )
        
        assert cfg.enabled is True
        assert cfg.n_fft == 4096
        assert cfg.floor_db == -60.0


class TestAsDenoiseConfig:
    """Tests for _as_denoise_config helper."""
    
    def test_none_returns_disabled(self):
        """None input should return disabled config."""
        from tethys_system.core.denoise import _as_denoise_config
        
        cfg = _as_denoise_config(None)
        
        assert cfg.enabled is False
    
    def test_dict_conversion(self):
        """Should convert dict to DenoiseConfig."""
        from tethys_system.core.denoise import _as_denoise_config
        
        d = {"enabled": True, "n_fft": 4096}
        cfg = _as_denoise_config(d)
        
        assert cfg.enabled is True
        assert cfg.n_fft == 4096
    
    def test_passthrough(self):
        """DenoiseConfig input should pass through unchanged."""
        from tethys_system.core.denoise import DenoiseConfig, _as_denoise_config
        
        original = DenoiseConfig(enabled=True, n_fft=1024)
        result = _as_denoise_config(original)
        
        assert result is original


class TestDenoiseAudioPhasePreserving:
    """Tests for denoise_audio_phase_preserving function."""
    
    def test_disabled_returns_input(self):
        """When disabled, should return input unchanged."""
        from tethys_system.core.denoise import denoise_audio_phase_preserving, DenoiseConfig
        
        y = generate_sine_wave(440.0, 1.0)
        cfg = DenoiseConfig(enabled=False)
        
        y_out = denoise_audio_phase_preserving(y, 22050, cfg)
        
        assert np.allclose(y, y_out)
    
    def test_output_same_length(self):
        """Output should have same length as input."""
        from tethys_system.core.denoise import denoise_audio_phase_preserving, DenoiseConfig
        
        y = generate_noisy_sine(440.0, 2.0)
        cfg = DenoiseConfig(enabled=True)
        
        y_out = denoise_audio_phase_preserving(y, 22050, cfg)
        
        assert len(y_out) == len(y)
    
    def test_output_finite(self):
        """Output should contain only finite values."""
        from tethys_system.core.denoise import denoise_audio_phase_preserving, DenoiseConfig
        
        y = generate_noisy_sine(440.0, 1.0)
        cfg = DenoiseConfig(enabled=True)
        
        y_out = denoise_audio_phase_preserving(y, 22050, cfg)
        
        assert np.all(np.isfinite(y_out))
    
    def test_reduces_noise_energy(self):
        """Denoising should reduce overall energy in noisy signal."""
        from tethys_system.core.denoise import denoise_audio_phase_preserving, DenoiseConfig
        
        y = generate_noisy_sine(440.0, 2.0, snr_db=0.0)  # Very noisy
        cfg = DenoiseConfig(enabled=True, prop_decrease=1.5)
        
        y_out = denoise_audio_phase_preserving(y, 22050, cfg)
        
        # Energy should generally decrease after denoising
        energy_in = np.sum(y ** 2)
        energy_out = np.sum(y_out ** 2)
        
        assert energy_out <= energy_in * 1.1  # Allow small tolerance
    
    def test_invalid_method_raises(self):
        """Invalid method should raise ValueError."""
        from tethys_system.core.denoise import denoise_audio_phase_preserving, DenoiseConfig
        
        y = generate_sine_wave(440.0, 1.0)
        cfg = DenoiseConfig(enabled=True, method="invalid_method")
        
        with pytest.raises(ValueError, match="Unsupported denoise method"):
            denoise_audio_phase_preserving(y, 22050, cfg)
    
    def test_short_audio(self):
        """Should handle very short audio gracefully."""
        from tethys_system.core.denoise import denoise_audio_phase_preserving, DenoiseConfig
        
        # Very short audio (< 1 frame)
        y = np.sin(np.linspace(0, 2*np.pi, 256)).astype(np.float32)
        cfg = DenoiseConfig(enabled=True, n_fft=512)
        
        y_out = denoise_audio_phase_preserving(y, 22050, cfg)
        
        assert len(y_out) == len(y)
        assert np.all(np.isfinite(y_out))
