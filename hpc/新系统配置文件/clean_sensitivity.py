"""
Tethys Sensitivity Results Cleanup Tool

Deletes ALL sensitivity analysis outputs (checkpoints, results, folders)
across all site subdirectories under the given root path.

Targets:
  - <site>/output/sensitivity/          (entire folder)
  - <site>/output/sensitivity_results/  (entire folder)
  - <site>/output/sensitivity_checkpoint.json
  - <site>/output/tethys_sensitivity_checkpoint.json
  - <site>/output/tethys_sensitivity_failed.json
  - Any sensitivity_*.json / sensitivity_*.jsonl / sensitivity_*.csv found

Usage:
  Edit ROOT_PATH below, then run. DRY_RUN=True to preview without deleting.
"""

import os
import sys
import shutil
from pathlib import Path


# =========================================================================
# User Configuration - Edit here
# =========================================================================

# Root directory containing site subdirectories
ROOT_PATH = "/lustre/home/acct-yinshan/yinshan/voice2024"
# ROOT_PATH = r"F:\Homework\soundscape\tethys-dynamics\examples"

# True = just print what would be deleted; False = actually delete
DRY_RUN = True

# =========================================================================


# Folder names to delete entirely
SENS_FOLDER_NAMES = [
    "sensitivity",
    "sensitivity_results",
]

# File patterns to delete (matched by name, case-insensitive)
SENS_FILE_PATTERNS = [
    "sensitivity_checkpoint.json",
    "sensitivity_checkpoint.jsonl",
    "sensitivity_checkpoint.tmp",
    "sensitivity_checkpoint.lock",
    "sensitivity_results.jsonl",
    "sensitivity_results_live.csv",
    "tethys_sensitivity_checkpoint.json",
    "tethys_sensitivity_failed.json",
]


def find_targets(root):
    """Recursively find all sensitivity folders and files to delete."""
    root = Path(root).resolve()
    if not root.is_dir():
        print(f"[ERROR] Not a directory: {root}")
        return [], []

    folders_to_delete = []
    files_to_delete = []

    # Walk through all 'output' directories
    for dirpath, dirnames, filenames in os.walk(root):
        dp = Path(dirpath)

        # Check if this directory is a sensitivity folder
        if dp.name.lower() in SENS_FOLDER_NAMES:
            # Only if parent looks like an 'output' dir (avoid false matches)
            parent_name = dp.parent.name.lower()
            if parent_name in ("output", "results", "data"):
                folders_to_delete.append(dp)
                # Don't walk into this folder (already deleting it)
                dirnames.clear()
                continue

        # Check for sensitivity files
        for fname in filenames:
            fname_lower = fname.lower()
            if fname_lower in [p.lower() for p in SENS_FILE_PATTERNS]:
                files_to_delete.append(dp / fname)
            elif fname_lower.startswith("sensitivity_") and fname_lower.endswith(
                (".json", ".jsonl", ".csv", ".tmp", ".lock", ".pkl")
            ):
                files_to_delete.append(dp / fname)

    return folders_to_delete, files_to_delete


def calc_size(path):
    """Calculate total size of a file or directory."""
    p = Path(path)
    if p.is_file():
        return p.stat().st_size
    total = 0
    for f in p.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return total


def format_size(size_bytes):
    """Format bytes to human-readable string."""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def main():
    root = ROOT_PATH
    if not root:
        print("[ERROR] ROOT_PATH is empty. Edit the script to set it.")
        return

    print("=" * 70)
    print("  Tethys Sensitivity Cleanup Tool")
    print("=" * 70)
    print(f"  Root:     {root}")
    print(f"  Mode:     {'DRY RUN (preview only)' if DRY_RUN else '*** LIVE DELETE ***'}")
    print("=" * 70)

    folders, files = find_targets(root)

    if not folders and not files:
        print("\n  No sensitivity data found. Nothing to clean.")
        return

    total_size = 0

    # Show folders
    if folders:
        print(f"\n  Folders to delete ({len(folders)}):")
        for f in sorted(folders):
            size = calc_size(f)
            total_size += size
            # Count files inside
            n_files = sum(1 for _ in f.rglob("*") if _.is_file())
            print(f"    [FOLDER] {f}")
            print(f"             {n_files} files, {format_size(size)}")

    # Show files
    if files:
        print(f"\n  Files to delete ({len(files)}):")
        for f in sorted(files):
            if f.exists():
                size = calc_size(f)
                total_size += size
                print(f"    [FILE]   {f}  ({format_size(size)})")
            else:
                print(f"    [FILE]   {f}  (already removed)")

    print(f"\n  Total: {len(folders)} folders + {len(files)} files = {format_size(total_size)}")

    if DRY_RUN:
        print("\n  *** DRY RUN - nothing was deleted ***")
        print("  Set DRY_RUN = False and re-run to actually delete.")
        return

    # Confirm
    print()
    confirm = input("  Type 'DELETE' to confirm deletion: ").strip()
    if confirm != "DELETE":
        print("  Cancelled.")
        return

    # Delete folders
    deleted_folders = 0
    for f in folders:
        try:
            shutil.rmtree(f)
            deleted_folders += 1
            print(f"    Deleted folder: {f}")
        except Exception as e:
            print(f"    [ERROR] Failed to delete {f}: {e}")

    # Delete files
    deleted_files = 0
    for f in files:
        # Skip if already inside a deleted folder
        if any(str(f).startswith(str(fd)) for fd in folders):
            continue
        try:
            if f.exists():
                f.unlink()
                deleted_files += 1
                print(f"    Deleted file: {f}")
        except Exception as e:
            print(f"    [ERROR] Failed to delete {f}: {e}")

    print(f"\n  Done: deleted {deleted_folders} folders + {deleted_files} files")
    print(f"  Freed: {format_size(total_size)}")


if __name__ == "__main__":
    main()
