"""
Scale, Mode, Key Profile, and Forte Set-Class Catalog for Tethys Harmony Studio.

Provides canonical profiles and pitch-class interval templates for:
    1. Western 24 Major/Minor Keys (Krumhansl-Kessler 1990 & Temperley 1999)
    2. 7 Diatonic Church Modes (Ionian, Dorian, Phrygian, Lydian, Mixolydian, Aeolian, Locrian)
    3. 5 East Asian Pentatonic Modes (Gong, Shang, Jue, Zhi, Yu)
    4. Modern Symmetric & Synthetic Scales (Octatonic, Whole-Tone, Hexatonic, Bartok Acoustic/Axis)
    5. Allen Forte (1973) Pitch-Class Set Prime Forms and Interval Class Vectors (ICV)

References:
    - Krumhansl, C. L. (1990). Cognitive Foundations of Musical Pitch. Oxford University Press.
    - Temperley, D. (1999). What's key for key? The Krumhansl-Schmuckler key-finding algorithm
      reconsidered. Music Perception, 17(1), 65-100.
    - Tymoczko, D. (2011). A Geometry of Music: Harmony and Counterpoint in the Extended
      Common Practice. Oxford University Press.
    - Forte, A. (1973). The Structure of Atonal Music. Yale University Press.
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np


PITCH_CLASS_NAMES: Tuple[str, ...] = (
    "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"
)

CIRCLE_OF_FIFTHS_PCS: Tuple[int, ...] = (0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10, 5)
CIRCLE_OF_FIFTHS_ORDER: Tuple[int, ...] = CIRCLE_OF_FIFTHS_PCS

# Krumhansl-Kessler (1990) probe-tone ratings
KK_MAJOR_PROFILE: Tuple[float, ...] = (
    6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88
)
KK_MINOR_PROFILE: Tuple[float, ...] = (
    6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17
)

# Temperley (1999) cognitive key profiles
TEMPERLEY_MAJOR_PROFILE: Tuple[float, ...] = (
    5.0, 2.0, 3.5, 2.0, 4.5, 4.0, 2.0, 4.5, 2.0, 3.5, 1.5, 4.0
)
TEMPERLEY_MINOR_PROFILE: Tuple[float, ...] = (
    5.0, 2.0, 3.5, 4.5, 2.0, 4.0, 2.0, 4.5, 3.5, 2.0, 1.5, 4.0
)

# 7 Diatonic Church Modes (intervals relative to modal tonic)
# Characteristic degrees are given slight modal emphasis to distinguish relative modes
# when tonic/triadic hierarchy is present in the pitch-class distribution.
CHURCH_MODE_SPECS: Dict[str, Dict[str, Any]] = {
    "Ionian": {
        "intervals": [0, 2, 4, 5, 7, 9, 11],
        "weights": {0: 1.45, 7: 1.25, 4: 1.18, 11: 1.12, 2: 1.00, 5: 1.00, 9: 1.00},
        "character": "Major diatonic scale with natural 4th and 7th",
    },
    "Dorian": {
        "intervals": [0, 2, 3, 5, 7, 9, 10],
        "weights": {0: 1.45, 7: 1.25, 9: 1.18, 3: 1.12, 2: 1.00, 5: 1.00, 10: 1.00},
        "character": "Minor scale with raised natural 6th",
    },
    "Phrygian": {
        "intervals": [0, 1, 3, 5, 7, 8, 10],
        "weights": {0: 1.45, 7: 1.25, 1: 1.18, 3: 1.12, 5: 1.00, 8: 1.00, 10: 1.00},
        "character": "Minor scale with lowered 2nd",
    },
    "Lydian": {
        "intervals": [0, 2, 4, 6, 7, 9, 11],
        "weights": {0: 1.45, 7: 1.25, 6: 1.18, 4: 1.12, 2: 1.00, 9: 1.00, 11: 1.00},
        "character": "Major scale with raised 4th",
    },
    "Mixolydian": {
        "intervals": [0, 2, 4, 5, 7, 9, 10],
        "weights": {0: 1.45, 7: 1.25, 10: 1.18, 4: 1.12, 2: 1.00, 5: 1.00, 9: 1.00},
        "character": "Major scale with lowered 7th",
    },
    "Aeolian": {
        "intervals": [0, 2, 3, 5, 7, 8, 10],
        "weights": {0: 1.45, 7: 1.25, 3: 1.18, 8: 1.12, 2: 1.00, 5: 1.00, 10: 1.00},
        "character": "Natural minor scale with lowered 3rd, 6th, and 7th",
    },
    "Locrian": {
        "intervals": [0, 1, 3, 5, 6, 8, 10],
        "weights": {0: 1.45, 6: 1.25, 1: 1.18, 3: 1.12, 5: 1.00, 8: 1.00, 10: 1.00},
        "character": "Diminished tonic triad with lowered 2nd and 5th",
    },
}

# 5 East Asian Anhemitonic Pentatonic Modes
PENTATONIC_MODE_SPECS: Dict[str, Dict[str, Any]] = {
    "Gong": {
        "full_name": "Gong (Major Pentatonic)",
        "intervals": [0, 2, 4, 7, 9],
        "weights": {0: 1.45, 7: 1.25, 4: 1.15, 2: 1.05, 9: 1.00},
        "character": "Major pentatonic scale (Do, Re, Mi, Sol, La)",
    },
    "Shang": {
        "full_name": "Shang (Suspended Pentatonic)",
        "intervals": [0, 2, 5, 7, 10],
        "weights": {0: 1.45, 7: 1.25, 5: 1.15, 10: 1.05, 2: 1.00},
        "character": "Suspended pentatonic scale (Re, Mi, Sol, La, Do)",
    },
    "Jue": {
        "full_name": "Jue (Minor Blues Pentatonic)",
        "intervals": [0, 3, 5, 8, 10],
        "weights": {0: 1.45, 8: 1.25, 3: 1.15, 5: 1.05, 10: 1.00},
        "character": "Minor-sixth pentatonic scale (Mi, Sol, La, Do, Re)",
    },
    "Zhi": {
        "full_name": "Zhi (Ritusen Pentatonic)",
        "intervals": [0, 2, 5, 7, 9],
        "weights": {0: 1.45, 7: 1.25, 5: 1.15, 9: 1.05, 2: 1.00},
        "character": "Quartal-quintal pentatonic scale (Sol, La, Do, Re, Mi)",
    },
    "Yu": {
        "full_name": "Yu (Minor Pentatonic)",
        "intervals": [0, 3, 5, 7, 10],
        "weights": {0: 1.45, 7: 1.25, 3: 1.15, 10: 1.05, 5: 1.00},
        "character": "Minor pentatonic scale (La, Do, Re, Mi, Sol)",
    },
}

# Canonical Forte Set-Class Lookup Table (keyed by tuple of Prime Form)
FORTE_PRIME_CATALOG: Dict[Tuple[int, ...], Tuple[str, str]] = {
    (0,): ("1-1", "Monad (Single Pitch)"),
    (0, 1): ("2-1", "Semitone Dyad"),
    (0, 2): ("2-2", "Whole-Tone Dyad"),
    (0, 3): ("2-3", "Minor-Third Dyad"),
    (0, 4): ("2-4", "Major-Third Dyad"),
    (0, 5): ("2-5", "Perfect-Fourth/Fifth Dyad"),
    (0, 6): ("2-6", "Tritone Dyad"),
    (0, 1, 2): ("3-1", "Chromatic Trichord"),
    (0, 1, 3): ("3-2", "Phrygian Trichord"),
    (0, 1, 4): ("3-3", "Major-Minor Trichord"),
    (0, 1, 5): ("3-4", "Incomplete Major-7th Trichord"),
    (0, 1, 6): ("3-5", "Viennese / Rite Trichord"),
    (0, 2, 4): ("3-6", "Whole-Tone Trichord"),
    (0, 2, 5): ("3-7", "Quartal / Pentatonic Trichord"),
    (0, 2, 6): ("3-8", "Italian-6th / Dominant Trichord"),
    (0, 2, 7): ("3-9", "Quartal/Quintal Suspended Trichord"),
    (0, 3, 6): ("3-10", "Diminished Triad"),
    (0, 3, 7): ("3-11", "Major/Minor Consonance Triad"),
    (0, 4, 8): ("3-12", "Augmented Symmetrical Triad"),
    (0, 1, 2, 3): ("4-1", "BACH Chromatic Tetrachord"),
    (0, 1, 3, 4): ("4-3", "Octatonic Tetrachord"),
    (0, 1, 4, 8): ("4-19", "Minor-Major 7th / Augmented-Major Tetrachord"),
    (0, 1, 5, 8): ("4-20", "Major 7th Tetrachord"),
    (0, 2, 4, 6): ("4-21", "Whole-Tone Tetrachord"),
    (0, 2, 4, 7): ("4-22", "Mu-Major / Add9 Tetrachord"),
    (0, 2, 5, 7): ("4-23", "Quartal Tetrachord"),
    (0, 2, 6, 8): ("4-25", "French Augmented-6th Tetrachord"),
    (0, 3, 5, 8): ("4-26", "Minor 7th / Added-6th Tetrachord"),
    (0, 2, 5, 8): ("4-27", "Dominant 7th / Half-Diminished 7th"),
    (0, 3, 6, 9): ("4-28", "Diminished 7th Symmetric Tetrachord"),
    (0, 2, 4, 7, 9): ("5-35", "Anhemitonic Pentatonic Collection"),
    (0, 1, 3, 5, 7, 9): ("6-34", "Mystic / Prometheus Hexachord"),
    (0, 1, 4, 5, 8, 9): ("6-20", "Hexatonic (Ode-to-Napoleon) Collection"),
    (0, 2, 4, 5, 7, 9): ("6-32", "Guidonian Diatonic Hexachord"),
    (0, 2, 4, 6, 8, 10): ("6-35", "Whole-Tone Collection (Messiaen Mode 1)"),
    (0, 1, 3, 4, 6, 8, 10): ("7-32", "Harmonic Minor / Octatonic-Diatonic Collection"),
    (0, 1, 3, 5, 6, 8, 10): ("7-34", "Acoustic / Melodic Minor / Lydian Dominant Collection"),
    (0, 2, 4, 5, 7, 9, 11): ("7-35", "Diatonic Collection (7-Note Church Mode)"),
    (0, 1, 3, 4, 6, 7, 9, 10): ("8-28", "Octatonic Collection (Messiaen Mode 2)"),
    (0, 1, 2, 4, 5, 6, 8, 9, 10): ("9-12", "Enneatonic Collection (Messiaen Mode 3)"),
}


def build_mode_template_vector(root_pc: int, spec: Dict[str, Any]) -> np.ndarray:
    """
    Construct a 12-D template vector for a given modal root and interval specification.

    Equations (ASCII):
        T[(root + iv) mod 12] = spec.weights.get(iv, 1.0) for iv in spec.intervals
        T_unit = T / ||T||_2
    """
    vec = np.zeros(12, dtype=np.float64)
    intervals = spec["intervals"]
    weights = spec.get("weights", {})
    for iv in intervals:
        pc = (int(root_pc) + int(iv)) % 12
        vec[pc] = float(weights.get(iv, 1.0))
    norm = float(np.linalg.norm(vec, ord=2))
    if norm > 1e-12:
        vec = vec / norm
    return vec


def pcs_to_note_names(pcs: Sequence[int]) -> List[str]:
    """Convert a sequence of pitch-class integers into note name strings."""
    return [PITCH_CLASS_NAMES[int(p) % 12] for p in pcs]
