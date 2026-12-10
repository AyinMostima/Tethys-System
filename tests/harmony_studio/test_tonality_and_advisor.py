"""
Phase 3 Unit Tests: Multi-Layer Tonality, Neo-Riemannian Tonnetz P/L/R,
Voice Leading, Forte Set Theory, and Compositional Advisor.

Tests:
    1. test_key_and_church_mode_recognition
    2. test_chord_and_tonnetz_plr_integration
    3. test_fourier_scale_advisor_mapping
    4. test_parsimonious_voice_leading_and_icv
    5. test_composition_basket_transposition_invariance
"""
from __future__ import annotations

import numpy as np
import pytest

from tethys_harmony_studio.config.scales_and_modes import (
    KK_MAJOR_PROFILE,
    KK_MINOR_PROFILE,
    PITCH_CLASS_NAMES,
)
from tethys_harmony_studio.engine.audio_cache import AudioCacheManager
from tethys_harmony_studio.engine.window_slicer import slice_time_windows
from tethys_harmony_studio.engine.fourier_tracker import (
    analyze_single_pc_vector_fourier,
    analyze_windows_fourier,
)
from tethys_harmony_studio.engine.tonality_tracker import (
    FourierCompositionAdvisor,
    analyze_pcset_theory,
    analyze_windows_tonality_and_harmony,
    compute_parsimonious_voice_leading,
    recognize_window_key_and_mode,
)
from tethys_harmony_studio.engine.composition_basket import (
    CompositionBasket,
    query_windows_by_criteria,
)


def _synth_chord_segment(pcs: list[int], sr: int, duration_sec: float) -> np.ndarray:
    """Synthesize a clean multi-octave harmonic triad waveform for given pitch classes."""
    t = np.linspace(0.0, duration_sec, int(sr * duration_sec), endpoint=False)
    y = np.zeros_like(t)
    for pc in pcs:
        # Fundamental in Octave 4 (C4 = 261.6256 Hz) + 2nd harmonic
        f0 = 261.625565 * (2.0 ** (float(pc) / 12.0))
        y += 0.35 * np.sin(2.0 * np.pi * f0 * t)
        y += 0.15 * np.sin(2.0 * np.pi * (2.0 * f0) * t)
    return y


def test_key_and_church_mode_recognition():
    """Verify recognition of C Major, A Minor, D Dorian, F Lydian, and C Gong Pentatonic."""
    # 1. C Major profile
    c_maj_vec = np.asarray(KK_MAJOR_PROFILE, dtype=np.float64)
    res_cmaj = recognize_window_key_and_mode(c_maj_vec)
    assert res_cmaj["key_name"] == "C Major"
    assert res_cmaj["church_mode"] == "C Ionian"

    # 2. A Minor profile (shifted by +9 semitones)
    a_min_vec = np.roll(np.asarray(KK_MINOR_PROFILE, dtype=np.float64), 9)
    res_amin = recognize_window_key_and_mode(a_min_vec)
    assert res_amin["key_name"] == "A Minor"
    assert res_amin["church_mode"] == "A Aeolian"

    # 3. D Dorian distribution (D=2 tonic, F=5 minor third, A=9 fifth, B=11 characteristic 6th + white keys)
    d_dorian = np.zeros(12)
    for pc in (2, 4, 5, 7, 9, 11, 0):
        d_dorian[pc] = 1.0
    d_dorian[2] = 1.6  # D tonic emphasis
    d_dorian[9] = 1.3  # A fifth
    d_dorian[11] = 1.25  # B raised 6th
    res_ddor = recognize_window_key_and_mode(d_dorian)
    assert res_ddor["church_mode"] == "D Dorian"
    assert res_ddor["church_mode_pcs"] == [2, 4, 5, 7, 9, 11, 0]

    # 4. F Lydian distribution (F=5 tonic, A=9 third, C=0 fifth, B=11 raised 4th + white keys)
    f_lydian = np.zeros(12)
    for pc in (5, 7, 9, 11, 0, 2, 4):
        f_lydian[pc] = 1.0
    f_lydian[5] = 1.6
    f_lydian[0] = 1.3
    f_lydian[11] = 1.25
    res_flyd = recognize_window_key_and_mode(f_lydian)
    assert res_flyd["church_mode"] == "F Lydian"

    # 5. C Gong Pentatonic [0, 2, 4, 7, 9]
    c_gong = np.zeros(12)
    c_gong[[0, 2, 4, 7, 9]] = 1.0
    res_cgong = recognize_window_key_and_mode(c_gong)
    assert res_cgong["pentatonic_mode"] == "C Gong"
    assert res_cgong["pentatonic_notes"] == ["C", "D", "E", "G", "A"]

    print("[OK] test_key_and_church_mode_recognition passed")


def test_chord_and_tonnetz_plr_integration():
    """Verify synthetic C -> Am -> F -> G progression yields ['C', 'Am', 'F', 'G'] and 'R' on C -> Am."""
    sr = 22050
    seg_dur = 2.5
    y_c = _synth_chord_segment([0, 4, 7], sr, seg_dur)    # C Major
    y_am = _synth_chord_segment([9, 0, 4], sr, seg_dur)   # A Minor
    y_f = _synth_chord_segment([5, 9, 0], sr, seg_dur)    # F Major
    y_g = _synth_chord_segment([7, 11, 2], sr, seg_dur)   # G Major
    y_full = np.concatenate([y_c, y_am, y_f, y_g])

    manager = AudioCacheManager()
    entry = manager.load_from_waveform(y_full, sr, file_name="prog_C_Am_F_G.wav", n_fft=2048, hop_length=512)
    windows = slice_time_windows(
        entry,
        mode="custom_intervals",
        custom_intervals=[(0.2, 2.3), (2.7, 4.8), (5.2, 7.3), (7.7, 9.8)],
    )
    f_res = analyze_windows_fourier(entry, windows)
    full_res = analyze_windows_tonality_and_harmony(entry, windows, f_res, hmm_self_transition_prob=0.80)

    win_list = full_res["windows"]
    chords = [w["hmm_chord"] for w in win_list]
    assert chords == ["C", "Am", "F", "G"], f"Expected ['C', 'Am', 'F', 'G'], got {chords}"

    # C -> Am is the canonical Relative (R) Neo-Riemannian transformation
    assert win_list[1]["plr_from_prev"] == "R"
    # Am -> F is the canonical Leading-Tone Exchange (L) transformation
    assert win_list[2]["plr_from_prev"] == "L"
    # Verify non-trivial 2D Tonnetz coordinates and convex hull
    assert any(abs(w["tonnetz_x"]) > 1e-4 or abs(w["tonnetz_y"]) > 1e-4 for w in win_list)
    assert len(full_res["tonnetz_lattice"]["nodes"]) == 12
    assert len(full_res["tonnetz_lattice"]["convex_hull"]) >= 4

    print("[OK] test_chord_and_tonnetz_plr_integration passed")


def test_fourier_scale_advisor_mapping():
    """Verify FourierCompositionAdvisor maps high F5 -> Diatonic/Pentatonic, F4 -> Octatonic, F6 -> Whole-Tone."""
    # 1. High F5 Pentatonic / Diatonic
    v_f5 = np.zeros(12)
    v_f5[[0, 2, 4, 7, 9]] = [1.5, 1.0, 1.2, 1.3, 1.0]
    f5_info = analyze_single_pc_vector_fourier(v_f5)
    t5_info = recognize_window_key_and_mode(v_f5)
    adv_f5 = FourierCompositionAdvisor.recommend_for_window(f5_info, t5_info, "C")
    assert "Pentatonic" in adv_f5["recommended_family"] or "Diatonic" in adv_f5["recommended_family"]

    # 2. High F4 Octatonic (OCT_0_1)
    v_f4 = np.zeros(12)
    v_f4[[0, 1, 3, 4, 6, 7, 9, 10]] = 1.0
    f4_info = analyze_single_pc_vector_fourier(v_f4)
    t4_info = recognize_window_key_and_mode(v_f4)
    adv_f4 = FourierCompositionAdvisor.recommend_for_window(f4_info, t4_info, "C")
    assert "Octatonic" in adv_f4["recommended_family"]
    assert adv_f4["recommended_pcs"] == [0, 1, 3, 4, 6, 7, 9, 10]

    # 3. High F6 Whole-Tone (WT_1 odd whole-tone)
    v_f6 = np.zeros(12)
    v_f6[[1, 3, 5, 7, 9, 11]] = 1.0
    f6_info = analyze_single_pc_vector_fourier(v_f6)
    t6_info = recognize_window_key_and_mode(v_f6)
    adv_f6 = FourierCompositionAdvisor.recommend_for_window(f6_info, t6_info, "C#")
    assert "Whole-Tone" in adv_f6["recommended_family"]
    assert adv_f6["recommended_pcs"] == [1, 3, 5, 7, 9, 11]

    # 4. High F3 Hexatonic (Northern Hexatonic [0, 1, 4, 5, 8, 9])
    v_f3 = np.zeros(12)
    v_f3[[0, 1, 4, 5, 8, 9]] = 1.0
    f3_info = analyze_single_pc_vector_fourier(v_f3)
    t3_info = recognize_window_key_and_mode(v_f3)
    adv_f3 = FourierCompositionAdvisor.recommend_for_window(f3_info, t3_info, "C")
    assert "Hexatonic" in adv_f3["recommended_family"]
    assert adv_f3["recommended_pcs"] == [0, 1, 4, 5, 8, 9]

    print("[OK] test_fourier_scale_advisor_mapping passed")


def test_parsimonious_voice_leading_and_icv():
    """Verify Forte ICV and parsimonious voice leading on C Major -> A Minor (R transformation)."""
    # 1. C Major triad [0, 4, 7] ICV must be [0, 0, 1, 1, 1, 0] and Forte 3-11
    c_triad_theory = analyze_pcset_theory([0, 4, 7])
    assert c_triad_theory["icv"] == [0, 0, 1, 1, 1, 0]
    assert c_triad_theory["forte_number"] == "3-11"

    # Pentatonic [0, 2, 4, 7, 9] -> 5-35
    pent_theory = analyze_pcset_theory([0, 2, 4, 7, 9])
    assert pent_theory["forte_number"] == "5-35"

    # Octatonic [0, 1, 3, 4, 6, 7, 9, 10] -> 8-28
    oct_theory = analyze_pcset_theory([0, 1, 3, 4, 6, 7, 9, 10])
    assert oct_theory["forte_number"] == "8-28"

    # 2. Voice leading C Major [0, 4, 7] -> A Minor [9, 0, 4]
    vl = compute_parsimonious_voice_leading([0, 4, 7], [9, 0, 4])
    assert set(vl["common_tones_notes"]) == {"C", "E"}
    assert vl["l1_semitone_distance"] == 2
    moving = [m for m in vl["voice_moves"] if m["semitones"] != 0]
    assert len(moving) == 1
    assert moving[0]["from_note"] == "G"
    assert moving[0]["to_note"] == "A"
    assert moving[0]["semitones"] == 2

    print("[OK] test_parsimonious_voice_leading_and_icv passed")


def test_composition_basket_transposition_invariance():
    """Verify Quinn's Fourier balance magnitude invariance under +5 and +7 semitone shifts in CompositionBasket."""
    v_c = np.zeros(12)
    v_c[[0, 4, 7]] = [1.5, 1.1, 1.2]
    base_win = analyze_single_pc_vector_fourier(v_c)
    base_win.update(recognize_window_key_and_mode(v_c))
    base_win["window_id"] = 0
    base_win["start_sec"] = 0.0
    base_win["end_sec"] = 4.0
    base_win["duration_sec"] = 4.0
    base_win["hmm_chord"] = "C"
    base_win["pc_weights_raw"] = v_c.tolist()

    basket = CompositionBasket()
    item0 = basket.add_window("aud_1", "sample.wav", base_win, semitone_shift=0)
    assert item0["hmm_chord"] == "C"
    assert item0["key_tonic"] == "C"

    # Shift by +5 semitones (C -> F) and +7 semitones (C -> G)
    for shift_semitones, expected_note in [(5, "F"), (7, "G")]:
        shifted_item = basket.transpose_item(item0["basket_item_id"], semitone_shift=shift_semitones)
        for b in range(1, 7):
            orig_f = float(item0["forces_raw"][b])
            new_f = float(shifted_item["forces_raw"][b])
            assert abs(orig_f - new_f) < 1e-12, f"Balance F_{b} changed under transposition: {orig_f} vs {new_f}"

        assert shifted_item["key_tonic"] == expected_note
        assert shifted_item["hmm_chord"] == expected_note
        expected_axis_pc = (int(item0["semantics"]["f5_tonal_axis_pc"]) + shift_semitones) % 12
        assert int(shifted_item["semantics"]["f5_tonal_axis_pc"]) == expected_axis_pc

    # Also test query_windows_by_criteria
    filtered = query_windows_by_criteria([item0], min_f5_norm=0.25, reliable_only=True)
    assert len(filtered) == 1

    print("[OK] test_composition_basket_transposition_invariance passed")
