"""
Fourier Balance Metadata - Single Source of Truth

This module defines the canonical metadata for the six Fourier balances F(12,b), b=1..6.
All code references to Fourier balance semantics MUST use this module to ensure
consistency between manuscript tables/figures, code labels, and plots.

References:
    - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.
    - Amiot, E. (2016). Music Through Fourier Space. Springer.

Equations:
    For a pitch-class set A with characteristic function 1_A:
    F(12,b)[A] = sum_{k in A} exp(2*pi*i*b*k / 12)
    
    The magnitude |F(12,b)[A]| measures how strongly A resonates with the b-th balance.
    
Parameters:
    - b: Balance index (1-6)
    - max_force_lw: Maximal Lewin force for the balance (theoretical maximum magnitude)
    - prototype_pcset: A pitch-class set that maximizes the given balance
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class FourierBalanceMeta:
    """
    Canonical metadata for the six Fourier balances F(12,b), b=1..6.

    MUST be consistent across:
    - manuscript tables/figures
    - code labels / dataframe column names
    - plots / captions
    """
    b: int
    short_name: str
    full_name: str
    description: str
    max_force_lw: float
    prototype_pcset: List[int]


# Canonical mapping used in the manuscript:
# b=1 Chromaticness
# b=2 Minor-second
# b=3 Augmented
# b=4 Diminished-Octatonic
# b=5 Diatonicness   (Primary consonance indicator)
# b=6 Whole-tone
#
# Maximal forces / prototypes are taken from Supplementary Table:
# B1=3.86 [012345], B2=4.00 [012678], B3=4.24 [014589],
# B4=4.00 [0134679T], B5=3.86 [024579], B6=6.00 [02468T]
FOURIER_BALANCES: Dict[int, FourierBalanceMeta] = {
    1: FourierBalanceMeta(
        b=1,
        short_name="Chromaticness",
        full_name="Chromaticness balance",
        description="Chromatic saturation / semitone clusters (highly non-diatonic)",
        max_force_lw=3.86,
        prototype_pcset=[0, 1, 2, 3, 4, 5],
    ),
    2: FourierBalanceMeta(
        b=2,
        short_name="MinorSecond",
        full_name="Minor-second balance",
        description="Minor-second / tritone tension patterns",
        max_force_lw=4.00,
        prototype_pcset=[0, 1, 2, 6, 7, 8],
    ),
    3: FourierBalanceMeta(
        b=3,
        short_name="Augmented",
        full_name="Augmented balance",
        description="Augmented-triad symmetry / equal division of the octave",
        max_force_lw=4.24,
        prototype_pcset=[0, 1, 4, 5, 8, 9],
    ),
    4: FourierBalanceMeta(
        b=4,
        short_name="DiminishedOctatonic",
        full_name="Diminished-Octatonic balance",
        description="Diminished / octatonic collections (high dissonance end)",
        max_force_lw=4.00,
        prototype_pcset=[0, 1, 3, 4, 6, 7, 9, 10],
    ),
    5: FourierBalanceMeta(
        b=5,
        short_name="Diatonicness",
        full_name="Diatonicness balance",
        description="Diatonic collections / fifth-related structure (consonance end)",
        max_force_lw=3.86,
        prototype_pcset=[0, 2, 4, 5, 7, 9],
    ),
    6: FourierBalanceMeta(
        b=6,
        short_name="WholeTone",
        full_name="Whole-tone balance",
        description="Whole-tone collections / maximally even sets",
        max_force_lw=6.00,
        prototype_pcset=[0, 2, 4, 6, 8, 10],
    ),
}

# Primary indicators for consonance/dissonance mapping
PRIMARY_CONSONANCE_B: int = 5  # Diatonicness - main consonance indicator
HIGH_DISSONANCE_B: int = 4    # Diminished-Octatonic - high dissonance end


def validate_fourier_balance_meta() -> None:
    """
    Validate that FOURIER_BALANCES contains exactly b=1..6.
    Raises ValueError if validation fails.
    """
    expected = set(range(1, 7))
    got = set(FOURIER_BALANCES.keys())
    if got != expected:
        raise ValueError(f"FOURIER_BALANCES keys must be {expected}, got {got}")


# Run validation on module import
validate_fourier_balance_meta()
