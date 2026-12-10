"""
Five-Mode Time Window Slicing Engine for Tethys Harmony Studio.

Supports five musical and ecoacoustic segmentation paradigms:
    1. fixed_sliding            - Uniform sliding windows (reuses segmented._fixed_windows)
    2. beat_aligned             - Bar/beat-synchronized windows via madmom/librosa beat tracking
    3. event_adaptive           - Spectral flux novelty peak or BirdNET foreground/background windows
    4. harmonic_change_adaptive - Harte (2006) Harmonic Change Detection Function (HCDF) windows
    5. custom_intervals         - User-defined interactive brush intervals

References:
    - Pijanowski, B. C. et al. (2011). Soundscape Ecology. BioScience.
    - Bello, J. P. et al. (2005). A Tutorial on Onset Detection in Music Signals. IEEE TSAP.
    - Harte, C., Sandler, M., & Gasser, M. (2006). Detecting harmonic change in musical audio. ACM MM.
    - Bock, S., Krebs, F., & Widmer, G. (2016). Joint Beat and Downbeat Tracking with
      Recurrent Neural Networks. ISMIR.
"""
from __future__ import annotations

import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

warnings.filterwarnings("ignore", category=UserWarning, module="madmom")

import librosa
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

from tethys_system.analyzer.segmented import _fixed_windows
from tethys_system.core.temporal_event import (
    NoveltyParams,
    PeakPickingParams,
    pick_peaks,
    spectral_flux_novelty,
)
from tethys_system.postprocess.segment_background_bird import (
    BirdEvent,
    segment_audio,
)
from tethys_harmony_studio.engine.audio_cache import CachedAudioFeatures


WindowMode = Literal[
    "fixed_sliding",
    "beat_aligned",
    "event_adaptive",
    "harmonic_change_adaptive",
    "custom_intervals",
]


@dataclass
class TimeWindow:
    """Represents a single time analysis window with both second and STFT frame bounds."""
    window_id: int
    start_sec: float
    end_sec: float
    duration_sec: float
    frame_start: int
    frame_end: int
    n_frames: int
    mode: str
    segment_type: str = "window"
    label: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert TimeWindow to a JSON-serializable dictionary."""
        return asdict(self)


def _intervals_to_time_windows(
    cache_entry: CachedAudioFeatures,
    raw_intervals: Sequence[Tuple[float, float, str, str]],
    mode: str,
) -> List[TimeWindow]:
    """
    Convert (start_sec, end_sec, segment_type, label) tuples into validated
    TimeWindow objects with exact STFT frame boundaries [frame_start, frame_end).

    Equations (ASCII):
        frame_start = clip(round(start_sec * feature_rate), 0, T - 1)
        frame_end   = clip(max(frame_start + 1, round(end_sec * feature_rate)), 1, T)
    """
    T = cache_entry.n_frames
    dur = cache_entry.duration_sec
    windows: List[TimeWindow] = []

    if T <= 0 or dur <= 0.0:
        return windows

    wid = 0
    for s_raw, e_raw, seg_type, lbl in raw_intervals:
        s = max(0.0, min(dur, float(s_raw)))
        e = max(0.0, min(dur, float(e_raw)))
        if e - s <= 1e-4:
            continue

        f_start = cache_entry.time_to_frame(s)
        f_end = cache_entry.time_to_frame(e)
        if f_start >= T:
            f_start = T - 1
        if f_end <= f_start:
            f_end = min(T, f_start + 1)

        actual_label = lbl if lbl else f"W{wid + 1:02d}"
        windows.append(
            TimeWindow(
                window_id=wid,
                start_sec=round(s, 4),
                end_sec=round(e, 4),
                duration_sec=round(e - s, 4),
                frame_start=int(f_start),
                frame_end=int(f_end),
                n_frames=int(f_end - f_start),
                mode=mode,
                segment_type=seg_type,
                label=actual_label,
            )
        )
        wid += 1

    return windows


def _enforce_duration_bounds(
    boundaries: Sequence[float],
    duration_sec: float,
    min_window_sec: float,
    max_window_sec: float,
    max_segments: int = 500,
) -> List[Tuple[float, float]]:
    """
    Convert a list of boundary timestamps into contiguous intervals [s, e] that
    respect [min_window_sec, max_window_sec].
    """
    if duration_sec <= 0.0:
        return []

    min_w = max(0.1, float(min_window_sec))
    max_w = max(min_w * 1.5, float(max_window_sec))

    pts = sorted(set([0.0, float(duration_sec)] + [
        max(0.0, min(float(duration_sec), float(b))) for b in boundaries
    ]))

    # Step 1: Merge intervals shorter than min_window_sec
    merged_pts = [pts[0]]
    for p in pts[1:]:
        if (p - merged_pts[-1]) >= min_w or p == pts[-1]:
            merged_pts.append(p)
    if len(merged_pts) >= 2 and (merged_pts[-1] - merged_pts[-2]) < min_w and len(merged_pts) > 2:
        merged_pts.pop(-2)

    # Step 2: Subdivide intervals longer than max_window_sec
    final_intervals: List[Tuple[float, float]] = []
    for i in range(len(merged_pts) - 1):
        s, e = merged_pts[i], merged_pts[i + 1]
        span = e - s
        if span <= 1e-4:
            continue
        if span > max_w:
            n_sub = int(np.ceil(span / max_w))
            sub_edges = np.linspace(s, e, n_sub + 1)
            for j in range(n_sub):
                if len(final_intervals) < max_segments:
                    final_intervals.append((float(sub_edges[j]), float(sub_edges[j + 1])))
        else:
            if len(final_intervals) < max_segments:
                final_intervals.append((float(s), float(e)))

    return final_intervals


def extract_beats_for_cache(cache_entry: CachedAudioFeatures) -> np.ndarray:
    """
    Extract and cache beat timestamps (in seconds) using madmom RNNBeatProcessor
    when a physical file is available, with fallback to librosa.beat.beat_track.

    References:
        - Bock, S. et al. (2016). Joint Beat and Downbeat Tracking with RNNs. ISMIR.
        - Ellis, D. P. W. (2007). Beat tracking by dynamic programming. JNMR.

    Equations (ASCII):
        Objective: max_{t_1..t_B} sum_k O(t_k) - alpha * sum_k (log((t_k - t_{k-1}) / tau))^2

    Parameters:
        cache_entry (CachedAudioFeatures): Cached audio features instance.

    Returns:
        np.ndarray: 1D sorted array of beat times in seconds.
    """
    if cache_entry.beat_times is not None and len(cache_entry.beat_times) >= 2:
        return cache_entry.beat_times

    beats: np.ndarray = np.zeros(0, dtype=np.float64)
    p = Path(cache_entry.file_path)

    # Try madmom RNNBeatProcessor + BeatTrackingProcessor first on real files
    if p.is_file() and cache_entry.duration_sec <= 90.0:
        try:
            from madmom.features.beats import BeatTrackingProcessor, RNNBeatProcessor
            act = RNNBeatProcessor()(str(p))
            proc = BeatTrackingProcessor(fps=100)
            beats = np.asarray(proc(act), dtype=np.float64)
        except Exception:
            beats = np.zeros(0, dtype=np.float64)

    # Fallback to librosa beat_track on cached waveform
    if len(beats) < 2 and cache_entry.n_samples > 0:
        try:
            _tempo, beat_frames = librosa.beat.beat_track(
                y=cache_entry.waveform,
                sr=cache_entry.sr,
                hop_length=512,
            )
            beats = librosa.frames_to_time(beat_frames, sr=cache_entry.sr, hop_length=512)
        except Exception:
            beats = np.zeros(0, dtype=np.float64)

    # If signal is pure continuous tone without rhythmic transients, provide steady 120 BPM grid
    if len(beats) < 2 and cache_entry.duration_sec > 0.0:
        beats = np.arange(0.0, cache_entry.duration_sec, 0.5, dtype=np.float64)

    cache_entry.beat_times = beats
    return beats


def compute_hcdf_curve(
    cache_entry: CachedAudioFeatures,
    smoothing_sigma_frames: float = 4.0,
    delta_frames: int = 2,
) -> np.ndarray:
    """
    Compute the Harmonic Change Detection Function (HCDF) over frame-level
    6D tonal centroids and Fourier phasors.

    References:
        - Harte, C., Sandler, M., & Gasser, M. (2006). Detecting harmonic change
          in musical audio. ACM Multimedia Workshop, pp. 21-26.

    Equations (ASCII):
        zeta_smooth[d, t] = (G_sigma * zeta[d, :])[t]
        HCDF[t] = sqrt( sum_{d=1}^{6} (zeta_smooth[d, t + delta] - zeta_smooth[d, t - delta])^2 )

    Parameters:
        cache_entry (CachedAudioFeatures): Cached audio features.
        smoothing_sigma_frames (float): Gaussian temporal smoothing standard deviation in frames.
        delta_frames (int): Context offset in frames for finite difference.

    Returns:
        np.ndarray: Normalized HCDF curve in [0, 1] of shape (T,).
    """
    chroma = cache_entry.get_chroma("12tet")
    T = chroma.shape[1]
    if T < 3:
        return np.zeros(T, dtype=np.float64)

    chroma_l1 = librosa.util.normalize(chroma, norm=1, axis=0)
    tonnetz_6d = librosa.feature.tonnetz(chroma=chroma_l1)  # (6, T)

    sigma = max(0.5, float(smoothing_sigma_frames))
    smoothed = gaussian_filter1d(tonnetz_6d, sigma=sigma, axis=1, mode="nearest")

    d = max(1, min(T // 3, int(delta_frames)))
    padded = np.pad(smoothed, ((0, 0), (d, d)), mode="edge")
    diff = padded[:, 2 * d:] - padded[:, :-2 * d]  # (6, T)
    hcdf = np.linalg.norm(diff, axis=0)

    max_v = float(np.max(hcdf))
    if max_v > 1e-12:
        hcdf = hcdf / max_v
    return hcdf.astype(np.float64)


def slice_time_windows(
    cache_entry: CachedAudioFeatures,
    mode: WindowMode = "fixed_sliding",
    *,
    # fixed_sliding params
    window_sec: float = 4.0,
    hop_sec: float = 2.0,
    min_segment_sec: float = 0.5,
    max_segments: int = 500,
    # beat_aligned params
    beats_per_window: int = 4,
    beat_hop: Optional[int] = None,
    # event_adaptive params
    event_sub_mode: Literal["novelty_peaks", "birdnet_segments"] = "novelty_peaks",
    min_window_sec: float = 1.0,
    max_window_sec: float = 10.0,
    bird_events: Optional[List[BirdEvent]] = None,
    # harmonic_change_adaptive params
    smoothing_sigma_frames: float = 3.0,
    peak_prominence: float = 0.12,
    # custom_intervals params
    custom_intervals: Optional[Sequence[Tuple[float, float]]] = None,
) -> List[TimeWindow]:
    """
    Slice cached audio into TimeWindow segments using one of the 5 supported modes.

    Parameters:
        cache_entry (CachedAudioFeatures): Precomputed audio feature cache.
        mode (WindowMode): Segmentation mode identifier.

    Returns:
        List[TimeWindow]: Monotonically ordered, validated list of TimeWindow objects.
    """
    dur = cache_entry.duration_sec
    if dur <= 0.0 or cache_entry.n_frames <= 0:
        return []

    raw_intervals: List[Tuple[float, float, str, str]] = []

    if mode == "fixed_sliding":
        eff_min = min(float(min_segment_sec), float(window_sec), dur)
        pairs = _fixed_windows(
            duration_sec=dur,
            window_sec=float(window_sec),
            hop_sec=float(hop_sec),
            min_segment_sec=max(0.05, eff_min),
            max_segments=int(max_segments),
        )
        if not pairs:
            pairs = [(0.0, dur)]
        for i, (s, e) in enumerate(pairs):
            raw_intervals.append((s, e, "window", f"W{i + 1:02d}"))

    elif mode == "beat_aligned":
        beats = extract_beats_for_cache(cache_entry)
        bpw = max(1, int(beats_per_window))
        bhop = max(1, int(beat_hop if beat_hop is not None else bpw))

        # Include 0.0 and dur if needed
        all_edges = [0.0] if (len(beats) == 0 or beats[0] > 0.25) else []
        all_edges.extend(float(b) for b in beats if 0.0 <= b <= dur)
        if not all_edges or (dur - all_edges[-1]) > 0.25:
            all_edges.append(dur)

        idx = 0
        bar_num = 1
        while idx < len(all_edges) - 1 and len(raw_intervals) < int(max_segments):
            end_idx = min(len(all_edges) - 1, idx + bpw)
            s = all_edges[idx]
            e = all_edges[end_idx]
            if (e - s) >= min(0.2, dur):
                raw_intervals.append((s, e, "beat_bar", f"Bar{bar_num:02d}"))
                bar_num += 1
            idx += bhop
            if end_idx == len(all_edges) - 1 and idx >= end_idx:
                break

        if not raw_intervals:
            raw_intervals.append((0.0, dur, "beat_bar", "Bar01"))

    elif mode == "event_adaptive":
        if event_sub_mode == "birdnet_segments":
            b_events = bird_events or []
            seg_res = segment_audio(
                duration_sec=dur,
                bird_events=b_events,
                min_gap_sec=0.4,
                padding_sec=0.15,
                min_segment_sec=min(float(min_window_sec), dur * 0.5),
            )
            combined: List[Tuple[float, float, str]] = []
            for s, e in seg_res.bird_intervals:
                combined.append((s, e, "bird"))
            for s, e in seg_res.background_intervals:
                combined.append((s, e, "background"))
            combined.sort(key=lambda x: x[0])

            # Subdivide any excessively long background/bird segment directly without dropping early offsets
            max_w_eff = max(max(0.2, float(min_window_sec)), float(max_window_sec))
            for s, e, stype in combined:
                span = e - s
                if span <= 0.05:
                    continue
                lbl_prefix = "Bird" if stype == "bird" else "Bg"
                if span > max_w_eff:
                    n_sub = int(np.ceil(span / max_w_eff))
                    sub_edges = np.linspace(s, e, n_sub + 1)
                    for j in range(n_sub):
                        if len(raw_intervals) < int(max_segments):
                            raw_intervals.append((
                                float(sub_edges[j]),
                                float(sub_edges[j + 1]),
                                stype,
                                f"{lbl_prefix}{len(raw_intervals) + 1:02d}",
                            ))
                else:
                    if len(raw_intervals) < int(max_segments):
                        raw_intervals.append((float(s), float(e), stype, f"{lbl_prefix}{len(raw_intervals) + 1:02d}"))
        else:
            # novelty_peaks sub-mode reusing tethys_system.core.temporal_event
            if cache_entry.novelty_curve is None:
                nov_params = NoveltyParams(stft=cache_entry.stft_params)
                nov, fr = spectral_flux_novelty(cache_entry.waveform, cache_entry.sr, nov_params)
                cache_entry.novelty_curve = nov
                cache_entry.novelty_rate = fr
            else:
                nov = cache_entry.novelty_curve
                fr = cache_entry.novelty_rate or cache_entry.feature_rate

            pp = PeakPickingParams(
                height_method="mean",
                height_scale=1.05,
                min_distance_sec=max(0.25, float(min_window_sec)),
            )
            peak_frames = pick_peaks(nov, fr, pp)
            peak_times = [float(pf) / float(fr) for pf in peak_frames]
            pairs = _enforce_duration_bounds(
                peak_times,
                duration_sec=dur,
                min_window_sec=min(float(min_window_sec), dur * 0.5),
                max_window_sec=float(max_window_sec),
                max_segments=int(max_segments),
            )
            for i, (s, e) in enumerate(pairs):
                raw_intervals.append((s, e, "event", f"Ev{i + 1:02d}"))

        if not raw_intervals:
            raw_intervals.append((0.0, dur, "event", "Ev01"))

    elif mode == "harmonic_change_adaptive":
        hcdf = compute_hcdf_curve(
            cache_entry,
            smoothing_sigma_frames=float(smoothing_sigma_frames),
        )
        min_dist_frames = max(1, int(round(float(min_window_sec) * cache_entry.feature_rate)))
        peaks, _props = find_peaks(
            hcdf,
            prominence=float(peak_prominence),
            distance=min_dist_frames,
        )
        peak_times = [float(p) / float(cache_entry.feature_rate) for p in peaks]
        pairs = _enforce_duration_bounds(
            peak_times,
            duration_sec=dur,
            min_window_sec=min(float(min_window_sec), dur * 0.5),
            max_window_sec=max(float(max_window_sec), 12.0),
            max_segments=int(max_segments),
        )
        for i, (s, e) in enumerate(pairs):
            raw_intervals.append((s, e, "harmonic_section", f"HSec{i + 1:02d}"))

        if not raw_intervals:
            raw_intervals.append((0.0, dur, "harmonic_section", "HSec01"))

    elif mode == "custom_intervals":
        if not custom_intervals:
            raw_intervals.append((0.0, dur, "custom", "Cust01"))
        else:
            sorted_cust = sorted(custom_intervals, key=lambda x: float(x[0]))
            for i, (s, e) in enumerate(sorted_cust):
                cs = max(0.0, min(dur, float(s)))
                ce = max(0.0, min(dur, float(e)))
                if ce > cs + 1e-4:
                    raw_intervals.append((cs, ce, "custom", f"Cust{i + 1:02d}"))
            if not raw_intervals:
                raw_intervals.append((0.0, dur, "custom", "Cust01"))

    else:
        raise ValueError(f"Unsupported window slicing mode: {mode}")

    return _intervals_to_time_windows(cache_entry, raw_intervals, mode=mode)
