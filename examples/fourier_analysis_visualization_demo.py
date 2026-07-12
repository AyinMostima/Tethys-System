"""
Fourier Analysis Visualization Demo for Tethys System

This example demonstrates how to use the tethys_system.utils.fourier_analysis
module for music theory analysis and visualization, including pitch class
conversion, chord analysis, Fourier balance calculation, and more.

Main features demonstrated:
1. Pitch class conversion and chord parsing
2. Fourier balance calculation
3. Vector plot visualization
4. Radar plot visualization
5. Real music data analysis
"""

import sys
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from tethys_system.utils.fourier_analysis import (
    note_to_pc,
    pc_to_note,
    parse_chord_to_pcs,
    calculate_fourier_balance,
    calculate_weighted_chord_balances,
    plot_fourier_balance_vectors,
    plot_fourier_balance_radar,
    summarize_fourier_analysis
)

def demo_basic_conversions():
    """Demonstrates basic pitch class conversion features."""
    print("=" * 60)
    print("1. Pitch Class Conversion Demo")
    print("=" * 60)

    # Note to pitch class conversion
    notes = ['C', 'C#', 'Db', 'D', 'D#', 'Eb', 'E', 'F', 'F#', 'Gb', 'G', 'G#', 'Ab', 'A', 'A#', 'Bb', 'B']
    print("Note -> Pitch Class (0-11):")
    for note in notes:
        pc = note_to_pc(note)
        print(f"  {note:2} -> {pc}")

    # Pitch class to note conversion
    print(f"\nPitch Class -> Note (Sharps preferred):")
    for pc in range(12):
        note_sharp = pc_to_note(pc, prefer_sharps=True)
        note_flat = pc_to_note(pc, prefer_sharps=False)
        print(f"  {pc:2} -> {note_sharp:2} (sharp) / {note_flat:2} (flat)")

def demo_chord_analysis():
    """Demonstrates chord analysis features."""
    print("\n" + "=" * 60)
    print("2. Chord Analysis Demo")
    print("=" * 60)

    # Define some common chords
    chords = ['C', 'Dm', 'Em', 'F', 'G', 'Am', 'Bdim', 'C#', 'F#m', 'Bb']

    print("Chord -> Pitch Class Combination:")
    for chord in chords:
        pcs = parse_chord_to_pcs(chord)
        if pcs:
            notes = [pc_to_note(pc) for pc in pcs]
            print(f"  {chord:4} -> {pcs} -> {notes}")
        else:
            print(f"  {chord:4} -> Could not be parsed")

def demo_fourier_balance():
    """Demonstrates Fourier balance calculation."""
    print("\n" + "=" * 60)
    print("3. Fourier Balance Calculation Demo")
    print("=" * 60)

    # Analyze classic scales
    scales = {
        'C Major Scale': ['C', 'D', 'E', 'F', 'G', 'A', 'B'],
        'C Minor Scale': ['C', 'D', 'Eb', 'F', 'G', 'Ab', 'Bb'],
        'Whole Tone Scale': ['C', 'D', 'E', 'F#', 'G#', 'A#'],
        'Diminished Scale': ['C', 'D', 'Eb', 'F', 'F#', 'G#', 'A', 'B']
    }

    print("Fourier balance analysis for different scales:")
    for scale_name, scale_notes in scales.items():
        print(f"\n{scale_name}: {scale_notes}")
        balance_results = calculate_fourier_balance(scale_notes)
        for balance, force in balance_results.items():
            print(f"  F{balance}: {force:6.3f}")

        # Calculate total balance
        total_balance = sum(balance_results.values())
        max_balance = max(balance_results.values())
        print(f"  Total Balance: {total_balance:6.3f}, Max Balance: {max_balance:6.3f}")

def demo_chord_progression_analysis():
    """Demonstrates chord progression analysis."""
    print("\n" + "=" * 60)
    print("4. Chord Progression Analysis Demo")
    print("=" * 60)

    # Classic chord progressions
    progressions = {
        'I-V-vi-IV (C Major)': ['C', 'G', 'Am', 'F'],
        'ii-V-I (Jazz)': ['Dm', 'G', 'C'],
        'vi-IV-I-V (Pop)': ['Am', 'F', 'C', 'G'],
        '12-bar Blues': ['C', 'C', 'C', 'C', 'F', 'F', 'C', 'C', 'G', 'F', 'C', 'G']
    }

    for prog_name, chords in progressions.items():
        print(f"\n{prog_name}: {' -> '.join(chords)}")

        # Calculate weighted balance for the whole progression
        balance_results = calculate_weighted_chord_balances(chords)
        print("  Weighted Fourier Balance:")
        for balance_key, force in balance_results.items():
            print(f"    {balance_key}: {force:6.3f}")

def create_analysis_dataframe():
    """Creates an analysis DataFrame for visualization."""
    print("\n" + "=" * 60)
    print("5. Creating Visualization Data")
    print("=" * 60)

    # Create a DataFrame with different musical structures
    analysis_data = []

    # Major triads
    major_triads = {
        'C Major': ['C', 'E', 'G'],
        'F Major': ['F', 'A', 'C'],
        'G Major': ['G', 'B', 'D']
    }

    # Minor triads
    minor_triads = {
        'A Minor': ['A', 'C', 'E'],
        'D Minor': ['D', 'F', 'A'],
        'E Minor': ['E', 'G', 'B']
    }

    # Combined structures
    combined_structures = {
        'C Major Key Group': ['C', 'E', 'G', 'F', 'A', 'D', 'B'],  # Combination of I, IV, V notes
        'A Minor Key Group': ['A', 'C', 'E', 'D', 'F', 'G', 'B']      # Combination of i, iv, V notes
    }

    # Process all structures
    all_structures = {}
    all_structures.update(major_triads)
    all_structures.update(minor_triads)
    all_structures.update(combined_structures)

    for name, notes in all_structures.items():
        # Convert to pitch classes
        pc_set = [note_to_pc(note) for note in notes if note_to_pc(note) is not None]
        pc_set = sorted(list(set(pc_set)))  # Deduplicate and sort

        # Create optional weights
        weights = {pc: 1.0 for pc in pc_set}

        analysis_data.append({
            'class': name,
            'pc-set': [pc_to_note(pc) for pc in pc_set],
            'pc-set-int': pc_set,
            'set_weight': weights
        })

    df = pd.DataFrame(analysis_data)
    print("Created Analysis DataFrame:")
    for idx, row in df.iterrows():
        print(f"  {row['class']}: {row['pc-set']}")

    return df

def demo_vector_visualization(df):
    """Demonstrates vector visualization."""
    print("\n" + "=" * 60)
    print("6. Vector Visualization Demo")
    print("=" * 60)

    try:
        # Example 1: Combination analysis of major triads
        primary_classes = ['C Major', 'F Major', 'G Major']
        combined_class = 'C Major Key Group'

        print(f"Plotting vector graph: {primary_classes} -> {combined_class}")
        print("This shows how individual triads combine into the major key group...")

        # Create plots for different Fourier balances
        for balance in [1, 2, 3]:
            print(f"\nPlotting F{balance} balance vector graph...")
            plot_fourier_balance_vectors(
                primary_classes=primary_classes,
                combined_class=combined_class,
                df=df,
                balance=balance,
                use_weight=True,
                show_combined_force=True
            )

        print("Vector visualization complete.")

    except Exception as e:
        print(f"Skipping vector visualization: {e}")
        print("Hint: matplotlib is required for visualization.")

def demo_radar_visualization(df):
    """Demonstrates radar plot visualization."""
    print("\n" + "=" * 60)
    print("7. Radar Plot Visualization Demo")
    print("=" * 60)

    try:
        # Compare major and minor structures
        primary_classes = ['C Major', 'F Major', 'G Major']
        combined_class = 'C Major Key Group'

        print(f"Plotting radar chart: {combined_class} vs {primary_classes}")
        print("This shows the Fourier balance profiles of different structures...")

        plot_fourier_balance_radar(
            primary_classes=primary_classes,
            combined_class=combined_class,
            df=df,
            use_weight=True
        )

        print("Radar plot visualization complete.")

    except Exception as e:
        print(f"Skipping radar plot visualization: {e}")
        print("Hint: matplotlib is required for visualization.")

def demo_summary_analysis(df):
    """Demonstrates the analysis summary feature."""
    print("\n" + "=" * 60)
    print("8. Analysis Summary Demo")
    print("=" * 60)

    # Generate summaries for a few important structures
    important_classes = ['C Major', 'A Minor', 'C Major Key Group']

    for class_name in important_classes:
        if class_name in df['class'].values:
            print(f"\nDetailed analysis of {class_name}:")
            summarize_fourier_analysis(df, class_name)
        else:
            print(f"\nWarning: Class not found: {class_name}")

def demo_real_world_application():
    """Demonstrates a real-world application scenario."""
    print("\n" + "=" * 60)
    print("9. Real-world Application Demo")
    print("=" * 60)

    # Simulate a chord sequence from an audio analysis
    detected_chords = ['C', 'Am', 'F', 'G', 'C', 'F', 'G', 'Am', 'F', 'C']

    print(f"Detected chord sequence: {' -> '.join(detected_chords)}")

    # Analyze the tonal characteristics of this sequence
    print("\nChord Sequence Analysis:")

    # Count chord occurrence frequency
    from collections import Counter
    chord_counts = Counter(detected_chords)
    print("Chord Occurrence Frequency:")
    for chord, count in chord_counts.most_common():
        print(f"  {chord}: {count} times")

    # Calculate the overall Fourier balance
    balance_results = calculate_weighted_chord_balances(detected_chords)
    print("\nOverall Fourier Balance Characteristics:")
    for balance_key, force in balance_results.items():
        print(f"  {balance_key}: {force:6.3f}")

    # Analyze tonality stability
    max_balance = max(balance_results.values())
    min_balance = min(balance_results.values())
    balance_range = max_balance - min_balance

    print(f"\nTonality Analysis:")
    print(f"  Strongest Balance: {max_balance:6.3f}")
    print(f"  Weakest Balance: {min_balance:6.3f}")
    print(f"  Balance Range: {balance_range:6.3f}")
    print(f"  Tonality Stability: {'High' if balance_range > 2.0 else 'Medium' if balance_range > 1.0 else 'Low'}")

def main():
    """Main demo function."""
    print("Tethys Fourier Analysis Visualization Demo")
    print("This demo shows the music theory analysis and visualization features\n")

    try:
        # Basic feature demos
        demo_basic_conversions()
        demo_chord_analysis()
        demo_fourier_balance()
        demo_chord_progression_analysis()

        # Create analysis data
        df = create_analysis_dataframe()

        # Visualization demos
        demo_vector_visualization(df)
        demo_radar_visualization(df)
        demo_summary_analysis(df)

        # Real-world application
        demo_real_world_application()

        print("\n" + "=" * 60)
        print("Demo complete!")
        print("=" * 60)
        print("Hints:")
        print("- If you don't see plots, check your matplotlib installation")
        print("- You can modify chord progressions to analyze different musical structures")
        print("- The higher the Fourier balance value, the stronger the frequency component")
        print("- These tools can be used for music style analysis, tonality recognition, etc.")

    except Exception as e:
        print(f"\nError during demo: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main() 