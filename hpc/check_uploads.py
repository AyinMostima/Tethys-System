"""
Check whether all required Tethys HPC files have been uploaded
to each site subdirectory under a given root path.

Usage:
    # In IDE: modify ROOT_PATH below, then run directly
    # In terminal:
    python check_uploads.py /lustre/home/acct-yinshan/yinshan/voice2025
    python check_uploads.py F:\\Homework\\soundscape\\voice2025
"""
import os
import sys

# ===== Configuration =====
# Modify this if running directly in IDE without command-line args
ROOT_PATH = r"/lustre/home/acct-yinshan/yinshan/voice2025"

# Required files that must exist in each site subdirectory
REQUIRED_FILES = [
    "harmonic_niche_config.json",
    "harmonic_niche_sensitivity.json",
    "run_calculation.py",
    "run_sensitivity.py",
    "run_tethys_calculation.slurm",
    "run_tethys_sensitivity.slurm",
]


def check_site_dir(site_path):
    """Check a single site directory for required files.
    Returns (present, missing) lists.
    """
    present = []
    missing = []
    for fname in REQUIRED_FILES:
        if os.path.isfile(os.path.join(site_path, fname)):
            present.append(fname)
        else:
            missing.append(fname)
    return present, missing


def main(root_path):
    if not os.path.isdir(root_path):
        print(f"[ERROR] Path does not exist: {root_path}")
        return

    # Find all immediate subdirectories (each = one site/batch)
    subdirs = sorted([
        d for d in os.listdir(root_path)
        if os.path.isdir(os.path.join(root_path, d))
    ])

    if not subdirs:
        print(f"[WARNING] No subdirectories found under: {root_path}")
        return

    print(f"Root: {root_path}")
    print(f"Found {len(subdirs)} site directories")
    print(f"Required files: {len(REQUIRED_FILES)}")
    print("=" * 60)

    ready = []
    incomplete = []

    for dirname in subdirs:
        site_path = os.path.join(root_path, dirname)
        present, missing = check_site_dir(site_path)

        if not missing:
            ready.append(dirname)
            print(f"  [OK]    {dirname}  ({len(present)}/{len(REQUIRED_FILES)})")
        else:
            incomplete.append((dirname, missing))
            print(f"  [MISS]  {dirname}  ({len(present)}/{len(REQUIRED_FILES)})  "
                  f"missing: {', '.join(missing)}")

    # Summary
    print("=" * 60)
    print(f"Ready:      {len(ready)} / {len(subdirs)}")
    print(f"Incomplete: {len(incomplete)} / {len(subdirs)}")

    if incomplete:
        print("\nIncomplete directories:")
        for dirname, missing in incomplete:
            print(f"  {dirname}:")
            for f in missing:
                print(f"    - {f}")


if __name__ == "__main__":
    # Command-line arg overrides ROOT_PATH
    path = sys.argv[1] if len(sys.argv) > 1 else ROOT_PATH
    main(path)
