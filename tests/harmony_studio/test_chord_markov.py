"""
Tests of the optional chord transition model of the Composer Studio
(tethys_harmony_studio/engine/chord_markov.py) and of its use by the section composer.
"""
import io

import mido
import numpy as np
import pytest

from tethys_harmony_studio.engine import chord_markov as cm
from tethys_harmony_studio.engine.section_composer import compose_sections

DIATONIC = [1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1]
OCTATONIC = [1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0]
TURNAROUND = [(0, False), (9, True), (5, False), (7, False)]  # C  Am  F  G


def _triad_midi(progression, repeats=4, beats_per_chord=2, ticks_per_beat=480):
    """Block triads, one per chord, as the bytes of a MIDI file."""
    mid = mido.MidiFile(ticks_per_beat=ticks_per_beat)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    for _ in range(repeats):
        for root, minor in progression:
            pitches = [60 + root, 60 + root + (3 if minor else 4), 60 + root + 7]
            for pitch in pitches:
                track.append(mido.Message("note_on", note=pitch, velocity=80, time=0))
            for k, pitch in enumerate(pitches):
                track.append(mido.Message("note_off", note=pitch, velocity=0,
                                          time=beats_per_chord * ticks_per_beat if k == 0 else 0))
    buf = io.BytesIO()
    mid.save(file=buf)
    return buf.getvalue()


def test_functional_table_follows_its_parameters():
    table = cm.functional_table(dominant_share=0.8, substitute_share=0.3, hold_prob=0.2)
    assert table.shape == cm.TABLE_SHAPE
    assert np.allclose(table.sum(axis=(1, 2)), 1.0)
    assert np.all(table > 0.0)
    for q in range(2):
        assert table[q, 0, q] == pytest.approx(0.2)
        moving = table[q].sum(axis=1)
        dominant = moving[[5, 8, 9, 1, 2]].sum()
        subdominant = moving[[7, 3, 4, 10, 11]].sum()
        # The uniform floor moves little mass, so the class shares stay near d and 1 - d.
        assert dominant / (dominant + subdominant) == pytest.approx(0.8, abs=0.02)
        assert moving[5] > moving[7] > moving[6]

    matrix = cm.expand_table(table)
    assert matrix.shape == (24, 24)
    assert np.allclose(matrix.sum(axis=1), 1.0)
    # Transposition invariance: C -> F equals D -> G; G -> C is the fifth down.
    assert matrix[0, 5] == pytest.approx(matrix[2, 7])
    assert matrix[7, 0] > matrix[0, 7]


def test_root_motion_classes():
    assert cm.classify_root_motion(5) == "dominant"       # G -> C
    assert cm.classify_root_motion(-3) == "dominant"      # C -> A (third down)
    assert cm.classify_root_motion(2) == "dominant"       # F -> G (second up)
    assert cm.classify_root_motion(7) == "subdominant"    # C -> G
    assert cm.classify_root_motion(6) == "tritone"
    assert cm.classify_root_motion(0) == "hold"
    assert cm.classify_root_motion(0, same_quality=False) == "parallel"
    info = cm.describe_progression(["C", "Am", "F", "G", "C", "C"], cm.functional_table())
    assert info["motion_classes"] == [None, "dominant", "dominant", "dominant", "dominant", "hold"]
    assert info["motion_counts"]["dominant"] == 4 and info["n_steps"] == 5
    assert info["mean_log2_prob"] < 0.0


def test_midi_chords_are_read_and_counted():
    seq = cm.midi_chord_sequence(_triad_midi(TURNAROUND, repeats=3), segment_beats=2.0)
    labels = [cm.CHORD_LABELS[c] for c in seq]
    assert labels == ["C", "Am", "F", "G"] * 3

    model = cm.learn_model([("turnaround.mid", _triad_midi(TURNAROUND)), ("broken.mid", b"not a midi file")],
                           segment_beats=2.0)
    assert model["n_files"] == 1 and model["failed_files"] == ["broken.mid"]
    assert model["n_transitions"] == 15
    counts = np.asarray(model["counts"])
    assert counts[0, 9, 1] == 4      # C -> Am
    assert counts[1, 8, 0] == 4      # Am -> F
    assert counts[0, 2, 0] == 4      # F -> G
    assert counts[0, 5, 0] == 3      # G -> C
    table = np.asarray(model["table"])
    assert np.allclose(table.sum(axis=(1, 2)), 1.0)
    assert table[1, 8, 0] == table[1].max()

    # A table survives export and import; transposed input gives the same counts.
    again = cm.model_from_json({k: v for k, v in model.items()})
    assert np.allclose(again["table"], model["table"])
    shifted = [((root + 3) % 12, minor) for root, minor in TURNAROUND]
    assert np.allclose(cm.learn_model([("t.mid", _triad_midi(shifted))])["counts"], model["counts"])

    with pytest.raises(ValueError):
        cm.learn_model([("broken.mid", b"not a midi file")])
    with pytest.raises(ValueError):
        cm.model_from_json({"table": [[0.0]]})


def test_plan_follows_the_learned_table_and_the_targets():
    model = cm.learn_model([("turnaround.mid", _triad_midi(TURNAROUND))])
    table = cm.set_hold_probability(np.asarray(model["table"]), 0.0)
    targets = np.tile(np.asarray(DIATONIC, dtype=float), (8, 1))

    best = cm.plan_chords(targets, table, weight=1.0, decode="best")
    assert len(best["chords"]) == 8
    # Without holds, every step of the most probable path through a C major target is a
    # transition seen in the corpus (in any transposition, e.g. F -> Dm like C -> Am).
    counts = np.asarray(model["counts"])
    idx = best["indices"]
    for i, j in zip(idx[:-1], idx[1:]):
        assert counts[i // 12, (j % 12 - i % 12) % 12, j // 12] > 0
    assert all(c in {"C", "Dm", "Em", "F", "G", "Am"} for c in best["chords"])
    assert best["transition_prob"][0] is None and min(best["fit"]) > 0.6

    # Weight 0 ignores the table: every phrase takes its best-fitting chord.
    free = cm.plan_chords(targets, table, weight=0.0, decode="best")
    fit = cm.chord_fit(targets)
    assert all(fit[cm.CHORD_LABELS.index(c), t] == pytest.approx(fit[:, t].max()) for t, c in enumerate(free["chords"]))

    one = cm.plan_chords(targets, table, decode="sample", seed=7)
    two = cm.plan_chords(targets, table, decode="sample", seed=7)
    assert one["chords"] == two["chords"]
    assert cm.plan_chords(targets[:1], table)["chords"][0] in {"C", "F"}
    assert cm.plan_chords(np.zeros((0, 12)), table)["chords"] == []
    with pytest.raises(ValueError):
        cm.plan_chords(targets, table, decode="greedy")


def test_section_composer_uses_the_chord_plan():
    plan = [
        {"name": "A", "kind": "manual", "pc_weights": DIATONIC, "duration_sec": 12.0, "phrase_sec": 3.0},
        {"name": "B", "kind": "manual", "pc_weights": OCTATONIC, "duration_sec": 6.0, "phrase_sec": 3.0},
    ]
    base = compose_sections(plan, {}, bpm=100, seed=3)
    assert base["chord_plan"] is None

    table = cm.functional_table(hold_prob=0.0)
    chord_model = {"table": table.tolist(), "weight": 1.0, "decode": "best", "info": {"kind": "functional"}}
    comp = compose_sections(plan, {}, bpm=100, seed=3, chord_model=chord_model)
    cp = comp["chord_plan"]
    chords = [wb["chord"] for wb in comp["window_blueprint"]]
    assert chords == cp["chords"] and len(chords) == 6
    assert cp["baseline"]["chords"] == [wb["chord"] for wb in base["window_blueprint"]]
    assert cp["motion_counts"]["hold"] == 0
    assert cp["mean_log2_prob"] > cp["baseline"]["mean_log2_prob"]
    # The accompaniment plays the planned chords and the targets are untouched.
    assert [ev["chord_label"] for ev in comp["chord_events"]][0] == chords[0]
    for wb, wb0 in zip(comp["window_blueprint"], base["window_blueprint"]):
        assert wb["target_forces_norm"] == wb0["target_forces_norm"]
        assert wb["chord_motion_class"] in (None, "dominant", "subdominant", "tritone", "parallel", "hold")
    assert comp["verification"]["melody_fidelity_pct"] > 60.0
    # Same plan, seed and model give the same piece.
    again = compose_sections(plan, {}, bpm=100, seed=3, chord_model=chord_model)
    assert [n["midi"] for n in again["lead_melody"]] == [n["midi"] for n in comp["lead_melody"]]


def test_chord_model_api_end_to_end():
    from fastapi.testclient import TestClient

    from tethys_harmony_studio.ui.server import create_app

    client = TestClient(create_app())
    assert client.get("/api/composer/chord_models").json()["learned"] == []

    r_learn = client.post(
        "/api/composer/chord_model/learn",
        files=[("files", ("turnaround.mid", _triad_midi(TURNAROUND), "audio/midi"))],
        data={"name": "turnaround", "segment_beats": "2"},
    )
    assert r_learn.status_code == 200, r_learn.text
    model_id = r_learn.json()["added"][0]["id"]
    assert r_learn.json()["added"][0]["n_transitions"] == 15

    r_table = client.post("/api/composer/chord_model/table", json={"model": model_id, "hold_prob": 0.1})
    rows = r_table.json()["rows"]
    assert len(rows) == 48
    assert sum(r["prob"] for r in rows if r["from_quality"] == "major") == pytest.approx(1.0, abs=1e-3)
    assert client.post("/api/composer/chord_model/table", json={"model": "off"}).status_code == 400

    plan = {"bpm": 100, "seed": 5,
            "sections": [{"name": "A", "kind": "manual", "pc_weights": DIATONIC, "duration_sec": 12.0, "phrase_sec": 3.0}]}
    plain = client.post("/api/composer/generate", json=plan).json()
    assert plain["chord_plan"] is None
    for chord in ({"model": "functional"}, {"model": model_id, "decode": "best", "hold_prob": 0.0}):
        r_gen = client.post("/api/composer/generate", json={**plan, "chord": chord})
        assert r_gen.status_code == 200, r_gen.text
        comp = r_gen.json()
        assert comp["chord_plan"]["chords"] == [wb["chord"] for wb in comp["window_blueprint"]]
        assert comp["chord_plan"]["model"]["id"] == chord["model"]
        assert client.get(f"/api/compose/export/{comp['composition_id']}/midi").content[:4] == b"MThd"
    assert client.post("/api/composer/generate", json={**plan, "chord": {"model": "missing"}}).status_code == 400
    assert client.post("/api/composer/generate", json={**plan, "chord": {"model": "functional", "decode": "x"}}).status_code == 400

    r_export = client.get(f"/api/composer/chord_model/{model_id}/export")
    assert r_export.status_code == 200
    r_import = client.post("/api/composer/chord_model/learn",
                           files=[("files", ("table.json", r_export.content, "application/json"))])
    assert r_import.status_code == 200 and r_import.json()["added"][0]["n_transitions"] == 15
    assert len(client.delete(f"/api/composer/chord_model/{model_id}").json()["learned"]) == 1
    assert client.post("/api/composer/chord_model/learn",
                       files=[("files", ("broken.mid", b"xx", "audio/midi"))]).status_code == 400

    r_idx = client.get("/")
    for marker in ("cmpHarmony", "cmpChModel", "cmpChordPlan", "composer_chords.js"):
        assert marker in r_idx.text
    assert client.get("/static/composer_chords.js").status_code == 200
