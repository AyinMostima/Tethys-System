"""
Verify Tethys Merge Integrity

Cross-checks the master_analysis_results.pkl against intermediate
batch_*_results.pkl files to verify that:

  1. Master row count == sum of all batch row counts
  2. Master columns == batch columns (no drift / loss)
  3. Master rows == checkpoint processed_files count (audio file count)

Also reports per-batch breakdown and flags any discrepancies.

Output structure verified:
  <site>/output/harmonic_niche/Data/runs/<timestamp>/
      master_analysis_results.pkl      <- final merged result
      intermediate/
          batch_0_results.pkl          <- per-batch intermediate
          batch_1_results.pkl
          ...
      tethys_checkpoint.json           <- processed files list

Usage: Edit ROOT_PATH below, then run directly.
"""

import os
import json
import glob
import pandas as pd
from pathlib import Path

# =========================================================================
# Settings - Edit here
# =========================================================================

ROOT_PATH = "/lustre/home/acct-yinshan/yinshan/voice2024"
# ROOT_PATH = r"F:\Homework\soundscape\tethys-dynamics\examples"

# Relative path from site root to the runs directory
RUNS_REL_PATH = "output/harmonic_niche/Data/runs"

# =========================================================================


def format_size(size_bytes):
    """Format bytes to human-readable string."""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def find_latest_run(runs_dir):
    """Find the latest timestamped run folder."""
    if not runs_dir.is_dir():
        return None
    run_folders = sorted(
        [d for d in runs_dir.iterdir() if d.is_dir()],
        key=lambda d: d.name, reverse=True,
    )
    return run_folders[0] if run_folders else None


def get_checkpoint_count(run_dir):
    """Read checkpoint and return number of processed files."""
    ckpt = run_dir / "tethys_checkpoint.json"
    if not ckpt.exists():
        # Also check parent directories (some configs put checkpoint in output/)
        for parent in [run_dir.parent, run_dir.parent.parent,
                       run_dir.parent.parent.parent]:
            alt = parent / "tethys_checkpoint.json"
            if alt.exists():
                ckpt = alt
                break

    if not ckpt.exists():
        return None, None

    try:
        with open(ckpt, "r", encoding="utf-8") as f:
            data = json.load(f)
        processed = data.get("processed_files", [])
        return len(processed), str(ckpt)
    except (json.JSONDecodeError, OSError):
        return None, str(ckpt)


def count_audio_files(site_dir):
    """Count audio files in the site's data directory."""
    # Try reading config for audio_dir
    audio_dir = site_dir / "data"
    file_ext = ".wav"

    for cfg_name in ("harmonic_niche_config.json", "config.json"):
        cfg_path = site_dir / cfg_name
        if cfg_path.is_file():
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                rel_dir = cfg.get("input", {}).get("audio_dir", "data")
                file_ext = cfg.get("input", {}).get("file_extension", ".wav")
                audio_dir = site_dir / rel_dir
            except (json.JSONDecodeError, OSError):
                pass
            break

    if not audio_dir.is_dir():
        return 0

    return len(list(audio_dir.glob(f"*{file_ext}")))


def verify_site(site_dir):
    """
    Verify merge integrity for a single site.

    Returns a dict with verification results.
    """
    result = {
        "site": site_dir.name,
        "status": "UNKNOWN",
        "issues": [],
        "master_rows": 0,
        "master_cols": 0,
        "batch_total_rows": 0,
        "batch_count": 0,
        "batch_details": [],
        "checkpoint_count": None,
        "audio_count": 0,
        "master_path": None,
        "run_id": None,
    }

    runs_dir = site_dir / RUNS_REL_PATH
    latest_run = find_latest_run(runs_dir)

    if latest_run is None:
        result["status"] = "NO_RUNS"
        result["issues"].append("No run directories found")
        return result

    result["run_id"] = latest_run.name

    # --- Master PKL ---
    master_path = latest_run / "master_analysis_results.pkl"
    if not master_path.exists():
        # Check for master in the run dir with different names
        alt_pkls = list(latest_run.glob("master*.pkl"))
        if alt_pkls:
            master_path = alt_pkls[0]
        else:
            result["status"] = "NO_MASTER"
            result["issues"].append("master_analysis_results.pkl not found")
            return result

    result["master_path"] = str(master_path)

    try:
        master_df = pd.read_pickle(str(master_path))
        result["master_rows"] = len(master_df)
        result["master_cols"] = len(master_df.columns)
        master_columns = set(master_df.columns)
    except Exception as e:
        result["status"] = "CORRUPT_MASTER"
        result["issues"].append(f"Cannot read master PKL: {e}")
        return result

    # --- Intermediate batches ---
    intermediate_dir = latest_run / "intermediate"
    batch_files = sorted(intermediate_dir.glob("batch_*_results.pkl"))

    if not batch_files:
        # Some older runs might not have intermediate dir
        result["issues"].append("No intermediate batch files found (cannot cross-check)")
        # Still do checkpoint check below
    else:
        result["batch_count"] = len(batch_files)
        all_batch_columns = set()

        for bf in batch_files:
            batch_info = {"file": bf.name, "rows": 0, "cols": 0, "error": None}
            try:
                bdf = pd.read_pickle(str(bf))
                batch_info["rows"] = len(bdf)
                batch_info["cols"] = len(bdf.columns)
                result["batch_total_rows"] += len(bdf)
                all_batch_columns.update(bdf.columns)
            except Exception as e:
                batch_info["error"] = str(e)
                result["issues"].append(f"Cannot read {bf.name}: {e}")

            result["batch_details"].append(batch_info)

        # Check 1: Row count
        if result["master_rows"] != result["batch_total_rows"]:
            diff = result["master_rows"] - result["batch_total_rows"]
            result["issues"].append(
                f"ROW MISMATCH: master={result['master_rows']:,} vs "
                f"sum(batches)={result['batch_total_rows']:,} (diff={diff:+,})"
            )

        # Check 2: Column consistency
        # Master may have extra traceability columns added during aggregation
        # (run_id, config_hash, code_version) - these are expected
        master_only = master_columns - all_batch_columns
        batch_only = all_batch_columns - master_columns

        # Filter out known traceability columns that are added during _process_batch
        trace_cols = {"run_id", "config_hash", "code_version"}
        unexpected_master_only = master_only - trace_cols

        if unexpected_master_only:
            result["issues"].append(
                f"COLS IN MASTER ONLY (unexpected): {sorted(unexpected_master_only)}"
            )
        if batch_only:
            result["issues"].append(
                f"COLS IN BATCHES ONLY (lost in merge): {sorted(batch_only)}"
            )

    # --- Checkpoint cross-check ---
    ckpt_count, ckpt_path = get_checkpoint_count(latest_run)
    result["checkpoint_count"] = ckpt_count

    if ckpt_count is not None and result["master_rows"] != ckpt_count:
        result["issues"].append(
            f"CHECKPOINT MISMATCH: master rows={result['master_rows']:,} vs "
            f"checkpoint processed={ckpt_count:,}"
        )

    # --- Audio file count ---
    result["audio_count"] = count_audio_files(site_dir)

    if result["audio_count"] > 0 and ckpt_count is not None:
        if ckpt_count < result["audio_count"]:
            result["issues"].append(
                f"INCOMPLETE: checkpoint={ckpt_count:,} < audio={result['audio_count']:,}"
            )

    # --- Final status ---
    if not result["issues"]:
        result["status"] = "OK"
    elif any("MISMATCH" in i or "CORRUPT" in i for i in result["issues"]):
        result["status"] = "FAIL"
    else:
        result["status"] = "WARN"

    return result


# =========================================================================
# Main
# =========================================================================

def main():
    root = Path(ROOT_PATH).resolve()

    print("=" * 80)
    print("  Tethys Merge Integrity Verifier")
    print("=" * 80)
    print(f"  Root: {root}")
    print("=" * 80)

    if not root.is_dir():
        print(f"\n  [ERROR] Not a directory: {root}")
        return

    sites = sorted([d for d in root.iterdir() if d.is_dir()])
    print(f"\n  Found {len(sites)} site folders\n")

    # Counters
    ok_count = 0
    warn_count = 0
    fail_count = 0
    skip_count = 0

    for site_dir in sites:
        r = verify_site(site_dir)

        # Status symbol
        sym = {
            "OK": "[OK]",
            "WARN": "[WARN]",
            "FAIL": "[FAIL]",
            "NO_RUNS": "[SKIP]",
            "NO_MASTER": "[SKIP]",
            "CORRUPT_MASTER": "[FAIL]",
        }.get(r["status"], "[??]")

        print(f"  {sym} [{r['site']}]", end="")

        if r["status"] in ("NO_RUNS", "NO_MASTER"):
            print(f"  {r['issues'][0]}")
            skip_count += 1
            continue

        if r["status"] == "CORRUPT_MASTER":
            print(f"  {r['issues'][0]}")
            fail_count += 1
            continue

        # Main stats line
        print(f"  run={r['run_id']}")
        print(f"         Master:     {r['master_rows']:,} rows x {r['master_cols']} cols "
              f"({format_size(Path(r['master_path']).stat().st_size)})")

        if r["batch_count"] > 0:
            print(f"         Batches:    {r['batch_count']} files, "
                  f"{r['batch_total_rows']:,} rows total")

            # Per-batch breakdown (compact)
            batch_strs = []
            for bd in r["batch_details"]:
                if bd["error"]:
                    batch_strs.append(f"{bd['file']}=ERROR")
                else:
                    batch_strs.append(f"{bd['file']}={bd['rows']:,}")

            # Show batches in compact form (max 6 per line)
            for i in range(0, len(batch_strs), 6):
                chunk = ", ".join(batch_strs[i:i+6])
                print(f"                     {chunk}")

        if r["checkpoint_count"] is not None:
            print(f"         Checkpoint: {r['checkpoint_count']:,} processed files")

        if r["audio_count"] > 0:
            print(f"         Audio:      {r['audio_count']:,} files")

        # Issues
        if r["issues"]:
            for issue in r["issues"]:
                print(f"         >> {issue}")

        if r["status"] == "OK":
            ok_count += 1
        elif r["status"] == "WARN":
            warn_count += 1
        else:
            fail_count += 1

        print()

    # Summary
    print("=" * 80)
    print("  SUMMARY")
    print("=" * 80)
    print(f"  Total sites:  {len(sites)}")
    print(f"  [OK]:         {ok_count}")
    print(f"  [WARN]:       {warn_count}")
    print(f"  [FAIL]:       {fail_count}")
    print(f"  [SKIP]:       {skip_count}")
    print("=" * 80)


if __name__ == "__main__":
    main()
