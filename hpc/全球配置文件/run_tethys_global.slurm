#!/bin/bash
#SBATCH --job-name=tethys-prod
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=40
#SBATCH --exclusive
#SBATCH --output=tethys_prod_%j.out
#SBATCH --error=tethys_prod_%j.err
#SBATCH --mail-type=end,fail
#SBATCH --mail-user=YOUR_EMAIL@sjtu.edu.cn

# Prevent BLAS thread explosion (critical for ThreadPoolExecutor)
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMBA_NUM_THREADS=4
export TF_CPP_MIN_LOG_LEVEL=2
export MPLBACKEND=Agg

module load miniconda3
source activate /lustre/home/acct-yinshan/yinshan/.conda/envs/voiceprocgpu/envs/tethys-env

# IMPORTANT: Hardcode the working directory because SLURM copies scripts
# to /tmp, making $(dirname "$0") resolve to the wrong path.
SCRIPT_DIR="${HOME}/globaldataset"
cd "$SCRIPT_DIR"

echo "=========================================="
echo "Phase 1: Preprocessing MP3 -> WAV"
echo "=========================================="

# Adjust --input to your actual global dataset path on HPC
# Example: ~/globaldataset/data/global_dataset
INPUT_DIR="${HOME}/globaldataset/data/global_dataset"
OUTPUT_WAV_DIR="${SCRIPT_DIR}/data/preprocessed_wav"
METADATA_FILE="${HOME}/globaldataset/df_dataset.joblib"

# Only run preprocessing if WAV directory is empty or does not exist
WAV_COUNT=$(find "$OUTPUT_WAV_DIR" -name "*.wav" 2>/dev/null | wc -l)
echo "Existing WAV files: $WAV_COUNT"

if [ "$WAV_COUNT" -lt 10 ]; then
    echo "Running preprocessing..."
    python preprocess_global_dataset.py \
        --input "$INPUT_DIR" \
        --output "$OUTPUT_WAV_DIR" \
        --workers 8
    
    if [ $? -ne 0 ]; then
        echo "[ERROR] Preprocessing failed!"
        exit 1
    fi
else
    echo "Preprocessing already done ($WAV_COUNT WAV files found), skipping."
fi

echo ""
echo "=========================================="
echo "Phase 2: Tethys Analysis"
echo "=========================================="

python run_calculation.py

echo ""
echo "=========================================="
echo "Phase 3: Post-processing (add species info)"
echo "=========================================="

python postprocess_add_species.py --metadata "$METADATA_FILE"

echo ""
echo "=========================================="
echo "All phases complete!"
echo "=========================================="
