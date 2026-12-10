# Installation Guide

<div align="center">

**Complete Installation Instructions for Tethys Soundscape Analysis System**

</div>

---

## Table of Contents

1. [System Requirements](#system-requirements)
2. [Installation Overview](#installation-overview)
3. [Windows Installation](#windows-installation)
4. [Linux Installation](#linux-installation)
5. [Verification](#verification)
6. [Troubleshooting](#troubleshooting)
7. [Uninstallation](#uninstallation)

---

## Installation Overview

Tethys has a **two-tier** installation model:

| Tier                      | What You Get                                                                             | Requirements                     |
| ------------------------- | ---------------------------------------------------------------------------------------- | -------------------------------- |
| **Core (Required)**       | All analysis algorithms, Python API, command-line batch processing, sensitivity analysis | Python 3.9, Conda                |
| **Desktop UI (Optional)** | Graphical interface with interactive controls, real-time progress, visualization         | Node.js 18+, in addition to Core |

> **Most users (especially on HPC/servers) only need the Core tier.** The Desktop UI is a convenience layer for local interactive use.

## System Requirements

### Hardware Requirements

| Component | Minimum      | Recommended            |
| --------- | ------------ | ---------------------- |
| CPU       | 4 cores      | 8+ cores               |
| RAM       | 8 GB         | 16 GB                  |
| Storage   | 2 GB free    | 10 GB free             |
| GPU       | Not required | NVIDIA CUDA (optional) |

### Software Requirements

| Component        | Version                      | Notes                          |
| ---------------- | ---------------------------- | ------------------------------ |
| Operating System | Windows 10/11, Ubuntu 20.04+ | Windows primary                |
| Python           | 3.9.x                        | Required version               |
| Conda            | Latest                       | Anaconda or Miniconda          |
| Node.js          | 18+                          | **Optional** - Desktop UI only |
| Git              | Latest                       | For cloning repository         |

---

## Windows Installation

### Method 1: Interactive Installer (Recommended)

The simplest installation method using the provided batch script:

```powershell
# 1. Clone the repository
git clone https://github.com/AyinMostima/Tethys-System.git
cd tethys-dynamics

# 2. Run the interactive installer
.\setup.bat
```

The installer will guide you through:

- Creating `tethys-env` Conda environment
- Installing Python dependencies
- Installing TFLite runtime
- Building the desktop UI (optional)

### Method 2: Manual Installation

#### Step 1: Prerequisites

Ensure you have Conda installed. If not, install [Miniconda](https://docs.conda.io/en/latest/miniconda.html).

```powershell
# Verify Conda is available
conda --version
```

#### Step 2: Create Conda Environment

```powershell
# Create new environment with Python 3.9
conda create --name tethys-env python=3.9 -y

# Activate the environment
conda activate tethys-env
```

#### Step 3: Upgrade pip

```powershell
python -m pip install --upgrade pip
```

#### Step 4: Install Build Dependencies

```powershell
# Install Cython and NumPy first (required for some packages)
pip install Cython numpy==1.23.5
```

#### Step 5: Install Requirements

```powershell
pip install -r requirements.txt
```

#### Step 6: Install TFLite Runtime

The TFLite runtime wheel is included in the repository:

```powershell
pip install ".\tflite_runtime-2.5.0.post1-cp39-cp39-win_amd64.whl"
```

#### Step 7: Install Tethys System

```powershell
pip install -e .
```

#### Step 8: Install Desktop UI (Optional)

> **The Desktop UI is entirely optional.** All analysis features are accessible via the Python API and command-line scripts without the frontend. Only install the frontend if you want the graphical interface.

Prerequisites: [Node.js](https://nodejs.org/) v18 or later.

If you want to use the graphical interface:

```powershell
# Install Desktop Python dependencies (pywebview, FastAPI, etc.)
pip install -r requirements-desktop.txt

# Navigate to frontend directory
cd tethys_desktop\app

# Install Node.js dependencies
npm install

# Build the frontend
npm run build

# Return to project root
cd ..\..
```

---

## Linux Installation

### Ubuntu / Debian

#### Step 1: Install Prerequisites

```bash
# Update system packages
sudo apt update && sudo apt upgrade -y

# Install system dependencies
sudo apt install -y build-essential libsndfile1 ffmpeg git

# Install Miniconda if not present
if ! command -v conda &> /dev/null; then
    wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
    bash Miniconda3-latest-Linux-x86_64.sh -b
    ~/miniconda3/bin/conda init
    source ~/.bashrc
fi
```

#### Step 2: Clone and Setup

```bash
# Clone repository
git clone https://github.com/AyinMostima/Tethys-System.git
cd tethys-dynamics

# Create Conda environment
conda create --name tethys-env python=3.9 -y
conda activate tethys-env

# Upgrade pip
python -m pip install --upgrade pip

# Install dependencies
pip install Cython numpy==1.23.5
pip install -r requirements.txt

# Install TFLite runtime (Linux version)
pip install ./tflite_runtime-2.5.0.post1-cp39-cp39-linux_x86_64.whl

# Install Tethys
pip install -e .
```

#### Step 3: Desktop UI (Optional)

> **The Desktop UI is entirely optional.** All analysis features work without it.

```bash
# Install Desktop Python dependencies
pip install -r requirements-desktop.txt

# Install Node.js via NVM
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.0/install.sh | bash
source ~/.nvm/nvm.sh
nvm install 18
nvm use 18

# Build frontend
cd tethys_desktop/app
npm install
npm run build
cd ../..
```

---

## Verification

### Step 1: Verify Core Installation

```powershell
conda activate tethys-env

# Test Python imports
python -c "import tethys_system; print('Core OK')"
python -c "import librosa; print('librosa OK')"
python -c "import maad; print('maad OK')"
python -c "from tflite_runtime.interpreter import Interpreter; print('TFLite OK')"
```

### Step 2: Run Tests

```powershell
# Run the test suite
python -m pytest tests/ -q
```

### Step 3: Run Example Analysis

```powershell
# Run the full analysis example
python .\examples\full_analysis_example.py
```

Expected output:

```
[INFO] Loading configuration from examples/config.json
[INFO] Scanning for audio files in examples/data
[INFO] Found 3 audio files
[INFO] Processing batch 1/1...
[INFO] Analysis complete. Results saved to examples/output/
```

### Step 4: Launch Desktop UI (Optional)

```powershell
python launcher.py
```

The application should:

1. Display "[Launcher] Starting Tethys API..."
2. Display "[Launcher] Tethys API is READY."
3. Open a window titled "Tethys Desktop - Scientific Control System"

---

## Troubleshooting

### Common Issues

#### Issue: `pip install` fails with compilation errors

**Solution**: Install build tools and dependencies first:

```powershell
# Windows
pip install Cython numpy==1.23.5

# If still failing, install Visual C++ Build Tools
# Download from: https://visualstudio.microsoft.com/visual-cpp-build-tools/
```

#### Issue: `ModuleNotFoundError: No module named 'tethys_system'`

**Solution**: Ensure you installed the package:

```powershell
pip install -e .
```

#### Issue: `librosa.load()` fails with audio files

**Solution**: Install audio codecs:

```powershell
# Windows (via Conda)
conda install -c conda-forge ffmpeg

# Linux
sudo apt install ffmpeg
```

#### Issue: TFLite runtime import error

**Solution**: Ensure you're using Python 3.9 and the correct wheel:

```powershell
python --version  # Should be 3.9.x

# Reinstall correct wheel
pip uninstall tflite-runtime -y
pip install ".\tflite_runtime-2.5.0.post1-cp39-cp39-win_amd64.whl"
```

#### Issue: Desktop UI shows blank window

**Solution**: Rebuild the frontend:

```powershell
cd tethys_desktop\app
npm run build
cd ..\..
python launcher.py
```

#### Issue: Port 17890 or 1420 already in use

**Solution**: The launcher automatically cleans ports:

```powershell
# Manual port cleanup (Windows)
netstat -ano | findstr :17890
taskkill /PID <PID> /F

netstat -ano | findstr :1420
taskkill /PID <PID> /F
```

#### Issue: Memory error during analysis

**Solution**: Reduce batch size in configuration:

```json
{
  "global": {
    "batch_size": 5 // Reduce from default
  }
}
```

---

## Uninstallation

### Remove Tethys Environment

```powershell
# Deactivate if active
conda deactivate

# Remove the environment
conda remove --name tethys-env --all -y

# Verify removal
conda env list
```

### Remove Project Files

```powershell
# Remove the project directory
cd ..
Remove-Item -Recurse -Force tethys-dynamics
```

---

## Next Steps

After successful installation:

1. Read the [Quick Start Guide](QuickStart_EN.md)
2. Explore [Configuration Options](Configuration_EN.md)
3. Review the [User Guidance](Guidance.md)
4. Try the [Example Scripts](../examples/)

---

<div align="center">

**Tethys Soundscape Analysis System** · Installation Guide v1.0

</div>
