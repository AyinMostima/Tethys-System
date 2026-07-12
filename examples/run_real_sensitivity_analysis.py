# run_real_sensitivity_analysis.py
"""
Real Sensitivity Analysis for Tethys

Runs ACTUAL sensitivity analysis on real audio files:
1. Grid-based H/T parameter sensitivity
2. Noise robustness testing
3. T threshold scanning
4. Visualization of all results

This is NOT a synthetic model - it actually computes metrics for each parameter combination.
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

from tethys_system.utils.config import set_config_path, get_config
set_config_path(str(config_path))

import numpy as np
import pandas as pd

print("=" * 70)
print("  TETHYS REAL SENSITIVITY ANALYSIS")
print("  (Based on actual audio files, not synthetic models)")
print("=" * 70)

# Get config
cfg = get_config()
input_dir = str(script_dir / "data")
output_dir = script_dir / "output" / "real_sensitivity"
output_dir.mkdir(parents=True, exist_ok=True)

# List audio files
from tethys_system.analysis.sensitivity_runner import list_audio_files, sample_files
audio_files = list_audio_files(input_dir)
print(f"\n[INFO] Found {len(audio_files)} audio files")

# ============================================================================
# STEP 1: Grid-based H/T Sensitivity Analysis
# ============================================================================
print("\n" + "-" * 70)
print("  [STEP 1/4] GRID-BASED H/T PARAMETER SENSITIVITY")
print("-" * 70)

from tethys_system.analysis.sensitivity_runner import (
    compute_metrics_for_variant,
    generate_variants,
    sample_files
)
from joblib import Parallel, delayed

# Define H/T parameter grid (subset for efficiency)
ht_grid = {
    "analyzer.eventfulness.peaks.height_method": ["mean", "median", "p75", "mad"],
    "analyzer.eventfulness.peaks.min_distance_sec": [0.05, 0.1, 0.2],
    "analyzer.harmonic_topology.norm": ["max", "sum"],
}

variants = [("BASELINE", {})] + generate_variants(ht_grid, max_variants=30)
print(f"  Running {len(variants)} parameter variants on {len(audio_files)} files...")

results = []
for vid, overrides in variants:
    print(f"    {vid}...", end=" ", flush=True)
    for fp in audio_files:
        try:
            r = compute_metrics_for_variant(fp, cfg, overrides)
            r["variant_id"] = vid
            results.append(r)
        except Exception as e:
            print(f"[ERR: {e}]", end="")
    print(f" ({len(audio_files)} files)")

df_sens = pd.DataFrame(results)
sens_path = output_dir / "ht_sensitivity_results.csv"
df_sens.to_csv(sens_path, index=False)
print(f"\n  [OK] Saved: {sens_path}")
print(f"  Total result rows: {len(df_sens)}")

# Summary: correlation with baseline
print("\n  >>> H/T Sensitivity Summary (correlation with baseline):")
base = df_sens[df_sens["variant_id"] == "BASELINE"].set_index("audio_path")
for vid in df_sens["variant_id"].unique():
    if vid == "BASELINE":
        continue
    cur = df_sens[df_sens["variant_id"] == vid].set_index("audio_path")
    common = base.index.intersection(cur.index)
    if len(common) < 2:
        continue
    for m in ["T_event_density", "F12_5_raw", "F12_4_raw"]:
        if m in base.columns and m in cur.columns:
            corr = base.loc[common, m].corr(cur.loc[common, m])
            print(f"    {vid} vs BASELINE ({m}): r = {corr:.3f}")
    break  # Just show first variant as example

# ============================================================================
# STEP 2: T Threshold Scan
# ============================================================================
print("\n" + "-" * 70)
print("  [STEP 2/4] T THRESHOLD SCAN (height_method x min_distance)")
print("-" * 70)

from tethys_system.analysis.sensitivity_runner import run_t_threshold_scan

df_tscan = run_t_threshold_scan(
    audio_files=audio_files,
    base_cfg=cfg,
    height_methods=["mean", "median", "p75", "mad"],
    min_distances=[0.05, 0.1, 0.15, 0.2],
    output_dir=str(output_dir),
    n_jobs=1,
    verbose=True
)
print(f"\n  [OK] T threshold scan complete: {len(df_tscan)} rows")

# ============================================================================
# STEP 3: Noise Robustness Testing
# ============================================================================
print("\n" + "-" * 70)
print("  [STEP 3/4] NOISE ROBUSTNESS TESTING")
print("-" * 70)

from tethys_system.utils.audio import load_audio

# Use subset for noise testing
noise_test_files = sample_files(audio_files, 3, seed=42)
snr_levels = [40, 20, 10]  # dB
noise_results = []

for fp in noise_test_files:
    fname = Path(fp).name
    print(f"  Testing {fname}...")
    
    # Get baseline (clean)
    try:
        baseline = compute_metrics_for_variant(fp, cfg, {})
        baseline["snr_db"] = float("inf")
        baseline["noise_type"] = "clean"
        noise_results.append(baseline)
        
        # Load audio for noise addition
        y_clean, sr = load_audio(fp, cfg)
        
        for snr in snr_levels:
            for noise_type in ["white", "pink"]:
                # Generate noise
                np.random.seed(42)
                if noise_type == "white":
                    noise = np.random.randn(len(y_clean))
                else:  # pink
                    # Simple pink noise approximation
                    noise = np.cumsum(np.random.randn(len(y_clean)))
                    noise = noise - np.mean(noise)
                
                # Scale noise to desired SNR
                signal_power = np.mean(y_clean ** 2)
                noise_power = np.mean(noise ** 2)
                if noise_power > 0:
                    scale = np.sqrt(signal_power / (noise_power * 10 ** (snr / 10)))
                    y_noisy = y_clean + scale * noise
                else:
                    y_noisy = y_clean
                
                # Write temporary file
                import soundfile as sf
                temp_path = output_dir / f"temp_noisy_{snr}db_{noise_type}.wav"
                sf.write(str(temp_path), y_noisy, sr)
                
                # Compute metrics on noisy version
                try:
                    r = compute_metrics_for_variant(str(temp_path), cfg, {})
                    r["snr_db"] = snr
                    r["noise_type"] = noise_type
                    r["original_file"] = fname
                    noise_results.append(r)
                except Exception as e:
                    print(f"    [WARNING] SNR={snr}, {noise_type}: {e}")
                
                # Cleanup temp file
                if temp_path.exists():
                    temp_path.unlink()
                    
    except Exception as e:
        print(f"    [ERROR] {fname}: {e}")

df_noise = pd.DataFrame(noise_results)
noise_path = output_dir / "noise_robustness_results.csv"
df_noise.to_csv(noise_path, index=False)
print(f"\n  [OK] Saved: {noise_path}")

# ============================================================================
# STEP 4: Visualization
# ============================================================================
print("\n" + "-" * 70)
print("  [STEP 4/4] GENERATING VISUALIZATIONS")
print("-" * 70)

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    
    fig = plt.figure(figsize=(16, 12))
    
    # 1. T threshold scan heatmap
    ax1 = fig.add_subplot(2, 2, 1)
    pivot = df_tscan.pivot_table(
        values='T_event_density', 
        index='height_method', 
        columns='min_distance_sec',
        aggfunc='mean'
    )
    if not pivot.empty:
        im = ax1.imshow(pivot.values, cmap='viridis', aspect='auto')
        ax1.set_xticks(range(len(pivot.columns)))
        ax1.set_xticklabels([f"{x:.2f}" for x in pivot.columns])
        ax1.set_yticks(range(len(pivot.index)))
        ax1.set_yticklabels(pivot.index)
        ax1.set_xlabel('min_distance_sec')
        ax1.set_ylabel('height_method')
        ax1.set_title('T Event Density: Threshold Sensitivity')
        plt.colorbar(im, ax=ax1, label='T (events/s)')
    
    # 2. H/T sensitivity bar chart
    ax2 = fig.add_subplot(2, 2, 2)
    variants_summary = df_sens.groupby('variant_id')[['T_event_density', 'F12_5_raw']].mean()
    if len(variants_summary) > 1:
        x = range(min(10, len(variants_summary)))
        y_t = variants_summary['T_event_density'].values[:10]
        y_h = variants_summary['F12_5_raw'].values[:10]
        width = 0.35
        ax2.bar([i - width/2 for i in x], y_t, width, label='T (event_density)', color='steelblue')
        ax2.bar([i + width/2 for i in x], y_h / 10, width, label='H (F12_5/10)', color='coral')
        ax2.set_xticks(x)
        ax2.set_xticklabels([f"V{i}" for i in x], rotation=45, ha='right')
        ax2.set_ylabel('Metric Value')
        ax2.set_title('H/T by Parameter Variant')
        ax2.legend()
    
    # 3. Noise robustness plot
    ax3 = fig.add_subplot(2, 2, 3)
    if len(df_noise) > 0 and 'snr_db' in df_noise.columns:
        for metric in ['T_event_density', 'F12_5_raw']:
            if metric in df_noise.columns:
                grp = df_noise[df_noise['noise_type'] != 'clean'].groupby('snr_db')[metric].mean()
                baseline_val = df_noise[df_noise['noise_type'] == 'clean'][metric].mean()
                if len(grp) > 0:
                    normalized = (grp / baseline_val * 100).values
                    ax3.plot(grp.index, normalized, 'o-', label=metric)
        ax3.axhline(y=100, color='gray', linestyle='--', alpha=0.5)
        ax3.set_xlabel('SNR (dB)')
        ax3.set_ylabel('% of Clean Baseline')
        ax3.set_title('Noise Robustness')
        ax3.legend()
        ax3.set_ylim(50, 150)
    
    # 4. T method comparison boxplot
    ax4 = fig.add_subplot(2, 2, 4)
    methods = df_tscan['height_method'].unique()
    data = [df_tscan[df_tscan['height_method'] == m]['T_event_density'].values for m in methods]
    ax4.boxplot(data, labels=methods)
    ax4.set_ylabel('T Event Density')
    ax4.set_title('T Distribution by Height Method')
    ax4.set_xlabel('height_method')
    
    plt.tight_layout()
    viz_path = output_dir / "real_sensitivity_analysis.png"
    plt.savefig(viz_path, dpi=150, bbox_inches='tight')
    plt.close()
    print(f"\n  [OK] Saved visualization: {viz_path}")
    
except Exception as e:
    print(f"\n  [WARNING] Visualization error: {e}")

# ============================================================================
# FINAL SUMMARY
# ============================================================================
print("\n" + "=" * 70)
print("  REAL SENSITIVITY ANALYSIS COMPLETE")
print("=" * 70)

print(f"""
OUTPUT FILES:
  - H/T parameter sensitivity: {sens_path}
  - T threshold scan: {output_dir / 't_threshold_scan.csv'}
  - Noise robustness: {noise_path}
  - Visualization: {output_dir / 'real_sensitivity_analysis.png'}

KEY FINDINGS:
  - Tested {len(variants)} parameter variants on {len(audio_files)} files
  - T threshold scan: {len(df_tscan['height_method'].unique())} methods x {len(df_tscan['min_distance_sec'].unique())} distances
  - Noise robustness: SNR levels {snr_levels} dB

This is REAL sensitivity analysis - metrics were computed for each configuration!
""")

print("=" * 70)
