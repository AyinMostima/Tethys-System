<div align="center">

<img src="tethys_desktop/resources/tethys_icon.png" alt="Tethys logo" width="120" />

# Tethys: Reproducible Soundscape Analysis

**Research software for ecoacoustics and soundscape ecology**

Python 3.9 | Windows 10/11 | Linux x86_64 | MIT License

[Abstract](#abstract) | [Architecture](#system-architecture) | [Methods](#methods) | [Quick start](#quick-start) | [Validation](#reproducibility-and-validation) | [Data availability](#data-availability) | [Documentation](#documentation)

</div>

---

## Abstract

Environmental recordings contain biological, anthropogenic, meteorological, and device noise. Combining acoustic indices, classification models, harmonic features, and temporal features can introduce inconsistent parameter handling and weak provenance. Tethys provides a configuration-driven pipeline for file-level and segmented soundscape analysis. Scientific calculations are centralized in reusable backends, while a checkpoint-aware orchestrator records run identifiers, configuration archives, intermediate batches, and master results. The Python interface, REST/WebSocket service, desktop application, and high-performance computing scripts use the same computational implementation. The system is intended to provide an auditable and recoverable software foundation for soundscape research; ecological interpretation remains the responsibility of each study.

## Scope and Main Capabilities

Tethys separates scientific calculations, workflow orchestration, service interfaces, and presentation layers. This design prevents the API and desktop application from maintaining parallel implementations of the same metric.

| Area | Implementation |
| --- | --- |
| Ecoacoustic indices | Time-domain, frequency-domain, and soundscape metrics using scikit-maad, librosa, and SciPy |
| Sound recognition | BirdNET bird-sound recognition and YAMNet AudioSet classification |
| Harmonic-temporal metrics | Fourier Balance harmonic topology and spectral-flux eventfulness features |
| Segmented analysis | Full-record and per-segment results within one run, including segment-specific overrides |
| Sensitivity analysis | Grid search, Bayesian optimization, Morris screening, Sobol indices, and collinearity audits |
| Batch execution | Intermediate batches, checkpoint recovery, failure tracking, configuration archives, and aggregation |
| Interfaces | Python API, example scripts, REST/WebSocket API, desktop application, and HPC scripts |
| Outputs | Excel, Pickle, JSON, CSV, and analysis figures |

## System Architecture

<p align="center">
  <img src="docs/Architecture/nature_main_architecture.png" alt="Tethys computational architecture" width="820" />
</p>

**Figure 1 | Computational architecture of Tethys.** Audio files and JSON configuration enter a fault-tolerant orchestration layer. Reusable signal-processing backends and analyzers generate traceable intermediate and master outputs, while sensitivity analysis and validation remain explicit quality-control layers.

### Layer Responsibilities

| Layer | Path | Responsibility |
| --- | --- | --- |
| Scientific computation | `tethys_system\analyzer\`, `tethys_system\core\` | Audio features, ecoacoustic indices, harmonic-temporal metrics, and model inference |
| Scientific analysis | `tethys_system\analysis\` | Sensitivity analysis, collinearity checks, and statistical diagnostics |
| Orchestration | `tethys_system\pipeline\` | File discovery, analyzer scheduling, batches, checkpoint recovery, and aggregation |
| Service | `tethys_api\` | Configuration, analysis, projects, files, previews, and status endpoints |
| Desktop | `tethys_desktop\` | Vue 3 interface, desktop window, and application resources |
| Quality assurance | `tests\` | Unit, integration, and regression tests |

See the [architecture overview](docs/Architecture_EN.md) and the [detailed architecture series](docs/Architecture/01_System_Overview.md) for implementation details.

## Methods

### Inputs and Configuration

The primary inputs are WAV audio files and a JSON configuration. The configuration records analyzer selection, spectral parameters, model thresholds, location metadata, segmentation rules, batch size, worker count, and output format. The reference configuration is `examples\config.json`; research presets are maintained in `defaultconfig\`. Study parameters should remain in configuration files rather than scientific calculation code so that a fixed code version can reproduce multiple experimental conditions.

### Processing and Orchestration

Shared signal-processing backends are implemented in `tethys_system\core\`. Single-file metrics and model inference are implemented in `tethys_system\analyzer\`. The orchestrator in `tethys_system\pipeline\orchestrator.py` handles file discovery, batch scheduling, failure isolation, checkpoints, and final aggregation. API and desktop components call these existing implementations instead of duplicating algorithms. Equations, parameter definitions, and supporting references are documented in the [H-T metrics guide](docs/H_T_Metrics_EN.md), [segmented analysis guide](docs/Segmented_Analysis_EN.md), and [theory notes](docs/Theory.md).

### Traceability and Quality Control

Each run records a run identifier, configuration hash, archived configuration, intermediate batch files, checkpoint state, and failed-file state. Final Excel and Pickle outputs are aggregated from the same batch data. Sensitivity, collinearity, and robustness analyses remain in `tethys_system\analysis\` so that parameter evaluation is separate from the underlying metric implementations.

## Repository Layout

<details>
<summary><strong>Show the source and documentation layout</strong></summary>

```text
tethys-dynamics\
|-- tethys_system\
|   |-- analyzer\
|   |-- core\
|   |-- analysis\
|   |-- pipeline\
|   |-- postprocess\
|   `-- utils\
|-- tethys_api\
|-- tethys_desktop\
|-- tests\
|-- examples\
|-- defaultconfig\
|-- docs\
|-- design\
|-- scripts\
|-- tools\
|-- hpc\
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
| Operating system | Windows 10/11 |
| Python | 3.9, matching the bundled TFLite Runtime wheels |
| Environment manager | Anaconda or Miniconda |
| Node.js and npm | Required only when building the desktop frontend |
| Memory | 8 GB minimum; 16 GB or more for batch analysis |

### 1. Clone the Repository

Copy the HTTPS address from the GitHub repository page, then run:

```powershell
$repositoryUrl = Read-Host "Repository HTTPS URL"
git clone $repositoryUrl
cd .\tethys-dynamics
```

### 2. Install on Windows

```powershell
.\setup.bat
```

The installer creates the `tethys-env` Conda environment, installs core and desktop Python dependencies, installs the Windows TFLite Runtime wheel, and installs the project in editable mode.

### 3. Build and Start the Desktop Application

```powershell
cd .\tethys_desktop\app
npm install
npm run build
cd ..\..
conda run -n tethys-env python .\launcher.py
```

The launcher selects available local ports for the API and frontend. The Windows menu can also be opened with `tethys.bat`. Run `create_shortcut.vbs` to create or refresh the icon-bearing `Tethys Desktop.lnk` shortcut.

### 4. Run the Core Example

```powershell
conda run -n tethys-env python .\examples\full_analysis_example.py
```

The example reads `examples\config.json` and `examples\data\`. It runs the pipeline twice to verify initial processing and checkpoint recovery, then writes results under `examples\output\`.

### 5. Start the API Separately

```powershell
conda run -n tethys-env python -m tethys_api --host 127.0.0.1 --port 17890
```

After startup, use `http://127.0.0.1:17890/health` for the health check and `http://127.0.0.1:17890/docs` for the OpenAPI interface.

### 6. Use the Python API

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
| `examples\config.json` | Full reference configuration |
| `examples\config_segmented.json` | Segmented analysis example |
| `defaultconfig\` | Quick scan, bird diversity, H-T validation, sensitivity, and publication-oriented presets |
| `defaultconfig\segmented_chord_template.json` | Segmented chord-analysis template |

The top-level configuration keys are `input`, `global`, and `analyzer`. Start from the preset closest to the study objective and preserve the final configuration with the reported results. See the [configuration guide](docs/Configuration_EN.md) for field definitions.

### Output Contract

Run outputs are organized by project, site, and run identifier:

```text
<output_dir>\<project_name>\<site_name>\
|-- config_history\
`-- runs\<run_id>\
    |-- intermediate\
    |   `-- batch_<N>_results.<pkl|xlsx>
    |-- master_analysis_results.xlsx
    |-- master_analysis_results.pkl
    |-- tethys_checkpoint.json
    |-- tethys_batch_state.json
    `-- tethys_failed_files.json
```

When `batch_output_format` is `pkl`, aggregation produces both Excel and Pickle master results. Failed-file state is written when failures are recorded. `Orchestrator.run()` returns a dictionary containing `status`, `processed`, `total`, and `run_info`.

## Reproducibility and Validation

### Validation Commands

Run the most relevant test file first, then run the complete test suite:

```powershell
conda run -n tethys-env python -m pytest -q .\tests\utils\test_checkpoint.py
conda run -n tethys-env python -m pytest -q
conda run -n tethys-env python -m pytest --cov=tethys_system
```

### Verified Baseline

| Check | Result |
| --- | --- |
| Verification date | 2026-07-12 |
| Environment | Windows, Conda `tethys-env`, Python 3.9 |
| Complete test suite | 411 passed; 6 non-blocking third-party or short-audio warnings |
| Real-audio run | One WAV file; `status = completed`; `processed = total = 1` |
| Master result | One row and 252 columns; Excel and Pickle outputs created |
| Recovery | A second run skipped the processed file and re-aggregated the same batch |
| Launcher paths | Python launcher and BAT shortcut icon path tests passed |
| Service entry points | API help, build help, launcher help, and `/health` passed |

An end-to-end run is considered successful only when the command exits with code `0`, the run status is `completed`, the processed count equals the total count, the expected master files exist, and a repeated run resumes without reprocessing completed files. Validation artifacts are written to the system temporary directory and are not repository assets.

### Interpretation Limits

These checks establish software operability, output consistency, and checkpoint behavior. They do not establish ecological validity, classifier transferability, or causal interpretation. Studies using Tethys must report their sampling design, sample size, exclusion rules, spatial and temporal coverage, uncertainty, effect sizes, multiple-testing controls, model limitations, and data-licensing conditions.

## Documentation

| Document | Contents |
| --- | --- |
| [Documentation index](docs/README.md) | Complete documentation map |
| [Installation guide](docs/Installation_EN.md) | Environment setup and dependency installation |
| [Quick-start guide](docs/QuickStart_EN.md) | First analysis workflow |
| [Architecture guide](docs/Architecture_EN.md) | Layers, data flow, and module ownership |
| [Configuration guide](docs/Configuration_EN.md) | JSON fields and examples |
| [H-T metrics guide](docs/H_T_Metrics_EN.md) | Harmonic and temporal metric definitions |
| [Segmented analysis guide](docs/Segmented_Analysis_EN.md) | Segmentation configuration and output contract |
| [Sensitivity analysis guide](docs/Sensitivity_Analysis_EN.md) | Parameter-sensitivity workflow |
| [API reference](docs/API_Reference.md) | REST and WebSocket endpoints |
| [HPC deployment guide](hpc/README.md) | Cluster setup and job submission |

## Data Availability

`examples\data\` contains small files for software reproduction and interface testing. It is not a complete research dataset. Only samples with clear provenance and redistribution permission should be included in the public repository. A study using Tethys should provide access conditions, repository identifiers, or persistent links for the primary recordings, required metadata, minimum verification dataset, and derived results. Large research datasets should be deposited in an appropriate data repository rather than committed to the source repository.

## Code Availability

The custom code, configuration templates, tests, and entry points required to generate Tethys outputs are maintained in this repository. A published analysis should identify a specific Git commit or release and retain the exact configuration, run identifier, and configuration hash. A publication release should be archived in a repository that provides a persistent identifier. The project is distributed under the [MIT License](LICENSE); third-party models, sample audio, and precompiled wheels remain subject to their own licenses.

## Citation and Releases

Analyses should cite both the fixed software release and the primary literature supporting the methods used in the selected configuration. The development branch is not an immutable archive. Before a publication release, add `CITATION.cff`, create a versioned GitHub Release, archive that release in Zenodo or Code Ocean, and record the resulting persistent identifier, commit, configuration file, and run identifier.

## Repository Release Maintenance

<details>
<summary><strong>Show the GitHub publication checklist</strong></summary>

<br>

The following checklist keeps the public repository executable and reproducible while excluding local outputs.

### Required Content

| Category | Paths | Requirement |
| --- | --- | --- |
| Core source | `tethys_system\` | Include the complete package and bundled runtime data |
| API source | `tethys_api\` | Include REST, WebSocket, models, routers, and services |
| Desktop source | `tethys_desktop\` | Include source and resources; exclude dependency caches |
| Tests | `tests\` | Include unit, integration, and regression tests |
| Examples | `examples\` | Include scripts, configurations, and licensed small audio samples; exclude outputs |
| Presets | `defaultconfig\` | Include research configuration templates and documentation |
| Documentation | `docs\`, `design\` | Include documentation, final figures, and reproducible figure scripts |
| Project files | `README.md`, `LICENSE` | Include the repository homepage and license |
| Development guidance | `AGENTS.md`, `GEMINI.md`, `CLAUDE.md` | Include only after checking for secrets, private paths, and internal information |
| Python environment | `requirements.txt`, `requirements-desktop.txt`, `setup.py` | Preserve core, desktop, and editable installation requirements |
| Installers | `setup.bat`, `setup.sh` | Preserve Windows and Linux x86_64 installation paths |
| Build and launch | `build.py`, `launcher.py`, `tethys.bat`, `tethys_desktop.spec` | Preserve desktop build, launch, and packaging entry points |
| Test configuration | `pytest.ini` | Preserve test discovery and warning rules |
| Git rules | `.gitignore` | Include rules covering all excluded content below |
| Offline runtime | `tflite_runtime-2.5.0.post1-cp39-cp39-win_amd64.whl`, `tflite_runtime-2.5.0.post1-cp39-cp39-linux_x86_64.whl` | Keep while installation scripts reference these exact files |
| Operations | `scripts\`, `hpc\` | Include reusable scripts, configuration templates, and documentation |
| Windows shortcut | `create_shortcut.vbs` | Include the generator; exclude the generated `.lnk` file |

### Review Before Publication

- Keep reusable Python tools and required fixtures in `tools\`; exclude generated `.xlsx`, `.log`, diagnostic `.txt`, and temporary `.json` files.
- Parameterize `generate_sensitivity_report.py` and move it to `scripts\reports\` before publication.
- Move `_birdnet_latlon_diag.py` to `tools\diagnostics\` or convert it into a formal test.
- Keep only small, licensed, documented samples in `examples\data\`.
- Keep final figures, source scripts, and required source assets in `docs\figure\`; exclude generation logs.
- Publish `tethys_desktop\app\dist\` as a release artifact if a prebuilt frontend is required; do not mix it with source files.

### Excluded Content

- Secrets and local configuration: `.env`, `.mcp.json`, tokens, credentials, absolute data paths, and private server addresses.
- Dependencies and caches: `node_modules\`, `__pycache__\`, `.pytest_cache\`, `.coverage`, and `htmlcov\`.
- Build products: `build\`, `dist\`, `tethys_system.egg-info\`, executables, and installer outputs.
- Analysis products: `examples\output\`, `artifacts\`, batch results, master workbooks, checkpoints, figure caches, and large raw datasets.
- Logs and temporary files: `error.log`, `error_log.txt`, `hpc\check_output.txt`, diagnostic outputs, and one-time repair artifacts.
- Machine-specific shortcuts: `Tethys Desktop.lnk`.
- Editor and agent state: `.vscode\`, `.history\`, `.cursor\`, `.serena\`, `.claude\`, `.codex\`, `.gemini\`, `.qoder\`, and `.taskmaster\`.
- Unreviewed experimental directories: `TESTUI\` and the root `analysis\` directory.
- One-time repair scripts: remove `fix_backslash.py` after the repair is complete.

The bundled TFLite Runtime wheels are currently small and are referenced directly by `setup.bat` and `setup.sh`. If they are moved to a release or artifact registry, update both installers and repeat the end-to-end installation validation before publication.

</details>

## Contributing

1. Reuse existing backends in `tethys_system\` before adding new scientific implementations.
2. Support scientific calculation changes with references, explicit equations, parameter definitions, and focused tests.
3. Run the nearest test file after modifying a module, then run the complete suite.
4. Follow PEP 8 for Python and keep code comments and console output ASCII-safe.
5. Use Conventional Commit prefixes such as `feat:`, `fix:`, `docs:`, and `test:`.

## License

Tethys is distributed under the [MIT License](LICENSE). Third-party models, sample audio, runtime wheels, and data assets may use different licenses; verify their redistribution terms before a public release.

## Acknowledgments

Tethys uses or integrates scikit-maad, librosa, SciPy, BirdNET, YAMNet, FastAPI, Vue.js, SALib, and Optuna. Their maintainers and research communities provide the foundations on which this project is built.

---

<div align="center">

**Tethys Soundscape Analysis System**

Auditable, recoverable, and reproducible soundscape computation

</div>
