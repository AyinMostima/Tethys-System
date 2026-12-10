#!/bin/bash
###############################################################################
# Tethys Ecological Station 2026 - Sensitivity (variant array)
# =============================================================
# ONE array task = ONE parameter variant, evaluated over the whole stratified
# sample. Variants are independent, and each task owns its checkpoint pair, so
# a failed variant costs one task.
#
# Separate processes are what make this fast: the joblib loky backend cannot be
# used inside one process (ConfigManager is a process-local singleton, so a
# worker raises "Config not initialized"), and the threading backend is limited
# by the GIL -- measured at ~1.2x on 8 threads. SLURM array tasks are real
# processes, so the variants scale properly.
#
# NUM_SHARDS must be exported by the submitter:
#     sbatch --array=0-33 --export=ALL,NUM_SHARDS=34 run_tethys_sensitivity.slurm
# Use submit_jobs.py --stage sensitivity, which sizes the array for you.
###############################################################################

#SBATCH --job-name=tethys-sens
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
# Baseline variant runs all nine analyzers over the whole sample (~50 min
# at 180 files); single-analyzer variants are far quicker.
#SBATCH --time=03:00:00
#SBATCH --output=logs/tethys_sens_%A_%a.out
#SBATCH --error=logs/tethys_sens_%A_%a.err
#SBATCH --mail-type=fail
#SBATCH --mail-user=YOUR_EMAIL@example.com

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMBA_NUM_THREADS=4
export TF_CPP_MIN_LOG_LEVEL=2
export MPLBACKEND=Agg

module load miniconda3
source activate ${TETHYS_CONDA_ENV:-tethys-env}

SCRIPT_DIR="${HOME}/ecostation2026"
cd "$SCRIPT_DIR" || exit 1

if [ -z "${NUM_SHARDS}" ]; then
    echo "[ERROR] NUM_SHARDS not set. Submit via submit_jobs.py --stage sensitivity,"
    echo "        or pass --export=ALL,NUM_SHARDS=<total variants>."
    exit 1
fi

echo "=========================================="
echo "Variant task : ${SLURM_ARRAY_TASK_ID} / ${NUM_SHARDS}"
echo "Array job    : ${SLURM_ARRAY_JOB_ID}"
echo "Node         : $(hostname)"
echo "Started      : $(date '+%Y-%m-%d %H:%M:%S')"
echo "=========================================="

python run_sensitivity.py \
    --shard "${SLURM_ARRAY_TASK_ID}" \
    --num-shards "${NUM_SHARDS}" \
    --n-jobs 8
STATUS=$?

echo "=========================================="
echo "Finished     : $(date '+%Y-%m-%d %H:%M:%S')  exit=${STATUS}"
echo "=========================================="
exit $STATUS
