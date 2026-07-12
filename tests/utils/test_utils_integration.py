import pandas as pd
import numpy as np
from pathlib import Path
import sys

# Add the project root to the Python path to ensure imports work correctly
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from tethys_system.utils.data_parser import (
    safe_string_to_object,
    get_dominant_key,
    process_sound_events,
    process_key_analysis,
    post_process_analysis_results
)
from tethys_system.utils.fourier_analysis import (
    calculate_fourier_balance,
    pc_to_note,
    note_to_pc,
    summarize_fourier_analysis
)

def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Applies safe_string_to_object to columns that are likely to contain
    string representations of lists or other objects.
    """
    print("\n--- Cleaning DataFrame: Converting string representations to objects ---")
    # Identify columns that may contain list-like strings
    # This is a heuristic and can be adapted
    columns_to_clean = [
        'Key', 'Tempo_Estimates', 'Onsets', 'chordhmm', 'chroma',
        'hmm_chord', 'hmm_chordtime', 'fourier_balance_sample',
        'dissonance_over_time', 'novelty_spectrum', 'novelty_complex',
        'tempogram_fourier_spectrum', 'plp_spectrum_fourier'
    ]
    
    cleaned_count = 0
    for col in df.columns:
        # Check if any part of the column name matches our list
        if any(substring in col for substring in columns_to_clean):
            if col in df.columns:
                print(f"Cleaning column: {col}")
                try:
                    # Check original data types
                    sample_data = df[col].dropna().head(3)
                    original_types = list(set(type(x).__name__ for x in sample_data))
                    
                    df[col] = df[col].apply(safe_string_to_object)
                    cleaned_count += 1
                    
                    # Check cleaned data types
                    cleaned_sample = df[col].dropna().head(3)
                    cleaned_types = list(set(type(x).__name__ for x in cleaned_sample))
                    
                    print(f"  {' -> '.join(original_types)} -> {' -> '.join(cleaned_types)}")
                    
                except Exception as e:
                    print(f"  - Cleaning failed: {e}")
    
    print(f"DataFrame cleaning complete. Cleaned {cleaned_count} columns.")
    return df

def run_tests():
    """
    Runs a series of tests on the new utility functions.
    """
    print("=" * 60)
    print("   Tethys System Utility Functions Test")
    print("=" * 60)
    print("Testing: Key Parsing, Chord Analysis, Sound Event Processing, Fourier Analysis")
    print("Note: Output is optimized to prevent excessive length\n")

    # --- 1. Load Sample Data ---
    possible_paths = [
        Path(__file__).parent / "output/intermediate/batch_0_results.pkl",
        Path(__file__).parent / "output/master_analysis_results.pkl",
        Path(__file__).parent / "output/processed_results_with_keys.pkl"
    ]
    
    df = None
    data_path = None
    
    for path in possible_paths:
        if path.exists():
            data_path = path
            break
    
    if data_path is None:
        print("Error: No available test data file found.")
        print("Attempted paths:")
        for path in possible_paths:
            print(f"  {path} - {'Exists' if path.exists() else 'Not found'}")
        
        # Create simple mock data
        print("\nCreating mock test data...")
        df = pd.DataFrame({
            'file': ['test_file_1.wav', 'test_file_2.wav'],
            'Key': [
                [[0.021, 0.021, 0.019, 0.065, 0.015, 0.017, 0.019, 0.026, 0.020, 0.014, 
                  0.102, 0.020, 0.106, 0.025, 0.047, 0.072, 0.022, 0.033, 0.023, 0.050, 
                  0.035, 0.021, 0.181, 0.025]],
                [[0.032, 0.031, 0.029, 0.045, 0.025, 0.027, 0.029, 0.036, 0.030, 0.024, 
                  0.092, 0.030, 0.096, 0.035, 0.057, 0.082, 0.032, 0.043, 0.033, 0.060, 
                  0.045, 0.031, 0.171, 0.035]]
            ],
            'hmm_chord': [['Am', 'F', 'C', 'G'], ['Dm', 'A#', 'F', 'C']]
        })
        print("Mock data created.")
    else:
        print(f"Loading data from: {data_path}")
        try:
            df = pd.read_pickle(data_path)
            print("Sample data loaded successfully.")
        except Exception as e:
            print(f"Error loading data: {e}")
            return
    
    # --- NEW: Clean the DataFrame ---
    df = clean_dataframe(df)

    print(f"\nCleaned DataFrame shape: {df.shape}")
    print(f"Number of DataFrame columns: {len(df.columns)}")
    
    # Show only important column names
    important_cols = [col for col in df.columns if col in ['file', 'Key', 'hmm_chord', 'Tempo_Estimates', 'Onsets']]
    other_cols_count = len(df.columns) - len(important_cols)
    print(f"Main columns: {important_cols}")
    if other_cols_count > 0:
        print(f"Other columns: {other_cols_count} (including acoustic indices, spectral analysis, etc.)")
    
    print(f"\nData preview (first 2 rows, main columns only):")
    if important_cols:
        preview_df = df[important_cols].head(2)
        for idx, row in preview_df.iterrows():
            print(f"  Row {idx}:")
            for col in important_cols:
                value = row[col]
                if isinstance(value, (list, np.ndarray)):
                    print(f"    {col}: {type(value).__name__}({len(value)} items)")
                else:
                    print(f"    {col}: {value}")

    # --- 2. Test Data Parsers ---
    print("\n--- Testing data_parser.py functions ---")

    # Test Key Parsing
    if 'Key' in df.columns:
        print("\nTesting Key parsing...")
        
        # Check Key data format
        print("Key data format check:")
        for idx, key_data in enumerate(df['Key'].head(2)):  # Check only first 2 rows
            print(f"  Row {idx}: {type(key_data).__name__}", end="")
            if hasattr(key_data, '__len__'):
                print(f", Length: {len(key_data)}")
                if isinstance(key_data, (list, np.ndarray)) and len(key_data) > 0:
                    print(f"    First element: {type(key_data[0]).__name__}", end="")
                    if hasattr(key_data[0], '__len__'):
                        print(f", Length: {len(key_data[0])}")
                    else:
                        print()
            else:
                print()
        
        # Use the new Key processing function
        df_with_keys = process_key_analysis(df.copy())
        print("\nSuccessfully parsed Key field:")
        if 'dominant_key' in df_with_keys.columns:
            # Show only filename and dominant key
            for idx, row in df_with_keys.head(2).iterrows():
                filename = row.get('file', f'Record_{idx}')
                dominant_key = row.get('dominant_key', 'Unknown')
                print(f"  {filename}: {dominant_key}")
            
            # Count key distribution
            key_counts = df_with_keys['dominant_key'].value_counts()
            print(f"\nKey Distribution:")
            for key, count in key_counts.head(5).items():  # Show only top 5
                print(f"  {key}: {count} times")
            if len(key_counts) > 5:
                print(f"  ... and {len(key_counts) - 5} other keys")
        else:
            print("Warning: dominant_key field was not created.")
    else:
        print("\nWarning: 'Key' column not found, skipping key parsing test.")

    # Test Chord Parsing
    if 'hmm_chord' in df.columns:
        print("\nTesting Chord parsing...")
        print("Chord data preview:")
        for idx, row in df.head(2).iterrows():
            filename = row.get('file', f'Record_{idx}')
            chord_data = row.get('hmm_chord', [])
            if isinstance(chord_data, (list, np.ndarray)) and len(chord_data) > 0:
                chord_preview = chord_data[:5]  # Show only first 5 chords
                more_info = f" ... and {len(chord_data)-5} more" if len(chord_data) > 5 else ""
                print(f"  {filename}: {chord_preview}{more_info}")
            else:
                print(f"  {filename}: No chord data")
    else:
        print("\nWarning: 'hmm_chord' column not found, skipping chord parsing test.")

    # Test Sound Event Processing (YAMNet classes)
    print("\nTesting YAMNet class processing (process_sound_events)...")
    
    # Check for relevant class columns
    class_cols = [col for col in df.columns if col.startswith('class_')]
    confidence_cols = [col for col in df.columns if col.startswith('confidence_voice_')]
    
    if class_cols and confidence_cols:
        print(f"  Found {len(class_cols)} class columns and {len(confidence_cols)} confidence columns")
        try:
            class_events_df = process_sound_events(
                df.copy(),
                confidence_threshold=0.2,
                class_prefix='class',
                confidence_prefix='confidence_voice',
                num_items=min(10, len(class_cols))
            )
            print("Top sound events (confidence > 0.2):")
            # Simplified display
            for idx, row in class_events_df.head(3).iterrows():  # Show only first 3 rows
                events = row.get('class', [])
                filename = row.get('file', f'Record_{idx}')
                if events:
                    event_preview = events[:3] if len(events) > 3 else events
                    more_info = f" (+{len(events)-3} more)" if len(events) > 3 else ""
                    print(f"  {filename}: {event_preview}{more_info}")
                else:
                    print(f"  {filename}: No events detected")
        except Exception as e:
            print(f"Error processing sound events: {e}")
    else:
        print("  Skipping: YAMNet-related class or confidence columns not found.")
        print(f"  Available columns: {[col for col in df.columns if 'class' in col or 'confidence' in col]}")

    # Test Bird Detection Processing
    print("\nTesting BirdNet detection processing (process_sound_events)...")
    
    # Check for relevant bird detection columns
    bird_cols = [col for col in df.columns if col.startswith('bird_')]
    bird_confidence_cols = [col for col in df.columns if col.startswith('confidence_') and not col.startswith('confidence_voice_')]
    
    if bird_cols and bird_confidence_cols:
        print(f"  Found {len(bird_cols)} bird columns and {len(bird_confidence_cols)} confidence columns")
        try:
            bird_events_df = process_sound_events(
                df.copy(),
                confidence_threshold=0.3,
                class_prefix='bird',
                confidence_prefix='confidence',
                num_items=min(5, len(bird_cols))
            )
            print("Top bird detections (confidence > 0.3):")
            # Simplified display
            for idx, row in bird_events_df.head(3).iterrows():  # Show only first 3 rows
                birds = row.get('bird', [])
                filename = row.get('file', f'Record_{idx}')
                if birds:
                    bird_preview = birds[:3] if len(birds) > 3 else birds
                    more_info = f" (+{len(birds)-3} more)" if len(birds) > 3 else ""
                    print(f"  {filename}: {bird_preview}{more_info}")
                else:
                    print(f"  {filename}: No birds detected")
        except Exception as e:
            print(f"Error processing bird detections: {e}")
    else:
        print("  Skipping: BirdNet-related detection columns not found.")
        bird_related = [col for col in df.columns if 'bird' in col.lower()]
        if bird_related:
            print(f"  Found related columns: {bird_related[:3]}{'...' if len(bird_related) > 3 else ''}")
    
    # Display data summary
    print(f"\n=== Data Summary ===")
    print(f"Total rows: {len(df)} | Total columns: {len(df.columns)}")
    
    # Group and display columns by type
    main_cols = [col for col in df.columns if col in ['file', 'Key', 'hmm_chord', 'Tempo_Estimates', 'Onsets']]
    acoustic_cols = [col for col in df.columns if any(x in col for x in ['ACI', 'NDSI', 'BGN', 'SNR', 'ZCR', 'LEQ'])]
    analysis_cols = [col for col in df.columns if any(x in col for x in ['novelty', 'tempogram', 'plp', 'chroma', 'fourier'])]
    class_cols = [col for col in df.columns if col.startswith(('class_', 'bird_', 'confidence_'))]
    
    print(f"Main analysis columns ({len(main_cols)}): {main_cols}")
    if acoustic_cols:
        print(f"Acoustic index columns ({len(acoustic_cols)}): {acoustic_cols[:5]}{'...' if len(acoustic_cols) > 5 else ''}")
    if analysis_cols:
        print(f"Spectral analysis columns ({len(analysis_cols)}): {analysis_cols[:3]}{'...' if len(analysis_cols) > 3 else ''}")
    if class_cols:
        print(f"Classification columns ({len(class_cols)}): {class_cols[:3]}{'...' if len(class_cols) > 3 else ''}")

    # --- 3. Test Fourier Analysis ---
    print("\n--- Testing fourier_analysis.py functions ---")
    
    # Test Fourier Balance Calculation
    print("\nTesting Fourier balance calculation for C Major Scale:")
    c_major_scale_notes = ['C', 'D', 'E', 'F', 'G', 'A', 'B']
    
    try:
        balance_results = calculate_fourier_balance(c_major_scale_notes)
        print("  Successfully calculated Fourier balance:")
        for balance, force in balance_results.items():
            print(f"    F{balance}: {force:.4f}")
            
        # Validate the reasonableness of the results
        total_force = sum(abs(f) for f in balance_results.values())
        print(f"  Total force: {total_force:.4f}")
        
    except Exception as e:
        print(f"  Fourier balance calculation failed: {e}")
        
    # Test summarize function
    print("\nTesting summary function with mock data:")
    try:
        mock_data = {
            'class': ['C Major Scale'],
            'pc-set': [c_major_scale_notes],
            'set_weight': [{note_to_pc(n): 1.0 for n in c_major_scale_notes}]
        }
        mock_df = pd.DataFrame(mock_data)
        summarize_fourier_analysis(mock_df, 'C Major Scale')
        print("  Fourier analysis summary successful.")
    except Exception as e:
        print(f"  Fourier analysis summary failed: {e}")
    
    # Test individual conversion functions
    print("\nTesting note conversion functions:")
    test_notes = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    print("  Note -> Pitch Class -> Note:")
    for note in test_notes:
        try:
            pc = note_to_pc(note)
            converted_back = pc_to_note(pc)
            print(f"    {note} -> {pc} -> {converted_back}")
        except Exception as e:
            print(f"    {note}: Conversion failed - {e}")

    print("\n" + "=" * 60)
    print("   All tests completed.")
    print("=" * 60)

if __name__ == "__main__":
    run_tests() 