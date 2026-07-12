# tethys_system/analysis/bayesian_sensitivity.py
"""
Bayesian Optimization for Parameter Sensitivity Analysis.

Uses Gaussian Process-based Bayesian Optimization (via scikit-optimize)
for efficient exploration of parameter space.

Advantages over grid search:
1. Sample-efficient: fewer evaluations needed
2. Handles continuous parameters naturally
3. Can optimize for specific objectives (e.g., maximize H_consonance stability)

Usage:
    from tethys_system.analysis.bayesian_sensitivity import run_bayesian_sensitivity
    
    results = run_bayesian_sensitivity(
        cfg, input_dir, 
        n_calls=50,
        objective="stability"  # or "maximize_H" or "minimize_T_variance"
    )
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

# Import core computation functions
from tethys_system.analysis.sensitivity_runner import (
    cfg_get, list_audio_files, sample_files, compute_metrics_for_variant
)


@dataclass
class ParameterSpace:
    """Definition of a parameter with its search bounds."""
    name: str           # Full path, e.g. "analyzer.eventfulness.peaks.height_scale"
    low: float          # Lower bound
    high: float         # Upper bound
    prior: str = "uniform"  # "uniform" or "log-uniform"
    dtype: str = "float"    # "float" or "int"


# Default parameter space for sensitivity analysis
# Organized by analyzer category for maintainability
DEFAULT_PARAM_SPACE = [
    # ==========================================================================
    # T (Eventfulness) parameters - core temporal event detection
    # ==========================================================================
    ParameterSpace("analyzer.eventfulness.peaks.height_scale", 0.3, 3.0, "log-uniform"),
    ParameterSpace("analyzer.eventfulness.peaks.min_distance_sec", 0.02, 0.5, "log-uniform"),
    ParameterSpace("analyzer.eventfulness.novelty.log_gamma", 1.0, 100.0, "log-uniform"),
    ParameterSpace("analyzer.eventfulness.novelty.smooth_frames", 1, 10, "uniform", "int"),
    
    # ==========================================================================
    # H (Harmonic Topology) parameters - pitch-class set analysis
    # ==========================================================================
    ParameterSpace("analyzer.harmonic_topology.chroma.power", 0.5, 4.0, "uniform"),
    ParameterSpace("analyzer.harmonic_topology.stft.n_fft", 2048, 8192, "uniform", "int"),
    ParameterSpace("analyzer.harmonic_topology.stft.hop_length", 512, 4096, "uniform", "int"),
    
    # ==========================================================================
    # Acoustic parameters - MAAD-based soundscape indices
    # ==========================================================================
    ParameterSpace("analyzer.acoustic.spectrogram.nperseg", 256, 4096, "log-uniform", "int"),
    ParameterSpace("analyzer.acoustic.spectrogram.noverlap_ratio", 0.25, 0.9, "uniform"),
    ParameterSpace("analyzer.acoustic.temporal.db_threshold", -50, 0, "uniform"),
    
    # ==========================================================================
    # Chord parameters - harmonic template matching and HMM smoothing
    # ==========================================================================
    ParameterSpace("analyzer.chord.template.harmonic_decay", 0.3, 0.9, "uniform"),
    ParameterSpace("analyzer.chord.hmm.self_transition_prob", 0.85, 0.999, "uniform"),
    ParameterSpace("analyzer.chord.hmm.observation_temperature", 0.5, 5.0, "log-uniform"),
    
    # ==========================================================================
    # Dissonance parameters - Plomp-Levelt sensory dissonance
    # ==========================================================================
    ParameterSpace("analyzer.dissonance.dissonance_function.sigma", 5, 30, "uniform"),
    ParameterSpace("analyzer.dissonance.dissonance_function.peak_frequency", 20, 60, "uniform"),
    
    # ==========================================================================
    # Tempo parameters - novelty detection for transient events
    # ==========================================================================
    ParameterSpace("analyzer.tempo.gamma_spectral", 30.0, 300.0, "log-uniform"),
    ParameterSpace("analyzer.tempo.gamma_complex", 3.0, 30.0, "log-uniform"),
    ParameterSpace("analyzer.tempo.plp_peak_prominence", 0.005, 0.1, "log-uniform"),
    
    # ==========================================================================
    # Tonnetz parameters - Neo-Riemannian harmonic space
    # ==========================================================================
    ParameterSpace("analyzer.tonnetz.semantic.hmm_transition_probability", 0.2, 0.8, "uniform"),
    ParameterSpace("analyzer.tonnetz.semantic.frame_rate", 5, 30, "uniform", "int"),
    
    # ==========================================================================
    # Musical parameters - onset/beat detection (madmom-based)
    # ==========================================================================
    ParameterSpace("analyzer.musical.parameters.onset_peak_threshold", 0.2, 0.8, "uniform"),
    ParameterSpace("analyzer.musical.parameters.fps_onset", 50, 200, "uniform", "int"),
    
    # ==========================================================================
    # BirdNET parameters - species classification confidence
    # ==========================================================================
    ParameterSpace("analyzer.birdnet.parameters.min_confidence", 0.01, 0.5, "log-uniform"),
    
    # ==========================================================================
    # YAMNet parameters - sound event classification
    # ==========================================================================
    ParameterSpace("analyzer.yamnet.parameters.confidence_threshold", 0.01, 0.5, "log-uniform"),
    ParameterSpace("analyzer.yamnet.parameters.top_k", 1, 10, "uniform", "int"),
]


def create_skopt_space(params: List[ParameterSpace]):
    """Convert ParameterSpace list to skopt Dimensions."""
    try:
        from skopt.space import Real, Integer
    except ImportError:
        raise ImportError(
            "scikit-optimize required for Bayesian optimization.\n"
            "Install with: pip install scikit-optimize"
        )
    
    dimensions = []
    for p in params:
        if p.dtype == "int":
            dim = Integer(int(p.low), int(p.high), name=p.name)
        else:
            dim = Real(p.low, p.high, prior=p.prior, name=p.name)
        dimensions.append(dim)
    
    return dimensions


def compute_objective(
    files: List[str],
    cfg: Any,
    param_values: List[Any],
    param_names: List[str],
    objective_type: str = "stability"
) -> float:
    """
    Compute objective function for a parameter configuration.
    
    Objective types:
    - "stability": Minimize variance of T_event_density across files
    - "maximize_H": Maximize mean F12_5_raw (consonance)
    - "minimize_T_variance": Minimize coefficient of variation of T
    - "balance": Combined objective: high H consonance, stable T
    
    Returns:
        float: Objective value (lower is better for minimization)
    """
    # Build overrides dict
    overrides = {name: val for name, val in zip(param_names, param_values)}
    
    # Compute metrics for all files
    results = []
    for fp in files:
        try:
            r = compute_metrics_for_variant(fp, cfg, overrides)
            results.append(r)
        except Exception:
            continue
    
    if len(results) < 3:
        return 1e10  # Penalty for failed runs
    
    df = pd.DataFrame(results)
    
    if objective_type == "stability":
        # Minimize variance of T_event_density
        var_t = df["T_event_density"].var()
        return float(var_t) if not np.isnan(var_t) else 1e10
    
    elif objective_type == "maximize_H":
        # Maximize mean H_consonance (negate for minimization)
        if "F12_5_raw" in df.columns:
            mean_h = df["F12_5_raw"].mean()
            return -float(mean_h) if not np.isnan(mean_h) else 1e10
        return 1e10
    
    elif objective_type == "minimize_T_variance":
        # Minimize coefficient of variation of T
        mean_t = df["T_event_density"].mean()
        std_t = df["T_event_density"].std()
        if mean_t > 0:
            cv = std_t / mean_t
            return float(cv) if not np.isnan(cv) else 1e10
        return 1e10
    
    elif objective_type == "balance":
        # Combined: maximize H consonance stability + minimize T variance
        h_std = df["F12_5_raw"].std() if "F12_5_raw" in df.columns else 1.0
        t_cv = df["T_event_density"].std() / max(df["T_event_density"].mean(), 1e-6)
        return float(h_std + t_cv)
    
    else:
        raise ValueError(f"Unknown objective type: {objective_type}")


def run_bayesian_sensitivity(
    cfg: Any,
    input_dir: str,
    n_calls: int = 50,
    n_initial_points: int = 10,
    param_space: Optional[List[ParameterSpace]] = None,
    objective: str = "stability",
    n_files: int = 20,
    seed: int = 42,
    output_dir: Optional[str] = None,
    verbose: bool = True,
    progress_callback: Optional[Callable[[int], None]] = None,
) -> Dict[str, Any]:
    """
    Run Bayesian optimization for parameter sensitivity analysis.
    
    Args:
        cfg: Config object
        input_dir: Directory containing audio files
        n_calls: Total number of evaluations (default: 50)
        n_initial_points: Initial random samples before GP (default: 10)
        param_space: List of ParameterSpace (default: DEFAULT_PARAM_SPACE)
        objective: Objective type ("stability", "maximize_H", "minimize_T_variance", "balance")
        n_files: Number of files to use for evaluation (default: 20)
        seed: Random seed for reproducibility
        output_dir: Optional output directory for results
        verbose: Print progress
        progress_callback: Optional callback called after each evaluation with 1-based iteration index
    
    Returns:
        Dict with keys:
        - best_params: Best parameter configuration found
        - best_value: Best objective value
        - all_results: DataFrame of all evaluations
        - optimization_result: skopt OptimizeResult object
    """
    try:
        from skopt import gp_minimize
        from skopt.callbacks import DeltaYStopper
    except ImportError:
        raise ImportError(
            "scikit-optimize required.\n"
            "Install with: pip install scikit-optimize"
        )
    
    if param_space is None:
        param_space = DEFAULT_PARAM_SPACE
    
    # List and sample files
    files = list_audio_files(input_dir)
    if not files:
        raise ValueError(f"No audio files found in {input_dir}")
    
    subset = sample_files(files, n_files, seed)
    if verbose:
        print(f"[bayesian] Using {len(subset)} files for evaluation")
        print(f"[bayesian] Optimizing: {objective}")
        print(f"[bayesian] Parameters: {[p.name for p in param_space]}")
    
    # Create skopt space
    dimensions = create_skopt_space(param_space)
    param_names = [p.name for p in param_space]
    
    # Track all evaluations
    all_results = []
    
    def objective_fn(param_values):
        """Objective function wrapper for skopt."""
        val = compute_objective(subset, cfg, param_values, param_names, objective)
        
        # Store result
        result_row = {"objective_value": val}
        for name, pval in zip(param_names, param_values):
            result_row[name] = pval
        all_results.append(result_row)
        if progress_callback is not None:
            # Call after recording the evaluation so UI/API can track progress.
            progress_callback(len(all_results))
        
        if verbose:
            print(f"[bayesian] eval {len(all_results)}/{n_calls}: obj={val:.6f}")
        
        return val
    
    # Run Bayesian optimization
    if verbose:
        print(f"[bayesian] Starting optimization with {n_calls} evaluations...")
    
    result = gp_minimize(
        objective_fn,
        dimensions,
        n_calls=n_calls,
        n_initial_points=n_initial_points,
        random_state=seed,
        verbose=False,
        noise="gaussian"
    )
    
    # Extract best parameters
    best_params = {name: val for name, val in zip(param_names, result.x)}
    
    if verbose:
        print(f"\n[bayesian] Optimization complete!")
        print(f"[bayesian] Best objective: {result.fun:.6f}")
        print(f"[bayesian] Best parameters:")
        for name, val in best_params.items():
            print(f"  {name}: {val}")
    
    # Create results DataFrame
    results_df = pd.DataFrame(all_results)
    
    # Save if output_dir specified
    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        
        results_df.to_csv(out_path / "bayesian_results.csv", index=False)
        
        # Save best params as JSON
        import json
        with open(out_path / "best_params.json", "w") as f:
            # Ensure numpy scalar types are JSON-serializable on Windows.
            def _json_safe(v):
                try:
                    import numpy as _np
                    if isinstance(v, _np.integer):
                        return int(v)
                    if isinstance(v, _np.floating):
                        return float(v)
                except Exception:
                    pass
                return v

            best_params_json = {k: _json_safe(v) for k, v in best_params.items()}
            json.dump(best_params_json, f, indent=2)
        
        if verbose:
            print(f"[bayesian] Results saved to {out_path}")
    
    return {
        "best_params": best_params,
        "best_value": float(result.fun),
        "all_results": results_df,
        "optimization_result": result
    }


def plot_convergence(result: Dict[str, Any], output_path: Optional[str] = None):
    """
    Plot convergence of Bayesian optimization.
    
    Args:
        result: Output from run_bayesian_sensitivity
        output_path: Optional path to save figure
    """
    try:
        from skopt.plots import plot_convergence as skopt_plot_convergence
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib and skopt required for plotting")
        return
    
    ax = skopt_plot_convergence(result["optimization_result"])
    ax.set_title("Bayesian Optimization Convergence")
    
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        print(f"[bayesian] Convergence plot saved to {output_path}")
    else:
        plt.show()


def plot_objective_vs_parameters(result: Dict[str, Any], output_path: Optional[str] = None):
    """
    Plot objective value vs each parameter.
    
    Args:
        result: Output from run_bayesian_sensitivity
        output_path: Optional path to save figure
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib required for plotting")
        return
    
    df = result["all_results"]
    param_cols = [c for c in df.columns if c != "objective_value"]
    n_params = len(param_cols)
    
    fig, axes = plt.subplots(1, n_params, figsize=(4 * n_params, 4))
    if n_params == 1:
        axes = [axes]
    
    for ax, col in zip(axes, param_cols):
        ax.scatter(df[col], df["objective_value"], alpha=0.6)
        ax.set_xlabel(col.split(".")[-1])
        ax.set_ylabel("Objective")
        ax.set_title(col.split(".")[-2])
    
    plt.suptitle("Objective vs Parameters")
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches="tight")
        print(f"[bayesian] Parameter plot saved to {output_path}")
    else:
        plt.show()
