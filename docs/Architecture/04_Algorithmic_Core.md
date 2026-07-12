# 4. Algorithmic Core

## 4.1 Unified Math Backend

To ensure consistency and performance, Tethys centralizes mathematical kernels in the `tethys_system.core` module. These kernels are stateless, vectorized, and heavily optimized using `numpy`.

### 4.1.1 Fourier Balance Kernel (`core/fourier_balance.py`)

This module implements the **Discrete Fourier Transform on Pitch-Class Space** (Quinn, 2006).

**Mathematical Formulation:**
For a pitch-class distribution $w = [w_0, ..., w_{11}]$ (derived from Chroma features), the $b$-th Fourier component $F_b$ is calculated as:

$$
X_b = \sum_{p=0}^{11} w_p \cdot \sin\left(\frac{\pi \cdot p \cdot b}{6}\right)
$$

$$
Y_b = \sum_{p=0}^{11} w_p \cdot \cos\left(\frac{\pi \cdot p \cdot b}{6}\right)
$$

$$
|F_b(w)| = \sqrt{X_b^2 + Y_b^2}
$$

- **Optimization**: Trigonometric matrices ($\sin, \cos$) are pre-computed and cached via `@lru_cache(maxsize=8)` to avoid redundant FLOPS during large-batch processing.
- **Vectorization**: The implementation accepts input tensors of shape $(12, T)$ allowing simultaneous calculation of all timeframes.

### 4.1.2 Temporal Event Kernel (`core/temporal_event.py`)

Implements "Eventfulness" based on spectral flux novelty.

**Process:**

1.  **Spectral Flux**: Calculates the positive first difference of the log-scaled spectrogram.
    $$SF(t) = \sum_{f} H( |X(t,f)| - |X(t-1,f)| )$$
    Where $H(x) = \frac{x + |x|}{2}$ (Half-wave rectification).
2.  **Peak Picking**: Adaptive thresholding identifies local maxima in the flux document.
    - `prominence`: Minimum vertical distance to contour.
    - `min_distance`: Temporal refractory period between events.

## 4.2 Feature Extraction Modules

### 4.2.1 Harmonic Topology Analyzer (`analyzer/harmonic_topology_analyzer.py`)

Wraps the Fourier Balance kernel to extract high-level "H-Metrics".

- **Input**: Audio Waveform.
- **Transform**: CQT (Constant-Q Transform) or STFT -> Chroma Vector -> Pitch Class Vector (12-D).
- **Aggregations**:
  - `global_sum`: Sums pitch energy across entire file, then computes forces (Static Topology).
  - `frame_mean`: Computes forces per frame, then averages (Dynamic Topology).
- **Outputs**:
  - `H_F5_norm` (Diatonicness/Consonance): Magnitude of the 5th Fourier component.
  - `H_F4_norm` (Octatonicness/Dissonance): Magnitude of the 4th Fourier component.
  - `H_delta_norm`: $H_{F5} - H_{F4}$ (Net Consonance).

### 4.2.2 Acoustic Analyzer (`analyzer/acoustic.py`)

A wrapper around the `scikit-maad` library for standard ecoacoustic indices.

- **Integration**: Direct calls to `maad.features.all_spectral_alpha_indices`.
- **Key Indices**:
  - **ACI (Acoustic Complexity Index)**: Variability of intensity.
  - **NDSI (Normalized Difference Soundscape Index)**: Ratio of biophony (2-8kHz) to anthrophony (1-2kHz).
  - **BioEnergy**: Energy in the biophonic band.

### 4.2.3 Audio Pre-processing

- **Denoising**: (Optional) Spectral subtraction capabilities are available via configuration but disabled by default to preserve raw signal integrity for H-metric analysis.
- **Resampling**: Enforced via `librosa.load` to ensure consistent FFT bin spacing across heterogeneous datasets.
