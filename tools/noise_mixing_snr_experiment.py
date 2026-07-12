#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Noise Mixing SNR Experiment

This script performs controlled noise injection experiments to test
the robustness of acoustic indices and harmonic topology metrics
across different Signal-to-Noise Ratio (SNR) levels.

References:
    - SNR definition: SNR_dB = 10 * log10(P_signal / P_noise)
    - Noise types: white, pink (1/f), brown (1/f^2), environmental

Usage:
    python tools/noise_mixing_snr_experiment.py --input data/clean_audio.wav \
        --snr-range -10,0,10,20 --output results/snr_experiment.csv
"""
import argparse
import json
import numpy as np
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional
import warnings

# Optional imports
try:
    import librosa
    HAS_LIBROSA = True
except ImportError:
    HAS_LIBROSA = False

try:
    from tethys_system.utils.audio import load_audio
    from tethys_system.analyzer.acoustic import AcousticAnalyzer
    from tethys_system.core.fourier_balance import scalar_forces
    HAS_TETHYS = True
except ImportError:
    HAS_TETHYS = False


def generate_noise(length: int, noise_type: str = "white", sr: int = 22050) -> np.ndarray:
    """
    Generate noise signal of specified type.
    
    Parameters
    ----------
    length : int
        Number of samples.
    noise_type : str
        Type of noise: 'white', 'pink', 'brown'.
    sr : int
        Sample rate (used for frequency-dependent noise).
        
    Returns
    -------
    np.ndarray
        Noise signal normalized to unit variance.
        
    References
    ----------
    - White noise: uniform power spectral density
    - Pink noise (1/f): power density ~ 1/f
    - Brown noise (1/f^2): power density ~ 1/f^2 (Brownian motion)
    """
    if noise_type == "white":
        noise = np.random.randn(length)
    elif noise_type == "pink":
        # Generate pink noise via spectral shaping
        freqs = np.fft.rfftfreq(length, 1.0/sr)
        freqs[0] = 1e-10  # Avoid division by zero
        # Pink: amplitude ~ 1/sqrt(f)
        spectrum = np.random.randn(len(freqs)) + 1j * np.random.randn(len(freqs))
        spectrum = spectrum / np.sqrt(freqs)
        noise = np.fft.irfft(spectrum, n=length)
    elif noise_type == "brown":
        # Brown noise: cumulative sum of white noise
        noise = np.cumsum(np.random.randn(length))
        noise = noise - np.mean(noise)  # Remove DC
    else:
        raise ValueError(f"Unknown noise type: {noise_type}")
    
    # Normalize to unit variance
    noise = noise / (np.std(noise) + 1e-10)
    return noise.astype(np.float32)


def mix_signal_noise(signal: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    """
    Mix signal with noise at specified SNR level.
    
    Mathematical formulation:
        SNR_dB = 10 * log10(P_signal / P_noise)
        P_noise_target = P_signal / 10^(SNR_dB/10)
        noise_scaled = noise * sqrt(P_noise_target / P_noise_actual)
        mixed = signal + noise_scaled
    
    Parameters
    ----------
    signal : np.ndarray
        Clean signal.
    noise : np.ndarray
        Noise signal (will be scaled).
    snr_db : float
        Target SNR in decibels.
        
    Returns
    -------
    np.ndarray
        Mixed signal at target SNR.
    """
    # Calculate signal power
    p_signal = np.mean(signal ** 2)
    p_noise = np.mean(noise ** 2)
    
    if p_signal < 1e-10:
        warnings.warn("Signal power near zero, SNR mixing may be unstable")
        return signal
    
    # Target noise power for desired SNR
    p_noise_target = p_signal / (10.0 ** (snr_db / 10.0))
    
    # Scale noise
    scale = np.sqrt(p_noise_target / (p_noise + 1e-10))
    noise_scaled = noise * scale
    
    # Ensure same length
    min_len = min(len(signal), len(noise_scaled))
    mixed = signal[:min_len] + noise_scaled[:min_len]
    
    return mixed.astype(np.float32)


def compute_basic_metrics(y: np.ndarray, sr: int) -> Dict[str, float]:
    """Compute basic audio metrics without Tethys."""
    metrics = {
        "rms": float(np.sqrt(np.mean(y ** 2))),
        "peak": float(np.max(np.abs(y))),
        "zcr": float(np.mean(np.abs(np.diff(np.sign(y))) > 0)),
    }
    
    if HAS_LIBROSA:
        # Spectral centroid
        spec = np.abs(librosa.stft(y))
        freqs = librosa.fft_frequencies(sr=sr)
        centroid = np.sum(freqs[:, None] * spec, axis=0) / (np.sum(spec, axis=0) + 1e-10)
        metrics["spectral_centroid_mean"] = float(np.mean(centroid))
        metrics["spectral_centroid_std"] = float(np.std(centroid))
    
    return metrics


def run_snr_experiment(
    audio_path: Path,
    snr_levels: List[float],
    noise_types: List[str] = ["white", "pink"],
    n_trials: int = 3,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Run SNR experiment across multiple noise types and levels.
    
    Parameters
    ----------
    audio_path : Path
        Path to clean audio file.
    snr_levels : List[float]
        SNR levels to test (in dB).
    noise_types : List[str]
        Types of noise to inject.
    n_trials : int
        Number of random trials per condition.
    seed : int
        Random seed for reproducibility.
        
    Returns
    -------
    pd.DataFrame
        Results with columns: snr_db, noise_type, trial, metric, value
    """
    np.random.seed(seed)
    
    if HAS_LIBROSA:
        signal, sr = librosa.load(audio_path, sr=None, mono=True)
    else:
        raise RuntimeError("librosa required for audio loading")
    
    results = []
    
    # Baseline (clean signal)
    baseline_metrics = compute_basic_metrics(signal, sr)
    for metric, value in baseline_metrics.items():
        results.append({
            "snr_db": np.inf,
            "noise_type": "none",
            "trial": 0,
            "metric": metric,
            "value": value,
        })
    
    # SNR conditions
    for noise_type in noise_types:
        for snr_db in snr_levels:
            for trial in range(n_trials):
                # Generate fresh noise for each trial
                noise = generate_noise(len(signal), noise_type, sr)
                mixed = mix_signal_noise(signal, noise, snr_db)
                
                # Compute metrics
                metrics = compute_basic_metrics(mixed, sr)
                
                for metric, value in metrics.items():
                    results.append({
                        "snr_db": snr_db,
                        "noise_type": noise_type,
                        "trial": trial,
                        "metric": metric,
                        "value": value,
                    })
    
    return pd.DataFrame(results)


def main():
    parser = argparse.ArgumentParser(description="SNR robustness experiment")
    parser.add_argument("--input", "-i", required=True, help="Path to clean audio file")
    parser.add_argument("--snr-range", default="-10,0,10,20,30", 
                        help="Comma-separated SNR levels in dB")
    parser.add_argument("--noise-types", default="white,pink",
                        help="Comma-separated noise types")
    parser.add_argument("--trials", type=int, default=3, help="Trials per condition")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--output", "-o", help="Output CSV file")
    
    args = parser.parse_args()
    
    audio_path = Path(args.input)
    if not audio_path.exists():
        print(f"Error: Audio file not found: {audio_path}")
        return 1
    
    snr_levels = [float(x) for x in args.snr_range.split(",")]
    noise_types = args.noise_types.split(",")
    
    print(f"Running SNR experiment:")
    print(f"  Audio: {audio_path}")
    print(f"  SNR levels: {snr_levels} dB")
    print(f"  Noise types: {noise_types}")
    print(f"  Trials: {args.trials}")
    
    results = run_snr_experiment(
        audio_path,
        snr_levels,
        noise_types,
        args.trials,
        args.seed,
    )
    
    if args.output:
        results.to_csv(args.output, index=False)
        print(f"Results saved to {args.output}")
    else:
        print("\nResults:")
        print(results.to_string())
    
    # Summary statistics
    print("\nSummary (mean across trials):")
    summary = results.groupby(["noise_type", "snr_db", "metric"])["value"].mean().unstack()
    print(summary)
    
    return 0


if __name__ == "__main__":
    exit(main())
