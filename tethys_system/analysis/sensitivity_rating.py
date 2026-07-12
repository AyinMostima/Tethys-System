# tethys_system/analysis/sensitivity_rating.py
"""
Stability Rating System for Sensitivity Analysis

Automatically evaluates the stability of each parameter variant
and assigns ratings: Excellent / Good / Marginal / Poor.

References:
    - Saltelli, A. et al. (2008). Global Sensitivity Analysis.
    - Morris, M.D. (1991). Factorial sampling plans for preliminary 
      computational experiments.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class RatingThresholds:
    """Thresholds for stability rating."""
    min_corr: float
    max_mad_ratio: float
    color: str
    description: str


class StabilityRater:
    """
    Evaluate sensitivity analysis result stability.
    
    Rating Criteria:
        - Excellent: corr >= 0.98 AND mad_ratio < 0.05
        - Good: corr >= 0.95 AND mad_ratio < 0.10
        - Marginal: corr >= 0.90 OR mad_ratio < 0.15
        - Poor: everything else
    """
    
    # Rating definitions
    RATINGS: Dict[str, RatingThresholds] = {
        "Excellent": RatingThresholds(
            min_corr=0.98, max_mad_ratio=0.05, color="#28a745",
            description="Highly stable, negligible parameter sensitivity"
        ),
        "Good": RatingThresholds(
            min_corr=0.95, max_mad_ratio=0.10, color="#007bff",
            description="Stable, minor parameter sensitivity"
        ),
        "Marginal": RatingThresholds(
            min_corr=0.90, max_mad_ratio=0.15, color="#fd7e14",
            description="Moderately stable, noticeable sensitivity"
        ),
        "Poor": RatingThresholds(
            min_corr=0.0, max_mad_ratio=float('inf'), color="#dc3545",
            description="Unstable, high parameter sensitivity"
        ),
    }
    
    @classmethod
    def rate_variant(
        cls,
        corr: float,
        mad: float,
        baseline_mean: float = 1.0,
        baseline_std: float = None
    ) -> str:
        """
        Evaluate a single variant's stability.
        
        Args:
            corr: Correlation with baseline
            mad: Median Absolute Deviation
            baseline_mean: Baseline metric mean (for MAD ratio)
            baseline_std: Baseline metric std (alternative normalization)
        
        Returns:
            Rating: "Excellent", "Good", "Marginal", or "Poor"
        """
        # Handle NaN
        if np.isnan(corr):
            return "Unknown"
        
        # Compute MAD ratio
        # Use std if available, otherwise mean
        if baseline_std is not None and baseline_std > 0:
            mad_ratio = mad / baseline_std
        elif baseline_mean > 1e-10:
            mad_ratio = mad / abs(baseline_mean)
        else:
            mad_ratio = mad  # Use absolute MAD if mean is near zero
        
        # Rate by thresholds (check in order)
        if corr >= 0.98 and mad_ratio < 0.05:
            return "Excellent"
        elif corr >= 0.95 and mad_ratio < 0.10:
            return "Good"
        elif corr >= 0.90 or mad_ratio < 0.15:
            return "Marginal"
        else:
            return "Poor"
    
    @classmethod
    def rate_dataframe(
        cls,
        summary_df: pd.DataFrame,
        metrics: List[str] = None,
        baseline_means: Dict[str, float] = None
    ) -> pd.DataFrame:
        """
        Rate all variants in a DataFrame for specified metrics.
        
        Args:
            summary_df: Sensitivity summary DataFrame with _corr and _mad columns
            metrics: List of metric names to rate (without _corr suffix)
            baseline_means: Optional dict of baseline means for each metric
        
        Returns:
            DataFrame with added rating columns
        """
        result_df = summary_df.copy()
        
        if metrics is None:
            # Auto-detect metrics from _corr columns
            metrics = [
                col.replace("_corr", "") 
                for col in summary_df.columns 
                if col.endswith("_corr")
            ]
        
        if baseline_means is None:
            baseline_means = {}
        
        for metric in metrics:
            corr_col = f"{metric}_corr"
            mad_col = f"{metric}_mad"
            rating_col = f"{metric}_rating"
            
            if corr_col not in summary_df.columns:
                continue
            if mad_col not in summary_df.columns:
                # Use corr only
                result_df[rating_col] = summary_df[corr_col].apply(
                    lambda c: cls._rate_corr_only(c)
                )
                continue
            
            # Get baseline mean
            baseline_mean = baseline_means.get(metric, 1.0)
            
            ratings = []
            for _, row in summary_df.iterrows():
                corr = row[corr_col]
                mad = row[mad_col]
                rating = cls.rate_variant(corr, mad, baseline_mean)
                ratings.append(rating)
            
            result_df[rating_col] = ratings
        
        return result_df
    
    @classmethod
    def _rate_corr_only(cls, corr: float) -> str:
        """Rate using correlation only."""
        if np.isnan(corr):
            return "Unknown"
        if corr >= 0.98:
            return "Excellent"
        elif corr >= 0.95:
            return "Good"
        elif corr >= 0.90:
            return "Marginal"
        else:
            return "Poor"
    
    @classmethod
    def get_rating_color(cls, rating: str) -> str:
        """Get color code for a rating."""
        if rating in cls.RATINGS:
            return cls.RATINGS[rating].color
        return "#6c757d"  # Gray for unknown
    
    @classmethod
    def get_rating_description(cls, rating: str) -> str:
        """Get description for a rating."""
        if rating in cls.RATINGS:
            return cls.RATINGS[rating].description
        return "Unable to determine stability"
    
    @classmethod
    def generate_rating_summary(
        cls,
        summary_df: pd.DataFrame,
        metrics: List[str] = None
    ) -> Dict[str, Dict[str, int]]:
        """
        Generate rating distribution summary.
        
        Args:
            summary_df: DataFrame with rating columns
            metrics: Metrics to summarize
        
        Returns:
            Nested dict: {metric: {rating: count}}
        """
        if metrics is None:
            metrics = [
                col.replace("_rating", "") 
                for col in summary_df.columns 
                if col.endswith("_rating")
            ]
        
        summary = {}
        for metric in metrics:
            rating_col = f"{metric}_rating"
            if rating_col not in summary_df.columns:
                continue
            
            value_counts = summary_df[rating_col].value_counts()
            summary[metric] = {
                "Excellent": int(value_counts.get("Excellent", 0)),
                "Good": int(value_counts.get("Good", 0)),
                "Marginal": int(value_counts.get("Marginal", 0)),
                "Poor": int(value_counts.get("Poor", 0)),
                "Unknown": int(value_counts.get("Unknown", 0)),
            }
        
        return summary
    
    @classmethod
    def get_overall_rating(cls, rating_summary: Dict[str, Dict[str, int]]) -> str:
        """
        Compute overall rating across all metrics.
        
        Uses weighted scoring:
            Excellent=4, Good=3, Marginal=2, Poor=1, Unknown=0
        
        Returns:
            Overall rating string
        """
        weights = {"Excellent": 4, "Good": 3, "Marginal": 2, "Poor": 1, "Unknown": 0}
        
        total_score = 0
        total_count = 0
        
        for metric, ratings in rating_summary.items():
            for rating, count in ratings.items():
                if rating != "Unknown":
                    total_score += weights.get(rating, 0) * count
                    total_count += count
        
        if total_count == 0:
            return "Unknown"
        
        avg_score = total_score / total_count
        
        if avg_score >= 3.5:
            return "Excellent"
        elif avg_score >= 2.5:
            return "Good"
        elif avg_score >= 1.5:
            return "Marginal"
        else:
            return "Poor"
    
    @classmethod
    def format_rating_report(
        cls,
        rating_summary: Dict[str, Dict[str, int]],
        format_type: str = "text"
    ) -> str:
        """
        Format rating summary as human-readable report.
        
        Args:
            rating_summary: Output from generate_rating_summary
            format_type: "text" or "markdown"
        
        Returns:
            Formatted string
        """
        if format_type == "markdown":
            lines = ["## Stability Rating Summary\n"]
            lines.append("| Metric | Excellent | Good | Marginal | Poor |")
            lines.append("|--------|-----------|------|----------|------|")
            
            for metric, ratings in rating_summary.items():
                line = f"| {metric} | {ratings['Excellent']} | {ratings['Good']} | {ratings['Marginal']} | {ratings['Poor']} |"
                lines.append(line)
            
            overall = cls.get_overall_rating(rating_summary)
            lines.append(f"\n**Overall Rating: {overall}**")
            
            return "\n".join(lines)
        
        else:  # text
            lines = ["Stability Rating Summary"]
            lines.append("=" * 50)
            
            for metric, ratings in rating_summary.items():
                lines.append(f"\n{metric}:")
                for rating, count in ratings.items():
                    if count > 0:
                        lines.append(f"  {rating}: {count}")
            
            overall = cls.get_overall_rating(rating_summary)
            lines.append(f"\nOverall Rating: {overall}")
            
            return "\n".join(lines)


def rate_sensitivity_results(
    summary_df: pd.DataFrame,
    primary_metrics: List[str] = None,
    output_format: str = "dataframe"
) -> Tuple[pd.DataFrame, str]:
    """
    Convenience function to rate sensitivity results.
    
    Args:
        summary_df: Sensitivity summary DataFrame
        primary_metrics: Metrics to rate (None = auto-detect)
        output_format: "dataframe" or "markdown"
    
    Returns:
        Tuple of (rated DataFrame, report string)
    """
    if primary_metrics is None:
        primary_metrics = ["T_event_density", "F12_5_raw", "NDSI", "ACI"]
    
    # Rate
    rated_df = StabilityRater.rate_dataframe(summary_df, primary_metrics)
    
    # Generate summary
    rating_summary = StabilityRater.generate_rating_summary(rated_df, primary_metrics)
    
    # Format report
    if output_format == "markdown":
        report = StabilityRater.format_rating_report(rating_summary, "markdown")
    else:
        report = StabilityRater.format_rating_report(rating_summary, "text")
    
    return rated_df, report
