"""
Warm Persistent JSON-RPC Worker Daemon for Cross-Environment Conda Execution.

Launched via:
    <target_conda_python> -m tethys_harmony_studio.engine.worker_daemon

Keeps heavy scientific imports (numpy, scipy, librosa, tethys_system) resident
in memory so cross-environment analysis requests execute in milliseconds over
newline-delimited JSON stdin/stdout pipes without cold-start overhead.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import traceback
from typing import Any, Dict


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _handle_request(req: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch a single JSON-RPC worker request."""
    req_id = req.get("id")
    method = str(req.get("method", "")).strip()
    params = req.get("params") or {}

    if method == "ping":
        return {
            "id": req_id,
            "ok": True,
            "result": {
                "pong": True,
                "pid": os.getpid(),
                "python_executable": sys.executable,
                "python_version": sys.version.split()[0],
            },
        }

    if method == "health":
        from tethys_harmony_studio.engine.conda_bridge import CondaBridge
        bridge = CondaBridge(preferred_python_path=sys.executable)
        return {
            "id": req_id,
            "ok": True,
            "result": bridge.check_environment_health(sys.executable),
        }

    if method == "shutdown":
        return {"id": req_id, "ok": True, "result": {"stopping": True}}

    return {
        "id": req_id,
        "ok": False,
        "error": f"Unknown worker method: {method}",
    }


def main() -> int:
    """Run the newline-delimited JSON-RPC worker loop until EOF or shutdown."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = _handle_request(req)
        except Exception as exc:
            resp = {
                "id": None,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            }
        sys.stdout.write(json.dumps(resp, ensure_ascii=True) + "\n")
        sys.stdout.flush()
        if resp.get("ok") and isinstance(resp.get("result"), dict) and resp["result"].get("stopping"):
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
