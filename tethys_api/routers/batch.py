"""
Batch processing router for managing batch analysis jobs.
"""
from typing import Dict, Any, Optional, List
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

from ..models.job import Job, JobStatus, JobStatusResponse
from ..services.orchestrator_service import orchestrator_service
from ..utils.config_merge import deep_merge_config

router = APIRouter(tags=["batch"])


class BatchStartRequest(BaseModel):
    """Request to start a batch analysis job."""
    config: Dict[str, Any] = Field(..., description="Analysis configuration")
    input_dir: str = Field(..., description="Directory containing audio files")
    output_dir: str = Field(..., description="Output directory for results")
    site_id: Optional[str] = Field(None, description="Associated site ID")
    project_id: Optional[str] = Field(None, description="Project ID for relative path resolution")


class BatchStatusResponse(BaseModel):
    """Response for batch status."""
    job_id: str
    status: str
    progress: Dict[str, Any]
    error_message: Optional[str] = None


class BatchListResponse(BaseModel):
    """Response for listing batch jobs."""
    jobs: List[JobStatusResponse]
    total: int


class MultiSiteBatchRequest(BaseModel):
    """Request to start batch analysis for multiple sites."""
    site_ids: List[str] = Field(..., min_length=1, description="List of site IDs to process")
    base_config: Dict[str, Any] = Field(..., description="Base analysis configuration")
    output_dir: str = Field(..., description="Root output directory for results")
    project_id: Optional[str] = Field(None, description="Project ID for resolving relative paths")


@router.post("/start", response_model=BatchStatusResponse, status_code=201)
async def start_batch(
    request: BatchStartRequest,
    background_tasks: BackgroundTasks
) -> BatchStatusResponse:
    """
    Start a new batch analysis job.
    
    The job runs in the background. Use `/batch/status/{job_id}` to track progress.
    
    - **config**: Full Tethys configuration
    - **input_dir**: Path to directory containing audio files (can be relative to project_dir)
    - **output_dir**: Path for output results (can be relative to project_dir)
    - **site_id**: Optional site ID to associate with this job
    - **project_id**: Optional project ID for resolving relative paths
    """
    from pathlib import Path
    from ..routers.sites import _get_project_dir
    
    # Get project_dir for path resolution if project_id provided
    project_dir = None
    if request.project_id:
        project_dir = _get_project_dir(request.project_id)
    
    # Resolve paths (may be relative to project_dir)
    input_dir = _resolve_path(request.input_dir, project_dir) if project_dir else request.input_dir
    output_dir = _resolve_path(request.output_dir, project_dir) if project_dir else request.output_dir
    
    # Validate input directory
    input_path = Path(input_dir)
    if not input_path.exists():
        raise HTTPException(
            status_code=400,
            detail=f"Input directory does not exist: {input_dir}"
        )
    
    # Create output directory if needed
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Build final config: inject site coordinates and site_config when site_id is provided
    final_config = request.config
    if request.site_id:
        from ..routers.sites import _sites, _load_project_sites
        # Ensure sites are loaded for this project
        if request.project_id:
            from ..services.project_service import project_service
            project = project_service.get(request.project_id)
            if project:
                _load_project_sites(request.project_id, project.project_dir)
        site = _sites.get(request.site_id)
        if site:
            final_config = deep_merge_config(final_config, {})
            if "global" not in final_config:
                final_config["global"] = {}
            # Inject site coordinates for BirdNET geographic filtering
            final_config["global"]["lat"] = site.latitude
            final_config["global"]["lon"] = site.longitude
            # Deep merge site-specific config overrides
            if site.site_config:
                final_config = deep_merge_config(final_config, site.site_config)
    
    # Create job
    job = await orchestrator_service.create_job(
        config=final_config,
        input_dir=input_dir,
        output_dir=output_dir
    )
    
    # Start job in background
    background_tasks.add_task(orchestrator_service.start_job, job.id)
    
    return BatchStatusResponse(
        job_id=job.id,
        status=job.status.value,
        progress=job.progress.model_dump()
    )


@router.get("/status/{job_id}", response_model=BatchStatusResponse)
async def get_batch_status(job_id: str) -> BatchStatusResponse:
    """
    Get the status of a batch job.
    
    - **job_id**: The job ID returned from `/batch/start`
    """
    job = await orchestrator_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    return BatchStatusResponse(
        job_id=job.id,
        status=job.status.value,
        progress=job.progress.model_dump(),
        error_message=job.error_message
    )


@router.get("/results/{job_id}/data")
async def get_batch_results_data(job_id: str, limit: int = 200) -> Dict[str, Any]:
    """
    Get the actual analysis data from a completed batch job.
    
    Returns a PREVIEW of results to avoid freezing the desktop UI.

    By default, only the first `limit` rows are returned. Use larger limits with care.
    
    - **job_id**: The job ID returned from `/batch/start`
    - **limit**: Maximum rows to return (default: 200, max: 2000). Use 0 for metadata only.
    """
    from pathlib import Path
    import math
    
    job = await orchestrator_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=400, 
            detail=f"Job not completed. Current status: {job.status.value}"
        )
    
    # Clamp limit to keep responses small and predictable.
    try:
        limit = int(limit)
    except Exception:
        limit = 200
    if limit < 0:
        limit = 0
    if limit > 2000:
        limit = 2000

    # Check for results file (prefer job.result.master_file, but fall back to common names).
    if not job.result or not job.result.master_file:
        raise HTTPException(status_code=404, detail="Results file path not found in job")
    
    results_path = Path(job.result.master_file)
    if not results_path.exists():
        # Try fallback paths
        xlsx_fallback = Path(job.output_dir) / "master_analysis_results.xlsx"
        pkl_fallback = Path(job.output_dir) / "master_analysis_results.pkl"
        if xlsx_fallback.exists():
            results_path = xlsx_fallback
        elif pkl_fallback.exists():
            results_path = pkl_fallback
        else:
            raise HTTPException(status_code=404, detail="Results file not found on disk")
    
    try:
        import pandas as pd
        import numpy as np

        from tethys_api.utils.json_helpers import json_safe_value as _json_safe_value


        # Always prefer the Excel file for UI previews when available:
        # - supports nrows= without loading huge pickles
        # - if non-scalar values were externalized, Excel stays lightweight
        preview_path = results_path
        xlsx_preview_for_ui = Path(job.output_dir) / "master_analysis_results.xlsx"
        if xlsx_preview_for_ui.exists():
            preview_path = xlsx_preview_for_ui

        suffix = preview_path.suffix.lower()
        preview_df = None
        warning = None

        if limit == 0:
            preview_df = pd.DataFrame()
        elif suffix == ".xlsx":
            preview_df = pd.read_excel(preview_path, nrows=limit)
        elif suffix == ".pkl":
            # Prefer reading small batch files to avoid loading a huge master pickle.
            intermediate_dir = Path(job.output_dir) / "intermediate"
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
                # Prefer Excel for preview when intermediate pickles are unavailable:
                # Excel supports nrows= and avoids loading a huge master pickle into memory.
                xlsx_preview = Path(job.output_dir) / "master_analysis_results.xlsx"
                if xlsx_preview.exists():
                    preview_df = pd.read_excel(xlsx_preview, nrows=limit)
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
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported results format: {suffix}")

        # Convert to JSON-serializable format (preview only).
        data = []
        if preview_df is not None and not preview_df.empty:
            for row in preview_df.to_dict(orient="records"):
                safe_row = {k: _json_safe_value(v) for k, v in row.items()}
                data.append(safe_row)

        total_rows = 0
        if job.result and job.result.files_processed:
            total_rows = int(job.result.files_processed)
        elif job.progress and job.progress.total_files:
            total_rows = int(job.progress.total_files)

        return {
            "job_id": job_id,
            "data": data,
            "columns": list(preview_df.columns) if preview_df is not None else [],
            "row_count": total_rows,
            "preview_row_count": len(data),
            "truncated": (total_rows > 0 and len(data) < total_rows) if limit > 0 else True,
            "limit": limit,
            "output_dir": job.output_dir,
            "warning": warning,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read results: {str(e)}")


@router.get("/list", response_model=BatchListResponse)
async def list_batch_jobs() -> BatchListResponse:
    """
    List all batch jobs.
    """
    jobs = await orchestrator_service.list_jobs()
    
    responses = [
        JobStatusResponse(
            id=job.id,
            status=job.status,
            progress=job.progress,
            error_message=job.error_message
        )
        for job in jobs
    ]
    
    return BatchListResponse(jobs=responses, total=len(responses))


def _resolve_path(path: str, project_dir: str) -> str:
    """Resolve a potentially relative path to absolute using project_dir as base.
    
    Args:
        path: Path that may be relative or absolute
        project_dir: Project root directory (always absolute)
    
    Returns:
        Absolute path string
    """
    import os
    from pathlib import Path as P
    if not path:
        return path
    if os.path.isabs(path):
        return path
    return str(P(project_dir) / path)


@router.post("/start-multi-site", status_code=201)
async def start_multi_site_batch(
    request: MultiSiteBatchRequest,
    background_tasks: BackgroundTasks
) -> Dict[str, Any]:
    """
    Start batch analysis for multiple sites.
    
    Each site uses its own audio_dir and site_config merged with base_config.
    Creates separate jobs for each site.
    
    - **site_ids**: List of site IDs to process
    - **base_config**: Base configuration (will be merged with each site's site_config)
    - **output_dir**: Root output directory (can be relative to project_dir)
    """
    from pathlib import Path
    from ..routers.sites import _sites, _get_project_dir, _load_project_sites

    # Ensure site cache is populated for this project to avoid relying on a prior /sites call.
    if request.project_id:
        from ..services.project_service import project_service
        project = project_service.get(request.project_id)
        if project:
            _load_project_sites(request.project_id, project.project_dir)
    
    # Validate all sites exist first
    missing_sites = []
    for site_id in request.site_ids:
        if site_id not in _sites:
            missing_sites.append(site_id)
    
    if missing_sites:
        raise HTTPException(
            status_code=400,
            detail=f"Sites not found: {', '.join(missing_sites)}"
        )
    
    # Get project_dir from request.project_id (preferred) or first site
    project_dir = None
    if request.project_id:
        from ..services.project_service import project_service
        project = project_service.get(request.project_id)
        if project:
            project_dir = project.project_dir
    
    # Fallback to first site's project_id if request didn't provide one
    if not project_dir:
        first_site = _sites[request.site_ids[0]]
        project_dir = _get_project_dir(first_site.project_id) if first_site.project_id else None
    
    # Resolve output_dir (may be relative to project_dir)
    if project_dir:
        output_root = Path(_resolve_path(request.output_dir, project_dir))
    else:
        output_root = Path(request.output_dir)
    output_root.mkdir(parents=True, exist_ok=True)
    
    # Start jobs for each site
    job_ids = []
    for site_id in request.site_ids:
        site = _sites[site_id]
        
        # Skip sites without audio_dir
        if not site.audio_dir:
            continue
        
        # Resolve audio_dir (may be relative to project_dir)
        site_audio_dir = _resolve_path(site.audio_dir, project_dir) if project_dir else site.audio_dir
        
        # Count audio files for progress tracking
        audio_path = Path(site_audio_dir)
        if audio_path.exists():
            extensions = [".wav", ".mp3", ".flac", ".ogg"]
            total_files = sum(1 for ext in extensions for _ in audio_path.glob(f"*{ext}"))
        else:
            total_files = site.file_count or 0
        
        # Merge base config with site-specific config using recursive deep merge
        merged_config = deep_merge_config(request.base_config, {})
        
        # If site has a preset, load and merge it as a middle layer
        if hasattr(site, 'preset_base') and site.preset_base:
            try:
                from ..services.preset_service import PresetService
                ps = PresetService()
                preset_info = ps.get_preset(site.preset_base, project_dir=project_dir)
                if preset_info and 'config' in preset_info:
                    merged_config = deep_merge_config(merged_config, preset_info['config'])
            except Exception:
                import logging
                logging.warning(f"Failed to load preset '{site.preset_base}' for site {site_id}")
        
        # Overlay site_config on top of preset
        if site.site_config:
            merged_config = deep_merge_config(merged_config, site.site_config)
        
        # Inject site coordinates for BirdNET geographic filtering
        # Key names match BirdNET's expected config paths: global.lat / global.lon
        if "global" not in merged_config:
            merged_config["global"] = {}
        merged_config["global"]["lat"] = site.latitude
        merged_config["global"]["lon"] = site.longitude
        
        # Determine site output directory
        # Priority: site.output_dir > standard structure (sites/{id}/outputs)
        # Regular analysis goes to outputs/calculation/
        if site.output_dir:
            # Use site's configured output_dir (resolve if relative)
            base_output = Path(_resolve_path(site.output_dir, project_dir))
        else:
            # Use standard structure: sites/{site_id}/outputs
            if project_dir:
                base_output = Path(project_dir) / "sites" / site_id / "outputs"
            else:
                base_output = output_root / "sites" / site_id / "outputs"
        
        # Regular calculation results go to outputs/calculation/
        site_output = base_output / "calculation"
        site_output.mkdir(parents=True, exist_ok=True)
        
        # Save config to site output directory for reproducibility
        import json
        config_file = site_output / "tethys_config.json"
        try:
            with open(config_file, "w", encoding="utf-8") as f:
                json.dump(merged_config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            import logging
            logging.warning(f"Failed to save config to {config_file}: {e}")
        
        # Create job
        job = await orchestrator_service.create_job(
            config=merged_config,
            input_dir=site_audio_dir,
            output_dir=str(site_output)
        )
        
        # Start in background
        background_tasks.add_task(orchestrator_service.start_job, job.id)
        job_ids.append({"site_id": site_id, "site_name": site.name, "job_id": job.id, "total_files": total_files})

    
    return {
        "message": f"Started {len(job_ids)} batch jobs",
        "jobs": job_ids,
        "output_dir": str(output_root)
    }


async def pause_batch(job_id: str) -> Dict[str, str]:
    """
    Pause a running batch job.

    NOTE: Pause is not yet implemented. The Orchestrator processes files
    sequentially within a batch; true pause requires checkpoint-based
    resumption. Use cancel + checkpoint resume instead.
    """
    job = await orchestrator_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    raise HTTPException(
        status_code=501,
        detail="Pause is not yet implemented. Use cancel + checkpoint resume instead."
    )


async def resume_batch(job_id: str) -> Dict[str, str]:
    """
    Resume a paused batch job.

    NOTE: Resume is not yet implemented. Use the checkpoint resume
    mechanism by starting a new job with the same configuration.
    """
    job = await orchestrator_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    raise HTTPException(
        status_code=501,
        detail="Resume is not yet implemented. Start a new job with checkpoint resume instead."
    )


@router.post("/cancel/{job_id}")
async def cancel_batch(job_id: str) -> Dict[str, str]:
    """
    Cancel a running batch job.
    """
    success = await orchestrator_service.cancel_job(job_id)
    if not success:
        job = await orchestrator_service.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel job {job_id} (status: {job.status})"
        )
    
    return {"message": "Job cancelled", "job_id": job_id}


@router.delete("/{job_id}", status_code=204)
async def delete_batch(job_id: str):
    """
    Delete a completed/cancelled/failed batch job.
    
    Running jobs cannot be deleted. Cancel them first.
    """
    success = await orchestrator_service.delete_job(job_id)
    if not success:
        job = await orchestrator_service.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete running job {job_id}. Cancel it first."
        )


@router.get("/logs/{job_id}")
async def get_batch_logs(job_id: str, limit: int = 100) -> Dict[str, Any]:
    """
    Get recent logs for a batch job.
    
    - **job_id**: The job ID
    - **limit**: Maximum number of log entries (default: 100)
    """
    logs = await orchestrator_service.get_job_logs(job_id, limit)
    return {"job_id": job_id, "logs": logs, "count": len(logs)}
