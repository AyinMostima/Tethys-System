"""
Fourier Balance and Chord Sensitivity Analysis

This script performs a dedicated sensitivity analysis for:
1. Fourier Balance metrics (F12_1..F12_6, H_F4, H_F5)
2. Chord analysis metrics (chord_entropy, chord_root_pc, dominant_chord)

Key tests:
- Noise perturbation (white, pink, brown noise at various SNR levels)
- Parameter variation (chroma power, normalization method, HMM parameters)
- Reference frequency variation (A4 = 430.54 Hz / 440 Hz / 466.16 Hz)

References:
- Quinn (2006): "Analyzing Harmony with Fourier Coefficients"
- Lewin (2001): "Special Cases of the Interval Function"
"""

import json
import os
import sys
import warnings
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd

# Suppress warnings for cleaner output
warnings.filterwarnings("ignore")

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Set the config path first
config_path = project_root / "examples" / "config.json"

from tethys_system.utils.config import set_config_path, get_config
set_config_path(str(config_path))

# Now import analysis modules
from tethys_system.analysis.sensitivity_computer import (
    UnifiedMetricsComputer,
    create_shared_computer,
    VariantConfigBuilder,
)

# =============================================================================
# CONFIGURATION
# =============================================================================

CONFIG_PATH = project_root / "examples" / "config.json"
DATA_DIR = project_root / "examples" / "data"
OUTPUT_DIR = project_root / "examples" / "output" / "fourier_chord_sensitivity"

# Target metrics to analyze
TARGET_METRICS = [
    # Fourier Balance (Raw and Normalized)
    "F12_1_raw", "F12_1_norm",
    "F12_2_raw", "F12_2_norm",
    "F12_3_raw", "F12_3_norm",
    "F12_4_raw", "F12_4_norm",
    "F12_5_raw", "F12_5_norm",
    "F12_6_raw", "F12_6_norm",
    # H-metrics (derived from Fourier Balance)
    "H_F5_norm", "H_F4_norm",
    "H_delta_norm",
    "pc_entropy_l1", "pc_sparsity_l1",
    # Chord analysis
    "hmm_change_rate_hz",
    "hmm_harmonic_entropy",
    "hmm_dominant_ratio",
    "hmm_chord_root_pc_mean", "hmm_chord_root_pc_std",
]

# Noise configurations for robustness testing
NOISE_CONFIGS = [
    {"type": "white", "snr_db": 40},  # Light noise
    {"type": "white", "snr_db": 20},  # Moderate noise
    {"type": "white", "snr_db": 10},  # Heavy noise
    {"type": "pink", "snr_db": 20},   # Pink noise (1/f)
    {"type": "brown", "snr_db": 20},  # Brown noise (1/f^2)
]

# Parameter variations for sensitivity testing
PARAMETER_VARIANTS = {
    "BASELINE": {},
    # Chroma power (affects spectral weighting)
    "chroma_power_1.0": {"analyzer.harmonic_topology.chroma.power": 1.0},
    "chroma_power_2.0": {"analyzer.harmonic_topology.chroma.power": 2.0},
    "chroma_power_3.0": {"analyzer.harmonic_topology.chroma.power": 3.0},
    # Normalization method
    "norm_max": {"analyzer.harmonic_topology.norm": "max"},
    "norm_sum": {"analyzer.harmonic_topology.norm": "sum"},
    # Reference frequency (concert pitch)
    "f_ref_430.54": {"analyzer.chord.parameters.f_ref": 430.54},  # Baroque pitch
    "f_ref_440.0": {"analyzer.chord.parameters.f_ref": 440.0},    # Standard
    "f_ref_466.16": {"analyzer.chord.parameters.f_ref": 466.16},  # High pitch
    # HMM self-transition probability (Cho & Bello 2014: range 0.85-0.99)
    "hmm_self_0.85": {"analyzer.chord.hmm.self_transition_prob": 0.85},
    "hmm_self_0.90": {"analyzer.chord.hmm.self_transition_prob": 0.90},
    "hmm_self_0.95": {"analyzer.chord.hmm.self_transition_prob": 0.95},
    "hmm_self_0.99": {"analyzer.chord.hmm.self_transition_prob": 0.99},
    # Dissonance sigma
    "sigma_8": {"analyzer.dissonance.dissonance_function.sigma": 8},
    "sigma_15": {"analyzer.dissonance.dissonance_function.sigma": 15},
    "sigma_25": {"analyzer.dissonance.dissonance_function.sigma": 25},
}


def add_noise(audio: np.ndarray, sr: int, noise_type: str, snr_db: float, seed: int = 42) -> np.ndarray:
    """
    Add noise to audio signal at specified SNR.
    
    Parameters:
    -----------
    audio : np.ndarray
        Input audio signal
    sr : int
        Sample rate
    noise_type : str
        Type of noise: 'white', 'pink', or 'brown'
    snr_db : float
        Signal-to-noise ratio in decibels
    seed : int
        Random seed for reproducibility
        
    Returns:
    --------
    np.ndarray
        Noisy audio signal
        
    References:
    -----------
    - Pink noise: Power spectral density ~ 1/f (Voss & Clarke, 1975)
    - Brown noise: Power spectral density ~ 1/f^2 (Brownian motion)
    """
    np.random.seed(seed)
    n_samples = len(audio)
    
    if noise_type == "white":
        noise = np.random.randn(n_samples)
    elif noise_type == "pink":
        # Pink noise via spectral shaping
        freqs = np.fft.rfftfreq(n_samples, 1/sr)
        freqs[0] = 1  # Avoid division by zero
        pink_filter = 1 / np.sqrt(freqs)
        white_noise = np.random.randn(n_samples)
        noise = np.fft.irfft(np.fft.rfft(white_noise) * pink_filter, n_samples)
    elif noise_type == "brown":
        # Brown noise via cumulative sum of white noise
        white_noise = np.random.randn(n_samples)
        noise = np.cumsum(white_noise)
        noise = noise - np.mean(noise)  # Remove DC offset
    else:
        raise ValueError(f"Unknown noise type: {noise_type}")
    
    # Normalize noise
    noise = noise / np.std(noise)
    
    # Calculate signal power and noise power
    signal_power = np.mean(audio ** 2)
    noise_power = signal_power / (10 ** (snr_db / 10))
    
    # Scale noise to achieve desired SNR
    noise = noise * np.sqrt(noise_power)
    
    return audio + noise


def extract_scalar_metrics(result: dict, target_metrics: list) -> dict:
    """Extract only scalar metrics from result dictionary."""
    scalars = {}
    for key in target_metrics:
        if key in result:
            val = result[key]
            if isinstance(val, (int, float, np.integer, np.floating)):
                scalars[key] = float(val)
            elif isinstance(val, np.ndarray) and val.size == 1:
                scalars[key] = float(val.item())
    return scalars


def run_sensitivity_analysis():
    """Main function to run Fourier Balance and Chord sensitivity analysis."""
    print("=" * 70)
    print("  FOURIER BALANCE & CHORD SENSITIVITY ANALYSIS")
    print("=" * 70)
    print(f"  Start time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Setup
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    set_config_path(str(CONFIG_PATH))
    cfg = get_config()
    
    # Find audio files
    audio_files = list(DATA_DIR.glob("*.wav"))[:5]  # Limit to 5 files for speed
    print(f"  Audio files: {len(audio_files)}")
    
    # Initialize results storage
    all_results = []
    
    # ==========================================================================
    # STEP 1: Parameter Sensitivity (No Noise)
    # ==========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 1] Parameter Sensitivity Analysis")
    print("-" * 70)
    
    # Create single metrics computer
    from tethys_system.analysis.sensitivity_computer import get_analyzer_classes_from_config
    analyzer_classes = get_analyzer_classes_from_config(cfg)
    computer = UnifiedMetricsComputer(cfg, analyzer_classes)
    
    for variant_name, overrides in PARAMETER_VARIANTS.items():
        print(f"\n  Variant: {variant_name}")
        
        for audio_path in audio_files:
            try:
                # Compute metrics with overrides
                result = computer.compute_for_variant(str(audio_path), overrides if overrides else {})
                
                # Extract scalar metrics
                scalars = extract_scalar_metrics(result, TARGET_METRICS)
                
                # Add metadata
                scalars["variant_id"] = variant_name
                scalars["audio_file"] = audio_path.name
                scalars["noise_type"] = "none"
                scalars["snr_db"] = float("inf")
                scalars["timestamp"] = datetime.now().isoformat()
                
                all_results.append(scalars)
                print(f"    [OK] {audio_path.name}")
                
            except Exception as e:
                print(f"    [ERR] {audio_path.name}: {e}")
    
    # ==========================================================================
    # STEP 2: Noise Robustness Testing
    # ==========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 2] Noise Robustness Testing")
    print("-" * 70)
    
    import librosa
    
    for noise_cfg in NOISE_CONFIGS:
        noise_type = noise_cfg["type"]
        snr_db = noise_cfg["snr_db"]
        print(f"\n  Noise: {noise_type} @ {snr_db} dB SNR")
        
        for audio_path in audio_files:
            try:
                # Load audio
                audio, sr = librosa.load(str(audio_path), sr=None, mono=True)
                
                # Add noise
                noisy_audio = add_noise(audio, sr, noise_type, snr_db)
                
                # Save to temp file
                import tempfile
                import soundfile as sf
                
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    sf.write(tmp.name, noisy_audio, sr)
                    temp_path = tmp.name
                
                try:
                    # Compute metrics on noisy audio
                    result = computer.compute_for_variant(temp_path, {})
                    
                    # Extract scalar metrics
                    scalars = extract_scalar_metrics(result, TARGET_METRICS)
                    
                    # Add metadata
                    scalars["variant_id"] = "BASELINE"
                    scalars["audio_file"] = audio_path.name
                    scalars["noise_type"] = noise_type
                    scalars["snr_db"] = snr_db
                    scalars["timestamp"] = datetime.now().isoformat()
                    
                    all_results.append(scalars)
                    print(f"    [OK] {audio_path.name}")
                    
                finally:
                    os.unlink(temp_path)
                    
            except Exception as e:
                print(f"    [ERR] {audio_path.name}: {e}")
    
    # ==========================================================================
    # STEP 3: Save Results
    # ==========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 3] Saving Results")
    print("-" * 70)
    
    df = pd.DataFrame(all_results)
    
    # Save raw results
    raw_path = OUTPUT_DIR / "fourier_chord_sensitivity_results.csv"
    df.to_csv(raw_path, index=False)
    print(f"  [OK] Raw results: {raw_path}")
    
    # ==========================================================================
    # STEP 4: Compute Sensitivity Statistics
    # ==========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 4] Computing Sensitivity Statistics")
    print("-" * 70)
    
    # Identify numeric metric columns
    metric_cols = [c for c in df.columns if c in TARGET_METRICS and df[c].dtype in ['float64', 'float32']]
    
    # 4a. Parameter sensitivity (compare variants to baseline)
    baseline_df = df[df["variant_id"] == "BASELINE"]
    param_sensitivity = []
    
    for variant_name in PARAMETER_VARIANTS.keys():
        if variant_name == "BASELINE":
            continue
        
        variant_df = df[df["variant_id"] == variant_name]
        
        for metric in metric_cols:
            baseline_val = baseline_df[metric].mean()
            variant_val = variant_df[metric].mean()
            
            if pd.notna(baseline_val) and pd.notna(variant_val) and baseline_val != 0:
                pct_change = (variant_val - baseline_val) / abs(baseline_val) * 100
                param_sensitivity.append({
                    "variant": variant_name,
                    "metric": metric,
                    "baseline_mean": baseline_val,
                    "variant_mean": variant_val,
                    "pct_change": pct_change,
                    "interpretation": "HIGH" if abs(pct_change) > 10 else "MEDIUM" if abs(pct_change) > 1 else "LOW"
                })
    
    param_df = pd.DataFrame(param_sensitivity)
    param_path = OUTPUT_DIR / "parameter_sensitivity.csv"
    param_df.to_csv(param_path, index=False)
    print(f"  [OK] Parameter sensitivity: {param_path}")
    
    # 4b. Noise robustness (compare noisy to clean)
    clean_df = df[(df["noise_type"] == "none") & (df["variant_id"] == "BASELINE")]
    noise_robustness = []
    
    for noise_type in ["white", "pink", "brown"]:
        for snr in [40, 20, 10]:
            noisy_df = df[(df["noise_type"] == noise_type) & (df["snr_db"] == snr)]
            
            if len(noisy_df) == 0:
                continue
            
            for metric in metric_cols:
                clean_val = clean_df[metric].mean()
                noisy_val = noisy_df[metric].mean()
                
                if pd.notna(clean_val) and pd.notna(noisy_val) and clean_val != 0:
                    pct_change = (noisy_val - clean_val) / abs(clean_val) * 100
                    noise_robustness.append({
                        "noise_type": noise_type,
                        "snr_db": snr,
                        "metric": metric,
                        "clean_mean": clean_val,
                        "noisy_mean": noisy_val,
                        "pct_change": pct_change,
                        "interpretation": "FRAGILE" if abs(pct_change) > 20 else "MODERATE" if abs(pct_change) > 5 else "ROBUST"
                    })
    
    noise_df = pd.DataFrame(noise_robustness)
    noise_path = OUTPUT_DIR / "noise_robustness.csv"
    noise_df.to_csv(noise_path, index=False)
    print(f"  [OK] Noise robustness: {noise_path}")
    
    # ==========================================================================
    # STEP 5: Summary Report
    # ==========================================================================
    print("\n" + "=" * 70)
    print("  SUMMARY REPORT")
    print("=" * 70)
    
    if len(param_df) > 0:
        print("\n  TOP 10 Most Sensitive Parameter-Metric Pairs:")
        top_param = param_df.nlargest(10, "pct_change", keep="first")
        for _, row in top_param.iterrows():
            print(f"    {row['variant']:25s} -> {row['metric']:20s}: {row['pct_change']:+6.1f}% ({row['interpretation']})")
    
    if len(noise_df) > 0:
        print("\n  NOISE FRAGILITY (>20% change):")
        fragile = noise_df[noise_df["interpretation"] == "FRAGILE"]
        if len(fragile) > 0:
            for _, row in fragile.head(10).iterrows():
                print(f"    {row['noise_type']:6s} @{row['snr_db']:2.0f}dB -> {row['metric']:20s}: {row['pct_change']:+6.1f}%")
        else:
            print("    [OK] No metrics show >20% sensitivity to noise")
    
    print(f"\n  Analysis complete. Output directory: {OUTPUT_DIR}")
    print("=" * 70)


if __name__ == "__main__":
    run_sensitivity_analysis()
