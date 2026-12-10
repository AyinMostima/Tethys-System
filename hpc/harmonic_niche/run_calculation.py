"""
run_calculation.py
==================
Production-grade Tethys soundscape analysis runner.

Follows the canonical pattern from examples/full_analysis_example.py:
  1. set_config_path() FIRST, before any other tethys imports
  2. Orchestrator receives explicit checkpoint paths (resolved from config)
  3. All paths resolved relative to script_dir (= site directory)

Output:
  <output_dir>/<project>/output/<site>/runs/<run_id>/
      master_analysis_results.pkl
      master_analysis_results.xlsx
      intermediate/batch_*_results.pkl

All paths are read from harmonic_niche_config.json -- edit the JSON, not this script.
"""

import warnings
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning, module="madmom")
warnings.filterwarnings("ignore", message="Chunk (non-data) not understood, skipping it.")
warnings.filterwarnings("ignore", module="madmom")
warnings.filterwarnings("ignore", module="librosa")
warnings.filterwarnings("ignore", module="tensorflow")
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

import os
os.environ["MPLBACKEND"] = "Agg"  # Force headless backend before maad imports matplotlib
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["BIRDNET_QUIET"] = "1"

import time
from pathlib import Path
from datetime import datetime

# ============================================================
#  CONFIG-DRIVEN PATHS (only these lines need editing)
# ============================================================
script_dir = Path(__file__).parent
CONFIG_PATH = script_dir / "harmonic_niche_config.json"
OUTPUT_DIR = script_dir / "output"
PROJECT_NAME = "harmonic_niche"
# ============================================================

# Set config BEFORE any other tethys imports
# Reference: examples/full_analysis_example.py line 15-16
from tethys_system.utils.config import set_config_path, get_config
set_config_path(str(CONFIG_PATH))

# Now safe to import
from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.utils.logger import setup_logger


def main():
    start_time = time.time()
    logger = setup_logger()
    cfg = get_config()

    # ---- Resolve paths from config (system already parsed the JSON) ----
    # Reference: ConfigManager._parse_config renames 'global' -> 'global_'
    audio_dir = cfg.input.audio_dir          # e.g. "./data/origin/Data/"
    file_ext = cfg.input.file_extension      # e.g. ".wav"
    input_dir = (script_dir / audio_dir).resolve()

    # Checkpoint paths: resolved from config, relative to OUTPUT_DIR
    # Reference: full_analysis_example.py line 35-36
    checkpoint_path = OUTPUT_DIR / getattr(cfg.global_, 'checkpoint_path', 'tethys_checkpoint.json')
    failed_files_path = OUTPUT_DIR / getattr(cfg.global_, 'failed_files_checkpoint', 'tethys_failed_files.json')

    # Ensure output directory exists
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ---- Print run info ----
    logger.info("=" * 60)
    logger.info("TETHYS SOUNDSCAPE ANALYSIS - CALCULATION")
    logger.info("=" * 60)
    logger.info(f"  Config       : {CONFIG_PATH}")
    logger.info(f"  Input dir    : {input_dir}")
    logger.info(f"  Output dir   : {OUTPUT_DIR}")
    logger.info(f"  Checkpoint   : {checkpoint_path}")
    logger.info(f"  Batch size   : {getattr(cfg.global_, 'batch_size', 'default')}")
    logger.info(f"  Project      : {PROJECT_NAME}")
    logger.info(f"  Started at   : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    # ---- Verify inputs ----
    if not CONFIG_PATH.exists():
        logger.error(f"[ERROR] Config file not found: {CONFIG_PATH}")
        return

    if not input_dir.exists():
        logger.error(f"[ERROR] Input directory not found: {input_dir}")
        return

    audio_files = sorted(input_dir.glob(f"*{file_ext}"))
    if not audio_files:
        logger.error(f"[ERROR] No {file_ext} files found in: {input_dir}")
        return
    logger.info(f"  Audio files  : {len(audio_files)}")

    # ---- Run pipeline ----
    # Reference: full_analysis_example.py line 51-57
    # Pass explicit checkpoint paths (canonical pattern from official example)
    orchestrator = Orchestrator(
        input_dir=str(input_dir),
        output_dir=str(OUTPUT_DIR),
        checkpoint_path=str(checkpoint_path),
        failed_files_checkpoint=str(failed_files_path),
        project_name=PROJECT_NAME,
    )

    result = orchestrator.run()

    # ---- Report ----
    elapsed = time.time() - start_time
    status = result.get("status", "unknown")
    processed = result.get("processed", 0)
    total = result.get("total", len(audio_files))
    run_info = result.get("run_info", {})

    logger.info("")
    logger.info("=" * 60)
    logger.info("CALCULATION COMPLETE")
    logger.info("=" * 60)
    logger.info(f"  Status     : {status}")
    logger.info(f"  Processed  : {processed}/{total} files")
    logger.info(f"  Run ID     : {run_info.get('run_id', 'N/A')}")
    logger.info(f"  Output dir : {run_info.get('output_dir', OUTPUT_DIR)}")
    logger.info(f"  Elapsed    : {elapsed:.1f} seconds")
    logger.info("")
    logger.info("  Output files:")
    logger.info("    - master_analysis_results.pkl  (full-fidelity DataFrame)")
    logger.info("    - master_analysis_results.xlsx (Excel workbook)")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
