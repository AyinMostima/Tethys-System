from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path as MplPath
from matplotlib.patches import FancyBboxPatch
from scipy.signal import stft


CANVAS_WIDTH = 1589
CANVAS_HEIGHT = 868
OUTPUT_DPI = 200

FONT_STACK = ["Arial", "DejaVu Sans", "sans-serif"]
TEXT_DARK = "#202020"
MUTED_TEXT = "#46525A"
ARROW_COLOR = "#4D5255"

GREEN = "#5B944F"
GREEN_DARK = "#4F8847"
GREEN_LIGHT = "#F5FAF3"
BLUE = "#214A78"
BLUE_DARK = "#183E6B"
BLUE_LIGHT = "#F3F7FB"
TEAL = "#2F8790"
TEAL_DARK = "#267985"
TEAL_LIGHT = "#F1F9F9"
ORANGE = "#DF5D13"
ORANGE_DARK = "#CA4F0C"
ORANGE_LIGHT = "#FFF8F2"
PURPLE = "#7F348F"

plt.rcParams.update(
    {
        "font.family": FONT_STACK,
        "font.size": 12,
        "axes.linewidth": 0.8,
        "figure.dpi": 100,
        "savefig.dpi": OUTPUT_DPI,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
    }
)


def _rgb(color: str) -> np.ndarray:
    return np.asarray(mcolors.to_rgb(color), dtype=float)


def _add_vertical_gradient(
    ax,
    extent: tuple[float, float, float, float],
    top_color: str,
    bottom_color: str,
    clip_path,
    zorder: float,
):
    top = _rgb(top_color)
    bottom = _rgb(bottom_color)
    gradient = np.linspace(top, bottom, 256).reshape(256, 1, 3)
    image = ax.imshow(
        gradient,
        extent=extent,
        origin="upper",
        aspect="auto",
        interpolation="bicubic",
        zorder=zorder,
    )
    image.set_clip_path(clip_path)
    return image


def _rounded_box(
    ax,
    x: float,
    y: float,
    width: float,
    height: float,
    facecolor: str,
    edgecolor: str,
    linewidth: float = 1.2,
    radius: float = 10.0,
    zorder: float = 2.0,
    alpha: float = 1.0,
):
    patch = FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=linewidth,
        alpha=alpha,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def draw_column(
    ax,
    x: float,
    width: float,
    title: str,
    header_top: str,
    header_bottom: str,
    body_color: str,
    border_color: str,
):
    y = 27
    height = 812
    header_height = 70
    radius = 17

    _rounded_box(
        ax,
        x + 4,
        y + 5,
        width,
        height,
        "#B8C1C7",
        "none",
        linewidth=0,
        radius=radius,
        zorder=0.4,
        alpha=0.16,
    )
    body = _rounded_box(
        ax,
        x,
        y,
        width,
        height,
        body_color,
        "none",
        linewidth=0,
        radius=radius,
        zorder=0.8,
    )

    header_clip = FancyBboxPatch(
        (x, y),
        width,
        header_height + radius,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        facecolor="none",
        edgecolor="none",
        zorder=1.0,
    )
    ax.add_patch(header_clip)
    _add_vertical_gradient(
        ax,
        (x, x + width, y + header_height + radius, y),
        header_top,
        header_bottom,
        header_clip,
        zorder=1.1,
    )
    ax.add_patch(
        mpatches.Rectangle(
            (x, y + header_height),
            width,
            radius + 2,
            facecolor=body_color,
            edgecolor="none",
            zorder=1.2,
        )
    )
    ax.plot(
        [x, x + width],
        [y + header_height, y + header_height],
        color=border_color,
        linewidth=0.9,
        alpha=0.75,
        zorder=2.5,
    )
    outline = FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        facecolor="none",
        edgecolor=border_color,
        linewidth=1.5,
        zorder=3.0,
    )
    ax.add_patch(outline)
    title_fontsize = 18.5 if "Analysis-ready" in title else 20
    ax.text(
        x + width / 2,
        y + header_height / 2 + 1,
        title,
        ha="center",
        va="center",
        color="white",
        fontsize=title_fontsize,
        fontweight="bold",
        linespacing=1.16,
        zorder=4,
    )
    return body


def draw_flow_arrow(ax, x0: float, x1: float, y: float):
    shaft_height = 15
    head_width = 18
    head_length = 15
    points = [
        (x0, y - shaft_height / 2),
        (x1 - head_length, y - shaft_height / 2),
        (x1 - head_length, y - head_width / 2),
        (x1, y),
        (x1 - head_length, y + head_width / 2),
        (x1 - head_length, y + shaft_height / 2),
        (x0, y + shaft_height / 2),
    ]
    ax.add_patch(
        mpatches.Polygon(
            points,
            closed=True,
            facecolor=ARROW_COLOR,
            edgecolor="none",
            zorder=5,
        )
    )


def draw_down_arrow(ax, center_x: float, top_y: float, bottom_y: float, color: str):
    shaft_width = 13
    head_width = 31
    head_height = 17
    points = [
        (center_x - shaft_width / 2, top_y),
        (center_x + shaft_width / 2, top_y),
        (center_x + shaft_width / 2, bottom_y - head_height),
        (center_x + head_width / 2, bottom_y - head_height),
        (center_x, bottom_y),
        (center_x - head_width / 2, bottom_y - head_height),
        (center_x - shaft_width / 2, bottom_y - head_height),
    ]
    ax.add_patch(
        mpatches.Polygon(
            points,
            closed=True,
            facecolor=color,
            edgecolor="none",
            zorder=6,
        )
    )


def draw_bullet_list(
    ax,
    x: float,
    y: float,
    items: list[str],
    line_gap: float = 27,
    fontsize: float = 13,
):
    for index, item in enumerate(items):
        item_y = y + index * line_gap
        ax.add_patch(
            mpatches.Circle(
                (x, item_y),
                radius=2.3,
                facecolor=TEXT_DARK,
                edgecolor="none",
                zorder=7,
            )
        )
        ax.text(
            x + 12,
            item_y,
            item,
            ha="left",
            va="center",
            fontsize=fontsize,
            color=TEXT_DARK,
            zorder=7,
        )


def _add_clipped_patch(ax, patch, clip_path, zorder: float):
    patch.set_clip_path(clip_path)
    patch.set_zorder(zorder)
    ax.add_patch(patch)
    return patch


def draw_tree(ax, clip_path, x: float, y: float, scale: float, color: str):
    trunk = mpatches.Rectangle(
        (x - 2.1 * scale, y),
        4.2 * scale,
        22 * scale,
        facecolor="#6E5639",
        edgecolor="none",
    )
    _add_clipped_patch(ax, trunk, clip_path, 5.0)
    for offset_x, offset_y, radius in [
        (-7, -2, 11),
        (5, -5, 12),
        (0, -13, 13),
        (11, 2, 9),
    ]:
        crown = mpatches.Circle(
            (x + offset_x * scale, y + offset_y * scale),
            radius * scale,
            facecolor=color,
            edgecolor="none",
            alpha=0.96,
        )
        _add_clipped_patch(ax, crown, clip_path, 5.2)


def draw_landscape(ax, x: float, y: float, width: float, height: float, kind: str):
    clip = _rounded_box(
        ax,
        x,
        y,
        width,
        height,
        "none",
        "none",
        linewidth=0,
        radius=6,
        zorder=3,
    )
    sky = mpatches.Rectangle(
        (x, y),
        width,
        height,
        facecolor="#DCEFE3",
        edgecolor="none",
    )
    _add_clipped_patch(ax, sky, clip, 3.1)

    if kind == "wetland":
        water = mpatches.Rectangle(
            (x, y + height * 0.58),
            width,
            height * 0.42,
            facecolor="#88C7C7",
            edgecolor="none",
        )
        _add_clipped_patch(ax, water, clip, 3.3)
        shore = mpatches.Polygon(
            [
                (x + width * 0.34, y + height * 0.54),
                (x + width, y + height * 0.44),
                (x + width, y + height),
                (x + width * 0.67, y + height),
            ],
            closed=True,
            facecolor="#7FB866",
            edgecolor="none",
        )
        _add_clipped_patch(ax, shore, clip, 3.5)
        for index in range(18):
            reed_x = x + width * (0.48 + index * 0.027)
            reed_height = 8 + (index % 4) * 4
            ax.plot(
                [reed_x, reed_x + 2],
                [y + height * 0.87, y + height * 0.87 - reed_height],
                color="#477C43",
                linewidth=0.8,
                clip_path=clip,
                zorder=5.5,
            )
        tree_specs = [
            (x + width * 0.30, y + height * 0.58, 0.55, "#5E994F"),
            (x + width * 0.45, y + height * 0.53, 0.48, "#78A864"),
            (x + width * 0.78, y + height * 0.43, 0.75, "#4E8D44"),
            (x + width * 0.91, y + height * 0.41, 0.70, "#5A974C"),
        ]
    elif kind == "park":
        ground = mpatches.Rectangle(
            (x, y + height * 0.45),
            width,
            height * 0.55,
            facecolor="#A9CF7E",
            edgecolor="none",
        )
        _add_clipped_patch(ax, ground, clip, 3.3)
        for index, building_height in enumerate([27, 35, 25, 42, 31]):
            building = mpatches.Rectangle(
                (x + width * (0.60 + index * 0.065), y + height * 0.45 - building_height),
                width * 0.052,
                building_height,
                facecolor="#C6DEDA",
                edgecolor="none",
            )
            _add_clipped_patch(ax, building, clip, 3.4)
        path = mpatches.Polygon(
            [
                (x + width * 0.34, y + height),
                (x + width * 0.58, y + height),
                (x + width * 0.53, y + height * 0.55),
                (x + width * 0.49, y + height * 0.55),
            ],
            closed=True,
            facecolor="#D6C28F",
            edgecolor="none",
        )
        _add_clipped_patch(ax, path, clip, 3.6)
        bench_y = y + height * 0.76
        ax.plot(
            [x + width * 0.68, x + width * 0.83],
            [bench_y, bench_y],
            color="#795438",
            linewidth=4,
            clip_path=clip,
            zorder=6,
        )
        ax.plot(
            [x + width * 0.70, x + width * 0.69],
            [bench_y, bench_y + 15],
            color="#795438",
            linewidth=2,
            clip_path=clip,
            zorder=6,
        )
        ax.plot(
            [x + width * 0.81, x + width * 0.82],
            [bench_y, bench_y + 15],
            color="#795438",
            linewidth=2,
            clip_path=clip,
            zorder=6,
        )
        tree_specs = [
            (x + width * 0.12, y + height * 0.58, 0.80, "#4D8D43"),
            (x + width * 0.27, y + height * 0.55, 0.62, "#6EAA55"),
            (x + width * 0.45, y + height * 0.52, 0.72, "#5B9A4A"),
        ]
    else:
        ground = mpatches.Rectangle(
            (x, y + height * 0.47),
            width,
            height * 0.53,
            facecolor="#7FB36A",
            edgecolor="none",
        )
        _add_clipped_patch(ax, ground, clip, 3.3)
        path = mpatches.Polygon(
            [
                (x + width * 0.43, y + height),
                (x + width * 0.64, y + height),
                (x + width * 0.53, y + height * 0.57),
                (x + width * 0.49, y + height * 0.57),
            ],
            closed=True,
            facecolor="#D3BD84",
            edgecolor="none",
        )
        _add_clipped_patch(ax, path, clip, 3.6)
        tree_specs = [
            (x + width * 0.10, y + height * 0.57, 0.76, "#3D7B3D"),
            (x + width * 0.23, y + height * 0.53, 0.84, "#4C8841"),
            (x + width * 0.38, y + height * 0.55, 0.67, "#5B9447"),
            (x + width * 0.70, y + height * 0.51, 0.85, "#467E3D"),
            (x + width * 0.84, y + height * 0.55, 0.73, "#568C43"),
            (x + width * 0.96, y + height * 0.53, 0.80, "#3F7839"),
        ]

    for tree_x, tree_y, scale, tree_color in tree_specs:
        draw_tree(ax, clip, tree_x, tree_y, scale, tree_color)

    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            width,
            height,
            boxstyle="round,pad=0,rounding_size=6",
            facecolor="none",
            edgecolor="#D2E4D1",
            linewidth=0.7,
            zorder=7,
        )
    )


def draw_recorder(ax, x: float, y: float):
    ax.plot([x + 13, x + 13], [y - 36, y - 2], color="#252A2D", linewidth=2.1, zorder=7)
    ax.add_patch(mpatches.Circle((x + 13, y - 39), 4.5, facecolor="#252A2D", edgecolor="none", zorder=7))
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            27,
            59,
            boxstyle="round,pad=0,rounding_size=5",
            facecolor="#2E3336",
            edgecolor="#202326",
            linewidth=1.0,
            zorder=7,
        )
    )
    ax.add_patch(
        FancyBboxPatch(
            (x + 4, y + 7),
            19,
            19,
            boxstyle="round,pad=0,rounding_size=2",
            facecolor="#78817F",
            edgecolor="#B0B8B5",
            linewidth=0.8,
            zorder=8,
        )
    )
    for row in range(2):
        for col in range(3):
            ax.add_patch(
                mpatches.Circle(
                    (x + 7 + col * 6.5, y + 34 + row * 8),
                    1.6,
                    facecolor="#ADB4B0",
                    edgecolor="none",
                    zorder=8,
                )
            )
    ax.add_patch(
        mpatches.Rectangle(
            (x + 9, y + 51),
            9,
            3,
            facecolor="#151819",
            edgecolor="none",
            zorder=8,
        )
    )


# References:
# - Gabor (1946), Theory of communication.
# - SciPy signal.stft implementation of the short-time Fourier transform.
# Mathematical expressions:
# - x(t) = sum_h a_h(t) * sin(2*pi*f_h*t + phi_h) + epsilon(t)
# - X(tau, f) = sum_t x(t) * w(t - tau) * exp(-j*2*pi*f*t)
# Parameter meanings:
# - f_h: illustrative harmonic frequency in Hz.
# - a_h(t): Gaussian event envelope used only for visual texture.
# - w: Hann analysis window; tau: frame time; f: frequency.
# This signal is a visual proxy and is not used by the Tethys calculations.
def make_visual_audio(seed: int, duration: float = 1.2, sample_rate: int = 8000):
    rng = np.random.default_rng(seed)
    time = np.linspace(0.0, duration, int(duration * sample_rate), endpoint=False)
    signal = 0.035 * rng.standard_normal(time.size)
    signal += 0.11 * np.sin(2 * np.pi * 160 * time)

    centers = np.array([0.12, 0.24, 0.38, 0.54, 0.70, 0.86, 1.02])
    centers += rng.normal(0.0, 0.012, centers.size)
    fundamentals = [520, 680, 870, 610, 980, 740, 1120]
    for index, center in enumerate(centers):
        width = 0.018 + 0.005 * (index % 3)
        envelope = np.exp(-0.5 * ((time - center) / width) ** 2)
        fundamental = fundamentals[index]
        for harmonic in range(1, 6):
            amplitude = (0.62 / harmonic) * (1.0 + 0.08 * rng.standard_normal())
            phase = rng.uniform(0.0, 2 * np.pi)
            signal += amplitude * envelope * np.sin(
                2 * np.pi * fundamental * harmonic * time + phase
            )
    maximum = float(np.max(np.abs(signal)))
    if maximum > 0:
        signal = signal / maximum
    return time, signal


def make_visual_spectrogram(seed: int) -> np.ndarray:
    _, signal = make_visual_audio(seed)
    _, _, spectrum = stft(
        signal,
        fs=8000,
        window="hann",
        nperseg=256,
        noverlap=224,
        boundary=None,
        padded=False,
    )
    magnitude = np.abs(spectrum)
    magnitude = 20.0 * np.log10(magnitude + 1e-6)
    low = float(np.percentile(magnitude, 8))
    high = float(np.percentile(magnitude, 99.6))
    normalized = np.clip((magnitude - low) / max(high - low, 1e-9), 0.0, 1.0)
    event_profile = np.percentile(normalized, 88, axis=0, keepdims=True)
    normalized = np.maximum(normalized, 0.58 * event_profile)
    return normalized


def draw_waveform(
    ax,
    x: float,
    center_y: float,
    width: float,
    height: float,
    seed: int,
    linewidth: float = 1.2,
):
    _, signal = make_visual_audio(seed)
    sample_index = np.linspace(0, signal.size - 1, 360).astype(int)
    sampled = signal[sample_index]
    sampled /= max(float(np.max(np.abs(sampled))), 1e-9)
    x_values = np.linspace(x, x + width, sampled.size)
    y_values = center_y - sampled * height / 2
    ax.plot(x_values, y_values, color="#252A2C", linewidth=linewidth, zorder=8)


def draw_spectrogram(ax, x: float, y: float, width: float, height: float, seed: int):
    image = make_visual_spectrogram(seed)
    ax.imshow(
        image,
        cmap="magma",
        extent=(x, x + width, y + height, y),
        origin="upper",
        aspect="auto",
        interpolation="bilinear",
        vmin=0.02,
        vmax=1.0,
        zorder=7,
    )
    ax.add_patch(
        mpatches.Rectangle(
            (x, y),
            width,
            height,
            facecolor="none",
            edgecolor="#7B3D75",
            linewidth=0.8,
            zorder=8,
        )
    )


def draw_database_icon(ax, x: float, y: float):
    width = 58
    height = 58
    ax.add_patch(
        mpatches.Rectangle(
            (x, y + 9),
            width,
            height - 18,
            facecolor="#8CC1DD",
            edgecolor=BLUE,
            linewidth=1.5,
            zorder=7,
        )
    )
    for offset in [9, 27, 45]:
        ax.add_patch(
            mpatches.Ellipse(
                (x + width / 2, y + offset),
                width,
                17,
                facecolor="#8CC1DD" if offset == 9 else "none",
                edgecolor=BLUE,
                linewidth=1.5,
                zorder=8,
            )
        )


def draw_shield_icon(ax, x: float, y: float):
    vertices = [
        (x, y),
        (x + 24, y - 9),
        (x + 48, y),
        (x + 43, y + 35),
        (x + 24, y + 50),
        (x + 5, y + 35),
    ]
    path = MplPath(vertices + [vertices[0]])
    ax.add_patch(
        mpatches.PathPatch(path, facecolor="#216B9B", edgecolor="none", zorder=7)
    )
    ax.plot(
        [x + 13, x + 22, x + 37],
        [y + 22, y + 32, y + 13],
        color="white",
        linewidth=4,
        solid_capstyle="round",
        zorder=8,
    )


def draw_bar_icon(
    ax,
    x: float,
    baseline_y: float,
    heights: list[float],
    width: float,
    gap: float,
    color: str,
):
    for index, height in enumerate(heights):
        ax.add_patch(
            mpatches.Rectangle(
                (x + index * (width + gap), baseline_y - height),
                width,
                height,
                facecolor=color,
                edgecolor="none",
                zorder=7,
            )
        )
    right = x + len(heights) * (width + gap) - gap
    ax.plot([x - 7, right + 6], [baseline_y, baseline_y], color=color, linewidth=1.3, zorder=8)


# References:
# - Quinn (2006), General Equal-Tempered Harmony, Part I.
# - Quinn (2007), General Equal-Tempered Harmony, Parts II and III.
# Mathematical expressions:
# - Z_b = sum(k=0..11) w_k * exp(-2*pi*i*b*k/12)
# - F(12,b) = abs(Z_b)
# - H_delta = F(12,5)_norm - F(12,4)_norm
# Parameter meanings:
# - w_k: normalized pitch-class weight for class k.
# - b: Fourier balance order; b=5 and b=4 support CCI and SDI views.
# The polygon below is an illustrative glyph, not a recomputation of metrics.
def draw_fourier_glyph(
    ax,
    center_x: float,
    center_y: float,
    radius: float,
    color: str,
    values: list[float],
    spokes: int = 12,
):
    ax.add_patch(
        mpatches.Circle(
            (center_x, center_y),
            radius,
            facecolor="none",
            edgecolor=color,
            linewidth=1.5,
            zorder=7,
        )
    )
    angles = np.linspace(-np.pi / 2, 3 * np.pi / 2, spokes, endpoint=False)
    for angle in angles:
        ax.plot(
            [center_x, center_x + radius * np.cos(angle)],
            [center_y, center_y + radius * np.sin(angle)],
            color=color,
            linewidth=0.45,
            alpha=0.26,
            zorder=6.5,
        )
    repeated = np.resize(np.asarray(values, dtype=float), spokes)
    radial = radius * (0.22 + 0.72 * repeated)
    points = np.column_stack(
        [center_x + radial * np.cos(angles), center_y + radial * np.sin(angles)]
    )
    points = np.vstack([points, points[0]])
    ax.plot(
        points[:, 0],
        points[:, 1],
        color=color,
        linewidth=2.0,
        solid_capstyle="round",
        solid_joinstyle="round",
        zorder=8,
    )
    ax.add_patch(
        mpatches.Circle(
            (center_x, center_y),
            radius=2.4,
            facecolor=color,
            edgecolor="none",
            zorder=9,
        )
    )


def draw_gear(ax, center_x: float, center_y: float, radius: float, color: str):
    for angle in np.linspace(0.0, 2 * np.pi, 8, endpoint=False):
        x0 = center_x + radius * 0.75 * np.cos(angle)
        y0 = center_y + radius * 0.75 * np.sin(angle)
        x1 = center_x + radius * 1.15 * np.cos(angle)
        y1 = center_y + radius * 1.15 * np.sin(angle)
        ax.plot([x0, x1], [y0, y1], color=color, linewidth=5, solid_capstyle="butt", zorder=8)
    ax.add_patch(mpatches.Circle((center_x, center_y), radius, facecolor=color, edgecolor="none", zorder=8))
    ax.add_patch(mpatches.Circle((center_x, center_y), radius * 0.36, facecolor="white", edgecolor="none", zorder=9))


def draw_file_icon(ax, x: float, y: float):
    width = 48
    height = 62
    fold = 15
    vertices = [
        (x, y),
        (x + width - fold, y),
        (x + width, y + fold),
        (x + width, y + height),
        (x, y + height),
    ]
    path = MplPath(vertices + [vertices[0]])
    ax.add_patch(mpatches.PathPatch(path, facecolor="white", edgecolor=GREEN, linewidth=2.2, zorder=7))
    ax.plot([x + width - fold, x + width - fold, x + width], [y, y + fold, y + fold], color=GREEN, linewidth=1.5, zorder=8)
    for offset in [28, 39, 50]:
        ax.plot([x + 10, x + width - 9], [y + offset, y + offset], color=GREEN, linewidth=2.0, zorder=8)


def draw_table_icon(ax, x: float, y: float, color: str):
    width = 91
    height = 78
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            width,
            height,
            boxstyle="round,pad=0,rounding_size=5",
            facecolor="white",
            edgecolor=color,
            linewidth=2.1,
            zorder=7,
        )
    )
    ax.add_patch(
        mpatches.Rectangle(
            (x, y),
            width,
            18,
            facecolor=color,
            edgecolor="none",
            zorder=7.5,
        )
    )
    for column in [width / 3, 2 * width / 3]:
        ax.plot([x + column, x + column], [y + 18, y + height], color=color, linewidth=1.3, zorder=8)
    for row in [18 + 20, 18 + 40]:
        ax.plot([x, x + width], [y + row, y + row], color=color, linewidth=1.3, zorder=8)


def draw_column_one(ax, x: float, width: float):
    ax.text(
        x + width / 2,
        142,
        "Urban recording sites",
        ha="center",
        va="center",
        fontsize=16,
        fontweight="bold",
        color=TEXT_DARK,
        zorder=8,
    )

    rows = [
        ("CM", "Wetland", "wetland", 184, 222),
        ("JH", "Urban park", "park", 341, 379),
        ("ZS", "Woodland", "woodland", 498, 536),
    ]
    for code, habitat, kind, text_y, image_y in rows:
        ax.text(x + 42, text_y + 18, code, ha="left", va="center", fontsize=14, fontweight="bold", zorder=8)
        ax.text(x + 97, text_y + 18, habitat, ha="left", va="center", fontsize=13.5, zorder=8)
        draw_landscape(ax, x + 28, image_y, 230, 82, kind)
        draw_recorder(ax, x + 270, image_y + 11)

    for offset in [-17, 0, 17]:
        ax.add_patch(mpatches.Circle((x + width / 2 + offset, 651), 3.5, facecolor="#5B6568", edgecolor="none", zorder=7))

    ax.plot([x, x + width], [675, 675], color="#A8C9A3", linewidth=0.9, zorder=4)
    draw_waveform(ax, x + 34, 727, 188, 50, seed=11, linewidth=1.1)
    draw_file_icon(ax, x + 243, 692)
    ax.text(
        x + width / 2,
        786,
        "1-min recordings",
        ha="center",
        va="center",
        fontsize=14,
        zorder=8,
    )
    ax.text(
        x + width / 2,
        813,
        "+ metadata",
        ha="center",
        va="center",
        fontsize=14,
        zorder=8,
    )


def draw_column_two(ax, x: float, width: float):
    card_x = x + 17
    card_width = width - 34

    _rounded_box(ax, card_x, 130, card_width, 181, "#F6F9FC", "#9CBBD4", 1.2, 10, 3)
    draw_database_icon(ax, x + 44, 149)
    draw_shield_icon(ax, x + 72, 232)
    ax.text(x + 152, 151, "Data loading &\nquality control", ha="left", va="top", fontsize=16, fontweight="bold", linespacing=1.16, zorder=8)
    draw_bullet_list(ax, x + 151, 230, ["record check", "valid duration", "traceability"], line_gap=28, fontsize=13)

    _rounded_box(ax, card_x, 325, card_width, 155, "#F6F9FC", "#9CBBD4", 1.2, 10, 3)
    draw_bar_icon(ax, x + 49, 439, [30, 54, 76, 46, 62], 12, 6, GREEN)
    ax.text(x + 152, 342, "Acoustic indices", ha="left", va="top", fontsize=16, fontweight="bold", zorder=8)
    draw_bullet_list(ax, x + 151, 390, ["ACI", "NDSI", "Bio/Anthro energy"], line_gap=28, fontsize=13)

    _rounded_box(ax, card_x, 495, card_width, 184, "#F6F9FC", "#9CBBD4", 1.2, 10, 3)
    draw_spectrogram(ax, x + 35, 511, 91, 62, seed=23)
    draw_fourier_glyph(ax, x + 81, 625, 34, PURPLE, [0.76, 0.42, 0.68, 0.33, 0.86, 0.51])
    ax.text(x + 152, 514, "Relational soundscape\nfeature extraction", ha="left", va="top", fontsize=14.3, fontweight="bold", linespacing=1.16, zorder=8)
    ax.text(x + 152, 584, "spectrogram ->\n12-bin profile ->\nFourier balances", ha="left", va="top", fontsize=13, linespacing=1.25, zorder=8)

    ax.plot([x, x + width], [695, 695], color="#7EA4C7", linewidth=1.0, zorder=4)
    draw_gear(ax, x + 99, 731, 13, "#2D6A9C")
    ax.text(x + 127, 731, "Tethys Orchestrator", ha="left", va="center", fontsize=15.5, fontweight="bold", color=BLUE, zorder=8)
    ax.text(x + width / 2, 779, "modular analyzers  -  batch processing", ha="center", va="center", fontsize=12.2, zorder=8)
    ax.text(x + width / 2, 807, "checkpointing  -  provenance", ha="center", va="center", fontsize=12.2, zorder=8)


def draw_pitch_profile(ax, x: float, y: float, width: float, height: float):
    values = np.asarray([0.34, 0.66, 0.28, 0.78, 0.48, 0.22, 0.67, 0.54, 0.47, 0.70, 0.43, 0.62])
    chart_left = x + 15
    chart_right = x + width - 10
    chart_top = y + 8
    chart_bottom = y + height - 19
    for level in np.linspace(chart_top, chart_bottom, 4):
        ax.plot([chart_left, chart_right], [level, level], color="#C6DCDD", linewidth=0.7, zorder=5)
    bar_step = (chart_right - chart_left) / 12
    for index, value in enumerate(values):
        center = chart_left + (index + 0.5) * bar_step
        ax.plot([center, center], [chart_top, chart_bottom], color="#B7D2D4", linewidth=0.6, zorder=5)
        bar_height = value * (chart_bottom - chart_top)
        ax.add_patch(
            mpatches.Rectangle(
                (center - bar_step * 0.32, chart_bottom - bar_height),
                bar_step * 0.64,
                bar_height,
                facecolor=TEAL,
                edgecolor="none",
                zorder=7,
            )
        )
        ax.text(center, y + height, str(index + 1), ha="center", va="top", fontsize=9.5, zorder=8)
    ax.plot([chart_left, chart_right], [chart_bottom, chart_bottom], color="#697C7F", linewidth=1.1, zorder=7)


def draw_column_three(ax, x: float, width: float):
    card_x = x + 17
    card_width = width - 34

    _rounded_box(ax, card_x, 128, card_width, 166, "#F7FBFB", "#9CCACC", 1.1, 10, 3)
    ax.text(x + width / 2, 149, "Audio / Spectrogram", ha="center", va="center", fontsize=15.5, fontweight="bold", zorder=8)
    draw_waveform(ax, x + 30, 220, 140, 63, seed=31, linewidth=1.05)
    draw_spectrogram(ax, x + 178, 173, 177, 90, seed=32)
    draw_down_arrow(ax, x + width / 2, 278, 313, TEAL)

    _rounded_box(ax, card_x, 308, card_width, 163, "#F7FBFB", "#9CCACC", 1.1, 10, 3)
    ax.text(x + width / 2, 330, "Pitch-class profile (12-bin)", ha="center", va="center", fontsize=15, fontweight="bold", zorder=8)
    draw_pitch_profile(ax, x + 16, 354, width - 32, 92)
    draw_down_arrow(ax, x + width / 2, 473, 507, TEAL)

    _rounded_box(ax, card_x, 502, card_width, 224, "#F7FBFB", "#9CCACC", 1.1, 10, 3)
    ax.text(x + width / 2, 531, "Relational coordinates\n(Fourier balances)", ha="center", va="center", fontsize=14.5, fontweight="bold", linespacing=1.18, zorder=8)
    centers = [x + 79, x + 193, x + 307]
    labels = ["CCI", "SDI", "H_delta"]
    colors = [TEAL, "#EC7921", PURPLE]
    values = [
        [0.85, 0.35, 0.55, 0.76, 0.30, 0.61],
        [0.50, 0.91, 0.38, 0.68, 0.45, 0.77],
        [0.72, 0.42, 0.84, 0.33, 0.67, 0.55],
    ]
    for center, label, color, glyph_values in zip(centers, labels, colors, values):
        draw_fourier_glyph(ax, center, 633, 43, color, glyph_values)
        ax.text(center, 705, label, ha="center", va="center", fontsize=13.2, fontweight="bold", zorder=8)

    _rounded_box(ax, card_x, 740, card_width, 81, "#C7E0DF", "none", 0, 10, 3)
    ax.text(x + width / 2, 780, "Structural representation of\nsoundscape organization", ha="center", va="center", fontsize=14, fontweight="bold", linespacing=1.18, zorder=8)


def draw_column_four(ax, x: float, width: float):
    card_x = x + 17
    card_width = width - 34

    _rounded_box(ax, card_x, 120, card_width, 166, "#FFF9F4", "#F2B07F", 1.1, 10, 3)
    draw_table_icon(ax, x + 43, 163, ORANGE)
    ax.text(x + 160, 202, "Harmonized\nrecords", ha="left", va="center", fontsize=16, fontweight="bold", linespacing=1.25, zorder=8)

    _rounded_box(ax, card_x, 304, card_width, 167, "#FFF9F4", "#F2B07F", 1.1, 10, 3)
    draw_bar_icon(ax, x + 46, 426, [35, 58, 80, 51], 17, 9, GREEN)
    ax.text(x + 160, 389, "Acoustic\nmetrics", ha="left", va="center", fontsize=16, fontweight="bold", linespacing=1.25, zorder=8)

    _rounded_box(ax, card_x, 491, card_width, 169, "#FFF9F4", "#F2B07F", 1.1, 10, 3)
    draw_fourier_glyph(ax, x + 84, 576, 45, PURPLE, [0.80, 0.44, 0.62, 0.31, 0.88, 0.52])
    ax.text(x + 160, 574, "Soundscape-space\ncoordinates\n(CCI, SDI,\nH_delta)", ha="left", va="center", fontsize=11.8, fontweight="bold", linespacing=1.18, zorder=8)

    ax.plot([x, x + width], [692, 692], color="#F0B287", linewidth=0.9, zorder=4)
    _rounded_box(ax, card_x, 693, card_width, 129, "#FBE9D9", "none", 0, 10, 3)
    graph_x = [x + 42, x + 70, x + 94, x + 116]
    graph_y = [773, 744, 758, 718]
    ax.plot(graph_x, graph_y, color=ORANGE, linewidth=2.2, zorder=8)
    for point_x, point_y in zip(graph_x, graph_y):
        ax.add_patch(mpatches.Circle((point_x, point_y), 4.8, facecolor=ORANGE, edgecolor="none", zorder=9))
    ax.plot([x + 39, x + 122], [787, 787], color=ORANGE, linewidth=1.5, zorder=8)
    ax.text(x + 137, 757, "For downstream\nstatistical analysis\nand forecasting", ha="left", va="center", fontsize=13.1, linespacing=1.25, zorder=8)


def build_figure():
    figure = plt.figure(figsize=(CANVAS_WIDTH / 100, CANVAS_HEIGHT / 100), dpi=100)
    axes = figure.add_axes([0, 0, 1, 1])
    axes.set_xlim(0, CANVAS_WIDTH)
    axes.set_ylim(CANVAS_HEIGHT, 0)
    axes.axis("off")
    figure.patch.set_facecolor("white")
    axes.set_facecolor("white")

    columns = [
        (14, 338, "1. Acoustic data", "#64A45A", GREEN_DARK, GREEN_LIGHT, GREEN),
        (390, 396, "2. Tethys processing\nframework", "#285581", BLUE_DARK, BLUE_LIGHT, BLUE),
        (823, 386, "3. Soundscape structure\nspace", "#3A969C", TEAL_DARK, TEAL_LIGHT, TEAL),
        (1247, 331, "4. Analysis-ready output", "#EA6B20", ORANGE_DARK, ORANGE_LIGHT, ORANGE),
    ]
    for x, width, title, top, bottom, body, border in columns:
        draw_column(axes, x, width, title, top, bottom, body, border)

    draw_flow_arrow(axes, 352, 390, 397)
    draw_flow_arrow(axes, 786, 823, 397)
    draw_flow_arrow(axes, 1209, 1247, 397)

    draw_column_one(axes, 14, 338)
    draw_column_two(axes, 390, 396)
    draw_column_three(axes, 823, 386)
    draw_column_four(axes, 1247, 331)
    return figure


def main():
    output_dir = Path(__file__).resolve().parent
    figure = build_figure()

    outputs = {
        "png": output_dir / "fig_system_architecture.png",
        "pdf": output_dir / "fig_system_architecture.pdf",
        "svg": output_dir / "fig_system_architecture.svg",
    }
    figure.savefig(outputs["png"], dpi=OUTPUT_DPI, facecolor="white", pad_inches=0)
    figure.savefig(outputs["pdf"], facecolor="white", pad_inches=0)
    figure.savefig(outputs["svg"], facecolor="white", pad_inches=0)
    plt.close(figure)

    for output_path in outputs.values():
        print(f"[OK] {output_path}")


if __name__ == "__main__":
    main()
