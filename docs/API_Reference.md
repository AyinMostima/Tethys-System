# Tethys System API Reference

This reference summarizes high-impact runtime APIs used in the current pipeline.

## 1. Pipeline Entry

### `tethys_system.pipeline.orchestrator.Orchestrator`

Core responsibilities:

- Discover input audio files
- Resolve checkpoint state
- Run enabled analyzers in sequence
- Save intermediate batch results
- Aggregate master outputs (`.pkl` / `.xlsx`)

Key constructor arguments:

- `input_dir`
- `output_dir`
- `checkpoint_path` (optional)
- `failed_files_checkpoint` (optional)
- `site_name` / `project_name` (optional)
- `run_id` / `resume_latest`

Main method:

- `run() -> dict`

## 2. Analyzer APIs

All analyzers follow the `BaseAnalyzer` pattern and expose `run()` returning a DataFrame (or tuple for special cases).

### 2.1 Acoustic Analyzer

Path:

- `tethys_system.analyzer.acoustic.AcousticAnalyzer`

Notes:

- Uses MAAD index computation.
- May return tuple when per-bin indices are enabled.

### 2.2 Harmonic Topology Analyzer

Path:

- `tethys_system.analyzer.harmonic_topology_analyzer.HarmonicTopologyAnalyzer`

Typical outputs:

- `F12_1_raw` ... `F12_6_raw`
- `F12_5_raw`, `F12_4_raw`, `H_delta_norm`
- optional reliability and QC fields

### 2.3 Eventfulness Analyzer

Path:

- `tethys_system.analyzer.eventfulness_analyzer.EventfulnessAnalyzer`

Typical outputs:

- `T_event_density`
- `T_n_events`
- `T_novelty_energy`

### 2.4 Chord Analyzer

Path:

- `tethys_system.analyzer.chord.ChordAnalyzer`

Key methods:

- `run()`
- `run_from_waveform(waveform, sample_rate)`

Typical summary outputs:

- `hmm_change_rate_hz`
- `hmm_harmonic_entropy`
- `hmm_dominant_chord`

### 2.5 Segmented Analyzer (Key Update)

Path:

- `tethys_system.analyzer.segmented.SegmentedAnalyzer`

Purpose:

- Build intervals (`fixed_window` or `birdnet_background_bird`)
- Compute selected analyzers for each interval
- Emit one-row DataFrame with `segmented_metrics`

Primary config keys:

- `analyzer.segmented.enabled`
- `analyzer.segmented.compute.full_record`
- `analyzer.segmented.compute.per_segment`
- `analyzer.segmented.segmentation.*`
- `analyzer.segmented.segment_analyzers`
- `analyzer.segmented.metric_overrides.*`

Top-level output columns:

- `segmented_method`
- `segmented_n_segments`
- `segmented_metrics`

Inside `segmented_metrics`:

- `method`
- `segment_analyzers`
- `full_record`
- `segments[]`
- `summary`
- `meta`

Supported segment analyzers:

- `harmonic_topology`
- `acoustic`
- `eventfulness`
- `chord`

Unsupported entries are tracked in:

- `segmented_metrics.meta.unsupported_analyzers`

## 3. Segmentation Backend APIs

### `tethys_system.postprocess.segment_background_bird.extract_bird_events(...)`

- Parses BirdNET output into event objects.

### `tethys_system.postprocess.segment_background_bird.segment_audio(...)`

- Converts bird events into background/bird intervals.

### `tethys_system.postprocess.segment_background_bird.compute_segment_features(...)`

- Computes metric groups on provided intervals.

### `tethys_system.postprocess.segment_background_bird.run_segment_analysis(...)`

- One-stop API for BirdNET-based segmentation and feature calculation.

### `tethys_system.postprocess.segment_background_bird.aggregate_segment_features(...)`

- Aggregate segment-level metrics with `mean|median|weighted`.

## 4. Utility APIs

### Config

Path:

- `tethys_system.utils.config`

Key functions:

- `set_config_path(path)`
- `get_config()`

### Checkpoint

Path:

- `tethys_system.utils.checkpoint.CheckpointManager`

Key responsibilities:

- processed file tracking
- batch state persistence
- incomplete batch cleanup

## 5. Output and Artifact Behavior

Batch format controlled by:

- `global.batch_output_format`

Behavior:

- `pkl`: full-fidelity batch/master pickle outputs, plus Excel export at master stage
- `xlsx`: workbook-oriented outputs; complex objects are externalized through metadata/artifacts sidecars

## 6. Scientific Notes (Abbreviated)

Core equation examples used by current analyzers:

- Fourier balance magnitude: `F(12,b) = sqrt(X_b^2 + Y_b^2)`
- Event density: `T_event_density = N_peaks / duration_sec`
- NDSI common form: `(Bio - Anthro) / (Bio + Anthro)`

Primary references:

- Quinn (2006), Lewin (2001)
- Muller (2015), Bello et al. (2005)
- Kasten et al. (2012)

## 7. Related Documents

- `docs/Configuration_EN.md`
- `docs/Configuration_CN.md`
- `docs/Segmented_Analysis_EN.md`
- `docs/Segmented_Analysis_CN.md`
