# Tethys Desktop UI Documentation

<div align="center">

<img src="../../tethys_desktop/resources/tethys_icon.png" alt="Tethys Icon" width="180"/>

**Tethys Desktop - Scientific Control System**

_A modern Vue 3 + FastAPI desktop application for soundscape analysis_

</div>

---

## Overview

The Tethys Desktop UI is a professional-grade graphical interface designed for researchers and ecologists. It provides intuitive access to all analysis capabilities of the Tethys Soundscape Analysis System through a visually rich, scientifically-oriented interface.

---

## Documentation Index

### Interface Documentation

| Document                                              | Description                             | Language |
| ----------------------------------------------------- | --------------------------------------- | -------- |
| [Interface Overview (EN)](./Interface_Overview_EN.md) | Complete UI architecture and components | English  |
| [Interface Overview (CN)](./Interface_Overview_CN.md) | 完整的界面架构与组件说明                | 中文     |

### Views & Functionality

| Document                                | Description                      | Language |
| --------------------------------------- | -------------------------------- | -------- |
| [Views Guide (EN)](./Views_Guide_EN.md) | All views detailed documentation | English  |
| [Views Guide (CN)](./Views_Guide_CN.md) | 所有视图详细文档                 | 中文     |

### Design System

| Document                                | Description                           |
| --------------------------------------- | ------------------------------------- |
| [Icons & Design](./Icons_And_Design.md) | Design philosophy, icons, and styling |

---

## Quick Reference

### Application Structure

```
Tethys Desktop
├── TopBar           # Navigation tabs (Map, Dashboard, Views...)
├── LeftRail         # Project & site management
├── MainContent      # Active view rendering
├── RightRail        # Configuration & quick settings
└── BottomBar        # System status & resources
```

### Available Views

| View             | Purpose                        | Icon     |
| ---------------- | ------------------------------ | -------- |
| World Map        | Geographic site selection      | Globe    |
| Dashboard        | Analysis overview & status     | Grid     |
| Waveform         | Audio waveform visualization   | Wave     |
| Spectrogram      | Frequency-time spectrogram     | Spectrum |
| Acoustic Indices | MAAD ecological indices        | Chart    |
| Species          | ML-based species detection     | Bird     |
| Events           | Sound event detection          | Sound    |
| H-T Metrics      | Harmonic-Temporal analysis     | Matrix   |
| Sensitivity      | Parameter sensitivity analysis | Sliders  |
| Batch Process    | Bulk analysis execution        | Stack    |
| Results          | Output browsing & export       | Table    |
| Comparison       | Multi-site comparison          | Compare  |

---

## Technology Stack

| Component | Technology          | Description                  |
| --------- | ------------------- | ---------------------------- |
| Frontend  | Vue 3 + TypeScript  | Reactive UI framework        |
| Styling   | CSS + Glassmorphism | Modern glass-effect design   |
| State     | Pinia               | Centralized state management |
| Routing   | Vue Router          | SPA navigation               |
| Backend   | FastAPI (Python)    | REST API + WebSocket         |
| Bridge    | pywebview           | Native window wrapper        |
| i18n      | vue-i18n            | English/Chinese localization |

---

## Design Philosophy

The Tethys UI follows a **scientific control center** aesthetic, inspired by:

- Research laboratory interfaces
- Command and control systems
- Modern data visualization dashboards

Key design principles:

1. **Clarity** - Information hierarchy with clear visual separation
2. **Efficiency** - Quick access to frequently used functions
3. **Depth** - Glassmorphism effects for visual hierarchy
4. **Professionalism** - Muted colors with accent highlights

---

## Splash Screen

On application start, Tethys displays a branded splash screen featuring:

- **Splash Icon** - Sacred geometry design with chromatic circle
- **Brand Text** - "TETHYS SYSTEM" in gold typography
- **Motto** - "縛碎為一，揭真於光。" (Unity from Chaos. Truth in Radiance.)

The splash sequence includes smooth fade animations before revealing the main interface.

---

<div align="center">

**Tethys Desktop UI** · Documentation v1.0

_Scientific soundscape research made accessible_

</div>
