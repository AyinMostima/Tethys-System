# tethys_system/core/denoise.py
"""
Phase-Preserving Audio Denoiser

This module provides mathematically correct denoising using spectral subtraction
with phase preservation. Unlike the previous power-spectrum ISTFT implementation,
this correctly uses complex STFT and preserves phase information.

IMPORTANT:
- This denoiser is OPTIONAL and should only be used for pitch/chroma metrics
- For energy/LEQ/SPL metrics, use raw waveform (normalize=False)
- Denoise changes energy distribution and should not affect level thresholds
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import numpy as np
import librosa


@dataclass(frozen=True)
class DenoiseConfig:
    """Configuration for phase-preserving denoiser."""
    enabled: bool = False

    # Method: "spectral_subtraction" (phase-preserving) or "none"
    method: str = "spectral_subtraction"

    # STFT params for denoising (can be different from analysis STFT)
    n_fft: int = 2048
    hop_length: int = 512
    win_length: Optional[int] = None
    window: str = "hann"
    center: bool = True
    pad_mode: str = "reflect"

    # Noise estimation: first N seconds as noise-only, or percentile-based
    noise_duration_sec: Optional[float] = 0.5
    noise_percentile: float = 20.0  # used when noise_duration_sec is None

    # Subtraction strength and flooring
    prop_decrease: float = 1.0
    floor_db: float = -80.0  # magnitude floor to avoid musical noise


def _as_denoise_config(cfg: Any) -> DenoiseConfig:
    """
    Convert various config formats to DenoiseConfig.
    
    Accepts:
    - DenoiseConfig
    - OmegaConf-like object with attribute access
    - dict-like
    """
    if cfg is None:
        return DenoiseConfig(enabled=False)

    if isinstance(cfg, DenoiseConfig):
        return cfg

    def _get(name: str, default):
        if isinstance(cfg, dict):
            return cfg.get(name, default)
        return getattr(cfg, name, default)

    return DenoiseConfig(
        enabled=bool(_get("enabled", False)),
        method=str(_get("method", "spectral_subtraction")),
        n_fft=int(_get("n_fft", 2048)),
        hop_length=int(_get("hop_length", 512)),
        win_length=_get("win_length", None),
        window=str(_get("window", "hann")),
        center=bool(_get("center", True)),
        pad_mode=str(_get("pad_mode", "reflect")),
        noise_duration_sec=_get("noise_duration_sec", 0.5),
        noise_percentile=float(_get("noise_percentile", 20.0)),
        prop_decrease=float(_get("prop_decrease", 1.0)),
        floor_db=float(_get("floor_db", -80.0)),
    )


def denoise_audio_phase_preserving(
    y: np.ndarray,
    sr: int,
    cfg: Any = None,
) -> np.ndarray:
    """
    Phase-preserving denoiser using spectral subtraction.

    Mathematical correctness:
    - Compute complex STFT: S = STFT(y)
    - Estimate noise magnitude profile N(f)
    - Apply magnitude subtraction with floor: |S'| = max(|S| - k*N, floor)
    - Reconstruct using original phase: S' = |S'| * exp(j * angle(S))
    - ISTFT(S') yields time-domain signal with preserved phase structure

    Parameters
    ----------
    y : np.ndarray
        Input audio waveform (mono).
    sr : int
        Sample rate.
    cfg : Any, optional
        Denoise configuration (DenoiseConfig, dict, or OmegaConf).

    Returns
    -------
    np.ndarray
        Denoised audio waveform.

    Notes
    -----
    For absolute SPL / LEQ computations, you likely should NOT apply denoise.
    Use raw waveform for level metrics, denoised for pitch/chroma metrics only.
    """
    dcfg = _as_denoise_config(cfg)

    if not dcfg.enabled or dcfg.method in ("none", "off", "disabled"):
        return y

    if dcfg.method not in ("spectral_subtraction", "spectral_gate"):
        raise ValueError(f"Unsupported denoise method: {dcfg.method}")

    # Ensure mono float
    y = np.asarray(y, dtype=np.float32)

    # Complex STFT (preserves phase)
    S = librosa.stft(
        y,
        n_fft=dcfg.n_fft,
        hop_length=dcfg.hop_length,
        win_length=dcfg.win_length,
        window=dcfg.window,
        center=dcfg.center,
        pad_mode=dcfg.pad_mode,
    )
    mag = np.abs(S)
    phase = np.exp(1j * np.angle(S))

    # Noise profile estimation
    if dcfg.noise_duration_sec is not None and dcfg.noise_duration_sec > 0:
        noise_frames = int(np.floor((dcfg.noise_duration_sec * sr) / dcfg.hop_length))
        noise_frames = max(1, min(noise_frames, mag.shape[1]))
        noise_profile = np.median(mag[:, :noise_frames], axis=1, keepdims=True)
    else:
        # Percentile over time for each freq bin
        p = np.clip(dcfg.noise_percentile, 0.0, 100.0)
        noise_profile = np.percentile(mag, p, axis=1, keepdims=True)

    # Spectral subtraction with flooring
    floor = 10.0 ** (dcfg.floor_db / 20.0)  # magnitude floor (linear)
    mag_denoised = mag - dcfg.prop_decrease * noise_profile
    mag_denoised = np.maximum(mag_denoised, floor)

    # Reconstruct with original phase
    S_denoised = mag_denoised * phase

    y_out = librosa.istft(
        S_denoised,
        hop_length=dcfg.hop_length,
        win_length=dcfg.win_length,
        window=dcfg.window,
        center=dcfg.center,
        length=len(y),
    )

    y_out = np.asarray(y_out, dtype=np.float32)
    if not np.all(np.isfinite(y_out)):
        raise RuntimeError("Denoising produced non-finite values (NaN/Inf). Check parameters.")

    return y_out
