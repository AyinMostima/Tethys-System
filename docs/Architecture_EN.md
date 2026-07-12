# System Architecture Documentation

## Table of Contents

1. [Project Overview](#project-overview)
2. [Technology Stack](#technology-stack)
3. [Directory Structure](#directory-structure)
4. [Core Modules — tethys_system](#core-modules--tethys_system)
5. [REST / WebSocket API — tethys_api](#rest--websocket-api--tethys_api)
6. [Desktop Frontend — tethys_desktop](#desktop-frontend--tethys_desktop)
7. [Data Flow Architecture](#data-flow-architecture)
8. [Checkpoint System](#checkpoint-system)
9. [Design Patterns](#design-patterns)
10. [Test Suite Map](#test-suite-map)
11. [Extension Development](#extension-development)

---

## Project Overview

**Tethys** is a professional-grade soundscape analysis system designed for ecoacoustics and soundscape ecology research. It integrates advanced acoustic indices, machine learning classification, harmonic-temporal analysis, micro-tonal / alternative tuning support, segmented interval metrics, and comprehensive sensitivity testing into a unified platform.

### Core Features

- **Multi-dimensional Analysis** — Integrated acoustic indices, MIR features, H-T metrics, ML classifiers
- **Generalized Fourier Balance** — F(N, b) for arbitrary chromatic universes (12-TET, 24-TET, Just Intonation, Pythagorean)
- **Quality Gating** — THP/TMI dual-output with spectral flatness and top-K mass gating
- **Batch Processing** — Large-scale audio file processing with checkpointing and resumable runs
- **Segmented Metrics** — One-pass full-record + per-segment payloads with configurable segmentation
- **Sensitivity Analysis** — Grid, Bayesian (Optuna), Morris, Sobol, and ML-based sensitivity methods
- **Collinearity Audit** — H-T orthogonality validation with partial correlation and VIF
- **Reproducibility** — Run IDs, config hashes, code versions, environment snapshots
- **Desktop GUI** — Vue 3 + pywebview desktop application with real-time WebSocket progress
- **REST API** — FastAPI backend with project/site management, batch analysis, and config services

---

## Technology Stack

| Layer       | Technology                                |
| ----------- | ----------------------------------------- |
| Language    | Python 3.9+                               |
| Audio       | librosa, soundfile                        |
| Acoustic    | scikit-maad (MAAD indices)                |
| ML Models   | TFLite (BirdNET, YAMNet)                  |
| Data        | pandas, numpy, openpyxl                   |
| Sensitivity | SALib (Sobol/Morris), Optuna (Bayesian)   |
| Backend API | FastAPI, Uvicorn, WebSocket               |
| Frontend    | Vue 3, TypeScript, Vite, Pinia, pywebview |
| Testing     | pytest, pytest-cov                        |
| Build       | setuptools (editable install), npm        |

---

## Directory Structure

```
tethys-dynamics/
├── tethys_system/                     # Core Python package (installable)
│   ├── __init__.py
│   ├── __main__.py                    # CLI entry (run / sensitivity)
│   ├── analyzer/                      # Analyzer modules
│   │   ├── base.py                   # BaseAnalyzer abstract class
│   │   ├── acoustic.py              # MAAD acoustic indices (ACI, NDSI, ADI, ...)
│   │   ├── birdnet.py               # BirdNET bird species recognition
│   │   ├── yamnet.py                # YAMNet 521-class audio classification
│   │   ├── chord.py                 # HMM chord recognition
│   │   ├── tempo.py                 # Tempogram and rhythm features
│   │   ├── musical.py               # Music Information Retrieval features
│   │   ├── dissonance.py            # Plomp-Levelt dissonance analysis
│   │   ├── tonnetz.py               # Neo-Riemannian Tonnetz analysis
│   │   ├── harmonic_topology_analyzer.py  # H metrics (Fourier Balance)
│   │   ├── eventfulness_analyzer.py       # T metrics (event density)
│   │   ├── fourier_balance.py       # Standalone Fourier Balance analyzer
│   │   ├── segmented.py            # Segmented interval analyzer
│   │   └── __init__.py
│   ├── core/                          # Reusable computation backends
│   │   ├── fourier_balance.py       # Lewin-Quinn F(N,b) scalar forces
│   │   ├── temporal_event.py        # Spectral flux novelty, peak detection
│   │   ├── chroma_backend.py        # Unified chroma computation (librosa)
│   │   ├── pcset_backend.py         # STFT -> pitch-class set conversion
│   │   ├── hmm_utils.py            # Viterbi HMM decoding
│   │   ├── pcen.py                  # Per-Channel Energy Normalization
│   │   ├── tuning_systems.py        # Alternative tuning (Equal/Just/Pythagorean)
│   │   ├── denoise.py               # (Disabled v1.0.3) Spectral subtraction
│   │   └── __init__.py
│   ├── constants/                     # Constant definitions (SSOT)
│   │   ├── fourier_balances.py      # FourierBalanceMeta, b=1..6 metadata
│   │   └── __init__.py
│   ├── analysis/                      # Sensitivity and statistical analysis
│   │   ├── sensitivity_runner.py    # Grid/Bayesian sensitivity orchestration
│   │   ├── global_sensitivity.py    # Sobol / Morris global sensitivity
│   │   ├── bayesian_sensitivity.py  # Optuna-based Bayesian optimization
│   │   ├── ml_sensitivity.py        # ML-based sensitivity analysis
│   │   ├── sensitivity_computer.py  # Core sensitivity computation
│   │   ├── sensitivity_validator.py # Sensitivity result validation
│   │   ├── sensitivity_rating.py    # Stability rating engine
│   │   ├── sensitivity_viz.py       # Sensitivity visualization
│   │   ├── sensitivity_report.py    # Publication-grade report generation
│   │   ├── sensitivity_dashboard.py # Interactive dashboard (matplotlib)
│   │   ├── collinearity_audit.py    # H-T orthogonality, VIF, partial correlation
│   │   ├── index_registry.py        # Acoustic index category registry
│   │   ├── parameter_registry.py    # Parameter specification registry
│   │   ├── time_series_utils.py     # Time series analysis utilities
│   │   └── __init__.py
│   ├── pipeline/                      # Batch processing orchestration
│   │   ├── orchestrator.py          # Main Orchestrator class (1400+ lines)
│   │   └── __init__.py
│   ├── postprocess/                   # Post-processing helpers
│   │   ├── segment_background_bird.py  # BirdNET-driven temporal segmentation
│   │   └── __init__.py
│   └── utils/                         # Shared utilities
│       ├── config.py                # ConfigManager (singleton), get_config, set_config_path
│       ├── config_schema.py         # Typed config dataclasses (TethysConfig, 24 classes)
│       ├── config_validate.py       # Config validation and auto-migration
│       ├── checkpoint.py            # CheckpointManager, SensitivityCheckpointManager
│       ├── audio.py                 # load_audio (normalize flag, optional denoising)
│       ├── analyzer_runner.py       # AnalyzerRunner, ANALYZER_MAP, run_single_analyzer
│       ├── aggregator.py            # Aggregator, ResultAggregator
│       ├── merger.py                # Merger (batch -> master results)
│       ├── baseline_validator.py    # Strict baseline validation (dangerous params)
│       ├── env_snapshot.py          # Python/OS/dependency version capture
│       ├── repro.py                 # Global seed and reproducibility
│       ├── run_meta.py              # Run ID, config hash, code version
│       ├── traceability.py          # Traceability metadata for DataFrames
│       ├── logger.py                # Centralized logging (setup_logger)
│       ├── data_parser.py           # Data parsing utilities
│       ├── downloader.py            # Xeno-Canto download utility (download_xc_data)
│       ├── fourier_analysis.py      # Fourier analysis visualization helpers
│       ├── tonnetz_visualization.py # Tonnetz visualization helpers
│       ├── visualization.py         # General visualization (tempogram, PLP)
│       └── __init__.py
├── tethys_api/                        # FastAPI backend
│   ├── main.py                      # App factory, Uvicorn entry point
│   ├── __main__.py                  # python -m tethys_api
│   ├── models/                      # Pydantic data models
│   │   ├── job.py                   # Job model
│   │   ├── project.py               # Project model
│   │   └── site.py                  # Site model
│   ├── routers/                     # API route handlers
│   │   ├── analysis.py              # /api/analysis endpoints
│   │   ├── batch.py                 # /api/batch endpoints
│   │   ├── config.py                # /api/config endpoints
│   │   ├── filesystem.py            # /api/filesystem endpoints
│   │   ├── preview.py               # /api/preview endpoints
│   │   ├── projects.py              # /api/projects endpoints
│   │   ├── sites.py                 # /api/sites endpoints
│   │   └── system.py                # /api/system endpoints
│   ├── services/                    # Business logic layer
│   │   ├── config_service.py        # Config read/write/merge
│   │   ├── orchestrator_service.py  # Orchestrator lifecycle management
│   │   ├── preset_service.py        # Preset config discovery
│   │   ├── project_service.py       # Project CRUD operations
│   │   └── websocket_manager.py     # WebSocket broadcast manager
│   └── scripts/
│       └── migrate_sites.py         # Site data migration utility
├── tethys_desktop/                    # Vue 3 desktop UI
│   ├── app/                         # Vue application source
│   ├── resources/                   # Icons, assets
│   └── prototype/                   # UI prototypes
├── tests/                             # pytest test suite (41 files)
│   ├── conftest.py                  # Shared fixtures
│   ├── analyzer/                    # Analyzer unit tests (12 files)
│   ├── core/                        # Core computation tests (7 files)
│   ├── analysis/                    # Sensitivity analysis tests (4 files)
│   ├── pipeline/                    # Pipeline tests (3 files)
│   ├── postprocess/                 # Post-processing tests (1 file)
│   ├── regression/                  # Golden-set regression tests (1 file)
│   └── utils/                       # Utility tests (6 files)
├── examples/                          # Demo scripts and sample data
│   ├── config.json                  # Reference configuration
│   ├── config_segmented.json        # Segmented analysis example
│   ├── data/                        # Sample .wav files
│   └── *.py                         # 20 runnable demo scripts
├── defaultconfig/                     # 14 research-ready preset configurations
│   ├── soundscape_research.json     # General soundscape research
│   ├── bird_diversity.json          # Bird diversity monitoring
│   ├── ht_validation.json           # H-T metric validation
│   ├── sensitivity_analysis.json    # Parameter sensitivity study
│   ├── full_features.json           # All analyzers enabled
│   ├── minimal_fast.json            # Fast preliminary analysis
│   ├── quick_scan.json              # Quick scan (minimal output)
│   ├── audio_research.json          # Audio research profile
│   ├── publication_ready.json       # Publication-ready output
│   ├── experimental_research.json   # Experimental research
│   ├── harmonic_niche_research.json # Harmonic niche partitioning research
│   ├── harmonic_niche_config.json   # Harmonic niche config (AAH study)
│   ├── segmented_chord_template.json # Segmented chord fingerprint
│   └── README.md                    # Preset usage guide
├── docs/                              # Project documentation
├── tools/                             # Auxiliary tools
│   └── export_params_table_s0.py    # Table S0 parameter export
├── scripts/                           # Helper scripts
├── launcher.py                        # Desktop app launcher (pywebview)
├── tethys.bat                         # Windows launch script
├── setup.bat                          # Windows interactive installer
├── setup.sh                           # Linux installer
├── setup.py                           # Packaging metadata (setuptools)
├── build.py                           # Build automation
├── requirements.txt                   # Python dependencies
├── requirements-desktop.txt           # Desktop-only dependencies
├── pytest.ini                         # Test configuration
└── README.md                          # Project readme
```

---

## Core Modules — tethys_system

### 1. Analyzer Modules (`tethys_system/analyzer/`)

All analyzers inherit from `BaseAnalyzer`:

```python
class BaseAnalyzer(ABC):
    def __init__(self, audio_path: str, config: Any):
        self.audio_path = audio_path
        self.config = config

    @abstractmethod
    def run(self) -> pd.DataFrame:
        """Execute analysis, return DataFrame."""
        pass
```

#### Analyzer Inventory

| Analyzer                   | Config Key          | Output Type     | Description                                                |
| -------------------------- | ------------------- | --------------- | ---------------------------------------------------------- |
| `AcousticAnalyzer`         | `acoustic`          | DataFrame/Tuple | MAAD acoustic indices (ACI, NDSI, ADI, Hf, Ht, LEQf, etc.) |
| `BirdNetAnalyzer`          | `birdnet`           | DataFrame       | BirdNET bird species recognition (3000+ species)           |
| `YamNetAnalyzer`           | `yamnet`            | DataFrame       | YAMNet 521-class AudioSet sound classification             |
| `ChordAnalyzer`            | `chord`             | DataFrame       | HMM chord recognition with Viterbi smoothing               |
| `TempoAnalyzer`            | `tempo`             | DataFrame       | Tempogram, PLP, and rhythm features                        |
| `MusicalAnalyzer`          | `musical`           | DataFrame       | Key detection, onset statistics, MIR features              |
| `DissonanceAnalyzer`       | `dissonance`        | DataFrame       | Plomp-Levelt sensory dissonance                            |
| `TonnetzAnalyzer`          | `tonnetz`           | DataFrame       | Neo-Riemannian Tonnetz space features                      |
| `HarmonicTopologyAnalyzer` | `harmonic_topology` | DataFrame       | H metrics (Fourier Balance F(N,b), THP/TMI)                |
| `EventfulnessAnalyzer`     | `eventfulness`      | DataFrame       | T metrics (event density, novelty energy)                  |
| `FourierBalanceAnalyzer`   | (standalone)        | DataFrame       | Standalone Fourier Balance analysis utility                |
| `SegmentedAnalyzer`        | `segmented`         | DataFrame       | Full-record + per-segment interval metrics                 |

#### Key Dataclasses

| Dataclass                | Module                          | Purpose                                     |
| ------------------------ | ------------------------------- | ------------------------------------------- |
| `QualityGatingParams`    | `harmonic_topology_analyzer.py` | Spectral flatness and top-K mass thresholds |
| `HarmonicTopologyParams` | `harmonic_topology_analyzer.py` | Complete H-metric parameter set             |
| `EventfulnessParams`     | `eventfulness_analyzer.py`      | Novelty and peak-picking parameters         |

### 2. Core Computation Modules (`tethys_system/core/`)

Low-level computation logic called by analyzers. These modules are library-independent and unit-testable.

| Module               | Key Functions                                                                                                                                                                                               | Description                                                           |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| `fourier_balance.py` | `scalar_forces()`, `scalar_forces_general()`, `scalar_forces_general_time_series()`, `compute_h_metrics()`, `compute_h_metrics_robust()`, `compute_reliability_metrics()`, `normalize_by_theoretical_max()` | Lewin-Quinn F(N,b) force computation; generalized for arbitrary N-TET |
| `temporal_event.py`  | `spectral_flux_novelty()`, `pick_peaks()`, `event_density()`, `novelty_energy()`, `envelope_features()`                                                                                                     | Spectral flux onset / novelty detection                               |
| `chroma_backend.py`  | `compute_chroma_unified()`                                                                                                                                                                                  | Unified chroma computation via librosa                                |
| `pcset_backend.py`   | `stft_power()`, `normalize_pc_vector()`                                                                                                                                                                     | STFT power spectrogram, PC-set aggregation                            |
| `hmm_utils.py`       | `viterbi_decode()`, `softmax_stable()`                                                                                                                                                                      | Viterbi HMM decoding, numerically stable softmax                      |
| `pcen.py`            | `apply_pcen()`                                                                                                                                                                                              | Per-Channel Energy Normalization (PCEN)                               |
| `tuning_systems.py`  | `TuningSystem`, `EqualTemperament`, `JustIntonation`, `PythagoreanTuning`, `get_tuning_system()`, `list_tuning_systems()`                                                                                   | Alternative tuning system support                                     |
| `denoise.py`         | (disabled)                                                                                                                                                                                                  | Spectral subtraction (disabled in v1.0.3)                             |

#### Generalized F(N,b) Architecture

The Fourier Balance engine supports arbitrary chromatic universes:

```
scalar_forces(pc_vector_12)          # Classic 12-TET F(12,b)
scalar_forces_general(pc_vector_N, N) # Generalized F(N,b) for any N
scalar_forces_general_time_series(chroma_matrix, N, balances) # Frame-by-frame
```

- `N=12` (default): Standard 12-TET; CCI/SDI/H_delta metrics enabled
- `N=24`: Quarter-tone system; only raw/normalized forces output
- Tuning systems: `equal_temperament`, `just_intonation`, `pythagorean`

### 3. Constants (`tethys_system/constants/`)

| Module                | Key Exports                                                                               | Description                                                                    |
| --------------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `fourier_balances.py` | `FourierBalanceMeta`, `FOURIER_BALANCES`, `PRIMARY_CONSONANCE_B=5`, `HIGH_DISSONANCE_B=4` | Single Source of Truth for b=1..6 metadata, theoretical maxima, prototype sets |

### 4. Sensitivity Analysis Modules (`tethys_system/analysis/`)

Multi-layered sensitivity analysis architecture:

```
                    ┌──────────────────────────────────┐
                    │  sensitivity_runner.py             │
                    │  (Grid / Bayesian / T-threshold)   │
                    └──────────┬───────────┬────────────┘
                               │           │
                    ┌──────────▼──┐  ┌─────▼──────────┐
                    │  Global SA   │  │  Collinearity  │
                    │ Sobol/Morris │  │  H-T Audit     │
                    └──────────┬──┘  └─────┬──────────┘
                               │           │
              ┌────────────────▼───────────▼──────────────┐
              │  Support Layer                             │
              │  index_registry, parameter_registry,       │
              │  sensitivity_computer, sensitivity_rating,  │
              │  sensitivity_validator, ml_sensitivity,      │
              │  time_series_utils                           │
              └────────────────┬──────────────────────────┘
                               │
              ┌────────────────▼──────────────────────────┐
              │  Output Layer                              │
              │  sensitivity_viz, sensitivity_report,       │
              │  sensitivity_dashboard                      │
              └───────────────────────────────────────────┘
```

| Module                     | Key Exports                                                                                                                                                             | Description                                             |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| `sensitivity_runner.py`    | `run_sensitivity()`, `run_t_threshold_scan()`, `run_t_threshold_scan_from_config()`, `flatten_parameter_grid()`, `generate_variants()`, `compute_metrics_for_variant()` | Top-level sensitivity orchestration                     |
| `global_sensitivity.py`    | Sobol / Morris methods                                                                                                                                                  | Global sensitivity indices (SALib)                      |
| `bayesian_sensitivity.py`  | Optuna-based optimization                                                                                                                                               | Bayesian parameter optimization                         |
| `ml_sensitivity.py`        | ML-based sensitivity methods                                                                                                                                            | Machine learning sensitivity analysis                   |
| `sensitivity_computer.py`  | Core computation engine                                                                                                                                                 | Metric computation for parameter variants               |
| `sensitivity_validator.py` | Result validation                                                                                                                                                       | Validates sensitivity analysis outputs                  |
| `sensitivity_rating.py`    | Stability rating                                                                                                                                                        | Rates parameter stability levels                        |
| `collinearity_audit.py`    | `compute_ht_correlation()`, `_partial_correlation()`, `_compute_vif()`, `ht_cross_validation()`, `plot_ht_scatter()`, `generate_collinearity_report()`                  | H-T orthogonality audit via VIF and partial correlation |
| `index_registry.py`        | `INDEX_CATEGORIES`, `get_all_indices()`, `get_indices_by_category()`, `filter_dataframe_columns()`                                                                      | Acoustic index metadata catalog                         |
| `parameter_registry.py`    | `PARAMETER_REGISTRY`, `ParameterSpec`, `get_parameter_spec()`, `validate_parameter_value()`                                                                             | Parameter specification and validation                  |
| `sensitivity_viz.py`       | Visualization functions                                                                                                                                                 | Sensitivity result plotting                             |
| `sensitivity_report.py`    | Report generation                                                                                                                                                       | Publication-grade sensitivity reports                   |
| `sensitivity_dashboard.py` | `SensitivityDashboard`, `generate_sensitivity_dashboard()`                                                                                                              | Interactive matplotlib dashboard                        |
| `time_series_utils.py`     | Time series helpers                                                                                                                                                     | Temporal analysis utilities                             |

### 5. Pipeline Module (`tethys_system/pipeline/`)

The `Orchestrator` class (1400+ lines) handles complete batch processing:

```python
class Orchestrator:
    def __init__(self, input_dir, output_dir, checkpoint_path=None):
        # Initializes config, checkpoint managers, analyzer list, run metadata
        ...

    def run(self) -> pd.DataFrame:
        """
        Full pipeline execution:
        1. Scan audio files in input_dir
        2. Filter already-processed files via checkpoint
        3. Process in batches (_process_batch -> _process_file)
        4. Save intermediate results (batch_N_results.pkl/xlsx)
        5. Aggregate final results -> master_analysis_results.xlsx/.pkl
        """
```

Key methods:

| Method                             | Description                                  |
| ---------------------------------- | -------------------------------------------- |
| `run()`                            | Full pipeline execution                      |
| `_get_enabled_analyzers()`         | Config-driven analyzer instantiation         |
| `_process_file()`                  | Single file -> all enabled analyzers         |
| `_process_batch()`                 | Batch of files -> intermediate results       |
| `_aggregate_results()`             | Merge all batches -> master DataFrame        |
| `_export_dataframe_xlsx_full()`    | Multi-sheet Excel export with segmented data |
| `_merge_batch_excels_to_master()`  | Merge batch Excel files into master workbook |
| `_validate_checkpoint_integrity()` | Cross-validate checkpoint vs. actual files   |
| `get_run_info()`                   | Return run_id, config_hash, code_version     |

Output directory structure:

```
output/
└── <project>/<site>/runs/<timestamp>/
    ├── intermediate/
    │   ├── batch_1_results.pkl
    │   ├── batch_2_results.pkl
    │   └── ...
    ├── master_analysis_results.xlsx   # Multi-sheet workbook
    ├── master_analysis_results.pkl    # Pickle (when batch_output_format=pkl)
    ├── tethys_checkpoint.json
    ├── tethys_batch_state.json
    ├── run_env.json                   # Environment snapshot
    └── config_archive/
        └── config_used.json           # Archived configuration
```

### 6. Post-processing (`tethys_system/postprocess/`)

| Module                       | Description                                                                                 |
| ---------------------------- | ------------------------------------------------------------------------------------------- |
| `segment_background_bird.py` | BirdNET-driven temporal segmentation backend; generates intervals for the SegmentedAnalyzer |

### 7. Utility Modules (`tethys_system/utils/`)

| Module                     | Key Exports                                                                                                                                            | Description                                              |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------- |
| `config.py`                | `ConfigManager` (singleton), `get_config()`, `set_config_path()`, `ConfigBuilder`, `create_config_preset()`                                            | Configuration loading, management, and presets           |
| `config_schema.py`         | `TethysConfig`, `InputConfig`, `GlobalConfig`, `AnalyzerConfig`, `STFTConfig`, `ChromaConfig`, `HMMConfig`, `SensitivityConfig`, + 16 more dataclasses | Typed configuration schema (24 dataclasses total)        |
| `config_validate.py`       | `validate_config()`                                                                                                                                    | Config validation and auto-migration                     |
| `checkpoint.py`            | `CheckpointManager`, `SensitivityCheckpointManager`                                                                                                    | Checkpoint state persistence and recovery                |
| `audio.py`                 | `load_audio()`                                                                                                                                         | Audio loading with optional denoising and normalize flag |
| `analyzer_runner.py`       | `AnalyzerRunner`, `ANALYZER_MAP`, `run_single_analyzer()`                                                                                              | Single-file analyzer execution utility                   |
| `aggregator.py`            | `Aggregator`, `ResultAggregator`                                                                                                                       | Result aggregation across analyzers                      |
| `merger.py`                | `Merger`                                                                                                                                               | Merge batch results into master DataFrame                |
| `baseline_validator.py`    | Baseline parameter validation                                                                                                                          | Strict mode: blocks dangerous parameters                 |
| `env_snapshot.py`          | Environment capture                                                                                                                                    | Python version, OS, dependency versions -> JSON          |
| `repro.py`                 | Reproducibility seed                                                                                                                                   | Global seed setting for cross-run consistency            |
| `run_meta.py`              | Run metadata                                                                                                                                           | Generate run_id, config_hash, code_version               |
| `traceability.py`          | `get_traceability_metadata()`, `add_traceability_to_df()`, `compute_config_hash()`, `get_code_version()`                                               | Add run traceability columns to DataFrames               |
| `logger.py`                | `setup_logger()`, `logger`                                                                                                                             | Centralized logging configuration                        |
| `data_parser.py`           | Data parsing                                                                                                                                           | General data parsing utilities                           |
| `downloader.py`            | `download_xc_data()`                                                                                                                                   | Xeno-Canto audio data download                           |
| `fourier_analysis.py`      | Fourier analysis helpers                                                                                                                               | Fourier analysis visualization                           |
| `tonnetz_visualization.py` | Tonnetz visualization                                                                                                                                  | Tonnetz space plotting                                   |
| `visualization.py`         | `plot_tempogram_and_novelty()`, `plot_plp_analysis()`                                                                                                  | General audio visualization                              |

---

## REST / WebSocket API — tethys_api

The `tethys_api/` package provides a FastAPI backend for the desktop application.

### Architecture

```
tethys_api/
├── main.py                    # FastAPI app factory, CORS, startup/shutdown
├── models/                    # Pydantic request/response models
│   ├── job.py                 # Analysis job model
│   ├── project.py             # Project model
│   └── site.py                # Site model
├── routers/                   # API endpoint definitions
│   ├── analysis.py            # POST /api/analysis — run analysis
│   ├── batch.py               # POST /api/batch — batch operations
│   ├── config.py              # GET/POST /api/config — config CRUD
│   ├── filesystem.py          # GET /api/filesystem — file browsing
│   ├── preview.py             # GET /api/preview — audio preview
│   ├── projects.py            # CRUD /api/projects
│   ├── sites.py               # CRUD /api/sites
│   └── system.py              # GET /api/system — health / version
└── services/                  # Business logic
    ├── config_service.py      # Config read/write/merge
    ├── orchestrator_service.py # Orchestrator lifecycle (start/stop/status)
    ├── preset_service.py      # Discover defaultconfig/ presets
    ├── project_service.py     # Project persistence
    └── websocket_manager.py   # WebSocket progress broadcast
```

### Key API Endpoints

| Method | Path              | Description                       |
| ------ | ----------------- | --------------------------------- |
| POST   | `/api/analysis`   | Start analysis on audio directory |
| POST   | `/api/batch`      | Batch processing operations       |
| GET    | `/api/config`     | Get current configuration         |
| POST   | `/api/config`     | Update configuration              |
| GET    | `/api/filesystem` | Browse local filesystem           |
| GET    | `/api/preview`    | Preview audio file metadata       |
| CRUD   | `/api/projects`   | Project management                |
| CRUD   | `/api/sites`      | Site management within projects   |
| GET    | `/api/system`     | Health check, version info        |
| WS     | `/ws`             | WebSocket for real-time progress  |

---

## Desktop Frontend — tethys_desktop

| Item          | Detail                                  |
| ------------- | --------------------------------------- |
| Framework     | Vue 3 + TypeScript + Vite               |
| State         | Pinia stores                            |
| UI Components | Custom Vue components                   |
| Window        | pywebview native window                 |
| Entry         | `launcher.py` -> API + Frontend servers |

---

## Data Flow Architecture

```mermaid
graph TD
    A[Audio Files] --> B[Audio Loader<br>utils/audio.py]
    B --> C{Denoising?}
    C -->|disabled| D[Raw Audio + SR]
    C -->|enabled| E["RuntimeError (v1.0.3)"]
    D --> F[Orchestrator<br>pipeline/orchestrator.py]

    F --> G1[AcousticAnalyzer]
    F --> G2[ChordAnalyzer]
    F --> G3[HarmonicTopologyAnalyzer]
    F --> G4[EventfulnessAnalyzer]
    F --> G5[BirdNetAnalyzer]
    F --> G6[YamNetAnalyzer]
    F --> G7[SegmentedAnalyzer]
    F --> G8[Other Analyzers...]

    G3 --> H1[core/fourier_balance.py<br>F_N_b scalar forces]
    G3 --> H2[core/tuning_systems.py<br>Equal/Just/Pythagorean]
    G3 --> H3[core/chroma_backend.py]
    G4 --> H4[core/temporal_event.py<br>novelty + peaks]
    G2 --> H5[core/hmm_utils.py<br>Viterbi HMM]
    G7 --> H6[postprocess/segment_background_bird.py]

    G1 --> I[Result Aggregator<br>utils/aggregator.py]
    G2 --> I
    G3 --> I
    G4 --> I
    G5 --> I
    G6 --> I
    G7 --> I
    G8 --> I

    I --> J[Batch Manager]
    J --> K[Checkpoint Manager<br>utils/checkpoint.py]
    K --> L[Intermediate Results<br>batch_N_results.pkl/xlsx]

    L --> M[Merger<br>utils/merger.py]
    M --> N[master_analysis_results.xlsx<br>Multi-sheet workbook]
```

---

## Checkpoint System

### Checkpoint File Schema

```json
{
  "version": 2,
  "processed_files": ["site1/file1.wav", "site1/file2.wav"],
  "batch_state": {
    "last_batch_num": 3,
    "batch_files": {
      "1": ["file1.wav", "file2.wav"],
      "2": ["file3.wav", "file4.wav"]
    },
    "completed_batches": [1, 2]
  }
}
```

### Checkpoint Files

| File                       | Purpose                                         |
| -------------------------- | ----------------------------------------------- |
| `tethys_checkpoint.json`   | Main checkpoint (processed files + batch state) |
| `tethys_batch_state.json`  | Compatibility mirror of batch state             |
| `tethys_failed_files.json` | Failed file tracking                            |

### Recovery Behavior

1. On startup, `CheckpointManager` loads existing checkpoint
2. Already-processed files are skipped
3. Partially-completed batches are re-processed from scratch
4. `_validate_checkpoint_integrity()` cross-validates checkpoint vs. actual files on disk

---

## Design Patterns

### 1. Strategy Pattern — Analyzers as Interchangeable Strategies

```python
ANALYZER_MAP = {
    'acoustic': AcousticAnalyzer,
    'birdnet': BirdNetAnalyzer,
    'chord': ChordAnalyzer,
    'dissonance': DissonanceAnalyzer,
    'musical': MusicalAnalyzer,
    'tempo': TempoAnalyzer,
    'yamnet': YamNetAnalyzer,
}
```

### 2. Factory Pattern — Config-Driven Instantiation

```python
def _get_enabled_analyzers(self):
    enabled = []
    for name, cls in ANALYZER_MAP.items():
        if config.analyzer[name].enabled:
            enabled.append(cls)
    return enabled
```

### 3. Singleton Pattern — Configuration Manager

```python
class ConfigManager:
    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
```

### 4. Template Method — BaseAnalyzer Process

```python
class BaseAnalyzer(ABC):
    def run(self):
        audio, sr = self.load_audio()
        features = self.extract_features(audio, sr)
        return self.format_output(features)
```

### 5. Deep Merge / Override Pattern — Segmented Analysis

```python
# Effective config = base analyzer config + segmented overrides
effective[group] = deep_merge(analyzer[group], analyzer.segmented.metric_overrides[group])
```

### 6. Quality Gating — THP/TMI Dual-Track

```
if spectral_flatness > 0.85 or topK_mass < 0.5:
    reliability_flag = "NOISE_DOMINATED" or "UNRELIABLE"
    THP_score = NaN
else:
    reliability_flag = "RELIABLE"
    THP_score = computed value
```

---

## Test Suite Map

The test suite contains **41 test files** across **7 directories** (+ 6 root-level tests):

### tests/analyzer/ (12 files)

| Test File                                | Tests                                        |
| ---------------------------------------- | -------------------------------------------- |
| `test_acoustic.py`                       | Acoustic analyzer output shape, silent audio |
| `test_birdnet.py`                        | BirdNET basic operation                      |
| `test_chord.py`                          | Chord recognition accuracy                   |
| `test_dissonance.py`                     | Dissonance analyzer                          |
| `test_eventfulness_institutionalized.py` | Eventfulness analyzer contract               |
| `test_fourier_balance.py`                | Standalone Fourier Balance analyzer          |
| `test_pitch_profile.py`                  | Pitch profile tests                          |
| `test_quality_gating.py`                 | THP/TMI quality gating                       |
| `test_segmented.py`                      | Segmented analyzer contract                  |
| `test_tempo.py`                          | Tempo analyzer                               |
| `test_tonnetz.py`                        | Tonnetz analyzer                             |
| `test_yamnet.py`                         | YAMNet analyzer                              |

### tests/core/ (7 files)

| Test File                      | Tests                                |
| ------------------------------ | ------------------------------------ |
| `test_chroma_backend.py`       | Unified chroma computation           |
| `test_denoise.py`              | Denoising disabled behavior          |
| `test_fourier_balance_core.py` | Core F(N,b) scalar force computation |
| `test_l2_normalization.py`     | L2 normalization correctness         |
| `test_pcen.py`                 | PCEN preprocessing                   |
| `test_pcset_backend.py`        | PC-set aggregation                   |
| `test_temporal_event.py`       | Novelty and peak detection           |

### tests/analysis/ (4 files)

| Test File                     | Tests                          |
| ----------------------------- | ------------------------------ |
| `test_collinearity_audit.py`  | H-T orthogonality              |
| `test_sensitivity_modules.py` | Sensitivity module integration |
| `test_sensitivity_runner.py`  | Grid/Bayesian sensitivity      |
| `test_sensitivity_viz.py`     | Visualization output           |

### tests/pipeline/ (3 files)

| Test File                 | Tests                                    |
| ------------------------- | ---------------------------------------- |
| `test_analyzer_runner.py` | AnalyzerRunner enabled/disabled behavior |
| `test_data_pipeline.py`   | Merge + aggregation helpers              |
| `test_orchestrator.py`    | Full pipeline integration                |

### tests/utils/ (6 files)

| Test File                       | Tests                                |
| ------------------------------- | ------------------------------------ |
| `test_audio.py`                 | Audio loading, normalize flag        |
| `test_checkpoint.py`            | Checkpoint state and batch numbering |
| `test_checkpoint_robustness.py` | Checkpoint file integrity            |
| `test_config.py`                | Config loading and validation        |
| `test_traceability.py`          | Traceability metadata                |
| `test_utils_integration.py`     | Cross-utility integration            |

### Other test directories

| Directory            | Files | Description                         |
| -------------------- | ----- | ----------------------------------- |
| `tests/postprocess/` | 1     | Segmentation backend interval tests |
| `tests/regression/`  | 1     | Golden-set regression (chord/noise) |

### Root-level tests (6 files)

| Test File                        | Tests                                    |
| -------------------------------- | ---------------------------------------- |
| `test_balance_mapping.py`        | Fourier Balance semantic lock (9 tests)  |
| `test_fixes.py`                  | Bug fix verification                     |
| `test_fourier_balance_simple.py` | Simple Fourier Balance checks            |
| `test_hmm_utils.py`              | HMM transition matrix, softmax stability |
| `test_regression_synthetic.py`   | Synthetic audio regression (6 tests)     |
| `test_tempo_refactor.py`         | Tempo refactoring validation             |

---

## Extension Development

### Adding a Custom Analyzer

1. Create `tethys_system/analyzer/my_analyzer.py`:

   ```python
   from .base import BaseAnalyzer
   import pandas as pd

   class MyAnalyzer(BaseAnalyzer):
       def run(self) -> pd.DataFrame:
           audio, sr = self.load_audio()
           # Custom analysis logic
           return pd.DataFrame({"my_metric": [result]})
   ```

2. Register in `tethys_system/analyzer/__init__.py`:

   ```python
   from .my_analyzer import MyAnalyzer
   ```

3. Add to `ANALYZER_MAP` in `tethys_system/utils/analyzer_runner.py`:

   ```python
   ANALYZER_MAP['my_analyzer'] = MyAnalyzer
   ```

4. Add `enabled` switch in configuration JSON:

   ```json
   { "analyzer": { "my_analyzer": { "enabled": true } } }
   ```

5. Add typed config in `tethys_system/utils/config_schema.py` (optional but recommended)

6. Register in `orchestrator.py` `_get_enabled_analyzers()` (for batch pipeline)

### Adding Sensitivity Analysis Methods

1. Add method branch in `sensitivity_runner.py`
2. Implement core logic (can extend `sensitivity_computer.py`)
3. Update `parameter_registry.py` with new parameter specifications
4. Update configuration schema in `config_schema.py`

### Adding a New Tuning System

1. Subclass `TuningSystem` in `core/tuning_systems.py`:
   ```python
   class MyTuning(TuningSystem):
       # Implement abstract methods
       pass
   ```
2. Register in `_TUNING_REGISTRY`
3. Add support in `harmonic_topology_analyzer.py`
