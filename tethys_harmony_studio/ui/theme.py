"""
Aesthetic Theme Specification and Color Mapping for Tethys Harmony Studio.

Provides:
    - Dual visual themes:
        1. 'abyssal_dark' (Tethys Abyssal Dark - DAW + Nature dark glass aesthetic)
        2. 'manuscript_light' (Academic Manuscript Light - publication-ready print theme)
    - Locked Fourier Balance colors for F(12, 1..6)
    - Circle-of-Fifths 12-pitch-class color wheel (Scriabin/Newton/Cohn inspired)
    - Quality Gate status colors
"""
from __future__ import annotations

from typing import Any, Dict

from tethys_harmony_studio.config.scales_and_modes import PITCH_CLASS_NAMES


# Locked Fourier Balance Colors (Step 04 Section 3.2)
FOURIER_BALANCE_COLORS: Dict[int, str] = {
    1: "#00BBF9",  # F1 Chromatic Adjacency - Glacier Blue
    2: "#FB5607",  # F2 Tritone Polarity - Lava Orange
    3: "#9B5DE5",  # F3 Augmented Triad - Nebula Purple
    4: "#FF4D6D",  # F4 Octatonic / Diminished Tension - Coral Red
    5: "#00F5D4",  # F5 Diatonic / Fifth Consonance - Emerald Cyan
    6: "#FFB703",  # F6 Whole-Tone Scale - Amber Gold
}

FOURIER_BALANCE_LABELS: Dict[int, str] = {
    1: "F1 Chromatic",
    2: "F2 Tritone",
    3: "F3 Augmented",
    4: "F4 Octatonic/Dim",
    5: "F5 Diatonic/5th",
    6: "F6 Whole-Tone",
}

# Circle-of-Fifths 12 Pitch-Class Color Wheel (keyed by pitch class 0..11)
# Ordered around the circle of fifths for smooth harmonic hue transitions
PITCH_CLASS_COLORS_HEX: Dict[int, str] = {
    0: "#00F5D4",   # C  - Bright Cyan-Teal
    7: "#00D2FF",   # G  - Sky Azure
    2: "#3A86FF",   # D  - Royal Blue
    9: "#6C63FF",   # A  - Indigo Violet
    4: "#9B5DE5",   # E  - Amethyst Purple
    11: "#C77DFF",  # B  - Orchid Magenta
    6: "#FF4D6D",   # F# - Crimson Coral
    1: "#FF758F",   # C# - Rose Pink
    8: "#FB5607",   # G# - Sunset Orange
    3: "#FF9F1C",   # D# - Warm Amber
    10: "#FFB703",  # A# - Golden Yellow
    5: "#52B788",   # F  - Jade Green
}

QUALITY_STATUS_COLORS: Dict[str, str] = {
    "RELIABLE": "#00F5D4",
    "UNRELIABLE": "#FFB703",
    "NOISE_DOMINATED": "#64748B",
}

THEMES: Dict[str, Dict[str, Any]] = {
    "abyssal_dark": {
        "name": "Tethys Abyssal Dark",
        "bg_primary": "#070B14",
        "bg_secondary": "#0E1628",
        "bg_panel": "#111C33",
        "bg_card": "#162440",
        "text_primary": "#F1F5F9",
        "text_secondary": "#94A3B8",
        "text_muted": "#64748B",
        "border_color": "#1E293B",
        "grid_color": "#1E293B",
        "accent_cyan": "#00F5D4",
        "accent_coral": "#FF4D6D",
        "accent_amber": "#FFB703",
        "accent_purple": "#9B5DE5",
        "waveform_minmax": "#1E40AF",
        "waveform_rms": "#00F5D4",
        "playhead": "#FF4D6D",
        "fourier_colors": FOURIER_BALANCE_COLORS,
        "pc_colors": PITCH_CLASS_COLORS_HEX,
    },
    "manuscript_light": {
        "name": "Academic Manuscript Light",
        "bg_primary": "#FFFFFF",
        "bg_secondary": "#F8FAFC",
        "bg_panel": "#F1F5F9",
        "bg_card": "#FFFFFF",
        "text_primary": "#0F172A",
        "text_secondary": "#334155",
        "text_muted": "#64748B",
        "border_color": "#CBD5E1",
        "grid_color": "#E2E8F0",
        "accent_cyan": "#0D9488",
        "accent_coral": "#E11D48",
        "accent_amber": "#D97706",
        "accent_purple": "#7C3AED",
        "waveform_minmax": "#93C5FD",
        "waveform_rms": "#0F766E",
        "playhead": "#E11D48",
        "fourier_colors": {
            1: "#0284C7",
            2: "#EA580C",
            3: "#7C3AED",
            4: "#E11D48",
            5: "#0D9488",
            6: "#D97706",
        },
        "pc_colors": PITCH_CLASS_COLORS_HEX,
    },
}


def get_theme(theme_name: str = "abyssal_dark") -> Dict[str, Any]:
    """Return theme dictionary for 'abyssal_dark' or 'manuscript_light'."""
    key = str(theme_name).lower().strip()
    if key in ("light", "manuscript", "manuscript_light", "academic"):
        return THEMES["manuscript_light"]
    return THEMES["abyssal_dark"]


def get_pitch_class_color(pc_or_note: Any) -> str:
    """
    Map a pitch class integer (0..11) or note string ('C'..'B') to its Circle-of-Fifths hex color.

    References:
        - Cohn, R. (2012). Audacious Euphony: Chromatic Harmony and the Triad's Second Nature.
          Oxford University Press.

    Equations (ASCII):
        fifth_step(pc) = (7 * pc) mod 12
        color = PITCH_CLASS_COLORS_HEX[pc mod 12]

    Parameters:
        pc_or_note (int | str): Pitch class index (0..11) or pitch-class name.

    Returns:
        str: Hex color code '#RRGGBB'.
    """
    if isinstance(pc_or_note, int):
        return PITCH_CLASS_COLORS_HEX.get(pc_or_note % 12, "#00F5D4")
    s = str(pc_or_note).strip()
    if s in PITCH_CLASS_NAMES:
        return PITCH_CLASS_COLORS_HEX[PITCH_CLASS_NAMES.index(s)]
    return "#00F5D4"


def get_h_delta_color(h_delta_norm: float) -> str:
    """
    Map normalized harmonic balance differential H_delta_norm = F5_norm - F4_norm
    to a continuous hex color between Coral Red (-1.0) and Emerald Cyan (+1.0).

    References:
        - Quinn, I. (2006). General equal-tempered harmony. Perspectives of New Music.

    Equations (ASCII):
        alpha = clip((H_delta_norm + 0.35) / 0.70, 0.0, 1.0)
        RGB = (1 - alpha) * RGB_coral + alpha * RGB_emerald

    Parameters:
        h_delta_norm (float): Normalized H_delta value in [-1, 1].

    Returns:
        str: Hex color code '#RRGGBB'.
    """
    val = float(h_delta_norm)
    alpha = max(0.0, min(1.0, (val + 0.35) / 0.70))
    # Coral (#FF4D6D = 255, 77, 109) -> Emerald (#00F5D4 = 0, 245, 212)
    r = int(round((1.0 - alpha) * 255.0 + alpha * 0.0))
    g = int(round((1.0 - alpha) * 77.0 + alpha * 245.0))
    b = int(round((1.0 - alpha) * 109.0 + alpha * 212.0))
    return f"#{r:02X}{g:02X}{b:02X}"
