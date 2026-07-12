# Tethys Default Configuration Profiles

This folder contains pre-configured profiles for different research scenarios.

## Quick Reference

| Profile                      | Use Case                | Tempo | H-T | BirdNET       | YAMNet | Output Size   |
| ---------------------------- | ----------------------- | ----- | --- | ------------- | ------ | ------------- |
| `soundscape_research.json`   | General H-T analysis    | OFF   | ON  | ON            | ON     | ~100 KB/file  |
| `bird_diversity.json`        | Biodiversity monitoring | OFF   | ON  | ON (detailed) | ON     | ~500 KB/file  |
| `full_features.json`         | Exploratory analysis    | ON    | ON  | ON            | ON     | ~400 MB/batch |
| `publication_ready.json`     | Manuscript data         | OFF   | ON  | OFF           | OFF    | ~50 KB/file   |
| `ht_validation.json`         | Metric validation       | OFF   | ON  | OFF           | OFF    | ~60 KB/file   |
| `sensitivity_analysis.json`  | Parameter scanning      | OFF   | ON  | OFF           | OFF    | ~100 KB/file  |
| `experimental_research.json` | EEG/perception studies  | OFF   | ON  | ON            | ON     | ~100 KB/file  |
| `audio_research.json`        | MIR/audio analysis      | OFF   | ON  | OFF           | ON     | ~150 KB/file  |
| `minimal_fast.json`          | Quick processing        | OFF   | OFF | OFF           | OFF    | ~20 KB/file   |
| `segmented_chord_template.json` | Segmented chord workflow | OFF | OFF | OFF        | OFF    | ~depends on segments |

## Profile Descriptions

### `soundscape_research.json` (Recommended)

Standard soundscape ecology research with H-T metrics. Optimized for Nature/Science publication standards.

- **H metrics**: F(12,1-6), H_delta
- **T metrics**: Event density, novelty energy
- **Controls**: Acoustic indices (NDSI, ACI, BI, etc.)
- **Semantic**: BirdNET + YAMNet

### `bird_diversity.json`

Avian biodiversity analysis with enhanced BirdNET settings.

- **BirdNET**: Lower threshold (0.05), more detections (20), time info
- **Acoustic**: Per-bin indices enabled for spectral analysis
- **YAMNet**: Extended classifications (top 10)

### `full_features.json`

Complete feature extraction with ALL analyzers. **WARNING**: Large output (~400MB/batch).

- **All analyzers enabled** including Tempo matrices
- **Use only for**: Exploratory analysis, feature selection, ML pipelines
- **Batch size**: Reduced to 50 to manage memory

### `publication_ready.json`

Minimal output for peer review and reproducibility.

- **Only essential H-T metrics**
- **No semantic classifiers** (reduce confounds)
- **h_delta_zscore**: Enabled
- **Large batch size**: 500

### `ht_validation.json`

Configuration for validating H-T metrics and orthogonality.

- **All 6 Fourier balances**: Raw + normalized
- **Collinearity analysis**: Enabled with extended controls
- **h_delta_zscore**: Enabled

### `sensitivity_analysis.json`

Comprehensive parameter sensitivity testing.

- **Parameter grids**: Acoustic, H-topology, Eventfulness
- **Noise robustness**: SNR levels, noise types
- **T-threshold scanning**: Height methods, distances

### `experimental_research.json`

For controlled experimental studies with EEG/behavioral data.

- **OESS support**: Collinearity analysis for stimulus selection
- **Semantic matching**: BirdNET + YAMNet for confound control

### `audio_research.json`

General audio/music analysis with MIR features.

- **Chord detection**: HMM-smoothed
- **Musical features**: Key, Tempo, Onsets
- **Dissonance**: Normalized output

### `minimal_fast.json`

Fastest processing for quick data preview.

- **Only acoustic indices**
- **All ML classifiers disabled**
- **Large batch size**: 500

### `segmented_chord_template.json`

Reference template for segmented chord fingerprints with full-record + per-segment outputs.

- **Segmented path**: `analyzer.segmented.enabled = true`
- **Segment analyzers**: `segment_analyzers.chord = true`
- **Override scope**: `analyzer.segmented.metric_overrides.chord.*` only affects segmented chord metrics
- **No redundancy**: base `analyzer.chord.enabled = false` to avoid duplicate full-file chord outputs
- **Output**: `segmented_metrics.full_record.metrics.chord` and `segmented_metrics.segments[].metrics.chord`

## Usage

```python
from tethys_system.utils.config import set_config_path
from tethys_system.pipeline import Orchestrator

# Select a profile
set_config_path("defaultconfig/soundscape_research.json")

# Run analysis
orchestrator = Orchestrator(
    input_dir="./data/audio",
    output_dir="./output"
)
results = orchestrator.run()
```

## Customization

Copy any profile and modify as needed:

```powershell
copy defaultconfig\soundscape_research.json my_config.json
```

Key parameters to adjust:

- `input.audio_dir`: Your data path
- `global.batch_size`: Memory vs speed tradeoff
- `analyzer.*.enabled`: Toggle specific analyzers
- `analyzer.segmented.*`: Segmentation and per-segment metric controls
