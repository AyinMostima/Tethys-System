"""
PC-Set Backend: Single Entry Point for STFT -> Pitch Class Sets

This module provides the ONLY entry point for computing chroma/pitch-class
weights from audio. All modules that need PC distributions should call
compute_chroma() from this module.

If you need to swap the implementation (e.g., to FMP official, librosa CQT,
or HPCP), modify ONLY this file - all downstream code remains unchanged.

References:
    - Muller, M. (2015). Fundamentals of Music Processing. Springer.
    - Fujishima, T. (1999). Realtime Chord Recognition of Musical Sound.

Equations:
    STFT: X[k,m] = sum_{n=0}^{N-1} x[n+mH] * w[n] * exp(-2*pi*i*k*n/N)
    Power spectrum: S[k,m] = |X[k,m]|^2
    
    Frequency to pitch class mapping:
    semitone = 12 * log2(f / f_ref)
    pitch_class = round(semitone) mod 12
    
Parameters:
    - n_fft: FFT window size
    - hop_length: STFT hop size
    - f_ref: Reference frequency for A4 (default 440 Hz)
    - f_min/f_max: Frequency range for valid pitch class assignment
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional, Tuple

import numpy as np


@dataclass(frozen=True)
class STFTParams:
    """STFT configuration parameters."""
    n_fft: int = 4096
    hop_length: int = 2048
    window: str = "hann"
    center: bool = False


@dataclass(frozen=True)
class PCSetParams:
    """Pitch class mapping configuration parameters."""
    f_ref: float = 440.0
    f_min: float = 55.0
    f_max: Optional[float] = None  # None means sr/2
    rounding: Literal["nearest", "floor", "ceil"] = "nearest"
    tuning_system: str = "12tet"  # Tuning system: 12tet, 24tet, just, pythagorean



def _frame_signal(y: np.ndarray, frame_length: int, hop_length: int) -> np.ndarray:
    """
    Frame a signal into overlapping frames using librosa.util.frame.
    
    This is the AUTHORITATIVE implementation using the well-tested librosa library.
    
    References:
        - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
        - librosa.util.frame documentation
    
    Parameters
    ----------
    y : np.ndarray
        Input audio signal (mono)
    frame_length : int
        Number of samples per frame
    hop_length : int
        Number of samples between frames
    
    Returns
    -------
    frames : np.ndarray, shape (frame_length, n_frames)
        Framed audio signal
    """
    import librosa
    
    y = np.asarray(y, dtype=np.float64)
    if y.ndim != 1:
        raise ValueError("y must be mono array")
    
    # Pad if necessary
    if len(y) < frame_length:
        y = np.pad(y, (0, frame_length - len(y)), mode="constant")
    
    # Use librosa.util.frame (authoritative framing implementation)
    # Reference: librosa documentation - "frame slices time series into overlapping frames"
    frames = librosa.util.frame(y, frame_length=frame_length, hop_length=hop_length)
    
    return frames.copy()


def stft_power(y: np.ndarray, sr: int, p: STFTParams, power: float = 2.0) -> Tuple[np.ndarray, np.ndarray]:
    """
    Compute STFT power spectrogram using librosa.stft.
    
    This is the AUTHORITATIVE implementation using the well-tested librosa library.
    
    References:
        - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
        - librosa.stft documentation
    
    Equations:
        STFT: X[k,m] = sum_{n=0}^{N-1} x[n+mH] * w[n] * exp(-2*pi*i*k*n/N)
        Power spectrum: S[k,m] = |X[k,m]|^power
    
    Parameters
    ----------
    y : np.ndarray
        Mono audio signal
    sr : int
        Sample rate
    p : STFTParams
        STFT configuration parameters
    power : float
        Power for spectrogram (2.0 = power, 1.0 = magnitude)
    
    Returns
    -------
    S : np.ndarray, shape (n_fft//2+1, T)
        Power spectrogram
    freqs : np.ndarray, shape (n_fft//2+1,)
        Frequency bins in Hz
    """
    import librosa
    
    # Use librosa.stft (authoritative STFT implementation)
    # Reference: librosa documentation - "stft computes Short-time Fourier transform"
    S_complex = librosa.stft(
        y=y,
        n_fft=p.n_fft,
        hop_length=p.hop_length,
        win_length=p.n_fft,
        window=p.window,
        center=p.center,
        pad_mode="constant"
    )
    
    # Compute power spectrogram
    S = np.abs(S_complex)
    if power == 2.0:
        S = S * S
    elif power != 1.0:
        S = S ** float(power)
    
    # Get frequency bins using librosa
    freqs = librosa.fft_frequencies(sr=sr, n_fft=p.n_fft)
    
    return S.astype(np.float64), freqs.astype(np.float64)


def _freq_to_pc(freqs: np.ndarray, sr: int, pc: PCSetParams) -> np.ndarray:
    """
    Map frequency bins to pitch classes.
    
    Supports multiple tuning systems via the tuning_system parameter in PCSetParams:
        - "12tet": Standard 12-tone equal temperament (default)
        - "24tet": 24-tone equal temperament (quarter-tones)
        - "just": 5-limit Just Intonation
        - "pythagorean": Pythagorean tuning (3-limit)
    
    Returns array of same shape as freqs, with values in [0, N-1] or -1 for invalid,
    where N is the number of pitch classes in the tuning system.
    """
    from tethys_system.core.tuning_systems import get_tuning_system
    
    f = np.asarray(freqs, dtype=np.float64)
    f_max = (sr / 2.0) if pc.f_max is None else float(pc.f_max)
    
    # Get appropriate tuning system
    tuning = get_tuning_system(pc.tuning_system)
    
    # Use vectorized mapping from tuning system
    out = tuning.freq_to_pc_vectorized(
        f,
        f_ref=float(pc.f_ref),
        f_min=float(pc.f_min),
        f_max=f_max,
    )
    
    return out



def compute_chroma_general(
    y: np.ndarray,
    sr: int,
    stft_params: STFTParams,
    pc_params: PCSetParams,
    *,
    power: float = 2.0,
    log_gamma: Optional[float] = None,
    n_pitch_classes: int = 12,
) -> Tuple[np.ndarray, float]:
    """
    Compute NxT chroma (pitch-class energy) from audio for arbitrary N pitch classes.

    Generalized entry point for STFT->PC-sets conversion supporting
    multiple tuning systems (12-TET, 24-TET, Just, Pythagorean).

    References:
        - Muller, M. (2015). Fundamentals of Music Processing. Springer.
        - Quinn, I. (2006). General Equal-Tempered Harmony. PNM.

    Parameters
    ----------
    y : np.ndarray
        Mono audio signal
    sr : int
        Sample rate
    stft_params : STFTParams
        STFT configuration
    pc_params : PCSetParams
        Pitch class mapping configuration (includes tuning_system)
    power : float
        Power for spectrogram (2.0 = power, 1.0 = magnitude)
    log_gamma : float, optional
        If provided, apply log compression: log(1 + gamma * S)
    n_pitch_classes : int
        Number of pitch classes in the tuning system (default 12)

    Returns
    -------
    chroma : np.ndarray, shape (n_pitch_classes, T)
        Pitch class energy matrix
    feature_rate : float
        Frame rate in Hz
    """
    S, freqs = stft_power(y, sr, stft_params, power=power)
    if log_gamma is not None:
        S = np.log1p(float(log_gamma) * S)

    bin_to_pc = _freq_to_pc(freqs, sr, pc_params)
    T = S.shape[1]
    chroma = np.zeros((n_pitch_classes, T), dtype=np.float64)
    for pc in range(n_pitch_classes):
        idx = np.where(bin_to_pc == pc)[0]
        if idx.size:
            chroma[pc, :] = np.sum(S[idx, :], axis=0)

    feature_rate = float(sr) / float(stft_params.hop_length)
    return chroma, feature_rate


def compute_chroma(
    y: np.ndarray,
    sr: int,
    stft_params: STFTParams,
    pc_params: PCSetParams,
    *,
    power: float = 2.0,
    log_gamma: Optional[float] = None,
) -> Tuple[np.ndarray, float]:
    """
    Compute 12xT chroma (pitch-class energy) from audio.

    Backward-compatible wrapper around compute_chroma_general() with N=12.

    Returns
    -------
    chroma : np.ndarray, shape (12, T)
        Pitch class energy matrix
    feature_rate : float
        Frame rate in Hz
    """
    return compute_chroma_general(
        y, sr, stft_params, pc_params,
        power=power, log_gamma=log_gamma, n_pitch_classes=12,
    )


def normalize_pc_vector(v: np.ndarray, mode: Literal["max", "l1", "l2"] = "l2", eps: float = 1e-12) -> np.ndarray:
    """
    Normalize an N-D pitch class vector.
    
    References:
        - Sensitivity Analysis Report (2026-01-22): L2 recommended over max/l1
          due to extreme drift (+326% for max normalization)
    
    Parameters
    ----------
    v : np.ndarray, shape (N,)
        Pitch class weights (N=12 for standard, N=24 for quarter-tone, etc.)
    mode : str
        'max' for max-normalization (DEPRECATED: unstable, causes +326% drift)
        'l1' for sum-normalization (acceptable stability)
        'l2' for Euclidean normalization (RECOMMENDED: best stability)
    eps : float
        Small value to avoid division by zero
    
    Returns
    -------
    np.ndarray, shape (N,)
        Normalized vector
    """
    v = np.asarray(v, dtype=np.float64)
    if v.ndim != 1:
        raise ValueError(f"Expected 1-D vector, got shape {v.shape}")
    
    if mode == "max":
        denom = float(np.max(v))
    elif mode == "l1":
        denom = float(np.sum(v))
    elif mode == "l2":
        denom = float(np.linalg.norm(v, ord=2))
    else:
        raise ValueError(f"Unknown normalization mode: {mode}. Use 'max', 'l1', or 'l2'.")
    
    if denom <= eps:
        return np.zeros_like(v)
    return v / denom


def compute_spectral_flatness(spectrum: np.ndarray, eps: float = 1e-12) -> float:
    """
    Compute spectral flatness (Wiener entropy) for quality gating.
    
    Spectral flatness measures how noise-like a spectrum is.
    Values close to 1.0 indicate white noise; values close to 0.0 indicate
    tonal/harmonic content.
    
    References:
        - Dubnov, S. (2004). Generalization of spectral flatness measure
          for non-Gaussian linear processes. IEEE Signal Processing Letters.
    
    Equation:
        SF = exp(mean(log(S))) / mean(S)
        
        This is the ratio of geometric mean to arithmetic mean.
        For a uniform (flat) spectrum, SF = 1.
        For a peaky (tonal) spectrum, SF approaches 0.
    
    Parameters
    ----------
    spectrum : np.ndarray
        Power spectrum (positive values)
    eps : float
        Small value to avoid log(0)
    
    Returns
    -------
    float
        Spectral flatness in [0, 1]. Higher = more noise-like.
    """
    s = np.asarray(spectrum, dtype=np.float64).ravel()
    s = np.maximum(s, eps)  # Avoid log(0)
    
    if len(s) == 0:
        return 0.0
    
    # Geometric mean (via log)
    log_mean = float(np.mean(np.log(s)))
    geom_mean = float(np.exp(log_mean))
    
    # Arithmetic mean
    arith_mean = float(np.mean(s))
    
    if arith_mean <= eps:
        return 0.0
    
    return min(1.0, geom_mean / arith_mean)


def compute_topk_mass(v: np.ndarray, k: int = 3) -> float:
    """
    Compute concentration of probability mass in top K pitch classes.
    
    This replaces the naive pc_sparsity_l1 (which used threshold 1e-6
    and was nearly always 12, providing no discriminative power).
    
    High topK_mass indicates concentrated tonal structure (few dominant PCs).
    Low topK_mass indicates diffuse/chromatic distribution.
    
    References:
        - Sensitivity Analysis Report (2026-01-22): pc_sparsity_l1 was
          identified as having poor discriminative power due to low threshold.
    
    Parameters
    ----------
    v : np.ndarray, shape (N,)
        Pitch class weights (need not be normalized). N=12 for standard, etc.
    k : int
        Number of top pitch classes to consider (default 3)
    
    Returns
    -------
    float
        Sum of top K normalized weights, in [0, 1].
        Higher values = more concentrated = stronger tonal structure.
    """
    v = np.asarray(v, dtype=np.float64)
    if v.ndim != 1:
        raise ValueError(f"Expected 1-D vector, got shape {v.shape}")
    
    total = float(np.sum(v))
    if total <= 1e-12:
        return 0.0
    
    # Normalize to probability distribution
    p = v / total
    
    # Sum of top k values
    sorted_p = np.sort(p)[::-1]  # Descending order
    return float(np.sum(sorted_p[:k]))


def aggregate_chroma(chroma: np.ndarray, agg: Literal["sum", "mean"] = "sum") -> np.ndarray:
    """
    Aggregate chroma matrix over time axis.
    
    Parameters
    ----------
    chroma : np.ndarray, shape (N, T)
        Chroma matrix (N pitch classes)
    agg : str
        'sum' or 'mean' aggregation
    
    Returns
    -------
    np.ndarray, shape (N,)
        Aggregated pitch class vector
    """
    chroma = np.asarray(chroma, dtype=np.float64)
    if chroma.ndim != 2:
        raise ValueError(f"Expected 2-D matrix (N,T), got shape {chroma.shape}")
    if chroma.shape[1] == 0:
        return np.zeros(chroma.shape[0], dtype=np.float64)
    return np.sum(chroma, axis=1) if agg == "sum" else np.mean(chroma, axis=1)


def rotate_pc(v: np.ndarray, semitone_shift: int) -> np.ndarray:
    """
    Rotate pitch class vector by step shift (transposition).
    
    Parameters
    ----------
    v : np.ndarray, shape (N,)
        Pitch class weights (N pitch classes)
    semitone_shift : int
        Number of steps to shift (positive = up)
    
    Returns
    -------
    np.ndarray, shape (N,)
        Rotated vector
    """
    v = np.asarray(v)
    if v.ndim != 1:
        raise ValueError(f"Expected 1-D vector, got shape {v.shape}")
    n = len(v)
    s = int(semitone_shift) % n
    return np.roll(v, s, axis=0)
