"""
Example: Direct Parameterized Analysis without Config Files

This script demonstrates how to directly instantiate and run various Tethys
analyzers with explicit parameters, without requiring config files.
"""

import sys
from pathlib import Path
import numpy as np
import pandas as pd

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Direct imports to avoid circular dependencies
from tethys_system.utils.data_parser import process_key_analysis, post_process_analysis_results
from tethys_system.utils.audio import load_audio

# Import analyzers after utils are loaded
from tethys_system.analyzer.musical import MusicalAnalyzer
from tethys_system.analyzer.tempo import TempoAnalyzer
from tethys_system.analyzer.acoustic import AcousticAnalyzer
from tethys_system.analyzer.chord import ChordAnalyzer

class SimpleConfig:
    """Simple config class for direct parameter specification"""
    def __init__(self):
        # Global audio processing settings
        self.global_ = SimpleNamespace()
        self.global_.denoising = SimpleNamespace()
        self.global_.denoising.enabled = False
        
        # Acoustic analysis global parameters
        self.global_.gain = 26.0  # Default gain in dB
        self.global_.vadc = 2.5   # Default voltage of ADC
        self.global_.sensitivity = -35.0  # Default microphone sensitivity in dB
        
        # Geographic coordinates for BirdNet
        self.global_.lat = 24.0  # Default latitude
        self.global_.lon = 121.0  # Default longitude
        
        # Batch processing settings
        self.global_.batch_size = 10
        self.global_.checkpoint_path = "tethys_checkpoint.json"
        self.global_.failed_files_checkpoint = "failed_files.json"
        
        # Analyzer-specific settings
        self.analyzer = SimpleNamespace()
        
        # Tempo analyzer settings
        self.analyzer.tempo = SimpleNamespace()
        self.analyzer.tempo.n_fft = 1024
        self.analyzer.tempo.hop_length = 256
        self.analyzer.tempo.gamma_spectral = 100.0
        self.analyzer.tempo.gamma_complex = 10.0
        self.analyzer.tempo.local_average_frames_spectral = 10
        self.analyzer.tempo.local_average_frames_complex = 40
        self.analyzer.tempo.normalize = True
        self.analyzer.tempo.tempogram_window_length = 500
        self.analyzer.tempo.tempogram_hop_length = 10
        self.analyzer.tempo.tempo_min = 30
        self.analyzer.tempo.tempo_max = 600
        self.analyzer.tempo.tempogram_autocorr_norm = False
        self.analyzer.tempo.plp_peak_prominence = 0.02
        self.analyzer.tempo.plp_peak_distance = None
        self.analyzer.tempo.plp_tempo_constrained = False
        self.analyzer.tempo.plp_tempo_constrained_min = 60
        self.analyzer.tempo.plp_tempo_constrained_max = 200
        
        # Acoustic analyzer settings
        self.analyzer.acoustic = SimpleNamespace()
        self.analyzer.acoustic.n_fft = 1024
        self.analyzer.acoustic.hop_length = 512
        self.analyzer.acoustic.bin_width = 1000
        self.analyzer.acoustic.temporal_average = 10
        
        # Chord analyzer settings
        self.analyzer.chord = SimpleNamespace()
        self.analyzer.chord.enabled = True
        self.analyzer.chord.filtering = SimpleNamespace()
        self.analyzer.chord.filtering.enabled = True
        self.analyzer.chord.filtering.highpass_cutoff = 80.0  # Hz
        self.analyzer.chord.filtering.filter_order = 5
        self.analyzer.chord.filtering.lowpass_cutoff = 8000.0  # Hz (optional)
        self.analyzer.chord.tuning = SimpleNamespace()
        self.analyzer.chord.tuning.reference_frequency = 440.0  # A4 = 440 Hz
        
        # Dissonance analyzer settings (if needed)
        self.analyzer.dissonance = SimpleNamespace()
        self.analyzer.dissonance.enabled = True
        
        # BirdNet analyzer settings (if needed)
        self.analyzer.birdnet = SimpleNamespace()
        self.analyzer.birdnet.enabled = True
        
        # YamNet analyzer settings (if needed)
        self.analyzer.yamnet = SimpleNamespace()
        self.analyzer.yamnet.enabled = True

class SimpleNamespace:
    """Simple namespace class for config attributes"""
    pass

def run_musical_analysis(audio_path: str, verbose: bool = True):
    """
    Run musical analysis (key, tempo, onsets) on an audio file.
    
    Args:
        audio_path: Path to the audio file.
        verbose: Print detailed results.
        
    Returns:
        dict: Analysis results with processed key information.
    """
    if verbose:
        print(f"\n=== Running Musical Analysis: {Path(audio_path).name} ===")
    
    # Create a simple config
    config = SimpleConfig()
    
    # Initialize and run the analyzer
    analyzer = MusicalAnalyzer(audio_path, config)
    result_df = analyzer.run()
    
    # Process key analysis to get the dominant key
    processed_df = process_key_analysis(result_df)
    
    if verbose:
        print("Raw Results:")
        for col in result_df.columns:
            value = result_df[col].iloc[0]
            if isinstance(value, (list, np.ndarray)):
                print(f"  {col}: {type(value).__name__}({len(value)} items)")
                if len(value) > 0:
                    print(f"    First few values: {value[:5] if len(value) > 5 else value}")
            else:
                print(f"  {col}: {value}")
        
        if 'dominant_key' in processed_df.columns:
            dominant_key = processed_df['dominant_key'].iloc[0]
            print(f"\nDominant Key: {dominant_key}")
    
    # Return as a dictionary for easy access
    result = {}
    for col in processed_df.columns:
        result[col] = processed_df[col].iloc[0]
    
    return result

def run_tempo_analysis(audio_path: str, verbose: bool = True):
    """
    Run tempo analysis on an audio file.
    
    Args:
        audio_path: Path to the audio file.
        verbose: Print detailed results.
        
    Returns:
        dict: Tempo analysis results.
    """
    if verbose:
        print(f"\n=== Running Tempo Analysis: {Path(audio_path).name} ===")
    
    # Create a simple config
    config = SimpleConfig()
    
    # Initialize and run the analyzer
    analyzer = TempoAnalyzer(audio_path, config)
    result_df = analyzer.run()
    
    if verbose:
        print("Tempo Analysis Results:")
        novelty_spectrum = result_df['novelty_spectrum'].iloc[0]
        plp_spectrum = result_df['plp_spectrum_fourier'].iloc[0]
        peak_count = result_df['plp_spectrum_fourier_peak_count'].iloc[0]
        
        if novelty_spectrum is not None:
            print(f"  Spectral Novelty Curve: {len(novelty_spectrum)} frames")
        if plp_spectrum is not None:
            print(f"  PLP Curve: {len(plp_spectrum)} frames")
        if peak_count is not None:
            print(f"  Detected Beats: {peak_count}")
    
    # Return as a dictionary
    result = {}
    for col in result_df.columns:
        result[col] = result_df[col].iloc[0]
    
    return result

def run_acoustic_analysis(audio_path: str, verbose: bool = True):
    """
    Run acoustic analysis on an audio file.
    
    Args:
        audio_path: Path to the audio file.
        verbose: Print detailed results.
        
    Returns:
        tuple: (acoustic_indices_df, fourier_df) - Two DataFrames with acoustic indices and Fourier analysis.
    """
    if verbose:
        print(f"\n=== Running Acoustic Analysis: {Path(audio_path).name} ===")
    
    # Create a simple config
    config = SimpleConfig()
    
    # Initialize and run the analyzer
    analyzer = AcousticAnalyzer(audio_path, config)
    result = analyzer.run()  # Returns a tuple of two DataFrames
    
    if isinstance(result, tuple) and len(result) == 2:
        acoustic_df, fourier_df = result
        
        if verbose:
            print("Acoustic Index Results:")
            for col in acoustic_df.columns:
                if col != 'file':  # Skip filename column
                    value = acoustic_df[col].iloc[0]
                    if isinstance(value, (int, float)):
                        print(f"  {col}: {value:.4f}")
                    else:
                        print(f"  {col}: {value}")
            
            print("\nFourier Analysis Results:")
            for col in fourier_df.columns:
                if col != 'file':
                    value = fourier_df[col].iloc[0]
                    if isinstance(value, (list, np.ndarray)):
                        print(f"  {col}: {type(value).__name__}({len(value)} items)")
                    else:
                        print(f"  {col}: {value}")
        
        return acoustic_df, fourier_df
    else:
        if verbose:
            print("Unexpected acoustic analysis result format")
        return result, None

def run_chord_analysis(audio_path: str, verbose: bool = True):
    """
    Run chord analysis on an audio file.
    
    Args:
        audio_path: Path to the audio file.
        verbose: Print detailed results.
        
    Returns:
        dict: Chord analysis results.
    """
    if verbose:
        print(f"\n=== Running Chord Analysis: {Path(audio_path).name} ===")
    
    # Create a simple config
    config = SimpleConfig()
    
    # Initialize and run the analyzer
    analyzer = ChordAnalyzer(audio_path, config)
    result_df = analyzer.run()
    
    if verbose:
        print("Chord Analysis Results:")
        for col in result_df.columns:
            value = result_df[col].iloc[0]
            if isinstance(value, (list, np.ndarray)):
                print(f"  {col}: {type(value).__name__}({len(value)} items)")
                if len(value) > 0:
                    print(f"    Example: {value[:3] if len(value) > 3 else value}")
            else:
                print(f"  {col}: {value}")
    
    # Return as a dictionary
    result = {}
    for col in result_df.columns:
        result[col] = result_df[col].iloc[0]
    
    return result

def main():
    """
    Main function demonstrating direct analyzer usage.
    """
    # Set up the audio file path
    audio_file = project_root / 'examples' / 'data' / 'S4A16359_20220609_043000.wav'
    
    if not audio_file.exists():
        print(f"Audio file does not exist: {audio_file}")
        return
    
    print(f"Starting analysis for audio file: {audio_file.name}")
    print("=" * 60)
    
    try:
        # 1. Run musical analysis
        musical_results = run_musical_analysis(str(audio_file))
        
        # 2. Run tempo analysis 
        tempo_results = run_tempo_analysis(str(audio_file))
        
        # 3. Run acoustic analysis
        acoustic_results, fourier_results = run_acoustic_analysis(str(audio_file))
        
        # 4. Run chord analysis
        chord_results = run_chord_analysis(str(audio_file))
        
        print("\n" + "=" * 60)
        print("Analysis complete!")
        
        # Example of accessing specific results
        print("\n=== Key Results Summary ===")
        if 'dominant_key' in musical_results:
            print(f"Dominant Key: {musical_results['dominant_key']}")
        
        if 'plp_spectrum_fourier_peak_count' in tempo_results:
            print(f"Number of Detected Beats: {tempo_results['plp_spectrum_fourier_peak_count']}")
        
        if acoustic_results is not None and 'ACI' in acoustic_results.columns:
            aci_value = acoustic_results['ACI'].iloc[0]
            print(f"Acoustic Complexity Index (ACI): {aci_value:.4f}")
        
        if 'hmm_chord' in chord_results and chord_results['hmm_chord']:
            chord_list = chord_results['hmm_chord']
            if len(chord_list) > 0:
                print(f"Number of Detected Chords: {len(chord_list)}")
                print(f"First few chords: {chord_list[:5]}")
        
    except Exception as e:
        print(f"An error occurred during analysis: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main() 