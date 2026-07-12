#!/bin/bash
###############################################################################
# Tethys Sensitivity Analysis - SJTU HPC
# ========================================
# 200 variants x ~2,000 files, joblib.Parallel(36), exclusive 40-core node
# Checkpoint auto-resume: re-submit same script if job times out
###############################################################################

#SBATCH --job-name=tethys-sens
#SBATCH --partition=cpu
#SBATCH -N 1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=40
#SBATCH --exclusive
#SBATCH --output=tethys_sens_%j.out
#SBATCH --error=tethys_sens_%j.err
#SBATCH --mail-type=end,fail
#SBATCH --mail-user=YOUR_EMAIL@sjtu.edu.cn

# Prevent BLAS thread explosion (critical for joblib loky multiprocessing)
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMBA_NUM_THREADS=1
export JOBLIB_START_METHOD=loky
export TF_CPP_MIN_LOG_LEVEL=2
export MPLBACKEND=Agg

module load miniconda3
source activate /lustre/home/acct-yinshan/yinshan/.conda/envs/voiceprocgpu/envs/tethys-env

python run_sensitivity.py
