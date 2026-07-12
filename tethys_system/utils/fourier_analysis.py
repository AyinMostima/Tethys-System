"""
Fourier Analysis Utilities for Tethys System

This module provides functions for advanced Fourier-based musicological analysis,
including the calculation and visualization of Fourier Balance based on the
theories of Ian Quinn and Emmanuel Amiot.
"""
import math
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyArrowPatch
from matplotlib.lines import Line2D
import matplotlib.patheffects as pe
from collections import Counter
from typing import List, Dict, Optional, Union

# --- Pitch Class Conversion ---

PITCH_CLASS_MAP = {
    'C': 0, 'B#': 0,
    'C#': 1, 'DB': 1,
    'D': 2,
    'D#': 3, 'EB': 3,
    'E': 4, 'FB': 4,
    'F': 5, 'E#': 5,
    'F#': 6, 'GB': 6,
    'G': 7,
    'G#': 8, 'AB': 8,
    'A': 9,
    'A#': 10, 'BB': 10,
    'B': 11, 'CB': 11
}

PC_TO_NOTE_SHARPS = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
PC_TO_NOTE_FLATS = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B']

def note_to_pc(note: str) -> Optional[int]:
    """
    Converts a note name (e.g., 'C#', 'Db') to its corresponding pitch class integer (0-11).

    Args:
        note (str): The note name.

    Returns:
        Optional[int]: The pitch class integer, or None if the note name is invalid.
    """
    return PITCH_CLASS_MAP.get(note.upper())

def pc_to_note(pc: Union[int, List[int]], prefer_sharps: bool = True) -> Union[str, List[str]]:
    """
    Converts a pitch class integer (or a list of them) back to a note name.

    Args:
        pc (Union[int, List[int]]): A single pitch class integer or a list of them.
        prefer_sharps (bool): If True, use sharps (C#); otherwise, use flats (Db).

    Returns:
        Union[str, List[str]]: The corresponding note name or list of note names.
        
    Raises:
        TypeError: If the input is not an integer or a list of integers.
        ValueError: If a pitch class is outside the valid range (0-11).
    """
    if isinstance(pc, list):
        return [pc_to_note(p, prefer_sharps) for p in pc]
    elif isinstance(pc, int):
        if not 0 <= pc <= 11:
            raise ValueError("Pitch class must be between 0 and 11.")
        return PC_TO_NOTE_SHARPS[pc] if prefer_sharps else PC_TO_NOTE_FLATS[pc]
    else:
        raise TypeError("Input must be an integer or a list of integers.")

def parse_chord_to_pcs(chord_str: str) -> List[int]:
    """
    Parses a chord name string (e.g., 'Em', 'G#m', 'F#') into a list of pitch class integers.
    Supports major (e.g., 'C') and minor (e.g., 'Cm') triads.

    Args:
        chord_str (str): The chord name.

    Returns:
        List[int]: A list of pitch class integers representing the chord. Returns
                   an empty list if the chord name is not recognized.
    """
    match = re.match(r"^([A-G][#b]?)(m)?$", chord_str, re.IGNORECASE)
    if not match:
        return []
    
    try:
        root_name = match.group(1).upper()
        quality = 'min' if match.group(2) else 'maj'
        pc = note_to_pc(root_name)
        if pc is None: return []
    except (KeyError, AttributeError):
        return []

    if quality == 'maj':
        return [pc, (pc + 4) % 12, (pc + 7) % 12]  # Major triad
    else: # minor
        return [pc, (pc + 3) % 12, (pc + 7) % 12]  # Minor triad

# --- Fourier Balance Calculation ---

def calculate_fourier_balance(
    pc_set: List[Union[int, str]],
    balances: range = range(1, 7),
    weights: Optional[Dict[int, float]] = None
) -> Dict[int, float]:
    """
    Calculates the force for each Fourier balance based on a set of pitch classes.

    Args:
        pc_set (List[Union[int, str]]): A list of pitch classes, which can be
                                        integers (0-11) or note names.
        balances (range): The range of Fourier balances to calculate.
        weights (Optional[Dict[int, float]]): A dictionary mapping pitch classes
                                              to specific weights. If None, all
                                              weights are 1.

    Returns:
        Dict[int, float]: A dictionary mapping each balance number to its calculated force.
    """
    # Convert any note names to pitch class integers
    int_pc_set = [note_to_pc(n) if isinstance(n, str) else n for n in pc_set]
    int_pc_set = [n for n in int_pc_set if n is not None] # Filter out invalid notes
    
    pc_counts = Counter(int_pc_set)
    results = {}

    for b in balances:
        sum_x, sum_y = 0.0, 0.0
        for pc, count in pc_counts.items():
            weight = weights.get(pc, 1.0) if weights else 1.0
            angle_rad = math.radians(30 * b * pc)
            
            # Vector components
            sum_x += weight * count * math.sin(angle_rad)
            sum_y += weight * count * math.cos(angle_rad)
        
        # Resultant force magnitude
        force = math.sqrt(sum_x**2 + sum_y**2)
        results[b] = round(force, 4)
        
    return results

def calculate_weighted_chord_balances(chord_list: List[str]) -> Dict[str, float]:
    """
    Calculates weighted Fourier balance values for a list of chords.
    The weight for each pitch class is determined by its frequency of occurrence
    across all chords, normalized by the maximum frequency.

    Args:
        chord_list (List[str]): A list of chord names.

    Returns:
        Dict[str, float]: A dictionary with formatted keys ('balance1', 'balance2', etc.)
                          and their corresponding force values. Returns zeros if no
                          valid pitch classes can be parsed.
    """
    all_pcs = [pc for chord in chord_list for pc in parse_chord_to_pcs(chord)]
    
    if not all_pcs:
        return {f'balance{i}': 0.0 for i in range(1, 7)}
        
    pc_counter = Counter(all_pcs)
    max_count = max(pc_counter.values())
    weights = {pc: count / max_count for pc, count in pc_counter.items()}
    
    unique_pcs = list(pc_counter.keys())
    
    balance_results = calculate_fourier_balance(unique_pcs, weights=weights)
    
    return {f'balance{b}': force for b, force in balance_results.items()}

# --- Visualization ---

def plot_fourier_balance_vectors(
    primary_classes: List[str],
    combined_class: str,
    df: pd.DataFrame,
    balance: int,
    use_weight: bool = False,
    show_combined_force: bool = True,
    colors: Optional[List[str]] = None,
    alpha: float = 1.0,
    text_expand_factor: tuple = (1.2, 1.2),
    output_path: Optional[str] = None
):
    """
    Generates a vector analysis plot for a single Fourier Balance.

    This function visualizes the force vectors for individual classes and their
    combined force, providing a clear picture of their interaction within a
    specific Fourier balance.

    Args:
        primary_classes (List[str]): A list of class names to be plotted as individual vectors.
        combined_class (str): The name of the class representing the combination of primary classes.
        df (pd.DataFrame): DataFrame containing 'class', 'pc-set', and optionally 'set_weight' columns.
        balance (int): The Fourier balance number (1-6) to plot.
        use_weight (bool): Whether to use the 'set_weight' column for calculations.
        show_combined_force (bool): If True, displays the resultant force vector of the combined class.
        colors (Optional[List[str]]): A list of colors for the primary class vectors.
        alpha (float): Transparency level for the plotted vectors.
        text_expand_factor (tuple): Expansion factor for adjust_text to prevent label overlap.
        output_path (Optional[str]): If provided, saves the plot to this file path.
    """
    try:
        from adjustText import adjust_text
    except ImportError:
        print("Please install adjustText for optimal label placement: pip install adjustText")
        adjust_text = None

    if colors is None:
        colors = ['#4E79A7', '#59A14F', '#EDC948', '#AF7AA1', "#B95756", "#FD9270"]

    fig = plt.figure(figsize=(8, 8), facecolor='none')
    ax = fig.add_subplot(111)
    
    texts = []
    
    # --- Plot Individual Class Vectors ---
    single_arrows_data = []
    for i, class_name in enumerate(primary_classes):
        row = df[df['class'] == class_name]
        if row.empty:
            print(f"Warning: Class '{class_name}' not found in DataFrame. Skipping.")
            continue
            
        pc_set = row['pc-set'].iloc[0]
        weights = row['set_weight'].iloc[0] if use_weight and 'set_weight' in row.columns else None
        
        balance_forces = calculate_fourier_balance(pc_set, balances=[balance], weights=weights)
        force_magnitude = balance_forces[balance]
        
        # Calculate vector components for this single class
        int_pc_set = [note_to_pc(n) for n in pc_set if note_to_pc(n) is not None]
        pc_counts = Counter(int_pc_set)
        
        total_x, total_y = 0.0, 0.0
        for pc, count in pc_counts.items():
            weight = weights.get(pc, 1.0) if weights else 1.0
            angle_rad = math.radians(30 * balance * pc)
            total_x += weight * count * math.sin(angle_rad)
            total_y += weight * count * math.cos(angle_rad)
            
        arrow = FancyArrowPatch(
            (0, 0), (total_x, total_y),
            arrowstyle='fancy,head_width=0.6,head_length=0.9',
            mutation_scale=15, color=colors[i % len(colors)],
            linewidth=4, zorder=20, alpha=alpha
        )
        ax.add_patch(arrow)
        single_arrows_data.append({'x': total_x, 'y': total_y, 'name': class_name, 'force': force_magnitude})

    # --- Plot Combined Class Vector ---
    combined_row = df[df['class'] == combined_class]
    if combined_row.empty:
        raise ValueError(f"Combined class '{combined_class}' not found in DataFrame.")

    comb_pc_set = combined_row['pc-set'].iloc[0]
    comb_weights = combined_row['set_weight'].iloc[0] if use_weight and 'set_weight' in combined_row.columns else None

    # Calculate combined force vector components
    comb_balance_forces = calculate_fourier_balance(comb_pc_set, balances=[balance], weights=comb_weights)
    combined_force_magnitude = comb_balance_forces[balance]

    int_comb_pc_set = [note_to_pc(n) for n in comb_pc_set if note_to_pc(n) is not None]
    comb_pc_counts = Counter(int_comb_pc_set)

    total_comb_x, total_comb_y = 0.0, 0.0
    for pc, count in comb_pc_counts.items():
        weight = comb_weights.get(pc, 1.0) if comb_weights else 1.0
        angle_rad = math.radians(30 * balance * pc)
        total_comb_x += weight * count * math.sin(angle_rad)
        total_comb_y += weight * count * math.cos(angle_rad)

    if show_combined_force and combined_force_magnitude > 1e-4:
        arrow = FancyArrowPatch(
            (0, 0), (total_comb_x, total_comb_y),
            arrowstyle='fancy,head_width=0.8,head_length=1',
            mutation_scale=17, color='#B95756',
            linewidth=4, zorder=45, alpha=alpha
        )
        ax.add_patch(arrow)

    # --- Add Text Labels ---
    if show_combined_force:
        texts.append(ax.text(total_comb_x * 0.5, total_comb_y * 0.5, f"Combined\n{combined_force_magnitude:.2f}",
                             color='#1F2C1C', fontsize=15, weight='bold', ha='center', va='center',
                             path_effects=[pe.withStroke(linewidth=3, foreground='white')], zorder=50))

    for arrow_data in single_arrows_data:
        texts.append(ax.text(arrow_data['x'] * 0.9, arrow_data['y'] * 0.9, f"{arrow_data['name']}\n{arrow_data['force']:.2f}",
                             color='#1F2C1C', fontsize=14, weight='bold', ha='center', va='center',
                             path_effects=[pe.withStroke(linewidth=2, foreground='white')], zorder=50))

    # --- Final Plot Adjustments ---
    ax.set_axis_off()
    ax.set_aspect('equal')

    all_x = [d['x'] for d in single_arrows_data] + [total_comb_x]
    all_y = [d['y'] for d in single_arrows_data] + [total_comb_y]
    max_extent = max(np.abs(all_x + all_y).max(), 1.0) * 1.2
    ax.set_xlim(-max_extent, max_extent)
    ax.set_ylim(-max_extent, max_extent)

    if adjust_text:
        arrowprops = dict(arrowstyle='->', color='#161D15', lw=1.5, linestyle='--')
        adjust_text(texts, ax=ax, arrowprops=arrowprops, expand=text_expand_factor, zorder=100)

    plt.tight_layout()
    if output_path:
        plt.savefig(output_path, transparent=True, bbox_inches='tight', pad_inches=0)
    plt.show()


def plot_fourier_balance_radar(
    primary_classes: List[str],
    combined_class: str,
    df: pd.DataFrame,
    use_weight: bool = False,
    output_path: Optional[str] = None
):
    """
    Generates a radar chart comparing the Fourier balance profiles of multiple classes.

    Args:
        primary_classes (List[str]): A list of class names to plot as individual dashed lines.
        combined_class (str): The class name whose balance profile will be shown as bars.
        df (pd.DataFrame): DataFrame containing the analysis data.
        use_weight (bool): Whether to use weighted calculations for balance values.
        output_path (Optional[str]): If provided, saves the plot to this file path.
    """
    combined_row = df[df['class'] == combined_class]
    if combined_row.empty:
        raise ValueError(f"Combined class '{combined_class}' not found.")

    pc_set = combined_row['pc-set'].iloc[0]
    weights = combined_row['set_weight'].iloc[0] if use_weight and 'set_weight' in combined_row.columns else None
    
    forces = calculate_fourier_balance(pc_set, weights=weights)

    # Theoretical maximums for normalization and context
    max_forces = {1: 3.86, 2: 4.00, 3: 4.24, 4: 4.00, 5: 3.86, 6: 6.00}

    # --- Prepare data for radar chart ---
    angles = np.linspace(0, 2 * np.pi, len(forces), endpoint=False)
    force_values = list(forces.values())
    balance_labels = [f"$F(12, {i})$" for i in range(1, 7)]

    # --- Plotting ---
    fig, ax = plt.subplots(figsize=(8, 8), subplot_kw=dict(polar=True))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # --- Customize the plot ---
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)

    # --- Add bars for the combined class ---
    ax.bar(angles, force_values, width=0.5, alpha=0.8, zorder=2, label=combined_class)

    # --- Plot lines for primary classes ---
    primary_colors = ['#4E79A7', '#59A14F', '#EDC948', '#AF7AA1', "#B95756"]
    for i, class_name in enumerate(primary_classes):
        row = df[df['class'] == class_name]
        if row.empty:
            continue
        
        pc_set_primary = row['pc-set'].iloc[0]
        weights_primary = row['set_weight'].iloc[0] if use_weight and 'set_weight' in row.columns else None
        forces_primary = calculate_fourier_balance(pc_set_primary, weights=weights_primary)
        values_primary = list(forces_primary.values())
        
        # Close the loop for the line plot
        angles_loop = np.append(angles, angles[0])
        values_loop = np.append(values_primary, values_primary[0])
        
        ax.plot(angles_loop, values_loop, '--', color=primary_colors[i % len(primary_colors)],
                linewidth=2.5, label=f'{class_name} Force', zorder=3)

    # --- Set axis labels and title ---
    ax.set_xticks(angles)
    ax.set_xticklabels(balance_labels, size=16, fontweight='bold')
    ax.set_yticklabels([])
    ax.set_ylim(0, max(max_forces.values()) * 1.1)

    # --- Add text labels for forces ---
    for i, (angle, force) in enumerate(zip(angles, force_values)):
        max_f = max_forces.get(i + 1, force)
        percentage = (force / max_f) * 100 if max_f > 0 else 0
        ax.text(angle, force + 0.1, f"{force:.2f}\n({percentage:.1f}%)",
                ha='center', va='bottom', fontsize=12, color='black', fontweight='bold')

    ax.set_title(f"Fourier Balance Profile: {combined_class}", y=1.1, fontweight='bold', size=16)
    ax.grid(True, color="#AAAAAA", linestyle='dotted', alpha=0.7)
    
    plt.legend(loc='upper right', bbox_to_anchor=(1.3, 1.1))
    plt.tight_layout()

    if output_path:
        plt.savefig(output_path, transparent=True, bbox_inches='tight')
    plt.show()

def summarize_fourier_analysis(df: pd.DataFrame, class_name: str) -> None:
    """
    Prints a summary of the Fourier analysis for a given class.

    Args:
        df (pd.DataFrame): DataFrame containing the analysis data.
        class_name (str): The name of the class to summarize.
    """
    row = df[df["class"] == class_name]
    if row.empty:
        print(f"Class '{class_name}' not found.")
        return

    pc_set_notes = row["pc-set"].iloc[0]
    pc_set_ints = [note_to_pc(n) for n in pc_set_notes if note_to_pc(n) is not None]
    
    weights = None
    if 'set_weight' in row.columns and isinstance(row['set_weight'].iloc[0], dict):
        weights = row['set_weight'].iloc[0]
        note_weights = {pc_to_note(pc): w for pc, w in weights.items()}
    else:
        note_weights = "Not available"

    balances = calculate_fourier_balance(pc_set_ints, weights=weights)
    
    print("-" * 50)
    print(f"Fourier Analysis Summary for: {class_name}")
    print("-" * 50)
    print(f"Pitch Class Set (Notes): {pc_set_notes}")
    print(f"Pitch Class Set (Ints):  {pc_set_ints}")
    print(f"Pitch Class Weights:     {note_weights}")
    print("\nFourier Balance Values:")
    for b, force in balances.items():
        print(f"  F{b}: {force:.4f}")
    print("-" * 50) 