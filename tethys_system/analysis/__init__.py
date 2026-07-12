"""
Tethys System Analysis Package

Contains analysis tools for sensitivity analysis, robustness testing,
and H-T collinearity validation.
"""
from tethys_system.analysis.sensitivity_runner import run_sensitivity
from tethys_system.analysis.sensitivity_report import generate_report, summarize_for_publication
from tethys_system.analysis.bayesian_sensitivity import (
    run_bayesian_sensitivity, 
    ParameterSpace,
    plot_convergence,
    plot_objective_vs_parameters
)
from tethys_system.analysis.sensitivity_viz import (
    SensitivityVisualizer,
    NatureStyle,
    PlotConfig,
    create_nature_visualizer
)
from tethys_system.analysis.collinearity_audit import (
    compute_ht_correlation,
    ht_cross_validation,
    plot_ht_scatter,
    generate_collinearity_report,
    CollinearityResults
)
# Unified sensitivity modules
from tethys_system.analysis.sensitivity_computer import (
    UnifiedMetricsComputer,
    VariantConfigBuilder,
    get_analyzer_classes_from_config,
    create_shared_computer,
    ANALYZER_NAME_MAP,
)
from tethys_system.analysis.index_registry import (
    INDEX_CATEGORIES,
    get_indices_by_config,
    get_category_for_index,
    get_all_indices
)
from tethys_system.analysis.parameter_registry import (
    PARAMETER_REGISTRY,
    get_parameter_spec,
    get_all_parameters,
    validate_parameter_value
)
from tethys_system.analysis.sensitivity_validator import (
    validate_sensitivity_config,
    check_and_warn
)
# P2-P3 modules: ML sensitivity, DTW, ratings, visualization
from tethys_system.analysis.ml_sensitivity import (
    compute_birdnet_sensitivity_metrics,
    compute_yamnet_sensitivity_metrics,
    compute_ml_sensitivity_summary
)
from tethys_system.analysis.time_series_utils import (
    dtw_distance,
    dtw_distance_fast,
    compare_time_series_dtw,
    compare_time_series,
    compare_time_series_batch,
    compute_event_timing_similarity
)
from tethys_system.analysis.sensitivity_rating import (
    StabilityRater,
    rate_sensitivity_results
)
from tethys_system.analysis.sensitivity_dashboard import (
    SensitivityDashboard,
    generate_sensitivity_dashboard
)

__all__ = [
    "run_sensitivity", 
    "generate_report", 
    "summarize_for_publication",
    "run_bayesian_sensitivity",
    "ParameterSpace",
    "plot_convergence",
    "plot_objective_vs_parameters",
    "SensitivityVisualizer",
    "NatureStyle",
    "PlotConfig",
    "create_nature_visualizer",
    # Collinearity audit
    "compute_ht_correlation",
    "ht_cross_validation",
    "plot_ht_scatter",
    "generate_collinearity_report",
    "CollinearityResults",
    # Unified sensitivity
    "UnifiedMetricsComputer",
    "VariantConfigBuilder",
    "get_analyzer_classes_from_config",
    "create_shared_computer",
    "ANALYZER_NAME_MAP",
    "INDEX_CATEGORIES",
    "get_indices_by_config",
    "get_category_for_index",
    "get_all_indices",
    "PARAMETER_REGISTRY",
    "get_parameter_spec",
    "get_all_parameters",
    "validate_parameter_value",
    "validate_sensitivity_config",
    "check_and_warn",
    # ML sensitivity (P2)
    "compute_birdnet_sensitivity_metrics",
    "compute_yamnet_sensitivity_metrics",
    "compute_ml_sensitivity_summary",
    # Time series DTW (P2)
    "dtw_distance",
    "dtw_distance_fast",
    "compare_time_series_dtw",
    "compare_time_series",
    "compare_time_series_batch",
    "compute_event_timing_similarity",
    # Stability rating (P2)
    "StabilityRater",
    "rate_sensitivity_results",
    # Dashboard (P3)
    "SensitivityDashboard",
    "generate_sensitivity_dashboard",
]



