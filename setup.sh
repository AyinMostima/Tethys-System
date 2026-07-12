#!/bin/bash

# =================================
# Tethys System Setup Script for Linux/macOS
# =================================
#
# This script provides options to install or uninstall the Tethys system
# within a dedicated Conda environment.
#
# Usage:
#   1. Make the script executable: chmod +x setup.sh
#   2. Run the script: ./setup.sh
#

# --- Configuration ---
ENV_NAME="tethys-env"
PYTHON_VERSION="3.9"
REQUIREMENTS_FILE="requirements.txt"
TFLITE_WHEEL="./tflite_runtime-2.5.0.post1-cp39-cp39-linux_x86_64.whl"

# Exit immediately if a command exits with a non-zero status.
set -e

# --- Functions ---

# Function to print colorful headings
print_header() {
    echo ""
    echo "========================================"
    echo "  $1"
    echo "========================================"
    echo ""
}


# Installation function
install_system() {
    print_header "Starting Tethys System Installation"

    # 1. Check for Prerequisites
    echo "[CHECK] Verifying that Conda is available..."
    if ! command -v conda &> /dev/null; then
        echo "[ERROR] Conda is not found. Please install Anaconda/Miniconda."
        exit 1
    fi
    echo "[OK] Conda found."
    echo ""
    
    # 2. Check for required files
    echo "[CHECK] Verifying required files exist..."
    if [ ! -f "$REQUIREMENTS_FILE" ]; then
        echo "[ERROR] $REQUIREMENTS_FILE not found."
        exit 1
    fi
    if [ ! -f "$TFLITE_WHEEL" ]; then
        echo "[ERROR] TFLite wheel ($TFLITE_WHEEL) not found."
        exit 1
    fi
    echo "[OK] All required files found."
    echo ""

    # 3. Create Conda Environment
    echo "[STEP 1/4] Creating Conda environment '$ENV_NAME' with Python $PYTHON_VERSION..."
    conda create --name "$ENV_NAME" python="$PYTHON_VERSION" -y
    echo "[SUCCESS] Environment created."
    echo ""

    # 4. Activate environment and install dependencies
    echo "[INFO] Activating environment to install packages..."
    # Source conda functionality into the current script's shell
    eval "$(conda shell.bash hook)"
    conda activate "$ENV_NAME"

    echo "[STEP 2/4] Installing dependencies from $REQUIREMENTS_FILE..."
    echo "  - Upgrading pip..."
    python -m pip install --upgrade pip

    echo "  - Installing Cython and Numpy..."
    pip install Cython numpy==1.23.5
    
    echo "  - Installing from requirements.txt..."
    pip install -r "$REQUIREMENTS_FILE"

    echo "  - Installing TFLite Runtime..."
    pip install "$TFLITE_WHEEL"
    echo "[SUCCESS] All dependencies installed."
    echo ""

    # 5. Install the Tethys System Package
    echo "[STEP 3/4] Installing the Tethys System package in editable mode..."
    pip install -e .
    echo "[SUCCESS] Tethys System package installed."
    echo ""
    
    # Deactivate the environment for a clean exit
    conda deactivate

    # 6. Final message
    print_header "Installation Complete!"
    echo "To activate the environment, run:"
    echo "  conda activate $ENV_NAME"
    echo ""
    echo "To run the example, first check the config file, then execute:"
    echo "  python examples/full_analysis_example.py"
    echo ""
}

# Uninstallation function
uninstall_system() {
    print_header "Starting Tethys System Uninstallation"

    # 1. Check for Conda
    echo "[CHECK] Verifying that Conda is available..."
    if ! command -v conda &> /dev/null; then
        echo "[ERROR] Conda is not found. Please install Anaconda/Miniconda."
        exit 1
    fi
    echo "[OK] Conda found."
    echo ""
    
    # 2. Warn user
    echo "[WARNING] This will permanently remove the '$ENV_NAME' Conda environment."
    read -p "Are you sure you want to continue? [y/N]: " confirm
    if [[ ! "$confirm" =~ ^[yY](es)?$ ]]; then
        echo "Aborted by user."
        exit 0
    fi
    echo ""

    # 3. Remove environment
    echo "[INFO] Removing Conda environment '$ENV_NAME'..."
    if conda env remove --name "$ENV_NAME" -y; then
        print_header "Uninstallation Complete!"
        echo "The '$ENV_NAME' environment has been removed."
    else
        echo "[ERROR] Failed to remove the Conda environment. It may not exist."
    fi
}

# --- Main Menu Logic ---
while true; do
	# The 'set +e' is to prevent the script from exiting if the user enters an invalid choice
    set +e 
    clear
    echo "========================================"
    echo "  Tethys System Setup for Linux/macOS"
    echo "========================================"
    echo ""
    echo "  Please choose an option:"
    echo ""
    echo "    1. Install Tethys System"
    echo "    2. Uninstall Tethys System"
    echo "    3. Exit"
    echo ""
    read -p "Enter your choice [1, 2, or 3]: " choice

    case $choice in
        1)
            set -e # Re-enable exit on error for the function
            install_system
            break
            ;;
        2)
            set -e # Re-enable exit on error for the function
            uninstall_system
            break
            ;;
        3)
            echo "Exiting."
            break
            ;;
        *)
            echo "Invalid choice. Please press Enter to try again."
            read -r
            ;;
    esac
done
