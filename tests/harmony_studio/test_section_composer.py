"""
Unit tests for the Composer Studio back end (engine/section_composer.py and its API).

Tests:
    1. test_probe_forward_and_rotation
    2. test_probe_inverse_reaches_reachable_target
    3. test_summarize_time_range_overlap_weighting
    4. test_compose_manual_sections_timeline_and_metadata
    5. test_glide_blends_towards_next_section
    6. test_plan_limits_are_enforced
    7. test_composer_api_end_to_end
"""
from __future__ import annotations

from fastapi.testclient import TestClient
import numpy as np
import pytest

from tethys_system.constants.fourier_balances import FOURIER_BALANCES

from tethys_harmony_studio.engine.section_composer import (
    MAX_TOTAL_DURATION_SEC,
    build_section_windows,
    compose_sections,
    probe_balance,
    summarize_time_range,
)
from tethys_harmony_studio.ui.server import create_app


def _pcset_weights(pcs):
    w = [0.0] * 12
    for p in pcs:
        w[p] = 1.0
    return w


def _forces(d):
    return np.array([float(d.get(b, d.get(str(b)))) for b in range(1, 7)])


def test_probe_forward_and_rotation():
    """Each prototype set peaks on its own balance; transposition keeps every magnitude."""
    for b in (3, 4, 5, 6):
        out = probe_balance(_pcset_weights(FOURIER_BALANCES[b].prototype_pcset))
        assert out["dominant_balance_b"] == b
        assert len(out["pc_weights_l1"]) == 12
        assert abs(sum(out["pc_weights_l1"]) - 1.0) < 1e-4

    base = probe_balance(_pcset_weights([0, 2, 4, 5, 7, 9, 11]))
    moved = probe_balance(_pcset_weights([0, 2, 4, 5, 7, 9, 11]), rotate_semitones=7)
    assert np.allclose(_forces(base["forces_norm"]), _forces(moved["forces_norm"]), atol=1e-5)
    assert moved["rotate_semitones"] == 7
    assert moved["pc_weights_l1"] != base["pc_weights_l1"]
    assert base["H_delta_norm"] == pytest.approx(
        _forces(base["forces_norm"])[4] - _forces(base["forces_norm"])[3], abs=1e-5
    )

    with pytest.raises(ValueError):
        probe_balance(None, None)
    with pytest.raises(ValueError):
        probe_balance([0.0] * 12)


def test_probe_inverse_reaches_reachable_target():
    """A target taken from a real distribution is reachable, so the residual is small."""
    ref = probe_balance([0.9, 0.0, 0.5, 0.0, 0.7, 0.4, 0.0, 0.8, 0.0, 0.5, 0.0, 0.2])
    target = [float(v) for v in _forces(ref["forces_norm"])]
    out = probe_balance(None, target, seed=3)
    assert out["target_rmse"] < 0.02
    assert set(out["target_forces_norm"].keys()) == set(range(1, 7))
    # An unreachable target is reported honestly through a large residual.
    far = probe_balance(None, [0.9] * 6, seed=3)
    assert far["target_rmse"] > 0.2


def test_summarize_time_range_overlap_weighting():
    """Mean balance and pooled weights follow the overlap of each window with the range."""
    w_a = _pcset_weights([0, 4, 7])
    w_b = _pcset_weights([1, 5, 8])
    windows = [
        {"window_id": 0, "start_sec": 0.0, "end_sec": 4.0, "hmm_chord": "C",
         "forces_norm": {b: 0.10 for b in range(1, 7)}, "pc_weights_l1": [v / 3.0 for v in w_a]},
        {"window_id": 1, "start_sec": 4.0, "end_sec": 8.0, "hmm_chord": "C#",
         "forces_norm": {b: 0.30 for b in range(1, 7)}, "pc_weights_l1": [v / 3.0 for v in w_b]},
    ]
    out = summarize_time_range(windows, 3.0, 6.0)  # 1 s of window 0, 2 s of window 1
    assert out["n_windows"] == 2 and out["window_ids"] == [0, 1]
    assert out["forces_norm"][5] == pytest.approx((1 * 0.10 + 2 * 0.30) / 3.0, abs=1e-6)
    assert out["H_delta_norm"] == pytest.approx(0.0, abs=1e-6)
    assert out["pc_weights_l1"][0] == pytest.approx((1.0 / 3.0) / 3.0, abs=1e-5)
    assert out["pc_weights_l1"][1] == pytest.approx((2.0 / 3.0) / 3.0, abs=1e-5)
    assert out["chord"] == "C#"

    # A range that touches no window falls back to the nearest one.
    far = summarize_time_range(windows, 20.0, 21.0)
    assert far["window_ids"] == [1]
    with pytest.raises(ValueError):
        summarize_time_range([], 0.0, 1.0)


def _manual(name, pcs, duration, **extra):
    sec = {"name": name, "kind": "manual", "pc_weights": _pcset_weights(pcs),
           "duration_sec": duration, "phrase_sec": 4.0}
    sec.update(extra)
    return sec


def test_compose_manual_sections_timeline_and_metadata():
    """Two hand-built sections are placed one after the other on one clock."""
    plan = [
        _manual("Diatonic", [0, 2, 4, 5, 7, 9, 11], 12.0, contour="arch", rhythm_style="lyrical"),
        _manual("Octatonic", [0, 1, 3, 4, 6, 7, 9, 10], 8.0, contour="wave", rhythm_style="syncopated"),
    ]
    comp = compose_sections(plan, {}, bpm=96.0, seed=5)

    assert comp["total_duration_sec"] == pytest.approx(20.0, abs=1e-3)
    assert [s["name"] for s in comp["sections"]] == ["Diatonic", "Octatonic"]
    assert comp["sections"][0]["n_phrases"] == 3 and comp["sections"][1]["n_phrases"] == 2
    assert comp["sections"][1]["start_sec"] == pytest.approx(12.0, abs=1e-3)
    assert len(comp["window_blueprint"]) == 5
    assert len(comp["verification"]["per_window"]) == 5
    assert comp["parameters"]["bpm"] == 96.0

    starts = [n["start_sec"] for n in comp["lead_melody"]]
    assert starts == sorted(starts)
    assert all(0.0 <= n["start_sec"] < 20.0 + 1e-6 for n in comp["lead_melody"])
    ids = [n["note_id"] for n in comp["lead_melody"]]
    assert len(ids) == len(set(ids))
    for n in comp["lead_melody"]:
        sec = comp["sections"][n["section_index"]]
        assert sec["start_sec"] - 1e-6 <= n["start_sec"] <= sec["end_sec"] + 1e-6
        assert sec["first_window_index"] <= n["window_index"] < sec["first_window_index"] + sec["n_phrases"]

    # Section targets differ in the expected direction: diatonic vs octatonic.
    d_sec, o_sec = comp["sections"]
    assert d_sec["target_forces_norm"][5] > o_sec["target_forces_norm"][5]
    assert o_sec["target_forces_norm"][4] > d_sec["target_forces_norm"][4]
    assert 0.0 <= d_sec["melody_fidelity_pct"] <= 100.0
    assert comp["verification"]["melody_fidelity_pct"] > 60.0
    # Melody pitch-class shares (used by the prompt builder) are a distribution.
    for sec in (d_sec, o_sec):
        assert len(sec["melody_pc_weights_l1"]) == 12
        assert sum(sec["melody_pc_weights_l1"]) == pytest.approx(1.0, abs=1e-3)

    # Same plan and seed give the same piece.
    again = compose_sections(plan, {}, bpm=96.0, seed=5)
    assert [n["midi"] for n in again["lead_melody"]] == [n["midi"] for n in comp["lead_melody"]]


def test_glide_blends_towards_next_section():
    """With a glide the later phrases of a section move towards the next section's target."""
    sec = _manual("A", [0, 2, 4, 5, 7, 9, 11], 16.0, transition="glide")
    nxt = np.array([0.05, 0.05, 0.05, 0.45, 0.05, 0.05])
    held = build_section_windows({**sec, "transition": "hold"}, None)
    glided = build_section_windows(sec, None, glide_to_forces=nxt, seed=2)
    assert len(held) == len(glided) == 4
    assert held[0]["forces_norm"] == glided[0]["forces_norm"]
    f4 = [w["forces_norm"][4] for w in glided]
    assert f4 == sorted(f4) and f4[-1] > f4[0]
    assert glided[2]["forces_norm"][4] == pytest.approx(
        0.5 * held[2]["forces_norm"][4] + 0.5 * 0.45, abs=1e-5
    )
    assert [w["window_id"] for w in build_section_windows(sec, None, window_id_offset=7)] == [7, 8, 9, 10]


def test_plan_limits_are_enforced():
    """Empty plans, missing sources and over-long plans are refused with a clear error."""
    with pytest.raises(ValueError):
        compose_sections([], {})
    with pytest.raises(ValueError):
        compose_sections([{"kind": "follow", "audio_id": "nope", "start_sec": 0, "end_sec": 5, "duration_sec": 8}], {})
    with pytest.raises(ValueError):
        compose_sections([_manual("Long", [0, 4, 7], MAX_TOTAL_DURATION_SEC + 10.0)], {})
    with pytest.raises(ValueError):
        build_section_windows({"kind": "manual", "duration_sec": 8.0}, None)


def test_composer_api_end_to_end():
    """Probe, range and multi-section generation through the HTTP API on a bundled recording."""
    app = create_app()
    client = TestClient(app)

    r_probe = client.post("/api/composer/probe", json={"pc_weights": _pcset_weights([0, 2, 4, 6, 8, 10])})
    assert r_probe.status_code == 200
    assert r_probe.json()["dominant_balance_b"] == 6
    assert client.post("/api/composer/probe", json={}).status_code == 400

    assert client.post("/api/composer/range", json={"start_sec": 0, "end_sec": 5}).status_code == 404

    examples = client.get("/api/audio/examples").json()["examples"]
    r_load = client.post(
        "/api/audio/load",
        json={"file_path": examples[0]["relative_path"], "window_sec": 3.0, "hop_sec": 2.0},
    )
    assert r_load.status_code == 200
    audio_id = r_load.json()["audio_id"]

    r_range = client.post("/api/composer/range", json={"audio_id": audio_id, "start_sec": 10.0, "end_sec": 25.0})
    assert r_range.status_code == 200
    rng = r_range.json()
    assert rng["audio_id"] == audio_id and rng["n_windows"] >= 5
    assert len(rng["pc_weights_l1"]) == 12

    plan = {
        "bpm": 100,
        "seed": 4,
        "sections": [
            {"name": "Follow", "kind": "follow", "audio_id": audio_id, "start_sec": 10.0, "end_sec": 25.0,
             "duration_sec": 12.0, "phrase_sec": 3.0},
            {"name": "Average", "kind": "average", "start_sec": 30.0, "end_sec": 50.0,
             "duration_sec": 8.0, "phrase_sec": 4.0, "transition": "glide"},
            {"name": "Manual", "kind": "manual", "pc_weights": rng["pc_weights_l1"], "rotate_semitones": 5,
             "duration_sec": 8.0, "phrase_sec": 4.0, "rhythm_style": "arpeggiated"},
        ],
    }
    r_gen = client.post("/api/composer/generate", json=plan)
    assert r_gen.status_code == 200, r_gen.text
    comp = r_gen.json()
    assert comp["total_duration_sec"] == pytest.approx(28.0, abs=1e-3)
    assert [s["kind"] for s in comp["sections"]] == ["follow", "average", "manual"]
    assert comp["sections"][0]["file_name"] == r_load.json()["file_name"]
    assert comp["sections"][2]["file_name"] is None
    assert comp["source_audio_id"] is None
    assert len(comp["lead_melody"]) > 10

    r_wav = client.get(comp["audio_urls"]["full_arrangement"])
    assert r_wav.status_code == 200 and r_wav.content[:4] == b"RIFF"
    cid = comp["composition_id"]
    assert client.get(f"/api/compose/export/{cid}/midi").content[:4] == b"MThd"
    assert client.get(f"/api/compose/export/{cid}/musicxml").status_code == 200

    r_bad = client.post("/api/composer/generate", json={"sections": []})
    assert r_bad.status_code == 400

    # The Composer page ships with the main document and its three scripts.
    r_idx = client.get("/")
    for marker in ("composerView", "cmpClockCanvas", "cmpRollCanvas", "cmpPrText", 'data-view-btn="compose"'):
        assert marker in r_idx.text
    for name in ("composer.js", "composer_prompt.js", "composer_i18n.js"):
        r_js = client.get(f"/static/{name}")
        assert r_js.status_code == 200 and len(r_js.text) > 1000
