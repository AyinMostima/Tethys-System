#!/bin/bash
###############################################################################
# Tethys Ecological Station 2026 - Phase 0 (verify + plan)
# =========================================================
# Runs the two steps that must NOT sit on the login node:
#
#   1. pytest -- confirms the patched tethys_system is the one being imported
#      and that all 462 invariants hold in THIS environment, not on a laptop.
#   2. plan   -- recursive scan of ~170k recordings plus one symlink per file.
#      That is ~170k metadata operations on Lustre; it is I/O heavy rather than
#      CPU heavy, but it is far too much to run interactively on a shared
#      login node.
#
# This job does NOT submit anything. Read its log, check the device/shard
# summary, and only then run:
#     python submit_jobs.py --skip-plan
###############################################################################

#SBATCH --job-name=tethys-eco-plan
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=4
# Metadata-bound, not CPU-bound. 1 h is generous for 170k symlinks on Lustre.
#SBATCH --time=01:00:00
#SBATCH --output=logs/tethys_plan_%j.out
#SBATCH --error=logs/tethys_plan_%j.err
#SBATCH --mail-type=end,fail
#SBATCH --mail-user=YOUR_EMAIL@example.com

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export TF_CPP_MIN_LOG_LEVEL=2
export MPLBACKEND=Agg

module load miniconda3
source activate ${TETHYS_CONDA_ENV:-tethys-env}

SCRIPT_DIR="${HOME}/ecostation2026"
TETHYS_REPO="${HOME}/soundscapesystem"

# The deployment-script tests live in the repo but load the scripts from here.
export ECOSTATION_DIR="$SCRIPT_DIR"
cd "$SCRIPT_DIR" || exit 1

# Uncomment to keep the ~23 GB output tree off the home filesystem:
# export TETHYS_ECO_OUTPUT=/path/to/scratch/ecostation_output

echo "=========================================="
echo "Phase 0: verify + plan"
echo "Node    : $(hostname)"
echo "Started : $(date '+%Y-%m-%d %H:%M:%S')"
echo "=========================================="

echo ""
echo "--- Which tethys_system is imported ---"
python -c "import tethys_system, inspect; print(inspect.getsourcefile(tethys_system))"

echo ""
echo "--- Is the patch actually live? ---"
# Devices whose id contains underscores (SH_GQ_01, SH_JH_02, ...) are 44.6% of
# the corpus and used to get a corrupt timestamp. This is the cheapest possible
# check that the overwrite landed.
python - <<'PY'
from tethys_system.pipeline.orchestrator import _recording_timestamp
got = _recording_timestamp("SH_GQ_01_20260506_070000")
print(f"  timestamp for SH_GQ_01_20260506_070000 -> {got!r}")
if got != "20260506 07:00:00":
    raise SystemExit("[ERROR] Patched tethys_system is NOT active. Re-extract it.")
print("  [OK] patched tethys_system is active")
PY
if [ $? -ne 0 ]; then exit 1; fi

echo ""
echo "--- Regression suite ---"
( cd "$TETHYS_REPO" && pytest -q tests/ )
if [ $? -ne 0 ]; then
    echo "[ERROR] Tests failed. Not planning; fix the environment first."
    exit 1
fi

echo ""
echo "=========================================="
echo "Planning shards"
echo "=========================================="
python run_calculation.py plan
STATUS=$?

echo ""
echo "=========================================="
echo "Finished: $(date '+%Y-%m-%d %H:%M:%S')  exit=${STATUS}"
if [ $STATUS -eq 0 ]; then
    echo "Next: check the device/shard table above, then submit with"
    echo "      python submit_jobs.py --skip-plan"
fi
echo "=========================================="
exit $STATUS
