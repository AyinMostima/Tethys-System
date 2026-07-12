"""
Tethys HPC Job Completion Checker (Check-Only, IDE-Friendly)

Recursively discovers tethys checkpoint files under the given root directory
and reports production + sensitivity analysis completion status.

Completion detection logic:
  Production (run_calculation.py):
    - Audio files:  discovered from config.json -> input.audio_dir
    - Checkpoint:   <output>/tethys_checkpoint.json
    - Schema:       {"processed_files": ["file1.wav", ...], "batch_state": {...}}
    - Done when:    len(processed_files) >= total audio files

  Sensitivity (run_sensitivity.py):
    - Checkpoint:   <output>/sensitivity_checkpoint.json (auto-discovered)
    - Schema:       {"completed_evals": [...], "metadata": {"total_evals": N}}
    - Done when:    len(completed_evals) >= total_evals

Usage:
    Run in IDE -> enter one or more root paths (comma-separated).
    Or: python check_completion.py /path/to/root1 /path/to/root2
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

# Add your root paths here. Each path will be scanned recursively.
# Leave empty [] to use command-line args or interactive prompt instead.
ROOT_PATHS = [
    # --- HPC paths (uncomment and edit as needed) ---
    # "/lustre/home/acct-yinshan/yinshan/voice2024",
    # "/lustre/home/acct-yinshan/yinshan/voice2024/CM20240715-4",

    # --- Local paths (Windows) ---
    # r"F:\Homework\soundscape\tethys-dynamics\examples",
    # r"D:\data\soundscape\site_A",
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


# =========================================================================
# Discovery
# =========================================================================

def discover_sites(root_path):
    """
    Auto-discover Tethys analysis sites under root_path.

    A 'site' is any directory that contains:
      - A production checkpoint (tethys_checkpoint.json), OR
      - A config file (harmonic_niche_config.json / config.json), OR
      - A data/ subdirectory with audio files

    Returns: list of SiteInfo dicts
    """
    root = Path(root_path).resolve()
    if not root.is_dir():
        print(f"  [WARNING] Not a directory: {root}")
        return []

    sites = {}  # keyed by resolved site_path to avoid duplicates

    # Strategy 1: Find production checkpoints
    for ckpt_path in root.rglob(PROD_CHECKPOINT_NAME):
        # Site is typically the PARENT of 'output/' dir
        output_dir = ckpt_path.parent
        site_dir = _infer_site_dir(output_dir)
        key = str(site_dir)
        if key not in sites:
            sites[key] = {
                "site_dir": site_dir,
                "output_dir": output_dir,
                "prod_checkpoint": ckpt_path,
            }

    # Strategy 2: Find config files (sites that may not have started yet)
    for cfg_name in CONFIG_NAMES:
        for cfg_path in root.rglob(cfg_name):
            # Skip node_modules, .git, etc.
            if any(part.startswith(".") or part == "node_modules"
                   for part in cfg_path.parts):
                continue
            site_dir = cfg_path.parent
            key = str(site_dir)
            if key not in sites:
                sites[key] = {
                    "site_dir": site_dir,
                    "output_dir": site_dir / "output",
                    "prod_checkpoint": None,
                }

    # Enrich each site with sensitivity checkpoint discovery
    for info in sites.values():
        info["sens_checkpoints"] = _find_sensitivity_checkpoints(
            info["site_dir"], info["output_dir"]
        )

    return sorted(sites.values(), key=lambda x: str(x["site_dir"]))


def _infer_site_dir(output_dir):
    """
    Given an output directory containing a checkpoint, infer the site root.
    Heuristic: walk up until we find a config file or 'data' dir,
    or just use the parent of 'output'.
    """
    cur = output_dir
    # If current dir is named 'output', site is its parent
    if cur.name.lower() == "output":
        return cur.parent

    # Walk up (max 3 levels) looking for config or data dir
    for _ in range(3):
        parent = cur.parent
        if parent == cur:
            break
        if any((parent / cfg).is_file() for cfg in CONFIG_NAMES):
            return parent
        if (parent / "data").is_dir():
            return parent
        cur = parent

    # Fallback: parent of the checkpoint's directory
    return output_dir.parent


def _find_sensitivity_checkpoints(site_dir, output_dir):
    """Search for sensitivity checkpoint files in likely locations."""
    candidates = []
    search_roots = [output_dir, site_dir]

    for search_root in search_roots:
        if not search_root.is_dir():
            continue
        for ckpt in search_root.rglob(SENS_CHECKPOINT_NAME):
            if str(ckpt) not in [str(c) for c in candidates]:
                candidates.append(ckpt)

    return candidates


# =========================================================================
# Checkers
# =========================================================================

def check_production(site_info):
    """
    Check production analysis completion.

    Returns dict with:
      status: 'DONE' | 'INCOMPLETE' | 'NOT_STARTED' | 'NO_AUDIO'
      total, processed, failed, percentage
      checkpoint_path, checkpoint_age
      output_files: list of generated output files
    """
    site_dir = site_info["site_dir"]
    output_dir = site_info["output_dir"]
    ckpt_path = site_info.get("prod_checkpoint")

    result = {
        "status": "NOT_STARTED",
        "total": 0,
        "processed": 0,
        "failed": 0,
        "percentage": 0.0,
        "checkpoint_path": str(ckpt_path) if ckpt_path else None,
        "checkpoint_age": None,
        "output_files": [],
        "config_file": None,
    }

    # 1. Find and read config
    audio_dir = site_dir / "data"
    file_ext = ".wav"

    for cfg_name in CONFIG_NAMES:
        cfg_path = site_dir / cfg_name
        if cfg_path.is_file():
            result["config_file"] = str(cfg_path)
            cfg = _read_json(cfg_path)
            if cfg:
                rel_dir = cfg.get("input", {}).get("audio_dir", "data")
                file_ext = cfg.get("input", {}).get("file_extension", ".wav")
                # Resolve relative to site dir
                audio_dir = (site_dir / rel_dir).resolve()
            break

    # 2. Count audio files
    if audio_dir.is_dir():
        pattern = str(audio_dir / f"*{file_ext}")
        total = len(glob.glob(pattern))
        # Also try recursive if none found at top level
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

    # 3. Read production checkpoint
    if ckpt_path is None:
        ckpt_path = output_dir / PROD_CHECKPOINT_NAME

    if ckpt_path and Path(ckpt_path).is_file():
        result["checkpoint_age"] = _file_age(str(ckpt_path))
        data = _read_json(str(ckpt_path))
        if data:
            processed_files = data.get("processed_files", [])
            result["processed"] = len(processed_files)
            result["percentage"] = (
                result["processed"] / result["total"] * 100
                if result["total"] > 0 else 0
            )
    else:
        result["status"] = "NOT_STARTED"
        return result

    # 4. Read failed files checkpoint
    failed_path = output_dir / FAILED_CHECKPOINT_NAME
    if failed_path.is_file():
        failed_data = _read_json(str(failed_path))
        if failed_data:
            result["failed"] = len(failed_data.get("failed_files", []))

    # 5. Check for output files
    for pattern in [
        "master_analysis_results.xlsx",
        "master_analysis_results.pkl",
        "intermediate/batch_*",
    ]:
        found = glob.glob(str(output_dir / pattern))
        result["output_files"].extend(
            [os.path.basename(f) for f in found]
        )

    # 6. Determine status
    if result["processed"] >= result["total"]:
        result["status"] = "DONE"
    elif result["processed"] > 0:
        result["status"] = "INCOMPLETE"
    else:
        result["status"] = "NOT_STARTED"

    return result


def check_sensitivity(sens_checkpoint_path):
    """
    Check sensitivity analysis completion for a single checkpoint file.

    Returns dict with:
      status: 'DONE' | 'INCOMPLETE' | 'NOT_STARTED' | 'NO_METADATA'
      total_evals, completed, percentage
      checkpoint_path, checkpoint_age
      unique_variants, unique_files
    """
    ckpt_path = Path(sens_checkpoint_path)
    result = {
        "status": "NOT_STARTED",
        "total_evals": 0,
        "completed": 0,
        "percentage": 0.0,
        "checkpoint_path": str(ckpt_path),
        "checkpoint_age": _file_age(str(ckpt_path)),
        "unique_variants": 0,
        "unique_files": 0,
        "start_time": None,
        "last_update": None,
    }

    data = _read_json(str(ckpt_path))
    if data is None:
        result["status"] = "CORRUPT"
        return result

    # Parse completed evaluations
    completed_evals = data.get("completed_evals", [])
    result["completed"] = len(completed_evals)

    # Parse metadata
    metadata = data.get("metadata", {})
    result["total_evals"] = metadata.get("total_evals", 0)
    result["start_time"] = data.get("start_time")
    result["last_update"] = data.get("last_update")

    # Count unique variants and files
    variants = set()
    files = set()
    for key in completed_evals:
        parts = key.split("::", 1)
        if len(parts) == 2:
            variants.add(parts[0])
            files.add(parts[1])
    result["unique_variants"] = len(variants)
    result["unique_files"] = len(files)

    # Determine status
    if result["total_evals"] <= 0:
        if result["completed"] > 0:
            result["status"] = "NO_METADATA"
        else:
            result["status"] = "NOT_STARTED"
    elif result["completed"] >= result["total_evals"]:
        result["status"] = "DONE"
    elif result["completed"] > 0:
        result["status"] = "INCOMPLETE"
    else:
        result["status"] = "NOT_STARTED"

    result["percentage"] = (
        result["completed"] / result["total_evals"] * 100
        if result["total_evals"] > 0 else 0
    )

    # Check for results files nearby
    ckpt_dir = ckpt_path.parent
    result["results_files"] = []
    for ext in ("*.jsonl", "*.pkl", "*.xlsx", "*.csv"):
        for f in ckpt_dir.glob(ext):
            result["results_files"].append(f.name)

    return result


# =========================================================================
# Display
# =========================================================================

STATUS_SYMBOLS = {
    "DONE": "[DONE]",
    "INCOMPLETE": "[INCOMPLETE]",
    "NOT_STARTED": "[NOT STARTED]",
    "NO_AUDIO": "[NO AUDIO]",
    "NO_METADATA": "[NO METADATA]",
    "CORRUPT": "[CORRUPT]",
}


def print_site_report(site_info, prod_result, sens_results):
    """Print formatted report for one site."""
    site_dir = site_info["site_dir"]
    # Use relative name for display
    site_name = site_dir.name
    parent_name = site_dir.parent.name

    print(f"\n  [{parent_name}/{site_name}]")
    print(f"    Path: {site_dir}")

    # --- Production ---
    status_str = STATUS_SYMBOLS.get(prod_result["status"], prod_result["status"])

    if prod_result["status"] == "NO_AUDIO":
        print(f"    Production:  (no audio files found)  {status_str}")
    elif prod_result["status"] == "NOT_STARTED":
        print(f"    Production:  {prod_result['total']} audio files, "
              f"no checkpoint  {status_str}")
    else:
        bar = _progress_bar(prod_result["processed"], prod_result["total"])
        print(f"    Production:  {bar}  {status_str}")
        if prod_result["checkpoint_age"]:
            print(f"                 Checkpoint updated: {prod_result['checkpoint_age']}")
        if prod_result["failed"] > 0:
            print(f"                 Failed files: {prod_result['failed']}")
        if prod_result["output_files"]:
            out_str = ", ".join(prod_result["output_files"][:5])
            if len(prod_result["output_files"]) > 5:
                out_str += f" ... (+{len(prod_result['output_files']) - 5})"
            print(f"                 Outputs: {out_str}")

    # --- Sensitivity ---
    if not sens_results:
        print(f"    Sensitivity: (not configured)")
    else:
        for i, sens in enumerate(sens_results):
            label = "Sensitivity" if len(sens_results) == 1 else f"Sensitivity[{i}]"
            s_status = STATUS_SYMBOLS.get(sens["status"], sens["status"])

            if sens["status"] == "NOT_STARTED":
                print(f"    {label}: no completed evaluations  {s_status}")
            elif sens["status"] == "CORRUPT":
                print(f"    {label}: checkpoint file corrupted  {s_status}")
            else:
                bar = _progress_bar(sens["completed"], sens["total_evals"])
                print(f"    {label}: {bar}  {s_status}")
                print(f"                 Variants: {sens['unique_variants']}, "
                      f"Files: {sens['unique_files']}")
                if sens["checkpoint_age"]:
                    print(f"                 Last update: {sens['checkpoint_age']}")
                if sens.get("results_files"):
                    rf = ", ".join(sens["results_files"][:5])
                    print(f"                 Results: {rf}")


# =========================================================================
# Main
# =========================================================================

def run_check(root_paths):
    """Run the full completion check on given root paths."""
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
        print("\n[WARNING] No Tethys analysis sites found in any of the given paths.")
        return

    print(f"\nFound {len(all_sites)} site(s) total")
    print("=" * 70)

    # Aggregated stats
    stats = {
        "prod_done": 0, "prod_incomplete": 0, "prod_not_started": 0,
        "prod_no_audio": 0, "prod_total_files": 0, "prod_total_processed": 0,
        "sens_done": 0, "sens_incomplete": 0, "sens_not_configured": 0,
        "sens_total_evals": 0, "sens_total_completed": 0,
    }

    for site_info in all_sites:
        # Check production
        prod = check_production(site_info)

        # Check sensitivity (may have 0 or multiple checkpoints)
        sens_list = []
        for sens_ckpt in site_info.get("sens_checkpoints", []):
            sens_list.append(check_sensitivity(sens_ckpt))

        # Print report
        print_site_report(site_info, prod, sens_list)

        # Aggregate stats
        if prod["status"] == "DONE":
            stats["prod_done"] += 1
        elif prod["status"] == "INCOMPLETE":
            stats["prod_incomplete"] += 1
        elif prod["status"] == "NO_AUDIO":
            stats["prod_no_audio"] += 1
        else:
            stats["prod_not_started"] += 1
        stats["prod_total_files"] += prod["total"]
        stats["prod_total_processed"] += prod["processed"]

        if not sens_list:
            stats["sens_not_configured"] += 1
        else:
            for sens in sens_list:
                if sens["status"] == "DONE":
                    stats["sens_done"] += 1
                elif sens["status"] in ("INCOMPLETE", "NO_METADATA"):
                    stats["sens_incomplete"] += 1
                stats["sens_total_evals"] += sens["total_evals"]
                stats["sens_total_completed"] += sens["completed"]

    # Summary
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)

    prod_bar = _progress_bar(stats["prod_total_processed"], stats["prod_total_files"])
    print(f"  Production:   {prod_bar}")
    print(f"    Sites:  {stats['prod_done']} done, "
          f"{stats['prod_incomplete']} incomplete, "
          f"{stats['prod_not_started']} not started, "
          f"{stats['prod_no_audio']} no audio")

    if stats["sens_total_evals"] > 0 or stats["sens_done"] > 0 or stats["sens_incomplete"] > 0:
        sens_bar = _progress_bar(stats["sens_total_completed"], stats["sens_total_evals"])
        print(f"  Sensitivity:  {sens_bar}")
        print(f"    Jobs:   {stats['sens_done']} done, "
              f"{stats['sens_incomplete']} incomplete, "
              f"{stats['sens_not_configured']} not configured")
    else:
        print(f"  Sensitivity:  (none configured)")

    print("=" * 70)


def main():
    """Entry point: use ROOT_PATHS config, then CLI args, then prompt."""
    # Priority 1: ROOT_PATHS configured at the top of this file
    if ROOT_PATHS:
        root_paths = ROOT_PATHS
    # Priority 2: Command-line arguments
    elif len(sys.argv) > 1:
        root_paths = sys.argv[1:]
    # Priority 3: Interactive prompt
    else:
        print("=" * 70)
        print("  Tethys HPC Completion Checker (Check-Only)")
        print("=" * 70)
        print()
        print("Tip: Edit ROOT_PATHS at the top of this file to skip this prompt.")
        print()
        print("Enter root path(s) to scan (comma-separated for multiple):")
        raw = input("Root path(s): ").strip()
        if not raw:
            print("[ERROR] No path provided.")
            return
        root_paths = [p.strip() for p in raw.replace(";", ",").split(",")]

    run_check(root_paths)


if __name__ == "__main__":
    main()
