# tethys_system/analysis/global_sensitivity.py
"""
Global Sensitivity Analysis using SALib.

Implements Sobol indices and Morris screening methods for comprehensive
parameter sensitivity analysis. These methods quantify the influence of
individual parameters and their interactions on model outputs.

References:
    - Sobol, I.M. (2001). Global sensitivity indices for nonlinear mathematical 
      models and their Monte Carlo estimates. Mathematics and Computers in Simulation.
    - Morris, M.D. (1991). Factorial Sampling Plans for Preliminary Computational 
      Experiments. Technometrics.

Equations:
    Sobol First-Order Index (S1):
    S1_i = V[E(Y|X_i)] / V(Y)
    
    Sobol Total-Order Index (ST):
    ST_i = E[V(Y|X_~i)] / V(Y)
    
    Morris Elementary Effect:
    EE_i = [f(X_1,...,X_i+delta,...,X_k) - f(X)] / delta

Parameters:
    - num_vars: Number of input parameters
    - names: Parameter names (list of strings)
    - bounds: Parameter bounds [[low, high], ...]
    - N: Number of samples (Sobol: 2^n recommended, Morris: trajectories)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class ProblemDefinition:
    """SALib problem definition for sensitivity analysis."""
    num_vars: int
    names: List[str]
    bounds: List[List[float]]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to SALib-compatible problem dict."""
        return {
            'num_vars': self.num_vars,
            'names': self.names,
            'bounds': self.bounds
        }


# Default parameter space for Tethys sensitivity analysis
DEFAULT_PROBLEM = ProblemDefinition(
    num_vars=5,
    names=[
        'eventfulness.peaks.height_scale',
        'eventfulness.peaks.min_distance_sec', 
        'eventfulness.novelty.log_gamma',
        'chroma.power',
        'chord.template.harmonic_decay'
    ],
    bounds=[
        [0.3, 3.0],    # height_scale
        [0.02, 0.5],   # min_distance_sec
        [1.0, 100.0],  # log_gamma
        [0.5, 4.0],    # chroma power
        [0.3, 0.95]    # harmonic_decay
    ]
)


def run_sobol_analysis(
    problem: ProblemDefinition,
    evaluate_fn: Callable[[np.ndarray], np.ndarray],
    n_samples: int = 1024,
    calc_second_order: bool = True,
    seed: int = 42,
    output_dir: Optional[str] = None,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Run Sobol sensitivity analysis.
    
    Sobol indices decompose variance into contributions from individual
    parameters (first-order) and interactions (total-order).
    
    Args:
        problem: Parameter definitions (names, bounds)
        evaluate_fn: Model evaluation function, takes (N, num_vars) array, returns (N,) array
        n_samples: Number of base samples (actual evaluations = n_samples * (2*num_vars + 2))
        calc_second_order: Compute second-order interaction indices
        seed: Random seed for reproducibility
        output_dir: Optional output directory for results
        verbose: Print progress
    
    Returns:
        Dict with keys:
        - S1: First-order indices (main effects)
        - ST: Total-order indices (including interactions)
        - S2: Second-order indices (if calc_second_order=True)
        - S1_conf, ST_conf: Confidence intervals
        - problem: Problem definition used
    """
    try:
        from SALib.sample.sobol import sample
        from SALib.analyze.sobol import analyze
    except ImportError:
        raise ImportError(
            "SALib required for global sensitivity analysis.\n"
            "Install with: pip install SALib>=1.4.7"
        )
    
    prob_dict = problem.to_dict()
    
    if verbose:
        print(f"[sobol] Generating {n_samples} base samples for {problem.num_vars} parameters...")
    
    # Generate samples using Sobol sequence
    param_values = sample(prob_dict, n_samples, calc_second_order=calc_second_order, seed=seed)
    
    if verbose:
        print(f"[sobol] Total model evaluations: {len(param_values)}")
    
    # Evaluate model
    Y = evaluate_fn(param_values)
    
    if verbose:
        print(f"[sobol] Analyzing results...")
    
    # Perform Sobol analysis
    Si = analyze(prob_dict, Y, calc_second_order=calc_second_order, print_to_console=verbose)
    
    results = {
        'S1': Si['S1'].tolist(),
        'ST': Si['ST'].tolist(),
        'S1_conf': Si['S1_conf'].tolist(),
        'ST_conf': Si['ST_conf'].tolist(),
        'names': problem.names,
        'n_samples': n_samples,
        'n_evaluations': len(param_values)
    }
    
    if calc_second_order and 'S2' in Si:
        results['S2'] = Si['S2'].tolist()
        results['S2_conf'] = Si['S2_conf'].tolist()
    
    # Create summary DataFrame
    summary_df = pd.DataFrame({
        'parameter': problem.names,
        'S1': Si['S1'],
        'S1_conf': Si['S1_conf'],
        'ST': Si['ST'],
        'ST_conf': Si['ST_conf']
    })
    
    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        summary_df.to_csv(out_path / 'sobol_indices.csv', index=False)
        if verbose:
            print(f"[sobol] Results saved to {out_path / 'sobol_indices.csv'}")
    
    results['summary_df'] = summary_df
    return results


def run_morris_analysis(
    problem: ProblemDefinition,
    evaluate_fn: Callable[[np.ndarray], np.ndarray],
    n_trajectories: int = 100,
    num_levels: int = 4,
    seed: int = 42,
    output_dir: Optional[str] = None,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    Run Morris screening analysis.
    
    Morris method efficiently identifies influential parameters using
    elementary effects. Good for initial screening with many parameters.
    
    Args:
        problem: Parameter definitions (names, bounds)
        evaluate_fn: Model evaluation function
        n_trajectories: Number of Morris trajectories (typical: 10-100)
        num_levels: Number of grid levels (typical: 4-10)
        seed: Random seed for reproducibility
        output_dir: Optional output directory for results
        verbose: Print progress
    
    Returns:
        Dict with keys:
        - mu: Mean of elementary effects (direction of influence)
        - mu_star: Mean of absolute elementary effects (magnitude)
        - sigma: Standard deviation (interaction/nonlinearity indicator)
        - names: Parameter names
    """
    try:
        from SALib.sample.morris import sample
        from SALib.analyze.morris import analyze
    except ImportError:
        raise ImportError(
            "SALib required for global sensitivity analysis.\n"
            "Install with: pip install SALib>=1.4.7"
        )
    
    prob_dict = problem.to_dict()
    
    if verbose:
        print(f"[morris] Generating {n_trajectories} trajectories for {problem.num_vars} parameters...")
    
    # Generate samples using Morris method
    param_values = sample(prob_dict, N=n_trajectories, num_levels=num_levels, seed=seed)
    
    if verbose:
        print(f"[morris] Total model evaluations: {len(param_values)}")
    
    # Evaluate model
    Y = evaluate_fn(param_values)
    
    if verbose:
        print(f"[morris] Analyzing results...")
    
    # Perform Morris analysis
    Si = analyze(prob_dict, param_values, Y, conf_level=0.95, 
                 print_to_console=verbose, num_levels=num_levels)
    
    results = {
        'mu': Si['mu'].tolist(),
        'mu_star': Si['mu_star'].tolist(),
        'sigma': Si['sigma'].tolist(),
        'names': problem.names,
        'n_trajectories': n_trajectories,
        'n_evaluations': len(param_values)
    }
    
    # Create summary DataFrame
    summary_df = pd.DataFrame({
        'parameter': problem.names,
        'mu': Si['mu'],
        'mu_star': Si['mu_star'],
        'sigma': Si['sigma']
    })
    
    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        summary_df.to_csv(out_path / 'morris_screening.csv', index=False)
        if verbose:
            print(f"[morris] Results saved to {out_path / 'morris_screening.csv'}")
    
    results['summary_df'] = summary_df
    return results


def create_tethys_evaluator(
    cfg: Any,
    input_dir: str,
    target_metric: str = 'T_event_density',
    n_files: int = 20,
    seed: int = 42
) -> Callable[[np.ndarray], np.ndarray]:
    """
    Create an evaluation function for Tethys metrics.
    
    Args:
        cfg: Tethys configuration object
        input_dir: Directory containing audio files
        target_metric: Metric column to use as output (e.g., 'T_event_density', 'F12_5_raw')
        n_files: Number of files to use for evaluation
        seed: Random seed for file sampling
    
    Returns:
        Callable that takes (N, num_vars) parameter array and returns (N,) metric values
    """
    from tethys_system.analysis.sensitivity_runner import (
        list_audio_files, sample_files, compute_metrics_for_variant
    )
    
    # Sample files once
    files = list_audio_files(input_dir)
    subset = sample_files(files, n_files, seed)
    
    def evaluate(param_values: np.ndarray) -> np.ndarray:
        """Evaluate Tethys model for each parameter configuration."""
        n_configs = len(param_values)
        results = np.zeros(n_configs)
        
        for i, params in enumerate(param_values):
            # Build overrides from parameter vector
            overrides = {
                'analyzer.eventfulness.peaks.height_scale': float(params[0]),
                'analyzer.eventfulness.peaks.min_distance_sec': float(params[1]),
                'analyzer.eventfulness.novelty.log_gamma': float(params[2]),
                'analyzer.harmonic_topology.chroma.power': float(params[3]),
                'analyzer.chord.template.harmonic_decay': float(params[4])
            }
            
            # Compute metrics for all files and aggregate
            metrics = []
            for fp in subset:
                try:
                    r = compute_metrics_for_variant(fp, cfg, overrides)
                    if target_metric in r:
                        m = r[target_metric]
                        if not np.isnan(m):
                            metrics.append(m)
                except Exception:
                    continue
            
            # Use mean as aggregate
            results[i] = np.mean(metrics) if metrics else np.nan
        
        return results
    
    return evaluate


def run_global_sensitivity(
    cfg: Any,
    input_dir: str,
    method: str = 'sobol',
    target_metric: str = 'T_event_density',
    n_samples: int = 256,
    n_files: int = 20,
    seed: int = 42,
    output_dir: Optional[str] = None,
    verbose: bool = True
) -> Dict[str, Any]:
    """
    High-level interface for global sensitivity analysis.
    
    Args:
        cfg: Tethys configuration object
        input_dir: Directory containing audio files
        method: 'sobol' or 'morris'
        target_metric: Metric to analyze
        n_samples: Number of base samples (Sobol) or trajectories (Morris)
        n_files: Number of audio files to use
        seed: Random seed
        output_dir: Optional output directory
        verbose: Print progress
    
    Returns:
        Dict with sensitivity indices and summary DataFrame
    """
    if verbose:
        print(f"[global_sensitivity] Method: {method.upper()}")
        print(f"[global_sensitivity] Target: {target_metric}")
        print(f"[global_sensitivity] Files: {n_files}, Samples: {n_samples}")
    
    # Create evaluator
    evaluate_fn = create_tethys_evaluator(
        cfg, input_dir, target_metric, n_files, seed
    )
    
    # Run analysis
    if method.lower() == 'sobol':
        return run_sobol_analysis(
            DEFAULT_PROBLEM, evaluate_fn, n_samples=n_samples,
            seed=seed, output_dir=output_dir, verbose=verbose
        )
    elif method.lower() == 'morris':
        return run_morris_analysis(
            DEFAULT_PROBLEM, evaluate_fn, n_trajectories=n_samples,
            seed=seed, output_dir=output_dir, verbose=verbose
        )
    else:
        raise ValueError(f"Unknown method: {method}. Use 'sobol' or 'morris'.")
