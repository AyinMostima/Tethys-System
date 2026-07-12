"""
Tethys Desktop Launcher - Split Architecture Version

This launcher:
1. Starts the API backend via conda environment (tethys-env)
2. Serves the pre-built Vue frontend (or dev server if dist not found)
3. Creates a native webview window with proper icon support on Windows

Usage:
    python launcher.py              # Normal mode (uses dist/ if available)
    python launcher.py --dev        # Force development mode
    python launcher.py --build      # Rebuild frontend before launching
"""
import webview
import threading
import sys
import os
import time
import requests
import subprocess
import signal
import ctypes
import psutil
import json
import socket
from pathlib import Path
from typing import Optional
import http.server
import socketserver
import argparse
from concurrent.futures import ThreadPoolExecutor

# --- Configuration ---
# Default ports - will be overridden by find_free_port() if occupied
DEFAULT_API_PORT = 17890
DEFAULT_UI_PORT = 1420
APP_TITLE = "Tethys Desktop - Scientific Control System"
CONDA_ENV_NAME = "tethys-env"

# --- Paths ---
PROJECT_ROOT = Path(__file__).parent.resolve()
ICON_PATH = Path("tethys_desktop") / "resources" / "tethys_icon.ico"
DIST_PATH = PROJECT_ROOT / "tethys_desktop" / "app" / "dist"
APP_PATH = PROJECT_ROOT / "tethys_desktop" / "app"
PORTS_FILE = PROJECT_ROOT / ".tethys_ports.json"


def resolve_project_path(path: Path) -> Path:
    """Resolve a project-relative path only when an absolute path is required."""
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return (PROJECT_ROOT / candidate).resolve()

# --- Windows App Identity (for proper taskbar icon) ---
APP_ID = "TethysDesktop.ScientificControlSystem.1.0"

def setup_windows_app_identity():
    """
    Set the AppUserModelID for proper Windows taskbar identification.
    This must be called BEFORE creating any windows.
    
    Without this, Windows groups pywebview windows under 'python.exe' 
    and uses the Python icon for the taskbar.
    """
    if sys.platform != 'win32':
        return
    
    try:
        # Use shell32's SetCurrentProcessExplicitAppUserModelID
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        print(f"[Launcher] Windows App ID set: {APP_ID}")
    except Exception as e:
        print(f"[Launcher] Warning: Could not set App ID: {e}")

# Call immediately on module load
setup_windows_app_identity()


# --- Windows Icon API ---
def set_all_process_window_icons(icon_path: str) -> bool:
    """
    Set icon on ALL visible windows belonging to the current process.
    This is a brute-force approach to ensure the taskbar icon is set.
    """
    if sys.platform != 'win32':
        return False
    
    resolved_icon_path = resolve_project_path(Path(icon_path))
    if not resolved_icon_path.exists():
        print(f"[Launcher] Icon file not found: {resolved_icon_path}")
        return False

    icon_path_str = str(resolved_icon_path)
    
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        
        # Load icons
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x10
        
        small_icon = user32.LoadImageW(None, icon_path_str, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        large_icon = user32.LoadImageW(None, icon_path_str, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
        
        if not small_icon and not large_icon:
            print("[Launcher] Failed to load icon images")
            return False
        
        # Get current process ID
        current_pid = os.getpid()
        
        # Constants
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        GCLP_HICON = -14
        GCLP_HICONSM = -34
        GW_OWNER = 4
        
        # Setup SetClassLongPtrW
        SetClassLongPtrW = user32.SetClassLongPtrW
        SetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        SetClassLongPtrW.restype = ctypes.c_void_p
        
        # Find all windows belonging to our process
        all_hwnds = []
        
        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_callback(hwnd, lparam):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == current_pid:
                all_hwnds.append(hwnd)
            return True
        
        user32.EnumWindows(enum_callback, 0)
        
        # Find top-level windows (those with no owner or are visible on taskbar)
        taskbar_hwnds = set()
        for hwnd in all_hwnds:
            if user32.IsWindowVisible(hwnd):
                # Get the owner window (if any)
                owner = user32.GetWindow(hwnd, GW_OWNER)
                if owner == 0:
                    # This is a top-level window (no owner) - likely shows in taskbar
                    taskbar_hwnds.add(hwnd)
                
                # Also add the window itself
                taskbar_hwnds.add(hwnd)
        
        if not taskbar_hwnds:
            print("[Launcher] No windows found to set icon on")
            return False
        
        # Set icon on ALL found windows
        for hwnd in taskbar_hwnds:
            try:
                # WM_SETICON for title bar
                if small_icon:
                    user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, small_icon)
                if large_icon:
                    user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, large_icon)
                
                # SetClassLongPtrW for taskbar
                if large_icon:
                    SetClassLongPtrW(hwnd, GCLP_HICON, large_icon)
                if small_icon:
                    SetClassLongPtrW(hwnd, GCLP_HICONSM, small_icon)
            except Exception:
                pass
        
        print(f"[Launcher] Icon set on {len(taskbar_hwnds)} window(s)")
        return True
        
    except Exception as e:
        print(f"[Launcher] Failed to set window icon: {e}")
        import traceback
        traceback.print_exc()
        return False


def on_window_shown(window):
    """
    Callback for pywebview's 'shown' event.
    Sets the window icon using the WinForms Form.Icon property directly.
    This is the correct method for Windows taskbar icon with pywebview.
    """
    if sys.platform != 'win32':
        return
    
    def set_icon():
        time.sleep(0.3)  # Brief delay for window to fully initialize
        
        try:
            native_form = window.native
            if native_form is None:
                print("[Launcher] Warning: Native form not available")
                return
            
            icon_path_str = str(resolve_project_path(ICON_PATH))
            
            # Try to set the WinForms Form.Icon property directly
            # This requires importing System.Drawing from .NET
            try:
                import clr
                clr.AddReference("System.Drawing")
                from System.Drawing import Icon as DrawingIcon
                
                native_form.Icon = DrawingIcon(icon_path_str)
                print("[Launcher] WinForms Icon set successfully via .NET")
                return
            except ImportError:
                pass
            
            # Alternative: Use ctypes to load and set icon via Windows API
            # on the actual Form handle
            user32 = ctypes.windll.user32
            
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x10
            WM_SETICON = 0x0080
            ICON_SMALL = 0
            ICON_BIG = 1
            
            # Load icons
            small_icon = user32.LoadImageW(None, icon_path_str, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
            large_icon = user32.LoadImageW(None, icon_path_str, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
            
            # Get hwnd from native form
            if hasattr(native_form, 'Handle'):
                handle = native_form.Handle
                if hasattr(handle, 'ToInt64'):
                    hwnd = handle.ToInt64()
                elif hasattr(handle, '__int__'):
                    hwnd = int(handle)
                else:
                    hwnd = int(str(handle))
                
                if small_icon:
                    user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, small_icon)
                if large_icon:
                    user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, large_icon)
                
                # Also set class icon
                GCLP_HICON = -14
                GCLP_HICONSM = -34
                SetClassLongPtrW = user32.SetClassLongPtrW
                SetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
                SetClassLongPtrW.restype = ctypes.c_void_p
                
                if large_icon:
                    SetClassLongPtrW(hwnd, GCLP_HICON, large_icon)
                if small_icon:
                    SetClassLongPtrW(hwnd, GCLP_HICONSM, small_icon)
                
                print(f"[Launcher] Icon set via WM_SETICON (hwnd={hwnd})")
                
        except Exception as e:
            print(f"[Launcher] Error setting icon: {e}")
            import traceback
            traceback.print_exc()
    
    # Run in background thread
    icon_thread = threading.Thread(target=set_icon, daemon=True)
    icon_thread.start()


# --- Port Management (Dynamic) ---
def find_free_port(preferred: int, max_attempts: int = 20) -> int:
    """
    Find a free TCP port. Try the preferred port first; if it is occupied
    or blocked (e.g. by Hyper-V TCP exclusion ranges), scan upwards.
    Falls back to OS-assigned ephemeral port as last resort.
    """
    for offset in range(max_attempts):
        candidate = preferred + offset
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(('127.0.0.1', candidate))
            sock.close()
            if candidate != preferred:
                print(f"[Launcher] Port {preferred} unavailable, using {candidate}")
            return candidate
        except OSError:
            sock.close()
            continue
    # Absolute fallback: let the OS pick an ephemeral port
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    print(f"[Launcher] All preferred ports occupied, OS assigned port {port}")
    return port


def write_ports_file(api_port: int, ui_port: int):
    """Write running port info to a JSON state file for tethys.bat and other tools."""
    data = {"api_port": api_port, "ui_port": ui_port}
    try:
        PORTS_FILE.write_text(json.dumps(data), encoding='utf-8')
        print(f"[Launcher] Ports file written: {PORTS_FILE}")
    except Exception as e:
        print(f"[Launcher] Warning: Could not write ports file: {e}")


def read_ports_file() -> dict:
    """Read port info from state file. Returns defaults if file missing."""
    try:
        if PORTS_FILE.exists():
            return json.loads(PORTS_FILE.read_text(encoding='utf-8'))
    except Exception:
        pass
    return {"api_port": DEFAULT_API_PORT, "ui_port": DEFAULT_UI_PORT}


def cleanup_ports_file():
    """Remove the ports state file on shutdown."""
    try:
        if PORTS_FILE.exists():
            PORTS_FILE.unlink()
    except Exception:
        pass


def kill_process_on_port(port: int):
    """
    Kill process on port using native OS commands.
    Much faster than iterating all processes with psutil.
    """
    if sys.platform == 'win32':
        try:
            # Use netstat to find PID directly - much faster than psutil.process_iter()
            result = subprocess.run(
                f'netstat -ano | findstr ":{port}" | findstr "LISTENING"',
                shell=True, capture_output=True, text=True, timeout=2
            )
            for line in result.stdout.strip().split('\n'):
                if line.strip():
                    parts = line.split()
                    if len(parts) >= 5:
                        pid = int(parts[-1])
                        if pid > 0:
                            print(f"[Launcher] Terminating PID {pid} on port {port}...")
                            subprocess.run(
                                ['taskkill', '/F', '/T', '/PID', str(pid)],
                                capture_output=True, timeout=2
                            )
        except Exception:
            pass
    else:
        # Fallback to psutil for non-Windows
        for proc in psutil.process_iter():
            try:
                conns = proc.net_connections(kind='inet')
                for conn in conns:
                    if conn.laddr.port == port:
                        print(f"[Launcher] Found process {proc.name()} (PID: {proc.pid}) on port {port}. Terminating...")
                        proc.terminate()
                        proc.wait(timeout=3)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, Exception):
                pass


def cleanup_environment(api_port: int, ui_port: int):
    """Ensure ports are clean before starting."""
    print("[Launcher] Pre-flight check: Cleaning up ports...")
    kill_process_on_port(api_port)
    kill_process_on_port(ui_port)


# --- Backend Management (Conda-based) ---
def start_backend(api_port: int) -> subprocess.Popen:
    """
    Start the FastAPI backend via conda environment.
    This allows the API to use tethys_system with all ML dependencies.
    """
    print(f"[Launcher] Starting Tethys API via conda env '{CONDA_ENV_NAME}' on port {api_port}...")
    
    # Use conda run to execute in the correct environment
    # On Windows, we need shell=True for conda to work
    cmd = f'conda run -n {CONDA_ENV_NAME} --no-capture-output python -m tethys_api --port {api_port}'
    
    return subprocess.Popen(
        cmd, 
        stdout=subprocess.PIPE, 
        stderr=subprocess.STDOUT,
        shell=True,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    )


# --- Frontend Management ---
def start_frontend_dev(ui_port: int, api_port: int) -> subprocess.Popen:
    """Start the Vue dev server (development mode only)."""
    print(f"[Launcher] Starting Tethys UI (Dev Mode) on port {ui_port}...")
    # Pass port and API port via environment variables that Vite can read
    env = os.environ.copy()
    env['VITE_PORT'] = str(ui_port)
    env['VITE_API_PORT'] = str(api_port)
    return subprocess.Popen(
        ["npm", "run", "dev", "--", "--port", str(ui_port)],
        cwd=str(APP_PATH),
        shell=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env
    )


def inject_runtime_config(api_port: int):
    """
    Write a runtime_config.js into dist/ so the static build can discover
    the API port at runtime (import.meta.env is not available in static mode).
    """
    config_js = DIST_PATH / "runtime_config.js"
    config_js.write_text(
        f"// Auto-generated by launcher.py - do not commit\n"
        f"window.__TETHYS_API_PORT__ = {api_port};\n",
        encoding='utf-8'
    )
    print(f"[Launcher] Injected runtime_config.js (API port={api_port})")


def start_frontend_static(ui_port: int, api_port: int) -> subprocess.Popen:
    """
    Serve the pre-built static files from dist/.
    Uses Python's built-in HTTP server for simplicity.
    """
    print(f"[Launcher] Serving static UI from {DIST_PATH} on port {ui_port}...")

    # Inject runtime API port config into the dist folder
    inject_runtime_config(api_port)

    # Use a simple HTTP server to serve the dist folder
    cmd = [
        sys.executable, "-m", "http.server",
        str(ui_port),
        "--directory", str(DIST_PATH),
        "--bind", "localhost"
    ]

    return subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    )


def build_frontend():
    """Build the Vue frontend (npm run build)."""
    print("[Launcher] Building frontend...")
    result = subprocess.run(
        ["npm", "run", "build"],
        cwd=str(APP_PATH),
        shell=True,
        capture_output=True,
        text=True
    )
    if result.returncode != 0:
        print(f"[ERROR] Frontend build failed:\n{result.stderr}")
        return False
    print("[Launcher] Frontend build completed successfully")
    return True


def _latest_mtime_under(path: Path) -> float:
    """
    Return the latest modification time under a file/directory path.
    Returns 0.0 when the path does not exist.
    """
    if not path.exists():
        return 0.0

    if path.is_file():
        try:
            return path.stat().st_mtime
        except Exception:
            return 0.0

    latest = 0.0
    try:
        for p in path.rglob("*"):
            if p.is_file():
                try:
                    latest = max(latest, p.stat().st_mtime)
                except Exception:
                    continue
    except Exception:
        return 0.0
    return latest


def is_frontend_build_stale() -> bool:
    """
    Detect whether dist/ is older than frontend sources/config.

    This prevents launching stale static UI when source code changed but
    `npm run build` was not executed.
    """
    if not DIST_PATH.exists():
        return True

    source_candidates = [
        APP_PATH / "src",
        APP_PATH / "index.html",
        APP_PATH / "vite.config.ts",
        APP_PATH / "tsconfig.json",
    ]
    dist_candidates = [
        DIST_PATH,
        DIST_PATH / "index.html",
        DIST_PATH / "assets",
    ]

    latest_source = max(_latest_mtime_under(p) for p in source_candidates)
    latest_dist = max(_latest_mtime_under(p) for p in dist_candidates)

    # If we cannot determine dist mtime but dist exists, treat as stale.
    if latest_dist <= 0:
        return True

    return latest_source > latest_dist


def wait_for_service(url: str, name: str, timeout: int = 30) -> bool:
    """
    Wait for a service to become available.
    Uses exponential backoff for faster initial detection.
    """
    print(f"[Launcher] Waiting for {name}...")
    start_time = time.time()
    attempt = 0
    while time.time() - start_time < timeout:
        try:
            response = requests.get(url, timeout=0.5)  # Reduced from 2s
            if response.status_code in [200, 404]:
                elapsed = time.time() - start_time
                print(f"[Launcher] {name} is READY. ({elapsed:.1f}s)")
                return True
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            pass
        # Exponential backoff: 0.15s -> 0.22s -> 0.33s -> 0.5s -> 0.75s -> 1.0s (max)
        sleep_time = min(0.15 * (1.5 ** attempt), 1.0)
        time.sleep(sleep_time)
        attempt += 1
    print(f"[ERROR] {name} timed out after {timeout}s.")
    return False


# --- Main Application ---
def main():
    parser = argparse.ArgumentParser(description="Tethys Desktop Launcher")
    parser.add_argument("--dev", action="store_true", help="Force development mode (npm run dev)")
    parser.add_argument("--build", action="store_true", help="Rebuild frontend before launching")
    args = parser.parse_args()

    backend_proc: Optional[subprocess.Popen] = None
    frontend_proc: Optional[subprocess.Popen] = None

    # 0. Dynamic port discovery
    api_port = find_free_port(DEFAULT_API_PORT)
    ui_port = find_free_port(DEFAULT_UI_PORT)
    api_url = f"http://127.0.0.1:{api_port}"
    ui_url = f"http://localhost:{ui_port}"
    print(f"[Launcher] Allocated ports: API={api_port}, UI={ui_port}")

    try:
        # 1. Cleanup old processes on the chosen ports
        cleanup_environment(api_port, ui_port)

        # 2. Write ports state file for tethys.bat stop/status
        write_ports_file(api_port, ui_port)

        # 3. Rebuild frontend when requested or when static build is stale.
        force_dev_mode = False
        if args.dev:
            print("[Launcher] Dev mode forced by --dev")
        else:
            needs_build = args.build or is_frontend_build_stale()
            if needs_build:
                reason = "--build flag" if args.build else "frontend sources changed"
                print(f"[Launcher] Frontend build required ({reason}).")
                if not build_frontend():
                    if args.build:
                        input("Press Enter to exit...")
                        sys.exit(1)
                    print("[Launcher] Build failed; falling back to dev mode.")
                    force_dev_mode = True

        # 4. Determine frontend mode
        use_dev_mode = args.dev or force_dev_mode or not DIST_PATH.exists()
        if use_dev_mode and not args.dev:
            print(f"[Launcher] Static dist unavailable; using dev mode.")

        # 5. Start backend & frontend
        try:
            backend_proc = start_backend(api_port)

            if use_dev_mode:
                frontend_proc = start_frontend_dev(ui_port, api_port)
            else:
                frontend_proc = start_frontend_static(ui_port, api_port)

        except Exception as e:
            print(f"[CRITICAL] Failed to launch sub-processes: {e}")
            time.sleep(5)  # Brief pause to show error
            sys.exit(1)

        # 6. Wait for services (parallel for faster startup)
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                api_future = executor.submit(wait_for_service, f"{api_url}/health", "Tethys API")
                ui_future = executor.submit(wait_for_service, ui_url, "Tethys UI")
                api_ready = api_future.result()
                ui_ready = ui_future.result()
        except Exception as e:
            print(f"[CRITICAL] Error while waiting for services: {e}")
            api_ready = False

        if not api_ready:
            print("[CRITICAL] API failed to start or is unreachable. Aborting.")
            time.sleep(5)  # Brief pause to show error
            sys.exit(1)

        # 7. Create Native Window
        window = webview.create_window(
            APP_TITLE,
            ui_url,
            width=1280,
            height=720,
            min_size=(1024, 600),
            confirm_close=True,
            text_select=False
        )

        # 8. Register icon setting callback (Windows-specific)
        if sys.platform == 'win32':
            window.events.shown += lambda: on_window_shown(window)

        print(f"[Launcher] Interface launched. Monitoring lifecycle...")

        # 9. Start webview (blocking)
        webview.start()

    except Exception as e:
        print(f"\n[FATAL ERROR] An unexpected error occurred: {e}")
        import traceback
        traceback.print_exc()
        time.sleep(5)  # Brief pause to show error

    finally:
        # 10. Universal Cleanup
        print("[Launcher] Shutting down all services...")

        for proc in [backend_proc, frontend_proc]:
            if proc is None:
                continue
            try:
                if sys.platform == 'win32':
                    subprocess.run(
                        ['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                else:
                    proc.terminate()
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass

        # Double check ports and remove state file
        cleanup_environment(api_port, ui_port)
        cleanup_ports_file()
        print("[OK] Tethys Desktop cleaned up. Goodbye.")
        sys.exit(0)


if __name__ == '__main__':
    main()
