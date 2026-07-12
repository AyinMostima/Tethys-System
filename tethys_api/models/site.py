"""
Pydantic models for sampling sites.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
import uuid


class SiteCreate(BaseModel):
    """Request to create a new sampling site."""
    name: str = Field(..., min_length=1, max_length=100)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    description: Optional[str] = None
    audio_dir: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    site_config: Dict[str, Any] = Field(default_factory=dict, description="Site-specific config overrides")
    preset_base: Optional[str] = Field(None, description="Preset config name for this site")


class SiteUpdate(BaseModel):
    """Request to update a sampling site."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    description: Optional[str] = None
    audio_dir: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    site_config: Optional[Dict[str, Any]] = None
    preset_base: Optional[str] = None


class Site(BaseModel):
    """Sampling site model with project association."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    project_id: Optional[str] = Field(None, description="Associated project ID")
    latitude: float
    longitude: float
    description: Optional[str] = None
    
    # Directory structure (relative to project_dir when project_id is set)
    site_dir: Optional[str] = Field(None, description="Site directory relative to project root, e.g. sites/site_name/")
    audio_dir: Optional[str] = None
    output_dir: Optional[str] = Field(None, description="Output directory for checkpoints and results")
    
    status: str = Field("pending", description="Site status: pending, ready, processing, error")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    site_config: Dict[str, Any] = Field(default_factory=dict, description="Site-specific config overrides")
    preset_base: Optional[str] = Field(None, description="Preset config name for this site")
    file_count: int = 0
    last_analysis: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    def update(self, data: SiteUpdate) -> "Site":
        """Update site with provided data."""
        update_dict = data.model_dump(exclude_unset=True)
        for key, value in update_dict.items():
            setattr(self, key, value)
        self.updated_at = datetime.now()
        return self


class SiteListResponse(BaseModel):
    """Response for listing sites."""
    sites: List[Site]
    total: int
