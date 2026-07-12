# tethys_system/analysis/parameter_registry.py
"""
Parameter Registry for Sensitivity Analysis

Defines all tunable parameters for each analyzer with their types, ranges, 
defaults, and descriptions. This enables systematic parameter grid generation
and configuration validation.

References:
    - Sueur, J. et al. (2008). Rapid acoustic survey for biodiversity appraisal.
    - Villanueva-Rivera, L.J. et al. (2011). A primer of acoustic analysis.
    
Mathematical context:
    Each parameter affects specific metric computations:
    - STFT params (n_fft, hop_length) affect frequency/time resolution
    - Window functions affect spectral leakage characteristics
    - Threshold params affect peak/event detection sensitivity
"""
from __future__ import annotations

from typing import Any, Dict, List, Union

# Type definitions for parameter specifications
ParameterSpec = Dict[str, Any]
AnalyzerParams = Dict[str, ParameterSpec]


PARAMETER_REGISTRY: Dict[str, AnalyzerParams] = {
    # ==========================================================================
    # Acoustic Analyzer (MAAD-based indices)
    # ==========================================================================
    "acoustic": {
        "spectrogram.nperseg": {
            "type": "int",
            "range": [256, 512, 1024, 2048, 4096],
            "default": 1024,
            "sensitive": "HIGH",
            "description": "STFT window size (samples). Affects frequency resolution."
        },
        "spectrogram.noverlap_ratio": {
            "type": "float",
            "range": [0.0, 0.25, 0.5, 0.75, 0.875],
            "default": 0.5,
            "sensitive": "MEDIUM",
            "description": "Overlap ratio (noverlap = nperseg * ratio). Affects time resolution."
        },
        "spectrogram.window": {
            "type": "str",
            "range": ["hann", "hamming", "blackman", "flattop", "boxcar"],
            "default": "hann",
            "sensitive": "LOW",
            "description": "Window function. Affects spectral leakage."
        },
        "temporal.db_threshold": {
            "type": "float",
            "range": [-30, -20, -10, -3, 0],
            "default": -20,
            "sensitive": "MEDIUM",
            "description": "Activity detection threshold in dB."
        },
    },
    
    # ==========================================================================
    # Harmonic Topology Analyzer (H metrics)
    # ==========================================================================
    "harmonic_topology": {
        "stft.n_fft": {
            "type": "int",
            "range": [2048, 4096, 8192],
            "default": 4096,
            "sensitive": "MEDIUM",
            "description": "FFT size for chroma computation."
        },
        "stft.hop_length": {
            "type": "int",
            "range": [1024, 2048, 4096],
            "default": 2048,
            "sensitive": "MEDIUM",
            "description": "Hop length for STFT."
        },
        "chroma.power": {
            "type": "float",
            "range": [0.5, 1.0, 2.0, 3.0, 4.0],
            "default": 2.0,
            "sensitive": "MEDIUM",
            "description": "Power exponent for chroma energy weighting."
        },
        "norm": {
            "type": "str",
            "range": ["max", "sum"],
            "default": "max",
            "sensitive": "LOW",
            "description": "Pitch-class vector normalization method."
        },
        "aggregation": {
            "type": "str",
            "range": ["global_sum", "frame_mean"],
            "default": "global_sum",
            "sensitive": "MEDIUM",
            "description": "Chroma aggregation strategy."
        },
    },
    
    # ==========================================================================
    # Eventfulness Analyzer (T metrics)
    # ==========================================================================
    "eventfulness": {
        "peaks.height_method": {
            "type": "str",
            "range": ["mean", "median", "p75", "mad"],
            "default": "mean",
            "sensitive": "HIGH",
            "description": "Method for computing peak detection threshold."
        },
        "peaks.height_scale": {
            "type": "float",
            "range": [0.5, 1.0, 1.5, 2.0],
            "default": 1.0,
            "sensitive": "MEDIUM",
            "description": "Multiplier for height threshold."
        },
        "peaks.min_distance_sec": {
            "type": "float",
            "range": [0.05, 0.1, 0.15, 0.2],
            "default": 0.1,
            "sensitive": "MEDIUM",
            "description": "Minimum time between detected peaks (seconds)."
        },
        "novelty.log_gamma": {
            "type": "float",
            "range": [5.0, 10.0, 20.0, 50.0],
            "default": 10.0,
            "sensitive": "MEDIUM",
            "description": "Log compression parameter for novelty."
        },
        "novelty.smooth_frames": {
            "type": "int",
            "range": [1, 3, 5, 7],
            "default": 3,
            "sensitive": "LOW",
            "description": "Smoothing window size (frames)."
        },
    },
    
    # ==========================================================================
    # Chord Analyzer
    # ==========================================================================
    "chord": {
        "stft.n_fft": {
            "type": "int",
            "range": [2048, 4096, 8192, 16384],
            "default": 4096,
            "sensitive": "MEDIUM",
            "description": "FFT size for chord analysis."
        },
        "stft.hop_length": {
            "type": "int",
            "range": [256, 512, 1024, 2048, 4096],
            "default": 512,
            "sensitive": "MEDIUM",
            "description": "Hop length for chord STFT (Muller FMP: 10+ Hz feature rate)."
        },
        "template.harmonic_decay": {
            "type": "float",
            "range": [0.5, 0.7, 0.9, 0.95],
            "default": 0.9,
            "sensitive": "MEDIUM",
            "description": "Harmonic template decay factor."
        },
        "hmm.target_chord_duration_sec": {
            "type": "float",
            "range": [0.5, 1.0, 2.0, 5.0, 10.0],
            "default": 2.0,
            "sensitive": "HIGH",
            "description": "Target chord duration for auto-deriving self_transition_prob (FMP: 1-2s)."
        },
        "hmm.self_transition_prob": {
            "type": "float",
            "range": [0.85, 0.90, 0.95, 0.99, 0.999],
            "default": 0.9,
            "sensitive": "HIGH",
            "description": "HMM self-transition probability (Cho & Bello 2014: 0.85 default)."
        },
    },
    
    # ==========================================================================
    # Tempo Analyzer
    # ==========================================================================
    "tempo": {
        "n_fft": {
            "type": "int",
            "range": [512, 1024, 2048],
            "default": 1024,
            "sensitive": "MEDIUM",
            "description": "FFT size for tempo analysis."
        },
        "hop_length": {
            "type": "int",
            "range": [128, 256, 512],
            "default": 256,
            "sensitive": "MEDIUM",
            "description": "Hop length for novelty computation."
        },
        "gamma_spectral": {
            "type": "float",
            "range": [30.0, 50.0, 100.0, 200.0, 300.0],
            "default": 100.0,
            "sensitive": "MEDIUM",
            "description": "Log compression parameter for spectral novelty."
        },
        "gamma_complex": {
            "type": "float",
            "range": [3.0, 5.0, 10.0, 20.0, 30.0],
            "default": 10.0,
            "sensitive": "MEDIUM",
            "description": "Log compression parameter for complex novelty."
        },
        "local_average_frames_spectral": {
            "type": "int",
            "range": [5, 10, 15, 20],
            "default": 10,
            "sensitive": "LOW",
            "description": "Local average window size for spectral novelty."
        },
        "plp_peak_prominence": {
            "type": "float",
            "range": [0.005, 0.01, 0.02, 0.05, 0.1],
            "default": 0.02,
            "sensitive": "HIGH",
            "description": "Peak prominence threshold for PLP."
        },
        "tempo_min": {
            "type": "int",
            "range": [20, 30, 40, 60],
            "default": 30,
            "sensitive": "HIGH",
            "description": "Minimum tempo (BPM) for detection."
        },
        "tempo_max": {
            "type": "int",
            "range": [200, 300, 400, 600, 900],
            "default": 600,
            "sensitive": "HIGH",
            "description": "Maximum tempo (BPM) for detection."
        },
    },
    
    # ==========================================================================
    # Dissonance Analyzer
    # ==========================================================================
    "dissonance": {
        "fft.n_fft": {
            "type": "int",
            "range": [2048, 4096, 8192, 16384],
            "default": 4096,
            "sensitive": "HIGH",
            "description": "FFT size for dissonance computation."
        },
        "fft.hop_length": {
            "type": "int",
            "range": [1024, 2048, 4096],
            "default": 2048,
            "sensitive": "MEDIUM",
            "description": "Hop length for STFT."
        },
        "dissonance_function.sigma": {
            "type": "float",
            "range": [5, 10, 15, 20, 30],
            "default": 15,
            "sensitive": "HIGH",
            "description": "Critical band width parameter."
        },
        "dissonance_function.peak_frequency": {
            "type": "int",
            "range": [20, 33, 40, 50, 60],
            "default": 33,
            "sensitive": "MEDIUM",
            "description": "Peak dissonance frequency (Hz)."
        },
    },
    
    # ==========================================================================
    # BirdNET Analyzer
    # ==========================================================================
    "birdnet": {
        "parameters.min_confidence": {
            "type": "float",
            "range": [0.01, 0.05, 0.1, 0.2, 0.3, 0.5],
            "default": 0.1,
            "sensitive": "HIGH",
            "description": "Minimum confidence threshold for detections."
        },
        "parameters.max_detections": {
            "type": "int",
            "range": [1, 3, 5, 10],
            "default": 5,
            "sensitive": "LOW",
            "description": "Maximum number of species to return."
        },
        "parameters.overlap": {
            "type": "float",
            "range": [0, 0.25, 0.5],
            "default": 0,
            "sensitive": "MEDIUM",
            "description": "Overlap fraction for sliding window analysis."
        },
    },
    
    # ==========================================================================
    # YAMNet Analyzer
    # ==========================================================================
    "yamnet": {
        "parameters.top_k": {
            "type": "int",
            "range": [1, 3, 5, 10],
            "default": 5,
            "sensitive": "LOW",
            "description": "Number of top classes to return."
        },
        "parameters.confidence_threshold": {
            "type": "float",
            "range": [0.0, 0.1, 0.3, 0.5],
            "default": 0.1,
            "sensitive": "HIGH",
            "description": "Minimum confidence for predictions."
        },
    },
    
    # ==========================================================================
    # Tonnetz Analyzer
    # ==========================================================================
    "tonnetz": {
        "stft.n_fft": {
            "type": "int",
            "range": [2048, 4096, 8192],
            "default": 4096,
            "sensitive": "MEDIUM",
            "description": "FFT size for Tonnetz computation."
        },
        "stft.hop_length": {
            "type": "int",
            "range": [512, 1024, 2048],
            "default": 1024,
            "sensitive": "MEDIUM",
            "description": "Hop length for chroma."
        },
        "stft.n_chroma": {
            "type": "int",
            "range": [12, 24, 36],
            "default": 12,
            "sensitive": "LOW",
            "description": "Number of chroma bins."
        },
        "semantic.frame_rate": {
            "type": "int",
            "range": [5, 10, 15, 20, 30],
            "default": 10,
            "sensitive": "MEDIUM",
            "description": "Frame rate for semantic analysis."
        },
        "semantic.hmm_transition_probability": {
            "type": "float",
            "range": [0.2, 0.3, 0.5, 0.7, 0.8],
            "default": 0.5,
            "sensitive": "HIGH",
            "description": "HMM transition probability for trajectory smoothing."
        },
    },
    
    # ==========================================================================
    # Musical Analyzer
    # ==========================================================================
    "musical": {
        "parameters.fps_tempo": {
            "type": "int",
            "range": [50, 100, 200],
            "default": 100,
            "sensitive": "MEDIUM",
            "description": "Frames per second for tempo analysis."
        },
        "parameters.fps_onset": {
            "type": "int",
            "range": [50, 100, 200],
            "default": 100,
            "sensitive": "MEDIUM",
            "description": "Frames per second for onset detection."
        },
        "parameters.onset_peak_threshold": {
            "type": "float",
            "range": [0.3, 0.5, 0.7],
            "default": 0.5,
            "sensitive": "HIGH",
            "description": "Peak threshold for onset detection."
        },
        "parameters.onset_pre_avg": {
            "type": "float",
            "range": [0.05, 0.1, 0.2],
            "default": 0.1,
            "sensitive": "LOW",
            "description": "Pre-average window for onset detection."
        },
        "parameters.onset_post_avg": {
            "type": "float",
            "range": [0.05, 0.1, 0.2],
            "default": 0.1,
            "sensitive": "LOW",
            "description": "Post-average window for onset detection."
        },
    },
}


def get_parameter_spec(analyzer: str, param_path: str) -> ParameterSpec:
    """
    Get parameter specification for a given analyzer and parameter path.
    
    Args:
        analyzer: Analyzer name (e.g., "acoustic", "harmonic_topology")
        param_path: Parameter path (e.g., "spectrogram.nperseg")
    
    Returns:
        Parameter specification dict or empty dict if not found
    """
    analyzer_params = PARAMETER_REGISTRY.get(analyzer, {})
    return analyzer_params.get(param_path, {})


def get_all_parameters(analyzer: str) -> Dict[str, ParameterSpec]:
    """
    Get all parameters for a given analyzer.
    
    Args:
        analyzer: Analyzer name
    
    Returns:
        Dict of parameter paths to specifications
    """
    return PARAMETER_REGISTRY.get(analyzer, {})


def validate_parameter_value(analyzer: str, param_path: str, value: Any) -> bool:
    """
    Validate if a parameter value is within its defined range.
    
    For int/float types, uses numeric comparison with tolerance.
    For str types, uses exact match.
    
    Args:
        analyzer: Analyzer name
        param_path: Parameter path
        value: Value to validate
    
    Returns:
        True if valid, False otherwise
    """
    spec = get_parameter_spec(analyzer, param_path)
    if not spec:
        return True  # Unknown params pass by default
    
    valid_range = spec.get("range", [])
    if not valid_range:
        return True
    
    param_type = spec.get("type", "")
    
    if param_type == "int":
        # For int, convert and check against list
        try:
            int_val = int(value)
            return int_val in [int(v) for v in valid_range]
        except (ValueError, TypeError):
            return False
    
    elif param_type == "float":
        # For float, check if value is close to any in range
        try:
            float_val = float(value)
            for v in valid_range:
                if abs(float_val - float(v)) < 1e-9:
                    return True
            return False
        except (ValueError, TypeError):
            return False
    
    else:
        # For str, bool: exact match
        return value in valid_range

