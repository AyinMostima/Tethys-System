# tethys_system/utils/config_schema.py
"""
Pydantic Configuration Schema for Tethys System.

Provides type-safe configuration validation with automatic JSON Schema generation.
This module ensures configuration correctness before runtime and enables
IDE autocompletion and documentation.

Usage:
    from tethys_system.utils.config_schema import TethysConfig
    
    # Validate existing config dict
    cfg = TethysConfig(**config_dict)
    
    # Generate JSON Schema
    schema = TethysConfig.model_json_schema()
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field, field_validator


# ===========================================================================
# Nested Configuration Models
# ===========================================================================

class DenoisingConfig(BaseModel):
    """Audio denoising configuration."""
    enabled: bool = Field(default=False, description="Enable spectral gating denoising")


class InputConfig(BaseModel):
    """Input data configuration."""
    audio_dir: str = Field(description="Directory containing audio files")
    file_extension: str = Field(default=".wav", description="Audio file extension filter")


class GlobalConfig(BaseModel):
    """Global system configuration."""
    device: Literal["cpu", "cuda"] = Field(default="cpu", description="Compute device")
    gain: float = Field(default=1.0, description="Microphone gain factor")
    vadc: float = Field(default=5.0, description="ADC reference voltage (V)")
    sensitivity: float = Field(default=-35.0, description="Microphone sensitivity (dB ref 1V/Pa)")
    seed: int = Field(default=42, description="Global random seed for reproducibility")
    lat: Optional[float] = Field(default=None, description="Latitude for location-aware analysis")
    lon: Optional[float] = Field(default=None, description="Longitude for location-aware analysis")
    denoising: DenoisingConfig = Field(default_factory=DenoisingConfig)
    checkpoint_path: str = Field(default="tethys_checkpoint.json", description="Main checkpoint file path")
    failed_files_checkpoint: str = Field(default="tethys_failed_files.json", description="Failed files checkpoint path")
    batch_size: int = Field(default=10, ge=1, description="Number of files per batch")
    batch_output_format: Literal["pkl", "xlsx"] = Field(default="pkl", description="Intermediate output format")


# ---------------------------------------------------------------------------
# Analyzer Configurations
# ---------------------------------------------------------------------------

class STFTConfig(BaseModel):
    """STFT parameters."""
    n_fft: int = Field(default=4096, ge=256, description="FFT window size")
    hop_length: int = Field(default=512, ge=64, description="Hop length in samples")
    win_length: Optional[int] = Field(default=None, description="Window length (defaults to n_fft)")
    window: str = Field(default="hann", description="Window function name")
    center: bool = Field(default=True, description="Center frames in STFT")


class ChromaConfig(BaseModel):
    """Chroma feature configuration."""
    backend: Literal["librosa_chroma_stft", "librosa_chroma_cqt", "pcset_argmin"] = Field(
        default="librosa_chroma_stft", description="Chroma computation backend"
    )
    n_fft: int = Field(default=4096, ge=256)
    hop_length: int = Field(default=2048, ge=64)
    window: str = Field(default="hann")
    center: bool = Field(default=True)
    f_ref: float = Field(default=440.0, gt=0, description="Reference frequency for A4 (Hz)")
    norm: Optional[float] = Field(default=None, description="Normalization type (None, 1, 2, 'inf')")


class AcousticTemporalConfig(BaseModel):
    """Acoustic temporal indices configuration."""
    db_threshold: float = Field(default=3, description="dB threshold for activity detection")
    reject_duration: float = Field(default=0.01, ge=0, description="Minimum duration to reject (seconds)")


class AcousticSpectrogramConfig(BaseModel):
    """Acoustic spectrogram configuration."""
    window: str = Field(default="hann")
    nperseg: int = Field(default=1024, ge=64)
    noverlap_ratio: float = Field(default=0.5, ge=0, le=1)


class FrequencyLimitsConfig(BaseModel):
    """Frequency band definitions for acoustic indices."""
    low: List[float] = Field(default=[0, 1500], description="Low frequency band [min, max] Hz")
    mid: List[float] = Field(default=[1500, 8000], description="Mid frequency band [min, max] Hz")
    high: List[float] = Field(default=[8000, 20000], description="High frequency band [min, max] Hz")


class AcousticMaskConfig(BaseModel):
    """Spectrogram masking parameters."""
    param1: float = Field(default=6)
    param2: float = Field(default=0.5)


class AcousticAnalyzerConfig(BaseModel):
    """Acoustic indices analyzer configuration."""
    enabled: bool = Field(default=True)
    include_per_bin_indices: bool = Field(default=True, description="Include per-frequency-bin indices")
    temporal: AcousticTemporalConfig = Field(default_factory=AcousticTemporalConfig)
    spectrogram: AcousticSpectrogramConfig = Field(default_factory=AcousticSpectrogramConfig)
    frequency_limits: FrequencyLimitsConfig = Field(default_factory=FrequencyLimitsConfig)
    mask: AcousticMaskConfig = Field(default_factory=AcousticMaskConfig)
    r_compatible: Literal["soundecology", "seewave"] = Field(default="soundecology")
    verbose: bool = Field(default=False)


class NoveltySTFTConfig(BaseModel):
    """Novelty STFT configuration."""
    n_fft: int = Field(default=2048)
    hop_length: int = Field(default=256)
    window: str = Field(default="hann")
    center: bool = Field(default=False)


class EventfulnessNoveltyConfig(BaseModel):
    """Eventfulness novelty function configuration."""
    stft: NoveltySTFTConfig = Field(default_factory=NoveltySTFTConfig)
    power: float = Field(default=2.0, ge=0)
    log_gamma: float = Field(default=10.0, gt=0, description="Log compression factor")
    smooth_frames: int = Field(default=3, ge=1, description="Smoothing window size in frames")
    normalize: bool = Field(default=True)


class EventfulnessPeaksConfig(BaseModel):
    """Peak detection configuration for eventfulness."""
    height_method: Literal["mean", "median", "p75", "mad", "fixed"] = Field(
        default="mean", description="Threshold computation method"
    )
    height_fixed: Optional[float] = Field(default=None, description="Fixed threshold (if method='fixed')")
    height_scale: float = Field(default=1.0, gt=0, description="Threshold scale factor")
    min_distance_sec: float = Field(default=0.1, gt=0, description="Minimum peak distance (seconds)")
    prominence: Optional[float] = Field(default=None, description="Minimum peak prominence")


class EventfulnessAnalyzerConfig(BaseModel):
    """Eventfulness (T metrics) analyzer configuration."""
    enabled: bool = Field(default=True)
    novelty: EventfulnessNoveltyConfig = Field(default_factory=EventfulnessNoveltyConfig)
    peaks: EventfulnessPeaksConfig = Field(default_factory=EventfulnessPeaksConfig)


class HMMConfig(BaseModel):
    """Hidden Markov Model configuration for chord smoothing."""
    enabled: bool = Field(default=True)
    target_chord_duration_sec: Optional[float] = Field(
        default=2.0, gt=0,
        description="Target chord duration in seconds for auto-deriving self_transition_prob (FMP: 1-2s)"
    )
    self_transition_prob: Optional[float] = Field(
        default=None, ge=0, le=1,
        description="HMM self-transition probability. If None, auto-derived from target_chord_duration_sec."
    )
    observation_method: Literal["softmax", "log"] = Field(default="softmax")
    observation_temperature: float = Field(default=1.0, gt=0)
    initial_distribution: Literal["uniform", "prior"] = Field(default="uniform")



class PitchTrackingConfig(BaseModel):
    """Ecological pitch topology and tracking configuration."""
    enabled: bool = Field(default=True)
    
    # Module A: Thresholding
    threshold_method: Literal["adaptive_std", "otsu", "top_k", "fixed"] = Field(
        default="otsu", description="Method to separate signal from noise"
    )
    threshold_value: float = Field(default=1.0, description="Parameter for threshold (e.g., std multiplier or k)")
    
    # Module C: Temporal Continuity
    smoothing_method: Literal["median", "none"] = Field(default="median")
    smoothing_window: int = Field(default=5, ge=1, description="Window size for smoothing (odd number)")
    enable_gap_bridging: bool = Field(default=True, description="Use morphological closing to bridge short gaps")


class ChordTemplateConfig(BaseModel):
    """Chord template configuration."""
    harmonic_decay: float = Field(default=0.9, ge=0, le=1)
    include_nonchord: bool = Field(default=False)


class ChordAnalyzerConfig(BaseModel):
    """Chord analyzer configuration."""
    enabled: bool = Field(default=True)
    stft: STFTConfig = Field(default_factory=STFTConfig)
    template: ChordTemplateConfig = Field(default_factory=ChordTemplateConfig)
    hmm: HMMConfig = Field(default_factory=HMMConfig)
    
    # --- NEW FIELD ---
    pitch_tracking: PitchTrackingConfig = Field(default_factory=PitchTrackingConfig)
    # -----------------
    
    filtering: Dict[str, Any] = Field(default_factory=dict) # To support the filtering params seen in code
    tuning: Dict[str, Any] = Field(default_factory=dict) # To support tuning params
    pcset: Dict[str, Any] = Field(default_factory=dict) # To support pcset params

    chroma_backend: str = Field(default="librosa_chroma_stft")
    compute_fourier_balance: bool = Field(default=False)


class AnalyzerConfig(BaseModel):
    """Container for all analyzer configurations."""
    chroma: ChromaConfig = Field(default_factory=ChromaConfig)
    acoustic: AcousticAnalyzerConfig = Field(default_factory=AcousticAnalyzerConfig)
    eventfulness: EventfulnessAnalyzerConfig = Field(default_factory=EventfulnessAnalyzerConfig)
    chord: ChordAnalyzerConfig = Field(default_factory=ChordAnalyzerConfig)
    # Add other analyzers as needed


# ---------------------------------------------------------------------------
# Sensitivity Analysis Configuration
# ---------------------------------------------------------------------------

class SensitivitySubsetConfig(BaseModel):
    """File subset sampling configuration."""
    n_files: int = Field(default=50, ge=1, description="Number of files to sample")
    seed: int = Field(default=42, description="Random seed for sampling")
    strategy: Literal["random", "stratified"] = Field(default="random")


class SensitivityConfig(BaseModel):
    """Sensitivity analysis configuration."""
    enabled: bool = Field(default=False)
    output_dir: str = Field(default="outputs/sensitivity_results")
    subset: SensitivitySubsetConfig = Field(default_factory=SensitivitySubsetConfig)
    parameter_grid: Dict[str, List[Any]] = Field(
        default_factory=dict, 
        description="Parameter grid for Cartesian sweep"
    )
    max_variants: Optional[int] = Field(default=200, description="Maximum number of variants to evaluate")


class AnalysisConfig(BaseModel):
    """Analysis-level configuration."""
    sensitivity: SensitivityConfig = Field(default_factory=SensitivityConfig)


# ===========================================================================
# Main Configuration Model
# ===========================================================================

class TethysConfig(BaseModel):
    """
    Root configuration model for Tethys Soundscape Analysis System.
    
    This model provides full type validation and JSON Schema generation.
    """
    input: InputConfig = Field(description="Input data configuration")
    global_: GlobalConfig = Field(default_factory=GlobalConfig, alias="global")
    analyzer: AnalyzerConfig = Field(default_factory=AnalyzerConfig)
    analysis: AnalysisConfig = Field(default_factory=AnalysisConfig)
    
    class Config:
        populate_by_name = True  # Allow using 'global' as alias
        extra = "allow"  # Allow additional fields not in schema


def validate_config(config_dict: Dict[str, Any]) -> TethysConfig:
    """
    Validate a configuration dictionary against the Tethys schema.
    
    Args:
        config_dict: Raw configuration dictionary (e.g., from JSON)
    
    Returns:
        Validated TethysConfig object
    
    Raises:
        pydantic.ValidationError: If validation fails
    """
    return TethysConfig(**config_dict)


def generate_json_schema() -> Dict[str, Any]:
    """
    Generate JSON Schema for Tethys configuration.
    
    Returns:
        JSON Schema as dictionary
    """
    return TethysConfig.model_json_schema()
