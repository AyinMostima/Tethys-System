#!/usr/bin/env python3
"""
Dynamic Configuration Demo for Tethys System

This script demonstrates how to use the ConfigBuilder and create_config_preset
functions to dynamically create and modify configurations in Python code,
without needing to manually edit JSON files.

Author: Tethys System
"""

import sys
import os
from pathlib import Path

# Add the project root to the Python path
# MODIFICATION: Changed project root logic to be more robust, assuming standard project structure.
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from tethys_system.utils.config import ConfigBuilder, create_config_preset

# --- MODIFICATION: All functions now accept 'output_dir' as an argument ---

def demo_config_builder(output_dir: Path):
    """Demonstrate creating a configuration from scratch using ConfigBuilder."""
    print("=== ConfigBuilder Demo ===")
    
    config = ConfigBuilder()
    
    # ... (no changes to the config settings)
    config.set_global_param('device', 'gpu')
    config.set_global_param('batch_size', 4)
    config.set_global_param('lat', 40.7128)
    config.set_global_param('lon', -74.0060)
    config.set_acoustic_param('include_per_bin_indices', True)
    config.set_acoustic_param('verbose', True)
    config.set_acoustic_param('db_threshold', 5, 'temporal')
    config.set_acoustic_param('nperseg', 2048, 'spectrogram')
    config.set_acoustic_param('low', [0, 2000], 'frequency_limits')
    config.set_chord_template_param('harmonic_decay', 0.8)
    config.set_chord_template_param('include_nonchord', True)
    config.set_chord_hmm_param('enabled', True)
    config.set_chord_hmm_param('transition_probability', 0.7)
    config.set_chord_hmm_param('observation_method', 'softmax')
    config.set_chord_hmm_param('observation_temperature', 0.5)
    config.set_dissonance_param('n_fft', 8192, 'fft')
    config.set_dissonance_param('sigma', 20, 'dissonance_function')
    config.set_dissonance_param('include_time_series', True, 'analysis')
    config.set_birdnet_param('min_confidence', 0.05, 'parameters')
    config.set_birdnet_param('max_detections', 10, 'parameters')
    config.set_birdnet_param('include_time_info', True)
    config.set_birdnet_param('include_all_detections', True)

    # MODIFICATION: Save the configuration to the specified output directory
    output_path = output_dir / 'custom_config.json'
    config.save(output_path)
    print(f"Custom configuration saved to: {output_path}")
    
    return config

def demo_config_modification(base_config_path: Path, output_dir: Path):
    """Demonstrate modifying an existing configuration."""
    print("\n=== Config Modification Demo ===")
    
    # MODIFICATION: Load existing configuration from a full, reliable path
    if not base_config_path.exists():
        print(f"❌ Base config file not found at '{base_config_path}'. Skipping modification demo.")
        return None
        
    config = ConfigBuilder.from_file(base_config_path)
    
    # ... (no changes to the modification logic)
    config.set_global_param('batch_size', 8)
    config.set_analyzer_enabled('yamnet', False)
    config.set_chord_hmm_param('transition_probability', 0.8)
    config.set_tempo_param('n_fft', 2048)
    config.set_dissonance_param('peak_frequency', 40, 'dissonance_function')
    config.set_musical_param('fps_tempo', 200, 'parameters')
    
    # MODIFICATION: Save the modified configuration to the specified output directory
    output_path = output_dir / 'modified_config.json'
    config.save(output_path)
    print(f"Modified configuration saved to: {output_path}")
    
    return config

def demo_config_presets(output_dir: Path):
    """Demonstrate using configuration presets."""
    print("\n=== Config Presets Demo ===")
    
    # MODIFICATION: Save all presets to the specified output directory
    minimal_config = create_config_preset('minimal')
    minimal_config.save(output_dir / 'minimal_config.json')
    print(f"Minimal preset saved to: {output_dir / 'minimal_config.json'}")
    
    comprehensive_config = create_config_preset('comprehensive')
    comprehensive_config.save(output_dir / 'comprehensive_config.json')
    print(f"Comprehensive preset saved to: {output_dir / 'comprehensive_config.json'}")
    
    research_config = create_config_preset('research', device='gpu', batch_size=1)
    research_config.save(output_dir / 'research_config.json')
    print(f"Research preset saved to: {output_dir / 'research_config.json'}")

def demo_analyzer_specific_configs(output_dir: Path):
    """Demonstrate creating analyzer-specific configurations."""
    print("\n=== Analyzer-Specific Configs Demo ===")
    
    # ... (no changes to the config creation logic)
    bird_config = ConfigBuilder()
    bird_config.set_analyzer_enabled('acoustic', True).set_analyzer_enabled('birdnet', True).set_analyzer_enabled('yamnet', True)
    bird_config.set_analyzer_enabled('chord', False).set_analyzer_enabled('musical', False).set_analyzer_enabled('dissonance', False).set_analyzer_enabled('tempo', False)
    bird_config.set_birdnet_param('min_confidence', 0.05, 'parameters').set_birdnet_param('max_detections', 20, 'parameters')
    bird_config.set_birdnet_param('include_time_info', True).set_birdnet_param('include_all_detections', True).set_birdnet_param('aggregate_method', 'count')
    bird_config.set_acoustic_param('low', [500, 4000], 'frequency_limits').set_acoustic_param('mid', [4000, 12000], 'frequency_limits').set_acoustic_param('high', [12000, 22000], 'frequency_limits')
    
    # MODIFICATION: Save to the specified output directory
    bird_config.save(output_dir / 'bird_monitoring_config.json')
    print(f"Bird monitoring configuration saved to: {output_dir / 'bird_monitoring_config.json'}")
    
    music_config = ConfigBuilder()
    music_config.set_analyzer_enabled('acoustic', True).set_analyzer_enabled('chord', True).set_analyzer_enabled('musical', True)
    music_config.set_analyzer_enabled('dissonance', True).set_analyzer_enabled('tempo', True).set_analyzer_enabled('birdnet', False).set_analyzer_enabled('yamnet', False)
    music_config.set_chord_hmm_param('enabled', True).set_chord_hmm_param('observation_temperature', 0.3)
    music_config.set_musical_param('include_key', True).set_musical_param('include_tempo', True).set_musical_param('include_onsets', True)
    music_config.set_dissonance_param('include_time_series', True, 'analysis')

    # MODIFICATION: Save to the specified output directory
    music_config.save(output_dir / 'music_analysis_config.json')
    print(f"Music analysis configuration saved to: {output_dir / 'music_analysis_config.json'}")

def run_analysis_with_custom_config(output_dir: Path):
    """Demonstrate running analysis with a custom configuration."""
    print("\n=== Running Analysis with Custom Config ===")
    
    # ... (no changes to the config creation logic)
    config = ConfigBuilder()
    config.set_global_param('batch_size', 1)
    config.set_analyzer_enabled('acoustic', True)
    config.set_analyzer_enabled('chord', True)
    config.set_analyzer_enabled('tempo', False)
    config.set_acoustic_param('nperseg', 512, 'spectrogram')
    config.set_chord_hmm_param('enabled', False)
    
    # MODIFICATION: Save to the specified output directory
    test_config_path = output_dir / 'test_config.json'
    config.save(test_config_path)
    
    print(f"Test configuration created: {test_config_path}")
    print("You can now run analysis using this configuration:")
    print(f"  python full_analysis_example.py --config {test_config_path}")

def main():
    """Main demo function."""
    print("Tethys System - Dynamic Configuration Demo")
    print("==========================================")
    
    # --- START OF MAJOR MODIFICATIONS ---

    # 1. Define all paths relative to this script's location for reliability.
    script_dir = Path(__file__).parent
    output_dir = script_dir / "generated_configs"  # You can rename this folder if you like
    
    # This makes sure the input file path is also reliable
    # Assumes 'config.json' is in an 'examples' folder, located alongside this script's folder.
    base_config_path = project_root / 'examples' / 'config.json'

    # 2. Create the output directory next to the script.
    output_dir.mkdir(exist_ok=True)
    
    # 3. Run all demonstrations, passing the correct paths to each function.
    demo_config_builder(output_dir)
    demo_config_modification(base_config_path, output_dir)
    demo_config_presets(output_dir)
    demo_analyzer_specific_configs(output_dir)
    run_analysis_with_custom_config(output_dir)
    
    # --- END OF MAJOR MODIFICATIONS ---
    
    print("\n=== Demo Complete ===")
    print(f"Check the '{output_dir.name}' directory (in the same folder as the script) for all generated configuration files.")
    print("\nKey features demonstrated:")
    print("- Creating configurations from scratch")
    print("- Modifying existing configurations")
    print("- Using configuration presets")
    print("- Creating analyzer-specific configurations")
    print("- Chainable configuration methods")
    print("- Automatic file creation and saving")

if __name__ == "__main__":
    main()
