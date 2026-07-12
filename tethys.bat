@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

:: ============================================
::   Tethys Scientific Control System
::   Unified CLI Launcher v1.0
:: ============================================

set PROJECT_ROOT=%~dp0
cd /d "%PROJECT_ROOT%"

:: Parse command (default to 'start' if no args)
if "%1"=="" goto :start
if /i "%1"=="/?" goto :help
if /i "%1"=="/h" goto :help
if /i "%1"=="/help" goto :help
if /i "%1"=="/start" goto :start
if /i "%1"=="start" goto :start
if /i "%1"=="stop" goto :stop
if /i "%1"=="restart" goto :restart
if /i "%1"=="status" goto :status
if /i "%1"=="dev" goto :dev
if /i "%1"=="build" goto :build
if /i "%1"=="help" goto :help
if /i "%1"=="-h" goto :help
if /i "%1"=="--help" goto :help

echo [ERROR] Unknown command: %1
goto :help

:: ============================================
::   START - Launch backend and frontend
:: ============================================
:start
title Tethys Desktop - Mission Control
echo.
echo    =========================================================================
echo    ::                                                                     ::
echo    ::   TTTTTTT  EEEEEEE  TTTTTTT  H     H  Y     Y  SSSSSSS              ::
echo    ::      T     E           T     H     H   Y   Y   S                    ::
echo    ::      T     EEEEE       T     HHHHHHH    Y Y    SSSSSSS              ::
echo    ::      T     E           T     H     H     Y           S              ::
echo    ::      T     EEEEEEE     T     H     H     Y     SSSSSSS              ::
echo    ::                                                                     ::
echo    ::    ===============================================================  ::
echo    ::        S C I E N T I F I C   S O U N D S C A P E                    ::
echo    ::           D Y N A M I C S   S Y S T E M                             ::
echo    ::    ===============================================================  ::
echo    ::                                                                     ::
echo    =========================================================================
echo.

:: Check dependencies
where conda >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Conda not found. Install Anaconda/Miniconda first.
    pause
    exit /b 1
)

echo [1/2] Preparing Application Environment...
:: Set environment variables for the launcher if needed
set PYTHONIOENCODING=utf-8

echo [2/2] Launching Mission Control...
echo.
conda run -n tethys-env --no-capture-output python launcher.py
echo.
echo [OK] Tethys Desktop Session Ended.
echo.
goto :eof

:: ============================================
::   STOP - Terminate all services
:: ============================================
:stop
title Tethys Desktop - Stopping...
echo.

call :load_ports

echo [1/3] Stopping backend listeners...
call :kill_port !API_PORT!
if not "!API_PORT!"=="17890" call :kill_port 17890

echo [2/3] Stopping frontend listeners...
call :kill_port !UI_PORT!
if not "!UI_PORT!"=="1420" call :kill_port 1420

echo [3/3] Stopping residual Tethys processes...
call :kill_tethys_processes

:: Clean up state file
if exist "%PROJECT_ROOT%.tethys_ports.json" del "%PROJECT_ROOT%.tethys_ports.json"

echo.
echo [OK] Tethys Desktop stopped.
timeout /t 2 >nul
goto :eof

:: ============================================
::   RESTART - Stop then start
:: ============================================
:restart
call :stop
timeout /t 2 /nobreak >nul
call :start
goto :eof

:: ============================================
::   STATUS - Check running services
:: ============================================
:status
echo.
echo   Tethys Service Status
echo   =====================
echo.

call :load_ports

set BACKEND_RUNNING=0
set FRONTEND_RUNNING=0

netstat -aon | findstr :!API_PORT! | findstr LISTENING >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo   [OK] Backend API    : Running ^(port !API_PORT!^)
    set BACKEND_RUNNING=1
) else (
    echo   [--] Backend API    : Stopped
)

netstat -aon | findstr :!UI_PORT! | findstr LISTENING >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo   [OK] Frontend UI    : Running ^(port !UI_PORT!^)
    set FRONTEND_RUNNING=1
) else (
    echo   [--] Frontend UI    : Stopped
)

echo.
if "!BACKEND_RUNNING!!FRONTEND_RUNNING!"=="11" (
    echo   Status: ALL SERVICES RUNNING
) else (
    echo   Status: SOME SERVICES STOPPED
)
echo.
goto :eof

:: ============================================
::   DEV - Development mode with logs
:: ============================================
:dev
title Tethys Desktop - Development Mode
echo.
echo   Starting in DEVELOPMENT mode...
echo   (Logs will be visible in terminal)
echo.

call :load_ports

start "Tethys API [DEV]" cmd /k "cd /d %PROJECT_ROOT% && conda activate tethys-env && python -m tethys_api --port !API_PORT!"
timeout /t 3 /nobreak >nul
start "Tethys UI [DEV]" cmd /k "cd /d %PROJECT_ROOT%tethys_desktop\app && set VITE_API_PORT=!API_PORT! && npm run dev"
timeout /t 4 /nobreak >nul
start http://localhost:!UI_PORT!
goto :eof

:: ============================================
::   INTERNAL HELPERS
:: ============================================
:load_ports
set API_PORT=17890
set UI_PORT=1420
if exist "%PROJECT_ROOT%.tethys_ports.json" (
    for /f "usebackq tokens=1,2 delims==" %%A in (`powershell -NoProfile -Command "try { $d = Get-Content -Raw -Path '%PROJECT_ROOT%.tethys_ports.json' | ConvertFrom-Json; if ($null -ne $d.api_port) { 'API=' + [string]$d.api_port }; if ($null -ne $d.ui_port) { 'UI=' + [string]$d.ui_port } } catch {}"`) do (
        if /I "%%A"=="API" set API_PORT=%%B
        if /I "%%A"=="UI" set UI_PORT=%%B
    )
    echo [INFO] Port state: API=!API_PORT!, UI=!UI_PORT!
)
goto :eof

:kill_port
set TARGET_PORT=%~1
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :!TARGET_PORT! ^| findstr LISTENING 2^>nul') do (
    taskkill /F /T /PID %%a >nul 2>&1
)
goto :eof

:kill_tethys_processes
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -like '*tethys-dynamics*' -and ( $_.CommandLine -like '*launcher.py*' -or $_.CommandLine -like '*-m tethys_api*' -or $_.CommandLine -like '*npm run dev*' -or $_.CommandLine -like '*vite*' ) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
goto :eof

:: ============================================
::   BUILD - Build production bundle
:: ============================================
:build
title Tethys Desktop - Building...
echo.
echo   Building production bundle...
echo.
cd /d "%PROJECT_ROOT%tethys_desktop\app"
call npm run build
echo.
echo   [OK] Build complete: dist/
goto :eof

:: ============================================
::   HELP - Show usage
:: ============================================
:help
echo.
echo   Tethys Desktop CLI
echo   ==================
echo.
echo   Usage: tethys ^<command^>
echo.
echo   Commands:
echo     start     Start backend and frontend services
echo     stop      Stop all running services
echo     restart   Restart all services
echo     status    Check service status
echo     dev       Start in development mode (visible logs)
echo     build     Build production bundle
echo     help      Show this help message
echo.
echo   Examples:
echo     tethys start
echo     tethys stop
echo     tethys status
echo.
goto :eof
