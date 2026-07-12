# complete_sensitivity_demo.py
"""
Complete Sensitivity Analysis Demo for Tethys

Runs full Sobol and Morris global sensitivity analysis with visualization.
"""
import warnings
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)

import os
import sys
from pathlib import Path

# Setup config first
script_dir = Path(__file__).parent
config_path = script_dir / "config.json"

from tethys_system.utils.config import set_config_path
set_config_path(str(config_path))

import numpy as np
import pandas as pd

print("=" * 60)
print("  TETHYS GLOBAL SENSITIVITY ANALYSIS DEMO")
print("=" * 60)

# -----------------------------------------------------------------------------
# 1. Demonstrate SALib integration with a synthetic evaluator
# -----------------------------------------------------------------------------
from tethys_system.analysis.global_sensitivity import (
    ProblemDefinition,
    run_sobol_analysis,
    run_morris_analysis,
)

# Define a simple test problem with 3 parameters
test_problem = ProblemDefinition(
    num_vars=3,
    names=["height_scale", "min_distance_sec", "log_gamma"],
    bounds=[
        [0.5, 2.0],   # height_scale
        [0.05, 0.3],  # min_distance_sec
        [5.0, 50.0],  # log_gamma
    ],
)

# Create a synthetic evaluator that mimics T metric sensitivity
def synthetic_evaluator(params: np.ndarray) -> np.ndarray:
    """
    Synthetic model for T metric:
    T = base + a1*x1 + a2*x2 + a3*x3 + a12*x1*x2 + noise
    
    Parameters:
        params: (N, 3) array of [height_scale, min_distance_sec, log_gamma]
    Returns:
        (N,) array of metric values
    """
    x1 = params[:, 0]  # height_scale - should be most influential
    x2 = params[:, 1]  # min_distance_sec - moderate influence
    x3 = params[:, 2]  # log_gamma - weak influence
    
    # T ~ base + 0.5*x1 + 0.3*x2 + 0.1*x3 + 0.15*x1*x2
    base = 2.0
    y = base + 0.5 * x1 + 0.3 * x2 + 0.1 * (x3 / 50.0) + 0.15 * x1 * x2
    
    # Add small noise
    np.random.seed(42)
    y += np.random.normal(0, 0.02, size=y.shape)
    
    return y

output_dir = script_dir / "output" / "sensitivity_demo"
output_dir.mkdir(parents=True, exist_ok=True)

# -----------------------------------------------------------------------------
# 2. Run Sobol Analysis
# -----------------------------------------------------------------------------
print("\n" + "-" * 60)
print("  [1/3] SOBOL SENSITIVITY ANALYSIS")
print("-" * 60)

sobol_results = run_sobol_analysis(
    problem=test_problem,
    evaluate_fn=synthetic_evaluator,
    n_samples=64,  # Small for demo
    calc_second_order=True,
    seed=42,
    output_dir=str(output_dir),
    verbose=True,
)

print("\n>>> Sobol Results Summary:")
print(f"  - First-order indices (S1): {dict(zip(test_problem.names, sobol_results['S1']))}")
print(f"  - Total-order indices (ST): {dict(zip(test_problem.names, sobol_results['ST']))}")

# -----------------------------------------------------------------------------
# 3. Run Morris Screening
# -----------------------------------------------------------------------------
print("\n" + "-" * 60)
print("  [2/3] MORRIS SCREENING ANALYSIS")
print("-" * 60)

morris_results = run_morris_analysis(
    problem=test_problem,
    evaluate_fn=synthetic_evaluator,
    n_trajectories=20,  # Small for demo
    num_levels=4,
    seed=42,
    output_dir=str(output_dir),
    verbose=True,
)

print("\n>>> Morris Results Summary:")
print(f"  - mu_star (absolute effect): {dict(zip(test_problem.names, morris_results['mu_star']))}")
print(f"  - sigma (interaction/nonlinear): {dict(zip(test_problem.names, morris_results['sigma']))}")

# -----------------------------------------------------------------------------
# 4. Generate Visualization
# -----------------------------------------------------------------------------
print("\n" + "-" * 60)
print("  [3/3] GENERATING VISUALIZATIONS")
print("-" * 60)

try:
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    
    # Sobol bar chart
    ax1 = axes[0]
    x = np.arange(len(test_problem.names))
    width = 0.35
    s1 = sobol_results['S1']
    st = sobol_results['ST']
    ax1.bar(x - width/2, s1, width, label='S1 (First-order)', color='steelblue')
    ax1.bar(x + width/2, st, width, label='ST (Total-order)', color='coral')
    ax1.set_xticks(x)
    ax1.set_xticklabels(test_problem.names, rotation=15, ha='right')
    ax1.set_ylabel('Sensitivity Index')
    ax1.set_title('Sobol Sensitivity Indices')
    ax1.legend()
    ax1.set_ylim(0, 1)
    ax1.axhline(y=0.1, color='gray', linestyle='--', alpha=0.5, label='Threshold 0.1')
    
    # Morris scatter plot
    ax2 = axes[1]
    mu_star = morris_results['mu_star']
    sigma = morris_results['sigma']
    ax2.scatter(mu_star, sigma, s=100, alpha=0.8, c='steelblue')
    for i, name in enumerate(test_problem.names):
        ax2.annotate(name, (mu_star[i], sigma[i]), fontsize=9, ha='left')
    ax2.set_xlabel('mu* (Absolute Mean Effect)')
    ax2.set_ylabel('sigma (Standard Deviation)')
    ax2.set_title('Morris Screening: mu* vs sigma')
    ax2.axline((0, 0), slope=1, color='gray', linestyle='--', alpha=0.5, label='sigma = mu*')
    
    plt.tight_layout()
    viz_path = output_dir / "sensitivity_analysis_combined.png"
    plt.savefig(viz_path, dpi=150, bbox_inches='tight')
    plt.close()
    
    print(f"  [OK] Saved: {viz_path}")
    
except Exception as e:
    print(f"  [WARNING] Visualization skipped: {e}")

# -----------------------------------------------------------------------------
# 5. Summary Report
# -----------------------------------------------------------------------------
print("\n" + "=" * 60)
print("  ANALYSIS COMPLETE - SUMMARY")
print("=" * 60)

print("""
SOBOL INDICES INTERPRETATION:
  - S1 (First-order): Direct contribution of each parameter to variance.
  - ST (Total-order): Total contribution including interactions.
  
  EXPECTED RESULT (based on synthetic model):
  - height_scale: S1 ~ 0.4-0.6, ST ~ 0.5-0.7 (MOST influential, has interaction)
  - min_distance_sec: S1 ~ 0.2-0.4, ST ~ 0.3-0.5 (moderate influence, interaction)
  - log_gamma: S1 ~ 0.05-0.15, ST ~ 0.05-0.15 (weak, no interaction)

MORRIS SCREENING INTERPRETATION:
  - mu* > sigma: Linear effect (non-interactive)
  - mu* ~ sigma: Nonlinear or interactive effect
  - High mu*: Important parameter
  - Low mu*: Negligible parameter

OUTPUT FILES:
""")

for f in sorted(output_dir.glob("*")):
    print(f"  {f.name}")

print(f"\n  All outputs saved to: {output_dir}")
print("=" * 60)
