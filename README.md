<div align="center">

<img src="tethys_desktop/resources/tethys_icon.png" alt="Tethys logo" width="120" />

# Tethys: Reproducible Soundscape Analysis

**Research software for ecoacoustics, soundscape ecology, and interactive Fourier-balance analysis**

Python 3.9 | Windows 10/11 | Linux x86_64 | MIT License

[Abstract](#abstract) | [Architecture](#system-architecture) | [Harmony Studio](#tethys-harmony-studio) | [Methods](#methods) | [Quick Start](#quick-start) | [Validation](#reproducibility-and-validation) | [Documentation](#documentation)

</div>

---

## Abstract

Environmental recordings combine biological, anthropogenic, meteorological, and instrument signals. Running acoustic indices, deep classifiers, harmonic topology, and temporal eventfulness inside one study requires uniform parameter handling and transparent provenance. Tethys provides a configuration-driven computation pipeline for full-record and segmented soundscape analysis. Scientific backends live in reusable modules, while a checkpoint-aware orchestrator writes run identifiers, configuration archives, atomic batch checkpoints, and reconciled master tables. The Python API, REST/WebSocket service, desktop application, interactive Harmony Studio workstation, and SLURM cluster scripts all execute the same scientific core.

## Scope and Main Capabilities

Tethys separates scientific computation, workflow orchestration, service APIs, and interactive frontends so every interface executes identical metric code.

| Area | Implementation |
| --- | --- |
| Ecoacoustic indices | Time-domain, frequency-domain, and soundscape metrics via scikit-maad, librosa, and SciPy |
| Sound recognition | BirdNET avian detection and YAMNet AudioSet classification |
| Harmonic-temporal metrics | Lewin-Quinn Fourier Balance harmonic topology (12-TET, 24-TET, Just, Pythagorean) and spectral-flux eventfulness |
| Segmented analysis | Full-record and per-segment outputs in one run, with segment-specific parameter overrides |
| Sensitivity analysis | Grid search, Bayesian optimization, Morris screening, Sobol indices, and collinearity audits |
| Interactive workstation | [Tethys Harmony Studio](tethys_harmony_studio/README.md): prefix-sum windowed Fourier balance, tonality/Tonnetz views, WebAudio synth, Composer Studio, and DAW exports |
| Batch and HPC execution | Atomic checkpoints, failure isolation, row-count reconciliation, and sharded SLURM job arrays (`hpc/`) |
| Interfaces and outputs | Python API, REST/WebSocket API, Vue 3 desktop app, Harmony Studio web UI; Excel, Pickle, JSON, CSV, MIDI, MusicXML, WAV stems, and vector figures |

## System Architecture

<p align="center">
  <img src="docs/Architecture/nature_main_architecture.png" alt="Tethys computational architecture" width="820" />
</p>

**Figure 1 | Computational architecture of Tethys.** Audio files and JSON configurations enter a fault-tolerant orchestration layer. Reusable signal-processing backends and analyzers generate traceable intermediate and master outputs, while sensitivity audits and interactive listening verification connect directly to the same scientific core.

### Layer Responsibilities

| Layer | Path | Responsibility |
| --- | --- | --- |
| Scientific computation | `tethys_system/analyzer/`, `tethys_system/core/` | Acoustic indices, harmonic-temporal metrics, multi-tuning pitch-class sets, and model inference |
| Scientific analysis | `tethys_system/analysis/` | Parameter sensitivity analysis, collinearity audits, and statistical diagnostics |
| Orchestration | `tethys_system/pipeline/` | File discovery, analyzer scheduling, atomic checkpoints, failure isolation, and master aggregation |
| Interactive studio | `tethys_harmony_studio/` | Prefix-sum windowed Fourier balance viewer, tonality tracker, WebAudio audition, Composer Studio, and DAW export suite |
| Service API | `tethys_api/` | Configuration, analysis, project, file, preview, and status endpoints |
| Desktop client | `tethys_desktop/` | Vue 3 interface, desktop wrapper, and application resources |
| HPC deployment | `hpc/` | Sharded SLURM array pipelines (`ecostation_2026/`, `global_dataset/`, `harmonic_niche/`) |
| Quality assurance | `tests/` | Unit, integration, deployment invariant, and API regression tests |

See the [architecture overview](docs/Architecture_EN.md) and the [detailed architecture series](docs/Architecture/01_System_Overview.md) for module inventories and data flow.

## Tethys Harmony Studio

`tethys_harmony_studio/` adds a browser-based workstation directly on top of `tethys_system` for interactive Fourier-balance listening verification and harmonic composition:

- **Sub-10 ms window re-aggregation**: precomputed waveform pyramids (`L0`/`L1`/`L2`) and chroma prefix sums power five windowing modes (`fixed_sliding`, `beat_aligned`, `event_adaptive`, `harmonic_change_adaptive`, `custom_intervals`).
- **Six linked views and WebAudio audition**: waveform/chromagram, $F_1 \dots F_6$ curves and $H_{\Delta}$ ribbon, circle-of-fifths key/chord tracks, hexagonal radar and 12-PC phasor compass, Neo-Riemannian 2D Tonnetz trajectory, and multi-recording $(F_5, F_4)$ phase space, paired with a four-timbre real-time synthesizer and English/Chinese UI switching.
- **Composer Studio and DAW export suite**: bidirectional Balance Lab (forward pitch-class weights or inverse $F_1$–$F_6$ solver), sectional planner, first-order Markov chord progression model (Meeus 2000 rules or MIDI corpus learning), structured AI composer prompts, 5-track MIDI with CC automation, MusicXML 3.1, Reaper/Audition markers, 4-sheet cue workbooks, tapered WAV stems, and vector figures.

Full documentation and module specifications live in [tethys_harmony_studio/README.md](tethys_harmony_studio/README.md).

## Methods

### Inputs and Configuration

Primary inputs are WAV audio files and a JSON configuration recording analyzer selection, spectral parameters, model thresholds, site coordinates, segmentation rules, batch size, worker count, and output format. Reference configurations live in `examples/config.json` and `defaultconfig/`. Keeping experimental parameters inside JSON configurations allows a fixed software release to reproduce multiple study protocols.

### Processing and Orchestration

Shared signal-processing backends reside in `tethys_system/core/`, single-file analyzers reside in `tethys_system/analyzer/`, and `tethys_system/pipeline/orchestrator.py` coordinates file discovery, batch scheduling, failure isolation, atomic checkpoint commits, and final row-count reconciliation. Equations, parameter definitions, and primary references are documented in the [H-T metrics guide](docs/H_T_Metrics_EN.md), [segmented analysis guide](docs/Segmented_Analysis_EN.md), and [theory notes](docs/Theory.md).

### Traceability and Quality Control

Each run stores a run identifier, configuration hash, Git commit stamp (with `-dirty` detection), archived configuration, intermediate batch files, checkpoint state, and failed-file records. Master Excel and Pickle workbooks aggregate directly from verified batches. Sensitivity, collinearity, and robustness evaluations stay in `tethys_system/analysis/`, isolated from the underlying metric implementations.

## Repository Layout

<details>
<summary><strong>Show the source and documentation layout</strong></summary>

```text
tethys-dynamics/
|-- tethys_system/
|   |-- analyzer/
|   |-- core/
|   |-- analysis/
|   |-- pipeline/
|   |-- postprocess/
|   `-- utils/
|-- tethys_harmony_studio/
|   |-- config/
|   |-- engine/
|   |-- exporters/
|   `-- ui/
|-- tethys_api/
|-- tethys_desktop/
|-- hpc/
|   |-- ecostation_2026/
|   |-- global_dataset/
|   `-- harmonic_niche/
|-- tests/
|   |-- harmony_studio/
|   `-- ecostation/
|-- examples/
|-- defaultconfig/
|-- docs/
|-- scripts/
|-- tools/
|-- build.py
|-- launcher.py
|-- tethys.bat
|-- setup.py
|-- setup.bat
`-- setup.sh
```

</details>

## Quick Start

### Requirements

| Requirement | Recommended Setup |
| --- | --- |
| Operating system | Windows 10/11 or Linux x86_64 |
| Python | 3.9, matching the bundled TFLite Runtime wheels |
| Environment manager | Anaconda or Miniconda |
| Node.js and npm | Required when building the Vue desktop frontend |
| Memory | 8 GB minimum; 16 GB or more for batch analysis |

### 1. Clone the Repository

```powershell
git clone https://github.com/AyinMostima/Tethys-System.git
cd .\Tethys-System
```

### 2. Install on Windows

```powershell
.\setup.bat
```

The installer creates the `tethys-env` Conda environment, installs core and desktop Python packages, installs the Windows TFLite Runtime wheel, and installs `tethys_system` in editable mode. On Linux clusters, use `bash setup.sh` or `bash hpc/setup_hpc_env.sh`.

### 3. Launch Tethys Harmony Studio

```powershell
.\tethys_harmony_studio\run_studio.bat
```

Or launch directly from any platform inside `tethys-env`:

```powershell
conda run --no-capture-output -n tethys-env python tethys_harmony_studio/app.py
```

### 4. Build and Start the Desktop Application

```powershell
cd .\tethys_desktop\app
npm install
npm run build
cd ..\..
conda run -n tethys-env python .\launcher.py
```

The launcher selects available local ports for the API and frontend. `tethys.bat` opens the Windows launcher menu, and `create_shortcut.vbs` generates a local `Tethys Desktop.lnk` shortcut with the bundled icon.

### 5. Run the Core Batch Example

```powershell
conda run -n tethys-env python .\examples\full_analysis_example.py
```

The example reads `examples/config.json` and `examples/data/`, runs twice to confirm initial processing and checkpoint resume, and writes outputs under `examples/output/`.

### 6. Start the Service API Separately

```powershell
conda run -n tethys-env python -m tethys_api --host 127.0.0.1 --port 17890
```

Check service status at `http://127.0.0.1:17890/health` and interactive OpenAPI documentation at `http://127.0.0.1:17890/docs`.

### 7. Use the Python API

```python
from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.utils.config import set_config_path

set_config_path(r"examples\config.json")

orchestrator = Orchestrator(
    input_dir=r"examples\data",
    output_dir=r"examples\output",
    project_name="tethys_demo",
    resume_latest=False,
)
result = orchestrator.run()

if result["status"] != "completed":
    raise RuntimeError(result)

print(f"[OK] Processed {result['processed']}/{result['total']} files")
print(f"[OK] Output: {result['run_info']['output_dir']}")
```

## Configuration and Outputs

### Configuration Entry Points

| Path | Purpose |
| --- | --- |
| `examples/config.json` | Full reference configuration |
| `examples/config_segmented.json` | Segmented analysis example |
| `defaultconfig/` | Quick scan, bird diversity, H-T validation, sensitivity, and publication presets |
| `defaultconfig/segmented_chord_template.json` | Segmented chord-analysis template |
| `tethys_harmony_studio/config/default_studio_config.json` | Harmony Studio runtime defaults |

Top-level batch keys are `input`, `global`, and `analyzer`. Start from the preset closest to the study design and archive the final JSON alongside reported results. See the [configuration guide](docs/Configuration_EN.md) for field definitions.

### Output Contract

Run outputs are organized by project, site, and run identifier:

```text
<output_dir>/<project_name>/<site_name>/
|-- config_history/
`-- runs/<run_id>/
    |-- intermediate/
    |   `-- batch_<N>_results.<pkl|xlsx>
    |-- master_analysis_results.xlsx
    |-- master_analysis_results.pkl
    |-- tethys_checkpoint.json
    |-- tethys_batch_state.json
    `-- tethys_failed_files.json
```

When `batch_output_format` is `pkl`, aggregation writes both Excel and Pickle master tables and verifies that final row counts equal the unique processed file count. `Orchestrator.run()` returns a dictionary containing `status`, `processed`, `total`, and `run_info`.

## Reproducibility and Validation

### Validation Commands

Run the nearest test module first, then run the full suite:

```powershell
conda run -n tethys-env python -m pytest -q tests/utils/test_checkpoint.py
conda run -n tethys-env python -m pytest -q tests/harmony_studio/
conda run -n tethys-env python -m pytest -q
conda run -n tethys-env python -m pytest --cov=tethys_system
```

### Verified Baseline

| Check | Result |
| --- | --- |
| Verification date | 2026-12-10 |
| Environment | Windows, Conda `tethys-env`, Python 3.9 |
| Core, API, and HPC invariant tests | 464 passed |
| Tethys Harmony Studio tests | 39 passed |
| Complete repository test suite | 503 passed (0 failed) |
| Launcher and shortcut path checks | Passed |

### Verification Scope

Automated tests and smoke runs verify software execution, numerical output invariants, checkpoint atomicity, and row-count reconciliation. Ecological inference relies on each study's sampling design, sample size, spatial and temporal coverage, species-classifier transferability validation, and statistical controls.

## Documentation

| Document | Contents |
| --- | --- |
| [Documentation index](docs/README.md) | Complete documentation map |
| [Tethys Harmony Studio](tethys_harmony_studio/README.md) | Interactive Fourier balance, tonality, Composer Studio, and export suite |
| [Installation guide](docs/Installation_EN.md) | Environment setup and dependency installation |
| [Quick-start guide](docs/QuickStart_EN.md) | First analysis workflow |
| [Architecture guide](docs/Architecture_EN.md) | Layers, data flow, and module ownership |
| [Configuration guide](docs/Configuration_EN.md) | JSON fields and examples |
| [H-T metrics guide](docs/H_T_Metrics_EN.md) | Harmonic and temporal metric definitions |
| [Segmented analysis guide](docs/Segmented_Analysis_EN.md) | Segmentation configuration and output contract |
| [Sensitivity analysis guide](docs/Sensitivity_Analysis_EN.md) | Parameter-sensitivity workflow |
| [API reference](docs/API_Reference.md) | REST and WebSocket endpoints |
| [HPC deployment guide](hpc/README.md) | Cluster setup and sharded SLURM arrays |
| [Changelog](docs/CHANGELOG.md) | Release history and scientific fix notes |

## Data Availability

`examples/data/` bundles small WAV clips for software reproduction and automated interface tests. Public releases include only samples with clear provenance and redistribution permission. Studies using Tethys should deposit primary field recordings, metadata, and derived tables in a dedicated research data repository and link those persistent identifiers alongside the analysis configuration.

## Code Availability and Releases

All source code, presets, tests, and entry points live in this repository under the [MIT License](LICENSE); third-party models, bundled sample clips, and precompiled wheels remain governed by their respective licenses. Published analyses should cite a tagged GitHub Release archived with a persistent DOI (such as Zenodo or Code Ocean), recording the exact commit hash, configuration file, and run identifier alongside primary methodological references.

## Contributing

1. Reuse existing backends in `tethys_system/` before adding new scientific calculations.
2. Document scientific method updates with primary references, explicit ASCII equations, parameter units, and focused tests.
3. Run the relevant test module after editing a file, then run the full pytest suite.
4. Follow PEP 8 for Python and keep source comments and console logs ASCII-safe.
5. Use Conventional Commit prefixes (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).

## Acknowledgments

Tethys builds on scikit-maad, librosa, SciPy, BirdNET, YAMNet, madmom, mido, FastAPI, Vue.js, SALib, and Optuna.

---

<div align="center">

**Tethys Soundscape Analysis System**

Auditable, recoverable, and reproducible soundscape computation

</div>
