"""
Alternative Tuning Systems for Harmonic Analysis

Provides multiple tuning systems beyond 12-TET for robustness analysis
and cross-cultural soundscape research.

Supported tuning systems:
    - 12-TET (standard equal temperament)
    - 24-TET (quarter-tone equal temperament)
    - Just Intonation (5-limit, pure ratios)
    - Pythagorean (3-limit, fifth stacking)

References:
    - Helmholtz, H. (1863). On the Sensations of Tone. Dover.
    - Sethares, W. (2005). Tuning, Timbre, Spectrum, Scale. Springer.
    - Milne, A. et al. (2007). Tuning Continua and Keyboard Layouts. JMM.

Equations:
    12-TET: f_n = f_ref * 2^(n/12), semitone = 12 * log2(f/f_ref)
    N-TET:  f_n = f_ref * 2^(n/N),  step = N * log2(f/f_ref)
    Just:   f_pc = f_ref * JUST_RATIOS[pc]
    Pythagorean: f_pc = f_ref * PYTHAG_RATIOS[pc]

Usage:
    from tethys_system.core.tuning_systems import get_tuning_system
    
    tuning = get_tuning_system("just")
    pc = tuning.freq_to_pc(440.0, 440.0)  # Returns 0 (A)
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, Literal, Optional, Tuple

import numpy as np


# =============================================================================
# Just Intonation Ratios (5-limit)
# =============================================================================
# Based on pure harmonic ratios derived from the first 5 primes (2, 3, 5)
# Reference: Helmholtz (1863), Chapter 14
JUST_RATIOS: Dict[int, Tuple[int, int]] = {
    0:  (1, 1),      # C  - Unison
    1:  (16, 15),    # C# - Minor second (diatonic semitone)
    2:  (9, 8),      # D  - Major second (whole tone)
    3:  (6, 5),      # Eb - Minor third
    4:  (5, 4),      # E  - Major third
    5:  (4, 3),      # F  - Perfect fourth
    6:  (45, 32),    # F# - Tritone (augmented fourth)
    7:  (3, 2),      # G  - Perfect fifth
    8:  (8, 5),      # Ab - Minor sixth
    9:  (5, 3),      # A  - Major sixth
    10: (9, 5),      # Bb - Minor seventh
    11: (15, 8),     # B  - Major seventh
}

# Precompute float ratios for efficiency
JUST_RATIOS_FLOAT: Dict[int, float] = {
    pc: num / denom for pc, (num, denom) in JUST_RATIOS.items()
}


# =============================================================================
# Pythagorean Tuning Ratios (3-limit)
# =============================================================================
# Based on pure fifth stacking: (3/2)^k normalized to one octave
# Reference: Pythagorean tuning, ancient Greek music theory
PYTHAGOREAN_RATIOS: Dict[int, Tuple[int, int]] = {
    0:  (1, 1),         # C
    1:  (256, 243),     # C# (Db) = (3/2)^7 / 2^4
    2:  (9, 8),         # D = (3/2)^2 / 2
    3:  (32, 27),       # Eb = 2^5 / 3^3
    4:  (81, 64),       # E = (3/2)^4 / 2^2
    5:  (4, 3),         # F = 2^2 / 3
    6:  (729, 512),     # F# = (3/2)^6 / 2^3
    7:  (3, 2),         # G
    8:  (128, 81),      # Ab = 2^7 / 3^4
    9:  (27, 16),       # A = 3^3 / 2^4
    10: (16, 9),        # Bb = 2^4 / 3^2
    11: (243, 128),     # B = 3^5 / 2^7
}

PYTHAGOREAN_RATIOS_FLOAT: Dict[int, float] = {
    pc: num / denom for pc, (num, denom) in PYTHAGOREAN_RATIOS.items()
}


# =============================================================================
# Tuning System Classes
# =============================================================================

@dataclass
class TuningSystem(ABC):
    """
    Abstract base class for tuning systems.
    
    A tuning system defines how frequencies map to pitch classes
    and vice versa. Different tuning systems produce different
    mappings, which affects harmonic analysis results.
    """
    name: str
    n_pitch_classes: int
    
    @abstractmethod
    def freq_to_pc(
        self,
        freq: float,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> int:
        """
        Map frequency to pitch class.
        
        Parameters
        ----------
        freq : float
            Frequency in Hz
        f_ref : float
            Reference frequency (default 440 Hz = A4)
        f_min : float
            Minimum valid frequency
        f_max : float
            Maximum valid frequency
        
        Returns
        -------
        int
            Pitch class in [0, n_pitch_classes-1], or -1 if invalid
        """
        pass
    
    @abstractmethod
    def pc_to_freq(
        self,
        pc: int,
        octave: int = 4,
        f_ref: float = 440.0,
    ) -> float:
        """
        Map pitch class to frequency.
        
        Parameters
        ----------
        pc : int
            Pitch class in [0, n_pitch_classes-1]
        octave : int
            Octave number (4 = middle octave containing f_ref)
        f_ref : float
            Reference frequency
        
        Returns
        -------
        float
            Frequency in Hz
        """
        pass
    
    def freq_to_pc_vectorized(
        self,
        freqs: np.ndarray,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> np.ndarray:
        """
        Vectorized frequency to pitch class mapping.
        
        Default implementation uses numpy vectorize; subclasses
        can override for better performance.
        
        Returns
        -------
        np.ndarray
            Array of pitch classes, shape same as freqs
        """
        vec_func = np.vectorize(lambda f: self.freq_to_pc(f, f_ref, f_min, f_max))
        return vec_func(freqs)


class EqualTemperament(TuningSystem):
    """
    N-tone Equal Temperament (N-TET).
    
    The octave is divided into N equal parts on a logarithmic scale.
    12-TET is the standard Western tuning; 24-TET adds quarter-tones.
    
    Equations:
        f_n = f_ref * 2^(n/N)
        step = N * log2(f / f_ref)
        pc = round(step) mod N
    
    References:
        - Milne et al. (2007). Tuning Continua and Keyboard Layouts.
    """
    
    def __init__(self, n: int = 12):
        """
        Parameters
        ----------
        n : int
            Number of equal divisions of the octave (default 12)
        """
        super().__init__(name=f"TET-{n}", n_pitch_classes=n)
        self._n = n
        # Precompute ratios for pc_to_freq
        self._ratios = np.array([2 ** (i / n) for i in range(n)])
    
    def freq_to_pc(
        self,
        freq: float,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> int:
        if freq <= 0 or freq < f_min or freq > f_max:
            return -1
        
        # Calculate steps from reference
        steps = self._n * np.log2(freq / f_ref)
        pc = int(np.round(steps)) % self._n
        return pc
    
    def pc_to_freq(
        self,
        pc: int,
        octave: int = 4,
        f_ref: float = 440.0,
    ) -> float:
        pc = int(pc) % self._n
        # f_ref is typically A4, which is pc=9 in C-based indexing
        # Adjust octave based on reference
        octave_shift = octave - 4
        return f_ref * self._ratios[pc] * (2 ** octave_shift)
    
    def freq_to_pc_vectorized(
        self,
        freqs: np.ndarray,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> np.ndarray:
        """Optimized vectorized implementation for equal temperament."""
        freqs = np.asarray(freqs, dtype=np.float64)
        out = np.full_like(freqs, -1, dtype=np.int64)
        
        valid = (freqs > 0) & (freqs >= f_min) & (freqs <= f_max)
        if not np.any(valid):
            return out
        
        steps = self._n * np.log2(freqs[valid] / f_ref)
        out[valid] = (np.round(steps).astype(np.int64) % self._n)
        return out


class JustIntonation(TuningSystem):
    """
    5-limit Just Intonation.
    
    Uses pure harmonic ratios based on the first 5 primes (2, 3, 5).
    Produces more consonant intervals than equal temperament but
    cannot modulate freely between keys.
    
    Reference:
        - Helmholtz (1863). On the Sensations of Tone, Chapter 14.
        - Sethares (2005). Tuning, Timbre, Spectrum, Scale, Chapter 4.
    
    Mapping strategy:
        Given a frequency, find the pitch class whose Just ratio
        is closest in cents (1200 * log2 of ratio difference).
    """
    
    def __init__(self):
        super().__init__(name="Just", n_pitch_classes=12)
        self._ratios = JUST_RATIOS_FLOAT
        # Precompute log ratios for efficient distance calculation
        self._log_ratios = np.array([
            np.log2(self._ratios[pc]) for pc in range(12)
        ])
    
    def freq_to_pc(
        self,
        freq: float,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> int:
        if freq <= 0 or freq < f_min or freq > f_max:
            return -1
        
        # Normalize to one octave: ratio in [1, 2)
        ratio = freq / f_ref
        while ratio < 1:
            ratio *= 2
        while ratio >= 2:
            ratio /= 2
        
        log_ratio = np.log2(ratio)
        
        # Find closest Just ratio (in log space = cents)
        distances = np.abs(self._log_ratios - log_ratio)
        # Pitch class is circular: log_ratio lives on [0, 1) where 0 and 1
        # are the same pitch class one octave apart. Plain |a-b| makes pc0
        # look far from anything just below the octave, so frequencies a few
        # cents flat of the reference landed on pc11 instead of pc0.
        distances = np.minimum(distances, 1.0 - distances)
        best_pc = int(np.argmin(distances))
        
        return best_pc
    
    def pc_to_freq(
        self,
        pc: int,
        octave: int = 4,
        f_ref: float = 440.0,
    ) -> float:
        pc = int(pc) % 12
        octave_shift = octave - 4
        return f_ref * self._ratios[pc] * (2 ** octave_shift)
    
    def freq_to_pc_vectorized(
        self,
        freqs: np.ndarray,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> np.ndarray:
        """Optimized vectorized implementation for Just Intonation."""
        freqs = np.asarray(freqs, dtype=np.float64)
        out = np.full(freqs.shape, -1, dtype=np.int64)
        
        valid = (freqs > 0) & (freqs >= f_min) & (freqs <= f_max)
        if not np.any(valid):
            return out
        
        # Normalize to one octave
        ratio = freqs[valid] / f_ref
        # Use log2 for octave normalization
        log_ratio = np.log2(ratio)
        log_ratio_norm = log_ratio - np.floor(log_ratio)  # Fractional part in [0, 1)
        
        # Find closest Just ratio for each frequency
        # Shape: (n_valid, 12)
        distances = np.abs(log_ratio_norm[:, None] - self._log_ratios[None, :])
        # Wrap around the octave (see freq_to_pc): without this the bins
        # just below the reference are misassigned to the top pitch class.
        distances = np.minimum(distances, 1.0 - distances)
        best_pcs = np.argmin(distances, axis=1)
        
        out[valid] = best_pcs
        return out


class PythagoreanTuning(TuningSystem):
    """
    Pythagorean Tuning (3-limit).
    
    Based on pure fifth stacking: each pitch class is derived from
    powers of 3/2 (the perfect fifth), normalized to one octave.
    
    Characterized by:
        - Pure perfect fifths (3:2 ratio, 702 cents)
        - Slightly sharp major thirds (81:64, 408 cents vs 386 in Just)
        - Pythagorean comma (312 cents difference in circle of fifths)
    
    Reference:
        - Classical Greek music theory (Pythagoras, ~500 BCE)
        - Sethares (2005). Tuning, Timbre, Spectrum, Scale, Chapter 4.
    """
    
    def __init__(self):
        super().__init__(name="Pythagorean", n_pitch_classes=12)
        self._ratios = PYTHAGOREAN_RATIOS_FLOAT
        self._log_ratios = np.array([
            np.log2(self._ratios[pc]) for pc in range(12)
        ])
    
    def freq_to_pc(
        self,
        freq: float,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> int:
        if freq <= 0 or freq < f_min or freq > f_max:
            return -1
        
        ratio = freq / f_ref
        while ratio < 1:
            ratio *= 2
        while ratio >= 2:
            ratio /= 2
        
        log_ratio = np.log2(ratio)
        distances = np.abs(self._log_ratios - log_ratio)
        # Pitch class is circular: log_ratio lives on [0, 1) where 0 and 1
        # are the same pitch class one octave apart. Plain |a-b| makes pc0
        # look far from anything just below the octave, so frequencies a few
        # cents flat of the reference landed on pc11 instead of pc0.
        distances = np.minimum(distances, 1.0 - distances)
        best_pc = int(np.argmin(distances))
        
        return best_pc
    
    def pc_to_freq(
        self,
        pc: int,
        octave: int = 4,
        f_ref: float = 440.0,
    ) -> float:
        pc = int(pc) % 12
        octave_shift = octave - 4
        return f_ref * self._ratios[pc] * (2 ** octave_shift)
    
    def freq_to_pc_vectorized(
        self,
        freqs: np.ndarray,
        f_ref: float = 440.0,
        f_min: float = 20.0,
        f_max: float = 20000.0,
    ) -> np.ndarray:
        """Optimized vectorized implementation for Pythagorean tuning."""
        freqs = np.asarray(freqs, dtype=np.float64)
        out = np.full(freqs.shape, -1, dtype=np.int64)
        
        valid = (freqs > 0) & (freqs >= f_min) & (freqs <= f_max)
        if not np.any(valid):
            return out
        
        ratio = freqs[valid] / f_ref
        log_ratio = np.log2(ratio)
        log_ratio_norm = log_ratio - np.floor(log_ratio)
        
        distances = np.abs(log_ratio_norm[:, None] - self._log_ratios[None, :])
        # Wrap around the octave (see freq_to_pc): without this the bins
        # just below the reference are misassigned to the top pitch class.
        distances = np.minimum(distances, 1.0 - distances)
        best_pcs = np.argmin(distances, axis=1)
        
        out[valid] = best_pcs
        return out


# =============================================================================
# Factory Function
# =============================================================================

# Registry of available tuning systems
_TUNING_REGISTRY: Dict[str, type] = {
    "12tet": lambda: EqualTemperament(12),
    "24tet": lambda: EqualTemperament(24),
    "just": lambda: JustIntonation(),
    "pythagorean": lambda: PythagoreanTuning(),
}


def get_tuning_system(
    name: Literal["12tet", "24tet", "just", "pythagorean"] = "12tet",
) -> TuningSystem:
    """
    Get a tuning system by name.
    
    Parameters
    ----------
    name : str
        Tuning system identifier:
        - "12tet": Standard 12-tone equal temperament
        - "24tet": 24-tone equal temperament (quarter-tones)
        - "just": 5-limit Just Intonation
        - "pythagorean": 3-limit Pythagorean tuning
    
    Returns
    -------
    TuningSystem
        Configured tuning system instance
    
    Examples
    --------
    >>> tuning = get_tuning_system("just")
    >>> tuning.freq_to_pc(440.0, f_ref=440.0)  # A4 = 0
    0
    >>> tuning.freq_to_pc(660.0, f_ref=440.0)  # E5 (3/2 ratio) = 7
    7
    """
    name_lower = name.lower().replace("-", "").replace("_", "")
    
    if name_lower not in _TUNING_REGISTRY:
        available = ", ".join(_TUNING_REGISTRY.keys())
        raise ValueError(f"Unknown tuning system: {name}. Available: {available}")
    
    return _TUNING_REGISTRY[name_lower]()


def list_tuning_systems() -> Dict[str, str]:
    """
    List all available tuning systems.
    
    Returns
    -------
    Dict[str, str]
        Mapping of tuning system names to descriptions
    """
    return {
        "12tet": "12-tone Equal Temperament (standard Western tuning)",
        "24tet": "24-tone Equal Temperament (quarter-tones)",
        "just": "5-limit Just Intonation (pure harmonic ratios)",
        "pythagorean": "Pythagorean Tuning (pure fifths, 3-limit)",
    }
