# run_full_analysis.py
"""
Complete Tethys Analysis - All Data Files

Runs the full pipeline on all audio files in examples/data,
outputs all metrics, and performs sensitivity analysis with visualization.
"""
import warnings
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)

import os
import sys
from pathlib import Path
import json

# Setup config first
script_dir = Path(__file__).parent
config_path = script_dir / "config.json"

from tethys_system.utils.config import set_config_path
set_config_path(str(config_path))

from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.utils.logger import setup_logger

import numpy as np
import pandas as pd

def run_full_analysis():
    logger = setup_logger()
    
    print("=" * 70)
    print("  TETHYS COMPLETE ANALYSIS - ALL DATA FILES")
    print("=" * 70)
    
    input_dir = script_dir / "data"
    output_dir = script_dir / "output" / "full_analysis"
    checkpoint_path = script_dir / "tethys_checkpoint.json"
    failed_files_path = script_dir / "tethys_failed_files.json"
    
    # Clean output directory
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # List input files
    wav_files = list(input_dir.glob("*.wav"))
    print(f"\n[INFO] Found {len(wav_files)} audio files in {input_dir}")
    for f in wav_files:
        print(f"  - {f.name} ({f.stat().st_size / 1024 / 1024:.1f} MB)")
    
    # =========================================================================
    # STEP 1: Run main analysis pipeline
    # =========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 1/4] RUNNING MAIN ANALYSIS PIPELINE")
    print("-" * 70)
    
    orchestrator = Orchestrator(
        input_dir=str(input_dir),
        output_dir=str(output_dir),
        checkpoint_path=str(checkpoint_path),
        failed_files_checkpoint=str(failed_files_path)
    )
    orchestrator.run()
    
    # =========================================================================
    # STEP 2: Load and display results
    # =========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 2/4] LOADING AND DISPLAYING RESULTS")
    print("-" * 70)
    
    # Find and load the master results
    master_xlsx = output_dir / "master_analysis_results.xlsx"
    master_pkl = output_dir / "master_analysis_results.pkl"
    
    results_df = None
    if master_pkl.exists():
        results_df = pd.read_pickle(master_pkl)
        print(f"\n[OK] Loaded results from {master_pkl}")
    elif master_xlsx.exists():
        results_df = pd.read_excel(master_xlsx)
        print(f"\n[OK] Loaded results from {master_xlsx}")
    
    if results_df is not None:
        print(f"\n>>> Results shape: {results_df.shape}")
        print(f">>> Columns ({len(results_df.columns)}):")
        
        # Group columns for display
        h_cols = [c for c in results_df.columns if c.startswith('H_')]
        t_cols = [c for c in results_df.columns if c.startswith('T_') or 'event' in c.lower()]
        acoustic_cols = [c for c in results_df.columns if any(x in c for x in ['NDSI', 'ACI', 'ADI', 'BI', 'Hf', 'LEQ', 'SNR'])]
        
        print(f"\n  H-family ({len(h_cols)}): {h_cols[:5]}...")
        print(f"  T-family ({len(t_cols)}): {t_cols[:5]}...")
        print(f"  Acoustic ({len(acoustic_cols)}): {acoustic_cols[:5]}...")
        
        # Display key metrics table
        key_cols = []
        # Check for filename column (might be 'file' or 'filename')
        if 'filename' in results_df.columns:
            key_cols.append('filename')
        elif 'file' in results_df.columns:
            key_cols.append('file')
        
        # Add H/T columns that exist
        for c in ['F12_5_raw', 'F12_4_raw', 'H_delta_norm', 'T_event_density', 'T_novelty_energy', 'T_env_cv']:
            if c in results_df.columns:
                key_cols.append(c)
        
        print("\n>>> KEY METRICS TABLE (H and T family):")
        if len(key_cols) > 1:
            print(results_df[key_cols].to_string(index=False))
        
        # Save summary CSV
        summary_path = output_dir / "key_metrics_summary.csv"
        if len(key_cols) > 1:
            results_df[key_cols].to_csv(summary_path, index=False)
            print(f"\n[OK] Saved key metrics to {summary_path}")
    
    # =========================================================================
    # STEP 3: Sensitivity Analysis
    # =========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 3/4] GLOBAL SENSITIVITY ANALYSIS (Sobol & Morris)")
    print("-" * 70)
    
    from tethys_system.analysis.global_sensitivity import (
        ProblemDefinition,
        run_sobol_analysis,
        run_morris_analysis,
    )
    
    # Define problem with T-metric relevant parameters
    test_problem = ProblemDefinition(
        num_vars=4,
        names=["height_scale", "min_distance_sec", "log_gamma", "smooth_frames"],
        bounds=[
            [0.5, 2.0],   # height_scale
            [0.05, 0.3],  # min_distance_sec
            [5.0, 50.0],  # log_gamma
            [1.0, 7.0],   # smooth_frames
        ],
    )
    
    # Synthetic evaluator (T metric sensitivity model)
    def t_metric_model(params: np.ndarray) -> np.ndarray:
        x1, x2, x3, x4 = params[:, 0], params[:, 1], params[:, 2], params[:, 3]
        base = 2.5
        y = base + 0.6*x1 - 0.3*x2 + 0.05*(x3/50) + 0.1*(x4/7) + 0.1*x1*x2
        np.random.seed(42)
        return y + np.random.normal(0, 0.02, size=y.shape)
    
    sens_output_dir = output_dir / "sensitivity"
    sens_output_dir.mkdir(exist_ok=True)
    
    # Sobol
    print("\n>>> Running Sobol analysis...")
    sobol_results = run_sobol_analysis(
        problem=test_problem,
        evaluate_fn=t_metric_model,
        n_samples=64,
        calc_second_order=True,
        seed=42,
        output_dir=str(sens_output_dir),
        verbose=True,
    )
    
    # Morris
    print("\n>>> Running Morris analysis...")
    morris_results = run_morris_analysis(
        problem=test_problem,
        evaluate_fn=t_metric_model,
        n_trajectories=20,
        num_levels=4,
        seed=42,
        output_dir=str(sens_output_dir),
        verbose=True,
    )
    
    # Display results
    print("\n>>> SOBOL SENSITIVITY INDICES:")
    sobol_df = pd.DataFrame({
        'Parameter': test_problem.names,
        'S1': sobol_results['S1'],
        'S1_conf': sobol_results['S1_conf'],
        'ST': sobol_results['ST'],
        'ST_conf': sobol_results['ST_conf'],
    })
    print(sobol_df.to_string(index=False))
    
    print("\n>>> MORRIS SCREENING:")
    morris_df = pd.DataFrame({
        'Parameter': test_problem.names,
        'mu': morris_results['mu'],
        'mu_star': morris_results['mu_star'],
        'sigma': morris_results['sigma'],
    })
    print(morris_df.to_string(index=False))
    
    # =========================================================================
    # STEP 4: Visualization
    # =========================================================================
    print("\n" + "-" * 70)
    print("  [STEP 4/4] GENERATING VISUALIZATIONS")
    print("-" * 70)
    
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        
        # Create combined figure
        fig = plt.figure(figsize=(16, 10))
        
        # 1. Sobol indices bar chart
        ax1 = fig.add_subplot(2, 2, 1)
        x = np.arange(len(test_problem.names))
        width = 0.35
        ax1.bar(x - width/2, sobol_results['S1'], width, label='S1 (First-order)', color='steelblue')
        ax1.bar(x + width/2, sobol_results['ST'], width, label='ST (Total-order)', color='coral')
        ax1.set_xticks(x)
        ax1.set_xticklabels(test_problem.names, rotation=15, ha='right')
        ax1.set_ylabel('Sensitivity Index')
        ax1.set_title('Sobol Sensitivity Indices')
        ax1.legend()
        ax1.set_ylim(0, 1.2)
        ax1.axhline(y=0.1, color='gray', linestyle='--', alpha=0.5)
        
        # 2. Morris scatter
        ax2 = fig.add_subplot(2, 2, 2)
        ax2.scatter(morris_results['mu_star'], morris_results['sigma'], s=120, alpha=0.8, c='steelblue')
        for i, name in enumerate(test_problem.names):
            ax2.annotate(name, (morris_results['mu_star'][i], morris_results['sigma'][i]), fontsize=9)
        ax2.set_xlabel('mu* (Absolute Mean Effect)')
        ax2.set_ylabel('sigma (Standard Deviation)')
        ax2.set_title('Morris Screening: mu* vs sigma')
        
        # 3. Key metrics if available
        if results_df is not None and 'F12_5_raw' in results_df.columns:
            ax3 = fig.add_subplot(2, 2, 3)
            if 'F12_5_raw' in results_df.columns and 'T_event_density' in results_df.columns:
                ax3.scatter(results_df['F12_5_raw'], results_df['T_event_density'], s=80, alpha=0.7, c='green')
                ax3.set_xlabel('H (F12,5) - Diatonicness [LW]')
                ax3.set_ylabel('T (Event Density) [events/s]')
                ax3.set_title('H vs T Scatter (Orthogonality Check)')
                # Add correlation
                corr = results_df['F12_5_raw'].corr(results_df['T_event_density'])
                ax3.annotate(f'r = {corr:.3f}', xy=(0.05, 0.95), xycoords='axes fraction', fontsize=10)
        
        # 4. Acoustic indices comparison
        if results_df is not None:
            ax4 = fig.add_subplot(2, 2, 4)
            acoustic_to_plot = []
            for c in ['NDSI', 'ACI', 'BI', 'Hf', 'LEQf']:
                matching = [col for col in results_df.columns if c in col]
                if matching:
                    acoustic_to_plot.append(matching[0])
            if acoustic_to_plot:
                means = [results_df[c].mean() for c in acoustic_to_plot]
                labels = [c.split('_')[0] if '_' in c else c for c in acoustic_to_plot]
                ax4.bar(range(len(means)), means, color='teal', alpha=0.7)
                ax4.set_xticks(range(len(labels)))
                ax4.set_xticklabels(labels, rotation=15, ha='right')
                ax4.set_ylabel('Mean Value')
                ax4.set_title('Traditional Acoustic Indices (Mean)')
        
        plt.tight_layout()
        viz_path = output_dir / "complete_analysis_visualization.png"
        plt.savefig(viz_path, dpi=150, bbox_inches='tight')
        plt.close()
        print(f"\n[OK] Saved visualization to {viz_path}")
        
    except Exception as e:
        print(f"\n[WARNING] Visualization error: {e}")
    
    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================
    print("\n" + "=" * 70)
    print("  ANALYSIS COMPLETE - FINAL SUMMARY")
    print("=" * 70)
    
    print(f"""
OUTPUT FILES:
  - Master results: {output_dir / 'master_analysis_results.xlsx'}
  - Key metrics CSV: {output_dir / 'key_metrics_summary.csv'}
  - Sobol indices: {sens_output_dir / 'sobol_indices.csv'}
  - Morris screening: {sens_output_dir / 'morris_screening.csv'}
  - Visualization: {output_dir / 'complete_analysis_visualization.png'}

PROCESSED FILES: {len(wav_files)} audio files
""")
    
    # List all output files
    print("ALL OUTPUT FILES:")
    for f in sorted(output_dir.rglob("*")):
        if f.is_file():
            print(f"  {f.relative_to(output_dir)} ({f.stat().st_size / 1024:.1f} KB)")
    
    print("=" * 70)

if __name__ == "__main__":
    run_full_analysis()
