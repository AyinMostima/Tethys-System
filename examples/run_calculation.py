"""
run_calculation.py
==================
Production-grade Tethys soundscape analysis runner.

Workflow:
  1. Load config and discover audio files
  2. Validate checkpoint: detect which files are already done
  3. Process remaining files in batches (with checkpoint after each batch)
  4. Aggregate all batches into master_analysis_results.pkl + master_analysis_results.xlsx

Output:
  <output_dir>/<project>/output/<site>/runs/<run_id>/
      master_analysis_results.pkl
      master_analysis_results.xlsx
      intermediate/batch_*_results.pkl

All paths are hardcoded at the top -- edit them before running.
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
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["BIRDNET_QUIET"] = "1"

import time
from pathlib import Path
from datetime import datetime

# ============================================================
#  EDIT THESE PATHS BEFORE RUNNING
# ============================================================
# Configuration file (JSON)
CONFIG_PATH   = Path(__file__).parent / "harmonic_niche_config.json"

# Input directory containing .wav audio files
INPUT_DIR     = Path(__file__).parent / "data"

# Base output directory -- Orchestrator creates project/site/run structure under this
OUTPUT_DIR    = Path(__file__).parent / "output"

# Checkpoint files (inside output_dir; Orchestrator resolves them relative to its run dir)
CHECKPOINT_FILE       = OUTPUT_DIR / "tethys_checkpoint.json"
FAILED_FILES_FILE     = OUTPUT_DIR / "tethys_failed_files.json"

# Project / site identifiers (used in output directory hierarchy)
PROJECT_NAME  = "harmonic_niche"
# ============================================================

# Set config BEFORE any other tethys imports
from tethys_system.utils.config import set_config_path, get_config
set_config_path(str(CONFIG_PATH))

# Now safe to import
from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.utils.logger import setup_logger


def main():
    start_time = time.time()
    logger = setup_logger()
    cfg = get_config()

    # Ensure output directory exists
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ---- Print run info ----
    logger.info("=" * 60)
    logger.info("TETHYS SOUNDSCAPE ANALYSIS - CALCULATION")
    logger.info("=" * 60)
    logger.info(f"  Config       : {CONFIG_PATH}")
    logger.info(f"  Input dir    : {INPUT_DIR}")
    logger.info(f"  Output dir   : {OUTPUT_DIR}")
    logger.info(f"  Checkpoint   : {CHECKPOINT_FILE}")
    logger.info(f"  Failed files : {FAILED_FILES_FILE}")
    logger.info(f"  Project      : {PROJECT_NAME}")
    logger.info(f"  Started at   : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    # ---- Verify input ----
    if not INPUT_DIR.exists():
        logger.error(f"[ERROR] Input directory not found: {INPUT_DIR}")
        return
    audio_files = sorted(INPUT_DIR.glob("*.wav"))
    if not audio_files:
        logger.error(f"[ERROR] No .wav files found in: {INPUT_DIR}")
        return
    logger.info(f"  Audio files  : {len(audio_files)}")

    # ---- Verify config ----
    if not CONFIG_PATH.exists():
        logger.error(f"[ERROR] Config file not found: {CONFIG_PATH}")
        return

    # ---- Run pipeline ----
    # Orchestrator internally handles:
    #   - Checkpoint validation and incomplete batch cleanup
    #   - Per-file processing through all enabled analyzers
    #   - Batch save (pkl or xlsx depending on config)
    #   - Final aggregation: master_analysis_results.pkl + master_analysis_results.xlsx
    orchestrator = Orchestrator(
        input_dir=str(INPUT_DIR),
        output_dir=str(OUTPUT_DIR),
        checkpoint_path=str(CHECKPOINT_FILE),
        failed_files_checkpoint=str(FAILED_FILES_FILE),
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
