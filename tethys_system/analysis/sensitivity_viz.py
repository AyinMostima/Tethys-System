# tethys_system/analysis/sensitivity_viz.py
"""
Publication-Quality Sensitivity Analysis Visualization.

Generates Nature-standard figures for sensitivity analysis results.
All plots follow Nature publishing guidelines:
- Font: Arial/Helvetica, 7-8pt for labels
- Colors: Colorblind-safe palettes
- Resolution: 300 DPI minimum
- Format: PDF/SVG for vectors, PNG for raster

Usage:
    from tethys_system.analysis.sensitivity_viz import SensitivityVisualizer
    
    viz = SensitivityVisualizer(results_df, delta_df, ranking_df)
    viz.plot_all(output_dir="figures", format="pdf")
    
    # Or individual plots:
    viz.plot_tornado(output_path="tornado.pdf")
    viz.plot_heatmap(output_path="heatmap.pdf")
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class NatureStyle:
    """Nature journal figure style configuration.
    
    Note: Nature actually accepts both Arial/Helvetica (san-serif) and 
    Times New Roman (serif). This implementation defaults to Times New Roman
    with bold titles for publication-quality figures.
    
    References:
        - Nature Author Guidelines (2024)
        - Wong, B. (2011). Color blindness. Nature Methods.
    """
    
    # Font settings (Nature guidelines - Times New Roman for formal publications)
    font_family: str = "Times New Roman"
    font_family_fallback: str = "DejaVu Serif"  # Fallback for systems without TNR
    font_weight_title: str = "bold"
    font_weight_label: str = "normal"
    font_weight_tick: str = "normal"
    font_size_title: int = 10
    font_size_label: int = 8
    font_size_tick: int = 7
    font_size_legend: int = 7
    font_size_annotation: int = 6
    
    # Figure sizes (in inches, Nature single column = 89mm = 3.5in)
    fig_width_single: float = 3.5
    fig_width_double: float = 7.0
    fig_height_default: float = 3.0
    
    # Resolution
    dpi: int = 300
    
    # Colors (colorblind-safe palette based on Wong 2011)
    color_primary: str = "#0072B2"      # Blue
    color_secondary: str = "#D55E00"    # Vermillion
    color_tertiary: str = "#009E73"     # Bluish green
    color_quaternary: str = "#CC79A7"   # Reddish purple
    color_neutral: str = "#666666"      # Gray
    color_positive: str = "#009E73"     # Green (for positive effects)
    color_negative: str = "#D55E00"     # Red (for negative effects)
    
    # Colormap for heatmaps
    cmap_diverging: str = "RdBu_r"
    cmap_sequential: str = "viridis"
    
    # Line and marker settings
    linewidth: float = 1.0
    markersize: float = 4.0
    
    # Grid and spine settings
    grid_alpha: float = 0.3
    spine_width: float = 0.5



@dataclass
class PlotConfig:
    """Configuration for which plots to generate."""
    
    # Main plots
    tornado: bool = True           # Effect size tornado chart
    heatmap: bool = True           # Parameter correlation heatmap
    convergence: bool = True       # Bayesian optimization convergence
    scatter_matrix: bool = False   # Pairwise parameter scatter (expensive)
    violin: bool = True            # Violin plots for metric distributions
    
    # Secondary plots
    ranking_bar: bool = True       # Sensitivity ranking bar chart
    delta_scatter: bool = True     # Delta vs baseline scatter
    metric_comparison: bool = True # Multi-metric comparison
    
    # Output settings
    format: str = "pdf"            # "pdf", "svg", "png"
    transparent: bool = False      # Transparent background
    tight_layout: bool = True      # Use tight_layout


class SensitivityVisualizer:
    """
    Publication-quality visualization for sensitivity analysis.
    
    Generates figures following Nature journal guidelines.
    """
    
    def __init__(
        self,
        stats_df: Optional[pd.DataFrame] = None,
        delta_df: Optional[pd.DataFrame] = None,
        ranking_df: Optional[pd.DataFrame] = None,
        bayesian_results: Optional[pd.DataFrame] = None,
        style: Optional[NatureStyle] = None,
        config: Optional[PlotConfig] = None
    ):
        """
        Initialize visualizer with data and style configuration.
        
        Args:
            stats_df: Per-variant statistics from generate_report()
            delta_df: Delta vs baseline from generate_report()
            ranking_df: Sensitivity ranking from generate_report()
            bayesian_results: Bayesian optimization results (optional)
            style: NatureStyle configuration
            config: PlotConfig for which plots to generate
        """
        self.stats_df = stats_df
        self.delta_df = delta_df
        self.ranking_df = ranking_df
        self.bayesian_results = bayesian_results
        self.style = style or NatureStyle()
        self.config = config or PlotConfig()
        
        self._setup_matplotlib()
    
    def _setup_matplotlib(self):
        """Configure matplotlib with Nature-style settings (Times New Roman, bold titles)."""
        try:
            import matplotlib.pyplot as plt
            import matplotlib as mpl
            
            # Set font to serif (Times New Roman) for publication quality
            plt.rcParams['font.family'] = 'serif'
            plt.rcParams['font.serif'] = [self.style.font_family, self.style.font_family_fallback]
            
            # Font sizes
            plt.rcParams['font.size'] = self.style.font_size_label
            plt.rcParams['axes.titlesize'] = self.style.font_size_title
            plt.rcParams['axes.labelsize'] = self.style.font_size_label
            plt.rcParams['xtick.labelsize'] = self.style.font_size_tick
            plt.rcParams['ytick.labelsize'] = self.style.font_size_tick
            plt.rcParams['legend.fontsize'] = self.style.font_size_legend
            
            # Font weights (bold titles for publication)
            plt.rcParams['axes.titleweight'] = self.style.font_weight_title
            plt.rcParams['axes.labelweight'] = self.style.font_weight_label
            
            # Lines and markers
            plt.rcParams['lines.linewidth'] = self.style.linewidth
            plt.rcParams['lines.markersize'] = self.style.markersize
            
            # Spines
            plt.rcParams['axes.linewidth'] = self.style.spine_width
            
            # Grid
            plt.rcParams['grid.alpha'] = self.style.grid_alpha
            
            # Figure
            plt.rcParams['figure.dpi'] = self.style.dpi
            plt.rcParams['savefig.dpi'] = self.style.dpi
            plt.rcParams['savefig.bbox'] = 'tight'
            
            # Enable math text with serif font
            plt.rcParams['mathtext.fontset'] = 'stix'  # Serif math font
            
        except ImportError:
            print("[viz] matplotlib not available")
    
    def _save_figure(self, fig, output_path: str):
        """Save figure with proper settings."""
        import matplotlib.pyplot as plt
        
        if self.config.tight_layout:
            fig.tight_layout()
        
        fig.savefig(
            output_path,
            dpi=self.style.dpi,
            transparent=self.config.transparent,
            bbox_inches='tight',
            pad_inches=0.05
        )
        plt.close(fig)
        print(f"[viz] Saved: {output_path}")
    
    def plot_tornado(
        self, 
        output_path: Optional[str] = None,
        metric: str = "T_event_density",
        top_n: int = 15,
        title: Optional[str] = None
    ):
        """
        Generate tornado chart showing parameter effect sizes.
        
        This is the primary figure for sensitivity analysis in publications.
        
        Args:
            output_path: Path to save figure
            metric: Which metric to plot
            top_n: Show top N most sensitive parameters
            title: Custom title (default: auto-generated)
        """
        import matplotlib.pyplot as plt
        
        if self.delta_df is None:
            print("[viz] delta_df required for tornado plot")
            return
        
        # Filter for specific metric
        df = self.delta_df[self.delta_df["metric"] == metric].copy()
        if df.empty:
            print(f"[viz] No data for metric: {metric}")
            return
        
        # Sort by absolute effect size
        df = df.dropna(subset=["effect_size"])
        df["abs_effect"] = df["effect_size"].abs()
        df = df.sort_values("abs_effect", ascending=True).tail(top_n)
        
        # Create figure
        fig, ax = plt.subplots(figsize=(self.style.fig_width_single, 
                                        max(2.5, 0.25 * len(df))))
        
        # Color based on direction
        colors = [self.style.color_positive if d > 0 else self.style.color_negative 
                  for d in df["delta_abs"]]
        
        # Horizontal bars
        y_pos = np.arange(len(df))
        bars = ax.barh(y_pos, df["effect_size"], color=colors, alpha=0.8, height=0.7)
        
        # Labels
        ax.set_yticks(y_pos)
        # Shorten variant names
        short_names = [v.replace("V_", "").replace("_", " ")[:30] for v in df["variant"]]
        ax.set_yticklabels(short_names, fontsize=self.style.font_size_tick)
        
        ax.set_xlabel("Effect Size (|Δ|/σ)", fontsize=self.style.font_size_label)
        ax.axvline(x=0, color='black', linewidth=0.5)
        
        # Title
        if title is None:
            title = f"Parameter Sensitivity: {metric}"
        ax.set_title(title, fontsize=self.style.font_size_title, fontweight='bold')
        
        # Add effect size annotations
        for bar, effect in zip(bars, df["effect_size"]):
            width = bar.get_width()
            x_pos = width + 0.02 if width >= 0 else width - 0.02
            ha = 'left' if width >= 0 else 'right'
            ax.annotate(f'{effect:.2f}',
                       xy=(x_pos, bar.get_y() + bar.get_height()/2),
                       ha=ha, va='center',
                       fontsize=self.style.font_size_annotation)
        
        # Clean up
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        
        if output_path:
            self._save_figure(fig, output_path)
        return fig
    
    def plot_heatmap(
        self,
        output_path: Optional[str] = None,
        metrics: Optional[List[str]] = None,
        title: Optional[str] = None
    ):
        """
        Generate heatmap of effect sizes across parameters and metrics.
        
        Args:
            output_path: Path to save figure
            metrics: List of metrics to include (default: all H and T)
            title: Custom title
        """
        import matplotlib.pyplot as plt
        import matplotlib.colors as mcolors
        
        if self.delta_df is None:
            print("[viz] delta_df required for heatmap")
            return
        
        # Select metrics
        if metrics is None:
            metrics = [m for m in self.delta_df["metric"].unique() 
                      if m.startswith("T_") or m.startswith("H_") or m.startswith("F12_")]
            metrics = metrics[:10]  # Limit to 10 metrics
        
        # Pivot to matrix
        pivot_data = []
        variants = self.delta_df["variant"].unique()
        variants = [v for v in variants if v != "BASELINE"][:15]  # Top 15 variants
        
        for metric in metrics:
            metric_data = self.delta_df[self.delta_df["metric"] == metric]
            row = {"metric": metric}
            for variant in variants:
                var_data = metric_data[metric_data["variant"] == variant]
                if not var_data.empty:
                    row[variant] = var_data["effect_size"].values[0]
                else:
                    row[variant] = np.nan
            pivot_data.append(row)
        
        pivot_df = pd.DataFrame(pivot_data).set_index("metric")
        
        # Create heatmap
        fig, ax = plt.subplots(figsize=(self.style.fig_width_double, 
                                        max(2, 0.3 * len(metrics))))
        
        # Determine color scale
        vmax = np.nanmax(np.abs(pivot_df.values))
        vmax = max(vmax, 0.1)
        
        # Plot heatmap
        im = ax.imshow(pivot_df.values, cmap=self.style.cmap_diverging,
                       aspect='auto', vmin=-vmax, vmax=vmax)
        
        # Labels
        ax.set_xticks(np.arange(len(variants)))
        short_variants = [v.replace("V_", "")[:15] for v in variants]
        ax.set_xticklabels(short_variants, rotation=45, ha='right',
                          fontsize=self.style.font_size_tick)
        
        ax.set_yticks(np.arange(len(metrics)))
        ax.set_yticklabels(metrics, fontsize=self.style.font_size_tick)
        
        # Colorbar
        cbar = plt.colorbar(im, ax=ax, shrink=0.8)
        cbar.set_label("Effect Size", fontsize=self.style.font_size_label)
        
        # Title
        if title is None:
            title = "Parameter Sensitivity Heatmap"
        ax.set_title(title, fontsize=self.style.font_size_title, fontweight='bold')
        
        if output_path:
            self._save_figure(fig, output_path)
        return fig
    
    def plot_violin(
        self,
        output_path: Optional[str] = None,
        metrics: Optional[List[str]] = None,
        title: Optional[str] = None
    ):
        """
        Generate violin plots showing metric distributions across variants.
        
        Args:
            output_path: Path to save figure
            metrics: List of metrics to plot
            title: Custom title
        """
        import matplotlib.pyplot as plt
        
        if self.stats_df is None:
            print("[viz] stats_df required for violin plot")
            return
        
        if metrics is None:
            metrics = ["T_event_density", "F12_5_raw", "H_delta_norm"]
        
        n_metrics = len(metrics)
        fig, axes = plt.subplots(1, n_metrics, 
                                 figsize=(self.style.fig_width_single * n_metrics, 
                                         self.style.fig_height_default))
        if n_metrics == 1:
            axes = [axes]
        
        for ax, metric in zip(axes, metrics):
            metric_data = self.stats_df[self.stats_df["metric"] == metric]
            if metric_data.empty:
                continue
            
            # Get means per variant
            variants = metric_data["variant"].unique()[:10]
            data = [metric_data[metric_data["variant"] == v]["mean"].values 
                   for v in variants]
            
            # Create violin
            parts = ax.violinplot([d for d in data if len(d) > 0], 
                                 showmeans=True, showextrema=True)
            
            # Style violins
            for pc in parts.get('bodies', []):
                pc.set_facecolor(self.style.color_primary)
                pc.set_alpha(0.7)
            
            ax.set_xlabel("Variant", fontsize=self.style.font_size_label)
            ax.set_ylabel(metric, fontsize=self.style.font_size_label)
            ax.set_title(metric.replace("_", " "), fontsize=self.style.font_size_title)
        
        if title:
            fig.suptitle(title, fontsize=self.style.font_size_title + 2, fontweight='bold')
        
        if output_path:
            self._save_figure(fig, output_path)
        return fig
    
    def plot_ranking_bar(
        self,
        output_path: Optional[str] = None,
        metric: str = "T_event_density",
        top_n: int = 10,
        title: Optional[str] = None
    ):
        """
        Generate bar chart of sensitivity ranking.
        
        Args:
            output_path: Path to save figure
            metric: Which metric to rank
            top_n: Number of top parameters
            title: Custom title
        """
        import matplotlib.pyplot as plt
        
        if self.ranking_df is None:
            print("[viz] ranking_df required for ranking bar plot")
            return
        
        # Filter and sort
        df = self.ranking_df[self.ranking_df["metric"] == metric].copy()
        df = df.sort_values("effect_size", ascending=False).head(top_n)
        
        fig, ax = plt.subplots(figsize=(self.style.fig_width_single, 
                                        self.style.fig_height_default))
        
        x = np.arange(len(df))
        bars = ax.bar(x, df["effect_size"], color=self.style.color_primary, alpha=0.8)
        
        # Labels
        short_names = [v.replace("V_", "").replace("_", "\n")[:20] for v in df["variant"]]
        ax.set_xticks(x)
        ax.set_xticklabels(short_names, rotation=45, ha='right',
                          fontsize=self.style.font_size_tick)
        ax.set_ylabel("Effect Size", fontsize=self.style.font_size_label)
        
        if title is None:
            title = f"Top {top_n} Sensitive Parameters: {metric}"
        ax.set_title(title, fontsize=self.style.font_size_title, fontweight='bold')
        
        # Clean up
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        
        if output_path:
            self._save_figure(fig, output_path)
        return fig
    
    def plot_bayesian_convergence(
        self,
        output_path: Optional[str] = None,
        title: Optional[str] = None
    ):
        """
        Plot convergence curve for Bayesian optimization.
        
        Args:
            output_path: Path to save figure
            title: Custom title
        """
        import matplotlib.pyplot as plt
        
        if self.bayesian_results is None:
            print("[viz] bayesian_results required for convergence plot")
            return
        
        fig, ax = plt.subplots(figsize=(self.style.fig_width_single, 
                                        self.style.fig_height_default))
        
        objectives = self.bayesian_results["objective_value"].values
        n = len(objectives)
        
        # Compute running minimum
        running_min = np.minimum.accumulate(objectives)
        
        # Plot
        ax.plot(range(1, n+1), objectives, 'o', 
               color=self.style.color_neutral, alpha=0.5, 
               markersize=3, label='Evaluations')
        ax.plot(range(1, n+1), running_min, '-', 
               color=self.style.color_primary, linewidth=2, 
               label='Best so far')
        
        ax.set_xlabel("Iteration", fontsize=self.style.font_size_label)
        ax.set_ylabel("Objective Value", fontsize=self.style.font_size_label)
        
        if title is None:
            title = "Bayesian Optimization Convergence"
        ax.set_title(title, fontsize=self.style.font_size_title, fontweight='bold')
        
        ax.legend(fontsize=self.style.font_size_legend, frameon=False)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        
        if output_path:
            self._save_figure(fig, output_path)
        return fig
    
    def plot_all(
        self,
        output_dir: str,
        prefix: str = "sensitivity",
        metrics: Optional[List[str]] = None
    ):
        """
        Generate all configured plots.
        
        Args:
            output_dir: Directory to save figures
            prefix: Filename prefix
            metrics: List of metrics for multi-metric plots
        """
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        
        fmt = self.config.format
        
        if metrics is None:
            metrics = ["T_event_density", "F12_5_raw"]
        
        # Generate enabled plots
        if self.config.tornado:
            for metric in metrics:
                self.plot_tornado(
                    output_path=str(out_path / f"{prefix}_tornado_{metric}.{fmt}"),
                    metric=metric
                )
        
        if self.config.heatmap:
            self.plot_heatmap(
                output_path=str(out_path / f"{prefix}_heatmap.{fmt}")
            )
        
        if self.config.violin:
            self.plot_violin(
                output_path=str(out_path / f"{prefix}_violin.{fmt}"),
                metrics=metrics
            )
        
        if self.config.ranking_bar:
            for metric in metrics:
                self.plot_ranking_bar(
                    output_path=str(out_path / f"{prefix}_ranking_{metric}.{fmt}"),
                    metric=metric
                )
        
        if self.config.convergence and self.bayesian_results is not None:
            self.plot_bayesian_convergence(
                output_path=str(out_path / f"{prefix}_convergence.{fmt}")
            )
        
        print(f"[viz] All plots saved to: {output_dir}")


def create_nature_visualizer(
    report_results: Dict[str, pd.DataFrame],
    bayesian_results: Optional[pd.DataFrame] = None,
    **plot_options
) -> SensitivityVisualizer:
    """
    Convenience function to create a Nature-style visualizer.
    
    Args:
        report_results: Output from generate_report()
        bayesian_results: Optional Bayesian optimization results
        **plot_options: Override PlotConfig options
    
    Returns:
        Configured SensitivityVisualizer
    """
    config = PlotConfig(**plot_options)
    
    return SensitivityVisualizer(
        stats_df=report_results.get("stats"),
        delta_df=report_results.get("delta"),
        ranking_df=report_results.get("ranking"),
        bayesian_results=bayesian_results,
        config=config
    )
