#!/bin/bash
###############################################################################
# Tethys Ecological Station 2026 - Phase 3 (table build)
# =======================================================
# Chained after the shard array with --dependency=afterany, so it runs once the
# array finishes even if individual shards failed: the tables it writes cover
# whatever completed, and index_by_site.csv shows what is missing.
#
# Single-threaded pandas work on one device at a time -- a small allocation is
# enough; it does not need a large allocation.
###############################################################################

#SBATCH --job-name=tethys-eco-tables
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=4
#SBATCH --time=02:00:00
#SBATCH --output=logs/tethys_tables_%j.out
#SBATCH --error=logs/tethys_tables_%j.err
#SBATCH --mail-type=end,fail
#SBATCH --mail-user=YOUR_EMAIL@example.com

export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
export MPLBACKEND=Agg

module load miniconda3
source activate ${TETHYS_CONDA_ENV:-tethys-env}

SCRIPT_DIR="${HOME}/ecostation2026"
cd "$SCRIPT_DIR" || exit 1

echo "=========================================="
echo "Phase 3: per-device tables"
echo "Started : $(date '+%Y-%m-%d %H:%M:%S')"
echo "=========================================="

python run_calculation.py status

# Per-device tables + month slices. No --combine: a single 170k-row CSV is
# hundreds of MB and nothing opens it. Add it by hand if a run really needs one.
python postprocess_build_master_table.py --by-month
STATUS=$?

echo "=========================================="
echo "Finished: $(date '+%Y-%m-%d %H:%M:%S')  exit=${STATUS}"
echo "Tables  : ${SCRIPT_DIR}/output/tables/by_site/"
echo "=========================================="
exit $STATUS
