"""
Example: Using the Single Analyzer Runner in a Python Script

This script demonstrates how to import and use the `run_single_analyzer`
utility function to perform a targeted analysis on a single audio file
without using the command line.
"""

from pathlib import Path
import sys
import pandas as pd

# Ensure the project root is in the Python path for the import to work
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from tethys_system.utils.analyzer_runner import run_single_analyzer

def main():
    """
    Defines the parameters and runs a sample analysis.
    """
    # --- 1. Define Analysis Parameters ---
    
    # Choose the analyzer you want to run.
    # Options: 'acoustic', 'birdnet', 'chord', 'dissonance', 'musical', 'tempo', 'yamnet'
    analyzer_to_run = 'tempo'
    
    # Specify the path to your audio file.
    audio_file_path = project_root / 'examples' / 'data' / 'S4A16359_20220609_043000.wav'
    
    # Specify the path to your configuration file.
    config_file_path = project_root / 'examples' / 'config.json'
    
    print(f"--- Preparing to run '{analyzer_to_run}' analyzer ---")
    print(f"Audio file: {audio_file_path}")
    print(f"Config file: {config_file_path}")
    
    # --- 2. Run the Analyzer ---
    try:
        result = run_single_analyzer(
            analyzer_name=analyzer_to_run,
            audio_path=str(audio_file_path),
            config_path=str(config_file_path)
        )
        
        # --- 3. Process the Result ---
        print("\n--- Analysis Result ---")
        
        # The result can be a single DataFrame or a tuple (for the 'acoustic' analyzer)
        if isinstance(result, tuple):
            print("Result contains multiple DataFrames:")
            for i, df in enumerate(result):
                print(f"\n--- DataFrame {i+1} ---")
                print(df.head().to_string())
        elif isinstance(result, pd.DataFrame):
            print("Result is a single DataFrame:")
            print(result.head().to_string())
        else:
            print(f"Analyzer returned an unexpected type: {type(result)}")

    except Exception as e:
        print(f"\nAn error occurred during analysis: {e}")

if __name__ == '__main__':
    main() 