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
import importlib.util
import inspect
import struct
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from itertools import chain
from pathlib import Path, PosixPath, PurePosixPath, PureWindowsPath, WindowsPath
from typing import Any, Dict, List, Optional, Tuple, Type, Union
from uuid import UUID
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from tethys_system.utils.config import ConfigNode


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

_UNCACHEABLE = object()


def _freeze_items(values, seen_refs):
    items = []
    for value in values:
        frozen = _freeze_cache_value(value, seen_refs)
        if frozen is _UNCACHEABLE:
            return _UNCACHEABLE
        items.append(frozen)
    return tuple(items)


def _freeze_dtype(dtype, seen_refs):
    """Describe NumPy storage and metadata, including nested field dtypes."""
    metadata = None
    if dtype.metadata is not None:
        metadata = _freeze_items(chain.from_iterable(dtype.metadata.items()), seen_refs)
        if metadata is _UNCACHEABLE:
            return _UNCACHEABLE

    subdtype = None
    if dtype.subdtype is not None:
        base, shape = dtype.subdtype
        frozen_base = _freeze_dtype(base, seen_refs)
        if frozen_base is _UNCACHEABLE:
            return _UNCACHEABLE
        subdtype = frozen_base, shape

    fields = None
    if dtype.names is not None:
        field_tokens = []
        for name in dtype.names:
            field_dtype, offset, *title = dtype.fields[name]
            frozen_field = _freeze_dtype(field_dtype, seen_refs)
            frozen_title = _freeze_items(title, seen_refs)
            if frozen_field is _UNCACHEABLE or frozen_title is _UNCACHEABLE:
                return _UNCACHEABLE
            field_tokens.append((name, frozen_field, offset, frozen_title))
        fields = tuple(field_tokens)

    return (dtype.type, dtype.str, dtype.name, dtype.itemsize, dtype.byteorder,
            dtype.isalignedstruct, metadata, subdtype, fields)


def _freeze_cache_value(value, seen_refs):
    """Build a typed key with traversal-local backreferences."""
    kind = type(value)
    token = (kind,)
    if kind in (dict, ConfigNode, list, tuple, set, frozenset, bytearray, np.ndarray, np.void):
        identity = id(value)
        if identity in seen_refs:
            return "__ref__", seen_refs[identity][0]
        ordinal = len(seen_refs)
        # Keep temporary nodes from NumPy object conversion alive for the entire traversal.
        seen_refs[identity] = ordinal, value
        token = kind, ordinal

    if kind is ConfigNode:
        attributes = _freeze_cache_value(vars(value), seen_refs)
        return _UNCACHEABLE if attributes is _UNCACHEABLE else (*token, attributes)
    if kind in (dict, list, tuple, set, frozenset):
        members = chain.from_iterable(value.items()) if kind is dict else value
        items = _freeze_items(members, seen_refs)
        if items is _UNCACHEABLE:
            return _UNCACHEABLE
        return (*token, frozenset(items) if kind in (set, frozenset) else items)
    if isinstance(value, np.dtype):
        dtype = _freeze_dtype(value, seen_refs)
        return _UNCACHEABLE if dtype is _UNCACHEABLE else (*token, dtype)
    if kind is np.ndarray or isinstance(value, np.generic):
        array = np.asarray(value)
        dtype = _freeze_dtype(array.dtype, seen_refs)
        if dtype is _UNCACHEABLE:
            return _UNCACHEABLE
        order = "F" if array.flags.f_contiguous and not array.flags.c_contiguous else "C"
        content = (_freeze_cache_value(array.tolist(), seen_refs)
                   if array.dtype.hasobject else array.tobytes(order=order))
        return _UNCACHEABLE if content is _UNCACHEABLE else (*token, dtype, array.shape, order, content)
    if kind is float:
        return kind, struct.pack("!d", value)
    if kind is complex:
        return kind, struct.pack("!dd", value.real, value.imag)
    if kind is bytearray:
        return (*token, bytes(value))
    if kind in (type(None), bool, int, str, bytes):
        return kind, value
    if kind in (datetime, time):
        timezone_token = _freeze_cache_value(value.tzinfo, seen_refs)
        if timezone_token is _UNCACHEABLE:
            return _UNCACHEABLE
        return kind, value.replace(tzinfo=None), value.fold, timezone_token
    if kind is timezone:
        return kind, value.utcoffset(None), value.tzname(None)
    if kind is ZoneInfo:
        # A ZoneInfo created from a file can have the same key as a different rule set.
        return kind, value
    if kind in (date, timedelta, UUID):
        return kind, value
    if kind is Decimal:
        return kind, value.as_tuple()
    if kind in (PurePosixPath, PureWindowsPath, PosixPath, WindowsPath):
        return kind, value.parts
    return _UNCACHEABLE


def _dtype_has_metadata(dtype):
    if dtype.metadata is not None:
        return True
    if dtype.subdtype is not None:
        return _dtype_has_metadata(dtype.subdtype[0])
    return any(_dtype_has_metadata(dtype.fields[name][0]) for name in dtype.names or ())


def _deep_copy_dtype(dtype, memo):
    identity = id(dtype)
    if identity in memo:
        return memo[identity]
    if not _dtype_has_metadata(dtype):
        return dtype

    if dtype.names is not None:
        fields = [dtype.fields[name] for name in dtype.names]
        layout = {
            "names": dtype.names,
            "formats": [_deep_copy_dtype(field[0], memo) for field in fields],
            "offsets": [field[1] for field in fields],
            "titles": [_deep_copy_value(field[2], memo) if len(field) == 3 else None for field in fields],
            "itemsize": dtype.itemsize,
        }
        layout = np.dtype(layout, align=dtype.isalignedstruct)
    elif dtype.subdtype is not None:
        base, shape = dtype.subdtype
        layout = np.dtype((_deep_copy_dtype(base, memo), shape))
    elif dtype.kind in "SUVMm":
        layout = np.dtype(dtype.str)
    else:
        layout = np.dtype(dtype.type).newbyteorder(dtype.byteorder)

    if dtype.metadata is not None:
        metadata = {_deep_copy_value(key, memo): _deep_copy_value(value, memo)
                    for key, value in dtype.metadata.items()}
        layout = np.dtype(layout, metadata=metadata)
    memo[identity] = layout
    return layout


def _copy_object_fields(source, target, memo):
    """Copy object slots in plain or structured arrays with the same dtype layout."""
    if source.dtype.names is None:
        for index in np.ndindex(source.shape):
            target[index] = _deep_copy_value(source[index], memo)
        return
    np.copyto(target, source)
    for name in source.dtype.names:
        if source.dtype.fields[name][0].hasobject:
            _copy_object_fields(source[name], target[name], memo)


def _deep_copy_value(value, memo):
    """Preserve Python copy semantics while isolating NumPy dtype metadata."""
    identity = id(value)
    if identity in memo:
        return memo[identity]
    kind = type(value)

    if kind in (type(None), bool, int, float, complex, str, bytes, date, timedelta,
                timezone, ZoneInfo, Decimal, UUID, PurePosixPath, PureWindowsPath,
                PosixPath, WindowsPath):
        return value
    if kind in (datetime, time):
        return value.replace(tzinfo=_deep_copy_value(value.tzinfo, memo))

    if isinstance(value, np.dtype):
        return _deep_copy_dtype(value, memo)
    if kind in (np.ndarray, np.void):
        array = np.asarray(value)
        if kind is np.ndarray and (array.dtype.hasobject or _dtype_has_metadata(array.dtype)):
            result = np.empty_like(array, order="K") if array.dtype.hasobject else array.copy(order="K")
            memo[identity] = result
            result.dtype = _deep_copy_dtype(array.dtype, memo)
            if array.dtype.hasobject:
                _copy_object_fields(array, result, memo)
            return result
        if kind is np.void and (array.dtype.hasobject or _dtype_has_metadata(array.dtype)):
            dtype = _deep_copy_dtype(array.dtype, memo)
            if array.dtype.hasobject:
                storage = np.empty_like(array, dtype=dtype, order="K")
                result = storage[()]
                memo[identity] = result
                _copy_object_fields(array, storage, memo)
            else:
                storage = array.copy(order="K").view(dtype)
                result = storage[()]
                memo[identity] = result
            return result

    if kind is dict:
        result = {}
        memo[identity] = result
        for key, item in value.items():
            result[_deep_copy_value(key, memo)] = _deep_copy_value(item, memo)
        return result
    if kind is ConfigNode:
        result = object.__new__(kind)
        memo[identity] = result
        result.__dict__ = _deep_copy_value(vars(value), memo)
        return result
    if kind in (list, set):
        result = kind()
        memo[identity] = result
        items = (_deep_copy_value(item, memo) for item in value)
        if kind is list:
            result.extend(items)
        else:
            result.update(items)
        return result
    if kind in (tuple, frozenset):
        result = kind(_deep_copy_value(item, memo) for item in value)
        # An indirect cycle may have already completed this immutable node.
        return memo.setdefault(identity, result)
    return copy.deepcopy(value, memo)


class VariantConfigBuilder:
    """Build modified config with parameter overrides for any analyzer."""
    
    def __init__(self, base_cfg: Any):
        """
        Initialize with base configuration.
        
        Args:
            base_cfg: Original configuration object
        """
        self.base_cfg = self._deep_copy_config(base_cfg)
        self._cache: Dict[Tuple[Any, ...], Any] = {}
    
    @staticmethod
    def _deep_copy_config(cfg: Any) -> Any:
        """Deep copy a dict-like or object-like configuration."""
        return _deep_copy_value(cfg, {})
    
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
        
        for part in parts[:-1]:
            if isinstance(current, dict):
                if strict and part not in current:
                    return False
                current = current[part] if strict else current.setdefault(part, {})
            elif hasattr(current, part):
                current = getattr(current, part)
            elif not strict and hasattr(current, '__dict__'):
                new_obj = type('Config', (), {})()
                setattr(current, part, new_obj)
                current = new_obj
            else:
                return False
        
        # Set final value
        final_key = parts[-1]
        if isinstance(current, dict):
            if strict and final_key not in current:
                return False
            current[final_key] = value
            return True
        if hasattr(current, final_key) or (not strict and hasattr(current, '__dict__')):
            setattr(current, final_key, value)
            return True
        
        return False
    
    def build_variant(self, overrides: Dict[str, Any], use_cache: bool = True) -> Any:
        """
        Apply parameter overrides to base config.
        
        Args:
            overrides: Dict like {"analyzer.acoustic.spectrogram.nperseg": 1024}
            use_cache: If True, cache a template for supported configuration
                       values and return independent copies.
        
        Returns:
            New config with overrides applied (deep copy)
        """
        cache_key = None
        if use_cache:
            # A parent and its child may be overridden in the same request.
            frozen = _freeze_items(chain.from_iterable(overrides.items()), {})
            if frozen is not _UNCACHEABLE:
                cache_key = frozen
                if cache_key in self._cache:
                    return self._deep_copy_config(self._cache[cache_key])
        
        # Deep copy base config
        variant_cfg = self._deep_copy_config(self.base_cfg)
        
        # Apply each override
        for path, value in overrides.items():
            # strict: a path absent from the config used to be created as a
            # brand-new attribute that no analyzer ever reads. The variant then
            # equalled BASELINE and the report concluded "this parameter has no
            # effect" -- a typo turned into a scientific claim.
            copied_value = self._deep_copy_config(value)
            if not self._set_nested_value(variant_cfg, path, copied_value, strict=True):
                raise ValueError(
                    f"Override path does not exist in the config: {path}. "
                    f"Nothing reads it, so the variant would be identical to the baseline."
                )
        
        # Cache and return
        if cache_key is not None:
            self._cache[cache_key] = self._deep_copy_config(variant_cfg)
        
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
        iterator = audio_paths
        if show_progress and importlib.util.find_spec("tqdm") is not None:
            from tqdm import tqdm

            iterator = tqdm(audio_paths, desc="Computing variants")

        if n_jobs == 1:
            return [self.compute_for_variant(p, overrides, enabled_analyzers) for p in iterator]

        from joblib import Parallel, delayed

        return Parallel(n_jobs=n_jobs)(
            delayed(self.compute_for_variant)(p, overrides, enabled_analyzers)
            for p in iterator
        )

    def _get_audio_duration(self, audio_path: str) -> float:
        """Read file duration in seconds through librosa without loading samples."""
        # librosa 0.10 renamed the file metadata keyword from filename to path.
        Path(audio_path).stat()
        from librosa import get_duration

        parameters = inspect.signature(get_duration).parameters
        keyword = "path" if "path" in parameters else "filename"
        return float(get_duration(**{keyword: audio_path}))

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
