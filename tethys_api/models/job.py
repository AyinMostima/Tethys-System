"""
Pydantic models for analysis jobs.
"""
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    """Analysis job status enumeration."""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobProgress(BaseModel):
    """Progress information for an analysis job."""
    current_file: int = 0
    total_files: int = 0
    current_batch: int = 0
    total_batches: int = 0
    percentage: float = 0.0
    current_filename: Optional[str] = None
    elapsed_seconds: float = 0.0
    estimated_remaining_seconds: Optional[float] = None


class JobResult(BaseModel):
    """Result summary for a completed job."""
    output_dir: str
    files_processed: int = 0
    files_failed: int = 0
    master_file: Optional[str] = None
    summary: Optional[Dict[str, Any]] = None


class Job(BaseModel):
    """Analysis job model."""
    id: str = Field(..., description="Unique job identifier")
    status: JobStatus = JobStatus.PENDING
    config: Dict[str, Any] = Field(default_factory=dict)
    input_dir: str = ""
    output_dir: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    progress: JobProgress = Field(default_factory=JobProgress)
    result: Optional[JobResult] = None
    error_message: Optional[str] = None
    logs: List[str] = Field(default_factory=list)

    class Config:
        use_enum_values = True


class JobCreateRequest(BaseModel):
    """Request to create a new analysis job."""
    config: Dict[str, Any]
    input_dir: str
    output_dir: str


class JobStatusResponse(BaseModel):
    """Response for job status query."""
    id: str
    status: JobStatus
    progress: JobProgress
    error_message: Optional[str] = None

    class Config:
        use_enum_values = True
