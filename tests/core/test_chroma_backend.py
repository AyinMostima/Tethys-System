# tests/core/test_chroma_backend.py
"""
Unit tests for Unified Chroma Backend Module.

Tests the authoritative chroma computation entry point:
- ChromaConfig validation
- compute_chroma_unified() function
- compute_tuning_offset() function
- Backend switching (librosa vs pcset)
- get_chroma_config_from_analyzer_config() helper

References:
    - Ellis, D. (2007). Chroma feature analysis and synthesis.
    - librosa.feature.chroma_stft documentation.

Equations:
    Chroma Feature:
        C[p] = sum_k |STFT(x)[k,t]|^2  where pitch_class(k) = p
    
    Tuning Offset:
        tuning = 12 * log2(f_ref / 440.0)
"""
from __future__ import annotations

import numpy as np
import pytest


def generate_sine_wave(freq_hz: float, duration_s: float, sr: int = 22050) -> np.ndarray:
    """Generate a pure sine wave."""
    t = np.arange(int(sr * duration_s)) / sr
    return (0.5 * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


class TestChromaConfig:
    """Tests for ChromaConfig dataclass."""
    
    def test_default_values(self):
        """ChromaConfig should have sensible defaults."""
        from tethys_system.core.chroma_backend import ChromaConfig
        
        cfg = ChromaConfig()
        
        assert cfg.n_fft == 4096
        assert cfg.hop_length == 2048
        assert cfg.n_chroma == 12
        assert cfg.f_ref == 440.0
    
    def test_default_backend(self):
        """Default backend should be librosa."""
        from tethys_system.core.chroma_backend import ChromaConfig
        
        cfg = ChromaConfig()
        
        assert cfg.backend == "librosa_chroma_stft"
    
    def test_custom_params(self):
        """Should accept custom parameters."""
        from tethys_system.core.chroma_backend import ChromaConfig
        
        cfg = ChromaConfig(n_fft=2048, f_ref=432.0)
        
        assert cfg.n_fft == 2048
        assert cfg.f_ref == 432.0


class TestComputeTuningOffset:
    """Tests for compute_tuning_offset function."""
    
    def test_440_is_zero(self):
        """A440 should give zero tuning offset."""
        from tethys_system.core.chroma_backend import compute_tuning_offset
        
        offset = compute_tuning_offset(440.0)
        
        assert abs(offset) < 1e-10
    
    def test_432_is_negative(self):
        """A432 should give negative tuning offset."""
        from tethys_system.core.chroma_backend import compute_tuning_offset
        
        offset = compute_tuning_offset(432.0)
        
        # 432 Hz is flat relative to 440, so offset should be negative
        assert offset < 0
        # About -32 cents = -0.32 semitones
        assert -0.5 < offset < 0
    
    def test_semitone_shift(self):
        """A# (466.16 Hz) should give +1 semitone shift."""
        from tethys_system.core.chroma_backend import compute_tuning_offset
        
        # A# is 1 semitone above A4
        a_sharp = 440.0 * (2 ** (1/12))
        offset = compute_tuning_offset(a_sharp)
        
        assert abs(offset - 1.0) < 0.01


class TestComputeChromaUnified:
    """Tests for compute_chroma_unified function."""
    
    def test_output_shape(self):
        """Chroma should be (12, T) matrix."""
        from tethys_system.core.chroma_backend import compute_chroma_unified, ChromaConfig
        
        y = generate_sine_wave(440.0, 2.0)
        chroma, fr = compute_chroma_unified(y, 22050)
        
        assert chroma.shape[0] == 12
        assert chroma.shape[1] > 0
        assert fr > 0
    
    def test_nonnegative(self):
        """Chroma values should be non-negative."""
        from tethys_system.core.chroma_backend import compute_chroma_unified
        
        y = generate_sine_wave(440.0, 1.0)
        chroma, _ = compute_chroma_unified(y, 22050)
        
        assert np.all(chroma >= 0)
    
    def test_normalized_l1(self):
        """With norm=1, columns should sum to 1."""
        from tethys_system.core.chroma_backend import compute_chroma_unified, ChromaConfig
        
        y = generate_sine_wave(440.0, 1.0)
        cfg = ChromaConfig(norm=1)  # L1 normalization uses integer 1
        chroma, _ = compute_chroma_unified(y, 22050, cfg)
        
        # Each column should sum to ~1 (or 0 for silence)
        col_sums = np.sum(chroma, axis=0)
        nonzero_sums = col_sums[col_sums > 1e-6]
        
        if len(nonzero_sums) > 0:
            assert np.allclose(nonzero_sums, 1.0, atol=0.01)
    
    def test_override_params(self):
        """Override parameters should take precedence."""
        from tethys_system.core.chroma_backend import compute_chroma_unified, ChromaConfig
        
        y = generate_sine_wave(440.0, 1.0)
        cfg = ChromaConfig(n_fft=4096)
        
        # Override hop_length via kwargs
        chroma1, fr1 = compute_chroma_unified(y, 22050, cfg)
        chroma2, fr2 = compute_chroma_unified(y, 22050, cfg, hop_length=1024)
        
        # Different hop should give different frame rates
        assert fr2 > fr1
    
    def test_default_config(self):
        """Should work with no config (use defaults)."""
        from tethys_system.core.chroma_backend import compute_chroma_unified
        
        y = generate_sine_wave(440.0, 1.0)
        chroma, fr = compute_chroma_unified(y, 22050)
        
        assert chroma.shape[0] == 12
        assert fr > 0


class TestLibrosaBackend:
    """Tests for librosa chroma_stft backend."""
    
    def test_librosa_backend_works(self):
        """Librosa backend should produce valid output."""
        from tethys_system.core.chroma_backend import compute_chroma_unified, ChromaConfig
        
        y = generate_sine_wave(440.0, 1.0)
        cfg = ChromaConfig(backend="librosa_chroma_stft")
        
        chroma, fr = compute_chroma_unified(y, 22050, cfg)
        
        assert chroma.shape[0] == 12
        assert np.all(np.isfinite(chroma))


class TestPCSetBackend:
    """Tests for pcset_backend chroma computation."""
    
    def test_pcset_backend_works(self):
        """PC-set backend should produce valid output."""
        from tethys_system.core.chroma_backend import compute_chroma_unified, ChromaConfig
        
        y = generate_sine_wave(440.0, 1.0)
        cfg = ChromaConfig(backend="pcset_backend")
        
        chroma, fr = compute_chroma_unified(y, 22050, cfg)
        
        assert chroma.shape[0] == 12
        assert np.all(np.isfinite(chroma))
    
    def test_both_backends_same_shape(self):
        """Both backends should produce same output shape."""
        from tethys_system.core.chroma_backend import compute_chroma_unified, ChromaConfig
        
        y = generate_sine_wave(440.0, 1.0)
        cfg_librosa = ChromaConfig(backend="librosa_chroma_stft")
        cfg_pcset = ChromaConfig(backend="pcset_backend")
        
        chroma1, _ = compute_chroma_unified(y, 22050, cfg_librosa)
        chroma2, _ = compute_chroma_unified(y, 22050, cfg_pcset)
        
        assert chroma1.shape[0] == chroma2.shape[0] == 12
