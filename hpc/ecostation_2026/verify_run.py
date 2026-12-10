"""
verify_run.py
=============
Acceptance check for a finished Ecological Station 2026 run.

Answers two separate questions, and keeps them separate in the report:

  1. Did the run finish?      -- shards, checkpoints, result files, logs, SLURM
  2. Is the data sound?       -- row reconciliation, timestamps, NaN rates,
                                 truncated recordings, silent/dead channels

Question 1 only reads small files and is safe on a login node (--quick).
Question 2 reads every per-device table (~6 GB) and belongs in a job:
run_tethys_verify.slurm runs the full check.

Every finding is graded:
  FAIL  the output cannot be used as-is (missing shards, duplicate rows,
        unparsed timestamps, rows that do not reconcile)
  WARN  usable, but needs a look (failed files, tracebacks in logs, elevated
        NaN rates, truncated recordings)
  OK    as expected

Usage
-----
    python verify_run.py --quick                 # login node: completion only
    python verify_run.py                         # full check (submit via slurm)
    python verify_run.py --job-id 62932445       # also query sacct for that array
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(SCRIPT_DIR))

# Reuse the runner's own layout so the check can never disagree with the run
# about where things live (including a TETHYS_ECO_OUTPUT relocation).
import run_calculation as rc  # noqa: E402

TABLES_DIR = rc.OUTPUT_DIR / "tables"
LOG_DIR = SCRIPT_DIR / "logs"

# Metrics every successfully analysed file must carry. BirdNET columns are
# deliberately absent: an empty bird_1 means "no detection", not a failure.
CORE_METRICS = [
    "ACI", "ADI", "NDSI", "BI", "LEQf", "AnthroEnergy", "BioEnergy",
    "T_event_density", "F12_5_norm_12tet", "F12_4_norm_12tet",
    "med_harmonic_entropy", "hmm_harmonic_entropy",
    "sensity_of_dissonance", "class_1",
]
NAN_WARN_FRACTION = 0.005        # >0.5 % missing on a core metric is worth a look
SILENT_WARN_FRACTION = 0.05      # >5 % zero-event files suggests a dead channel
EXPECTED_DURATION_S = 60.0
TRUNCATED_BELOW_S = 55.0


class Report:
    def __init__(self):
        self.rows = []

    def add(self, grade, section, message):
        self.rows.append((grade, section, message))
        print(f"  [{grade:<4}] {message}")

    def ok(self, section, message):
        self.add("OK", section, message)

    def warn(self, section, message):
        self.add("WARN", section, message)

    def fail(self, section, message):
        self.add("FAIL", section, message)

    def verdict(self):
        grades = Counter(g for g, _, _ in self.rows)
        if grades["FAIL"]:
            return "FAIL", grades
        if grades["WARN"]:
            return "WARN", grades
        return "PASS", grades


def header(title):
    print("")
    print("-" * 66)
    print(f"  {title}")
    print("-" * 66)


# ---------------------------------------------------------------------------
# 1. Completion
# ---------------------------------------------------------------------------

def check_shards(report):
    header("Shards and checkpoints")
    if not rc.MANIFEST_PATH.exists():
        report.fail("shards", f"No manifest at {rc.MANIFEST_PATH}; nothing was planned")
        return None

    manifest = rc.load_manifest()
    shards = manifest["shards"]
    total_files = sum(len(s["files"]) for s in shards)

    incomplete, missing_results, failed_by_shard = [], [], {}
    processed_total = failed_total = 0

    for index, shard in enumerate(shards):
        processed, failed, total = rc.shard_progress(shard)
        processed_total += processed
        failed_total += failed
        if processed + failed < total:
            incomplete.append((index, shard["shard_id"], processed, failed, total))
        if failed:
            failed_by_shard[shard["shard_id"]] = failed

        results = list((rc.OUTPUT_DIR / rc.PROJECT_NAME / shard["shard_id"] / "runs")
                       .glob("*/master_analysis_results.pkl"))
        if processed and not results:
            missing_results.append(shard["shard_id"])

    report.ok("shards", f"{len(shards)} shards / {total_files} files in the manifest")

    if incomplete:
        report.fail("shards", f"{len(incomplete)} shard(s) not finished, e.g. "
                              f"{[s[1] for s in incomplete[:5]]}")
        spec = rc._format_array_spec([s[0] for s in incomplete])
        print(f"         resubmit with: python submit_jobs.py --skip-plan   (--array={spec})")
    else:
        report.ok("shards", "every shard is complete")

    if missing_results:
        report.fail("shards", f"{len(missing_results)} shard(s) have checkpoint progress "
                              f"but no result file: {missing_results[:5]}")
    else:
        report.ok("shards", "every shard with progress has a result file")

    report.ok("shards", f"{processed_total} files processed")
    if failed_total:
        report.warn("shards", f"{failed_total} file(s) failed analysis across "
                              f"{len(failed_by_shard)} shard(s) -- listed below")
        failed_files = []
        for path in sorted(rc.CHECKPOINT_ROOT.glob("*/tethys_failed_files.json")):
            try:
                failed_files += json.loads(path.read_text(encoding="utf-8")).get(
                    "processed_files", [])
            except json.JSONDecodeError:
                report.warn("shards", f"unreadable failed-files checkpoint: {path}")
        for name in failed_files[:20]:
            print(f"           {name}")
        if len(failed_files) > 20:
            print(f"           ... and {len(failed_files) - 20} more")
    else:
        report.ok("shards", "no file failed analysis")

    return {"shards": shards, "processed": processed_total, "failed": failed_total}


def check_logs(report):
    header("Job logs")
    outs = sorted(LOG_DIR.glob("tethys_eco_*_*.out"))
    errs = sorted(LOG_DIR.glob("tethys_eco_*_*.err"))
    if not outs:
        report.warn("logs", f"no shard logs under {LOG_DIR}")
        return

    jobs = sorted({re.match(r"tethys_eco_(\d+)_", p.name).group(1) for p in outs})
    report.ok("logs", f"{len(outs)} shard log(s) from job(s) {jobs}")

    reconciled = sum(1 for p in outs if "Reconciled" in p.read_text(errors="replace"))
    report.ok("logs", f"{reconciled} shard(s) passed row reconciliation")

    with_traceback, error_lines = [], Counter()
    for path in errs:
        text = path.read_text(errors="replace")
        if "Traceback" in text:
            with_traceback.append(path.name)
            for line in text.splitlines():
                if re.match(r"^\w*(Error|Exception)\b", line.strip()):
                    error_lines[line.strip()[:120]] += 1
    if with_traceback:
        report.warn("logs", f"{len(with_traceback)} task(s) logged a traceback, e.g. "
                            f"{with_traceback[:3]}")
        for line, count in error_lines.most_common(5):
            print(f"           {count:>4} x  {line}")
    else:
        report.ok("logs", "no traceback in any shard's stderr")


def check_sacct(report, job_id):
    header(f"SLURM accounting for job {job_id}")
    try:
        out = subprocess.run(
            ["sacct", "-j", str(job_id), "-X", "-n", "-P", "--format=JobID,State,ExitCode"],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as e:
        report.warn("sacct", f"sacct unavailable ({e}); skipped")
        return
    states = Counter()
    bad = []
    for line in (out.stdout or "").splitlines():
        parts = line.split("|")
        if len(parts) < 3:
            continue
        state = parts[1].split()[0]
        states[state] += 1
        if state != "COMPLETED":
            bad.append(f"{parts[0]} {state} exit={parts[2]}")
    if not states:
        report.warn("sacct", "sacct returned no rows for that job id")
        return
    report.ok("sacct", "task states: " + ", ".join(f"{k}={v}" for k, v in sorted(states.items())))
    if bad:
        report.fail("sacct", f"{len(bad)} task(s) did not complete, e.g. {bad[:5]}")


# ---------------------------------------------------------------------------
# 2. Tables
# ---------------------------------------------------------------------------

def check_tables(report, completion):
    header("Tables")
    import pandas as pd

    index_path = TABLES_DIR / "index_by_site.csv"
    if not index_path.exists():
        report.fail("tables", f"{index_path} missing -- the table job did not run or failed")
        return None
    index = pd.read_csv(index_path, encoding="utf-8-sig")
    report.ok("tables", f"index_by_site.csv lists {len(index)} device(s)")

    by_site = sorted((TABLES_DIR / "by_site").glob("*_master.csv"))
    if len(by_site) != len(index):
        report.fail("tables", f"{len(by_site)} per-device tables on disk but "
                              f"{len(index)} in the index")
    else:
        report.ok("tables", f"{len(by_site)} per-device tables, matching the index")

    parts = sorted((TABLES_DIR / "parts").glob("part_*.csv"))
    if parts:
        sizes = ", ".join(f"{p.name} {p.stat().st_size / 1024 ** 3:.2f} GB" for p in parts)
        report.ok("tables", f"{len(parts)} part(s): {sizes}")

    rows = int(index["rows"].sum())
    if completion is not None:
        expected = completion["processed"]
        if rows != expected:
            report.fail("tables", f"tables hold {rows} rows but checkpoints record "
                                  f"{expected} processed files")
        else:
            report.ok("tables", f"tables hold {rows} rows == processed files")

    for column, label in (("unparsed_filenames", "unparsed filename(s)"),
                          ("prefix_mismatch", "filename/device mismatch(es)")):
        if column in index and int(index[column].sum()):
            report.fail("tables", f"{int(index[column].sum())} {label}")
    if {"park", "district"} <= set(index.columns):
        blank = index[index["park"].fillna("").eq("")]["site_id"].tolist()
        if blank:
            report.warn("tables", f"device(s) without station metadata: {blank}")
    return index


def check_quality(report, index):
    header("Data quality (reads every per-device table)")
    import numpy as np
    import pandas as pd

    per_device = []
    totals = Counter()
    nan_counts = Counter()
    rows_total = 0

    for pkl in sorted((TABLES_DIR / "by_site").glob("*_master.pkl")):
        site = pkl.name.replace("_master.pkl", "")
        df = pd.read_pickle(pkl)
        n = len(df)
        rows_total += n

        dup = int(df["file"].duplicated().sum()) if "file" in df else 0
        unknown = int((df["Date"].astype(str) == "Unknown").sum()) if "Date" in df else 0
        no_time = int(df["record_datetime"].isna().sum()) if "record_datetime" in df else 0
        totals["duplicate"] += dup
        totals["unknown_date"] += unknown
        totals["no_datetime"] += no_time

        for metric in CORE_METRICS:
            if metric in df:
                nan_counts[metric] += int(df[metric].isna().sum())
            else:
                nan_counts[metric] += n

        silent = int((df["T_event_density"] == 0).sum()) if "T_event_density" in df else 0
        totals["silent"] += silent

        truncated = 0
        if "duration_s" in df:
            truncated = int((df["duration_s"] < TRUNCATED_BELOW_S).sum())
        totals["truncated"] += truncated

        flags = df.get("reliability_flag_12tet")
        noise = int((flags == "NOISE_DOMINATED").sum()) if flags is not None else 0
        unrel = int((flags == "UNRELIABLE").sum()) if flags is not None else 0
        totals["noise_dominated"] += noise
        totals["unreliable"] += unrel

        span = ""
        if "record_datetime" in df and df["record_datetime"].notna().any():
            span = (f"{df['record_datetime'].min():%Y-%m-%d} .. "
                    f"{df['record_datetime'].max():%Y-%m-%d}")
        per_device.append((site, n, dup, silent, truncated, noise, span))
        del df

    print(f"  {'device':<10}{'rows':>8}{'dup':>6}{'silent':>8}{'trunc':>7}"
          f"{'noise':>7}  span")
    for site, n, dup, silent, trunc, noise, span in per_device:
        print(f"  {site:<10}{n:>8}{dup:>6}{silent:>8}{trunc:>7}{noise:>7}  {span}")
    print("")

    if totals["duplicate"]:
        report.fail("quality", f"{totals['duplicate']} duplicated file row(s)")
    else:
        report.ok("quality", "no duplicated file rows")

    if totals["unknown_date"] or totals["no_datetime"]:
        report.fail("quality", f"{totals['unknown_date']} 'Unknown' Date value(s), "
                               f"{totals['no_datetime']} missing record_datetime")
    else:
        report.ok("quality", "every row has a parsed timestamp")

    worst = []
    for metric in CORE_METRICS:
        fraction = nan_counts[metric] / rows_total if rows_total else 0
        if fraction > NAN_WARN_FRACTION:
            worst.append(f"{metric} {fraction:.1%}")
    if worst:
        report.warn("quality", f"core metric(s) above {NAN_WARN_FRACTION:.1%} missing: {worst}")
    else:
        report.ok("quality", f"all {len(CORE_METRICS)} core metrics present in "
                             f">= {1 - NAN_WARN_FRACTION:.1%} of rows")

    silent_fraction = totals["silent"] / rows_total if rows_total else 0
    grade = report.warn if silent_fraction > SILENT_WARN_FRACTION else report.ok
    grade("quality", f"{totals['silent']} zero-event file(s) ({silent_fraction:.2%}) -- "
                     f"silence or a dead channel")

    if totals["truncated"]:
        report.warn("quality", f"{totals['truncated']} recording(s) shorter than "
                               f"{TRUNCATED_BELOW_S:.0f} s (expected {EXPECTED_DURATION_S:.0f} s)")
    else:
        report.ok("quality", f"no recording shorter than {TRUNCATED_BELOW_S:.0f} s")

    report.ok("quality", f"harmonic reliability: {totals['noise_dominated']} NOISE_DOMINATED, "
                         f"{totals['unreliable']} UNRELIABLE of {rows_total}")


# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Acceptance check for a finished run.")
    parser.add_argument("--quick", action="store_true",
                        help="Completion only; skip reading the tables (login-node safe).")
    parser.add_argument("--job-id", default=None,
                        help="Array job id to query with sacct.")
    args = parser.parse_args()

    print("=" * 66)
    print("  ECOSTATION 2026 - RUN VERIFICATION")
    print("=" * 66)
    print(f"  Output dir : {rc.OUTPUT_DIR}")
    print(f"  Mode       : {'quick (completion only)' if args.quick else 'full'}")

    report = Report()
    completion = check_shards(report)
    check_logs(report)
    if args.job_id:
        check_sacct(report, args.job_id)

    if not args.quick:
        index = check_tables(report, completion)
        if index is not None:
            check_quality(report, index)

    verdict, grades = report.verdict()
    print("")
    print("=" * 66)
    print(f"  VERDICT: {verdict}   (OK={grades['OK']}  WARN={grades['WARN']}  FAIL={grades['FAIL']})")
    print("=" * 66)
    sys.exit(0 if verdict != "FAIL" else 1)


if __name__ == "__main__":
    main()
