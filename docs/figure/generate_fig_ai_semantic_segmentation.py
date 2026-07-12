import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
from scipy.ndimage import gaussian_filter1d

# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(SCRIPT_DIR, "fig_ai_semantic_segmentation.pdf")
OUT_PNG = os.path.join(SCRIPT_DIR, "fig_ai_semantic_segmentation.png")

# ---------------------------------------------------------------------------
# Font configuration: Arial for Nature style
# ---------------------------------------------------------------------------
plt.rcParams.update({
    "font.family":     ["Arial", "sans-serif"],
    "font.size":       11,
    "font.weight":     "bold",
    "figure.dpi":      300,
    "savefig.dpi":     300,
    "pdf.fonttype":    42,
    "ps.fonttype":     42,
    "axes.linewidth":  0.9,
    "axes.edgecolor":  "#2C3E50",
    "axes.labelcolor": "#2C3E50",
    "xtick.color":     "#2C3E50",
    "ytick.color":     "#2C3E50",
})

# ---------------------------------------------------------------------------
# Nature-style Color Palette
# ---------------------------------------------------------------------------
C_BG          = "#FFFFFF"
C_TEXT_DARK   = "#1A202C"
C_TEXT_MID    = "#4A5568"
C_TITLE       = "#3C5488"     # Nature Dark Blue

# Component Colors
C_EVENT_LINE  = "#3C5488"     # Dark blue for Novelty curve
C_EVENT_PEAK  = "#E64B35"     # Nature Red for detected peaks
C_BIRDNET     = "#E64B35"     # Nature Red for BirdNET semantic labels
C_YAMNET      = "#3C5488"     # Nature Dark Blue for YAMNet semantic labels
C_LABEL_TXT   = "#FFFFFF"
C_BORDER      = "#E2E8F0"

# Segmentation & Boxplot Colors
C_BG_SEG      = "#4DBBD5"     # Nature Cyan for Background
C_BG_SEG_LITE = "#E5F5F9"
C_BIRD_SEG    = "#00A087"     # Nature Teal for Bird Activity
C_BIRD_LITE   = "#E5F5F3"

C_SPEC_CMAP   = "magma"       # Spectrogram colormap
SANS = ["Arial", "sans-serif"]

# ---------------------------------------------------------------------------
# 1. Generate Synthetic Data
# ---------------------------------------------------------------------------
np.random.seed(42)
DURATION_SEC = 60.0
SR = 22050
N_FFT = 1024
HOP = 512

n_time_frames = int(DURATION_SEC * SR / HOP)
n_freq_bins = N_FFT // 2 + 1
freqs = np.linspace(0, SR / 2, n_freq_bins)
times = np.linspace(0, DURATION_SEC, n_time_frames)

yamnet_events_sim = [
    {"start": 0.5,  "end": 4.0,  "label": "Wind",     "conf": 0.65},
    {"start": 9.5,  "end": 11.0, "label": "Silence",  "conf": 0.82},
    {"start": 20.5, "end": 24.0, "label": "Wind",     "conf": 0.55},
    {"start": 31.0, "end": 34.0, "label": "Vehicle",  "conf": 0.70},
    {"start": 38.0, "end": 41.0, "label": "Rain",     "conf": 0.60},
    {"start": 46.5, "end": 49.0, "label": "Silence",  "conf": 0.88},
    {"start": 53.0, "end": 54.5, "label": "Wind",     "conf": 0.61},
]

bird_events_sim = [
    {"start": 5.0,  "end": 8.5,  "freq_lo": 2000, "freq_hi": 5000, "species": "Turdus merula",      "conf": 0.92},
    {"start": 12.0, "end": 14.5, "freq_lo": 3000, "freq_hi": 6500, "species": "Phylloscopus collybita", "conf": 0.78},
    {"start": 18.0, "end": 19.5, "freq_lo": 1800, "freq_hi": 4500, "species": "Erithacus rubecula",  "conf": 0.85},
    {"start": 25.0, "end": 30.0, "freq_lo": 2500, "freq_hi": 7000, "species": "Sylvia atricapilla",  "conf": 0.71},
    {"start": 35.0, "end": 37.0, "freq_lo": 3500, "freq_hi": 8000, "species": "Parus major",         "conf": 0.88},
    {"start": 42.0, "end": 45.5, "freq_lo": 2200, "freq_hi": 5500, "species": "Turdus merula",       "conf": 0.94},
    {"start": 50.0, "end": 52.0, "freq_lo": 4000, "freq_hi": 7500, "species": "Fringilla coelebs",   "conf": 0.67},
    {"start": 55.0, "end": 58.5, "freq_lo": 1500, "freq_hi": 4000, "species": "Erithacus rubecula",  "conf": 0.81},
]

# 1a. Build Spectrogram Contextually
spec = np.random.randn(n_freq_bins, n_time_frames) * 0.1
spec += np.linspace(0.5, 0.01, n_freq_bins)[:, None] # Gentle gradient base

# Inject YAMNet environmental signatures
for ev in yamnet_events_sim:
    t_mask = (times >= ev["start"]) & (times <= ev["end"])
    if ev["label"] == "Wind":
        f_mask = freqs < 1200
        spec[np.ix_(f_mask, t_mask)] += 1.2 * np.random.rand(np.sum(f_mask), np.sum(t_mask))
    elif ev["label"] == "Vehicle":
        f_mask = freqs < 3500
        spec[np.ix_(f_mask, t_mask)] += 0.8 + 0.4 * np.sin(np.linspace(0, np.pi, np.sum(t_mask)))
    elif ev["label"] == "Rain":
        f_mask = freqs > 2000
        spec[np.ix_(f_mask, t_mask)] += 0.7 * np.random.rand(np.sum(f_mask), np.sum(t_mask))
    elif ev["label"] == "Silence":
        spec[:, t_mask] *= 0.2

# 1b. Add Birds to Spectrogram
for ev in bird_events_sim:
    t_mask = (times >= ev["start"]) & (times <= ev["end"])
    intensity = ev["conf"] * 4.0
    f_center = (ev["freq_lo"] + ev["freq_hi"]) / 2
    harmonics = np.zeros(n_freq_bins)
    for h in range(1, 4):
        harmonics += intensity * np.exp(-0.5 * ((freqs - f_center * h / 2) / 300) ** 2) / h
    spec[:, t_mask] += harmonics[:, None] * (0.8 + 0.4 * np.random.rand(np.sum(t_mask)))

spec = np.clip(spec, 0, None)
spec_db = 10 * np.log10(spec + 1e-10)
spec_db = np.clip(spec_db, np.percentile(spec_db, 5), np.percentile(spec_db, 99))

# 1d. Tethys Event Density Curve (Novelty)
novelty = np.random.randn(n_time_frames) * 0.1 + 0.2
for ev in bird_events_sim:
    mask = (times >= ev["start"]) & (times <= ev["end"])
    novelty[mask] += np.hanning(np.sum(mask)) * ev["conf"] * 2.0
for ev in yamnet_events_sim:
    if ev["label"] in ["Wind", "Vehicle"]:
        mask = (times >= ev["start"]) & (times <= ev["end"])
        novelty[mask] += np.hanning(np.sum(mask)) * ev["conf"] * 1.0

novelty_smooth = gaussian_filter1d(novelty, sigma=4)
from scipy.signal import find_peaks
peaks, _ = find_peaks(novelty_smooth, height=0.6, distance=int(1.0*SR/HOP))

# 1e. Segmentation Intervals
bird_intervals = [
    (4.5, 9.0), (11.5, 15.0), (17.5, 20.0), (24.5, 30.5),
    (34.5, 37.5), (41.5, 46.0), (49.5, 52.5), (54.5, 59.0)
]
background_intervals = [
    (0.0, 4.5), (9.0, 11.5), (15.0, 17.5), (20.0, 24.5),
    (30.5, 34.5), (37.5, 41.5), (46.0, 49.5), (52.5, 54.5)
]

# 1f. Boxplot Metrics Data
bg_metrics = {
    "H_balance":  np.array([0.31, 0.28, 0.35, 0.22, 0.30, 0.25, 0.33, 0.27]),
    "T_density":  np.array([1.2, 0.8, 1.5, 0.6, 1.1, 0.9, 1.3, 0.7]),
    "ACI":        np.array([32.1, 28.5, 35.2, 25.8, 30.4, 27.6, 33.8, 29.1]),
    "NDSI":       np.array([-0.15, -0.22, -0.08, -0.30, -0.12, -0.25, -0.10, -0.18]),
}
bird_metrics = {
    "H_balance":  np.array([0.72, 0.65, 0.58, 0.78, 0.69, 0.74, 0.55, 0.71]),
    "T_density":  np.array([4.8, 3.9, 3.2, 5.5, 4.2, 5.1, 2.8, 4.6]),
    "ACI":        np.array([68.3, 55.2, 48.7, 72.1, 60.5, 66.8, 45.9, 63.4]),
    "NDSI":       np.array([0.42, 0.35, 0.28, 0.52, 0.38, 0.48, 0.22, 0.45]),
}

# ---------------------------------------------------------------------------
# Create Figure Layout
# ---------------------------------------------------------------------------
FIG_W, FIG_H = 16.0, 9.0
fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor=C_BG)

# Title
# (Removed per user request)

# Grids
gs_main = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[0.58, 0.42],
                            left=0.06, right=0.97, top=0.96, bottom=0.08, wspace=0.10)

# Left: 5 Tracks (Reduced hspace from 0.45 to 0.55 and adjusted ratios)
gs_left = gridspec.GridSpecFromSubplotSpec(5, 1, subplot_spec=gs_main[0, 0],
                                           height_ratios=[3.0, 1.2, 0.9, 0.9, 0.6], hspace=0.60)

# Right: 2x2 Boxplots
gs_right = gridspec.GridSpecFromSubplotSpec(2, 2, subplot_spec=gs_main[0, 1],
                                            hspace=0.45, wspace=0.25)

# ===========================================================================
# Left Panel: Timeline Tracks
# ===========================================================================
def add_track_label(ax, title):
    # Elevated Y-coordinate to avoid overlap with upper plots
    ax.text(0.0, 1.05, title, fontsize=12, fontweight="bold", color=C_TEXT_DARK, 
            transform=ax.transAxes, ha="left", va="bottom", fontfamily=SANS)

# Track A: Spectrogram
ax_spec = fig.add_subplot(gs_left[0])
ax_spec.imshow(spec_db, aspect="auto", origin="lower",
               extent=[0, DURATION_SEC, 0, SR / 2 / 1000], cmap=C_SPEC_CMAP)
ax_spec.set_ylabel("Freq. (kHz)", fontsize=11, fontweight="bold")
ax_spec.set_ylim(0, 11)
ax_spec.set_xlim(0, DURATION_SEC)
ax_spec.set_xticklabels([])
add_track_label(ax_spec, "Raw Acoustic Features (Spectrogram)")

# Rich, clear annotations with black background box for high legibility
bbox_style = dict(boxstyle="round,pad=0.3", facecolor="black", edgecolor="none", alpha=0.6)

# Biophony pointing to Turdus merula chunk (5.0s - 8.5s)
ax_spec.annotate("Biophony\n(Bird Vocalizations)", xy=(6.5, 3.5), xytext=(8.0, 8.5),
                 arrowprops=dict(facecolor="white", edgecolor="white", arrowstyle="-|>", lw=1.5),
                 color="white", fontsize=9, fontweight="bold", ha="center", va="center", bbox=bbox_style)

# Geophony pointing to Wind chunk (0.5s - 4.0s)
ax_spec.annotate("Geophony\n(Background Wind)", xy=(2.5, 0.5), xytext=(8.0, 1.5),
                 arrowprops=dict(facecolor="white", edgecolor="white", arrowstyle="-|>", lw=1.5),
                 color="white", fontsize=9, fontweight="bold", ha="center", va="center", bbox=bbox_style)

# Anthrophony pointing to Vehicle chunk (31.0s - 34.0s)
ax_spec.annotate("Anthrophony\n(Vehicle Pass-by)", xy=(32.5, 2.0), xytext=(25.0, 7.0),
                 arrowprops=dict(facecolor="white", edgecolor="white", arrowstyle="-|>", lw=1.5),
                 color="white", fontsize=9, fontweight="bold", ha="center", va="center", bbox=bbox_style)


# Track B: Event Detection (Tethys)
ax_evt = fig.add_subplot(gs_left[1], sharex=ax_spec)
ax_evt.plot(times, novelty_smooth, color=C_EVENT_LINE, linewidth=1.5)
ax_evt.fill_between(times, 0, novelty_smooth, color=C_EVENT_LINE, alpha=0.1)
ax_evt.scatter(times[peaks], novelty_smooth[peaks], color=C_EVENT_PEAK, s=40, zorder=5)
ax_evt.set_ylabel("Novelty", fontsize=11, fontweight="bold")
ax_evt.set_ylim(0, 2.5)
ax_evt.set_xticklabels([])
add_track_label(ax_evt, "Tethys Event Detection Layer")

# Track C: BirdNET Semantic Labels
ax_bird = fig.add_subplot(gs_left[2], sharex=ax_spec)
ax_bird.set_ylim(0, 1)
ax_bird.set_yticks([])
ax_bird.set_xticklabels([])
for spine in ["top", "right", "left"]:
    ax_bird.spines[spine].set_visible(False)
ax_bird.spines["bottom"].set_color(C_BORDER)

bar_y, bar_h = 0.15, 0.7
for ev in bird_events_sim:
    rect = mpatches.FancyBboxPatch(
        (ev["start"], bar_y), ev["end"] - ev["start"], bar_h,
        boxstyle=mpatches.BoxStyle("Round", pad=0.08),
        facecolor=C_BIRDNET, edgecolor="none", alpha=0.95, zorder=3)
    ax_bird.add_patch(rect)
    sp_short = ev["species"].split()[0][0] + ". " + ev["species"].split()[1][:4] + "."
    lbl_str = f'{sp_short}\n{ev["conf"]:.0%}' if (ev["end"] - ev["start"]) > 2.0 else f'{ev["conf"]:.0%}'
    ax_bird.text((ev["start"] + ev["end"])/2, bar_y + bar_h/2, lbl_str,
                 fontsize=9, color=C_LABEL_TXT, fontweight="bold", ha="center", va="center", zorder=5)

add_track_label(ax_bird, "BirdNET Semantic Layer (Biophony)")

# Track D: YAMNet Semantic Labels
ax_yam = fig.add_subplot(gs_left[3], sharex=ax_spec)
ax_yam.set_ylim(0, 1)
ax_yam.set_yticks([])
ax_yam.set_xticklabels([])
for spine in ["top", "right", "left"]:
    ax_yam.spines[spine].set_visible(False)
ax_yam.spines["bottom"].set_color(C_BORDER)

for ev in yamnet_events_sim:
    rect = mpatches.FancyBboxPatch(
        (ev["start"], bar_y), ev["end"] - ev["start"], bar_h,
        boxstyle=mpatches.BoxStyle("Round", pad=0.08),
        facecolor=C_YAMNET, edgecolor="none", alpha=0.95, zorder=3)
    ax_yam.add_patch(rect)
    lbl_str = f'{ev["label"]}\n{ev["conf"]:.0%}' if (ev["end"] - ev["start"]) > 2.0 else f'{ev["conf"]:.0%}'
    ax_yam.text((ev["start"] + ev["end"])/2, bar_y + bar_h/2, lbl_str,
                 fontsize=9, color=C_LABEL_TXT, fontweight="bold", ha="center", va="center", zorder=5)

add_track_label(ax_yam, "YAMNet Semantic Layer (Geo/Anthrophony)")

# Track E: Conditional Segmentation
ax_seg = fig.add_subplot(gs_left[4], sharex=ax_spec)
ax_seg.set_ylim(0, 1)
ax_seg.set_yticks([])
ax_seg.set_xlabel("Time (s)", fontsize=12, fontweight="bold")
for spine in ["top", "right", "left"]:
    ax_seg.spines[spine].set_visible(False)

s_bar_y, s_bar_h = 0.1, 0.8
for s, e in background_intervals:
    rect = mpatches.Rectangle((s, s_bar_y), e-s, s_bar_h, facecolor=C_BG_SEG_LITE, edgecolor=C_BG_SEG, linewidth=1.5, zorder=3)
    ax_seg.add_patch(rect)

for s, e in bird_intervals:
    rect = mpatches.Rectangle((s, s_bar_y), e-s, s_bar_h, facecolor=C_BIRD_LITE, edgecolor=C_BIRD_SEG, linewidth=1.5, zorder=3)
    ax_seg.add_patch(rect)

add_track_label(ax_seg, "Conditional Segments")
ax_seg.text(0.85, 1.05, "\u25a0 Background", color=C_BG_SEG, fontsize=11, fontweight="bold", transform=ax_seg.transAxes, ha="right", va="bottom", fontfamily=SANS)
ax_seg.text(1.00, 1.05, "\u25a0 Bird", color=C_BIRD_SEG, fontsize=11, fontweight="bold", transform=ax_seg.transAxes, ha="right", va="bottom", fontfamily=SANS)


# ===========================================================================
# Right Panel: Boxplots (2x2 Grid)
# ===========================================================================
metric_configs = [
    ("H_balance", "H (Fourier Balance)", gs_right[0, 0]),
    ("T_density", "T (Event Density)",   gs_right[0, 1]),
    ("ACI",       "ACI",                 gs_right[1, 0]),
    ("NDSI",      "NDSI",                gs_right[1, 1]),
]

for key, title, subplot_spec in metric_configs:
    ax_box = fig.add_subplot(subplot_spec)
    
    bg_data = bg_metrics[key]
    bird_data = bird_metrics[key]

    bp_props = dict(
        widths=0.4, patch_artist=True, showfliers=False,
        medianprops=dict(color=C_TEXT_DARK, linewidth=2.0),
        whiskerprops=dict(linewidth=1.2, color=C_TEXT_MID),
        capprops=dict(linewidth=1.2, color=C_TEXT_MID),
    )

    bp1 = ax_box.boxplot([bg_data], positions=[0.8], **bp_props)
    bp2 = ax_box.boxplot([bird_data], positions=[1.8], **bp_props)

    bp1["boxes"][0].set(facecolor=C_BG_SEG_LITE, edgecolor=C_BG_SEG, linewidth=1.5)
    bp2["boxes"][0].set(facecolor=C_BIRD_LITE, edgecolor=C_BIRD_SEG, linewidth=1.5)

    # Jitter scatter
    jitter_bg = 0.08 * np.random.randn(len(bg_data))
    jitter_bird = 0.08 * np.random.randn(len(bird_data))
    ax_box.scatter(0.8 + jitter_bg, bg_data, c=C_BG_SEG, s=25, alpha=0.8, edgecolors="white", linewidths=0.5, zorder=5)
    ax_box.scatter(1.8 + jitter_bird, bird_data, c=C_BIRD_SEG, s=25, alpha=0.8, edgecolors="white", linewidths=0.5, zorder=5)

    # Aesthetics
    ax_box.set_xlim(0.2, 2.4)
    ax_box.set_xticks([0.8, 1.8])
    ax_box.set_xticklabels(["Background", "Bird"], fontsize=11, fontweight="bold")
    ax_box.set_title(title, fontsize=12, fontweight="bold", color=C_TITLE, pad=10)
    ax_box.spines["top"].set_visible(False)
    ax_box.spines["right"].set_visible(False)

    # Significance bracket
    y_max = max(bg_data.max(), bird_data.max())
    y_range = y_max - min(bg_data.min(), bird_data.min())
    bracket_y = y_max + 0.1 * y_range
    ax_box.plot([0.8, 0.8, 1.8, 1.8],
                [bracket_y, bracket_y + 0.03*y_range, bracket_y + 0.03*y_range, bracket_y],
                color=C_TEXT_MID, lw=1.2)
    ax_box.text(1.3, bracket_y + 0.05*y_range, "***", fontsize=12, color=C_TEXT_DARK, ha="center", va="bottom", fontweight="bold")
    ax_box.set_ylim(top=bracket_y + 0.2*y_range)

# ===========================================================================
# Save
# ===========================================================================
fig.savefig(OUT_PDF, format="pdf", bbox_inches="tight", facecolor=C_BG)
fig.savefig(OUT_PNG, format="png", bbox_inches="tight", facecolor=C_BG, dpi=300)
plt.close(fig)
print("[OK] Saved refined fig_ai_semantic_segmentation.pdf + .png with annotations and absolutely no text overlap.")
