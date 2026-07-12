# Tethys Desktop - Icons & Design System

<div align="center">

**Design Philosophy, Icons, and Visual Guidelines**

</div>

---

## Table of Contents

1. [Design Philosophy](#design-philosophy)
2. [Application Icons](#application-icons)
3. [Color System](#color-system)
4. [Typography](#typography)
5. [Component Patterns](#component-patterns)
6. [Animation Guidelines](#animation-guidelines)
7. [Icon Resources](#icon-resources)

---

## Design Philosophy

### Core Principles

Tethys Desktop follows a **Scientific Control Center** aesthetic, designed to evoke:

1. **Authority** - Professional research environment
2. **Precision** - Data-driven scientific accuracy
3. **Depth** - Layered information hierarchy
4. **Mystery** - Discovery and exploration themes

### Design Influences

| Influence             | How it's Applied                    |
| --------------------- | ----------------------------------- |
| Laboratory Interfaces | Clean, structured layouts           |
| Command Centers       | Status indicators, system overview  |
| Astronomical Software | Dark themes, data visualization     |
| Sacred Geometry       | Logo design, mathematical precision |

### Motto & Brand Identity

The Tethys brand is built around the motto:

> **縛碎為一，揭真於光。**  
> _Unity from Chaos. Truth in Radiance._

This reflects the system's purpose: transforming chaotic soundscape data into meaningful scientific insights.

---

## Application Icons

### Main Application Icon

**File**: `tethys_desktop/resources/tethys_icon.png`  
**Format**: PNG with transparency  
**Size**: 1024x1024 (scaled versions generated)

#### Design Elements

```
┌─────────────────────────────────────────┐
│                                         │
│     ◇         ◇                        │
│       ╲     ╱                           │
│         ╲ ╱                             │
│     ╔═══╳═══╗                           │
│     ║ ○   ○ ║  ← Chromatic Circle       │
│     ║ A B C ║    (12 pitch classes)     │
│     ╚═══════╝                           │
│         ╱ ╲                             │
│       ╱     ╲                           │
│     ◇         ◇                        │
│                                         │
│   Sacred Geometry Frame                 │
│   (Overlapping squares/triangles)       │
│                                         │
└─────────────────────────────────────────┘
```

#### Symbolic Meaning

| Element               | Meaning                                    |
| --------------------- | ------------------------------------------ |
| Chromatic Circle      | 12 pitch classes in Western music          |
| Sacred Geometry Frame | Mathematical precision, universal patterns |
| Overlapping Squares   | Harmonic and temporal dimensions (H & T)   |
| Triangles             | Transformation and analysis processes      |
| Teal/Cyan Glow        | Scientific/technological feel              |

#### Color Palette (Main Icon)

| Element      | Color      | Hex       |
| ------------ | ---------- | --------- |
| Background   | Deep Black | `#000000` |
| Outer Frame  | Teal Glow  | `#4DB8B8` |
| Inner Circle | Gold       | `#D4AF37` |
| Text         | Light Teal | `#B0D0D0` |
| Highlights   | Cyan       | `#00CED1` |

---

### Splash Screen Icon

**File**: `tethys_desktop/resources/tethys_splash_icon.png`  
**Format**: PNG with transparency  
**Size**: 512x512

#### Design Elements

A modified version of the main icon optimized for the splash screen:

- **Higher contrast** for visibility on dark background
- **Warm color shift** (yellow/red instead of teal)
- **Simplified details** for quick recognition

#### Color Palette (Splash Icon)

| Element        | Color       | Hex       |
| -------------- | ----------- | --------- |
| Background     | Pure Black  | `#000000` |
| Outer Square   | Gold/Yellow | `#D4AF37` |
| Inner Triangle | Deep Red    | `#8B0000` |
| Circle         | Gold        | `#C9A227` |
| Text           | Warm Gold   | `#D4AF37` |

---

### ICO Format (Windows)

**File**: `tethys_desktop/resources/tethys_icon.ico`  
**Format**: Multi-resolution ICO

Contains resolutions:

- 16x16 (small icons)
- 32x32 (taskbar)
- 48x48 (explorer)
- 64x64 (large icons)
- 128x128 (extra large)
- 256x256 (jumbo)

---

## Color System

### Primary Colors

| Name       | Hex       | RGB          | Use Case           |
| ---------- | --------- | ------------ | ------------------ |
| Deep Space | `#0a0a0f` | 10, 10, 15   | Primary background |
| Dark Slate | `#12121a` | 18, 18, 26   | Surface background |
| Elevated   | `#1a1a24` | 26, 26, 36   | Card background    |
| Gold       | `#D4AF37` | 212, 175, 55 | Primary accent     |
| Copper     | `#8B4513` | 139, 69, 19  | Secondary accent   |

### Semantic Colors

| Name    | Hex       | Use Case                    |
| ------- | --------- | --------------------------- |
| Success | `#4ade80` | Positive status, completion |
| Warning | `#fbbf24` | Caution, pending states     |
| Danger  | `#f87171` | Errors, critical alerts     |
| Info    | `#60a5fa` | Information, links          |

### Text Colors

| Name      | Value                    | Use Case                 |
| --------- | ------------------------ | ------------------------ |
| Primary   | `rgba(255,255,255,0.95)` | Headings, important text |
| Secondary | `rgba(255,255,255,0.7)`  | Body text                |
| Muted     | `rgba(255,255,255,0.5)`  | Labels, hints            |
| Disabled  | `rgba(255,255,255,0.3)`  | Disabled elements        |

### Border Colors

| Name   | Value                    | Use Case         |
| ------ | ------------------------ | ---------------- |
| Subtle | `rgba(255,255,255,0.08)` | Default borders  |
| Light  | `rgba(255,255,255,0.12)` | Hover states     |
| Focus  | `rgba(212,175,55,0.5)`   | Focus indicators |

---

## Typography

### Font Stack

```css
/* Primary font stack */
font-family:
  "Segoe UI",
  /* Windows */ "SF Pro Display",
  /* macOS */ "Helvetica Neue",
  /* Fallback */ Arial,
  sans-serif;

/* Chinese font stack */
font-family:
  "Microsoft JhengHei",
  /* Windows Traditional */ "PingFang SC",
  /* macOS Simplified */ "Noto Sans CJK SC",
  /* Cross-platform */ sans-serif;

/* Monospace font stack */
font-family:
  "Consolas",
  /* Windows */ "Menlo",
  /* macOS */ "Fira Code",
  /* Cross-platform */ monospace;

/* Serif (splash screen quotes) */
font-family:
  "PMingLiU",
  /* Chinese Traditional */ "Microsoft JhengHei",
  /* Chinese Fallback */ "Georgia",
  /* English */ "Times New Roman",
  serif;
```

### Type Scale

| Level | Size | Weight | Use              |
| ----- | ---- | ------ | ---------------- |
| H1    | 32px | 700    | Page titles      |
| H2    | 24px | 600    | Section headers  |
| H3    | 18px | 600    | Card titles      |
| H4    | 15px | 500    | Subsections      |
| Body  | 14px | 400    | Main text        |
| Small | 12px | 400    | Labels, captions |
| Tiny  | 11px | 400    | Timestamps       |

### Letter Spacing

| Context    | Spacing               |
| ---------- | --------------------- |
| Titles     | 0.5px - 1px           |
| Body       | Normal                |
| Labels     | 0.3px                 |
| Brand Text | 6px - 20px (dramatic) |

---

## Component Patterns

### Glass Card

The signature Tethys component style:

```css
.glass-card {
  background: linear-gradient(
    135deg,
    rgba(255, 255, 255, 0.05) 0%,
    rgba(255, 255, 255, 0.02) 100%
  );
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 12px;
  box-shadow:
    0 4px 30px rgba(0, 0, 0, 0.1),
    inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
```

### Primary Button

```css
.btn-primary {
  background: linear-gradient(135deg, #d4af37 0%, #8b4513 100%);
  color: #000;
  font-weight: 600;
  padding: 10px 24px;
  border-radius: 8px;
  border: none;
  text-transform: uppercase;
  letter-spacing: 1px;
  transition: all 0.2s ease;
}

.btn-primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 25px rgba(212, 175, 55, 0.3);
}
```

### Status Badge

```css
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 9999px;
  font-size: 11px;
  font-weight: 500;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.badge-success {
  background: rgba(74, 222, 128, 0.15);
  color: #4ade80;
  border: 1px solid rgba(74, 222, 128, 0.3);
}

.badge-warning {
  background: rgba(251, 191, 36, 0.15);
  color: #fbbf24;
  border: 1px solid rgba(251, 191, 36, 0.3);
}

.badge-danger {
  background: rgba(248, 113, 113, 0.15);
  color: #f87171;
  border: 1px solid rgba(248, 113, 113, 0.3);
}
```

### Input Field

```css
.input-field {
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
  padding: 10px 14px;
  color: rgba(255, 255, 255, 0.9);
  font-size: 14px;
  transition: all 0.2s ease;
}

.input-field:focus {
  outline: none;
  border-color: rgba(212, 175, 55, 0.5);
  box-shadow: 0 0 0 3px rgba(212, 175, 55, 0.1);
}
```

---

## Animation Guidelines

### Timing Functions

```css
/* Smooth ease for UI transitions */
--ease-smooth: cubic-bezier(0.4, 0, 0.2, 1);

/* Bounce for attention-grabbing */
--ease-bounce: cubic-bezier(0.16, 1, 0.3, 1);

/* Quick ease for micro-interactions */
--ease-quick: cubic-bezier(0.25, 0, 0.5, 1);
```

### Duration Guidelines

| Interaction            | Duration   |
| ---------------------- | ---------- |
| Micro (hover, focus)   | 150-200ms  |
| Small (button, toggle) | 200-300ms  |
| Medium (panel, modal)  | 300-400ms  |
| Large (page, splash)   | 500-800ms  |
| Dramatic (splash exit) | 800-1200ms |

### Splash Screen Animations

```css
/* Logo entrance */
.logo-container {
  opacity: 0;
  transform: scale(0.85);
  transition: all 1.2s var(--ease-bounce);
}

.logo-container.visible {
  opacity: 1;
  transform: scale(1);
}

/* Brand text entrance */
.brand-container {
  opacity: 0;
  transform: translateY(15px);
  transition: all 0.9s var(--ease-bounce);
}

.brand-container.visible {
  opacity: 1;
  transform: translateY(0);
}

/* Quote entrance */
.quote {
  opacity: 0;
  transform: translateY(12px);
  transition: all 0.8s var(--ease-bounce);
}

.quote.visible {
  opacity: 1;
  transform: translateY(0);
}

/* Full screen fade out */
.splash-screen.fade-out {
  opacity: 0;
  transition: opacity 0.8s var(--ease-smooth);
}
```

---

## Icon Resources

### Lucide Icons

Tethys uses [Lucide Icons](https://lucide.dev/) for UI icons:

```typescript
import {
  Globe, // Map view
  LayoutGrid, // Dashboard
  AudioWaveform, // Waveform
  BarChart3, // Spectrogram
  Activity, // Acoustic indices
  Bird, // Species
  Zap, // Events
  Grid3X3, // H-T metrics
  SlidersVertical, // Sensitivity
  Layers, // Batch
  FileSpreadsheet, // Results
  GitCompare, // Comparison
} from "lucide-vue-next";
```

### Icon Sizing

| Context         | Size | Color               |
| --------------- | ---- | ------------------- |
| Navigation tabs | 18px | White @ 0.7 opacity |
| Active nav tab  | 18px | Gold accent         |
| Card headers    | 16px | White @ 0.6 opacity |
| Inline text     | 14px | Inherit             |
| Buttons         | 16px | Inherit             |

---

## Design Assets Summary

### File Locations

```
tethys_desktop/resources/
├── tethys_icon.png        # Main icon (1024x1024)
├── tethys_icon.ico        # Windows ICO (multi-res)
└── tethys_splash_icon.png # Splash icon (512x512)

tethys_desktop/app/src/assets/
└── tethys_splash_icon.png # Copy for Vite bundling
```

### Regenerating Icons

To regenerate ICO from PNG:

```powershell
# Using ImageMagick
magick convert tethys_icon.png -define icon:auto-resize=256,128,64,48,32,16 tethys_icon.ico
```

### Color Extraction

Primary brand colors extracted from icons:

| Source      | Primary   | Secondary | Accent    |
| ----------- | --------- | --------- | --------- |
| Main Icon   | `#4DB8B8` | `#D4AF37` | `#00CED1` |
| Splash Icon | `#D4AF37` | `#8B0000` | `#C9A227` |

---

<div align="center">

**Tethys Desktop** · Design System v1.0

</div>
