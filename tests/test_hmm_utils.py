# tests/test_hmm_utils.py
"""
Unit tests for HMM utilities.

Validates:
1. Transition matrix is row-stochastic
2. Higher self_transition_prob leads to fewer state switches
3. Softmax is numerically stable
4. Proper validation of input parameters
"""
import unittest
import numpy as np

from tethys_system.core.hmm_utils import (
    uniform_transition_matrix,
    uniform_transition_matrix_unsafe,
    apply_observation_smoothing,
    create_initial_distribution,
    viterbi_decode,
    softmax_stable,
)


class TestTransitionMatrix(unittest.TestCase):
    """Test transition matrix generation."""
    
    def test_row_stochastic(self):
        """Transition matrix rows should sum to 1."""
        A = uniform_transition_matrix(self_transition_prob=0.99, n_states=24)
        self.assertEqual(A.shape, (24, 24))
        row_sums = A.sum(axis=1)
        self.assertTrue(np.allclose(row_sums, 1.0))
    
    def test_diagonal_is_self_transition(self):
        """Diagonal elements should equal self_transition_prob."""
        p = 0.95
        A = uniform_transition_matrix(self_transition_prob=p, n_states=10)
        diagonal = np.diag(A)
        self.assertTrue(np.allclose(diagonal, p))
    
    def test_rejects_low_prob(self):
        """Should reject suspiciously low self_transition_prob (< 0.5)."""
        with self.assertRaises(ValueError) as ctx:
            uniform_transition_matrix(self_transition_prob=0.3, n_states=24)
        self.assertIn("suspiciously low", str(ctx.exception))
    
    def test_unsafe_allows_low_prob(self):
        """Unsafe version should allow low values."""
        A = uniform_transition_matrix_unsafe(p=0.5, n_states=24)
        self.assertEqual(A.shape, (24, 24))
        self.assertTrue(np.allclose(np.diag(A), 0.5))


class TestSelfTransitionEffect(unittest.TestCase):
    """Test that higher self_transition_prob reduces state switching."""
    
    def test_monotonicity(self):
        """Higher self_transition_prob should yield fewer switches."""
        # Synthetic emission: 2 states, T=50, clear pattern
        T = 50
        B_raw = np.zeros((2, T))
        B_raw[0, :25] = 5.0
        B_raw[1, 25:] = 5.0
        B = apply_observation_smoothing(B_raw, method="softmax", temperature=1.0)
        
        switches_by_p = {}
        for p in [0.90, 0.95, 0.99]:
            A = uniform_transition_matrix_unsafe(p=p, n_states=2)
            C = create_initial_distribution(n_states=2, mode="uniform")
            path = viterbi_decode(A, C, B)
            switches = int(np.sum(path[1:] != path[:-1]))
            switches_by_p[p] = switches
        
        # Higher p should have equal or fewer switches
        self.assertLessEqual(switches_by_p[0.95], switches_by_p[0.90])
        self.assertLessEqual(switches_by_p[0.99], switches_by_p[0.95])


class TestSoftmaxStability(unittest.TestCase):
    """Test numerical stability of softmax."""
    
    def test_large_values(self):
        """Should handle large values without overflow."""
        x = np.array([[1000, 1001], [1000, 1001]]).astype(float)
        result = softmax_stable(x, axis=0, temperature=1.0)
        self.assertTrue(np.all(np.isfinite(result)))
        self.assertTrue(np.allclose(result.sum(axis=0), 1.0))
    
    def test_small_temperature(self):
        """Should handle small temperature values."""
        x = np.array([[1, 0], [0, 1]]).astype(float)
        result = softmax_stable(x, axis=0, temperature=0.01)
        self.assertTrue(np.all(np.isfinite(result)))
        # With very small temp, should be nearly one-hot
        self.assertTrue(np.max(result) > 0.99)
    
    def test_rejects_zero_temperature(self):
        """Should reject temperature <= 0."""
        with self.assertRaises(ValueError):
            softmax_stable(np.array([1, 2, 3]), temperature=0)
        with self.assertRaises(ValueError):
            softmax_stable(np.array([1, 2, 3]), temperature=-1)


class TestCreateInitialDistribution(unittest.TestCase):
    """Test initial distribution generation."""
    
    def test_uniform(self):
        """Uniform mode should give equal probabilities."""
        C = create_initial_distribution(n_states=24, mode="uniform")
        self.assertEqual(len(C), 24)
        self.assertTrue(np.allclose(C, 1/24))
    
    def test_weighted(self):
        """Weighted mode should normalize first frame observations."""
        obs = np.array([1, 2, 3, 4])
        C = create_initial_distribution(
            n_states=4, 
            mode="weighted", 
            first_frame_obs=obs
        )
        self.assertTrue(np.allclose(C.sum(), 1.0))
        self.assertTrue(C[3] > C[0])  # Higher obs should give higher prob


if __name__ == "__main__":
    unittest.main()
