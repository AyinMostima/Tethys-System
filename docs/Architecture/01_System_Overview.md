# 1. System Overview

## 1.1 Abstract & Design Philosophy

The **Tethys Soundscape Analysis System** is a computational framework designed for the multi-dimensional analysis of acoustic environments (soundscapes). Its core architectural philosophy is **Orthogonal Feature Mining**, distinguishing between:

1.  **Harmonic Topology (H-Metrics):** Derived from Fourier Balance theory (Ian Quinn, 2006; Lewin, 2001), quantifying the "forces" of pitch-class distributions regardless of their specific timbral realization.
2.  **Temporal Eventfulness (T-Metrics):** Novelty-based event detection that quantifies the density/energy of acoustic events over time.
3.  **Ecoacoustic Indices:** Traditional spectral and temporal indices (ACI, NDSI, BioEnergy) via integration with established libraries (`scikit-maad`).

This separation allows for a rigorous, mathematically grounded deconstruction of soundscapes into constituent "ordered" (musical/harmonic) and "chaotic" (biophonic/anthrophonic noise) components.

## 1.2 Directory Structure & Module Taxonomy

The codebase is organized as a modular Python package (`tethys_system`), enforcing separation of concerns between orchestration, core computation, and analysis.

```mermaid
graph TD
    Root[tethys_system] --> Pipeline[pipeline/]
    Root --> Analyzer[analyzer/]
    Root --> Core[core/]
    Root --> Analysis[analysis/]
    Root --> Utils[utils/]
    Root --> Data[data/]

    Pipeline --> Orch[orchestrator.py: Batch Scheduling & Execution]

    Analyzer --> Base[base.py: Abstract Base Class]
    Analyzer --> H[harmonic_topology_analyzer.py: Fourier Balances]
    Analyzer --> T[eventfulness_analyzer.py: Temporal Density]
    Analyzer --> Acoustic[acoustic.py: MAAD Integration]
    Analyzer --> ML[birdnet.py / yamnet.py: ML Classifiers]

    Core --> FB[fourier_balance.py: Vectorized Force Kernel]
    Core --> PC[pcset_backend.py: STFT & Chroma Logic]
    Core --> TE[temporal_event.py: Peak Picking & Flux]

    Analysis --> Sens[sensitivity_runner.py: Robustness & Optimization]
    Analysis --> Unify[sensitivity_computer.py: Unified Metric Interface]

    Utils --> Check[checkpoint.py: ACID-like Persistence]
    Utils --> Conf[config.py: Configuration Management]
```

### Module Descriptions

- **`tethys_system.pipeline`**: Contains the `Orchestrator`, responsible for the "Map-Reduce" style processing of audio files. It manages job sequencing, error handling, and result aggregation.
- **`tethys_system.analyzer`**: Feature extraction modules. All analyzers inherit from `BaseAnalyzer` and encapsulate specific scientific domains (harmonic theory, signal processing, machine learning).
- **`tethys_system.core`**: Pure functions implementing mathematical kernels. These are stateless, vectorized sequences of operations (e.g., Fourier Force calculation) used by the Analyzers.
- **`tethys_system.analysis`**: Meta-analysis tools for validating system robustness (Sensitivity Analysis) and optimizing parameters (Bayesian search).
- **`tethys_system.utils`**: Infrastructure support, including thread-safe checkpointing, configuration loading, and standardized audio I/O.

## 1.3 Technology Stack & Dependencies

The system leverages a hierarchical stack of scientific computing libraries:

| Layer                | Library                | Purpose                                                          | Citation/Role           |
| :------------------- | :--------------------- | :--------------------------------------------------------------- | :---------------------- |
| **Orchestration**    | `joblib`               | Parallel processing for sensitivity analysis and caching.        | Efficiency              |
|                      | `filelock`             | Inter-process locking for safe checkpoint updates.               | Concurrency Safety      |
| **Math Backend**     | `numpy`                | Vectorized tensor operations (Audio buffers, STFT matrices).     | Core Calculation        |
|                      | `scipy`                | Signal processing primitives (filtering, windowing).             | Signal Processing       |
| **Audio Processing** | `librosa`              | Audio loading, resampling, and chroma feature extraction.        | Feature Extraction      |
|                      | `scikit-maad`          | Ecoacoustic indices (ACI, NDSI, etc.).                           | Domain Specific         |
|                      | `soundfile`            | Low-level audio I/O.                                             | I/O                     |
| **Machine Learning** | `torch` / `torchaudio` | Tensor backend for ML models (YAMNet, BirdNET).                  | Deep Learning           |
|                      | `birdnetlib`           | Wrapper for BirdNET avian classifier.                            | Species Classification  |
| **Optimization**     | `scikit-optimize`      | Bayesian optimization (Gaussian Processes) for parameter tuning. | Sensitivity Analysis    |
|                      | `SALib`                | Global sensitivity analysis (Sobol/Morris indices).              | Robustness Verification |
| **Data Handling**    | `pandas`               | Structured result storage and aggregation.                       | Dataframe Management    |
