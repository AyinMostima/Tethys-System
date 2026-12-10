#!/bin/bash
###############################################################################
# Tethys Ecological Station 2026 - failed-file diagnosis
# ======================================================
# Re-runs every recording listed in the shards' tethys_failed_files.json
# through each enabled analyzer separately and prints the full traceback of
# whichever analyzer raises. Read-only: writes only this job's log.
#
#   sbatch run_tethys_diagnose.slurm
#   less logs/tethys_diag_<jobid>.out      # SUMMARY block at the end
###############################################################################

#SBATCH --job-name=tethys-eco-diag
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=4
#SBATCH --time=01:30:00
#SBATCH --output=logs/tethys_diag_%j.out
#SBATCH --error=logs/tethys_diag_%j.err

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

echo "Started : $(date '+%Y-%m-%d %H:%M:%S')"
python diagnose_failed.py "$@"
STATUS=$?
echo "Finished: $(date '+%Y-%m-%d %H:%M:%S')  exit=${STATUS}"
exit $STATUS
