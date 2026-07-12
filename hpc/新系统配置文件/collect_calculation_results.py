"""
Collect Tethys Production Results (Calculation Version)

Scans all site folders, finds the latest .pkl result file,
adds place/level metadata columns, and copies to a central output folder.

Adapted for new Tethys system:
  Old path: <site>/data/final_merge_df_all_batches.pkl
  New path: <site>/output/harmonic_niche/Data/runs/<timestamp>/*.pkl
         or <site>/output/master_analysis_results.pkl

Usage: Edit settings below, then run directly.
"""

import os
import json
import pandas as pd
from pathlib import Path

# =========================================================================
# Settings - Edit here
# =========================================================================

BASE_DIR = "/lustre/home/acct-yinshan/yinshan"
TARGET_FOLDER = "voice2024"
OUTPUT_FOLDER = os.path.join(BASE_DIR, "voicesheetoutput2025")

# Where to look for PKL (in priority order, first match wins)
PKL_SEARCH_PATHS = [
    # New system: timestamped run folders (auto-finds latest)
    "output/harmonic_niche/Data/runs",
    # New system: direct output
    "output",
]

# =========================================================================

target_path = os.path.join(BASE_DIR, TARGET_FOLDER)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Checkpoint: tracks which folders have been collected
checkpoint_file = os.path.join(OUTPUT_FOLDER, "collect_calculation_done.json")
if os.path.exists(checkpoint_file):
    with open(checkpoint_file, "r", encoding="utf-8") as f:
        processed_folders = json.load(f)
else:
    processed_folders = []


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


def find_latest_run_dir(site_path):
    """Find the latest timestamped run directory for a site."""
    site = Path(site_path)
    for rel_path in PKL_SEARCH_PATHS:
        search_dir = site / rel_path
        if not search_dir.is_dir():
            continue
        if "runs" in rel_path:
            run_dirs = sorted(
                [d for d in search_dir.iterdir() if d.is_dir()],
                key=lambda d: d.name, reverse=True,
            )
            if run_dirs:
                return run_dirs[0], rel_path
    return None, None


def find_latest_pkl(site_path):
    """
    Find the best PKL result file for a site.
    Returns (pkl_path, location_label) or (None, None).
    """
    site = Path(site_path)

    for rel_path in PKL_SEARCH_PATHS:
        search_dir = site / rel_path

        if not search_dir.is_dir():
            continue

        # If this is a "runs" directory, find the latest timestamped subfolder
        if "runs" in rel_path:
            run_dirs = sorted(
                [d for d in search_dir.iterdir() if d.is_dir()],
                key=lambda d: d.name, reverse=True,
            )
            if run_dirs:
                latest = run_dirs[0]
                pkls = sorted(latest.glob("*.pkl"))
                if pkls:
                    # Prefer master_analysis_results.pkl if it exists
                    master = [p for p in pkls if "master" in p.name.lower()]
                    chosen = master[0] if master else pkls[0]
                    return str(chosen), f"runs/{latest.name}"
        else:
            # Direct search in output folder
            master = search_dir / "master_analysis_results.pkl"
            if master.exists():
                return str(master), rel_path

            # Fallback: any .pkl
            pkls = sorted(search_dir.glob("*.pkl"))
            if pkls:
                return str(pkls[0]), rel_path

    return None, None


def rebuild_from_batches(site_path):
    """
    Fallback: when master PKL is corrupt/truncated, rebuild from
    intermediate batch files.

    Returns (DataFrame, location_label) or (None, None).
    """
    run_dir, rel_path = find_latest_run_dir(site_path)
    if run_dir is None:
        return None, None

    intermediate_dir = run_dir / "intermediate"
    if not intermediate_dir.is_dir():
        return None, None

    batch_files = sorted(intermediate_dir.glob("batch_*_results.pkl"))
    if not batch_files:
        return None, None

    dfs = []
    for bf in batch_files:
        try:
            bdf = pd.read_pickle(str(bf))
            if not bdf.empty:
                dfs.append(bdf)
        except Exception:
            # Skip corrupt batch files too
            continue

    if not dfs:
        return None, None

    merged = pd.concat(dfs, ignore_index=True)
    location = f"runs/{run_dir.name}/intermediate ({len(dfs)} batches, rebuilt)"
    return merged, location


# =========================================================================
# Main
# =========================================================================

print("=" * 70)
print("  Tethys Calculation Results Collector")
print("=" * 70)
print(f"  Source:  {target_path}")
print(f"  Output:  {OUTPUT_FOLDER}")
print(f"  Already collected: {len(processed_folders)} folders")
print("=" * 70)

if not os.path.isdir(target_path):
    print(f"\n[ERROR] Source path not found: {target_path}")
    exit()

subfolders = sorted([f.name for f in os.scandir(target_path) if f.is_dir()])
print(f"\nFound {len(subfolders)} site folders\n")

collected = 0
skipped = 0
errors = 0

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

    pkl_path, location = find_latest_pkl(site_path)

    if pkl_path is None:
        print(f"  [{folder}] skip (no PKL found)")
        skipped += 1
        continue

    # Read, add metadata, save
    try:
        df = pd.read_pickle(pkl_path)
    except Exception as e:
        # Master PKL is corrupt/truncated - try rebuilding from batches
        print(f"  [{folder}] master PKL corrupt ({e}), trying batch rebuild...")
        df, fallback_location = rebuild_from_batches(site_path)
        if df is None:
            print(f"  [{folder}] ERROR: master corrupt and no batch files to rebuild from")
            errors += 1
            continue
        location = fallback_location

    try:
        df["place"] = place
        df["level"] = level
        df["site_folder"] = folder

        output_file = os.path.join(OUTPUT_FOLDER, f"merge_df_{folder}.pkl")
        df.to_pickle(output_file)

        print(f"  [{folder}] collected: {len(df):,} rows, {len(df.columns)} cols "
              f"from {location}  (place={place}, level={level})")

        # Update checkpoint
        processed_folders.append(folder)
        with open(checkpoint_file, "w", encoding="utf-8") as f:
            json.dump(processed_folders, f, indent=2)

        collected += 1

    except Exception as e:
        print(f"  [{folder}] ERROR: {e}")
        errors += 1

# Summary
print("\n" + "=" * 70)
print("  SUMMARY")
print("=" * 70)
print(f"  Collected:  {collected}")
print(f"  Skipped:    {skipped}")
print(f"  Errors:     {errors}")
print(f"  Output dir: {OUTPUT_FOLDER}")
print(f"  Checkpoint: {checkpoint_file}")
print("=" * 70)
