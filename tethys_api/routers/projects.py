"""
Projects API Router

REST API endpoints for project management.
"""
from __future__ import annotations

from typing import List, Dict, Any

from fastapi import APIRouter, HTTPException, UploadFile, File
from ..models.project import Project, ProjectCreate, ProjectUpdate, ProjectSummary
from ..services.project_service import project_service
import shutil
import os
from pathlib import Path
from datetime import datetime

router = APIRouter()


@router.get("", response_model=List[ProjectSummary])
async def list_projects() -> List[ProjectSummary]:
    """
    List all projects.
    
    Returns a list of project summaries sorted by last updated (most recent first).
    """
    return project_service.list_all()


@router.post("", response_model=Project)
async def create_project(data: ProjectCreate) -> Project:
    """
    Create a new project.
    
    A project bundles audio sources, output directory, and configuration.
    The output directory will be created if it doesn't exist.
    """
    # Validate paths only if they are provided
    if data.audio_dir:
        validation = project_service.validate_paths(data.audio_dir, data.output_dir or "")
        
        if not validation["audio_dir_exists"]:
            raise HTTPException(
                status_code=400, 
                detail=f"Audio directory does not exist: {data.audio_dir}"
            )
        
        if validation["audio_file_count"] == 0:
            raise HTTPException(
                status_code=400,
                detail=f"No audio files found in: {data.audio_dir}"
            )
    
    return project_service.create(data)


@router.get("/{project_id}", response_model=Project)
async def get_project(project_id: str) -> Project:
    """
    Get a project by ID.
    
    Returns full project details including config and computed fields.
    """
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@router.put("/{project_id}", response_model=Project)
async def update_project(project_id: str, data: ProjectUpdate) -> Project:
    """
    Update a project.
    
    Only provide fields that need to be updated.
    """
    # If updating paths, validate them
    if data.audio_dir:
        validation = project_service.validate_paths(
            data.audio_dir, 
            data.output_dir or project_service.get(project_id).output_dir
        )
        if not validation["audio_dir_exists"]:
            raise HTTPException(
                status_code=400,
                detail=f"Audio directory does not exist: {data.audio_dir}"
            )
    
    project = project_service.update(project_id, data)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@router.delete("/{project_id}")
async def delete_project(project_id: str, delete_files: bool = False) -> Dict[str, str]:
    """
    Delete a project.
    
    Args:
        project_id: The project ID to delete
        delete_files: If True, also delete the entire project folder and all its contents.
                     This action cannot be undone.
    
    Returns:
        Success message
    """
    # Get project first to confirm it exists
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    
    project_name = project.name
    project_dir = project.project_dir
    
    # Delete project (service layer handles folder deletion if delete_files=True)
    if not project_service.delete(project_id, delete_files=delete_files):
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    
    msg = f"Project '{project_name}' deleted"
    if delete_files:
        msg += f" (project folder removed: {project_dir})"
    return {"message": msg}


@router.post("/{project_id}/save-config", response_model=Project)
async def save_project_config(project_id: str, config: Dict[str, Any]) -> Project:
    """
    Save configuration to a project.
    
    The config is saved both to the project metadata and as a tethys_config.json
    file in the project's output directory.
    """
    project = project_service.save_config(project_id, config)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@router.post("/{project_id}/validate-paths")
async def validate_project_paths(project_id: str) -> Dict[str, Any]:
    """
    Validate the paths configured for a project.
    
    Returns detailed validation results including file counts and access status.
    """
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    
    return project_service.validate_paths(project.audio_dir, project.output_dir)


@router.post("/{project_id}/export-config")
async def export_project_config(project_id: str, export_path: str) -> Dict[str, str]:
    """
    Export project config to a custom file path.
    """
    if not project_service.export_config(project_id, export_path):
        raise HTTPException(
            status_code=400,
            detail=f"Failed to export config. Project may not exist or path may be invalid."
        )
    return {"message": f"Config exported to {export_path}"}


@router.post("/{project_id}/sources", response_model=Project)
async def add_project_source(project_id: str, path: str) -> Project:
    """
    Add a new audio source directory to the project.
    """
    project = project_service.add_audio_source(project_id, path)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@router.delete("/{project_id}/sources", response_model=Project)
async def remove_project_source(project_id: str, path: str) -> Project:
    """
    Remove an audio source directory from the project.
    """
    project = project_service.remove_audio_source(project_id, path)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@router.post("/import", response_model=Project)
async def import_project(project_dir: str) -> Project:
    """
    Import an existing project from a directory containing a tethys_project.json.
    """
    try:
        return project_service.import_project(project_dir)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{project_id}/results")
async def get_project_results(project_id: str, limit: int = 200) -> Dict[str, Any]:
    """
    Get analysis results from a project's output directory.
    
    Returns a PREVIEW of results to avoid freezing the desktop UI.

    Searches for master_analysis_results.xlsx (or .pkl) in the project output
    directory and its subdirectories, then returns up to `limit` rows combined.
    """
    import os
    from pathlib import Path
    import math
    
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    
    if not project.output_dir:
        raise HTTPException(status_code=400, detail="Project has no output directory configured")
    
    output_path = Path(project.output_dir)
    if not output_path.exists():
        raise HTTPException(status_code=404, detail=f"Output directory does not exist: {output_path}")
    
    # Clamp limit to keep responses small and predictable.
    try:
        limit = int(limit)
    except Exception:
        limit = 200
    if limit < 0:
        limit = 0
    if limit > 2000:
        limit = 2000

    # Search for master results files in output_dir and subdirectories.
    results_files = []
    for root, dirs, files in os.walk(output_path):
        for f in files:
            if f == "master_analysis_results.xlsx" or f == "master_analysis_results.pkl":
                results_files.append(Path(root) / f)
    
    if not results_files:
        raise HTTPException(status_code=404, detail="No master_analysis_results.(xlsx|pkl) found in project outputs")
    
    # Read preview rows from found results files and combine.
    all_data = []
    all_columns = set()
    file_info = []
    
    try:
        import pandas as pd
        import numpy as np

        from tethys_api.utils.json_helpers import json_safe_value as _json_safe_value


        remaining = limit
        warnings: list[str] = []
        # Prefer newest results first for UX (most recent run).
        try:
            results_files = sorted(results_files, key=lambda p: p.stat().st_mtime, reverse=True)
        except Exception:
            results_files = sorted(results_files)
        
        for results_file in results_files:
            if remaining == 0:
                break
            # Add source info
            site_name = results_file.parent.name

            suffix = results_file.suffix.lower()
            if remaining > 0:
                if suffix == ".xlsx":
                    df = pd.read_excel(results_file, nrows=remaining)
                elif suffix == ".pkl":
                    # Prefer per-site batch pickles for preview to avoid loading a huge master pickle.
                    intermediate_dir = results_file.parent / "intermediate"
                    batch_files = sorted(intermediate_dir.glob("batch_*_results.pkl")) if intermediate_dir.exists() else []
                    chunks = []
                    need = remaining
                    for bf in batch_files:
                        try:
                            df_chunk = pd.read_pickle(bf)
                        except Exception:
                            continue
                        if df_chunk is None or df_chunk.empty:
                            continue
                        if need <= 0:
                            break
                        chunks.append(df_chunk.head(need))
                        need -= len(chunks[-1])
                    if chunks:
                        df = pd.concat(chunks, ignore_index=True)
                    else:
                        # Prefer Excel for preview when intermediate pickles are unavailable.
                        sibling_xlsx = results_file.parent / "master_analysis_results.xlsx"
                        if sibling_xlsx.exists():
                            df = pd.read_excel(sibling_xlsx, nrows=remaining)
                        else:
                            # Last resort: avoid loading very large pickles for UI preview.
                            try:
                                max_preview_bytes = 256 * 1024 * 1024
                                if results_file.stat().st_size > max_preview_bytes:
                                    warnings.append(
                                        f"Preview skipped for large pickle: {str(results_file)}"
                                    )
                                    df = pd.DataFrame()
                                else:
                                    df_all = pd.read_pickle(results_file)
                                    df = df_all.head(remaining) if df_all is not None else pd.DataFrame()
                            except Exception:
                                df_all = pd.read_pickle(results_file)
                                df = df_all.head(remaining) if df_all is not None else pd.DataFrame()
                else:
                    continue
            else:
                df = pd.DataFrame()

            preview_rows = 0
            if df is not None and not df.empty:
                rows = df.to_dict(orient="records")
                for row_dict in rows:
                    safe_row = {k: _json_safe_value(v) for k, v in row_dict.items()}
                    safe_row["_source_file"] = str(results_file)
                    safe_row["_site_name"] = site_name
                    all_data.append(safe_row)
                    preview_rows += 1
                    remaining = max(0, remaining - 1)
                    if remaining == 0:
                        break
                all_columns.update(df.columns.tolist())

            file_info.append({
                "path": str(results_file),
                "site": site_name,
                "rows": preview_rows
            })
        
        return {
            "project_id": project_id,
            "project_name": project.name,
            "data": all_data,
            "columns": ["_site_name", "_source_file"] + list(all_columns),
            "row_count": len(all_data),
            "limit": limit,
            "truncated": remaining == 0 and limit > 0,
            "files": file_info,
            "warnings": warnings,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read results: {str(e)}")


@router.post("/{project_id}/results/import")
async def import_project_results(
    project_id: str, 
    file: UploadFile = File(...)
):
    """
    Import an existing analysis result file (.xlsx).
    The file will be saved to the project's output directory in a timestamped folder.
    This allows viewing results without running analysis.
    """
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    
    if not project.output_dir:
         raise HTTPException(status_code=400, detail="Project has no output directory configured")

    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")

    # Create imported_results directory
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    # We create a folder named 'imported_<timestamp>' which acts like a site folder
    # containing the master_analysis_results.xlsx
    import_dir = Path(project.output_dir) / f"imported_{timestamp}"
    import_dir.mkdir(parents=True, exist_ok=True)
    
    # Save as master_analysis_results.xlsx so get_project_results can find it
    file_path = import_dir / "master_analysis_results.xlsx"
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        return {
            "message": f"Results imported successfully",
            "path": str(file_path),
            "site_name": import_dir.name
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")


@router.post("/{project_id}/results/export")
async def export_project_results_with_metadata(
    project_id: str, 
    format: str = "xlsx"
) -> Dict[str, Any]:
    """
    Export all analysis results from all sites with site metadata (lat, lon, etc.).
    
    Args:
        project_id: The project ID
        format: Output format - 'xlsx' or 'pkl' (default: xlsx)
        
    Returns:
        Path to the exported file and summary statistics
    """
    import pandas as pd
    from datetime import datetime
    
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    
    if not project.output_dir:
        raise HTTPException(status_code=400, detail="Project has no output directory configured")
    
    # Get sites for metadata
    from ..services.site_service import site_service
    sites = site_service.list_by_project(project_id)
    site_metadata = {s.id: {"lat": s.lat, "lon": s.lon, "name": s.name} for s in sites}
    
    output_path = Path(project.output_dir)
    if not output_path.exists():
        raise HTTPException(status_code=404, detail=f"Output directory does not exist: {output_path}")
    
    # Collect all results (prefer full-fidelity pickle when available)
    all_data = []
    for root, dirs, files in os.walk(output_path):
        # Only process directories that contain master results files.
        if "master_analysis_results.pkl" not in files and "master_analysis_results.xlsx" not in files:
            continue

        # Choose preferred file per directory (pkl first, then xlsx).
        try:
            root_path = Path(root)
            pkl_path = root_path / "master_analysis_results.pkl"
            xlsx_path = root_path / "master_analysis_results.xlsx"
            src_path = pkl_path if pkl_path.exists() else xlsx_path if xlsx_path.exists() else None
            if src_path is None:
                continue

            if src_path.suffix.lower() == ".pkl":
                df = pd.read_pickle(src_path)
            else:
                df = pd.read_excel(src_path)

            site_id = root_path.name

            # Add site metadata columns
            meta = site_metadata.get(site_id, {"lat": None, "lon": None, "name": site_id})
            df["site_id"] = site_id
            df["site_name"] = meta.get("name", site_id)
            df["latitude"] = meta.get("lat")
            df["longitude"] = meta.get("lon")

            all_data.append(df)
        except Exception as e:
            print(f"Warning: Could not read results under {root}: {e}")
            continue
    
    if not all_data:
        raise HTTPException(status_code=404, detail="No analysis results found in project outputs")
    
    # Combine all data
    combined_df = pd.concat(all_data, ignore_index=True)
    
    # Reorder columns to put metadata first
    meta_cols = ["site_id", "site_name", "latitude", "longitude"]
    other_cols = [c for c in combined_df.columns if c not in meta_cols]
    combined_df = combined_df[meta_cols + other_cols]
    
    # Generate export filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    if format.lower() == "pkl":
        export_file = output_path / f"all_sites_results_{timestamp}.pkl"
        combined_df.to_pickle(export_file)
    else:
        export_file = output_path / f"all_sites_results_{timestamp}.xlsx"
        combined_df.to_excel(export_file, index=False)
    
    return {
        "message": f"Exported {len(combined_df)} rows from {len(all_data)} sites",
        "path": str(export_file),
        "format": format,
        "site_count": len(all_data),
        "row_count": len(combined_df),
        "columns": list(combined_df.columns)
    }


