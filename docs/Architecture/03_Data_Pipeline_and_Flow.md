# 3. Data Pipeline and Flow

## 3.1 Data Flow Sequence

The transformation from raw audio to structured ecological data follows a strict pipeline to ensure reproducibility.

```mermaid
sequenceDiagram
    participant VS as FileSystem
    participant OR as Orchestrator
    participant CK as CheckpointManager
    participant AN as Analyzer (Poly)
    participant IO as DB/Output

    OR->>CK: _validate_checkpoint_integrity()
    OR->>VS: glob("*.wav")
    OR->>CK: filter_processed_files()

    loop For Each Batch
        loop For Each Audio File
            OR->>VS: load_audio(path, denoising=False)
            VS-->>OR: (waveform, sr)

            par Feature Extraction
                OR->>AN: HarmonicTopology.run()
                OR->>AN: Acoustic.run()
                OR->>AN: Eventfulness.run()
            end

            AN-->>OR: DataFrame [Row]
        end

        OR->>IO: save_batch_result(batch_df)
        OR->>CK: update_checkpoint(batch_id)
    end

    OR->>IO: aggregate_all_batches()
```

## 3.2 Input/Output Specifications

### Input Requirements

- **Format**: Uncompressed PCM WAV (`.wav`).
- **Structure**: Flat or recursive directory structure is supported.
- **Format Handling**: The `load_audio` utility automatically handles resampling (default target: set by config, typically 22050Hz or 44100Hz) and mono-mixing if configured.

### Output Schema (Master Table)

The final `master_analysis_results.xlsx/pkl` is a "wide" table where each row represents one audio file.

| Column Category  | Field Name Pattern          | Implementation Source           | Description                               |
| :--------------- | :-------------------------- | :------------------------------ | :---------------------------------------- |
| **Metadata**     | `file`                      | `Orchestrator`                  | Original filename                         |
|                  | `Date`                      | `Orchestrator`                  | Extracted from filename timestamp         |
|                  | `duration_s`                | `Analyzer`                      | File duration in seconds                  |
| **Traceability** | `run_id`                    | `utils.run_meta`                | UUID v4 for the execution run             |
|                  | `config_hash`               | `utils.run_meta`                | SHA-256 hash of the JSON config state     |
|                  | `code_version`              | `utils.run_meta`                | Git short-hash at execution time          |
| **H-Metrics**    | `F12_[1-6]_[raw/norm]`      | `harmonic_topology_analyzer.py` | Fourier balance forces                    |
|                  | `H_F5_norm`, `H_delta_norm` | `fourier_balance.py`            | Consonance/Dissonance indicators          |
| **T-Metrics**    | `T_event_density`           | `eventfulness_analyzer.py`      | Events per second                         |
|                  | `T_novelty_energy`          | `eventfulness_analyzer.py`      | Integrated novelty flux                   |
| **Acoustic**     | `ACI`, `NDSI`, `BI`...      | `acoustic.py` (MAAD)            | Standard ecoacoustic indices              |
| **Per-Bin**      | `per_bin_ACI_[freq_bin]`    | `acoustic.py`                   | (Optional) Spectral indices per freq band |

## 3.3 Traceability & Reproducibility Implementation

Tethys enforces strict traceability to meet scientific auditing standards.

1.  **Run Identification**: Every execution generates a unique `run_id` (UUID).
2.  **Configuration Hashing**: The entire configuration tree is serialized and hashed (`config_hash`). Any change in parameters (e.g., `n_fft` size) alters this hash, preventing the accidental merging of incompatible datasets.
3.  **Code Versioning**: The system logs the active Git commit hash (`code_version`), allowing researchers to pinpoint the exact algorithmic version used.
4.  **Checkpoint Integrity**: Run resumption is guarded by integrity checks that ensure the consistency of the `processed_files` registry against the actual file system state.
