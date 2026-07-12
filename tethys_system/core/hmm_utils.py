# tethys_system/core/hmm_utils.py
"""
HMM Utilities - Single Source of Truth

This module provides all HMM-related functions for chord recognition and
related sequence analysis. Other modules should import from here.

Key semantic clarification:
    - self_transition_prob: Probability of STAYING in the same state (diagonal elements)
    - Typical values: 0.95-0.999 for frame-level HMM with short hop_length
    - Lower values cause excessive state jumping

References:
    - Rabiner (1989) "A Tutorial on Hidden Markov Models"
    - Cho & Bello (2014) "On the Relative Importance of Individual Components 
      of Chord Recognition Systems"
"""
from __future__ import annotations

import numpy as np

_EPS = 1e-12


def softmax_stable(x: np.ndarray, axis: int = 0, temperature: float = 1.0) -> np.ndarray:
    """
    Numerically-stable softmax with temperature scaling.
    
    Uses x - max(x) trick to prevent overflow.

    Parameters
    ----------
    x : np.ndarray
        Input array.
    axis : int
        Softmax axis. For chord posteriors with shape (N_states, T), use axis=0.
    temperature : float
        Temperature > 0. Smaller -> peakier distribution.

    Returns
    -------
    np.ndarray
        Same shape as x. Sum over `axis` equals 1 (up to numerical tolerance).
    
    Raises
    ------
    ValueError
        If temperature <= 0.
    """
    if temperature <= 0:
        raise ValueError(f"temperature must be > 0, got {temperature}")

    x = np.asarray(x, dtype=float) / temperature
    x_max = np.max(x, axis=axis, keepdims=True)
    e = np.exp(x - x_max)  # Numerical stability: subtract max
    s = np.sum(e, axis=axis, keepdims=True) + _EPS
    return e / s


def apply_observation_smoothing(
    obs: np.ndarray, 
    method: str = "softmax", 
    temperature: float = 1.0
) -> np.ndarray:
    """
    Convert raw similarity/likelihood to per-frame probability distribution.

    Parameters
    ----------
    obs : np.ndarray
        Raw observation scores, shape (N_states, T).
    method : str
        - "softmax": Stable softmax over states per frame
        - "l1": L1 normalize after shifting to non-negative
        - "raw": Return as-is (for pre-normalized inputs)
    temperature : float
        Temperature for softmax method. Must be > 0.

    Returns
    -------
    np.ndarray
        Normalized observation probabilities, shape (N_states, T).
    
    Raises
    ------
    ValueError
        If obs is not 2D or method is unknown.
    """
    obs = np.asarray(obs, dtype=float)

    if obs.ndim != 2:
        raise ValueError(f"obs must be 2D (N_states, T). Got shape={obs.shape}")

    if method == "softmax":
        return softmax_stable(obs, axis=0, temperature=temperature)

    if method == "l1":
        # Shift to be non-negative
        m = np.min(obs, axis=0, keepdims=True)
        obs2 = obs - m
        s = np.sum(obs2, axis=0, keepdims=True) + _EPS
        return obs2 / s

    if method == "raw":
        return obs

    raise ValueError(f"Unknown method={method!r}. Use 'softmax', 'l1', or 'raw'.")


def uniform_transition_matrix(self_transition_prob: float, n_states: int) -> np.ndarray:
    """
    Create uniform transition matrix with self-transition prior.

    A[j, i] = P(state_t = i | state_{t-1} = j)
    
    Diagonal elements = self_transition_prob (probability to STAY)
    Off-diagonal = (1 - self_transition_prob) / (n_states - 1)

    Parameters
    ----------
    self_transition_prob : float
        Probability to stay in the same state between adjacent frames.
        Must satisfy 0 < p < 1.
        Typical values: 0.85-0.99 (Cho & Bello 2014 use 0.85 as default).
    n_states : int
        Number of HMM states (e.g., 24 for major/minor chords).

    Returns
    -------
    np.ndarray
        Row-stochastic transition matrix, shape (n_states, n_states).

    Raises
    ------
    ValueError
        If self_transition_prob is outside (0, 1) or suspiciously low (<0.8).
    
    Notes
    -----
    WARNING: Using low values (e.g., 0.01, 0.5) will cause excessive state
    jumping and produce unrealistic chord sequences. The default configuration
    should use values around 0.99 for typical audio analysis frame rates.
    """
    if not (0.0 < self_transition_prob < 1.0):
        raise ValueError(f"self_transition_prob must satisfy 0 < p < 1, got {self_transition_prob}")
    
    if self_transition_prob < 0.5:
        raise ValueError(
            f"self_transition_prob={self_transition_prob} is suspiciously low for frame-level HMM. "
            "This will cause excessive state jumping. Use values around 0.85-0.99 unless you have "
            "a strong reason. If intentional, use uniform_transition_matrix_unsafe() instead."
        )
    
    if n_states < 2:
        raise ValueError(f"n_states must be >= 2, got {n_states}")

    off_diag = (1.0 - self_transition_prob) / (n_states - 1)
    A = np.full((n_states, n_states), off_diag, dtype=float)
    np.fill_diagonal(A, self_transition_prob)
    return A


def uniform_transition_matrix_unsafe(p: float, n_states: int) -> np.ndarray:
    """
    Create transition matrix without validation (for expert use only).
    
    Use this only if you explicitly need low self-transition probability
    and understand the consequences.
    """
    if not (0.0 < p < 1.0):
        raise ValueError(f"p must satisfy 0 < p < 1, got {p}")
    if n_states < 2:
        raise ValueError(f"n_states must be >= 2, got {n_states}")
    
    off_diag = (1.0 - p) / (n_states - 1)
    A = np.full((n_states, n_states), off_diag, dtype=float)
    np.fill_diagonal(A, p)
    return A


def create_initial_distribution(
    n_states: int,
    mode: str = "uniform",
    first_frame_obs: np.ndarray | None = None
) -> np.ndarray:
    """
    Create initial state distribution for HMM.

    Parameters
    ----------
    n_states : int
        Number of HMM states.
    mode : str
        - "uniform": Equal probability for all states (1/N)
        - "weighted": Use first frame observation probabilities
    first_frame_obs : np.ndarray, optional
        First frame observation probabilities, shape (n_states,).
        Required if mode="weighted".

    Returns
    -------
    np.ndarray
        Initial distribution, shape (n_states,), sums to 1.
    """
    if mode == "uniform":
        return np.full(n_states, 1.0 / n_states, dtype=float)

    if mode == "weighted":
        if first_frame_obs is None:
            raise ValueError("first_frame_obs required for mode='weighted'")
        c = np.asarray(first_frame_obs, dtype=float).flatten()
        if len(c) != n_states:
            raise ValueError(f"first_frame_obs length {len(c)} != n_states {n_states}")
        s = c.sum() + _EPS
        return c / s

    raise ValueError(f"Unknown mode={mode!r}. Use 'uniform' or 'weighted'.")


def viterbi_decode(A: np.ndarray, C: np.ndarray, B: np.ndarray) -> np.ndarray:
    """
    Viterbi decoding in log-space for numerical stability.

    Parameters
    ----------
    A : np.ndarray
        Transition matrix, shape (N, N). Row-stochastic.
    C : np.ndarray
        Initial state distribution, shape (N,).
    B : np.ndarray
        Emission/observation probabilities, shape (N, T).
        Should be normalized per frame (columns sum to 1).

    Returns
    -------
    path : np.ndarray
        Most likely state sequence, shape (T,), dtype int.
    
    References
    ----------
    Rabiner (1989) "A Tutorial on Hidden Markov Models", Eq. 32-35.
    """
    A = np.asarray(A, dtype=float)
    C = np.asarray(C, dtype=float)
    B = np.asarray(B, dtype=float)

    if B.ndim != 2:
        raise ValueError(f"B must be 2D (N, T), got shape {B.shape}")
    
    N, T = B.shape

    if A.shape != (N, N):
        raise ValueError(f"A shape mismatch: expected {(N, N)}, got {A.shape}")
    if C.shape != (N,):
        raise ValueError(f"C shape mismatch: expected {(N,)}, got {C.shape}")

    tiny = np.finfo(float).tiny
    A_log = np.log(A + tiny)
    B_log = np.log(B + tiny)
    C_log = np.log(C + tiny)

    # Viterbi forward pass
    D = np.zeros((N, T), dtype=float)  # Max log-prob to reach state i at time t
    E = np.zeros((N, T - 1), dtype=int)  # Backpointer

    D[:, 0] = C_log + B_log[:, 0]

    for t in range(1, T):
        # temp[j, i] = D[j, t-1] + log A[j, i]
        temp = D[:, t - 1][:, None] + A_log
        E[:, t - 1] = np.argmax(temp, axis=0)
        D[:, t] = np.max(temp, axis=0) + B_log[:, t]

    # Backtrack
    path = np.zeros(T, dtype=int)
    path[T - 1] = int(np.argmax(D[:, T - 1]))
    for t in range(T - 2, -1, -1):
        path[t] = int(E[path[t + 1], t])
    
    return path


# Backward compatibility aliases (deprecated)
def viterbi_log_likelihood(A, C, B_O):
    """
    DEPRECATED: Use viterbi_decode() instead.
    
    This function name was misleading as it returns the path, not likelihood.
    """
    import warnings
    warnings.warn(
        "viterbi_log_likelihood is deprecated, use viterbi_decode instead",
        DeprecationWarning,
        stacklevel=2
    )
    return viterbi_decode(A, C, B_O)
