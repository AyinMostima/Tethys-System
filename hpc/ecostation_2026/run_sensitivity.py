"""
run_sensitivity.py
==================
Parameter sensitivity and noise robustness for the Ecological Station 2026
dataset, on a small stratified random subset of the uploaded recordings.

Why a subset, and why stratified
--------------------------------
Sensitivity cost is ``n_files * (1 + n_variants)``. The reference config carries
40 variants, so the full 170k-recording corpus would mean ~7 million
evaluations -- far more than the production run it is supposed to check. A
percentage-based subset does not help either: 5 percent is still 8.5k files and
~350k evaluations.

What a sensitivity analysis actually needs is coverage of the conditions the
parameters have to survive, not volume. This dataset varies along two axes that
matter for acoustic indices:

  * device / park -- soundscape composition differs between an inner-city park
    and a suburban forest (traffic load, species pool, vegetation)
  * time of day -- dawn chorus, daytime traffic, and near-silent nights push
    very different signal statistics through the same thresholds

So the sample is drawn as a stratified random sample over (device x daypart),
with a fixed seed. ``n_per_site`` files per device, spread evenly across four
6-hour dayparts, quotas rebalanced within a device when a daypart is short.
That is the textbook design for this situation and it keeps the total in the
low hundreds.

Sample stability
----------------
The checkpoint keys evaluations by (variant_id, filename), so the sampled file
set must not change between resumes. The draw is therefore written to
``output/sensitivity/sensitivity_sample.json`` on first run and reused
afterwards. ``--resample`` forces a new draw and is refused while a checkpoint
with completed evaluations exists, unless ``--reset`` clears it too.

Parallelism
-----------
Files within one variant are independent, so each variant's pending files are
processed with ``compute_for_variant_batch(n_jobs=global.processing.num_workers)``
in chunks of ``--chunk-size``. The checkpoint is written after every chunk, so
a killed job loses at most one chunk rather than a whole variant.

Usage
-----
    python run_sensitivity.py --plan-only      # draw + print the sample, compute nothing
    python run_sensitivity.py                  # run (resumes automatically)
    python run_sensitivity.py --n-per-site 10  # smaller budget
    python run_sensitivity.py --resample --reset

All analysis parameters live in ecostation_sensitivity.json -- edit the JSON,
not this script.
"""

import warnings

warnings.filterwarnings("ignore")
warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", module="madmom")
warnings.filterwarnings("ignore", module="librosa")
warnings.filterwarnings("ignore", module="tensorflow")

import os

os.environ["MPLBACKEND"] = "Agg"  # Force headless backend before maad imports matplotlib
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["BIRDNET_QUIET"] = "1"

import argparse
import contextlib
import io
import json
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import parallel_backend

# ============================================================
#  CONFIG-DRIVEN PATHS (only these lines need editing)
# ============================================================
SCRIPT_DIR = Path(__file__).parent.resolve()
DEFAULT_CONFIG = SCRIPT_DIR / "ecostation_sensitivity.json"
# Files per checkpoint write. Short transactions: a killed job loses one chunk.
DEFAULT_CHUNK_SIZE = 32
# ============================================================

# Filename contract: <DEVICE_ID>_YYYYMMDD_HHMMSS.wav
FILENAME_PATTERN = re.compile(r"^(?P<device>.+)_(?P<date>\d{8})_(?P<time>\d{6})$")
SAMPLE_VERSION = 1


# ---------------------------------------------------------------------------
# Helpers carried over from hpc/xin_xi_tong/run_sensitivity.py
# ---------------------------------------------------------------------------

def _config_node_to_dict(node):
    """Recursively convert a ConfigNode back to a plain dict.

    flatten_parameter_grid() uses isinstance(x, dict), which fails on
    ConfigNode, so the grid has to be converted before it is flattened.
    """
    if hasattr(node, "__dict__") and hasattr(node, "items"):
        return {key: _config_node_to_dict(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_config_node_to_dict(item) for item in node]
    return node


@contextlib.contextmanager
def suppress_stdout():
    """Temporarily suppress stdout to hide analyzer verbose output."""
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()
    try:
        yield
    finally:
        sys.stdout = old_stdout


def filter_scalar_metrics(result_dict):
    """Keep only scalar metrics; drop arrays and dicts that would bloat the table."""
    scalar = {}
    for key, value in result_dict.items():
        if isinstance(value, np.ndarray):
            if value.size == 1:
                scalar[key] = float(value.flatten()[0])
            continue
        if isinstance(value, (list, tuple)):
            if len(value) > 10:
                continue
            scalar[key] = str(value)
            continue
        if isinstance(value, (int, float, str, bool, type(None))):
            scalar[key] = value
    return scalar


def analyzers_touched_by(overrides):
    """Which analyzers a variant actually perturbs.

    Grid paths look like 'analyzer.<name>.<field>...', and the names match
    sensitivity_computer.ANALYZER_NAME_MAP, so the analyzer a variant changes
    is readable straight off the override path.

    Running the other eight analyzers for such a variant reproduces the
    baseline numbers exactly and costs the same as the baseline run -- with 40
    variants that is most of the compute budget spent re-deriving values that
    cannot have moved. Returning a restricted list turns each variant into the
    one analyzer under test; the baseline (no overrides) still runs everything,
    which is what the variants are compared against.
    """
    names = set()
    for path in overrides or {}:
        parts = path.split(".")
        if len(parts) >= 2 and parts[0] == "analyzer":
            names.add(parts[1])
    return sorted(names)


def build_parameter_grid(cfg, cfg_get, flatten_parameter_grid):
    """Build the flat parameter grid from analysis.sensitivity.parameter_grid.

    flatten_parameter_grid() converts
        {"acoustic": {"spectrogram.nperseg": [1024, 2048]}, ...}
    into
        {"analyzer.acoustic.spectrogram.nperseg": [1024, 2048], ...}
    """
    node = cfg_get(cfg, "analysis.sensitivity.parameter_grid", None)
    if node is None:
        print("  [WARNING] No parameter_grid in config. Using empty grid.")
        return {}
    return flatten_parameter_grid(_config_node_to_dict(node))


# ---------------------------------------------------------------------------
# Stratified sampling
# ---------------------------------------------------------------------------

def parse_record_time(path: Path):
    """Return (device_id, datetime) from <DEVICE_ID>_YYYYMMDD_HHMMSS.wav.

    Files that do not follow the contract return (parent directory name, None)
    and land in the 'unknown' daypart rather than being silently dropped.
    """
    match = FILENAME_PATTERN.match(path.stem)
    if not match:
        return path.parent.name, None
    stamp = f"{match.group('date')}{match.group('time')}"
    try:
        return match.group("device"), datetime.strptime(stamp, "%Y%m%d%H%M%S")
    except ValueError:
        return match.group("device"), None


def daypart_of(moment, dayparts) -> str:
    """Map a timestamp onto one of the configured 6-hour dayparts."""
    if moment is None:
        return "unknown"
    index = min(moment.hour // (24 // len(dayparts)), len(dayparts) - 1)
    return dayparts[index]


def stratified_sample(files, audio_root: Path, n_per_site: int, max_total: int,
                      dayparts, seed: int):
    """Draw n_per_site files per device, spread evenly across dayparts.

    Quotas are computed per (device, daypart). A daypart holding fewer files
    than its quota gives the shortfall back to the device's other dayparts, so
    a device with no night recordings still contributes its full n_per_site
    rather than silently under-sampling.

    max_total caps the whole draw: when devices * n_per_site exceeds it, the
    per-device budget is scaled down instead of the cap truncating whichever
    devices happen to sort last.
    """
    strata = {}
    for path in files:
        device, moment = parse_record_time(path)
        strata.setdefault(device, {}).setdefault(daypart_of(moment, dayparts), []).append(
            (path, moment)
        )

    n_sites = len(strata)
    effective_n = n_per_site
    if n_sites and n_sites * n_per_site > max_total:
        effective_n = max(1, max_total // n_sites)

    rng = random.Random(seed)
    selected = []
    for device in sorted(strata):
        buckets = strata[device]
        # Deterministic order before shuffling: rglob order is filesystem-dependent.
        for key in buckets:
            buckets[key].sort(key=lambda item: item[0].name)
            rng.shuffle(buckets[key])

        quota, remainder = divmod(effective_n, len(buckets)) if buckets else (0, 0)
        take = {key: quota for key in buckets}
        # Hand the remainder to the fullest dayparts first.
        for key in sorted(buckets, key=lambda k: len(buckets[k]), reverse=True)[:remainder]:
            take[key] += 1

        picked, shortfall = [], 0
        for key in sorted(buckets):
            available = buckets[key]
            got = available[: take[key]]
            picked.extend((key, item) for item in got)
            shortfall += take[key] - len(got)

        # Redistribute the shortfall over dayparts that still have spare files.
        if shortfall:
            spare = [
                (key, item)
                for key in sorted(buckets)
                for item in buckets[key][take[key]:]
            ]
            rng.shuffle(spare)
            picked.extend(spare[:shortfall])

        for key, (path, moment) in picked:
            selected.append(
                {
                    "path": path.relative_to(audio_root).as_posix(),
                    "site_id": device,
                    "daypart": key,
                    "record_datetime": moment.isoformat() if moment else "",
                }
            )

    selected.sort(key=lambda row: (row["site_id"], row["path"]))
    return selected, effective_n


def load_or_draw_sample(manifest_path: Path, audio_root: Path, subset, resample: bool):
    """Reuse the stored draw, or make a new one and persist it.

    The checkpoint keys results by filename, so a changed sample would silently
    orphan completed evaluations. The draw is therefore written once and reused
    until --resample is passed explicitly.
    """
    if manifest_path.exists() and not resample:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        if payload.get("version") != SAMPLE_VERSION:
            raise ValueError(
                f"[ERROR] Sample manifest version {payload.get('version')} != {SAMPLE_VERSION}"
            )
        if Path(payload["audio_root"]) != audio_root:
            raise ValueError(
                f"[ERROR] Sample was drawn from a different audio root:\n"
                f"        manifest: {payload['audio_root']}\n"
                f"        current : {audio_root}"
            )
        return payload, True

    from tethys_system.analysis.sensitivity_runner import list_audio_files

    all_files = [Path(p) for p in list_audio_files(str(audio_root))]
    if not all_files:
        raise RuntimeError(f"[ERROR] No audio files found under: {audio_root}")

    rows, effective_n = stratified_sample(
        all_files,
        audio_root,
        n_per_site=subset["n_per_site"],
        max_total=subset["max_total"],
        dayparts=subset["dayparts"],
        seed=subset["seed"],
    )
    payload = {
        "version": SAMPLE_VERSION,
        "created": datetime.now().isoformat(timespec="seconds"),
        "audio_root": str(audio_root),
        "strategy": subset["strategy"],
        "seed": subset["seed"],
        "n_per_site_requested": subset["n_per_site"],
        "n_per_site_effective": effective_n,
        "max_total": subset["max_total"],
        "dayparts": subset["dayparts"],
        "population_size": len(all_files),
        "files": rows,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload, False


def report_sample(payload):
    rows = payload["files"]
    print(f"  Population    : {payload['population_size']} file(s)")
    print(f"  Strategy      : {payload['strategy']}, seed={payload['seed']}")
    print(f"  Per device    : {payload['n_per_site_effective']} "
          f"(requested {payload['n_per_site_requested']}, cap {payload['max_total']})")
    print(f"  Sampled       : {len(rows)} file(s) "
          f"({100.0 * len(rows) / max(1, payload['population_size']):.2f}% of population)")
    print("-" * 70)

    dayparts = payload["dayparts"] + ["unknown"]
    by_site = {}
    for row in rows:
        by_site.setdefault(row["site_id"], {}).setdefault(row["daypart"], 0)
        by_site[row["site_id"]][row["daypart"]] += 1

    header = "  {:<14}".format("Device") + "".join(f"{d:>9}" for d in dayparts) + f"{'total':>8}"
    print(header)
    for site_id in sorted(by_site):
        counts = by_site[site_id]
        line = "  {:<14}".format(site_id)
        line += "".join(f"{counts.get(d, 0):>9}" for d in dayparts)
        line += f"{sum(counts.values()):>8}"
        print(line)
    totals = {d: sum(c.get(d, 0) for c in by_site.values()) for d in dayparts}
    print("  {:<14}".format("TOTAL")
          + "".join(f"{totals[d]:>9}" for d in dayparts)
          + f"{len(rows):>8}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Stratified-subset sensitivity analysis for the Ecological Station 2026 dataset."
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG),
                        help="Sensitivity JSON config (default: ecostation_sensitivity.json).")
    parser.add_argument("--audio-dir", default=None,
                        help="Override input.audio_dir from the config.")
    parser.add_argument("--plan-only", action="store_true",
                        help="Draw and print the sample, then exit without computing.")
    parser.add_argument("--n-per-site", type=int, default=None,
                        help="Override subset.n_per_site (only affects a fresh draw).")
    parser.add_argument("--max-total", type=int, default=None,
                        help="Override subset.max_total (only affects a fresh draw).")
    parser.add_argument("--seed", type=int, default=None,
                        help="Override subset.seed (only affects a fresh draw).")
    parser.add_argument("--max-variants", type=int, default=None,
                        help="Override analysis.sensitivity.max_variants.")
    parser.add_argument("--shard", type=int, default=0,
                        help="Variant shard handled by this process, e.g. ${SLURM_ARRAY_TASK_ID}.")
    parser.add_argument("--num-shards", type=int, default=1,
                        help="Total number of variant shards (default: 1 = run everything here).")
    parser.add_argument("--print-variant-count", action="store_true",
                        help="Print just the total variant count and exit. Used by "
                             "submit_jobs.py to size the array; does no sampling.")
    parser.add_argument("--merge-only", action="store_true",
                        help="Skip evaluation; merge every shard's result log into the master table.")
    parser.add_argument("--n-jobs", type=int, default=None,
                        help="Override global.processing.num_workers for this run.")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE,
                        help=f"Files per checkpoint write (default: {DEFAULT_CHUNK_SIZE}).")
    parser.add_argument("--full-analyzers", action="store_true",
                        help="Run every analyzer for every variant. Much slower, and the "
                             "extra columns just reproduce the baseline values.")
    parser.add_argument("--resample", action="store_true",
                        help="Draw a new sample, discarding the stored one.")
    parser.add_argument("--reset", action="store_true",
                        help="Delete the checkpoint and result log before running.")
    return parser.parse_args()


def main():
    args = parse_args()
    start_time = time.time()

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = (SCRIPT_DIR / config_path).resolve()
    if not config_path.exists():
        raise FileNotFoundError(f"[ERROR] Config file not found: {config_path}")

    # set_config_path must run BEFORE any other tethys import.
    # Reference: examples/full_analysis_example.py
    from tethys_system.utils.config import set_config_path, get_config

    set_config_path(str(config_path))

    from tethys_system.analysis.sensitivity_runner import (
        baseline_values_from_config,
        cfg_get,
        flatten_parameter_grid,
        generate_variants,
    )
    from tethys_system.analysis.sensitivity_computer import create_shared_computer
    from tethys_system.utils.checkpoint import SensitivityCheckpointManager

    cfg = get_config()

    audio_dir = args.audio_dir if args.audio_dir else cfg.input.audio_dir
    audio_root = Path(audio_dir)
    if not audio_root.is_absolute():
        audio_root = (SCRIPT_DIR / audio_root).resolve()
    if not audio_root.exists():
        raise FileNotFoundError(f"[ERROR] Input directory not found: {audio_root}")

    # TETHYS_ECO_OUTPUT relocates the whole output tree (see run_calculation.py);
    # the config path is then interpreted relative to that root.
    rel = str(cfg_get(cfg, "analysis.sensitivity.output_dir", "output/sensitivity"))
    override = os.environ.get("TETHYS_ECO_OUTPUT")
    if override:
        output_dir = (Path(override) / Path(rel).name).resolve()
    else:
        output_dir = (SCRIPT_DIR / rel).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    subset = {
        "strategy": str(cfg_get(cfg, "analysis.sensitivity.subset.strategy",
                                "stratified_by_site_and_daypart")),
        "n_per_site": int(args.n_per_site or cfg_get(
            cfg, "analysis.sensitivity.subset.n_per_site", 20)),
        "max_total": int(args.max_total or cfg_get(
            cfg, "analysis.sensitivity.subset.max_total", 200)),
        "dayparts": list(cfg_get(cfg, "analysis.sensitivity.subset.dayparts",
                                 ["00-06", "06-12", "12-18", "18-24"])),
        "seed": int(args.seed if args.seed is not None else cfg_get(
            cfg, "analysis.sensitivity.subset.seed", 42)),
    }
    max_variants = int(args.max_variants or cfg_get(
        cfg, "analysis.sensitivity.max_variants", 40))
    n_jobs = max(1, int(args.n_jobs or cfg_get(cfg, "global_.processing.num_workers", 1)))

    sample_manifest = output_dir / str(cfg_get(
        cfg, "analysis.sensitivity.subset.sample_manifest", "sensitivity_sample.json"))
    # Variant shards are separate processes, so each owns its checkpoint pair.
    # A shard can fail, be re-run, or be added without touching the others.
    if args.num_shards < 1 or not 0 <= args.shard < args.num_shards:
        raise ValueError(
            f"[ERROR] --shard {args.shard} out of range for --num-shards {args.num_shards}"
        )
    shard_tag = f"s{args.shard:02d}"
    checkpoint_file = output_dir / f"sensitivity_checkpoint_{shard_tag}.json"
    jsonl_file = output_dir / f"sensitivity_results_{shard_tag}.jsonl"
    master_pkl = output_dir / "sensitivity_results.pkl"
    master_xlsx = output_dir / "sensitivity_results.xlsx"

    # Sizing the SLURM array only needs the variant count, so answer that before
    # the sampling walk over the whole audio tree.
    if args.print_variant_count:
        grid = build_parameter_grid(cfg, cfg_get, flatten_parameter_grid)
        print(1 + len(generate_variants(
            grid,
            max_variants=max_variants,
            baseline_values=baseline_values_from_config(cfg, grid),
        )))
        return

    if args.reset:
        for path in (checkpoint_file, jsonl_file):
            if path.exists():
                path.unlink()
                print(f"  [RESET] Removed {path.name}")

    print("=" * 70)
    print("  ECOSTATION 2026 - SENSITIVITY ANALYSIS")
    print("=" * 70)
    print(f"  Config        : {config_path}")
    print(f"  Audio root    : {audio_root}")
    print(f"  Output dir    : {output_dir}")
    print(f"  Max variants  : {max_variants}")
    print(f"  Parallel jobs : {n_jobs}")
    print(f"  Chunk size    : {args.chunk_size}")
    print(f"  Started at    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 70)

    # ---- sample ----
    # Changing the draw would orphan completed evaluations, so refuse to
    # resample on top of a live checkpoint rather than corrupting the run.
    if args.resample and checkpoint_file.exists() and not args.reset:
        raise SystemExit(
            "[ERROR] --resample would invalidate the existing checkpoint "
            f"({checkpoint_file.name}).\n"
            "        Pass --reset as well to discard the completed evaluations, "
            "or keep the stored sample."
        )

    sample, reused = load_or_draw_sample(sample_manifest, audio_root, subset, args.resample)
    print(f"  Sample        : {'reused ' + sample_manifest.name if reused else 'new draw'}")
    report_sample(sample)

    audio_files = [str(audio_root / row["path"]) for row in sample["files"]]
    missing = [p for p in audio_files if not Path(p).exists()]
    if missing:
        raise FileNotFoundError(
            f"[ERROR] {len(missing)} sampled file(s) no longer exist, e.g. {missing[0]}\n"
            f"        Re-draw with --resample --reset if the tree really changed."
        )

    # A stratified sample must carry one row per file. Duplicate basenames would
    # collide in the checkpoint, which keys on the filename alone.
    names = [Path(p).name for p in audio_files]
    if len(set(names)) != len(names):
        duplicates = sorted({n for n in names if names.count(n) > 1})
        raise ValueError(
            f"[ERROR] Sampled files share basenames across devices: {duplicates[:5]}\n"
            f"        The sensitivity checkpoint keys on filename and cannot tell them apart."
        )

    # ---- variants ----
    grid = build_parameter_grid(cfg, cfg_get, flatten_parameter_grid)
    print("-" * 70)
    print(f"  Parameter grid: {len(grid)} parameter(s)")
    for param_path, values in grid.items():
        print(f"    {param_path}: {values}")

    # BASELINE carries no overrides, so it runs on the config's own values. The
    # sweep has to be built against those: a grid entry equal to the live config
    # value would otherwise become a variant identical to BASELINE, costing a
    # full evaluation and then reporting perfect stability.
    all_variants = [("BASELINE", {})] + generate_variants(
        grid,
        max_variants=max_variants,
        baseline_values=baseline_values_from_config(cfg, grid),
    )
    # Round-robin rather than contiguous blocks: BASELINE is by far the most
    # expensive variant (every analyzer), and interleaving keeps the remaining
    # cost evenly spread instead of piling it onto shard 0.
    variants = [v for i, v in enumerate(all_variants) if i % args.num_shards == args.shard]
    total_evals = len(variants) * len(audio_files)
    print("-" * 70)
    print(f"  Variants      : {len(all_variants)} total "
          f"(1 baseline + {len(all_variants) - 1} overrides)")
    if args.num_shards > 1:
        print(f"  This shard    : {args.shard}/{args.num_shards} -> {len(variants)} variant(s) "
              f"[{', '.join(v for v, _ in variants[:4])}{'...' if len(variants) > 4 else ''}]")
    print(f"  Evaluations   : {len(audio_files)} files x {len(variants)} variants = {total_evals}")
    print("=" * 70)

    if args.plan_only:
        print(f"\n[PLAN-ONLY] Sample stored at {sample_manifest.name}. Nothing computed.")
        print(f"            Full job: {len(audio_files)} files x {len(all_variants)} variants "
              f"= {len(audio_files) * len(all_variants)} evaluations.")
        print(f"            Submit as --array=0-{len(all_variants) - 1} to run the variants "
              f"as parallel processes.")
        return

    # --merge-only rebuilds the master table from logs other array tasks
    # already wrote, so it must not re-enter evaluation or load the models.
    if args.merge_only:
        print("  [MERGE-ONLY] Skipping evaluation; rebuilding from shard logs.")
    else:
        # ---- computer + checkpoint ----
        ts_statistics = str(cfg_get(cfg, "analysis.sensitivity.ts_statistics", "basic"))
        include_duration = bool(cfg_get(cfg, "analysis.sensitivity.include_duration", True))
        computer = create_shared_computer(
            cfg, ts_statistics=ts_statistics, include_duration=include_duration
        )
        analyzer_names = [c.__name__.replace("Analyzer", "") for c in computer.analyzer_classes]
        print(f"  Analyzers     : {', '.join(analyzer_names)}")

        ckpt = SensitivityCheckpointManager(
            checkpoint_file=checkpoint_file, results_file=jsonl_file
        )
        ckpt.set_metadata("total_evals", total_evals)
        ckpt.set_metadata("n_variants", len(variants))
        ckpt.set_metadata("n_audio_files", len(audio_files))
        ckpt.set_metadata("config_path", str(config_path))
        ckpt.set_metadata("sample_manifest", str(sample_manifest))

        already_done = ckpt.completed_count
        if already_done:
            print(f"  [RESUME] {already_done}/{total_evals} evaluations already completed")

        # ---- evaluation loop: parallel within a variant, checkpoint per chunk ----
        eval_count = already_done
        errors = 0

        for vid, overrides in variants:
            pending = [p for p in audio_files if not ckpt.is_completed(vid, Path(p).name)]
            if not pending:
                continue

            touched = None if args.full_analyzers else (analyzers_touched_by(overrides) or None)
            label = ",".join(touched) if touched else "all"

            for start in range(0, len(pending), args.chunk_size):
                chunk = pending[start:start + args.chunk_size]
                chunk_start = time.time()

                # compute_for_variant_batch() calls joblib.Parallel, which defaults
                # to the loky process backend. That cannot work here: ConfigManager
                # is a process-local singleton, so a worker process raises
                # "Config not initialized" while un-pickling the computer.
                # Threads share the initialized singleton, and build_variant()
                # deep-copies the config per variant rather than mutating it, so
                # the threading backend is both correct and effective -- the heavy
                # work sits in librosa/maad/numpy C code that releases the GIL,
                # which is the same reason the production pipeline uses threads.
                with suppress_stdout(), parallel_backend("threading"):
                    results = computer.compute_for_variant_batch(
                        chunk, overrides, n_jobs=min(n_jobs, len(chunk)),
                        enabled_analyzers=touched,
                    )

                per_file_sec = round((time.time() - chunk_start) / max(1, len(chunk)), 3)
                for path, result in zip(chunk, results):
                    fname = Path(path).name
                    if isinstance(result, dict):
                        row = filter_scalar_metrics(result)
                    else:
                        row = {"error": f"unexpected result type {type(result).__name__}"}
                        errors += 1
                    if "error" in row and row["error"]:
                        errors += 1

                    row["variant_id"] = vid
                    row["audio_file"] = fname
                    row["_meta_timestamp"] = datetime.now().isoformat()
                    row["_meta_compute_time_sec"] = per_file_sec
                    row["_meta_is_baseline"] = (vid == "BASELINE")
                    row["_meta_analyzers"] = label
                    row["_meta_overrides"] = json.dumps(overrides) if overrides else "BASELINE"
                    for param_path, param_value in (overrides or {}).items():
                        row[f"_cfg_{param_path.split('.')[-1]}"] = param_value

                    ckpt.add_result(vid, fname, row)
                    eval_count += 1

                pct = 100.0 * eval_count / total_evals
                elapsed = time.time() - start_time
                done_now = eval_count - already_done
                eta = elapsed / done_now * (total_evals - eval_count) if done_now else 0
                print(f"  [{eval_count}/{total_evals}] {pct:5.1f}%  {vid[:26]:<26} "
                      f"{label[:18]:<18} {per_file_sec:>6.2f}s/file  eta={eta:.0f}s  err={errors}")

        print(f"\n  [INFO] Evaluation complete: {eval_count} evaluations, {errors} error(s)")

    # ---- merge ----
    print("\n" + "=" * 70)
    print("  MERGING RESULTS")
    print("=" * 70)

    # Read every shard's log, not just this process's: with --num-shards > 1
    # the master table is only complete once all array tasks have written.
    shard_logs = sorted(output_dir.glob("sensitivity_results_s*.jsonl"))
    print(f"  Shard logs    : {len(shard_logs)} -> {[f.name for f in shard_logs]}")
    rows = []
    for log_path in shard_logs:
        with open(log_path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                # A line truncated by a killed job is skipped rather than
                # aborting the merge; the count below shows the shortfall.
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    if not rows:
        raise RuntimeError("[ERROR] No results in the JSONL log. Nothing to merge.")

    df = pd.DataFrame(rows)

    # Attach the stratification so downstream analysis can group by device and
    # daypart without re-parsing filenames.
    strata = {Path(r["path"]).name: r for r in sample["files"]}
    df["site_id"] = df["audio_file"].map(lambda f: strata.get(f, {}).get("site_id", ""))
    df["daypart"] = df["audio_file"].map(lambda f: strata.get(f, {}).get("daypart", ""))

    lead = [c for c in ["variant_id", "audio_file", "site_id", "daypart"] if c in df.columns]
    df = df[lead + [c for c in df.columns if c not in lead]]

    df.to_pickle(str(master_pkl))
    print(f"  [OK] {master_pkl.name}  ({master_pkl.stat().st_size / 1024:.1f} KB)")

    scalar_cols = [c for c in df.columns
                   if not c.startswith("_meta") and not c.startswith("_cfg")]
    meta_cols = [c for c in df.columns if c.startswith("_meta") or c.startswith("_cfg")]
    with pd.ExcelWriter(str(master_xlsx), engine="openpyxl") as writer:
        df[scalar_cols].to_excel(writer, sheet_name="Results", index=False)
        if meta_cols:
            df[lead + meta_cols].to_excel(writer, sheet_name="META", index=False)
        pd.DataFrame(sample["files"]).to_excel(writer, sheet_name="Sample", index=False)
    print(f"  [OK] {master_xlsx.name}  ({master_xlsx.stat().st_size / 1024:.1f} KB)")

    sample_csv = output_dir / "sensitivity_sample.csv"
    pd.DataFrame(sample["files"]).to_csv(str(sample_csv), index=False, encoding="utf-8-sig")
    print(f"  [OK] {sample_csv.name}")

    live_csv = output_dir / "sensitivity_results_live.csv"
    if live_csv.exists():
        live_csv.unlink()

    n_variants_actual = df["variant_id"].nunique()
    n_files_actual = df["audio_file"].nunique()
    n_errors = int(df["error"].notna().sum()) if "error" in df.columns else 0

    print("\n" + "=" * 70)
    print("  SENSITIVITY ANALYSIS COMPLETE")
    print("=" * 70)
    print(f"  Evaluations   : {len(df)}")
    print(f"  Variants      : {n_variants_actual}")
    print(f"  Files         : {n_files_actual}  across {df['site_id'].nunique()} device(s)")
    print(f"  Errors        : {n_errors}")
    print(f"  Elapsed       : {time.time() - start_time:.1f} seconds")
    print(f"  Output        : {output_dir}")
    print("=" * 70)


if __name__ == "__main__":
    main()
