"""
Conda Environment Discovery, Health Verification, and Execution Bridge.

This module binds Tethys Harmony Studio to the designated Conda environment
(default environment name: tethys-env, overridable via TETHYS_PYTHON) while
supporting automatic discovery and runtime switching across local Conda
environments.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_PREFERRED_ENV_NAME = "tethys-env"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _env_name_from_python(python_exe: Path) -> str:
    """Derive Conda environment name from a Windows or POSIX Python path."""
    parent = python_exe.parent
    if parent.name.lower() in ("bin", "scripts"):
        return parent.parent.name
    return parent.name


def _python_from_env_dir(env_dir: Path) -> Optional[Path]:
    """Return the Python executable inside a Conda environment directory."""
    for candidate in (env_dir / "python.exe", env_dir / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return None


def _detect_default_preferred_python(env_name: str = DEFAULT_PREFERRED_ENV_NAME) -> str:
    """Resolve the default preferred Python executable without hardcoded host paths."""
    env_override = os.environ.get("TETHYS_PYTHON", "").strip()
    if env_override and Path(env_override).is_file():
        return str(Path(env_override).resolve())

    curr_exe = Path(sys.executable)
    if _env_name_from_python(curr_exe).lower() == env_name.lower():
        return str(curr_exe)

    conda_prefix = os.environ.get("CONDA_PREFIX", "").strip()
    if conda_prefix:
        prefix_dir = Path(conda_prefix)
        if prefix_dir.name.lower() == env_name.lower():
            py = _python_from_env_dir(prefix_dir)
            if py is not None:
                return str(py)

    env_txt = Path.home() / ".conda" / "environments.txt"
    if env_txt.is_file():
        try:
            for line in env_txt.read_text(encoding="utf-8", errors="ignore").splitlines():
                env_dir = Path(line.strip())
                if env_dir.name.lower() == env_name.lower():
                    py = _python_from_env_dir(env_dir)
                    if py is not None:
                        return str(py)
        except OSError:
            pass

    return str(curr_exe)


DEFAULT_PREFERRED_PYTHON = _detect_default_preferred_python()


@dataclass
class CondaEnvInfo:
    """Metadata describing a discovered Conda Python environment."""
    env_name: str
    python_executable: str
    env_path: str
    is_tethys_ready: bool
    is_current_process: bool = False
    is_selected: bool = False
    python_version: str = ""
    missing_packages: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize environment info to a plain dictionary."""
        return asdict(self)


def _normalize_path(p: str) -> str:
    """Normalize a Windows/POSIX file path for case-insensitive comparison."""
    try:
        return os.path.normcase(os.path.abspath(str(p)))
    except Exception:
        return str(p).lower()


def _quick_check_env_packages(env_dir: Path, python_exe: Path) -> Tuple[bool, List[str]]:
    """
    Fast check of whether a Conda environment has required scientific packages
    (librosa, scipy, numpy, tethys_system) without cold-starting subprocesses
    unnecessarily.

    References:
        - Python Packaging Authority (PyPA): site-packages layout on Windows
          (<env_root>\\Lib\\site-packages).

    Equations (ASCII):
        is_ready = all(pkg in installed_packages for pkg in REQUIRED_CORE)

    Parameters:
        env_dir (Path): Root folder of the Conda environment.
        python_exe (Path): Path to python.exe inside the environment.
    """
    current_exe_norm = _normalize_path(sys.executable)
    target_exe_norm = _normalize_path(str(python_exe))

    required_pkgs = ["numpy", "scipy", "librosa"]
    missing: List[str] = []

    if current_exe_norm == target_exe_norm:
        for mod_name in ("tethys_system", "numpy", "scipy", "librosa"):
            try:
                __import__(mod_name)
            except ImportError:
                missing.append(mod_name)
        return (len(missing) == 0, missing)

    site_packages_candidates = [
        env_dir / "Lib" / "site-packages",
        env_dir / "lib" / "site-packages",
    ]
    site_pkg_dir: Optional[Path] = None
    for cand in site_packages_candidates:
        if cand.is_dir():
            site_pkg_dir = cand
            break

    if site_pkg_dir is None:
        return (False, required_pkgs + ["tethys_system"])

    for pkg in required_pkgs:
        if not ((site_pkg_dir / pkg).exists() or (site_pkg_dir / f"{pkg}.py").exists()):
            missing.append(pkg)

    # Check if tethys_system is either in site-packages, .egg-link, or repo root
    has_tethys = (
        (site_pkg_dir / "tethys_system").exists()
        or (site_pkg_dir / "tethys-system.egg-link").exists()
        or (site_pkg_dir / "tethys_system.egg-link").exists()
        or (REPO_ROOT / "tethys_system" / "__init__.py").exists()
    )
    if not has_tethys:
        missing.append("tethys_system")

    return (len(missing) == 0, missing)


def discover_conda_environments(
    extra_search_dirs: Optional[List[str]] = None,
    preferred_python: Optional[str] = DEFAULT_PREFERRED_PYTHON,
) -> List[Dict[str, Any]]:
    """
    Discover local Conda environments on the host machine.

    Scans standard Conda roots, active CONDA_PREFIX siblings, user
    .conda/environments.txt, and `conda info --envs --json`, prioritizing the
    designated tethys-env environment.

    References:
        - Conda Documentation: Managing environments and conda info --json output.

    Equations (ASCII):
        Priority(env) = (env == preferred_python, env.is_tethys_ready, env.name)

    Parameters:
        extra_search_dirs (Optional[List[str]]): Additional parent directories
            containing Conda environment folders.
        preferred_python (Optional[str]): Default target Python executable path.

    Returns:
        List[Dict[str, Any]]: Ordered list of discovered environment dictionaries.
    """
    candidate_env_dirs: List[Path] = []
    seen_norm_paths = set()

    def _add_env_dir(p: Path) -> None:
        try:
            resolved = p.resolve()
        except Exception:
            resolved = p
        norm = _normalize_path(str(resolved))
        if norm in seen_norm_paths:
            return
        if _python_from_env_dir(resolved) is not None:
            seen_norm_paths.add(norm)
            candidate_env_dirs.append(resolved)

    # 1. Always check preferred_python parent first
    if preferred_python:
        pref_path = Path(preferred_python)
        if pref_path.name.lower().startswith("python"):
            env_dir = pref_path.parent.parent if pref_path.parent.name.lower() in ("bin", "scripts") else pref_path.parent
            _add_env_dir(env_dir)
        else:
            _add_env_dir(pref_path)

    # 2. Check current running sys.executable environment
    curr_path = Path(sys.executable)
    curr_env_dir = curr_path.parent.parent if curr_path.parent.name.lower() in ("bin", "scripts") else curr_path.parent
    _add_env_dir(curr_env_dir)

    # 3. Scan standard cross-platform Conda roots and active prefix siblings
    search_roots = [
        Path.home() / ".conda" / "envs",
        Path.home() / "anaconda3" / "envs",
        Path.home() / "miniconda3" / "envs",
        Path.home() / "miniforge3" / "envs",
        Path.home() / "mambaforge" / "envs",
        Path(r"C:\ProgramData\Anaconda3\envs"),
        Path(r"C:\ProgramData\Miniconda3\envs"),
        Path("/opt/conda/envs"),
    ]
    conda_prefix = os.environ.get("CONDA_PREFIX", "").strip()
    if conda_prefix:
        prefix_p = Path(conda_prefix)
        _add_env_dir(prefix_p)
        if prefix_p.parent.is_dir():
            search_roots.append(prefix_p.parent)
    if extra_search_dirs:
        for d in extra_search_dirs:
            search_roots.append(Path(d))

    for root in search_roots:
        if root.is_dir():
            _add_env_dir(root)
            try:
                for child in sorted(root.iterdir()):
                    if child.is_dir():
                        _add_env_dir(child)
            except OSError:
                pass

    # 4. Read ~/.conda/environments.txt if present
    env_txt = Path.home() / ".conda" / "environments.txt"
    if env_txt.is_file():
        try:
            for line in env_txt.read_text(encoding="utf-8", errors="ignore").splitlines():
                line_s = line.strip()
                if line_s:
                    _add_env_dir(Path(line_s))
        except OSError:
            pass

    # 4b. Optionally query `conda info --envs --json` if conda CLI is on PATH and needed
    if not candidate_env_dirs:
        conda_bin = shutil.which("conda")
        if conda_bin:
            try:
                proc = subprocess.run(
                    [conda_bin, "info", "--envs", "--json"],
                    capture_output=True,
                    text=True,
                    timeout=8,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    data = json.loads(proc.stdout)
                    for env_p in data.get("envs", []):
                        _add_env_dir(Path(env_p))
            except Exception:
                pass

    # 5. Build structured CondaEnvInfo list
    current_exe_norm = _normalize_path(sys.executable)
    pref_exe_norm = _normalize_path(preferred_python) if preferred_python else current_exe_norm

    results: List[CondaEnvInfo] = []
    for env_dir in candidate_env_dirs:
        py_exe = env_dir / "python.exe"
        if not py_exe.is_file():
            py_exe = env_dir / "bin" / "python"
        is_ready, missing = _quick_check_env_packages(env_dir, py_exe)
        exe_norm = _normalize_path(str(py_exe))
        is_curr = (exe_norm == current_exe_norm)
        py_ver = sys.version.split()[0] if is_curr else ""

        info = CondaEnvInfo(
            env_name=env_dir.name,
            python_executable=str(py_exe),
            env_path=str(env_dir),
            is_tethys_ready=bool(is_ready),
            is_current_process=bool(is_curr),
            is_selected=(exe_norm == pref_exe_norm or is_curr),
            python_version=py_ver,
            missing_packages=missing,
        )
        results.append(info)

    # Sort so preferred / tethys-env comes first, then ready envs
    results.sort(
        key=lambda x: (
            0 if _normalize_path(x.python_executable) == pref_exe_norm else 1,
            0 if x.env_name.lower() == DEFAULT_PREFERRED_ENV_NAME else 1,
            0 if x.is_tethys_ready else 1,
            x.env_name.lower(),
        )
    )

    return [r.to_dict() for r in results]


class PersistentCondaWorker:
    """
    Warm long-lived subprocess worker communicating over newline-delimited
    JSON-RPC pipes with a target Conda environment's python.exe.
    """

    def __init__(self, python_executable: str) -> None:
        self.python_executable = str(python_executable)
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._req_counter = 0

    def is_running(self) -> bool:
        """Return True if the resident worker process is alive."""
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> None:
        """Start the persistent worker daemon process if not already running."""
        with self._lock:
            if self.is_running():
                return
            env = os.environ.copy()
            existing_pp = env.get("PYTHONPATH", "")
            repo_str = str(REPO_ROOT)
            env["PYTHONPATH"] = f"{repo_str}{os.pathsep}{existing_pp}" if existing_pp else repo_str
            self._proc = subprocess.Popen(
                [self.python_executable, "-m", "tethys_harmony_studio.engine.worker_daemon"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                env=env,
                cwd=str(REPO_ROOT),
            )

    def call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Send a single JSON-RPC call to the warm worker and return the decoded response."""
        self.start()
        with self._lock:
            if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
                raise RuntimeError("Persistent Conda worker pipe is unavailable.")
            self._req_counter += 1
            req = {"id": self._req_counter, "method": method, "params": params or {}}
            self._proc.stdin.write(json.dumps(req, ensure_ascii=True) + "\n")
            self._proc.stdin.flush()
            resp_line = self._proc.stdout.readline()
            if not resp_line:
                stderr_out = self._proc.stderr.read() if self._proc.stderr else ""
                raise RuntimeError(f"Persistent Conda worker exited unexpectedly: {stderr_out.strip()}")
            payload = json.loads(resp_line)
            if not payload.get("ok"):
                raise RuntimeError(str(payload.get("error", "Unknown worker error")))
            return payload.get("result", {})

    def close(self) -> None:
        """Gracefully shut down the persistent worker process."""
        with self._lock:
            if self._proc is None:
                return
            if self._proc.poll() is None:
                try:
                    if self._proc.stdin:
                        self._proc.stdin.write(json.dumps({"id": 0, "method": "shutdown", "params": {}}) + "\n")
                        self._proc.stdin.flush()
                    self._proc.wait(timeout=3.0)
                except Exception:
                    self._proc.kill()
            self._proc = None


def _detect_local_device_info() -> Dict[str, Any]:
    """Detect local CPU count and optional CUDA GPU availability."""
    cuda_available = False
    device_name = "CPU"
    try:
        import torch  # type: ignore
        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            device_name = str(torch.cuda.get_device_name(0))
    except Exception:
        cuda_available = False
    return {
        "cpu_count": int(os.cpu_count() or 1),
        "cuda_available": cuda_available,
        "device": "cuda" if cuda_available else "cpu",
        "device_name": device_name,
    }


class CondaBridge:
    """
    Runtime Conda environment manager and execution bridge.

    When the studio runs inside the selected Conda environment (default:
    tethys-env), calls execute directly in-process with zero IPC overhead.
    When switched to another local Conda environment, it validates and
    maintains a warm PersistentCondaWorker for fast dispatch.
    """

    def __init__(
        self,
        preferred_env_name: str = DEFAULT_PREFERRED_ENV_NAME,
        preferred_python_path: Optional[str] = DEFAULT_PREFERRED_PYTHON,
    ) -> None:
        self.preferred_env_name = preferred_env_name
        self.preferred_python_path = preferred_python_path or ""
        self.active_python_path = self._resolve_initial_python(
            preferred_env_name, self.preferred_python_path
        )
        self.active_env_name = _env_name_from_python(Path(self.active_python_path))
        self._worker: Optional[PersistentCondaWorker] = None

    def _resolve_initial_python(self, env_name: str, py_path: str) -> str:
        """Select the initial Python executable, preferring tethys-env."""
        if py_path and Path(py_path).is_file():
            return str(Path(py_path))
        envs = discover_conda_environments(preferred_python=py_path)
        for env in envs:
            if env["env_name"].lower() == env_name.lower() and env["is_tethys_ready"]:
                return env["python_executable"]
        return sys.executable

    @property
    def is_in_process(self) -> bool:
        """Return True if the selected environment matches the running interpreter."""
        return _normalize_path(self.active_python_path) == _normalize_path(sys.executable)

    def list_environments(self) -> List[Dict[str, Any]]:
        """List all discovered Conda environments with active selection state."""
        envs = discover_conda_environments(preferred_python=self.active_python_path)
        active_norm = _normalize_path(self.active_python_path)
        for env in envs:
            env["is_selected"] = (_normalize_path(env["python_executable"]) == active_norm)
        return envs

    def switch_environment(self, target_env_or_path: str) -> Dict[str, Any]:
        """
        Switch the active Conda environment by name or python.exe path.

        Parameters:
            target_env_or_path (str): Environment name (e.g., 'tethys-env')
                or absolute path to python.exe.

        Returns:
            Dict[str, Any]: Updated environment health dictionary.
        """
        target = str(target_env_or_path).strip()
        if not target:
            raise ValueError("Target environment name or path cannot be empty.")

        envs = discover_conda_environments(preferred_python=self.active_python_path)
        matched_exe: Optional[str] = None

        # Match by env_name or path
        target_norm = _normalize_path(target)
        for env in envs:
            if (
                env["env_name"].lower() == target.lower()
                or _normalize_path(env["python_executable"]) == target_norm
                or _normalize_path(env["env_path"]) == target_norm
            ):
                matched_exe = env["python_executable"]
                break

        if matched_exe is None:
            cand = Path(target)
            if cand.is_dir():
                py_in_dir = _python_from_env_dir(cand)
                if py_in_dir is not None:
                    matched_exe = str(py_in_dir)
            elif cand.is_file():
                matched_exe = str(cand)
            if matched_exe is None:
                raise ValueError(f"Conda environment not found: {target}")

        self.shutdown_worker()
        self.active_python_path = matched_exe
        self.active_env_name = _env_name_from_python(Path(matched_exe))
        return self.check_environment_health()

    def get_warm_worker(self) -> PersistentCondaWorker:
        """Return (or lazily launch) the warm persistent worker for the active environment."""
        if self._worker is None or _normalize_path(self._worker.python_executable) != _normalize_path(self.active_python_path):
            self.shutdown_worker()
            self._worker = PersistentCondaWorker(self.active_python_path)
            self._worker.start()
        return self._worker

    def shutdown_worker(self) -> None:
        """Shut down any active persistent cross-environment worker."""
        if self._worker is not None:
            self._worker.close()
            self._worker = None

    def check_environment_health(self, python_executable: Optional[str] = None) -> Dict[str, Any]:
        """
        Inspect health and package readiness of the active (or specified) Conda environment.

        Returns:
            Dict[str, Any]: Detailed diagnostic status for UI display and verification.
        """
        target_py = python_executable or self.active_python_path
        target_norm = _normalize_path(target_py)
        curr_norm = _normalize_path(sys.executable)

        modules_to_check = [
            "tethys_system",
            "numpy",
            "scipy",
            "librosa",
            "soundfile",
            "mido",
            "madmom",
            "maad",
            "fastapi",
            "openpyxl",
        ]

        if target_norm == curr_norm:
            mod_status: Dict[str, bool] = {}
            for m in modules_to_check:
                try:
                    __import__(m)
                    mod_status[m] = True
                except Exception:
                    mod_status[m] = False

            import tethys_system
            tethys_path = str(Path(tethys_system.__file__).resolve().parent)
            return {
                "status": "OK" if mod_status.get("tethys_system", False) else "DEGRADED",
                "env_name": _env_name_from_python(Path(target_py)),
                "python_executable": str(target_py),
                "python_version": sys.version.split()[0],
                "execution_mode": "in_process_direct",
                "is_tethys_ready": bool(
                    mod_status.get("tethys_system")
                    and mod_status.get("librosa")
                    and mod_status.get("numpy")
                    and mod_status.get("scipy")
                ),
                "tethys_system_path": tethys_path,
                "device_info": _detect_local_device_info(),
                "modules": mod_status,
            }

        # Subprocess probe for external environment
        probe_code = (
            "import json, sys; "
            f"sys.path.insert(0, {repr(str(REPO_ROOT))}); "
            f"mods = {repr(modules_to_check)}; "
            "st = {}; "
            "exec('for m in mods:\\n try:\\n  __import__(m); st[m]=True\\n except Exception:\\n  st[m]=False'); "
            "print(json.dumps({'version': sys.version.split()[0], 'modules': st}))"
        )
        try:
            proc = subprocess.run(
                [str(target_py), "-c", probe_code],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                lines = [ln.strip() for ln in proc.stdout.strip().splitlines() if ln.strip()]
                payload = json.loads(lines[-1])
                mod_status = payload.get("modules", {})
                is_ready = bool(
                    mod_status.get("tethys_system")
                    and mod_status.get("librosa")
                    and mod_status.get("numpy")
                    and mod_status.get("scipy")
                )
                return {
                    "status": "OK" if is_ready else "DEGRADED",
                    "env_name": _env_name_from_python(Path(target_py)),
                    "python_executable": str(target_py),
                    "python_version": payload.get("version", "unknown"),
                    "execution_mode": "cross_env_bridge",
                    "is_tethys_ready": is_ready,
                    "tethys_system_path": str(REPO_ROOT / "tethys_system"),
                    "modules": mod_status,
                }
        except Exception as exc:
            return {
                "status": "ERROR",
                "env_name": _env_name_from_python(Path(target_py)),
                "python_executable": str(target_py),
                "python_version": "unknown",
                "execution_mode": "cross_env_bridge",
                "is_tethys_ready": False,
                "error": str(exc),
                "modules": {},
            }

        return {
            "status": "ERROR",
            "env_name": Path(target_py).parent.name,
            "python_executable": str(target_py),
            "python_version": "unknown",
            "execution_mode": "cross_env_bridge",
            "is_tethys_ready": False,
            "modules": {},
        }


DEFAULT_TETHYS_ENV_PYTHON: str = DEFAULT_PREFERRED_PYTHON
_GLOBAL_BRIDGE = CondaBridge()


def get_active_environment_info() -> Dict[str, Any]:
    """Return health and executable info for the active Conda environment."""
    info = _GLOBAL_BRIDGE.check_environment_health()
    info["python_exe"] = info.get("python_executable", sys.executable)
    info["name"] = info.get("env_name", Path(sys.executable).parent.name)
    return info


def validate_conda_python(target_env_or_path: str) -> Dict[str, Any]:
    """Switch and validate a target Conda environment path or name."""
    info = _GLOBAL_BRIDGE.switch_environment(target_env_or_path)
    info["python_exe"] = info.get("python_executable", target_env_or_path)
    info["name"] = info.get("env_name", Path(str(info["python_exe"])).parent.name)
    info["exists"] = Path(str(info["python_exe"])).is_file()
    return info


def ensure_running_in_tethys_env(
    target_python_exe: Optional[str] = DEFAULT_PREFERRED_PYTHON,
    auto_reexec: bool = True,
) -> bool:
    """
    Ensure the current process is running in the target Conda environment;
    if not and `auto_reexec=True`, re-dispatch via subprocess and exit.
    """
    if not target_python_exe:
        return True
    if _normalize_path(sys.executable) == _normalize_path(target_python_exe):
        return True
    if not auto_reexec or not Path(target_python_exe).is_file():
        return False
    cmd = [str(target_python_exe)] + sys.argv + ["--skip-conda-reexec"]
    proc = subprocess.run(cmd, check=False)
    raise SystemExit(proc.returncode)

