@echo off
SETLOCAL EnableDelayedExpansion

REM Tethys Harmony Studio Launcher for Windows
SET "SCRIPT_DIR=%~dp0"
SET "REPO_ROOT=%SCRIPT_DIR%.."
SET "RESOLVED_PYTHON="

IF DEFINED TETHYS_PYTHON (
    IF EXIST "%TETHYS_PYTHON%" SET "RESOLVED_PYTHON=%TETHYS_PYTHON%"
)

IF NOT DEFINED RESOLVED_PYTHON (
    IF EXIST "%USERPROFILE%\.conda\environments.txt" (
        FOR /F "usebackq delims=" %%E IN ("%USERPROFILE%\.conda\environments.txt") DO (
            IF /I "%%~nxE"=="tethys-env" (
                IF EXIST "%%E\python.exe" SET "RESOLVED_PYTHON=%%E\python.exe"
            )
        )
    )
)

pushd "%REPO_ROOT%"

IF DEFINED RESOLVED_PYTHON (
    echo [OK] Launching Tethys Harmony Studio using !RESOLVED_PYTHON! ...
    "!RESOLVED_PYTHON!" "%SCRIPT_DIR%app.py" %*
) ELSE (
    echo [INFO] Launching Tethys Harmony Studio via conda run -n tethys-env ...
    conda run --no-capture-output -n tethys-env python "%SCRIPT_DIR%app.py" %*
)

SET "EXIT_CODE=%ERRORLEVEL%"
popd

IF NOT "%EXIT_CODE%"=="0" (
    echo [ERROR] Tethys Harmony Studio exited with code %EXIT_CODE%.
    pause
)

ENDLOCAL
exit /b %EXIT_CODE%
