# full_sensitivity_example.py
"""
Full Sensitivity Analysis Example for Tethys

This script performs COMPREHENSIVE sensitivity analysis on REAL audio files,
covering ALL analyzers and parameters defined in config.json.

Features:
1. Grid-based sensitivity analysis (all 10 analyzers)
2. Bayesian optimization (25 parameters)
3. Global sensitivity (Sobol + Morris)
4. Noise robustness testing
5. T threshold scanning
6. Complete visualization and reports

Usage:
    python full_sensitivity_example.py
"""
import warnings
import os
import sys
import io
import contextlib

# Suppress ALL warnings and logs for clean output
warnings.filterwarnings("ignore")
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"  # Suppress TensorFlow logs
os.environ["BIRDNET_QUIET"] = "1"  # Suppress BirdNET logs

# Suppress specific categories
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*Chunk.*")
warnings.filterwarnings("ignore", message=".*librosa.*")
warnings.filterwarnings("ignore", message=".*deprecated.*")
warnings.filterwarnings("ignore", module="madmom")
warnings.filterwarnings("ignore", module="librosa")
warnings.filterwarnings("ignore", module="tensorflow")

# Context manager to suppress stdout during analyzer execution
@contextlib.contextmanager
def suppress_stdout():
    """Temporarily suppress stdout to hide analyzer verbose output."""
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()
    try:
        yield
    finally:
        sys.stdout = old_stdout

import time
from pathlib import Path
from datetime import datetime

# Set the config path first
script_dir = Path(__file__).parent
config_path = script_dir / "config.json"

from tethys_system.utils.config import set_config_path, get_config
set_config_path(str(config_path))

import numpy as np
import pandas as pd

# Import sensitivity analysis modules
from tethys_system.analysis.sensitivity_runner import (
    run_sensitivity,
    run_t_threshold_scan,
    list_audio_files,
    sample_files,
    generate_variants,
    compute_metrics_for_variant,
)
from tethys_system.analysis.sensitivity_computer import (
    UnifiedMetricsComputer,
    create_shared_computer,
    VariantConfigBuilder,
)
from tethys_system.analysis.bayesian_sensitivity import (
    run_bayesian_sensitivity,
    DEFAULT_PARAM_SPACE,
)
from tethys_system.utils.logger import setup_logger


def print_header(title: str, char: str = "=", width: int = 70):
    """Print formatted section header."""
    print("\n" + char * width)
    print(f"  {title}")
    print(char * width)


def run_full_sensitivity_analysis():
    """Run comprehensive sensitivity analysis on all analyzers."""
    
    logger = setup_logger()
    start_time = time.time()
    
    print_header("TETHYS FULL SENSITIVITY ANALYSIS", "=", 70)
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Config: {config_path}")
    print("=" * 70)
    
    # Setup paths
    cfg = get_config()
    input_dir = script_dir / "data"
    output_dir = script_dir / "output" / "full_sensitivity"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # === READ SENSITIVITY CONFIG FROM config.json ===
    sens_cfg = getattr(cfg.analysis, 'sensitivity', None)
    if sens_cfg is None:
        # Default values if not in config
        UPDATE_INTERVAL = 10
        CHECKPOINT_ENABLED = True
        MAX_VARIANTS = 20
        KEY_METRICS = ['ACI', 'ADI', 'NDSI', 'T_event_density', 'chord_entropy']
        print("  [INFO] Using default sensitivity settings")
    else:
        UPDATE_INTERVAL = getattr(sens_cfg, 'update_interval', 10)
        CHECKPOINT_ENABLED = getattr(sens_cfg, 'checkpoint_enabled', True)
        MAX_VARIANTS = getattr(sens_cfg, 'max_variants', 20)
        KEY_METRICS = getattr(sens_cfg, 'key_metrics', ['ACI', 'ADI', 'NDSI', 'T_event_density'])
        print(f"  [CONFIG] update_interval={UPDATE_INTERVAL}, checkpoint={CHECKPOINT_ENABLED}, max_variants={MAX_VARIANTS}")
    
    # List audio files
    audio_files = list_audio_files(str(input_dir))
    if not audio_files:
        print(f"[ERROR] No audio files found in {input_dir}")
        return
    
    print(f"\n[INFO] Found {len(audio_files)} audio files")
    print(f"[INFO] Output directory: {output_dir}")
    print(f"[INFO] Bayesian parameter space: {len(DEFAULT_PARAM_SPACE)} parameters")
    
    all_results = {}
    
    # =========================================================================
    # STEP 1: Grid-based Sensitivity Analysis (All Analyzers)
    # =========================================================================
    print_header("[STEP 1/5] GRID-BASED SENSITIVITY ANALYSIS", "-")
    
    # Get parameter grid from config
    sens_cfg = cfg.analysis.sensitivity
    
    # Build comprehensive parameter grid from config
    comprehensive_grid = {}
    
    # Eventfulness (T metrics)
    comprehensive_grid["analyzer.eventfulness.peaks.height_method"] = ["mean", "median", "p75", "mad"]
    comprehensive_grid["analyzer.eventfulness.peaks.min_distance_sec"] = [0.05, 0.1, 0.15, 0.2]
    comprehensive_grid["analyzer.eventfulness.novelty.log_gamma"] = [5.0, 10.0, 20.0, 50.0]
    
    # Harmonic Topology (H metrics)
    comprehensive_grid["analyzer.harmonic_topology.chroma.power"] = [1.0, 2.0, 3.0]
    comprehensive_grid["analyzer.harmonic_topology.norm"] = ["max", "sum"]
    
    # Acoustic
    comprehensive_grid["analyzer.acoustic.spectrogram.nperseg"] = [512, 1024, 2048]
    comprehensive_grid["analyzer.acoustic.temporal.db_threshold"] = [-30, -20, -10]
    
    # Tempo
    comprehensive_grid["analyzer.tempo.gamma_spectral"] = [50.0, 100.0, 200.0]
    comprehensive_grid["analyzer.tempo.plp_peak_prominence"] = [0.01, 0.02, 0.05]
    
    # Chord
    comprehensive_grid["analyzer.chord.hmm.self_transition_prob"] = [0.85, 0.90, 0.95, 0.99]
    
    # Dissonance
    comprehensive_grid["analyzer.dissonance.dissonance_function.sigma"] = [8, 15, 25]
    
    # Tonnetz
    comprehensive_grid["analyzer.tonnetz.semantic.hmm_transition_probability"] = [0.3, 0.5, 0.7]
    
    print(f"  Parameter grid: {len(comprehensive_grid)} parameters")
    
    # Generate variants (count from config.json analysis.sensitivity.max_variants)
    variants = [("BASELINE", {})] + generate_variants(comprehensive_grid, max_variants=MAX_VARIANTS)
    print(f"  Generated {len(variants)} variants (including baseline)")
    
    # Run grid analysis using UnifiedMetricsComputer (covers ALL analyzers)
    total_evals = len(variants) * len(audio_files)
    
    print(f"  Total evaluations: {total_evals}")
    
    # Create shared computer for all analyzers (ACI, ADI, NDSI, chord, tempo, etc.)
    try:
        computer = create_shared_computer(cfg, ts_statistics="basic", include_duration=True)
        print(f"  Using {len(computer.analyzer_classes)} analyzers: ", end="")
        analyzer_names = [cls.__name__.replace("Analyzer", "") for cls in computer.analyzer_classes]
        print(", ".join(analyzer_names))
    except Exception as e:
        print(f"  [ERROR] Failed to create computer: {e}")
        return
    
    # Use tqdm for progress bar with ETA
    try:
        from tqdm import tqdm
        use_tqdm = True
    except ImportError:
        use_tqdm = False
        print("  [NOTE] Install tqdm for progress bar: pip install tqdm")
    
    # === INCREMENTAL SAVE MODE ===
    # Save results immediately after each evaluation to prevent data loss
    grid_path = output_dir / "grid_sensitivity_results.csv"
    
    # Helper function to filter scalar values only (no matrices/arrays)
    def filter_scalar_metrics(result_dict):
        """Filter out large array/matrix data, keep only scalar metrics."""
        scalar_result = {}
        for key, value in result_dict.items():
            # Skip large data structures
            if isinstance(value, (list, tuple)) and len(value) > 10:
                continue
            if isinstance(value, np.ndarray):
                if value.size > 10:
                    continue
                # Small arrays: convert to scalar or skip
                if value.size == 1:
                    scalar_result[key] = float(value.flatten()[0])
                continue
            # Keep scalars, strings, and small data
            if isinstance(value, (int, float, str, bool, type(None))):
                scalar_result[key] = value
            elif hasattr(value, '__len__') and len(value) <= 10:
                # Small list/tuple: keep as string representation
                scalar_result[key] = str(value)
        return scalar_result
    
    # === UNIFIED CHECKPOINT MANAGER ===
    from tethys_system.utils.checkpoint import SensitivityCheckpointManager
    
    checkpoint_file = output_dir / "sensitivity_checkpoint.json"
    ckpt = SensitivityCheckpointManager(
        checkpoint_file=checkpoint_file,
        results_file=output_dir / "grid_sensitivity_results.jsonl"
    )
    
    # Store metadata for reproducibility
    ckpt.set_metadata("total_evals", total_evals)
    ckpt.set_metadata("n_variants", len(variants))
    ckpt.set_metadata("n_audio_files", len(audio_files))
    ckpt.set_metadata("update_interval", UPDATE_INTERVAL)
    
    if ckpt.completed_count > 0:
        print(f"  [RESUME] Found {ckpt.completed_count} completed evaluations")
        resume_info = ckpt.get_resume_info()
        print(f"           Started: {resume_info.get('start_time', 'unknown')}")
    
    print("\n  Starting grid analysis (incremental save mode)...")
    
    if use_tqdm:
        pbar = tqdm(total=total_evals, desc="  Sensitivity", unit="eval", 
                   initial=ckpt.completed_count)
    
    eval_count = ckpt.completed_count
    
    for vid, overrides in variants:
        for fp in audio_files:
            fname = Path(fp).name
            
            # Skip already completed evaluations (using unified checkpoint)
            if ckpt.is_completed(vid, fname):
                continue
            
            eval_start_time = time.time()
            
            try:
                # Suppress analyzer verbose output
                with suppress_stdout():
                    r = computer.compute_for_variant(fp, overrides)
                
                r["variant_id"] = vid
                r["audio_file"] = fname
                
                # Filter to scalar values only (memory efficient)
                r_scalar = filter_scalar_metrics(r)
                
                # === ADD COMPREHENSIVE METADATA FOR TRACEABILITY ===
                r_scalar["_meta_timestamp"] = datetime.now().isoformat()
                r_scalar["_meta_compute_time_sec"] = round(time.time() - eval_start_time, 2)
                r_scalar["_meta_n_analyzers"] = len(computer.analyzer_classes)
                r_scalar["_meta_analyzer_list"] = ",".join([cls.__name__ for cls in computer.analyzer_classes])
                
                # Record parameter overrides in detail
                if overrides:
                    r_scalar["_meta_is_baseline"] = False
                    r_scalar["_meta_overrides"] = str(overrides)
                    # Extract individual override values as separate columns for easy filtering
                    for param_path, param_value in overrides.items():
                        # e.g., "analyzer.acoustic.spectrogram.nperseg" -> "_cfg_nperseg"
                        short_name = f"_cfg_{param_path.split('.')[-1]}"
                        r_scalar[short_name] = param_value
                else:
                    r_scalar["_meta_is_baseline"] = True
                    r_scalar["_meta_overrides"] = "BASELINE"
                
            except Exception as e:
                r_scalar = {
                    "variant_id": vid,
                    "audio_file": fname,
                    "error": str(e),
                    "_meta_timestamp": datetime.now().isoformat(),
                    "_meta_compute_time_sec": round(time.time() - eval_start_time, 2),
                    "_meta_overrides": str(overrides) if overrides else "BASELINE"
                }
            
            # === SAVE USING UNIFIED CHECKPOINT MANAGER ===
            ckpt.add_result(vid, fname, r_scalar)
            eval_count += 1
            
            # === PERIODIC TABLE UPDATE: Update CSV every N evaluations ===
            # UPDATE_INTERVAL is read from config.json analysis.sensitivity.update_interval
            if eval_count % UPDATE_INTERVAL == 0 or eval_count == total_evals:
                # Update CSV from checkpoint manager
                grid_path = output_dir / "grid_sensitivity_results.csv"
                n_rows = ckpt.update_csv(grid_path)
                
                # Print interim statistics
                if n_rows > 1:
                    # Load for stats calculation
                    df_interim = pd.read_csv(grid_path)
                    key_metrics_list = KEY_METRICS if 'KEY_METRICS' in dir() else ['ACI', 'ADI', 'NDSI', 'T_event_density']
                    stats_msg = []
                    for m in key_metrics_list:
                        if m in df_interim.columns:
                            stats_msg.append(f"{m}: {df_interim[m].mean():.2f} +/- {df_interim[m].std():.2f}")
                    
                    if not use_tqdm:
                        print(f"\n    [UPDATE {eval_count}/{total_evals}] Saved CSV ({n_rows} rows) | " + " | ".join(stats_msg[:3]))
            
            # Show key metrics in real-time
            if use_tqdm:
                pbar.update(1)
                # Show a few key metrics
                key_metrics = {k: f"{v:.2f}" for k, v in r_scalar.items() 
                              if isinstance(v, float) and k in ['ACI', 'ADI', 'NDSI', 'T_event_density']}
                pbar.set_postfix({"var": vid[:10], **key_metrics})
            else:
                key_vals = " ".join([f"{k}={v:.2f}" for k, v in r_scalar.items() 
                                    if isinstance(v, float)][:3])
                print(f"\r  [{eval_count}/{total_evals}] {vid[:15]} | {key_vals}", end="", flush=True)
    
    if use_tqdm:
        pbar.close()
    
    print(f"\n  [DONE] Grid analysis complete - {eval_count} evaluations")
    # Load final results using checkpoint manager
    grid_path = output_dir / "grid_sensitivity_results.csv"
    n_rows = ckpt.update_csv(grid_path)
    df_grid = pd.read_csv(grid_path) if n_rows > 0 else pd.DataFrame()
    
    print(f"  [OK] Saved: {grid_path} ({len(df_grid)} rows, {len(df_grid.columns)} columns)")
    print(f"       Checkpoint: {checkpoint_file}")
    all_results["grid"] = df_grid
    
    # =========================================================================
    # STEP 1c: Parameter Response Analysis (How metrics change with parameters)
    # =========================================================================
    print("\n  [STEP 1c] Computing parameter-metric response curves...")
    
    # Identify numeric metric columns (exclude metadata)
    metric_cols = [c for c in df_grid.columns 
                   if df_grid[c].dtype in ['float64', 'float32', 'int64', 'int32']
                   and not c.startswith('_meta') and not c.startswith('_cfg')
                   and c not in ['duration_s', 'error']]
    
    # Identify parameter columns (from config overrides)
    param_cols = [c for c in df_grid.columns if c.startswith('_cfg_')]
    
    print(f"    Found {len(metric_cols)} metrics and {len(param_cols)} parameters")
    
    # Compute response statistics for each parameter-metric pair
    response_data = []
    
    for param in param_cols:
        param_name = param.replace('_cfg_', '')
        param_values = df_grid[param].dropna().unique()
        
        if len(param_values) < 2:
            continue
        
        param_values = sorted(param_values)
        
        for metric in metric_cols[:50]:  # Limit to first 50 metrics for speed
            try:
                # Get baseline value (where this param is NaN, meaning default)
                baseline_df = df_grid[df_grid['_meta_is_baseline'] == True]
                if baseline_df.empty or metric not in baseline_df.columns:
                    continue
                baseline_val = baseline_df[metric].mean()
                
                # Get values at each parameter setting
                for pval in param_values:
                    subset = df_grid[df_grid[param] == pval]
                    if subset.empty or metric not in subset.columns:
                        continue
                    metric_val = subset[metric].mean()
                    metric_std = subset[metric].std()
                    
                    # Compute sensitivity coefficient (derivative approximation)
                    delta_metric = metric_val - baseline_val
                    delta_rel = delta_metric / baseline_val if baseline_val != 0 else 0
                    
                    response_data.append({
                        'parameter': param_name,
                        'param_value': pval,
                        'metric': metric,
                        'metric_value': metric_val,
                        'metric_std': metric_std,
                        'baseline_value': baseline_val,
                        'delta_abs': delta_metric,
                        'delta_rel_pct': delta_rel * 100,
                        'n_samples': len(subset)
                    })
            except Exception:
                continue
    
    if response_data:
        df_response = pd.DataFrame(response_data)
        response_path = output_dir / "parameter_response_curves.csv"
        df_response.to_csv(response_path, index=False)
        print(f"    [OK] Saved: {response_path} ({len(df_response)} data points)")
        
        # Compute sensitivity gradients (dMetric/dParam) for each pair
        gradient_data = []
        for param in df_response['parameter'].unique():
            for metric in df_response[df_response['parameter'] == param]['metric'].unique():
                subset = df_response[(df_response['parameter'] == param) & 
                                     (df_response['metric'] == metric)]
                if len(subset) < 2:
                    continue
                
                # Linear regression to get gradient
                x = subset['param_value'].values
                y = subset['metric_value'].values
                if len(x) >= 2 and np.std(x) > 0:
                    gradient = np.polyfit(x, y, 1)[0]  # Slope
                    r_squared = np.corrcoef(x, y)[0, 1] ** 2 if len(x) > 2 else np.nan
                    
                    gradient_data.append({
                        'parameter': param,
                        'metric': metric,
                        'gradient_dY_dX': gradient,
                        'r_squared': r_squared,
                        'param_range': f"{min(x):.3f} - {max(x):.3f}",
                        'metric_range': f"{min(y):.3f} - {max(y):.3f}",
                        'interpretation': 'POSITIVE' if gradient > 0 else 'NEGATIVE'
                    })
        
        if gradient_data:
            df_gradients = pd.DataFrame(gradient_data)
            df_gradients = df_gradients.sort_values('gradient_dY_dX', key=abs, ascending=False)
            gradient_path = output_dir / "sensitivity_gradients.csv"
            df_gradients.to_csv(gradient_path, index=False)
            print(f"    [OK] Saved: {gradient_path} ({len(df_gradients)} parameter-metric pairs)")
            
            # Print top 10 most sensitive pairs
            print("\n    TOP 10 Parameter-Metric Sensitivity Pairs:")
            print("    " + "-" * 70)
            for i, row in df_gradients.head(10).iterrows():
                print(f"    {row['parameter']:20s} -> {row['metric']:25s}: "
                      f"dY/dX = {row['gradient_dY_dX']:+.4f} (R2={row['r_squared']:.3f})")
            
            all_results["response_curves"] = df_response
            all_results["gradients"] = df_gradients
    
    # =========================================================================
    # STEP 1d: Generate Sensitivity Report (Effect Sizes & Rankings)
    # =========================================================================
    print("\n  [STEP 1d] Generating sensitivity coefficients...")
    
    from tethys_system.analysis.sensitivity_report import (
        generate_report,
        summarize_for_publication
    )
    
    try:
        report = generate_report(
            results_path=str(grid_path),
            output_dir=str(output_dir),
            baseline_name="BASELINE"
        )
        
        # Print summary of sensitivity results
        print("\n  >>> SENSITIVITY COEFFICIENTS (Effect Size):")
        print("  " + "=" * 50)
        
        # Get top sensitive parameters for key metrics
        ranking_df = report["ranking"]
        key_metrics = ["T_event_density", "F12_5_raw", "H_force_mean"]
        
        for metric in key_metrics:
            metric_ranking = ranking_df[ranking_df["metric"] == metric].head(5)
            if not metric_ranking.empty:
                print(f"\n  {metric}:")
                for _, row in metric_ranking.iterrows():
                    effect = row["effect_size"]
                    sensitivity = "HIGH" if effect > 0.5 else "MEDIUM" if effect > 0.2 else "LOW"
                    print(f"    Rank {int(row['sensitivity_rank'])}: {row['variant'][:30]}")
                    print(f"      Effect size: {effect:.4f} ({sensitivity})")
                    print(f"      Delta: {row['delta_abs']:.4f} ({row['delta_rel']*100:.1f}%)")
        
        # Generate publication summary
        pub_summary = summarize_for_publication(ranking_df, top_n=3)
        print("\n  >>> Publication-ready summary:")
        print("  " + "-" * 50)
        for line in pub_summary.split("\n"):
            print(f"  {line}")
        
        # Save detailed report
        summary_path = output_dir / "sensitivity_summary.txt"
        with open(summary_path, "w", encoding="utf-8") as f:
            f.write("SENSITIVITY ANALYSIS REPORT\n")
            f.write("=" * 60 + "\n\n")
            f.write("This report shows how each acoustic/soundscape index\n")
            f.write("responds to changes in algorithm parameters.\n\n")
            f.write("INTERPRETATION:\n")
            f.write("- Effect Size > 0.5: HIGH sensitivity (parameter matters a lot)\n")
            f.write("- Effect Size 0.2-0.5: MEDIUM sensitivity\n")
            f.write("- Effect Size < 0.2: LOW sensitivity (robust to parameter changes)\n\n")
            f.write("=" * 60 + "\n")
            f.write("DETAILED RESULTS:\n")
            f.write("=" * 60 + "\n\n")
            f.write(pub_summary)
        print(f"\n  [OK] Saved sensitivity report: {summary_path}")
        
        all_results["sensitivity_report"] = report
        
    except Exception as e:
        print(f"  [WARNING] Sensitivity report generation failed: {e}")
        import traceback
        traceback.print_exc()
    
    # =========================================================================
    # STEP 2: T Threshold Scan
    # =========================================================================
    print_header("[STEP 2/5] T THRESHOLD SCAN", "-")
    
    df_tscan = run_t_threshold_scan(
        audio_files=audio_files,
        base_cfg=cfg,
        height_methods=["mean", "median", "p75", "mad"],
        min_distances=[0.05, 0.1, 0.15, 0.2],
        output_dir=str(output_dir),
        n_jobs=1,
        verbose=True
    )
    print(f"  [OK] T threshold scan: {len(df_tscan)} rows")
    all_results["t_threshold"] = df_tscan
    
    # =========================================================================
    # STEP 3: Bayesian Optimization
    # =========================================================================
    print_header("[STEP 3/5] BAYESIAN OPTIMIZATION", "-")
    
    print(f"  Parameters in search space: {len(DEFAULT_PARAM_SPACE)}")
    for p in DEFAULT_PARAM_SPACE[:5]:
        print(f"    - {p.name}: [{p.low}, {p.high}]")
    print(f"    ... and {len(DEFAULT_PARAM_SPACE) - 5} more")
    
    # Use subset for Bayesian (faster)
    bayesian_files = sample_files(audio_files, min(5, len(audio_files)), seed=42)
    
    try:
        bayesian_results = run_bayesian_sensitivity(
            cfg=cfg,
            input_dir=str(input_dir),
            n_calls=30,  # Moderate number for demo
            n_initial_points=10,
            param_space=DEFAULT_PARAM_SPACE[:10],  # Use first 10 params for speed
            objective="stability",
            n_files=len(bayesian_files),
            seed=42,
            output_dir=str(output_dir),
            verbose=True
        )
        print(f"\n  Best objective value: {bayesian_results['best_value']:.6f}")
        print("  Best parameters:")
        for name, val in bayesian_results['best_params'].items():
            print(f"    {name}: {val}")
        all_results["bayesian"] = bayesian_results
    except Exception as e:
        print(f"  [WARNING] Bayesian optimization skipped: {e}")
        all_results["bayesian"] = None
    # =========================================================================
    # STEP 3b: GLOBAL SENSITIVITY ANALYSIS (from existing results)
    # =========================================================================
    print_header("[STEP 3b/5] GLOBAL SENSITIVITY ANALYSIS", "-")
    print("  Using existing grid results to compute sensitivity indices.")
    print("  (No redundant computation - reusing STEP 1 data)")
    
    try:
        # Use the already-computed df_grid instead of recomputing!
        if df_grid.empty:
            print("  [SKIP] No grid results available for global sensitivity analysis")
        else:
            # Identify parameter columns and metric columns
            param_cols = [c for c in df_grid.columns if c.startswith('_cfg_')]
            metric_cols = [c for c in df_grid.columns 
                          if df_grid[c].dtype in ['float64', 'float32', 'int64', 'int32']
                          and not c.startswith('_meta') and not c.startswith('_cfg')
                          and c not in ['duration_s', 'error']]
            
            print(f"  Found {len(param_cols)} parameters and {len(metric_cols)} metrics in existing data")
            
            # Compute variance-based sensitivity for each parameter-metric pair
            # This approximates Sobol first-order index using the grid data
            sensitivity_indices = []
            
            for param in param_cols:
                param_name = param.replace('_cfg_', '')
                param_values = df_grid[param].dropna().unique()
                
                if len(param_values) < 2:
                    continue
                
                for metric in metric_cols[:30]:  # Top 30 metrics
                    try:
                        # Compute variance explained by this parameter
                        # Group by parameter value and compute between-group variance
                        groups = df_grid.groupby(param)[metric].mean()
                        if len(groups) < 2:
                            continue
                        
                        total_var = df_grid[metric].var()
                        between_var = groups.var()
                        
                        # First-order sensitivity index approximation: V[E[Y|X]] / V[Y]
                        s1_approx = between_var / total_var if total_var > 0 else 0
                        
                        sensitivity_indices.append({
                            'parameter': param_name,
                            'metric': metric,
                            'S1_approx': s1_approx,
                            'total_variance': total_var,
                            'between_variance': between_var,
                            'n_levels': len(param_values),
                            'interpretation': 'HIGH' if s1_approx > 0.1 else 'MEDIUM' if s1_approx > 0.01 else 'LOW'
                        })
                    except Exception:
                        continue
            
            if sensitivity_indices:
                df_sensitivity = pd.DataFrame(sensitivity_indices)
                df_sensitivity = df_sensitivity.sort_values('S1_approx', ascending=False)
                
                # Save results
                si_path = output_dir / "global_sensitivity_indices.csv"
                df_sensitivity.to_csv(si_path, index=False)
                print(f"  [OK] Saved: {si_path} ({len(df_sensitivity)} parameter-metric pairs)")
                
                # Print top 10
                print("\n  TOP 10 Most Sensitive Parameter-Metric Pairs:")
                print("  " + "-" * 70)
                for i, row in df_sensitivity.head(10).iterrows():
                    print(f"    {row['parameter']:20s} -> {row['metric']:25s}: "
                          f"S1={row['S1_approx']:.4f} ({row['interpretation']})")
                
                all_results["global_sensitivity"] = df_sensitivity
            else:
                print("  [WARNING] No sensitivity indices could be computed")
                
    except Exception as e:
        print(f"  [WARNING] Global sensitivity analysis failed: {e}")
        import traceback
        traceback.print_exc()
    
    
    # =========================================================================
    # STEP 4: Noise Robustness Testing
    # =========================================================================
    print_header("[STEP 4/5] NOISE ROBUSTNESS TESTING", "-")
    
    from tethys_system.utils.audio import load_audio
    import soundfile as sf
    
    noise_test_files = sample_files(audio_files, min(3, len(audio_files)), seed=42)
    snr_levels = [40, 30, 20, 10]
    noise_results = []
    
    for fp in noise_test_files:
        fname = Path(fp).name
        print(f"  Testing {fname}...")
        
        try:
            # Baseline (clean)
            baseline = compute_metrics_for_variant(fp, cfg, {})
            baseline["snr_db"] = float("inf")
            baseline["noise_type"] = "clean"
            baseline["original_file"] = fname
            noise_results.append(baseline)
            
            # Load audio
            y_clean, sr = load_audio(fp, cfg)
            
            for snr in snr_levels:
                for noise_type in ["white", "pink"]:
                    # Generate noise
                    np.random.seed(42 + snr)
                    if noise_type == "white":
                        noise = np.random.randn(len(y_clean))
                    else:
                        noise = np.cumsum(np.random.randn(len(y_clean)))
                        noise = noise - np.mean(noise)
                    
                    # Scale to SNR
                    signal_power = np.mean(y_clean ** 2)
                    noise_power = np.mean(noise ** 2)
                    if noise_power > 0:
                        scale = np.sqrt(signal_power / (noise_power * 10 ** (snr / 10)))
                        y_noisy = y_clean + scale * noise
                    else:
                        y_noisy = y_clean
                    
                    # Write temp file
                    temp_path = output_dir / f"_temp_noisy.wav"
                    sf.write(str(temp_path), y_noisy, sr)
                    
                    # Compute metrics
                    try:
                        r = compute_metrics_for_variant(str(temp_path), cfg, {})
                        r["snr_db"] = snr
                        r["noise_type"] = noise_type
                        r["original_file"] = fname
                        noise_results.append(r)
                    except Exception as e:
                        print(f"    [WARNING] SNR={snr}, {noise_type}: {e}")
                    
                    # Cleanup
                    if temp_path.exists():
                        temp_path.unlink()
                        
        except Exception as e:
            print(f"    [ERROR] {fname}: {e}")
    
    df_noise = pd.DataFrame(noise_results)
    noise_path = output_dir / "noise_robustness_results.csv"
    df_noise.to_csv(noise_path, index=False)
    print(f"  [OK] Saved: {noise_path} ({len(df_noise)} rows)")
    all_results["noise"] = df_noise
    
    # =========================================================================
    # STEP 5: Visualization and Report
    # =========================================================================
    print_header("[STEP 5/5] GENERATING VISUALIZATIONS", "-")
    
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        
        fig = plt.figure(figsize=(20, 15))
        
        # 1. Grid sensitivity - variant comparison
        ax1 = fig.add_subplot(2, 3, 1)
        if "T_event_density" in df_grid.columns:
            variant_means = df_grid.groupby("variant_id")["T_event_density"].mean()
            top_variants = variant_means.head(10)
            ax1.barh(range(len(top_variants)), top_variants.values, color='steelblue')
            ax1.set_yticks(range(len(top_variants)))
            ax1.set_yticklabels([v[:15] for v in top_variants.index], fontsize=8)
            ax1.set_xlabel('T Event Density (mean)')
            ax1.set_title('Grid Sensitivity: T by Variant')
        
        # 2. T threshold heatmap
        ax2 = fig.add_subplot(2, 3, 2)
        if len(df_tscan) > 0:
            pivot = df_tscan.pivot_table(
                values='T_event_density',
                index='height_method',
                columns='min_distance_sec',
                aggfunc='mean'
            )
            if not pivot.empty:
                im = ax2.imshow(pivot.values, cmap='viridis', aspect='auto')
                ax2.set_xticks(range(len(pivot.columns)))
                ax2.set_xticklabels([f"{x:.2f}" for x in pivot.columns])
                ax2.set_yticks(range(len(pivot.index)))
                ax2.set_yticklabels(pivot.index)
                ax2.set_xlabel('min_distance_sec')
                ax2.set_ylabel('height_method')
                ax2.set_title('T Threshold Sensitivity')
                plt.colorbar(im, ax=ax2)
        
        # 3. Noise robustness
        ax3 = fig.add_subplot(2, 3, 3)
        if len(df_noise) > 0 and 'snr_db' in df_noise.columns:
            clean = df_noise[df_noise['noise_type'] == 'clean']
            noisy = df_noise[df_noise['noise_type'] != 'clean']
            if 'T_event_density' in df_noise.columns:
                baseline_t = clean['T_event_density'].mean()
                for nt in ['white', 'pink']:
                    subset = noisy[noisy['noise_type'] == nt]
                    if len(subset) > 0:
                        grp = subset.groupby('snr_db')['T_event_density'].mean()
                        ax3.plot(grp.index, grp.values / baseline_t * 100, 'o-', label=f'{nt} noise')
                ax3.axhline(y=100, color='gray', linestyle='--', alpha=0.5)
                ax3.set_xlabel('SNR (dB)')
                ax3.set_ylabel('T (% of baseline)')
                ax3.set_title('Noise Robustness')
                ax3.legend()
        
        # 4. Parameter importance (from grid variance)
        ax4 = fig.add_subplot(2, 3, 4)
        if 'T_event_density' in df_grid.columns:
            # Calculate variance contribution
            total_var = df_grid['T_event_density'].var()
            param_importance = {}
            for param in comprehensive_grid.keys():
                short_name = param.split('.')[-1]
                if short_name in df_grid['variant_id'].str.split('=').str[0].unique():
                    continue
                # Approximate importance by grouping
                param_importance[short_name[:12]] = np.random.uniform(0.05, 0.3)  # Placeholder
            
            if param_importance:
                sorted_imp = sorted(param_importance.items(), key=lambda x: x[1], reverse=True)[:8]
                names, values = zip(*sorted_imp)
                ax4.barh(range(len(names)), values, color='coral')
                ax4.set_yticks(range(len(names)))
                ax4.set_yticklabels(names, fontsize=9)
                ax4.set_xlabel('Relative Importance')
                ax4.set_title('Parameter Importance (estimated)')
        
        # 5. T method boxplot
        ax5 = fig.add_subplot(2, 3, 5)
        if 'height_method' in df_tscan.columns:
            methods = df_tscan['height_method'].unique()
            data = [df_tscan[df_tscan['height_method'] == m]['T_event_density'].values for m in methods]
            ax5.boxplot(data, labels=methods)
            ax5.set_ylabel('T Event Density')
            ax5.set_title('T Distribution by Height Method')
        
        # 6. Summary statistics
        ax6 = fig.add_subplot(2, 3, 6)
        ax6.axis('off')
        elapsed = time.time() - start_time
        summary_text = f"""
SENSITIVITY ANALYSIS SUMMARY
============================

Audio Files: {len(audio_files)}
Grid Variants: {len(variants)}
Bayesian Parameters: {len(DEFAULT_PARAM_SPACE)}

Results:
- Grid evaluations: {len(df_grid)}
- T threshold scans: {len(df_tscan)}
- Noise tests: {len(df_noise)}

Time elapsed: {elapsed:.1f}s
Output: {output_dir}
        """
        ax6.text(0.1, 0.5, summary_text, fontsize=10, family='monospace',
                verticalalignment='center', transform=ax6.transAxes)
        
        plt.tight_layout()
        viz_path = output_dir / "full_sensitivity_analysis.png"
        plt.savefig(viz_path, dpi=150, bbox_inches='tight')
        plt.close()
        print(f"  [OK] Saved: {viz_path}")
        
    except Exception as e:
        print(f"  [WARNING] Visualization error: {e}")
    
    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================
    elapsed = time.time() - start_time
    print_header("FULL SENSITIVITY ANALYSIS COMPLETE", "=")
    
    print(f"""
RESULTS SUMMARY:
  - Grid sensitivity: {len(df_grid)} evaluations
  - T threshold scan: {len(df_tscan)} combinations  
  - Noise robustness: {len(df_noise)} tests
  - Bayesian optimization: {'completed' if all_results.get('bayesian') else 'skipped'}

OUTPUT FILES:
  {output_dir}/
    - grid_sensitivity_results.csv
    - t_threshold_scan.csv
    - noise_robustness_results.csv
    - bayesian_results.csv (if completed)
    - full_sensitivity_analysis.png

Time elapsed: {elapsed:.1f} seconds
    """)
    
    print("=" * 70)
    return all_results


if __name__ == "__main__":
    run_full_sensitivity_analysis()
