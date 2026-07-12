"""
Configuration API Router

Handles configuration schema retrieval, validation, and preset management.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from ..services.preset_service import preset_service
from ..services.project_service import project_service

router = APIRouter()

# Path to default configs
PROJECT_ROOT = Path(__file__).parent.parent.parent
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "defaultconfig"
EXAMPLES_CONFIG = PROJECT_ROOT / "examples" / "config.json"


class ConfigValidationRequest(BaseModel):
    """Request body for configuration validation."""
    config: Dict[str, Any]


class ConfigDiffRequest(BaseModel):
    """Request body for configuration diff."""
    base: Dict[str, Any]
    compare: Dict[str, Any]


class ConfigDiffResponse(BaseModel):
    """Response for configuration diff."""
    added: Dict[str, Any]
    removed: Dict[str, Any]
    changed: Dict[str, Any]


class PresetSaveRequest(BaseModel):
    """Request body for saving a preset."""
    display_name: str
    description: str
    config: Dict[str, Any]
    category: str  # 'user' or 'project'


@router.get("/schema")
async def get_config_schema() -> Dict[str, Any]:
    """
    Get the JSON Schema for the Tethys configuration.
    
    This schema can be used to dynamically generate configuration forms
    in the frontend.
    """
    try:
        if EXAMPLES_CONFIG.exists():
            with open(EXAMPLES_CONFIG, 'r', encoding='utf-8') as f:
                example_config = json.load(f)
            
            return {
                "type": "object",
                "properties": _generate_schema_from_config(example_config),
                "example": example_config
            }
        else:
            raise HTTPException(status_code=404, detail="Example config not found")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/presets")
async def list_presets(
    project_id: Optional[str] = Query(None, description="Project ID for project-specific presets")
) -> List[Dict[str, Any]]:
    """
    List all available preset configurations.
    
    Returns presets from three sources (in priority order):
    1. Project presets (if project_id provided)
    2. User presets (global user-defined)
    3. System presets (default, read-only)
    
    Presets with same name are shadowed by higher priority sources.
    """
    project_dir = None
    if project_id:
        project = project_service.get(project_id)
        if project:
            project_dir = project.project_dir
    
    return preset_service.list_presets(project_id=project_id, project_dir=project_dir)


@router.get("/presets/{preset_name}")
async def get_preset(
    preset_name: str,
    project_id: Optional[str] = Query(None, description="Project ID for priority search")
) -> Dict[str, Any]:
    """
    Get a specific preset configuration by name.
    
    Searches in priority order: project -> user -> system
    """
    project_dir = None
    if project_id:
        project = project_service.get(project_id)
        if project:
            project_dir = project.project_dir
    
    preset = preset_service.get_preset(preset_name, project_id=project_id, project_dir=project_dir)
    
    if not preset:
        raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' not found")
    
    return preset


@router.post("/presets/{preset_name}")
async def save_preset(
    preset_name: str,
    data: PresetSaveRequest,
    project_id: Optional[str] = Query(None, description="Project ID for project presets")
) -> Dict[str, Any]:
    """
    Save a new preset or update existing preset.
    
    - category: 'user' (global) or 'project' (project-specific)
    - project_id: Required for category='project'
    """
    if data.category not in ['user', 'project']:
        raise HTTPException(status_code=400, detail="Category must be 'user' or 'project'")
    
    project_dir = None
    if data.category == 'project':
        if not project_id:
            raise HTTPException(status_code=400, detail="project_id is required for project presets")
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
        project_dir = project.project_dir
    
    # Check if overwriting system preset
    existing = preset_service.get_preset(preset_name, project_id=project_id, project_dir=project_dir)
    if existing and existing['category'] == 'system':
        raise HTTPException(status_code=403, detail=f"Cannot overwrite system preset '{preset_name}'")
    
    try:
        result = preset_service.save_preset(
            preset_name=preset_name,
            config=data.config,
            display_name=data.display_name,
            description=data.description,
            project_id=project_id,
            project_dir=project_dir,
            category=data.category
        )
        return {**result, 'message': f"Preset '{preset_name}' saved successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/presets/{preset_name}")
async def delete_preset(
    preset_name: str,
    category: str = Query(..., description="'user' or 'project'"),
    project_id: Optional[str] = Query(None, description="Project ID for project presets")
) -> Dict[str, Any]:
    """
    Delete a user or project preset.
    
    System presets cannot be deleted.
    """
    project_dir = None
    if category == 'project':
        if not project_id:
            raise HTTPException(status_code=400, detail="project_id is required for project presets")
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
        project_dir = project.project_dir
    
    # Check preset exists and is not system
    existing = preset_service.get_preset(preset_name, project_id=project_id, project_dir=project_dir)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Preset '{preset_name}' not found")
    if existing['category'] == 'system':
        raise HTTPException(status_code=403, detail=f"Cannot delete system preset '{preset_name}'")
    
    deleted = preset_service.delete_preset(preset_name=preset_name, category=category, project_dir=project_dir)
    
    if deleted:
        return {"message": f"Preset '{preset_name}' deleted successfully"}
    else:
        raise HTTPException(status_code=500, detail=f"Failed to delete preset '{preset_name}'")


@router.post("/validate")
async def validate_config(request: ConfigValidationRequest) -> Dict[str, Any]:
    """
    Validate a configuration JSON.
    
    Returns validation status and any errors found.
    """
    errors = []
    warnings = []
    
    config = request.config
    
    # Basic structure validation
    if "input" not in config:
        errors.append("Missing 'input' section")
    if "global" not in config:
        errors.append("Missing 'global' section")
    if "analyzer" not in config:
        errors.append("Missing 'analyzer' section")
    
    # Validate analyzer section
    if "analyzer" in config:
        for analyzer_name, analyzer_config in config["analyzer"].items():
            if isinstance(analyzer_config, dict):
                if "enabled" not in analyzer_config:
                    warnings.append(f"Analyzer '{analyzer_name}' missing 'enabled' field")
    
    # Validate global section
    if "global" in config:
        global_cfg = config["global"]
        if "batch_size" in global_cfg:
            if not isinstance(global_cfg["batch_size"], int) or global_cfg["batch_size"] < 1:
                errors.append("batch_size must be a positive integer")
    
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    }


@router.post("/diff")
async def diff_configs(request: ConfigDiffRequest) -> ConfigDiffResponse:
    """
    Compare two configurations and return the differences.
    """
    added = {}
    removed = {}
    changed = {}
    
    _compare_dicts(request.base, request.compare, "", added, removed, changed)
    
    return ConfigDiffResponse(added=added, removed=removed, changed=changed)


def _generate_schema_from_config(config: dict, path: str = "") -> Dict[str, Any]:
    """Generate a simple JSON schema from a config example."""
    schema = {}
    
    for key, value in config.items():
        full_path = f"{path}.{key}" if path else key
        
        if isinstance(value, dict):
            schema[key] = {
                "type": "object",
                "properties": _generate_schema_from_config(value, full_path)
            }
        elif isinstance(value, bool):
            schema[key] = {"type": "boolean", "default": value}
        elif isinstance(value, int):
            schema[key] = {"type": "integer", "default": value}
        elif isinstance(value, float):
            schema[key] = {"type": "number", "default": value}
        elif isinstance(value, str):
            schema[key] = {"type": "string", "default": value}
        elif isinstance(value, list):
            schema[key] = {"type": "array", "default": value}
        elif value is None:
            schema[key] = {"type": "null", "default": None}
    
    return schema


def _get_preset_description(preset_name: str) -> str:
    """Get a human-readable description for a preset."""
    descriptions = {
        "soundscape_research": "Optimized for H-T framework publication with balanced settings",
        "bird_diversity": "High-sensitivity bird species identification",
        "publication_ready": "Balanced settings for final manuscript runs",
        "sensitivity_analysis": "Configured for global and scenario-driven sensitivity analysis",
        "ht_validation": "Focused on verifying H-T orthogonality claims",
        "full_feature": "All analyzers enabled with comprehensive output"
    }
    return descriptions.get(preset_name, f"Configuration preset: {preset_name}")


def _count_enabled_analyzers(config: dict) -> int:
    """Count the number of enabled analyzers in a config."""
    count = 0
    if "analyzer" in config:
        for analyzer_config in config["analyzer"].values():
            if isinstance(analyzer_config, dict) and analyzer_config.get("enabled", False):
                count += 1
    return count


def _compare_dicts(
    base: dict, 
    compare: dict, 
    path: str, 
    added: dict, 
    removed: dict, 
    changed: dict
):
    """Recursively compare two dictionaries."""
    all_keys = set(base.keys()) | set(compare.keys())
    
    for key in all_keys:
        current_path = f"{path}.{key}" if path else key
        
        if key not in base:
            added[current_path] = compare[key]
        elif key not in compare:
            removed[current_path] = base[key]
        elif base[key] != compare[key]:
            if isinstance(base[key], dict) and isinstance(compare[key], dict):
                _compare_dicts(base[key], compare[key], current_path, added, removed, changed)
            else:
                changed[current_path] = {"from": base[key], "to": compare[key]}


@router.get("/browse-folder")
async def browse_folder(title: str = "Select Folder") -> Dict[str, Any]:
    """
    Open a native folder picker dialog.
    
    Uses tkinter's askdirectory for cross-platform folder selection.
    Returns the selected folder path or empty string if cancelled.
    """
    import threading
    result = {"path": ""}
    
    def pick_folder():
        try:
            import tkinter as tk
            from tkinter import filedialog
            
            # Create hidden root window
            root = tk.Tk()
            root.withdraw()
            root.attributes('-topmost', True)
            
            # Open folder selection dialog
            folder_path = filedialog.askdirectory(
                title=title,
                mustexist=True
            )
            
            result["path"] = folder_path if folder_path else ""
            root.destroy()
        except Exception as e:
            result["error"] = str(e)
    
    # Run in thread to avoid blocking
    thread = threading.Thread(target=pick_folder)
    thread.start()
    thread.join(timeout=60)  # 60 second timeout
    
    return result

