# H-T Metrics System | Harmonic Topology & Temporal Event Metrics

## Table of Contents

1. [Overview](#overview)
2. [H Metric (Harmonic Topology)](#h-metric-harmonic-topology)
3. [Generalized F(N,b) Framework](#generalized-fnb-framework)
4. [Tuning Systems](#tuning-systems)
5. [THP/TMI Dual-Output Framework](#thptmi-dual-output-framework)
6. [T Metric (Temporal Event Structure)](#t-metric-temporal-event-structure)
7. [PCEN Frontend for T Metrics](#pcen-frontend-for-t-metrics)
8. [H-T Orthogonality Validation](#h-t-orthogonality-validation)
9. [Engineering Robustness](#engineering-robustness)
10. [Configuration Reference](#configuration-reference)

---

## Overview

The Tethys H-T metric system provides a dual-axis characterization of soundscapes:

- **H-axis (Harmonic Topology)**: Quantifies harmonic structure features based on Fourier Balance theory
- **T-axis (Temporal Event Structure)**: Quantifies temporal event density based on novelty detection

These two dimensions are designed to be conceptually orthogonal, capturing the "harmonicity" and "eventfulness" of soundscapes respectively.

### References

- **H Metric Theory**: Quinn, I. (2006). General equal-tempered harmony. _Perspectives of New Music_, 44(2), 114-158; Lewin, D. (2001). Special cases of the interval function between pitch-class sets X and Y. _Journal of Music Theory_, 45(1), 1-29.
- **Generalized F(N,b)**: Amiot, E. (2016). _Music Through Fourier Space_. Springer.
- **T Metric Theory**: Dixon, S. (2006). Onset Detection Revisited. _Proceedings of the 9th Int. Conference on Digital Audio Effects (DAFx-06)_.
- **PCEN**: Wang, Y., et al. (2017). Trainable frontend for robust and far-field keyword spotting. _ICASSP_.

---

## H Metric (Harmonic Topology)

### Mathematical Foundation

H metrics are based on **Fourier Balance** theory, representing pitch-class sets as complex vectors on the unit circle.

#### Fourier Balance Formula (Standard 12-TET)

Given a pitch-class set with weights $W = \{w_0, w_1, ..., w_{11}\}$ where $w_k \geq 0$, the Fourier coefficient for balance order $b \in \{1, 2, 3, 4, 5, 6\}$ is:

```
F(12, b) = |sum(k=0 to 11) w_k * exp(2*pi*i * k * b / 12)|
```

Expanded as scalar computation:

```
Re(F) = sum(k=0 to 11) w_k * cos(2*pi * k * b / 12)
Im(F) = sum(k=0 to 11) w_k * sin(2*pi * k * b / 12)
F(12, b) = sqrt(Re(F)^2 + Im(F)^2)
```

#### Key Balance Orders (12-TET)

| Order b | Name        | Musical Meaning                                            |
| ------- | ----------- | ---------------------------------------------------------- |
| 1       | Chromatic   | Global pitch offset, sensitive to semitone movement        |
| 2       | Tritone     | Sensitive to augmented 4th/diminished 5th                  |
| 3       | Major Third | Augmented triad detection                                  |
| 4       | Minor Third | Diminished chord detection, **high dissonance indicator**  |
| 5       | P4/P5       | Circle of fifths balance, **primary consonance indicator** |
| 6       | Whole Tone  | Whole-tone scale detection                                 |

### Normalization Methods

> [!IMPORTANT]
> **L2 normalization** is now the default, resolving the extreme drift issue caused by `norm="max"`.

| Method | Formula              | Characteristics                  |
| ------ | -------------------- | -------------------------------- |
| `l2`   | W / sqrt(sum(W^2))   | **Recommended default**, stable  |
| `max`  | W / max(W)           | Sensitive to single dominant bin |
| `sum`  | W / sum(W)           | Probability distribution form    |
| `none` | W (no normalization) | Preserves raw energy             |

### Implementation

**Source Code**:

- Analyzer: `tethys_system/analyzer/harmonic_topology_analyzer.py`
- Core Computation: `tethys_system/core/fourier_balance.py`
- PC-set Backend: `tethys_system/core/pcset_backend.py`
- Tuning Systems: `tethys_system/core/tuning_systems.py`

**Key Functions**:

```python
# tethys_system/core/fourier_balance.py

def scalar_forces(W: np.ndarray, balances: list = [1,2,3,4,5,6]) -> Dict[int, float]:
    """
    Compute Fourier Balance forces for 12-TET pitch-class weights.
    """

def scalar_forces_general(
    weights: np.ndarray, n_classes: int, balances: list,
    tuning_system: str = "equal_temperament", ...
) -> Dict[str, np.ndarray]:
    """
    Compute generalized F(N,b) forces for arbitrary N-TET systems.
    Output keys: 'F{N}_{b}' (e.g., 'F24_8', 'F12_5')
    """

def compute_h_metrics(forces_raw: Dict[int, float]) -> Dict[str, float]:
    """
    Derive paper-facing H metrics from raw Fourier forces (12-TET only).
    """

def compute_h_metrics_robust(
    pc_frames: np.ndarray, balances: list = [5, 4], stat: str = "median"
) -> Dict[str, float]:
    """
    Compute H metrics with robust aggregation.
    Supports: 'median', 'trimmed_mean', 'iqr', 'mad'
    """

def compute_reliability_metrics(
    spectral_flatness: float, topK_mass: float, thresholds: dict = None
) -> Tuple[str, bool]:
    """
    Quality gating based on spectral flatness and topK mass.
    Returns: (flag, is_reliable)
    """
```

---

## Generalized F(N,b) Framework

> [!IMPORTANT]
> Since v1.2.0, Tethys supports **generalized F(N,b)** for arbitrary chromatic universes beyond standard 12-TET, enabling microtonal and cross-cultural music research.

### Mathematical Generalization

For an N-tone equal temperament system with pitch-class weights $W = \{w_0, w_1, ..., w_{N-1}\}$:

```
F(N, b) = |sum(k=0 to N-1) w_k * exp(2*pi*i * k * b / N)|
```

Scalar decomposition:

```
X_b = sum(k=0 to N-1) w_k * sin(2*pi * k * b / N)
Y_b = sum(k=0 to N-1) w_k * cos(2*pi * k * b / N)
F(N, b) = sqrt(X_b^2 + Y_b^2)
```

**References**: Amiot, E. (2016). _Music Through Fourier Space_. Springer. Chapter 2-3.

### Configuration

```json
{
  "analyzer": {
    "harmonic_topology": {
      "n_pitch_classes": 24,
      "balances": [3, 5, 8, 10, 12],
      "tuning_system": "equal_temperament"
    }
  }
}
```

| Parameter         | Default  | Description                               |
| ----------------- | -------- | ----------------------------------------- |
| `n_pitch_classes` | `12`     | N in the N-TET system (12, 19, 24, 31...) |
| `balances`        | `[1..6]` | Balance orders to compute                 |

### Dynamic Output Column Naming

Output columns are automatically named based on N:

| Config               | Output Column Examples                     |
| -------------------- | ------------------------------------------ |
| `n_pitch_classes=12` | `F12_1`, `F12_5`, `F12_5_norm`, `F12_5_raw` |
| `n_pitch_classes=24` | `F24_3`, `F24_8`, `F24_10_norm`            |
| `n_pitch_classes=19` | `F19_1`, `F19_5`, `F19_9_norm`             |

### Conditional H-Metrics

> [!WARNING]
> CCI (Consonance Complexity Index) and SDI (Structural Dissonance Index) are **only computed when N=12**, because their music-theoretical definitions are specific to 12-TET balance orders b=5 (fifths) and b=4 (minor thirds).

| N     | Available Outputs                                |
| ----- | ------------------------------------------------ |
| 12    | F(12,b) raw + norm + CCI/SDI + THP/TMI + H_delta |
| != 12 | F(N,b) raw + norm only                           |

### Implementation

```python
# tethys_system/core/fourier_balance.py

def scalar_forces_general(
    weights: np.ndarray,
    n_classes: int,
    balances: list = [1, 2, 3, 4, 5, 6],
    tuning_system: str = "equal_temperament",
    ref_freq_hz: float = 440.0,
    norm: str = "l2",
    output_type: str = "raw",
    **kwargs
) -> Dict[str, np.ndarray]:
    """
    Compute generalized Fourier Balance forces for arbitrary N-TET systems.

    Reference:
      Amiot, E. (2016). Music Through Fourier Space. Springer.
      Quinn, I. (2006). PNM 44(2), 114-158.

    Math:
      F(N,b) = sqrt(X_b^2 + Y_b^2)
      X_b = sum_{k=0}^{N-1} w_k * sin(2*pi*k*b/N)
      Y_b = sum_{k=0}^{N-1} w_k * cos(2*pi*k*b/N)

    Parameters:
      weights: Pitch class weights array of length N.
      n_classes: Number of pitch classes (N).
      balances: List of balance orders (b) to compute.
      tuning_system: Tuning system name.
      norm: Normalization method ('l2', 'max', 'sum', 'none').
      output_type: 'raw' or 'normalized'.

    Returns:
      Dict mapping 'F{N}_{b}' to force values.
    """
```

### Verification

```python
# Verified: 12-TET backward compatibility
forces_12 = scalar_forces_general(w, n_classes=12, balances=[5])
# Output: {'F12_5': array([...])}  -- matches scalar_forces(w, [5])[5]

# Verified: 24-TET quarter-tone analysis
forces_24 = scalar_forces_general(w24, n_classes=24, balances=[8, 10])
# Output: {'F24_8': array([...]), 'F24_10': array([...])}
```

---

## Tuning Systems

> [!TIP]
> Alternative tuning systems affect how pitch classes are mapped from frequency space, enabling research on non-Western or historical temperaments.

### Supported Tuning Systems

| System             | Config Key            | Description                                       |
| ------------------ | --------------------- | ------------------------------------------------- |
| Equal Temperament  | `"equal_temperament"` | Standard 12-TET (default); f_k = f_ref \* 2^(k/N) |
| Just Intonation    | `"just_intonation"`   | Pure frequency ratios (3/2, 5/4, etc.)            |
| Pythagorean Tuning | `"pythagorean"`       | Based on stacked perfect fifths (3:2 ratio)       |

### Configuration

```json
{
  "analyzer": {
    "harmonic_topology": {
      "tuning_system": "just_intonation",
      "tuning_reference_hz": 440.0
    }
  }
}
```

### Implementation

```python
# tethys_system/core/tuning_systems.py

class TuningSystem(ABC):
    """Abstract base class for tuning systems."""
    def get_freq(self, pc: int) -> float: ...
    def get_pc(self, freq: float) -> int: ...

class EqualTemperament(TuningSystem):
    """Standard equal temperament: f_k = f_ref * 2^(k/N)"""

class JustIntonation(TuningSystem):
    """Pure frequency ratios based on integer ratios."""

class PythagoreanTuning(TuningSystem):
    """Stacked perfect fifths (ratio 3:2)."""
```

---

## THP/TMI Dual-Output Framework

> [!TIP]
> This framework was introduced based on the 2026-01 sensitivity analysis report to address noise vulnerability in the original H metrics.

### Framework Design

| Output             | Definition                              | Applicability               |
| ------------------ | --------------------------------------- | --------------------------- |
| `THP_score`        | Consonance metric when gating passes    | Valid only when RELIABLE    |
| `TMI_score`        | 1 - spectral_flatness                   | Interference/noise level    |
| `reliability_flag` | RELIABLE / UNRELIABLE / NOISE_DOMINATED | Result confidence indicator |

### Quality Gating Logic

```python
# Quality gating thresholds (configurable)
default_thresholds = {
    "spectral_flatness_max": 0.85,  # Above this = noise dominated
    "topK_mass_min": 0.5            # Below this = diffuse spectrum
}

# Gate evaluation
if spectral_flatness > spectral_flatness_max:
    flag = "NOISE_DOMINATED"
    THP_score = NaN  # Not applicable
elif topK_mass < topK_mass_min:
    flag = "UNRELIABLE"
    THP_score = NaN  # Unreliable
else:
    flag = "RELIABLE"
    THP_score = compute_h_metrics_robust(...)
```

### Output Fields

| Output Field         | Type   | Description                                 |
| -------------------- | ------ | ------------------------------------------- |
| `THP_score`          | float  | Tonal Harmony Potential; NaN = N/A          |
| `TMI_score`          | float  | Tonal Masking/Interference Index (0-1)      |
| `reliability_flag`   | string | Quality flag                                |
| `spectral_flatness`  | float  | Wiener spectral flatness (0=tonal, 1=noise) |
| `topK_mass`          | float  | Energy ratio of top K pitch classes         |
| `H_F5_robust_median` | float  | Fifth balance robust median                 |
| `H_F4_robust_median` | float  | Minor third balance robust median           |
| `H_delta_robust`     | float  | Robust consonance-dissonance difference     |

> [!WARNING]
> `THP_score` = NaN means "not applicable/unavailable", NOT "harmony = 0". Always check `reliability_flag` when interpreting results.

---

## T Metric (Temporal Event Structure)

### Mathematical Foundation

T metrics quantify **temporal event density** based on novelty detection and peak extraction.

#### Spectral Flux Novelty Function

```
Novelty(n) = sum(k=1 to K) max(0, log(1 + gamma*|X(k,n)|^2) - log(1 + gamma*|X(k,n-1)|^2))
```

Where:

- $X(k,n)$: STFT complex value at frame n, frequency bin k
- $\gamma$: Log compression parameter (default 10.0)
- Only positive differences are kept (half-wave rectification)

#### Peak Detection

Using `librosa.util.peak_pick`:

```
Peaks = {n : Novelty(n) > height AND is_local_max(Novelty, n, pre_max, post_max)}
```

Parameters:

- `height`: Peak height threshold (can be computed dynamically via mean/median/p75/MAD)
- `min_distance`: Minimum peak separation (seconds)
- `prominence`: (Optional) Peak prominence

#### T Metric Outputs

| Metric Name          | Formula                 | Description                                          |
| -------------------- | ----------------------- | ---------------------------------------------------- |
| `T_event_density`    | N_peaks / duration_sec  | **Primary T metric**: Event density (events/s)       |
| `T_peak_count`       | N_peaks                 | Total detected peak count                            |
| `T_novelty_mean`     | mean(Novelty)           | Novelty function mean (T_E continuous variant)       |
| `T_novelty_energy`   | sum(Novelty^2) / N      | Novelty energy (T_E2 continuous variant)             |
| `T_envelope_std`     | std(envelope)           | Hilbert envelope std (negative control)              |
| `T_envelope_cv`      | std / mean              | Envelope coefficient of variation (negative control) |
| `T_novelty_coverage` | fraction(Novelty > eps) | Novelty coverage ratio                               |

### Implementation

**Source Code**:

- Analyzer: `tethys_system/analyzer/eventfulness_analyzer.py`
- Core Computation: `tethys_system/core/temporal_event.py`
- PCEN Frontend: `tethys_system/core/pcen.py`

**Key Functions**:

```python
# tethys_system/core/temporal_event.py

def spectral_flux_novelty(y: np.ndarray, sr: int, params: NoveltyParams) -> Tuple[np.ndarray, float]:
    """
    Compute spectral flux novelty function.
    Uses librosa.onset.onset_strength as backend.
    """

def pick_peaks(novelty: np.ndarray, frame_rate: float, params: PeakPickingParams) -> np.ndarray:
    """
    Extract peaks from novelty function.
    Uses librosa.util.peak_pick as backend.
    """

def event_density(peaks: np.ndarray, duration_sec: float) -> float:
    """
    Compute event density (events/second).
    This is the PRIMARY T metric: T = N_events / duration
    """
```

### Height Calculation Methods

| Method   | Formula                          | Robustness                                 |
| -------- | -------------------------------- | ------------------------------------------ |
| `mean`   | mean(novelty) \* scale           | Symmetric, affected by outliers            |
| `median` | median(novelty) \* scale         | Robust, recommended for noisy environments |
| `p75`    | percentile(novelty, 75) \* scale | Conservative, reduces false positives      |
| `mad`    | median + 1.4826 _ MAD _ scale    | Most robust, recommended for outliers      |
| `fixed`  | User-specified fixed value       | Full control                               |

---

## PCEN Frontend for T Metrics

> [!TIP]
> Since v1.2.0, the eventfulness analyzer supports **Per-Channel Energy Normalization (PCEN)** as an alternative frontend to the default log-power spectrogram, providing improved robustness in varying recording conditions.

### What is PCEN?

PCEN (Per-Channel Energy Normalization) applies adaptive gain control per frequency channel before computing the novelty function. This makes the T metrics more robust to:

- Variations in recording gain/volume
- Background noise level changes
- Distance-dependent attenuation

### Mathematical Definition

```
PCEN(E, t, f) = (E(t,f) / (eps + M(t,f))^alpha + delta)^r - delta^r
```

Where:

- $E(t,f)$: Energy at time t, frequency f
- $M(t,f)$: Smoothed version of E via IIR filter with time constant $\tau$
- $\alpha$: Gain (AGC strength, default 0.98)
- $\delta$: Bias (additive offset, default 2.0)
- $r$: Power (compression exponent, default 0.5)

**Reference**: Wang, Y., et al. (2017). Trainable frontend for robust and far-field keyword spotting. _ICASSP_.

### Configuration

```json
{
  "analyzer": {
    "eventfulness": {
      "novelty": {
        "frontend": "pcen",
        "pcen": {
          "gain": 0.98,
          "bias": 2.0,
          "power": 0.5,
          "time_constant": 0.4,
          "eps": 1e-6
        }
      }
    }
  }
}
```

| Frontend | Description                                    |
| -------- | ---------------------------------------------- |
| `"log"`  | Log-power spectrogram (default fallback)       |
| `"pcen"` | Per-Channel Energy Normalization (recommended) |

| PCEN Parameter  | Default | Description                       |
| --------------- | ------- | --------------------------------- |
| `gain`          | `0.98`  | AGC gain factor                   |
| `bias`          | `2.0`   | Additive bias                     |
| `power`         | `0.5`   | Compression exponent              |
| `time_constant` | `0.4`   | Smoothing time constant (seconds) |
| `eps`           | `1e-6`  | Numerical stability epsilon       |

### Implementation

```python
# tethys_system/core/pcen.py

class PCEN:
    def __init__(self, gain=0.98, bias=2.0, power=0.5, time_constant=0.4, eps=1e-6):
        ...

    def __call__(self, S: np.ndarray) -> np.ndarray:
        """
        Apply PCEN to a spectrogram S.
        Args:
            S: Magnitude spectrogram. Shape (n_freq_bins, n_frames).
        Returns:
            PCEN-normalized spectrogram.
        """
```

---

## H-T Orthogonality Validation

### Design Constraints

H and T metrics are designed to be **conceptually orthogonal**:

- **H**: Describes **harmonic/spectral structure** of sound
- **T**: Describes **temporal event distribution** of sound

### Empirical Validation

Orthogonality is validated via `collinearity_audit.py`:

```python
from tethys_system.analysis.collinearity_audit import run_collinearity_audit

audit_results = run_collinearity_audit(
    df=analysis_results,
    h_col="F12_5_raw",
    t_col="T_event_density",
    control_cols=["duration_s"]
)
```

### Validation Criteria

| Metric        | Acceptable Range | Description                                        |
| ------------- | ---------------- | -------------------------------------------------- |
| \|r_raw\|     | < 0.5            | Raw Pearson correlation absolute value             |
| \|r_partial\| | < 0.3            | Partial correlation after controlling for duration |
| VIF           | < 5.0            | Variance Inflation Factor                          |

**Empirical Results (Jan 2026 Audit)**:

- Raw correlation: r = 0.377
- Partial correlation (controlling duration): r = 0.31
- Conclusion: **Partial independence, satisfies design constraints**

---

## Engineering Robustness

### Strict Baseline Mode

> [!CAUTION]
> Using dangerous parameter combinations will trigger `BaselineValidationError`.

```python
from tethys_system.utils.baseline_validator import BaselineValidator

validator = BaselineValidator()
validator.validate(config, mode="strict")  # mode: "strict" | "warn" | "off"
```

**Locked Parameters**:

| Parameter      | Forbidden Value | Reason                              |
| -------------- | --------------- | ----------------------------------- |
| `norm`         | `"max"`         | Extreme drift, documented in report |
| `chroma.power` | > 2.5           | Numerical instability               |
| `f_ref`        | (locked 440.0)  | Ensures comparability               |

To override, set `override_locked_params: true` in configuration.

### Environment Snapshot

```python
from tethys_system.utils.env_snapshot import save_environment_snapshot

save_environment_snapshot(output_dir)  # Creates run_env.json
```

Output example:

```json
{
  "python_version": "3.9.19",
  "os": "Windows-10-10.0.19045-SP0",
  "packages": {
    "librosa": "0.9.2",
    "numpy": "1.26.4",
    "scipy": "1.13.0",
    "torch": "2.0.0"
  },
  "timestamp": "2026-01-23T04:30:00+08:00"
}
```

### Regression Tests (Golden Set)

Test file: `tests/regression/test_regression_golden.py`

| Test Scenario        | Expected Behavior                          |
| -------------------- | ------------------------------------------ |
| Pure chord (C major) | flag = RELIABLE, THP has valid value       |
| Pure noise           | flag = NOISE_DOMINATED, THP = NaN          |
| Increasing noise     | spectral_flatness increases, TMI decreases |

---

## Configuration Reference

### H Metric Configuration (harmonic_topology)

```json
{
  "analyzer": {
    "harmonic_topology": {
      "enabled": true,
      "n_pitch_classes": 12,
      "tuning_system": "equal_temperament",
      "tuning_reference_hz": 440.0,
      "stft": {
        "n_fft": 4096,
        "hop_length": 2048,
        "window": "hann",
        "center": false
      },
      "pcset": {
        "f_ref": 440.0,
        "f_min": 55.0,
        "f_max": null,
        "rounding": "nearest"
      },
      "chroma": {
        "power": 2.0,
        "log_gamma": null
      },
      "aggregation": "frame_robust",
      "norm": "l2",
      "semitone_shift": 0,
      "h_delta_zscore": false,
      "trim_ratio": 0.1,
      "balances": [1, 2, 3, 4, 5, 6],
      "quality_gating": {
        "enabled": true,
        "spectral_flatness_threshold": 0.85,
        "topK_mass_threshold": 0.5,
        "topK": 3
      },
      "output": {
        "include_raw": true,
        "include_normalized": true,
        "include_h_metrics": true,
        "include_thp_tmi": true,
        "include_reliability_flag": true,
        "include_qc_metrics": true,
        "include_stability_metrics": true,
        "include_robust_stats": true
      }
    }
  }
}
```

### T Metric Configuration (eventfulness)

```json
{
  "analyzer": {
    "eventfulness": {
      "enabled": true,
      "novelty": {
        "frontend": "pcen",
        "stft": {
          "n_fft": 2048,
          "hop_length": 256,
          "window": "hann",
          "center": false
        },
        "pcen": {
          "gain": 0.98,
          "bias": 2.0,
          "power": 0.5,
          "time_constant": 0.4,
          "eps": 1e-6
        },
        "power": 2.0,
        "log_gamma": 10.0,
        "smooth_frames": 3,
        "normalize": true,
        "coverage_eps": 0.001
      },
      "peaks": {
        "height_method": "mean",
        "height_fixed": null,
        "height_scale": 1.0,
        "min_distance_sec": 0.1,
        "prominence": null
      }
    }
  }
}
```

### Parameter Sensitivity

Use `sensitivity_runner.py` for parameter sweeps:

```json
{
  "analysis": {
    "sensitivity": {
      "parameter_grid": {
        "harmonic_topology": {
          "stft.n_fft": [2048, 4096, 8192],
          "stft.hop_length": [1024, 2048, 4096],
          "chroma.power": [1.0, 2.0, 3.0],
          "norm": ["l2", "sum"],
          "aggregation": ["frame_robust", "frame_mean"],
          "n_pitch_classes": [12, 24]
        },
        "eventfulness": {
          "novelty.frontend": ["log", "pcen"],
          "peaks.height_method": ["mean", "median", "p75", "mad"],
          "peaks.height_scale": [0.5, 1.0, 1.5, 2.0],
          "peaks.min_distance_sec": [0.05, 0.1, 0.15, 0.2]
        }
      }
    }
  }
}
```
