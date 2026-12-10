"""
run_calculation.py
==================
Sharded Tethys runner for the Shanghai Ecological Station 2026 dataset
(~170,000 one-minute WAV files across 9 active devices / 7 parks).

Sub-commands
------------
    plan     Scan the audio tree, normalize extensions, build the shard
             manifest, and materialize one link directory per shard.
    run      Analyse one shard (``--shard-index``, for a SLURM array task),
             a named subset (``--shards``), or everything (``--all``).
    status   Read the manifest and the per-shard checkpoints and report
             progress; ``--pending`` prints the unfinished shard indices in
             sbatch --array syntax.

Why shards
----------
A single job cannot hold 170k files. Each file costs ~13 s of single-core work
across the nine analyzers, and that does not improve with threads: the
pipeline's ThreadPoolExecutor measured NEGATIVE speedup here (8 files took
95.8 s at 1 worker and 124.7 s at 8; madmom alone drops to 0.42x on 8 threads).
So the whole corpus is ~620 core-hours no matter how one node is configured,
and the only real parallelism is running many processes at once. Fixed shards
of ``--shard-size`` files turn that into many short SLURM array tasks that fail
and resume independently -- ~683 shards of ~54 min at the default size. Wall
clock is then set by how many of those run concurrently (submit_jobs.py
--throttle), not by cores per task.

Why link directories
--------------------
``Orchestrator.run()`` selects its work with ``input_dir.glob('*.wav')``
(orchestrator.py:1311) -- non-recursive, and with no way to pass a file list.
So each shard gets its own directory of symlinks (hardlinks, or copies, when
the filesystem refuses) pointing at the real recordings. The Orchestrator sees
a flat directory holding exactly that shard, and derives ``site_name`` from the
directory name, so every shard writes its own result set.

Checkpoint contract
-------------------
Checkpoints are keyed by file path inside one input directory, so a shard's
file set must never change once it has been processed:

  * Sharding is deterministic: files are sorted, then cut into fixed blocks.
  * The manifest is written once and reused. ``plan`` on an unchanged tree is
    a no-op.
  * ``plan --replan`` after new recordings arrive appends NEW shards for the
    new files and leaves existing shards byte-identical, so finished shards
    stay finished.
  * Each shard owns its checkpoint pair under output/checkpoints/<shard_id>/.
    A shard can be re-run, or deleted and re-run, without touching the others.

Usage
-----
    python run_calculation.py plan
    python run_calculation.py status
    python run_calculation.py run --shard-index 0
    python run_calculation.py run --all
    python run_calculation.py run --audio-dir ./sample_audio_10 --all

All analysis parameters live in ecostation_config.json -- edit the JSON, not
this script.
"""

import warnings

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning, module="madmom")
warnings.filterwarnings("ignore", message="Chunk (non-data) not understood, skipping it.")
warnings.filterwarnings("ignore", module="madmom")
warnings.filterwarnings("ignore", module="librosa")
warnings.filterwarnings("ignore", module="tensorflow")
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

import os

os.environ["MPLBACKEND"] = "Agg"  # Force headless backend before maad imports matplotlib
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["BIRDNET_QUIET"] = "1"

import argparse
import json
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

# ============================================================
#  PATHS (only these lines need editing)
# ============================================================
SCRIPT_DIR = Path(__file__).parent.resolve()
DEFAULT_CONFIG = SCRIPT_DIR / "ecostation_config.json"
# ~20 GB for the full corpus. Set TETHYS_ECO_OUTPUT to put it on scratch
# when the home quota is smaller than that; every script honours it, so
# the run, the tables and the sensitivity sweep stay together.
OUTPUT_DIR = Path(os.environ.get("TETHYS_ECO_OUTPUT") or (SCRIPT_DIR / "output"))
PROJECT_NAME = "ecostation_2026"
# ============================================================

SHARD_ROOT = OUTPUT_DIR / "shards"
MANIFEST_PATH = SHARD_ROOT / "manifest.json"
CHECKPOINT_ROOT = OUTPUT_DIR / "checkpoints"
MANIFEST_VERSION = 1

# Sized from measurement, not from the assumed thread speedup. A file costs
# ~13 s of single-core work (nine analyzers), and ThreadPoolExecutor does not
# reduce that -- see global.processing.num_workers in ecostation_config.json.
# Total work is therefore fixed at ~620 core-hours; wall clock is set purely by
# how many shards run at once, not by shard size.
#
# Two cluster limits bound the shard COUNT from above, and they bind before
# MaxArraySize does:
#   MaxArraySize = 1024   -- the array index range
#   MaxSubmit    = 500    -- EVERY array task counts against this quota, so an
#                            array larger than the quota is rejected outright
# 400 files/shard gives ~427 shards for a 170k-file corpus: under the quota
# with room left for the table-build job, and ~87 min per task so a preemption
# costs little.
DEFAULT_SHARD_SIZE = 400


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

# Recordings are named "<DEVICE_ID>_YYYYMMDD_HHMMSS". Device ids contain
# underscores (SH_GQ_01), so anchor on the two trailing numeric groups.
FILENAME_PATTERN = re.compile(r"^(?P<device>.+)_(?P<date>\d{8})_(?P<time>\d{6})$")


def device_of(path: Path) -> str:
    """Device id for a recording, read from the FILENAME.

    The corpus is laid out by deployment batch, not by device:

        s_voice2026/GQ20260416-1/data/origin/SH_GQ_01_20260506_101000.WAV
        s_voice2026/GQ20260608-1/data/origin/SH_GQ_01_20260608_144000.WAV

    so one device is spread over several batch directories and a directory
    name says nothing about which device wrote the file. Grouping by the id in
    the filename merges those batches back into one device automatically.
    Files that do not follow the contract fall back to their parent directory.
    """
    match = FILENAME_PATTERN.match(path.stem)
    return match.group("device") if match else path.parent.name


def discover_files(root: Path, exclude_devices=None) -> dict:
    """Return {device_id: [relative posix paths]}, sorted by device then name.

    Recursive and case-insensitive on the extension. Half the devices record
    ".WAV" and half ".wav"; rather than renaming the source recordings -- this
    is the original field data, and it may sit on a read-only or shared mount --
    the case is normalized when the shard link is created (see materialize_shard).

    ``exclude_devices`` drops whole device ids. It exists because recorders
    write their factory id until they are configured, so a deployment leaves
    behind short test clips named e.g. 0BE2_20260414_122700.wav. Those are not
    monitoring data, and without an explicit exclusion each one becomes its own
    "device" with its own table and empty station metadata. Excluding by
    configuration keeps the decision auditable and leaves the source untouched.
    """
    excluded = set(exclude_devices or ())
    sites: dict = {}
    dropped: dict = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() != ".wav":
            continue
        device = device_of(path)
        if device in excluded:
            dropped[device] = dropped.get(device, 0) + 1
            continue
        sites.setdefault(device, []).append(path)

    if dropped:
        print(f"  Excluded    : {sum(dropped.values())} recording(s) from "
              f"{sorted(dropped)} per input.exclude_devices")
    for device in sorted(excluded - set(dropped)):
        print(f"  [WARNING] exclude_devices lists '{device}' but it matched nothing")

    result = {}
    for device in sorted(sites):
        paths = sorted(sites[device], key=lambda p: p.name.lower())

        # Shard link directories are flat, and the checkpoint keys on the link
        # name, so two recordings that reduce to the same lowercase name would
        # silently collapse into one.
        seen: dict = {}
        for path in paths:
            key = path.stem.lower() + ".wav"
            if key in seen:
                raise ValueError(
                    f"[ERROR] Two recordings of {device} reduce to the same "
                    f"link name '{key}': {seen[key]} and {path}. "
                    f"Rename one of them; the shard directory is flat."
                )
            seen[key] = path
        result[device] = [p.relative_to(root).as_posix() for p in paths]
    return result


def build_shards(sites: dict, shard_size: int, existing: dict = None) -> list:
    """Cut each site's file list into fixed blocks of ``shard_size``.

    Shards never span sites, so every result set maps to exactly one device.

    ``existing`` maps shard_id -> file list from a previous manifest, in
    manifest order. Files already assigned keep their shard untouched (its
    checkpoint stays valid); only files not seen before are packed into fresh
    shards, numbered after the highest existing index for that site.

    Existing shards keep their positions and new ones are appended, so a
    shard's manifest index -- the SLURM array task id -- never changes. A
    --replan while an array job is queued therefore cannot redirect a task to a
    different shard.
    """
    existing = existing or {}
    assigned = {f for files in existing.values() for f in files}

    next_index = {}
    for shard_id in existing:
        site_id, _, seq = shard_id.rpartition("_")
        if site_id and seq.isdigit():
            next_index[site_id] = max(next_index.get(site_id, 0), int(seq) + 1)

    shards = [
        {"shard_id": sid, "site_id": sid.rpartition("_")[0], "files": files}
        for sid, files in existing.items()
    ]

    for site_id, files in sites.items():
        fresh = [f for f in files if f not in assigned]
        if not fresh:
            continue
        seq = next_index.get(site_id, 0)
        for start in range(0, len(fresh), shard_size):
            block = fresh[start:start + shard_size]
            shards.append(
                {
                    "shard_id": f"{site_id}_{seq:03d}",
                    "site_id": site_id,
                    "files": block,
                }
            )
            seq += 1
        next_index[site_id] = seq

    return shards


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(
            f"[ERROR] Shard manifest not found: {MANIFEST_PATH}\n"
            f"        Run: python run_calculation.py plan"
        )
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("version") != MANIFEST_VERSION:
        raise ValueError(
            f"[ERROR] Manifest version {manifest.get('version')} != {MANIFEST_VERSION}"
        )
    return manifest


def save_manifest(manifest: dict) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# Shard materialization
# ---------------------------------------------------------------------------

def materialize_shard(shard: dict, audio_root: Path, link_mode: str) -> tuple:
    """Create the shard's link directory so Orchestrator can glob it.

    Returns (created, mode_used). Idempotent: links already pointing at the
    right file are left alone, and stale entries not in the manifest are
    removed -- a shard directory that does not match the manifest would break
    the checkpoint's file-path contract.
    """
    shard_dir = SHARD_ROOT / shard["shard_id"]
    shard_dir.mkdir(parents=True, exist_ok=True)

    # The link is always named "<stem>.wav" even when the source is ".WAV":
    # Orchestrator globs '*.wav' and that is case-sensitive on Linux. Doing it
    # here means the source recordings are never touched.
    wanted = {Path(rel).stem + ".wav": audio_root / rel for rel in shard["files"]}

    for entry in shard_dir.iterdir():
        if entry.name not in wanted:
            entry.unlink()

    created = 0
    mode_used = link_mode
    for name, source in wanted.items():
        link = shard_dir / name
        if link.exists() or link.is_symlink():
            continue
        if not source.exists():
            raise FileNotFoundError(f"[ERROR] Source recording missing: {source}")
        mode_used = _link_one(source, link, link_mode)
        created += 1
    return created, mode_used


def _link_one(source: Path, link: Path, link_mode: str) -> str:
    """Link ``source`` to ``link``, degrading symlink -> hardlink -> copy.

    Symlinks need a privilege on Windows; hardlinks cannot cross volumes.
    Rather than aborting a 170k-file plan on a filesystem detail, fall through
    to whatever the filesystem does support and report which mode was used.
    """
    order = {
        "symlink": ["symlink", "hardlink", "copy"],
        "hardlink": ["hardlink", "symlink", "copy"],
        "copy": ["copy"],
    }[link_mode]

    last_error = None
    for mode in order:
        try:
            if mode == "symlink":
                link.symlink_to(source)
            elif mode == "hardlink":
                os.link(source, link)
            else:
                shutil.copy2(source, link)
            return mode
        except (OSError, NotImplementedError) as exc:
            last_error = exc
    raise OSError(f"[ERROR] Cannot link {source} -> {link}: {last_error}")


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------

def shard_progress(shard: dict) -> tuple:
    """Return (processed, failed, total) read from the shard's checkpoints."""
    total = len(shard["files"])
    ckpt_dir = CHECKPOINT_ROOT / shard["shard_id"]
    processed = _count_checkpoint(ckpt_dir / "tethys_checkpoint.json")
    failed = _count_checkpoint(ckpt_dir / "tethys_failed_files.json")
    return processed, failed, total


def _count_checkpoint(path: Path) -> int:
    if not path.exists():
        return 0
    # A checkpoint truncated by a killed job is information, not a crash:
    # report zero progress and let the shard re-run.
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"  [WARNING] Unreadable checkpoint, treating as empty: {path}")
        return 0
    return len(payload.get("processed_files", []))


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config(config_arg: str):
    """set_config_path must run BEFORE any other tethys import.

    Reference: examples/full_analysis_example.py
    """
    config_path = Path(config_arg)
    if not config_path.is_absolute():
        config_path = (SCRIPT_DIR / config_path).resolve()
    if not config_path.exists():
        raise FileNotFoundError(f"[ERROR] Config file not found: {config_path}")

    from tethys_system.utils.config import set_config_path, get_config

    set_config_path(str(config_path))
    return config_path, get_config()


def resolve_audio_root(cfg, override: str) -> Path:
    audio_dir = override if override else cfg.input.audio_dir
    root = Path(audio_dir)
    if not root.is_absolute():
        root = (SCRIPT_DIR / root).resolve()
    if not root.exists():
        raise FileNotFoundError(f"[ERROR] Input directory not found: {root}")
    return root


# ---------------------------------------------------------------------------
# Sub-command: plan
# ---------------------------------------------------------------------------

def cmd_plan(args):
    config_path, cfg = load_config(args.config)
    audio_root = resolve_audio_root(cfg, args.audio_dir)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # SLURM does not create the directory its --output path points into, and a
    # missing one fails the task before it prints anything.
    (SCRIPT_DIR / "logs").mkdir(exist_ok=True)

    print("=" * 66)
    print("ECOSTATION 2026 - PLAN")
    print("=" * 66)
    print(f"  Config      : {config_path}")
    print(f"  Audio root  : {audio_root}")
    print(f"  Shard size  : {args.shard_size} files")
    print(f"  Link mode   : {args.link_mode}")

    exclude = list(getattr(cfg.input, "exclude_devices", []) or [])
    sites = discover_files(audio_root, exclude_devices=exclude)
    total_files = sum(len(v) for v in sites.values())
    if not sites:
        raise RuntimeError(f"[ERROR] No .wav/.WAV files found under: {audio_root}")
    upper = sum(1 for files in sites.values() for f in files if not f.endswith(".wav"))
    print(f"  Discovered  : {total_files} recording(s) in {len(sites)} device(s), "
          f"{upper} with an uppercase extension (linked as .wav, source untouched)")

    existing = {}
    if MANIFEST_PATH.exists():
        previous = load_manifest()
        if Path(previous["audio_root"]) != audio_root:
            raise ValueError(
                f"[ERROR] Manifest was built for a different audio root:\n"
                f"        manifest: {previous['audio_root']}\n"
                f"        current : {audio_root}\n"
                f"        Point --audio-dir at the same tree, or delete {SHARD_ROOT}."
            )
        if not args.replan:
            print(f"  Manifest    : reusing {MANIFEST_PATH.name} "
                  f"({len(previous['shards'])} shards) -- pass --replan to add new files")
            manifest = previous
            _report_plan(manifest, audio_root, args.link_mode, total_files)
            return
        existing = {s["shard_id"]: s["files"] for s in previous["shards"]}
        print(f"  Manifest    : extending {len(existing)} existing shards")

    shards = build_shards(sites, args.shard_size, existing)
    now = datetime.now().isoformat(timespec="seconds")
    manifest = {
        "version": MANIFEST_VERSION,
        "created": now,
        "updated": now,
        "audio_root": str(audio_root),
        "shard_size": args.shard_size,
        "project_name": PROJECT_NAME,
        "shards": shards,
    }
    save_manifest(manifest)
    _report_plan(manifest, audio_root, args.link_mode, total_files)


def _report_plan(manifest: dict, audio_root: Path, link_mode: str, total_files: int):
    shards = manifest["shards"]
    print("-" * 66)
    print("  Materializing shard directories...")
    created_total = 0
    modes = set()
    for shard in shards:
        created, mode = materialize_shard(shard, audio_root, link_mode)
        created_total += created
        if created:
            modes.add(mode)

    by_site = {}
    for shard in shards:
        by_site.setdefault(shard["site_id"], []).append(shard)

    print(f"  Links created : {created_total} ({', '.join(sorted(modes)) or 'all present'})")
    print("-" * 66)
    print(f"  {'Site':<12} {'Shards':>7} {'Files':>9}")
    for site_id in sorted(by_site):
        site_shards = by_site[site_id]
        n_files = sum(len(s["files"]) for s in site_shards)
        print(f"  {site_id:<12} {len(site_shards):>7} {n_files:>9}")
    print("-" * 66)
    print(f"  {'TOTAL':<12} {len(shards):>7} {total_files:>9}")
    print(f"  Manifest      : {MANIFEST_PATH}")
    print(f"  Array range   : 0-{len(shards) - 1}")
    print("=" * 66)


# ---------------------------------------------------------------------------
# Sub-command: run
# ---------------------------------------------------------------------------

def select_shards(manifest: dict, args) -> list:
    shards = manifest["shards"]
    if args.shard_index is not None:
        if not 0 <= args.shard_index < len(shards):
            raise IndexError(
                f"[ERROR] --shard-index {args.shard_index} out of range 0-{len(shards) - 1}"
            )
        return [shards[args.shard_index]]
    if args.shards:
        wanted = set(args.shards)
        chosen = [s for s in shards if s["shard_id"] in wanted]
        missing = wanted - {s["shard_id"] for s in chosen}
        if missing:
            raise ValueError(f"[ERROR] Unknown shard ids: {sorted(missing)}")
        return chosen
    if args.all:
        return shards
    raise ValueError("[ERROR] Pass one of --shard-index, --shards, or --all")


def cmd_run(args):
    start_time = time.time()
    config_path, cfg = load_config(args.config)
    manifest = load_manifest()
    audio_root = resolve_audio_root(cfg, args.audio_dir)

    if Path(manifest["audio_root"]) != audio_root:
        raise ValueError(
            f"[ERROR] Audio root does not match the manifest:\n"
            f"        manifest: {manifest['audio_root']}\n"
            f"        current : {audio_root}"
        )

    selected = select_shards(manifest, args)
    checkpoint_name = getattr(cfg.global_, "checkpoint_path", "tethys_checkpoint.json")
    failed_name = getattr(cfg.global_, "failed_files_checkpoint", "tethys_failed_files.json")

    print("=" * 66)
    print("ECOSTATION 2026 - RUN")
    print("=" * 66)
    print(f"  Config      : {config_path}")
    print(f"  Audio root  : {audio_root}")
    print(f"  Shards      : {len(selected)} of {len(manifest['shards'])}")
    print(f"  Batch size  : {getattr(cfg.global_, 'batch_size', 'default')}")
    print(f"  Workers     : {getattr(getattr(cfg.global_, 'processing', None), 'num_workers', 1)}")
    print(f"  Started     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 66)

    from tethys_system.pipeline.orchestrator import Orchestrator

    summary = []
    for idx, shard in enumerate(selected, start=1):
        shard_id = shard["shard_id"]
        processed, failed, total = shard_progress(shard)

        if processed + failed >= total and not args.force:
            print(f"\n[SKIP] {shard_id}: already complete ({processed} done, {failed} failed)")
            summary.append(
                {"shard": shard_id, "status": "already_complete",
                 "processed": processed, "total": total, "run_id": "-"}
            )
            continue

        print("")
        print("#" * 66)
        print(f"# SHARD {idx}/{len(selected)}: {shard_id}  "
              f"({processed}/{total} done, {failed} failed)")
        print("#" * 66)

        # The link directory must match the manifest exactly, or the
        # checkpoint's file paths stop meaning what they meant last run.
        created, mode = materialize_shard(shard, audio_root, args.link_mode)
        if created:
            print(f"  Restored {created} missing link(s) via {mode}")

        ckpt_dir = CHECKPOINT_ROOT / shard_id
        ckpt_dir.mkdir(parents=True, exist_ok=True)

        orchestrator = Orchestrator(
            input_dir=str(SHARD_ROOT / shard_id),
            output_dir=str(OUTPUT_DIR),
            checkpoint_path=str(ckpt_dir / checkpoint_name),
            failed_files_checkpoint=str(ckpt_dir / failed_name),
            project_name=PROJECT_NAME,
            site_name=shard_id,
        )
        result = orchestrator.run()
        run_info = result.get("run_info", {})
        summary.append(
            {
                "shard": shard_id,
                "status": result.get("status", "unknown"),
                "processed": result.get("processed", 0),
                "total": result.get("total", total),
                "run_id": run_info.get("run_id", "N/A"),
            }
        )

    elapsed = time.time() - start_time
    print("")
    print("=" * 66)
    print("RUN COMPLETE")
    print("=" * 66)
    print(f"  {'Shard':<16} {'Status':<18} {'Processed':>12}  Run ID")
    for row in summary:
        counts = f"{row['processed']}/{row['total']}"
        print(f"  {row['shard']:<16} {row['status']:<18} {counts:>12}  {row['run_id']}")
    print("-" * 66)
    print(f"  Elapsed : {elapsed:.1f} seconds")
    print(f"  Results : {OUTPUT_DIR / PROJECT_NAME}/<SHARD_ID>/runs/<run_id>/")
    print("=" * 66)

    failures = [r for r in summary if r["status"] not in ("completed", "already_complete")]
    if failures:
        print(f"[ERROR] {len(failures)} shard(s) did not complete: "
              f"{[r['shard'] for r in failures]}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Sub-command: status
# ---------------------------------------------------------------------------

def cmd_status(args):
    manifest = load_manifest()
    shards = manifest["shards"]

    rows = []
    for index, shard in enumerate(shards):
        processed, failed, total = shard_progress(shard)
        done = processed + failed >= total
        rows.append(
            {
                "index": index,
                "shard_id": shard["shard_id"],
                "site_id": shard["site_id"],
                "processed": processed,
                "failed": failed,
                "total": total,
                "done": done,
            }
        )

    pending = [r["index"] for r in rows if not r["done"]]

    if args.pending:
        # sbatch --array syntax: collapse runs of consecutive indices.
        print(_format_array_spec(pending))
        return

    print("=" * 66)
    print("ECOSTATION 2026 - STATUS")
    print("=" * 66)
    print(f"  Manifest   : {MANIFEST_PATH}")
    print(f"  Audio root : {manifest['audio_root']}")
    print(f"  Updated    : {manifest.get('updated', '?')}")
    print("-" * 66)
    print(f"  {'Idx':>4} {'Shard':<16} {'Done':>8} {'Fail':>6} {'Total':>7}  State")
    for row in rows:
        state = "complete" if row["done"] else "pending"
        print(f"  {row['index']:>4} {row['shard_id']:<16} {row['processed']:>8} "
              f"{row['failed']:>6} {row['total']:>7}  {state}")
    print("-" * 66)

    total_files = sum(r["total"] for r in rows)
    total_done = sum(r["processed"] for r in rows)
    total_failed = sum(r["failed"] for r in rows)
    pct = (100.0 * total_done / total_files) if total_files else 0.0
    print(f"  Shards   : {len(rows) - len(pending)}/{len(rows)} complete")
    print(f"  Files    : {total_done}/{total_files} ({pct:.1f}%), {total_failed} failed")
    if pending:
        print(f"  Pending  : --array={_format_array_spec(pending)}")
    else:
        print("  Pending  : none -- ready for postprocess_build_master_table.py")
    print("=" * 66)


def _format_array_spec(indices) -> str:
    """Collapse [0,1,2,5,7,8] into '0-2,5,7-8' for sbatch --array."""
    if not indices:
        return ""
    parts = []
    start = previous = indices[0]
    for value in indices[1:]:
        if value == previous + 1:
            previous = value
            continue
        parts.append(f"{start}" if start == previous else f"{start}-{previous}")
        start = previous = value
    parts.append(f"{start}" if start == previous else f"{start}-{previous}")
    return ",".join(parts)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Sharded Tethys analysis for the Ecological Station 2026 dataset."
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG),
                        help="Tethys JSON config (default: ecostation_config.json).")
    parser.add_argument("--audio-dir", default=None,
                        help="Override input.audio_dir from the config.")
    parser.add_argument("--link-mode", default="symlink",
                        choices=["symlink", "hardlink", "copy"],
                        help="How shard directories reference the recordings "
                             "(default: symlink, degrading automatically).")

    sub = parser.add_subparsers(dest="command", required=True)

    plan = sub.add_parser("plan", help="Build the shard manifest and link directories.")
    plan.add_argument("--shard-size", type=int, default=DEFAULT_SHARD_SIZE,
                      help=f"Files per shard (default: {DEFAULT_SHARD_SIZE}).")
    plan.add_argument("--replan", action="store_true",
                      help="Append new recordings as NEW shards; existing shards are untouched.")
    plan.set_defaults(func=cmd_plan)

    run = sub.add_parser("run", help="Analyse one or more shards.")
    group = run.add_mutually_exclusive_group(required=True)
    group.add_argument("--shard-index", type=int,
                       help="Manifest index, e.g. ${SLURM_ARRAY_TASK_ID}.")
    group.add_argument("--shards", nargs="+", help="Explicit shard ids.")
    group.add_argument("--all", action="store_true", help="Every shard, sequentially.")
    run.add_argument("--force", action="store_true",
                     help="Re-enter shards the checkpoints already report as complete.")
    run.set_defaults(func=cmd_run)

    status = sub.add_parser("status", help="Report per-shard checkpoint progress.")
    status.add_argument("--pending", action="store_true",
                        help="Print only the unfinished indices in sbatch --array syntax.")
    status.set_defaults(func=cmd_status)

    return parser.parse_args()


def main():
    args = parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
