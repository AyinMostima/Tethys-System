@echo off
setlocal

:: =================================
:: Tethys System Setup Script for Windows
:: =================================
::
:: This script provides options to install or uninstall the Tethys system
:: within a dedicated Conda environment.
::

:: --- Configuration ---
set ENV_NAME=tethys-env
set PYTHON_VERSION=3.9
set REQUIREMENTS_FILE=requirements.txt
set TFLITE_WHEEL="tflite_runtime-2.5.0.post1-cp39-cp39-win_amd64.whl"

:: --- Main Menu ---
:Menu
cls
echo ========================================
echo  Tethys System Setup for Windows
echo ========================================
echo.
echo  Please choose an option:
echo.
echo    1. Install Tethys System
echo    2. Uninstall Tethys System
echo    3. Exit
echo.
set /p CHOICE="Enter your choice [1, 2, or 3]: "

if /I "%CHOICE%"=="1" goto Install
if /I "%CHOICE%"=="2" goto Uninstall
if /I "%CHOICE%"=="3" goto End
echo Invalid choice. Please try again.
pause
goto Menu


:: --- Installation Logic ---
:Install
cls
echo ========================================
echo  Starting Tethys System Installation
echo ========================================
echo.

:: 1. Check for Prerequisites
echo [CHECK] Verifying that Conda is available...
where conda >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Conda is not found in your system's PATH.
    echo Please install Anaconda/Miniconda and ensure it's added to your PATH.
    goto Failure
)
echo [OK] Conda found.
echo.

:: 2. Check for required files
echo [CHECK] Verifying required files exist...
if not exist "%REQUIREMENTS_FILE%" (
    echo [ERROR] %REQUIREMENTS_FILE% not found.
    goto Failure
)
if not exist %TFLITE_WHEEL% (
    echo [ERROR] TFLite wheel (%TFLITE_WHEEL%) not found.
    goto Failure
)
echo [OK] All required files found.
echo.


:: 3. Create Conda Environment
echo [STEP 1/4] Creating Conda environment '%ENV_NAME%' with Python %PYTHON_VERSION%...
conda create --name %ENV_NAME% python=%PYTHON_VERSION% -y
if %errorlevel% neq 0 (
    echo [ERROR] Failed to create the Conda environment.
    goto Failure
)
echo [SUCCESS] Environment created.
echo.

:: 4. Install Dependencies
:: We use 'conda run' as it is the most reliable way to execute commands in an environment from a script.
echo [STEP 2/4] Installing dependencies from %REQUIREMENTS_FILE%...
echo   - Upgrading pip...
call conda run -n %ENV_NAME% python -m pip install --upgrade pip
if %errorlevel% neq 0 ( echo [ERROR] Failed to upgrade pip. & goto Failure )

echo   - Installing Cython and Numpy...
call conda run -n %ENV_NAME% pip install Cython numpy==1.23.5
if %errorlevel% neq 0 ( echo [ERROR] Failed to install Cython/Numpy. & goto Failure )

echo   - Installing from requirements.txt...
call conda run -n %ENV_NAME% pip install -r %REQUIREMENTS_FILE%
if %errorlevel% neq 0 ( echo [ERROR] Failed to install from requirements.txt. & goto Failure )

echo   - Installing Desktop dependencies...
if exist requirements-desktop.txt (
    call conda run -n %ENV_NAME% pip install -r requirements-desktop.txt
    if %errorlevel% neq 0 ( echo [ERROR] Failed to install from requirements-desktop.txt. & goto Failure )
)

echo   - Installing TFLite Runtime...
call conda run -n %ENV_NAME% pip install %TFLITE_WHEEL%
if %errorlevel% neq 0 ( echo [ERROR] Failed to install the TFLite wheel. & goto Failure )

echo [SUCCESS] All dependencies installed.
echo.

:: 5. Install the Tethys System Package
echo [STEP 3/4] Installing the Tethys System package in editable mode...
call conda run -n %ENV_NAME% pip install -e .
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install the Tethys System package.
   goto Failure
)
echo [SUCCESS] Tethys System package installed.
echo.

:: 6. Final message
echo [STEP 4/4] Finalizing...
echo.
echo ====================================================================
echo  Installation Complete!
echo ====================================================================
echo.
echo To activate the environment, run:
echo   conda activate %ENV_NAME%
echo.
echo To run the example, first check the config file, then execute:
echo   python examples/full_analysis_example.py
echo.
goto End

:: --- Uninstallation Logic ---
:Uninstall
cls
echo ========================================
echo  Starting Tethys System Uninstallation
echo ========================================
echo.

:: 1. Check for Conda
echo [CHECK] Verifying that Conda is available...
where conda >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Conda is not found in your system's PATH.
    goto Failure
)
echo [OK] Conda found.
echo.

:: 2. Warn user
echo [WARNING] This will permanently remove the '%ENV_NAME%' Conda environment.
set /p CONFIRM="Are you sure you want to continue? [y/N]: "
if /I not "%CONFIRM%"=="y" (
    echo Aborted by user.
    goto End
)
echo.

:: 3. Remove environment
echo [INFO] Removing Conda environment '%ENV_NAME%'...
conda remove --name %ENV_NAME% --all -y
if %errorlevel% neq 0 (
    echo [ERROR] Failed to remove the Conda environment. It may not exist.
    goto Failure
)
echo.
echo ========================================
echo  Uninstallation Complete!
echo ========================================
echo The '%ENV_NAME%' environment has been removed.
echo.
goto End


:Failure
echo.
echo ========================================
echo  An error occurred. Aborting.
echo ========================================
echo Please review the messages above to diagnose the issue.
goto End


:End
echo.
pause
endlocal
