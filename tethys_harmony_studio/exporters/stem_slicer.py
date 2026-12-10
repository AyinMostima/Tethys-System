"""
Harmonic Stem Slicer (.wav & .zip Exporter).

Slices time windows from an audio waveform into individual lossless .wav files
with optional 10ms raised-cosine fade-in/fade-out envelopes (to prevent zero-crossing
clicks) and embeds harmonic/Fourier metadata directly into the filenames:
    {index:03d}_{audio_name}_{start_sec:06.2f}s-{end_sec:06.2f}s_Key-{key}_Mode-{mode}_Chord-{chord}_F5-{f5:.2f}_F4-{f4:.2f}.wav
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

import numpy as np
import soundfile as sf


def _sanitize_token(text: str) -> str:
    """Sanitize a string token for safe cross-platform Windows/POSIX filenames."""
    s = str(text).strip().replace("#", "s").replace(" ", "-")
    return re.sub(r"[^A-Za-z0-9_\-\.]", "", s) or "NA"


def apply_cosine_fade(
    segment: np.ndarray,
    sr: int,
    fade_ms: float = 10.0,
) -> np.ndarray:
    """
    Apply a symmetric raised-cosine (Hann half-window) fade-in and fade-out envelope
    to an audio segment to eliminate boundary discontinuity clicks.

    References:
        - Harris, F. J. (1978). On the use of windows for harmonic analysis with the
          discrete Fourier transform. Proceedings of the IEEE, 66(1), 51-83.

    Equations (ASCII):
        N_fade = min(floor(N / 2), round((fade_ms / 1000.0) * sr))
        env_in[n]  = 0.5 * (1 - cos(pi * n / max(1, N_fade - 1)))   for n = 0 .. N_fade - 1
        env_out[n] = env_in[N_fade - 1 - n]
        y_out[0] = 0.0,  y_out[N - 1] = 0.0

    Parameters:
        segment (np.ndarray): 1D mono audio array.
        sr (int): Sample rate in Hz.
        fade_ms (float): Fade duration in milliseconds (default 10.0 ms).

    Returns:
        np.ndarray: Faded 1D audio array (float32).
    """
    y = np.asarray(segment, dtype=np.float64).copy()
    n_total = y.size
    if n_total < 4 or fade_ms <= 0.0:
        return y.astype(np.float32)

    n_fade = min(n_total // 2, max(2, int(round((float(fade_ms) / 1000.0) * float(sr)))))
    ramp = 0.5 * (1.0 - np.cos(np.pi * np.arange(n_fade, dtype=np.float64) / float(max(1, n_fade - 1))))
    y[:n_fade] *= ramp
    y[-n_fade:] *= ramp[::-1]
    return y.astype(np.float32)


def format_stem_filename(
    index: int,
    audio_name: str,
    win: Dict[str, Any],
) -> str:
    """
    Build the structured harmonic stem filename specified in Step 05 Section 2.5:
    `{index:03d}_{audio_name}_{start_sec:06.2f}s-{end_sec:06.2f}s_Key-{key}_Mode-{mode}_Chord-{chord}_F5-{f5:.2f}_F4-{f4:.2f}.wav`
    """
    stem_base = _sanitize_token(Path(str(audio_name)).stem)
    s_sec = float(win.get("start_sec", 0.0))
    e_sec = float(win.get("end_sec", 0.0))
    key_tok = _sanitize_token(str(win.get("key_name", "C-Major")))
    mode_tok = _sanitize_token(str(win.get("church_mode", "C-Ionian")))
    chord_tok = _sanitize_token(str(win.get("hmm_chord", "C")))
    f_norm = win.get("forces_norm", {})
    f5 = float(f_norm.get(5, win.get("F12_5_norm", 0.0)) or 0.0)
    f4 = float(f_norm.get(4, win.get("F12_4_norm", 0.0)) or 0.0)
    shift = int(win.get("semitone_shift", 0) or 0)
    shift_tok = f"_Shift{shift:+d}st" if shift != 0 else ""

    return (
        f"{int(index):03d}_{stem_base}_{s_sec:06.2f}s-{e_sec:06.2f}s_"
        f"Key-{key_tok}_Mode-{mode_tok}_Chord-{chord_tok}_"
        f"F5-{f5:.2f}_F4-{f4:.2f}{shift_tok}.wav"
    )


def export_window_stems_to_dir(
    y: np.ndarray,
    sr: int,
    windows: Sequence[Dict[str, Any]],
    output_dir: Union[str, Path],
    audio_name: str = "audio.wav",
    fade_ms: float = 10.0,
) -> List[Path]:
    """
    Slice each window from waveform `y` and write lossless 16-bit PCM .wav files into `output_dir`.

    Parameters:
        y (np.ndarray): Full 1D mono waveform.
        sr (int): Sample rate in Hz.
        windows (Sequence[Dict[str, Any]]): Window dictionaries containing start_sec and end_sec.
        output_dir (Union[str, Path]): Target directory for .wav slices.
        audio_name (str): Original audio filename.
        fade_ms (float): Cosine fade-in/out duration in milliseconds.

    Returns:
        List[Path]: List of written .wav file paths.
    """
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    y_arr = np.asarray(y, dtype=np.float32).reshape(-1)
    n_samples = y_arr.size

    written_paths: List[Path] = []
    for idx, w in enumerate(windows):
        s_sec = max(0.0, float(w.get("start_sec", 0.0)))
        e_sec = max(s_sec + 0.01, float(w.get("end_sec", s_sec + 1.0)))
        i_start = max(0, min(n_samples, int(round(s_sec * sr))))
        i_end = max(i_start + 1, min(n_samples, int(round(e_sec * sr))))

        seg = y_arr[i_start:i_end]
        seg_faded = apply_cosine_fade(seg, sr=sr, fade_ms=fade_ms)

        fname = format_stem_filename(idx + 1, audio_name=audio_name, win=w)
        fpath = out_dir / fname
        sf.write(str(fpath), seg_faded, int(sr), subtype="PCM_16")
        written_paths.append(fpath)

    return written_paths


def export_window_stems_to_zip(
    y: np.ndarray,
    sr: int,
    windows: Sequence[Dict[str, Any]],
    output_zip_path: Optional[Union[str, Path]] = None,
    audio_name: str = "audio.wav",
    fade_ms: float = 10.0,
) -> bytes:
    """
    Slice each window from waveform `y` and bundle all .wav stems into a .zip archive in memory
    (and optionally write to `output_zip_path`).
    """
    y_arr = np.asarray(y, dtype=np.float32).reshape(-1)
    n_samples = y_arr.size

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, w in enumerate(windows):
            s_sec = max(0.0, float(w.get("start_sec", 0.0)))
            e_sec = max(s_sec + 0.01, float(w.get("end_sec", s_sec + 1.0)))
            i_start = max(0, min(n_samples, int(round(s_sec * sr))))
            i_end = max(i_start + 1, min(n_samples, int(round(e_sec * sr))))

            seg = y_arr[i_start:i_end]
            seg_faded = apply_cosine_fade(seg, sr=sr, fade_ms=fade_ms)

            wav_io = io.BytesIO()
            sf.write(wav_io, seg_faded, int(sr), format="WAV", subtype="PCM_16")
            fname = format_stem_filename(idx + 1, audio_name=audio_name, win=w)
            zf.writestr(fname, wav_io.getvalue())

    zip_bytes = zip_buf.getvalue()
    if output_zip_path is not None:
        out_p = Path(output_zip_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(zip_bytes)
    return zip_bytes


def export_basket_stems_to_zip(
    audio_lookup: Dict[str, Any],
    basket_items: Sequence[Dict[str, Any]],
    output_zip_path: Optional[Union[str, Path]] = None,
    fade_ms: float = 10.0,
) -> bytes:
    """
    Slice each CompositionBasket item from its true source audio waveform (supporting
    cross-audio baskets) and bundle all .wav stems into a .zip archive.

    Parameters:
        audio_lookup (Dict[str, Any]): Mapping from source_audio_id -> CachedAudioFeatures
            (or dict with 'waveform', 'sr', 'file_name').
        basket_items (Sequence[Dict[str, Any]]): Basket item dictionaries.
        output_zip_path (Optional[Union[str, Path]]): Destination .zip path if writing to disk.
        fade_ms (float): Cosine fade duration in milliseconds.

    Returns:
        bytes: Binary content of the .zip archive.
    """
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, item in enumerate(basket_items):
            aid = str(item.get("source_audio_id", ""))
            src = audio_lookup.get(aid)
            if src is None and audio_lookup:
                src = next(iter(audio_lookup.values()))
            if src is None:
                continue

            y_arr = np.asarray(
                src.waveform if hasattr(src, "waveform") else src["waveform"],
                dtype=np.float32,
            ).reshape(-1)
            sr = int(src.sr if hasattr(src, "sr") else src["sr"])
            fname_src = str(
                item.get("source_file_name")
                or (src.file_name if hasattr(src, "file_name") else src.get("file_name", "audio.wav"))
            )
            n_samples = y_arr.size
            s_sec = max(0.0, float(item.get("start_sec", 0.0)))
            e_sec = max(s_sec + 0.01, float(item.get("end_sec", s_sec + 1.0)))
            i_start = max(0, min(n_samples, int(round(s_sec * sr))))
            i_end = max(i_start + 1, min(n_samples, int(round(e_sec * sr))))

            seg_faded = apply_cosine_fade(y_arr[i_start:i_end], sr=sr, fade_ms=fade_ms)
            wav_io = io.BytesIO()
            sf.write(wav_io, seg_faded, sr, format="WAV", subtype="PCM_16")
            fname = format_stem_filename(idx + 1, audio_name=fname_src, win=item)
            zf.writestr(fname, wav_io.getvalue())

    zip_bytes = zip_buf.getvalue()
    if output_zip_path is not None:
        out_p = Path(output_zip_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(zip_bytes)
    return zip_bytes
