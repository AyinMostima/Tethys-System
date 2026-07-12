"""
Eventfulness Analyzer

Computes the T (Temporal/Eventfulness) family of metrics:
- T_event_density: Primary metric (events/s) = N_events / duration
- T_n_events: Raw event count
- T_novelty_energy: Continuous alternative (sum of novelty / duration)
- T_novelty_energy2: L2 variant (sum of novelty^2 / duration)

This analyzer is the paper's primary implementation for temporal analysis.

References:
    - Muller, M. (2015). Fundamentals of Music Processing. Springer.
    - Bello, J. P. et al. (2005). A Tutorial on Onset Detection in Music Signals.

Equations:
    Spectral Flux: nov[t] = sum_k max(0, log(1+gamma*S[k,t]) - log(1+gamma*S[k,t-1]))
    Event Density: T = N_peaks / duration_sec
    Novelty Energy: T_E = sum(nov) / duration
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from tethys_system.analyzer.base import BaseAnalyzer

from tethys_system.core.pcset_backend import STFTParams
from tethys_system.core.temporal_event import (
    NoveltyParams,
    PeakPickingParams,
    spectral_flux_novelty,
    pick_peaks,
    event_density,
    novelty_energy,
    envelope_features,
)


@dataclass(frozen=True)
class EventfulnessParams:
    """Parameters for eventfulness analysis."""
    novelty: NoveltyParams
    peaks: PeakPickingParams


class EventfulnessAnalyzer(BaseAnalyzer):
    """
    Primary T metric: event density (events/s)
    Plus robustness-friendly continuous variants: T_E, T_E2 (novelty energy)
    """

    def _params_from_config(self) -> EventfulnessParams:
        """Extract parameters from config with defaults."""
        cfg = self.config

        def g(path: str, default):
            """Robust getattr chain (works for dict-like or object-like config)."""
            cur = cfg
            for part in path.split("."):
                if isinstance(cur, dict):
                    cur = cur.get(part, None)
                else:
                    cur = getattr(cur, part, None)
                if cur is None:
                    return default
            return cur

        stft = STFTParams(
            n_fft=int(g("analyzer.eventfulness.novelty.stft.n_fft", 2048)),
            hop_length=int(g("analyzer.eventfulness.novelty.stft.hop_length", 256)),
            window=str(g("analyzer.eventfulness.novelty.stft.window", "hann")),
            center=bool(g("analyzer.eventfulness.novelty.stft.center", False)),
        )

        pcen_cfg = g("analyzer.eventfulness.novelty.pcen", {})
        pcen_params = {
            "gain": float(pcen_cfg.get("gain", 0.98)),
            "bias": float(pcen_cfg.get("bias", 2.0)),
            "power": float(pcen_cfg.get("power", 0.5)),
            "time_constant": float(pcen_cfg.get("time_constant", 0.4)),
            "eps": float(pcen_cfg.get("eps", 1e-6)),
        }

        novelty = NoveltyParams(
            stft=stft,
            frontend=str(g("analyzer.eventfulness.novelty.frontend", "log")),
            pcen=pcen_params,
            power=float(g("analyzer.eventfulness.novelty.power", 2.0)),
            log_gamma=float(g("analyzer.eventfulness.novelty.log_gamma", 10.0)),
            smooth_frames=int(g("analyzer.eventfulness.novelty.smooth_frames", 3)),
            normalize=bool(g("analyzer.eventfulness.novelty.normalize", True)),
        )

        height_fixed = g("analyzer.eventfulness.peaks.height_fixed", None)
        if height_fixed is not None:
            height_fixed = float(height_fixed)
            
        prominence = g("analyzer.eventfulness.peaks.prominence", None)
        if prominence is not None:
            prominence = float(prominence)

        peaks = PeakPickingParams(
            height_method=str(g("analyzer.eventfulness.peaks.height_method", "mean")),
            height_fixed=height_fixed,
            height_scale=float(g("analyzer.eventfulness.peaks.height_scale", 1.0)),
            min_distance_sec=float(g("analyzer.eventfulness.peaks.min_distance_sec", 0.1)),
            prominence=prominence,
        )

        return EventfulnessParams(novelty=novelty, peaks=peaks)

    def run(self) -> pd.DataFrame:
        """Run the eventfulness analysis."""
        import numpy as np
        
        p = self._params_from_config()
        y, sr = self.get_audio()
        duration = float(len(y)) / float(sr) if sr > 0 else float("nan")

        nov, fr = spectral_flux_novelty(y, sr, p.novelty)
        peaks = pick_peaks(nov, fr, p.peaks)
        
        # Negative Control: Envelope features (Hilbert)
        env_std, env_cv = envelope_features(y)

        # Coverage metrics for quality control (addresses sparse event bias)
        def g(path: str, default):
            cur = self.config
            for part in path.split("."):
                if isinstance(cur, dict):
                    cur = cur.get(part, None)
                else:
                    cur = getattr(cur, part, None)
                if cur is None:
                    return default
            return cur

        coverage_eps = float(g("analyzer.eventfulness.novelty.coverage_eps", 1e-3))
        
        # Novelty coverage: proportion of frames with significant novelty
        novelty_coverage = float(np.mean(nov > coverage_eps)) if len(nov) > 0 else 0.0
        
        # Silence ratio: proportion of frames with negligible novelty
        silence_ratio = float(np.mean(nov <= coverage_eps)) if len(nov) > 0 else 1.0
        
        # Effective duration: actual duration of novelty frames
        effective_duration_sec = duration * novelty_coverage if duration > 0 else 0.0

        row = {
            "audio_path": self.audio_path,
            "duration_s": duration,
            "T_event_density": float(event_density(peaks, duration)),  # PRIMARY
            "T_n_events": int(len(peaks)),
            "T_novelty_energy": float(novelty_energy(nov, duration, power=1.0)),
            "T_novelty_energy2": float(novelty_energy(nov, duration, power=2.0)),
            # Negative Control (Si)
            "T_env_std": float(env_std),
            "T_env_cv": float(env_cv),
            # Coverage/quality control fields
            "T_novelty_coverage": novelty_coverage,
            "T_silence_ratio": silence_ratio,
            "T_effective_duration_sec": effective_duration_sec,
        }
        return pd.DataFrame([row])
