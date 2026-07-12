# tethys_system/analysis/sensitivity_computer.py
"""
Unified Metrics Computer for Sensitivity Analysis

Provides a unified interface for computing metrics from ANY analyzer
with parameter variants. Replaces the hardcoded compute_metrics_for_variant
function that only supported H/T metrics.

References:
    - Saltelli, A. et al. (2008). Global Sensitivity Analysis.
    
Design:
    - Reuses existing analyzer classes instead of duplicating computation logic
    - Builds variant configurations by deep-copying and applying overrides
    - Handles different analyzer output formats (DataFrame, tuple, etc.)
"""
from __future__ import annotations

import copy
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type, Union

import numpy as np
import pandas as pd


# =============================================================================
# Module-level Constants
# =============================================================================

# Explicit mapping for analyzer class names to config names
ANALYZER_NAME_MAP: Dict[str, str] = {
    "HarmonicTopologyAnalyzer": "harmonic_topology",
    "EventfulnessAnalyzer": "eventfulness",
    "BirdNetAnalyzer": "birdnet",
    "YamnetAnalyzer": "yamnet",
    "AcousticAnalyzer": "acoustic",
    "ChordAnalyzer": "chord",
    "TempoAnalyzer": "tempo",
    "DissonanceAnalyzer": "dissonance",
    "MusicalAnalyzer": "musical",
    "TonnetzAnalyzer": "tonnetz",
}

# Time series statistics levels
TS_STATISTICS_LEVELS = ("minimal", "basic", "full")


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class VariantConfig:
    """Container for a parameter variant configuration."""
    variant_id: str
    overrides: Dict[str, Any]
    config: Any  # Modified config object


# =============================================================================
# VariantConfigBuilder
# =============================================================================

class VariantConfigBuilder:
    """Build modified config with parameter overrides for any analyzer."""
    
    def __init__(self, base_cfg: Any):
        """
        Initialize with base configuration.
        
        Args:
            base_cfg: Original configuration object
        """
        self.base_cfg = base_cfg
        self._cache: Dict[str, Any] = {}
    
    @staticmethod
    def _deep_copy_config(cfg: Any) -> Any:
        """
        Deep copy a configuration object.
        
        Handles both dict-like and object-like configs,
        including tuple and set types.
        """
        if hasattr(cfg, '__dict__'):
            # Object-like config - copy recursively
            new_cfg = copy.copy(cfg)
            for key, value in cfg.__dict__.items():
                if hasattr(value, '__dict__') and not callable(value):
                    setattr(new_cfg, key, VariantConfigBuilder._deep_copy_config(value))
                elif isinstance(value, (dict, list, tuple, set)):
                    setattr(new_cfg, key, copy.deepcopy(value))
            return new_cfg
        elif isinstance(cfg, (dict, list, tuple, set)):
            return copy.deepcopy(cfg)
        else:
            return cfg
    
    @staticmethod
    def _set_nested_value(
        obj: Any, 
        path: str, 
        value: Any, 
        strict: bool = False
    ) -> bool:
        """
        Set a nested value in an object using dot-separated path.
        
        Args:
            obj: Target object
            path: Dot-separated path (e.g., "analyzer.acoustic.spectrogram.nperseg")
            value: Value to set
            strict: If True, fail when path doesn't exist instead of creating it
        
        Returns:
            True if successful, False if path doesn't exist (strict mode)
        """
        parts = path.split(".")
        current = obj
        
        for i, part in enumerate(parts[:-1]):
            if hasattr(current, part):
                current = getattr(current, part)
            elif isinstance(current, dict) and part in current:
                current = current[part]
            else:
                if strict:
                    return False
                # Path doesn't exist - create it
                if hasattr(current, '__dict__'):
                    # Create an empty namespace object
                    new_obj = type('Config', (), {})()
                    setattr(current, part, new_obj)
                    current = new_obj
                elif isinstance(current, dict):
                    current[part] = {}
                    current = current[part]
                else:
                    return False  # Cannot set
        
        # Set final value
        final_key = parts[-1]
        if hasattr(current, final_key) or hasattr(current, '__dict__'):
            setattr(current, final_key, value)
            return True
        elif isinstance(current, dict):
            current[final_key] = value
            return True
        
        return False
    
    def build_variant(self, overrides: Dict[str, Any], use_cache: bool = True) -> Any:
        """
        Apply parameter overrides to base config.
        
        Args:
            overrides: Dict like {"analyzer.acoustic.spectrogram.nperseg": 1024}
            use_cache: If True, cache and reuse variant configs
        
        Returns:
            New config with overrides applied (deep copy)
        """
        if use_cache:
            # Create cache key
            cache_key = str(sorted(overrides.items()))
            if cache_key in self._cache:
                return self._cache[cache_key]
        
        # Deep copy base config
        variant_cfg = self._deep_copy_config(self.base_cfg)
        
        # Apply each override
        for path, value in overrides.items():
            self._set_nested_value(variant_cfg, path, value)
        
        # Cache and return
        if use_cache:
            self._cache[cache_key] = variant_cfg
        
        return variant_cfg
    
    def clear_cache(self) -> None:
        """Clear the configuration cache."""
        self._cache.clear()


# =============================================================================
# UnifiedMetricsComputer
# =============================================================================

class UnifiedMetricsComputer:
    """
    Compute metrics for ANY analyzer with parameter variants.
    
    This class replaces the hardcoded compute_metrics_for_variant function
    by dynamically instantiating and running enabled analyzers.
    """
    
    def __init__(
        self, 
        base_cfg: Any, 
        analyzer_classes: List[Type] = None,
        ts_statistics: str = "basic",
        include_duration: bool = False
    ):
        """
        Initialize the metrics computer.
        
        Args:
            base_cfg: Base configuration object
            analyzer_classes: List of analyzer classes to use. 
                             If None, will be determined from config.
            ts_statistics: Level of detail for time series statistics
                - "minimal": only _mean
                - "basic": _mean, _std, _min, _max, _len
                - "full": + _median, _q25, _q75
            include_duration: If True, include audio duration in results
        """
        self.base_cfg = base_cfg
        self.config_builder = VariantConfigBuilder(base_cfg)
        self.analyzer_classes = analyzer_classes or []
        
        if ts_statistics not in TS_STATISTICS_LEVELS:
            raise ValueError(f"ts_statistics must be one of {TS_STATISTICS_LEVELS}")
        self.ts_statistics = ts_statistics
        self.include_duration = include_duration
    
    def compute_for_variant(
        self, 
        audio_path: str, 
        overrides: Dict[str, Any],
        enabled_analyzers: List[str] = None
    ) -> Dict[str, Any]:
        """
        Compute all metrics for a parameter variant.
        
        Args:
            audio_path: Path to audio file
            overrides: Parameter overrides dict
            enabled_analyzers: Optional list of analyzer names to use
                              (e.g., ["acoustic", "harmonic_topology"])
        
        Returns:
            Dict containing all computed metrics
        """
        # Build variant config
        variant_cfg = self.config_builder.build_variant(overrides)
        
        # Initialize results with metadata
        results: Dict[str, Any] = {
            "audio_path": audio_path,
        }
        
        # Add duration if requested
        if self.include_duration:
            results["duration_s"] = self._get_audio_duration(audio_path)
        
        # Run each analyzer
        for analyzer_class in self.analyzer_classes:
            # Check if this analyzer should be included
            analyzer_name = self._get_analyzer_name(analyzer_class)
            if enabled_analyzers and analyzer_name not in enabled_analyzers:
                continue
            
            try:
                # Instantiate and run analyzer
                instance = analyzer_class(audio_path, variant_cfg)
                result = instance.run()
                
                # Process result based on format
                metrics = self._extract_metrics_from_result(result, analyzer_name)
                results.update(metrics)
                
            except Exception as e:
                # Log error but continue with other analyzers
                print(f"[sensitivity] Error in {analyzer_name}: {e}")
                continue
        
        return results
    
    def compute_for_variant_batch(
        self,
        audio_paths: List[str],
        overrides: Dict[str, Any],
        n_jobs: int = 1,
        show_progress: bool = False,
        enabled_analyzers: List[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Compute metrics for multiple files with the same variant config.
        
        Args:
            audio_paths: List of audio file paths
            overrides: Parameter overrides (same for all files)
            n_jobs: Number of parallel jobs
            show_progress: Print progress bar (requires tqdm)
            enabled_analyzers: Optional list of analyzer names to use
        
        Returns:
            List of result dictionaries
        """
        from joblib import Parallel, delayed
        
        if n_jobs == 1:
            # Sequential execution
            results = []
            iterator = audio_paths
            if show_progress:
                try:
                    from tqdm import tqdm
                    iterator = tqdm(audio_paths, desc="Computing variants")
                except ImportError:
                    pass
            for p in iterator:
                results.append(self.compute_for_variant(p, overrides, enabled_analyzers))
            return results
        
        # Parallel execution
        if show_progress:
            try:
                from tqdm import tqdm
                results = Parallel(n_jobs=n_jobs)(
                    delayed(self.compute_for_variant)(p, overrides, enabled_analyzers) 
                    for p in tqdm(audio_paths, desc="Computing variants")
                )
            except ImportError:
                results = Parallel(n_jobs=n_jobs)(
                    delayed(self.compute_for_variant)(p, overrides, enabled_analyzers) 
                    for p in audio_paths
                )
        else:
            results = Parallel(n_jobs=n_jobs)(
                delayed(self.compute_for_variant)(p, overrides, enabled_analyzers) 
                for p in audio_paths
            )
        
        return results
    
    def _get_audio_duration(self, audio_path: str) -> float:
        """Get audio duration without loading full file."""
        try:
            import librosa
            return float(librosa.get_duration(filename=audio_path))
        except Exception:
            return float("nan")
    
    def _get_analyzer_name(self, analyzer_class: Type) -> str:
        """
        Extract analyzer name from class name.
        
        Uses explicit mapping for consistency with config names.
        """
        class_name = analyzer_class.__name__
        
        # Use explicit mapping first
        if class_name in ANALYZER_NAME_MAP:
            return ANALYZER_NAME_MAP[class_name]
        
        # Fallback: CamelCase to snake_case
        name = class_name.replace("Analyzer", "")
        result = []
        for i, c in enumerate(name):
            if c.isupper() and i > 0:
                result.append("_")
            result.append(c.lower())
        return "".join(result)
    
    def _extract_metrics_from_result(
        self, 
        result: Union[pd.DataFrame, Tuple, None],
        analyzer_name: str
    ) -> Dict[str, Any]:
        """
        Extract metrics from analyzer result.
        
        Handles different return formats:
        - DataFrame: Extract first row as dict
        - Tuple (df_main, df_per_bin): Extract from both
        - None: Return empty dict
        """
        metrics = {}
        
        if result is None:
            return metrics
        
        if isinstance(result, tuple):
            # AcousticAnalyzer with per_bin indices returns tuple
            df_main, df_per_bin = result
            if df_main is not None and not df_main.empty:
                metrics.update(self._df_to_dict(df_main))
            if df_per_bin is not None and not df_per_bin.empty:
                # Add prefix to per_bin columns
                for col in df_per_bin.columns:
                    val = df_per_bin[col].iloc[0]
                    metrics[f"per_bin_{col}"] = val
        
        elif isinstance(result, pd.DataFrame):
            if not result.empty:
                metrics.update(self._df_to_dict(result))
        
        return metrics
    
    def _df_to_dict(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Convert DataFrame first row to dict, handling special types.
        
        Converts numpy types to Python types, and extracts statistics
        from arrays and lists based on ts_statistics level.
        """
        result = {}
        if df.empty:
            return result
        
        row = df.iloc[0]
        for col in df.columns:
            val = row[col]
            # Skip non-metric columns
            if col in ("file", "Date", "audio_path"):
                continue
            
            # Convert numpy types
            if isinstance(val, (np.integer, np.floating)):
                result[col] = float(val)
            elif isinstance(val, np.ndarray):
                # For arrays, compute statistics based on level
                if len(val) > 0:
                    result.update(self._extract_ts_statistics(val, col))
            elif isinstance(val, list):
                # For lists, only store length; summary stats can be post-processed
                result[f"{col}_len"] = len(val)
            else:
                result[col] = val
        
        return result
    
    def _extract_ts_statistics(self, val: np.ndarray, col: str) -> Dict[str, float]:
        """
        Extract time series statistics based on configured level.
        
        Levels:
        - minimal: only _mean
        - basic: _mean, _std, _min, _max, _len
        - full: + _median, _q25, _q75
        """
        result = {}
        
        # Minimal level
        if self.ts_statistics in ("minimal", "basic", "full"):
            result[f"{col}_mean"] = float(np.mean(val))
        
        # Basic level
        if self.ts_statistics in ("basic", "full"):
            result[f"{col}_std"] = float(np.std(val))
            result[f"{col}_min"] = float(np.min(val))
            result[f"{col}_max"] = float(np.max(val))
            result[f"{col}_len"] = len(val)
        
        # Full level
        if self.ts_statistics == "full":
            result[f"{col}_median"] = float(np.median(val))
            result[f"{col}_q25"] = float(np.percentile(val, 25))
            result[f"{col}_q75"] = float(np.percentile(val, 75))
        
        return result


# =============================================================================
# Utility Functions
# =============================================================================

def get_analyzer_classes_from_config(cfg: Any) -> List[Type]:
    """
    Get list of enabled analyzer classes based on configuration.
    
    This mirrors the logic in Orchestrator._get_enabled_analyzers()
    but returns the classes for use in sensitivity analysis.
    """
    # Import here to avoid circular imports
    from tethys_system.analyzer.acoustic import AcousticAnalyzer
    from tethys_system.analyzer.yamnet import YamnetAnalyzer
    from tethys_system.analyzer.chord import ChordAnalyzer
    from tethys_system.analyzer.birdnet import BirdNetAnalyzer
    from tethys_system.analyzer.musical import MusicalAnalyzer
    from tethys_system.analyzer.dissonance import DissonanceAnalyzer
    from tethys_system.analyzer.tempo import TempoAnalyzer
    from tethys_system.analyzer.harmonic_topology_analyzer import HarmonicTopologyAnalyzer
    from tethys_system.analyzer.eventfulness_analyzer import EventfulnessAnalyzer
    from tethys_system.analyzer.tonnetz import TonnetzAnalyzer
    
    analyzers = []
    
    def is_enabled(name: str) -> bool:
        if not hasattr(cfg, 'analyzer'):
            return False
        analyzer_cfg = getattr(cfg.analyzer, name, None)
        if analyzer_cfg is None:
            return False
        return getattr(analyzer_cfg, 'enabled', False)
    
    if is_enabled('acoustic'):
        analyzers.append(AcousticAnalyzer)
    if is_enabled('yamnet'):
        analyzers.append(YamnetAnalyzer)
    if is_enabled('chord'):
        analyzers.append(ChordAnalyzer)
    if is_enabled('birdnet'):
        analyzers.append(BirdNetAnalyzer)
    if is_enabled('musical'):
        analyzers.append(MusicalAnalyzer)
    if is_enabled('dissonance'):
        analyzers.append(DissonanceAnalyzer)
    if is_enabled('tempo'):
        analyzers.append(TempoAnalyzer)
    if is_enabled('harmonic_topology'):
        analyzers.append(HarmonicTopologyAnalyzer)
    if is_enabled('eventfulness'):
        analyzers.append(EventfulnessAnalyzer)
    if is_enabled('tonnetz'):
        analyzers.append(TonnetzAnalyzer)
    
    return analyzers


def create_shared_computer(
    cfg: Any, 
    ts_statistics: str = "basic",
    include_duration: bool = False
) -> UnifiedMetricsComputer:
    """
    Create a shared UnifiedMetricsComputer instance for reuse.
    
    This is the recommended way to create a computer for use in
    parallel processing to avoid repeated initialization.
    
    Args:
        cfg: Configuration object
        ts_statistics: Level of time series statistics
        include_duration: Include audio duration in results
    
    Returns:
        Configured UnifiedMetricsComputer instance
    """
    analyzer_classes = get_analyzer_classes_from_config(cfg)
    return UnifiedMetricsComputer(
        cfg, 
        analyzer_classes, 
        ts_statistics=ts_statistics,
        include_duration=include_duration
    )
