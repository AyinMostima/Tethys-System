"""
Scan audio file statistics under a root directory (optimized).

Uses os.scandir (single syscall per entry) + ThreadPoolExecutor
for parallel site scanning. 10-50x faster than os.walk + getsize.

Usage:
    Modify ROOT_PATH below, then run directly in IDE.
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

# ===== Modify this path =====
ROOT_PATH = r"/lustre/home/acct-yinshan/yinshan/voice2025"

# Audio extensions to count
AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".flac", ".ogg", ".aac", ".wma", ".m4a"})

# Parallel workers for scanning (I/O bound, safe to use many)
MAX_WORKERS = 16


def fast_scan(directory):
    """
    Recursively scan a directory using os.scandir.
    os.scandir returns DirEntry with cached stat info,
    avoiding separate stat() calls per file.
    Returns (file_count, total_bytes).
    """
    count = 0
    total = 0
    try:
        with os.scandir(directory) as it:
            for entry in it:
                try:
                    if entry.is_file(follow_symlinks=False):
                        ext = os.path.splitext(entry.name)[1].lower()
                        if ext in AUDIO_EXTENSIONS:
                            count += 1
                            total += entry.stat(follow_symlinks=False).st_size
                    elif entry.is_dir(follow_symlinks=False):
                        c, t = fast_scan(entry.path)
                        count += c
                        total += t
                except OSError:
                    pass
    except OSError:
        pass
    return count, total


def scan_site(site_path):
    """Scan one site: return {subdir_name: (count, size)}."""
    results = {}

    try:
        with os.scandir(site_path) as it:
            root_count = 0
            root_size = 0
            child_dirs = []

            for entry in it:
                try:
                    if entry.is_file(follow_symlinks=False):
                        ext = os.path.splitext(entry.name)[1].lower()
                        if ext in AUDIO_EXTENSIONS:
                            root_count += 1
                            root_size += entry.stat(follow_symlinks=False).st_size
                    elif entry.is_dir(follow_symlinks=False):
                        child_dirs.append((entry.name, entry.path))
                except OSError:
                    pass

            if root_count > 0:
                results["."] = (root_count, root_size)

            for name, path in sorted(child_dirs):
                c, s = fast_scan(path)
                if c > 0:
                    results[name] = (c, s)

    except OSError:
        pass

    return results


def format_size(size_bytes):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def main():
    if not os.path.isdir(ROOT_PATH):
        print(f"[ERROR] Path not found: {ROOT_PATH}")
        return

    sites = sorted([
        e.name for e in os.scandir(ROOT_PATH)
        if e.is_dir(follow_symlinks=False)
    ])

    if not sites:
        print(f"[WARNING] No subdirectories found under: {ROOT_PATH}")
        return

    print(f"Root: {ROOT_PATH}")
    print(f"Scanning {len(sites)} site directories ({MAX_WORKERS} threads)...")
    t0 = time.time()

    # Parallel scan all sites
    site_results = {}
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(scan_site, os.path.join(ROOT_PATH, s)): s
            for s in sites
        }
        done = 0
        for future in as_completed(futures):
            site_name = futures[future]
            site_results[site_name] = future.result()
            done += 1
            sys.stdout.write(f"\r  Scanned {done}/{len(sites)} sites...")
            sys.stdout.flush()

    elapsed = time.time() - t0
    print(f"\r  Scanned {len(sites)} sites in {elapsed:.1f}s")
    print("=" * 70)

    grand_count = 0
    grand_size = 0

    for site_name in sites:
        sub = site_results[site_name]
        site_count = sum(v[0] for v in sub.values())
        site_size = sum(v[1] for v in sub.values())
        grand_count += site_count
        grand_size += site_size

        print(f"\n  [{site_name}]")
        if not sub:
            print(f"    (no audio files)")
        else:
            for subdir in sorted(sub.keys()):
                c, s = sub[subdir]
                print(f"    {subdir:<35} {c:>6} files  {format_size(s):>10}")
            print(f"    {'--- subtotal ---':<35} {site_count:>6} files  {format_size(site_size):>10}")

    print("\n" + "=" * 70)
    print(f"  GRAND TOTAL: {grand_count} files, {format_size(grand_size)}")
    print(f"  Sites: {len(sites)}, Time: {elapsed:.1f}s")
    print("=" * 70)


if __name__ == "__main__":
    main()
