#!/bin/bash
###############################################################################
# Tethys HPC Environment Setup (Run ONCE on login node)
# Target: SJTU HPC (Pi 2.0 / Siyuan)
#
# Prerequisites:
#   - SSH login to cluster
#   - Project files uploaded to $HOME/tethys-dynamics
#
# Usage:
#   ssh your_username@login.hpc.example.edu
#   cd ~/tethys-dynamics
#   bash hpc/setup_hpc_env.sh
###############################################################################

set -e  # Exit on any error

echo "======================================================================"
echo "  Tethys HPC Environment Setup"
echo "======================================================================"

# 1. Load system Miniconda
module purge
module load miniconda3

# 2. Create dedicated Conda environment
echo "[1/7] Creating Conda environment (Python 3.9)..."
conda create -n tethys-env python=3.9 -y

# 3. Activate
source activate tethys-env

# 4. Install build prerequisites first (order matters for numba/madmom)
echo "[2/7] Installing build prerequisites..."
pip install --upgrade pip
pip install Cython numpy==1.23.5

# 5. Install PyTorch (CPU version for cpu queue; change for GPU queue)
echo "[3/7] Installing PyTorch (CPU)..."
pip install torch==2.3.1 torchvision==0.18.1 torchaudio==2.3.1 --index-url https://download.pytorch.org/whl/cpu

# 6. Install all project dependencies
echo "[4/7] Installing project dependencies..."
pip install -r requirements.txt

# 7. Install Linux TFLite runtime (for BirdNET)
echo "[5/7] Installing TFLite runtime..."
pip install ./tflite_runtime-2.5.0.post1-cp39-cp39-linux_x86_64.whl

# 8. Install tethys_system in editable mode
echo "[6/7] Installing tethys_system..."
pip install -e .

# 9. Verify installation
echo "[7/7] Verifying installation..."
python -c "
import tethys_system
from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.analysis.sensitivity_runner import run_sensitivity
print('[OK] tethys_system imported successfully')
print('[OK] Orchestrator available')
print('[OK] Sensitivity runner available')

import librosa, maad, torch, numpy, pandas, scipy
print(f'[OK] librosa={librosa.__version__}')
print(f'[OK] numpy={numpy.__version__}')
print(f'[OK] torch={torch.__version__}')
print(f'[OK] pandas={pandas.__version__}')
"

echo "======================================================================"
echo "  Setup Complete!"
echo ""
echo "  Submit production run:"
echo "    sbatch hpc/run_tethys_production.slurm"
echo ""
echo "  Submit sensitivity analysis:"
echo "    sbatch hpc/run_tethys_sensitivity.slurm"
echo ""
echo "  Monitor jobs:"
echo "    squeue -u \$USER"
echo "    sacct -j <JOB_ID>"
echo "======================================================================"
