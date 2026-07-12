# tethys_system/core/chroma_backend.py
"""
Unified Chroma Backend - Single Source of Truth

This module provides the ONLY authorized chroma computation entry point
for all Tethys analyzers. All modules MUST use this wrapper.

Design decisions:
    - Default backend: librosa.feature.chroma_stft (well-tested, widely used)
    - Alternative backend: PCSet (for sensitivity analysis / FMP comparison)
    - All parameters come from config (no hardcoding)
    - Returns raw chroma (norm=None), normalization is done downstream

References:
    - librosa.feature.chroma_stft: McFee et al. (2015)
    - Tuning offset: 12 * log2(f_ref / 440.0) in bins
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Tuple, Optional, Literal
import numpy as np
import librosa


@dataclass
class ChromaConfig:
    """
    Configuration for chroma computation.
    
    All parameters should be read from the main config file.
    """
    # STFT parameters
    n_fft: int = 4096
    hop_length: int = 2048
    win_length: Optional[int] = None  # defaults to n_fft
    window: str = "hann"
    center: bool = True
    pad_mode: str = "constant"
    
    # Chroma parameters
    n_chroma: int = 12
    tuning: Optional[float] = None  # auto-detect if None
    norm: Optional[int] = None  # None = no normalization (recommended)
    
    # Reference frequency (A4)
    f_ref: float = 440.0
    
    # Backend selection
    backend: Literal["librosa_chroma_stft", "pcset_backend"] = "librosa_chroma_stft"
    
    # ---------- pcset_backend-only parameters (P0-2 fix) ----------
    # These are used ONLY when backend == "pcset_backend".
    pcset_f_min: float = 55.0   # Default from harmonic_topology config
    pcset_f_max: float = 1760.0  # Default from harmonic_topology config
    pcset_rounding: str = "nearest"
    pcset_power: float = 2.0
    pcset_log_gamma: Optional[float] = None


def compute_tuning_offset(f_ref: float) -> float:
    """
    Convert reference frequency to tuning offset in chroma bins.
    
    Parameters
    ----------
    f_ref : float
        Reference frequency for A4 (Hz). Default is 440.0.
        
    Returns
    -------
    float
        Tuning offset in chroma bins (fraction of a bin).
        
    Notes
    -----
    Formula: tuning = 12 * log2(f_ref / 440.0)
    
    Examples:
        f_ref=440.0 -> tuning=0.0
        f_ref=432.0 -> tuning≈-0.318 (≈ -32 cents flat)
        f_ref=466.16 -> tuning≈+1.0 (A# = +1 semitone)
    """
    if f_ref <= 0:
        raise ValueError(f"f_ref must be positive, got {f_ref}")
    return 12.0 * np.log2(f_ref / 440.0)


def compute_chroma_unified(
    y: np.ndarray,
    sr: int,
    config: Optional[ChromaConfig] = None,
    **override_params
) -> Tuple[np.ndarray, float]:
    """
    Compute chromagram using the unified backend.
    
    This is the ONLY authorized entry point for chroma computation.
    All analyzers (chord, tonnetz, harmonic_topology) MUST use this function.
    
    Parameters
    ----------
    y : np.ndarray
        Audio waveform (mono).
    sr : int
        Sample rate.
    config : ChromaConfig, optional
        Configuration object. If None, uses defaults.
    **override_params
        Override any config parameter.
        
    Returns
    -------
    chroma : np.ndarray
        Chromagram, shape (12, T). NOT normalized (norm=None).
    feature_rate : float
        Frames per second.
        
    Notes
    -----
    - Returns raw chroma without normalization
    - Downstream modules should normalize as needed:
      - H metrics: use normalize_pc_vector(mode="max" or "l1")
      - Chord similarity: use L2 normalization for cosine similarity
    """
    if config is None:
        config = ChromaConfig()
    
    # Apply overrides
    for key, val in override_params.items():
        if hasattr(config, key):
            setattr(config, key, val)
    
    # Backend dispatch
    if config.backend == "librosa_chroma_stft":
        chroma, feature_rate = _compute_chroma_librosa(y, sr, config)
    elif config.backend == "pcset_backend":
        chroma, feature_rate = _compute_chroma_pcset(y, sr, config)
    else:
        raise ValueError(f"Unknown backend: {config.backend}")
    
    return chroma, feature_rate


def _compute_chroma_librosa(
    y: np.ndarray,
    sr: int,
    config: ChromaConfig
) -> Tuple[np.ndarray, float]:
    """
    Compute chroma using librosa.feature.chroma_stft.
    
    This is the DEFAULT and RECOMMENDED backend.
    """
    # Compute tuning offset from reference frequency
    if config.tuning is None:
        tuning = compute_tuning_offset(config.f_ref)
    else:
        tuning = config.tuning
    
    # Compute chroma
    chroma = librosa.feature.chroma_stft(
        y=y,
        sr=sr,
        n_fft=config.n_fft,
        hop_length=config.hop_length,
        win_length=config.win_length or config.n_fft,
        window=config.window,
        center=config.center,
        pad_mode=config.pad_mode,
        n_chroma=config.n_chroma,
        tuning=tuning,
        norm=config.norm,  # None = no normalization
    )
    
    feature_rate = sr / config.hop_length
    return chroma, feature_rate


def _compute_chroma_pcset(
    y: np.ndarray,
    sr: int,
    config: ChromaConfig
) -> Tuple[np.ndarray, float]:
    """
    PC-set backend (FMP official STFT->PC-set implementation).

    IMPORTANT (P0-2 fix):
    - Uses complex STFT internally (phase preserved for any ISTFT usage).
    - All frequency bounds MUST come from config (no hardcoding).
    - Applies Nyquist clamp to prevent invalid frequency bands.
    """
    from tethys_system.core.pcset_backend import (
        STFTParams, PCSetParams, compute_chroma as pcset_compute_chroma
    )
    
    stft_params = STFTParams(
        n_fft=config.n_fft,
        hop_length=config.hop_length,
        window=config.window,
        center=config.center,
    )
    
    # Nyquist clamp: ensure frequency bounds respect sample rate
    nyq = 0.5 * float(sr)
    f_min = max(0.0, min(float(config.pcset_f_min), nyq))
    f_max = max(0.0, min(float(config.pcset_f_max), nyq))
    
    if not (f_max > f_min > 0.0):
        raise ValueError(
            f"Invalid PC-set band after Nyquist clamp: f_min={f_min:.3f} Hz, "
            f"f_max={f_max:.3f} Hz, nyquist={nyq:.3f} Hz. "
            f"Original config: pcset_f_min={config.pcset_f_min}, pcset_f_max={config.pcset_f_max}"
        )
    
    # P0-2 FIX: ALL parameters from config, no hardcoding (with Nyquist-clamped values)
    pc_params = PCSetParams(
        f_ref=config.f_ref,
        f_min=f_min,
        f_max=f_max,
        rounding=config.pcset_rounding,
    )
    
    chroma, feature_rate = pcset_compute_chroma(
        y, sr, stft_params, pc_params, 
        power=config.pcset_power, 
        log_gamma=config.pcset_log_gamma
    )
    
    return chroma, feature_rate


def get_chroma_config_from_analyzer_config(analyzer_config) -> ChromaConfig:
    """
    Extract ChromaConfig from analyzer config object.
    
    Parameters
    ----------
    analyzer_config
        Config object with chroma/stft settings.
        
    Returns
    -------
    ChromaConfig
        Populated configuration.
    """
    cfg = ChromaConfig()
    
    # Try to read from config hierarchy
    chroma_cfg = getattr(analyzer_config, 'chroma', None)
    if chroma_cfg is not None:
        cfg.n_fft = int(getattr(chroma_cfg, 'n_fft', cfg.n_fft))
        cfg.hop_length = int(getattr(chroma_cfg, 'hop_length', cfg.hop_length))
        cfg.window = str(getattr(chroma_cfg, 'window', cfg.window))
        cfg.center = bool(getattr(chroma_cfg, 'center', cfg.center))
        cfg.f_ref = float(getattr(chroma_cfg, 'f_ref', cfg.f_ref))
        cfg.backend = str(getattr(chroma_cfg, 'backend', cfg.backend))
    
    # Also check stft sub-config (for chord analyzer compatibility)
    stft_cfg = getattr(analyzer_config, 'stft', None)
    if stft_cfg is not None:
        cfg.n_fft = int(getattr(stft_cfg, 'n_fft', cfg.n_fft))
        cfg.hop_length = int(getattr(stft_cfg, 'hop_length', cfg.hop_length))
        cfg.window = str(getattr(stft_cfg, 'window', cfg.window))
        cfg.center = bool(getattr(stft_cfg, 'center', cfg.center))
    
    # Check tuning sub-config
    tuning_cfg = getattr(analyzer_config, 'tuning', None)
    if tuning_cfg is not None:
        cfg.f_ref = float(getattr(tuning_cfg, 'reference_frequency', cfg.f_ref))
    
    # P0-2: pcset backend extra params (if present)
    pcset_cfg = getattr(analyzer_config, 'pcset', None)
    if pcset_cfg is not None:
        cfg.pcset_f_min = float(getattr(pcset_cfg, 'f_min', cfg.pcset_f_min))
        cfg.pcset_f_max = float(getattr(pcset_cfg, 'f_max', cfg.pcset_f_max))
        cfg.pcset_rounding = str(getattr(pcset_cfg, 'rounding', cfg.pcset_rounding))
        # If pcset config carries its own f_ref, prefer it
        if hasattr(pcset_cfg, 'f_ref'):
            cfg.f_ref = float(getattr(pcset_cfg, 'f_ref', cfg.f_ref))
    
    # Allow chroma_cfg to specify pcset power/log_gamma
    if chroma_cfg is not None:
        if hasattr(chroma_cfg, 'power'):
            cfg.pcset_power = float(getattr(chroma_cfg, 'power', cfg.pcset_power))
        if hasattr(chroma_cfg, 'log_gamma'):
            val = getattr(chroma_cfg, 'log_gamma', None)
            cfg.pcset_log_gamma = float(val) if val is not None else None
    
    return cfg
