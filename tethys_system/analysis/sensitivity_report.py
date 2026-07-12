# tethys_system/analysis/sensitivity_report.py
"""
Sensitivity Analysis Report Generator.

Generates publication-ready sensitivity analysis summaries from
sensitivity_results.parquet, including:
- Per-variant statistics (mean, std, min, max)
- Delta vs baseline (absolute and relative)
- Effect size (|delta|/baseline_std)
- Parameter sensitivity ranking

Track 1 (threshold/distance scanning) output format.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


def load_sensitivity_results(results_path: str) -> pd.DataFrame:
    """Load sensitivity results from parquet or csv."""
    path = Path(results_path)
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    elif path.suffix == ".csv":
        return pd.read_csv(path)
    else:
        raise ValueError(f"Unsupported format: {path.suffix}")


def identify_metric_columns(df: pd.DataFrame) -> List[str]:
    """
    Identify columns that are metrics (numeric analysis outputs).
    
    Includes ALL acoustic/soundscape indices:
    - T_* : Temporal eventfulness metrics
    - H_*, F12_* : Harmonic topology metrics
    - ACI, ADI, AEI, NDSI, BIO, etc. : MAAD acoustic indices
    - chord_*, tempo_*, tonnetz_* : Music analysis metrics
    - dissonance_*, Key, bpm_* : Other analysis outputs
    """
    # Non-metric columns to exclude
    exclude_cols = {
        'audio_path', 'audio_file', 'file', 'Date', 'variant_id', 'variant',
        'snr_db', 'noise_type', 'original_file', 'duration_s'
    }
    
    # Known metric prefixes (comprehensive list)
    metric_prefixes = (
        # Eventfulness (T)
        'T_', 
        # Harmonic Topology (H)
        'H_', 'F12_', 'F_',
        # MAAD Acoustic Indices
        'ACI', 'ADI', 'AEI', 'BIO', 'NDSI', 'NP', 'LEQ', 'BGN', 'SNR', 'ENR',
        'MEANt', 'VARt', 'SKEWt', 'KURTt', 'ACTt', 'EVNt',
        'MEANf', 'VARf', 'SKEWf', 'KURTf',
        'ACTsp', 'EVNsp', 'nROI', 'aROI',
        'TFSD', 'RAOQ', 'AGI', 'ZCR',
        # Chord analysis
        'chord_', 'dominant_chord', 'chord_entropy', 'chord_change_rate',
        # Tempo analysis  
        'bpm', 'tempo', 'plp_', 'novelty_', 'tempogram_',
        # Dissonance
        'dissonance_', 'mean_dissonance', 'max_dissonance',
        # Tonnetz
        'tonnetz_', 'tonal_',
        # Musical
        'Key', 'key_confidence', 'Onsets', 'onset_',
        # General numeric prefixes
        'per_bin_',
    )
    
    metric_cols = []
    for col in df.columns:
        if col in exclude_cols:
            continue
        # Check if column starts with known metric prefix
        if any(col.startswith(prefix) for prefix in metric_prefixes):
            # CRITICAL: Also verify the column is actually numeric to avoid
            # TypeError when computing mean() on string columns like chord names
            if df[col].dtype in ['float64', 'float32', 'int64', 'int32']:
                metric_cols.append(col)
            continue
        # Check if column is numeric and not in exclude list
        if df[col].dtype in ['float64', 'float32', 'int64', 'int32']:
            # Additional check: must not be an ID-like column
            if not col.endswith('_id') and col not in exclude_cols:
                metric_cols.append(col)
    
    return metric_cols


def identify_variant_column(df: pd.DataFrame) -> str:
    """Identify the variant identifier column."""
    candidates = ["variant_id", "variant", "config_variant", "variant_name"]
    for c in candidates:
        if c in df.columns:
            return c
    # Fallback: look for a column with "BASELINE" value
    for c in df.columns:
        if df[c].astype(str).str.contains("BASELINE").any():
            return c
    raise ValueError("Cannot identify variant column")


def compute_variant_stats(
    df: pd.DataFrame,
    metric_cols: List[str],
    variant_col: str
) -> pd.DataFrame:
    """
    Compute per-variant statistics for each metric.
    
    Returns DataFrame with columns:
    - variant: variant identifier
    - metric: metric name
    - mean, std, min, max, median, n
    """
    rows = []
    for variant in df[variant_col].unique():
        sub = df[df[variant_col] == variant]
        for m in metric_cols:
            vals = sub[m].dropna()
            if len(vals) == 0:
                continue
            rows.append({
                "variant": variant,
                "metric": m,
                "mean": float(vals.mean()),
                "std": float(vals.std()),
                "min": float(vals.min()),
                "max": float(vals.max()),
                "median": float(vals.median()),
                "n": int(len(vals)),
            })
    return pd.DataFrame(rows)


def bootstrap_confidence_interval(
    data: np.ndarray,
    statistic: str = "mean",
    n_bootstrap: int = 1000,
    confidence_level: float = 0.95,
    seed: int = 42
) -> Tuple[float, float, float]:
    """
    Compute bootstrap confidence interval for a statistic.
    
    References:
        - Efron, B. & Tibshirani, R. (1993). An Introduction to the Bootstrap.
    
    Equations:
        1. Generate B bootstrap samples by resampling with replacement
        2. Compute statistic theta*_b for each bootstrap sample
        3. CI = [percentile((1-alpha)/2), percentile((1+alpha)/2)]
    
    Args:
        data: 1D array of observations
        statistic: "mean", "median", or "std"
        n_bootstrap: Number of bootstrap resamples
        confidence_level: Confidence level (e.g., 0.95 for 95% CI)
        seed: Random seed for reproducibility
    
    Returns:
        Tuple of (point_estimate, ci_lower, ci_upper)
    """
    rng = np.random.default_rng(seed)
    data = np.asarray(data, dtype=np.float64)
    data = data[~np.isnan(data)]
    
    if len(data) == 0:
        return float("nan"), float("nan"), float("nan")
    
    # Compute point estimate
    if statistic == "mean":
        point_estimate = float(np.mean(data))
        stat_fn = np.mean
    elif statistic == "median":
        point_estimate = float(np.median(data))
        stat_fn = np.median
    elif statistic == "std":
        point_estimate = float(np.std(data, ddof=1))
        stat_fn = lambda x: np.std(x, ddof=1)
    else:
        raise ValueError(f"Unknown statistic: {statistic}")
    
    # Bootstrap resampling
    bootstrap_stats = np.zeros(n_bootstrap)
    n = len(data)
    for i in range(n_bootstrap):
        resample = rng.choice(data, size=n, replace=True)
        bootstrap_stats[i] = stat_fn(resample)
    
    # Percentile confidence interval
    alpha = 1 - confidence_level
    ci_lower = float(np.percentile(bootstrap_stats, 100 * alpha / 2))
    ci_upper = float(np.percentile(bootstrap_stats, 100 * (1 - alpha / 2)))
    
    return point_estimate, ci_lower, ci_upper


def compute_variant_stats_with_ci(
    df: pd.DataFrame,
    metric_cols: List[str],
    variant_col: str,
    n_bootstrap: int = 1000,
    confidence_level: float = 0.95,
    seed: int = 42
) -> pd.DataFrame:
    """
    Compute per-variant statistics with bootstrap confidence intervals.
    
    Returns DataFrame with columns:
    - variant, metric: identifiers
    - mean, mean_ci_lower, mean_ci_upper: mean with 95% CI
    - std, median, min, max, n: other statistics
    """
    rows = []
    for variant in df[variant_col].unique():
        sub = df[df[variant_col] == variant]
        for m in metric_cols:
            vals = sub[m].dropna().values
            if len(vals) == 0:
                continue
            
            mean_est, mean_ci_lo, mean_ci_hi = bootstrap_confidence_interval(
                vals, "mean", n_bootstrap, confidence_level, seed
            )
            
            rows.append({
                "variant": variant,
                "metric": m,
                "mean": mean_est,
                "mean_ci_lower": mean_ci_lo,
                "mean_ci_upper": mean_ci_hi,
                "std": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0,
                "median": float(np.median(vals)),
                "min": float(np.min(vals)),
                "max": float(np.max(vals)),
                "n": int(len(vals)),
            })
    return pd.DataFrame(rows)


def compute_delta_vs_baseline(
    stats_df: pd.DataFrame,
    baseline_name: str = "BASELINE"
) -> pd.DataFrame:
    """
    Compute delta vs baseline for each variant-metric pair.
    
    Adds columns:
    - baseline_mean, baseline_std
    - delta_abs: variant_mean - baseline_mean
    - delta_rel: delta_abs / baseline_mean (if baseline_mean != 0)
    - effect_size: |delta_abs| / baseline_std (if baseline_std != 0)
    """
    # Get baseline stats
    baseline = stats_df[stats_df["variant"] == baseline_name].set_index("metric")
    
    result_rows = []
    for _, row in stats_df.iterrows():
        metric = row["metric"]
        if metric not in baseline.index:
            continue
        
        bl_mean = baseline.loc[metric, "mean"]
        bl_std = baseline.loc[metric, "std"]
        
        delta_abs = row["mean"] - bl_mean
        delta_rel = delta_abs / bl_mean if bl_mean != 0 else np.nan
        effect_size = abs(delta_abs) / bl_std if bl_std > 0 else np.nan
        
        result_rows.append({
            **row.to_dict(),
            "baseline_mean": bl_mean,
            "baseline_std": bl_std,
            "delta_abs": delta_abs,
            "delta_rel": delta_rel,
            "effect_size": effect_size,
        })
    
    return pd.DataFrame(result_rows)


def compute_sensitivity_ranking(
    delta_df: pd.DataFrame,
    baseline_name: str = "BASELINE"
) -> pd.DataFrame:
    """
    Rank parameters by their sensitivity (effect size) on each metric.
    
    Returns DataFrame with:
    - metric
    - most_sensitive_variant
    - max_effect_size
    - sensitivity_rank (1 = most sensitive)
    """
    # Exclude baseline from ranking
    df = delta_df[delta_df["variant"] != baseline_name].copy()
    
    # For each metric, find the variant with highest effect size
    ranking_rows = []
    for metric in df["metric"].unique():
        sub = df[df["metric"] == metric].copy()
        if sub.empty:
            continue
        
        # Sort by effect size descending
        sub = sub.sort_values("effect_size", ascending=False)
        
        for rank, (_, row) in enumerate(sub.iterrows(), 1):
            ranking_rows.append({
                "metric": metric,
                "variant": row["variant"],
                "effect_size": row["effect_size"],
                "delta_abs": row["delta_abs"],
                "delta_rel": row["delta_rel"],
                "sensitivity_rank": rank,
            })
    
    return pd.DataFrame(ranking_rows)


def generate_report(
    results_path: str,
    output_dir: Optional[str] = None,
    baseline_name: str = "BASELINE",
    format: str = "markdown",
    include_plots: bool = False,
    include_si_table: bool = True
) -> Dict[str, Any]:
    """
    Generate complete sensitivity analysis report.
    
    Args:
        results_path: Path to sensitivity_results.parquet
        output_dir: Optional directory to save CSV reports
        baseline_name: Name of baseline variant (default: "BASELINE")
        format: Output format - 'markdown', 'html', 'latex' (default: 'markdown')
        include_plots: Include references to visualization plots
        include_si_table: Include supplementary index table
    
    Returns:
        Dictionary with DataFrames and report_path:
        - stats: Per-variant statistics
        - delta: Delta vs baseline with effect sizes
        - ranking: Parameter sensitivity ranking
        - report_path: Path to generated report file (if format specified)
    """
    # Load data
    df = load_sensitivity_results(results_path)
    
    # Identify columns
    metric_cols = identify_metric_columns(df)
    variant_col = identify_variant_column(df)
    
    print(f"[sensitivity_report] Found {len(metric_cols)} metrics, "
          f"{df[variant_col].nunique()} variants")
    
    # Compute statistics
    stats = compute_variant_stats(df, metric_cols, variant_col)
    
    # Compute delta vs baseline
    delta = compute_delta_vs_baseline(stats, baseline_name)
    
    # Compute sensitivity ranking
    ranking = compute_sensitivity_ranking(delta, baseline_name)
    
    report_path = None
    
    # Save if output_dir specified
    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        
        stats.to_csv(out_path / "sensitivity_stats.csv", index=False)
        delta.to_csv(out_path / "sensitivity_delta.csv", index=False)
        ranking.to_csv(out_path / "sensitivity_ranking.csv", index=False)
        
        # Generate formatted report
        if format in ("markdown", "html", "latex"):
            report_content = _format_report_content(
                stats, delta, ranking,
                format=format,
                include_si_table=include_si_table,
                include_plots=include_plots
            )
            
            ext_map = {"markdown": ".md", "html": ".html", "latex": ".tex"}
            report_filename = f"sensitivity_report{ext_map.get(format, '.md')}"
            report_path = out_path / report_filename
            
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write(report_content)
            
            print(f"[sensitivity_report] Report saved to {report_path}")
        
        # Also generate legacy summary text
        summary_path = out_path / "sensitivity_summary.txt"
        with open(summary_path, "w", encoding="utf-8") as f:
            f.write("=" * 60 + "\n")
            f.write("SENSITIVITY ANALYSIS SUMMARY\n")
            f.write("=" * 60 + "\n\n")
            
            f.write("TOP 5 MOST SENSITIVE PARAMETERS PER METRIC:\n")
            f.write("-" * 60 + "\n")
            for metric in ranking["metric"].unique():
                top5 = ranking[
                    (ranking["metric"] == metric) & 
                    (ranking["sensitivity_rank"] <= 5)
                ].sort_values("sensitivity_rank")
                
                f.write(f"\n{metric}:\n")
                for _, row in top5.iterrows():
                    f.write(f"  {row['sensitivity_rank']}. {row['variant']}: "
                           f"effect_size={row['effect_size']:.4f}, "
                           f"delta={row['delta_abs']:.4f}\n")
        
        print(f"[sensitivity_report] Reports saved to {out_path}")
    
    return {
        "stats": stats,
        "delta": delta,
        "ranking": ranking,
        "report_path": str(report_path) if report_path else None,
    }


def _format_report_content(
    stats: pd.DataFrame,
    delta: pd.DataFrame,
    ranking: pd.DataFrame,
    format: str = "markdown",
    include_si_table: bool = True,
    include_plots: bool = False
) -> str:
    """Format report content based on output format."""
    if format == "markdown":
        return _generate_markdown_report(stats, delta, ranking, include_si_table, include_plots)
    elif format == "html":
        return _generate_html_report(stats, delta, ranking, include_si_table, include_plots)
    elif format == "latex":
        return _generate_latex_report(stats, delta, ranking, include_si_table, include_plots)
    else:
        return _generate_markdown_report(stats, delta, ranking, include_si_table, include_plots)


def _generate_markdown_report(
    stats: pd.DataFrame,
    delta: pd.DataFrame,
    ranking: pd.DataFrame,
    include_si_table: bool,
    include_plots: bool
) -> str:
    """Generate Markdown format report."""
    import datetime
    
    n_variants = stats['variant'].nunique() if 'variant' in stats.columns else 0
    n_metrics = stats['metric'].nunique() if 'metric' in stats.columns else 0
    
    lines = [
        "# Sensitivity Analysis Report",
        "",
        f"**Generated**: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**Baseline**: BASELINE",
        "",
        "## Executive Summary",
        "",
        f"- **Total Variants Analyzed**: {n_variants}",
        f"- **Metrics Evaluated**: {n_metrics}",
        "",
        "## Top Sensitive Parameters",
        ""
    ]
    
    # Add top 5 sensitive parameters per metric
    for metric in ranking["metric"].unique():
        top5 = ranking[
            (ranking["metric"] == metric) & 
            (ranking["sensitivity_rank"] <= 5)
        ].sort_values("sensitivity_rank")
        
        lines.append(f"### {metric}")
        lines.append("")
        for _, row in top5.iterrows():
            effect = row.get('effect_size', 0)
            delta_val = row.get('delta_abs', 0)
            lines.append(f"- **{row['variant']}**: effect_size={effect:.4f}, delta={delta_val:.4f}")
        lines.append("")
    
    # Add SI table if requested
    if include_si_table and len(delta) > 0:
        lines.extend([
            "## Supplementary Index Table",
            "",
            "| Variant | Metric | Delta | Effect Size |",
            "|---------|--------|-------|-------------|"
        ])
        
        for _, row in delta.head(50).iterrows():
            delta_val = row.get('delta_abs', 0)
            effect = row.get('effect_size', 0)
            lines.append(
                f"| {row['variant']} | {row['metric']} | "
                f"{delta_val:.4f} | {effect:.4f} |"
            )
        lines.append("")
    
    if include_plots:
        lines.extend([
            "## Visualizations",
            "",
            "![Effect Size Bar Chart](effect_size_chart.png)",
            "![Sensitivity Heatmap](sensitivity_heatmap.png)",
            ""
        ])
    
    lines.append("---")
    lines.append("*Generated by Tethys Soundscape Analysis System*")
    
    return '\n'.join(lines)


def _generate_html_report(
    stats: pd.DataFrame,
    delta: pd.DataFrame,
    ranking: pd.DataFrame,
    include_si_table: bool,
    include_plots: bool
) -> str:
    """Generate HTML format report."""
    import datetime
    
    n_variants = stats['variant'].nunique() if 'variant' in stats.columns else 0
    n_metrics = stats['metric'].nunique() if 'metric' in stats.columns else 0
    
    html = [
        '<!DOCTYPE html>',
        '<html lang="en">',
        '<head>',
        '  <meta charset="UTF-8">',
        '  <title>Sensitivity Analysis Report</title>',
        '  <style>',
        '    body { font-family: Arial, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; }',
        '    h1 { color: #333; }',
        '    table { border-collapse: collapse; width: 100%; margin: 20px 0; }',
        '    th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }',
        '    th { background-color: #4CAF50; color: white; }',
        '    tr:nth-child(even) { background-color: #f2f2f2; }',
        '    .metric-section { margin: 20px 0; padding: 15px; background: #f9f9f9; border-radius: 8px; }',
        '  </style>',
        '</head>',
        '<body>',
        '  <h1>Sensitivity Analysis Report</h1>',
        f'  <p><strong>Generated:</strong> {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>',
        '  <h2>Executive Summary</h2>',
        f'  <p>Analyzed <strong>{n_variants}</strong> variants across <strong>{n_metrics}</strong> metrics.</p>',
        '  <h2>Top Sensitive Parameters</h2>',
    ]
    
    for metric in ranking["metric"].unique():
        top5 = ranking[
            (ranking["metric"] == metric) & 
            (ranking["sensitivity_rank"] <= 5)
        ].sort_values("sensitivity_rank")
        
        html.append(f'  <div class="metric-section">')
        html.append(f'    <h3>{metric}</h3>')
        html.append('    <ul>')
        for _, row in top5.iterrows():
            effect = row.get('effect_size', 0)
            html.append(f'      <li><strong>{row["variant"]}</strong>: effect_size={effect:.4f}</li>')
        html.append('    </ul>')
        html.append('  </div>')
    
    if include_si_table and len(delta) > 0:
        html.extend([
            '  <h2>Supplementary Index Table</h2>',
            '  <table>',
            '    <tr><th>Variant</th><th>Metric</th><th>Delta</th><th>Effect Size</th></tr>',
        ])
        for _, row in delta.head(50).iterrows():
            delta_val = row.get('delta_abs', 0)
            effect = row.get('effect_size', 0)
            html.append(f'    <tr><td>{row["variant"]}</td><td>{row["metric"]}</td>'
                       f'<td>{delta_val:.4f}</td><td>{effect:.4f}</td></tr>')
        html.append('  </table>')
    
    html.extend([
        '  <hr>',
        '  <p><em>Generated by Tethys Soundscape Analysis System</em></p>',
        '</body>',
        '</html>'
    ])
    
    return '\n'.join(html)


def _generate_latex_report(
    stats: pd.DataFrame,
    delta: pd.DataFrame,
    ranking: pd.DataFrame,
    include_si_table: bool,
    include_plots: bool
) -> str:
    """Generate LaTeX format report."""
    import datetime
    
    n_variants = stats['variant'].nunique() if 'variant' in stats.columns else 0
    n_metrics = stats['metric'].nunique() if 'metric' in stats.columns else 0
    
    latex = [
        r'\documentclass{article}',
        r'\usepackage{booktabs}',
        r'\usepackage{longtable}',
        r'\usepackage{graphicx}',
        r'\title{Sensitivity Analysis Report}',
        r'\author{Tethys Soundscape Analysis System}',
        f'\\date{{{datetime.datetime.now().strftime("%Y-%m-%d")}}}',
        r'\begin{document}',
        r'\maketitle',
        '',
        r'\section{Executive Summary}',
        f'Analyzed \\textbf{{{n_variants}}} variants across \\textbf{{{n_metrics}}} metrics.',
        '',
        r'\section{Top Sensitive Parameters}',
    ]
    
    for metric in ranking["metric"].unique():
        top5 = ranking[
            (ranking["metric"] == metric) & 
            (ranking["sensitivity_rank"] <= 5)
        ].sort_values("sensitivity_rank")
        
        # Escape underscores in metric names
        metric_escaped = metric.replace('_', r'\_')
        latex.append(f'\\subsection{{{metric_escaped}}}')
        latex.append(r'\begin{itemize}')
        for _, row in top5.iterrows():
            variant_escaped = str(row['variant']).replace('_', r'\_')
            effect = row.get('effect_size', 0)
            latex.append(f'  \\item \\textbf{{{variant_escaped}}}: effect\\_size={effect:.4f}')
        latex.append(r'\end{itemize}')
        latex.append('')
    
    if include_si_table and len(delta) > 0:
        latex.extend([
            r'\section{Supplementary Index Table}',
            r'\begin{longtable}{llrr}',
            r'\toprule',
            r'Variant & Metric & Delta & Effect Size \\',
            r'\midrule',
        ])
        for _, row in delta.head(30).iterrows():
            variant_escaped = str(row['variant']).replace('_', r'\_')
            metric_escaped = str(row['metric']).replace('_', r'\_')
            delta_val = row.get('delta_abs', 0)
            effect = row.get('effect_size', 0)
            latex.append(f'{variant_escaped} & {metric_escaped} & {delta_val:.4f} & {effect:.4f} \\\\')
        latex.extend([
            r'\bottomrule',
            r'\end{longtable}',
        ])
    
    if include_plots:
        latex.extend([
            r'\section{Visualizations}',
            r'\includegraphics[width=\textwidth]{effect_size_chart.png}',
            r'\includegraphics[width=\textwidth]{sensitivity_heatmap.png}',
        ])
    
    latex.append(r'\end{document}')
    
    return '\n'.join(latex)


def summarize_for_publication(
    ranking_df: pd.DataFrame,
    top_n: int = 3
) -> str:
    """
    Generate a publication-ready text summary.
    
    Example output:
    "For T_event_density, the most sensitive parameters were
    height_method (effect size: 0.45) and height_scale (0.32).
    For F12_5_raw, parameters showed minimal sensitivity (max effect < 0.1)."
    """
    lines = []
    for metric in ranking_df["metric"].unique():
        top = ranking_df[
            (ranking_df["metric"] == metric) &
            (ranking_df["sensitivity_rank"] <= top_n)
        ].sort_values("sensitivity_rank")
        
        if top.empty:
            continue
        
        max_effect = top["effect_size"].max()
        if max_effect < 0.1:
            lines.append(f"For {metric}, parameters showed minimal sensitivity "
                        f"(max effect size < 0.1).")
        else:
            param_list = [
                f"{row['variant']} ({row['effect_size']:.2f})"
                for _, row in top.head(3).iterrows()
            ]
            lines.append(f"For {metric}, most sensitive parameters were: "
                        f"{', '.join(param_list)}.")
    
    return "\n".join(lines)
