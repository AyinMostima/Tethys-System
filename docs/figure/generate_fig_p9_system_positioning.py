"""
Figure: Tethys System Positioning - Four Pillars (Chinese version)
Output: docs/figure/fig_p9_system_positioning.pdf + .png
Style:  Nature journal figure conventions, Chinese text, Microsoft YaHei font
Layout: 9:16 vertical / 2x2 grid for PPT left/right placement
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyArrowPatch

# ---------------------------------------------------------------------------
# Output directory
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(SCRIPT_DIR, "fig_p9_system_positioning.pdf")
OUT_PNG = os.path.join(SCRIPT_DIR, "fig_p9_system_positioning.png")

# ---------------------------------------------------------------------------
# Font configuration (Standard sans-serif for publication)
# ---------------------------------------------------------------------------
plt.rcParams.update({
    "font.family":     ["Arial", "sans-serif"],
    "font.size":       8,
    "figure.dpi":      300,
    "savefig.dpi":     300,
    "pdf.fonttype":    42,
    "ps.fonttype":     42,
})

# ---------------------------------------------------------------------------
# Colors (Nature style exact scientific palette from reference image)
# ---------------------------------------------------------------------------
C_BG        = "#FFFFFF"
C_PANEL     = "#F8F9FA"
C_GRID      = "#E9ECEF"
C_TEXT_DARK = "#212529"
C_TEXT_MID  = "#495057"
C_ACCENT    = "#6F6F6F"  # Neutral Gray for external audio node
C_ARROW     = "#868E96"  # Refined arrow color

PILLAR_COLORS = {
    "eco": {"border": "#00A087", "fill": "#E5F4F2"},  # Nature Teal
    "mir": {"border": "#4DBBD5", "fill": "#EBF7F9"},  # Nature Cyan
    "ht":  {"border": "#3C5488", "fill": "#EAECF2"},  # Nature Dark Blue
    "ai":  {"border": "#E64B35", "fill": "#FBEAE7"},  # Nature Red
}

FIG_W, FIG_H = 9.0, 16.0
fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor=C_BG)
ax  = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")
ax.set_facecolor(C_BG)

def roundbox(ax, x, y, w, h, face, edge=None, lw=1.0, alpha=1.0, zorder=2, radius=0.010, ls="-"):
    patch = mpatches.FancyBboxPatch(
        (x, y), w, h,
        boxstyle=mpatches.BoxStyle("Round", pad=radius),
        facecolor=face, edgecolor=edge if edge else face,
        linewidth=lw, alpha=alpha, zorder=zorder,
        linestyle=ls, transform=ax.transAxes, clip_on=False,
    )
    ax.add_patch(patch)
    return patch

def label(ax, x, y, s, size=8, color=C_TEXT_DARK, ha="center", va="center", weight="bold", style="normal", zorder=6):
    return ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va, fontweight=weight, fontstyle=style, transform=ax.transAxes, zorder=zorder)

def arr(ax, x0, y0, x1, y1, color="#868E96", lw=2.0, ms=15, zorder=3):
    patch = FancyArrowPatch(
        (x0, y0), (x1, y1),
        arrowstyle="-|>",
        color=color, linewidth=lw, mutation_scale=ms,
        transform=ax.transAxes, zorder=zorder, clip_on=False,
    )
    ax.add_patch(patch)

# ===========================================================================
# 1. Central Audio File node (Title banner removed)
# ===========================================================================
NX, NY = 0.50, 0.88
NW, NH = 0.36, 0.04
roundbox(ax, NX - NW/2, NY - NH/2, NW, NH, "#F8F9FA", edge=C_ACCENT, lw=2.0, radius=0.010, zorder=6)
label(ax, NX, NY + 0.008, "Single Audio File", size=18, color=C_ACCENT, weight="bold")
label(ax, NX, NY - 0.010, "(.wav / .flac)", size=14, color=C_TEXT_MID, weight="bold")

# ===========================================================================
# 3. Backbone Grid
# ===========================================================================
BUS_COLOR = C_ARROW
# Main downward spine (from bottom of Audio Node edge (0.85) to above Wrapper)
ax.plot([0.5, 0.5], [0.85, 0.28], color=BUS_COLOR, lw=2.0, zorder=1)

# Central Spine Drop arrow into main wrapper
arr(ax, 0.50, 0.28, 0.50, 0.265, color=BUS_COLOR, lw=2.0, ms=20, zorder=5)

# Branches Row 1
ax.plot([0.255, 0.745], [0.81, 0.81], color=BUS_COLOR, lw=2.0, zorder=1)
arr(ax, 0.255, 0.81, 0.255, 0.775, color=BUS_COLOR, lw=2.0, ms=15, zorder=5)
arr(ax, 0.745, 0.81, 0.745, 0.775, color=BUS_COLOR, lw=2.0, ms=15, zorder=5)

# Branches Row 2
ax.plot([0.255, 0.745], [0.55, 0.55], color=BUS_COLOR, lw=2.0, zorder=1)
arr(ax, 0.255, 0.55, 0.255, 0.535, color=BUS_COLOR, lw=2.0, ms=15, zorder=5)
arr(ax, 0.745, 0.55, 0.745, 0.535, color=BUS_COLOR, lw=2.0, ms=15, zorder=5)

# ===========================================================================
# ===========================================================================
# 3. Four Pillars
# ===========================================================================
PILLARS = [
    {
        "key": "eco",
        "title": "Classic Ecoacoustics",
        "sub": "MAAD / scipy",
        "items": [
            "ACI  ADI  BI  NDSI",
            "BIO  Ht  LEQf",
            "Spectral / Temporal Indices"
        ],
        "x": 0.05,
        "y": 0.59
    },
    {
        "key": "mir",
        "title": "MIR / Rhythm & Harmony",
        "sub": "librosa / In-house",
        "items": [
            "Chord Sequence (HMM-smoothed)",
            "Tempo  Beat  Dissonance",
            "Tonnetz  Chroma"
        ],
        "x": 0.54,
        "y": 0.59
    },
    {
        "key": "ht",
        "title": "Harmonic Topology",
        "sub": "Quinn 2006 / Lewin 2001",
        "items": [
            "Fourier Balance F(12,b)",
            "H1-H6 Scalar Metrics",
            "N-TET Microtonal Ext."
        ],
        "x": 0.05,
        "y": 0.35
    },
    {
        "key": "ai",
        "title": "AI Tagging & Segmentation",
        "sub": "BirdNET / YAMNet",
        "items": [
            "Species Prob. Vectors",
            "Temporal Segments",
            "Segmented Feature Agg."
        ],
        "x": 0.54,
        "y": 0.35
    },
]
CARD_W, CARD_H = 0.41, 0.170

for p in PILLARS:
    col = PILLAR_COLORS[p["key"]]
    cx, cy = p["x"], p["y"]
    
    # Body (Unified rounded box without PPT-style header strip)
    roundbox(ax, cx, cy, CARD_W, CARD_H, col["fill"], edge=col["border"], lw=1.5, radius=0.010, zorder=4)
    
    # Texts inside the card
    label(ax, cx + CARD_W/2, cy + CARD_H - 0.022, p["title"], size=17, color=col["border"], weight="bold")
    label(ax, cx + CARD_W/2, cy + CARD_H - 0.045, p["sub"], size=13, color=C_TEXT_MID, weight="bold", style="normal")
    
    iy = cy + 0.095
    for item in p["items"]:
        ax.text(cx + 0.035, iy, "•  " + item, fontsize=14, color=C_TEXT_DARK, va="center", ha="left", weight="bold", transform=ax.transAxes, zorder=6)
        iy -= 0.030
        
# ===========================================================================
# 4. Badges (Straddling the bottom card edges!)
# ===========================================================================
BADGE_W, BADGE_H = 0.38, 0.026
BADGE_R = 0.010

# MIR Badge (Row 1 Right)
_mir_cx = PILLARS[1]["x"] + CARD_W/2
_mir_cy = PILLARS[1]["y"]
roundbox(ax, _mir_cx - BADGE_W/2, _mir_cy - BADGE_H/2, BADGE_W, BADGE_H, 
         PILLAR_COLORS["mir"]["border"], alpha=1.0, edge="none", zorder=7, radius=BADGE_R)
label(ax, _mir_cx, _mir_cy, "T Metrics (Event Density)", size=12, color="#FFFFFF", weight="bold", zorder=8)

# HT Badge (Row 2 Left)
_ht_cx = PILLARS[2]["x"] + CARD_W/2
_ht_cy = PILLARS[2]["y"]
roundbox(ax, _ht_cx - BADGE_W/2, _ht_cy - BADGE_H/2, BADGE_W, BADGE_H, 
         PILLAR_COLORS["ht"]["border"], alpha=1.0, edge="none", zorder=7, radius=BADGE_R)
label(ax, _ht_cx, _ht_cy, "H Metrics (Harmonic Topology)", size=12, color="#FFFFFF", weight="bold", zorder=8)

# ===========================================================================
# 5. Wrapper & Outputs
# ===========================================================================
WRAPPER_Y, WRAPPER_H = 0.025, 0.230
roundbox(ax, 0.03, WRAPPER_Y, 0.94, WRAPPER_H, C_BG, edge=C_ACCENT, lw=1.0, radius=0.010, zorder=2, ls="--")
label(ax, 0.50, WRAPPER_Y + WRAPPER_H - 0.022, "Unified Framework Output", size=18, color=C_ACCENT, weight="bold")

OUTPUTS = [
    {"title": "Master Results Table", "sub": "Full metrics (row per file)"},
    {"title": "Segmented Payload", "sub": "Per-segment features (JSON)"},
    {"title": "Provenance Metadata", "sub": "Parameters for reproducibility"},
    {"title": "Sensitivity Analysis", "sub": "Robustness validation reports"},
]
OUT_W, OUT_H = 0.420, 0.065
out_coords = [(0.05, 0.150), (0.53, 0.150), (0.05, 0.05), (0.53, 0.05)]
OUTPUT_KEYS = ["eco", "mir", "ht", "ai"]

for i, (out, key) in enumerate(zip(OUTPUTS, OUTPUT_KEYS)):
    ox, oy = out_coords[i]
    col = PILLAR_COLORS[key]
    
    # Output box
    roundbox(ax, ox, oy, OUT_W, OUT_H, face=col["fill"], edge=col["border"], lw=1.2, radius=0.010, zorder=5)
    
    label(ax, ox + OUT_W/2, oy + OUT_H*0.65, out["title"], size=15, color=col["border"], weight="bold")
    label(ax, ox + OUT_W/2, oy + OUT_H*0.28, out["sub"], size=12, color=C_TEXT_MID, weight="bold")

# ===========================================================================
# Save
# ===========================================================================
fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight", facecolor=C_BG)
fig.savefig(OUT_PNG, format="png", bbox_inches="tight", facecolor=C_BG, dpi=300)
plt.close(fig)
print("[OK] Saved Tethys System Positioning Figure (Vertical - Ultra Clean).")
