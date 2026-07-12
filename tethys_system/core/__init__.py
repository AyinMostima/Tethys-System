"""
tethys_system.core

Canonical core APIs for signal processing & harmonic metrics.

Design rule (v1.0.3+):
- `compute_chroma` MUST be the single canonical entry point used across analyzers.
- Alternative implementations (e.g., FMP/PC-set backend) must be explicit aliases
  and must not be imported accidentally as the default.
"""

# Canonical chroma backend dispatcher (default: librosa_chroma_stft)
from tethys_system.core.chroma_backend import (
    ChromaConfig,
    compute_chroma_unified as compute_chroma,
    compute_tuning_offset,
    get_chroma_config_from_analyzer_config,
)

# Explicit legacy / alternative backend (FMP STFT->PC-set) - opt-in only
from tethys_system.core.pcset_backend import (
    PCSetParams,
    STFTParams,
    aggregate_chroma,
    compute_chroma as compute_chroma_pcset,
    normalize_pc_vector,
    rotate_pc,
)

# Fourier balance metrics
from tethys_system.core.fourier_balance import (
    scalar_forces,
    scalar_forces_time_series,
    normalize_by_theoretical_max,
    compute_h_metrics,
)

# HMM utilities (v1.0.2+)
from tethys_system.core.hmm_utils import (
    uniform_transition_matrix,
    create_initial_distribution,
    viterbi_decode,
    softmax_stable,
    apply_observation_smoothing,
)

__all__ = [
    # chroma (canonical - uses unified dispatcher)
    "ChromaConfig",
    "compute_chroma",
    "compute_tuning_offset",
    "get_chroma_config_from_analyzer_config",
    # chroma (opt-in alternative - pcset backend)
    "compute_chroma_pcset",
    "STFTParams",
    "PCSetParams",
    "aggregate_chroma",
    "normalize_pc_vector",
    "rotate_pc",
    # Fourier balance
    "scalar_forces",
    "scalar_forces_time_series",
    "normalize_by_theoretical_max",
    "compute_h_metrics",
    # HMM utilities
    "uniform_transition_matrix",
    "create_initial_distribution",
    "viterbi_decode",
    "softmax_stable",
    "apply_observation_smoothing",
]
