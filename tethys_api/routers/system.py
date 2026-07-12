"""
System API Router

Provides system status, GPU monitoring, and capability information.
"""
from __future__ import annotations

import platform
import sys
from typing import Any

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str]:
    """
    Health check endpoint.
    """
    return {
        "status": "healthy",
        "service": "tethys-api"
    }


@router.get("/gpu")
async def get_gpu_status() -> dict[str, Any]:
    """
    Get current GPU/CUDA status.
    
    Uses pynvml if available, otherwise returns CPU-only status.
    """
    try:
        import pynvml
        pynvml.nvmlInit()
        
        device_count = pynvml.nvmlDeviceGetCount()
        
        if device_count == 0:
            pynvml.nvmlShutdown()
            return _get_cpu_only_status()
        
        # Get first GPU info
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        name = pynvml.nvmlDeviceGetName(handle)
        if isinstance(name, bytes):
            name = name.decode('utf-8')
        
        memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
        utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)
        
        try:
            temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
        except Exception:
            temp = None
        
        pynvml.nvmlShutdown()
        
        return {
            "cuda_available": True,
            "device_count": device_count,
            "device_name": name,
            "vram_total_mb": memory.total // (1024 * 1024),
            "vram_used_mb": memory.used // (1024 * 1024),
            "vram_free_mb": memory.free // (1024 * 1024),
            "utilization_percent": utilization.gpu,
            "memory_utilization_percent": utilization.memory,
            "temperature_celsius": temp
        }
        
    except ImportError:
        return _get_cpu_only_status(reason="pynvml not installed")
    except Exception as e:
        return _get_cpu_only_status(reason=str(e))


@router.get("/capabilities")
async def get_capabilities() -> dict[str, Any]:
    """
    Get available analyzers and system capabilities.
    """
    analyzers = []
    
    # Check available analyzers
    analyzer_checks = [
        ("acoustic", "tethys_system.analyzer.acoustic", "AcousticAnalyzer"),
        ("yamnet", "tethys_system.analyzer.yamnet", "YAMNetAnalyzer"),
        ("birdnet", "tethys_system.analyzer.birdnet", "BirdNetAnalyzer"),
        ("chord", "tethys_system.analyzer.chord", "ChordAnalyzer"),
        ("musical", "tethys_system.analyzer.musical", "MusicalAnalyzer"),
        ("dissonance", "tethys_system.analyzer.dissonance", "DissonanceAnalyzer"),
        ("tempo", "tethys_system.analyzer.tempo", "TempoAnalyzer"),
        ("harmonic_topology", "tethys_system.analyzer.harmonic_topology_analyzer", "HarmonicTopologyAnalyzer"),
        ("eventfulness", "tethys_system.analyzer.eventfulness_analyzer", "EventfulnessAnalyzer"),
        ("tonnetz", "tethys_system.analyzer.tonnetz", "TonnetzAnalyzer"),
        ("segmented", "tethys_system.analyzer.segmented", "SegmentedAnalyzer"),
    ]
    
    for name, module_path, class_name in analyzer_checks:
        try:
            module = __import__(module_path, fromlist=[class_name])
            getattr(module, class_name)
            analyzers.append({
                "name": name,
                "available": True,
                "module": module_path
            })
        except Exception as e:
            analyzers.append({
                "name": name,
                "available": False,
                "error": str(e)
            })
    
    # Check for sensitivity analysis
    sensitivity_available = False
    try:
        from tethys_system.analysis import sensitivity_runner
        sensitivity_available = True
    except Exception:
        pass
    
    return {
        "analyzers": analyzers,
        "sensitivity_analysis": sensitivity_available,
        "python_version": sys.version,
        "platform": platform.platform()
    }


@router.get("/info")
async def get_system_info() -> dict[str, Any]:
    """
    Get general system information.
    """
    import psutil
    
    # CPU info
    cpu_percent = psutil.cpu_percent(interval=0.1)
    cpu_count = psutil.cpu_count()
    
    # Memory info
    memory = psutil.virtual_memory()
    
    return {
        "platform": platform.platform(),
        "python_version": sys.version,
        "cpu": {
            "percent": cpu_percent,
            "count": cpu_count
        },
        "memory": {
            "total_gb": round(memory.total / (1024 ** 3), 2),
            "available_gb": round(memory.available / (1024 ** 3), 2),
            "percent_used": memory.percent
        }
    }


def _get_cpu_only_status(reason: str = "") -> dict[str, Any]:
    """Return CPU-only status when GPU is not available."""
    return {
        "cuda_available": False,
        "device_count": 0,
        "device_name": "CPU Only",
        "vram_total_mb": 0,
        "vram_used_mb": 0,
        "vram_free_mb": 0,
        "utilization_percent": 0,
        "memory_utilization_percent": 0,
        "temperature_celsius": None,
        "note": reason if reason else "No CUDA GPU detected"
    }
