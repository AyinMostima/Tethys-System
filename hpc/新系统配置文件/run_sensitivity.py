"""
run_sensitivity.py
==================
Production-grade Tethys sensitivity analysis runner.

Follows the canonical pattern from examples/full_analysis_example.py:
  1. set_config_path() FIRST, before any other tethys imports
  2. All config values accessed through get_config() dot notation
  3. NO manual json.load() -- system-internal parsing handles everything
  4. parameter_grid accessed via ConfigNode -> dict conversion using cfg_get()

Workflow:
  1. Load config and discover audio files
  2. Build parameter grid from config's analysis.sensitivity.parameter_grid
  3. Generate baseline + N parameter variants
  4. For each (variant, audio_file) pair:
       - Check checkpoint: skip if already computed
       - Run all enabled analyzers with overrides
       - Record scalar results to JSONL (append-only)
  5. Merge all results into one master wide table
  6. Export as sensitivity_results.pkl + sensitivity_results.xlsx

Output:
  <output_dir>/
      sensitivity_results.pkl
      sensitivity_results.xlsx
      sensitivity_checkpoint.json   (resume state)
      sensitivity_results.jsonl     (raw append-log)

All paths are read from harmonic_niche_sensitivity.json -- edit the JSON, not this script.
"""

import warnings
warnings.filterwarnings("ignore")
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", module="madmom")
warnings.filterwarnings("ignore", module="librosa")
warnings.filterwarnings("ignore", module="tensorflow")

import os
os.environ["MPLBACKEND"] = "Agg"  # Force headless backend before maad imports matplotlib
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["BIRDNET_QUIET"] = "1"

import sys
import io
import contextlib
import time
import json
from pathlib import Path
from datetime import datetime

import numpy as np
import pandas as pd

# ============================================================
#  CONFIG-DRIVEN PATHS (only these lines need editing)
# ============================================================
script_dir = Path(__file__).parent
CONFIG_PATH = script_dir / "harmonic_niche_sensitivity.json"

# Incremental CSV save interval (every N evaluations, not in JSON config)
SAVE_INTERVAL = 10
# ============================================================

# Set config BEFORE any other tethys imports
# Reference: examples/full_analysis_example.py line 15-16
from tethys_system.utils.config import set_config_path, get_config
set_config_path(str(CONFIG_PATH))

from tethys_system.analysis.sensitivity_runner import (
    list_audio_files,
    generate_variants,
    sample_files,
    flatten_parameter_grid,
    cfg_get,
)
from tethys_system.analysis.sensitivity_computer import (
    create_shared_computer,
)
from tethys_system.utils.checkpoint import SensitivityCheckpointManager
from tethys_system.utils.logger import setup_logger


# ---- Helpers ----

def _config_node_to_dict(node):
    """
    Recursively convert a ConfigNode object back to a plain dict.

    ConfigNode objects use __dict__ for attribute storage. Nested
    ConfigNode children are recursively converted.   Lists containing
    ConfigNodes are also handled.

    This is needed because flatten_parameter_grid() uses
    isinstance(params, dict) checks which fail on ConfigNode.
    """
    if hasattr(node, '__dict__') and hasattr(node, 'items'):
        # ConfigNode: has both __dict__ and items()
        result = {}
        for key, value in node.items():
            result[key] = _config_node_to_dict(value)
        return result
    elif isinstance(node, list):
        return [_config_node_to_dict(item) for item in node]
    else:
        return node


@contextlib.contextmanager
def suppress_stdout():
    """Temporarily suppress stdout to hide analyzer verbose output."""
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()
    try:
        yield
    finally:
        sys.stdout = old_stdout


def filter_scalar_metrics(result_dict):
    """
    Keep only scalar (numeric / string / bool / None) metrics.
    Discard large arrays, lists, dicts that would bloat the wide table.
    """
    scalar = {}
    for key, value in result_dict.items():
        if isinstance(value, np.ndarray):
            if value.size == 1:
                scalar[key] = float(value.flatten()[0])
            continue
        if isinstance(value, (list, tuple)):
            if len(value) > 10:
                continue
            scalar[key] = str(value)
            continue
        if isinstance(value, (int, float, str, bool, type(None))):
            scalar[key] = value
    return scalar


def build_parameter_grid(cfg):
    """
    Build the parameter grid from config's analysis.sensitivity.parameter_grid.

    Uses system-internal cfg_get() to navigate the ConfigNode tree,
    then converts the ConfigNode to a plain dict for flatten_parameter_grid().

    Reference: sensitivity_runner.py cfg_get() for dot-path navigation
    Reference: sensitivity_runner.py flatten_parameter_grid() converts:
        {"acoustic": {"spectrogram.nperseg": [512, 1024]}, ...}
    To:
        {"analyzer.acoustic.spectrogram.nperseg": [512, 1024], ...}
    """
    # Navigate config tree using the system's own cfg_get helper
    param_grid_node = cfg_get(cfg, "analysis.sensitivity.parameter_grid", None)

    if param_grid_node is None:
        print("  [WARNING] No parameter_grid found in config. Using empty grid.")
        return {}

    # Convert ConfigNode -> plain dict (flatten_parameter_grid uses isinstance(x, dict))
    param_grid_dict = _config_node_to_dict(param_grid_node)

    return flatten_parameter_grid(param_grid_dict)


def main():
    start_time = time.time()
    logger = setup_logger()
    cfg = get_config()

    # ---- Read all settings from config via system-internal dot access ----
    # Reference: ConfigManager._parse_config renames 'global' -> 'global_'
    # Reference: sensitivity_runner.py cfg_get() for safe nested access
    audio_dir_rel = cfg.input.audio_dir       # e.g. "./data/origin/Data/"
    file_ext = cfg.input.file_extension       # e.g. ".wav"

    # Resolve audio_dir relative to script location (= site directory)
    input_dir = (script_dir / audio_dir_rel).resolve()

    # Sensitivity config values via cfg_get (same pattern as run_sensitivity() in library)
    scfg = cfg_get(cfg, "analysis.sensitivity", None)
    if scfg is None:
        print("  [ERROR] No analysis.sensitivity section in config")
        return

    # Output directory
    output_rel = cfg_get(cfg, "analysis.sensitivity.output_dir", "output/sensitivity")
    OUTPUT_DIR = (script_dir / str(output_rel)).resolve()

    # Max variants
    max_variants = int(cfg_get(cfg, "analysis.sensitivity.max_variants", 50))

    # Subset sampling
    subset_pct = float(cfg_get(cfg, "analysis.sensitivity.subset.percent", 100))
    random_seed = int(cfg_get(cfg, "analysis.sensitivity.subset.seed", 42))

    # ts_statistics and include_duration
    ts_statistics = str(cfg_get(cfg, "analysis.sensitivity.ts_statistics", "basic"))
    include_duration = bool(cfg_get(cfg, "analysis.sensitivity.include_duration", True))

    # ---- Create output directory ----
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ---- File paths ----
    checkpoint_file = OUTPUT_DIR / "sensitivity_checkpoint.json"
    jsonl_file      = OUTPUT_DIR / "sensitivity_results.jsonl"
    master_pkl      = OUTPUT_DIR / "sensitivity_results.pkl"
    master_xlsx     = OUTPUT_DIR / "sensitivity_results.xlsx"

    # ---- Print run info ----
    print("=" * 70)
    print("  TETHYS SENSITIVITY ANALYSIS")
    print("=" * 70)
    print(f"  Config       : {CONFIG_PATH}")
    print(f"  Input dir    : {input_dir}")
    print(f"  Output dir   : {OUTPUT_DIR}")
    print(f"  Checkpoint   : {checkpoint_file}")
    print(f"  Max variants : {max_variants}")
    print(f"  Subset       : {subset_pct}%")
    print(f"  Random seed  : {random_seed}")
    print(f"  ts_statistics: {ts_statistics}")
    print(f"  Save interval: every {SAVE_INTERVAL} evaluations")
    print(f"  Master output: {master_pkl.name} + {master_xlsx.name}")
    print(f"  Started at   : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # ---- Discover audio files ----
    if not input_dir.exists():
        print(f"  [ERROR] Input directory not found: {input_dir}")
        return
    audio_files = list_audio_files(str(input_dir))
    if not audio_files:
        print(f"  [ERROR] No audio files found in: {input_dir}")
        return
    print(f"\n  [INFO] Found {len(audio_files)} audio files in total")

    # Random sampling based on subset.percent from config
    # Uses sensitivity_runner.sample_files for reproducible sampling
    if subset_pct and 0 < subset_pct < 100:
        audio_files = sample_files(audio_files, percent=subset_pct, seed=random_seed)
        print(f"  [INFO] Randomly sampled {len(audio_files)} files "
              f"({subset_pct}% of total, seed={random_seed})")
    else:
        print(f"  [INFO] Using all {len(audio_files)} files")

    # ---- Build parameter grid from config (NO json.load needed) ----
    grid = build_parameter_grid(cfg)
    print(f"  [INFO] Parameter grid: {len(grid)} parameters")
    for param_path, values in grid.items():
        print(f"         {param_path}: {values}")

    # ---- Generate variants ----
    variant_list = generate_variants(grid, max_variants=max_variants)
    # Prepend baseline
    variants = [("BASELINE", {})] + variant_list
    print(f"  [INFO] Generated {len(variants)} variants (1 baseline + {len(variant_list)} overrides)")

    total_evals = len(variants) * len(audio_files)
    print(f"  [INFO] Total evaluations: {total_evals}")

    # ---- Create shared metrics computer ----
    try:
        computer = create_shared_computer(
            cfg, ts_statistics=ts_statistics, include_duration=include_duration
        )
        analyzer_names = [cls.__name__.replace("Analyzer", "") for cls in computer.analyzer_classes]
        print(f"  [INFO] Analyzers: {', '.join(analyzer_names)}")
    except Exception as e:
        print(f"  [ERROR] Failed to create metrics computer: {e}")
        return

    # ---- Initialize checkpoint ----
    ckpt = SensitivityCheckpointManager(
        checkpoint_file=checkpoint_file,
        results_file=jsonl_file,
    )
    ckpt.set_metadata("total_evals", total_evals)
    ckpt.set_metadata("n_variants", len(variants))
    ckpt.set_metadata("n_audio_files", len(audio_files))
    ckpt.set_metadata("config_path", str(CONFIG_PATH))

    already_done = ckpt.completed_count
    remaining = total_evals - already_done

    if already_done > 0:
        print(f"\n  [RESUME] Found {already_done}/{total_evals} completed evaluations")
        print(f"  [RESUME] Remaining: {remaining}")

    if remaining == 0:
        print(f"\n  [INFO] All evaluations already completed. Rebuilding master table...")
        # Jump directly to merge step
    else:
        # ---- Progress bar (optional) ----
        try:
            from tqdm import tqdm
            pbar = tqdm(total=total_evals, desc="  Sensitivity", unit="eval",
                        initial=already_done)
        except ImportError:
            pbar = None

        # ---- Main evaluation loop ----
        print(f"\n  Starting sensitivity evaluation...")
        eval_count = already_done
        errors = 0

        for vid, overrides in variants:
            for fp in audio_files:
                fname = Path(fp).name

                # Skip completed
                if ckpt.is_completed(vid, fname):
                    continue

                eval_start = time.time()
                try:
                    with suppress_stdout():
                        r = computer.compute_for_variant(fp, overrides)

                    # Add metadata
                    r["variant_id"] = vid
                    r["audio_file"] = fname

                    # Filter to scalars for the wide table
                    r_scalar = filter_scalar_metrics(r)
                    r_scalar["variant_id"] = vid
                    r_scalar["audio_file"] = fname
                    r_scalar["_meta_timestamp"] = datetime.now().isoformat()
                    r_scalar["_meta_compute_time_sec"] = round(time.time() - eval_start, 2)
                    r_scalar["_meta_is_baseline"] = (vid == "BASELINE")
                    r_scalar["_meta_overrides"] = json.dumps(overrides) if overrides else "BASELINE"

                    # Record individual override values as columns
                    if overrides:
                        for param_path, param_value in overrides.items():
                            short_name = f"_cfg_{param_path.split('.')[-1]}"
                            r_scalar[short_name] = param_value

                except Exception as e:
                    r_scalar = {
                        "variant_id": vid,
                        "audio_file": fname,
                        "error": str(e),
                        "_meta_timestamp": datetime.now().isoformat(),
                        "_meta_compute_time_sec": round(time.time() - eval_start, 2),
                        "_meta_is_baseline": (vid == "BASELINE"),
                        "_meta_overrides": json.dumps(overrides) if overrides else "BASELINE",
                    }
                    errors += 1

                # Append to checkpoint (JSONL + set)
                ckpt.add_result(vid, fname, r_scalar)
                eval_count += 1

                # Periodic CSV save for monitoring
                if eval_count % SAVE_INTERVAL == 0:
                    ckpt.update_csv(OUTPUT_DIR / "sensitivity_results_live.csv")

                # Update progress bar
                if pbar is not None:
                    pbar.update(1)
                    pbar.set_postfix({"var": vid[:12], "file": fname[:15], "err": errors})
                else:
                    # Periodic console update
                    if eval_count % SAVE_INTERVAL == 0 or eval_count == total_evals:
                        pct = eval_count / total_evals * 100
                        elapsed = time.time() - start_time
                        eta = elapsed / eval_count * (total_evals - eval_count) if eval_count > 0 else 0
                        print(f"  [{eval_count}/{total_evals}] {pct:.1f}%  "
                              f"elapsed={elapsed:.0f}s  eta={eta:.0f}s  errors={errors}")

        if pbar is not None:
            pbar.close()

        print(f"\n  [INFO] Evaluation complete: {eval_count} evaluations, {errors} errors")

    # ================================================================
    # FINAL MERGE: Build master wide table from JSONL
    # ================================================================
    print("\n" + "=" * 70)
    print("  MERGING RESULTS INTO MASTER TABLE")
    print("=" * 70)

    # Read all results from JSONL
    rows = []
    if jsonl_file.exists():
        with open(jsonl_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue

    if not rows:
        print("  [ERROR] No results found in JSONL file. Nothing to merge.")
        return

    df = pd.DataFrame(rows)
    print(f"  [INFO] Loaded {len(df)} rows, {len(df.columns)} columns from JSONL")

    # Basic validation
    n_variants_actual = df["variant_id"].nunique() if "variant_id" in df.columns else 0
    n_files_actual = df["audio_file"].nunique() if "audio_file" in df.columns else 0
    n_errors = df["error"].notna().sum() if "error" in df.columns else 0
    print(f"  [INFO] Unique variants : {n_variants_actual}")
    print(f"  [INFO] Unique files    : {n_files_actual}")
    print(f"  [INFO] Error rows      : {n_errors}")

    # ---- Save pkl ----
    try:
        df.to_pickle(str(master_pkl))
        print(f"  [OK] Saved: {master_pkl}  ({master_pkl.stat().st_size / 1024:.1f} KB)")
    except Exception as e:
        print(f"  [ERROR] Failed to save pkl: {e}")

    # ---- Save xlsx ----
    try:
        # For very wide tables, split scalar vs metadata columns
        scalar_cols = [c for c in df.columns if not c.startswith("_meta") and not c.startswith("_cfg")]
        meta_cols = [c for c in df.columns if c.startswith("_meta") or c.startswith("_cfg")]

        with pd.ExcelWriter(str(master_xlsx), engine="openpyxl") as writer:
            # Main results sheet
            df[scalar_cols].to_excel(writer, sheet_name="Results", index=False)
            # Metadata sheet
            if meta_cols:
                id_cols = [c for c in ["variant_id", "audio_file"] if c in df.columns]
                df[id_cols + meta_cols].to_excel(writer, sheet_name="META", index=False)

        print(f"  [OK] Saved: {master_xlsx}  ({master_xlsx.stat().st_size / 1024:.1f} KB)")
    except Exception as e:
        print(f"  [ERROR] Failed to save xlsx: {e}")

    # ---- Cleanup live CSV ----
    live_csv = OUTPUT_DIR / "sensitivity_results_live.csv"
    if live_csv.exists():
        try:
            live_csv.unlink()
        except Exception:
            pass

    # ---- Final summary ----
    elapsed = time.time() - start_time
    print("\n" + "=" * 70)
    print("  SENSITIVITY ANALYSIS COMPLETE")
    print("=" * 70)
    print(f"  Total evaluations : {len(df)}")
    print(f"  Unique variants   : {n_variants_actual}")
    print(f"  Unique audio files: {n_files_actual}")
    print(f"  Error evaluations : {n_errors}")
    print(f"  Elapsed time      : {elapsed:.1f} seconds")
    print(f"")
    print(f"  Output files:")
    print(f"    {master_pkl}")
    print(f"    {master_xlsx}")
    print(f"    {checkpoint_file}  (checkpoint for resume)")
    print("=" * 70)


if __name__ == "__main__":
    main()
