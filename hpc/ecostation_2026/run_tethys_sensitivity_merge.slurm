#!/bin/bash
###############################################################################
# Tethys Ecological Station 2026 - Sensitivity merge
# ===================================================
# Chained after the variant array with --dependency=afterany: it rebuilds the
# master table from whichever shard logs exist, so a failed variant does not
# block the rest. The printed variant count shows what actually landed.
###############################################################################

#SBATCH --job-name=tethys-sens-merge
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=2
#SBATCH --time=00:30:00
#SBATCH --output=logs/tethys_sens_merge_%j.out
#SBATCH --error=logs/tethys_sens_merge_%j.err
#SBATCH --mail-type=end,fail
#SBATCH --mail-user=YOUR_EMAIL@example.com

export OMP_NUM_THREADS=2
export MKL_NUM_THREADS=2
export MPLBACKEND=Agg

module load miniconda3
source activate ${TETHYS_CONDA_ENV:-tethys-env}

SCRIPT_DIR="${HOME}/ecostation2026"
cd "$SCRIPT_DIR" || exit 1

echo "=========================================="
echo "Sensitivity merge"
echo "Started : $(date '+%Y-%m-%d %H:%M:%S')"
echo "=========================================="

python run_sensitivity.py --merge-only
STATUS=$?

echo "=========================================="
echo "Finished: $(date '+%Y-%m-%d %H:%M:%S')  exit=${STATUS}"
echo "Results : ${SCRIPT_DIR}/output/sensitivity/sensitivity_results.xlsx"
echo "=========================================="
exit $STATUS
