"""
Figure: THP / TMI Quality Gating (Chinese, Nature-style, 16:5)
Coordinate budget (strict non-overlap):
  Title   y=[0.87,0.98]
  Left    x=[0.01,0.33]  y=[0.03,0.85]
  Mid     x=[0.35,0.64]  y=[0.03,0.85]
  Right   x=[0.66,0.99]  y=[0.03,0.85]
"""
import os, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(SCRIPT_DIR, "fig_quality_gating.pdf")
OUT_PNG = os.path.join(SCRIPT_DIR, "fig_quality_gating.png")

plt.rcParams.update({
    "font.family": ["Arial", "sans-serif"],
    "font.size": 12, "figure.dpi": 300, "savefig.dpi": 300,
    "font.weight": "bold",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})

# -- Colors (NPG Palette) --
C_BG = "#FFFFFF"; C_PANEL = "#F8F9FA"; C_GRID = "#F0F2F5"
C_TD = "#212529"; C_TM = "#495057"; C_TL = "#868E96"
C_AC = "#3C5488"  # Dark Blue
C_BD = "#E2E8F0"
C_GR = "#00A087"  # Teal (Pass)
C_AM = "#F39B7F"  # Light Red/Orange (Warn)
C_RD = "#E64B35"  # Red (Fail)
C_GR_BG = "#E5F5F3"; C_AM_BG = "#FEF5F2"; C_RD_BG = "#FDF0EE"
C_M1 = "#4DBBD5"; C_M2 = "#8491B4"
MONO = ["Consolas", "Courier New", "monospace"]
SANS = ["Arial", "sans-serif"]

fig = plt.figure(figsize=(16, 4.3), facecolor=C_BG)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off"); ax.set_facecolor(C_BG)

def rbox(x, y, w, h, fc, ec=None, lw=1, zorder=2, rad=0.010):
    ax.add_patch(FancyBboxPatch((x,y), w, h,
        boxstyle=mpatches.BoxStyle("Round", pad=rad),
        facecolor=fc, edgecolor=ec or fc, linewidth=lw,
        zorder=zorder, transform=ax.transAxes, clip_on=False))

def T(x, y, s, sz=11, c=C_TD, ha="center", va="center",
      wt="normal", zo=6, fam=None):
    kw = dict(fontsize=sz, color=c, ha=ha, va=va, fontweight=wt,
              transform=ax.transAxes, zorder=zo)
    if fam: kw["fontfamily"] = fam
    ax.text(x, y, s, **kw)

def arr(x0, y0, x1, y1, c=C_TL, lw=2, ms=11, zo=3):
    ax.add_patch(FancyArrowPatch((x0,y0),(x1,y1), arrowstyle="-|>",
        color=c, linewidth=lw, mutation_scale=ms,
        transform=ax.transAxes, zorder=zo, clip_on=False))

def dot(x, y, c, ms=6):
    ax.plot(x, y, 'o', color=c, markersize=ms,
            transform=ax.transAxes, zorder=7, clip_on=False)

# ===== TITLE =====
# rbox(0.01, 0.87, 0.98, 0.11, C_AC, lw=0, rad=0.008)
# T(0.50, 0.94, "THP / TMI Quality Gating", sz=20, c="white", wt="bold", fam=SANS)
# T(0.50, 0.895, "Structural indices require reliability validation before interpretation", sz=12, c="#B0D4E8", wt="bold", fam=SANS)

# ===== LEFT PANEL (Pipeline) x=[0.02,0.32] =====
rbox(0.02, 0.03, 0.30, 0.82, C_PANEL, ec=C_BD, rad=0.012, zorder=1)
T(0.17, 0.80, "Quality Gating Pipeline", sz=14, c=C_AC, wt="bold")

CX = 0.125  # main spine x
BW = 0.155  # box width for flow nodes
ty = 0.72; BW_TH = 0.09
rbox(CX-BW/2, ty-BW_TH/2, BW, BW_TH, C_AC, ec=C_AC, lw=2.5, zorder=5, rad=0.010)
T(CX, ty+0.018, "Raw THP/TMI Scores", sz=10, c="white", wt="bold")
T(CX, ty-0.018, "flat | topK | entropy", sz=8, c="#E2E8F0", wt="bold", fam=MONO)

# Arrow Input -> Gate1
g1y = 0.55; g1h = 0.10
arr(CX, ty-BW_TH/2, CX, g1y+g1h/2, c=C_TL, lw=2)

# Gate 1
rbox(CX-BW/2, g1y-g1h/2, BW, g1h, "#FFF", ec=C_RD, lw=2, zorder=5, rad=0.010)
T(CX, g1y+0.020, "Gate 1: Noise Detection", sz=10, c=C_TD, wt="bold")
T(CX, g1y-0.018, "flatness >= 0.8?", sz=8, c=C_TM, wt="bold", fam=MONO)

# Rejection node 1 (right)
nx = 0.285; nw = 0.04; nh = 0.07 # Make this box slightly taller
arr(CX+BW/2, g1y, nx-nw/2, g1y, c=C_RD, lw=1.5, ms=9)
T((CX+BW/2+nx-nw/2)/2, g1y+0.015, "Yes", sz=10, c=C_RD, wt="bold")
rbox(nx-nw/2, g1y-nh/2, nw, nh, C_RD, ec=C_RD, lw=1.5, zorder=6, rad=0.006)
T(nx, g1y+0.015, "Noise", sz=9, c="white", wt="bold")
T(nx, g1y-0.015, "Dom.", sz=9, c="white", wt="bold")

# Arrow Gate1 -> Gate2
g2y = 0.38; g2h = 0.10
arr(CX, g1y-g1h/2, CX, g2y+g2h/2, c=C_GR, lw=2)
T(CX-0.005, (g1y-g1h/2 + g2y+g2h/2)/2, "No", sz=10, c=C_GR, wt="bold", ha="right")

# Gate 2
rbox(CX-BW/2, g2y-g2h/2, BW, g2h, "#FFF", ec=C_AM, lw=2, zorder=5, rad=0.010)
T(CX, g2y+0.020, "Gate 2: Struct. Valid", sz=10, c=C_TD, wt="bold")
T(CX, g2y-0.018, "topK_mass < 0.4?", sz=8, c=C_TM, wt="bold", fam=MONO)

# Rejection node 2 (right)
ux = 0.285
arr(CX+BW/2, g2y, ux-nw/2, g2y, c=C_AM, lw=1.5, ms=9)
T((CX+BW/2+ux-nw/2)/2, g2y+0.015, "Yes", sz=10, c=C_AM, wt="bold")
rbox(ux-nw/2, g2y-nh/2, nw, nh, C_AM, ec=C_AM, lw=1.5, zorder=6, rad=0.006)
T(ux, g2y, "Unrel.", sz=9, c="white", wt="bold")

# Arrow Gate2 -> Reliable
ry_ = 0.21; rh = 0.08
arr(CX, g2y-g2h/2, CX, ry_+rh/2, c=C_GR, lw=2)
T(CX-0.005, (g2y-g2h/2 + ry_+rh/2)/2, "No", sz=10, c=C_GR, wt="bold", ha="right")

# Reliable
rbox(CX-BW/2, ry_-rh/2, BW, rh, C_GR, ec=C_GR, lw=2.5, zorder=5, rad=0.010)
dot(CX-BW/2+0.012, ry_, "white", ms=7)
T(CX+0.008, ry_+0.013, "Reliable", sz=13, c="white", wt="bold")
T(CX+0.008, ry_-0.018, "gating = True", sz=8, c="#E2E8F0", wt="bold", fam=MONO)

# Arrow Reliable -> Output
oy = 0.03; oh = 0.08
arr(CX, ry_-rh/2, CX, oy+oh, c=C_GR, lw=2)

# Valid output
vw = 0.12
rbox(CX-vw/2, oy, vw, oh, "#FFF", ec=C_GR, lw=2, zorder=5, rad=0.008)
T(CX, oy+0.05, "THP/TMI", sz=11, c=C_GR, wt="bold")
T(CX, oy+0.02, "Valid", sz=11, c=C_GR, wt="bold")

# NaN output (from both rejection branches)
nan_x = 0.285; nan_w = 0.06
arr(nx, g1y-nh/2, nx, g2y+nh/2, c=C_TL, lw=1.0, ms=7)  # Route into node 2 instead of flying behind it
arr(ux, g2y-nh/2, nan_x, oy+oh, c=C_TL, lw=1.0, ms=7)
rbox(nan_x-nan_w/2, oy, nan_w, oh, C_RD_BG, ec=C_RD, lw=1.5, zorder=5, rad=0.008)
T(nan_x, oy+oh/2, "THP=NaN\nTMI=NaN", sz=8, c=C_RD, wt="bold", fam=MONO)

# ===== MIDDLE PANEL (Output Fields Table) x=[0.36,0.63] =====
MX = 0.36; MW = 0.27
rbox(MX, 0.03, MW, 0.82, C_PANEL, ec=C_BD, rad=0.012, zorder=1)
T(MX+MW/2, 0.80, "Tethys Output Fields", sz=14, c=C_AC, wt="bold")

TX = MX + 0.008; TW = MW - 0.016
RH = 0.068; RG = 0.003  # row height, gap

# Column x-offsets (relative to TX)
c1 = TX + 0.015   # field name
c2 = TX + 0.105   # description
c3 = TX + 0.190   # semantic

# Header
hdr_y = 0.70
rbox(TX, hdr_y, TW, RH, C_AC, rad=0.008, zorder=4)
T(c1+0.03, hdr_y+RH/2, "Output Field", sz=11, c="white", wt="bold")
T(c2+0.02, hdr_y+RH/2, "Description", sz=11, c="white", wt="bold")
T(c3+0.02, hdr_y+RH/2, "Semantics", sz=11, c="white", wt="bold")

fields = [
    ("spectral_flatness", "Wiener Entropy [0,1]", "Noise Ind.", C_RD),
    ("topK_mass",         "Tonal Mass [0,1]",     "Tonality",   C_GR),
    ("pc_entropy_l1",     "L1 Norm Entropy",      "Evenness",   C_M1),
    ("reliability_flag",  "RELIABLE/UNRELI.",     "Class Label", C_AC),
    ("reliability_score", "Continuous [0,1]",     "Confidence",  C_GR),
    ("rejection_reason",  "String / None",        "Reason",     C_AM),
]

for i, (f_name, desc, mean, col) in enumerate(fields):
    bry = hdr_y - (i+1) * (RH + RG)
    bg = "#FFF" if i % 2 == 0 else C_GRID
    rbox(TX, bry, TW, RH, bg, ec=C_BD, lw=0.5, rad=0.006, zorder=3)
    if "rejection" not in f_name:
        dot(TX+0.015, bry+RH/2, col, ms=5)
    T(c1+0.03, bry+RH/2, f_name, sz=9, c=C_TD, ha="left", wt="bold", fam=MONO)
    T(c2+0.02, bry+RH/2, desc,   sz=9, c=C_TM, ha="left", wt="bold")
    T(c3+0.02, bry+RH/2, mean,   sz=9, c=col, ha="left", wt="bold")

bry_base = hdr_y - (len(fields)) * (RH + RG)

# Formula box
fy = 0.06; fh = 0.16
rbox(TX, fy, TW, fh, "#F5F5F5", ec=C_BD, lw=1.5, rad=0.008, zorder=3)
T(MX+MW/2, fy+fh*0.75, "reliability_score =", sz=10, c=C_TD, wt="bold", fam=MONO)
T(MX+MW/2, fy+fh*0.48, "0.5*(1-flat/thr) + 0.5*(mass/thr)", sz=9, c=C_AC, wt="bold", fam=MONO)
T(MX+MW/2, fy+fh*0.20, "Continuous scale [0,1] for weighting", sz=10, c=C_TM, wt="bold")

# ===== RIGHT PANEL (Indicators + Rules) x=[0.67,0.98] =====
RX = 0.67; RW = 0.31
rbox(RX, 0.03, RW, 0.82, C_PANEL, ec=C_BD, rad=0.012, zorder=1)
T(RX+RW/2, 0.80, "Quality Gating Metrics", sz=14, c=C_AC, wt="bold")

# --- Indicator Table (simple 3-col table, NOT cards) ---
IT_X = RX + 0.010; IT_W = RW - 0.020
IT_RH = 0.060; IT_RG = 0.003
it_hdr_y = 0.70

rbox(IT_X, it_hdr_y, IT_W, IT_RH, C_AC, rad=0.008, zorder=4)
T(IT_X + 0.06, it_hdr_y+IT_RH/2, "Metric", sz=11, c="white", wt="bold")
T(IT_X + 0.15, it_hdr_y+IT_RH/2, "Pass", sz=11, c="white", wt="bold")
T(IT_X + 0.24, it_hdr_y+IT_RH/2, "Fail", sz=11, c="white", wt="bold")

ind_rows = [
    ("flatness",      "< 0.8",  ">= 0.8", C_GR, C_RD),
    ("topK_mass",     ">= 0.4", "< 0.4",  C_GR, C_AM),
    ("gating_passed", "True",   "False",  C_GR, C_RD),
]
for i, (nm, gv, bv, gc, bc) in enumerate(ind_rows):
    iry = it_hdr_y - (i+1)*(IT_RH+IT_RG)
    bg = "#FFF" if i % 2 == 0 else C_GRID
    rbox(IT_X, iry, IT_W, IT_RH, bg, ec=C_BD, lw=0.5, rad=0.006, zorder=3)
    T(IT_X+0.06, iry+IT_RH/2, nm, sz=10, c=C_TD, wt="bold", fam=MONO)
    T(IT_X+0.15, iry+IT_RH/2, gv, sz=11, c=gc, wt="bold", fam=MONO)
    T(IT_X+0.24, iry+IT_RH/2, bv, sz=11, c=bc, wt="bold", fam=MONO)

# --- Interpretation Rules ---
T(RX+RW/2, 0.46, "Interpretation Rules", sz=14, c=C_AC, wt="bold")

rules = [
    ("flatness",  "High", "Noise Dominated Signal", "THP -> NaN", C_RD),
    ("topK_mass", "Low",  "No Stable Tonality",     "THP -> NaN", C_AM),
    ("Both Gates","Pass", "Harmonic Structure OK",  "THP/TMI Valid", C_GR),
]

# Center the rules block within the right panel
# Total block width: tag(0.075) + gap(0.005) + arrow(0.020) + gap(0.010) + text(~0.07) = ~0.18
BLOCK_W = 0.180
BLOCK_LEFT = RX + (RW - BLOCK_W) / 2  # centered start x

for i, (w1, w2, meaning, action, col) in enumerate(rules):
    rcy = 0.38 - i * 0.13

    # Condition tag (centered)
    tw = 0.075; th = 0.09
    tag_x = BLOCK_LEFT
    rbox(tag_x, rcy-th/2, tw, th, col+"15", ec=col, lw=1.5, rad=0.010, zorder=4)
    T(tag_x+tw/2, rcy+0.015, w1, sz=11, c=col, wt="bold")
    T(tag_x+tw/2, rcy-0.015, w2, sz=11, c=col, wt="bold")

    # Arrow
    ax0 = tag_x + tw + 0.005
    ax1 = ax0 + 0.020
    arr(ax0, rcy, ax1, rcy, c=col, lw=1.8, ms=9)

    # Meaning + action
    tx = ax1 + 0.010
    T(tx, rcy+0.015, meaning, sz=10, c=C_TD, ha="left", wt="bold")
    fm = MONO if "NaN" in action else SANS
    T(tx, rcy-0.015, action, sz=9, c=col, ha="left", fam=fm)

# ===== SAVE =====
fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight", facecolor=C_BG)
fig.savefig(OUT_PNG, format="png", bbox_inches="tight", facecolor=C_BG, dpi=300)
plt.close(fig)
print("[OK] Saved fig_quality_gating.pdf + .png")
