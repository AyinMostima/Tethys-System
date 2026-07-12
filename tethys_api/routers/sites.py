import json
from pathlib import Path
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel, Field

from ..models.site import Site, SiteCreate, SiteUpdate, SiteListResponse

router = APIRouter(tags=["sites"])

# NOTE: Sites are now stored at PROJECT level, not globally
# Each project has its own sites.json: {project_dir}/sites.json
# This replaces the old global ~/.tethys/tethys_sites.json

# In-memory cache (keyed by project_id)
_sites_cache: Dict[str, Dict[str, Site]] = {}


def _get_project_sites_file(project_dir: str) -> Path:
    """Get the sites.json file path for a project."""
    return Path(project_dir) / "sites.json"


def _load_project_sites(project_id: str, project_dir: str) -> Dict[str, Site]:
    """Load sites for a specific project.
    
    Always reads from file to ensure fresh data when switching projects.
    The cache is updated after reading for in-request consistency.
    """
    sites_file = _get_project_sites_file(project_dir)
    sites = {}
    
    if sites_file.exists():
        try:
            data = json.loads(sites_file.read_text(encoding='utf-8'))
            for site_id, site_data in data.items():
                sites[site_id] = Site(**site_data)
            print(f"[Sites] Loaded {len(sites)} sites from {sites_file}")
        except Exception as e:
            print(f"[Error] Failed to load project sites: {e}")
    else:
        print(f"[Sites] No sites.json found at {sites_file}")
    
    # Update cache for in-request consistency
    _sites_cache[project_id] = sites
    return sites


def _save_project_sites(project_id: str, project_dir: str):
    """Save sites for a specific project."""
    if project_id not in _sites_cache:
        return
    
    sites_file = _get_project_sites_file(project_dir)
    sites = _sites_cache[project_id]
    
    try:
        data = {id: site.model_dump() for id, site in sites.items()}
        for site_id in data:
            for key, value in data[site_id].items():
                if hasattr(value, 'isoformat'):
                    data[site_id][key] = value.isoformat()
        
        sites_file.write_text(json.dumps(data, indent=2), encoding='utf-8')
    except Exception as e:
        print(f"[Error] Failed to save project sites: {e}")


def _get_project_dir(project_id: str) -> Optional[str]:
    """Get project directory from project service."""
    try:
        from ..services.project_service import project_service
        project = project_service.get(project_id)
        if project:
            return project.project_dir
    except Exception:
        pass
    return None


def _find_site_by_id(site_id: str) -> Optional[Site]:
    """
    Find a site by ID across all cached projects.
    Used for backward compatibility with legacy endpoints.
    """
    for project_sites in _sites_cache.values():
        if site_id in project_sites:
            return project_sites[site_id]
    return None


def _save_site(site: Site):
    """Save a single site back to its project's storage."""
    if not site.project_id:
        return
    
    project_dir = _get_project_dir(site.project_id)
    if project_dir:
        _save_project_sites(site.project_id, project_dir)


def _resolve_site_audio_dir(site: Site) -> Optional[Path]:
    """
    Resolve site.audio_dir to an absolute Path when possible.

    Sites may store relative paths (relative to project_dir). API endpoints must
    not rely on process CWD for correct resolution.
    """
    if not site.audio_dir:
        return None
    audio_path = Path(site.audio_dir)
    if audio_path.is_absolute():
        return audio_path
    if site.project_id:
        project_dir = _get_project_dir(site.project_id)
        if project_dir:
            return Path(project_dir) / audio_path
    return audio_path


def _resolve_site_output_dir(site: Site) -> Optional[Path]:
    """
    Resolve site.output_dir to an absolute Path when possible.

    Sites store output_dir as relative path (relative to project_dir) in the
    project-scoped storage. API endpoints must resolve it consistently.
    """
    if not site.output_dir:
        return None
    output_path = Path(site.output_dir)
    if output_path.is_absolute():
        return output_path
    if site.project_id:
        project_dir = _get_project_dir(site.project_id)
        if project_dir:
            return Path(project_dir) / output_path
    return output_path


def _find_latest_checkpoint_file(output_root: Path) -> Optional[Path]:
    """
    Find the most recent tethys_checkpoint.json under output_root.

    The pipeline stores checkpoints inside run directories, so we search
    recursively. This is a best-effort helper for UI safety checks.
    """
    try:
        candidates = list(output_root.rglob("tethys_checkpoint.json"))
    except Exception:
        return None

    if not candidates:
        return None

    def _mtime(p: Path) -> float:
        try:
            return p.stat().st_mtime
        except Exception:
            return 0.0

    return max(candidates, key=_mtime)


# Backward compatibility: access sites via this dict-like object
class _SitesProxy:
    """Proxy object to maintain backward compatibility with old _sites usage.
    
    Provides dict-like access to sites across all cached projects.
    Supports: get(), __contains__ (in operator), __getitem__ ([]), values(), __iter__
    """
    def get(self, site_id: str) -> Optional[Site]:
        return _find_site_by_id(site_id)
    
    def __contains__(self, site_id: str) -> bool:
        """Support 'site_id in _sites' syntax."""
        return _find_site_by_id(site_id) is not None
    
    def __getitem__(self, site_id: str) -> Site:
        """Support '_sites[site_id]' syntax."""
        site = _find_site_by_id(site_id)
        if site is None:
            raise KeyError(f"Site '{site_id}' not found")
        return site
    
    def values(self):
        """Return all sites from all cached projects."""
        all_sites = []
        for project_sites in _sites_cache.values():
            all_sites.extend(project_sites.values())
        return all_sites
    
    def __iter__(self):
        """Iterate over all site IDs from all cached projects."""
        for project_sites in _sites_cache.values():
            yield from project_sites.keys()

_sites = _SitesProxy()


def _save_sites():
    """Legacy function - now requires knowing which project to save."""
    # This is a no-op; sites should be saved per-project now
    pass


_CLEAR_SCOPE_VALUES = {"calculation", "sensitivity", "all"}


def _normalize_clear_scope(scope: str) -> str:
    """Normalize and validate clear scope."""
    normalized = (scope or "all").strip().lower()
    if normalized not in _CLEAR_SCOPE_VALUES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid clear scope '{scope}'. Must be one of: calculation, sensitivity, all",
        )
    return normalized


def _count_files_in_dir_tree(root: Path) -> int:
    """Count files under a directory tree."""
    if not root.exists() or not root.is_dir():
        return 0
    count = 0
    try:
        for p in root.rglob("*"):
            if p.is_file():
                count += 1
    except Exception:
        return count
    return count


def _clear_directory_tree(target_dir: Path, recreate: bool = False) -> Dict[str, int]:
    """
    Remove a directory tree.

    Returns counts as:
    - files_removed: number of files removed under target tree
    - dirs_removed: 1 if target directory existed and was removed, else 0
    """
    import shutil

    files_removed = _count_files_in_dir_tree(target_dir)
    dirs_removed = 0

    if target_dir.exists() and target_dir.is_dir():
        shutil.rmtree(target_dir)
        dirs_removed = 1

    if recreate:
        target_dir.mkdir(parents=True, exist_ok=True)

    return {"files_removed": files_removed, "dirs_removed": dirs_removed}


def _clear_named_files(directories: List[Path], file_names: List[str]) -> Dict[str, Any]:
    """Delete named files from directories."""
    files_removed = 0
    errors: List[str] = []

    for base_dir in directories:
        if not base_dir.exists() or not base_dir.is_dir():
            continue
        for file_name in file_names:
            file_path = base_dir / file_name
            if file_path.exists() and file_path.is_file():
                try:
                    file_path.unlink()
                    files_removed += 1
                except Exception as e:
                    errors.append(f"Failed to delete {file_path}: {str(e)}")

    return {"files_removed": files_removed, "errors": errors}


@router.get("", response_model=SiteListResponse)
async def list_sites(
    project_id: str = Query(..., description="Project ID (required)"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000)
) -> SiteListResponse:
    """
    List all sampling sites for a project.
    
    Sites are now stored per-project, not globally.
    
    - **project_id**: Project ID (required)
    - **skip**: Number of sites to skip (pagination)
    - **limit**: Maximum number of sites to return
    """
    print(f"[Sites API] list_sites called with project_id={project_id}")
    project_dir = _get_project_dir(project_id)
    print(f"[Sites API] _get_project_dir returned: {project_dir}")
    if not project_dir:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    
    sites = _load_project_sites(project_id, project_dir)
    site_list = list(sites.values())
    print(f"[Sites API] Returning {len(site_list)} sites")
    
    return SiteListResponse(
        sites=site_list[skip:skip + limit],
        total=len(site_list)
    )


@router.get("/{site_id}", response_model=Site)
async def get_site(
    site_id: str,
    project_id: str = Query(..., description="Project ID (required)")
) -> Site:
    """
    Get a specific site by ID.
    """
    project_dir = _get_project_dir(project_id)
    if not project_dir:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    
    sites = _load_project_sites(project_id, project_dir)
    site = sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")
    return site


@router.post("", response_model=Site, status_code=201)
async def create_site(
    data: SiteCreate,
    project_id: str = Query(..., description="Project ID (required)")
) -> Site:
    """
    Create a new sampling site within a project.
    
    Site will be created in project structure:
    {project_dir}/sites/{site_name}/outputs/
    
    - **name**: Site name (required)
    - **latitude**: Latitude in degrees (-90 to 90)
    - **longitude**: Longitude in degrees (-180 to 180)
    - **project_id**: Project to associate with (required)
    - **audio_dir**: Optional path to audio files
    """
    from ..services.project_service import project_service
    
    project = project_service.get(project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    
    # Create site directory structure
    safe_name = data.name.replace(' ', '_').replace('/', '_').replace(chr(92), '_')
    site_path = Path(project.project_dir) / "sites" / safe_name
    site_path.mkdir(parents=True, exist_ok=True)
    
    # Create output directory
    output_path = site_path / "outputs"
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Store relative paths
    site_dir = f"sites/{safe_name}"
    output_dir = f"sites/{safe_name}/outputs"
    
    site = Site(
        name=data.name,
        project_id=project_id,
        latitude=data.latitude,
        longitude=data.longitude,
        description=data.description,
        site_dir=site_dir,
        audio_dir=data.audio_dir,
        output_dir=output_dir,
        metadata=data.metadata,
        site_config=data.site_config
    )
    
    # Save to project-level storage
    sites = _load_project_sites(project_id, project.project_dir)
    sites[site.id] = site
    _sites_cache[project_id] = sites
    _save_project_sites(project_id, project.project_dir)
    
    return site


def _init_site_checkpoint_v2(site_path: Path, output_path: Path, site_name: str, project_id: str) -> None:
    """
    Initialize v2 checkpoint format for project-associated sites.
    
    v2 includes site_id, site_name, project_id for better tracking.
    """
    checkpoint_file = output_path / "tethys_checkpoint.json"
    
    checkpoint_data = {
        "version": 2,
        "site_name": site_name,
        "project_id": project_id,
        "processed_files": [],
        "batch_state": {
            "last_batch_num": -1,
            "batch_files": {},
            "completed_batches": []
        }
    }
    checkpoint_file.write_text(json.dumps(checkpoint_data, indent=2), encoding='utf-8')
    
    # Create intermediate directory
    intermediate_dir = output_path / "intermediate"
    intermediate_dir.mkdir(parents=True, exist_ok=True)


def _init_site_checkpoint(site: Site) -> Optional[Path]:
    """
    Legacy: Initialize site output directory and checkpoint files.
    
    Creates: {audio_dir.parent}/output_{site_name}/tethys_checkpoint.json
    
    Returns the output directory path or None if audio_dir is not set.
    """
    if not site.audio_dir:
        return None
    
    audio_path = Path(site.audio_dir)
    # Create output directory as sibling to audio_dir
    safe_name = site.name.replace(' ', '_').replace('/', '_').replace(chr(92), '_')
    output_dir = audio_path.parent / f"output_{safe_name}"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Initialize checkpoint file (v1 format for legacy)
    checkpoint_file = output_dir / "tethys_checkpoint.json"
    if not checkpoint_file.exists():
        checkpoint_data = {
            "version": 1,
            "processed_files": [],
            "batch_state": {
                "last_batch_num": -1,
                "batch_files": {},
                "completed_batches": []
            }
        }
        checkpoint_file.write_text(json.dumps(checkpoint_data, indent=2), encoding='utf-8')
    
    # Create intermediate directory for batch results
    intermediate_dir = output_dir / "intermediate"
    intermediate_dir.mkdir(parents=True, exist_ok=True)
    
    return output_dir


@router.get("/{site_id}/checkpoint")
async def get_site_checkpoint(site_id: str) -> Dict:
    """
    Get checkpoint status and summary for a site.
    
    Returns information about processed files, batch state, and checkpoint location.
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")
    
    resolved_output_dir = _resolve_site_output_dir(site)
    if not resolved_output_dir:
        return {"exists": False, "message": "No output directory configured", "site_id": site_id}
    
    if not resolved_output_dir.exists():
        return {
            "exists": False,
            "site_id": site_id,
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
        }

    checkpoint_path = _find_latest_checkpoint_file(resolved_output_dir)
    if not checkpoint_path or not checkpoint_path.exists():
        return {
            "exists": False,
            "site_id": site_id,
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
        }
    
    try:
        data = json.loads(checkpoint_path.read_text(encoding='utf-8'))
        batch_state = data.get("batch_state", {})
        return {
            "exists": True,
            "site_id": site_id,
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
            "checkpoint_file": str(checkpoint_path),
            "processed_files_count": len(data.get("processed_files", [])),
            "last_batch_num": batch_state.get("last_batch_num", -1),
            "completed_batches": batch_state.get("completed_batches", []),
            "version": data.get("version", 0)
        }
    except Exception as e:
        return {
            "exists": True,
            "error": str(e),
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
            "checkpoint_file": str(checkpoint_path),
            "site_id": site_id,
        }


@router.post("/checkpoints/batch")
async def check_sites_checkpoints_batch(request: Dict) -> Dict:
    """
    Batch check checkpoint status for multiple sites.
    
    Request body:
    {
        "site_ids": ["site1", "site2", ...],
        "project_id": "optional_project_id"
    }
    
    Returns:
    {
        "checkpoints": [
            {"site_id": "site1", "exists": true, "processed_files_count": 50, ...},
            {"site_id": "site2", "exists": false, ...}
        ],
        "any_exists": true  // True if any site has a checkpoint
    }
    """
    site_ids = request.get("site_ids", [])
    project_id = request.get("project_id")
    
    if not site_ids:
        return {"checkpoints": [], "any_exists": False}
    
    # If project_id provided, ensure sites are loaded
    if project_id:
        project_dir = _get_project_dir(project_id)
        if project_dir:
            _load_project_sites(project_id, project_dir)
    
    results = []
    any_exists = False
    
    for site_id in site_ids:
        site = _sites.get(site_id)
        if not site:
            results.append({"site_id": site_id, "exists": False, "error": "Site not found"})
            continue
        
        resolved_output_dir = _resolve_site_output_dir(site)
        if not resolved_output_dir:
            results.append({"site_id": site_id, "exists": False, "message": "No output directory"})
            continue
        
        if not resolved_output_dir.exists():
            results.append({
                "site_id": site_id,
                "site_name": site.name,
                "exists": False,
                "output_dir": site.output_dir,
                "resolved_output_dir": str(resolved_output_dir),
            })
            continue
        
        checkpoint_path = _find_latest_checkpoint_file(resolved_output_dir)
        if not checkpoint_path or not checkpoint_path.exists():
            results.append({
                "site_id": site_id,
                "site_name": site.name,
                "exists": False,
                "output_dir": site.output_dir,
                "resolved_output_dir": str(resolved_output_dir),
            })
            continue
        
        try:
            data = json.loads(checkpoint_path.read_text(encoding='utf-8'))
            batch_state = data.get("batch_state", {})
            processed_count = len(data.get("processed_files", []))

            completed_batches = batch_state.get("completed_batches", [])
            completed_count = len(completed_batches) if isinstance(completed_batches, list) else 0

            # If the run produced intermediate batch files, treat it as an existing checkpoint state
            # even when processed_files_count is 0 (e.g., cancelled early).
            intermediate_dir = checkpoint_path.parent / "intermediate"
            batch_files_on_disk = 0
            if intermediate_dir.exists():
                try:
                    batch_files_on_disk = len(list(intermediate_dir.glob("batch_*_results.*")))
                except Exception:
                    batch_files_on_disk = 0

            has_checkpoint_state = processed_count > 0 or completed_count > 0 or batch_files_on_disk > 0
            
            results.append({
                "site_id": site_id,
                "site_name": site.name,
                "exists": True,
                "output_dir": site.output_dir,
                "resolved_output_dir": str(resolved_output_dir),
                "checkpoint_file": str(checkpoint_path),
                "processed_files_count": processed_count,
                "last_batch_num": batch_state.get("last_batch_num", -1),
                "completed_batches": completed_batches if isinstance(completed_batches, list) else [],
                "completed_batches_count": completed_count,
                "batch_files_on_disk": batch_files_on_disk,
                "version": data.get("version", 0)
            })
            if has_checkpoint_state:
                any_exists = True
        except Exception as e:
            results.append({
                "site_id": site_id, 
                "site_name": site.name if site else None,
                "exists": True, 
                "error": str(e)
            })
            any_exists = True
    
    return {"checkpoints": results, "any_exists": any_exists}




@router.post("/{site_id}/checkpoint/reset")
async def reset_site_checkpoint(site_id: str) -> Dict:
    """
    Reset checkpoint for a site to allow re-running analysis from scratch.
    
    This clears all processed file records and batch state without deleting output files.
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")
    
    resolved_output_dir = _resolve_site_output_dir(site)
    if not resolved_output_dir:
        raise HTTPException(status_code=400, detail="Site has no output directory")
    
    resolved_output_dir.mkdir(parents=True, exist_ok=True)

    checkpoint_file = _find_latest_checkpoint_file(resolved_output_dir)
    if not checkpoint_file:
        # No checkpoint exists yet - nothing to reset.
        return {
            "site_id": site_id,
            "message": "No checkpoint found to reset",
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
        }
    
    # Re-initialize with empty state
    checkpoint_data = {
        "version": 1,
        "processed_files": [],
        "batch_state": {
            "last_batch_num": -1,
            "batch_files": {},
            "completed_batches": []
        }
    }
    checkpoint_file.write_text(json.dumps(checkpoint_data, indent=2), encoding='utf-8')
    
    # Also remove legacy batch state file if present
    batch_state_file = checkpoint_file.with_name("tethys_batch_state.json")
    if batch_state_file.exists():
        batch_state_file.unlink()

    # Remove intermediate batch result files to avoid mixing old/new state after reset
    intermediate_dir = checkpoint_file.parent / "intermediate"
    if intermediate_dir.exists() and intermediate_dir.is_dir():
        try:
            for p in intermediate_dir.glob("batch_*_results.*"):
                try:
                    p.unlink()
                except Exception:
                    pass
        except Exception:
            pass
    
    # Reset site status
    site.status = "pending"
    _save_site(site)
    
    return {
        "site_id": site_id,
        "message": "Checkpoint reset successfully",
        "checkpoint_file": str(checkpoint_file),
        "output_dir": site.output_dir,
        "resolved_output_dir": str(resolved_output_dir),
    }


@router.get("/{site_id}/checkpoint/validate")
async def validate_site_checkpoint(site_id: str) -> Dict:
    """
    Validate checkpoint integrity for a site.
    
    Checks:
    - Checkpoint file exists and is valid JSON
    - Required schema keys are present
    - Batch state structure is valid
    - Cross-validates with intermediate batch files on disk
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")
    
    resolved_output_dir = _resolve_site_output_dir(site)
    if not resolved_output_dir:
        return {"valid": False, "error": "No output directory configured", "exists": False}
    
    if not resolved_output_dir.exists():
        return {
            "valid": False,
            "exists": False,
            "error": "Output directory not found",
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
        }

    checkpoint_path = _find_latest_checkpoint_file(resolved_output_dir)
    if not checkpoint_path or not checkpoint_path.exists():
        return {
            "valid": False,
            "exists": False,
            "error": "Checkpoint file not found",
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
        }
    
    try:
        data = json.loads(checkpoint_path.read_text(encoding='utf-8'))
        
        # Validate schema
        required_keys = ["version", "processed_files", "batch_state"]
        missing = [k for k in required_keys if k not in data]
        if missing:
            return {"valid": False, "error": f"Missing keys: {missing}", "exists": True}
        
        # Validate batch_state structure
        batch_state = data.get("batch_state", {})
        if not isinstance(batch_state.get("completed_batches"), list):
            return {"valid": False, "error": "Invalid batch_state structure", "exists": True}
        
        # Cross-validate with intermediate files
        intermediate_dir = checkpoint_path.parent / "intermediate"
        batch_files_on_disk = 0
        if intermediate_dir.exists():
            batch_files_on_disk = len(list(intermediate_dir.glob("batch_*_results.*")))
        
        completed_count = len(batch_state.get("completed_batches", []))
        
        return {
            "valid": True,
            "exists": True,
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
            "checkpoint_file": str(checkpoint_path),
            "processed_files_count": len(data.get("processed_files", [])),
            "completed_batches": completed_count,
            "batch_files_on_disk": batch_files_on_disk,
            "version": data.get("version", 0),
            "consistent": batch_files_on_disk >= completed_count
        }
    except json.JSONDecodeError as e:
        return {
            "valid": False,
            "exists": True,
            "error": f"JSON parse error: {str(e)}",
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
            "checkpoint_file": str(checkpoint_path),
        }
    except Exception as e:
        return {
            "valid": False,
            "exists": True,
            "error": str(e),
            "output_dir": site.output_dir,
            "resolved_output_dir": str(resolved_output_dir),
            "checkpoint_file": str(checkpoint_path),
        }


from pydantic import BaseModel

class BatchImportSchema(BaseModel):
    file_content: str
    file_type: str = "csv"
    project_id: Optional[str] = None

@router.post("/import-batch")
async def import_sites_from_file(data: BatchImportSchema) -> Dict:
    """
    Import multiple sites from CSV or XLSX content.
    
    Required columns: name, lat (or latitude), lon (or longitude)
    Optional columns: audio_dir, description
    
    Validates:
    - name must be unique (no duplicates in file or existing sites)
    - audio_dir paths must be unique if provided
    
    Args:
        data: BatchImportSchema with content and type
    """
    file_content = data.file_content
    file_type = data.file_type
    import base64
    import io
    
    try:
        import pandas as pd
    except ImportError:
        raise HTTPException(
            status_code=500,
            detail="pandas is required for file import. Please install it."
        )
    
    try:
        # Decode base64 content
        decoded = base64.b64decode(file_content)
        buffer = io.BytesIO(decoded)
        
        # Parse file
        if file_type.lower() == "csv":
            df = pd.read_csv(buffer)
        else:
            df = pd.read_excel(buffer)
        
        # Normalize column names
        df.columns = df.columns.str.lower().str.strip()
        
        # Map common column name variations
        column_map = {
            "latitude": "lat",
            "longitude": "lon",
            "lng": "lon",
            "site_name": "name",
            "site": "name",
            "audio_path": "audio_dir",
            "desc": "description"
        }
        df = df.rename(columns={k: v for k, v in column_map.items() if k in df.columns})
        
        # Validate required columns
        required = {"name", "lat", "lon"}
        missing = required - set(df.columns)
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required columns: {', '.join(missing)}"
            )
        
        # Validate no duplicate names in file
        if df["name"].duplicated().any():
            duplicates = df[df["name"].duplicated()]["name"].tolist()
            raise HTTPException(
                status_code=400,
                    detail=f"Duplicate site names in file: {', '.join(str(d) for d in duplicates[:5])}"
                )

        if not data.project_id:
            raise HTTPException(status_code=400, detail="project_id is required for import")

        project_dir = _get_project_dir(data.project_id)
        if not project_dir:
            raise HTTPException(status_code=404, detail=f"Project {data.project_id} not found")

        # Load existing sites for project (fresh) to avoid stale cache.
        sites = _load_project_sites(data.project_id, project_dir)

        # Validate no duplicate names with existing sites (project-scoped)
        existing_names = {s.name.lower() for s in sites.values()}
        new_names = set(df["name"].astype(str).str.lower())
        conflicts = existing_names & new_names
        if conflicts:
            raise HTTPException(
                status_code=400,
                detail=f"Site names already exist in project: {', '.join(sorted(conflicts))}"
            )
        
        # Validate audio_dir uniqueness if provided
        if "audio_dir" in df.columns:
            audio_dirs = df["audio_dir"].dropna()
            if audio_dirs.duplicated().any():
                raise HTTPException(
                    status_code=400,
                    detail="Duplicate audio_dir paths in file"
                )
            # Also avoid conflicts with existing sites in the same project
            existing_audio_dirs = {str(s.audio_dir) for s in sites.values() if s.audio_dir}
            new_audio_dirs = {str(p) for p in audio_dirs.astype(str).tolist()}
            audio_conflicts = existing_audio_dirs & new_audio_dirs
            if audio_conflicts:
                raise HTTPException(
                    status_code=400,
                    detail="audio_dir paths already exist in project"
                )
        
        # Create sites
        created = []
        for _, row in df.iterrows():
            site_name = str(row["name"])
            safe_name = site_name.replace(' ', '_').replace('/', '_').replace(chr(92), '_')

            # Create site directory structure (same as create_site)
            site_path = Path(project_dir) / "sites" / safe_name
            site_path.mkdir(parents=True, exist_ok=True)
            output_path = site_path / "outputs"
            output_path.mkdir(parents=True, exist_ok=True)

            site_dir = f"sites/{safe_name}"
            output_dir = f"sites/{safe_name}/outputs"

            site = Site(
                name=site_name,
                project_id=data.project_id,
                latitude=float(row["lat"]),
                longitude=float(row["lon"]),
                audio_dir=str(row.get("audio_dir", "")) if pd.notna(row.get("audio_dir")) else None,
                description=str(row.get("description", "")) if pd.notna(row.get("description")) else None,
                site_dir=site_dir,
                output_dir=output_dir,
            )
            sites[site.id] = site
            created.append({"id": site.id, "name": site.name})

        _sites_cache[data.project_id] = sites
        _save_project_sites(data.project_id, project_dir)
        
        return {
            "imported": len(created),
            "sites": created,
            "message": f"Successfully imported {len(created)} sites"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to parse file: {str(e)}"
        )


@router.put("/{site_id}", response_model=Site)
async def update_site(site_id: str, data: SiteUpdate) -> Site:
    """
    Update an existing site.
    Only provided fields will be updated.
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")
    
    site.update(data)
    _save_site(site)
    return site


@router.delete("/{site_id}", status_code=204)
async def delete_site(site_id: str):
    """
    Delete a sampling site.
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")

    # Remove from the owning project's cache and persist to disk.
    if site.project_id:
        project_dir = _get_project_dir(site.project_id)
        if project_dir:
            sites = _load_project_sites(site.project_id, project_dir)
            sites.pop(site_id, None)
            _sites_cache[site.project_id] = sites
            _save_project_sites(site.project_id, project_dir)
            return

    # Legacy fallback: remove from any cached project.
    for project_id, project_sites in _sites_cache.items():
        if site_id in project_sites:
            project_sites.pop(site_id, None)
            project_dir = _get_project_dir(project_id)
            if project_dir:
                _save_project_sites(project_id, project_dir)
            break


@router.post("/{site_id}/scan", response_model=Site)
async def scan_site_files(site_id: str) -> Site:
    """
    Scan the site's audio directory and update file count.
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")
    
    resolved_audio_dir = _resolve_site_audio_dir(site)
    if not resolved_audio_dir:
        raise HTTPException(
            status_code=400,
            detail="Site has no audio_dir configured"
        )
    
    if not resolved_audio_dir.exists():
        raise HTTPException(
            status_code=400,
            detail=f"Audio directory does not exist: {str(resolved_audio_dir)}"
        )
    
    # Count audio files
    extensions = [".wav", ".mp3", ".flac", ".ogg"]
    count = sum(1 for ext in extensions for _ in resolved_audio_dir.glob(f"*{ext}"))
    site.file_count = count
    # Set status based on file count
    site.status = "ready" if count > 0 else "pending"
    _save_site(site)
    
    return site


@router.put("/{site_id}/config", response_model=Site)
async def update_site_config(site_id: str, config: Dict) -> Site:
    """
    Update site-specific configuration.
    
    The config is merged with existing site_config, allowing partial updates.
    """
    from typing import Any
    
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")
    
    # Merge with existing config
    site.site_config.update(config)
    site.updated_at = __import__('datetime').datetime.now()
    _save_site(site)
    
    return site


class SitePresetRequest(BaseModel):
    """Request to set a site's preset."""
    preset_name: Optional[str] = Field(None, description="Preset name to apply, or null to clear")


@router.put("/{site_id}/preset", response_model=Site)
async def set_site_preset(site_id: str, request: SitePresetRequest) -> Site:
    """
    Set or clear the analysis preset for a specific site.

    When a preset is set, the batch system will load and merge the preset config
    as a layer between base_config and site_config during analysis.

    Config merge priority (lowest to highest):
        base_config < site.preset_base < site.site_config < coordinate injection

    - Pass `preset_name: "bird_diversity"` to set a preset
    - Pass `preset_name: null` to clear the preset
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")

    # Validate preset exists if setting one
    if request.preset_name:
        from ..services.preset_service import PresetService
        ps = PresetService()
        project_dir = _get_project_dir(site.project_id) if site.project_id else None
        preset = ps.get_preset(request.preset_name, project_dir=project_dir)
        if not preset:
            raise HTTPException(
                status_code=404,
                detail=f"Preset '{request.preset_name}' not found"
            )

    site.preset_base = request.preset_name
    site.updated_at = __import__('datetime').datetime.now()
    _save_site(site)

    return site


@router.get("/by-location/search")
async def get_site_by_location(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    tolerance: float = Query(0.001, ge=0, le=1)
) -> Optional[Site]:
    """
    Find a site by latitude/longitude within a tolerance range.
    
    - **lat**: Target latitude
    - **lon**: Target longitude  
    - **tolerance**: Coordinate tolerance in degrees (default 0.001 = ~111m)
    
    Returns the closest site within tolerance, or null if none found.
    """
    import math
    
    closest_site = None
    min_distance = float('inf')
    
    for site in _sites.values():
        dist = math.sqrt((site.latitude - lat)**2 + (site.longitude - lon)**2)
        if dist <= tolerance and dist < min_distance:
            min_distance = dist
            closest_site = site
    
    return closest_site


@router.post("/{site_id}/clear-outputs")
async def clear_site_outputs(
    site_id: str,
    scope: str = Query(
        "all",
        description="Clear scope: calculation, sensitivity, or all",
    ),
) -> Dict:
    """
    Clear all output files and checkpoint files for a site.
    
    Removes:
    - Files in the output directory (master_analysis_results.xlsx, intermediate/, etc.)
    - Checkpoint files (tethys_checkpoint.json, tethys_batch_state.json, tethys_failed_files.json)
    
    Returns the count of files and directories removed.
    """
    clear_scope = _normalize_clear_scope(scope)

    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")

    resolved_output_dir = _resolve_site_output_dir(site)
    resolved_audio_dir = _resolve_site_audio_dir(site)

    files_removed = 0
    dirs_removed = 0
    errors: List[str] = []

    dirs_to_clear: List[Path] = []
    has_configured_output_dir = bool(site.output_dir)

    if has_configured_output_dir:
        # Site has an explicit output_dir configured. Only clear this directory.
        # Do not fallback to legacy audio_dir neighbors, otherwise we may clear
        # unrelated folders and leave the actual site output untouched.
        if not resolved_output_dir:
            raise HTTPException(
                status_code=400,
                detail="Site output_dir is configured but cannot be resolved",
            )

        if resolved_output_dir.exists():
            if not resolved_output_dir.is_dir():
                raise HTTPException(
                    status_code=400,
                    detail=f"Configured output_dir is not a directory: {resolved_output_dir}",
                )
            dirs_to_clear.append(resolved_output_dir)
        else:
            # Nothing to clear yet. Ensure directory exists for consistent UX.
            resolved_output_dir.mkdir(parents=True, exist_ok=True)
    elif resolved_audio_dir and resolved_audio_dir.exists() and resolved_audio_dir.is_dir():
        # Legacy fallback: clear common output folders near the audio directory.
        audio_path = resolved_audio_dir
        output_dirs_to_check = [
            audio_path.parent / "output",
            audio_path.parent / "outputs",
            audio_path / "output",
            audio_path / "outputs",
        ]
        for output_dir in output_dirs_to_check:
            if output_dir.exists() and output_dir.is_dir():
                dirs_to_clear.append(output_dir)
    else:
        raise HTTPException(
            status_code=400,
            detail="Site has no output_dir and audio_dir is not configured or does not exist",
        )

    for output_dir in dirs_to_clear:
        try:
            if clear_scope == "all":
                # Full reset: remove entire output root and recreate.
                counts = _clear_directory_tree(output_dir, recreate=True)
                files_removed += counts["files_removed"]
                dirs_removed += counts["dirs_removed"]
            elif clear_scope == "calculation":
                calculation_dir = output_dir / "calculation"
                counts = _clear_directory_tree(calculation_dir, recreate=False)
                files_removed += counts["files_removed"]
                dirs_removed += counts["dirs_removed"]
            elif clear_scope == "sensitivity":
                sensitivity_dir = output_dir / "sensitivity"
                counts = _clear_directory_tree(sensitivity_dir, recreate=False)
                files_removed += counts["files_removed"]
                dirs_removed += counts["dirs_removed"]
        except Exception as e:
            errors.append(f"Failed to clear {output_dir} (scope={clear_scope}): {str(e)}")

    analysis_checkpoint_files = [
        "tethys_checkpoint.json",
        "tethys_batch_state.json",
        "tethys_failed_files.json",
        "tethys_failed_batch_state.json",
    ]
    sensitivity_files = [
        ".sensitivity_progress.json",
        "sensitivity_checkpoint.json",
        "sensitivity_checkpoint.jsonl",
        "sensitivity_summary.csv",
        "sensitivity_summary_by_category.csv",
        "sensitivity_results.csv",
        "sensitivity_results.parquet",
        "sensitivity_consolidated.xlsx",
        "sobol_indices.csv",
        "morris_screening.csv",
        "bayesian_results.csv",
        "global_sensitivity_indices.csv",
    ]

    checkpoint_dirs: List[Path] = []
    if resolved_output_dir:
        checkpoint_dirs.append(resolved_output_dir)
        checkpoint_dirs.append(resolved_output_dir / "sensitivity")

    # Legacy locations for analysis checkpoints.
    if resolved_audio_dir and resolved_audio_dir.exists():
        checkpoint_dirs.append(resolved_audio_dir)
        checkpoint_dirs.append(resolved_audio_dir.parent)

    if clear_scope in {"all", "calculation"}:
        result = _clear_named_files(checkpoint_dirs, analysis_checkpoint_files)
        files_removed += result["files_removed"]
        errors.extend(result["errors"])

    if clear_scope in {"all", "sensitivity"}:
        result = _clear_named_files(checkpoint_dirs, sensitivity_files)
        files_removed += result["files_removed"]
        errors.extend(result["errors"])
    
    # Update site status
    site.status = "pending"
    _save_site(site)
    
    return {
        "site_id": site_id,
        "scope": clear_scope,
        "files_removed": files_removed,
        "dirs_removed": dirs_removed,
        "errors": errors if errors else None,
        "message": f"Cleared scope={clear_scope}: {files_removed} files and {dirs_removed} directories"
    }


@router.post("/clear-outputs-batch")
async def clear_outputs_batch(request: Any = Body(...)) -> Dict:
    """
    Clear outputs and checkpoints for multiple sites at once.
    
    - **site_ids**: List of site IDs to clear
    
    Returns summary of all cleared sites.
    """
    if isinstance(request, list):
        site_ids = [str(site_id) for site_id in request]
        scope = "all"
    elif isinstance(request, dict):
        raw_site_ids = request.get("site_ids", [])
        if not isinstance(raw_site_ids, list):
            raise HTTPException(status_code=400, detail="site_ids must be a list")
        site_ids = [str(site_id) for site_id in raw_site_ids]
        scope = str(request.get("scope", "all"))
    else:
        raise HTTPException(status_code=400, detail="Invalid request body for clear-outputs-batch")

    clear_scope = _normalize_clear_scope(scope)

    results = []
    total_files = 0
    total_dirs = 0
    all_errors = []
    
    for site_id in site_ids:
        site = _sites.get(site_id)
        if not site:
            all_errors.append(f"Site {site_id} not found")
            continue
        
        try:
            # Call single site clear logic inline
            result = await clear_site_outputs(site_id, scope=clear_scope)
            results.append(result)
            total_files += result.get("files_removed", 0)
            total_dirs += result.get("dirs_removed", 0)
            if result.get("errors"):
                all_errors.extend(result["errors"])
        except Exception as e:
            all_errors.append(f"Failed to clear {site_id}: {str(e)}")
    
    return {
        "scope": clear_scope,
        "sites_processed": len(results),
        "total_files_removed": total_files,
        "total_dirs_removed": total_dirs,
        "errors": all_errors if all_errors else None,
        "message": f"Cleared scope={clear_scope}: {total_files} files and {total_dirs} directories from {len(results)} sites"
    }


@router.get("/{site_id}/results")
async def get_site_results(site_id: str, limit: int = 200) -> Dict:
    """
    Get analysis results from a site's output directory.
    
    Returns a PREVIEW of results to avoid freezing the desktop UI.

    - **limit**: Maximum rows to return (default: 200, max: 2000). Use 0 for metadata only.
    """
    site = _sites.get(site_id)
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")

    resolved_output_dir = _resolve_site_output_dir(site)
    resolved_audio_dir = _resolve_site_audio_dir(site)

    results_file: Optional[Path] = None

    def _pick_latest(paths: List[Path]) -> Optional[Path]:
        if not paths:
            return None
        try:
            return max(paths, key=lambda p: p.stat().st_mtime)
        except Exception:
            return paths[-1]

    # Clamp limit to keep responses small and predictable.
    try:
        limit = int(limit)
    except Exception:
        limit = 200
    if limit < 0:
        limit = 0
    if limit > 2000:
        limit = 2000

    # Preferred: search within configured output directory (run directories).
    if resolved_output_dir and resolved_output_dir.exists() and resolved_output_dir.is_dir():
        candidates = list(resolved_output_dir.rglob("master_analysis_results.xlsx")) + list(
            resolved_output_dir.rglob("master_analysis_results.pkl")
        )
        results_file = _pick_latest(candidates)

    # Legacy fallback: search in common locations near audio_dir.
    if not results_file and resolved_audio_dir and resolved_audio_dir.exists():
        audio_path = resolved_audio_dir
        output_dirs = [
            audio_path.parent / "output",
            audio_path.parent / "outputs",
            audio_path / "output",
            audio_path / "outputs",
        ]
        for output_dir in output_dirs:
            for candidate in [output_dir / "master_analysis_results.xlsx", output_dir / "master_analysis_results.pkl"]:
                if candidate.exists():
                    results_file = candidate
                    break
            if results_file:
                break
    
    if not results_file:
        raise HTTPException(status_code=404, detail="No results file found for this site")
    
    try:
        import pandas as pd
        import numpy as np
        import math

        from tethys_api.utils.json_helpers import json_safe_value as _json_safe_value


        suffix = results_file.suffix.lower()
        warning = None
        if limit == 0:
            df = pd.DataFrame()
        elif suffix == ".xlsx":
            df = pd.read_excel(results_file, nrows=limit)
        elif suffix == ".pkl":
            # Prefer per-site batch pickles for preview to avoid loading a huge master pickle.
            intermediate_dir = results_file.parent / "intermediate"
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
                df = pd.concat(chunks, ignore_index=True)
            else:
                # Prefer Excel for preview when intermediate pickles are unavailable.
                sibling_xlsx = results_file.parent / "master_analysis_results.xlsx"
                if sibling_xlsx.exists():
                    df = pd.read_excel(sibling_xlsx, nrows=limit)
                else:
                    # Last resort: avoid loading very large pickles for UI preview.
                    try:
                        max_preview_bytes = 256 * 1024 * 1024
                        if results_file.stat().st_size > max_preview_bytes:
                            warning = (
                                "Preview disabled for large pickle; use Excel export "
                                "or enable batch_output_format='pkl' to preview per-batch files."
                            )
                            df = pd.DataFrame()
                        else:
                            df_all = pd.read_pickle(results_file)
                            df = df_all.head(limit) if df_all is not None else pd.DataFrame()
                    except Exception:
                        df_all = pd.read_pickle(results_file)
                        df = df_all.head(limit) if df_all is not None else pd.DataFrame()
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported results format: {suffix}")
        
        return {
            "site_id": site_id,
            "site_name": site.name,
            "data": [
                {k: _json_safe_value(v) for k, v in row.items()}
                for row in df.to_dict(orient="records")
            ] if df is not None and not df.empty else [],
            "columns": list(df.columns),
            "row_count": len(df) if df is not None else 0,
            "limit": limit,
            "results_file": str(results_file),
            "warning": warning,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read results: {str(e)}")


@router.post("/results-batch")
async def get_results_batch(site_ids: List[str], limit: int = 200) -> Dict:
    """
    Get analysis results from multiple sites.
    
    Combines PREVIEW data from all sites' master results files.
    """
    all_data = []
    all_columns = set()
    results_info = []
    errors = []
    
    for site_id in site_ids:
        try:
            result = await get_site_results(site_id, limit=limit)
            # Add site_name column to each row
            for row in result["data"]:
                row["_site_name"] = result["site_name"]
                row["_site_id"] = site_id
            all_data.extend(result["data"])
            all_columns.update(result["columns"])
            results_info.append({
                "site_id": site_id,
                "site_name": result["site_name"],
                "row_count": result["row_count"]
            })
        except HTTPException as e:
            errors.append(f"{site_id}: {e.detail}")
        except Exception as e:
            errors.append(f"{site_id}: {str(e)}")
    
    return {
        "sites": results_info,
        "data": all_data,
        "columns": ["_site_name", "_site_id"] + list(all_columns),
        "total_rows": len(all_data),
        "errors": errors if errors else None
    }
