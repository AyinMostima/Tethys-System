"""
Temporal Event Analysis Module

Implements the T (Eventfulness/Temporal) family of metrics:
- T = N_events / W (events/s) - primary metric
- T_E, T_E2 - continuous novelty energy variants for robustness

References:
    - Muller, M. (2015). Fundamentals of Music Processing. Springer.
    - Bello, J. P. et al. (2005). A Tutorial on Onset Detection in Music Signals.

Equations:
    Spectral Flux Novelty:
    1. S[k,t] = |STFT(x)|^2  (power spectrogram)
    2. S_log[k,t] = log(1 + gamma * S[k,t])  (log compression)
    3. dS[k,t] = S_log[k,t] - S_log[k,t-1]  (temporal difference)
    4. dS_hw[k,t] = max(0, dS[k,t])  (half-wave rectification)
    5. nov[t] = sum_k dS_hw[k,t]  (sum over frequency)
    
    Event Density:
    T = N_peaks / duration_sec  (events per second)
    
Parameters:
    - log_gamma: Compression factor for log spectrogram
    - height_method: Peak threshold method (mean, median, mad, etc.)
    - min_distance_sec: Minimum distance between peaks in seconds
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional, Tuple

import numpy as np
from scipy.ndimage import uniform_filter1d

from tethys_system.core.pcset_backend import STFTParams, stft_power


@dataclass(frozen=True)
class NoveltyParams:
    """Novelty function computation parameters."""
    stft: STFTParams = STFTParams()
    frontend: Literal["log", "pcen"] = "log"
    pcen: dict = None  # Dict with gain, bias, power, time_constant, eps
    power: float = 2.0
    log_gamma: float = 10.0
    smooth_frames: int = 3
    normalize: bool = True


@dataclass(frozen=True)
class PeakPickingParams:
    """Peak picking parameters for event detection."""
    height_method: Literal["mean", "median", "p75", "mad", "fixed"] = "mean"
    height_fixed: Optional[float] = None
    height_scale: float = 1.0
    min_distance_sec: float = 0.1
    prominence: Optional[float] = None


def spectral_flux_novelty(y: np.ndarray, sr: int, p: NoveltyParams) -> Tuple[np.ndarray, float]:
    """
    Compute spectral flux novelty function using librosa.onset.onset_strength.
    
    This is the AUTHORITATIVE implementation using the well-tested librosa library.
    
    References:
        - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
        - Bello, J. P. et al. (2005). A Tutorial on Onset Detection in Music Signals.
    
    Equations:
        Spectral Flux (onset strength):
        1. S[k,t] = |STFT(x)|^2  (mel power spectrogram)
        2. S_log[k,t] = log(1 + gamma * S[k,t])  (log compression)
        3. dS[k,t] = S_log[k,t] - S_log[k,t-1]  (temporal difference)
        4. dS_hw[k,t] = max(0, dS[k,t])  (half-wave rectification)
        5. nov[t] = aggregate_k(dS_hw[k,t])  (aggregate over mel bands)
    
    Parameters
    ----------
    y : np.ndarray
        Mono audio signal
    sr : int
        Sample rate
    p : NoveltyParams
        Novelty computation parameters
    
    Returns
    -------
    nov : np.ndarray, shape (T,)
        Novelty function (normalized to [0,1] if normalize=True)
    feature_rate : float
        Frame rate in Hz
    """
    import librosa
    
    import librosa
    from tethys_system.core.pcset_backend import stft_power
    
    # 1. Compute Base Spectrogram (Power)
    # We compute S manually to allow for flexible frontends (Log vs PCEN)
    # stft_power returns (S, freqs)
    S_power, _ = stft_power(y, sr, p.stft)
    
    # 2. Apply Frontend Transformation
    if p.frontend == "pcen":
        from tethys_system.core.pcen import apply_pcen
        # Extract PCEN params or use defaults
        pcen_opts = p.pcen if p.pcen else {}
        # Apply PCEN
        # Note: apply_pcen returns "power-like" (squared) output by default to match S_power semantics.
        # But for Onset Strength, we usually want the compressed magnitude directly? 
        # librosa.onset.onset_strength computes diff(log(S)). 
        # If we pass S=PCEN^2, and onset_strength takes log, it might be weird.
        # PCEN is already "log-like". 
        # So we should pass S=PCEN directly to onset_strength and tell it NOT to log?
        # librosa.onset.onset_strength has no simple "don't log" flag for 'S' input in all versions.
        # So we implement the Flux manually for PCEN to be safe and explicit.
        
        S_processed = apply_pcen(
            S_power, 
            sr=sr, 
            hop_length=p.stft.hop_length,
            **pcen_opts
        )
        
        # Manual Spectral Flux (diff & half-wave rectify)
        # S_processed is already compressed (PCEN). 
        # We assume result is [bins, frames]
        # Flux = diff(S, axis=1)
        # We usually average over bands (median or mean)
        
        if p.log_gamma > 0:
             # Some papers suggest log(PCEN) but PCEN is already compressed. 
             # We skip further log compression for PCEN usually.
             pass
             
        onset_env = np.mean(np.diff(S_processed, axis=1, prepend=S_processed[:, :1]), axis=0)
        # Half-wave rectification
        onset_env = np.maximum(0.0, onset_env)
        
    else:
        # Default: Log-based Spectral Flux (Classic)
        # Use librosa.onset.onset_strength (authoritative spectral flux implementation)
        # Reference: librosa documentation - "onset_strength computes a spectral flux onset strength envelope"
        onset_env = librosa.onset.onset_strength(
            S=librosa.power_to_db(S_power, ref=np.max) if p.log_gamma <= 0 else None, # If no gamma, maybe use dB? 
            # Actually, let's stick to the previous authoritative call for "log" mode
            y=y, 
            sr=sr,
            hop_length=p.stft.hop_length,
            n_fft=p.stft.n_fft,
            center=p.stft.center,
            aggregate=np.median,  # Robust aggregation across frequency bands
            # Note: onset_strength applies log1p(gamma * S) internally
        )
    
    # Apply optional smoothing
    if p.smooth_frames and p.smooth_frames > 1:
        onset_env = uniform_filter1d(onset_env, size=int(p.smooth_frames), mode="nearest")
    
    # Normalize to [0, 1] if requested
    if p.normalize:
        max_val = float(np.max(onset_env))
        if max_val > 0:
            onset_env = onset_env / max_val
    
    feature_rate = float(sr) / float(p.stft.hop_length)
    return onset_env.astype(np.float64), feature_rate


def _height(nov: np.ndarray, method: str, fixed: Optional[float]) -> float:
    """Compute threshold height for peak picking."""
    x = np.asarray(nov, dtype=np.float64)
    if method == "fixed":
        if fixed is None:
            raise ValueError("height_fixed required when height_method='fixed'")
        return float(fixed)
    if method == "mean":
        return float(np.mean(x))
    if method == "median":
        return float(np.median(x))
    if method == "p75":
        return float(np.percentile(x, 75))
    if method == "mad":
        med = float(np.median(x))
        mad = float(np.median(np.abs(x - med)))
        return float(med + 3.0 * mad)
    raise ValueError(f"Unknown height_method: {method}")


def pick_peaks(nov: np.ndarray, feature_rate_hz: float, pp: PeakPickingParams) -> np.ndarray:
    """
    Pick peaks from novelty function using librosa.util.peak_pick.
    
    This is the AUTHORITATIVE implementation using the well-tested librosa library.
    
    References:
        - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
        - librosa.util.peak_pick documentation
    
    Equations:
        Peak detection with adaptive threshold:
        A frame n is a peak if:
        1. x[n] >= mean(x[n-pre_avg:n]) + delta
        2. x[n] >= mean(x[n:n+post_avg]) + delta
        3. x[n] >= max(x[n-pre_max:n])
        4. x[n] >= max(x[n:n+post_max])
        5. n - previous_peak >= wait
    
    Parameters
    ----------
    nov : np.ndarray, shape (T,)
        Novelty function
    feature_rate_hz : float
        Frame rate in Hz
    pp : PeakPickingParams
        Peak picking parameters
    
    Returns
    -------
    peaks : np.ndarray
        Indices of detected peaks
    """
    import librosa

    nov = np.asarray(nov, dtype=float)

    # A novelty curve with no variation carries no events. The mean/median
    # thresholds collapse to delta=0 there, and librosa's acceptance test
    # (x[n] >= local_mean + delta) is then satisfied by every frame of a
    # constant array, so peak_pick emitted one "event" every `wait` frames.
    # Digital silence and dead channels therefore scored the highest event
    # density in the dataset -- the exact inverse of the truth. Report none.
    if nov.size == 0 or not np.all(np.isfinite(nov)) or np.ptp(nov) <= 0.0:
        return np.zeros(0, dtype=np.int64)

    # Compute threshold height
    h = _height(nov, pp.height_method, pp.height_fixed) * float(pp.height_scale)

    # A non-positive threshold has the same degenerate effect as the constant
    # case above: it accepts every local plateau.
    if not np.isfinite(h) or h <= 0.0:
        return np.zeros(0, dtype=np.int64)
    
    # Convert time-based parameters to frames
    min_distance_frames = max(1, int(round(float(pp.min_distance_sec) * float(feature_rate_hz))))
    
    # Configure peak_pick parameters based on PeakPickingParams
    # Scale pre/post windows based on min_distance
    pre_max = max(1, min_distance_frames // 2)
    post_max = max(1, min_distance_frames // 2)
    pre_avg = max(1, min_distance_frames)
    post_avg = max(1, min_distance_frames)
    wait = min_distance_frames
    
    # Use librosa.util.peak_pick (authoritative peak detection implementation)
    # Reference: librosa documentation - peak_pick finds local maxima
    peaks = librosa.util.peak_pick(
        nov,
        pre_max=pre_max,
        post_max=post_max,
        pre_avg=pre_avg,
        post_avg=post_avg,
        delta=h,
        wait=wait
    )
    
    return peaks.astype(np.int64)


def event_density(peaks: np.ndarray, duration_sec: float) -> float:
    """
    Compute event density (events per second).
    
    This is the PRIMARY T metric: T = N_events / duration
    
    Parameters
    ----------
    peaks : np.ndarray
        Indices of detected peaks
    duration_sec : float
        Duration of audio in seconds
    
    Returns
    -------
    float
        Events per second
    """
    d = float(duration_sec)
    if d <= 0:
        return float("nan")
    return float(len(peaks)) / d


def novelty_energy(nov: np.ndarray, duration_sec: float, power: float = 1.0) -> float:
    """
    Compute continuous novelty energy (robustness-friendly alternative to peak counting).
    
    T_E = sum(nov) / duration  (power=1.0)
    T_E2 = sum(nov^2) / duration  (power=2.0)
    
    Parameters
    ----------
    nov : np.ndarray
        Novelty function
    duration_sec : float
        Duration of audio in seconds
    power : float
        Power to raise novelty values before summing
    
    Returns
    -------
    float
        Novelty energy normalized by duration
    """
    d = float(duration_sec)
    if d <= 0:
        return float("nan")
    s = float(np.sum(np.power(np.asarray(nov, dtype=np.float64), power)))
    return s / d


def envelope_features(y: np.ndarray) -> Tuple[float, float]:
    """
    Compute amplitude envelope features as a negative control.
    
    Uses Hilbert transform to extract the envelope.
    - T_env_std: Standard deviation of the envelope (global variability)
    - T_env_cv: Coefficient of variation (std / mean) - scale-invariant variability
    
    This serves as a 'Negative Control' or 'Alternative Implementation' to prove
    that T (Event Density) captures specific onset structure, not just global AM.
    
    Parameters
    ----------
    y : np.ndarray
        Audio signal
        
    Returns
    -------
    (std, cv) : Tuple[float, float]
    """
    if len(y) == 0:
        return 0.0, 0.0
        
    from scipy.signal import hilbert
    
    # Analytic signal
    analytic_signal = hilbert(y)
    amplitude_envelope = np.abs(analytic_signal)
    
    # Statistics
    mu = float(np.mean(amplitude_envelope))
    sigma = float(np.std(amplitude_envelope))
    
    cv = sigma / mu if mu > 1e-9 else 0.0
    
    return sigma, cv
