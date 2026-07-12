# tests/core/test_pcset_backend.py
"""
Unit tests for PC-Set (Pitch Class Set) Backend Module.

Tests the core chroma/pitch class computation including:
- STFTParams configuration
- stft_power() - STFT power spectrogram
- compute_chroma() - Pitch class energy extraction
- normalize_pc_vector() - PC vector normalization
- aggregate_chroma() - Time aggregation
- rotate_pc() - Transposition

References:
    - Muller, M. (2015). Fundamentals of Music Processing. Springer.
    - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.

Equations:
    Frequency to Pitch Class:
        midi = 12 * log2(f / f_ref) + 69
        pc = midi mod 12
    
    Chroma Aggregation:
        C[pc] = sum_k S[k,t] where pc(k) = pc
"""
from __future__ import annotations

import numpy as np
import pytest


# Signal generators
def generate_sine_wave(freq_hz: float, duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate a pure sine wave."""
    t = np.arange(int(sr * duration_s)) / sr
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


def generate_a4_tone(duration_s: float = 1.0, sr: int = 22050) -> np.ndarray:
    """Generate A4 (440 Hz) - should map to pitch class 9 (A)."""
    return generate_sine_wave(440.0, duration_s, sr)


def generate_c4_tone(duration_s: float = 1.0, sr: int = 22050) -> np.ndarray:
    """Generate C4 (261.63 Hz) - should map to pitch class 0 (C)."""
    return generate_sine_wave(261.63, duration_s, sr)


class TestSTFTParams:
    """Tests for STFTParams dataclass."""
    
    def test_default_values(self):
        """STFTParams should have sensible defaults."""
        from tethys_system.core.pcset_backend import STFTParams
        
        p = STFTParams()
        
        assert p.n_fft == 4096
        assert p.hop_length == 2048
        assert p.window == "hann"
        assert p.center is False
    
    def test_custom_values(self):
        """STFTParams should accept custom values."""
        from tethys_system.core.pcset_backend import STFTParams
        
        p = STFTParams(n_fft=2048, hop_length=512, window="hamming", center=True)
        
        assert p.n_fft == 2048
        assert p.hop_length == 512
        assert p.window == "hamming"
        assert p.center is True


class TestPCSetParams:
    """Tests for PCSetParams dataclass."""
    
    def test_default_reference(self):
        """Default reference should be A4 = 440 Hz."""
        from tethys_system.core.pcset_backend import PCSetParams
        
        p = PCSetParams()
        
        assert p.f_ref == 440.0
    
    def test_frequency_limits(self):
        """Should have sensible frequency limits."""
        from tethys_system.core.pcset_backend import PCSetParams
        
        p = PCSetParams()
        
        assert p.f_min > 0
        assert p.f_min < p.f_ref


class TestStftPower:
    """Tests for stft_power function."""
    
    def test_output_shape(self):
        """Output should be (n_fft//2+1, T) and frequency array."""
        from tethys_system.core.pcset_backend import stft_power, STFTParams
        
        sr = 22050
        y = generate_sine_wave(440.0, 1.0, sr)
        p = STFTParams(n_fft=2048, hop_length=512)
        
        S, freqs = stft_power(y, sr, p)
        
        assert S.shape[0] == 2048 // 2 + 1  # n_fft // 2 + 1
        assert len(freqs) == S.shape[0]
        assert S.shape[1] > 0  # At least one frame
    
    def test_power_nonnegative(self):
        """Power spectrogram should be non-negative."""
        from tethys_system.core.pcset_backend import stft_power, STFTParams
        
        y = generate_sine_wave(440.0, 1.0)
        S, _ = stft_power(y, 22050, STFTParams())
        
        assert np.all(S >= 0)
    
    def test_power_parameter(self):
        """Power parameter should affect output magnitude."""
        from tethys_system.core.pcset_backend import stft_power, STFTParams
        
        y = generate_a4_tone(1.0)
        p = STFTParams()
        
        S1, _ = stft_power(y, 22050, p, power=1.0)
        S2, _ = stft_power(y, 22050, p, power=2.0)
        
        # Power=2 should give squared values (larger for values > 1)
        # or smaller for values < 1 - we just check they're different
        assert not np.allclose(S1, S2)


class TestComputeChroma:
    """Tests for compute_chroma function."""
    
    def test_output_shape(self):
        """Chroma should be (12, T) matrix."""
        from tethys_system.core.pcset_backend import compute_chroma, STFTParams, PCSetParams
        
        y = generate_a4_tone(1.0)
        chroma, fr = compute_chroma(y, 22050, STFTParams(), PCSetParams())
        
        assert chroma.shape[0] == 12
        assert chroma.shape[1] > 0
        assert fr > 0
    
    def test_a4_has_concentrated_energy(self):
        """A4 (440 Hz) should have concentrated chroma energy (not diffused)."""
        from tethys_system.core.pcset_backend import compute_chroma, STFTParams, PCSetParams
        
        y = generate_a4_tone(2.0)
        chroma, _ = compute_chroma(y, 22050, STFTParams(), PCSetParams())
        
        # Aggregate over time
        chroma_sum = np.sum(chroma, axis=1)
        
        # Normalize to check concentration
        if np.max(chroma_sum) > 0:
            chroma_norm = chroma_sum / np.max(chroma_sum)
        else:
            chroma_norm = chroma_sum
        
        # A pure tone should have most energy concentrated in 1-2 PCs
        # The dominant PC should have significantly more energy than average
        sorted_pc = np.sort(chroma_norm)[::-1]
        top1_ratio = sorted_pc[0] / (np.mean(sorted_pc) + 1e-12)
        
        assert top1_ratio > 2.0, f"Expected concentrated energy, got ratio {top1_ratio}"
    
    def test_nonnegative_chroma(self):
        """Chroma values should be non-negative."""
        from tethys_system.core.pcset_backend import compute_chroma, STFTParams, PCSetParams
        
        y = generate_sine_wave(440.0, 1.0)
        chroma, _ = compute_chroma(y, 22050, STFTParams(), PCSetParams())
        
        assert np.all(chroma >= 0)


class TestNormalizePCVector:
    """Tests for normalize_pc_vector function."""
    
    def test_max_normalization(self):
        """Max normalization should set max value to 1."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.array([0, 0, 0, 5, 0, 0, 0, 0, 0, 10, 0, 0], dtype=np.float64)
        v_norm = normalize_pc_vector(v, mode="max")
        
        assert abs(np.max(v_norm) - 1.0) < 1e-6
        assert v_norm[9] == 1.0  # Max was at index 9
    
    def test_l1_normalization(self):
        """L1 normalization should set sum to 1."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], dtype=np.float64)
        v_norm = normalize_pc_vector(v, mode="l1")
        
        assert abs(np.sum(v_norm) - 1.0) < 1e-6
    
    def test_zero_vector(self):
        """Zero vector should not crash."""
        from tethys_system.core.pcset_backend import normalize_pc_vector
        
        v = np.zeros(12, dtype=np.float64)
        v_norm = normalize_pc_vector(v, mode="max")
        
        # Should return zeros or some valid output
        assert len(v_norm) == 12


class TestAggregateChroma:
    """Tests for aggregate_chroma function."""
    
    def test_sum_aggregation(self):
        """Sum aggregation should sum over time axis."""
        from tethys_system.core.pcset_backend import aggregate_chroma
        
        chroma = np.ones((12, 10))  # 12 PCs, 10 frames
        agg = aggregate_chroma(chroma, agg="sum")
        
        assert agg.shape == (12,)
        assert np.allclose(agg, 10.0)  # Each PC has sum of 10
    
    def test_mean_aggregation(self):
        """Mean aggregation should average over time axis."""
        from tethys_system.core.pcset_backend import aggregate_chroma
        
        chroma = np.ones((12, 10)) * 2.0
        agg = aggregate_chroma(chroma, agg="mean")
        
        assert agg.shape == (12,)
        assert np.allclose(agg, 2.0)  # Mean is 2


class TestRotatePC:
    """Tests for rotate_pc function (transposition)."""
    
    def test_no_rotation(self):
        """Zero shift should not change vector."""
        from tethys_system.core.pcset_backend import rotate_pc
        
        v = np.arange(12, dtype=np.float64)
        v_rot = rotate_pc(v, 0)
        
        assert np.allclose(v, v_rot)
    
    def test_one_semitone_up(self):
        """Shift by 1 should rotate right by 1."""
        from tethys_system.core.pcset_backend import rotate_pc
        
        v = np.zeros(12)
        v[0] = 1.0  # C
        v_rot = rotate_pc(v, 1)
        
        # C shifted up 1 semitone -> C#/Db (index 1)
        assert v_rot[1] == 1.0
        assert v_rot[0] == 0.0
    
    def test_octave_wrap(self):
        """Shift by 12 should return to original."""
        from tethys_system.core.pcset_backend import rotate_pc
        
        v = np.random.rand(12)
        v_rot = rotate_pc(v, 12)
        
        assert np.allclose(v, v_rot)
    
    def test_negative_shift(self):
        """Negative shift should rotate left."""
        from tethys_system.core.pcset_backend import rotate_pc
        
        v = np.zeros(12)
        v[1] = 1.0  # C#
        v_rot = rotate_pc(v, -1)
        
        # C# shifted down 1 semitone -> C (index 0)
        assert v_rot[0] == 1.0
        assert v_rot[1] == 0.0
