"""
Project Model

Defines the data structures for Tethys projects, which bundle audio directories,
output paths, and configuration into a manageable unit.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    """Request body for creating a new project."""
    name: str = Field(..., min_length=1, max_length=100, description="Project name")
    project_dir: str = Field(..., description="Path to the project root directory (metadata/presets)")
    audio_dir: Optional[str] = Field(default=None, description="Path to audio input directory (optional)")
    output_dir: Optional[str] = Field(default=None, description="Path to output (results) directory (optional)")
    config: Optional[Dict[str, Any]] = Field(default=None, description="Initial configuration (optional)")
    preset_base: Optional[str] = Field(default=None, description="Preset used as base config")


class ProjectUpdate(BaseModel):
    """Request body for updating a project."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    project_dir: Optional[str] = None
    audio_dir: Optional[str] = None
    output_dir: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    preset_base: Optional[str] = None


class Project(BaseModel):
    """Complete project representation."""
    id: str = Field(..., description="Unique project identifier")
    name: str = Field(..., description="Project name")
    project_dir: str = Field(..., description="Path to the project root directory")
    audio_dir: Optional[str] = Field(default=None, description="Primary audio directory")
    output_dir: str = Field(..., description="Path to output (results) directory")
    audio_sources: List[str] = Field(default_factory=list, description="List of audio source directories")
    config: Dict[str, Any] = Field(default_factory=dict, description="Project configuration")
    preset_base: Optional[str] = Field(default=None, description="Preset used as base config")
    created_at: str = Field(..., description="ISO format creation timestamp")
    updated_at: str = Field(..., description="ISO format last update timestamp")
    
    # Computed fields (not stored)
    audio_file_count: Optional[int] = Field(default=None, description="Number of audio files found")
    has_results: Optional[bool] = Field(default=None, description="Whether results exist")
    site_count: Optional[int] = Field(default=None, description="Number of sampling sites")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "proj_abc123",
                "name": "Forest Dawn Chorus Study",
                "project_dir": "C:/Projects/Forest_Study",
                "audio_dir": "D:/data/forest_recordings",
                "output_dir": "C:/results/forest_study",
                "config": {"analyzer": {"acoustic": {"enabled": True}}},
                "preset_base": "soundscape_research",
                "created_at": "2026-01-14T10:00:00",
                "updated_at": "2026-01-14T12:30:00",
                "audio_file_count": 150,
                "has_results": False
            }
        }


class ProjectSummary(BaseModel):
    """Lightweight project summary for listing."""
    id: str
    name: str
    project_dir: str
    audio_dir: Optional[str] = None
    output_dir: str
    audio_sources: List[str] = []
    preset_base: Optional[str] = None
    created_at: str
    updated_at: str
    audio_file_count: Optional[int] = None
    has_results: Optional[bool] = None
    site_count: Optional[int] = None
