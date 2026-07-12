"""
Tethys Single Analyzer Runner

This script provides a utility to run any single Tethys analyzer on a
specific audio file, bypassing the full orchestrator pipeline. It is useful
for testing, debugging, and targeted analysis of individual files.

This module can be used in two ways:
1. As a command-line tool.
   Example:
   $ python -m tethys_system.utils.analyzer_runner tempo "path/to/your/audio.wav" -c "path/to/config.json"

2. As an importable function in other Python scripts or notebooks.
   Example:
   from tethys_system.utils.analyzer_runner import run_single_analyzer
   result = run_single_analyzer('chord', 'audio.wav', 'config.json')
"""
import argparse
import os
import sys
from pathlib import Path
import pandas as pd
from typing import Union, Tuple, Dict, Type, List, Optional

# Ensure the package root is in the path for correct imports
project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

from tethys_system.utils.config import set_config_path, get_config
from tethys_system.analyzer.base import BaseAnalyzer
from tethys_system.analyzer import (
    AcousticAnalyzer,
    BirdNetAnalyzer,
    ChordAnalyzer,
    DissonanceAnalyzer,
    MusicalAnalyzer,
    TempoAnalyzer,
    YamnetAnalyzer
)

# A mapping from simple string names to the actual Analyzer classes
ANALYZER_MAP: Dict[str, Type[BaseAnalyzer]] = {
    'acoustic': AcousticAnalyzer,
    'birdnet': BirdNetAnalyzer,
    'chord': ChordAnalyzer,
    'dissonance': DissonanceAnalyzer,
    'musical': MusicalAnalyzer,
    'tempo': TempoAnalyzer,
    'yamnet': YamnetAnalyzer,
}

class AnalyzerRunner:
    def __init__(
        self,
        audio_path: str,
        config,
        analyzer_mapping: Dict[str, Type[BaseAnalyzer]],
    ):
        self.audio_path = Path(audio_path)
        self.config = config
        self.analyzer_mapping = analyzer_mapping

    def _is_enabled(self, analyzer_name: str) -> bool:
        try:
            analyzer_section = getattr(self.config, "analyzer")
            analyzer_cfg = getattr(analyzer_section, analyzer_name)
            return bool(getattr(analyzer_cfg, "enabled"))
        except Exception:
            return False

    def run_analysis(self) -> pd.DataFrame:
        results: List[pd.DataFrame] = []

        for analyzer_name, analyzer_class in self.analyzer_mapping.items():
            if not self._is_enabled(analyzer_name):
                continue

            analyzer_instance = analyzer_class(self.audio_path, self.config)
            result = analyzer_instance.run()

            if result is None:
                continue
            if isinstance(result, tuple):
                for item in result:
                    if isinstance(item, pd.DataFrame) and not item.empty:
                        results.append(item)
                continue
            if isinstance(result, pd.DataFrame) and not result.empty:
                results.append(result)

        if not results:
            return pd.DataFrame()
        if len(results) == 1:
            return results[0]

        merge_key: Optional[str] = None
        for candidate in ("file_path", "file"):
            if all(candidate in df.columns for df in results):
                merge_key = candidate
                break

        if merge_key is None:
            return pd.concat(results, axis=1)

        merged = results[0]
        for df in results[1:]:
            merged = pd.merge(merged, df, on=merge_key, how="outer")
        return merged

def run_single_analyzer(
    analyzer_name: str,
    audio_path: str,
    config_path: str
) -> Union[pd.DataFrame, Tuple[pd.DataFrame, ...]]:
    """
    Initializes and runs a single Tethys analyzer on a given audio file.

    Args:
        analyzer_name (str): The name of the analyzer to run. Must be a key
                             in the ANALYZER_MAP (e.g., 'tempo', 'chord').
        audio_path (str): The absolute or relative path to the audio file.
        config_path (str): The path to the project's config.json file.

    Returns:
        Union[pd.DataFrame, Tuple[pd.DataFrame, ...]]: 
        The result from the analyzer. This is typically a pandas DataFrame.
        For the 'acoustic' analyzer, it may be a tuple of DataFrames if
        'include_per_bin_indices' is enabled in the config.
        
    Raises:
        ValueError: If the specified analyzer_name is not valid.
        FileNotFoundError: If the audio or config file cannot be found.
    """
    analyzer_name = analyzer_name.lower()
    if analyzer_name not in ANALYZER_MAP:
        raise ValueError(f"Unknown analyzer '{analyzer_name}'. "
                         f"Available analyzers: {list(ANALYZER_MAP.keys())}")

    if not Path(audio_path).exists():
        raise FileNotFoundError(f"Audio file not found at: {audio_path}")

    if not Path(config_path).exists():
        raise FileNotFoundError(f"Configuration file not found at: {config_path}")

    # Set the global configuration for the system
    set_config_path(config_path)
    config = get_config()

    # Get the appropriate analyzer class from the map
    AnalyzerClass = ANALYZER_MAP[analyzer_name]

    print(f"Initializing '{analyzer_name}' analyzer...")
    analyzer_instance = AnalyzerClass(audio_path, config)
    
    print("Running analysis...")
    result = analyzer_instance.run()
    print("Analysis complete.")
    
    return result

def main():
    """
    Main function to handle command-line execution.
    """
    parser = argparse.ArgumentParser(
        description="Run a single Tethys analyzer on an audio file.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        'analyzer', 
        type=str, 
        choices=sorted(ANALYZER_MAP.keys()),
        help="The name of the analyzer to run."
    )
    parser.add_argument(
        'audio_file', 
        type=str, 
        help="Path to the audio file."
    )
    parser.add_argument(
        '-c', '--config', 
        type=str, 
        default=str(project_root / 'examples' / 'config.json'),
        help="Path to the configuration file (default: examples/config.json)."
    )
    
    args = parser.parse_args()

    try:
        result = run_single_analyzer(args.analyzer, args.audio_file, args.config)
        
        print("\n--- Analysis Result ---")
        if isinstance(result, tuple):
            print("Result contains multiple DataFrames:")
            for i, df in enumerate(result):
                print(f"\n--- DataFrame {i+1} ---")
                print(df.to_string())
        elif result is not None:
            print(result.to_string())
        else:
            print("Analyzer returned no result (None).")

    except (ValueError, FileNotFoundError) as e:
        print(f"\nError: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"\nAn unexpected error occurred: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == '__main__':
    main() 
