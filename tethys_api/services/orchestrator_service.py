"""
Orchestrator service for managing analysis jobs.
Integrates with tethys_system.pipeline.orchestrator for actual execution.
"""
import asyncio
import uuid
import json
import os
import threading
from pathlib import Path
from typing import Dict, Optional, Any
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import logging

from ..models.job import Job, JobStatus, JobProgress, JobResult
from .websocket_manager import ws_manager

logger = logging.getLogger(__name__)

# Thread pool for running blocking analysis tasks.
# Configurable via TETHYS_MAX_WORKERS env var (default: 2).
# For multi-site batches, increase this to match available CPU cores.
_max_workers = int(os.environ.get("TETHYS_MAX_WORKERS", "2"))
_executor = ThreadPoolExecutor(max_workers=_max_workers, thread_name_prefix="tethys_analysis")

# Lock to serialize set_config_path + Orchestrator creation across threads.
# Prevents a race condition where concurrent jobs overwrite the global config.
_config_lock = threading.Lock()


class OrchestratorService:
    """
    Service for managing analysis jobs.
    
    Features:
    - Start/pause/resume/cancel analysis jobs
    - Track job progress and status
    - Integrate with tethys_system Orchestrator
    - WebSocket progress broadcasting
    """
    
    def __init__(self):
        self._jobs: Dict[str, Job] = {}
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._cancel_flags: Dict[str, threading.Event] = {}
        self._lock = asyncio.Lock()
    
    async def create_job(
        self,
        config: Dict[str, Any],
        input_dir: str,
        output_dir: str
    ) -> Job:
        """Create a new analysis job."""
        job_id = str(uuid.uuid4())[:8]
        
        job = Job(
            id=job_id,
            status=JobStatus.PENDING,
            config=config,
            input_dir=input_dir,
            output_dir=output_dir
        )
        
        async with self._lock:
            self._jobs[job_id] = job
        
        logger.info(f"Created job {job_id}")
        return job
    
    async def start_job(self, job_id: str) -> bool:
        """Start executing an analysis job."""
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            if job.status not in [JobStatus.PENDING, JobStatus.PAUSED]:
                return False
            
            job.status = JobStatus.RUNNING
            job.started_at = datetime.now()
            self._cancel_flags[job_id] = threading.Event()
        
        # Run analysis in background
        task = asyncio.create_task(self._run_analysis(job_id))
        self._running_tasks[job_id] = task
        
        await ws_manager.broadcast_status("job_started", {"job_id": job_id})
        logger.info(f"Started job {job_id}")
        return True
    
    async def _run_analysis(self, job_id: str) -> None:
        """Execute the analysis job in a background thread."""
        job = self._jobs.get(job_id)
        if not job:
            return
        
        cancel_flag = self._cancel_flags.get(job_id)
        
        try:
            # Run blocking orchestrator in thread pool
            run_loop = asyncio.get_running_loop()
            await run_loop.run_in_executor(
                _executor,
                self._execute_orchestrator,
                job,
                cancel_flag,
                run_loop,
            )
            
            if cancel_flag and cancel_flag.is_set():
                job.status = JobStatus.CANCELLED
            else:
                job.status = JobStatus.COMPLETED
                job.completed_at = datetime.now()
            
        except Exception as e:
            logger.error(f"Job {job_id} failed: {e}")
            job.status = JobStatus.FAILED
            job.error_message = str(e)
            job.completed_at = datetime.now()
        
        # Broadcast completion
        await ws_manager.broadcast_progress(
            job_id=job_id,
            current_file=job.progress.total_files,
            total_files=job.progress.total_files,
            current_batch=job.progress.total_batches,
            total_batches=job.progress.total_batches,
            status=job.status.value
        )
        
        # Cleanup
        async with self._lock:
            self._running_tasks.pop(job_id, None)
            self._cancel_flags.pop(job_id, None)
    
    def _execute_orchestrator(self, job: Job, cancel_flag: threading.Event, run_loop: asyncio.AbstractEventLoop) -> None:
        """
        Execute tethys_system Orchestrator (blocking).
        This runs in a separate thread.
        """
        try:
            from tethys_system.pipeline.orchestrator import Orchestrator
            from tethys_system.utils.config import set_config_path, get_config
            import tempfile
            
            # Write config to temp file
            with tempfile.NamedTemporaryFile(
                mode='w',
                suffix='.json',
                delete=False,
                encoding='utf-8'
            ) as f:
                json.dump(job.config, f)
                config_path = f.name
            
            try:
                # CRITICAL: Serialize config setting + orchestrator creation.
                # set_config_path writes to a module-level global, so concurrent
                # calls would overwrite each other's config.
                with _config_lock:
                    set_config_path(config_path)
                    # Create orchestrator while config is still set to our path
                    orchestrator = Orchestrator(
                        job.input_dir,
                        job.output_dir
                    )
                
                # Count files
                input_path = Path(job.input_dir)
                ext = job.config.get("input", {}).get("file_extension", ".wav")
                audio_files = list(input_path.glob(f"*{ext}"))
                total_files = len(audio_files)
                
                job.progress.total_files = total_files
                batch_size = job.config.get("global", {}).get("batch_size", 8)
                job.progress.total_batches = (total_files + batch_size - 1) // batch_size
                
                # Create progress callback that will be called from the orchestrator
                def progress_callback(current_file, total_files, filename, batch_num, total_batches):
                    # Update job progress
                    job.progress.current_file = current_file
                    job.progress.total_files = total_files
                    job.progress.current_batch = batch_num
                    job.progress.total_batches = total_batches
                    job.progress.percentage = (current_file / total_files * 100) if total_files > 0 else 0
                    job.progress.current_filename = filename
                    
                    # Use asyncio to schedule WebSocket broadcast from sync thread
                    try:
                        asyncio.run_coroutine_threadsafe(
                            ws_manager.broadcast_progress(
                                job_id=job.id,
                                current_file=current_file,
                                total_files=total_files,
                                current_batch=batch_num,
                                total_batches=total_batches,
                                current_filename=filename,
                                status="running",
                            ),
                            run_loop,
                        )
                    except Exception:
                        # WebSocket is best-effort; polling remains the primary mechanism.
                        pass
                
                # Run orchestrator with progress callback
                run_result = orchestrator.run(progress_callback=progress_callback, stop_event=cancel_flag)
                
                # Prefer the run-specific output dir generated by the orchestrator.
                # The orchestrator builds: <base_output>/<project>/<site>/runs/<run_timestamp>/...
                run_output_dir = str(getattr(orchestrator, "output_dir", job.output_dir))
                job.output_dir = run_output_dir

                # Choose a master file that actually exists on disk.
                # Prefer the pickle for full-fidelity results and faster/safer reads.
                master_xlsx = Path(run_output_dir) / "master_analysis_results.xlsx"
                master_pkl = Path(run_output_dir) / "master_analysis_results.pkl"
                if master_pkl.exists():
                    master_file = str(master_pkl)
                elif master_xlsx.exists():
                    master_file = str(master_xlsx)
                else:
                    master_file = str(master_pkl)

                # Set result
                job.result = JobResult(
                    output_dir=run_output_dir,
                    files_processed=total_files,
                    master_file=master_file
                )
                job.progress.current_file = int(run_result.get("processed", total_files)) if isinstance(run_result, dict) else total_files
                job.progress.total_files = total_files
                job.progress.percentage = 100.0 if total_files > 0 else 0.0
                
            finally:
                # Cleanup temp config file
                Path(config_path).unlink(missing_ok=True)
                
        except ImportError as e:
            logger.error(f"Failed to import tethys_system: {e}")
            raise RuntimeError(f"tethys_system not available: {e}")
    
    async def cancel_job(self, job_id: str) -> bool:
        """Cancel a running job."""
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status != JobStatus.RUNNING:
                return False
            
            # Set cancel flag
            cancel_flag = self._cancel_flags.get(job_id)
            if cancel_flag:
                cancel_flag.set()
            
            job.status = JobStatus.CANCELLED
        
        logger.info(f"Cancelled job {job_id}")
        await ws_manager.broadcast_status("job_cancelled", {"job_id": job_id})
        return True
    
    async def get_job(self, job_id: str) -> Optional[Job]:
        """Get job by ID."""
        return self._jobs.get(job_id)
    
    async def list_jobs(self) -> list[Job]:
        """List all jobs."""
        return list(self._jobs.values())
    
    async def delete_job(self, job_id: str) -> bool:
        """Delete a job (must be completed/cancelled/failed)."""
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            if job.status == JobStatus.RUNNING:
                return False
            del self._jobs[job_id]
        return True
    
    async def get_job_logs(self, job_id: str, limit: int = 100) -> list[str]:
        """Get recent logs for a job."""
        job = self._jobs.get(job_id)
        if not job:
            return []
        return job.logs[-limit:]


# Global orchestrator service instance
orchestrator_service = OrchestratorService()
