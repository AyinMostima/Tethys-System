"""
Data Parsing Utilities for Tethys System

This module provides helper functions for parsing and processing the raw
output from various analyzers into a more structured and usable format.
"""
import pandas as pd
import numpy as np
import re
from typing import List, Dict, Any
import ast

def safe_string_to_object(data: Any) -> Any:
    """
    Safely evaluates a string that looks like a Python literal (list, dict, etc.)
    into a Python object.

    - If the input is a string that can be evaluated, it returns the object (e.g., list).
    - If the input is not a string (e.g., already a list, float, or NaN), it's returned as is.
    - If parsing a string fails (e.g., it's just a normal string), the original string is returned.

    Args:
        data (Any): The input data to parse.

    Returns:
        Any: The parsed Python object or the original data.
    """
    if isinstance(data, str):
        try:
            # Safely evaluate an expression node or a string containing a Python literal.
            return ast.literal_eval(data)
        except (ValueError, SyntaxError):
            # Return original string if it's not a valid literal
            return data
    # Return as is if not a string (e.g., already a list, or NaN)
    return data

def get_dominant_key(key_probabilities: list) -> str:
    """
    Determines the dominant musical key from a list or array of key probabilities.

    The 24 possible keys are mapped to indices 0-23, corresponding to major
    and minor keys for each of the 12 pitch classes.

    Args:
        key_probabilities (list): A list or array of 24 probabilities.

    Returns:
        str: The name of the key with the highest probability.
             Returns None if the input array is empty or invalid.
    """
    if key_probabilities is None or len(key_probabilities) != 24:
        return None

    key_names = [
        'A major', 'Bb major', 'B major', 'C major', 'Db major', 'D major',
        'Eb major', 'E major', 'F major', 'F# major', 'G major', 'Ab major',
        'A minor', 'Bb minor', 'B minor', 'C minor', 'C# minor', 'D minor',
        'D# minor', 'E minor', 'F minor', 'F# minor', 'G minor', 'G# minor'
    ]
    return key_names[np.argmax(np.array(key_probabilities))]

def process_sound_events(
    df: pd.DataFrame,
    confidence_threshold: float = 0.3,
    class_prefix: str = 'class',
    confidence_prefix: str = 'confidence_voice',
    num_items: int = 10
) -> pd.DataFrame:
    """
    Processes and filters sound event data (e.g., YAMNet classes or BirdNet detections)
    based on a confidence threshold.

    This function unnests the wide-format event data, filters by confidence,
    and returns a DataFrame with a list of the top events for each primary key.

    Args:
        df (pd.DataFrame): The input DataFrame containing event data.
        confidence_threshold (float): The minimum confidence to include an event.
        class_prefix (str): The prefix for the class/species columns (e.g., 'bird', 'class').
        confidence_prefix (str): The prefix for the confidence columns.
        num_items (int): The number of class/confidence columns to process (e.g., 5 for birds, 10 for YAMNet).

    Returns:
        pd.DataFrame: A DataFrame with the primary key and a single
                      column containing the list of filtered and sorted events.
    """
    class_cols = [f'{class_prefix}_{i}' for i in range(1, num_items + 1)]
    confidence_cols = [f'{confidence_prefix}_{i}' for i in range(1, num_items + 1)]

    # Ensure all required columns exist, filling with NaN if necessary.
    # An entirely absent column means the producing analyzer did not run at
    # all, which is different from "it ran and found nothing" -- say so rather
    # than manufacturing a column of NaN that reads as the latter.
    missing = [c for c in class_cols + confidence_cols if c not in df.columns]
    if missing:
        print(
            f"[data_parser] WARNING: {len(missing)} expected column(s) absent from the "
            f"results and filled with NaN: {missing[:6]}"
            f"{' ...' if len(missing) > 6 else ''}"
        )
    for col in missing:
        df[col] = np.nan

    # Identify the primary key columns that exist in the DataFrame
    primary_key = [col for col in ['Date', 'place', 'level', 'file_x', 'file'] if col in df.columns]
    if not primary_key:
        raise ValueError("DataFrame must contain at least one of ['Date', 'place', 'level', 'file_x', 'file'] to be used as an index.")
    
    # Use wide_to_long to stack the data
    long_df = pd.wide_to_long(
        df,
        stubnames=[class_prefix, confidence_prefix],
        i=primary_key,
        j=f'{class_prefix}_num',
        sep='_',
        suffix='\\d+'
    ).reset_index()

    # Filter by confidence and non-null class names
    filtered_df = long_df[
        (long_df[confidence_prefix] >= confidence_threshold) & pd.notna(long_df[class_prefix])
    ]

    # Sort by confidence in descending order
    sorted_df = filtered_df.sort_values(primary_key + [confidence_prefix], ascending=[True] * len(primary_key) + [False])

    # Group by primary key and aggregate the class names into a list
    top_events = sorted_df.groupby(primary_key)[class_prefix].apply(list).reset_index()

    return top_events 

def process_key_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Post-processes the 'Key' column in the DataFrame, converting probability lists
    into specific key notations.
    
    This function will:
    1. Check if the 'Key' column exists in the DataFrame.
    2. Parse the probability data in the 'Key' column.
    3. Use the get_dominant_key function to determine the main key.
    4. Store the result in the 'dominant_key' column.
    
    Args:
        df (pd.DataFrame): The DataFrame containing the 'Key' column.
        
    Returns:
        pd.DataFrame: The processed DataFrame with the 'dominant_key' column added.
    """
    if 'Key' not in df.columns:
        print("Warning: 'Key' column not found in DataFrame")
        return df
    
    # Create a copy to avoid modifying the original data.
    # reset_index is required, not cosmetic: the loop below pairs enumerate()'s
    # POSITION with .loc[]'s LABEL. On any frame whose index is not a plain
    # RangeIndex -- i.e. anything that has been filtered, concatenated or
    # grouped -- those disagree, and .loc[position] then appends new rows under
    # unseen labels instead of updating the intended ones.
    df_processed = df.reset_index(drop=True).copy()

    # Initialize the dominant_key column
    df_processed['dominant_key'] = None

    for idx, key_data in enumerate(df_processed['Key']):
        try:
            # Handle different formats of Key data
            if key_data is None:
                print(f"Row {idx}: Key data is None")
                continue
            
            # For array types, isna check needs special handling
            if isinstance(key_data, (list, np.ndarray)):
                # If it's an empty list or array, skip
                if len(key_data) == 0:
                    print(f"Row {idx}: Key data is an empty list")
                    continue
            elif pd.isna(key_data):
                print(f"Row {idx}: Key data is NaN")
                continue
                
            # If it's a string, try to parse it
            if isinstance(key_data, str):
                key_data = safe_string_to_object(key_data)
            
            print(f"Row {idx} Key data type: {type(key_data)}")
            
            # Convert to numpy array for processing
            if isinstance(key_data, (list, np.ndarray)):
                key_array = np.array(key_data)
                print(f"Row {idx} Key array shape: {key_array.shape}")
                
                # Handle multi-dimensional arrays
                if key_array.ndim > 1:
                    # If it's a multi-dimensional array, take the first row
                    probabilities = key_array[0]
                    print(f"Row {idx}: Multi-dimensional array detected, using first row, length: {len(probabilities)}")
                else:
                    # Use one-dimensional array directly
                    probabilities = key_array
                    print(f"Row {idx}: One-dimensional array, length: {len(probabilities)}")
                
                # Ensure probabilities is a list or 1D array
                if isinstance(probabilities, np.ndarray):
                    probabilities = probabilities.tolist()
                
                print(f"Row {idx}: First 5 probability values: {probabilities[:5] if len(probabilities) >= 5 else probabilities}")
                
                # Get the dominant key
                dominant_key = get_dominant_key(probabilities)
                df_processed.loc[idx, 'dominant_key'] = dominant_key
                
                if dominant_key:
                    filename = df_processed.loc[idx, 'file'] if 'file' in df_processed.columns else f"record_{idx}"
                    print(f"✓ {filename}: {dominant_key}")
                else:
                    print(f"Row {idx}: Could not determine key (probability data length: {len(probabilities)})")
            else:
                print(f"Row {idx}: Unsupported Key data type: {type(key_data)}")
                    
        except Exception as e:
            print(f"Error processing Key data for row {idx}: {e}")
            # Print more detailed debug info
            import traceback
            traceback.print_exc()
            continue
    
    return df_processed

def post_process_analysis_results(df: pd.DataFrame) -> pd.DataFrame:
    """
    Performs comprehensive post-processing on the analysis results, including key recognition.
    
    Args:
        df (pd.DataFrame): The original analysis results DataFrame.
        
    Returns:
        pd.DataFrame: The post-processed DataFrame.
    """
    print("Starting post-processing of analysis results...")
    
    # Process the Key column
    df = process_key_analysis(df)
    
    # Other post-processing steps can be added here
    
    return df 