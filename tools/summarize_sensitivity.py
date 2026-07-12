#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Summarize Sensitivity Analysis Results

This script aggregates and visualizes sensitivity analysis results
from multiple parameter sweeps, generating publication-ready figures
and statistical summaries.

Usage:
    python tools/summarize_sensitivity.py --input results/sensitivity/ \
        --output results/sensitivity_summary.xlsx
"""
import argparse
import json
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Any
import warnings

# Optional imports for visualization
try:
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


def load_sensitivity_results(results_dir: Path) -> pd.DataFrame:
    """
    Load all sensitivity analysis result files from a directory.
    
    Expected file format: JSON or CSV with columns:
    - parameter_name: Name of varied parameter
    - parameter_value: Value used in this run
    - metric_name: Name of output metric
    - metric_value: Computed metric value
    - baseline_value: Baseline comparison value (optional)
    """
    all_results = []
    
    for file_path in results_dir.glob("*.json"):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if isinstance(data, list):
                all_results.extend(data)
            elif isinstance(data, dict):
                # Single result or nested structure
                if "results" in data:
                    all_results.extend(data["results"])
                else:
                    all_results.append(data)
        except Exception as e:
            warnings.warn(f"Failed to load {file_path}: {e}")
    
    for file_path in results_dir.glob("*.csv"):
        try:
            df = pd.read_csv(file_path)
            all_results.extend(df.to_dict('records'))
        except Exception as e:
            warnings.warn(f"Failed to load {file_path}: {e}")
    
    if not all_results:
        raise ValueError(f"No sensitivity results found in {results_dir}")
    
    return pd.DataFrame(all_results)


def compute_sensitivity_indices(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute sensitivity indices for each parameter-metric pair.
    
    Indices computed:
    - range: max - min value across parameter sweep
    - cv: coefficient of variation (std/mean)
    - slope: linear regression slope (if parameter is numeric)
    - elasticity: (d_metric/metric) / (d_param/param)
    
    References:
    - Saltelli et al. (2008) Global Sensitivity Analysis
    """
    results = []
    
    for (param, metric), group in df.groupby(["parameter_name", "metric_name"]):
        values = group["metric_value"].values
        param_values = group["parameter_value"].values
        
        if len(values) < 2:
            continue
        
        # Basic statistics
        mean_val = np.mean(values)
        std_val = np.std(values)
        range_val = np.max(values) - np.min(values)
        cv = std_val / (np.abs(mean_val) + 1e-10)
        
        # Linear slope if param is numeric
        slope = np.nan
        try:
            param_numeric = np.array(param_values, dtype=float)
            if np.std(param_numeric) > 1e-10:
                slope = np.polyfit(param_numeric, values, 1)[0]
        except (ValueError, TypeError):
            pass
        
        # Normalized sensitivity (elasticity)
        elasticity = np.nan
        if "baseline_value" in group.columns:
            baseline = group["baseline_value"].iloc[0]
            if baseline != 0:
                elasticity = (range_val / np.abs(baseline))
        
        results.append({
            "parameter": param,
            "metric": metric,
            "n_samples": len(values),
            "mean": mean_val,
            "std": std_val,
            "range": range_val,
            "cv": cv,
            "slope": slope,
            "elasticity": elasticity,
        })
    
    return pd.DataFrame(results)


def rank_parameters(sensitivity_df: pd.DataFrame, metric: str = "cv") -> pd.DataFrame:
    """Rank parameters by their sensitivity impact on each metric."""
    ranked = sensitivity_df.copy()
    ranked["rank"] = ranked.groupby("metric")[metric].rank(ascending=False)
    return ranked.sort_values(["metric", "rank"])


def generate_tornado_plot(
    sensitivity_df: pd.DataFrame,
    target_metric: str,
    output_path: Optional[Path] = None,
) -> None:
    """
    Generate tornado plot showing parameter sensitivity.
    
    Tornado plots show the range of metric values for each parameter,
    ordered by impact magnitude.
    """
    if not HAS_MATPLOTLIB:
        warnings.warn("matplotlib not available, skipping plot generation")
        return
    
    # Filter to target metric
    df = sensitivity_df[sensitivity_df["metric"] == target_metric].copy()
    if df.empty:
        warnings.warn(f"No data for metric: {target_metric}")
        return
    
    # Sort by range (impact)
    df = df.sort_values("range", ascending=True)
    
    fig, ax = plt.subplots(figsize=(10, max(6, len(df) * 0.4)))
    
    y_pos = np.arange(len(df))
    ax.barh(y_pos, df["range"], color="steelblue", alpha=0.8)
    
    ax.set_yticks(y_pos)
    ax.set_yticklabels(df["parameter"])
    ax.set_xlabel(f"Range of {target_metric}")
    ax.set_title(f"Parameter Sensitivity: {target_metric}")
    ax.grid(axis='x', alpha=0.3)
    
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        print(f"Saved tornado plot to {output_path}")
    else:
        plt.show()
    
    plt.close()


def generate_heatmap(
    sensitivity_df: pd.DataFrame,
    value_col: str = "cv",
    output_path: Optional[Path] = None,
) -> None:
    """Generate heatmap of parameter-metric sensitivities."""
    if not HAS_MATPLOTLIB:
        return
    
    # Pivot to matrix form
    pivot = sensitivity_df.pivot(
        index="parameter", columns="metric", values=value_col
    )
    
    fig, ax = plt.subplots(figsize=(12, max(6, len(pivot) * 0.4)))
    
    im = ax.imshow(pivot.values, cmap="YlOrRd", aspect='auto')
    
    ax.set_xticks(np.arange(len(pivot.columns)))
    ax.set_yticks(np.arange(len(pivot.index)))
    ax.set_xticklabels(pivot.columns, rotation=45, ha='right')
    ax.set_yticklabels(pivot.index)
    
    plt.colorbar(im, ax=ax, label=f"Sensitivity ({value_col})")
    ax.set_title("Parameter Sensitivity Heatmap")
    
    plt.tight_layout()
    
    if output_path:
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        print(f"Saved heatmap to {output_path}")
    else:
        plt.show()
    
    plt.close()


def main():
    parser = argparse.ArgumentParser(description="Summarize sensitivity analysis results")
    parser.add_argument("--input", "-i", required=True, 
                        help="Directory containing sensitivity result files")
    parser.add_argument("--output", "-o", help="Output Excel file for summary")
    parser.add_argument("--plots", "-p", help="Directory for output plots")
    parser.add_argument("--target-metric", default=None,
                        help="Target metric for tornado plot (default: first available)")
    
    args = parser.parse_args()
    
    results_dir = Path(args.input)
    if not results_dir.exists():
        print(f"Error: Directory not found: {results_dir}")
        return 1
    
    print(f"Loading sensitivity results from {results_dir}")
    
    try:
        raw_results = load_sensitivity_results(results_dir)
        print(f"Loaded {len(raw_results)} result records")
    except ValueError as e:
        print(f"Error: {e}")
        return 1
    
    # Compute sensitivity indices
    sensitivity_df = compute_sensitivity_indices(raw_results)
    print(f"\nComputed sensitivity indices for {len(sensitivity_df)} parameter-metric pairs")
    
    # Rank parameters
    ranked_df = rank_parameters(sensitivity_df)
    
    # Print summary
    print("\nTop 10 most sensitive parameter-metric pairs (by CV):")
    print(ranked_df.head(10).to_string(index=False))
    
    # Save to Excel
    if args.output:
        output_path = Path(args.output)
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            raw_results.to_excel(writer, sheet_name="Raw Results", index=False)
            sensitivity_df.to_excel(writer, sheet_name="Sensitivity Indices", index=False)
            ranked_df.to_excel(writer, sheet_name="Ranked Parameters", index=False)
        print(f"\nSaved summary to {output_path}")
    
    # Generate plots
    if args.plots:
        plots_dir = Path(args.plots)
        plots_dir.mkdir(parents=True, exist_ok=True)
        
        # Determine target metric
        metrics = sensitivity_df["metric"].unique()
        target = args.target_metric if args.target_metric in metrics else metrics[0]
        
        generate_tornado_plot(
            sensitivity_df, target, 
            plots_dir / f"tornado_{target}.png"
        )
        generate_heatmap(
            sensitivity_df, "cv",
            plots_dir / "sensitivity_heatmap.png"
        )
    
    return 0


if __name__ == "__main__":
    exit(main())
