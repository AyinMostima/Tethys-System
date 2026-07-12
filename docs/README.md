# Tethys Documentation Index

> Comprehensive documentation for the Tethys Soundscape Analysis System.

---

## Quick Start

| Document                                  | Description                              |
| ----------------------------------------- | ---------------------------------------- |
| [Installation (EN)](./Installation_EN.md) | Environment setup and dependency install |
| [Quick Start (EN)](./QuickStart_EN.md)    | First analysis in 5 minutes              |

---

## Core Documentation

### Architecture

| Document                                  | Language | Description                                           |
| ----------------------------------------- | -------- | ----------------------------------------------------- |
| [Architecture (EN)](./Architecture_EN.md) | EN       | Full system architecture, module inventory, data flow |
| [Architecture (CN)](./Architecture_CN.md) | CN       | System architecture (Chinese version)                 |

**Architecture Deep Dive** (5-part series in `docs/Architecture/`):

| Document                                                                         | Description                             |
| -------------------------------------------------------------------------------- | --------------------------------------- |
| [01 System Overview](./Architecture/01_System_Overview.md)                       | High-level components and design        |
| [02 Computational Architecture](./Architecture/02_Computational_Architecture.md) | Compute engine and processing pipeline  |
| [03 Data Pipeline and Flow](./Architecture/03_Data_Pipeline_and_Flow.md)         | Data flow, checkpointing, I/O formats   |
| [04 Algorithmic Core](./Architecture/04_Algorithmic_Core.md)                     | Core algorithms (Fourier Balance, PCEN) |
| [05 Validation and Robustness](./Architecture/05_Validation_and_Robustness.md)   | Quality gating, error handling          |
| [PPT Materials](./Architecture/PPT_Materials.md)                                 | Presentation materials and figures      |

### Configuration

| Document                                    | Language | Description                            |
| ------------------------------------------- | -------- | -------------------------------------- |
| [Configuration (EN)](./Configuration_EN.md) | EN       | Complete configuration reference guide |
| [Configuration (CN)](./Configuration_CN.md) | CN       | Configuration guide (Chinese version)  |

### Theory and Metrics

| Document                                | Language | Description                                 |
| --------------------------------------- | -------- | ------------------------------------------- |
| [H-T Metrics (EN)](./H_T_Metrics_EN.md) | EN       | Harmonic (H) and Temporal (T) metric theory |
| [H-T Metrics (CN)](./H_T_Metrics_CN.md) | CN       | H-T metrics (Chinese version)               |
| [Theory](./Theory.md)                   | EN       | Theoretical foundations                     |

---

## Feature Guides

| Document                                                  | Language | Description                            |
| --------------------------------------------------------- | -------- | -------------------------------------- |
| [Segmented Analysis (EN)](./Segmented_Analysis_EN.md)     | EN       | Per-segment metric computation guide   |
| [Segmented Analysis (CN)](./Segmented_Analysis_CN.md)     | CN       | Segmented analysis (Chinese version)   |
| [Sensitivity Analysis (EN)](./Sensitivity_Analysis_EN.md) | EN       | Parameter sensitivity study guide      |
| [Sensitivity Analysis (CN)](./Sensitivity_Analysis_CN.md) | CN       | Sensitivity analysis (Chinese version) |

---

## Desktop Application & API

| Document                                                 | Language | Description                     |
| -------------------------------------------------------- | -------- | ------------------------------- |
| [API Reference](./API_Reference.md)                      | EN       | REST API endpoint documentation |
| [UI README](./UI/README.md)                              | EN       | Desktop app UI overview         |
| [Interface Overview (EN)](./UI/Interface_Overview_EN.md) | EN       | UI interface design             |
| [Interface Overview (CN)](./UI/Interface_Overview_CN.md) | CN       | UI interface (Chinese version)  |
| [Views Guide (EN)](./UI/Views_Guide_EN.md)               | EN       | Desktop views and navigation    |
| [Views Guide (CN)](./UI/Views_Guide_CN.md)               | CN       | Views guide (Chinese version)   |
| [Icons and Design](./UI/Icons_And_Design.md)             | EN       | Icon assets and design system   |

---

## Reference

| Document                                       | Description                        |
| ---------------------------------------------- | ---------------------------------- |
| [User Guide (CN)](./UserGuide_CN.md)           | Complete user guide (Chinese)      |
| [CHANGELOG](./CHANGELOG.md)                    | Version history and release notes  |
| [tETHYS Note](./tETHYS.md)                     | Project naming and concept         |
| [Code Docs Generator](./generate_code_docs.py) | Auto-gen code documentation script |

---

## Architecture Diagram Gallery

All architecture diagrams are located in `docs/Architecture/`:

- `tethys_system_architecture.png` -- System architecture overview
- `tethys_class_hierarchy.png` -- Class hierarchy diagram
- `tethys_tech_stack.png` -- Technology stack
- `tethys_validation_pipeline.png` -- Validation pipeline
- `nature_main_architecture.png` -- Nature-style architecture figure
- `nature_data_flow.png` -- Data flow diagram
- `nature_h_metrics_pipeline.png` -- H-metrics pipeline
- `nature_t_metrics_pipeline.png` -- T-metrics pipeline
- `nature_checkpoint_mechanism.png` -- Checkpoint mechanism
- `nature_class_hierarchy.png` -- Class hierarchy (Nature-style)
- `nature_summary_figure.png` -- Summary figure
- `nature_tech_stack_clean.png` -- Clean tech stack figure
- `nature_validation_framework.png` -- Validation framework
