"""
Chord transition models for the Composer Studio (optional harmony planner).

The Fourier balance of a phrase fixes its pitch-class content but says nothing
about the order of chords. This module adds a first-order Markov model over the
24 major and minor triads and combines it with the fit of every chord to the
phrase target, so a progression follows a chord grammar and still agrees with the
Fourier balance target of each phrase.

Two sources of the transition table are supported:

    functional  rule table built from root-motion classes (no data needed)
    learned     table counted from symbolic music (MIDI files)

Reused existing code (nothing is re-implemented here):
    - chord templates:  tethys_system.analyzer.chord.generate_chord_templates
    - softmax:          tethys_system.core.hmm_utils.apply_observation_smoothing
    - Viterbi decoding: tethys_system.core.hmm_utils.viterbi_decode
    - MIDI reading:     mido (already used by the MIDI exporter)

References:
    - Ames, C. (1989). The Markov process as a compositional model: a survey and
      tutorial. Leonardo, 22(2), 175-187.
    - Rabiner, L. R. (1989). A tutorial on hidden Markov models and selected
      applications in speech recognition. Proceedings of the IEEE, 77(2), 257-286.
    - Meeus, N. (2000). Toward a post-Schoenbergian grammar of tonal and pre-tonal
      harmonic progressions. Music Theory Online, 6(1).
    - Schoenberg, A. (1954). Structural Functions of Harmony. Norton.
    - Manning, C. D., & Schuetze, H. (1999). Foundations of Statistical Natural
      Language Processing, chapter 6 (Laplace and Lidstone estimation). MIT Press.
    - Oudre, L., Grenier, Y., & Fevotte, C. (2009). Template-based chord
      recognition: influence of the chord types. ISMIR (chord templates in use).

State index convention (same as CHORD_LABELS): i = root + 12 * quality,
root in 0..11 (C = 0), quality 0 = major, 1 = minor.
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import mido
import numpy as np

from tethys_system.analyzer.chord import CHORD_LABELS, generate_chord_templates
from tethys_system.core.hmm_utils import apply_observation_smoothing, viterbi_decode


N_CHORDS = 24
TABLE_SHAPE = (2, 12, 2)  # (quality_from, root interval in semitones upward, quality_to)

# Root-motion classes of Meeus (2000, paragraph 7), who reduces Schoenberg's
# ascending / descending / superstrong progressions to two classes, each with one
# principal motion and two substitutes. Intervals are semitones upward, mod 12.
DOMINANT_PRINCIPAL = (5,)        # fifth down (= fourth up)
DOMINANT_SUBSTITUTES = (8, 9, 1, 2)      # third down (major, minor), second up (minor, major)
SUBDOMINANT_PRINCIPAL = (7,)     # fifth up (= fourth down)
SUBDOMINANT_SUBSTITUTES = (3, 4, 10, 11)  # third up (minor, major), second down (major, minor)

# Defaults of the rule table. They are design values, not corpus estimates:
#   dominant_share   Meeus (2000) counts 23 of 25 progressions (92 %) as dominant in one
#                    Bach chorale and 46 of 72 (64 %) in one Lassus chanson; 0.8 lies between.
#   substitute_share Meeus reports about 30 % (7 of 23) substitutes in the same chorale.
#   hold_prob        share of phrases that keep the previous chord (harmonic rhythm);
#                    no literature value, chosen by ear and exposed in the interface.
DEFAULT_DOMINANT_SHARE = 0.8
DEFAULT_SUBSTITUTE_SHARE = 0.3
DEFAULT_HOLD_PROB = 0.2
# Uniform floor mixed into every table so that no transition has probability zero
# (the tritone root motion belongs to neither class of Meeus). Regulariser only.
UNIFORM_FLOOR = 0.02
# Template harmonic decay: the value the analysis engine uses (track_tonality_and_chords).
CHORD_TEMPLATE_DECAY = 0.6
# Softmax temperature of the chord-fit term. Cosine similarities lie in [0, 1]; with 0.05 a
# similarity gap of 0.05 is one factor e in probability. Design value of the planner: for an
# evenly weighted diatonic target it puts about 98 % of the fit probability on the six
# major and minor triads of the scale (86 % with 0.1), so the table chooses among them.
DEFAULT_FIT_TEMPERATURE = 0.05
# Lidstone pseudo-count of the learned table (0.5 = Jeffreys-Perks, 1 = Laplace).
DEFAULT_PSEUDO_COUNT = 0.5
DECODE_MODES = ("best", "sample")


def classify_root_motion(interval: int, same_quality: bool = True) -> str:
    """Name the root-motion class of an upward interval in semitones (Meeus 2000)."""
    k = int(interval) % 12
    if k == 0:
        return "hold" if same_quality else "parallel"
    if k in DOMINANT_PRINCIPAL or k in DOMINANT_SUBSTITUTES:
        return "dominant"
    if k in SUBDOMINANT_PRINCIPAL or k in SUBDOMINANT_SUBSTITUTES:
        return "subdominant"
    return "tritone"


def set_hold_probability(table: np.ndarray, hold_prob: float) -> np.ndarray:
    """
    Rescale a relative table so that keeping the chord has a chosen probability.

    Equations (ASCII), for each quality_from q:
        m[k, q2] = T[q, k, q2]                       for (k, q2) != (0, q)
        T'[q, 0, q]  = h
        T'[q, k, q2] = (1 - h) * m[k, q2] / sum(m)   otherwise

    Parameters:
        table: relative transition table, shape (2, 12, 2), rows sum to 1 (dimensionless).
        hold_prob: h, probability that the next phrase keeps the chord, 0 <= h < 1.
    """
    h = float(np.clip(hold_prob, 0.0, 0.95))
    out = np.array(table, dtype=np.float64, copy=True)
    for q in range(2):
        moving = out[q].copy()
        moving[0, q] = 0.0
        total = float(moving.sum())
        if total <= 0.0:
            moving = np.full((12, 2), 1.0)
            moving[0, q] = 0.0
            total = float(moving.sum())
        out[q] = (1.0 - h) * moving / total
        out[q, 0, q] = h
    return out


def functional_table(
    dominant_share: float = DEFAULT_DOMINANT_SHARE,
    substitute_share: float = DEFAULT_SUBSTITUTE_SHARE,
    hold_prob: float = DEFAULT_HOLD_PROB,
) -> np.ndarray:
    """
    Rule table of root motions after Meeus (2000) and Schoenberg (1954).

    Equations (ASCII), P over the root interval k (semitones upward) of a chord change:
        P(k = 5)                 = d * (1 - s)             dominant principal (fifth down)
        P(k in {8, 9, 1, 2})     = d * s / 4   each        dominant substitutes
        P(k = 7)                 = (1 - d) * (1 - s)       subdominant principal (fifth up)
        P(k in {3, 4, 10, 11})   = (1 - d) * s / 4  each   subdominant substitutes
        P(k = 6)                 = 0                       tritone: in neither class
    The quality of the next chord is not ruled: each interval is split evenly between a
    major and a minor target, and the fit to the phrase target decides (see plan_chords).
    The table is then mixed with a uniform floor and the hold probability is set:
        T = (1 - eps) * P + eps / 24,   T' = set_hold_probability(T, h)

    Parameters:
        dominant_share: d, share of dominant-class motions among chord changes (0..1).
        substitute_share: s, share of substitutes inside each class (0..1).
        hold_prob: h, probability of keeping the chord from one phrase to the next (0..0.95).

    Returns:
        Relative table T'[quality_from, interval, quality_to], shape (2, 12, 2); each
        quality_from block sums to 1. Dimensionless probabilities.
    """
    d = float(np.clip(dominant_share, 0.0, 1.0))
    s = float(np.clip(substitute_share, 0.0, 1.0))
    p_k = np.zeros(12, dtype=np.float64)
    p_k[list(DOMINANT_PRINCIPAL)] = d * (1.0 - s)
    p_k[list(DOMINANT_SUBSTITUTES)] = d * s / float(len(DOMINANT_SUBSTITUTES))
    p_k[list(SUBDOMINANT_PRINCIPAL)] = (1.0 - d) * (1.0 - s)
    p_k[list(SUBDOMINANT_SUBSTITUTES)] = (1.0 - d) * s / float(len(SUBDOMINANT_SUBSTITUTES))
    table = np.zeros(TABLE_SHAPE, dtype=np.float64)
    for q in range(2):
        table[q, :, 0] = 0.5 * p_k
        table[q, :, 1] = 0.5 * p_k
    table = (1.0 - UNIFORM_FLOOR) * table + UNIFORM_FLOOR / 24.0
    return set_hold_probability(table, hold_prob)


def table_from_counts(counts: np.ndarray, pseudo_count: float = DEFAULT_PSEUDO_COUNT) -> np.ndarray:
    """
    Lidstone estimate of a relative transition table from transition counts.

    Equation (ASCII), Manning & Schuetze (1999, ch. 6), for each quality_from q:
        T[q, k, q2] = (C[q, k, q2] + a) / (sum_{k', q2'} C[q, k', q2'] + 24 * a)

    Parameters:
        counts: C, number of observed transitions, shape (2, 12, 2) (counts).
        pseudo_count: a >= 0, added to every cell (counts).
    """
    c = np.maximum(0.0, np.asarray(counts, dtype=np.float64).reshape(TABLE_SHAPE))
    a = max(0.0, float(pseudo_count))
    out = np.zeros(TABLE_SHAPE, dtype=np.float64)
    for q in range(2):
        den = float(c[q].sum()) + 24.0 * a
        out[q] = (c[q] + a) / den if den > 0.0 else 1.0 / 24.0
    return out


def expand_table(table: np.ndarray) -> np.ndarray:
    """
    Expand a transposition-invariant table to the 24 x 24 chord transition matrix.

    Equation (ASCII), with chord i = (root r_i, quality q_i):
        A[i, j] = T[q_i, (r_j - r_i) mod 12, q_j]

    Returns:
        Row-stochastic matrix A, A[i, j] = P(next chord = j | chord = i).
    """
    t = np.asarray(table, dtype=np.float64).reshape(TABLE_SHAPE)
    a = np.zeros((N_CHORDS, N_CHORDS), dtype=np.float64)
    for i in range(N_CHORDS):
        r_i, q_i = i % 12, i // 12
        for j in range(N_CHORDS):
            r_j, q_j = j % 12, j // 12
            a[i, j] = t[q_i, (r_j - r_i) % 12, q_j]
    return a / np.maximum(a.sum(axis=1, keepdims=True), 1e-12)


def chord_fit(pc_weights: np.ndarray) -> np.ndarray:
    """
    Fit of the 24 triads to pitch-class distributions (the analysis engine's measure).

    Equation (ASCII), as in ChordAnalyzer._track_chord_recognition:
        sim[c, t] = <tmpl_c, w_t> / (||tmpl_c||_2 * ||w_t||_2)

    Parameters:
        pc_weights: array (T, 12) of non-negative pitch-class weights, one row per phrase.

    Returns:
        Similarity matrix of shape (24, T), values in [0, 1].
    """
    w = np.maximum(0.0, np.atleast_2d(np.asarray(pc_weights, dtype=np.float64)))
    norms = np.linalg.norm(w, axis=1, keepdims=True)
    w_unit = np.divide(w, norms, out=np.zeros_like(w), where=norms > 0.0)
    templates = generate_chord_templates(a=CHORD_TEMPLATE_DECAY, nonchord=False)  # (12, 24), unit columns
    return templates.T @ w_unit.T


def plan_chords(
    pc_targets: np.ndarray,
    table: np.ndarray,
    *,
    weight: float = 1.0,
    decode: str = "best",
    seed: int = 1,
    fit_temperature: float = DEFAULT_FIT_TEMPERATURE,
) -> Dict[str, Any]:
    """
    Choose one triad per phrase from the phrase targets and a chord transition table.

    Hidden Markov model (Rabiner 1989): the chord is the hidden state, the target
    pitch-class distribution of the phrase is the observation.

    Equations (ASCII):
        B[c, t]  = softmax_c( sim[c, t] / tau )                    chord fit (emission)
        A_w[i,j] = A[i, j]^w / sum_j A[i, j]^w                     tempered transitions
        best:    c* = argmax_c  log B[c_1, 1] + sum_{t>1} ( log A_w[c_{t-1}, c_t] + log B[c_t, t] )
                 (Viterbi, Rabiner 1989, eq. 32-35; uniform initial distribution)
        sample:  c_1 ~ B[., 1],   c_t ~ A_w[c_{t-1}, .] * B[., t] / Z_t
                 (first-order Markov generation, Ames 1989, weighted by the fit; this is
                 a draw given the sampled past, not a draw from the joint posterior)

    Parameters:
        pc_targets: (T, 12) target pitch-class weights of the T phrases (dimensionless).
        table: relative transition table, shape (2, 12, 2) (probabilities).
        weight: w >= 0, exponent of the transition table; 0 ignores the table, 1 uses it
            as it is, larger values favour its most probable transitions (dimensionless).
        decode: 'best' (most probable progression) or 'sample' (random, repeatable draw).
        seed: random seed of the 'sample' mode.
        fit_temperature: tau > 0 of the chord fit (dimensionless).

    Returns:
        Dictionary with 'chords' (labels), 'indices', 'fit' (similarity of every chosen
        chord to its phrase), 'transition_prob' (A[c_{t-1}, c_t], None for the first).
    """
    if decode not in DECODE_MODES:
        raise ValueError(f"Unknown chord decoding mode: {decode}")
    sim = chord_fit(pc_targets)
    n_t = sim.shape[1]
    if n_t == 0:
        return {"chords": [], "indices": [], "fit": [], "transition_prob": []}
    b = apply_observation_smoothing(sim, method="softmax", temperature=max(1e-3, float(fit_temperature)))
    a = expand_table(table)
    a_w = np.power(a, max(0.0, float(weight)))
    a_w = a_w / a_w.sum(axis=1, keepdims=True)

    if decode == "best":
        c0 = np.full(N_CHORDS, 1.0 / N_CHORDS)
        path = [int(c) for c in viterbi_decode(a_w, c0, b)] if n_t > 1 else [int(np.argmax(b[:, 0]))]
    else:
        rng = np.random.default_rng(int(seed))
        path = [int(rng.choice(N_CHORDS, p=b[:, 0] / b[:, 0].sum()))]
        for t in range(1, n_t):
            p = a_w[path[-1]] * b[:, t]
            path.append(int(rng.choice(N_CHORDS, p=p / p.sum())))

    return {
        "chords": [CHORD_LABELS[c] for c in path],
        "indices": path,
        "fit": [round(float(sim[c, t]), 4) for t, c in enumerate(path)],
        "transition_prob": [None] + [round(float(a[path[t - 1], path[t]]), 4) for t in range(1, n_t)],
    }


def describe_progression(labels: Sequence[str], table: Optional[np.ndarray] = None) -> Dict[str, Any]:
    """
    Count the root-motion classes of a chord sequence and, with a table, its likelihood.

    Equation (ASCII):
        mean_log2_prob = (1 / (T - 1)) * sum_{t>1} log2 A[c_{t-1}, c_t]     [bits per step]
    """
    idx = [CHORD_LABELS.index(str(c)) for c in labels if str(c) in CHORD_LABELS]
    classes: List[Optional[str]] = [None]
    counts = {"hold": 0, "parallel": 0, "dominant": 0, "subdominant": 0, "tritone": 0}
    for t in range(1, len(idx)):
        i, j = idx[t - 1], idx[t]
        name = classify_root_motion((j % 12) - (i % 12), same_quality=(i // 12 == j // 12))
        classes.append(name)
        counts[name] += 1
    out: Dict[str, Any] = {"motion_classes": classes, "motion_counts": counts, "n_steps": max(0, len(idx) - 1)}
    if table is not None and len(idx) > 1:
        a = expand_table(table)
        logs = [np.log2(max(float(a[idx[t - 1], idx[t]]), 1e-12)) for t in range(1, len(idx))]
        out["mean_log2_prob"] = round(float(np.mean(logs)), 4)
    return out


def table_rows(table: np.ndarray) -> List[Dict[str, Any]]:
    """List the cells of a relative table for display (interval, qualities, class, probability)."""
    t = np.asarray(table, dtype=np.float64).reshape(TABLE_SHAPE)
    rows: List[Dict[str, Any]] = []
    for q in range(2):
        for k in range(12):
            for q2 in range(2):
                rows.append({
                    "from_quality": "minor" if q else "major",
                    "interval": k,
                    "to_quality": "minor" if q2 else "major",
                    "motion_class": classify_root_motion(k, same_quality=(q == q2)),
                    "prob": round(float(t[q, k, q2]), 5),
                })
    return rows


# ---------------------------------------------------------------------------
# Learning a table from symbolic music
# ---------------------------------------------------------------------------

def midi_chord_sequence(source: Union[str, Path, bytes], segment_beats: float = 2.0) -> List[int]:
    """
    Read one MIDI file and label consecutive segments with their best-fitting triad.

    Equations (ASCII):
        L        = segment_beats * ticks_per_beat                    segment length [ticks]
        h_s[p]   = sum_{n : pc(n) = p} overlap(n, s) * vel(n) / 100  note weight in segment s
        chord_s  = argmax_c <tmpl_c, h_s> / (||tmpl_c|| * ||h_s||)   template matching
    The note weight is the event weight of verify_melody_fourier_balance with the
    duration counted in ticks. Channel 10 (percussion) and silent segments are skipped.

    Parameters:
        source: path of a .mid file, or its bytes.
        segment_beats: length of one chord segment in quarter-note beats (> 0).

    Returns:
        Chord indices (0..23, CHORD_LABELS order), one per sounding segment.
    """
    if isinstance(source, (bytes, bytearray)):
        mid = mido.MidiFile(file=io.BytesIO(bytes(source)))
    else:
        mid = mido.MidiFile(str(source))
    tpb = int(mid.ticks_per_beat) or 480
    seg = max(1.0, float(segment_beats) * tpb)

    notes: List[Tuple[int, int, int, int]] = []  # (start_tick, end_tick, pitch, velocity)
    for track in mid.tracks:
        tick = 0
        open_notes: Dict[Tuple[int, int], Tuple[int, int]] = {}
        for msg in track:
            tick += int(msg.time)
            if msg.type not in ("note_on", "note_off") or int(msg.channel) == 9:
                continue
            key = (int(msg.channel), int(msg.note))
            if msg.type == "note_on" and int(msg.velocity) > 0:
                open_notes[key] = (tick, int(msg.velocity))
            elif key in open_notes:
                start, vel = open_notes.pop(key)
                if tick > start:
                    notes.append((start, tick, int(msg.note), vel))
    if not notes:
        return []

    n_seg = int(np.ceil(max(n[1] for n in notes) / seg))
    hist = np.zeros((n_seg, 12), dtype=np.float64)
    for start, end, pitch, vel in notes:
        s0, s1 = int(start // seg), int(min(n_seg - 1, (end - 1) // seg))
        for s in range(s0, s1 + 1):
            overlap = min(end, (s + 1) * seg) - max(start, s * seg)
            if overlap > 0:
                hist[s, pitch % 12] += overlap * (vel / 100.0)
    sounding = hist.sum(axis=1) > 0.0
    if not np.any(sounding):
        return []
    sim = chord_fit(hist[sounding])
    return [int(c) for c in np.argmax(sim, axis=0)]


def count_transitions(sequences: Sequence[Sequence[int]]) -> np.ndarray:
    """
    Count chord transitions in transposition-invariant form.

    Equation (ASCII), over consecutive segments (c_t, c_{t+1}) of every sequence:
        C[q(c_t), (r(c_{t+1}) - r(c_t)) mod 12, q(c_{t+1})] += 1
    Pooling over the twelve transpositions is what makes a small corpus usable.
    """
    counts = np.zeros(TABLE_SHAPE, dtype=np.float64)
    for seq in sequences:
        for a, b in zip(seq[:-1], seq[1:]):
            counts[int(a) // 12, (int(b) % 12 - int(a) % 12) % 12, int(b) // 12] += 1.0
    return counts


def learn_model(
    files: Sequence[Tuple[str, Union[str, Path, bytes]]],
    *,
    name: str = "",
    segment_beats: float = 2.0,
    pseudo_count: float = DEFAULT_PSEUDO_COUNT,
) -> Dict[str, Any]:
    """
    Learn a chord transition model from MIDI files.

    Parameters:
        files: (file name, path or bytes) pairs.
        name: label of the model.
        segment_beats: chord segment length in quarter-note beats.
        pseudo_count: Lidstone pseudo-count of table_from_counts.

    Returns:
        Model dictionary: 'counts' and 'table' (2 x 12 x 2 nested lists), file and
        transition totals, and the names of files that could not be read.
    """
    sequences: List[List[int]] = []
    used: List[str] = []
    failed: List[str] = []
    for fname, src in files:
        try:
            seq = midi_chord_sequence(src, segment_beats=segment_beats)
        except Exception:  # unreadable or damaged file: report it, keep the rest
            failed.append(str(fname))
            continue
        if len(seq) >= 2:
            sequences.append(seq)
            used.append(str(fname))
        else:
            failed.append(str(fname))
    counts = count_transitions(sequences)
    n_trans = int(counts.sum())
    if n_trans < 1:
        raise ValueError("No chord transitions could be read from these MIDI files.")
    n_changes = int(n_trans - counts[0, 0, 0] - counts[1, 0, 1])
    return {
        "kind": "learned",
        "name": str(name or (used[0] if len(used) == 1 else f"{len(used)} MIDI files")),
        "segment_beats": float(segment_beats),
        "pseudo_count": float(pseudo_count),
        "n_files": len(used),
        "files": used[:200],
        "failed_files": failed[:200],
        "n_segments": int(sum(len(s) for s in sequences)),
        "n_transitions": n_trans,
        "n_chord_changes": n_changes,
        "counts": counts.tolist(),
        "table": table_from_counts(counts, pseudo_count).tolist(),
    }


def model_from_json(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Rebuild a learned model from an exported dictionary (counts take precedence over table)."""
    if "counts" in payload:
        counts = np.asarray(payload["counts"], dtype=np.float64)
        if counts.shape != TABLE_SHAPE or float(counts.sum()) < 1.0:
            raise ValueError("The counts of a chord model must have shape 2 x 12 x 2 and a positive sum.")
        pseudo = float(payload.get("pseudo_count", DEFAULT_PSEUDO_COUNT))
        table = table_from_counts(counts, pseudo)
    elif "table" in payload:
        table = np.asarray(payload["table"], dtype=np.float64)
        if table.shape != TABLE_SHAPE or np.any(table < 0.0) or np.any(table.sum(axis=(1, 2)) <= 0.0):
            raise ValueError("The table of a chord model must have shape 2 x 12 x 2 and non-negative rows.")
        table = table / table.sum(axis=(1, 2), keepdims=True)
        counts = None
        pseudo = float(payload.get("pseudo_count", 0.0))
    else:
        raise ValueError("A chord model file needs 'counts' or 'table'.")
    n_trans = int(counts.sum()) if counts is not None else int(payload.get("n_transitions", 0))
    return {
        "kind": "learned",
        "name": str(payload.get("name") or "Imported chord model"),
        "segment_beats": float(payload.get("segment_beats", 0.0)),
        "pseudo_count": pseudo,
        "n_files": int(payload.get("n_files", 0)),
        "files": list(payload.get("files", []))[:200],
        "failed_files": [],
        "n_segments": int(payload.get("n_segments", 0)),
        "n_transitions": n_trans,
        "n_chord_changes": int(payload.get("n_chord_changes", 0)),
        "counts": counts.tolist() if counts is not None else None,
        "table": np.asarray(table, dtype=np.float64).tolist(),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    """
    Train a chord model on a folder of MIDI files and write it as JSON.

    Meant for corpora that are too large for the interactive upload (run it where the
    corpus lives, then import the JSON on the Composer page).
    """
    parser = argparse.ArgumentParser(description="Learn a chord transition table from MIDI files.")
    parser.add_argument("midi_dir", help="folder searched recursively for .mid / .midi files")
    parser.add_argument("--out", required=True, help="path of the JSON model to write")
    parser.add_argument("--name", default="", help="label of the model")
    parser.add_argument("--segment-beats", type=float, default=2.0, help="chord segment length in beats")
    parser.add_argument("--pseudo-count", type=float, default=DEFAULT_PSEUDO_COUNT, help="Lidstone pseudo-count")
    parser.add_argument("--max-files", type=int, default=0, help="stop after this many files (0 = all)")
    args = parser.parse_args(argv)

    root = Path(args.midi_dir)
    paths = sorted(p for p in root.rglob("*") if p.suffix.lower() in (".mid", ".midi"))
    if args.max_files > 0:
        paths = paths[: args.max_files]
    model = learn_model(
        [(str(p.relative_to(root)), p) for p in paths],
        name=args.name or root.name,
        segment_beats=args.segment_beats,
        pseudo_count=args.pseudo_count,
    )
    Path(args.out).write_text(json.dumps(model), encoding="utf-8")
    print(f"files used: {model['n_files']}  transitions: {model['n_transitions']}  written: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
