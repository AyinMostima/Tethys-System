"""
Tethys System CLI

Usage:
    python -m tethys_system --config config.json run --input_dir data --output_dir outputs
    python -m tethys_system --config config.json sensitivity --input_dir data
"""
from __future__ import annotations

import argparse
import sys

from tethys_system.utils.config import set_config_path, get_config
from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.analysis.sensitivity_runner import run_sensitivity


def main():
    """Main entry point for Tethys CLI."""
    p = argparse.ArgumentParser(
        prog="tethys_system",
        description="Tethys Soundscape Analysis System"
    )
    p.add_argument("--config", required=True, help="Path to config.json")

    sub = p.add_subparsers(dest="cmd", required=True)

    # Run main pipeline
    run_p = sub.add_parser("run", help="Run main analysis pipeline")
    run_p.add_argument("--input_dir", required=True, help="Directory containing audio files")
    run_p.add_argument("--output_dir", required=True, help="Directory for output results")

    # Run sensitivity analysis
    sens_p = sub.add_parser("sensitivity", help="Run sensitivity analysis (requires analysis.sensitivity.enabled=true)")
    sens_p.add_argument("--input_dir", required=True, help="Directory containing audio files")

    args = p.parse_args()

    # Load config
    set_config_path(args.config)
    cfg = get_config()

    # Set global seed for reproducibility
    from tethys_system.utils.repro import set_global_seed
    seed = getattr(cfg.global_, 'seed', 42) if hasattr(cfg, 'global_') else 42
    set_global_seed(seed)
    print(f"[reproducibility] global seed set to {seed}")

    if args.cmd == "run":
        print("=== Tethys Main Pipeline ===")
        Orchestrator(args.input_dir, args.output_dir).run()
    elif args.cmd == "sensitivity":
        print("=== Tethys Sensitivity Analysis ===")
        run_sensitivity(cfg, args.input_dir)


if __name__ == "__main__":
    main()
