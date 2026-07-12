# tethys_system/analysis/sensitivity_dashboard.py
"""
Sensitivity Analysis Dashboard Visualization

Generates multi-panel dashboards for sensitivity analysis results,
including heatmaps, rating distributions, and parameter importance.

References:
    - Nature Methods style guidelines for scientific visualization
    - Saltelli, A. et al. (2008). Global Sensitivity Analysis.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

try:
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Patch
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

from tethys_system.analysis.sensitivity_rating import StabilityRater


class SensitivityDashboard:
    """
    Generate comprehensive sensitivity analysis visualizations.
    
    Dashboard Layout:
        +--------------------------------------------+
        |  1. Parameter-Metric Heatmap (2x2)         |
        +------------------------+-------------------+
        |  2. Rating Barplot     |  3. Importance   |
        +------------------------+-------------------+
        |  4. Confidence Interval Chart              |
        +--------------------------------------------+
    """
    
    # Color schemes
    RATING_COLORS = {
        "Excellent": "#28a745",
        "Good": "#007bff",
        "Marginal": "#fd7e14",
        "Poor": "#dc3545",
        "Unknown": "#6c757d",
    }
    
    HEATMAP_CMAP = "RdYlGn"  # Red-Yellow-Green diverging
    
    def __init__(self, figsize: Tuple[int, int] = (16, 12), dpi: int = 150):
        """
        Initialize dashboard generator.
        
        Args:
            figsize: Figure size in inches (width, height)
            dpi: Resolution for saved figures
        """
        if not HAS_MATPLOTLIB:
            raise ImportError("matplotlib is required for dashboard generation")
        
        self.figsize = figsize
        self.dpi = dpi
    
    def plot_stability_dashboard(
        self,
        summary_df: pd.DataFrame,
        metrics: List[str] = None,
        output_path: Optional[str] = None,
        title: str = "Sensitivity Analysis Dashboard"
    ) -> plt.Figure:
        """
        Generate multi-panel stability dashboard.
        
        Args:
            summary_df: Sensitivity summary DataFrame with _corr, _mad, _rating columns
            metrics: Metrics to include (None = auto-detect)
            output_path: Path to save figure (None = don't save)
            title: Dashboard title
        
        Returns:
            matplotlib Figure object
        """
        if metrics is None:
            metrics = self._auto_detect_metrics(summary_df)
        
        if len(metrics) == 0:
            raise ValueError("No metrics found in summary DataFrame")
        
        # Create figure with gridspec
        fig = plt.figure(figsize=self.figsize)
        gs = fig.add_gridspec(3, 3, hspace=0.35, wspace=0.3,
                             height_ratios=[1.2, 1, 0.8])
        
        # 1. Heatmap (top, 2x2)
        ax_heatmap = fig.add_subplot(gs[0:2, 0:2])
        self._plot_correlation_heatmap(summary_df, metrics, ax_heatmap)
        
        # 2. Rating distribution (top right)
        ax_rating = fig.add_subplot(gs[0, 2])
        self._plot_rating_distribution(summary_df, metrics, ax_rating)
        
        # 3. Parameter importance (middle right)
        ax_importance = fig.add_subplot(gs[1, 2])
        self._plot_parameter_importance(summary_df, metrics, ax_importance)
        
        # 4. Confidence intervals (bottom)
        ax_ci = fig.add_subplot(gs[2, :])
        self._plot_metric_comparison(summary_df, metrics[:4], ax_ci)  # Limit to 4 metrics
        
        # Title
        fig.suptitle(title, fontsize=16, fontweight='bold', y=0.98)
        
        # Save if requested
        if output_path:
            plt.savefig(output_path, dpi=self.dpi, bbox_inches='tight',
                       facecolor='white', edgecolor='none')
            print(f"[sensitivity] Dashboard saved: {output_path}")
        
        return fig
    
    def _auto_detect_metrics(self, df: pd.DataFrame) -> List[str]:
        """Auto-detect metrics from _corr columns."""
        metrics = []
        for col in df.columns:
            if col.endswith("_corr"):
                metric = col.replace("_corr", "")
                if f"{metric}_mad" in df.columns or f"{metric}_rating" in df.columns:
                    metrics.append(metric)
        return metrics[:8]  # Limit to 8 metrics
    
    def _plot_correlation_heatmap(
        self,
        df: pd.DataFrame,
        metrics: List[str],
        ax: plt.Axes
    ) -> None:
        """Plot parameter vs metric correlation heatmap."""
        # Build correlation matrix
        variants = df[df["variant_id"] != "BASELINE"]["variant_id"].unique()
        
        if len(variants) == 0:
            ax.text(0.5, 0.5, "No variants to display", ha='center', va='center')
            ax.set_title("Correlation Heatmap")
            return
        
        # Create matrix
        data = []
        for vid in variants:
            row = {"variant": vid}
            for metric in metrics:
                corr_col = f"{metric}_corr"
                if corr_col in df.columns:
                    val = df[df["variant_id"] == vid][corr_col].values
                    row[metric] = float(val[0]) if len(val) > 0 else np.nan
                else:
                    row[metric] = np.nan
            data.append(row)
        
        matrix_df = pd.DataFrame(data).set_index("variant")
        
        if matrix_df.empty:
            ax.text(0.5, 0.5, "No data", ha='center', va='center')
            return
        
        # Plot heatmap
        im = ax.imshow(matrix_df.values, cmap=self.HEATMAP_CMAP,
                       vmin=0.8, vmax=1.0, aspect='auto')
        
        # Labels
        ax.set_xticks(range(len(metrics)))
        ax.set_xticklabels(metrics, rotation=45, ha='right', fontsize=9)
        ax.set_yticks(range(len(variants)))
        short_labels = [v.replace("V_", "").replace("_", "\n")[:20] for v in variants]
        ax.set_yticklabels(short_labels, fontsize=8)
        
        # Colorbar
        cbar = plt.colorbar(im, ax=ax, shrink=0.8)
        cbar.set_label("Correlation", fontsize=10)
        
        # Add value annotations for small matrices
        if len(variants) <= 10 and len(metrics) <= 8:
            for i in range(len(variants)):
                for j in range(len(metrics)):
                    val = matrix_df.values[i, j]
                    if not np.isnan(val):
                        color = 'white' if val < 0.9 else 'black'
                        ax.text(j, i, f"{val:.2f}", ha='center', va='center',
                               fontsize=7, color=color)
        
        ax.set_title("Parameter-Metric Correlation Heatmap", fontsize=12)
    
    def _plot_rating_distribution(
        self,
        df: pd.DataFrame,
        metrics: List[str],
        ax: plt.Axes
    ) -> None:
        """Plot stacked bar chart of rating distribution."""
        # Compute rating counts
        rating_data = []
        for metric in metrics[:5]:  # Limit
            rating_col = f"{metric}_rating"
            if rating_col not in df.columns:
                continue
            
            counts = df[rating_col].value_counts()
            for rating in ["Excellent", "Good", "Marginal", "Poor"]:
                rating_data.append({
                    "metric": metric[:12],  # Truncate
                    "rating": rating,
                    "count": counts.get(rating, 0)
                })
        
        if not rating_data:
            ax.text(0.5, 0.5, "No ratings available", ha='center', va='center')
            ax.set_title("Rating Distribution")
            return
        
        rating_df = pd.DataFrame(rating_data)
        pivot = rating_df.pivot(index='metric', columns='rating', values='count').fillna(0)
        
        # Ensure column order
        for col in ["Excellent", "Good", "Marginal", "Poor"]:
            if col not in pivot.columns:
                pivot[col] = 0
        pivot = pivot[["Excellent", "Good", "Marginal", "Poor"]]
        
        # Plot
        colors = [self.RATING_COLORS[r] for r in pivot.columns]
        pivot.plot(kind='barh', stacked=True, ax=ax, color=colors, legend=False)
        
        ax.set_xlabel("Count", fontsize=10)
        ax.set_ylabel("")
        ax.set_title("Rating Distribution", fontsize=12)
        
        # Legend
        handles = [Patch(color=self.RATING_COLORS[r], label=r) for r in pivot.columns]
        ax.legend(handles=handles, loc='lower right', fontsize=8)
    
    def _plot_parameter_importance(
        self,
        df: pd.DataFrame,
        metrics: List[str],
        ax: plt.Axes
    ) -> None:
        """Plot parameter importance ranking."""
        # Compute mean sensitivity (1 - corr) per variant
        param_sensitivity = {}
        
        for _, row in df.iterrows():
            vid = row.get("variant_id", "")
            if vid == "BASELINE" or not vid:
                continue
            
            sensitivities = []
            for metric in metrics:
                corr = row.get(f"{metric}_corr", np.nan)
                if not np.isnan(corr):
                    sensitivities.append(1 - corr)
            
            if sensitivities:
                param_sensitivity[vid] = np.mean(sensitivities)
        
        if not param_sensitivity:
            ax.text(0.5, 0.5, "No data", ha='center', va='center')
            ax.set_title("Parameter Importance")
            return
        
        # Sort by sensitivity
        sorted_params = sorted(param_sensitivity.items(), key=lambda x: x[1], reverse=True)
        sorted_params = sorted_params[:10]  # Top 10
        
        params, values = zip(*sorted_params)
        y_pos = range(len(params))
        
        # Color by sensitivity level
        colors = ['#dc3545' if v > 0.1 else '#fd7e14' if v > 0.05 else '#007bff' 
                  for v in values]
        
        ax.barh(y_pos, values, color=colors)
        ax.set_yticks(y_pos)
        ax.set_yticklabels([p.replace("V_", "")[:15] for p in params], fontsize=8)
        ax.set_xlabel("Sensitivity (1 - corr)", fontsize=10)
        ax.set_title("Parameter Importance", fontsize=12)
        ax.invert_yaxis()
        ax.axvline(x=0.05, color='gray', linestyle='--', alpha=0.5, linewidth=1)
    
    def _plot_metric_comparison(
        self,
        df: pd.DataFrame,
        metrics: List[str],
        ax: plt.Axes
    ) -> None:
        """Plot metric correlation comparison across variants."""
        variants = df[df["variant_id"] != "BASELINE"]["variant_id"].unique()
        if len(variants) == 0:
            ax.text(0.5, 0.5, "No variants", ha='center', va='center')
            return
        
        x = np.arange(len(variants))
        width = 0.8 / len(metrics)
        
        colors = plt.cm.Set2(np.linspace(0, 1, len(metrics)))
        
        for i, metric in enumerate(metrics):
            corr_col = f"{metric}_corr"
            if corr_col not in df.columns:
                continue
            
            y_values = []
            for vid in variants:
                val = df[df["variant_id"] == vid][corr_col].values
                y_values.append(float(val[0]) if len(val) > 0 else np.nan)
            
            ax.bar(x + i * width, y_values, width, label=metric[:12], 
                   color=colors[i], alpha=0.8)
        
        ax.set_xticks(x + width * (len(metrics) - 1) / 2)
        ax.set_xticklabels([v.replace("V_", "")[:10] for v in variants],
                          rotation=45, ha='right', fontsize=8)
        ax.set_ylabel("Correlation", fontsize=10)
        ax.set_title("Metric Comparison Across Variants", fontsize=12)
        ax.legend(loc='lower left', fontsize=8, ncol=len(metrics))
        ax.axhline(y=0.95, color='gray', linestyle='--', alpha=0.5, linewidth=1)
        ax.set_ylim(0.7, 1.02)
    
    def plot_single_metric_detail(
        self,
        summary_df: pd.DataFrame,
        metric: str,
        output_path: Optional[str] = None
    ) -> plt.Figure:
        """
        Generate detailed plot for a single metric.
        
        Args:
            summary_df: Sensitivity summary DataFrame
            metric: Metric name
            output_path: Optional save path
        
        Returns:
            matplotlib Figure
        """
        fig, axes = plt.subplots(1, 3, figsize=(15, 5))
        
        corr_col = f"{metric}_corr"
        mad_col = f"{metric}_mad"
        
        variants = summary_df[summary_df["variant_id"] != "BASELINE"]
        
        # 1. Correlation bar
        if corr_col in variants.columns:
            y = variants[corr_col].values
            x = range(len(y))
            colors = ['#28a745' if v >= 0.98 else '#007bff' if v >= 0.95 
                      else '#fd7e14' if v >= 0.90 else '#dc3545' for v in y]
            axes[0].bar(x, y, color=colors)
            axes[0].set_ylabel("Correlation")
            axes[0].set_title(f"{metric} Correlation")
            axes[0].axhline(y=0.95, color='gray', linestyle='--', alpha=0.5)
            axes[0].set_ylim(0.8, 1.02)
        
        # 2. MAD bar
        if mad_col in variants.columns:
            y = variants[mad_col].values
            axes[1].bar(range(len(y)), y, color='steelblue')
            axes[1].set_ylabel("MAD")
            axes[1].set_title(f"{metric} MAD")
        
        # 3. Scatter plot (corr vs mad)
        if corr_col in variants.columns and mad_col in variants.columns:
            corr = variants[corr_col].values
            mad = variants[mad_col].values
            colors = ['#28a745' if c >= 0.98 else '#007bff' if c >= 0.95 
                      else '#fd7e14' if c >= 0.90 else '#dc3545' for c in corr]
            axes[2].scatter(mad, corr, c=colors, s=60, alpha=0.7)
            axes[2].set_xlabel("MAD")
            axes[2].set_ylabel("Correlation")
            axes[2].set_title("Correlation vs MAD")
            axes[2].axhline(y=0.95, color='gray', linestyle='--', alpha=0.5)
        
        fig.suptitle(f"Sensitivity Detail: {metric}", fontsize=14, fontweight='bold')
        plt.tight_layout()
        
        if output_path:
            plt.savefig(output_path, dpi=self.dpi, bbox_inches='tight')
        
        return fig


def generate_sensitivity_dashboard(
    summary_df: pd.DataFrame,
    output_dir: str,
    metrics: List[str] = None,
    generate_detail_plots: bool = False
) -> None:
    """
    Convenience function to generate all sensitivity visualizations.
    
    Args:
        summary_df: Sensitivity summary DataFrame
        output_dir: Directory to save outputs
        metrics: Metrics to visualize
        generate_detail_plots: Generate per-metric detail plots
    """
    if not HAS_MATPLOTLIB:
        print("[sensitivity] matplotlib not available, skipping visualization")
        return
    
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    dashboard = SensitivityDashboard()
    
    # Main dashboard
    dashboard.plot_stability_dashboard(
        summary_df, metrics,
        output_path=str(output_dir / "sensitivity_dashboard.png")
    )
    plt.close()
    
    # Detail plots if requested
    if generate_detail_plots and metrics:
        for metric in metrics[:4]:
            try:
                dashboard.plot_single_metric_detail(
                    summary_df, metric,
                    output_path=str(output_dir / f"sensitivity_detail_{metric}.png")
                )
                plt.close()
            except Exception as e:
                print(f"[sensitivity] Warning: Could not generate detail plot for {metric}: {e}")
    
    print(f"[sensitivity] Visualizations saved to: {output_dir}")
