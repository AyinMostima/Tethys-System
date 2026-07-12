"""
Analysis API Router

Handles analysis job execution, status tracking, and result retrieval.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Dict, List

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

router = APIRouter()

# In-memory job store (in production, use Redis or database)
_jobs: Dict[str, Dict[str, Any]] = {}

# Thread stop events for job cancellation
import threading
_stop_events: Dict[str, threading.Event] = {}


def _resolve_site_output_dir(site_id: str, project_id: Optional[str]) -> Optional[Path]:
    """
    Resolve the output directory for a site using proper project structure.
    
    Args:
        site_id: Site identifier
        project_id: Project identifier (required for correct path resolution)
        
    Returns:
        Path to site output directory, or None if cannot be resolved
    """
    import json
    from ..services.project_service import project_service
    
    if not project_id:
        return None
    
    project = project_service.get(project_id)
    if not project:
        return None
    
    # Get site info to find its output_dir (relative path)
    sites_file = Path(project.project_dir) / "sites.json"
    if sites_file.exists():
        try:
            sites_data = json.loads(sites_file.read_text(encoding='utf-8'))
            site_info = sites_data.get(site_id)
            if site_info:
                # output_dir is stored as relative path (e.g., 'sites/SDS1/outputs')
                relative_output = site_info.get('output_dir', f'sites/{site_id}/outputs')
                return Path(project.project_dir) / relative_output
        except Exception as e:
            print(f"Error reading sites.json: {e}")
    
    # Fallback: use standard structure
    return Path(project.project_dir) / "sites" / site_id / "outputs"


class AnalysisRequest(BaseModel):
    """Request body for starting an analysis job."""
    config: Dict[str, Any]
    input_dir: str
    output_dir: str
    project_id: Optional[str] = None  # For relative path resolution


class SensitivityRequest(AnalysisRequest):
    """Request body for starting a sensitivity analysis job."""
    method: str = "grid"  # grid, bayesian, sobol, morris
    site_id: Optional[str] = None  # Optional site context for logging/UI


class AnalysisJobResponse(BaseModel):
    """Response for analysis job creation."""
    job_id: str
    status: str
    created_at: str


class JobStatusResponse(BaseModel):
    """Response for job status query."""
    job_id: str
    status: str  # pending, running, completed, failed
    progress: float
    current_file: Optional[str] = None
    current_stage: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error: Optional[str] = None


def _resolve_path(path: str, project_dir: Optional[str]) -> str:
    """Resolve a potentially relative path to absolute using project_dir."""
    import os
    if not path or not project_dir:
        return path
    if os.path.isabs(path):
        return path
    return str(Path(project_dir) / path)


def _apply_sensitivity_guardrails(cfg: Dict[str, Any], method: str, output_dir: str) -> Dict[str, Any]:
    """
    Apply conservative defaults/caps for desktop interactive runs.

    Rationale:
    - Sensitivity runs can be extremely expensive (grid products, Sobol sample counts).
    - Desktop UI must remain responsive; use smaller budgets by default.
    - Users who need deep runs can execute via CLI with larger budgets.
    """
    # Ensure nested structure exists.
    cfg.setdefault("analysis", {})
    cfg["analysis"].setdefault("sensitivity", {})
    scfg = cfg["analysis"]["sensitivity"]
    if not isinstance(scfg, dict):
        # If config is not a dict (unexpected), do not mutate further.
        return {"warning": "analysis.sensitivity is not a dict; guardrails skipped"}

    scfg["enabled"] = True
    scfg["method"] = method
    scfg["output_dir"] = output_dir

    # Normalize global/global_ naming for downstream code that expects global_.
    if isinstance(cfg.get("global"), dict) and not isinstance(cfg.get("global_"), dict):
        cfg["global_"] = cfg["global"]
    if isinstance(cfg.get("global_"), dict) and not isinstance(cfg.get("global"), dict):
        cfg["global"] = cfg["global_"]

    # Desktop safety controls (default enabled).
    safe_cfg = scfg.get("desktop_safe_mode", {})
    if not isinstance(safe_cfg, dict):
        safe_cfg = {}
    safe_enabled = bool(safe_cfg.get("enabled", True))
    try:
        safe_max_tasks = int(safe_cfg.get("max_tasks", 30))
    except Exception:
        safe_max_tasks = 30

    # Hard upper bound for interactive desktop API.
    hard_cap = 300
    safe_max_tasks = max(1, min(safe_max_tasks, hard_cap))

    # Persist normalized safe settings back into config for transparency.
    scfg["desktop_safe_mode"] = {
        "enabled": safe_enabled,
        "max_tasks": safe_max_tasks,
    }

    # Effective cap: safe mode uses configured cap; otherwise only enforce hard cap.
    effective_cap = safe_max_tasks if safe_enabled else hard_cap

    applied: Dict[str, Any] = {
        "method": method,
        "safe_mode": safe_enabled,
        "safe_max_tasks": safe_max_tasks,
        "hard_cap": hard_cap,
        "effective_cap": effective_cap,
    }

    # Only apply conservative constraints when desktop_safe_mode.enabled is true.
    if safe_enabled:
        # Force sensitivity runner parallelism to 1 to avoid nested parallelism
        # (desktop multi-site + joblib + BLAS threads).
        cfg.setdefault("global_", {})
        cfg["global_"].setdefault("processing", {})
        cfg["global_"]["processing"]["num_workers"] = 1
        applied["num_workers"] = 1

        # Shared subset cap across methods.
        subset = scfg.setdefault("subset", {})
        try:
            n_files = int(subset.get("n_files", 10))
        except Exception:
            n_files = 10
        n_files_capped = max(1, min(n_files, 10))
        subset["n_files"] = n_files_capped
        applied["subset_n_files"] = n_files_capped

        # Avoid very heavy analyzers in interactive sensitivity by default.
        # Users can explicitly enable ML comparison if they need ML stability checks.
        analyzer_cfg = cfg.get("analyzer")
        ml_compare_enabled = False
        try:
            ml_compare_enabled = bool(scfg.get("ml_comparison", {}).get("enabled", False))
        except Exception:
            ml_compare_enabled = False
        if isinstance(analyzer_cfg, dict) and not ml_compare_enabled:
            for name in ("birdnet", "yamnet"):
                if isinstance(analyzer_cfg.get(name), dict):
                    analyzer_cfg[name]["enabled"] = False
            applied["ml_disabled"] = True

    # Method-specific caps.
    if method == "grid":
        try:
            mv = int(scfg.get("max_variants", effective_cap))
        except Exception:
            mv = effective_cap
        mv_capped = max(1, min(mv, effective_cap))
        scfg["max_variants"] = mv_capped
        applied["max_variants"] = mv_capped
    elif method == "bayesian":
        bay = scfg.setdefault("bayesian", {})
        try:
            n_calls = int(bay.get("n_calls", effective_cap))
        except Exception:
            n_calls = effective_cap
        try:
            n_init = int(bay.get("n_initial_points", 5))
        except Exception:
            n_init = 5
        n_calls_capped = max(1, min(n_calls, effective_cap))
        n_init_capped = max(1, min(n_init, n_calls_capped))
        bay["n_calls"] = n_calls_capped
        bay["n_initial_points"] = n_init_capped
        applied["n_calls"] = n_calls_capped
        applied["n_initial_points"] = n_init_capped
    elif method == "sobol":
        sob = scfg.setdefault("sobol", {})
        try:
            n_samples = int(sob.get("n_samples", effective_cap))
        except Exception:
            n_samples = effective_cap
        n_samples_capped = max(1, min(n_samples, effective_cap))
        sob["n_samples"] = n_samples_capped
        applied["n_samples"] = n_samples_capped
    elif method == "morris":
        mor = scfg.setdefault("morris", {})
        try:
            n_traj = int(mor.get("n_trajectories", effective_cap))
        except Exception:
            n_traj = effective_cap
        n_traj_capped = max(1, min(n_traj, effective_cap))
    return applied

# NOTE: Regular analysis endpoints (/run, /status, /results, /list, DELETE /{job_id})
# have been removed. The frontend exclusively uses the batch system (batch.py)
# for regular analysis via the unified /batch/start endpoint.
# Sensitivity analysis and run history endpoints below remain active.



@router.post("/sensitivity/run")
async def start_sensitivity_analysis(
    request: SensitivityRequest,
) -> AnalysisJobResponse:
    """
    Start a sensitivity analysis job.
    
    Paths can be relative if project_id is provided.
    
    NOTE: The job runs in a dedicated daemon thread (not BackgroundTasks)
    to avoid blocking the FastAPI event loop during heavy CPU computation.
    """
    from ..services.project_service import project_service
    
    job_id = str(uuid.uuid4())[:8]
    method = (request.method or "grid").strip().lower()
    if method not in ("grid", "bayesian", "sobol", "morris"):
        raise HTTPException(status_code=400, detail=f"Unsupported sensitivity method: {method}")
    
    # Get project_dir for path resolution
    project_dir = None
    if request.project_id:
        project = project_service.get(request.project_id)
        if project:
            project_dir = project.project_dir
    
    # Resolve paths (may be relative to project_dir)
    input_dir = _resolve_path(request.input_dir, project_dir)
    output_dir = _resolve_path(request.output_dir, project_dir)
    
    # Validate paths
    input_path = Path(input_dir)
    if not input_path.exists():
        raise HTTPException(status_code=400, detail=f"Input directory does not exist: {input_dir}")
    
    # Create output directory if needed
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Create job record
    _jobs[job_id] = {
        "type": "sensitivity",
        "method": method,
        "site_id": request.site_id,
        "project_id": request.project_id,
        "status": "pending",
        "progress": 0.0,
        "total_variants": 0,
        "current_variant": 0,
        "started_at": None,
        "completed_at": None,
        "error": None,
        "config": request.config,
        "input_dir": input_dir,
        "output_dir": output_dir,
        "created_at": datetime.now().isoformat()
    }
    
    # FIX: Use a dedicated daemon thread instead of BackgroundTasks.
    # BackgroundTasks runs sync functions via run_in_threadpool, which shares
    # the ASGI thread pool. Heavy CPU work (joblib.Parallel, numpy STFT) can
    # starve the pool under GIL pressure, making the progress polling API
    # unresponsive and the UI appear frozen.
    thread = threading.Thread(
        target=_run_sensitivity_job,
        args=(job_id,),
        daemon=True,
        name=f"sensitivity-{job_id}",
    )
    thread.start()
    
    return AnalysisJobResponse(
        job_id=job_id,
        status="pending",
        created_at=_jobs[job_id]["created_at"]
    )


@router.get("/sensitivity/results/{job_id}")
async def get_sensitivity_results(job_id: str, limit: int = 2000) -> Dict[str, Any]:
    """
    Get results for a sensitivity analysis job.
    Returns parsed summary data for visualization.
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    
    job = _jobs[job_id]
    
    if job["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Job is not completed. Current status: {job['status']}"
        )
    
    output_dir = Path(job["output_dir"])
    method = job.get("method") or "grid"

    # Method-specific output files
    if method == "bayesian":
        summary_path = output_dir / "bayesian_results.csv"
        category_path = None
    elif method == "sobol":
        summary_path = output_dir / "sobol_indices.csv"
        category_path = None
    elif method == "morris":
        summary_path = output_dir / "morris_screening.csv"
        category_path = None
    else:
        # grid (default)
        summary_path = output_dir / "sensitivity_summary.csv"
        category_path = output_dir / "sensitivity_summary_by_category.csv"
    
    results = {
        "job_id": job_id,
        "method": method,
        "summary": [],
        "categories": [],
        "completed_at": job["completed_at"]
    }
    
    # Limit is a safety valve for UI/API; sensitivity CSVs can grow large.
    if limit < 0:
        limit = 0
    if limit > 20000:
        limit = 20000

    try:
        import pandas as pd

        def _to_records(df: "pd.DataFrame") -> list[dict]:
            if df is None or df.empty:
                return []
            # Data is already scalar-like; keep conversion lightweight.
            return df.to_dict(orient="records")

        if limit > 0:
            if summary_path.exists():
                df = pd.read_csv(summary_path, nrows=limit)
                results["summary"] = _to_records(df)

            if category_path is not None and category_path.exists():
                df_cat = pd.read_csv(category_path, nrows=limit)
                results["categories"] = _to_records(df_cat)

        # Provide preview metadata for UI.
        total_variants = job.get("total_variants")
        if total_variants is not None:
            try:
                total_variants = int(total_variants)
            except Exception:
                total_variants = None
        results["total_variants"] = total_variants
        results["limit"] = limit
        results["truncated"] = (
            True
            if limit == 0
            else (total_variants is not None and len(results["summary"]) < total_variants)
        )
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading results: {str(e)}")


@router.post("/sensitivity/cancel/{job_id}")
async def cancel_sensitivity_analysis(job_id: str) -> Dict[str, str]:
    """
    Cancel a running sensitivity analysis job.
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    
    job = _jobs[job_id]
    
    if job.get("type") != "sensitivity":
        raise HTTPException(status_code=400, detail="Job is not a sensitivity analysis")
    
    if job["status"] not in ("pending", "running"):
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot cancel job with status: {job['status']}"
        )
    
    # Signal the stop event if job is running
    if job_id in _stop_events:
        _stop_events[job_id].set()
    
    job["status"] = "cancelled"
    job["completed_at"] = datetime.now().isoformat()
    
    return {"message": f"Sensitivity job '{job_id}' cancelled"}


@router.get("/sensitivity/progress/{job_id}")
async def get_sensitivity_progress(job_id: str) -> Dict[str, Any]:
    """
    Get progress of a running sensitivity analysis job.
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    
    job = _jobs[job_id]
    
    if job.get("type") != "sensitivity":
        raise HTTPException(status_code=400, detail="Job is not a sensitivity analysis")
    
    # Read progress from file if available
    output_dir = Path(job["output_dir"])
    progress_file = output_dir / ".sensitivity_progress.json"
    
    progress_data = {
        "progress": job.get("progress", 0.0),
        "current_variant": job.get("current_variant", 0),
        "total_variants": job.get("total_variants", 0),
        "elapsed_seconds": job.get("elapsed_seconds", 0),
        "estimated_remaining_seconds": job.get("estimated_remaining_seconds", 0),
        "status": job.get("status", "running"),
        "error": job.get("error", None),
        "method": job.get("method", None),
    }
    
    if progress_file.exists():
        try:
            import json
            with open(progress_file, 'r') as f:
                file_progress = json.load(f)
                progress_data.update(file_progress)
                # FIX-3: Sync total_variants from progress file into the
                # in-memory job dict. This ensures the API always reports
                # accurate totals even if the progress file is read first.
                if "total_variants" in file_progress:
                    job["total_variants"] = file_progress["total_variants"]
                if "current_variant" in file_progress:
                    job["current_variant"] = file_progress["current_variant"]
        except Exception:
            pass

    # Ensure status/error always reflect the in-memory job state.
    progress_data["status"] = job.get("status", progress_data.get("status"))
    progress_data["error"] = job.get("error", progress_data.get("error"))
    progress_data["method"] = job.get("method", progress_data.get("method"))
    if progress_data.get("status") == "completed":
        progress_data["progress"] = 1.0
    
    return progress_data


# =============================================================================
# Sensitivity Checkpoint Endpoints
# =============================================================================

@router.get("/sensitivity/checkpoint/{site_id}")
async def get_sensitivity_checkpoint(
    site_id: str,
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Get sensitivity analysis checkpoint status for a site.
    
    Returns checkpoint resume information if exists.
    """
    from ..services.project_service import project_service
    from tethys_system.utils.checkpoint import SensitivityCheckpointManager
    
    # Get output dir for site
    output_dir = _resolve_site_output_dir(site_id, project_id)
    if not output_dir:
        return {"exists": False, "error": "Site or project not found"}
    
    checkpoint_path = output_dir / "sensitivity" / "sensitivity_checkpoint.json"
    
    if not checkpoint_path.exists():
        return {
            "exists": False,
            "site_id": site_id,
            "output_dir": str(output_dir / "sensitivity"),
            "checkpoint_file": str(checkpoint_path)
        }
    
    try:
        ckpt = SensitivityCheckpointManager(checkpoint_path)
        resume_info = ckpt.get_resume_info()
        
        return {
            "exists": True,
            "site_id": site_id,
            "output_dir": str(output_dir / "sensitivity"),
            "checkpoint_file": str(checkpoint_path),
            **resume_info
        }
    except Exception as e:
        return {
            "exists": False,
            "error": str(e),
            "site_id": site_id
        }


@router.post("/sensitivity/checkpoint/{site_id}/reset")
async def reset_sensitivity_checkpoint(
    site_id: str,
    project_id: Optional[str] = None
) -> Dict[str, str]:
    """
    Reset sensitivity analysis checkpoint for a site.
    
    Deletes all checkpoint state and results, allowing a fresh start.
    """
    from tethys_system.utils.checkpoint import SensitivityCheckpointManager
    
    output_dir = _resolve_site_output_dir(site_id, project_id)
    if not output_dir:
        raise HTTPException(status_code=404, detail="Site or project not found")
    
    sensitivity_dir = output_dir / "sensitivity"
    checkpoint_path = sensitivity_dir / "sensitivity_checkpoint.json"
    
    try:
        # Reset checkpoint state if exists
        files_removed = 0
        if checkpoint_path.exists():
            ckpt = SensitivityCheckpointManager(checkpoint_path)
            ckpt.reset()
            files_removed += 1

        # Also delete all sensitivity output files (CSVs, XLSX, parquet, progress)
        # so the next run starts completely fresh.
        sensitivity_output_patterns = [
            "sensitivity_summary.csv",
            "sensitivity_summary_by_category.csv",
            "sensitivity_results.csv",
            "sensitivity_results.parquet",
            "sensitivity_consolidated.xlsx",
            ".sensitivity_progress.json",
            "sensitivity_checkpoint.jsonl",
            # Global sensitivity outputs
            "sobol_indices.csv",
            "morris_screening.csv",
            "bayesian_results.csv",
            "global_sensitivity_indices.csv",
        ]
        for pattern in sensitivity_output_patterns:
            target = sensitivity_dir / pattern
            if target.exists():
                try:
                    target.unlink()
                    files_removed += 1
                except Exception:
                    pass

        if files_removed == 0:
            return {
                "message": "No checkpoint or output files found to reset",
                "site_id": site_id
            }

        return {
            "message": f"Sensitivity reset: cleared checkpoint and {files_removed} files",
            "site_id": site_id,
            "checkpoint_file": str(checkpoint_path),
            "files_removed": files_removed,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to reset checkpoint: {str(e)}")


@router.get("/sensitivity/checkpoint/{site_id}/validate")
async def validate_sensitivity_checkpoint(
    site_id: str,
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Validate sensitivity analysis checkpoint integrity.
    
    Checks if checkpoint state is consistent with results file.
    """
    from tethys_system.utils.checkpoint import SensitivityCheckpointManager
    
    output_dir = _resolve_site_output_dir(site_id, project_id)
    if not output_dir:
        return {"valid": False, "exists": False, "error": "Site or project not found"}
    
    sensitivity_dir = output_dir / "sensitivity"
    checkpoint_path = sensitivity_dir / "sensitivity_checkpoint.json"
    
    if not checkpoint_path.exists():
        return {
            "valid": True,
            "exists": False,
            "site_id": site_id
        }
    
    try:
        ckpt = SensitivityCheckpointManager(checkpoint_path)
        
        # Check if results file exists and matches checkpoint count
        results_count = 0
        if ckpt.results_file.exists():
            with open(ckpt.results_file, 'r', encoding='utf-8') as f:
                results_count = sum(1 for line in f if line.strip())
        
        checkpoint_count = ckpt.completed_count
        consistent = (results_count == checkpoint_count)
        
        return {
            "valid": True,
            "exists": True,
            "consistent": consistent,
            "checkpoint_count": checkpoint_count,
            "results_count": results_count,
            "site_id": site_id,
            "results_file": str(ckpt.results_file) if ckpt.results_file.exists() else None
        }
    except Exception as e:
        return {
            "valid": False,
            "exists": True,
            "error": str(e),
            "site_id": site_id
        }

@router.get("/sensitivity/dashboard/{job_id}")
async def get_sensitivity_dashboard(job_id: str) -> Dict[str, Any]:
    """
    Get dashboard summary for sensitivity analysis results.
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    
    job = _jobs[job_id]
    
    if job["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Job is not completed. Current status: {job['status']}"
        )
    
    output_dir = Path(job["output_dir"])
    summary_path = output_dir / "sensitivity_summary.csv"
    
    dashboard = {
        "summary_stats": {},
        "stability_rating": "unknown",
        "top_sensitive_params": [],
        "recommendations": []
    }
    
    try:
        import pandas as pd
        import numpy as np

        if summary_path.exists():
            # Safety valve: dashboard is for visualization only. Avoid loading huge CSVs.
            total_variants = job.get("total_variants")
            try:
                total_variants = int(total_variants) if total_variants is not None else None
            except Exception:
                total_variants = None

            max_rows = 5000
            if total_variants is not None:
                max_rows = min(max_rows, max(1, total_variants))

            df = pd.read_csv(summary_path, nrows=max_rows)

            if "score" in df.columns:
                score = pd.to_numeric(df["score"], errors="coerce")
                score_mean = float(score.mean()) if score.notna().any() else 0.0
                score_std = float(score.std()) if score.notna().any() else 0.0
                score_min = float(score.min()) if score.notna().any() else 0.0
                score_max = float(score.max()) if score.notna().any() else 0.0

                dashboard["summary_stats"] = {
                    "mean_score": score_mean,
                    "std_score": score_std,
                    "min_score": score_min,
                    "max_score": score_max,
                    "preview_rows": int(len(df)),
                    "total_variants": total_variants,
                    "truncated": (total_variants is not None and len(df) < total_variants),
                }

                # Stability rating based on coefficient of variation (preview-based).
                cv = (score_std / score_mean) if score_mean not in (0.0, -0.0) else 0.0
                if cv < 0.1:
                    dashboard["stability_rating"] = "high"
                elif cv < 0.3:
                    dashboard["stability_rating"] = "moderate"
                else:
                    dashboard["stability_rating"] = "low"

                # Identify top sensitive parameters (preview-based).
                ignore_cols = {"score", "trial", "job_id"}
                for col in df.columns:
                    if col in ignore_cols:
                        continue
                    x = pd.to_numeric(df[col], errors="coerce")
                    if x.notna().sum() < 2 or score.notna().sum() < 2:
                        continue
                    corr = score.corr(x)
                    if corr is None or (isinstance(corr, float) and np.isnan(corr)):
                        continue
                    dashboard["top_sensitive_params"].append({
                        "param": col,
                        "sensitivity": float(corr),
                    })
            
            # Sort by absolute sensitivity
            dashboard["top_sensitive_params"].sort(
                key=lambda x: abs(x["sensitivity"]), 
                reverse=True
            )
            dashboard["top_sensitive_params"] = dashboard["top_sensitive_params"][:5]
            
            # Generate recommendations
            if dashboard["stability_rating"] == "low":
                dashboard["recommendations"].append(
                    "Consider using finer parameter resolution for high-sensitivity parameters"
                )
            if len(dashboard["top_sensitive_params"]) > 0:
                top_param = dashboard["top_sensitive_params"][0]["param"]
                dashboard["recommendations"].append(
                    f"Focus optimization on '{top_param}' as it shows highest sensitivity"
                )
    except Exception as e:
        dashboard["recommendations"].append(f"Error computing dashboard: {str(e)}")
    
    return dashboard


class ReportRequest(BaseModel):
    """Request body for report generation."""
    format: str = "markdown"


@router.post("/sensitivity/report/{job_id}")
async def export_sensitivity_report(job_id: str, request: ReportRequest) -> Dict[str, str]:
    """
    Generate and export sensitivity analysis report.
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    
    job = _jobs[job_id]
    
    if job["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Job is not completed. Current status: {job['status']}"
        )
    
    output_dir = Path(job["output_dir"])
    
    # Determine output format
    fmt = request.format.lower()
    if fmt not in ("markdown", "html", "latex"):
        fmt = "markdown"
    
    ext_map = {"markdown": ".md", "html": ".html", "latex": ".tex"}
    report_filename = f"sensitivity_report_{job_id}{ext_map[fmt]}"
    report_path = output_dir / report_filename
    
    try:
        # Try to use the sensitivity_report module
        from tethys_system.analysis.sensitivity_report import generate_report
        
        results_path = output_dir / "sensitivity_summary.csv"
        if results_path.exists():
            generate_report(str(results_path), str(output_dir))
            
            # Check if report was generated
            default_report = output_dir / "sensitivity_report.md"
            if default_report.exists() and fmt == "markdown":
                report_path = default_report
        
        return {
            "download_url": f"/api/files/{report_path.name}",
            "filename": report_path.name
        }
    except ImportError:
        # Fallback: Generate simple markdown report
        summary_path = output_dir / "sensitivity_summary.csv"
        if summary_path.exists():
            import pandas as pd
            df = pd.read_csv(summary_path)
            
            report_content = f"# Sensitivity Analysis Report\n\n"
            report_content += f"**Job ID:** {job_id}\n\n"
            report_content += f"**Completed:** {job.get('completed_at', 'N/A')}\n\n"
            report_content += "## Summary Statistics\n\n"
            report_content += df.describe().to_markdown() + "\n\n"
            report_content += "## Full Results\n\n"
            report_content += df.head(20).to_markdown() + "\n"
            
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write(report_content)
        
        return {
            "download_url": f"/api/files/{report_path.name}",
            "filename": report_path.name
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating report: {str(e)}")


def _run_analysis_job(job_id: str):
    """
    Background task to run an analysis job with cancellation support.
    
    This wraps the existing tethys_system.pipeline.orchestrator.Orchestrator
    and passes a stop_event for graceful cancellation.
    """
    job = _jobs[job_id]
    job["status"] = "running"
    job["started_at"] = datetime.now().isoformat()
    
    # Create stop event for this job
    stop_event = threading.Event()
    _stop_events[job_id] = stop_event
    
    try:
        # Import tethys_system components
        from tethys_system.utils.config import set_config_path, ConfigManager
        from tethys_system.pipeline.orchestrator import Orchestrator
        
        # Create a temporary config file from the job config
        import tempfile
        import json
        
        with tempfile.NamedTemporaryFile(
            mode='w', 
            suffix='.json', 
            delete=False,
            encoding='utf-8'
        ) as f:
            json.dump(job["config"], f)
            config_path = f.name
        
        # Set config and run
        set_config_path(config_path)
        
        # Create output directory
        output_path = Path(job["output_dir"])
        output_path.mkdir(parents=True, exist_ok=True)
        
        # CRITICAL: Force checkpoint paths to be inside output_dir
        # This prevents checkpoints from being created in wrong locations
        # (e.g., project root or current working directory)
        if "global" not in job["config"]:
            job["config"]["global"] = {}
        job["config"]["global"]["checkpoint_path"] = str(output_path / "tethys_checkpoint.json")
        job["config"]["global"]["failed_files_checkpoint"] = str(output_path / "tethys_failed_files.json")
        
        # Extract site and project names from config or paths
        site_name = job["config"].get("site_name", None)
        project_name = job["config"].get("project_name", None)
        
        # Run orchestrator with stop_event support
        orchestrator = Orchestrator(
            job["input_dir"], 
            job["output_dir"],
            site_name=site_name,
            project_name=project_name
        )
        
        job["current_stage"] = "initializing"
        job["progress"] = 0.1
        
        # Run the analysis with stop_event for cancellation
        result = orchestrator.run(stop_event=stop_event)
        
        # Check result status
        if result and result.get("status") == "cancelled":
            job["status"] = "cancelled"
            job["progress"] = result.get("processed", 0) / max(result.get("total", 1), 1)
            job["current_stage"] = "cancelled"
        else:
            # Mark as completed
            job["status"] = "completed"
            job["progress"] = 1.0
            job["current_stage"] = "completed"
            
            # Store run info if available
            if result and "run_info" in result:
                job["run_info"] = result["run_info"]
        
        job["completed_at"] = datetime.now().isoformat()
        
        # Cleanup temp config
        Path(config_path).unlink(missing_ok=True)
        
    except Exception as e:
        job["status"] = "failed"
        job["error"] = str(e)
        job["completed_at"] = datetime.now().isoformat()
    finally:
        # Cleanup stop event
        if job_id in _stop_events:
            del _stop_events[job_id]


def _run_sensitivity_job(job_id: str):
    """
    Background task to run sensitivity analysis.
    """
    job = _jobs[job_id]
    job["status"] = "running"
    job["started_at"] = datetime.now().isoformat()

    # Create stop event for cancellation
    stop_event = threading.Event()
    _stop_events[job_id] = stop_event

    try:
        import os

        from tethys_system.analysis.sensitivity_runner import run_sensitivity
        from tethys_system.analysis.global_sensitivity import run_global_sensitivity

        cfg = job["config"]
        output_dir = job["output_dir"]
        input_dir = job["input_dir"]
        method = job.get("method", "grid")

        # Apply conservative guardrails for desktop responsiveness.
        job["guardrails"] = _apply_sensitivity_guardrails(cfg, method, output_dir)

        # Ensure output directory exists.
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        # FIX: Inject the API-resolved output_dir into the config so that
        # run_sensitivity() writes .sensitivity_progress.json to the SAME
        # directory that the progress-polling endpoint reads from.
        # Without this, the runner uses scfg.output_dir (from config defaults)
        # which may differ from the frontend-specified path.
        if isinstance(cfg, dict):
            cfg.setdefault("analysis", {})
            if isinstance(cfg["analysis"], dict):
                cfg["analysis"].setdefault("sensitivity", {})
                if isinstance(cfg["analysis"]["sensitivity"], dict):
                    cfg["analysis"]["sensitivity"]["output_dir"] = output_dir
            else:
                # Object-style config: set attribute directly
                scfg_obj = getattr(cfg.get("analysis", None), "sensitivity", None)
                if scfg_obj is not None and hasattr(scfg_obj, "output_dir"):
                    scfg_obj.output_dir = output_dir

        # FIX: Clear any stale progress file from a previous run so the
        # polling endpoint does not read old data (e.g., progress=1.0 from
        # a completed previous run) before the new runner writes fresh data.
        stale_progress = out_path / ".sensitivity_progress.json"
        if stale_progress.exists():
            try:
                stale_progress.unlink()
            except Exception:
                pass

        # Reduce CPU oversubscription risk on Windows (BLAS/OpenMP thread pools).
        os.environ.setdefault("OMP_NUM_THREADS", "1")
        os.environ.setdefault("MKL_NUM_THREADS", "1")
        os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

        if method in ("sobol", "morris"):
            scfg = cfg.get("analysis", {}).get("sensitivity", {}) if isinstance(cfg, dict) else {}
            subset_cfg = scfg.get("subset", {}) if isinstance(scfg, dict) else {}
            n_files = int(subset_cfg.get("n_files", 10)) if isinstance(subset_cfg, dict) else 10

            method_cfg = scfg.get(method, {}) if isinstance(scfg, dict) else {}
            target_metric = str(method_cfg.get("target_metric", "T_event_density")) if isinstance(method_cfg, dict) else "T_event_density"
            seed = int(method_cfg.get("seed", 42)) if isinstance(method_cfg, dict) else 42

            # NOTE: run_global_sensitivity writes method-specific CSV outputs.
            n_samples = int(method_cfg.get("n_samples", 8)) if (method == "sobol" and isinstance(method_cfg, dict)) else 8
            if method == "morris" and isinstance(method_cfg, dict):
                n_samples = int(method_cfg.get("n_trajectories", 15))

            # Early-exit if cancelled before start.
            if stop_event.is_set():
                job["status"] = "cancelled"
                job["completed_at"] = datetime.now().isoformat()
                return

            run_global_sensitivity(
                cfg=cfg,
                input_dir=input_dir,
                method=method,
                target_metric=target_metric,
                n_samples=n_samples,
                n_files=n_files,
                seed=seed,
                output_dir=str(out_path),
                verbose=True,
            )
        else:
            # grid/bayesian are handled by sensitivity_runner (writes .sensitivity_progress.json).
            run_sensitivity(cfg, input_dir, stop_event=stop_event)

        if stop_event.is_set():
            job["status"] = "cancelled"
            job["progress"] = job.get("progress", 0.0)
        else:
            job["status"] = "completed"
            job["progress"] = 1.0
        job["completed_at"] = datetime.now().isoformat()

    except KeyboardInterrupt:
        job["status"] = "cancelled"
        job["completed_at"] = datetime.now().isoformat()
    except Exception as e:
        job["status"] = "failed"
        job["error"] = str(e)
        job["completed_at"] = datetime.now().isoformat()
    finally:
        # Cleanup stop event
        if job_id in _stop_events:
            del _stop_events[job_id]


# ============================================================================
# Run History Endpoints for Site-Granular Output Structure
# ============================================================================

@router.get("/sites/{site_id}/runs")
async def get_site_run_history(
    site_id: str,
    project_id: Optional[str] = None,
    limit: int = 10
) -> Dict[str, Any]:
    """
    Get run history for a specific site.
    
    Args:
        site_id: Site identifier
        project_id: Project identifier (required for correct path resolution)
        limit: Maximum number of historical runs to return
        
    Returns:
        List of historical runs with configuration info
    """
    import json
    
    site_output_dir = _resolve_site_output_dir(site_id, project_id)
    
    if site_output_dir is None:
        # No project context - cannot determine output path
        return {
            "site_id": site_id,
            "project_id": project_id,
            "total_runs": 0,
            "runs": [],
            "error": "Project ID required to locate site outputs"
        }
    
    config_archive = site_output_dir / "config_history"
    
    run_history = []
    if config_archive.exists():
        for config_file in sorted(config_archive.glob("config_*.json"), reverse=True)[:limit]:
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    run_history.append({
                        "timestamp": data.get("timestamp"),
                        "run_id": data.get("run_id"),
                        "config_hash": data.get("config_hash"),
                        "code_version": data.get("code_version"),
                        "config_file": str(config_file)
                    })
            except Exception as e:
                print(f"Error reading config archive {config_file}: {e}")
    
    return {
        "site_id": site_id,
        "project_id": project_id,
        "output_dir": str(site_output_dir),
        "total_runs": len(run_history),
        "runs": run_history
    }


@router.get("/sites/{site_id}/runs/{run_id}/results")
async def get_run_results(
    site_id: str,
    run_id: str,
    project_id: Optional[str] = None,
    limit: int = 200,
) -> Dict[str, Any]:
    """
    Get results from a specific historical run.
    
    Args:
        site_id: Site identifier
        run_id: Run identifier (timestamp format: YYYYMMDD_HHMMSS)
        project_id: Project identifier (required for correct path resolution)
        
    Returns:
        Run results data
    """
    import json
    import math
    import pandas as pd
    import numpy as np

    # Safety: avoid sending huge payloads to the desktop UI.
    if limit < 0:
        limit = 0
    if limit > 2000:
        limit = 2000

    from tethys_api.utils.json_helpers import json_safe_value as _json_safe_value

    
    site_output_dir = _resolve_site_output_dir(site_id, project_id)
    
    if site_output_dir is None:
        raise HTTPException(
            status_code=400,
            detail="Project ID required to locate site outputs"
        )
    
    # Check for run outputs in runs subdirectory
    run_dir = site_output_dir / "runs" / run_id
    
    # Prefer pickle for full-fidelity results; xlsx may be a preview or too large.
    master_pkl = run_dir / "master_analysis_results.pkl"
    master_xlsx = run_dir / "master_analysis_results.xlsx"

    results_path: Optional[Path] = None
    fmt: Optional[str] = None
    if master_pkl.exists():
        results_path = master_pkl
        fmt = "pkl"
    elif master_xlsx.exists():
        results_path = master_xlsx
        fmt = "xlsx"

    if results_path is None or fmt is None:
        raise HTTPException(
            status_code=404,
            detail=f"Run {run_id} not found for site {site_id}"
        )

    # Try to obtain total row count cheaply from checkpoint metadata.
    row_count = None
    ckpt_path = run_dir / "tethys_checkpoint.json"
    if ckpt_path.exists():
        try:
            ckpt = json.loads(ckpt_path.read_text(encoding="utf-8"))
            processed = ckpt.get("processed_files", [])
            if isinstance(processed, list):
                row_count = len(processed)
        except Exception:
            row_count = None

    preview_df = None
    warning = None
    if limit == 0:
        preview_df = pd.DataFrame()
    elif fmt == "xlsx":
        preview_df = pd.read_excel(results_path, nrows=limit)
    else:
        # Prefer reading from intermediate batches to avoid loading a huge master pickle.
        intermediate_dir = run_dir / "intermediate"
        batch_files = sorted(intermediate_dir.glob("batch_*_results.pkl")) if intermediate_dir.exists() else []
        chunks = []
        remaining = limit
        for bf in batch_files:
            try:
                df_chunk = pd.read_pickle(bf)
            except Exception:
                continue
            if df_chunk is None or df_chunk.empty:
                continue
            if remaining <= 0:
                break
            chunks.append(df_chunk.head(remaining))
            remaining -= len(chunks[-1])
        if chunks:
            preview_df = pd.concat(chunks, ignore_index=True)
        else:
            # Prefer Excel for preview when intermediate pickles are unavailable.
            if master_xlsx.exists():
                preview_df = pd.read_excel(master_xlsx, nrows=limit)
            else:
                # Last resort: avoid loading very large pickles for UI preview.
                try:
                    max_preview_bytes = 256 * 1024 * 1024
                    if results_path.stat().st_size > max_preview_bytes:
                        warning = (
                            "Preview disabled for large pickle; use Excel export "
                            "or enable batch_output_format='pkl' to preview per-batch files."
                        )
                        preview_df = pd.DataFrame()
                    else:
                        df_all = pd.read_pickle(results_path)
                        preview_df = df_all.head(limit) if df_all is not None else pd.DataFrame()
                except Exception:
                    df_all = pd.read_pickle(results_path)
                    preview_df = df_all.head(limit) if df_all is not None else pd.DataFrame()

    data: list[dict] = []
    if preview_df is not None and not preview_df.empty:
        for row in preview_df.to_dict(orient="records"):
            data.append({k: _json_safe_value(v) for k, v in row.items()})

    if row_count is None:
        row_count = len(data)

    return {
        "run_id": run_id,
        "site_id": site_id,
        "data": data,
        "format": fmt,
        "row_count": row_count,
        "preview_row_count": len(data),
        "truncated": (True if limit == 0 else (row_count > 0 and len(data) < row_count)),
        "limit": limit,
        "warning": warning,
    }


@router.get("/sites/{site_id}/runs/{run_id}/config")
async def get_run_config(
    site_id: str,
    run_id: str,
    project_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Get the configuration used for a specific run.
    
    Args:
        site_id: Site identifier
        run_id: Run identifier (timestamp format: YYYYMMDD_HHMMSS)
        project_id: Project identifier (required for correct path resolution)
        
    Returns:
        Configuration data for the run
    """
    import json
    
    site_output_dir = _resolve_site_output_dir(site_id, project_id)
    
    if site_output_dir is None:
        raise HTTPException(
            status_code=400,
            detail="Project ID required to locate site outputs"
        )
    
    config_archive = site_output_dir / "config_history"
    config_file = config_archive / f"config_{run_id}.json"
    
    if config_file.exists():
        with open(config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return {
                "run_id": run_id,
                "site_id": site_id,
                "timestamp": data.get("timestamp"),
                "config_hash": data.get("config_hash"),
                "code_version": data.get("code_version"),
                "config": data.get("config", {})
            }
    else:
        raise HTTPException(
            status_code=404,
            detail=f"Configuration for run {run_id} not found"
        )
