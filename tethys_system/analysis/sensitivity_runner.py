"""
Sensitivity Analysis Runner

Configuration-driven sensitivity analysis for H (Harmonic Topology) and T (Eventfulness) metrics.
Runs parameter grid search on a subset of files and produces robustness reports.

Strategy:
1. Default: Only scan post-processing parameters (cheap: thresholds, norm modes, aggregation)
2. Expensive params (n_fft, hop) require subset reduction
3. Results compared to BASELINE via correlation and median absolute deviation

Output:
- sensitivity_results.parquet: Full results for all variants
- sensitivity_summary.csv: Robustness report (correlation/MAD vs baseline)
"""
from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from tethys_system.utils.audio import load_audio
from tethys_system.core.pcset_backend import (
    STFTParams, PCSetParams,
    compute_chroma, aggregate_chroma, normalize_pc_vector, rotate_pc
)
from tethys_system.core.fourier_balance import (
    scalar_forces, scalar_forces_time_series,
    normalize_by_theoretical_max, compute_h_metrics
)
from tethys_system.core.temporal_event import (
    NoveltyParams, PeakPickingParams,
    spectral_flux_novelty, pick_peaks, event_density, novelty_energy
)

# New unified sensitivity modules
from tethys_system.analysis.sensitivity_computer import (
    UnifiedMetricsComputer, VariantConfigBuilder, get_analyzer_classes_from_config,
    create_shared_computer, ANALYZER_NAME_MAP
)
from tethys_system.analysis.index_registry import (
    get_indices_by_config, get_category_for_index, INDEX_CATEGORIES
)
from tethys_system.analysis.sensitivity_validator import (
    validate_sensitivity_config, check_and_warn
)


def cfg_get(cfg: Any, path: str, default: Any = None) -> Any:
    """Get nested config value by dot-separated path."""
    cur = cfg
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part, None)
        else:
            cur = getattr(cur, part, None)
        if cur is None:
            return default
    return cur


def list_audio_files(input_dir: str, exts=(".wav", ".flac", ".mp3", ".ogg", ".m4a")) -> List[str]:
    """List all audio files in directory."""
    p = Path(input_dir)
    files = []
    for ext in exts:
        files.extend([str(x) for x in p.rglob(f"*{ext}")])
    files.sort()
    return files


# Progress tracking state
_progress_start_time: float = 0.0


def _update_progress_file(out_dir: Path, current: int, total: int, stage: str = "processing") -> None:
    """
    Write progress to file for API polling.
    
    Args:
        out_dir: Output directory for sensitivity results
        current: Current variant index (0-based)
        total: Total number of variants
        stage: Current processing stage
    """
    import json
    import time
    global _progress_start_time
    
    progress_file = out_dir / ".sensitivity_progress.json"
    
    if current == 0:
        _progress_start_time = time.time()
    
    elapsed = time.time() - _progress_start_time if _progress_start_time > 0 else 0
    
    # Calculate ETA
    if current > 0 and elapsed > 0:
        eta_per_variant = elapsed / current
        remaining = (total - current) * eta_per_variant
    else:
        remaining = 0
    
    progress_data = {
        "progress": current / total if total > 0 else 0,
        "current_variant": current,
        "total_variants": total,
        "stage": stage,
        "elapsed_seconds": int(elapsed),
        "estimated_remaining_seconds": int(remaining),
        "timestamp": time.time()
    }
    
    try:
        with open(progress_file, 'w', encoding='utf-8') as f:
            json.dump(progress_data, f, indent=2)
    except Exception as e:
        print(f"[sensitivity] Warning: Failed to write progress file: {e}")


def sample_files(files: List[str], n: int = None, seed: int = 42, percent: float = None) -> List[str]:
    """
    Sample files with fixed seed for reproducibility.
    
    Parameters
    ----------
    files : List[str]
        List of all audio file paths
    n : int, optional
        Fixed number of files to sample (priority over percent)
    seed : int
        Random seed for reproducibility
    percent : float, optional
        Percentage of files to sample (0.0 - 100.0)
        Used only if n is None
        
    Returns
    -------
    List[str]
        Sampled subset of files
    """
    import math
    
    # Determine sample size
    if n is not None:
        sample_n = min(n, len(files))
    elif percent is not None:
        # percent is 0-100 scale
        sample_n = max(1, math.ceil(len(files) * (percent / 100.0)))
    else:
        # Default: all files
        return files
    
    if sample_n >= len(files):
        return files
    
    rng = random.Random(seed)
    idx = list(range(len(files)))
    rng.shuffle(idx)
    return [files[i] for i in idx[:sample_n]]


def flatten_parameter_grid(nested_grid: Dict[str, Any]) -> Dict[str, List[Any]]:
    """
    Flatten nested parameter_grid config to flat overrides format.
    
    Converts:
        {"acoustic": {"spectrogram.nperseg": [512, 1024]}, ...}
    To:
        {"analyzer.acoustic.spectrogram.nperseg": [512, 1024], ...}
    """
    flat_grid = {}
    
    for analyzer_name, params in nested_grid.items():
        if analyzer_name.startswith("_"):  # Skip comments
            continue
        if not isinstance(params, dict):
            continue
        
        for param_path, values in params.items():
            if param_path.startswith("_"):  # Skip comments
                continue
            # Build full path: analyzer.<analyzer_name>.<param_path>
            full_path = f"analyzer.{analyzer_name}.{param_path}"
            if isinstance(values, list):
                flat_grid[full_path] = values
    
    return flat_grid


def _values_equal(a: Any, b: Any) -> bool:
    """Compare a grid value with a config value, tolerating list/tuple and float forms."""
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        if not (isinstance(a, (list, tuple)) and isinstance(b, (list, tuple))):
            return False
        return len(a) == len(b) and all(_values_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)
    return a == b


def baseline_values_from_config(cfg: Any, grid: Dict[str, List[Any]]) -> Dict[str, Any]:
    """Read the live value of every grid parameter from the config under test."""
    _MISSING = object()
    values = {}
    for key in grid:
        current = cfg_get(cfg, key, _MISSING)
        if current is _MISSING:
            # The path does not exist in the config, so no override on it can
            # take effect -- see VariantConfigBuilder._set_nested_value.
            raise ValueError(
                f"[sensitivity] parameter_grid path not present in the config: {key}. "
                f"Overrides on it would be written to a node nothing reads, making the "
                f"parameter look perfectly insensitive."
            )
        values[key] = current
    return values


def generate_variants(grid: Dict[str, List[Any]], max_variants: int = None,
                      baseline_values: Dict[str, Any] = None) -> List[Tuple[str, Dict[str, Any]]]:
    """
    Generate parameter variants from grid specification using OAT (One-At-a-Time).

    Instead of full Cartesian product (which causes combinatorial explosion),
    this uses OAT design: each parameter is varied independently while all
    others stay at their baseline (first) value.

    References:
        - Morris, M.D. (1991). Factorial sampling plans for preliminary
          computational experiments. Technometrics, 33(2), 161-174.
        - Saltelli, A. et al. (2004). Sensitivity Analysis in Practice.
          OAT is standard for screening-phase sensitivity analysis.

    baseline_values:
        The value each parameter currently holds in the config under test.
        The BASELINE variant carries no overrides, so its numbers come from the
        config file -- not from grid[key][0]. Skipping grid[key][0] on the
        assumption that it *is* the baseline had two consequences whenever the
        two disagreed (14 of 18 parameters in the shipped configs): that first
        value was never tested at all, and any later grid value that happened to
        equal the config value produced a variant byte-identical to BASELINE,
        which burned a full evaluation and then reported corr=1.0 / mad=0 --
        indistinguishable in the report from a genuinely robust parameter.
        When supplied, entries equal to the live config value are skipped and
        every other value is swept. When omitted, the legacy grid[key][0]
        behaviour is kept.

    Limitation:
        OAT cannot capture parameter interactions. If interactions are
        suspected (e.g., n_fft and hop_length co-dependence), consider
        adding specific interaction pairs as explicit two-param combos.

    For a grid with K parameters, each having n_k values:
        Cartesian product: n_1 * n_2 * ... * n_K variants
        OAT:              sum(n_k - 1) variants  (much smaller)

    Example:
        Grid: {"A": [1,2,3], "B": [10,20], "C": [0.1,0.5]}
        Baseline: A=1, B=10, C=0.1
        OAT variants (only the changed param in overrides):
          V_A=2  overrides={"A": 2}        (B stays 10, C stays 0.1)
          V_A=3  overrides={"A": 3}
          V_B=20 overrides={"B": 20}       (A stays 1, C stays 0.1)
          V_C=0.5 overrides={"C": 0.5}     (A stays 1, B stays 10)
        Total: 4 variants (vs 12 Cartesian)
    """
    keys = list(grid.keys())
    if not keys:
        return []

    values = [grid[k] for k in keys]

    # Two parameters can share a trailing name (harmonic_topology.stft.n_fft and
    # dissonance.fft.n_fft both end in "n_fft"). Naming variants by that segment
    # alone produced duplicate ids, which collide in the checkpoint and make the
    # summary join emit two rows per file -- the run crashed at the very end,
    # after every variant had been computed. Disambiguate only where needed, so
    # unambiguous ids keep their short, readable form.
    from collections import Counter
    short_counts = Counter(k.split(".")[-1] for k in keys)

    variants = []
    skipped_noop = []
    for i, key in enumerate(keys):
        short = key.split(".")[-1]
        if short_counts[short] > 1:
            # Qualify with the analyzer name: analyzer.<name>.<...>.<short>
            parts = key.split(".")
            owner = parts[1] if len(parts) > 2 and parts[0] == "analyzer" else parts[0]
            short = f"{owner}.{short}"

        if baseline_values is not None and key in baseline_values:
            base = baseline_values[key]
            candidates = []
            for val in values[i]:
                if _values_equal(val, base):
                    skipped_noop.append(f"{key}={val}")
                else:
                    candidates.append(val)
        else:
            candidates = values[i][1:]  # Legacy: assume grid[key][0] is baseline

        for val in candidates:
            # Only include the single changed parameter in overrides.
            # The config builder applies overrides on top of the base config,
            # so unchanged parameters automatically retain their base values.
            overrides = {key: val}
            variants.append((f"V_{short}={val}", overrides))

    if skipped_noop:
        print(
            f"[sensitivity] Skipped {len(skipped_noop)} grid value(s) equal to the "
            f"live config (they would duplicate BASELINE): {skipped_noop}"
        )

    ids = [v for v, _ in variants]
    if len(set(ids)) != len(ids):
        from collections import Counter as _C
        dupes = {k: n for k, n in _C(ids).items() if n > 1}
        raise ValueError(f"Variant ids are not unique after qualification: {dupes}")

    # Apply max_variants cap if specified.
    # The cap slices in grid order, which groups by analyzer, so a low cap drops
    # whole analyzers rather than thinning the sweep. Say which ones went.
    if max_variants is not None and len(variants) > max_variants:
        dropped = {v.split("=")[0] for v, _ in variants[max_variants:]}
        print(
            f"[sensitivity] max_variants={max_variants} drops "
            f"{len(variants) - max_variants} variant(s); "
            f"parameters no longer swept: {sorted(dropped)}"
        )
        variants = variants[:max_variants]

    return variants


def compute_metrics_for_variant(audio_path: str, base_cfg: Any, overrides: Dict[str, Any]) -> Dict[str, Any]:
    """
    [DEPRECATED] Compute H and T metrics for a single file.
    
    This function is deprecated and kept for backward compatibility.
    Use UnifiedMetricsComputer instead for full analyzer support.
    
    Warning:
        This function will be removed in a future version.
    """
    import warnings
    warnings.warn(
        "compute_metrics_for_variant is deprecated. Use UnifiedMetricsComputer instead.",
        DeprecationWarning,
        stacklevel=2
    )
    
    def g(path: str, default: Any):
        return overrides.get(path, cfg_get(base_cfg, path, default))

    # H params
    h_stft = STFTParams(
        n_fft=int(g("analyzer.harmonic_topology.stft.n_fft", 4096)),
        hop_length=int(g("analyzer.harmonic_topology.stft.hop_length", 2048)),
        window=str(g("analyzer.harmonic_topology.stft.window", "hann")),
        center=bool(g("analyzer.harmonic_topology.stft.center", False)),
    )
    h_pcset = PCSetParams(
        f_ref=float(g("analyzer.harmonic_topology.pcset.f_ref", 440.0)),
        f_min=float(g("analyzer.harmonic_topology.pcset.f_min", 55.0)),
        f_max=g("analyzer.harmonic_topology.pcset.f_max", None),
        rounding=str(g("analyzer.harmonic_topology.pcset.rounding", "nearest")),
    )
    h_power = float(g("analyzer.harmonic_topology.chroma.power", 2.0))
    h_log_gamma = g("analyzer.harmonic_topology.chroma.log_gamma", None)
    h_log_gamma = None if h_log_gamma in [None, "None"] else float(h_log_gamma)
    h_agg = str(g("analyzer.harmonic_topology.aggregation", "global_sum"))
    h_norm = str(g("analyzer.harmonic_topology.norm", "max"))
    h_shift = int(g("analyzer.harmonic_topology.semitone_shift", 0))
    h_delta_z = bool(g("analyzer.harmonic_topology.h_delta_zscore", False))

    # T params
    t_stft = STFTParams(
        n_fft=int(g("analyzer.eventfulness.novelty.stft.n_fft", 2048)),
        hop_length=int(g("analyzer.eventfulness.novelty.stft.hop_length", 256)),
        window=str(g("analyzer.eventfulness.novelty.stft.window", "hann")),
        center=bool(g("analyzer.eventfulness.novelty.stft.center", False)),
    )
    novelty_params = NoveltyParams(
        stft=t_stft,
        power=float(g("analyzer.eventfulness.novelty.power", 2.0)),
        log_gamma=float(g("analyzer.eventfulness.novelty.log_gamma", 10.0)),
        smooth_frames=int(g("analyzer.eventfulness.novelty.smooth_frames", 3)),
        normalize=bool(g("analyzer.eventfulness.novelty.normalize", True)),
    )
    
    height_fixed = g("analyzer.eventfulness.peaks.height_fixed", None)
    if height_fixed is not None:
        height_fixed = float(height_fixed)
    prominence = g("analyzer.eventfulness.peaks.prominence", None)
    if prominence is not None:
        prominence = float(prominence)
        
    peaks_params = PeakPickingParams(
        height_method=str(g("analyzer.eventfulness.peaks.height_method", "mean")),
        height_fixed=height_fixed,
        height_scale=float(g("analyzer.eventfulness.peaks.height_scale", 1.0)),
        min_distance_sec=float(g("analyzer.eventfulness.peaks.min_distance_sec", 0.1)),
        prominence=prominence,
    )

    # Load audio once
    y, sr = load_audio(audio_path, base_cfg)
    duration = float(len(y)) / float(sr) if sr > 0 else float("nan")

    # Compute H
    chroma, _ = compute_chroma(y, sr, h_stft, h_pcset, power=h_power, log_gamma=h_log_gamma)
    if h_agg == "global_sum":
        v = aggregate_chroma(chroma, "sum")
        v = rotate_pc(v, h_shift)
        w = normalize_pc_vector(v, h_norm)
        forces_raw = scalar_forces(w)
    else:
        # frame_mean
        X = np.roll(chroma, shift=h_shift % 12, axis=0)
        if h_norm == "max":
            denom = np.max(X, axis=0, keepdims=True)
        else:
            denom = np.sum(X, axis=0, keepdims=True)
        denom = np.where(denom > 1e-12, denom, 1.0)
        W = X / denom
        forces_ts = scalar_forces_time_series(W)
        forces_raw = {b: float(np.mean(v)) for b, v in forces_ts.items()}

    forces_norm = normalize_by_theoretical_max(forces_raw)
    h_metrics = compute_h_metrics(forces_raw, zscore_over_balances=h_delta_z)

    # Compute T
    nov, fr = spectral_flux_novelty(y, sr, novelty_params)
    peaks = pick_peaks(nov, fr, peaks_params)
    t = float(event_density(peaks, duration))
    te = float(novelty_energy(nov, duration, 1.0))
    te2 = float(novelty_energy(nov, duration, 2.0))

    out: Dict[str, Any] = {
        "audio_path": audio_path,
        "duration_s": duration,
        "T_event_density": t,
        "T_n_events": int(len(peaks)),
        "T_novelty_energy": te,
        "T_novelty_energy2": te2,
    }
    for b in range(1, 7):
        out[f"F12_{b}_raw"] = float(forces_raw.get(b, float("nan")))
        out[f"F12_{b}_norm"] = float(forces_norm.get(b, float("nan")))
    out.update(h_metrics)
    return out


def run_sensitivity(cfg: Any, input_dir: str, stop_event: Any = None) -> None:
    """
    Run sensitivity analysis based on config.
    
    Supports two methods:
    - "grid": Cartesian grid search (default)
    - "bayesian": Gaussian Process-based Bayesian optimization
    
    Requires config.analysis.sensitivity.enabled = True
    """
    scfg = cfg_get(cfg, "analysis.sensitivity", None)
    if scfg is None:
        print("[sensitivity] No sensitivity config found.")
        return
    
    # Check if enabled (handle both object and dict)
    enabled = scfg.enabled if hasattr(scfg, 'enabled') else scfg.get('enabled', False)
    if not enabled:
        print("[sensitivity] disabled in config.")
        return

    # Get method type
    method = scfg.method if hasattr(scfg, 'method') else scfg.get('method', 'grid')
    compute_ci = scfg.compute_ci if hasattr(scfg, 'compute_ci') else scfg.get('compute_ci', True)

    out_dir_path = scfg.output_dir if hasattr(scfg, 'output_dir') else scfg.get('output_dir', 'outputs/sensitivity')
    out_dir = Path(str(out_dir_path))
    out_dir.mkdir(parents=True, exist_ok=True)

    files = list_audio_files(input_dir)
    if not files:
        print(f"[sensitivity] No audio files found in {input_dir}")
        return

    # Get subset config - supports both n_files (fixed) and percent (percentage)
    subset_cfg = scfg.subset if hasattr(scfg, 'subset') else scfg.get('subset', {})
    subset_seed = int(subset_cfg.seed if hasattr(subset_cfg, 'seed') else subset_cfg.get('seed', 42))
    
    # Check for n_files or percent
    n_files = subset_cfg.n_files if hasattr(subset_cfg, 'n_files') else subset_cfg.get('n_files', None)
    percent = subset_cfg.percent if hasattr(subset_cfg, 'percent') else subset_cfg.get('percent', None)
    
    if n_files is not None:
        subset = sample_files(files, n=int(n_files), seed=subset_seed)
        print(f"[sensitivity] Using {len(subset)} files (n_files={n_files} of {len(files)})")
    elif percent is not None:
        subset = sample_files(files, seed=subset_seed, percent=float(percent))
        print(f"[sensitivity] Using {len(subset)} files ({percent}% of {len(files)})")
    else:
        # Default: 200 files
        subset = sample_files(files, n=200, seed=subset_seed)
        print(f"[sensitivity] Using {len(subset)} files (default subset of {len(files)})")
    
    print(f"[sensitivity] Method: {method}, Compute CI: {compute_ci}")

    # Route to appropriate method
    if method == "bayesian":
        _run_bayesian_sensitivity(cfg, scfg, input_dir, subset, out_dir, stop_event=stop_event)
    else:
        _run_grid_sensitivity(cfg, scfg, subset, out_dir, compute_ci, stop_event=stop_event)


def _run_bayesian_sensitivity(
    cfg: Any,
    scfg: Any,
    input_dir: str,
    files: List[str],
    out_dir: Path,
    stop_event: Any = None,
) -> None:
    """Run Bayesian optimization sensitivity analysis with progress tracking."""
    try:
        from tethys_system.analysis.bayesian_sensitivity import run_bayesian_sensitivity
        from tethys_system.utils.checkpoint import SensitivityCheckpointManager
        
        bay_cfg = scfg.bayesian if hasattr(scfg, 'bayesian') else scfg.get('bayesian', {})
        n_calls = int(bay_cfg.n_calls if hasattr(bay_cfg, 'n_calls') else bay_cfg.get('n_calls', 50))
        n_initial = int(bay_cfg.n_initial_points if hasattr(bay_cfg, 'n_initial_points') else bay_cfg.get('n_initial_points', 10))
        objective = str(bay_cfg.objective if hasattr(bay_cfg, 'objective') else bay_cfg.get('objective', 'stability'))

        # Optional: lightweight checkpoint for desktop I/O manager visibility.
        ckpt = None
        try:
            ckpt = SensitivityCheckpointManager(out_dir / "sensitivity_checkpoint.json")
            ckpt.set_metadata("total_evals", int(n_calls))
        except Exception:
            ckpt = None

        # Initialize progress tracking
        _update_progress_file(out_dir, 0, n_calls, "initializing")
        
        # Create progress callback for Bayesian optimization
        def progress_callback(iteration: int):
            # Allow API cancellation to stop long-running optimization.
            if stop_event is not None and getattr(stop_event, "is_set", None) is not None:
                if stop_event.is_set():
                    raise KeyboardInterrupt("Sensitivity job cancelled")
            _update_progress_file(out_dir, iteration, n_calls, "optimization")

            # Record coarse-grained completion per iteration.
            if ckpt is not None and iteration is not None:
                try:
                    it = int(iteration)
                except Exception:
                    it = -1
                if it >= 1:
                    vid = f"iter_{it}"
                    af = "__BAYES__"
                    if not ckpt.is_completed(vid, af):
                        ckpt.add_result(vid, af, {"status": "completed", "iteration": it})
        
        result = run_bayesian_sensitivity(
            cfg=cfg,
            input_dir=str(Path(input_dir)),
            n_calls=n_calls,
            n_initial_points=n_initial,
            objective=objective,
            n_files=len(files),
            output_dir=str(out_dir),
            verbose=True,
            progress_callback=progress_callback  # Pass callback for progress updates
        )
        
        # Mark as completed
        _update_progress_file(out_dir, n_calls, n_calls, "completed")
        print(f"[sensitivity] Bayesian optimization complete. Best objective: {result.get('best_value', 'N/A')}")
        
    except KeyboardInterrupt:
        # Graceful cancellation
        _update_progress_file(out_dir, 0, max(n_calls, 1), "cancelled")
        print("[sensitivity] Bayesian optimization cancelled.")
        
    except ImportError as e:
        print(f"[sensitivity] Bayesian method requires scikit-optimize: {e}")
        print("[sensitivity] Falling back to grid method...")
        _run_grid_sensitivity(cfg, scfg, files, out_dir, True, stop_event=stop_event)


def _run_grid_sensitivity(
    cfg: Any,
    scfg: Any,
    subset: List[str],
    out_dir: Path,
    compute_ci: bool,
    stop_event: Any = None,
) -> None:
    """
    Run grid-based sensitivity analysis with optional CI computation.
    
    Enhanced to support:
    - Nested parameter_grid config (analyzer -> param -> values)
    - Legacy flat grid config (for backward compatibility)
    - UnifiedMetricsComputer for all analyzer types
    - Index filtering based on config
    """
    
    # === Step 1: Parse grid configuration ===
    # Check for nested parameter_grid first (new format)
    param_grid_cfg = scfg.parameter_grid if hasattr(scfg, 'parameter_grid') else scfg.get('parameter_grid', None)
    grid_cfg = scfg.grid if hasattr(scfg, 'grid') else scfg.get('grid', {})
    
    if param_grid_cfg is not None:
        # New nested format: {"acoustic": {"spectrogram.nperseg": [...]}, ...}
        if hasattr(param_grid_cfg, '__dict__'):
            nested_grid = {k: v.__dict__ if hasattr(v, '__dict__') else v 
                          for k, v in param_grid_cfg.__dict__.items()}
        elif isinstance(param_grid_cfg, dict):
            nested_grid = param_grid_cfg
        else:
            nested_grid = {}
        
        grid = flatten_parameter_grid(nested_grid)
        print(f"[sensitivity] Using parameter_grid config with {len(grid)} parameter paths")
    else:
        # Legacy flat format: {"analyzer.harmonic_topology.stft.n_fft": [...]}
        if hasattr(grid_cfg, '__dict__'):
            grid = {k: v for k, v in grid_cfg.__dict__.items()}
        elif isinstance(grid_cfg, dict):
            grid = dict(grid_cfg)
        else:
            grid = {}
        print(f"[sensitivity] Using legacy grid config with {len(grid)} parameters")

    max_variants_val = scfg.max_variants if hasattr(scfg, 'max_variants') else scfg.get('max_variants', 200)
    max_variants = int(max_variants_val) if max_variants_val is not None else None
    
    # BASELINE runs with no overrides, i.e. on the config's own values, so the
    # sweep must be built relative to those -- not to grid[key][0].
    variants = [("BASELINE", {})] + generate_variants(
        grid,
        max_variants=max_variants,
        baseline_values=baseline_values_from_config(cfg, grid),
    )
    print(f"[sensitivity] Running {len(variants)} variants")

    n_jobs = int(cfg_get(cfg, "global_.processing.num_workers", 1))
    if n_jobs is None or n_jobs < 1:
        n_jobs = 1

    # === Step 2: Determine computation method ===
    # Check if we should use unified computer (new) or legacy H/T only
    use_unified = scfg.use_unified if hasattr(scfg, 'use_unified') else scfg.get('use_unified', True)
    
    # === Step 2.1: Optional configuration validation ===
    validate_config = scfg.validate if hasattr(scfg, 'validate') else scfg.get('validate', False)
    if validate_config:
        is_valid = check_and_warn(scfg)
        fail_on_error = scfg.fail_on_validation_error if hasattr(scfg, 'fail_on_validation_error') else False
        if not is_valid and fail_on_error:
            raise ValueError("Sensitivity configuration validation failed")
    
    if use_unified:
        # Create shared computer instance for all variants (performance optimization)
        ts_stats = scfg.ts_statistics if hasattr(scfg, 'ts_statistics') else scfg.get('ts_statistics', 'basic')
        include_dur = scfg.include_duration if hasattr(scfg, 'include_duration') else scfg.get('include_duration', False)
        
        computer = create_shared_computer(cfg, ts_statistics=ts_stats, include_duration=include_dur)
        print(f"[sensitivity] Using UnifiedMetricsComputer with {len(computer.analyzer_classes)} analyzers")
        
        # Use batch computation for each variant
        compute_fn = lambda audio_path, base_cfg, overrides: computer.compute_for_variant(audio_path, overrides)
    else:
        # Legacy: use original H/T only function (deprecated)
        compute_fn = compute_metrics_for_variant
    
    # === Step 3: Run all variants ===
    rows = []
    total_variants = len(variants)

    # Optional: lightweight checkpoint for desktop I/O manager visibility.
    ckpt = None
    try:
        from tethys_system.utils.checkpoint import SensitivityCheckpointManager
        ckpt = SensitivityCheckpointManager(out_dir / "sensitivity_checkpoint.json")
        ckpt.set_metadata("total_evals", int(total_variants))
    except Exception:
        ckpt = None
    
    # Initialize progress tracking
    _update_progress_file(out_dir, 0, total_variants, "initializing")
    
    for vid_idx, (vid, overrides) in enumerate(variants):
        if stop_event is not None and getattr(stop_event, "is_set", None) is not None:
            if stop_event.is_set():
                _update_progress_file(out_dir, vid_idx, total_variants, "cancelled")
                print("[sensitivity] Grid sensitivity cancelled.")
                return
        print(f"[sensitivity] running variant {vid} ({len(subset)} files)")
        results = Parallel(n_jobs=n_jobs)(
            delayed(compute_fn)(fp, cfg, overrides) for fp in subset
        )
        for r in results:
            r["variant_id"] = vid
        rows.extend(results)

        # Record coarse-grained completion per variant.
        if ckpt is not None:
            af = "__VARIANT__"
            if not ckpt.is_completed(vid, af):
                ckpt.add_result(vid, af, {"status": "completed", "variant_index": int(vid_idx)})

        # Update progress after each variant
        _update_progress_file(out_dir, vid_idx + 1, total_variants, "processing")

        # FIX-2: Yield the GIL briefly so the API event loop thread can
        # serve progress-polling requests.  Without this, heavy CPU work
        # in the sensitivity thread can starve the event loop on Windows
        # where the GIL is biased toward the currently-running thread.
        import time as _time
        _time.sleep(0)

    # Transition to post-processing stage so the UI shows the correct state
    # (variant loop done, summary/export still running).
    _update_progress_file(out_dir, total_variants, total_variants, "post_processing")

    df = pd.DataFrame(rows)
    df_path = out_dir / "sensitivity_results.parquet"
    try:
        df.to_parquet(df_path, index=False)
        print(f"[sensitivity] saved: {df_path}")
    except ImportError:
        # Parquet requires optional dependencies (pyarrow/fastparquet). Fall back to CSV.
        df_path = out_dir / "sensitivity_results.csv"
        df.to_csv(df_path, index=False)
        print(f"[sensitivity] parquet engine missing; saved CSV instead: {df_path}")

    # === Step 4: Get indices to analyze (filtering) ===
    indices_cfg = scfg.indices if hasattr(scfg, 'indices') else scfg.get('indices', None)
    target_indices = get_indices_by_config(indices_cfg)
    
    # Determine which metrics to include in summary
    all_metrics = [c for c in df.columns if c not in ["variant_id", "audio_path"]]
    
    if indices_cfg is not None:
        # Filter metrics based on target indices
        filtered_metrics = []
        for m in all_metrics:
            # Check if metric matches any target index
            if m in target_indices:
                filtered_metrics.append(m)
            else:
                # Check if metric is a variant of target index (e.g., F12_5_raw matches F12_5_raw)
                for idx in target_indices:
                    if m.startswith(idx) or idx in m:
                        filtered_metrics.append(m)
                        break
        metrics = filtered_metrics if filtered_metrics else all_metrics

        # An entry in indices.include that matches no output column produced no
        # rows and no message, so whole metric families could be absent from
        # every report while the config claimed to track them.
        unmatched = [
            idx for idx in target_indices
            if not any(m == idx or m.startswith(idx) or idx in m for m in all_metrics)
        ]
        if unmatched:
            print(
                f"[sensitivity] WARNING: {len(unmatched)} requested index/indices match no "
                f"output column and will be absent from every report: {sorted(unmatched)}"
            )
        print(f"[sensitivity] Analyzing {len(metrics)} metrics (filtered from {len(all_metrics)})")
    else:
        metrics = all_metrics
        print(f"[sensitivity] Analyzing all {len(metrics)} metrics")

    # === Step 5: Generate summary ===
    base = df[df["variant_id"] == "BASELINE"].set_index("audio_path")
    summary_rows = []
    
    for vid in df["variant_id"].unique():
        if vid == "BASELINE":
            continue
        cur = df[df["variant_id"] == vid].set_index("audio_path")
        common = base.index.intersection(cur.index)
        row = {"variant_id": vid, "n_common": int(len(common))}
        
        for m in metrics:
            if m not in base.columns or m not in cur.columns:
                continue
            x = base.loc[common, m]
            y = cur.loc[common, m]
            # Robust: drop NaN
            valid = x.notna() & y.notna()
            if valid.sum() < 5:
                row[f"{m}_corr"] = float("nan")
                row[f"{m}_mad"] = float("nan")
                if compute_ci:
                    row[f"{m}_ci_low"] = float("nan")
                    row[f"{m}_ci_high"] = float("nan")
            else:
                row[f"{m}_corr"] = float(x[valid].corr(y[valid]))
                row[f"{m}_mad"] = float((x[valid] - y[valid]).abs().median())
                
                # Compute 95% bootstrap CI if requested
                if compute_ci:
                    ci_low, ci_high = _bootstrap_ci(x[valid].values, y[valid].values)
                    row[f"{m}_ci_low"] = ci_low
                    row[f"{m}_ci_high"] = ci_high
                    
        summary_rows.append(row)

    summary = pd.DataFrame(summary_rows)
    s_path = out_dir / "sensitivity_summary.csv"
    summary.to_csv(s_path, index=False)
    print(f"[sensitivity] saved: {s_path}")
    
    # === Step 6: Generate category-grouped summary (enhanced output) ===
    cat_df = _generate_category_summary(summary, out_dir, target_indices)
    
    # === Step 7: Consolidated xlsx export ===
    export_xlsx = scfg.export_xlsx if hasattr(scfg, 'export_xlsx') else scfg.get('export_xlsx', True)
    if export_xlsx:
        _export_consolidated_xlsx(df, summary, cat_df, out_dir)

    # Mark as fully completed (all post-processing done).
    _update_progress_file(out_dir, total_variants, total_variants, "completed")


def _generate_category_summary(summary_df: pd.DataFrame, out_dir: Path, target_indices: List[str]) -> pd.DataFrame:
    """Generate sensitivity summary grouped by index category. Returns DataFrame for xlsx consolidation."""
    category_rows = []
    
    for _, row in summary_df.iterrows():
        vid = row["variant_id"]
        
        for col in row.index:
            if not col.endswith("_corr"):
                continue
            
            # Extract metric name
            metric = col.replace("_corr", "")
            category = get_category_for_index(metric)
            
            corr = row.get(f"{metric}_corr", float("nan"))
            mad = row.get(f"{metric}_mad", float("nan"))
            
            # Rate stability
            stability = _rate_stability(corr, mad)
            
            category_rows.append({
                "category": category,
                "metric": metric,
                "variant_id": vid,
                "corr": corr,
                "mad": mad,
                "stability": stability
            })
    
    if category_rows:
        cat_df = pd.DataFrame(category_rows)
        cat_path = out_dir / "sensitivity_summary_by_category.csv"
        cat_df.to_csv(cat_path, index=False)
        print(f"[sensitivity] saved: {cat_path}")
        return cat_df
    return pd.DataFrame()


def _rate_stability(corr: float, mad: float) -> str:
    """
    Rate metric stability based on correlation and MAD.
    
    Rating criteria:
    - Excellent: corr >= 0.98 and mad < 0.05
    - Good: corr >= 0.95 and mad < 0.10
    - Marginal: corr >= 0.90 or mad < 0.15
    - Poor: otherwise
    """
    if np.isnan(corr) or np.isnan(mad):
        return "Unknown"
    
    if corr >= 0.98 and mad < 0.05:
        return "Excellent"
    elif corr >= 0.95 and mad < 0.10:
        return "Good"
    elif corr >= 0.90 or mad < 0.15:
        return "Marginal"
    else:
        return "Poor"


def _export_consolidated_xlsx(
    results_df: pd.DataFrame, 
    summary_df: pd.DataFrame, 
    category_df: pd.DataFrame, 
    out_dir: Path
) -> None:
    """
    Export consolidated sensitivity analysis results to a single xlsx file.
    
    Creates a multi-sheet Excel workbook with:
    - Results: Full metrics for all files and variants
    - Summary: Correlation and MAD summary per variant
    - Categories: Summary grouped by metric category
    
    Parameters
    ----------
    results_df : pd.DataFrame
        Full results with all metrics
    summary_df : pd.DataFrame
        Summary with correlation/MAD per variant
    category_df : pd.DataFrame
        Category-grouped summary
    out_dir : Path
        Output directory
    """
    xlsx_path = out_dir / "sensitivity_consolidated.xlsx"
    
    try:
        with pd.ExcelWriter(xlsx_path, engine='openpyxl') as writer:
            # Sheet 1: Full results
            results_df.to_excel(writer, sheet_name='Results', index=False)
            
            # Sheet 2: Summary
            summary_df.to_excel(writer, sheet_name='Summary', index=False)
            
            # Sheet 3: Category summary (if available)
            if not category_df.empty:
                category_df.to_excel(writer, sheet_name='Categories', index=False)
            
            # Sheet 4: Metadata/info
            info_df = pd.DataFrame({
                'Key': ['total_files', 'total_variants', 'metrics_analyzed', 'generated_at'],
                'Value': [
                    results_df['audio_path'].nunique() if 'audio_path' in results_df.columns else 0,
                    results_df['variant_id'].nunique() if 'variant_id' in results_df.columns else 0,
                    len([c for c in summary_df.columns if c.endswith('_corr')]),
                    pd.Timestamp.now().isoformat()
                ]
            })
            info_df.to_excel(writer, sheet_name='Info', index=False)
        
        print(f"[sensitivity] saved consolidated xlsx: {xlsx_path}")
    except ImportError:
        print("[sensitivity] openpyxl not installed - xlsx export skipped. Install with: pip install openpyxl")
    except Exception as e:
        print(f"[sensitivity] xlsx export failed: {e}")


def _bootstrap_ci(x: np.ndarray, y: np.ndarray, n_bootstrap: int = 1000, ci: float = 0.95) -> Tuple[float, float]:
    """
    Compute bootstrap confidence interval for correlation.
    
    Parameters
    ----------
    x, y : np.ndarray
        Paired observations
    n_bootstrap : int
        Number of bootstrap samples
    ci : float
        Confidence level (default: 0.95)
        
    Returns
    -------
    (ci_low, ci_high) : Tuple[float, float]
        Lower and upper bounds of CI
    """
    n = len(x)
    if n < 5:
        return float("nan"), float("nan")
    
    rng = np.random.default_rng(42)  # Reproducible
    boot_corrs = []
    
    for _ in range(n_bootstrap):
        idx = rng.choice(n, size=n, replace=True)
        boot_x = x[idx]
        boot_y = y[idx]
        # Avoid constant arrays
        if np.std(boot_x) > 1e-10 and np.std(boot_y) > 1e-10:
            boot_corrs.append(np.corrcoef(boot_x, boot_y)[0, 1])
    
    if len(boot_corrs) < 10:
        return float("nan"), float("nan")
    
    alpha = 1 - ci
    ci_low = float(np.percentile(boot_corrs, 100 * alpha / 2))
    ci_high = float(np.percentile(boot_corrs, 100 * (1 - alpha / 2)))
    
    return ci_low, ci_high


# =============================================================================
# T Threshold Scan (Post-Processing, Non-Disruptive)
# =============================================================================

def run_t_threshold_scan(
    audio_files: List[str],
    base_cfg: Any,
    height_methods: List[str] = None,
    min_distances: List[float] = None,
    output_dir: str = None,
    n_jobs: int = 1,
    verbose: bool = True
) -> pd.DataFrame:
    """
    Scan T metric across peak detection thresholds.
    
    This is a POST-PROCESSING function that runs AFTER the main analysis.
    It does NOT modify the primary analysis pipeline.
    
    Parameters
    ----------
    audio_files : List[str]
        List of audio file paths to analyze
    base_cfg : Any
        Base configuration object
    height_methods : List[str]
        Height threshold methods to scan (default: ["mean", "median", "p75", "mad"])
    min_distances : List[float]
        Minimum peak distances in seconds to scan (default: [0.05, 0.1, 0.2])
    output_dir : str, optional
        Output directory for results CSV
    n_jobs : int
        Number of parallel jobs
    verbose : bool
        Print progress
        
    Returns
    -------
    pd.DataFrame
        Results with columns: file, height_method, min_distance_sec, T_event_density, T_n_events
    """
    if height_methods is None:
        height_methods = ["mean", "median", "p75", "mad"]
    if min_distances is None:
        min_distances = [0.05, 0.1, 0.2]
    
    if verbose:
        n_combos = len(height_methods) * len(min_distances)
        print(f"[t_threshold_scan] Scanning {n_combos} parameter combinations across {len(audio_files)} files")
    
    def compute_t_variants(audio_path: str) -> List[Dict[str, Any]]:
        """Compute T metrics for all threshold variants for one file."""
        results = []
        
        try:
            y, sr = load_audio(audio_path, base_cfg)
            duration = float(len(y)) / float(sr) if sr > 0 else float("nan")
            
            # Get base novelty params
            def g(path: str, default: Any):
                return cfg_get(base_cfg, path, default)
            
            t_stft = STFTParams(
                n_fft=int(g("analyzer.eventfulness.novelty.stft.n_fft", 2048)),
                hop_length=int(g("analyzer.eventfulness.novelty.stft.hop_length", 256)),
                window=str(g("analyzer.eventfulness.novelty.stft.window", "hann")),
                center=bool(g("analyzer.eventfulness.novelty.stft.center", False)),
            )
            novelty_params = NoveltyParams(
                stft=t_stft,
                power=float(g("analyzer.eventfulness.novelty.power", 2.0)),
                log_gamma=float(g("analyzer.eventfulness.novelty.log_gamma", 10.0)),
                smooth_frames=int(g("analyzer.eventfulness.novelty.smooth_frames", 3)),
                normalize=bool(g("analyzer.eventfulness.novelty.normalize", True)),
            )
            
            # Compute novelty once (shared across all threshold variants)
            nov, fr = spectral_flux_novelty(y, sr, novelty_params)
            
            # Scan threshold parameters
            for hm in height_methods:
                for md in min_distances:
                    peaks_params = PeakPickingParams(
                        height_method=hm,
                        height_fixed=None,
                        height_scale=1.0,
                        min_distance_sec=md,
                        prominence=None,
                    )
                    peaks = pick_peaks(nov, fr, peaks_params)
                    t = float(event_density(peaks, duration))
                    
                    results.append({
                        "audio_path": audio_path,
                        "height_method": hm,
                        "min_distance_sec": md,
                        "T_event_density": t,
                        "T_n_events": int(len(peaks)),
                        "duration_s": duration,
                    })
        except Exception as e:
            # Record error but don't crash
            for hm in height_methods:
                for md in min_distances:
                    results.append({
                        "audio_path": audio_path,
                        "height_method": hm,
                        "min_distance_sec": md,
                        "T_event_density": float("nan"),
                        "T_n_events": 0,
                        "duration_s": float("nan"),
                        "error": str(e),
                    })
        
        return results
    
    # Run in parallel
    all_results = Parallel(n_jobs=n_jobs)(
        delayed(compute_t_variants)(fp) for fp in audio_files
    )
    
    # Flatten results
    rows = []
    for file_results in all_results:
        rows.extend(file_results)
    
    df = pd.DataFrame(rows)
    
    if verbose:
        print(f"[t_threshold_scan] Computed {len(df)} result rows")
        
        # Print stability summary
        for hm in height_methods:
            subset = df[df["height_method"] == hm]
            mean_t = subset["T_event_density"].mean()
            std_t = subset["T_event_density"].std()
            print(f"  {hm}: mean(T)={mean_t:.3f}, std(T)={std_t:.3f}")
    
    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        csv_path = out_path / "t_threshold_scan.csv"
        df.to_csv(csv_path, index=False)
        if verbose:
            print(f"[t_threshold_scan] Saved: {csv_path}")
    
    return df


def run_t_threshold_scan_from_config(cfg: Any, input_dir: str) -> pd.DataFrame:
    """
    Run T threshold scan based on config settings.
    
    Requires config.analysis.sensitivity.t_threshold_scan.enabled = True
    """
    scan_cfg = cfg_get(cfg, "analysis.sensitivity.t_threshold_scan", None)
    if scan_cfg is None:
        print("[t_threshold_scan] No t_threshold_scan config found.")
        return pd.DataFrame()
    
    enabled = scan_cfg.get("enabled", False) if isinstance(scan_cfg, dict) else getattr(scan_cfg, "enabled", False)
    if not enabled:
        print("[t_threshold_scan] Disabled in config.")
        return pd.DataFrame()
    
    # Get scan parameters
    if isinstance(scan_cfg, dict):
        height_methods = scan_cfg.get("height_methods", ["mean", "median", "p75", "mad"])
        min_distances = scan_cfg.get("min_distances_sec", [0.05, 0.1, 0.2])
    else:
        height_methods = getattr(scan_cfg, "height_methods", ["mean", "median", "p75", "mad"])
        min_distances = getattr(scan_cfg, "min_distances_sec", [0.05, 0.1, 0.2])
    
    # Get file list and subset
    files = list_audio_files(input_dir)
    subset_cfg = cfg_get(cfg, "analysis.sensitivity.subset", {})
    subset_n = int(subset_cfg.get("n_files", 50) if isinstance(subset_cfg, dict) else getattr(subset_cfg, "n_files", 50))
    subset_seed = int(subset_cfg.get("seed", 42) if isinstance(subset_cfg, dict) else getattr(subset_cfg, "seed", 42))
    subset = sample_files(files, subset_n, subset_seed)
    
    # Get output dir
    out_dir = cfg_get(cfg, "analysis.sensitivity.output_dir", "output/sensitivity_results")
    
    # Get n_jobs
    n_jobs = int(cfg_get(cfg, "global_.processing.num_workers", 1) or 1)
    
    return run_t_threshold_scan(
        audio_files=subset,
        base_cfg=cfg,
        height_methods=height_methods,
        min_distances=min_distances,
        output_dir=out_dir,
        n_jobs=n_jobs,
        verbose=True
    )

