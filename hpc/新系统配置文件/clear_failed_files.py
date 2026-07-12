"""
Clear Failed Files Records

Scans all site subfolders under ROOT_PATH and removes
tethys_failed_files.json and related lock/tmp files from
each site's output/ directory, so the system will retry
those files on the next run.

Usage: Edit ROOT_PATH below, then run directly.
"""

import os
from pathlib import Path

# =========================================================================
# Settings - Edit here
# =========================================================================

ROOT_PATH = "/lustre/home/acct-yinshan/yinshan/voice2024"

# Files to remove (relative to <site>/output/)
FAILED_FILES = [
    "tethys_failed_files.json",
    "tethys_failed_files.json.lock",
    "tethys_failed_files.tmp",
    "tethys_failed_batch_state.json",
]

# True = actually delete, False = preview only
DRY_RUN = True

# =========================================================================

root = Path(ROOT_PATH)

if not root.is_dir():
    print(f"[ERROR] Not a directory: {root}")
    exit()

sites = sorted([d for d in root.iterdir() if d.is_dir()])
print(f"Root: {root}")
print(f"Sites: {len(sites)}")
print(f"Mode: {'DRY-RUN (preview)' if DRY_RUN else 'DELETE'}")
print("=" * 60)

cleared = 0
skipped = 0

for site_dir in sites:
    output_dir = site_dir / "output"
    if not output_dir.is_dir():
        continue

    found = []
    for fname in FAILED_FILES:
        fpath = output_dir / fname
        if fpath.exists():
            found.append(fpath)

    if not found:
        skipped += 1
        continue

    # Count failed entries for reporting
    failed_count = "?"
    main_json = output_dir / "tethys_failed_files.json"
    if main_json.exists():
        try:
            import json
            with open(main_json, "r", encoding="utf-8") as f:
                data = json.load(f)
            failed_count = len(data.get("processed_files",
                               data.get("failed_files", [])))
        except Exception:
            failed_count = "corrupt"

    print(f"  [{site_dir.name}] {failed_count} failed entries")

    for fpath in found:
        if DRY_RUN:
            print(f"    would delete: {fpath.name}")
        else:
            try:
                fpath.unlink()
                print(f"    deleted: {fpath.name}")
            except OSError as e:
                print(f"    ERROR deleting {fpath.name}: {e}")

    cleared += 1

print("\n" + "=" * 60)
print(f"  Sites with failed records: {cleared}")
print(f"  Sites without:            {skipped}")
if DRY_RUN:
    print(f"\n  This was a DRY RUN. Set DRY_RUN = False to actually delete.")
print("=" * 60)
