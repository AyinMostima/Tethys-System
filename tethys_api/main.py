"""
Tethys Desktop API - FastAPI Sidecar for Tauri Application

Usage:
    python -m tethys_api --port 17890
    
This API wraps the existing tethys_system core and exposes it via HTTP/WebSocket.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from tethys_api.routers import config, analysis, preview, system
from tethys_api.routers import sites, batch
from tethys_api.routers import projects, filesystem
from tethys_api.services.websocket_manager import ws_manager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(levelname)s] %(asctime)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Optional GPU monitoring with graceful fallback
# ---------------------------------------------------------------------------
class SystemMonitor:
    """Simple system resource monitor using psutil and optional pynvml."""
    
    def __init__(self):
        self._running = False
        self._task: Optional[asyncio.Task] = None
        
        # Try to import optional dependencies
        try:
            import psutil
            self._psutil = psutil
        except ImportError:
            self._psutil = None
            logger.warning("psutil not available, CPU monitoring disabled")
        
        try:
            import pynvml
            pynvml.nvmlInit()
            self._pynvml = pynvml
            self._gpu_handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            logger.info("NVIDIA GPU monitoring enabled")
        except Exception:
            self._pynvml = None
            self._gpu_handle = None
            logger.info("GPU monitoring disabled (pynvml not available or no NVIDIA GPU)")
    
    async def start_background_monitoring(self, interval: float = 2.0):
        """Start background monitoring task."""
        self._running = True
        while self._running:
            try:
                await self._broadcast_stats()
            except Exception as e:
                logger.debug(f"Monitor broadcast error: {e}")
            await asyncio.sleep(interval)
    
    async def _broadcast_stats(self):
        """Collect and broadcast system stats."""
        # CPU stats
        cpu_percent = 0.0
        memory_percent = 0.0
        if self._psutil:
            cpu_percent = self._psutil.cpu_percent(interval=None)
            mem = self._psutil.virtual_memory()
            memory_percent = mem.percent
        
        # GPU stats
        gpu_util = 0.0
        gpu_mem_used = 0.0
        gpu_mem_total = 0.0
        gpu_temp = None
        
        if self._pynvml and self._gpu_handle:
            try:
                util = self._pynvml.nvmlDeviceGetUtilizationRates(self._gpu_handle)
                gpu_util = util.gpu
                mem_info = self._pynvml.nvmlDeviceGetMemoryInfo(self._gpu_handle)
                gpu_mem_used = mem_info.used / (1024**3)  # GB
                gpu_mem_total = mem_info.total / (1024**3)  # GB
                gpu_temp = self._pynvml.nvmlDeviceGetTemperature(
                    self._gpu_handle, self._pynvml.NVML_TEMPERATURE_GPU
                )
            except Exception:
                pass
        
        # Broadcast to WebSocket clients
        await ws_manager.broadcast_gpu_stats(
            gpu_index=0,
            utilization=gpu_util,
            memory_used=gpu_mem_used,
            memory_total=gpu_mem_total,
            temperature=gpu_temp
        )
        
        # Also broadcast CPU/RAM as status
        await ws_manager.broadcast("status", {
            "cpu_percent": round(cpu_percent, 1),
            "memory_percent": round(memory_percent, 1)
        })
    
    def stop(self):
        """Stop background monitoring."""
        self._running = False
        if self._pynvml:
            try:
                self._pynvml.nvmlShutdown()
            except Exception:
                pass


# Global system monitor
system_monitor = SystemMonitor()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan: startup and shutdown hooks."""
    # Startup
    logger.info("Tethys API starting up...")
    asyncio.create_task(system_monitor.start_background_monitoring())
    yield
    # Shutdown
    logger.info("Tethys API shutting down...")
    system_monitor.stop()


app = FastAPI(
    title="Tethys Desktop API",
    description="Backend API for Tethys Soundscape Analysis Desktop Application",
    version="1.0.0",
    lifespan=lifespan
)

# CORS for local Tauri webview
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tauri webview uses tauri:// or http://localhost
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(config.router, prefix="/api/config", tags=["Configuration"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["Analysis"])
app.include_router(preview.router, prefix="/api/preview", tags=["Preview"])
app.include_router(system.router, prefix="/api/system", tags=["System"])
app.include_router(sites.router, prefix="/api/sites", tags=["Sites"])
app.include_router(batch.router, prefix="/api/batch", tags=["Batch"])
app.include_router(projects.router, prefix="/api/projects", tags=["Projects"])
app.include_router(filesystem.router, prefix="/api/filesystem", tags=["Filesystem"])


@app.websocket("/ws/status")
async def websocket_status(websocket: WebSocket):
    """
    Main WebSocket endpoint for real-time status updates.
    
    Clients can subscribe to channels: ['progress', 'gpu', 'logs', 'status']
    """
    client_id = str(id(websocket))
    await ws_manager.connect(websocket, client_id)
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("type") == "subscribe":
                channels = set(data.get("channels", []))
                await ws_manager.subscribe(client_id, channels)
                await websocket.send_json({
                    "type": "subscribed",
                    "channels": list(channels)
                })
    except WebSocketDisconnect:
        await ws_manager.disconnect(client_id)


@app.get("/health")
async def health_check():
    """Health check endpoint for sidecar startup verification."""
    return {"status": "healthy", "service": "tethys-api"}


def main():
    parser = argparse.ArgumentParser(description="Tethys Desktop API")
    parser.add_argument("--port", type=int, default=17890, help="Port to run on")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host to bind to")
    args = parser.parse_args()
    
    logger.info(f"Starting Tethys API on {args.host}:{args.port}")
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="info",
        access_log=False  # Reduce noise for desktop app
    )


if __name__ == "__main__":
    main()
