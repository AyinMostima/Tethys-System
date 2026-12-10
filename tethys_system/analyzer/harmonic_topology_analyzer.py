"""
Harmonic Topology Analyzer

Computes the H-family metrics based on Ian Quinn's Fourier Balance theory,
with THP/TMI dual-output framework and quality gating.

Output Framework:
- THP (Tonal Harmony Potential): Gated consonance score (NA if unreliable)
- TMI (Tonal Masking/Interference): Interference degree indicator
- reliability_flag: RELIABLE / UNRELIABLE / NOISE_DOMINATED

Core H Metrics:
- F(12,1..6) raw forces (dimensionless)
- F(12,1..6) normalized by theoretical maxima
- H metrics: H_F5_norm, H_F4_norm, H_delta_norm, (optional) H_delta_z

Robust Aggregation:
- frame_robust: Median + trimmed mean aggregation (RECOMMENDED)
- Stability indicators: IQR, MAD

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
    - Amiot, E. (2016). Music Through Fourier Space. Springer.
    - Sensitivity Analysis Report (2026-01-22): Parameter locking and gating.

Equations:
    For pitch-class distribution w = [w_0, ..., w_11]:
    F_b(w) = sqrt(X_b^2 + Y_b^2)
    where X_b = sum_{p=0}^{11} w_p * sin(pi*p*b/6)
          Y_b = sum_{p=0}^{11} w_p * cos(pi*p*b/6)
    
    H_delta_norm = F5_norm - F4_norm  (consonance - dissonance)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional, Dict, Any, List, Tuple

import numpy as np
import pandas as pd

from tethys_system.analyzer.base import BaseAnalyzer
from tethys_system.core.pcset_backend import (
    STFTParams, PCSetParams,
    compute_chroma, compute_chroma_general, aggregate_chroma, stft_power,
    normalize_pc_vector, rotate_pc,
    compute_spectral_flatness, compute_topk_mass,
)
from tethys_system.core.fourier_balance import (
    scalar_forces,
    scalar_forces_time_series,
    scalar_forces_general,
    scalar_forces_general_time_series,
    normalize_by_theoretical_max,
    compute_h_metrics,
    compute_h_metrics_robust,
    compute_reliability_metrics,
)



@dataclass(frozen=True)
class QualityGatingParams:
    """Quality gating parameters for THP output."""
    enabled: bool = True
    spectral_flatness_threshold: float = 0.8
    topk_mass_threshold: float = 0.4
    topk: int = 3



@dataclass(frozen=True)
class TuningSystemConfig:
    """Configuration for a single tuning system in multi-tuning analysis.
    
    Each tuning system produces its own set of Fourier balance columns,
    suffixed with `_{name}` (e.g., F12_5_raw_12tet, F12_5_raw_just).
    
    Parameters
    ----------
    name : str
        Short identifier used as column suffix (e.g., "12tet", "just", "pyth", "24tet")
    tuning : str
        Tuning system key for get_tuning_system() ("12tet", "24tet", "just", "pythagorean")
    n_pitch_classes : int
        Number of pitch classes (12 for 12-TET/Just/Pythagorean, 24 for 24-TET)
    balances : tuple
        Fourier balance indices to compute for this tuning system
    """
    name: str = "12tet"
    tuning: str = "12tet"
    n_pitch_classes: int = 12
    balances: tuple = (1, 2, 3, 4, 5, 6)

@dataclass(frozen=True)
class HarmonicTopologyParams:
    """
    Parameters for harmonic topology analysis.
    
    Key defaults (based on sensitivity analysis):
    - norm: "l2" (max causes +326% drift)
    - aggregation: "frame_robust" (global_sum causes instability)
    - chroma_power: 2.0 (locked, 3.0 causes >200% drift)
    - f_ref: 440.0 (locked)
    - quality_gating: enabled by default
    """
    stft: STFTParams = field(default_factory=lambda: STFTParams(
        n_fft=4096, hop_length=2048, window="hann", center=False
    ))
    pcset: PCSetParams = field(default_factory=lambda: PCSetParams(
        f_ref=440.0, f_min=55.0, f_max=None, rounding="nearest"
    ))
    chroma_log_gamma: Optional[float] = None
    # LOCKED at 2.0 per sensitivity report (3.0 causes >200% drift)
    chroma_power: float = 2.0
    # Changed from "global_sum" to "frame_robust" per sensitivity report
    aggregation: Literal["global_sum", "frame_mean", "frame_robust"] = "frame_robust"
    # Changed from "max" to "l2" per sensitivity report (max causes +326% drift)
    norm: Literal["max", "l1", "l2"] = "l2"
    semitone_shift: int = 0
    h_delta_zscore: bool = False
    # Robust aggregation parameters
    trim_ratio: float = 0.1
    # Quality gating
    quality_gating: QualityGatingParams = field(default_factory=QualityGatingParams)
    # Generalized F(N,b) parameters
    n_pitch_classes: int = 12  # N in F(N,b), default 12-TET
    balances: tuple = (1, 2, 3, 4, 5, 6)  # Balance indices to compute
    # Output control
    include_thp_tmi: bool = True
    include_reliability_flag: bool = True
    include_qc_metrics: bool = True
    include_stability_metrics: bool = True
    # Multi-tuning parallel output
    tuning_systems: List[TuningSystemConfig] = field(default_factory=lambda: [
        TuningSystemConfig(name="12tet", tuning="12tet", n_pitch_classes=12, balances=(1,2,3,4,5,6))
    ])


class HarmonicTopologyAnalyzer(BaseAnalyzer):
    """
    Computes the H-family metrics with THP/TMI dual-output framework.
    
    Primary outputs:
    - THP_score: Tonal Harmony Potential (gated, NA if unreliable)
    - TMI_score: Tonal Masking/Interference indicator
    - reliability_flag: RELIABLE / UNRELIABLE / NOISE_DOMINATED
    
    Core metrics:
    - F(12,1..6) raw (Lewin-like units)
    - F(12,1..6) normalized by theoretical maxima
    - H metrics: H_F5_norm, H_F4_norm, H_delta_norm, (optional) H_delta_z
    
    Robust metrics (when aggregation="frame_robust"):
    - H_F5_median, H_F4_median, H_delta_median
    - H_F5_trimmed, H_F4_trimmed, H_delta_trimmed
    - H_F5_iqr, H_F4_iqr (stability)
    - H_F5_mad, H_F4_mad (stability)
    """

    def _params_from_config(self) -> HarmonicTopologyParams:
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
            n_fft=int(g("analyzer.harmonic_topology.stft.n_fft", 4096)),
            hop_length=int(g("analyzer.harmonic_topology.stft.hop_length", 2048)),
            window=str(g("analyzer.harmonic_topology.stft.window", "hann")),
            center=bool(g("analyzer.harmonic_topology.stft.center", False)),
        )
        pcset = PCSetParams(
            # LOCKED at 440.0 per sensitivity report
            f_ref=float(g("analyzer.harmonic_topology.pcset.f_ref", 440.0)),
            f_min=float(g("analyzer.harmonic_topology.pcset.f_min", 55.0)),
            f_max=g("analyzer.harmonic_topology.pcset.f_max", None),
            rounding=str(g("analyzer.harmonic_topology.pcset.rounding", "nearest")),
        )
        chroma_log_gamma = g("analyzer.harmonic_topology.chroma.log_gamma", None)
        chroma_log_gamma = None if chroma_log_gamma in [None, "None"] else float(chroma_log_gamma)

        # Quality gating params
        qg_enabled = bool(g("analyzer.harmonic_topology.quality_gating.enabled", True))
        qg_sf_threshold = float(g("analyzer.harmonic_topology.quality_gating.spectral_flatness_threshold", 0.8))
        qg_topk_threshold = float(g("analyzer.harmonic_topology.quality_gating.topK_mass_threshold", 0.4))
        qg_topk = int(g("analyzer.harmonic_topology.quality_gating.topK", 3))
        quality_gating = QualityGatingParams(
            enabled=qg_enabled,
            spectral_flatness_threshold=qg_sf_threshold,
            topk_mass_threshold=qg_topk_threshold,
            topk=qg_topk,
        )

        # Parse tuning_systems list (multi-tuning parallel output)
        # If tuning_systems is not configured, fall back to single-system mode
        # using legacy n_pitch_classes / balances fields
        raw_ts = g("analyzer.harmonic_topology.tuning_systems", None)
        if raw_ts is not None and isinstance(raw_ts, (list, tuple)):
            tuning_systems = []
            for ts_item in raw_ts:
                if isinstance(ts_item, dict):
                    ts = TuningSystemConfig(
                        name=str(ts_item.get("name", "12tet")),
                        tuning=str(ts_item.get("tuning", "12tet")),
                        n_pitch_classes=int(ts_item.get("n_pitch_classes", 12)),
                        balances=tuple(ts_item.get("balances", [1, 2, 3, 4, 5, 6])),
                    )
                else:
                    # Object-like config (e.g., from config loader)
                    ts = TuningSystemConfig(
                        name=str(getattr(ts_item, "name", "12tet")),
                        tuning=str(getattr(ts_item, "tuning", "12tet")),
                        n_pitch_classes=int(getattr(ts_item, "n_pitch_classes", 12)),
                        balances=tuple(getattr(ts_item, "balances", [1, 2, 3, 4, 5, 6])),
                    )
                tuning_systems.append(ts)
        else:
            # Backward compat: single tuning system from legacy fields
            tuning_systems = [TuningSystemConfig(
                name="12tet",
                tuning="12tet",
                n_pitch_classes=int(g("analyzer.harmonic_topology.n_pitch_classes", 12)),
                balances=tuple(g("analyzer.harmonic_topology.balances", [1, 2, 3, 4, 5, 6])),
            )]

        return HarmonicTopologyParams(
            stft=stft,
            pcset=pcset,
            chroma_log_gamma=chroma_log_gamma,
            # LOCKED at 2.0 per sensitivity report
            chroma_power=float(g("analyzer.harmonic_topology.chroma.power", 2.0)),
            aggregation=str(g("analyzer.harmonic_topology.aggregation", "frame_robust")),
            # Default changed to "l2" per sensitivity report
            norm=str(g("analyzer.harmonic_topology.norm", "l2")),
            semitone_shift=int(g("analyzer.harmonic_topology.semitone_shift", 0)),
            h_delta_zscore=bool(g("analyzer.harmonic_topology.h_delta_zscore", False)),
            trim_ratio=float(g("analyzer.harmonic_topology.trim_ratio", 0.1)),
            quality_gating=quality_gating,
            include_thp_tmi=bool(g("analyzer.harmonic_topology.output.include_thp_tmi", True)),
            include_reliability_flag=bool(g("analyzer.harmonic_topology.output.include_reliability_flag", True)),
            include_qc_metrics=bool(g("analyzer.harmonic_topology.output.include_qc_metrics", True)),
            include_stability_metrics=bool(g("analyzer.harmonic_topology.output.include_stability_metrics", True)),
            # Generalized F(N,b) parameters (legacy, kept for backward compat)
            n_pitch_classes=int(g("analyzer.harmonic_topology.n_pitch_classes", 12)),
            balances=tuple(g("analyzer.harmonic_topology.balances", [1, 2, 3, 4, 5, 6])),
            # Multi-tuning systems
            tuning_systems=tuning_systems,
        )

    def run(self) -> pd.DataFrame:
        """Run the harmonic topology analysis with multi-tuning parallel output.
        
        Output strategy:
        - 12-TET (primary): individual columns per balance (F12_5_raw, F12_4_norm, etc.)
          with full H-metrics, THP/TMI, QC, and reliability.
        - Non-12-TET (alternative tunings): compressed dict columns
          (forces_raw_just, forces_norm_just, etc.) for compact storage.
        
        References:
            - Quinn, I. (2006). General Equal-Tempered Harmony. PNM.
            - Helmholtz, H. (1863). On the Sensations of Tone. Dover.
            - Sethares, W. (2005). Tuning, Timbre, Spectrum, Scale. Springer.
        """
        import json
        
        p = self._params_from_config()
        y, sr = self.get_audio()
        duration = float(len(y)) / float(sr) if sr > 0 else float("nan")

        # Compute power spectrum once (shared across all tuning systems)
        S_power, _freqs = stft_power(y, sr, p.stft, power=2.0)

        # Spectral flatness is defined on a power spectral DENSITY estimate, so
        # average over time first. Pooling every frame and bin instead
        # (S_power.ravel()) measures the flatness of single-periodogram bins,
        # which are chi-squared(2) distributed: E[log S] = log E[S] - gamma, so
        # even pure white noise converged to exp(-gamma) = 0.5615 rather than
        # 1.0. The NOISE_DOMINATED gate at 0.8 could therefore never fire.
        psd = S_power.mean(axis=1) if S_power.ndim == 2 else S_power
        spectral_flatness = compute_spectral_flatness(psd)

        # Initialize output row
        row: Dict[str, Any] = {
            "audio_path": self.audio_path,
            "duration_s": duration,
        }

        # =====================================================================
        # Loop over tuning systems
        # =====================================================================
        # For each tuning system, compute chroma -> forces -> output columns.
        # 12-TET systems get individual columns; others get compressed dicts.
        for ts in p.tuning_systems:
            n_pc = ts.n_pitch_classes
            balances = list(ts.balances)
            ts_name = ts.name

            # Build PCSetParams with the correct tuning system
            pc_params_ts = PCSetParams(
                f_ref=p.pcset.f_ref,
                f_min=p.pcset.f_min,
                f_max=p.pcset.f_max,
                rounding=p.pcset.rounding,
                tuning_system=ts.tuning,
            )

            # Compute chroma for this tuning system
            chroma, _fr = compute_chroma_general(
                y, sr,
                stft_params=p.stft,
                pc_params=pc_params_ts,
                power=p.chroma_power,
                log_gamma=p.chroma_log_gamma,
                n_pitch_classes=n_pc,
            )

            # Compute forces using the configured aggregation method
            forces_ts_data = None  # time-series data for robust metrics
            if p.aggregation == "global_sum":
                v = aggregate_chroma(chroma, agg="sum")
                v = rotate_pc(v, p.semitone_shift)
                w = normalize_pc_vector(v, mode=p.norm)
                forces_raw = scalar_forces_general(w, n_pitch_classes=n_pc, balances=balances)
            elif p.aggregation == "frame_mean":
                X = np.roll(chroma, shift=int(p.semitone_shift) % n_pc, axis=0)
                if p.norm == "max":
                    denom = np.max(X, axis=0, keepdims=True)
                elif p.norm == "l1":
                    denom = np.sum(X, axis=0, keepdims=True)
                else:  # l2
                    denom = np.linalg.norm(X, axis=0, keepdims=True, ord=2)
                denom = np.where(denom > 1e-12, denom, 1.0)
                W = X / denom
                forces_ts_data = scalar_forces_general_time_series(W, n_pitch_classes=n_pc, balances=balances)
                forces_raw = {b: float(np.mean(v)) for b, v in forces_ts_data.items()}
            elif p.aggregation == "frame_robust":
                X = np.roll(chroma, shift=int(p.semitone_shift) % n_pc, axis=0)
                if p.norm == "max":
                    denom = np.max(X, axis=0, keepdims=True)
                elif p.norm == "l1":
                    denom = np.sum(X, axis=0, keepdims=True)
                else:  # l2
                    denom = np.linalg.norm(X, axis=0, keepdims=True, ord=2)
                denom = np.where(denom > 1e-12, denom, 1.0)
                W = X / denom
                forces_ts_data = scalar_forces_general_time_series(W, n_pitch_classes=n_pc, balances=balances)
                forces_raw = {b: float(np.median(v)) for b, v in forces_ts_data.items()}
            else:
                raise ValueError(f"Unknown aggregation: {p.aggregation}")

            # Normalize forces
            if n_pc == 12:
                forces_norm = normalize_by_theoretical_max(forces_raw)
            else:
                max_force = max(forces_raw.values()) if forces_raw else 1.0
                forces_norm = {b: v / max_force if max_force > 0 else 0.0 for b, v in forces_raw.items()}

            # =================================================================
            # Output: 12-TET primary system => individual columns (no suffix if single system)
            # Output: non-12-TET or multi-system => see below
            # =================================================================
            is_single_system = len(p.tuning_systems) == 1
            is_primary_12tet = (n_pc == 12 and ts.tuning == "12tet")

            if is_primary_12tet:
                # ----- 12-TET: individual columns per balance -----
                # Use suffix only when multiple tuning systems are configured
                suffix = "" if is_single_system else f"_{ts_name}"
                for b in balances:
                    row[f"F{n_pc}_{b}_raw{suffix}"] = float(forces_raw.get(b, float("nan")))
                    row[f"F{n_pc}_{b}_norm{suffix}"] = float(forces_norm.get(b, float("nan")))

                # H metrics only for 12-TET
                h_metrics = compute_h_metrics(forces_raw, zscore_over_balances=p.h_delta_zscore)
                if suffix:
                    h_metrics = {f"{k}{suffix}": v for k, v in h_metrics.items()}
                row.update(h_metrics)

                # Robust metrics (if frame_robust and time-series available)
                if p.aggregation == "frame_robust" and forces_ts_data is not None and p.include_stability_metrics:
                    robust_metrics = compute_h_metrics_robust(forces_ts_data, trim_ratio=p.trim_ratio)
                    if suffix:
                        robust_metrics = {f"{k}{suffix}": v for k, v in robust_metrics.items()}
                    row.update(robust_metrics)

                # QC metrics (only for 12-TET primary)
                if p.include_qc_metrics:
                    v_global = aggregate_chroma(chroma, agg="sum")
                    topk_mass = compute_topk_mass(v_global, k=p.quality_gating.topk)
                    v_norm_l1 = normalize_pc_vector(v_global, mode="l1")
                    row[f"pc_entropy_l1{suffix}"] = float(-np.sum(np.where(v_norm_l1 > 0, v_norm_l1 * np.log(v_norm_l1), 0.0)))
                    row[f"topK_mass{suffix}"] = topk_mass
                    row[f"spectral_flatness{suffix}"] = spectral_flatness

                # Quality gating (only for 12-TET primary)
                reliability = compute_reliability_metrics(
                    spectral_flatness=spectral_flatness,
                    topk_mass=compute_topk_mass(
                        aggregate_chroma(chroma, agg="sum"), k=p.quality_gating.topk
                    ),
                    spectral_flatness_threshold=p.quality_gating.spectral_flatness_threshold,
                    topk_mass_threshold=p.quality_gating.topk_mass_threshold,
                )
                gating_passed = reliability["gating_passed"] if p.quality_gating.enabled else True

                # THP/TMI
                if p.include_thp_tmi:
                    if gating_passed:
                        row[f"THP_score{suffix}"] = row.get(f"F12_5_norm{suffix}", float("nan"))
                    else:
                        row[f"THP_score{suffix}"] = float("nan")
                    row[f"TMI_score{suffix}"] = 1.0 - spectral_flatness

                # Reliability
                if p.include_reliability_flag:
                    row[f"reliability_flag{suffix}"] = reliability["reliability_flag"]
                    row[f"reliability_score{suffix}"] = reliability["reliability_score"]
                    if reliability["rejection_reason"]:
                        row[f"rejection_reason{suffix}"] = reliability["rejection_reason"]

            else:
                # ----- Non-12-TET or non-primary: compressed dict columns -----
                # Store all balance values as a JSON-serialized dict for compact output
                # Column naming: forces_raw_{name}, forces_norm_{name}
                raw_dict = {str(b): round(float(forces_raw.get(b, float("nan"))), 6) for b in balances}
                norm_dict = {str(b): round(float(forces_norm.get(b, float("nan"))), 6) for b in balances}
                row[f"forces_raw_{ts_name}"] = json.dumps(raw_dict)
                row[f"forces_norm_{ts_name}"] = json.dumps(norm_dict)
                row[f"n_pitch_classes_{ts_name}"] = n_pc

        return pd.DataFrame([row])
