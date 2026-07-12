# Sensitivity Analysis Framework

## Table of Contents

1. [Overview](#overview)
2. [Sensitivity Analysis Methods](#sensitivity-analysis-methods)
3. [Noise Robustness Testing](#noise-robustness-testing)
4. [H-T Collinearity Audit](#h-t-collinearity-audit)
5. [Configuration and Usage](#configuration-and-usage)

---

## Overview

The Tethys Sensitivity Analysis Framework provides systematic parameter sensitivity assessment, supporting:

- **Grid Search**: Complete scanning of parameter space
- **Bayesian Optimization**: Optuna-driven intelligent search
- **Global Sensitivity Analysis**: Sobol/Morris methods
- **Noise Robustness Testing**: Index stability under different SNR levels
- **T Threshold Scanning**: Systematic evaluation of event density thresholds

### Module Structure

```
tethys_system/analysis/
├── sensitivity_runner.py     # Main orchestrator
├── global_sensitivity.py     # Sobol/Morris methods
├── bayesian_sensitivity.py   # Optuna Bayesian optimization
├── collinearity_audit.py     # H-T orthogonality validation
├── sensitivity_viz.py        # Visualization tools
└── sensitivity_report.py     # Report generation
```

---

## Sensitivity Analysis Methods

### 1. Grid Search Sensitivity

Complete scanning of all parameter combinations.

**Use Case**: Limited parameter count (< 4), need full coverage

```python
from tethys_system.analysis.sensitivity_runner import run_sensitivity

results = run_sensitivity(
    audio_files=file_list,
    analyzer_name="acoustic",
    method="grid",
    param_grid={
        "spectrogram.nperseg": [512, 1024, 2048, 4096],
        "spectrogram.noverlap_ratio": [0.25, 0.5, 0.75]
    }
)
```

**Outputs**:

- Metric values for each parameter combination
- Relative impact of parameter changes
- Optional: Confidence intervals (bootstrap)

### 2. Bayesian Sensitivity

Intelligent parameter search using Optuna framework.

**Use Case**: High-dimensional parameter space, limited compute resources

```python
results = run_sensitivity(
    audio_files=file_list,
    analyzer_name="harmonic_topology",
    method="bayesian",
    n_calls=50,
    objective="stability"  # or "maximize_ndsi", "minimize_variance"
)
```

**Features**:

- Gaussian Process-based acquisition function
- Automatic exploration-exploitation balancing
- Custom optimization objectives supported

### 3. Global Sensitivity Analysis (Sobol/Morris)

Quantify overall parameter contribution to outputs.

```python
from tethys_system.analysis.global_sensitivity import run_sobol_analysis

sobol_indices = run_sobol_analysis(
    base_config=config,
    param_bounds={
        "n_fft": (1024, 8192),
        "hop_length": (256, 2048)
    },
    target_index="NDSI",
    n_samples=1024
)
```

**Output Metrics**:

- **S1 (First-order)**: Individual parameter contribution
- **ST (Total-order)**: Parameter contribution including interactions
- **S2 (Second-order)**: Pairwise interaction effects

---

## Noise Robustness Testing

Evaluate acoustic index stability under different noise conditions.

### Testing Workflow

1. Load original audio
2. Add different types/levels of noise
3. Compute indices and compare

### Supported Noise Types

| Type    | Spectral Characteristics | Typical Source                   |
| ------- | ------------------------ | -------------------------------- |
| `white` | Flat spectrum            | Electronic noise                 |
| `pink`  | 1/f decay                | Natural environment              |
| `brown` | 1/f^2 decay              | Wind, low-frequency interference |

### Configuration Example

```json
{
  "analysis": {
    "sensitivity": {
      "noise_robustness": {
        "enabled": true,
        "snr_levels_db": [40, 30, 20, 10, 5],
        "noise_types": ["white", "pink", "brown"],
        "n_trials": 3,
        "seed": 42
      }
    }
  }
}
```

### Stability Metric

```
Stability(index) = 1 - (std across SNR / mean across SNR)
```

High stability (> 0.9) indicates index is insensitive to noise.

---

## H-T Collinearity Audit

Validate statistical independence of H and T metrics.

### Audit Methods

1. **Raw Correlation Analysis**: Pearson/Spearman correlation
2. **Partial Correlation Analysis**: Controlling for confounding variables (e.g., duration)
3. **Variance Inflation Factor (VIF)**: Multicollinearity diagnosis

### Usage

```python
from tethys_system.analysis.collinearity_audit import run_collinearity_audit

audit_results = run_collinearity_audit(
    df=analysis_results,
    h_col="F12_5_raw",
    t_col="T_event_density",
    control_cols=["duration_s"]
)

print(f"Raw correlation: {audit_results['raw_correlation']:.3f}")
print(f"Partial correlation: {audit_results['partial_correlation']:.3f}")
```

### Configuration Reference

```json
{
  "analysis": {
    "collinearity": {
      "enabled": true,
      "h_col": "F12_5_raw",
      "t_col": "T_event_density",
      "control_cols": ["duration_s"],
      "extended_controls": {
        "enabled": false,
        "cols": ["LEQf", "spectral_centroid"]
      },
      "n_cv_folds": 5
    }
  }
}
```

---

## Configuration and Usage

### Complete Configuration Template

```json
{
  "analysis": {
    "sensitivity": {
      "enabled": true,
      "method": "grid",
      "compute_ci": true,
      "output_dir": "output/sensitivity_results",

      "indices": {
        "include_all": false,
        "include": ["NDSI", "ACI", "ADI", "BI"],
        "use_categories": []
      },

      "parameter_grid": {
        "acoustic": {
          "spectrogram.nperseg": [512, 1024, 2048, 4096],
          "spectrogram.window": ["hann", "hamming", "blackman"]
        },
        "harmonic_topology": {
          "stft.n_fft": [2048, 4096, 8192]
        },
        "eventfulness": {
          "peaks.height_method": ["mean", "median", "mad"]
        }
      },

      "subset": {
        "n_files": 50,
        "seed": 42,
        "strategy": "random"
      },

      "bayesian": {
        "n_calls": 50,
        "n_initial_points": 10,
        "objective": "stability",
        "acq_func": "gp_hedge"
      },

      "t_threshold_scan": {
        "enabled": false,
        "height_methods": ["mean", "median", "p75", "mad"],
        "min_distances_sec": [0.05, 0.1, 0.2]
      }
    }
  }
}
```

### Command Line Usage

```python
# examples/parameter_sensitivity_analysis.py

from tethys_system.analysis.sensitivity_runner import run_sensitivity
from tethys_system.utils.config import set_config_path, get_config

set_config_path("examples/config.json")
config = get_config()

# Run sensitivity analysis
results = run_sensitivity(
    config=config,
    audio_dir="examples/data",
    output_dir="output/sensitivity"
)
```

### Using Preset Configurations

```powershell
# Use preset for sensitivity analysis
python examples/parameter_sensitivity_analysis.py --config defaultconfig/sensitivity_analysis.json
```

---

## Output Formats

### Sensitivity Results DataFrame

| Column       | Description                     |
| ------------ | ------------------------------- |
| `variant_id` | Parameter variant identifier    |
| `param_*`    | Parameter values                |
| `index_*`    | Computed index values           |
| `ci_lower_*` | Confidence interval lower bound |
| `ci_upper_*` | Confidence interval upper bound |

### Visualization Outputs

- `sensitivity_heatmap.png`: Parameter-index heatmap
- `stability_barplot.png`: Index stability bar chart
- `noise_robustness.png`: Noise robustness curves
