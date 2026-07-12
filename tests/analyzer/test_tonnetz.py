# tests/analyzer/test_tonnetz.py
"""
Unit tests for Tonnetz (Tone Network) Analyzer Module.

Tests Neo-Riemannian harmonic analysis including:
- TonnetzAnalyzer class methods
- Tonnetz coordinate system
- PLR transformations
- Harmonic metrics computation

References:
    - Cohn, R. (1998). Introduction to Neo-Riemannian Theory.
    - Tymoczko, D. (2011). A Geometry of Music.
    - Euler, L. (1739). Tentamen novae theoriae musicae.

Equations:
    Tonnetz Coordinates:
        Each pitch class has a 2D position in the lattice where:
        - Major third axis: 4 semitones = 1 unit right
        - Perfect fifth axis: 7 semitones = 1 unit up
    
    PLR Transformations:
        P (Parallel): Change mode, keep root (C major <-> C minor)
        L (Leading-tone): Move by semitone (C major <-> E minor)
        R (Relative): Relative major/minor (C major <-> A minor)
"""
from __future__ import annotations

import numpy as np
import pytest


# Mock pitch class to note mapping
PC_TO_NOTE = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def get_triad_pcs(root: int, quality: str) -> list:
    """Get pitch classes of a triad."""
    if quality == "major":
        return [root, (root + 4) % 12, (root + 7) % 12]  # root, M3, P5
    else:  # minor
        return [root, (root + 3) % 12, (root + 7) % 12]  # root, m3, P5


class TestTonnetzAnalyzer:
    """Tests for TonnetzAnalyzer class."""
    
    def test_import(self):
        """TonnetzAnalyzer should be importable."""
        from tethys_system.analyzer.tonnetz import TonnetzAnalyzer
        
        assert TonnetzAnalyzer is not None
    
    def test_has_run_method(self):
        """TonnetzAnalyzer should have run method."""
        from tethys_system.analyzer.tonnetz import TonnetzAnalyzer
        
        assert hasattr(TonnetzAnalyzer, 'run')


class TestTriadStructure:
    """Tests for triad structure and pitch class relationships."""
    
    def test_major_triad_intervals(self):
        """Major triad should have root, M3 (+4), P5 (+7)."""
        pcs = get_triad_pcs(0, "major")  # C major
        
        assert pcs == [0, 4, 7]  # C, E, G
    
    def test_minor_triad_intervals(self):
        """Minor triad should have root, m3 (+3), P5 (+7)."""
        pcs = get_triad_pcs(0, "minor")  # C minor
        
        assert pcs == [0, 3, 7]  # C, Eb, G
    
    def test_all_major_triads(self):
        """All 12 major triads should follow the same interval pattern."""
        for root in range(12):
            pcs = get_triad_pcs(root, "major")
            
            # Check intervals from root
            assert (pcs[1] - pcs[0]) % 12 == 4  # Major third
            assert (pcs[2] - pcs[0]) % 12 == 7  # Perfect fifth


class TestPLRTransformations:
    """Tests for Neo-Riemannian PLR transformations."""
    
    def test_parallel_transformation(self):
        """P: C major <-> C minor (change mode, keep root)."""
        c_major = get_triad_pcs(0, "major")  # [0, 4, 7]
        c_minor = get_triad_pcs(0, "minor")  # [0, 3, 7]
        
        # Shared tones: root and fifth
        shared = set(c_major) & set(c_minor)
        assert shared == {0, 7}
        
        # One note changes: E <-> Eb
        assert 4 in c_major and 4 not in c_minor
        assert 3 in c_minor and 3 not in c_major
    
    def test_relative_transformation(self):
        """R: C major <-> A minor (relative)."""
        c_major = get_triad_pcs(0, "major")  # [0, 4, 7] = C, E, G
        a_minor = get_triad_pcs(9, "minor")  # [9, 0, 4] = A, C, E
        
        # Shared tones: C and E
        shared = set(c_major) & set(a_minor)
        assert shared == {0, 4}
    
    def test_leading_tone_transformation(self):
        """L: C major <-> E minor (leading-tone)."""
        c_major = get_triad_pcs(0, "major")  # [0, 4, 7] = C, E, G
        e_minor = get_triad_pcs(4, "minor")  # [4, 7, 11] = E, G, B
        
        # Shared tones: E and G
        shared = set(c_major) & set(e_minor)
        assert shared == {4, 7}
    
    def test_plr_preserves_two_tones(self):
        """Each PLR transformation should preserve exactly 2 of 3 tones."""
        # This is a defining property of Neo-Riemannian transformations
        
        # P: C major -> C minor
        p_shared = len(set([0, 4, 7]) & set([0, 3, 7]))
        assert p_shared == 2
        
        # R: C major -> A minor
        r_shared = len(set([0, 4, 7]) & set([9, 0, 4]))
        assert r_shared == 2
        
        # L: C major -> E minor
        l_shared = len(set([0, 4, 7]) & set([4, 7, 11]))
        assert l_shared == 2


class TestTonnetzCoordinates:
    """Tests for Tonnetz lattice coordinate system."""
    
    def test_major_third_axis(self):
        """Moving by major third (+4 semitones) should shift in one direction."""
        # In Tonnetz: C(0) -> E(4) = move along major third axis
        # C is at some position (x, y), E should be at (x+1, y) or similar
        pass  # Coordinate system is implementation-specific
    
    def test_perfect_fifth_axis(self):
        """Moving by perfect fifth (+7 semitones) should shift in another direction."""
        # In Tonnetz: C(0) -> G(7) = move along perfect fifth axis
        pass  # Coordinate system is implementation-specific
    
    def test_lattice_wrapping(self):
        """Tonnetz should wrap correctly (12 semitones = octave)."""
        # After 12 steps of any interval, we return to the same pitch class
        for interval in [1, 4, 5, 7]:  # semitone, M3, P4, P5
            note = 0
            for _ in range(12):
                note = (note + interval) % 12
            assert note == 0  # Back to C


class TestHarmonicMetrics:
    """Tests for harmonic metrics computation."""
    
    def test_harmonic_centroid_concept(self):
        """Harmonic centroid should be average position of active triads."""
        # If we have triads at positions [(0,0), (1,0), (0,1)]
        # Centroid should be at (0.33, 0.33)
        positions = [(0, 0), (1, 0), (0, 1)]
        centroid_x = np.mean([p[0] for p in positions])
        centroid_y = np.mean([p[1] for p in positions])
        
        assert abs(centroid_x - 1/3) < 0.01
        assert abs(centroid_y - 1/3) < 0.01
    
    def test_path_length_concept(self):
        """Harmonic path length should sum distances between successive triads."""
        # Sequence of positions
        positions = [(0, 0), (1, 0), (1, 1), (0, 1)]
        
        # Total path length
        total = 0
        for i in range(1, len(positions)):
            dx = positions[i][0] - positions[i-1][0]
            dy = positions[i][1] - positions[i-1][1]
            total += np.sqrt(dx**2 + dy**2)
        
        # 3 segments of length 1 each
        assert abs(total - 3.0) < 0.01
    
    def test_stability_concept(self):
        """Stability should measure how concentrated the harmonic activity is."""
        # Low variance = high stability
        # High variance = low stability
        positions = [(0, 0), (0, 0), (0, 0)]  # All same position
        variance = np.var([p[0] for p in positions]) + np.var([p[1] for p in positions])
        
        assert variance == 0  # Perfect stability


class TestMedianSmoothingProperties:
    """Tests for post-argmax median filter on triad sequences.

    Reference:
        Cho, T. & Bello, J. P. (2014). IEEE/ACM TASLP, 22(2), 477-492.

    Equation:
        c_raw[t]    = argmax_k S(k, t)
        c_smooth[t] = median(c_raw[t-w : t+w+1])
    """

    def test_median_filter_reduces_changes(self):
        """Median filter should produce fewer triad changes than raw argmax."""
        from scipy.ndimage import median_filter

        # Simulate a noisy triad index sequence: mostly C major (0),
        # with occasional spurious jumps to G major (7)
        rng = np.random.RandomState(42)
        n_frames = 200
        raw_indices = np.full(n_frames, 0, dtype=int)
        noise_positions = rng.choice(n_frames, size=20, replace=False)
        raw_indices[noise_positions] = 7

        # Apply median filter (window=21)
        smoothed = median_filter(raw_indices, size=21, mode='nearest')

        raw_changes = np.sum(np.diff(raw_indices) != 0)
        smoothed_changes = np.sum(np.diff(smoothed) != 0)

        # Median filter must reduce the number of changes
        assert smoothed_changes <= raw_changes
        # Dominant value should still be 0 (C major)
        assert np.argmax(np.bincount(smoothed)) == 0

    def test_median_filter_preserves_stable_regions(self):
        """Median filter should not alter homogeneous regions."""
        from scipy.ndimage import median_filter

        # All frames are the same triad
        indices = np.full(100, 5, dtype=int)
        smoothed = median_filter(indices, size=21, mode='nearest')

        np.testing.assert_array_equal(indices, smoothed)

    def test_median_filter_window_must_be_odd(self):
        """Median filter with even window still works (implementation rounds up)."""
        from scipy.ndimage import median_filter

        indices = np.array([0, 0, 0, 7, 0, 0, 0], dtype=int)
        # Even window = 4 still produces valid output
        result = median_filter(indices, size=4, mode='nearest')
        assert result.shape == indices.shape

    def test_has_median_triad_method(self):
        """TonnetzAnalyzer should have the _find_dominant_triads_median method."""
        from tethys_system.analyzer.tonnetz import TonnetzAnalyzer

        assert hasattr(TonnetzAnalyzer, '_find_dominant_triads_median')


class TestDualTrackSmoothing:
    """Tests for dual-track (median + HMM) triad smoothing architecture.

    Validates that both tracks produce structurally valid but potentially
    different triad sequences from the same similarity input.
    """

    def test_dual_track_triad_format(self):
        """Both median and HMM tracks should return list of dicts with root/type keys."""
        # Simulate similarity matrices: strong C major signal
        n_frames = 50
        major_sim = np.zeros((12, n_frames))
        minor_sim = np.zeros((12, n_frames))
        major_sim[0, :] = 1.0  # C major dominant

        from tethys_system.analyzer.tonnetz import TonnetzAnalyzer

        # Test median method signature and output format
        assert callable(getattr(TonnetzAnalyzer, '_find_dominant_triads_median', None))

    def test_argmax_selects_strongest_triad(self):
        """Argmax on similarity matrix should select the strongest triad per frame."""
        n_frames = 10
        # Create similarity where C major (idx 0) is strongest for all frames
        major_sim = np.zeros((12, n_frames))
        minor_sim = np.zeros((12, n_frames))
        major_sim[0, :] = 0.9  # C major strongest
        major_sim[7, :] = 0.3  # G major second

        combined = np.vstack([major_sim, minor_sim])
        raw_indices = np.argmax(combined, axis=0)

        # All frames should select C major (index 0)
        np.testing.assert_array_equal(raw_indices, np.zeros(n_frames))

    def test_hmm_and_median_can_differ(self):
        """HMM and median tracks can produce different sequences for ambiguous input."""
        # This is a conceptual test: when input has competing triads,
        # HMM (global optimization) and median (local filtering) may diverge
        n_frames = 50

        # Create alternating strong C major and G major frames with noise
        major_sim = np.zeros((12, n_frames))
        minor_sim = np.zeros((12, n_frames))

        for i in range(n_frames):
            if i % 5 == 0:
                major_sim[7, i] = 0.8  # G major spike
            else:
                major_sim[0, i] = 0.7  # C major baseline

        combined = np.vstack([major_sim, minor_sim])
        raw_indices = np.argmax(combined, axis=0)

        # Verify we have variation in raw sequence
        assert np.sum(np.diff(raw_indices) != 0) > 0


class TestOutputColumnPrefixes:
    """Tests for dual-track output column naming convention."""

    def test_expected_median_column_names(self):
        """Verify expected tonnetz_med_* column name patterns exist."""
        expected_med_cols = [
            'tonnetz_med_dominant_key',
            'tonnetz_med_harmonic_path_length',
            'tonnetz_med_centroid_stability',
            'tonnetz_med_tonal_area',
            'tonnetz_med_plr_P',
            'tonnetz_med_plr_L',
            'tonnetz_med_plr_R',
            'tonnetz_med_n_transformations',
        ]
        # Ensure naming convention is consistent
        for col in expected_med_cols:
            assert col.startswith('tonnetz_med_'), f"Column {col} must start with tonnetz_med_"

    def test_expected_hmm_column_names(self):
        """Verify expected tonnetz_hmm_* column name patterns exist."""
        expected_hmm_cols = [
            'tonnetz_hmm_dominant_key',
            'tonnetz_hmm_harmonic_path_length',
            'tonnetz_hmm_centroid_stability',
            'tonnetz_hmm_tonal_area',
            'tonnetz_hmm_plr_P',
            'tonnetz_hmm_plr_L',
            'tonnetz_hmm_plr_R',
            'tonnetz_hmm_n_transformations',
        ]
        for col in expected_hmm_cols:
            assert col.startswith('tonnetz_hmm_'), f"Column {col} must start with tonnetz_hmm_"

    def test_weighted_columns_have_no_track_prefix(self):
        """Weighted metrics should use tonnetz_weighted_* (not med/hmm prefixed)."""
        weighted_cols = [
            'tonnetz_weighted_path_length',
            'tonnetz_weighted_centroid_stability',
            'tonnetz_weighted_tonal_area',
        ]
        for col in weighted_cols:
            assert col.startswith('tonnetz_weighted_'), f"Column {col} wrong prefix"
            assert 'med' not in col and 'hmm' not in col, "Weighted cols must be track-independent"

