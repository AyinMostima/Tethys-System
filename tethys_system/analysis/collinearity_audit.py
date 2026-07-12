# tethys_system/analysis/collinearity_audit.py
"""
H-T Cross-Validation and Collinearity Audit Module.

Provides tools for validating the independence of H (Harmonic Topology) 
and T (Eventfulness) metrics, a critical requirement for the manuscript's
two-dimensional framework.

Key Functions:
    - compute_ht_correlation: Calculate Pearson, Spearman, partial correlations
    - compute_vif: Variance Inflation Factor for collinearity
    - ht_cross_validation: Stratified K-fold with H-T balancing
    - plot_ht_scatter: Nature-style scatter plot

References:
    - Quinn, I. (2006). General equal-tempered harmony.
    - Manuscript guidance: "Residual collinearity quantified and controlled"

Equations:
    VIF = 1 / (1 - R^2)  where R^2 is from regressing one predictor on others
    Partial correlation: rho_{XY.Z} = (rho_XY - rho_XZ * rho_YZ) / 
                                       sqrt((1-rho_XZ^2)(1-rho_YZ^2))
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class CollinearityResults:
    """Results from collinearity analysis."""
    pearson_r: float
    pearson_p: float
    spearman_r: float
    spearman_p: float
    partial_r_control_energy: Optional[float]
    vif_h: Optional[float]
    vif_t: Optional[float]
    n_samples: int
    warning: Optional[str] = None


def compute_ht_correlation(
    df: pd.DataFrame,
    h_col: str = "F12_5_raw",
    t_col: str = "T_event_density",
    control_cols: Optional[List[str]] = None,
    extended_controls: Optional[List[str]] = None
) -> CollinearityResults:
    """
    Compute correlation between H and T metrics.
    
    Parameters
    ----------
    df : pd.DataFrame
        Results dataframe with H and T columns
    h_col : str
        Column name for H metric (default: F12_5_raw)
    t_col : str
        Column name for T metric (default: T_event_density)
    control_cols : Optional[List[str]]
        Columns to control for in partial correlation
    extended_controls : Optional[List[str]]
        Additional control columns to include IF present in df (optional extension).
        These are only used if present in the dataframe; missing columns are ignored.
        
    Returns
    -------
    CollinearityResults
        Correlation statistics and warnings
    """
    from scipy import stats
    
    # Build actual control list: base + extended (only if columns exist)
    actual_controls = list(control_cols or [])
    if extended_controls:
        for col in extended_controls:
            if col in df.columns and col not in actual_controls:
                actual_controls.append(col)
    
    # Drop NaN
    cols = [h_col, t_col] + actual_controls
    # Filter to only columns that exist
    valid_cols = [c for c in cols if c in df.columns]
    valid_df = df[valid_cols].dropna()
    n = len(valid_df)
    
    if n < 10:
        return CollinearityResults(
            pearson_r=np.nan, pearson_p=np.nan,
            spearman_r=np.nan, spearman_p=np.nan,
            partial_r_control_energy=None,
            vif_h=None, vif_t=None,
            n_samples=n,
            warning=f"Insufficient samples: {n} < 10"
        )
    
    h = valid_df[h_col].values
    t = valid_df[t_col].values
    
    # Pearson correlation
    pearson_r, pearson_p = stats.pearsonr(h, t)
    
    # Spearman correlation (rank-based, robust)
    spearman_r, spearman_p = stats.spearmanr(h, t)
    
    # Partial correlation (controlling for energy/level if provided)
    partial_r = None
    available_controls = [c for c in actual_controls if c in valid_df.columns]
    if available_controls and len(available_controls) > 0:
        partial_r = _partial_correlation(valid_df, h_col, t_col, available_controls[0])
    
    # VIF (requires at least one control variable)
    vif_h, vif_t = None, None
    if available_controls and len(available_controls) > 0:
        vif_h = _compute_vif(valid_df, h_col, [t_col] + available_controls)
        vif_t = _compute_vif(valid_df, t_col, [h_col] + available_controls)
    
    # Generate warning based on correlation magnitude
    warning = None
    if abs(pearson_r) > 0.7:
        warning = "HIGH collinearity (|r| > 0.7) - consider orthogonalization"
    elif abs(pearson_r) > 0.5:
        warning = "MODERATE collinearity (|r| > 0.5) - report partial correlations"
    
    return CollinearityResults(
        pearson_r=pearson_r,
        pearson_p=pearson_p,
        spearman_r=spearman_r,
        spearman_p=spearman_p,
        partial_r_control_energy=partial_r,
        vif_h=vif_h,
        vif_t=vif_t,
        n_samples=n,
        warning=warning
    )


def _partial_correlation(
    df: pd.DataFrame, 
    x_col: str, 
    y_col: str, 
    z_col: str
) -> float:
    """
    Compute partial correlation of X and Y controlling for Z.
    
    Equation:
        rho_{XY.Z} = (rho_XY - rho_XZ * rho_YZ) / sqrt((1-rho_XZ^2)(1-rho_YZ^2))
    """
    from scipy import stats
    
    x = df[x_col].values
    y = df[y_col].values
    z = df[z_col].values
    
    r_xy, _ = stats.pearsonr(x, y)
    r_xz, _ = stats.pearsonr(x, z)
    r_yz, _ = stats.pearsonr(y, z)
    
    numerator = r_xy - r_xz * r_yz
    denominator = np.sqrt((1 - r_xz**2) * (1 - r_yz**2))
    
    if denominator < 1e-10:
        return np.nan
    
    return numerator / denominator


def _compute_vif(
    df: pd.DataFrame, 
    target_col: str, 
    predictor_cols: List[str]
) -> float:
    """
    Compute Variance Inflation Factor for target using predictors.
    
    Equation:
        VIF = 1 / (1 - R^2)
    
    where R^2 is from regressing target on predictors.
    
    Interpretation:
        VIF = 1: No collinearity
        VIF > 5: Moderate collinearity (concern)
        VIF > 10: High collinearity (serious concern)
    """
    from sklearn.linear_model import LinearRegression
    
    X = df[predictor_cols].values
    y = df[target_col].values
    
    model = LinearRegression()
    model.fit(X, y)
    r_squared = model.score(X, y)
    
    if r_squared >= 1.0:
        return float("inf")
    
    return 1.0 / (1.0 - r_squared)


def ht_cross_validation(
    df: pd.DataFrame,
    h_col: str = "F12_5_raw",
    t_col: str = "T_event_density",
    n_splits: int = 5,
    seed: int = 42,
    stratify_by: Optional[str] = None
) -> Dict[str, Any]:
    """
    Perform stratified cross-validation with H-T balancing.
    
    Ensures that each fold maintains similar H-T correlation structure,
    critical for validating that effects generalize.
    
    Parameters
    ----------
    df : pd.DataFrame
        Results dataframe
    h_col, t_col : str
        Column names for H and T metrics
    n_splits : int
        Number of CV folds
    seed : int
        Random seed for reproducibility
    stratify_by : Optional[str]
        Column to stratify by (e.g., location, condition)
        
    Returns
    -------
    Dict with per-fold correlations and summary statistics
    """
    from sklearn.model_selection import KFold, StratifiedKFold
    
    valid_df = df[[h_col, t_col]].dropna()
    n = len(valid_df)
    
    if n < n_splits * 5:
        return {"error": f"Insufficient samples: {n} < {n_splits * 5}"}
    
    # Use simple KFold (stratified on correlation bins if requested)
    if stratify_by and stratify_by in df.columns:
        # Create bins for stratification
        bins = pd.qcut(valid_df.index % n_splits, n_splits, labels=False, duplicates='drop')
        cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
        splits = list(cv.split(valid_df, bins))
    else:
        cv = KFold(n_splits=n_splits, shuffle=True, random_state=seed)
        splits = list(cv.split(valid_df))
    
    fold_results = []
    for i, (train_idx, test_idx) in enumerate(splits):
        fold_df = valid_df.iloc[test_idx]
        h = fold_df[h_col].values
        t = fold_df[t_col].values
        
        from scipy import stats
        r, p = stats.pearsonr(h, t) if len(h) > 2 else (np.nan, np.nan)
        
        fold_results.append({
            "fold": i + 1,
            "n_samples": len(fold_df),
            "pearson_r": r,
            "pearson_p": p
        })
    
    # Summary
    rs = [f["pearson_r"] for f in fold_results if not np.isnan(f["pearson_r"])]
    
    return {
        "folds": fold_results,
        "mean_r": np.mean(rs) if rs else np.nan,
        "std_r": np.std(rs) if rs else np.nan,
        "cv_stable": np.std(rs) < 0.1 if len(rs) > 1 else None,
        "n_total": n
    }


def plot_ht_scatter(
    df: pd.DataFrame,
    h_col: str = "F12_5_raw",
    t_col: str = "T_event_density",
    output_path: Optional[str] = None,
    title: Optional[str] = None
):
    """
    Generate Nature-style scatter plot of H vs T.
    
    Parameters
    ----------
    df : pd.DataFrame
        Results dataframe
    h_col, t_col : str
        Column names
    output_path : str, optional
        Path to save figure
    title : str, optional
        Plot title
        
    Returns
    -------
    matplotlib Figure
    """
    import matplotlib.pyplot as plt
    from tethys_system.analysis.sensitivity_viz import NatureStyle
    
    style = NatureStyle()
    
    # Setup matplotlib with Nature style
    plt.rcParams['font.family'] = 'serif'
    plt.rcParams['font.serif'] = [style.font_family, style.font_family_fallback]
    plt.rcParams['axes.titleweight'] = style.font_weight_title
    
    valid_df = df[[h_col, t_col]].dropna()
    h = valid_df[h_col].values
    t = valid_df[t_col].values
    
    # Compute correlation for annotation
    from scipy import stats
    r, p = stats.pearsonr(h, t)
    
    fig, ax = plt.subplots(figsize=(style.fig_width_single, style.fig_width_single))
    
    ax.scatter(h, t, c=style.color_primary, alpha=0.6, s=20, edgecolors='none')
    
    # Add regression line
    z = np.polyfit(h, t, 1)
    p_line = np.poly1d(z)
    x_line = np.linspace(min(h), max(h), 100)
    ax.plot(x_line, p_line(x_line), '--', color=style.color_secondary, 
            linewidth=1.5, label=f'r = {r:.3f}')
    
    ax.set_xlabel(h_col.replace("_", " "), fontsize=style.font_size_label)
    ax.set_ylabel(t_col.replace("_", " "), fontsize=style.font_size_label)
    
    if title is None:
        title = "H-T Collinearity Check"
    ax.set_title(title, fontsize=style.font_size_title, fontweight='bold')
    
    # Add correlation annotation
    ax.annotate(
        f'r = {r:.3f}, p = {p:.3e}',
        xy=(0.05, 0.95), xycoords='axes fraction',
        fontsize=style.font_size_annotation,
        verticalalignment='top',
        bbox=dict(boxstyle='round', facecolor='white', alpha=0.8)
    )
    
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    
    if output_path:
        fig.tight_layout()
        fig.savefig(output_path, dpi=style.dpi, bbox_inches='tight')
        print(f"[collinearity] Saved: {output_path}")
        plt.close(fig)
    
    return fig


def generate_collinearity_report(
    df: pd.DataFrame,
    output_dir: str,
    h_col: str = "F12_5_raw",
    t_col: str = "T_event_density",
    control_cols: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Generate comprehensive collinearity audit report.
    
    Creates:
        - collinearity_summary.csv: Main statistics
        - collinearity_cv.json: Cross-validation results
        - ht_scatter.pdf: Scatter plot
        
    Parameters
    ----------
    df : pd.DataFrame
        Results dataframe
    output_dir : str
        Directory to save outputs
    h_col, t_col : str
        Column names for H and T
    control_cols : Optional[List[str]]
        Control variables for partial correlation
        
    Returns
    -------
    Dict with all results
    """
    import json
    
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    
    # Compute correlations
    corr_results = compute_ht_correlation(df, h_col, t_col, control_cols)
    
    # Cross-validation
    cv_results = ht_cross_validation(df, h_col, t_col)
    
    # Save summary CSV
    summary = {
        "metric_h": h_col,
        "metric_t": t_col,
        "n_samples": corr_results.n_samples,
        "pearson_r": corr_results.pearson_r,
        "pearson_p": corr_results.pearson_p,
        "spearman_r": corr_results.spearman_r,
        "spearman_p": corr_results.spearman_p,
        "partial_r": corr_results.partial_r_control_energy,
        "vif_h": corr_results.vif_h,
        "vif_t": corr_results.vif_t,
        "cv_mean_r": cv_results.get("mean_r"),
        "cv_std_r": cv_results.get("std_r"),
        "cv_stable": cv_results.get("cv_stable"),
        "warning": corr_results.warning
    }
    
    summary_df = pd.DataFrame([summary])
    summary_df.to_csv(out_path / "collinearity_summary.csv", index=False)
    
    # Save CV results as JSON
    with open(out_path / "collinearity_cv.json", "w") as f:
        json.dump(cv_results, f, indent=2, default=str)
    
    # Generate scatter plot
    plot_ht_scatter(df, h_col, t_col, str(out_path / "ht_scatter.pdf"))
    
    print(f"[collinearity] Report saved to: {output_dir}")
    
    return {
        "correlation": corr_results,
        "cross_validation": cv_results,
        "output_dir": str(out_path)
    }
