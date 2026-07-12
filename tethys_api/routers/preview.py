"""
Preview API Router

Provides quick preview functionality for audio analysis.
Generates spectrograms, H-T metric previews, and parameter visualizations.
"""
from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any, Optional, Dict

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel

router = APIRouter()


class SpectrogramRequest(BaseModel):
    """Request body for spectrogram generation."""
    audio_path: str
    n_fft: int = 2048
    hop_length: int = 512
    duration_sec: float = 10.0  # Only analyze first N seconds for preview


class HTMetricsRequest(BaseModel):
    """Request body for quick H-T metrics preview."""
    audio_path: str
    duration_sec: float = 10.0
    config: Optional[Dict[str, Any]] = None


class STFTDemoRequest(BaseModel):
    """Request body for STFT window visualization."""
    n_fft: int = 2048
    window: str = "hann"


class SpectrogramResponse(BaseModel):
    """Response containing spectrogram image."""
    image_base64: str
    format: str
    sample_rate: int
    duration_sec: float


class HTMetricsResponse(BaseModel):
    """Response containing H-T metrics preview."""
    h_metrics: Dict[str, float]
    t_metrics: Dict[str, float]
    duration_sec: float


@router.post("/spectrogram")
async def generate_spectrogram(request: SpectrogramRequest) -> SpectrogramResponse:
    """
    Generate a spectrogram preview for an audio file.
    
    Only processes the first few seconds for quick preview.
    Returns a base64-encoded PNG image.
    """
    audio_path = Path(request.audio_path)
    
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail=f"Audio file not found: {request.audio_path}")
    
    try:
        import librosa
        import librosa.display
        import matplotlib
        matplotlib.use('Agg')  # Non-interactive backend
        import matplotlib.pyplot as plt
        import numpy as np
        
        # Load audio (first N seconds only)
        y, sr = librosa.load(
            str(audio_path), 
            sr=None, 
            duration=request.duration_sec
        )
        
        # Compute spectrogram
        S = librosa.feature.melspectrogram(
            y=y, 
            sr=sr, 
            n_fft=request.n_fft,
            hop_length=request.hop_length
        )
        S_db = librosa.power_to_db(S, ref=np.max)
        
        # Create figure
        fig, ax = plt.subplots(figsize=(10, 4))
        fig.patch.set_facecolor('#0f172a')
        ax.set_facecolor('#0f172a')
        
        # Plot spectrogram with Deep Ocean colormap
        img = librosa.display.specshow(
            S_db, 
            x_axis='time', 
            y_axis='mel',
            sr=sr,
            hop_length=request.hop_length,
            ax=ax,
            cmap='viridis'
        )
        
        # Style for Dark theme
        ax.tick_params(colors='#94a3b8')
        ax.xaxis.label.set_color('#94a3b8')
        ax.yaxis.label.set_color('#94a3b8')
        for spine in ax.spines.values():
            spine.set_color('#334155')
        
        # Add colorbar
        cbar = fig.colorbar(img, ax=ax, format='%+2.0f dB')
        cbar.ax.yaxis.set_tick_params(color='#94a3b8')
        cbar.outline.set_edgecolor('#334155')
        plt.setp(plt.getp(cbar.ax.axes, 'yticklabels'), color='#94a3b8')
        
        plt.tight_layout()
        
        # Save to buffer
        buf = io.BytesIO()
        plt.savefig(buf, format='png', facecolor=fig.get_facecolor(), dpi=100)
        buf.seek(0)
        plt.close(fig)
        
        # Encode to base64
        image_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
        
        return SpectrogramResponse(
            image_base64=image_base64,
            format="png",
            sample_rate=sr,
            duration_sec=len(y) / sr
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating spectrogram: {str(e)}")


@router.post("/ht-metrics")
async def preview_ht_metrics(request: HTMetricsRequest) -> HTMetricsResponse:
    """
    Quick preview of H-T metrics for an audio file.

    Uses the real Fourier Balance (Quinn 2006, Lewin 2001) scalar_forces()
    for H metrics, and the real spectral flux novelty for T metrics.
    Only processes the first few seconds for quick preview.
    """
    audio_path = Path(request.audio_path)

    if not audio_path.exists():
        raise HTTPException(status_code=404, detail=f"Audio file not found: {request.audio_path}")

    try:
        import librosa
        import numpy as np

        # Load audio (first N seconds only for preview)
        y, sr = librosa.load(
            str(audio_path),
            sr=None,
            duration=request.duration_sec
        )
        duration = len(y) / sr

        # --- H metrics: real Fourier Balance ---
        # Reference: Quinn (2006), Lewin (2001)
        # F(N, b) = |sum_{k=0}^{N-1} c_k * exp(2*pi*i*k*b/N)|
        # where c_k is the chroma energy for pitch class k.
        h_metrics: Dict[str, float] = {}
        try:
            from tethys_system.core.fourier_balance import scalar_forces
            from tethys_system.core.chroma_backend import compute_chroma

            # Compute chroma using the same backend the full analyzer uses
            chroma = compute_chroma(y, sr)
            # Average across all frames to get a single pitch-class distribution
            chroma_mean = np.mean(chroma, axis=1).astype(float)
            # scalar_forces returns dict {b: force_value} for 12-TET
            forces = scalar_forces(chroma_mean, n=12)
            for b, val in forces.items():
                h_metrics[f"F12_{b}_raw"] = float(val)
            # H_delta = F(12,5) - F(12,4), normalized by max(F12_5, F12_4)
            f5 = forces.get(5, 0.0)
            f4 = forces.get(4, 0.0)
            denom = max(abs(f5), abs(f4), 1e-12)
            h_metrics["H_delta_normalized"] = float((f5 - f4) / denom)
        except ImportError:
            # Fallback: if core module unavailable, return empty with warning
            h_metrics = {"_warning": -1.0}

        # --- T metrics: real spectral flux novelty ---
        # Reference: Spectral flux onset detection (Boeck et al.)
        t_metrics: Dict[str, float] = {}
        try:
            from tethys_system.core.temporal_event import event_density, novelty_energy

            t_density = event_density(y, sr)
            t_novelty = novelty_energy(y, sr)
            t_metrics["T_event_density"] = float(t_density)
            t_metrics["T_novelty_mean"] = float(t_novelty.get("mean", 0.0)) if isinstance(t_novelty, dict) else float(t_novelty)
        except ImportError:
            # Fallback: use librosa onset detection
            onset_env = librosa.onset.onset_strength(y=y, sr=sr)
            peaks = librosa.util.peak_pick(
                onset_env,
                pre_max=3, post_max=3,
                pre_avg=3, post_avg=5,
                delta=0.5, wait=10
            )
            t_metrics["T_event_density"] = float(len(peaks) / duration) if duration > 0 else 0.0
            t_metrics["T_peak_count"] = int(len(peaks))
            t_metrics["T_novelty_mean"] = float(np.mean(onset_env))
            t_metrics["T_novelty_std"] = float(np.std(onset_env))

        return HTMetricsResponse(
            h_metrics=h_metrics,
            t_metrics=t_metrics,
            duration_sec=duration
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error computing H-T metrics: {str(e)}")


@router.post("/stft-demo")
async def stft_window_demo(request: STFTDemoRequest) -> Dict[str, Any]:
    """
    Generate a visualization of STFT window effect.
    
    Returns window shape and frequency resolution information
    for the parameter playground.
    """
    try:
        from scipy import signal
        import numpy as np
        
        # Get window function
        window_functions = {
            "hann": signal.windows.hann,
            "hamming": signal.windows.hamming,
            "blackman": signal.windows.blackman,
            "bartlett": signal.windows.bartlett,
            "boxcar": signal.windows.boxcar
        }
        
        if request.window not in window_functions:
            raise HTTPException(
                status_code=400, 
                detail=f"Unknown window: {request.window}. Available: {list(window_functions.keys())}"
            )
        
        # Generate window
        w = window_functions[request.window](request.n_fft)
        
        # Calculate frequency resolution (assuming 22050 Hz sample rate)
        sr = 22050
        freq_resolution = sr / request.n_fft
        num_bins = request.n_fft // 2 + 1
        
        return {
            "window_name": request.window,
            "n_fft": request.n_fft,
            "window_samples": w.tolist()[:100],  # First 100 samples for visualization
            "frequency_resolution_hz": round(freq_resolution, 2),
            "num_frequency_bins": num_bins,
            "time_resolution_ms": round(1000 * request.n_fft / sr, 2),
            "main_lobe_width": _get_main_lobe_width(request.window),
            "sidelobe_attenuation_db": _get_sidelobe_attenuation(request.window)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating STFT demo: {str(e)}")


def _get_main_lobe_width(window: str) -> str:
    """Get approximate main lobe width for common windows."""
    widths = {
        "hann": "4 bins",
        "hamming": "4 bins",
        "blackman": "6 bins",
        "bartlett": "4 bins",
        "boxcar": "2 bins"
    }
    return widths.get(window, "unknown")


def _get_sidelobe_attenuation(window: str) -> float:
    """Get approximate sidelobe attenuation for common windows."""
    attenuations = {
        "hann": -31.5,
        "hamming": -42.0,
        "blackman": -58.0,
        "bartlett": -26.5,
        "boxcar": -13.0
    }
    return attenuations.get(window, 0.0)
