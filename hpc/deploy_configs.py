"""
Copy Tethys HPC config files to all site subdirectories.

Copies all files from SOURCE_DIR into every immediate subdirectory of TARGET_ROOT.

Usage:
    # Modify SOURCE_DIR, TARGET_ROOT, OVERWRITE below, then run directly in IDE
    python deploy_configs.py
"""
import os
import shutil

# ===== Modify these paths and options =====
TARGET_ROOT = r"/lustre/home/acct-yinshan/yinshan/voice2024"
SOURCE_DIR = r"/lustre/home/acct-yinshan/yinshan/toolprogram/testandrun/新系统配置文件/"

# True  = overwrite existing files in target subdirectories
# False = skip files that already exist (only copy new/missing files)
OVERWRITE = True
# ==========================================


def main():
    if not os.path.isdir(SOURCE_DIR):
        print(f"[ERROR] Source dir not found: {SOURCE_DIR}")
        return
    if not os.path.isdir(TARGET_ROOT):
        print(f"[ERROR] Target root not found: {TARGET_ROOT}")
        return

    # Collect source files
    src_files = [f for f in os.listdir(SOURCE_DIR) if os.path.isfile(os.path.join(SOURCE_DIR, f))]
    if not src_files:
        print(f"[ERROR] No files found in: {SOURCE_DIR}")
        return

    # Collect target subdirectories
    subdirs = sorted([
        d for d in os.listdir(TARGET_ROOT)
        if os.path.isdir(os.path.join(TARGET_ROOT, d))
    ])
    if not subdirs:
        print(f"[WARNING] No subdirectories found under: {TARGET_ROOT}")
        return

    print(f"Source:    {SOURCE_DIR}")
    print(f"Files:     {', '.join(src_files)}")
    print(f"Target:    {TARGET_ROOT}")
    print(f"Subdirs:   {len(subdirs)}")
    print(f"Overwrite: {OVERWRITE}")
    print("=" * 60)

    total_new = 0
    total_overwritten = 0
    total_skipped = 0

    for dirname in subdirs:
        dest_dir = os.path.join(TARGET_ROOT, dirname)
        new = 0
        overwritten = 0
        skipped = 0

        for fname in src_files:
            src = os.path.join(SOURCE_DIR, fname)
            dst = os.path.join(dest_dir, fname)

            if os.path.exists(dst):
                if OVERWRITE:
                    shutil.copy2(src, dst)
                    overwritten += 1
                else:
                    skipped += 1
            else:
                shutil.copy2(src, dst)
                new += 1

        # Build status string
        parts = []
        if new > 0:
            parts.append(f"{new} new")
        if overwritten > 0:
            parts.append(f"{overwritten} overwritten")
        if skipped > 0:
            parts.append(f"{skipped} skipped")
        status = ", ".join(parts) if parts else "nothing to do"

        print(f"  [OK] {dirname}  ({status})")

        total_new += new
        total_overwritten += overwritten
        total_skipped += skipped

    print("=" * 60)
    print(f"Done. {len(subdirs)} directories: "
          f"{total_new} new, {total_overwritten} overwritten, {total_skipped} skipped.")


if __name__ == "__main__":
    main()
