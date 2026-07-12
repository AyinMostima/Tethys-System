# tethys_system/analysis/index_registry.py
"""
Index Registry for Sensitivity Analysis

Provides categorization of all acoustic/soundscape indices and functions
to filter indices based on configuration settings.

References:
    - Sueur, J. et al. (2014). Ecoacoustics: the Ecological Investigation 
      and Interpretation of Environmental Sound.
    - Farina, A. (2014). Soundscape Ecology: Principles, Patterns, Methods.
"""
from __future__ import annotations

from typing import Any, List, Set


# =============================================================================
# Index Categories
# =============================================================================

INDEX_CATEGORIES = {
    # --- H-T Metrics (Tethys Core) ---
    "harmonic_topology": [
        "F12_1_raw", "F12_2_raw", "F12_3_raw", "F12_4_raw", "F12_5_raw", "F12_6_raw",
        "F12_1_norm", "F12_2_norm", "F12_3_norm", "F12_4_norm", "F12_5_norm", "F12_6_norm",
        "H_delta_zscore", 
        "H_F1_consonance", "H_F2_consonance", "H_F3_consonance", 
        "H_F4_consonance", "H_F5_consonance", "H_F6_consonance"
    ],
    "temporal_event": [
        "T_event_density", "T_n_events", "T_novelty_energy", "T_novelty_energy2"
    ],
    
    # --- Soundscape Ecology (MAAD) ---
    "soundscape_core": [
        "NDSI", "BI", "AnthroEnergy", "BioEnergy", "rBA"
    ],
    "entropy": [
        "Hf", "Ht", "H_Havrda", "H_Renyi", "H_pairedShannon", "H_gamma", "H_GiniSimpson"
    ],
    "complexity": [
        "ACI", "TFSD", "RAOQ", "AGI"
    ],
    "diversity": [
        "ADI", "AEI"
    ],
    "temporal": [
        "ZCR", "MEANt", "VARt", "SKEWt", "KURTt", "ACTtFraction", "ACTtCount", "EVNtFraction"
    ],
    "spectral": [
        "MEANf", "VARf", "SKEWf", "KURTf", "LEQf", "SNRf", "BGNf", "ENRf"
    ],
    "activity": [
        "ACTspFract", "ACTspCount", "EVNspFract", "EVNspCount", "nROI", "aROI", "NBPEAKS"
    ],
    
    # --- MIR Metrics ---
    "chord": [
        "chord_tonic", "chord_quality", "chord_inscalar",
        "chord_entropy", "chord_change_rate"
    ],
    "tempo": [
        "bpm_mean", "bpm_std", "tempogram_stability",
        "plp_peak_count_spectrum", "plp_peak_count_complex",
        "novelty_spectrum_mean", "novelty_complex_mean",
        "novelty_spectrum_std", "novelty_complex_std",
        "tempo_estimate_primary", "tempo_estimate_secondary"
    ],
    "dissonance": [
        "sensity_of_dissonance", "dissonance_std", "dissonance_max", "dissonance_range"
    ],
    "musical": [
        "Key", "key_confidence", "Tempo_Estimates", "Onsets", "onset_count",
        "onset_density", "key_strength"
    ],
    
    # --- Chroma ---
    "chroma": [
        "chroma_mean", "chroma_std", "chroma_cov",
        "chroma_centroid", "chroma_bandwidth"
    ],
    
    # --- ML-based Classification ---
    "birdnet": [
        "birdnet_species_count", "birdnet_confidence_mean",
        "birdnet_confidence_std", "birdnet_confidence_max",
        "bird_1", "confidence_1", "bird_2", "confidence_2",
        "bird_3", "confidence_3", "bird_4", "confidence_4",
        "bird_5", "confidence_5"
    ],
    "yamnet": [
        "yamnet_top_class", "yamnet_top_score",
        "yamnet_class_1", "yamnet_score_1",
        "yamnet_class_2", "yamnet_score_2",
        "yamnet_class_3", "yamnet_score_3"
    ],
    
    # --- Tonnetz ---
    "tonnetz": [
        "harmonic_centroid_mean", "harmonic_centroid_std",
        "harmonic_centroid_x", "harmonic_centroid_y",
        "harmonic_stability", "harmonic_path_length",
        "plr_count", "rp_count", "lp_count",
        "tonal_area_coverage", "tonal_area_convex_hull",
        # Librosa 6D tonal centroids
        "tonnetz_0_mean", "tonnetz_1_mean", "tonnetz_2_mean",
        "tonnetz_3_mean", "tonnetz_4_mean", "tonnetz_5_mean",
        "tonnetz_0_std", "tonnetz_1_std", "tonnetz_2_std",
        "tonnetz_3_std", "tonnetz_4_std", "tonnetz_5_std"
    ],
}


def get_all_indices() -> List[str]:
    """Get a flat list of all known indices across all categories."""
    all_indices = []
    for category_indices in INDEX_CATEGORIES.values():
        all_indices.extend(category_indices)
    return list(set(all_indices))


def get_indices_by_category(category: str) -> List[str]:
    """Get all indices in a specific category."""
    return INDEX_CATEGORIES.get(category, [])


def get_category_for_index(index_name: str) -> str:
    """Find which category an index belongs to."""
    for category, indices in INDEX_CATEGORIES.items():
        if index_name in indices:
            return category
    return "unknown"


def get_indices_by_config(
    indices_cfg: Any, 
    validate: bool = False,
    verbose: bool = False
) -> List[str]:
    """
    Parse indices configuration and return list of indices to analyze.
    
    Configuration logic:
    - include_all: true -> return all indices
    - include: ["NDSI", "ACI"] -> return only specified indices
    - use_categories: ["entropy", "complexity"] -> return all indices in those categories
    - If none specified, return all indices (backward compatible)
    
    Args:
        indices_cfg: Configuration object or dict with indices settings
        validate: If True, warn about unknown indices
        verbose: If True, print selected indices
    
    Returns:
        List of index names to include in analysis
    """
    import warnings as _warnings
    
    if indices_cfg is None:
        result = get_all_indices()
        if verbose:
            print(f"[index_registry] Using all {len(result)} indices (no config provided)")
        return result
    
    # Handle both object and dict access
    def get_attr(obj, key, default=None):
        if hasattr(obj, key):
            return getattr(obj, key)
        elif isinstance(obj, dict):
            return obj.get(key, default)
        return default
    
    result = []
    
    # Check include_all
    include_all = get_attr(indices_cfg, "include_all", False)
    if include_all:
        result = get_all_indices()
        if verbose:
            print(f"[index_registry] include_all=True, using all {len(result)} indices")
        return result
    
    # Check explicit include list
    include_list = get_attr(indices_cfg, "include", [])
    if include_list and len(include_list) > 0:
        result = list(include_list)
        if verbose:
            print(f"[index_registry] Using {len(result)} explicitly included indices")
    
    # Check use_categories
    use_categories = get_attr(indices_cfg, "use_categories", [])
    if use_categories and len(use_categories) > 0:
        for cat in use_categories:
            if cat not in INDEX_CATEGORIES:
                msg = f"Unknown category: {cat}"
                _warnings.warn(msg, UserWarning)
                if verbose:
                    print(f"[index_registry] WARNING: {msg}")
            else:
                result.extend(INDEX_CATEGORIES.get(cat, []))
        result = list(set(result))
        if verbose:
            print(f"[index_registry] Using {len(result)} indices from categories: {use_categories}")
    
    # Validate indices if requested
    if validate and result:
        known_indices = set(get_all_indices())
        unknown = [idx for idx in result if idx not in known_indices]
        for idx in unknown:
            msg = f"Unknown index in config: {idx}"
            _warnings.warn(msg, UserWarning)
            if verbose:
                print(f"[index_registry] WARNING: {msg}")
    
    # Default: return all indices if nothing specified
    if not result:
        result = get_all_indices()
        if verbose:
            print(f"[index_registry] No indices specified, using all {len(result)} indices")
    
    return result


def filter_dataframe_columns(df_columns: List[str], target_indices: List[str]) -> List[str]:
    """
    Filter DataFrame columns to only include target indices.
    
    Also includes metadata columns (variant_id, audio_path, duration_s, etc.)
    
    Args:
        df_columns: List of column names from DataFrame
        target_indices: List of indices to keep
    
    Returns:
        Filtered list of column names
    """
    metadata_cols = {"variant_id", "audio_path", "duration_s", "file", "Date", "n_common"}
    
    filtered = []
    for col in df_columns:
        # Keep metadata columns
        if col in metadata_cols:
            filtered.append(col)
            continue
        
        # Check if column matches any target index (exact or prefix match for _corr, _mad, etc.)
        base_col = col.replace("_corr", "").replace("_mad", "").replace("_ci_low", "").replace("_ci_high", "")
        if base_col in target_indices or col in target_indices:
            filtered.append(col)
    
    return filtered
