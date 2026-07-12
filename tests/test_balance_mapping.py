"""
Test Fourier Balance Semantic Mapping (Regression Lock)

This test ensures the semantic mapping between balance indices (b=1..6) and their
musicological interpretations remains consistent with the manuscript.

CRITICAL: Any change to these semantics MUST be reviewed against the manuscript.
"""
import pytest
from tethys_system.constants.fourier_balances import (
    FOURIER_BALANCES,
    PRIMARY_CONSONANCE_B,
    HIGH_DISSONANCE_B,
    FourierBalanceMeta,
)


class TestBalanceSemanticsLock:
    """Lock down the semantic mapping to prevent regressions."""
    
    def test_primary_consonance_is_b5(self):
        """b=5 is Diatonicness (primary consonance indicator)."""
        assert PRIMARY_CONSONANCE_B == 5
    
    def test_high_dissonance_is_b4(self):
        """b=4 is Diminished-Octatonic (high dissonance end)."""
        assert HIGH_DISSONANCE_B == 4
    
    def test_b5_is_diatonicness(self):
        """b=5 must be named Diatonicness."""
        meta = FOURIER_BALANCES[5]
        assert "Diatonicness" in meta.full_name
        assert meta.short_name == "Diatonicness"
    
    def test_b4_is_diminished(self):
        """b=4 must be named Diminished-Octatonic."""
        meta = FOURIER_BALANCES[4]
        assert "Diminished" in meta.full_name
        assert meta.short_name == "DiminishedOctatonic"
    
    def test_all_six_balances_exist(self):
        """All 6 balances (b=1..6) must be defined."""
        assert set(FOURIER_BALANCES.keys()) == {1, 2, 3, 4, 5, 6}
    
    def test_manuscript_semantic_order(self):
        """Verify the semantic order matches manuscript Table."""
        expected_short_names = {
            1: "Chromaticness",
            2: "MinorSecond",
            3: "Augmented",
            4: "DiminishedOctatonic",
            5: "Diatonicness",
            6: "WholeTone",
        }
        for b, expected_name in expected_short_names.items():
            assert FOURIER_BALANCES[b].short_name == expected_name, \
                f"b={b} expected {expected_name}, got {FOURIER_BALANCES[b].short_name}"
    
    def test_prototype_pcsets(self):
        """Verify prototype PC-sets match SI."""
        expected_prototypes = {
            1: [0, 1, 2, 3, 4, 5],
            2: [0, 1, 2, 6, 7, 8],
            3: [0, 1, 4, 5, 8, 9],
            4: [0, 1, 3, 4, 6, 7, 9, 10],
            5: [0, 2, 4, 5, 7, 9],
            6: [0, 2, 4, 6, 8, 10],
        }
        for b, expected in expected_prototypes.items():
            assert FOURIER_BALANCES[b].prototype_pcset == expected, \
                f"b={b} prototype mismatch"
    
    def test_max_force_values(self):
        """Verify maximal force values match SI."""
        expected_max = {
            1: 3.86,
            2: 4.00,
            3: 4.24,
            4: 4.00,
            5: 3.86,
            6: 6.00,
        }
        for b, expected in expected_max.items():
            assert abs(FOURIER_BALANCES[b].max_force_lw - expected) < 0.01, \
                f"b={b} max_force mismatch"
    
    def test_dataclass_frozen(self):
        """Ensure FourierBalanceMeta is immutable."""
        meta = FOURIER_BALANCES[5]
        with pytest.raises(Exception):  # FrozenInstanceError or AttributeError
            meta.b = 99
