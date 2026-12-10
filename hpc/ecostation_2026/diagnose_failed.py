"""
diagnose_failed.py
==================
Find out WHY recordings landed in a shard's tethys_failed_files.json.

The orchestrator catches a per-file exception, prints one line
("Error processing file X: <message>") and moves on -- the traceback is lost,
and so is the name of the analyzer that raised. This script re-runs each
failed recording through every enabled analyzer SEPARATELY, the same way the
orchestrator does (same config, same preloaded audio), and prints:

  - basic signal facts (duration, sample rate, peak, RMS, share of exact zeros)
  - for each analyzer: OK, or the full traceback

It writes nothing into output/ and never touches the checkpoints.

Usage
-----
    python diagnose_failed.py                     # every failed file, all shards
    python diagnose_failed.py --limit 5           # first 5 only
    python diagnose_failed.py XS02_20260813_211204 PJ01_20260414_102531
"""

import warnings

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", module="madmom")
warnings.filterwarnings("ignore", module="librosa")
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

import os

os.environ["MPLBACKEND"] = "Agg"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["BIRDNET_QUIET"] = "1"

import argparse
import json
import sys
import tempfile
import traceback
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(SCRIPT_DIR))

import run_calculation as rc  # noqa: E402


def failed_stems() -> list:
    """Stems of every file recorded in any shard's failed-files checkpoint."""
    stems = []
    for path in sorted(rc.CHECKPOINT_ROOT.glob("*/tethys_failed_files.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        stems += [Path(p).stem for p in payload.get("processed_files", [])]
    return stems


def source_by_stem(manifest: dict, audio_root: Path) -> dict:
    return {
        Path(rel).stem: audio_root / rel
        for shard in manifest["shards"]
        for rel in shard["files"]
    }


def signal_facts(path: Path) -> str:
    import numpy as np
    import soundfile as sf

    info = sf.info(str(path))
    data, sr = sf.read(str(path), dtype="float64", always_2d=True)
    y = data[:, 0]
    if y.size == 0:
        return f"sr={sr} channels={info.channels} frames=0 (EMPTY)"
    return (
        f"sr={sr} channels={info.channels} duration={y.size / sr:.2f}s "
        f"peak={np.max(np.abs(y)):.3g} rms={np.sqrt(np.mean(y ** 2)):.3g} "
        f"zeros={np.mean(y == 0):.1%} nonfinite={int(np.sum(~np.isfinite(y)))} "
        f"bytes={path.stat().st_size}"
    )


def diagnose(stem: str, source: Path, analyzers: list, cfg, workdir: Path, tally: Counter):
    from tethys_system.utils.audio import load_audio

    print("")
    print("=" * 66)
    print(f"  {stem}")
    print(f"  source : {source}")
    print("=" * 66)

    # Same "<stem>.wav" name the shard link directory gives the orchestrator.
    link = workdir / f"{stem}.wav"
    if not link.exists():
        rc._link_one(source, link, "symlink")

    try:
        print(f"  signal : {signal_facts(link)}")
    except Exception as exc:  # the diagnosis IS the exception
        print(f"  signal : UNREADABLE -- {type(exc).__name__}: {exc}")
        tally["<unreadable audio>"] += 1
        return

    kwargs = {}
    try:
        kwargs["preloaded_audio"] = load_audio(str(link), cfg)
    except Exception as exc:
        print(f"  preload: FAILED -- {type(exc).__name__}: {exc}")

    for cls in analyzers:
        try:
            result = cls(str(link), cfg, **kwargs).run()
            frame = result[0] if isinstance(result, tuple) else result
            cols = 0 if frame is None else frame.shape[1]
            print(f"  [OK  ] {cls.__name__} ({cols} columns)")
        except Exception as exc:
            tally[f"{cls.__name__}: {type(exc).__name__}: {exc}"[:150]] += 1
            print(f"  [FAIL] {cls.__name__} -- {type(exc).__name__}: {exc}")
            for line in traceback.format_exc().rstrip().splitlines():
                print(f"         {line}")


def main():
    parser = argparse.ArgumentParser(description="Re-run failed recordings analyzer by analyzer.")
    parser.add_argument("stems", nargs="*",
                        help="Recording stems to check; default: every failed file.")
    parser.add_argument("--limit", type=int, default=None,
                        help="Check at most this many recordings.")
    parser.add_argument("--config", default=str(rc.DEFAULT_CONFIG))
    args = parser.parse_args()

    config_path, cfg = rc.load_config(args.config)
    manifest = rc.load_manifest()
    audio_root = Path(manifest["audio_root"])
    sources = source_by_stem(manifest, audio_root)

    from tethys_system.pipeline.orchestrator import ANALYZER_REGISTRY

    analyzers = [
        cls for name, cls in ANALYZER_REGISTRY.items()
        if getattr(getattr(cfg.analyzer, name, None), "enabled", False)
    ]

    stems = [Path(s).stem for s in args.stems] or failed_stems()
    if args.limit:
        stems = stems[: args.limit]
    unknown = [s for s in stems if s not in sources]
    if unknown:
        raise ValueError(f"[ERROR] Not in the shard manifest: {unknown}")

    print(f"Config    : {config_path}")
    print(f"Analyzers : {[c.__name__ for c in analyzers]}")
    print(f"Files     : {len(stems)}")

    tally = Counter()
    with tempfile.TemporaryDirectory(prefix="tethys_diag_") as tmp:
        for stem in stems:
            diagnose(stem, sources[stem], analyzers, cfg, Path(tmp), tally)

    print("")
    print("=" * 66)
    print("  SUMMARY (failures by analyzer and message)")
    print("=" * 66)
    if not tally:
        print("  Every analyzer succeeded on every file -- the failure did not reproduce.")
    for message, count in tally.most_common():
        print(f"  {count:>4} x  {message}")


if __name__ == "__main__":
    main()
