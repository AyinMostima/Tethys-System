#!/bin/bash
###############################################################################
# Tethys Ecological Station 2026 - SJTU HPC (array job)
# ======================================================
# ONE array task = ONE shard (default 400 files, ~87 min). Shards are
# independent: each owns its checkpoint pair, so a preempted or failed task
# costs one shard, not the run.
#
# 4 cores, NOT an exclusive 40-core node: the pipeline's ThreadPoolExecutor was
# measured to give negative speedup on this workload (the GIL dominates, madmom
# worst at 0.42x on 8 threads), so a whole node per shard would leave ~39 cores
# idle. Throughput comes from many concurrent array tasks -- real processes --
# which the scheduler can pack onto the same nodes.
#
# Do not sbatch this file directly -- the array range depends on the manifest.
# Use:
#     python submit_jobs.py            # plan, submit pending shards, chain Phase 3
#     python submit_jobs.py --dry-run  # print the sbatch commands only
###############################################################################

#SBATCH --job-name=tethys-eco
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=4
# ~87 min expected for a 400-file shard; 2.5 h leaves room for a slower core.
# Pi 2.0 cpu allows up to 7 days, but a short, honest limit is backfilled far
# sooner -- with hundreds of queued tasks that dominates total wall clock.
#SBATCH --time=02:30:00
#SBATCH --output=logs/tethys_eco_%A_%a.out
#SBATCH --error=logs/tethys_eco_%A_%a.err
#SBATCH --mail-type=fail
#SBATCH --mail-user=YOUR_EMAIL@example.com

# Prevent BLAS thread explosion (critical for ThreadPoolExecutor)
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMBA_NUM_THREADS=4
export TF_CPP_MIN_LOG_LEVEL=2
export MPLBACKEND=Agg

module load miniconda3
source activate ${TETHYS_CONDA_ENV:-tethys-env}

# IMPORTANT: hardcode the working directory. SLURM copies the batch script to
# a spool directory, so $(dirname "$0") does not resolve to the project path.
SCRIPT_DIR="${HOME}/ecostation2026"
cd "$SCRIPT_DIR" || exit 1

echo "=========================================="
echo "Shard task : ${SLURM_ARRAY_TASK_ID}"
echo "Array job  : ${SLURM_ARRAY_JOB_ID}"
echo "Node       : $(hostname)"
echo "Started    : $(date '+%Y-%m-%d %H:%M:%S')"
echo "=========================================="

# A shard the checkpoints already report as finished exits immediately, so a
# blanket re-submit of the whole array is cheap and safe.
python run_calculation.py run --shard-index "${SLURM_ARRAY_TASK_ID}"
STATUS=$?

echo "=========================================="
echo "Finished   : $(date '+%Y-%m-%d %H:%M:%S')  exit=${STATUS}"
echo "=========================================="
exit $STATUS
