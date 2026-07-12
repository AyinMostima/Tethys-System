"""
Tethys HPC Job Status Dashboard (Unified)

Combines production completion, sensitivity analysis, and merge results
checking into a single report per site.

For each site reports:
  1. Production: audio files processed vs total (from checkpoint)
  2. Sensitivity: completed evals vs total (if configured)
  3. Merge PKL: .pkl file existence, row count, column count, file size

Usage: Edit ROOT_PATHS below, then run directly (F5 in IDE or python).
"""

import os
import sys
import json
import glob
from pathlib import Path
from datetime import datetime


# =========================================================================
# User Configuration - Edit paths here, then run directly (F5 in IDE)
# =========================================================================

ROOT_PATHS = [
    # --- HPC paths (uncomment and edit as needed) ---
    # "/lustre/home/acct-yinshan/yinshan/voice2024",

    # --- Local paths (Windows) ---
    # r"F:\Homework\soundscape\tethys-dynamics\examples",
]

# Relative path from site root to the runs directory for PKL checks
RUNS_REL_PATH = "output/harmonic_niche/Data/runs"

# Alternative output locations for PKL files
ALT_OUTPUT_PATHS = [
    "output",
    "output/harmonic_niche",
]


# =========================================================================
# Constants
# =========================================================================

PROD_CHECKPOINT_NAME = "tethys_checkpoint.json"
FAILED_CHECKPOINT_NAME = "tethys_failed_files.json"
SENS_CHECKPOINT_NAME = "sensitivity_checkpoint.json"
CONFIG_NAMES = ("harmonic_niche_config.json", "config.json")


# =========================================================================
# Helpers
# =========================================================================

def _read_json(filepath):
    """Read a JSON file, return None on any error."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None


def _progress_bar(done, total, width=30):
    """Return a text progress bar string."""
    if total <= 0:
        return "[" + "?" * width + "]"
    ratio = min(done / total, 1.0)
    filled = int(width * ratio)
    bar = "#" * filled + "-" * (width - filled)
    return f"[{bar}] {done}/{total} ({ratio * 100:.1f}%)"


def _file_age(filepath):
    """Return human-readable file age string."""
    try:
        mtime = os.path.getmtime(filepath)
        delta = datetime.now() - datetime.fromtimestamp(mtime)
        hours = delta.total_seconds() / 3600
        if hours < 1:
            return f"{int(delta.total_seconds() / 60)}m ago"
        elif hours < 24:
            return f"{hours:.1f}h ago"
        else:
            return f"{hours / 24:.1f}d ago"
    except OSError:
        return "unknown"


def _file_time_str(filepath):
    """Return formatted modification time."""
    try:
        mtime = os.path.getmtime(filepath)
        return datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        return "unknown"


def _format_size(size_bytes):
    """Format bytes to human-readable string."""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


STATUS_SYMBOLS = {
    "DONE": "[DONE]",
    "INCOMPLETE": "[INCOMPLETE]",
    "NOT_STARTED": "[NOT STARTED]",
    "NO_AUDIO": "[NO AUDIO]",
    "NO_METADATA": "[NO METADATA]",
    "CORRUPT": "[CORRUPT]",
}


# =========================================================================
# Part 1: Production Completion Check
# =========================================================================

def check_production(site_dir, output_dir, prod_checkpoint_path):
    """Check production analysis completion."""
    result = {
        "status": "NOT_STARTED",
        "total": 0, "processed": 0, "failed": 0,
        "percentage": 0.0,
        "checkpoint_age": None,
        "output_files": [],
    }

    # Find and read config for audio dir
    audio_dir = site_dir / "data"
    file_ext = ".wav"
    for cfg_name in CONFIG_NAMES:
        cfg_path = site_dir / cfg_name
        if cfg_path.is_file():
            cfg = _read_json(cfg_path)
            if cfg:
                rel_dir = cfg.get("input", {}).get("audio_dir", "data")
                file_ext = cfg.get("input", {}).get("file_extension", ".wav")
                audio_dir = (site_dir / rel_dir).resolve()
            break

    # Count audio files
    if audio_dir.is_dir():
        pattern = str(audio_dir / f"*{file_ext}")
        total = len(glob.glob(pattern))
        if total == 0:
            pattern_r = str(audio_dir / "**" / f"*{file_ext}")
            total = len(glob.glob(pattern_r, recursive=True))
        result["total"] = total
    else:
        result["status"] = "NO_AUDIO"
        return result

    if result["total"] == 0:
        result["status"] = "NO_AUDIO"
        return result

    # Read production checkpoint
    ckpt_path = prod_checkpoint_path
    if ckpt_path is None:
        ckpt_path = output_dir / PROD_CHECKPOINT_NAME

    if ckpt_path and Path(ckpt_path).is_file():
        result["checkpoint_age"] = _file_age(str(ckpt_path))
        data = _read_json(str(ckpt_path))
        if data:
            result["processed"] = len(data.get("processed_files", []))
            result["percentage"] = (
                result["processed"] / result["total"] * 100
                if result["total"] > 0 else 0
            )
    else:
        return result

    # Failed files
    failed_path = output_dir / FAILED_CHECKPOINT_NAME
    if failed_path.is_file():
        failed_data = _read_json(str(failed_path))
        if failed_data:
            result["failed"] = len(failed_data.get("failed_files", []))

    # Check output files
    for pattern in ["master_analysis_results.xlsx", "master_analysis_results.pkl",
                     "intermediate/batch_*"]:
        found = glob.glob(str(output_dir / pattern))
        result["output_files"].extend([os.path.basename(f) for f in found])

    # Status
    if result["processed"] >= result["total"]:
        result["status"] = "DONE"
    elif result["processed"] > 0:
        result["status"] = "INCOMPLETE"

    return result


# =========================================================================
# Part 2: Sensitivity Check
# =========================================================================

def check_sensitivity(sens_checkpoint_path):
    """Check sensitivity analysis completion."""
    ckpt_path = Path(sens_checkpoint_path)
    result = {
        "status": "NOT_STARTED",
        "total_evals": 0, "completed": 0, "percentage": 0.0,
        "checkpoint_age": _file_age(str(ckpt_path)),
        "unique_variants": 0, "unique_files": 0,
    }

    data = _read_json(str(ckpt_path))
    if data is None:
        result["status"] = "CORRUPT"
        return result

    completed_evals = data.get("completed_evals", [])
    result["completed"] = len(completed_evals)
    metadata = data.get("metadata", {})
    result["total_evals"] = metadata.get("total_evals", 0)

    # Count unique variants and files
    variants, files = set(), set()
    for key in completed_evals:
        parts = key.split("::", 1)
        if len(parts) == 2:
            variants.add(parts[0])
            files.add(parts[1])
    result["unique_variants"] = len(variants)
    result["unique_files"] = len(files)

    # Status
    if result["total_evals"] <= 0:
        result["status"] = "NO_METADATA" if result["completed"] > 0 else "NOT_STARTED"
    elif result["completed"] >= result["total_evals"]:
        result["status"] = "DONE"
    elif result["completed"] > 0:
        result["status"] = "INCOMPLETE"

    result["percentage"] = (
        result["completed"] / result["total_evals"] * 100
        if result["total_evals"] > 0 else 0
    )
    return result


def find_sensitivity_checkpoints(site_dir, output_dir):
    """Search for sensitivity checkpoint files."""
    candidates = []
    for search_root in [output_dir, site_dir]:
        if not search_root.is_dir():
            continue
        for ckpt in search_root.rglob(SENS_CHECKPOINT_NAME):
            if str(ckpt) not in [str(c) for c in candidates]:
                candidates.append(ckpt)
    return candidates


# =========================================================================
# Part 3: Merge PKL Check
# =========================================================================

def find_latest_run(runs_dir):
    """Find the latest timestamped run folder."""
    if not runs_dir.is_dir():
        return None
    run_folders = sorted(
        [d for d in runs_dir.iterdir() if d.is_dir()],
        key=lambda d: d.name, reverse=True,
    )
    return run_folders[0] if run_folders else None


def check_pkl_file(pkl_path):
    """Read a .pkl file and return row/col info."""
    try:
        import pandas as pd
        df = pd.read_pickle(str(pkl_path))
        return {
            "rows": len(df), "cols": len(df.columns),
            "size": pkl_path.stat().st_size,
            "mtime": _file_time_str(pkl_path),
            "columns_sample": list(df.columns[:8]),
            "error": None,
        }
    except Exception as e:
        return {
            "rows": 0, "cols": 0,
            "size": pkl_path.stat().st_size if pkl_path.exists() else 0,
            "mtime": _file_time_str(pkl_path),
            "columns_sample": [], "error": str(e),
        }


def scan_merge_pkls(site_dir):
    """Scan a site for .pkl result files."""
    results = []
    # Primary: runs directory
    runs_dir = site_dir / RUNS_REL_PATH
    if runs_dir.is_dir():
        latest_run = find_latest_run(runs_dir)
        if latest_run:
            for pkl in sorted(latest_run.glob("*.pkl")):
                results.append({"path": pkl, "location": f"runs/{latest_run.name}", "type": "latest"})
        # Old runs
        all_runs = sorted([d for d in runs_dir.iterdir() if d.is_dir()], key=lambda d: d.name)
        if len(all_runs) > 1:
            for run_dir in all_runs[:-1]:
                for pkl in run_dir.glob("*.pkl"):
                    results.append({"path": pkl, "location": f"runs/{run_dir.name} (old)", "type": "old"})

    # Alternative locations
    for alt_path in ALT_OUTPUT_PATHS:
        alt_dir = site_dir / alt_path
        if alt_dir.is_dir():
            for pkl in alt_dir.glob("*.pkl"):
                if not any(r["path"] == pkl for r in results):
                    results.append({"path": pkl, "location": alt_path, "type": "alt"})

    return results


# =========================================================================
# Discovery
# =========================================================================

def discover_sites(root_path):
    """Discover Tethys sites under root_path."""
    root = Path(root_path).resolve()
    if not root.is_dir():
        print(f"  [WARNING] Not a directory: {root}")
        return []

    sites = {}

    # Find production checkpoints
    for ckpt_path in root.rglob(PROD_CHECKPOINT_NAME):
        output_dir = ckpt_path.parent
        site_dir = output_dir.parent if output_dir.name.lower() == "output" else output_dir
        key = str(site_dir)
        if key not in sites:
            sites[key] = {"site_dir": site_dir, "output_dir": output_dir, "prod_checkpoint": ckpt_path}

    # Find config files (sites not yet started)
    for cfg_name in CONFIG_NAMES:
        for cfg_path in root.rglob(cfg_name):
            if any(part.startswith(".") or part == "node_modules" for part in cfg_path.parts):
                continue
            site_dir = cfg_path.parent
            key = str(site_dir)
            if key not in sites:
                sites[key] = {"site_dir": site_dir, "output_dir": site_dir / "output", "prod_checkpoint": None}

    return sorted(sites.values(), key=lambda x: str(x["site_dir"]))


# =========================================================================
# Display
# =========================================================================

def print_site_report(site_info, prod, sens_list, pkl_results):
    """Print unified report for one site."""
    site_dir = site_info["site_dir"]
    print(f"\n  [{site_dir.parent.name}/{site_dir.name}]")
    print(f"    Path: {site_dir}")

    # --- Production ---
    s = STATUS_SYMBOLS.get(prod["status"], prod["status"])
    if prod["status"] in ("NO_AUDIO", "NOT_STARTED"):
        detail = "no audio files" if prod["status"] == "NO_AUDIO" else f"{prod['total']} audio, no checkpoint"
        print(f"    Production:  ({detail})  {s}")
    else:
        bar = _progress_bar(prod["processed"], prod["total"])
        print(f"    Production:  {bar}  {s}")
        if prod["checkpoint_age"]:
            print(f"                 Checkpoint: {prod['checkpoint_age']}")
        if prod["failed"] > 0:
            print(f"                 Failed: {prod['failed']}")

    # --- Sensitivity ---
    if not sens_list:
        print(f"    Sensitivity: (not configured)")
    else:
        for i, sens in enumerate(sens_list):
            label = "Sensitivity" if len(sens_list) == 1 else f"Sensitivity[{i}]"
            ss = STATUS_SYMBOLS.get(sens["status"], sens["status"])
            if sens["status"] in ("NOT_STARTED", "CORRUPT"):
                print(f"    {label}: {sens['status'].lower()}  {ss}")
            else:
                bar = _progress_bar(sens["completed"], sens["total_evals"])
                print(f"    {label}: {bar}  {ss}")
                print(f"                 Variants: {sens['unique_variants']}, Files: {sens['unique_files']}")

    # --- Merge PKL ---
    if not pkl_results:
        runs_dir = site_dir / RUNS_REL_PATH
        if runs_dir.is_dir():
            latest = find_latest_run(runs_dir)
            if latest:
                n = sum(1 for _ in latest.iterdir())
                print(f"    Merge PKL:   [NO PKL] (run dir exists: {latest.name}, {n} files)")
            else:
                print(f"    Merge PKL:   [NO PKL] (runs dir empty)")
        else:
            print(f"    Merge PKL:   [NO PKL] (no runs dir)")
    else:
        for entry in pkl_results:
            info = check_pkl_file(entry["path"])
            if info["error"]:
                print(f"    Merge PKL:   [ERROR] {entry['path'].name} - {info['error']}")
            else:
                tag = "[OK]" if info["rows"] > 0 else "[EMPTY]"
                print(f"    Merge PKL:   {tag} {entry['path'].name}")
                print(f"                 Location: {entry['location']}")
                print(f"                 Rows: {info['rows']:,}  Cols: {info['cols']}  "
                      f"Size: {_format_size(info['size'])}  Modified: {info['mtime']}")


# =========================================================================
# Main
# =========================================================================

def run_check(root_paths):
    """Run the full unified check."""
    all_sites = []
    for root in root_paths:
        root = root.strip()
        if not root:
            continue
        print(f"\nScanning: {root}")
        sites = discover_sites(root)
        if not sites:
            print(f"  (no Tethys sites found)")
        all_sites.extend(sites)

    if not all_sites:
        print("\n[WARNING] No Tethys analysis sites found.")
        return

    print(f"\nFound {len(all_sites)} site(s)")
    print("=" * 80)

    # Aggregated stats
    stats = {
        "prod_done": 0, "prod_incomplete": 0, "prod_not_started": 0,
        "prod_total": 0, "prod_processed": 0,
        "sens_done": 0, "sens_incomplete": 0,
        "pkl_found": 0, "pkl_missing": 0, "pkl_total_rows": 0,
    }

    for site_info in all_sites:
        prod = check_production(
            site_info["site_dir"], site_info["output_dir"],
            site_info.get("prod_checkpoint"),
        )

        sens_list = []
        for ckpt in find_sensitivity_checkpoints(site_info["site_dir"], site_info["output_dir"]):
            sens_list.append(check_sensitivity(ckpt))

        pkl_results = scan_merge_pkls(site_info["site_dir"])

        print_site_report(site_info, prod, sens_list, pkl_results)

        # Aggregate
        if prod["status"] == "DONE":
            stats["prod_done"] += 1
        elif prod["status"] == "INCOMPLETE":
            stats["prod_incomplete"] += 1
        else:
            stats["prod_not_started"] += 1
        stats["prod_total"] += prod["total"]
        stats["prod_processed"] += prod["processed"]

        for sens in sens_list:
            if sens["status"] == "DONE":
                stats["sens_done"] += 1
            elif sens["status"] in ("INCOMPLETE", "NO_METADATA"):
                stats["sens_incomplete"] += 1

        if pkl_results:
            stats["pkl_found"] += 1
            for entry in pkl_results:
                info = check_pkl_file(entry["path"])
                if not info["error"]:
                    stats["pkl_total_rows"] += info["rows"]
        else:
            stats["pkl_missing"] += 1

    # Summary
    print("\n" + "=" * 80)
    print("  SUMMARY")
    print("=" * 80)
    prod_bar = _progress_bar(stats["prod_processed"], stats["prod_total"])
    print(f"  Production:  {prod_bar}")
    print(f"    Sites: {stats['prod_done']} done, {stats['prod_incomplete']} incomplete, "
          f"{stats['prod_not_started']} not started")
    print(f"  Sensitivity: {stats['sens_done']} done, {stats['sens_incomplete']} incomplete")
    print(f"  Merge PKL:   {stats['pkl_found']} found, {stats['pkl_missing']} missing, "
          f"{stats['pkl_total_rows']:,} total rows")
    print("=" * 80)


def main():
    """Entry point: use ROOT_PATHS config, then CLI args, then prompt."""
    if ROOT_PATHS:
        root_paths = ROOT_PATHS
    elif len(sys.argv) > 1:
        root_paths = sys.argv[1:]
    else:
        print("=" * 80)
        print("  Tethys HPC Job Status Dashboard")
        print("=" * 80)
        print()
        print("Tip: Edit ROOT_PATHS at the top of this file to skip this prompt.")
        print()
        raw = input("Root path(s) (comma-separated): ").strip()
        if not raw:
            print("[ERROR] No path provided.")
            return
        root_paths = [p.strip() for p in raw.replace(";", ",").split(",")]

    run_check(root_paths)


if __name__ == "__main__":
    main()
