# Configuration Reference Guide

## Table of Contents

1. [Configuration File Structure](#configuration-file-structure)
2. [Global Configuration](#global-configuration)
3. [Shared Chroma Configuration](#shared-chroma-configuration)
4. [Analyzer Configuration](#analyzer-configuration)
   - [Harmonic Topology (H Metrics)](#h-metric-analyzer-harmonic_topology)
   - [Eventfulness (T Metrics)](#t-metric-analyzer-eventfulness)
   - [Acoustic](#acoustic-analyzer)
   - [Chord](#chord-analyzer)
   - [BirdNET](#birdnet-analyzer)
   - [YAMNet](#yamnet-analyzer)
   - [Musical](#musical-analyzer)
   - [Dissonance](#dissonance-analyzer)
   - [Tempo](#tempo-analyzer)
   - [Tonnetz](#tonnetz-analyzer)
   - [Segmented](#segmented-analyzer)
5. [Sensitivity Analysis Configuration](#sensitivity-analysis-configuration)
6. [Preset Scenarios](#preset-scenarios)

---

## Configuration File Structure

Tethys uses JSON format configuration with four top-level sections:

```json
{
  "input": { ... },      // Input settings
  "global": { ... },     // Global parameters
  "analyzer": { ... },   // Analyzer configuration
  "analysis": { ... }    // Sensitivity/collinearity analysis configuration
}
```

**Configuration Locations**:

- Reference config: `examples/config.json`
- Preset scenarios: `defaultconfig/*.json`

---

## Global Configuration

### Complete Template

```json
{
  "input": {
    "audio_dir": "data",
    "file_extension": ".wav"
  },
  "global": {
    "device": "cpu",
    "gain": 1.0,
    "vadc": 5.0,
    "sensitivity": -35.0,
    "lat": 31.0,
    "lon": 121.0,
    "denoising": {
      "enabled": false
    },
    "checkpoint_path": "tethys_checkpoint.json",
    "failed_files_checkpoint": "tethys_failed_files.json",
    "batch_size": 2,
    "batch_output_format": "pkl"
  }
}
```

### Parameter Reference

| Parameter                        | Type   | Default                      | Description                                  |
| -------------------------------- | ------ | ---------------------------- | -------------------------------------------- |
| `input.audio_dir`                | string | `"data"`                     | Audio files directory (relative or absolute) |
| `input.file_extension`           | string | `".wav"`                     | Audio file extension filter                  |
| `global.device`                  | string | `"cpu"`                      | Compute device (`cpu` / `cuda`)              |
| `global.gain`                    | float  | `1.0`                        | Audio gain coefficient                       |
| `global.vadc`                    | float  | `5.0`                        | ADC reference voltage (V)                    |
| `global.sensitivity`             | float  | `-35.0`                      | Microphone sensitivity (dB)                  |
| `global.lat`                     | float  | —                            | Latitude (used by BirdNET)                   |
| `global.lon`                     | float  | —                            | Longitude (used by BirdNET)                  |
| `global.denoising.enabled`       | bool   | `false`                      | Denoising switch (disabled in v1.0.3)        |
| `global.checkpoint_path`         | string | `"tethys_checkpoint.json"`   | Main checkpoint file path                    |
| `global.failed_files_checkpoint` | string | `"tethys_failed_files.json"` | Failed files checkpoint path                 |
| `global.batch_size`              | int    | `2`                          | Files per batch                              |
| `global.batch_output_format`     | string | `"pkl"`                      | Output format (`pkl` / `xlsx`)               |

> [!WARNING]
> `denoising.enabled` is disabled in v1.0.3. Enabling throws `RuntimeError` because the original spectral subtraction implementation lacks phase reconstruction.

---

## Shared Chroma Configuration

The shared `chroma` section sets the unified chroma backend used by both `chord` and `harmonic_topology` analyzers to ensure consistent pitch-class extraction.

```json
{
  "analyzer": {
    "chroma": {
      "backend": "librosa_chroma_stft",
      "n_fft": 4096,
      "hop_length": 2048,
      "window": "hann",
      "center": true,
      "f_ref": 440.0,
      "norm": null
    }
  }
}
```

| Parameter    | Default                 | Description                                               |
| ------------ | ----------------------- | --------------------------------------------------------- |
| `backend`    | `"librosa_chroma_stft"` | Chroma backend (`librosa_chroma_stft` or `pcset_backend`) |
| `n_fft`      | `4096`                  | FFT window size                                           |
| `hop_length` | `2048`                  | Hop length in samples                                     |
| `window`     | `"hann"`                | Window function                                           |
| `center`     | `true`                  | Center padding for STFT                                   |
| `f_ref`      | `440.0`                 | Reference frequency (Hz) for tuning                       |
| `norm`       | `null`                  | Normalization (null = none)                               |

---

## Analyzer Configuration

### H Metric Analyzer (harmonic_topology)

> [!IMPORTANT]
> Default `norm` is `"l2"` and `aggregation` is `"frame_robust"` for improved stability. The system supports generalized F(N,b) for arbitrary N-TET via `n_pitch_classes`.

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

**Key Parameters**:

| Parameter                                    | Default               | Description                                                           |
| -------------------------------------------- | --------------------- | --------------------------------------------------------------------- |
| `n_pitch_classes`                            | `12`                  | Chromatic universe size (12=standard, 24=quarter-tone)                |
| `tuning_system`                              | `"equal_temperament"` | Tuning system (`equal_temperament`, `just_intonation`, `pythagorean`) |
| `tuning_reference_hz`                        | `440.0`               | Tuning reference frequency                                            |
| `norm`                                       | `"l2"`                | Normalization method (`l2`, `max`, `sum`, `none`)                     |
| `aggregation`                                | `"frame_robust"`      | Aggregation method (`global_sum`, `frame_mean`, `frame_robust`)       |
| `balances`                                   | `[1,2,3,4,5,6]`       | Which Fourier Balance indices b to compute                            |
| `quality_gating.enabled`                     | `true`                | Enable THP/TMI quality gating                                         |
| `quality_gating.spectral_flatness_threshold` | `0.85`                | Spectral flatness threshold for noise rejection                       |
| `quality_gating.topK_mass_threshold`         | `0.5`                 | Minimum top-K pitch class energy mass                                 |
| `semitone_shift`                             | `0`                   | Apply transposition before analysis                                   |
| `trim_ratio`                                 | `0.1`                 | Trim ratio for robust aggregation                                     |

> [!WARNING]
> `norm="max"` is considered dangerous and triggers `BaselineValidationError` in strict mode due to extreme drift documented in the sensitivity report.

> [!IMPORTANT]
> CCI (Consonance Complexity Index) and SDI (Structural Dissonance Index) are only computed when `n_pitch_classes=12`, as their theoretical basis is specific to 12-TET. For other N values, only raw/normalized F(N,b) forces are output.

**Output Metrics** (N=12):

- `F12_1` ~ `F12_6`: Raw Fourier Balance values per b
- `F12_1_norm` ~ `F12_6_norm`: Normalized by theoretical maximum
- `F12_5_raw` (CCI), `F12_4_raw` (SDI): Primary consonance/dissonance
- `H_delta_norm`: Normalized consonance-dissonance difference
- `THP_score`: Tonal Harmony Potential (NaN if unreliable)
- `TMI_score`: Tonal Masking / Interference (1 - spectral_flatness)
- `reliability_flag`: `RELIABLE` / `UNRELIABLE` / `NOISE_DOMINATED`

**Output Metrics** (N=24, example):

- `F24_1`, `F24_3`, `F24_5`, `F24_8`: Raw forces for configured balances
- `F24_1_norm`, etc.: Normalized values

### T Metric Analyzer (eventfulness)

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

**Frontend Options**:

| Frontend | Description                                    |
| -------- | ---------------------------------------------- |
| `"log"`  | Log-power spectrogram (default fallback)       |
| `"pcen"` | Per-Channel Energy Normalization (recommended) |

**Peak Height Methods**:

| Method   | Description                      |
| -------- | -------------------------------- |
| `mean`   | Mean threshold                   |
| `median` | Median threshold (recommended)   |
| `p75`    | 75th percentile threshold        |
| `mad`    | MAD robust threshold             |
| `fixed`  | Fixed value (set `height_fixed`) |

**PCEN Parameters** (when `frontend="pcen"`):

| Parameter       | Default | Description                       |
| --------------- | ------- | --------------------------------- |
| `gain`          | `0.98`  | AGC gain factor                   |
| `bias`          | `2.0`   | Additive bias                     |
| `power`         | `0.5`   | Compression exponent              |
| `time_constant` | `0.4`   | Smoothing time constant (seconds) |
| `eps`           | `1e-6`  | Numerical stability epsilon       |

**Output Metrics**:

- `T_event_density`: Event density (events/s)
- `T_novelty_mean`, `T_novelty_energy`: Continuous novelty variants
- `T_novelty_coverage`: Proportion of time above threshold
- `T_silence_ratio`: Proportion of silence
- `T_effective_duration_sec`: Effective duration

### Acoustic Analyzer

```json
{
  "analyzer": {
    "acoustic": {
      "enabled": true,
      "include_per_bin_indices": true,
      "temporal": {
        "db_threshold": 3,
        "reject_duration": 0.01
      },
      "spectrogram": {
        "window": "hann",
        "nperseg": 1024,
        "noverlap_ratio": 0.5
      },
      "frequency_limits": {
        "low": [0, 1500],
        "mid": [1500, 8000],
        "high": [8000, 20000]
      },
      "mask": {
        "param1": 6,
        "param2": 0.5
      },
      "r_compatible": "soundecology",
      "verbose": false
    }
  }
}
```

| Parameter                    | Default          | Description                                       |
| ---------------------------- | ---------------- | ------------------------------------------------- |
| `include_per_bin_indices`    | `true`           | Output per-frequency-band indices (returns Tuple) |
| `temporal.db_threshold`      | `3`              | dB threshold for activity detection               |
| `temporal.reject_duration`   | `0.01`           | Minimum event duration (seconds)                  |
| `spectrogram.nperseg`        | `1024`           | Segment length for spectrogram                    |
| `spectrogram.noverlap_ratio` | `0.5`            | Overlap ratio                                     |
| `frequency_limits`           | See above        | Frequency band boundaries (Hz) for low/mid/high   |
| `mask.param1`                | `6`              | MAAD mask parameter 1                             |
| `mask.param2`                | `0.5`            | MAAD mask parameter 2                             |
| `r_compatible`               | `"soundecology"` | R-package compatibility mode                      |

**Output Metrics**: ACI, NDSI, ADI, Hf, Ht, LEQf, AnthroEnergy, BioEnergy, SPL, and per-bin variants when enabled.

### Chord Analyzer

```json
{
  "analyzer": {
    "chord": {
      "enabled": true,
      "use_raw_for_hmm": false,
      "stft": {
        "n_fft": 4096,
        "hop_length": 2048,
        "win_length": 4096,
        "window": "hann",
        "center": true
      },
      "filtering": {
        "enabled": true,
        "highpass_cutoff": 150,
        "lowpass_cutoff": 11000,
        "filter_order": 4
      },
      "tuning": {
        "reference_frequency": 440.0
      },
      "template": {
        "harmonic_decay": 0.9,
        "include_nonchord": false
      },
      "hmm": {
        "enabled": true,
        "self_transition_prob": 0.99,
        "observation_method": "softmax",
        "observation_temperature": 1.0,
        "initial_distribution": "uniform",
        "enable_diagnostics": false
      },
      "smoothing": {
        "enabled": true,
        "method": "median",
        "window": 5,
        "enable_gap_bridging": true
      },
      "pitch_tracking": {
        "enabled": false,
        "threshold_method": "otsu",
        "threshold_value": 1.0
      },
      "outputs": {
        "include_matrices": false,
        "include_details": false,
        "include_summary": true,
        "include_sequence": false
      },
      "compute_fourier_balance": false
    }
  }
}
```

| Parameter                     | Default     | Description                                      |
| ----------------------------- | ----------- | ------------------------------------------------ |
| `hmm.self_transition_prob`    | `0.99`      | Self-retention probability (NOT transition prob) |
| `hmm.observation_method`      | `"softmax"` | Observation likelihood method                    |
| `hmm.observation_temperature` | `1.0`       | Softmax temperature                              |
| `template.harmonic_decay`     | `0.9`       | Harmonic template decay rate                     |
| `filtering.enabled`           | `true`      | Apply bandpass filter before analysis            |
| `filtering.highpass_cutoff`   | `150`       | High-pass cutoff (Hz)                            |
| `filtering.lowpass_cutoff`    | `11000`     | Low-pass cutoff (Hz)                             |
| `compute_fourier_balance`     | `false`     | Compute Fourier Balance within chord analyzer    |

> [!IMPORTANT]
> `self_transition_prob` represents **self-retention probability**, not transition probability. Values below 0.8 trigger a `ValueError`. The old config key `transition_probability` is auto-migrated.

**Output Metrics**: `chord_histogram_24`, `root_distribution_12`, `major_minor_ratio`, `chord_entropy`, `chord_turnover`, `chord_root_pc`, `chord_quality`, and optionally JSON chord sequences.

### BirdNET Analyzer

```json
{
  "analyzer": {
    "birdnet": {
      "enabled": true,
      "parameters": {
        "min_confidence": 0.1,
        "max_detections": 10,
        "overlap": 0.5
      },
      "include_time_info": true,
      "include_all_detections": true,
      "aggregate_method": "confidence"
    }
  }
}
```

| Parameter                   | Default        | Description                             |
| --------------------------- | -------------- | --------------------------------------- |
| `parameters.min_confidence` | `0.1`          | Minimum confidence threshold            |
| `parameters.max_detections` | `10`           | Maximum detections per segment          |
| `parameters.overlap`        | `0.5`          | Analysis window overlap                 |
| `include_time_info`         | `true`         | Include start/end time per detection    |
| `include_all_detections`    | `true`         | Return all detections above threshold   |
| `aggregate_method`          | `"confidence"` | Aggregation method for multi-detections |

> [!TIP]
> When `include_time_info=true`, BirdNET outputs temporal detection data that can drive the Gated Dual-Track (background/bird) segmentation workflow in the SegmentedAnalyzer.

**Output Metrics**: `bird_species_top1`, `bird_confidence_top1`, `bird_species_count`, `bird_present_ratio`, and per-detection time windows when enabled.

### YAMNet Analyzer

```json
{
  "analyzer": {
    "yamnet": {
      "enabled": true,
      "include_top_classes": true,
      "include_all_scores": false,
      "include_embeddings": false,
      "parameters": {
        "top_k": 5,
        "confidence_threshold": 0.1,
        "max_segments": 30
      }
    }
  }
}
```

| Parameter                         | Default | Description                        |
| --------------------------------- | ------- | ---------------------------------- |
| `include_top_classes`             | `true`  | Include top-k class names          |
| `include_all_scores`              | `false` | Include scores for all 521 classes |
| `include_embeddings`              | `false` | Include audio embeddings           |
| `parameters.top_k`                | `5`     | Number of top classes to return    |
| `parameters.confidence_threshold` | `0.1`   | Minimum class confidence           |
| `parameters.max_segments`         | `30`    | Maximum segments to process        |

**Output Metrics**: `yamnet_top1_class`, `yamnet_top1_score`, `yamnet_top{k}_class/score`, `traffic_ratio` (when traffic classes detected).

### Musical Analyzer

```json
{
  "analyzer": {
    "musical": {
      "enabled": true,
      "include_key": true,
      "include_tempo": false,
      "include_onsets": true,
      "parameters": {
        "fps_tempo": 100,
        "fps_onset": 100,
        "onset_peak_threshold": 0.5,
        "onset_pre_avg": 0.1,
        "onset_post_avg": 0.1
      }
    }
  }
}
```

| Parameter              | Default | Description                        |
| ---------------------- | ------- | ---------------------------------- |
| `include_key`          | `true`  | Detect musical key                 |
| `include_tempo`        | `false` | Compute tempo features             |
| `include_onsets`       | `true`  | Compute onset statistics           |
| `parameters.fps_tempo` | `100`   | Tempo estimation frames per second |
| `parameters.fps_onset` | `100`   | Onset detection frames per second  |

> [!TIP]
> Setting `include_tempo=false` avoids generating large tempogram matrices, which is recommended for production batch processing.

### Dissonance Analyzer

```json
{
  "analyzer": {
    "dissonance": {
      "enabled": true,
      "fft": {
        "hop_length": 2048,
        "n_fft": 4096
      },
      "dissonance_function": {
        "sigma": 15,
        "peak_frequency": 33
      },
      "peak_detection": {
        "threshold_ratio": 0.1,
        "delta_ratio": 0.5,
        "pre_max": 10,
        "post_max": 10,
        "pre_avg": 10,
        "post_avg": 10,
        "wait": 5
      },
      "analysis": {
        "include_time_series": false,
        "include_statistics": true,
        "normalize_output": true
      }
    }
  }
}
```

| Parameter                            | Default | Description                        |
| ------------------------------------ | ------- | ---------------------------------- |
| `dissonance_function.sigma`          | `15`    | Plomp-Levelt curve width parameter |
| `dissonance_function.peak_frequency` | `33`    | Critical bandwidth peak frequency  |
| `analysis.include_time_series`       | `false` | Output per-frame dissonance        |
| `analysis.include_statistics`        | `true`  | Output summary statistics          |
| `analysis.normalize_output`          | `true`  | Normalize dissonance to [0,1]      |

### Tempo Analyzer

```json
{
  "analyzer": {
    "tempo": {
      "enabled": true
    }
  }
}
```

> [!WARNING]
> The Tempo analyzer produces large tempogram matrices. Disable (`enabled: false`) for production batch processing unless tempo analysis is specifically needed.

### Tonnetz Analyzer

```json
{
  "analyzer": {
    "tonnetz": {
      "enabled": true
    }
  }
}
```

> [!WARNING]
> The Tonnetz analyzer produces large trajectory matrices. Disable (`enabled: false`) for production batch processing unless Neo-Riemannian analysis is specifically needed.

### Segmented Analyzer

`SegmentedAnalyzer` computes selected metrics on fixed-window intervals and produces both full-record and per-segment payloads.

#### Configuration Template

```json
{
  "analyzer": {
    "segmented": {
      "enabled": true,
      "compute": {
        "full_record": true,
        "per_segment": true
      },
      "segmentation": {
        "method": "fixed_window",
        "fixed_window_sec": 10.0,
        "fixed_hop_sec": 10.0,
        "min_segment_sec": 1.0,
        "max_segments": 200
      },
      "segment_analyzers": {
        "harmonic_topology": true,
        "acoustic": true,
        "eventfulness": true,
        "chord": true
      },
      "metric_overrides": {
        "chord": {
          "hmm": { "target_chord_duration_sec": 10.0 },
          "outputs": { "include_summary": true, "include_sequence": false }
        }
      },
      "output": {
        "include_summary": true,
        "summary_method": "weighted"
      }
    }
  }
}
```

#### Precedence Rule

Per-group segmented config uses inherited base analyzer parameters plus override deltas:

```
effective[group] = deep_merge(analyzer[group], analyzer.segmented.metric_overrides[group])
```

#### Output Controls

| Key                             | Type   | Description                                    |
| ------------------------------- | ------ | ---------------------------------------------- |
| `compute.full_record`           | bool   | Emit unsegmented full-record metrics           |
| `compute.per_segment`           | bool   | Emit per-segment metrics                       |
| `segment_analyzers`             | dict   | Select metric groups for segmented computation |
| `output.include_summary`        | bool   | Emit aggregated summary across segments        |
| `output.summary_method`         | string | `mean`, `median`, or `weighted`                |
| `segmentation.method`           | string | Segmentation method (`fixed_window`)           |
| `segmentation.fixed_window_sec` | float  | Window duration in seconds                     |
| `segmentation.fixed_hop_sec`    | float  | Hop between windows in seconds                 |
| `segmentation.min_segment_sec`  | float  | Minimum segment duration                       |
| `segmentation.max_segments`     | int    | Maximum number of segments                     |

#### Supported Segment Analyzer Groups

- `harmonic_topology`
- `acoustic`
- `eventfulness`
- `chord`

Unsupported names are silently skipped and recorded at `segmented_metrics.meta.unsupported_analyzers`.

Detailed guide: [Segmented Analysis (EN)](./Segmented_Analysis_EN.md) | [Segmented Analysis (CN)](./Segmented_Analysis_CN.md)

---

## Sensitivity Analysis Configuration

See `docs/Sensitivity_Analysis_EN.md` for complete documentation.

### Quick Configuration

```json
{
  "analysis": {
    "sensitivity": {
      "enabled": true,
      "method": "grid",
      "indices": {
        "include": ["NDSI", "ACI", "F12_5_raw", "T_event_density"]
      },
      "parameter_grid": {
        "acoustic": {
          "spectrogram.nperseg": [512, 1024, 2048]
        },
        "chord": {
          "template.harmonic_decay": [0.6, 0.9],
          "hmm.self_transition_prob": [0.95, 0.99, 0.995]
        },
        "harmonic_topology": {
          "chroma.power": [1.5, 2.0, 2.5],
          "norm": ["l1", "l2"]
        }
      }
    },
    "collinearity": {
      "enabled": false
    }
  }
}
```

### Sensitivity Methods

| Method     | Description                           |
| ---------- | ------------------------------------- |
| `grid`     | Systematic parameter grid exploration |
| `bayesian` | Optuna-based Bayesian optimization    |
| `morris`   | Morris elementary effects screening   |
| `sobol`    | Sobol global sensitivity indices      |

### Collinearity Audit

```json
{
  "analysis": {
    "collinearity": {
      "enabled": true
    }
  }
}
```

Computes H-T orthogonality metrics: Pearson/Spearman correlation, partial correlation, VIF (Variance Inflation Factor), and cross-validation.

---

## Preset Scenarios

The `defaultconfig/` directory provides **14** research-ready presets:

| File                            | Purpose                                           |
| ------------------------------- | ------------------------------------------------- |
| `soundscape_research.json`      | General soundscape research                       |
| `bird_diversity.json`           | Bird diversity monitoring                         |
| `ht_validation.json`            | H-T metric validation                             |
| `full_features.json`            | Full feature extraction (all analyzers)           |
| `sensitivity_analysis.json`     | Parameter sensitivity study                       |
| `experimental_research.json`    | Experimental research profile                     |
| `publication_ready.json`        | Publication-ready output                          |
| `minimal_fast.json`             | Fast preliminary analysis                         |
| `quick_scan.json`               | Quick scan (minimal output)                       |
| `audio_research.json`           | Audio research profile                            |
| `harmonic_niche_research.json`  | Harmonic niche partitioning (microtonal research) |
| `harmonic_niche_config.json`    | Harmonic niche config (AAH production)            |
| `segmented_chord_template.json` | Segmented chord fingerprint workflow              |
| `README.md`                     | Preset usage guide                                |

### Usage

```python
from tethys_system.utils.config import set_config_path

# Use preset configuration
set_config_path("defaultconfig/soundscape_research.json")
```

```powershell
# Copy preset to working config
copy defaultconfig\ht_validation.json examples\config.json
python examples\full_analysis_example.py
```

### ConfigBuilder (Programmatic)

```python
from tethys_system.utils.config import ConfigBuilder

# Build custom configuration
builder = ConfigBuilder()
builder.set_input("data/my_audio", ".wav")
builder.set_global(batch_size=50, device="cpu")
builder.enable_analyzer("acoustic")
builder.enable_analyzer("harmonic_topology", balances=[1, 3, 4, 5])
builder.save("my_config.json")
```
