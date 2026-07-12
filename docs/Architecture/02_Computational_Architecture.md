# 2. Computational Architecture

## 2.1 Class Hierarchy & Object Model

The computational core relies on a polymorphic analyzer system, where all feature extraction components inherit from a common `BaseAnalyzer`. This facilitates the "Open-Closed Principle," allowing new analyzers to be added without modifying the core `Orchestrator`.

```mermaid
classDiagram
    class Orchestrator {
        -ConfigFile config
        -CheckpointManager checkpoint_manager
        -List~Type~BaseAnalyzer~~ analyzers
        +run()
        -_process_file(file)
        -_validate_checkpoint_integrity()
    }

    class CheckpointManager {
        -Path checkpoint_file
        -Dict batch_state
        -FileLock lock
        +is_processed(file)
        +start_batch(id)
        +complete_batch(id)
    }

    class BaseAnalyzer {
        <<Abstract>>
        #Path audio_path
        #Dict config
        +run() DataFrame*
    }

    class HarmonicTopologyAnalyzer {
        -HarmonicTopologyParams params
        +run()
    }

    class AcousticAnalyzer {
        +run()
    }

    class EventfulnessAnalyzer {
        -NoveltyParams nov_params
        -PeakPickingParams peak_params
        +run()
    }

    class UnifiedMetricsComputer {
        -VariantConfigBuilder builder
        +compute_for_variant()
    }

    Orchestrator --> CheckpointManager : manages persistence
    Orchestrator --> BaseAnalyzer : instantiates
    BaseAnalyzer <|-- HarmonicTopologyAnalyzer
    BaseAnalyzer <|-- AcousticAnalyzer
    BaseAnalyzer <|-- EventfulnessAnalyzer

    UnifiedMetricsComputer ..> BaseAnalyzer : wraps dynamics
```

## 2.2 Orchestration Logic

The `Orchestrator` implements a fault-tolerant batch processing pipeline designed for large-scale bioacoustic datasets.

### Execution Flow

1.  **Initialization**: Loads configuration and establishes a global `run_id` and `config_hash` for traceability.
2.  **State Recovery**: The `CheckpointManager` verifies the integrity of the JSON checkpoint. It scans the intermediate usage directory (`batch_N_results.pkl`) to identify and clean up incomplete batches (Atomic Cleanup).
3.  **Discovery**: Enumerates input files and filters out those already marked as `processed` in the checkpoint.
4.  **Processing Loop**:
    - Iterates through files sequentially (to ensure predictable resource usage).
    - For each file, instantiates enabled `Analyzer` classes.
    - Aggregates Analyzer results into a per-file Row/DataFrame.
5.  **Batch Commit**:
    - When `batch_size` (e.g., 10 files) is reached:
      1.  Writes `intermediate/batch_X_results.pkl` (or `.xlsx`).
      2.  _Atomically_ updates the `tethys_checkpoint.json` via `filelock` to mark the batch as complete.
      3.  Memory is flushed to prevent leaks.
6.  **Final Aggregation**: Merges all intermediate batches into a master dataset.

## 2.3 Parallelism Strategy

Tethys employs a **Split-Strategy Parallelism** depending on the operational mode:

### 1. Primary Analysis Pipeline (Sequential-Safe)

- **Mode**: `Orchestrator.run()`
- **Strategy**: **Sequential Execution**.
- **Rationale**: Audio processing is often I/O bound or memory-intensive (loading large .wav files). Sequential processing prevents Out-Of-Memory (OOM) errors on consumer hardware (common in ecology labs) and ensures strictly deterministic checkpoints.
- **Optimization**: Speed is achieved via vectorized `numpy` operations within the Analyzers (e.g., `fourier_balance.py` is fully vectorized).

### 2. Sensitivity Analysis (Embarrassingly Parallel)

- **Mode**: `SensitivityRunner.run_sensitivity`
- **Strategy**: **Multi-Process Parallelism** via `joblib`.
- **Rationale**: Sensitivity analysis runs hundreds of parameter variants on a _subset_ of files. This is CPU-bound and highly parallelizable.
- **Implementation**:
  ```python
  results = Parallel(n_jobs=n_jobs)(
      delayed(compute_fn)(fp, cfg, overrides) for fp in subset
  )
  ```
  The `UnifiedMetricsComputer` is essentially stateless (per variant), making it thread/process-safe.

## 2.4 Persistence & Fault Tolerance

- **ACID-like Checkpointing**: The `CheckpointManager` uses a two-phase commit strategy:
  1.  Write Data (Batch File)
  2.  Write State (Update JSON with Lock)
      This prevents "Zombie Files" (processed but not recorded) or "Ghost Records" (recorded but data missing).
- **Failed File Isolation**: A separate `tethys_failed_files.json` tracks corrupted audio files, allowing the pipeline to proceed without crashing and permitting targeted re-runs later.
