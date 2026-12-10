"""
Studio-Grade Stereo Audio Synthesizer for Tethys Harmony Studio.

Renders Fourier-balance-constrained compositions (Lead Melody + Voiced Harmonic
Pad + Bass Line + optional Original Source Duet Blend) directly into lossless
16-bit PCM Stereo WAV audio using physically informed additive/FM synthesis
and Schroeder comb-filter stereo ambience.

References:
    - Fletcher, N. H., & Rossing, T. D. (1998). The Physics of Musical Instruments
      (2nd ed.). Springer. (Stiff string inharmonicity: f_h = h * f0 * sqrt(1 + B * h^2)).
    - Chowning, J. M. (1973). The Synthesis of Complex Audio Spectra by Means of
      Frequency Modulation. Journal of the Audio Engineering Society, 21(7), 526-534.
    - Schroeder, M. R. (1962). Natural Sounding Artificial Reverberation. JAES, 10(3), 219-223.
"""
from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any, Dict, Literal, Optional, Sequence, Tuple, Union

import librosa
import numpy as np
from scipy.signal import lfilter
import soundfile as sf


LeadTimbre = Literal["concert_piano", "solo_flute", "warm_synth_lead", "celesta_harp"]
MixMode = Literal["full_arrangement", "melody_solo", "backing_only", "duet_with_source"]


def midi_to_hz(midi_note: float) -> float:
    """
    Convert MIDI note number to frequency in Hz (12-TET A4 = 440 Hz).

    Equations (ASCII):
        f(n) = 440.0 * 2^((n - 69.0) / 12.0)
    """
    return 440.0 * (2.0 ** ((float(midi_note) - 69.0) / 12.0))


def _synthesize_lead_note(
    freq_hz: float,
    duration_sec: float,
    velocity: int,
    sr: int,
    timbre: LeadTimbre = "concert_piano",
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Synthesize a single stereo lead melody note with musically shaped partials and ADSR envelope.

    References:
        - Fletcher, N. H., & Rossing, T. D. (1998). The Physics of Musical Instruments. Springer.
        - Chowning, J. M. (1973). FM Audio Synthesis. JAES.

    Equations (ASCII):
        concert_piano:
            f_h = h * f0 * sqrt(1 + B * h^2),   B = 2.5e-4
            s(t) = sum_{h=1}^{6} (a_h * exp(-t / tau_h)) * sin(2*pi*f_h*t)
        solo_flute:
            f_inst(t) = f0 * (1 + 0.0045 * sin(2*pi*5.2*t))
        celesta_harp:
            s(t) = sum_{h in [1,2,3,4,6]} a_h * exp(-t * d_h) * sin(2*pi*h*f0*t)

    Parameters:
        freq_hz (float): Fundamental pitch frequency in Hz.
        duration_sec (float): Note duration in seconds (plus natural release tail).
        velocity (int): MIDI velocity in [1, 127].
        sr (int): Output sampling rate in Hz.
        timbre (LeadTimbre): Lead instrument preset.

    Returns:
        Tuple[np.ndarray, np.ndarray]: (left_channel, right_channel) mono arrays.
    """
    tail_sec = 0.28 if timbre in ("concert_piano", "celesta_harp") else 0.14
    total_sec = max(0.05, float(duration_sec) + tail_sec)
    n_samples = max(16, int(round(total_sec * sr)))
    t = np.arange(n_samples, dtype=np.float64) / float(sr)
    vel_gain = max(0.15, min(1.0, float(velocity) / 127.0))

    sig = np.zeros(n_samples, dtype=np.float64)
    nyq = 0.48 * float(sr)

    if timbre == "concert_piano":
        B = 2.5e-4
        harm_amps = (1.0, 0.52, 0.26, 0.14, 0.07, 0.035)
        for h_idx, amp in enumerate(harm_amps, start=1):
            fh = freq_hz * h_idx * math.sqrt(1.0 + B * h_idx * h_idx)
            if fh >= nyq:
                break
            tau = max(0.12, (duration_sec * 1.4) / (0.6 + 0.45 * h_idx))
            sig += amp * np.exp(-t / tau) * np.sin(2.0 * math.pi * fh * t)
        # Soft hammer attack transient (6 ms)
        att_n = max(4, int(0.006 * sr))
        env = np.ones(n_samples, dtype=np.float64)
        env[: min(att_n, n_samples)] = np.linspace(0.0, 1.0, min(att_n, n_samples))
        rel_start = min(n_samples - 1, int(round(duration_sec * sr)))
        rel_len = max(1, n_samples - rel_start)
        env[rel_start:] *= 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, rel_len)))
        sig *= env

    elif timbre == "solo_flute":
        vib_depth = 0.0045 * np.minimum(1.0, t / 0.18)
        phase = 2.0 * math.pi * freq_hz * t + (freq_hz * vib_depth / 5.2) * (1.0 - np.cos(2.0 * math.pi * 5.2 * t))
        sig = (
            0.85 * np.sin(phase)
            + 0.24 * np.sin(2.0 * phase)
            + 0.08 * np.sin(3.0 * phase)
        )
        att_n = max(8, min(n_samples // 3, int(0.055 * sr)))
        rel_n = max(8, min(n_samples // 3, int(0.09 * sr)))
        env = np.ones(n_samples, dtype=np.float64)
        env[:att_n] = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, att_n)))
        env[-rel_n:] = 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, rel_n)))
        sig *= env

    elif timbre == "celesta_harp":
        for h_num, amp, decay_rate in ((1.0, 0.90, 2.2), (2.0, 0.42, 3.6), (3.0, 0.20, 5.2), (4.0, 0.11, 7.0), (5.98, 0.06, 9.5)):
            fh = freq_hz * h_num
            if fh >= nyq:
                break
            sig += amp * np.exp(-decay_rate * t) * np.sin(2.0 * math.pi * fh * t)
        att_n = max(4, int(0.004 * sr))
        sig[: min(att_n, n_samples)] *= np.linspace(0.0, 1.0, min(att_n, n_samples))

    else:
        # warm_synth_lead: dual detuned warm harmonic oscillator
        for det in (-0.003, 0.003):
            f_d = freq_hz * (1.0 + det)
            for h_idx, amp in ((1, 0.65), (2, 0.28), (3, 0.14), (4, 0.07)):
                fh = f_d * h_idx
                if fh >= nyq:
                    break
                sig += 0.5 * amp * np.sin(2.0 * math.pi * fh * t)
        att_n = max(6, min(n_samples // 4, int(0.025 * sr)))
        rel_n = max(8, min(n_samples // 3, int(0.10 * sr)))
        env = np.ones(n_samples, dtype=np.float64)
        env[:att_n] = np.linspace(0.0, 1.0, att_n)
        env[-rel_n:] = np.linspace(1.0, 0.0, rel_n)
        sig *= env

    # Subtle pitch-correlated stereo panning (low notes slightly left, high notes slightly right)
    pan = max(-0.30, min(0.30, (math.log2(max(55.0, freq_hz) / 440.0)) * 0.14))
    gain_l = vel_gain * math.cos((pan + 1.0) * math.pi * 0.25)
    gain_r = vel_gain * math.sin((pan + 1.0) * math.pi * 0.25)
    return sig * gain_l, sig * gain_r


def _apply_schroeder_stereo_reverb(
    stereo: np.ndarray,
    sr: int,
    wet_mix: float = 0.18,
) -> np.ndarray:
    """
    Apply a lightweight 4-comb Schroeder stereo ambience reverb using scipy.signal.lfilter.

    References:
        - Schroeder, M. R. (1962). Natural Sounding Artificial Reverberation. JAES, 10(3), 219-223.

    Equations (ASCII):
        H_comb(z) = z^(-D) / (1 - g * z^(-D))
        y_out     = (1 - wet) * x + wet * (1 / 4) * sum_{k=1}^{4} H_comb,k(x)

    Parameters:
        stereo (np.ndarray): Input stereo array of shape (N, 2).
        sr (int): Sampling rate in Hz.
        wet_mix (float): Wet reverb blend in [0, 0.5].

    Returns:
        np.ndarray: Stereo array with subtle studio room ambience.
    """
    if stereo.shape[0] < 64 or wet_mix <= 1e-4:
        return stereo

    wet = max(0.0, min(0.5, float(wet_mix)))
    delays_ms_l = (29.7, 37.1, 41.1, 43.7)
    delays_ms_r = (31.3, 38.9, 42.3, 45.1)
    gains = (0.72, 0.68, 0.65, 0.62)

    out = stereo.copy()
    for ch, delays_ms in ((0, delays_ms_l), (1, delays_ms_r)):
        x = stereo[:, ch]
        acc = np.zeros_like(x)
        for d_ms, g in zip(delays_ms, gains):
            d_samp = max(8, int(round((d_ms / 1000.0) * sr)))
            if d_samp >= len(x):
                continue
            b = np.zeros(d_samp + 1, dtype=np.float64)
            b[d_samp] = 1.0
            a = np.zeros(d_samp + 1, dtype=np.float64)
            a[0] = 1.0
            a[d_samp] = -g
            acc += lfilter(b, a, x)
        out[:, ch] = (1.0 - wet) * x + (wet * 0.25) * acc
    return out


def synthesize_composition_audio(
    composition: Dict[str, Any],
    *,
    sr: int = 22050,
    lead_timbre: LeadTimbre = "concert_piano",
    mix_mode: MixMode = "full_arrangement",
    source_waveform: Optional[np.ndarray] = None,
    source_sr: Optional[int] = None,
    reverb_wet: float = 0.16,
    output_path: Optional[Union[str, Path]] = None,
) -> Tuple[bytes, np.ndarray, int]:
    """
    Synthesize a generated Fourier-balance composition into lossless Stereo 16-bit WAV audio.

    References:
        - Fletcher, N. H., & Rossing, T. D. (1998). The Physics of Musical Instruments. Springer.
        - Schroeder, M. R. (1962). Natural Sounding Artificial Reverberation. JAES.

    Equations (ASCII):
        Mix(t)  = g_lead * Lead(t) + g_pad * Pad_F4(t) + g_bass * Bass(t) + g_src * Source(t)
        Out(t)  = 0.89 * tanh(Mix(t) / max(0.89, peak(|Mix|)))

    Parameters:
        composition (Dict[str, Any]): Output of `generate_fourier_constrained_melody`.
        sr (int): Output sampling rate in Hz (default 22050 Hz for fast studio rendering).
        lead_timbre (LeadTimbre): Lead instrument preset.
        mix_mode (MixMode): 'full_arrangement', 'melody_solo', 'backing_only', or 'duet_with_source'.
        source_waveform (Optional[np.ndarray]): Original audio waveform (used in 'duet_with_source').
        source_sr (Optional[int]): Original audio sample rate.
        reverb_wet (float): Studio reverb blend in [0, 0.5].
        output_path (Optional[Union[str, Path]]): Destination .wav file path if saving to disk.

    Returns:
        Tuple[bytes, np.ndarray, int]: (wav_bytes, stereo_float32_array, sr).
    """
    dur_sec = max(0.5, float(composition.get("total_duration_sec", 4.0)))
    # Add 0.6s natural tail for reverb/piano decay
    total_sec = dur_sec + 0.6
    n_total = max(64, int(round(total_sec * int(sr))))

    lead_buf = np.zeros((n_total, 2), dtype=np.float64)
    pad_buf = np.zeros((n_total, 2), dtype=np.float64)
    bass_buf = np.zeros((n_total, 2), dtype=np.float64)

    include_lead = mix_mode in ("full_arrangement", "melody_solo", "duet_with_source")
    include_backing = mix_mode in ("full_arrangement", "backing_only", "duet_with_source")

    # 1. Synthesize Lead Melody track
    if include_lead:
        for ev in composition.get("lead_melody", []):
            s_idx = max(0, int(round(float(ev["start_sec"]) * sr)))
            if s_idx >= n_total:
                continue
            freq = midi_to_hz(float(ev["midi"]))
            l_ch, r_ch = _synthesize_lead_note(
                freq_hz=freq,
                duration_sec=float(ev["duration_sec"]),
                velocity=int(ev.get("velocity", 90)),
                sr=int(sr),
                timbre=lead_timbre,
            )
            e_idx = min(n_total, s_idx + len(l_ch))
            span = e_idx - s_idx
            lead_buf[s_idx:e_idx, 0] += l_ch[:span]
            lead_buf[s_idx:e_idx, 1] += r_ch[:span]

    # 2. Synthesize F4-Modulated Warm Harmonic Pad & Bass Foundation
    if include_backing:
        nyq = 0.48 * float(sr)
        for ch_ev in composition.get("chord_events", []):
            s_idx = max(0, int(round(float(ch_ev["start_sec"]) * sr)))
            e_idx = min(n_total, int(round((float(ch_ev["end_sec"]) + 0.15) * sr)))
            seg_n = e_idx - s_idx
            if seg_n < 16:
                continue
            t = np.arange(seg_n, dtype=np.float64) / float(sr)
            f4 = float(ch_ev.get("F4_norm", 0.25))
            brightness = max(0.22, min(0.85, 0.28 + 0.55 * f4))

            att_n = max(8, min(seg_n // 3, int(0.16 * sr)))
            rel_n = max(8, min(seg_n // 3, int(0.22 * sr)))
            env = np.ones(seg_n, dtype=np.float64)
            env[:att_n] = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, att_n)))
            env[-rel_n:] = 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, rel_n)))

            chord_notes = ch_ev.get("midi_notes", [])
            chord_vels = ch_ev.get("velocities", [70] * len(chord_notes))
            norm_div = max(1.0, math.sqrt(float(len(chord_notes))))
            for idx_n, (mn, mv) in enumerate(zip(chord_notes, chord_vels)):
                f0 = midi_to_hz(float(mn))
                v_scale = (float(mv) / 127.0) / norm_div
                v_l = np.zeros(seg_n, dtype=np.float64)
                v_r = np.zeros(seg_n, dtype=np.float64)
                for h_k in (1, 2, 3):
                    if f0 * h_k >= nyq:
                        break
                    h_amp = (brightness ** (h_k - 1)) / float(h_k)
                    v_l += h_amp * np.sin(2.0 * math.pi * f0 * h_k * 0.9985 * t)
                    v_r += h_amp * np.sin(2.0 * math.pi * f0 * h_k * 1.0015 * t)
                pad_buf[s_idx:e_idx, 0] += v_l * env * v_scale
                pad_buf[s_idx:e_idx, 1] += v_r * env * v_scale

        for bn in composition.get("bass_line", []):
            s_idx = max(0, int(round(float(bn["start_sec"]) * sr)))
            e_idx = min(n_total, int(round((float(bn["end_sec"]) + 0.08) * sr)))
            seg_n = e_idx - s_idx
            if seg_n < 16:
                continue
            t = np.arange(seg_n, dtype=np.float64) / float(sr)
            f0 = midi_to_hz(float(bn["midi"]))
            v_scale = float(bn.get("velocity", 78)) / 127.0
            att_n = max(8, min(seg_n // 4, int(0.03 * sr)))
            rel_n = max(8, min(seg_n // 3, int(0.10 * sr)))
            env = np.ones(seg_n, dtype=np.float64)
            env[:att_n] = np.linspace(0.0, 1.0, att_n)
            env[-rel_n:] = np.linspace(1.0, 0.0, rel_n)
            b_sig = (0.78 * np.sin(2.0 * math.pi * f0 * t) + 0.22 * np.sin(4.0 * math.pi * f0 * t)) * env * v_scale
            bass_buf[s_idx:e_idx, 0] += b_sig
            bass_buf[s_idx:e_idx, 1] += b_sig

    # 3. Stem gain normalization & studio mixing
    def _rms_norm(arr: np.ndarray, target_rms: float) -> np.ndarray:
        rms = float(np.sqrt(np.mean(arr * arr)))
        if rms <= 1e-8:
            return arr
        return arr * (target_rms / rms)

    if mix_mode == "melody_solo":
        mix = _rms_norm(lead_buf, 0.16)
    elif mix_mode == "backing_only":
        mix = _rms_norm(pad_buf, 0.11) + _rms_norm(bass_buf, 0.10)
    else:
        mix = _rms_norm(lead_buf, 0.145) + _rms_norm(pad_buf, 0.075) + _rms_norm(bass_buf, 0.085)

    # Apply Schroeder stereo ambience to synthesized musical stem
    mix = _apply_schroeder_stereo_reverb(mix, sr=int(sr), wet_mix=reverb_wet)

    # 4. Optional Duet Blend with Original Source Audio
    if mix_mode == "duet_with_source" and source_waveform is not None and len(source_waveform) > 0:
        src_mono = np.asarray(source_waveform, dtype=np.float64).ravel()
        if source_sr is not None and int(source_sr) != int(sr):
            src_mono = librosa.resample(src_mono, orig_sr=int(source_sr), target_sr=int(sr))
        src_len = min(n_total, len(src_mono))
        src_seg = src_mono[:src_len]
        src_rms = float(np.sqrt(np.mean(src_seg * src_seg)))
        if src_rms > 1e-8:
            src_seg = src_seg * (0.14 / src_rms)
        mix[:src_len, 0] = 0.72 * mix[:src_len, 0] + 0.65 * src_seg
        mix[:src_len, 1] = 0.72 * mix[:src_len, 1] + 0.65 * src_seg

    # 5. Mastering soft limiter (-1 dBFS peak ceiling, zero hard clipping)
    peak = float(np.max(np.abs(mix)))
    if peak > 1e-8:
        mix = mix / max(1.0, peak / 0.92)
    mix = 0.89 * np.tanh(mix / 0.89)
    stereo_f32 = mix.astype(np.float32)

    buf = io.BytesIO()
    sf.write(buf, stereo_f32, int(sr), format="WAV", subtype="PCM_16")
    wav_bytes = buf.getvalue()

    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(wav_bytes)

    return wav_bytes, stereo_f32, int(sr)
