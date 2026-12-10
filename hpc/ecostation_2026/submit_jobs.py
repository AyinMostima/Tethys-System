"""
submit_jobs.py
==============
Plan, submit and chain the Ecological Station 2026 pipeline on SLURM.

    python submit_jobs.py               # plan -> submit pending shards -> chain tables
    python submit_jobs.py --dry-run     # print the sbatch commands, submit nothing
    python submit_jobs.py --replan      # pick up newly uploaded recordings first
    python submit_jobs.py --throttle 4  # at most 4 shard tasks running at once

What it does
------------
  1. Runs ``run_calculation.py plan`` so the manifest and the shard link
     directories exist (``--replan`` appends shards for new recordings; existing
     shards keep their array index, so a plan is safe while a job is queued).
  2. Reads the pending shard indices from the checkpoints and submits them as
     ONE array job -- e.g. ``--array=3,7,12-20%8``. Shards the checkpoints
     already report as finished are never resubmitted.
  3. Chains the table build with ``--dependency=afterany`` on that array, so
     Phase 3 runs once the shards settle even if some failed. It writes the
     tables for whatever completed and reports the gaps.

Re-running this script after a partial run is the normal way to resume: it
resubmits only what is still pending.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
RUNNER = SCRIPT_DIR / "run_calculation.py"
SHARD_SLURM = SCRIPT_DIR / "run_tethys_ecostation.slurm"
TABLES_SLURM = SCRIPT_DIR / "run_tethys_postprocess.slurm"
SENS_RUNNER = SCRIPT_DIR / "run_sensitivity.py"
SENS_SLURM = SCRIPT_DIR / "run_tethys_sensitivity.slurm"
SENS_MERGE_SLURM = SCRIPT_DIR / "run_tethys_sensitivity_merge.slurm"
MANIFEST = SCRIPT_DIR / "output" / "shards" / "manifest.json"
LOG_DIR = SCRIPT_DIR / "logs"

# The throttle is the only knob that changes wall clock: the work itself is a
# fixed ~620 core-hours and does not shrink with more cores per task.
#   throttle  concurrent cores   wall clock for the full corpus
#       100        400 (10 nodes)             ~6.2 h
#       200        800 (20 nodes)             ~3.1 h
#       427       1708 (43 nodes)             ~1.5 h  (every shard at once)
# This caps CONCURRENT tasks only. The whole array still enters the queue, and
# every task counts against MaxSubmit -- see check_array_fits_quota.
DEFAULT_THROTTLE = 100


def run_checked(command, capture=False):
    """Run a command, echoing it first. Non-zero exit aborts the submission."""
    print(f"  $ {' '.join(str(c) for c in command)}")
    result = subprocess.run(
        command,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        if capture:
            sys.stderr.write(result.stdout or "")
            sys.stderr.write(result.stderr or "")
        raise SystemExit(f"[ERROR] Command failed with exit {result.returncode}")
    return (result.stdout or "").strip() if capture else ""


def _submit_quota() -> int:
    """The account's MaxSubmit, or 0 when it cannot be read."""
    try:
        out = subprocess.run(
            ["sacctmgr", "-n", "-P", "show", "assoc",
             f"where user={os.environ.get('USER', '')}", "format=maxsubmit"],
            capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    for line in (out.stdout or "").splitlines():
        value = line.strip()
        if value.isdigit():
            return int(value)
    return 0


def check_array_fits_quota(n_tasks: int, reserve: int = 1) -> None:
    """Refuse to submit an array the account's quota cannot hold.

    EVERY task of an array job counts against MaxSubmit, so an array larger
    than the quota is rejected outright rather than throttled. Checking first
    turns that into an actionable message instead of an sbatch failure after
    planning has already run.
    """
    quota = _submit_quota()
    if not quota:
        print(f"  Quota check : MaxSubmit unreadable; submitting {n_tasks} task(s) unchecked.")
        return
    if n_tasks + reserve > quota:
        raise SystemExit(
            f"[ERROR] This array has {n_tasks} tasks but the account's MaxSubmit is "
            f"{quota} (every array task counts, and {reserve} slot(s) are needed for "
            f"the follow-up job). Re-plan with larger shards: "
            f"'rm -rf output/shards && python run_calculation.py plan "
            f"--shard-size <bigger>'."
        )
    print(f"  Quota check : {n_tasks} task(s) + {reserve} reserved <= MaxSubmit {quota}")


def parse_job_id(sbatch_output: str) -> str:
    """sbatch prints 'Submitted batch job 12345'."""
    for token in sbatch_output.split():
        if token.isdigit():
            return token
    raise ValueError(f"[ERROR] Could not read a job id from sbatch output: {sbatch_output!r}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Plan, submit and chain the Ecological Station 2026 SLURM pipeline."
    )
    parser.add_argument("--stage", choices=["production", "sensitivity"],
                        default="production",
                        help="production = shard array + tables (default); "
                             "sensitivity = variant array + merge.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the sbatch commands without submitting.")
    parser.add_argument("--replan", action="store_true",
                        help="Append shards for newly uploaded recordings before submitting.")
    parser.add_argument("--shard-size", type=int, default=None,
                        help="Files per shard, passed through to plan (first plan only).")
    parser.add_argument("--throttle", type=int, default=DEFAULT_THROTTLE,
                        help=f"Max concurrent array tasks (default: {DEFAULT_THROTTLE}).")
    parser.add_argument("--skip-plan", action="store_true",
                        help="Trust the existing manifest and link directories.")
    parser.add_argument("--no-tables", action="store_true",
                        help="Submit the shard array only; do not chain Phase 3.")
    parser.add_argument("--tables-only", action="store_true",
                        help="Submit Phase 3 alone, for results that are already complete.")
    return parser.parse_args()


def submit_sensitivity(args, python):
    """Variant array + merge.

    One array task per variant, sized from the config's parameter grid. The
    stratified sample is drawn once here on the login node so every task reads
    the same stored draw -- letting 34 tasks race to create it would give them
    different samples and mutually inconsistent checkpoints.
    """
    print("Drawing the stratified sample (once, shared by every task)...")
    plan_cmd = [python, str(SENS_RUNNER), "--plan-only"]
    if args.replan:
        plan_cmd += ["--resample", "--reset"]
    run_checked(plan_cmd)

    n_variants = int(run_checked(
        [python, str(SENS_RUNNER), "--print-variant-count"], capture=True
    ).splitlines()[-1].strip())
    print(f"\nVariants: {n_variants}  (--array=0-{n_variants - 1})")

    # There are only n_variants tasks, so throttling above that is a no-op.
    # Clamp it so the printed command says what will actually happen.
    check_array_fits_quota(n_variants, reserve=0 if args.no_tables else 1)
    throttle = min(args.throttle, n_variants)
    array_cmd = [
        "sbatch",
        f"--array=0-{n_variants - 1}%{throttle}",
        f"--export=ALL,NUM_SHARDS={n_variants}",
        str(SENS_SLURM),
    ]
    if throttle == n_variants:
        print(f"  All {n_variants} variants run concurrently "
              f"(~{n_variants * 8} cores); wall clock is the slowest single "
              f"variant, which is BASELINE.")
    if args.dry_run:
        print("Would submit:")
        print(f"  $ {' '.join(array_cmd)}")
        if not args.no_tables:
            print(f"  $ sbatch --dependency=afterany:<ARRAY_JOB_ID> {SENS_MERGE_SLURM.name}")
        return

    print("Submitting variant array...")
    array_job_id = parse_job_id(run_checked(array_cmd, capture=True))
    print(f"  Array job: {array_job_id}")

    if args.no_tables:
        print("\nMerge not chained (--no-tables). Run it later with "
              "'python run_sensitivity.py --merge-only'.")
    else:
        print("Submitting merge (afterany)...")
        merge_job_id = parse_job_id(run_checked(
            ["sbatch", f"--dependency=afterany:{array_job_id}", str(SENS_MERGE_SLURM)],
            capture=True,
        ))
        print(f"  Merge job: {merge_job_id}")

    print("")
    print("Monitor with:")
    print("  squeue -u $USER")
    print(f"  tail -f logs/tethys_sens_{array_job_id}_*.out")


def main():
    args = parse_args()
    python = sys.executable
    LOG_DIR.mkdir(exist_ok=True)

    if args.stage == "sensitivity":
        submit_sensitivity(args, python)
        return

    if args.tables_only:
        print("Submitting Phase 3 only...")
        if args.dry_run:
            print(f"  $ sbatch {TABLES_SLURM.name}")
            return
        out = run_checked(["sbatch", str(TABLES_SLURM)], capture=True)
        print(f"  {out}")
        return

    # ---- Phase 0: plan ----
    if not args.skip_plan:
        # Planning walks ~170k files and creates as many symlinks. On a cluster
        # that belongs in a job (run_tethys_plan.slurm), not on the login node.
        if MANIFEST.exists():
            print("A manifest already exists; skipping the plan step. "
                  "Pass --replan to pick up new recordings.")
        else:
            print("Planning shards on THIS node. For the full corpus submit "
                  "run_tethys_plan.slurm instead, then re-run with --skip-plan.")
        print("Planning shards...")
        command = [python, str(RUNNER), "plan"]
        if args.shard_size:
            command += ["--shard-size", str(args.shard_size)]
        if args.replan:
            command.append("--replan")
        run_checked(command)
    elif not MANIFEST.exists():
        raise SystemExit(f"[ERROR] --skip-plan given but no manifest at {MANIFEST}")

    # ---- which shards still need work ----
    total = len(json.loads(MANIFEST.read_text(encoding="utf-8"))["shards"])
    array_spec = run_checked([python, str(RUNNER), "status", "--pending"], capture=True)

    if not array_spec:
        print(f"\nAll {total} shards are already complete -- nothing to analyse.")
        if args.no_tables:
            return
        print("Submitting Phase 3 (table build)...")
        if args.dry_run:
            print(f"  $ sbatch {TABLES_SLURM.name}")
            return
        print(f"  {run_checked(['sbatch', str(TABLES_SLURM)], capture=True)}")
        return

    pending = sum(
        1 if "-" not in part else int(part.split("-")[1]) - int(part.split("-")[0]) + 1
        for part in array_spec.split(",")
    )
    print(f"\nPending shards: {pending} of {total}  (--array={array_spec})")
    check_array_fits_quota(pending, reserve=0 if args.no_tables else 1)

    # ---- Phase 2: shard array ----
    shard_cmd = [
        "sbatch",
        f"--array={array_spec}%{args.throttle}",
        str(SHARD_SLURM),
    ]
    # ---- Phase 3: tables, chained after the array settles ----
    if args.dry_run:
        print("Would submit:")
        print(f"  $ {' '.join(shard_cmd)}")
        if not args.no_tables:
            print(f"  $ sbatch --dependency=afterany:<ARRAY_JOB_ID> {TABLES_SLURM.name}")
        return

    print("Submitting shard array...")
    array_job_id = parse_job_id(run_checked(shard_cmd, capture=True))
    print(f"  Array job: {array_job_id}")

    if args.no_tables:
        print("\nPhase 3 not chained (--no-tables). Run it later with --tables-only.")
    else:
        print("Submitting table build (afterany)...")
        tables_job_id = parse_job_id(
            run_checked(
                ["sbatch", f"--dependency=afterany:{array_job_id}", str(TABLES_SLURM)],
                capture=True,
            )
        )
        print(f"  Tables job: {tables_job_id}")

    print("")
    print("Monitor with:")
    print("  squeue -u $USER")
    print(f"  {python} {RUNNER.name} status")
    print(f"  tail -f logs/tethys_eco_{array_job_id}_*.out")


if __name__ == "__main__":
    main()
