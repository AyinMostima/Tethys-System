# Tethys Desktop - Interface Overview

<div align="center">

**Complete Guide to the Tethys Desktop User Interface**

</div>

---

## Table of Contents

1. [Application Architecture](#application-architecture)
2. [Launch Process](#launch-process)
3. [Main Layout Components](#main-layout-components)
4. [Navigation System](#navigation-system)
5. [Theme & Visual Design](#theme--visual-design)
6. [Internationalization](#internationalization)

---

## Application Architecture

Tethys Desktop is a hybrid application combining:

- **Vue 3 Frontend** - Modern reactive UI built with Composition API
- **FastAPI Backend** - Python-based REST API wrapping `tethys_system`
- **pywebview Window** - Native desktop window with browser renderer
- **Split Process** - Launcher manages API and UI as separate processes

### Technical Stack

```
┌─────────────────────────────────────────────────────────────┐
│                     Tethys Desktop                          │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────────────────────────────────────────────┐   │
│  │              Vue 3 Frontend (Port 1420)             │   │
│  │  ┌───────────┬───────────┬───────────┬──────────┐  │   │
│  │  │   Pinia   │ Vue Router│  vue-i18n │  Vite    │  │   │
│  │  │   State   │ Navigation│  Locales  │  Build   │  │   │
│  │  └───────────┴───────────┴───────────┴──────────┘  │   │
│  └─────────────────────────────────────────────────────┘   │
│                           ▲                                 │
│                           │ HTTP/WS                         │
│                           ▼                                 │
│  ┌─────────────────────────────────────────────────────┐   │
│  │           FastAPI Backend (Port 17890)              │   │
│  │  ┌───────────┬───────────┬───────────┬──────────┐  │   │
│  │  │  Routers  │ Services  │ WebSocket │ tethys_  │  │   │
│  │  │  (REST)   │  (Logic)  │ (Status)  │ system   │  │   │
│  │  └───────────┴───────────┴───────────┴──────────┘  │   │
│  └─────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────┤
│                    pywebview Window                         │
│              (Native Chrome/EdgeWebView2)                   │
└─────────────────────────────────────────────────────────────┘
```

---

## Launch Process

### Splash Screen

When Tethys launches, a branded splash screen is displayed:

1. **Background** - Deep black with subtle radial gradient
2. **Logo Animation** - Splash icon fades in with scale effect (0.8s)
3. **Brand Text** - "TETHYS SYSTEM" appears with slide-up animation
4. **Motto Display**:
   - Chinese: 「縛碎為一，揭真於光。」
   - English: "Unity from Chaos. Truth in Radiance."
5. **Fade Transition** - Smooth 0.8s fade to main interface

### Startup Sequence

```mermaid
sequenceDiagram
    participant L as Launcher
    participant API as FastAPI
    participant UI as Vue Frontend
    participant W as pywebview

    L->>L: Setup Windows AppID
    L->>L: Clean ports (17890, 1420)
    L->>API: Start conda run tethys_api
    L->>UI: Start http.server (dist/)
    L->>API: Wait for /health
    L->>UI: Wait for UI ready
    L->>W: Create webview window
    W->>W: Set window icon
    W->>UI: Load UI_URL
    UI->>UI: Show SplashScreen
    UI->>UI: Main App Ready
```

---

## Main Layout Components

The application uses a structured layout with five main regions:

```
┌──────────────────────────────────────────────────────────┐
│                        TopBar                             │
│  [Map] [Dashboard] [Waveform] [Spectrogram] [Acoustic...]│
├─────────┬────────────────────────────────────┬───────────┤
│         │                                    │           │
│ LeftRail│           MainContent              │ RightRail │
│         │                                    │           │
│ Project │      (Active View Rendered)        │  Config   │
│ Manager │                                    │  Panel    │
│         │                                    │           │
│  Sites  │                                    │  Quick    │
│  List   │                                    │ Settings  │
│         │                                    │           │
├─────────┴────────────────────────────────────┴───────────┤
│                       BottomBar                           │
│  [System Status] [GPU] [Memory] [API Status] [Language]  │
└──────────────────────────────────────────────────────────┘
```

### TopBar (`components/TopBar.vue`)

The top navigation bar provides:

- **Mode Tabs** - Primary view switching (Map, Dashboard, Waveform, etc.)
- **Active Tab Indicator** - Glowing accent on selected view
- **Responsive Layout** - Horizontal tab scrolling on smaller screens

### LeftRail (`components/LeftRail.vue`)

Left sidebar for project and data management:

- **Project Selector** - Dropdown to switch between projects
- **Site List** - Available analysis sites with status indicators
- **Multi-Select Panel** - Batch site selection tools
- **Data Sources** - Audio directory management

### RightRail (`components/RightRail.vue`)

Right sidebar for configuration:

- **Configuration Panel** - Context-sensitive settings
- **Quick Adjustments** - Batch size, device selection
- **Preset Selector** - Quick preset switching
- **System Checks** - Readiness indicators

### MainContent (`layouts/AppLayout.vue`)

Central content area:

- **Router View** - Dynamically renders the active view
- **Transition Effects** - Smooth fade transitions between views
- **Responsive Sizing** - Fills available space

### BottomBar (`components/BottomBar.vue`)

Status bar at the bottom:

- **System Status** - Overall system readiness
- **GPU Status** - CUDA availability (if configured)
- **Memory Usage** - Current memory consumption
- **API Status** - Backend connection status
- **Language Switcher** - English/Chinese toggle

---

## Navigation System

### Primary Navigation (TopBar Tabs)

| Tab         | View            | Icon            | Description                              |
| ----------- | --------------- | --------------- | ---------------------------------------- |
| Map         | MapView         | Globe           | Interactive world map for site selection |
| Dashboard   | DashboardView   | LayoutGrid      | Analysis overview and statistics         |
| Waveform    | WaveformView    | AudioWaveform   | Audio waveform visualization             |
| Spectrogram | SpectrogramView | BarChart3       | Frequency-time spectrogram display       |
| Acoustic    | AcousticView    | Activity        | MAAD acoustic indices results            |
| Species     | SpeciesView     | Bird            | ML species detection (BirdNET/YAMNet)    |
| Events      | EventsView      | Zap             | Sound event classification               |
| H-T         | HTMetricsView   | Grid3X3         | Harmonic-Temporal matrix                 |
| Sensitivity | SensitivityView | SlidersVertical | Parameter sensitivity analysis           |
| Batch       | BatchView       | Layers          | Batch processing management              |
| Results     | ResultsView     | FileSpreadsheet | Output file browser                      |
| Comparison  | ComparisonView  | GitCompare      | Multi-site comparison                    |

### Vue Router Configuration

Routes are defined in `router/index.ts`:

```typescript
const routes = [
  { path: "/", redirect: "/map" },
  { path: "/map", name: "Map", component: MapView },
  { path: "/dashboard", name: "Dashboard", component: DashboardView },
  { path: "/waveform", name: "Waveform", component: WaveformView },
  // ... additional routes
];
```

---

## Theme & Visual Design

### Color Palette

The interface uses a dark theme with accent colors:

| Element              | Color      | Hex                      |
| -------------------- | ---------- | ------------------------ |
| Background (Primary) | Deep Space | `#0a0a0f`                |
| Background (Surface) | Dark Slate | `#12121a`                |
| Background (Card)    | Elevated   | `#1a1a24`                |
| Border               | Subtle     | `rgba(255,255,255,0.08)` |
| Accent (Primary)     | Gold       | `#D4AF37`                |
| Accent (Secondary)   | Copper     | `#8B4513`                |
| Text (Primary)       | White      | `rgba(255,255,255,0.95)` |
| Text (Secondary)     | Muted      | `rgba(255,255,255,0.6)`  |
| Success              | Green      | `#4ade80`                |
| Warning              | Amber      | `#fbbf24`                |
| Danger               | Red        | `#f87171`                |

### Glassmorphism Effects

Cards and panels use glass-effect styling:

```css
.glass-card {
  background: linear-gradient(
    135deg,
    rgba(255, 255, 255, 0.05) 0%,
    rgba(255, 255, 255, 0.02) 100%
  );
  backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 12px;
}
```

### Typography

| Element  | Font                          | Size    | Weight  |
| -------- | ----------------------------- | ------- | ------- |
| Headings | Segoe UI / SF Pro             | 18-32px | 600-700 |
| Body     | Segoe UI / SF Pro             | 13-15px | 400     |
| Labels   | Segoe UI / SF Pro             | 11-12px | 500     |
| Code     | Consolas / Menlo              | 13px    | 400     |
| Chinese  | Microsoft JhengHei / PingFang | Varies  | 400-600 |

---

## Internationalization

Tethys Desktop supports bilingual operation:

### Supported Locales

| Locale               | Code    | Description      |
| -------------------- | ------- | ---------------- |
| English (US)         | `en-US` | Default language |
| Chinese (Simplified) | `zh-CN` | 简体中文         |

### i18n Implementation

The application uses `vue-i18n` for translations:

```typescript
// i18n/index.ts
import { createI18n } from "vue-i18n";
import enUS from "./locales/en-US.json";
import zhCN from "./locales/zh-CN.json";

export const i18n = createI18n({
  legacy: false,
  locale: "en-US",
  messages: { "en-US": enUS, "zh-CN": zhCN },
});
```

### Using Translations

In components:

```vue
<template>
  <h1>{{ t("nav.dashboard") }}</h1>
</template>

<script setup>
import { useI18n } from "vue-i18n";
const { t } = useI18n();
</script>
```

### Switching Language

The `LanguageSwitcher.vue` component allows runtime language switching:

- Located in BottomBar
- Toggle between EN/CN
- Persists preference to localStorage

---

## Keyboard Shortcuts

| Shortcut | Action          |
| -------- | --------------- |
| `Ctrl+1` | Go to Map View  |
| `Ctrl+2` | Go to Dashboard |
| `Ctrl+R` | Run Analysis    |
| `Ctrl+,` | Open Settings   |
| `F5`     | Refresh Data    |
| `Esc`    | Close Modal     |

---

## Responsive Behavior

The interface adapts to different window sizes:

| Breakpoint | Behavior                |
| ---------- | ----------------------- |
| < 1024px   | Rails collapse to icons |
| < 768px    | Single column layout    |
| > 1440px   | Extended panel widths   |

Minimum recommended resolution: **1024 x 600**

---

<div align="center">

**Tethys Desktop** · Interface Overview v1.0

</div>
