"""
Main Application Entry Point for Tethys Harmony Studio.

Supports:
    - Automatic Conda environment validation and re-dispatch via conda_bridge
    - Launching the FastAPI + 60FPS WebAudio/Canvas Workstation server via uvicorn
    - Optional headless CLI batch analysis & 6-format export mode
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tethys_harmony_studio.engine.conda_bridge import (
    CondaBridge,
    DEFAULT_TETHYS_ENV_PYTHON,
    ensure_running_in_tethys_env,
    get_active_environment_info,
)

DEFAULT_STUDIO_PORT = 8865


def resolve_available_port(host: str, preferred_port: int, max_scan: int = 50) -> int:
    """
    Return `preferred_port` if bindable on `host`, otherwise scan upward for the
    first available TCP port so local port collisions never block startup.

    On Windows, SO_REUSEADDR can allow binding over an already-listening socket
    that also set SO_REUSEADDR (such as another uvicorn instance). Therefore we
    first probe active listeners via connect_ex, then verify exclusive bind.
    """
    base_port = max(1024, int(preferred_port))
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "", "::") else host
    for offset in range(max_scan + 1):
        cand = base_port + offset
        # Step 1: reject ports where any server is already actively listening
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.15)
            if probe.connect_ex((probe_host, cand)) == 0:
                continue
        # Step 2: verify we can exclusively bind this port
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                except OSError:
                    pass
            try:
                s.bind((host, cand))
                return cand
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def _open_browser_when_ready(url: str, timeout_sec: float = 20.0) -> None:
    """Wait until `/api/health` responds 200 OK before opening the browser."""
    health_url = f"{url.rstrip('/')}/api/health"
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    if payload.get("status") == "ok":
                        webbrowser.open(url)
                        return
        except Exception:
            time.sleep(0.2)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Tethys Harmony Studio for Fourier balance analysis and melody composition"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Server bind host (default: 127.0.0.1)")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_STUDIO_PORT,
        help=f"Preferred server bind port (default: {DEFAULT_STUDIO_PORT}; auto-increments if busy)",
    )
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser on startup")
    parser.add_argument(
        "--conda-exe",
        "--conda-env",
        dest="conda_exe",
        default=DEFAULT_TETHYS_ENV_PYTHON,
        help="Target Conda environment name or python.exe path",
    )
    parser.add_argument(
        "--skip-conda-reexec",
        action="store_true",
        help="Run in current Python interpreter without re-dispatching",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    target_exe = args.conda_exe
    if target_exe and not Path(target_exe).is_file():
        bridge = CondaBridge()
        for env in bridge.list_environments():
            if env["env_name"].lower() == str(target_exe).lower():
                target_exe = env["python_executable"]
                break

    if not args.skip_conda_reexec:
        ensure_running_in_tethys_env(target_python_exe=target_exe, auto_reexec=True)

    env_info = get_active_environment_info()
    print(f"[OK] Tethys Harmony Studio starting on Python: {env_info['python_exe']}")

    import uvicorn
    from tethys_harmony_studio.ui.server import app

    actual_port = resolve_available_port(args.host, args.port)
    if actual_port != args.port:
        print(f"[INFO] Port {args.port} is already in use; automatically bound to free port {actual_port}.")

    url = f"http://{args.host}:{actual_port}"
    print(f"[OK] Workstation URL: {url}")

    if not args.no_browser:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

    uvicorn.run(app, host=args.host, port=actual_port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
