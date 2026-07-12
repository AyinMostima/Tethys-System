# Quick Start Guide

<div align="center">

**Get Started with Tethys in 5 Minutes**

</div>

---

## Prerequisites

Before starting, ensure you have completed the [Installation Guide](Installation_EN.md).

Verify your installation:

```powershell
conda activate tethys-env
python -c "import tethys_system; print('Ready!')"
```

---

## Quick Start Options

Choose your preferred interface:

| Option                                 | Best For                | Time to Results |
| -------------------------------------- | ----------------------- | --------------- |
| [Desktop UI](#option-1-desktop-ui)     | Interactive exploration | 2-3 minutes     |
| [Command Line](#option-2-command-line) | Batch processing        | 1-2 minutes     |
| [Python API](#option-3-python-api)     | Custom workflows        | 3-5 minutes     |

---

## Option 1: Desktop UI

### Step 1: Launch Application

```powershell
conda activate tethys-env
python launcher.py
```

Wait for the splash screen to fade and the main interface to appear.

### Step 2: Create or Open a Project

1. Click **"Create Project"** in the left panel
2. Enter a project name (e.g., "My First Analysis")
3. Browse to select your audio directory
4. Click **"Create"**

### Step 3: Configure Analysis

1. Navigate to the **Dashboard** tab (top bar)
2. Check the **System Readiness** indicators
3. Adjust settings in the right panel if needed:
   - **Batch Size**: Start with 5 for testing
   - **Preset**: Select "Quick Scan" for fast results

### Step 4: Run Analysis

1. Click the **"Run Analysis"** button
2. Monitor progress in the **Batch** tab
3. View results in the **Results** tab when complete

### Step 5: Explore Results

Navigate between views to explore your data:

- **Dashboard** - Overview statistics
- **Acoustic** - MAAD ecological indices
- **Species** - ML-detected species
- **H-T Metrics** - Harmonic-temporal analysis

---

## Option 2: Command Line

### Step 1: Navigate to Examples

```powershell
conda activate tethys-env
cd examples
```

### Step 2: Review Configuration

Open `config.json` to understand the settings:

```json
{
  "input": {
    "audio_dir": "data",
    "file_extension": ".wav"
  },
  "global": {
    "batch_size": 2
  },
  "analyzer": {
    "acoustic": { "enabled": true },
    "birdnet": { "enabled": true }
  }
}
```

### Step 3: Run Analysis

```powershell
python full_analysis_example.py
```

### Step 3b: Run Segmented Analysis (Optional)

```powershell
copy config_segmented.json config.json
python full_analysis_example.py
```

Expected segmented outputs:

- `segmented_metrics.full_record` (unsegmented baseline metrics)
- `segmented_metrics.segments[]` (interval-level metrics payload)

### Step 4: Check Results

Results are saved to `output/`:

```powershell
dir output
```

You should see:

- `master_analysis_results.xlsx` - Main results
- `intermediate/` - Batch-level results

---

## Option 3: Python API

### Minimal Example

```python
from tethys_system.utils.config import set_config_path
from tethys_system.pipeline.orchestrator import Orchestrator

# Configure
set_config_path("examples/config.json")

# Run
orchestrator = Orchestrator(
    input_dir="examples/data",
    output_dir="examples/output"
)
results = orchestrator.run()

# View results
print(f"Analyzed {len(results)} files")
print(results.columns.tolist()[:10])  # First 10 columns
```

### Single File Analysis

```python
from tethys_system.analyzer.acoustic import AcousticAnalyzer
from tethys_system.utils.config import set_config_path, get_config

# Setup
set_config_path("examples/config.json")
config = get_config()

# Analyze one file
analyzer = AcousticAnalyzer("examples/data/sample.wav", config)
result = analyzer.run()

# Print indices
print(result)
```

---

## Understanding Output

### Excel Output Columns

The `master_analysis_results.xlsx` contains:

| Column Group | Examples                      | Description        |
| ------------ | ----------------------------- | ------------------ |
| Metadata     | filename, duration            | File information   |
| Temporal     | ACTcount, ACTfraction         | Activity metrics   |
| Spectral     | Hf, Ht, H                     | Entropy measures   |
| Complexity   | ACI, ADI, AEI                 | Complexity indices |
| Bioacoustic  | NDSI, BIO, ANTH               | Soundscape balance |
| Species      | birdnet_species, yamnet_class | ML detections      |
| H-T          | H_mean, T_density             | Harmonic-temporal  |

### Key Indices Explained

| Index         | Range   | Interpretation                              |
| ------------- | ------- | ------------------------------------------- |
| **NDSI**      | -1 to 1 | Negative = anthrophony, Positive = biophony |
| **ACI**       | 0 to 1  | Higher = more acoustic complexity           |
| **Hf**        | 0 to 1  | Higher = more high-frequency energy         |
| **H_mean**    | 0+      | Higher = stronger harmonic structure        |
| **T_density** | 0+      | Higher = more events per second             |

---

## Using Preset Configurations

Tethys includes research-ready presets in `defaultconfig/`:

### Quick Scan (Fastest)

```powershell
# Copy preset
copy defaultconfig\quick_scan.json examples\config.json
python examples\full_analysis_example.py
```

Features: Acoustic indices only, no ML models

### Bird Diversity

```powershell
copy defaultconfig\bird_diversity.json examples\config.json
python examples\full_analysis_example.py
```

Features: BirdNET enabled, species focus

### Full Features

```powershell
copy defaultconfig\full_features.json examples\config.json
python examples\full_analysis_example.py
```

Features: All analyzers enabled (slowest but complete)

---

## Next Steps

### Learn More

1. **Configuration** - [Configuration Guide](Configuration_EN.md)
2. **Architecture** - [System Architecture](Architecture_EN.md)
3. **H-T Theory** - [H-T Metrics](H_T_Metrics_EN.md)
4. **Sensitivity** - [Sensitivity Analysis](Sensitivity_Analysis_EN.md)

### Explore the Desktop UI

1. **Map View** - Add and manage recording sites
2. **Waveform** - Visualize audio signals
3. **Spectrogram** - Frequency analysis
4. **Sensitivity** - Parameter optimization

### Advanced Usage

1. **Custom Analyzers** - Extend with your own
2. **Batch Processing** - Large dataset handling
3. **Checkpoint Resume** - Interrupt and continue
4. **Export Formats** - Integration with R/MATLAB

---

## Getting Help

### Documentation

- [Full Documentation Index](README.md)
- [User Guide (CN)](UserGuide_CN.md)
- [API Reference](API_Reference.md)

### Troubleshooting

- [Installation Issues](Installation_EN.md#troubleshooting)
- [Configuration Errors](Configuration_EN.md)

---

<div align="center">

**Tethys Soundscape Analysis System** · Quick Start v1.0

_Ready to analyze your soundscape data!_

</div>
