"""
Simplified Tonnetz (Tone Network) Analysis Demo

Core Functions:
1. Generate standard Tonnetz grid
2. Audio analysis + heatmap visualization  
3. Trajectory plotting with arrows
4. Chord sequence analysis
5. Comprehensive harmonic metrics
"""

import sys
import numpy as np
from pathlib import Path

# Add project path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Direct import to avoid other analyzer dependencies
from tethys_system.analyzer.tonnetz import TonnetzAnalyzer
from tethys_system.utils.tonnetz_visualization import SimpleTonnetzVisualizer


def create_simple_config():
    """Create simple configuration"""
    from types import SimpleNamespace
    
    config = SimpleNamespace()
    config.global_ = SimpleNamespace()
    config.global_.denoising = SimpleNamespace()
    config.global_.denoising.enabled = False
    
    config.analyzer = SimpleNamespace()
    config.analyzer.tonnetz = SimpleNamespace()
    config.analyzer.tonnetz.n_fft = 4096
    config.analyzer.tonnetz.hop_length = 1024
    config.analyzer.tonnetz.n_chroma = 12
    config.analyzer.tonnetz.frame_rate = 10
    config.analyzer.tonnetz.hmm_transition_probability = 0.5 # Add HMM parameter
    
    return config


def demo_basic_tonnetz():
    """Demo basic Tonnetz functions"""
    print("Tonnetz (Tone Network) Analysis Demo")
    print("=" * 40)
    
    # Initialize visualizer
    visualizer = SimpleTonnetzVisualizer()
    output_dir = Path(__file__).parent / "visualization_output"
    output_dir.mkdir(exist_ok=True)
    
    # 1. Generate standard Tonnetz grid with PLR annotations
    print("1. Generating standard Tonnetz grid with PLR annotations...")
    fig = visualizer.generate_standard_lattice(show_plr_annotations=True)
    visualizer.save_figure(fig, str(output_dir / "standard_tonnetz_with_plr.png"))
    print("   ✓ Saved: standard_tonnetz_with_plr.png")
    
    # 1a. Generate clean Tonnetz grid without annotations
    print("1a. Generating clean Tonnetz grid...")
    fig = visualizer.generate_standard_lattice(show_plr_annotations=False)
    visualizer.save_figure(fig, str(output_dir / "standard_tonnetz_clean.png"))
    print("   ✓ Saved: standard_tonnetz_clean.png")
    
    # 2. Demo heatmap function
    print("2. Generating heatmap demo...")
    # Create simulated chord similarity data
    similarities = np.random.beta(2, 5, 12)  # 12 pitch classes
    similarities[0] = 0.9  # C has highest similarity
    similarities[4] = 0.7  # E has high similarity
    similarities[7] = 0.6  # G has high similarity
    
    fig = visualizer.plot_heatmap(similarities, "Tonnetz Heatmap Demo")
    visualizer.save_figure(fig, str(output_dir / "tonnetz_heatmap_demo.png"))
    print("   ✓ Saved: tonnetz_heatmap_demo.png")
    
    # 2a. Demo heatmap with regions and annotations
    print("2a. Generating heatmap with regions and annotations...")
    fig = visualizer.plot_heatmap(similarities, "Tonnetz Heatmap with Regions & Legend", 
                                 show_annotations=True, show_regions=True)
    visualizer.save_figure(fig, str(output_dir / "tonnetz_heatmap_with_regions.png"))
    print("   ✓ Saved: tonnetz_heatmap_with_regions.png")
    
    # 3. Demo trajectory function with arrows
    print("3. Generating trajectory demo with arrows...")
    # Create simulated triad sequence: C -> Am -> F -> G
    demo_triads = [
        {'root': 0, 'symbol': 'C', 'type': 'major'},    # C
        {'root': 9, 'symbol': 'Am', 'type': 'minor'},   # Am  
        {'root': 5, 'symbol': 'F', 'type': 'major'},    # F
        {'root': 7, 'symbol': 'G', 'type': 'major'},    # G
    ]
    
    fig = visualizer.plot_trajectory_with_arrows(demo_triads, "Harmonic Trajectory Demo")
    visualizer.save_figure(fig, str(output_dir / "tonnetz_trajectory_demo.png"))
    print("   ✓ Saved: tonnetz_trajectory_demo.png")
    
    # 3a. Demo trajectory with annotations
    print("3a. Generating trajectory with annotations...")
    fig = visualizer.plot_trajectory_with_arrows(demo_triads, "Harmonic Trajectory with PLR Legend", show_annotations=True)
    visualizer.save_figure(fig, str(output_dir / "tonnetz_trajectory_with_annotations.png"))
    print("   ✓ Saved: tonnetz_trajectory_with_annotations.png")
    
    # 4. NEW: Clean trajectory visualization
    print("4. Generating clean trajectory visualization...")
    fig = visualizer.plot_trajectory_clean(demo_triads, similarities, "Clean Harmonic Trajectory")
    visualizer.save_figure(fig, str(output_dir / "tonnetz_trajectory_clean.png"))
    print("   ✓ Saved: tonnetz_trajectory_clean.png")
    
    # 5. NEW: PLR analysis and metrics
    print("5. Generating PLR analysis and metrics...")
    fig = visualizer.plot_plr_and_metrics(demo_triads, "Demo PLR Analysis & Metrics")
    visualizer.save_figure(fig, str(output_dir / "tonnetz_plr_analysis.png"))
    print("   ✓ Saved: tonnetz_plr_analysis.png")
    
    # 6. Display calculated metrics
    print("\n6. Harmonic Metrics:")
    metrics = visualizer.calculate_harmonic_metrics(demo_triads)
    plr_data = visualizer.calculate_plr_transformations(demo_triads)
    
    print(f"   Dominant Key: {metrics.get('dominant_key', 'N/A')}")
    print(f"   Centroid Stability: {metrics.get('centroid_stability', 0):.3f}")
    print(f"   Path Length: {metrics.get('harmonic_path_length', 0):.2f}")
    print(f"   Tonal Area: {metrics.get('tonal_area', 0):.3f}")
    print(f"   PLR Transformations: {plr_data}")
    
    print("\nDemo complete! Check visualization_output/ folder")


def demo_audio_analysis():
    """Demo audio analysis function"""
    print("\nAudio Tonnetz Analysis")
    print("=" * 40)
    
    # Find audio file
    audio_file = project_root / "examples" / "data" / "S4A16359_20220609_043000.wav"
    
    if not audio_file.exists():
        print("Audio file not found, skipping audio analysis")
        return
    
    print(f"Analyzing audio: {audio_file.name}")
    
    # Create analyzer
    config = create_simple_config()
    analyzer = TonnetzAnalyzer(str(audio_file), config)
    
    try:
        # Run analysis
        result = analyzer.run()
        
        if 'error' in result.columns:
            print(f"Analysis failed: {result['error'].iloc[0]}")
            return
        
        # Extract results
        triads = result['tonnetz_triads'].iloc[0]
        major_similarities = np.array(result['tonnetz_major_similarities'].iloc[0])
        
        print(f"Analysis complete:")
        print(f"  - Analysis frames: {len(triads)}")
        print(f"  - Dominant key: {result['tonnetz_dominant_key'].iloc[0]}")
        print(f"  - Harmonic path length: {result['tonnetz_harmonic_path_length'].iloc[0]:.2f}")
        print(f"  - Centroid stability: {result['tonnetz_centroid_stability'].iloc[0]:.3f}")
        print(f"  - Tonal area: {result['tonnetz_tonal_area'].iloc[0]:.3f}")
        
        # PLR transformation statistics
        plr_counts = result['tonnetz_plr_transformation_counts'].iloc[0]
        print(f"  - PLR transformations: {plr_counts}")
        
        # Visualization
        visualizer = SimpleTonnetzVisualizer()
        output_dir = Path(__file__).parent / "visualization_output"
        
        # Audio heatmap
        fig = visualizer.plot_heatmap(major_similarities, f"{audio_file.stem} - Heatmap")
        visualizer.save_figure(fig, str(output_dir / f"{audio_file.stem}_heatmap.png"))
        print(f"  ✓ Saved: {audio_file.stem}_heatmap.png")
        
        # Audio trajectory (use first 50 frames for clarity)
        sample_triads = triads[:50] if len(triads) > 50 else triads
        fig = visualizer.plot_trajectory_clean(sample_triads, major_similarities, f"{audio_file.stem} - Trajectory")
        visualizer.save_figure(fig, str(output_dir / f"{audio_file.stem}_trajectory.png"))
        print(f"  ✓ Saved: {audio_file.stem}_trajectory.png")
        
        # PLR analysis and metrics
        fig = visualizer.plot_plr_and_metrics(sample_triads, f"{audio_file.stem} - PLR Analysis")
        visualizer.save_figure(fig, str(output_dir / f"{audio_file.stem}_plr_analysis.png"))
        print(f"  ✓ Saved: {audio_file.stem}_plr_analysis.png")
        
    except Exception as e:
        print(f"Analysis error: {e}")


def demo_chord_progressions():
    """Demo chord progression analysis"""
    print("\nChord Progression Analysis")
    print("=" * 40)
    
    visualizer = SimpleTonnetzVisualizer()
    output_dir = Path(__file__).parent / "visualization_output"
    
    # Classic chord progressions
    progressions = {
        "Pop Music": ['C', 'G', 'Am', 'F'],
        "Jazz ii-V-I": ['Dm', 'G', 'C'],
        "Classical I-IV-V-I": ['C', 'F', 'G', 'C'],
        "Modal Progression": ['Am', 'F', 'C', 'G'],
        "Circle of Fifths": ['C', 'G', 'D', 'A', 'E'],
        "Repeated Notes": ['C', 'G', 'D', 'G', 'C']
    }
    
    for name, chords in progressions.items():
        print(f"{name}: {' -> '.join(chords)}")
        
        # Convert to triad data
        triads = []
        for chord in chords:
            if chord.endswith('m'):
                root = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'].index(chord[:-1])
                triads.append({'root': root, 'symbol': chord, 'type': 'minor'})
            else:
                root = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'].index(chord)
                triads.append({'root': root, 'symbol': chord, 'type': 'major'})
        
        # Calculate metrics
        metrics = visualizer.calculate_harmonic_metrics(triads)
        plr_data = visualizer.calculate_plr_transformations(triads)
        
        print(f"  Metrics - Path Length: {metrics.get('harmonic_path_length', 0):.2f}, "
              f"PLR: {plr_data}")
        
        # Generate trajectory plot
        fig = visualizer.plot_trajectory_with_arrows(triads, f"{name} Chord Progression")
        filename = f"chord_{name.replace(' ', '_').replace('-', '_').lower()}.png"
        visualizer.save_figure(fig, str(output_dir / filename))
        print(f"  ✓ Saved: {filename}")


def demo_comprehensive_chord_analysis():
    """Demo comprehensive chord sequence analysis"""
    print("\nComprehensive Chord Sequence Analysis")
    print("=" * 40)
    
    visualizer = SimpleTonnetzVisualizer()
    output_dir = Path(__file__).parent / "visualization_output"
    
    # Interesting chord sequences for demonstration
    sequences = {
        "Classic Pop Progression": ['C', 'G', 'Am', 'F'],
        "Jazz ii-V-I": ['Dm', 'G7', 'C'],
        "Modal Interchange": ['C', 'Fm', 'G', 'C'],
        "Circle of Fifths": ['C', 'G', 'D', 'A', 'E'],
        "Complex Jazz": ['Cm', 'F7', 'BbM', 'EbM', 'Am', 'D7', 'G']
    }
    
    for name, sequence in sequences.items():
        print(f"\nAnalyzing: {name}")
        print(f"Sequence: {' -> '.join(sequence)}")
        
        # Use the new comprehensive analysis function
        fig = visualizer.plot_chord_sequence_analysis(
            sequence, 
            show_heatmap=True,  # Show background heatmap
            title=f"{name} - Comprehensive Analysis"
        )
        
        filename = f"chord_analysis_{name.replace(' ', '_').lower()}.png"
        visualizer.save_figure(fig, str(output_dir / filename))
        print(f"  ✓ Saved: {filename}")
        
        # Also get numerical analysis
        analysis = visualizer.analyze_chord_sequence(sequence)
        metrics = analysis['metrics']
        plr_data = analysis['plr_data']
        
        print(f"  Metrics Summary:")
        print(f"    - Path Length: {metrics.get('harmonic_path_length', 0):.2f}")
        print(f"    - Centroid Stability: {metrics.get('centroid_stability', 0):.3f}")
        print(f"    - Dominant Key: {metrics.get('dominant_key', 'N/A')}")
        print(f"    - PLR Distribution: P={plr_data.get('P', 0)}, "
              f"L={plr_data.get('L', 0)}, R={plr_data.get('R', 0)}")
        
        # Interpretation
        total_plr = plr_data.get('P', 0) + plr_data.get('L', 0) + plr_data.get('R', 0)
        if total_plr > 0:
            smooth_ratio = (plr_data.get('P', 0) + plr_data.get('L', 0)) / total_plr
            if smooth_ratio > 0.6:
                print(f"    - Harmonic Character: Smooth, connected progressions")
            else:
                print(f"    - Harmonic Character: More distant, jumping progressions")
        
    print(f"\nAll chord sequence analyses complete!")
    print(f"Check visualization_output/ for detailed plots")


def demo_analysis_metrics():
    """Demo comprehensive analysis metrics"""
    print("\nComprehensive Analysis Metrics")
    print("=" * 40)
    
    # Complex chord sequence for demonstration
    complex_sequence = ['C', 'Am', 'F', 'G', 'Em', 'C', 'Dm', 'G7', 'C']
    
    visualizer = SimpleTonnetzVisualizer()
    
    # Convert to triads
    triads = []
    for chord in complex_sequence:
        if chord.endswith('m'):
            root = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'].index(chord[:-1])
            triads.append({'root': root, 'symbol': chord, 'type': 'minor'})
        elif chord.endswith('7'):
            root = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'].index(chord[:-1])
            triads.append({'root': root, 'symbol': chord, 'type': 'major'})  # Treat as major for simplicity
        else:
            root = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'].index(chord)
            triads.append({'root': root, 'symbol': chord, 'type': 'major'})
    
    # Calculate all metrics
    metrics = visualizer.calculate_harmonic_metrics(triads)
    plr_data = visualizer.calculate_plr_transformations(triads)
    
    print(f"Chord Sequence: {' -> '.join(complex_sequence)}")
    print(f"\nHarmonic Metrics:")
    print(f"  1. Dominant Key: {metrics.get('dominant_key', 'N/A')}")
    print(f"  2. Harmonic Centroid: {metrics.get('overall_centroid', [0, 0])}")
    print(f"  3. Centroid Stability (STD): {metrics.get('centroid_stability', 0):.3f}")
    print(f"     -> Low values indicate stable harmonic center")
    print(f"     -> High values indicate wandering harmonies")
    print(f"  4. Harmonic Path Length: {metrics.get('harmonic_path_length', 0):.2f}")
    print(f"     -> Total distance traveled in Tonnetz space")
    print(f"     -> Measures harmonic activity intensity")
    print(f"  5. Tonal Area: {metrics.get('tonal_area', 0):.3f}")
    print(f"     -> Coverage area in Tonnetz space")
    print(f"     -> Indicates harmonic diversity")
    
    print(f"\nPLR Transformation Analysis:")
    total_trans = sum(plr_data.values())
    for trans_type, count in plr_data.items():
        percentage = (count / total_trans * 100) if total_trans > 0 else 0
        print(f"  {trans_type}: {count} ({percentage:.1f}%)")
    
    if plr_data['P'] + plr_data['L'] > plr_data['R']:
        print("  -> Smooth, connected harmonic progressions")
    else:
        print("  -> More distant, jumping harmonic progressions")


def main():
    """Main function"""
    # Basic demo
    demo_basic_tonnetz()
    
    # Audio analysis demo
    demo_audio_analysis()
    
    # Chord progression demo
    demo_chord_progressions()
    
    # Comprehensive chord analysis demo
    demo_comprehensive_chord_analysis()
    
    # Metrics demo
    demo_analysis_metrics()
    
    print("\n" + "=" * 40)
    print("All demos complete!")
    print("Check examples/visualization_output/ directory for results")
    print("\nFor soundscape ecology research:")
    print("- Harmonic centroids reveal soundscape 'harmonic centers'")
    print("- Path length measures harmonic activity intensity")
    print("- PLR transformations characterize harmonic smoothness")
    print("- Tonal area indicates harmonic diversity")


if __name__ == "__main__":
    main() 