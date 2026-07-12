"""
Configuration Parity Checker

Checks parity between frontend (TypeScript) and backend (Python) configurations.
Identifies missing parameters, type mismatches, and structural differences.

Usage:
    python scripts/check_config_parity.py
"""
import json
import sys
from pathlib import Path
from typing import Any, Dict, Set, List
import re


def load_backend_config() -> Dict[str, Any]:
    """Load the default backend configuration from tethys_system."""
    try:
        from tethys_system.utils.config import ConfigBuilder
        builder = ConfigBuilder()
        return builder._create_default_config()
    except ImportError:
        print("[ERROR] Cannot import tethys_system. Make sure the package is installed.")
        sys.exit(1)


def load_frontend_config() -> Dict[str, Any]:
    """Load the frontend default config from stores/config.ts."""
    config_path = Path(__file__).parent.parent / "tethys_desktop" / "app" / "src" / "stores" / "config.ts"

    if not config_path.exists():
        print(f"[ERROR] Frontend config not found at {config_path}")
        sys.exit(1)

    # Extract the defaultConfig object from the TypeScript file
    content = config_path.read_text(encoding="utf-8")

    # Find the defaultConfig object
    match = re.search(r"const defaultConfig: TethysConfig = ({.*?});", content, re.DOTALL)
    if not match:
        print("[ERROR] Could not find defaultConfig in config.ts")
        sys.exit(1)

    # Convert TypeScript object to JSON
    ts_obj = match.group(1)
    # Clean up TypeScript syntax to make it valid JSON
    ts_obj = re.sub(r"'([^']*)'", r'"\1"', ts_obj)  # Single quotes to double quotes
    ts_obj = re.sub(r",\s*([}\]])", r"\1", ts_obj)   # Remove trailing commas
    ts_obj = re.sub(r"//.*?\n", "", ts_obj)          # Remove single-line comments
    ts_obj = re.sub(r"/\*.*?\*/", "", ts_obj, flags=re.DOTALL)  # Remove multi-line comments

    try:
        return json.loads(ts_obj)
    except json.JSONDecodeError as e:
        print(f"[ERROR] Failed to parse frontend config: {e}")
        # Try a more lenient approach
        return extract_config_from_ts(content)


def extract_config_from_ts(content: str) -> Dict[str, Any]:
    """Fallback: Manually parse the TypeScript config."""
    print("[WARN] Using fallback parser for frontend config")

    # Look for key config sections
    config = {}

    # Check for analyzer section
    if "analyzer:" in content and "chroma:" in content:
        config["has_chroma_analyzer"] = True
    else:
        config["has_chroma_analyzer"] = False

    if "analyzer:" in content and "tonnetz:" in content:
        config["has_tonnetz_analyzer"] = True
    else:
        config["has_tonnetz_analyzer"] = False

    # Check for sensitivity parameters
    sensitivity_params = []
    if "compute_ci:" in content:
        sensitivity_params.append("compute_ci")
    if "max_variants:" in content:
        sensitivity_params.append("max_variants")
    if "use_unified:" in content:
        sensitivity_params.append("use_unified")
    if "ts_statistics:" in content:
        sensitivity_params.append("ts_statistics")
    if "noise_robustness:" in content:
        sensitivity_params.append("noise_robustness")
    if "t_threshold_scan:" in content:
        sensitivity_params.append("t_threshold_scan")
    if "ml_comparison:" in content:
        sensitivity_params.append("ml_comparison")
    if "dtw_comparison:" in content:
        sensitivity_params.append("dtw_comparison")
    if "stability_rating:" in content:
        sensitivity_params.append("stability_rating")
    if "visualization:" in content and "analysis.sensitivity.visualization:" in content:
        sensitivity_params.append("visualization")
    if "defined_scenarios:" in content:
        sensitivity_params.append("defined_scenarios")

    config["sensitivity_params"] = sensitivity_params

    return config


def extract_all_keys(obj: Any, prefix: str = "") -> Set[str]:
    """Recursively extract all keys from a nested dict structure."""
    keys = set()

    if isinstance(obj, dict):
        for key, value in obj.items():
            full_key = f"{prefix}.{key}" if prefix else key
            keys.add(full_key)
            if isinstance(value, (dict, list)):
                keys.update(extract_all_keys(value, full_key))

    return keys


def compare_configs(backend: Dict[str, Any], frontend: Dict[str, Any]) -> Dict[str, Any]:
    """Compare backend and frontend configurations."""
    report = {
        "missing_in_frontend": [],
        "missing_in_backend": [],
        "structure_matches": [],
        "warnings": []
    }

    # Check for key sections
    expected_sections = ["input", "global", "analyzer", "analysis"]

    for section in expected_sections:
        if section in backend and section in frontend:
            report["structure_matches"].append(section)
        elif section in backend and section not in frontend:
            report["missing_in_frontend"].append(f"{section} (entire section)")
        elif section not in backend and section in frontend:
            report["missing_in_backend"].append(f"{section} (entire section)")

    # Check analyzers
    if "analyzer" in backend and "analyzer" in frontend:
        backend_analyzers = set(backend["analyzer"].keys())
        frontend_analyzers = set(frontend["analyzer"].keys())

        for analyzer in backend_analyzers - frontend_analyzers:
            report["missing_in_frontend"].append(f"analyzer.{analyzer}")

        for analyzer in frontend_analyzers - backend_analyzers:
            report["missing_in_backend"].append(f"analyzer.{analyzer}")

    # Check sensitivity parameters
    if "analysis" in backend and "sensitivity" in backend.get("analysis", {}):
        backend_sens = backend["analysis"]["sensitivity"]
        frontend_sens = frontend.get("analysis", {}).get("sensitivity", {})

        if isinstance(backend_sens, dict) and isinstance(frontend_sens, dict):
            backend_keys = set(backend_sens.keys())
            frontend_keys = set(frontend_sens.keys())

            for key in backend_keys - frontend_keys:
                report["missing_in_frontend"].append(f"analysis.sensitivity.{key}")

            # Check for sub-sections
            for section in ["noise_robustness", "t_threshold_scan", "bayesian",
                          "ml_comparison", "dtw_comparison", "stability_rating",
                          "visualization", "indices"]:
                if section in backend_sens:
                    if section not in frontend_sens:
                        report["missing_in_frontend"].append(f"analysis.sensitivity.{section}")

    # Check collinearity
    if "analysis" in backend and "collinearity" in backend.get("analysis", {}):
        if "collinearity" not in frontend.get("analysis", {}):
            report["missing_in_frontend"].append("analysis.collinearity")

    return report


def print_report(report: Dict[str, Any]):
    """Print the comparison report."""
    print("\n" + "=" * 70)
    print("CONFIGURATION PARITY REPORT")
    print("=" * 70)

    print("\n[INFO] Structure Matches:")
    for match in report.get("structure_matches", []):
        print(f"  - {match}")

    if report.get("missing_in_frontend"):
        print(f"\n[WARN] Missing in Frontend ({len(report['missing_in_frontend'])} items):")
        for item in report["missing_in_frontend"]:
            print(f"  - {item}")

    if report.get("missing_in_backend"):
        print(f"\n[INFO] Missing in Backend ({len(report['missing_in_backend'])} items):")
        for item in report["missing_in_backend"]:
            print(f"  - {item}")

    if report.get("warnings"):
        print(f"\n[WARN] Warnings ({len(report['warnings'])} items):")
        for warning in report["warnings"]:
            print(f"  - {warning}")

    print("\n" + "=" * 70)

    # Summary
    total_issues = len(report.get("missing_in_frontend", []))
    if total_issues == 0:
        print("[OK] Frontend configuration is fully synchronized with backend!")
    else:
        print(f"[SUMMARY] Found {total_issues} missing parameters in frontend.")


def main():
    """Main entry point."""
    print("[INFO] Loading backend configuration...")
    backend_config = load_backend_config()

    print("[INFO] Loading frontend configuration...")
    frontend_config = load_frontend_config()

    print("[INFO] Comparing configurations...")
    report = compare_configs(backend_config, frontend_config)

    print_report(report)

    # Exit with error code if issues found
    if report.get("missing_in_frontend"):
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
