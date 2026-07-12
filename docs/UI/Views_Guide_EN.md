# Tethys Desktop - Views Guide

<div align="center">

**Complete Reference for All Tethys Desktop Views**

</div>

---

## Table of Contents

1. [Map View](#1-map-view)
2. [Dashboard View](#2-dashboard-view)
3. [Waveform View](#3-waveform-view)
4. [Spectrogram View](#4-spectrogram-view)
5. [Acoustic Indices View](#5-acoustic-indices-view)
6. [Species View](#6-species-view)
7. [Events View](#7-events-view)
8. [H-T Metrics View](#8-h-t-metrics-view)
9. [Sensitivity View](#9-sensitivity-view)
10. [Batch Process View](#10-batch-process-view)
11. [Results View](#11-results-view)
12. [Comparison View](#12-comparison-view)

---

## 1. Map View

**File**: `views/MapView.vue`  
**Route**: `/map`  
**Icon**: Globe

### Purpose

The Map View provides an interactive world map interface for managing analysis sites. Researchers can visually select recording locations and manage multi-site analysis campaigns.

### Features

| Feature          | Description                                      |
| ---------------- | ------------------------------------------------ |
| Interactive Map  | Leaflet-based map with OpenStreetMap tiles       |
| Site Markers     | Custom markers showing site locations            |
| Site Selection   | Click to select, Shift+click for range selection |
| Box Selection    | Drag to select multiple sites                    |
| Site Info Panel  | Details panel for selected site                  |
| Add Site         | Click anywhere to add a new site                 |
| Multi-Site Panel | Batch selection and management tools             |

### Components

- **MapMultiSelectPanel** - Batch site selection controls
- **AddSiteModal** - Dialog for creating new sites
- **SiteInfoPopup** - Information overlay for site details

### Usage

1. **Select a Site**: Click on a marker to select
2. **Add New Site**: Right-click on map, enter coordinates and name
3. **Multi-Select**: Hold Shift and click, or use box selection
4. **View Details**: Selected site info appears in side panel

---

## 2. Dashboard View

**File**: `views/DashboardView.vue`  
**Route**: `/dashboard`  
**Icon**: LayoutGrid

### Purpose

The Dashboard provides an at-a-glance overview of the analysis state, system status, and key metrics. It serves as the control center for starting and monitoring analyses.

### Sections

| Section           | Content                                               |
| ----------------- | ----------------------------------------------------- |
| Command Panel     | Selected site, active profile, data volume            |
| System Readiness  | Path validation, config verification, hardware status |
| Quick Adjustments | Batch size, device selection                          |
| Run Analysis      | Primary action button with readiness indicator        |
| Statistics Cards  | Files, sites, jobs, status summary                    |

### Key Elements

- **Site Summary**: Currently selected site with file count
- **Profile Indicator**: Active configuration preset
- **Readiness Badges**: Green/yellow/red status indicators
- **Run Button**: Prominent button to start analysis

### Integration

The Dashboard integrates with:

- `configStore` - Configuration state
- `sitesStore` - Site selection state
- `analysisStore` - Analysis execution state

---

## 3. Waveform View

**File**: `views/WaveformView.vue`  
**Route**: `/waveform`  
**Icon**: AudioWaveform

### Purpose

Displays audio waveforms for visual inspection of recordings. Researchers can examine amplitude patterns, identify anomalies, and understand the acoustic content.

### Features

| Feature           | Description                      |
| ----------------- | -------------------------------- |
| File Selector     | Dropdown to choose audio file    |
| Waveform Display  | SVG-based waveform visualization |
| Playback Controls | Play, pause, seek functionality  |
| Time Axis         | Horizontal time scale            |
| Amplitude Axis    | Vertical amplitude scale         |
| Zoom Controls     | Zoom in/out on time axis         |
| Region Selection  | Select time regions for analysis |

### Controls

- **Play/Pause**: Toggle audio playback
- **Seek Bar**: Click to jump to position
- **Zoom**: Scroll to zoom, buttons for preset levels
- **Info Panel**: Duration, sample rate, channels

---

## 4. Spectrogram View

**File**: `views/SpectrogramView.vue`  
**Route**: `/spectrogram`  
**Icon**: BarChart3

### Purpose

Displays frequency-time spectrograms generated from audio files. Essential for visualizing acoustic patterns, species calls, and noise characteristics.

### Features

| Feature            | Description                         |
| ------------------ | ----------------------------------- |
| File Selector      | Choose audio file for analysis      |
| Spectrogram Canvas | Color-mapped frequency-time display |
| Frequency Axis     | Vertical frequency scale (Hz)       |
| Time Axis          | Horizontal time scale (seconds)     |
| Color Scale        | dB intensity color mapping          |
| STFT Parameters    | Window size, hop length, FFT size   |

### STFT Parameters

| Parameter  | Default | Description         |
| ---------- | ------- | ------------------- |
| n_fft      | 2048    | FFT window size     |
| hop_length | 512     | Hop between windows |
| win_length | 2048    | Window length       |
| window     | hann    | Window function     |

### Color Maps

Available color maps:

- **viridis** - Perceptually uniform (default)
- **magma** - High contrast dark theme
- **inferno** - Heat map style
- **plasma** - Scientific visualization

---

## 5. Acoustic Indices View

**File**: `views/AcousticView.vue`  
**Route**: `/acoustic`  
**Icon**: Activity

### Purpose

Displays acoustic indices calculated by the MAAD (scikit-maad) analysis engine. These indices quantify ecological characteristics of soundscapes.

### Index Categories

| Category    | Indices                        | Description          |
| ----------- | ------------------------------ | -------------------- |
| Temporal    | ACTcount, ACTfraction, ACTmean | Activity metrics     |
| Spectral    | Hf, Ht, H                      | Entropy measures     |
| Complexity  | ACI, ADI, AEI                  | Complexity indices   |
| Bioacoustic | NDSI, BIO, ANTH                | Biophony/anthrophony |

### Visualization Types

1. **Radar Chart**: Multi-index comparison
2. **Bar Chart**: Single index distribution
3. **Time Series**: Index variation over files
4. **Heatmap**: Index correlation matrix

### Data Table

Sortable table showing per-file index values with:

- Filename
- All calculated indices
- Export to CSV/Excel

---

## 6. Species View

**File**: `views/SpeciesView.vue`  
**Route**: `/species`  
**Icon**: Bird

### Purpose

Displays species detection results from machine learning models (BirdNET, YAMNet). Shows which species or sound types were detected in recordings.

### Detection Sources

| Model   | Focus        | Classes              |
| ------- | ------------ | -------------------- |
| BirdNET | Bird species | 3,000+ species       |
| YAMNet  | Sound events | 521 AudioSet classes |

### Visualization

1. **Species List**: Detected species with confidence scores
2. **Detection Timeline**: When species were detected
3. **Confidence Distribution**: Bar chart of detection confidence
4. **Category Breakdown**: Grouping by taxonomic class

### Filters

- **Confidence Threshold**: Minimum detection confidence
- **Species Filter**: Search/filter by species name
- **Model Filter**: BirdNET only, YAMNet only, or both

---

## 7. Events View

**File**: `views/EventsView.vue`  
**Route**: `/events`  
**Icon**: Zap

### Purpose

Displays detected sound events and their temporal distribution. Events include bird calls, vehicle noise, weather sounds, and other acoustic occurrences.

### Event Types

Categories from YAMNet detection:

| Category | Examples                    |
| -------- | --------------------------- |
| Animal   | Bird, insect, frog calls    |
| Human    | Speech, music, footsteps    |
| Vehicle  | Car, airplane, motorcycle   |
| Nature   | Rain, wind, thunder         |
| Machine  | Engine, alarm, construction |

### Visualization

1. **Event Timeline**: Horizontal timeline with event markers
2. **Category Pie Chart**: Distribution by event type
3. **Event Table**: Detailed list with timestamps
4. **Density Plot**: Event frequency over time

---

## 8. H-T Metrics View

**File**: `views/HTMetricsView.vue`  
**Route**: `/ht-metrics`  
**Icon**: Grid3X3

### Purpose

Displays Harmonic-Temporal (H-T) analysis results. These metrics capture the harmonic complexity (H) and temporal eventfulness (T) of soundscapes.

### H Metrics (Harmonic)

| Metric        | Description                 |
| ------------- | --------------------------- |
| H_mean        | Mean Fourier balance        |
| H_std         | Fourier balance variability |
| H_max         | Maximum harmonic complexity |
| chord_entropy | Chord distribution entropy  |

### T Metrics (Temporal)

| Metric         | Description                   |
| -------------- | ----------------------------- |
| T_density      | Event density per second      |
| T_novelty_mean | Mean spectral flux novelty    |
| T_peak_rate    | Peak detection rate           |
| T_entropy      | Temporal distribution entropy |

### Visualization

1. **H-T Scatter Plot**: Files plotted on H-T plane
2. **Matrix Heatmap**: Full H-T metric correlation
3. **Trend Charts**: H and T over file sequence
4. **Quadrant Analysis**: Classification by H-T position

---

## 9. Sensitivity View

**File**: `views/SensitivityView.vue`  
**Route**: `/sensitivity`  
**Icon**: SlidersVertical

### Purpose

Configure and view parameter sensitivity analysis. Understand how analysis results change with different parameter settings.

### Analysis Methods

| Method      | Description                           |
| ----------- | ------------------------------------- |
| Grid Search | Systematic parameter grid exploration |
| Bayesian    | Optuna-based optimization             |
| Morris      | Morris screening for sensitivity      |
| Sobol       | Sobol indices for global sensitivity  |

### Configuration

1. **Parameter Selection**: Choose parameters to vary
2. **Range Definition**: Set min/max/step values
3. **Metric Selection**: Choose output metrics to track
4. **Scenario Setup**: Define analysis scenarios

### Results Display

- **Sensitivity Heatmap**: Parameter-metric sensitivity matrix
- **Parameter Importance**: Ranked parameter influence
- **Convergence Plot**: Optimization convergence
- **Best Configuration**: Optimal parameter values

---

## 10. Batch Process View

**File**: `views/BatchView.vue`  
**Route**: `/batch`  
**Icon**: Layers

### Purpose

Manage and monitor batch processing of multiple audio files. View job queues, progress, and processing logs.

### Sections

| Section        | Content                             |
| -------------- | ----------------------------------- |
| Job Queue      | List of pending/active jobs         |
| Progress       | Current batch progress bar          |
| Processing Log | Real-time processing output         |
| Status Summary | Completed, failed, remaining counts |

### Controls

- **Start Batch**: Begin batch processing
- **Pause/Resume**: Pause ongoing processing
- **Cancel**: Cancel remaining jobs
- **Retry Failed**: Reprocess failed files

### Progress Information

- Current file being processed
- Batch number (e.g., "Batch 3 of 10")
- Estimated time remaining
- Processing speed (files/minute)

---

## 11. Results View

**File**: `views/ResultsView.vue`  
**Route**: `/results`  
**Icon**: FileSpreadsheet

### Purpose

Browse and export analysis results. View generated output files and export data in various formats.

### File Browser

| Column   | Description                 |
| -------- | --------------------------- |
| Filename | Name of output file         |
| Type     | File type (xlsx, pkl, json) |
| Size     | File size                   |
| Created  | Creation timestamp          |
| Actions  | Open, export, delete        |

### Export Options

- **Excel**: Full analysis results (.xlsx)
- **CSV**: Comma-separated values
- **Pickle**: Python pickle format
- **JSON**: JSON format for integration

### Run History

Select from previous analysis runs:

- Run timestamp
- Configuration used
- Files processed
- Status (complete/partial)

---

## 12. Comparison View

**File**: `views/ComparisonView.vue`  
**Route**: `/comparison`  
**Icon**: GitCompare

### Purpose

Compare analysis results across multiple sites or time periods. Identify differences and similarities in acoustic characteristics.

### Comparison Types

| Type         | Description                            |
| ------------ | -------------------------------------- |
| Site vs Site | Compare two or more sites              |
| Time Series  | Compare same site over time            |
| Before/After | Compare pre/post intervention          |
| Cross-Index  | Compare different metric relationships |

### Visualization

1. **Parallel Coordinates**: Multi-dimension comparison
2. **Difference Chart**: Delta between compared items
3. **Side-by-Side Tables**: Aligned data tables
4. **Overlay Plots**: Overlaid time series

### Selection

- **Primary Selection**: First comparison item
- **Secondary Selection**: Additional items
- **Metrics**: Choose which metrics to compare
- **Normalization**: Optional value normalization

---

## View Navigation Quick Reference

| Key | View        | Primary Use        |
| --- | ----------- | ------------------ |
| 1   | Map         | Site management    |
| 2   | Dashboard   | System overview    |
| 3   | Waveform    | Audio inspection   |
| 4   | Spectrogram | Frequency analysis |
| 5   | Acoustic    | Ecological indices |
| 6   | Species     | ML detection       |
| 7   | Events      | Sound events       |
| 8   | H-T         | Harmonic-temporal  |
| 9   | Sensitivity | Parameter analysis |
| 0   | Batch       | Processing         |

---

<div align="center">

**Tethys Desktop** · Views Guide v1.0

</div>
