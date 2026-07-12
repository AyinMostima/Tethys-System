# examples/run_comprehensive_tests.py
"""
Tethys System - Comprehensive Test Suite with Actual Output

MASTER test script that validates ALL system functionality and generates
actual output files in the output/comprehensive_test directory.

Output includes:
- DTW comparison results (CSV)
- Stability rating summary (CSV + Markdown)
- Global sensitivity plots (PNG)
- Fourier balance visualization (PNG)

Usage:
    conda run -n tethys-env python examples/run_comprehensive_tests.py
"""
import sys
import time
import warnings
from pathlib import Path
from typing import List, Tuple

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

SCRIPT_DIR = Path(__file__).parent
OUTPUT_DIR = SCRIPT_DIR / "output" / "comprehensive_test"


def setup_config():
    """Setup configuration."""
    from tethys_system.utils.config import set_config_path
    config_path = SCRIPT_DIR / "config.json"
    set_config_path(str(config_path))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[INFO] Output directory: {OUTPUT_DIR}")


def run_test(name: str, func) -> Tuple[bool, str, float]:
    """Run a single test and return result."""
    start = time.time()
    try:
        result = func()
        duration = time.time() - start
        return True, "PASSED" if result is None else str(result), duration
    except Exception as e:
        duration = time.time() - start
        import traceback
        traceback.print_exc()
        return False, f"FAILED: {e}", duration


# =============================================================================
# SECTION 1: Core Imports
# =============================================================================

def test_core_imports():
    """Test core module imports."""
    print("[1.1] Core imports...")
    from tethys_system.pipeline.orchestrator import Orchestrator
    from tethys_system.utils.config import get_config
    from tethys_system.analyzer.acoustic import AcousticAnalyzer
    from tethys_system.analyzer.harmonic_topology_analyzer import HarmonicTopologyAnalyzer
    from tethys_system.analyzer.eventfulness_analyzer import EventfulnessAnalyzer
    print("      OK: All core imports")


def test_analysis_imports():
    """Test analysis module imports."""
    print("[1.2] Analysis imports...")
    from tethys_system.analysis import (
        run_sensitivity,
        UnifiedMetricsComputer,
        VariantConfigBuilder,
        PARAMETER_REGISTRY,
        INDEX_CATEGORIES,
        StabilityRater,
        dtw_distance,
        compute_birdnet_sensitivity_metrics,
        SensitivityDashboard,
        generate_sensitivity_dashboard
    )
    print("      OK: All analysis imports")


# =============================================================================
# SECTION 2: Parameter and Index Registry
# =============================================================================

def test_parameter_registry():
    """Test parameter registry."""
    print("[2.1] Parameter registry...")
    from tethys_system.analysis import PARAMETER_REGISTRY, validate_parameter_value
    
    assert len(PARAMETER_REGISTRY) >= 9, "Need at least 9 analyzers"
    assert validate_parameter_value("acoustic", "spectrogram.nperseg", 1024)
    print(f"      OK: {len(PARAMETER_REGISTRY)} analyzers registered")


def test_index_registry():
    """Test index registry."""
    print("[2.2] Index registry...")
    from tethys_system.analysis import INDEX_CATEGORIES, get_all_indices
    
    all_idx = get_all_indices()
    assert len(INDEX_CATEGORIES) >= 16
    assert len(all_idx) >= 50
    print(f"      OK: {len(INDEX_CATEGORIES)} categories, {len(all_idx)} indices")


# =============================================================================
# SECTION 3: Sensitivity Analysis Features with Output
# =============================================================================

def test_dtw_with_output():
    """Test DTW implementation and generate output."""
    print("[3.1] DTW time series comparison...")
    import numpy as np
    import pandas as pd
    from tethys_system.analysis import dtw_distance, dtw_distance_fast, compare_time_series
    
    # Test data
    x = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    y = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 11])
    z = np.array([2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
    
    # Compute comparisons
    results = []
    for name, arr in [("baseline", x), ("variant_1", y), ("variant_2", z)]:
        metrics = compare_time_series(x, arr, method="all")
        metrics["series_name"] = name
        results.append(metrics)
    
    # Save output
    df = pd.DataFrame(results)
    output_path = OUTPUT_DIR / "dtw_comparison_results.csv"
    df.to_csv(output_path, index=False)
    print(f"      Saved: {output_path.name}")
    print("      OK: DTW comparison with CSV output")


def test_ml_sensitivity():
    """Test ML sensitivity metrics."""
    print("[3.2] ML sensitivity metrics (BirdNET/YAMNet)...")
    import pandas as pd
    from tethys_system.analysis import compute_birdnet_sensitivity_metrics, compute_yamnet_sensitivity_metrics
    
    # Test data
    baseline = {"bird_1": "Robin", "bird_2": "Sparrow", "bird_3": "Crow", "confidence_1": 0.9}
    variants = [
        ("variant_1", {"bird_1": "Robin", "bird_2": "Crow", "bird_3": "Jay", "confidence_1": 0.85}),
        ("variant_2", {"bird_1": "Sparrow", "bird_2": "Crow", "bird_3": "Wren", "confidence_1": 0.75}),
    ]
    
    results = []
    for name, var in variants:
        metrics = compute_birdnet_sensitivity_metrics(baseline, var)
        metrics["variant"] = name
        results.append(metrics)
    
    df = pd.DataFrame(results)
    output_path = OUTPUT_DIR / "ml_sensitivity_results.csv"
    df.to_csv(output_path, index=False)
    print(f"      Saved: {output_path.name}")
    print("      OK: ML sensitivity with CSV output")


def test_stability_rating_with_output():
    """Test stability rating system with output."""
    print("[3.3] Stability rating system...")
    import pandas as pd
    from tethys_system.analysis import StabilityRater
    
    # Create test data
    df = pd.DataFrame({
        "variant_id": ["BASELINE", "V1_nperseg_512", "V2_nperseg_2048", "V3_noverlap_0.25", "V4_noverlap_0.75"],
        "T_corr": [1.0, 0.99, 0.96, 0.91, 0.85],
        "T_mad": [0.0, 0.01, 0.04, 0.08, 0.15],
        "H_corr": [1.0, 0.98, 0.95, 0.92, 0.88],
        "H_mad": [0.0, 0.02, 0.05, 0.10, 0.18],
    })
    
    # Rate
    rated = StabilityRater.rate_dataframe(df, ["T", "H"])
    
    # Summary
    summary = StabilityRater.generate_rating_summary(rated, ["T", "H"])
    report = StabilityRater.format_rating_report(summary, "markdown")
    
    # Save outputs
    rated_path = OUTPUT_DIR / "stability_rating_results.csv"
    rated.to_csv(rated_path, index=False)
    print(f"      Saved: {rated_path.name}")
    
    report_path = OUTPUT_DIR / "stability_rating_summary.md"
    report_path.write_text(report)
    print(f"      Saved: {report_path.name}")
    
    print("      OK: Stability rating with CSV and Markdown output")


def test_unified_computer():
    """Test unified metrics computer."""
    print("[3.4] Unified metrics computer...")
    from tethys_system.analysis import VariantConfigBuilder
    
    class MockCfg:
        value = 1
    
    builder = VariantConfigBuilder(MockCfg())
    variant = builder.build_variant({"value": 2})
    assert variant.value == 2
    print("      OK: VariantConfigBuilder")


# =============================================================================
# SECTION 4: Visualization Tests with Actual Plots
# =============================================================================

def test_sensitivity_dashboard_with_output():
    """Test sensitivity dashboard with actual plot output."""
    print("[4.1] Sensitivity dashboard...")
    import pandas as pd
    
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        from tethys_system.analysis import StabilityRater
        
        # Create rich test data
        df = pd.DataFrame({
            "variant_id": ["BASELINE", "V1", "V2", "V3", "V4", "V5"],
            "T_corr": [1.0, 0.99, 0.96, 0.92, 0.88, 0.75],
            "T_mad": [0.0, 0.01, 0.04, 0.08, 0.12, 0.25],
            "H_corr": [1.0, 0.98, 0.95, 0.90, 0.85, 0.70],
            "H_mad": [0.0, 0.02, 0.05, 0.10, 0.15, 0.30],
        })
        rated = StabilityRater.rate_dataframe(df, ["T", "H"])
        
        # Create dashboard plot
        fig, axes = plt.subplots(1, 3, figsize=(15, 5))
        
        # Plot 1: Correlation bar
        ax1 = axes[0]
        variants = rated["variant_id"].values[1:]
        x = range(len(variants))
        ax1.bar(x, rated["T_corr"].values[1:], width=0.4, label="T", color="steelblue")
        ax1.bar([i+0.4 for i in x], rated["H_corr"].values[1:], width=0.4, label="H", color="coral")
        ax1.set_xticks([i+0.2 for i in x])
        ax1.set_xticklabels(variants, rotation=45, ha="right")
        ax1.set_ylabel("Correlation with Baseline")
        ax1.set_title("Parameter Sensitivity: Correlation")
        ax1.axhline(0.95, color="gray", linestyle="--", alpha=0.5)
        ax1.legend()
        ax1.set_ylim(0.6, 1.02)
        
        # Plot 2: Rating distribution
        ax2 = axes[1]
        colors = {"Excellent": "#28a745", "Good": "#007bff", "Marginal": "#fd7e14", "Poor": "#dc3545"}
        t_counts = rated["T_rating"].value_counts()
        h_counts = rated["H_rating"].value_counts()
        x = range(4)
        labels = ["Excellent", "Good", "Marginal", "Poor"]
        t_vals = [t_counts.get(l, 0) for l in labels]
        h_vals = [h_counts.get(l, 0) for l in labels]
        ax2.bar([i-0.2 for i in x], t_vals, width=0.4, label="T", color="steelblue")
        ax2.bar([i+0.2 for i in x], h_vals, width=0.4, label="H", color="coral")
        ax2.set_xticks(x)
        ax2.set_xticklabels(labels)
        ax2.set_ylabel("Count")
        ax2.set_title("Rating Distribution")
        ax2.legend()
        
        # Plot 3: MAD comparison
        ax3 = axes[2]
        ax3.scatter(rated["T_mad"], rated["H_mad"], 
                   c=[colors.get(r, "gray") for r in rated["T_rating"]], s=100, alpha=0.7)
        ax3.set_xlabel("T MAD")
        ax3.set_ylabel("H MAD")
        ax3.set_title("MAD Comparison")
        
        plt.tight_layout()
        plot_path = OUTPUT_DIR / "sensitivity_dashboard.png"
        plt.savefig(plot_path, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"      Saved: {plot_path.name}")
        print("      OK: Dashboard plot generated")
        
    except ImportError as e:
        print(f"      SKIP: matplotlib not available - {e}")


def test_global_sensitivity_with_output():
    """Test global sensitivity with actual plot output."""
    print("[4.2] Global sensitivity (Sobol/Morris) with plots...")
    
    try:
        import numpy as np
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        from tethys_system.analysis.global_sensitivity import (
            ProblemDefinition,
            run_sobol_analysis,
            run_morris_analysis
        )
        
        # Define problem
        problem = ProblemDefinition(
            num_vars=3,
            names=["height_scale", "min_dist", "log_gamma"],
            bounds=[[0.5, 2.0], [0.05, 0.3], [5.0, 50.0]]
        )
        
        # Evaluator
        def eval_fn(params):
            x1, x2, x3 = params[:, 0], params[:, 1], params[:, 2]
            return 0.5 * x1 + 0.3 * x2 + 0.1 * (x3 / 50.0) + 0.1 * x1 * x2
        
        # Run analyses
        print("      Running Sobol analysis...")
        sobol = run_sobol_analysis(problem, eval_fn, n_samples=64, seed=42, verbose=False)
        
        print("      Running Morris analysis...")
        morris = run_morris_analysis(problem, eval_fn, n_trajectories=20, seed=42, verbose=False)
        
        # Create plot
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        
        # Sobol bar chart
        ax1 = axes[0]
        x = np.arange(len(problem.names))
        width = 0.35
        ax1.bar(x - width/2, sobol["S1"], width, label="S1 (First-order)", color="steelblue")
        ax1.bar(x + width/2, sobol["ST"], width, label="ST (Total-order)", color="coral")
        ax1.set_xticks(x)
        ax1.set_xticklabels(problem.names, rotation=15, ha="right")
        ax1.set_ylabel("Sensitivity Index")
        ax1.set_title("Sobol Sensitivity Indices")
        ax1.legend()
        ax1.set_ylim(0, 1)
        ax1.axhline(0.1, color="gray", linestyle="--", alpha=0.5)
        
        # Morris scatter plot
        ax2 = axes[1]
        ax2.scatter(morris["mu_star"], morris["sigma"], s=100, alpha=0.8, c="steelblue")
        for i, name in enumerate(problem.names):
            ax2.annotate(name, (morris["mu_star"][i], morris["sigma"][i]), fontsize=9)
        ax2.set_xlabel("mu* (Absolute Mean Effect)")
        ax2.set_ylabel("sigma (Standard Deviation)")
        ax2.set_title("Morris Screening")
        
        plt.tight_layout()
        plot_path = OUTPUT_DIR / "global_sensitivity_analysis.png"
        plt.savefig(plot_path, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"      Saved: {plot_path.name}")
        print("      OK: Sobol + Morris with plot output")
        
    except ImportError as e:
        print(f"      SKIP: SALib not available - {e}")


def test_fourier_visualization_with_output():
    """Test Fourier analysis with actual plot output."""
    print("[4.3] Fourier analysis visualization...")
    
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        import numpy as np
        from tethys_system.utils.fourier_analysis import (
            calculate_fourier_balance,
            plot_fourier_balance_vectors
        )
        
        # Test chords
        chords = {
            "C major": [0, 4, 7],
            "A minor": [0, 3, 7],
            "G7": [0, 4, 7, 10],
            "Dim7": [0, 3, 6, 9],
        }
        
        fig, axes = plt.subplots(2, 2, figsize=(10, 10))
        axes = axes.flatten()
        
        for ax, (name, pcs) in zip(axes, chords.items()):
            balances = calculate_fourier_balance(pcs, range(1, 7))
            
            # Plot as bar
            ax.bar(range(1, 7), list(balances.values()), color="steelblue", alpha=0.7)
            ax.set_xlabel("Balance Index (b)")
            ax.set_ylabel("F(12, b)")
            ax.set_title(f"{name}: {pcs}")
            ax.set_xticks(range(1, 7))
        
        plt.tight_layout()
        plot_path = OUTPUT_DIR / "fourier_balance_analysis.png"
        plt.savefig(plot_path, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"      Saved: {plot_path.name}")
        print("      OK: Fourier balance with plot output")
        
    except ImportError as e:
        print(f"      SKIP: Not available - {e}")


# =============================================================================
# SECTION 5: Full Audio Pipeline
# =============================================================================

def test_full_pipeline():
    """Test full audio pipeline."""
    print("[5.1] Full audio pipeline...")
    
    from tethys_system.utils.config import get_config
    from tethys_system.pipeline.orchestrator import Orchestrator
    
    cfg = get_config()
    audio_dir = SCRIPT_DIR / "data"
    wav_files = list(audio_dir.glob("*.wav"))
    
    if not wav_files:
        print("      SKIP: No audio files in examples/data/")
        return
    
    audio_path = str(wav_files[0])
    output_path = OUTPUT_DIR / "pipeline_output"
    output_path.mkdir(parents=True, exist_ok=True)
    
    print(f"      Testing: {wav_files[0].name}")
    
    orchestrator = Orchestrator(
        input_dir=str(audio_dir),
        output_dir=str(output_path)
    )
    orchestrator.run()
    
    # List outputs
    outputs = list(output_path.glob("*"))
    print(f"      Generated {len(outputs)} output files/dirs")
    print("      OK: Full pipeline completed")


# =============================================================================
# MAIN
# =============================================================================

def main():
    """Run all comprehensive tests."""
    print("=" * 70)
    print("  TETHYS SYSTEM - COMPREHENSIVE TEST SUITE")
    print("=" * 70)
    print()
    
    setup_config()
    
    sections = [
        ("1. CORE IMPORTS", [
            ("Core Imports", test_core_imports),
            ("Analysis Imports", test_analysis_imports),
        ]),
        ("2. REGISTRIES", [
            ("Parameter Registry", test_parameter_registry),
            ("Index Registry", test_index_registry),
        ]),
        ("3. SENSITIVITY FEATURES", [
            ("DTW with Output", test_dtw_with_output),
            ("ML Sensitivity", test_ml_sensitivity),
            ("Stability Rating", test_stability_rating_with_output),
            ("Unified Computer", test_unified_computer),
        ]),
        ("4. VISUALIZATION OUTPUT", [
            ("Sensitivity Dashboard", test_sensitivity_dashboard_with_output),
            ("Global Sensitivity", test_global_sensitivity_with_output),
            ("Fourier Visualization", test_fourier_visualization_with_output),
        ]),
        ("5. AUDIO PIPELINE", [
            ("Full Pipeline", test_full_pipeline),
        ]),
    ]
    
    all_results = []
    
    for section_name, tests in sections:
        print(f"\n{section_name}")
        print("-" * 50)
        for name, func in tests:
            success, msg, duration = run_test(name, func)
            all_results.append((name, success, msg, duration))
    
    # Summary
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)
    
    passed = sum(1 for _, s, _, _ in all_results if s)
    failed = sum(1 for _, s, m, _ in all_results if not s and "SKIP" not in m)
    skipped = sum(1 for _, s, m, _ in all_results if not s and "SKIP" in m)
    
    for name, success, msg, duration in all_results:
        status = "[OK]" if success else "[SKIP]" if "SKIP" in msg else "[FAIL]"
        print(f"  {status} {name} ({duration:.2f}s)")
    
    print()
    print(f"  PASSED: {passed}  |  SKIPPED: {skipped}  |  FAILED: {failed}")
    
    # List output files
    print("\n" + "-" * 70)
    print("  OUTPUT FILES GENERATED:")
    print("-" * 70)
    for f in sorted(OUTPUT_DIR.glob("*")):
        if f.is_file():
            print(f"  - {f.name}")
    
    print("=" * 70)
    
    return failed == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
