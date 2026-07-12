# Tethys System - Technical Documentation for Academic Presentations

## Part 1: Technology Stack

| Category                      | Library               | Version | Role in Tethys                                                             |
| :---------------------------- | :-------------------- | :------ | :------------------------------------------------------------------------- |
| **Core Signal Processing**    |                       |         |                                                                            |
|                               | `librosa`             | 0.11.0  | Audio loading, resampling, STFT/CQT computation, chroma feature extraction |
|                               | `scipy`               | 1.13.1  | Digital filtering, signal windowing, spectral analysis primitives          |
|                               | `scikit-maad`         | 1.5.1   | Ecoacoustic indices (ACI, NDSI, BI, ADI) computation                       |
|                               | `soundfile`           | 0.13.1  | Low-level PCM audio I/O with format detection                              |
|                               | `resampy`             | 0.4.3   | High-quality Kaiser-windowed audio resampling                              |
| **Machine Learning & AI**     |                       |         |                                                                            |
|                               | `torch`               | 2.3.1   | GPU-accelerated tensor operations for ML models                            |
|                               | `torchaudio`          | 2.3.1   | Audio-specific neural network layers and transforms                        |
|                               | `birdnetlib`          | 0.18.0  | BirdNET v2.4 avian species classifier wrapper                              |
|                               | `torch_vggish_yamnet` | 0.2.1   | YAMNet audio event classifier (AudioSet ontology)                          |
| **Optimization & Statistics** |                       |         |                                                                            |
|                               | `scikit-optimize`     | >=0.9.0 | Gaussian Process-based Bayesian hyperparameter optimization                |
|                               | `SALib`               | >=1.4.7 | Sobol/Morris global sensitivity analysis indices                           |
|                               | `scikit-learn`        | 1.6.1   | StandardScaler, VIF calculation, cross-validation utilities                |
|                               | `numba`               | 0.60.0  | JIT compilation for numerically intensive loops                            |
| **Infrastructure & Data**     |                       |         |                                                                            |
|                               | `pandas`              | 2.3.1   | Tabular result aggregation, DataFrame I/O (Excel, Parquet)                 |
|                               | `joblib`              | 1.4.2   | Multi-process parallelization for sensitivity analysis                     |
|                               | `filelock`            | 3.18.0  | Cross-process file locking for checkpoint atomicity                        |
|                               | `numpy`               | 1.23.5  | Vectorized array operations (STFT matrices, force vectors)                 |

---

## Part 2: System Architecture Diagram (Mermaid)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#1a365d', 'primaryTextColor': '#fff', 'primaryBorderColor': '#2c5282', 'lineColor': '#4a5568', 'secondaryColor': '#2d3748', 'tertiaryColor': '#e2e8f0'}}}%%
flowchart TB
    subgraph Input["<b>Input Layer</b>"]
        direction LR
        Audio["Raw Audio Files<br/>(WAV/FLAC)"]
        Config["JSON Configuration"]
    end

    subgraph Orchestration["<b>Orchestration Layer</b>"]
        direction TB
        Orch["Orchestrator<br/><i>Batch Scheduling</i>"]
        Check["CheckpointManager<br/><i>Fault Tolerance</i>"]
        Meta["RunID + ConfigHash<br/><i>Traceability</i>"]
    end

    subgraph Core["<b>Core Signal Processing</b>"]
        direction TB
        STFT["STFT/CQT Engine<br/><i>librosa</i>"]
        Chroma["Chroma Backend<br/><i>Pitch-Class Vector</i>"]
        Novelty["Spectral Flux<br/><i>Event Detection</i>"]
    end

    subgraph Analyzers["<b>Feature Extraction Modules</b>"]
        direction TB
        H["H-Analyzer<br/><i>Fourier Balance</i>"]
        T["T-Analyzer<br/><i>Eventfulness</i>"]
        Eco["Ecoacoustic<br/><i>MAAD Indices</i>"]
        ML["ML Classifiers<br/><i>BirdNET/YAMNet</i>"]
    end

    subgraph Validation["<b>Validation Layer</b>"]
        direction TB
        Sens["SensitivityRunner<br/><i>Grid Search</i>"]
        Bayes["BayesianOptimizer<br/><i>skopt GP</i>"]
        GSA["Global SA<br/><i>Sobol/Morris</i>"]
    end

    subgraph Output["<b>Output Layer</b>"]
        direction LR
        Master["Master Results<br/>(Excel/Parquet)"]
        Report["Sensitivity Report<br/>(CSV/HTML)"]
    end

    Audio --> Orch
    Config --> Orch
    Orch --> Check
    Orch --> Meta
    Orch --> Core
    Core --> STFT
    STFT --> Chroma
    STFT --> Novelty
    Chroma --> H
    Novelty --> T
    STFT --> Eco
    STFT --> ML
    H --> Master
    T --> Master
    Eco --> Master
    ML --> Master
    Master --> Sens
    Sens --> Bayes
    Sens --> GSA
    Bayes --> Report
    GSA --> Report
```

---

## Part 3: Class Hierarchy Diagram (Mermaid)

```mermaid
%%{init: {'theme': 'neutral', 'themeVariables': { 'fontSize': '16px', 'fontFamily': 'arial', 'lineWidth': '2px', 'primaryColor': '#F0F8FF', 'primaryBorderColor': '#2c5282', 'primaryTextColor': '#000000', 'lineColor': '#000000'}}}%%
classDiagram
    class BaseAnalyzer {
        <<Abstract>>
        #audio_path: str
        #config: Dict
        +run()* DataFrame
    }

    class HarmonicTopologyAnalyzer {
        -params: HarmonicTopologyParams
        +run() DataFrame
    }

    class EventfulnessAnalyzer {
        -novelty_params: NoveltyParams
        -peak_params: PeakPickingParams
        +run() DataFrame
    }

    class AcousticAnalyzer {
        +run() DataFrame | Tuple
    }

    class BirdNetAnalyzer {
        -model: BirdNet
        +run() DataFrame
    }

    class CheckpointManager {
        -checkpoint_file: Path
        -batch_state: Dict
        -lock: FileLock
        +is_processed(file) bool
        +start_batch(id)
        +complete_batch(id)
    }

    class Orchestrator {
        -analyzers: List~BaseAnalyzer~
        -checkpoint: CheckpointManager
        +run()
    }

    BaseAnalyzer <|-- HarmonicTopologyAnalyzer
    BaseAnalyzer <|-- EventfulnessAnalyzer
    BaseAnalyzer <|-- AcousticAnalyzer
    BaseAnalyzer <|-- BirdNetAnalyzer
    Orchestrator --> CheckpointManager : uses
    Orchestrator --> BaseAnalyzer : instantiates
```

---

## Part 4: Validation Pipeline Flowchart (Mermaid)

```mermaid
%%{init: {'theme': 'neutral', 'themeVariables': { 'fontSize': '16px', 'fontFamily': 'arial', 'lineWidth': '2px', 'primaryColor': '#E0FFFF', 'secondaryColor': '#F5F5F5', 'primaryBorderColor': '#008080', 'primaryTextColor': '#000000', 'lineColor': '#000000'}}}%%
flowchart LR
    subgraph Phase1["<b>Phase 1: Subset Selection</b>"]
        Files["Audio Files<br/>(N=10000)"] --> Sample["Random Sample<br/>(n=200, seed=42)"]
    end

    subgraph Phase2["<b>Phase 2: Variant Generation</b>"]
        Sample --> Grid["Grid Search<br/><i>Cartesian Product</i>"]
        Sample --> Bayes["Bayesian Opt<br/><i>GP Surrogate</i>"]
    end

    subgraph Phase3["<b>Phase 3: Parallel Execution</b>"]
        Grid --> Joblib["Joblib Pool<br/><i>n_jobs=-1</i>"]
        Bayes --> Joblib
        Joblib --> Compute["UnifiedMetricsComputer"]
    end

    subgraph Phase4["<b>Phase 4: Robustness Scoring</b>"]
        Compute --> Corr["Pearson r<br/>vs BASELINE"]
        Compute --> MAD["MAD<br/>(Median Abs Dev)"]
        Corr --> Rating["Stability Rating<br/><i>Excellent/Good/Marginal/Poor</i>"]
        MAD --> Rating
    end

    Rating --> Report["Final Report<br/>(sensitivity_summary.csv)"]
```
