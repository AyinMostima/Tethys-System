"""
Multi-Resolution Audio & Feature Cache Engine for Tethys Harmony Studio.

Implements single-pass STFT/Chroma extraction, multi-resolution waveform
pyramids (L0/L1/L2) for 60FPS UI rendering, and O(1) prefix-sum (cumsum)
window accelerators for real-time (< 10 ms) window re-slicing.

References:
    - Muller, M. (2015). Fundamentals of Music Processing. Springer.
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
    - Dubnov, S. (2004). Generalization of spectral flatness measure for
      non-Gaussian linear processes. IEEE Signal Processing Letters.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

import numpy as np

from tethys_system.core.chroma_backend import ChromaConfig, compute_chroma_unified
from tethys_system.core.fourier_balance import _trig_mats_general
from tethys_system.core.pcset_backend import (
    PCSetParams,
    STFTParams,
    _freq_to_pc,
    compute_spectral_flatness,
    stft_power,
)
from tethys_system.core.tuning_systems import get_tuning_system
from tethys_system.utils.audio import load_audio


DEFAULT_PYRAMID_LEVELS: Dict[str, int] = {
    "L0": 2000,
    "L1": 8000,
    "L2": 32000,
}


def build_waveform_pyramid(
    y: np.ndarray,
    sr: int,
    levels: Optional[Dict[str, int]] = None,
) -> Dict[str, Dict[str, Any]]:
    """
    Compute a multi-resolution min/max/RMS waveform envelope pyramid.

    References:
        - Audio Waveform Visualization Standard (BBC Audiowaveform / WebAudio Peak Pyramid):
          Multi-scale min/max decimation for alias-free 60FPS zooming.

    Equations (ASCII):
        For bin i covering sample range [s_i, e_i):
            min_peak[i] = min_{n in [s_i, e_i)} y[n]
            max_peak[i] = max_{n in [s_i, e_i)} y[n]
            rms[i]      = sqrt( (1 / (e_i - s_i)) * sum_{n in [s_i, e_i)} y[n]^2 )

    Parameters:
        y (np.ndarray): Mono audio waveform array, shape (N_samples,).
        sr (int): Sampling rate in Hz.
        levels (Optional[Dict[str, int]]): Mapping from level name (L0, L1, L2)
            to target number of time bins.

    Returns:
        Dict[str, Dict[str, Any]]: Multi-level pyramid dictionary containing
            'n_bins', 'min_peaks', 'max_peaks', 'rms_envelope', and 'duration_sec'.
    """
    lvls = levels or DEFAULT_PYRAMID_LEVELS
    y_arr = np.asarray(y, dtype=np.float64).ravel()
    n_samples = len(y_arr)
    duration_sec = float(n_samples) / float(sr) if sr > 0 else 0.0

    pyramid: Dict[str, Dict[str, Any]] = {}
    if n_samples == 0:
        for k, target_bins in lvls.items():
            pyramid[k] = {
                "n_bins": 0,
                "target_bins": int(target_bins),
                "duration_sec": 0.0,
                "min_peaks": [],
                "max_peaks": [],
                "rms_envelope": [],
            }
        return pyramid

    y_sq = y_arr * y_arr
    for level_name, target_bins in lvls.items():
        n_bins = min(int(target_bins), n_samples)
        edges = np.linspace(0, n_samples, n_bins + 1, dtype=np.int64)
        starts = edges[:-1]
        counts = np.maximum(1, np.diff(edges)).astype(np.float64)

        min_peaks = np.minimum.reduceat(y_arr, starts)
        max_peaks = np.maximum.reduceat(y_arr, starts)
        rms_env = np.sqrt(np.add.reduceat(y_sq, starts) / counts)

        t_grid = np.linspace(0.0, duration_sec, n_bins, endpoint=False) if n_bins > 0 else np.zeros(0)
        min_list = np.round(min_peaks, 4).tolist()
        max_list = np.round(max_peaks, 4).tolist()
        rms_list = np.round(rms_env, 4).tolist()
        t_list = np.round(t_grid, 4).tolist()
        pyramid[level_name] = {
            "n_bins": int(n_bins),
            "target_bins": int(target_bins),
            "duration_sec": round(duration_sec, 6),
            "times": t_list,
            "min": min_list,
            "max": max_list,
            "rms": rms_list,
            "min_peaks": min_list,
            "max_peaks": max_list,
            "rms_envelope": rms_list,
        }

    return pyramid


@dataclass
class CachedAudioFeatures:
    """
    In-memory cached audio representation with O(1) prefix-sum accelerators
    and lazy multi-tuning / Fourier frame projections.
    """
    audio_id: str
    file_path: str
    file_name: str
    sr: int
    n_samples: int
    duration_sec: float
    n_fft: int
    hop_length: int
    feature_rate: float
    frame_times: np.ndarray
    waveform: np.ndarray
    waveform_pyramid: Dict[str, Dict[str, Any]]
    stft_params: STFTParams
    pc_params_base: PCSetParams
    S_power: np.ndarray
    freqs: np.ndarray
    chroma_by_tuning: Dict[str, np.ndarray] = field(default_factory=dict)
    chroma_cumsum_by_tuning: Dict[str, np.ndarray] = field(default_factory=dict)
    frame_psd_sum: np.ndarray = field(default_factory=lambda: np.zeros(0))
    frame_arith_mean_cumsum: np.ndarray = field(default_factory=lambda: np.zeros(0))
    frame_log_mean_cumsum: np.ndarray = field(default_factory=lambda: np.zeros(0))
    frame_spectral_flatness: np.ndarray = field(default_factory=lambda: np.zeros(0))
    fourier_frame_cache: Dict[Tuple[str, str], Dict[str, np.ndarray]] = field(default_factory=dict)
    beat_times: Optional[np.ndarray] = None
    novelty_curve: Optional[np.ndarray] = None
    novelty_rate: Optional[float] = None

    @property
    def y(self) -> np.ndarray:
        """Alias for 1D mono waveform array."""
        return self.waveform

    @property
    def n_frames(self) -> int:
        """Total number of STFT/Chroma frames T."""
        return int(self.S_power.shape[1]) if self.S_power.ndim == 2 else 0

    def time_to_frame(self, time_sec: float) -> int:
        """
        Convert a timestamp in seconds to a clamped STFT frame index in [0, T].

        Equations (ASCII):
            frame_idx = clip(round(time_sec * feature_rate), 0, T)
        """
        if self.n_frames == 0:
            return 0
        idx = int(round(float(time_sec) * float(self.feature_rate)))
        return max(0, min(self.n_frames, idx))

    def get_chroma(self, tuning: str = "12tet") -> np.ndarray:
        """
        Retrieve (or lazily compute and cache) the (N_pc, T) chroma matrix
        for the specified tuning system ('12tet', '24tet', 'just', 'pythagorean').

        References:
            - Muller, M. (2015). Fundamentals of Music Processing. Springer.
            - Sethares, W. (2005). Tuning, Timbre, Spectrum, Scale. Springer.

        Equations (ASCII):
            chroma[pc, t] = sum_{k: freq_to_pc(f_k) == pc} S_power[k, t]

        Parameters:
            tuning (str): Tuning system identifier.

        Returns:
            np.ndarray: Chroma matrix of shape (N_pc, T).
        """
        key = tuning.lower().strip()
        if key in self.chroma_by_tuning:
            return self.chroma_by_tuning[key]

        tuning_obj = get_tuning_system(key)
        n_pc = tuning_obj.n_pitch_classes

        nyq = 0.5 * float(self.sr)
        f_min = max(1.0, min(float(self.pc_params_base.f_min), nyq))
        f_max_raw = self.pc_params_base.f_max if self.pc_params_base.f_max is not None else nyq
        f_max = max(f_min + 1.0, min(float(f_max_raw), nyq))

        # Align PC=0 to C (9 semitones below A4=440Hz) so CHROMA_LABELS ['C'..'B'] matches PC 0..11
        f_ref_c = float(self.pc_params_base.f_ref) * (2.0 ** (-9.0 / 12.0))
        pc_params = PCSetParams(
            f_ref=f_ref_c,
            f_min=f_min,
            f_max=f_max,
            rounding=self.pc_params_base.rounding,
            tuning_system=key,
        )

        bin_to_pc = _freq_to_pc(self.freqs, self.sr, pc_params)
        T = self.n_frames
        scale = 1.0 / float(max(1, self.n_fft * self.n_fft))
        chroma = np.zeros((n_pc, T), dtype=np.float64)
        for pc in range(n_pc):
            idx = np.where(bin_to_pc == pc)[0]
            if idx.size > 0:
                chroma[pc, :] = np.sum(self.S_power[idx, :], axis=0) * scale

        cumsum = np.zeros((n_pc, T + 1), dtype=np.float64)
        if T > 0:
            np.cumsum(chroma, axis=1, dtype=np.float64, out=cumsum[:, 1:])

        self.chroma_by_tuning[key] = chroma
        self.chroma_cumsum_by_tuning[key] = cumsum
        return chroma

    def get_unified_chroma_librosa(self) -> np.ndarray:
        """
        Compute and cache standard 12-TET chroma via tethys_system.core.chroma_backend.compute_chroma_unified.

        References:
            - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
            - tethys_system/core/chroma_backend.py (Unified Chroma Backend).

        Equations (ASCII):
            C_librosa = compute_chroma_unified(y, sr, ChromaConfig(backend='librosa_chroma_stft'))

        Returns:
            np.ndarray: 12 x T raw chroma matrix from the unified librosa backend.
        """
        key = "12tet_librosa_unified"
        if key in self.chroma_by_tuning:
            return self.chroma_by_tuning[key]

        cfg = ChromaConfig(
            n_fft=self.stft_params.n_fft,
            hop_length=self.stft_params.hop_length,
            window=self.stft_params.window,
            center=self.stft_params.center,
            f_ref=float(self.pc_params_base.f_ref),
            backend="librosa_chroma_stft",
        )
        chroma, _ = compute_chroma_unified(self.waveform, self.sr, config=cfg)
        T = chroma.shape[1]
        cumsum = np.zeros((chroma.shape[0], T + 1), dtype=np.float64)
        if T > 0:
            np.cumsum(chroma, axis=1, dtype=np.float64, out=cumsum[:, 1:])
        self.chroma_by_tuning[key] = chroma
        self.chroma_cumsum_by_tuning[key] = cumsum
        return chroma

    def get_chroma_cumsum(self, tuning: str = "12tet") -> np.ndarray:
        """Return the (N_pc, T + 1) prefix-sum matrix for O(1) window range queries."""
        key = tuning.lower().strip()
        if key not in self.chroma_cumsum_by_tuning:
            self.get_chroma(key)
        return self.chroma_cumsum_by_tuning[key]

    def get_window_chroma_sum(
        self,
        f_start: int,
        f_end: int,
        tuning: str = "12tet",
    ) -> np.ndarray:
        """
        Compute exact sum of chroma vectors over frame interval [f_start, f_end)
        in O(1) time using precomputed 1D prefix sums.

        References:
            - Crow, F. C. (1984). Summed-area tables for texture mapping. SIGGRAPH.

        Equations (ASCII):
            sum_{t = f_start}^{f_end - 1} C[p, t] = CumSum[p, f_end] - CumSum[p, f_start]

        Parameters:
            f_start (int): Inclusive start frame index.
            f_end (int): Exclusive end frame index.
            tuning (str): Tuning system name.

        Returns:
            np.ndarray: 1D pitch-class energy sum vector of shape (N_pc,).
        """
        cumsum = self.get_chroma_cumsum(tuning)
        T = self.n_frames
        s = max(0, min(T, int(f_start)))
        e = max(s, min(T, int(f_end)))
        if e <= s:
            return np.zeros(cumsum.shape[0], dtype=np.float64)
        return cumsum[:, e] - cumsum[:, s]

    def get_window_spectral_flatness(self, f_start: int, f_end: int, eps: float = 1e-12) -> float:
        """
        Compute exact Wiener entropy (spectral flatness) over frame interval [f_start, f_end)
        in O(1) time using precomputed log-mean and arithmetic-mean prefix sums.

        References:
            - Dubnov, S. (2004). Generalization of spectral flatness measure
              for non-Gaussian linear processes. IEEE Signal Processing Letters.

        Equations (ASCII):
            log_mean   = (LogMeanCum[f_end] - LogMeanCum[f_start]) / (f_end - f_start)
            arith_mean = (ArithMeanCum[f_end] - ArithMeanCum[f_start]) / (f_end - f_start)
            SF         = min(1.0, exp(log_mean) / arith_mean)

        Parameters:
            f_start (int): Inclusive start frame index.
            f_end (int): Exclusive end frame index.
            eps (float): Numerical floor matching pcset_backend.compute_spectral_flatness.

        Returns:
            float: Spectral flatness in [0, 1].
        """
        T = self.n_frames
        s = max(0, min(T, int(f_start)))
        e = max(s, min(T, int(f_end)))
        n_win = e - s
        if n_win <= 0:
            return 0.0

        arith_mean = float(self.frame_arith_mean_cumsum[e] - self.frame_arith_mean_cumsum[s]) / float(n_win)
        if arith_mean <= eps:
            return 0.0

        log_mean = float(self.frame_log_mean_cumsum[e] - self.frame_log_mean_cumsum[s]) / float(n_win)
        geom_mean = float(np.exp(log_mean))
        return min(1.0, geom_mean / arith_mean)

    def get_fourier_frame_series(
        self,
        tuning: str = "12tet",
        norm: Literal["l2", "l1", "max"] = "l2",
    ) -> Dict[str, np.ndarray]:
        """
        Retrieve or precompute frame-level Fourier balance phasor projections X_{b,t}, Y_{b,t}
        and magnitudes F_{b,t} along with their temporal prefix sums.

        References:
            - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
            - Amiot, E. (2016). Music Through Fourier Space. Springer.

        Equations (ASCII):
            W[:, t] = C[:, t] / ||C[:, t]||_norm
            X[b, t] = sum_{p=0}^{N-1} W[p, t] * sin(2 * pi * p * b / N)
            Y[b, t] = sum_{p=0}^{N-1} W[p, t] * cos(2 * pi * p * b / N)
            F[b, t] = sqrt(X[b, t]^2 + Y[b, t]^2)

        Parameters:
            tuning (str): Tuning system ('12tet', '24tet', 'just', 'pythagorean').
            norm (str): Frame normalization mode ('l2', 'l1', 'max').

        Returns:
            Dict[str, np.ndarray]: Dictionary with keys 'W', 'X', 'Y', 'F',
                'X_cumsum', 'Y_cumsum', 'F_cumsum'.
        """
        cache_key = (tuning.lower().strip(), norm.lower().strip())
        if cache_key in self.fourier_frame_cache:
            return self.fourier_frame_cache[cache_key]

        chroma = self.get_chroma(tuning)
        n_pc, T = chroma.shape
        balances = tuple(range(1, (n_pc // 2) + 1))

        if norm == "max":
            denom = np.max(chroma, axis=0, keepdims=True)
        elif norm == "l1":
            denom = np.sum(chroma, axis=0, keepdims=True)
        elif norm == "l2":
            denom = np.linalg.norm(chroma, axis=0, keepdims=True, ord=2)
        else:
            raise ValueError(f"Unsupported norm mode: {norm}")

        W = np.where(denom > 1e-12, chroma / np.maximum(denom, 1e-12), 0.0)
        sin_mat, cos_mat = _trig_mats_general(n_pc, balances)

        X_ts = sin_mat @ W  # (B, T)
        Y_ts = cos_mat @ W  # (B, T)
        F_ts = np.sqrt(X_ts * X_ts + Y_ts * Y_ts)  # (B, T)

        B = len(balances)
        X_cum = np.zeros((B, T + 1), dtype=np.float64)
        Y_cum = np.zeros((B, T + 1), dtype=np.float64)
        F_cum = np.zeros((B, T + 1), dtype=np.float64)
        if T > 0:
            np.cumsum(X_ts, axis=1, dtype=np.float64, out=X_cum[:, 1:])
            np.cumsum(Y_ts, axis=1, dtype=np.float64, out=Y_cum[:, 1:])
            np.cumsum(F_ts, axis=1, dtype=np.float64, out=F_cum[:, 1:])

        entry = {
            "W": W,
            "X": X_ts,
            "Y": Y_ts,
            "F": F_ts,
            "X_cumsum": X_cum,
            "Y_cumsum": Y_cum,
            "F_cumsum": F_cum,
        }
        self.fourier_frame_cache[cache_key] = entry
        return entry

    def get_overview_payload(self, pyramid_level: str = "L0", max_chroma_cols: int = 400) -> Dict[str, Any]:
        """
        Serialize a compact overview payload (< 80 KB) for instant UI rendering.

        Parameters:
            pyramid_level (str): Waveform pyramid level to include ('L0' default).
            max_chroma_cols (int): Maximum time columns for overview chroma heatmap.

        Returns:
            Dict[str, Any]: Compact JSON-serializable overview dictionary.
        """
        lvl = pyramid_level if pyramid_level in self.waveform_pyramid else "L0"
        chroma_12 = self.get_chroma("12tet")
        T = chroma_12.shape[1]

        if T > max_chroma_cols and max_chroma_cols > 0:
            edges = np.linspace(0, T, max_chroma_cols + 1, dtype=np.int64)
            starts = edges[:-1]
            counts = np.maximum(1, np.diff(edges))[None, :]
            chroma_ds = np.add.reduceat(chroma_12, starts, axis=1) / counts
        else:
            chroma_ds = chroma_12

        # Normalize columns of overview chroma for display
        col_max = np.max(chroma_ds, axis=0, keepdims=True)
        chroma_disp = np.where(col_max > 1e-12, chroma_ds / np.maximum(col_max, 1e-12), 0.0)

        wf_src = self.waveform_pyramid[lvl]
        wf_compact = {
            "n_bins": wf_src["n_bins"],
            "target_bins": wf_src["target_bins"],
            "duration_sec": wf_src["duration_sec"],
            "min_peaks": wf_src["min_peaks"],
            "max_peaks": wf_src["max_peaks"],
            "rms_envelope": wf_src["rms_envelope"],
        }
        return {
            "audio_id": self.audio_id,
            "file_path": self.file_path,
            "file_name": self.file_name,
            "sr": self.sr,
            "n_samples": self.n_samples,
            "duration_sec": round(self.duration_sec, 4),
            "n_fft": self.n_fft,
            "hop_length": self.hop_length,
            "feature_rate": round(self.feature_rate, 4),
            "n_frames": self.n_frames,
            "waveform": wf_compact,
            "chroma_overview": np.round(chroma_disp, 3).tolist(),
        }

    def get_waveform_slice(
        self,
        t_start: float = 0.0,
        t_end: Optional[float] = None,
        target_points: int = 1200,
    ) -> Dict[str, Any]:
        """
        Extract a downsampled waveform envelope slice for [t_start, t_end] from the
        most appropriate pyramid level (L0, L1, or L2).
        """
        s_sec = max(0.0, float(t_start))
        e_sec = self.duration_sec if t_end is None else min(self.duration_sec, max(s_sec + 0.01, float(t_end)))
        zoom_ratio = (e_sec - s_sec) / max(1e-6, self.duration_sec)
        if zoom_ratio >= 0.6:
            lvl_name = "L0"
        elif zoom_ratio >= 0.2:
            lvl_name = "L1"
        else:
            lvl_name = "L2"

        lvl = self.waveform_pyramid.get(lvl_name, self.waveform_pyramid["L0"])
        n_bins = int(lvl.get("n_bins", 0))
        if n_bins == 0:
            return {"level": lvl_name, "times": [], "min": [], "max": [], "rms": []}

        i0 = max(0, min(n_bins - 1, int(np.floor((s_sec / max(1e-6, self.duration_sec)) * n_bins))))
        i1 = max(i0 + 1, min(n_bins, int(np.ceil((e_sec / max(1e-6, self.duration_sec)) * n_bins))))
        step = max(1, (i1 - i0) // max(10, int(target_points)))

        times = lvl.get("times", [])[i0:i1:step]
        mins = lvl.get("min_peaks", [])[i0:i1:step]
        maxs = lvl.get("max_peaks", [])[i0:i1:step]
        rmss = lvl.get("rms_envelope", [])[i0:i1:step]
        return {
            "level": lvl_name,
            "t_start": round(s_sec, 4),
            "t_end": round(e_sec, 4),
            "times": times,
            "min": mins,
            "max": maxs,
            "rms": rmss,
        }


class AudioCacheManager:
    """
    Central in-memory cache manager for single and multi-audio studio sessions.
    Ensures repeated requests for the same audio file hit memory in < 1 ms.
    """

    def __init__(self) -> None:
        self._by_id: Dict[str, CachedAudioFeatures] = {}
        self._key_to_id: Dict[str, str] = {}

    @staticmethod
    def _make_cache_key(
        file_path: str,
        n_fft: int,
        hop_length: int,
        f_ref: float,
        denoising_enabled: bool,
    ) -> str:
        import os
        norm_p = os.path.normcase(os.path.abspath(str(file_path)))
        raw = f"{norm_p}|nfft={n_fft}|hop={hop_length}|fref={f_ref:.3f}|den={int(denoising_enabled)}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def load_and_cache(
        self,
        file_path: Union[str, Path],
        *,
        sr: Optional[int] = None,
        n_fft: int = 4096,
        hop_length: int = 2048,
        window: str = "hann",
        center: bool = True,
        f_ref: float = 440.0,
        f_min: float = 55.0,
        f_max: Optional[float] = 8000.0,
        denoising_enabled: bool = False,
        force_reload: bool = False,
    ) -> CachedAudioFeatures:
        """
        Load an audio file (or return existing cached entry in < 0.05 ms) and
        precompute multi-resolution waveform pyramids, STFT power, 12-TET
        chroma prefix sums, and Fourier frame projections.
        """
        cache_key = self._make_cache_key(str(file_path), n_fft, hop_length, f_ref, denoising_enabled)
        if not force_reload and cache_key in self._key_to_id:
            aid = self._key_to_id[cache_key]
            if aid in self._by_id:
                return self._by_id[aid]

        p = Path(file_path).resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Audio file not found: {file_path}")

        y, actual_sr = load_audio(
            str(p),
            sr=sr,
            denoising_enabled=denoising_enabled,
            normalize=False,
        )
        entry = self._build_cache_entry(
            y=y,
            sr=actual_sr,
            file_path=str(p),
            file_name=p.name,
            audio_id=cache_key,
            n_fft=n_fft,
            hop_length=hop_length,
            window=window,
            center=center,
            f_ref=f_ref,
            f_min=f_min,
            f_max=f_max,
        )
        self._by_id[entry.audio_id] = entry
        self._key_to_id[cache_key] = entry.audio_id
        return entry

    def load_from_waveform(
        self,
        y: np.ndarray,
        sr: int,
        file_name: str = "synthetic.wav",
        audio_id: Optional[str] = None,
        *,
        n_fft: int = 4096,
        hop_length: int = 2048,
        window: str = "hann",
        center: bool = True,
        f_ref: float = 440.0,
        f_min: float = 55.0,
        f_max: Optional[float] = 8000.0,
    ) -> CachedAudioFeatures:
        """
        Create and cache a CachedAudioFeatures instance directly from an in-memory
        waveform array.
        """
        if audio_id is None:
            digest = hashlib.sha1(np.asarray(y, dtype=np.float32).tobytes()[:8192]).hexdigest()[:12]
            audio_id = f"mem_{digest}"

        entry = self._build_cache_entry(
            y=y,
            sr=sr,
            file_path=f"memory://{file_name}",
            file_name=file_name,
            audio_id=audio_id,
            n_fft=n_fft,
            hop_length=hop_length,
            window=window,
            center=center,
            f_ref=f_ref,
            f_min=f_min,
            f_max=f_max,
        )
        self._by_id[entry.audio_id] = entry
        return entry

    def _build_cache_entry(
        self,
        *,
        y: np.ndarray,
        sr: int,
        file_path: str,
        file_name: str,
        audio_id: str,
        n_fft: int,
        hop_length: int,
        window: str,
        center: bool,
        f_ref: float,
        f_min: float,
        f_max: Optional[float],
    ) -> CachedAudioFeatures:
        y_mono = np.asarray(y, dtype=np.float64).ravel()
        n_samples = len(y_mono)
        duration_sec = float(n_samples) / float(sr) if sr > 0 else 0.0

        pyramid = build_waveform_pyramid(y_mono, sr)

        stft_params = STFTParams(
            n_fft=int(n_fft),
            hop_length=int(hop_length),
            window=str(window),
            center=bool(center),
        )
        nyq = 0.5 * float(sr)
        f_min_clamped = max(1.0, min(float(f_min), nyq))
        f_max_clamped = max(f_min_clamped + 1.0, min(float(f_max or nyq), nyq))

        pc_params = PCSetParams(
            f_ref=float(f_ref),
            f_min=f_min_clamped,
            f_max=f_max_clamped,
            rounding="nearest",
            tuning_system="12tet",
        )

        S_power, freqs = stft_power(y_mono, sr, stft_params, power=2.0)
        T = S_power.shape[1]
        feature_rate = float(sr) / float(hop_length)
        frame_times = np.arange(T, dtype=np.float64) / feature_rate

        # Precompute exact frame-level spectral flatness and prefix sums
        eps = 1e-12
        S_safe = np.maximum(S_power, eps)
        frame_arith_mean = np.mean(S_safe, axis=0)
        frame_log_mean = np.mean(np.log(S_safe), axis=0)
        frame_sf = np.where(
            frame_arith_mean > eps,
            np.minimum(1.0, np.exp(frame_log_mean) / np.maximum(frame_arith_mean, eps)),
            0.0,
        )

        arith_cum = np.zeros(T + 1, dtype=np.float64)
        log_cum = np.zeros(T + 1, dtype=np.float64)
        if T > 0:
            np.cumsum(frame_arith_mean, dtype=np.float64, out=arith_cum[1:])
            np.cumsum(frame_log_mean, dtype=np.float64, out=log_cum[1:])

        entry = CachedAudioFeatures(
            audio_id=audio_id,
            file_path=file_path,
            file_name=file_name,
            sr=int(sr),
            n_samples=n_samples,
            duration_sec=duration_sec,
            n_fft=int(n_fft),
            hop_length=int(hop_length),
            feature_rate=feature_rate,
            frame_times=frame_times,
            waveform=y_mono,
            waveform_pyramid=pyramid,
            stft_params=stft_params,
            pc_params_base=pc_params,
            S_power=S_power,
            freqs=freqs,
            frame_psd_sum=np.sum(S_power, axis=0),
            frame_arith_mean_cumsum=arith_cum,
            frame_log_mean_cumsum=log_cum,
            frame_spectral_flatness=frame_sf,
        )

        # Pre-warm default 12-TET chroma & L2 Fourier frame series
        entry.get_chroma("12tet")
        entry.get_fourier_frame_series("12tet", "l2")
        return entry

    def get(self, audio_id: str) -> CachedAudioFeatures:
        """Retrieve a cached audio entry by audio_id."""
        if audio_id not in self._by_id:
            raise KeyError(f"Audio ID '{audio_id}' not found in cache.")
        return self._by_id[audio_id]

    def list_cached(self) -> List[Dict[str, Any]]:
        """List metadata for all currently cached audio entries."""
        out = []
        for aid, entry in self._by_id.items():
            out.append({
                "audio_id": aid,
                "file_name": entry.file_name,
                "file_path": entry.file_path,
                "sr": entry.sr,
                "duration_sec": round(entry.duration_sec, 3),
                "n_frames": entry.n_frames,
                "cached_tunings": list(entry.chroma_by_tuning.keys()),
            })
        return out

    def invalidate(self, audio_id: Optional[str] = None) -> None:
        """Invalidate a specific audio_id or clear the entire cache."""
        if audio_id is None:
            self._by_id.clear()
            self._key_to_id.clear()
        else:
            self._by_id.pop(audio_id, None)
            keys_to_remove = [k for k, v in self._key_to_id.items() if v == audio_id]
            for k in keys_to_remove:
                self._key_to_id.pop(k, None)
