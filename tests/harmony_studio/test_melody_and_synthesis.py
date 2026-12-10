"""
Unit Tests: Fourier-Balance-Constrained Melody Composer, Stereo Audio Synthesizer,
and Composition MIDI / MusicXML Exporters.

Tests:
    1. test_inversion_and_inverse_fourier_optimization
    2. test_iso_balance_repeatable_melody_variations
    3. test_all_four_variation_modes_and_batch
    4. test_stereo_wav_audio_synthesis_and_exports
"""
from __future__ import annotations

import io
from pathlib import Path
import xml.etree.ElementTree as ET

import mido
import numpy as np
import pytest
import soundfile as sf

from tethys_system.core.fourier_balance import normalize_by_theoretical_max, scalar_forces
from tethys_system.core.pcset_backend import normalize_pc_vector

from tethys_harmony_studio.engine.audio_cache import AudioCacheManager
from tethys_harmony_studio.engine.audio_synthesizer import synthesize_composition_audio
from tethys_harmony_studio.engine.fourier_tracker import analyze_windows_fourier
from tethys_harmony_studio.engine.melody_generator import (
    generate_fourier_constrained_melody,
    generate_variation_batch,
    invert_pc_vector,
    optimize_pc_distribution_for_balance,
)
from tethys_harmony_studio.engine.tonality_tracker import analyze_windows_tonality_and_harmony
from tethys_harmony_studio.engine.window_slicer import slice_time_windows
from tethys_harmony_studio.exporters.midi_exporter import export_composition_to_midi
from tethys_harmony_studio.exporters.musicxml_exporter import export_composition_to_musicxml


def _make_harmonic_song_session():
    """Synthesize a clean 4-chord musical phrase (C -> Am -> F -> G) and analyze it."""
    sr = 22050
    seg_dur = 2.5
    t = np.linspace(0.0, seg_dur, int(sr * seg_dur), endpoint=False)

    def _triad(pcs):
        y = np.zeros_like(t)
        for pc in pcs:
            f0 = 261.625565 * (2.0 ** (float(pc) / 12.0))
            y += 0.35 * np.sin(2.0 * np.pi * f0 * t) + 0.14 * np.sin(2.0 * np.pi * 2.0 * f0 * t)
        return y

    y_song = np.concatenate([
        _triad([0, 4, 7]),
        _triad([9, 0, 4]),
        _triad([5, 9, 0]),
        _triad([7, 11, 2]),
    ])
    mgr = AudioCacheManager()
    entry = mgr.load_from_waveform(y_song, sr, file_name="test_song.wav", n_fft=2048, hop_length=512)
    wins = slice_time_windows(entry, mode="fixed_sliding", window_sec=2.5, hop_sec=2.5)
    f_res = analyze_windows_fourier(entry, wins, aggregation="global_sum")
    full_res = analyze_windows_tonality_and_harmony(entry, wins, f_res)
    return entry, full_res


def test_inversion_and_inverse_fourier_optimization():
    """Verify Amiot (2016) inversion magnitude invariance and continuous inverse DFT optimization."""
    rng = np.random.default_rng(7)
    v = rng.uniform(0.1, 2.0, size=12)
    v_inv = invert_pc_vector(v, axis=4)

    f_orig = scalar_forces(normalize_pc_vector(v, mode="l2"))
    f_inv = scalar_forces(normalize_pc_vector(v_inv, mode="l2"))
    for b in range(1, 7):
        assert abs(f_orig[b] - f_inv[b]) < 1e-12

    # Continuous inverse Fourier balance fitting
    target_norm_dict = normalize_by_theoretical_max(f_orig)
    target_6d = np.array([target_norm_dict[b] for b in range(1, 7)], dtype=np.float64)
    w_fit = optimize_pc_distribution_for_balance(target_6d, seed=11)
    assert w_fit.shape == (12,)
    assert np.all(w_fit >= 0.0)
    f_fit_dict = normalize_by_theoretical_max(scalar_forces(normalize_pc_vector(w_fit, mode="l2")))
    fit_6d = np.array([f_fit_dict[b] for b in range(1, 7)], dtype=np.float64)
    rmse = float(np.sqrt(np.mean((fit_6d - target_6d) ** 2)))
    assert rmse < 0.02, f"Expected inverse Fourier RMSE < 0.02, got {rmse:.4f}"

    # Homometric diversity search: distinct PC profile with matching Fourier balance
    w_orig_u = normalize_pc_vector(v, mode="l2")
    w_hom = optimize_pc_distribution_for_balance(
        target_6d,
        avoid_weights=w_orig_u,
        diversity_weight=0.15,
        seed=23,
    )
    overlap = float(np.dot(w_hom, w_orig_u))
    assert overlap < 0.98
    print(f"[OK] test_inversion_and_inverse_fourier_optimization passed (rmse={rmse:.5f}, overlap={overlap:.3f})")


def test_iso_balance_repeatable_melody_variations():
    """Verify repeatable generation produces distinct melodies across seeds while preserving Fourier balance."""
    _, full_res = _make_harmonic_song_session()
    wins = full_res["windows"]

    comp_s1_a = generate_fourier_constrained_melody(wins, variation_mode="iso_balance_exact", seed=1, contour="arch", rhythm_style="lyrical")
    comp_s1_b = generate_fourier_constrained_melody(wins, variation_mode="iso_balance_exact", seed=1, contour="arch", rhythm_style="lyrical")
    comp_s2 = generate_fourier_constrained_melody(wins, variation_mode="iso_balance_exact", seed=2, contour="wave", rhythm_style="syncopated")

    midis_1a = [n["midi"] for n in comp_s1_a["lead_melody"]]
    midis_1b = [n["midi"] for n in comp_s1_b["lead_melody"]]
    midis_2 = [n["midi"] for n in comp_s2["lead_melody"]]

    # Same seed -> exact reproducibility; different seed -> distinct melody
    assert midis_1a == midis_1b
    assert midis_1a != midis_2
    assert len(midis_1a) >= 12 and len(midis_2) >= 12

    # High Fourier Balance fidelity on both variations
    for comp in (comp_s1_a, comp_s2):
        ver = comp["verification"]
        assert ver["melody_fidelity_pct"] >= 80.0, f"Low melody fidelity: {ver}"
        assert ver["melody_cosine_similarity"] >= 0.90, f"Low cosine similarity: {ver}"
        assert comp["creative_guide"]["pitch_range"] != ""
        assert comp["creative_guide"]["n_melody_notes"] == len(comp["lead_melody"])

    print(
        f"[OK] test_iso_balance_repeatable_melody_variations passed "
        f"(s1_fid={comp_s1_a['verification']['melody_fidelity_pct']:.1f}%, "
        f"s2_fid={comp_s2['verification']['melody_fidelity_pct']:.1f}%)"
    )


def test_all_four_variation_modes_and_batch():
    """Verify all 4 variation modes (iso_balance, transposed/inverted, homometric, morph) and batch generation."""
    _, full_res = _make_harmonic_song_session()
    wins = full_res["windows"]

    c_iso = generate_fourier_constrained_melody(wins, variation_mode="iso_balance_exact", seed=3)
    c_ti = generate_fourier_constrained_melody(
        wins, variation_mode="transposed_inverted", seed=3, transpose_semitones=5, invert_harmony=True
    )
    c_hom = generate_fourier_constrained_melody(wins, variation_mode="homometric_z_variation", seed=3)
    c_morph = generate_fourier_constrained_melody(
        wins, variation_mode="balance_morph", seed=3, morph_deltas={4: 0.30, 5: -0.15}
    )

    for c in (c_iso, c_ti, c_hom, c_morph):
        assert len(c["lead_melody"]) >= 8
        assert len(c["chord_events"]) == len(wins)
        assert len(c["bass_line"]) >= len(wins)
        assert len(c["window_blueprint"]) == len(wins)

    # Transposed/inverted target forces must preserve source forces identically
    for b_idx in range(6):
        assert abs(
            c_iso["verification"]["global_target_forces_6d"][b_idx]
            - c_ti["verification"]["global_target_forces_6d"][b_idx]
        ) < 1e-3

    # Balance morph with +0.30 F4 must raise target F4 compared to iso_balance
    assert (
        c_morph["verification"]["global_target_forces_6d"][3]
        > c_iso["verification"]["global_target_forces_6d"][3] + 0.10
    )

    batch = generate_variation_batch(wins, n_variations=3, base_seed=10)
    assert len(batch) == 3
    seqs = [tuple(n["midi"] for n in b["lead_melody"]) for b in batch]
    assert len(set(seqs)) == 3
    print("[OK] test_all_four_variation_modes_and_batch passed")


def test_stereo_wav_audio_synthesis_and_exports(tmp_path):
    """Verify lossless stereo WAV synthesis (all 4 timbres & 4 mix modes) plus Composition MIDI & MusicXML."""
    entry, full_res = _make_harmonic_song_session()
    comp = generate_fourier_constrained_melody(full_res["windows"], variation_mode="iso_balance_exact", seed=5)

    for timbre in ("concert_piano", "solo_flute", "warm_synth_lead", "celesta_harp"):
        wav_b, arr, sr_out = synthesize_composition_audio(
            comp, sr=22050, lead_timbre=timbre, mix_mode="full_arrangement"
        )
        assert sr_out == 22050
        assert arr.ndim == 2 and arr.shape[1] == 2
        assert np.all(np.isfinite(arr))
        assert float(np.max(np.abs(arr))) <= 0.98
        assert float(np.sqrt(np.mean(arr * arr))) > 0.01
        y_read, sr_read = sf.read(io.BytesIO(wav_b))
        assert sr_read == 22050 and y_read.shape == arr.shape

    for mix_m in ("full_arrangement", "melody_solo", "backing_only", "duet_with_source"):
        out_wav = tmp_path / f"mix_{mix_m}.wav"
        wav_b, arr, _ = synthesize_composition_audio(
            comp,
            sr=22050,
            lead_timbre="concert_piano",
            mix_mode=mix_m,
            source_waveform=entry.waveform,
            source_sr=entry.sr,
            output_path=out_wav,
        )
        assert out_wav.exists() and len(wav_b) > 2000
        assert float(np.sqrt(np.mean(arr * arr))) > 0.008

    # Verify Composition MIDI export (5 tracks, balanced note_on/note_off, non-empty lead melody)
    mid_path = tmp_path / "comp_melody.mid"
    mid_bytes = export_composition_to_midi(comp, output_path=mid_path)
    assert mid_path.exists() and len(mid_bytes) > 200
    mid_obj = mido.MidiFile(file=io.BytesIO(mid_bytes))
    assert len(mid_obj.tracks) == 5
    for t_idx in (1, 2, 3):
        active = set()
        n_on = 0
        for msg in mid_obj.tracks[t_idx]:
            if msg.type == "note_on" and msg.velocity > 0:
                active.add((msg.channel, msg.note))
                n_on += 1
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                active.discard((msg.channel, msg.note))
        assert n_on > 0 and len(active) == 0

    # Verify Composition MusicXML export
    xml_path = tmp_path / "comp_melody.musicxml"
    xml_str = export_composition_to_musicxml(comp, output_path=xml_path)
    assert xml_path.exists()
    root = ET.fromstring(xml_str)
    assert root.tag == "score-partwise"
    assert len(root.findall(".//part/measure")) == len(comp["window_blueprint"])
    print("[OK] test_stereo_wav_audio_synthesis_and_exports passed")
