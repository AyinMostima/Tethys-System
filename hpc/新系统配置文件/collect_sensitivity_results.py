"""
Collect Tethys Sensitivity Results (v2 - PostgreSQL-ready)

Scans all site folders, finds the best sensitivity result source
(priority: pkl > jsonl > csv), cleans the data for direct PostgreSQL
upload, and saves to a central output folder.

Data source priority per site:
  1. sensitivity_results.pkl       (full-fidelity master table)
  2. sensitivity_results.jsonl     (raw append-log, may have broken lines)
  3. sensitivity_results_live.csv  (live snapshot, may be incomplete)

Enhancements over v1:
  - Prefers .pkl (binary, no parsing issues)
  - Extracts filename from audio_path/audio_file (basename only)
  - Embeds sensitivity configuration from checkpoint as JSON column
  - Converts numpy arrays and dicts to JSON strings (PostgreSQL safe)
  - Skips rows that are just file paths (CSV corruption guard)

Usage: Edit settings below, then run directly.
"""

import os
import json
import numpy as np
import pandas as pd
from pathlib import Path

# =========================================================================
# Settings - Edit here
# =========================================================================

BASE_DIR = "/lustre/home/acct-yinshan/yinshan"
TARGET_FOLDER = "voice2024"
OUTPUT_FOLDER = os.path.join(BASE_DIR, "voicesheetoutput2024S")

# Where sensitivity results live (relative to site root, tried in order)
SENSITIVITY_REL_PATHS = [
    "output/sensitivity_results",
    "output/sensitivity",
]

# =========================================================================

target_path = os.path.join(BASE_DIR, TARGET_FOLDER)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Checkpoint: tracks which folders have been collected
checkpoint_file = os.path.join(OUTPUT_FOLDER, "collect_sensitivity_done.json")
if os.path.exists(checkpoint_file):
    with open(checkpoint_file, "r", encoding="utf-8") as f:
        processed_folders = json.load(f)
else:
    processed_folders = []


# =========================================================================
# Helpers
# =========================================================================

class NpEncoder(json.JSONEncoder):
    """Custom JSON Encoder for numpy types."""
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.bool_):
            return bool(obj)
        return super().default(obj)


def parse_site_name(folder_name):
    """
    Parse place and level from folder name like 'CM20240715-4'.
    Returns (place, level) or (None, None) on failure.
    """
    try:
        parts = folder_name.split("-")
        place = "".join(filter(str.isalpha, parts[0]))
        level = int(parts[-1])
        return place, level
    except (ValueError, IndexError):
        return None, None


def find_sensitivity_dir(site_path):
    """
    Find the sensitivity results directory for a site.
    Returns (sens_dir_path, rel_location) or (None, None).
    """
    site = Path(site_path)
    for rel_path in SENSITIVITY_REL_PATHS:
        sens_dir = site / rel_path
        if sens_dir.is_dir():
            return sens_dir, rel_path
    return None, None


def read_checkpoint_config(sens_dir):
    """
    Read sensitivity_checkpoint.json and extract config metadata.
    Returns a dict with checkpoint info, or None if unavailable.

    checkpoint schema (from run_sensitivity.py):
      metadata.total_evals: int
      metadata.config_path: str
      completed_evals: dict of {variant_id: {audio_file: result}}
    """
    ckpt_path = sens_dir / "sensitivity_checkpoint.json"
    if not ckpt_path.exists():
        return None

    try:
        with open(ckpt_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        meta = data.get("metadata", {})
        completed_evals = data.get("completed_evals", data.get("completed", {}))

        # Count completed - handle both list and dict formats
        completed_count = 0
        if isinstance(completed_evals, list):
            completed_count = len(completed_evals)
        elif isinstance(completed_evals, dict):
            for vid_data in completed_evals.values():
                if isinstance(vid_data, dict):
                    completed_count += len(vid_data)
                else:
                    completed_count += 1

        total_evals = meta.get("total_evals", 0)

        # Try to read the actual sensitivity config file for parameter info
        config_path = meta.get("config_path", "")
        sens_config = None
        if config_path:
            cfg_file = Path(config_path)
            if cfg_file.exists():
                try:
                    with open(cfg_file, "r", encoding="utf-8") as f:
                        full_cfg = json.load(f)
                    # Extract only the sensitivity section
                    analysis = full_cfg.get("analysis", full_cfg.get("analyzer", {}))
                    sens_config = analysis.get("sensitivity", None)
                except (json.JSONDecodeError, OSError):
                    pass

        return {
            "total_evals": total_evals,
            "completed_evals": completed_count,
            "config_path": config_path,
            "sensitivity_config": sens_config,
        }
    except (json.JSONDecodeError, OSError):
        return None


def load_sensitivity_data(sens_dir):
    """
    Load sensitivity data from the best available source.

    Priority: pkl > jsonl > csv

    Returns (DataFrame, source_label) or (None, None).
    """
    # Priority 1: PKL (binary, no parsing ambiguity)
    pkl_path = sens_dir / "sensitivity_results.pkl"
    if pkl_path.exists() and pkl_path.stat().st_size > 0:
        try:
            df = pd.read_pickle(str(pkl_path))
            if len(df) > 0:
                return df, "pkl"
        except Exception as e:
            print(f"      Warning: pkl read failed ({e}), trying JSONL...")

    # Priority 2: JSONL (line-by-line, tolerant of partial writes)
    jsonl_path = sens_dir / "sensitivity_results.jsonl"
    if jsonl_path.exists() and jsonl_path.stat().st_size > 0:
        rows = []
        bad_lines = 0
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    # Guard: skip lines that are just strings (file paths)
                    if isinstance(obj, str):
                        bad_lines += 1
                        continue
                    rows.append(obj)
                except json.JSONDecodeError:
                    bad_lines += 1
                    continue

        if bad_lines > 0:
            print(f"      Warning: {bad_lines} bad lines skipped in JSONL")

        if rows:
            df = pd.DataFrame(rows)
            return df, "jsonl"

    # Priority 3: CSV (may have file paths breaking rows)
    csv_path = sens_dir / "sensitivity_results_live.csv"
    if csv_path.exists() and csv_path.stat().st_size > 0:
        try:
            df = pd.read_csv(csv_path, on_bad_lines="skip")
            if len(df) > 0:
                return df, "csv"
        except Exception as e:
            print(f"      Warning: CSV read failed ({e})")

    return None, None


def sanitize_for_postgres(df):
    """
    Make DataFrame values safe for PostgreSQL insertion.

    1. Convert numpy arrays to lists
    2. Convert dicts/lists to JSON strings
    3. Ensure no numpy scalar types remain
    4. Extract filename basename from audio_path / audio_file
    """
    new_df = df.copy()

    # -- Step 1: Extract clean filename column --
    # The HPC runner uses 'audio_file' (basename), but some older
    # outputs or the core runner use 'audio_path' (full path).
    if "audio_path" in new_df.columns:
        # Extract basename only
        new_df["audio_file"] = new_df["audio_path"].apply(
            lambda x: os.path.basename(str(x)) if pd.notna(x) else x
        )
        # Drop the full path column (not needed for DB)
        new_df.drop(columns=["audio_path"], inplace=True)
    elif "audio_file" in new_df.columns:
        # Ensure it is basename only (guard against full paths)
        new_df["audio_file"] = new_df["audio_file"].apply(
            lambda x: os.path.basename(str(x)) if pd.notna(x) else x
        )

    # -- Step 2: Per-column type sanitization --
    for column in new_df.columns:
        first_valid_idx = new_df[column].first_valid_index()
        if first_valid_idx is None:
            continue

        sample_val = new_df[column].iloc[new_df.index.get_loc(first_valid_idx)]

        # Convert numpy arrays to lists
        if isinstance(sample_val, np.ndarray):
            new_df[column] = new_df[column].apply(
                lambda x: x.tolist() if isinstance(x, np.ndarray) else x
            )

        # Convert dicts and lists to JSON strings
        if new_df[column].dtype == "object":
            new_df[column] = new_df[column].apply(
                lambda x: json.dumps(x, cls=NpEncoder, ensure_ascii=False)
                if isinstance(x, (dict, list))
                else x
            )

    return new_df


# =========================================================================
# Main
# =========================================================================

def main():
    print("=" * 70)
    print("  Tethys Sensitivity Results Collector (v2)")
    print("=" * 70)
    print(f"  Source:  {target_path}")
    print(f"  Output:  {OUTPUT_FOLDER}")
    print(f"  Already collected: {len(processed_folders)} folders")
    print("=" * 70)

    if not os.path.isdir(target_path):
        print(f"\n[ERROR] Source path not found: {target_path}")
        return

    subfolders = sorted([f.name for f in os.scandir(target_path) if f.is_dir()])
    print(f"\nFound {len(subfolders)} site folders\n")

    collected = 0
    skipped = 0
    no_data = 0
    errors = 0
    total_rows_all = 0

    for folder in subfolders:
        if folder in processed_folders:
            print(f"  [{folder}] skip (already collected)")
            skipped += 1
            continue

        site_path = os.path.join(target_path, folder)
        place, level = parse_site_name(folder)

        if place is None:
            print(f"  [{folder}] skip (cannot parse place/level)")
            skipped += 1
            continue

        sens_dir, location = find_sensitivity_dir(site_path)
        if sens_dir is None:
            print(f"  [{folder}] skip (no sensitivity directory)")
            no_data += 1
            continue

        try:
            # Load data from best source
            df, source = load_sensitivity_data(sens_dir)
            if df is None or len(df) == 0:
                print(f"  [{folder}] skip (empty data)")
                no_data += 1
                continue

            # Sanitize for PostgreSQL
            df = sanitize_for_postgres(df)

            # Add site metadata
            df["place"] = place
            df["level"] = level
            df["site_folder"] = folder

            # Read checkpoint config and embed as JSON column
            ckpt_info = read_checkpoint_config(sens_dir)
            if ckpt_info is not None:
                # Embed the sensitivity config as a JSON string column
                if ckpt_info.get("sensitivity_config") is not None:
                    df["sensitivity_config"] = json.dumps(
                        ckpt_info["sensitivity_config"],
                        cls=NpEncoder,
                        ensure_ascii=False,
                    )
                else:
                    df["sensitivity_config"] = None

                completion_str = ""
                total = ckpt_info.get("total_evals", 0)
                done = ckpt_info.get("completed_evals", 0)
                if total > 0:
                    pct = done / total * 100
                    completion_str = f"  [{done}/{total} evals, {pct:.0f}%]"
            else:
                df["sensitivity_config"] = None
                completion_str = ""

            # Save output
            out_pkl = os.path.join(OUTPUT_FOLDER, f"sensitivity_{folder}.pkl")
            df.to_pickle(out_pkl)

            print(
                f"  [{folder}] collected: {len(df):,} rows, {len(df.columns)} cols "
                f"from {source} ({location}){completion_str}"
            )

            total_rows_all += len(df)

            # Update checkpoint
            processed_folders.append(folder)
            with open(checkpoint_file, "w", encoding="utf-8") as f:
                json.dump(processed_folders, f, indent=2)

            collected += 1

        except Exception as e:
            print(f"  [{folder}] ERROR: {e}")
            import traceback
            traceback.print_exc()
            errors += 1

    # Summary
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)
    print(f"  Collected:    {collected}")
    print(f"  Skipped:      {skipped}")
    print(f"  No data:      {no_data}")
    print(f"  Errors:       {errors}")
    print(f"  Total rows:   {total_rows_all:,}")
    print(f"  Output dir:   {OUTPUT_FOLDER}")
    print(f"  Checkpoint:   {checkpoint_file}")
    print("=" * 70)


if __name__ == "__main__":
    main()
