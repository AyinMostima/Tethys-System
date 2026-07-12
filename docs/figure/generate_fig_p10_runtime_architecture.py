"""
Figure: Tethys Runtime Architecture (Page 10) - v15 Gapped Headers + Brace Bus
Output: docs/figure/fig_p10_runtime_architecture.pdf + .png
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.path import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(SCRIPT_DIR, "fig_p10_runtime_architecture.pdf")
OUT_PNG = os.path.join(SCRIPT_DIR, "fig_p10_runtime_architecture.png")

plt.rcParams.update({
    "font.family": ["Arial", "sans-serif"],
    "font.size": 8,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

C_BG     = "#FFFFFF"
C_DARK   = "#212529"
C_MID    = "#495057"
C_ACCENT = "#3C5488"
C_OUT    = "#00A087"
C_GRID   = "#F8F9FA"
C_BORDER = "#DEE2E6"
C_SHADOW = "#000000"

GRP1 = "#00A087"  # Eco (Teal)
GRP2 = "#4DBBD5"  # MIR (Cyan)
GRP3 = "#3C5488"  # HT (Dark Blue)
GRP4 = "#E64B35"  # AI (Red)

A_COL = {
    "acoustic": GRP1, "tempo": GRP1, "musical": GRP1, "dissonance": GRP1,
    "chord": GRP2, "tonnetz": GRP2, "fb": GRP2,
    "ht": GRP3, "event": GRP3,
    "birdnet": GRP4, "yamnet": GRP4, "segmented": GRP4,
}

FIG_W, FIG_H = 16.0, 9.0
fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor=C_BG)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1); ax.set_ylim(0, 1)
ax.axis("off"); ax.set_facecolor(C_BG)

ax.add_patch(mpatches.Rectangle((0, 0), 1, 1, facecolor=C_BG, edgecolor='none', zorder=0, transform=ax.transAxes))

def rbox(x, y, w, h, fc, ec=None, lw=1.5, rad=0.008, alpha=1.0, zorder=3, shadow=False):
    rad = min(rad, w/2.01, h/2.01)
    bx = x + rad
    by = y + rad
    bw = w - 2*rad
    bh = h - 2*rad
    
    if shadow:
        ax.add_patch(mpatches.FancyBboxPatch(
            (bx + 0.003, by - 0.003), bw, bh, boxstyle=mpatches.BoxStyle("Round", pad=rad),
            facecolor=C_SHADOW, edgecolor="none", alpha=0.06,
            zorder=zorder-1, transform=ax.transAxes, clip_on=False))
            
    ax.add_patch(mpatches.FancyBboxPatch(
        (bx, by), bw, bh, boxstyle=mpatches.BoxStyle("Round", pad=rad),
        facecolor=fc, edgecolor=ec or fc, linewidth=lw, alpha=alpha,
        zorder=zorder, transform=ax.transAxes, clip_on=False))

def txt(x, y, s, size=10, color=C_DARK, ha="center", va="center", weight="bold", zorder=6, mono=False):
    ff = "Consolas" if mono else None
    return ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va, fontweight=weight, fontfamily=ff, transform=ax.transAxes, zorder=zorder)

def darrow(x, y0, y1, color="#ADB5BD", lw=1.8, hw=0.008, hl=0.010, zorder=4):
    ax.plot([x, x], [y0, y1 + hl], color=color, lw=lw, solid_capstyle='butt', zorder=zorder)
    pts = [[x, y1], [x - hw/2, y1 + hl], [x + hw/2, y1 + hl]]
    ax.add_patch(mpatches.Polygon(pts, closed=True, facecolor=color, edgecolor='none', zorder=zorder+1))

def draw_ortho_arrow(x0, y0, x1, y1, color, lw=2.0, hw=0.010, hl=0.013):
    mid_x = (x0 + x1) / 2
    ax.plot([x0, mid_x, mid_x, x1 - hl], [y0, y0, y1, y1], color=color, lw=lw,
            solid_joinstyle="miter", solid_capstyle="butt", zorder=4)
    pts = [[x1, y1], [x1 - hl, y1 + hw/2], [x1 - hl, y1 - hw/2]]
    ax.add_patch(mpatches.Polygon(pts, closed=True, facecolor=color, edgecolor='none', zorder=5))

def draw_left_brace(x_tip, y_mid, y_top, y_bot, width=0.015, color=C_OUT, lw=2.5, zorder=4):
    x_base = x_tip + width * 0.6
    x_ends = x_tip + width
    r = min(0.020, (y_top - y_mid)*0.3, (y_mid - y_bot)*0.3)
    
    verts = [
        (x_ends, y_top),
        (x_base, y_top), (x_base, y_top - r*0.5), (x_base, y_top - r),
        (x_base, y_mid + r),
        (x_base, y_mid + r*0.5), (x_tip, y_mid), (x_tip, y_mid),
        (x_tip, y_mid), (x_base, y_mid - r*0.5), (x_base, y_mid - r),
        (x_base, y_bot + r),
        (x_base, y_bot + r*0.5), (x_base, y_bot), (x_ends, y_bot)
    ]
    codes = [
        Path.MOVETO,
        Path.CURVE4, Path.CURVE4, Path.CURVE4,
        Path.LINETO,
        Path.CURVE4, Path.CURVE4, Path.CURVE4,
        Path.CURVE4, Path.CURVE4, Path.CURVE4,
        Path.LINETO,
        Path.CURVE4, Path.CURVE4, Path.CURVE4,
    ]
    path = Path(verts, codes)
    patch = mpatches.PathPatch(path, facecolor='none', edgecolor=color, lw=lw, zorder=zorder, 
                               capstyle='round', joinstyle='round')
    ax.add_patch(patch)

def badge(x, y, w, h, text, bg, ec, tc, size=5.5, zorder=7):
    rad = 0.005
    bx = x + rad; by = y + rad; bw = w - 2*rad; bh = h - 2*rad
    ax.add_patch(mpatches.FancyBboxPatch((bx, by), bw, bh, boxstyle=mpatches.BoxStyle("Round", pad=rad), facecolor=bg, edgecolor=ec, linewidth=1, alpha=1.0, zorder=zorder, transform=ax.transAxes, clip_on=False))
    txt(x + w/2, y + h/2, text, size=size, color=tc, weight="bold", zorder=zorder+1)

# === TITLE ===
rbox(0.015, 0.932, 0.970, 0.060, C_ACCENT, lw=0, rad=0.010, zorder=2, shadow=True)
txt(0.500, 0.968, "Unified Scheduling / Shared Input / Unified Output: Tethys Runtime Architecture", size=18, color="white", weight="bold")
txt(0.500, 0.945, "Orchestrator >> load_audio() >> Fan-out 11 Analyzers >> pd.concat(axis=1) >> Master Table + Checkpoint", size=9, color="#E0E6ED", weight="bold", mono=True)

# === LEFT SIDEBAR ===
LX = 0.015; LW = 0.115; LCX = LX + LW/2

rbox(LX, 0.895, LW, 0.025, "#F4F5F8", ec=C_ACCENT, lw=1.2, rad=0.004, zorder=4, shadow=True)
txt(LCX, 0.907, "Input & Scheduling", size=10, color=C_ACCENT, weight="bold")

L_DATA = [
     ("Audio Source", ["glob(*.wav/flac)", "audio_dir config"], "#F4F5F8", C_ACCENT, C_ACCENT),
     ("Orchestrator", ["pipeline_orchestrator", "batch_size, workers", "run_id(t) / config_hash"], "#F4F5F8", C_ACCENT, C_ACCENT),
     ("preloaded_audio", ["utils/audio.py init", "shared by 9/11 limits", "BirdNET bypass hook"], "#F4F5F8", C_ACCENT, C_ACCENT),
     ("CheckpointManager", ["tethys_checkpoint_io", "batch_state / failed", "is_processed() logic"], "#F4F5F8", C_ACCENT, C_ACCENT),
     ("Batch Processing", ["_process_batch_tasks", "ThreadPoolExecutor", "pkl/xlsx persistence"], "#F4F5F8", C_ACCENT, C_ACCENT),
     ("Output Hierarchy", ["Site-Granular Data", "runs/run_id/batch_*", "records.jsonl list"], "#F4F5F8", C_ACCENT, C_ACCENT),
]

def draw_lblock(cy_top, title, items, fc, ec, tc):
    step = 0.024
    base_h = 0.062
    lh = base_h + len(items) * step
    cy = cy_top - lh
    rbox(LX, cy, LW, lh, fc, ec=ec, lw=1.5, rad=0.008, zorder=5, shadow=True)
    
    ty = cy_top - 0.020
    txt(LCX, ty, title, size=9.5, color=tc, weight="bold")
    
    line_y = ty - 0.014
    ax.plot([LX + 0.010, LX + LW - 0.010], [line_y, line_y], color=ec, lw=1.2, alpha=0.5, zorder=6)
    
    iy = line_y - 0.020
    for it in items:
        txt(LX + 0.010, iy, it, size=7.5, color=C_DARK, weight="bold", ha="left", mono=True)
        iy -= step
    return lh

total_lh = sum(0.062 + len(it)*0.024 for _, it, _, _, _ in L_DATA)
LA_TOP = 0.885
LA_BOT = 0.012
gap_l = (LA_TOP - LA_BOT - total_lh) / (len(L_DATA) - 1)

ly_cursor = LA_TOP
orch_cy = 0.5
for i, (title, items, fc, ec, tc) in enumerate(L_DATA):
    h = draw_lblock(ly_cursor, title, items, fc, ec, tc)
    if title == "Orchestrator":
        orch_cy = ly_cursor - h/2
    if i < len(L_DATA) - 1:
        darrow(LCX, ly_cursor - h, ly_cursor - h - gap_l, color="#A2B0C0", lw=2, hl=0.008, hw=0.008)
    ly_cursor -= (h + gap_l)

# === RIGHT SIDEBAR ===
RX = 0.775; RW = 0.210; RCX = RX + RW/2

rbox(RX, 0.895, RW, 0.025, "#F2F9F8", ec=C_OUT, lw=1.2, rad=0.004, zorder=4, shadow=True)
txt(RCX, 0.907, "Output & Traceability Layer", size=10, color=C_OUT, weight="bold")

rbox(RX, 0.012, RW, 0.878, "#FAFBFC", ec=C_OUT, lw=2, rad=0.010, zorder=3, shadow=True)

R_DATA = [
    ("Master Table (.xlsx)", ["master_results.xlsx", "Sheet: Results | META", "concat(axis=1)+dedup"], "#F2F9F8", C_OUT, C_OUT),
    ("Segmented Payload", ["Per-interval JSON dict", "full_record{} + segs[]", "sub-metrics overrides"], "#F2F9F8", C_OUT, C_OUT),
    ("Artifact Sidecar", ["*_artifacts/ exports", "Array matrices *.npz", "records.jsonl cache"], "#F2F9F8", C_OUT, C_OUT),
    ("Traceability", ["run_id / config_hash", "code_version (commit)", "config_history archive"], "#F2F9F8", C_OUT, C_OUT),
    ("Batch Intermediate", ["batch_N_results arrays", "intermediate recovery", "cleanup_incomplete()"], "#F2F9F8", C_OUT, C_OUT),
    ("Analysis Output", ["Grid / Optuna Bayesian", "Sobol variance indices", "collinearity_validate", "md report dashboard"], "#F2F9F8", C_OUT, C_OUT),
]

def draw_rblock(cy_top, title, items, fc, ec, tc):
    step = 0.021
    base_h = 0.054
    rh = base_h + len(items) * step
    sx = RX + 0.007; sw = RW - 0.014
    cy = cy_top - rh
    rbox(sx, cy, sw, rh, fc, ec=ec, lw=1.5, rad=0.008, zorder=5, shadow=True)
    
    ty = cy_top - 0.018
    txt(sx + sw/2, ty, title, size=9.5, color=tc, weight="bold")
    
    line_y = ty - 0.012
    ax.plot([sx + 0.012, sx + sw - 0.012], [line_y, line_y], color=ec, lw=1.2, alpha=0.5, zorder=6)
    
    iy = line_y - 0.018
    for it in items:
        txt(sx + 0.012, iy, it, size=7.5, color=C_DARK, ha="left", weight="bold", mono=True)
        iy -= step
    return rh

total_rh = sum(0.054 + len(it)*0.021 for _, it, _, _, _ in R_DATA)
RA_TOP = 0.882
RA_BOT = 0.015
gap_r = (RA_TOP - RA_BOT - total_rh) / (len(R_DATA) - 1)

ry_cursor = RA_TOP
for i, (title, items, fc, ec, tc) in enumerate(R_DATA):
    h = draw_rblock(ry_cursor, title, items, fc, ec, tc)
    ry_cursor -= (h + gap_r)

# === CENTER: 4-GROUP ANALYZER GRID ===
FX = 0.160; FR = 0.735
FT = 0.920; FB = 0.012

rbox(FX, FB, FR - FX, FT - FB, C_GRID, ec=C_BORDER, lw=1.5, rad=0.010, alpha=0.5, zorder=1)

# Fan-out Top Bar
fanout_cy = FT - 0.012
rbox(FX + 0.003, FT - 0.024, FR - FX - 0.006, 0.024, "#F8F9FA", ec="#868E96", lw=1.2, rad=0.006, zorder=3, shadow=True)
txt((FX + FR)/2, fanout_cy, "Fan-out:  _process_file() >> 11 Analyzers  (BaseAnalyzer mapping structure)", size=10, color="#495057", weight="bold")

# Manhattan Routing from Orchestrator to Fan-out
draw_ortho_arrow(LX + LW + 0.002, orch_cy, FX - 0.002, fanout_cy, color="#868E96", lw=2.0)

# ==============================================================
# Vector Curly Brace Data Bus to Right Sidebar
# ==============================================================
# Calculate brace dimensions
brace_y_top = 0.890
brace_y_bot = 0.012
brace_y_mid = 0.50

# Center output goes to brace tip
bus_x_tip = FR + 0.015
ax.plot([FR - 0.004, bus_x_tip], [brace_y_mid, brace_y_mid], color=C_OUT, lw=2.5, solid_joinstyle="round", solid_capstyle="round", zorder=4)

draw_left_brace(bus_x_tip, brace_y_mid, brace_y_top, brace_y_bot, width=0.018, color=C_OUT, lw=2.5, zorder=4)
# ==============================================================

GP = 0.005
GW = (FR - FX - 5*GP) / 4
GT = 0.875
HH = 0.026

for gx in [FX + GP, FX + GP + GW + GP, FX + GP + 2*GW + 2*GP, FX + GP + 3*GW + 3*GP]:
    darrow(gx + GW/2, FT - 0.024, GT, color=C_ACCENT, lw=1.5, hl=0.009, hw=0.009)

def draw_hdr(gx, color, title):
    rbox(gx, GT - HH, GW, HH, color, lw=0, rad=0.006, zorder=4, shadow=True)
    txt(gx + GW/2, GT - HH/2, title, size=10, color="white", weight="bold")

def draw_card(gx, cy_top, name, lib, outs, col, bdg=None):
    step = 0.026
    title_lib_h = 0.065
    out_lines = sum(1 for o in outs if o)
    outs_h = out_lines * step
    bdg_h = 0.046 if bdg else 0.016
    ch = title_lib_h + outs_h + bdg_h
    
    pad = 0.004
    cx = gx + pad; cw = GW - 2*pad; cy = cy_top - ch
    
    fill_map = {GRP1: "#E5F4F2", GRP2: "#EBF7F9", GRP3: "#EAECF2", GRP4: "#FBEAE7"}
    face_col = fill_map.get(col, "#FFFFFF")
    
    rbox(cx, cy, cw, ch, face_col, ec=col, lw=1.5, rad=0.008, zorder=5, shadow=True)
    ax.add_patch(mpatches.Rectangle((cx+0.002, cy_top - 0.008), cw-0.004, 0.006, facecolor=col, edgecolor='none', zorder=6))

    CTX = cx + cw/2
    txt(CTX, cy_top - 0.024, name, size=9.5, color=C_DARK, weight="bold")
    r2y = cy_top - 0.046
    txt(CTX, r2y, lib, size=7.5, color=col, weight="bold")

    line_y = r2y - 0.012
    ax.plot([cx + 0.012, cx + cw - 0.012], [line_y, line_y], color=C_BORDER, lw=1.5, ls="--", zorder=6)

    y_out = line_y - 0.024
    for out in outs:
        if out:
            txt(CTX, y_out, out, size=8, color=C_DARK, weight="bold")
            y_out -= step

    if bdg:
        bt = bdg[0]
        bw = cw - 0.012
        bh = 0.028
        badge(cx + 0.006, cy + 0.008, bw, bh, bt, col, "none", "#FFFFFF", size=7.5)

G1_CARDS = [
     ("Acoustic", "MAAD / scipy", ["ACI ADI BI NDSI", "Ht LEQf BioEnergy", "per_bin_ list"], A_COL["acoustic"], ("all_spectral_alpha + temporal",)),
     ("Tempo", "librosa.beat", ["BPM (Tempo)", "Beat Strength"], A_COL["tempo"], None),
     ("Musical", "madmom CNN", ["Key Estimation", "Tempo Variants", "Onsets (peaks)"], A_COL["musical"], ("madmom.features processors",)),
     ("Dissonance", "Helmholtz", ["Sensory Diss.", "Temporal Diss."], A_COL["dissonance"], ("D=exp(-(d-33)^2/2s^2)",)),
]
G2_CARDS = [
     ("Chord", "chroma + HMM", ["Chord Sequence", "Transition Entropy", "JSON export"], A_COL["chord"], ("hmm_utils viterbi_log_ll",)),
     ("Tonnetz", "librosa.feature", ["6D Tonnetz Space", "Harmonic Density"], A_COL["tonnetz"], ("chroma_backend.py",)),
     ("FourierBalance", "core/fourier", ["Scalar Forces", "N-TET Support"], A_COL["fb"], ("Quinn'06 / Amiot'16",)),
]
G3_CARDS = [
     ("HarmonicTopology", "fourier_balance", ["H1~H6 Metrics", "F(12,b) Model", "spectral pc-sets"], A_COL["ht"], ("Spectral Pitch-Class Forces",)),
     ("Eventfulness", "temporal_event", ["T_density", "T_novelty", "spectral_flux()"], A_COL["event"], ("T : Signal Novelty Tracking",)),
]
G4_CARDS = [
     ("BirdNET", "TFLite CNN", ["Species Probability", "confidence scoring", "top-K outputs"], A_COL["birdnet"], ("special bypass loader",)),
     ("YAMNet", "TFLite CNN", ["Event Classes", "AudioSet 521 dict", "embeddings"], A_COL["yamnet"], ("special bypass loader",)),
     ("Segmented", "per-interval", ["JSON Payload", "full_record + arrays", "sub-analyzers"], A_COL["segmented"], ("recursive configuration",)),
]

R_TOPS = [0.840, 0.635, 0.430, 0.225]

def draw_col(gx, color, title, cards):
    draw_hdr(gx, color, title)
    for r_idx, c_tuple in enumerate(cards):
        if r_idx < len(cards):
            draw_card(gx, R_TOPS[r_idx], *c_tuple)

draw_col(FX + GP, GRP1, "Classic Ecoacoustics", G1_CARDS)
draw_col(FX + GP + GW + GP, GRP2, "Harmonic & Tonal", G2_CARDS)
draw_col(FX + GP + 2*GW + 2*GP, GRP3, "Harmonic-Temporal", G3_CARDS)
draw_col(FX + GP + 3*GW + 3*GP, GRP4, "AI & Segmented", G4_CARDS)

fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight", facecolor=C_BG)
fig.savefig(OUT_PNG, format="png", bbox_inches="tight", facecolor=C_BG, dpi=300)
plt.close(fig)
print("[OK] Saved fig_p10_runtime_architecture final-perfection manhattan-routing")
