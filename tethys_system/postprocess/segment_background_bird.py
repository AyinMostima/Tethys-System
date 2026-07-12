"""
Background/Bird Segmentation Module

Separates audio recordings into background segments and bird vocalization segments
based on BirdNET detection results, then computes harmonic structure metrics
(F12_5/F12_4, etc.) for each segment independently.

This enables directional inference for AAH (Acoustic Adaptation Hypothesis)
analysis: predicting bird vocalization structure from background structure.

References:
    - Pijanowski et al. (2011). Soundscape Ecology. BioScience.
    - Krause, B. (1993). The Niche Hypothesis: A virtual symphony of animal sounds.
    
Usage:
    from tethys_system.postprocess.segment_background_bird import run_segment_analysis
    
    results = run_segment_analysis(
        audio_path="path/to/audio.wav",
        birdnet_result=birdnet_df,
        config=config_dict
    )
    # results["background"] - DataFrame with background segment features
    # results["bird"] - DataFrame with bird segment features
"""
from __future__ import annotations

import json
import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple, Union
from types import SimpleNamespace

import numpy as np
import pandas as pd


@dataclass
class BirdEvent:
    """Single bird detection event from BirdNET."""
    start_time: float  # seconds
    end_time: float    # seconds
    species: str
    confidence: float
    
    @property
    def duration(self) -> float:
        return self.end_time - self.start_time


@dataclass
class SegmentationResult:
    """Result of background/bird segmentation."""
    background_intervals: List[Tuple[float, float]] = field(default_factory=list)
    bird_intervals: List[Tuple[float, float]] = field(default_factory=list)
    audio_duration: float = 0.0
    bird_events: List[BirdEvent] = field(default_factory=list)
    
    @property
    def background_ratio(self) -> float:
        """Proportion of audio that is background (no bird vocalizations)."""
        if self.audio_duration <= 0:
            return 0.0
        bg_total = sum(end - start for start, end in self.background_intervals)
        return bg_total / self.audio_duration
    
    @property
    def bird_ratio(self) -> float:
        """Proportion of audio containing bird vocalizations."""
        return 1.0 - self.background_ratio
    
    @property
    def n_bird_events(self) -> int:
        return len(self.bird_events)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "background_intervals": self.background_intervals,
            "bird_intervals": self.bird_intervals,
            "audio_duration": self.audio_duration,
            "background_ratio": self.background_ratio,
            "bird_ratio": self.bird_ratio,
            "n_bird_events": self.n_bird_events,
        }


def extract_bird_events(
    birdnet_result: Union[pd.DataFrame, Dict[str, Any]],
    confidence_threshold: float = 0.1,
) -> List[BirdEvent]:
    """
    Parse BirdNET output into structured BirdEvent objects.
    
    Parameters
    ----------
    birdnet_result : pd.DataFrame or dict
        BirdNET analyzer output. Expected to have 'all_detections' field
        containing JSON-encoded list of detections, or already parsed list.
    confidence_threshold : float
        Minimum confidence to include event (default 0.1)
    
    Returns
    -------
    List[BirdEvent]
        Parsed and filtered detection events
    """
    events = []
    
    # Handle DataFrame input (from batch results)
    if isinstance(birdnet_result, pd.DataFrame):
        if birdnet_result.empty:
            return events
        # Take first row if DataFrame
        row = birdnet_result.iloc[0] if len(birdnet_result) > 0 else {}
        birdnet_result = dict(row)
    
    # Extract all_detections field
    all_detections = birdnet_result.get("all_detections", [])
    
    # Parse JSON if string
    if isinstance(all_detections, str):
        try:
            all_detections = json.loads(all_detections)
        except (json.JSONDecodeError, TypeError):
            return events
    
    # Handle case where all_detections is None or not a list
    if not isinstance(all_detections, list):
        return events
    
    # Parse each detection
    for det in all_detections:
        if not isinstance(det, dict):
            continue
        
        # Extract fields (handle various BirdNET output formats)
        start_time = det.get("start_time", det.get("start", 0.0))
        end_time = det.get("end_time", det.get("end", 0.0))
        species = det.get("species", det.get("common_name", "Unknown"))
        confidence = det.get("confidence", det.get("score", 0.0))
        
        # Convert to float if needed
        try:
            start_time = float(start_time)
            end_time = float(end_time)
            confidence = float(confidence)
        except (ValueError, TypeError):
            continue
        
        # Filter by confidence
        if confidence < confidence_threshold:
            continue
        
        # Validate time range
        if end_time <= start_time:
            continue
        
        events.append(BirdEvent(
            start_time=start_time,
            end_time=end_time,
            species=str(species),
            confidence=confidence,
        ))
    
    # Sort by start time
    events.sort(key=lambda e: e.start_time)
    
    return events


def _merge_overlapping_intervals(
    intervals: List[Tuple[float, float]],
    min_gap: float = 0.0,
) -> List[Tuple[float, float]]:
    """
    Merge overlapping or nearby intervals.
    
    Parameters
    ----------
    intervals : List[Tuple[float, float]]
        List of (start, end) tuples
    min_gap : float
        Minimum gap between intervals to keep them separate
    
    Returns
    -------
    List[Tuple[float, float]]
        Merged intervals
    """
    if not intervals:
        return []
    
    # Sort by start time
    sorted_intervals = sorted(intervals, key=lambda x: x[0])
    
    merged = [sorted_intervals[0]]
    for start, end in sorted_intervals[1:]:
        prev_start, prev_end = merged[-1]
        
        # Check if intervals overlap or are close enough to merge
        if start <= prev_end + min_gap:
            # Extend the previous interval
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    
    return merged


def segment_audio(
    duration_sec: float,
    bird_events: List[BirdEvent],
    min_gap_sec: float = 0.5,
    padding_sec: float = 0.2,
    min_segment_sec: float = 1.0,
) -> SegmentationResult:
    """
    Segment audio into background and bird intervals.
    
    The algorithm:
    1. Extract time intervals from bird events with padding
    2. Merge overlapping/adjacent bird intervals
    3. Drop bird intervals shorter than minimum duration
    4. Compute complement intervals as background
    5. Drop short background intervals
    
    Parameters
    ----------
    duration_sec : float
        Total audio duration in seconds
    bird_events : List[BirdEvent]
        Detected bird events from BirdNET
    min_gap_sec : float
        Minimum gap between bird events to keep separate (default 0.5s)
    padding_sec : float
        Padding around bird events (default 0.2s)
    min_segment_sec : float
        Minimum segment duration to include (default 1.0s)
    
    Returns
    -------
    SegmentationResult
        Background and bird intervals with metadata
    """
    if duration_sec <= 0:
        return SegmentationResult(audio_duration=0.0)
    
    if not bird_events:
        # No birds detected - entire audio is background
        return SegmentationResult(
            background_intervals=[(0.0, duration_sec)],
            bird_intervals=[],
            audio_duration=duration_sec,
            bird_events=[],
        )
    
    # Create bird intervals with padding
    bird_intervals_raw = []
    for event in bird_events:
        start = max(0.0, event.start_time - padding_sec)
        end = min(duration_sec, event.end_time + padding_sec)
        bird_intervals_raw.append((start, end))
    
    # Merge overlapping intervals
    bird_intervals_merged = _merge_overlapping_intervals(bird_intervals_raw, min_gap=min_gap_sec)

    # Filter bird intervals by minimum duration first.
    # This avoids creating uncovered gaps when short bird events are discarded.
    bird_intervals = [
        (s, e) for s, e in bird_intervals_merged
        if (e - s) >= min_segment_sec
    ]

    # Compute background intervals (complement of filtered bird intervals)
    background_intervals = []
    current_pos = 0.0
    
    for bird_start, bird_end in bird_intervals:
        if bird_start > current_pos:
            background_intervals.append((current_pos, bird_start))
        current_pos = max(current_pos, bird_end)
    
    # Add final background segment if needed
    if current_pos < duration_sec:
        background_intervals.append((current_pos, duration_sec))
    
    # Filter background intervals by minimum duration
    background_intervals = [
        (s, e) for s, e in background_intervals 
        if (e - s) >= min_segment_sec
    ]
    
    return SegmentationResult(
        background_intervals=background_intervals,
        bird_intervals=bird_intervals,
        audio_duration=duration_sec,
        bird_events=bird_events,
    )


def _load_audio_segment(
    audio_path: Union[str, Path],
    start_sec: float,
    end_sec: float,
    target_sr: Optional[int] = None,
) -> Tuple[np.ndarray, int]:
    """
    Load a specific time segment from an audio file.
    
    Parameters
    ----------
    audio_path : str or Path
        Path to audio file
    start_sec : float
        Start time in seconds
    end_sec : float
        End time in seconds
    target_sr : int, optional
        Target sample rate (None = native)
    
    Returns
    -------
    y : np.ndarray
        Audio samples (mono)
    sr : int
        Sample rate
    """
    import librosa
    
    audio_path = Path(audio_path)
    duration = end_sec - start_sec
    
    y, sr = librosa.load(
        str(audio_path),
        sr=target_sr,
        offset=start_sec,
        duration=duration,
        mono=True,
    )
    
    return y, sr


def _cfg_get(cfg: Any, path: str, default: Any = None) -> Any:
    """
    Lightweight config getter that supports dict-like and object-like configs.

    Parameters
    ----------
    cfg : Any
        Config object (ConfigManager/ConfigNode) or raw dict.
    path : str
        Dot-separated path, e.g. "analyzer.acoustic.spectrogram.nperseg".
    default : Any
        Fallback value if path is missing or None.

    Returns
    -------
    Any
        Value at path or default.
    """
    cur = cfg
    for part in path.split("."):
        if cur is None:
            return default
        if isinstance(cur, dict):
            cur = cur.get(part, None)
        else:
            cur = getattr(cur, part, None)
    return default if cur is None else cur


def _compute_harmonic_topology_metrics_from_audio(
    y: np.ndarray,
    sr: int,
    config: Any,
) -> Dict[str, Any]:
    """
    Compute harmonic topology (Fourier balance) metrics from an audio array.

    References:
      - Quinn (2006) General equal-tempered harmony (Fourier balance F(12,b)).
      - Amiot (2016) Music Through Fourier Space (Fourier representations).
      - This project: tethys_system.analyzer.harmonic_topology_analyzer.HarmonicTopologyAnalyzer

    Equations (ASCII):
      Given pitch-class distribution w = [w_0, ..., w_{N-1}] with N pitch classes:
        F(N,b) = | sum_{p=0}^{N-1} w_p * exp(-i*2*pi*b*p/N) |
      For N=12, we also compute:
        H_delta_norm = F(12,5)_norm - F(12,4)_norm

    Parameter meanings:
      - analyzer.harmonic_topology.stft.n_fft, hop_length, window, center: STFT params.
      - analyzer.harmonic_topology.pcset.f_ref, f_min, f_max, rounding: pitch-class mapping params.
      - analyzer.harmonic_topology.aggregation: "global_sum" | "frame_mean" | "frame_robust".
      - analyzer.harmonic_topology.norm: "max" | "l1" | "l2".
      - analyzer.harmonic_topology.balances: list of b values to compute.
      - analyzer.harmonic_topology.quality_gating.*: reliability gating params.

    Notes:
      This function intentionally mirrors HarmonicTopologyAnalyzer.run(),
      but takes (y, sr) directly to support per-segment analysis.
    """
    from tethys_system.analyzer.harmonic_topology_analyzer import HarmonicTopologyAnalyzer
    from tethys_system.core.pcset_backend import (
        compute_chroma,
        aggregate_chroma,
        stft_power,
        normalize_pc_vector,
        rotate_pc,
        compute_spectral_flatness,
        compute_topk_mass,
    )
    from tethys_system.core.fourier_balance import (
        scalar_forces_general,
        scalar_forces_general_time_series,
        normalize_by_theoretical_max,
        compute_h_metrics,
        compute_h_metrics_robust,
        compute_reliability_metrics,
    )

    dummy = HarmonicTopologyAnalyzer(audio_path="__segment__", config=config)
    p = dummy._params_from_config()

    duration = float(len(y)) / float(sr) if sr > 0 else float("nan")

    chroma, _fr = compute_chroma(
        y,
        sr,
        stft_params=p.stft,
        pc_params=p.pcset,
        power=p.chroma_power,
        log_gamma=p.chroma_log_gamma,
    )

    # Spectral flatness uses the power spectrogram (2.0 power).
    S_power, _freqs = stft_power(y, sr, p.stft, power=2.0)
    spectral_flatness = compute_spectral_flatness(S_power.ravel())

    v_global = aggregate_chroma(chroma, agg="sum")
    topk_mass = compute_topk_mass(v_global, k=p.quality_gating.topk)

    reliability = compute_reliability_metrics(
        spectral_flatness=spectral_flatness,
        topk_mass=topk_mass,
        spectral_flatness_threshold=p.quality_gating.spectral_flatness_threshold,
        topk_mass_threshold=p.quality_gating.topk_mass_threshold,
    )
    gating_passed = reliability["gating_passed"] if p.quality_gating.enabled else True

    row: Dict[str, Any] = {"duration_s": duration}

    n_pc = p.n_pitch_classes
    balances = list(p.balances)

    forces_ts = None
    if p.aggregation == "global_sum":
        v = aggregate_chroma(chroma, agg="sum")
        v = rotate_pc(v, p.semitone_shift)
        w = normalize_pc_vector(v, mode=p.norm)
        forces_raw = scalar_forces_general(w, n_pitch_classes=n_pc, balances=balances)
    elif p.aggregation in ("frame_mean", "frame_robust"):
        X = np.roll(chroma, shift=int(p.semitone_shift) % n_pc, axis=0)
        if p.norm == "max":
            denom = np.max(X, axis=0, keepdims=True)
        elif p.norm == "l1":
            denom = np.sum(X, axis=0, keepdims=True)
        else:  # l2
            denom = np.linalg.norm(X, axis=0, keepdims=True, ord=2)
        denom = np.where(denom > 1e-12, denom, 1.0)
        W = X / denom
        forces_ts = scalar_forces_general_time_series(W, n_pitch_classes=n_pc, balances=balances)
        if p.aggregation == "frame_mean":
            forces_raw = {b: float(np.mean(vv)) for b, vv in forces_ts.items()}
        else:
            forces_raw = {b: float(np.median(vv)) for b, vv in forces_ts.items()}
    else:
        raise ValueError(f"Unknown aggregation: {p.aggregation}")

    if n_pc == 12:
        forces_norm = normalize_by_theoretical_max(forces_raw)
    else:
        max_force = max(forces_raw.values()) if forces_raw else 1.0
        forces_norm = {b: v / max_force if max_force > 0 else 0.0 for b, v in forces_raw.items()}

    if n_pc == 12:
        h_metrics = compute_h_metrics(forces_raw, zscore_over_balances=p.h_delta_zscore)
    else:
        h_metrics = {}

    for b in balances:
        row[f"F{n_pc}_{b}_raw"] = float(forces_raw.get(b, float("nan")))
        row[f"F{n_pc}_{b}_norm"] = float(forces_norm.get(b, float("nan")))

    row.update(h_metrics)

    if p.aggregation == "frame_robust" and forces_ts is not None and p.include_stability_metrics:
        row.update(compute_h_metrics_robust(forces_ts, trim_ratio=p.trim_ratio))

    if p.include_qc_metrics:
        v_norm = normalize_pc_vector(v_global, mode="l1")
        # Compute entropy safely without triggering log(0) warnings.
        mask = v_norm > 0
        if np.any(mask):
            row["pc_entropy_l1"] = float(-np.sum(v_norm[mask] * np.log(v_norm[mask])))
        else:
            row["pc_entropy_l1"] = 0.0
        row["topK_mass"] = float(topk_mass)
        row["spectral_flatness"] = float(spectral_flatness)



    # THP/TMI
    if p.include_thp_tmi:
        row["THP_score"] = row.get("F12_5_norm", float("nan")) if gating_passed else float("nan")
        row["TMI_score"] = float(1.0 - float(spectral_flatness))

    if p.include_reliability_flag:
        row["reliability_flag"] = reliability.get("reliability_flag", None)
        row["reliability_score"] = reliability.get("reliability_score", None)
        if reliability.get("rejection_reason", None):
            row["rejection_reason"] = reliability.get("rejection_reason", None)

    return row


def _compute_acoustic_metrics_from_audio(
    y: np.ndarray,
    sr: int,
    config: Any,
) -> Dict[str, Any]:
    """
    Compute standard ecoacoustic indices from an audio array.

    References (common indices implemented by maad):
      - ACI: Pieretti et al. (2011) A new methodology to infer the singing activity.
      - ADI/AEI: Villanueva-Rivera et al. (2011) A primer of acoustic analysis.
      - NDSI: Kasten et al. (2012) The spectrographic soundscape index.
      - This project: tethys_system.analyzer.acoustic.AcousticAnalyzer (maad wrapper).

    Mathematical expressions (ASCII, schematic):
      - NDSI = (B - A) / (B + A), where
          A = anthropophony band energy, B = biophony band energy.
      - ACI: sum over frequency bins of |I(t+1) - I(t)| / sum I(t)
        computed on a spectrogram (see Pieretti et al. 2011).

    Parameter meanings:
      - analyzer.acoustic.spectrogram.nperseg, noverlap_ratio, window: spectrogram params.
      - analyzer.acoustic.frequency_limits.low/mid/high: band limits (Hz) for NDSI/energies.
      - global_.gain, global_.vadc, global_.sensitivity: device calibration parameters.
    """
    import warnings
    from maad import features, sound

    warnings.filterwarnings("ignore", category=RuntimeWarning, module="maad")
    warnings.filterwarnings("ignore", category=RuntimeWarning, module="numpy")
    warnings.filterwarnings("ignore", message="Mean of empty slice")
    warnings.filterwarnings("ignore", message="invalid value encountered in divide")

    gain = float(_cfg_get(config, "global_.gain", 1.0))
    vadc = float(_cfg_get(config, "global_.vadc", 5.0))
    sensitivity = float(_cfg_get(config, "global_.sensitivity", -35.0))

    db_threshold = float(_cfg_get(config, "analyzer.acoustic.temporal.db_threshold", 3))
    reject_duration = float(_cfg_get(config, "analyzer.acoustic.temporal.reject_duration", 0.01))

    window_type = str(_cfg_get(config, "analyzer.acoustic.spectrogram.window", "hann"))
    nperseg = int(_cfg_get(config, "analyzer.acoustic.spectrogram.nperseg", 1024))
    noverlap_ratio = float(_cfg_get(config, "analyzer.acoustic.spectrogram.noverlap_ratio", 0.5))
    noverlap = int(max(0, min(nperseg - 1, int(nperseg * noverlap_ratio))))

    flim_low = _cfg_get(config, "analyzer.acoustic.frequency_limits.low", [0, 1500])
    flim_mid = _cfg_get(config, "analyzer.acoustic.frequency_limits.mid", [1500, 8000])
    flim_hi = _cfg_get(config, "analyzer.acoustic.frequency_limits.high", [8000, 20000])

    mask_param1 = float(_cfg_get(config, "analyzer.acoustic.mask.param1", 6))
    mask_param2 = float(_cfg_get(config, "analyzer.acoustic.mask.param2", 0.5))

    r_compatible = str(_cfg_get(config, "analyzer.acoustic.r_compatible", "soundecology"))
    verbose_output = bool(_cfg_get(config, "analyzer.acoustic.verbose", False))

    temporal_indices = features.all_temporal_alpha_indices(
        s=y,
        fs=sr,
        gain=gain,
        vadc=vadc,
        sensibility=sensitivity,
        dB_threshold=db_threshold,
        rejectDuration=reject_duration,
        verbose=verbose_output,
        display=False,
    )

    Sxx_power, tn, fn, _ext = sound.spectrogram(
        x=y,
        fs=sr,
        window=window_type,
        nperseg=nperseg,
        noverlap=noverlap,
        verbose=verbose_output,
        display=False,
    )

    spectral_indices, _spectral_per_bin = features.all_spectral_alpha_indices(
        Sxx_power=Sxx_power,
        tn=tn,
        fn=fn,
        flim_low=flim_low,
        flim_mid=flim_mid,
        flim_hi=flim_hi,
        gain=gain,
        sensitivity=sensitivity,
        vadc=vadc,
        verbose=verbose_output,
        R_compatible=r_compatible,
        mask_param1=mask_param1,
        mask_param2=mask_param2,
        display=False,
    )

    df_indices = pd.concat([temporal_indices, spectral_indices], axis=1)

    # Convert to plain scalars for robust downstream serialization.
    out: Dict[str, Any] = {}
    for col in df_indices.columns:
        v = df_indices.iloc[0][col] if len(df_indices) else None
        if isinstance(v, (np.integer, np.floating, np.bool_)):
            try:
                v = v.item()
            except Exception:
                pass
        if isinstance(v, (bool, int, float, str)) or v is None:
            out[str(col)] = v
        else:
            # Avoid putting large objects in the per-segment dict.
            out[str(col)] = str(v)

    return out


def _compute_eventfulness_metrics_from_audio(
    y: np.ndarray,
    sr: int,
    config: Any,
) -> Dict[str, Any]:
    """
    Compute temporal/eventfulness metrics from an audio array.

    References:
      - Bello et al. (2005) A tutorial on onset detection in music signals.
      - Muller (2015) Fundamentals of Music Processing (spectral flux novelty).
      - This project: tethys_system.analyzer.eventfulness_analyzer.EventfulnessAnalyzer

    Equations (ASCII, schematic):
      - Novelty via spectral flux (log/PCEN frontends, see core.temporal_event).
      - Event density: T = N_peaks / duration_sec
      - Novelty energy: T_E = sum(novelty) / duration_sec

    Parameter meanings:
      - analyzer.eventfulness.novelty.* : novelty front-end and STFT params
      - analyzer.eventfulness.peaks.* : peak picking params
    """
    import numpy as np

    from tethys_system.analyzer.eventfulness_analyzer import EventfulnessAnalyzer
    from tethys_system.core.temporal_event import (
        spectral_flux_novelty,
        pick_peaks,
        event_density,
        novelty_energy,
        envelope_features,
    )

    dummy = EventfulnessAnalyzer(audio_path="__segment__", config=config)
    p = dummy._params_from_config()

    duration = float(len(y)) / float(sr) if sr > 0 else float("nan")
    nov, fr = spectral_flux_novelty(y, sr, p.novelty)
    peaks = pick_peaks(nov, fr, p.peaks)

    env_std, env_cv = envelope_features(y)

    # Coverage metrics: keep consistent with EventfulnessAnalyzer.run()
    coverage_eps = float(_cfg_get(config, "analyzer.eventfulness.novelty.coverage_eps", 1e-3))
    novelty_coverage = float(np.mean(nov > coverage_eps)) if len(nov) > 0 else 0.0
    silence_ratio = float(np.mean(nov <= coverage_eps)) if len(nov) > 0 else 1.0
    effective_duration_sec = duration * novelty_coverage if duration > 0 else 0.0

    return {
        "duration_s": duration,
        "T_event_density": float(event_density(peaks, duration)),
        "T_n_events": int(len(peaks)),
        "T_novelty_energy": float(novelty_energy(nov, duration, power=1.0)),
        "T_novelty_energy2": float(novelty_energy(nov, duration, power=2.0)),
        "T_env_std": float(env_std),
        "T_env_cv": float(env_cv),
        "T_novelty_coverage": float(novelty_coverage),
        "T_silence_ratio": float(silence_ratio),
        "T_effective_duration_sec": float(effective_duration_sec),
    }


def _obj_to_plain_dict(obj: Any) -> Any:
    """Convert config-like objects to plain dict/list/scalars."""
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _obj_to_plain_dict(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_obj_to_plain_dict(v) for v in obj]
    if hasattr(obj, "__dict__"):
        return {str(k): _obj_to_plain_dict(v) for k, v in vars(obj).items() if not str(k).startswith("_")}
    return obj


def _to_namespace(obj: Any) -> Any:
    """Convert dict/list structures into SimpleNamespace recursively."""
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: _to_namespace(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [_to_namespace(v) for v in obj]
    return obj


def _compute_chord_metrics_from_audio(
    y: np.ndarray,
    sr: int,
    config: Any,
) -> Dict[str, Any]:
    """
    Compute lightweight chord fingerprints from an audio array.

    References:
      - Fujishima (1999) Realtime chord recognition of musical sound.
      - Muller (2015) Fundamentals of Music Processing (template matching + HMM smoothing).
      - Harte et al. (2005) Symbolic representation of musical chords.

    Equations (ASCII):
      - Chord template similarity: sim(c, t) = <c, t> / (||c||_2 * ||t||_2)
      - Chord turnover rate: R = N_changes / duration_sec
      - Chord entropy: H = -sum_i p_i * ln(p_i), p_i = histogram probability

    Parameter meanings:
      - analyzer.chord.*: same chord-recognition params as ChordAnalyzer.
      - analyzer.segmented.metric_overrides.chord.*: segment-only overrides.
      - y, sr: segment waveform and sample rate.
    """
    from tethys_system.analyzer.chord import ChordAnalyzer, CHORD_LABELS, parse_chord_label

    cfg_dict = _obj_to_plain_dict(config)
    if not isinstance(cfg_dict, dict):
        cfg_dict = {}
    cfg_dict = copy.deepcopy(cfg_dict)

    global_cfg = cfg_dict.setdefault("global_", {})
    if not isinstance(global_cfg, dict):
        global_cfg = {}
        cfg_dict["global_"] = global_cfg
    denoise_cfg = global_cfg.setdefault("denoising", {})
    if not isinstance(denoise_cfg, dict):
        denoise_cfg = {}
        global_cfg["denoising"] = denoise_cfg
    denoise_cfg.setdefault("enabled", False)

    analyzer_cfg = cfg_dict.setdefault("analyzer", {})
    if not isinstance(analyzer_cfg, dict):
        analyzer_cfg = {}
        cfg_dict["analyzer"] = analyzer_cfg

    chord_cfg = analyzer_cfg.setdefault("chord", {})
    if not isinstance(chord_cfg, dict):
        chord_cfg = {}
        analyzer_cfg["chord"] = chord_cfg
    chord_cfg.setdefault("enabled", True)

    filtering_cfg = chord_cfg.setdefault("filtering", {})
    if not isinstance(filtering_cfg, dict):
        filtering_cfg = {}
        chord_cfg["filtering"] = filtering_cfg
    filtering_cfg.setdefault("enabled", False)
    filtering_cfg.setdefault("highpass_cutoff", 100.0)
    filtering_cfg.setdefault("filter_order", 4)

    tuning_cfg = chord_cfg.setdefault("tuning", {})
    if not isinstance(tuning_cfg, dict):
        tuning_cfg = {}
        chord_cfg["tuning"] = tuning_cfg
    tuning_cfg.setdefault("reference_frequency", 440.0)

    outputs_cfg = chord_cfg.setdefault("outputs", {})
    if not isinstance(outputs_cfg, dict):
        outputs_cfg = {}
        chord_cfg["outputs"] = outputs_cfg
    outputs_cfg.setdefault("include_matrices", False)
    outputs_cfg.setdefault("include_details", False)
    outputs_cfg.setdefault("include_summary", True)
    outputs_cfg.setdefault("include_sequence", False)

    cfg_ns = _to_namespace(cfg_dict)
    chord_analyzer = ChordAnalyzer(audio_path="__segment__", config=cfg_ns)
    chord_df = chord_analyzer.run_from_waveform(y, sr)
    if chord_df is None or chord_df.empty:
        return {}

    row = chord_df.iloc[0]
    chord_seq = row.get("hmm_chord", [])
    if not isinstance(chord_seq, list):
        chord_seq = []
    root_seq = row.get("hmm_chord_root_pc", [])
    if not isinstance(root_seq, list):
        root_seq = []

    chord_to_idx = {label: idx for idx, label in enumerate(CHORD_LABELS)}
    chord_hist = np.zeros(24, dtype=np.float64)
    for label in chord_seq:
        idx = chord_to_idx.get(str(label), None)
        if idx is not None:
            chord_hist[idx] += 1.0
    if chord_hist.sum() > 0:
        chord_hist = chord_hist / chord_hist.sum()

    root_hist = np.zeros(12, dtype=np.float64)
    for root in root_seq:
        try:
            root_idx = int(root)
        except Exception:
            continue
        if 0 <= root_idx < 12:
            root_hist[root_idx] += 1.0
    if root_hist.sum() > 0:
        root_hist = root_hist / root_hist.sum()

    major_count = 0
    minor_count = 0
    for label in chord_seq:
        _root_pc, quality = parse_chord_label(str(label))
        if quality == "major":
            major_count += 1
        elif quality == "minor":
            minor_count += 1
    total_known = major_count + minor_count
    major_ratio = float(major_count / total_known) if total_known > 0 else 0.0
    minor_ratio = float(minor_count / total_known) if total_known > 0 else 0.0
    major_minor_ratio = float(major_count / minor_count) if minor_count > 0 else float("nan")

    entropy_value = row.get("hmm_harmonic_entropy", float("nan"))
    try:
        entropy_value = float(entropy_value)
    except Exception:
        entropy_value = float("nan")
        if chord_hist.sum() > 0:
            mask = chord_hist > 0
            entropy_value = float(-np.sum(chord_hist[mask] * np.log(chord_hist[mask])))

    turnover_hz = row.get("hmm_change_rate_hz", float("nan"))
    try:
        turnover_hz = float(turnover_hz)
    except Exception:
        turnover_hz = float("nan")

    dominant_chord = row.get("hmm_dominant_chord", None)
    dominant_ratio = row.get("hmm_dominant_ratio", float("nan"))
    try:
        dominant_ratio = float(dominant_ratio)
    except Exception:
        dominant_ratio = float("nan")
    overall_quality = row.get("hmm_overall_quality", None)
    if overall_quality is not None:
        overall_quality = str(overall_quality)

    return {
        "chord_hist_24_json": json.dumps(chord_hist.tolist(), ensure_ascii=True),
        "root_hist_12_json": json.dumps(root_hist.tolist(), ensure_ascii=True),
        "chord_n_unique": int(len(set(chord_seq))),
        "chord_turnover_hz": turnover_hz,
        "chord_entropy": entropy_value,
        "chord_major_ratio": major_ratio,
        "chord_minor_ratio": minor_ratio,
        "chord_major_minor_ratio": major_minor_ratio,
        "chord_dominant_label": dominant_chord,
        "chord_dominant_ratio": dominant_ratio,
        "chord_overall_quality": overall_quality,
    }


def compute_segment_features(
    audio_path: Union[str, Path],
    intervals: List[Tuple[float, float]],
    config: Any,
    analyzers: Optional[List[str]] = None,
) -> pd.DataFrame:
    """
    Compute features for specific time intervals.
    
    Parameters
    ----------
    audio_path : str or Path
        Path to audio file
    intervals : List[Tuple[float, float]]
        Time intervals to analyze [(start, end), ...]
    config : dict
        Full analyzer configuration
    analyzers : List[str], optional
        Which analyzers to run (default: harmonic_topology, acoustic)
    
    Returns
    -------
    pd.DataFrame
        Features computed for each interval
    """
    if analyzers is None:
        analyzers = ["harmonic_topology", "acoustic"]
    
    if not intervals:
        return pd.DataFrame()
    
    results_list = []
    
    for start_sec, end_sec in intervals:
        # Load audio segment
        y, sr = _load_audio_segment(audio_path, start_sec, end_sec)
        
        if len(y) == 0:
            continue
        
        segment_result = {
            "start_sec": start_sec,
            "end_sec": end_sec,
            "duration_sec": end_sec - start_sec,
        }
        
        # Run harmonic topology analyzer
        if "harmonic_topology" in analyzers:
            try:
                ht_result = _compute_harmonic_topology_metrics_from_audio(y=y, sr=sr, config=config)
                for key, value in ht_result.items():
                    if isinstance(value, (np.integer, np.floating, np.bool_)):
                        try:
                            value = value.item()
                        except Exception:
                            pass
                    if isinstance(value, (bool, int, float, str)) or value is None:
                        segment_result[f"ht_{key}"] = value
            except Exception as e:
                segment_result["ht_error"] = str(e)
        
        # Run acoustic analyzer
        if "acoustic" in analyzers:
            try:
                ac_result = _compute_acoustic_metrics_from_audio(y=y, sr=sr, config=config)
                for key, value in ac_result.items():
                    if isinstance(value, (np.integer, np.floating, np.bool_)):
                        try:
                            value = value.item()
                        except Exception:
                            pass
                    if isinstance(value, (bool, int, float, str)) or value is None:
                        segment_result[f"ac_{key}"] = value
            except Exception as e:
                segment_result["ac_error"] = str(e)

        # Run eventfulness analyzer (T metrics)
        if "eventfulness" in analyzers:
            try:
                ev_result = _compute_eventfulness_metrics_from_audio(y=y, sr=sr, config=config)
                for key, value in ev_result.items():
                    if isinstance(value, (np.integer, np.floating, np.bool_)):
                        try:
                            value = value.item()
                        except Exception:
                            pass
                    if isinstance(value, (bool, int, float, str)) or value is None:
                        segment_result[f"ev_{key}"] = value
            except Exception as e:
                segment_result["ev_error"] = str(e)

        # Run chord analyzer (lightweight chord fingerprints)
        if "chord" in analyzers:
            try:
                ch_result = _compute_chord_metrics_from_audio(y=y, sr=sr, config=config)
                for key, value in ch_result.items():
                    if isinstance(value, (np.integer, np.floating, np.bool_)):
                        try:
                            value = value.item()
                        except Exception:
                            pass
                    if isinstance(value, (bool, int, float, str)) or value is None:
                        segment_result[f"ch_{key}"] = value
            except Exception as e:
                segment_result["ch_error"] = str(e)
        
        results_list.append(segment_result)
    
    return pd.DataFrame(results_list)


def run_segment_analysis(
    audio_path: Union[str, Path],
    birdnet_result: Union[pd.DataFrame, Dict[str, Any]],
    config: Dict[str, Any],
    min_gap_sec: float = 0.5,
    padding_sec: float = 0.2,
    min_segment_sec: float = 1.0,
    confidence_threshold: float = 0.1,
    analyzers: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Main entry point: segment audio and compute features for both segments.
    
    This is the primary function for AAH (Acoustic Adaptation Hypothesis) analysis.
    It separates an audio recording into background segments (no bird vocalizations)
    and bird segments (containing bird vocalizations), then computes harmonic
    structure metrics (F12_5, F12_4, etc.) for each independently.
    
    Parameters
    ----------
    audio_path : str or Path
        Path to audio file
    birdnet_result : pd.DataFrame or dict
        BirdNET analyzer output with 'all_detections' field
    config : dict
        Full analyzer configuration
    min_gap_sec : float
        Minimum gap between bird events to merge (default 0.5s)
    padding_sec : float
        Padding around bird events (default 0.2s)
    min_segment_sec : float
        Minimum segment duration to analyze (default 1.0s)
    confidence_threshold : float
        Minimum BirdNET confidence to include (default 0.1)
    analyzers : List[str], optional
        Which analyzers to run (default: harmonic_topology, acoustic)
    
    Returns
    -------
    Dict with keys:
        - 'background': DataFrame with background segment features
        - 'bird': DataFrame with bird segment features
        - 'segmentation': SegmentationResult metadata
        - 'audio_path': Original audio path
    """
    import librosa
    
    audio_path = Path(audio_path)
    
    # Get audio duration
    duration_sec = librosa.get_duration(path=str(audio_path))
    
    # Extract bird events from BirdNET result
    bird_events = extract_bird_events(
        birdnet_result,
        confidence_threshold=confidence_threshold,
    )
    
    # Segment the audio
    segmentation = segment_audio(
        duration_sec=duration_sec,
        bird_events=bird_events,
        min_gap_sec=min_gap_sec,
        padding_sec=padding_sec,
        min_segment_sec=min_segment_sec,
    )
    
    # Compute features for background segments
    background_df = compute_segment_features(
        audio_path=audio_path,
        intervals=segmentation.background_intervals,
        config=config,
        analyzers=analyzers,
    )
    if not background_df.empty:
        background_df["segment_type"] = "background"
    
    # Compute features for bird segments
    bird_df = compute_segment_features(
        audio_path=audio_path,
        intervals=segmentation.bird_intervals,
        config=config,
        analyzers=analyzers,
    )
    if not bird_df.empty:
        bird_df["segment_type"] = "bird"
    
    # Combine into single DataFrame
    combined_df = pd.concat([background_df, bird_df], ignore_index=True)
    if not combined_df.empty:
        combined_df["audio_path"] = str(audio_path)
    
    return {
        "background": background_df,
        "bird": bird_df,
        "combined": combined_df,
        "segmentation": segmentation.to_dict(),
        "audio_path": str(audio_path),
    }


def aggregate_segment_features(
    segment_df: pd.DataFrame,
    agg_method: Literal["mean", "median", "weighted"] = "mean",
) -> pd.Series:
    """
    Aggregate features across multiple segments of the same type.
    
    Parameters
    ----------
    segment_df : pd.DataFrame
        DataFrame with segment features (from compute_segment_features)
    agg_method : str
        'mean': Simple average
        'median': Median values
        'weighted': Duration-weighted average
    
    Returns
    -------
    pd.Series
        Aggregated features
    """
    if segment_df.empty:
        return pd.Series(dtype=float)
    
    # Get numeric columns only
    numeric_cols = segment_df.select_dtypes(include=[np.number]).columns.tolist()
    
    # Remove time-related columns from aggregation
    exclude_cols = {"start_sec", "end_sec"}
    feature_cols = [c for c in numeric_cols if c not in exclude_cols]
    
    if agg_method == "mean":
        return segment_df[feature_cols].mean()
    elif agg_method == "median":
        return segment_df[feature_cols].median()
    elif agg_method == "weighted":
        # Weight by duration
        durations = segment_df["duration_sec"].values
        total_duration = durations.sum()
        if total_duration <= 0:
            return segment_df[feature_cols].mean()
        
        weights = durations / total_duration
        aggregated = {}
        for col in feature_cols:
            if col == "duration_sec":
                aggregated[col] = total_duration
            else:
                values = segment_df[col].values
                aggregated[col] = np.sum(values * weights)
        return pd.Series(aggregated)
    else:
        raise ValueError(f"Unknown aggregation method: {agg_method}")
