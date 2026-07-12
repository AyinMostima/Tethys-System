#!/usr/bin/env python3
"""
Parameter Sensitivity Analysis for Tethys System

This script demonstrates:
1. Dynamic parameter modification using ConfigBuilder
2. Running analyses with different parameter configurations
3. Scientific visualization of parameter effects on analysis results
4. Comparison of different analyzer configurations

Author: Tethys System
"""

import sys
import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from typing import Dict, List, Any, Tuple
import warnings
warnings.filterwarnings('ignore')

# Add project root to path
project_root = Path(__file__).parent/ "example"
sys.path.insert(0, str(project_root))

from tethys_system.utils.config import ConfigBuilder, ConfigManager, get_config, set_config_path
from tethys_system.analyzer.acoustic import AcousticAnalyzer
from tethys_system.analyzer.dissonance import DissonanceAnalyzer
from tethys_system.analyzer.chord import ChordAnalyzer
from tethys_system.analyzer.yamnet import YamnetAnalyzer

# Set scientific plotting style
plt.style.use('seaborn-v0_8-whitegrid')
sns.set_palette("husl")

class ParameterSensitivityAnalyzer:
    """
    Analyzes parameter sensitivity across different analyzers.
    """
    
    def __init__(self, audio_file: str, output_dir: str = "output/sensitivity_analysis"):
        """
        Initialize the parameter sensitivity analyzer.
        
        Args:
            audio_file: Path to the audio file for analysis
            output_dir: Directory to save results and plots
        """
        self.audio_file = audio_file
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Base configuration
        config_path = Path(__file__).parent / "config.json"
        set_config_path(str(config_path))
        self.base_config = get_config()
        
        # Results storage
        self.results = {}
        
    def get_scenarios(self, analyzer_type: str) -> Dict[str, Dict[str, Any]]:
        """Retrieve defined scenarios from config with robust access.
        
        The Config class stores nested objects as attributes, not dict items.
        We need to iterate through attributes to extract scenario definitions.
        """
        try:
            # Navigate to the scenarios for this analyzer type
            if hasattr(self.base_config, 'analysis'):
                analysis = self.base_config.analysis
                if hasattr(analysis, 'sensitivity'):
                    sensitivity = analysis.sensitivity
                    if hasattr(sensitivity, 'defined_scenarios'):
                        scenarios_container = sensitivity.defined_scenarios
                        if hasattr(scenarios_container, analyzer_type):
                            analyzer_scenarios = getattr(scenarios_container, analyzer_type)
                            
                            # Extract all scenario attributes (not private ones)
                            result = {}
                            for attr_name in dir(analyzer_scenarios):
                                if not attr_name.startswith('_'):
                                    scenario_obj = getattr(analyzer_scenarios, attr_name)
                                    
                                    # Convert scenario Config object to dict
                                    if hasattr(scenario_obj, '__dict__'):
                                        # Try to extract all non-private attributes
                                        scenario_dict = {}
                                        for k in dir(scenario_obj):
                                            if not k.startswith('_'):
                                                v = getattr(scenario_obj, k)
                                                # Only include non-callable simple values
                                                if not callable(v):
                                                    scenario_dict[k] = v
                                        if scenario_dict:
                                            result[attr_name] = scenario_dict
                                    elif isinstance(scenario_obj, dict):
                                        result[attr_name] = scenario_obj
                            
                            if result:
                                print(f"  Found {len(result)} scenarios for {analyzer_type}: {list(result.keys())}")
                                return result
            
            print(f"Warning: No defined scenarios found for {analyzer_type} in config.")
            return {}
        except Exception as e:
            print(f"Warning: Error accessing scenarios for {analyzer_type}: {e}")
            import traceback
            traceback.print_exc()
            return {}

    def get_selected_indices(self) -> List[str]:
        """Get the list of indices to analyze from config.
        
        Reads the indices configuration which supports:
        - include_all: True to analyze all available indices
        - include: List of specific index names
        - use_categories: List of category names to include
        """
        try:
            if hasattr(self.base_config, 'analysis'):
                sens = self.base_config.analysis.sensitivity
                if hasattr(sens, 'indices'):
                    indices_cfg = sens.indices
                    
                    # Check if include_all is set
                    if hasattr(indices_cfg, 'include_all') and indices_cfg.include_all:
                        return []  # Empty list means "all available"
                    
                    selected = []
                    
                    # Get explicitly listed indices
                    if hasattr(indices_cfg, 'include'):
                        include_list = indices_cfg.include
                        if hasattr(include_list, '__iter__'):
                            for idx in include_list:
                                if isinstance(idx, str):
                                    selected.append(idx)
                    
                    # Get indices from categories
                    if hasattr(indices_cfg, 'use_categories') and hasattr(indices_cfg, 'categories'):
                        use_cats = indices_cfg.use_categories
                        categories = indices_cfg.categories
                        if hasattr(use_cats, '__iter__'):
                            for cat_name in use_cats:
                                if hasattr(categories, cat_name):
                                    cat_indices = getattr(categories, cat_name)
                                    if hasattr(cat_indices, '__iter__'):
                                        for idx in cat_indices:
                                            if isinstance(idx, str) and idx not in selected:
                                                selected.append(idx)
                    
                    if selected:
                        print(f"  Selected {len(selected)} indices from config: {selected[:5]}...")
                        return selected
        except Exception as e:
            print(f"Warning: Error reading indices config: {e}")
        
        # Default indices if not configured
        return ['NDSI', 'ACI', 'ADI', 'AEI', 'BI', 'Hf', 'Ht', 'LEQf', 'SNRf', 'NBPEAKS']

    def get_noise_robustness_config(self) -> Dict[str, Any]:
        """Get noise robustness testing configuration."""
        try:
            if hasattr(self.base_config, 'analysis'):
                sens = self.base_config.analysis.sensitivity
                if hasattr(sens, 'noise_robustness'):
                    nr = sens.noise_robustness
                    config = {
                        'enabled': getattr(nr, 'enabled', False),
                        'snr_levels_db': [],
                        'noise_types': [],
                        'n_trials': getattr(nr, 'n_trials', 3),
                        'seed': getattr(nr, 'seed', 42)
                    }
                    
                    # Extract SNR levels
                    if hasattr(nr, 'snr_levels_db'):
                        for lvl in nr.snr_levels_db:
                            config['snr_levels_db'].append(float(lvl))
                    
                    # Extract noise types
                    if hasattr(nr, 'noise_types'):
                        for nt in nr.noise_types:
                            config['noise_types'].append(str(nt))
                    
                    return config
        except Exception as e:
            print(f"Warning: Error reading noise robustness config: {e}")
        
        return {'enabled': False}

    def generate_noise(self, length: int, sr: int, noise_type: str = 'white') -> np.ndarray:
        """Generate noise signal of specified type.
        
        Args:
            length: Number of samples
            sr: Sample rate
            noise_type: 'white', 'pink', or 'brown'
            
        Returns:
            Noise signal normalized to unit variance
        """
        if noise_type == 'white':
            noise = np.random.randn(length)
        elif noise_type == 'pink':
            # Pink noise: 1/f spectrum
            freqs = np.fft.rfftfreq(length, 1/sr)
            freqs[0] = 1  # Avoid division by zero
            pink_filter = 1 / np.sqrt(freqs)
            white = np.random.randn(length)
            pink_spectrum = np.fft.rfft(white) * pink_filter
            noise = np.fft.irfft(pink_spectrum, length)
        elif noise_type == 'brown':
            # Brown noise: 1/f^2 spectrum (cumulative sum of white noise)
            white = np.random.randn(length)
            noise = np.cumsum(white)
            noise = noise - np.mean(noise)
        else:
            noise = np.random.randn(length)
        
        # Normalize to unit variance
        noise = noise / (np.std(noise) + 1e-10)
        return noise

    def add_noise_at_snr(self, signal: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
        """Add noise to signal at specified SNR level.
        
        Args:
            signal: Clean audio signal
            noise: Noise signal (will be scaled)
            snr_db: Desired signal-to-noise ratio in dB
            
        Returns:
            Noisy signal
        """
        signal_power = np.mean(signal ** 2)
        noise_power = np.mean(noise ** 2)
        
        # Calculate scaling factor for desired SNR
        # SNR = 10 * log10(signal_power / noise_power)
        # noise_power_target = signal_power / (10 ** (snr_db / 10))
        target_noise_power = signal_power / (10 ** (snr_db / 10))
        scale = np.sqrt(target_noise_power / (noise_power + 1e-10))
        
        return signal + scale * noise

    def test_noise_robustness(self) -> Dict[str, pd.DataFrame]:
        """Test acoustic index stability under different noise conditions.
        
        Returns:
            Dictionary with noise robustness results
        """
        nr_config = self.get_noise_robustness_config()
        if not nr_config.get('enabled', False):
            print("Noise robustness testing is disabled in config.")
            return {}
        
        print("Testing Noise Robustness...")
        print(f"  SNR levels: {nr_config['snr_levels_db']} dB")
        print(f"  Noise types: {nr_config['noise_types']}")
        print(f"  Trials per condition: {nr_config['n_trials']}")
        
        from tethys_system.utils.audio import load_audio
        
        # Load original audio
        y, sr = load_audio(self.audio_file)
        if y is None:
            print("  Failed to load audio file")
            return {}
        
        np.random.seed(nr_config['seed'])
        selected_indices = self.get_selected_indices()
        results = []
        
        # Test clean signal first
        print("  Running baseline (clean signal)...")
        try:
            analyzer = AcousticAnalyzer(
                file_path=self.audio_file,
                sample_rate=sr
            )
            baseline_result = analyzer.run()
            if baseline_result and 'indices' in baseline_result:
                baseline_indices = baseline_result['indices']
        except Exception as e:
            print(f"  Baseline analysis failed: {e}")
            return {}
        
        # Test each noise condition
        for noise_type in nr_config['noise_types']:
            for snr_db in nr_config['snr_levels_db']:
                for trial in range(nr_config['n_trials']):
                    print(f"  Testing {noise_type} noise, SNR={snr_db}dB, trial {trial+1}...")
                    try:
                        # Generate noise
                        noise = self.generate_noise(len(y), sr, noise_type)
                        noisy_signal = self.add_noise_at_snr(y, noise, snr_db)
                        
                        # Save temporary file
                        import tempfile
                        import soundfile as sf
                        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
                            tmp_path = tmp.name
                            sf.write(tmp_path, noisy_signal, sr)
                        
                        # Analyze noisy signal
                        analyzer = AcousticAnalyzer(
                            file_path=tmp_path,
                            sample_rate=sr
                        )
                        result = analyzer.run()
                        
                        # Clean up
                        os.unlink(tmp_path)
                        
                        if result and 'indices' in result:
                            row = {
                                'noise_type': noise_type,
                                'snr_db': snr_db,
                                'trial': trial + 1
                            }
                            df_indices = result['indices']
                            for col in df_indices.columns:
                                if not selected_indices or col in selected_indices:
                                    val = df_indices[col].iloc[0]
                                    row[col] = float(val) if not pd.isna(val) else np.nan
                            results.append(row)
                    except Exception as e:
                        print(f"    Error: {e}")
        
        if results:
            df_results = pd.DataFrame(results)
            print(f"  Collected {len(results)} noise robustness measurements")
            return {'noise_robustness': df_results, 'baseline': baseline_indices}
        
        return {}

        """
        Test acoustic analyzer with different temporal and spectral parameters.
        
        Returns:
            Dictionary containing results for different parameter combinations
        """
        print("Testing Acoustic Analyzer Parameters...")
        
        # Get scenarios from config
        parameter_sets = self.get_scenarios('acoustic')
        if not parameter_sets:
            print("  No acoustic scenarios found in config.")
            return {}
        
        results = {}
        
        for param_name, params in parameter_sets.items():
            print(f"  Running with {param_name} parameters...")
            
            # Create configuration
            config = ConfigBuilder.from_file(Path(__file__).parent / "config.json")
            
            # Apply parameters dynamically from flat keys (e.g. "temporal.db_threshold")
            for key, value in params.items():
                if '.' in key:
                    section, param = key.split('.', 1)
                    config.set_acoustic_param(param, value, section=section)
                else:
                    config.set_acoustic_param(key, value)
            
            # Run analysis
            try:
                analyzer = AcousticAnalyzer(self.audio_file, ConfigManager(config.get_config_dict()))
                result = analyzer.run()
                
                if isinstance(result, tuple):
                    df_indices, df_per_bin = result
                    results[param_name] = {'indices': df_indices, 'per_bin': df_per_bin}
                else:
                    results[param_name] = {'indices': result, 'per_bin': None}
                    
            except Exception as e:
                print(f"    Error with {param_name}: {e}")
                results[param_name] = None
        
        return results
    
    def test_dissonance_parameters(self) -> Dict[str, pd.DataFrame]:
        """
        Test dissonance analyzer with different dissonance function parameters.
        
        Returns:
            Dictionary containing results for different parameter combinations
        """
        print("Testing Dissonance Analyzer Parameters...")
        
        # Get scenarios from config
        parameter_sets = self.get_scenarios('dissonance')
        if not parameter_sets:
            print("  No dissonance scenarios found in config.")
            return {}
        
        results = {}
        
        for param_name, params in parameter_sets.items():
            print(f"  Running with {param_name} parameters...")
            
            # Create configuration
            config = ConfigBuilder.from_file(Path(__file__).parent / "config.json")
            
            for key, value in params.items():
                if '.' in key:
                    section, param = key.split('.', 1)
                    config.set_dissonance_param(param, value, section=section)
                else:
                    config.set_dissonance_param(key, value)
            
            # Run analysis
            try:
                analyzer = DissonanceAnalyzer(self.audio_file, ConfigManager(config.get_config_dict()))
                result = analyzer.run()
                results[param_name] = result
                
            except Exception as e:
                print(f"    Error with {param_name}: {e}")
                results[param_name] = None
        
        return results
    
    def test_chord_parameters(self) -> Dict[str, pd.DataFrame]:
        """
        Test chord analyzer with different HMM and template parameters.
        
        Returns:
            Dictionary containing results for different parameter combinations
        """
        print("Testing Chord Analyzer Parameters...")
        
        # Get scenarios from config
        parameter_sets = self.get_scenarios('chord')
        if not parameter_sets:
            print("  No chord scenarios found in config.")
            return {}
        
        results = {}
        
        for param_name, params in parameter_sets.items():
            print(f"  Running with {param_name} parameters...")
            
            # Create configuration
            config = ConfigBuilder.from_file(Path(__file__).parent / "config.json")
            for key, value in params.items():
                if '.' in key:
                    section, param = key.split('.', 1)
                    config.set_chord_param(param, value, section=section)
                else:
                    config.set_chord_param(key, value)
            
            # Run analysis
            try:
                analyzer = ChordAnalyzer(self.audio_file, ConfigManager(config.get_config_dict()))
                result = analyzer.run()
                results[param_name] = result
                
            except Exception as e:
                print(f"    Error with {param_name}: {e}")
                results[param_name] = None
        
        return results
    
    def test_yamnet_parameters(self) -> Dict[str, pd.DataFrame]:
        """
        Test YamNet analyzer with different segmentation parameters.
        
        Returns:
            Dictionary containing results for different parameter combinations
        """
        print("Testing YamNet Analyzer Parameters...")
        
        # Get scenarios from config
        parameter_sets = self.get_scenarios('yamnet')
        if not parameter_sets:
            print("  No yamnet scenarios found in config.")
            return {}
        
        results = {}
        
        for param_name, params in parameter_sets.items():
            print(f"  Running with {param_name} parameters...")
            
            # Create configuration
            config = ConfigBuilder.from_file(Path(__file__).parent / "config.json")
            for key, value in params.items():
                if '.' in key:
                    section, param = key.split('.', 1)
                    config.set_yamnet_param(param, value, section=section)
                else:
                    config.set_yamnet_param(key, value)
            
            # Run analysis
            try:
                analyzer = YamnetAnalyzer(self.audio_file, ConfigManager(config.get_config_dict()))
                result = analyzer.run()
                results[param_name] = result
                
            except Exception as e:
                print(f"    Error with {param_name}: {e}")
                results[param_name] = None
        
        return results
    
    def visualize_acoustic_results(self, results: Dict[str, Any]):
        """
        Create scientific visualization for acoustic analysis results.
        
        Args:
            results: Dictionary containing acoustic analysis results
        """
        print("Creating acoustic results visualization...")
        
        # Extract acoustic indices for comparison
        acoustic_metrics = []
        for param_name, result_data in results.items():
            if result_data is None:
                continue
                
            df_indices = result_data['indices']
            if df_indices is not None and not df_indices.empty:
                row = {'Parameter_Set': param_name}
                
                # Extract key acoustic indices using CORRECT column names from maad output
                # Primary ecological indices
                key_indices = [
                    'NDSI',      # Normalized Difference Soundscape Index
                    'ACI',       # Acoustic Complexity Index
                    'ADI',       # Acoustic Diversity Index
                    'AEI',       # Acoustic Evenness Index
                    'BI',        # Bioacoustic Index
                    'Hf',        # Spectral Entropy
                    'Ht',        # Temporal Entropy
                    'LEQf',      # Equivalent Sound Level (frequency)
                    'SNRf',      # Signal-to-Noise Ratio (frequency)
                    'NBPEAKS',   # Number of Peaks
                ]
                
                for col in df_indices.columns:
                    if col in key_indices:
                        val = df_indices[col].iloc[0]
                        row[col] = float(val) if not pd.isna(val) else 0.0
                
                acoustic_metrics.append(row)
        
        if not acoustic_metrics:
            print("  No valid acoustic results to visualize")
            return
        
        df_metrics = pd.DataFrame(acoustic_metrics)
        
        # Define metrics to plot with professional display names
        metrics_config = [
            ('NDSI', 'NDSI', 'Biophony vs Anthrophony', 'RdYlGn'),
            ('ACI', 'ACI', 'Acoustic Complexity', 'Blues'),
            ('ADI', 'ADI', 'Acoustic Diversity', 'Greens'),
            ('AEI', 'AEI', 'Acoustic Evenness', 'Oranges'),
            ('BI', 'BI', 'Bioacoustic Index', 'Purples'),
            ('Hf', 'Spectral Entropy', 'Frequency Entropy', 'coolwarm'),
        ]
        
        # Filter to only include metrics that exist in the data
        available_metrics = [(m, name, desc, cmap) for m, name, desc, cmap in metrics_config if m in df_metrics.columns]
        
        if not available_metrics:
            print("  No known acoustic indices found in results")
            return
        
        # Calculate grid dimensions
        n_metrics = len(available_metrics)
        n_cols = min(3, n_metrics)
        n_rows = (n_metrics + n_cols - 1) // n_cols
        
        # Create figure with professional styling
        fig, axes = plt.subplots(n_rows, n_cols, figsize=(6*n_cols, 5*n_rows))
        fig.suptitle('Acoustic Indices Parameter Sensitivity Analysis', 
                     fontsize=18, fontweight='bold', y=1.02)
        
        # Flatten axes for easier iteration
        if n_rows == 1 and n_cols == 1:
            axes = np.array([[axes]])
        elif n_rows == 1:
            axes = axes.reshape(1, -1)
        elif n_cols == 1:
            axes = axes.reshape(-1, 1)
        axes_flat = axes.flatten()
        
        # Color palette for parameter sets
        param_colors = plt.cm.Set2(np.linspace(0, 1, len(df_metrics)))
        
        for i, (metric, display_name, description, cmap) in enumerate(available_metrics):
            ax = axes_flat[i]
            
            values = df_metrics[metric].values
            x_labels = df_metrics['Parameter_Set'].values
            x_pos = np.arange(len(x_labels))
            
            # Create gradient bars based on values
            norm_vals = (values - values.min()) / (values.max() - values.min() + 1e-10)
            # Use matplotlib.colormaps for newer matplotlib versions (3.9+)
            try:
                colormap = plt.colormaps[cmap]
            except (KeyError, AttributeError):
                # Fallback for older matplotlib
                colormap = plt.cm.get_cmap(cmap)
            colors = colormap(0.3 + 0.5 * norm_vals)
            
            bars = ax.bar(x_pos, values, color=colors, 
                         edgecolor='black', linewidth=1.2, alpha=0.85)
            
            # Add value labels on top of bars
            for j, (bar, val) in enumerate(zip(bars, values)):
                height = bar.get_height()
                offset = 0.02 * (values.max() - values.min()) if values.max() != values.min() else 0.1
                va = 'bottom' if height >= 0 else 'top'
                ax.annotate(f'{val:.3f}', 
                           xy=(bar.get_x() + bar.get_width()/2, height),
                           xytext=(0, 4 if height >= 0 else -4),
                           textcoords='offset points',
                           ha='center', va=va, fontsize=9, fontweight='bold',
                           color='#333333')
            
            # Styling
            ax.set_title(f'{display_name}\n{description}', 
                        fontsize=12, fontweight='bold', pad=10)
            ax.set_ylabel('Index Value', fontsize=10, fontweight='medium')
            ax.set_xticks(x_pos)
            ax.set_xticklabels(x_labels, rotation=45, ha='right', fontsize=9)
            ax.grid(True, alpha=0.3, axis='y', linestyle='--')
            ax.set_axisbelow(True)
            
            # Add horizontal reference line at 0 for NDSI
            if metric == 'NDSI':
                ax.axhline(y=0, color='red', linestyle='--', alpha=0.6, linewidth=1.5)
                ax.annotate('Balance', xy=(0.02, 0.02), xycoords=('axes fraction', 'data'),
                           fontsize=8, color='red', alpha=0.8)
            
            # Remove top and right spines for cleaner look
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_visible(False)
        
        # Remove unused subplots
        for i in range(n_metrics, len(axes_flat)):
            axes_flat[i].set_visible(False)
        
        plt.tight_layout()
        plt.savefig(self.output_dir / 'acoustic_parameter_sensitivity.png', 
                   dpi=300, bbox_inches='tight', facecolor='white', edgecolor='none')
        plt.close()
        
        # Create comprehensive comparison heatmap
        numeric_cols = [col for col in df_metrics.columns if col != 'Parameter_Set']
        if len(numeric_cols) > 1:
            fig2, ax2 = plt.subplots(figsize=(14, 8))
            
            # Normalize values for heatmap
            df_heatmap = df_metrics.set_index('Parameter_Set')[numeric_cols]
            df_normalized = (df_heatmap - df_heatmap.min()) / (df_heatmap.max() - df_heatmap.min() + 1e-10)
            
            # Create heatmap
            im = ax2.imshow(df_normalized.values, cmap='viridis', aspect='auto')
            
            # Add colorbar
            cbar = plt.colorbar(im, ax=ax2, shrink=0.8)
            cbar.set_label('Normalized Value (0-1)', fontsize=10)
            
            # Labels
            ax2.set_xticks(np.arange(len(numeric_cols)))
            ax2.set_yticks(np.arange(len(df_heatmap)))
            ax2.set_xticklabels(numeric_cols, rotation=45, ha='right', fontsize=9)
            ax2.set_yticklabels(df_heatmap.index, fontsize=9)
            
            # Add value annotations
            for i in range(len(df_heatmap)):
                for j in range(len(numeric_cols)):
                    val = df_heatmap.iloc[i, j]
                    color = 'white' if df_normalized.iloc[i, j] > 0.5 else 'black'
                    ax2.text(j, i, f'{val:.2f}', ha='center', va='center', 
                            fontsize=8, color=color, fontweight='medium')
            
            ax2.set_title('Acoustic Indices Sensitivity Heatmap\n(All Indices Across Parameter Sets)', 
                         fontsize=14, fontweight='bold', pad=15)
            ax2.set_xlabel('Acoustic Index', fontsize=11, fontweight='medium')
            ax2.set_ylabel('Parameter Configuration', fontsize=11, fontweight='medium')
            
            plt.tight_layout()
            plt.savefig(self.output_dir / 'acoustic_sensitivity_heatmap.png', 
                       dpi=300, bbox_inches='tight', facecolor='white')
            plt.close()
        
        print(f"  Saved visualizations to {self.output_dir}")
    
    def visualize_dissonance_results(self, results: Dict[str, pd.DataFrame]):
        """
        Create scientific visualization for dissonance analysis results.
        
        Args:
            results: Dictionary containing dissonance analysis results
        """
        print("Creating dissonance results visualization...")
        
        # Extract dissonance metrics
        dissonance_data = []
        time_series_data = {}
        
        for param_name, result_df in results.items():
            if result_df is None or result_df.empty:
                continue
            
            row = {'Parameter_Set': param_name}
            
            # Extract mean dissonance
            if 'sensity_of_dissonance' in result_df.columns:
                row['Mean_Dissonance'] = result_df['sensity_of_dissonance'].iloc[0]
            
            # Extract time series if available
            if 'dissonance_over_time' in result_df.columns:
                time_series = result_df['dissonance_over_time'].iloc[0]
                if isinstance(time_series, list) and len(time_series) > 0:
                    time_series_data[param_name] = np.array(time_series)
                    row['Max_Dissonance'] = np.max(time_series)
                    row['Std_Dissonance'] = np.std(time_series)
                    row['Variability'] = np.std(time_series) / np.mean(time_series) if np.mean(time_series) > 0 else 0
            
            dissonance_data.append(row)
        
        if not dissonance_data:
            print("  No valid dissonance results to visualize")
            return
        
        df_dissonance = pd.DataFrame(dissonance_data)
        
        # Create figure with subplots
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))
        fig.suptitle('Dissonance Analysis Parameter Sensitivity', fontsize=16, fontweight='bold')
        
        # Mean dissonance comparison
        if 'Mean_Dissonance' in df_dissonance.columns:
            ax1 = axes[0, 0]
            bars = ax1.bar(df_dissonance['Parameter_Set'], df_dissonance['Mean_Dissonance'],
                          alpha=0.7, edgecolor='black', linewidth=1, color='coral')
            ax1.set_title('Mean Dissonance by Parameter Set', fontweight='bold')
            ax1.set_ylabel('Mean Dissonance')
            ax1.tick_params(axis='x', rotation=45, labelsize=9)
            ax1.grid(True, alpha=0.3)
            
            # Add value labels
            for bar in bars:
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height:.3f}', ha='center', va='bottom', fontsize=8)
        
        # Dissonance variability
        if 'Variability' in df_dissonance.columns:
            ax2 = axes[0, 1]
            bars = ax2.bar(df_dissonance['Parameter_Set'], df_dissonance['Variability'],
                          alpha=0.7, edgecolor='black', linewidth=1, color='lightblue')
            ax2.set_title('Dissonance Variability (CV)', fontweight='bold')
            ax2.set_ylabel('Coefficient of Variation')
            ax2.tick_params(axis='x', rotation=45, labelsize=9)
            ax2.grid(True, alpha=0.3)
        
        # Time series comparison
        if time_series_data:
            ax3 = axes[1, 0]
            colors = plt.cm.Set3(np.linspace(0, 1, len(time_series_data)))
            
            for i, (param_name, time_series) in enumerate(time_series_data.items()):
                # Downsample for visualization if too long
                if len(time_series) > 1000:
                    step = len(time_series) // 1000
                    time_series = time_series[::step]
                
                time_points = np.linspace(0, len(time_series)/44100, len(time_series))  # Assume 44.1kHz
                ax3.plot(time_points, time_series, label=param_name, 
                        color=colors[i], linewidth=2, alpha=0.8)
            
            ax3.set_title('Dissonance Time Series Comparison', fontweight='bold')
            ax3.set_xlabel('Time (s)')
            ax3.set_ylabel('Dissonance')
            ax3.legend(fontsize=8)
            ax3.grid(True, alpha=0.3)
        
        # Statistical summary
        if len(df_dissonance) > 1:
            ax4 = axes[1, 1]
            
            # Box plot of key metrics
            metrics_for_box = []
            labels_for_box = []
            
            if 'Mean_Dissonance' in df_dissonance.columns:
                metrics_for_box.append(df_dissonance['Mean_Dissonance'].values)
                labels_for_box.append('Mean')
            
            if 'Max_Dissonance' in df_dissonance.columns:
                metrics_for_box.append(df_dissonance['Max_Dissonance'].values)
                labels_for_box.append('Max')
            
            if 'Std_Dissonance' in df_dissonance.columns:
                metrics_for_box.append(df_dissonance['Std_Dissonance'].values)
                labels_for_box.append('Std')
            
            if metrics_for_box:
                box_plot = ax4.boxplot(metrics_for_box, labels=labels_for_box, patch_artist=True)
                ax4.set_title('Dissonance Metrics Distribution', fontweight='bold')
                ax4.set_ylabel('Value')
                ax4.grid(True, alpha=0.3)
                
                # Color the boxes
                colors = ['lightcoral', 'lightblue', 'lightgreen']
                for patch, color in zip(box_plot['boxes'], colors[:len(box_plot['boxes'])]):
                    patch.set_facecolor(color)
        else:
            axes[1, 1].remove()
        
        plt.tight_layout()
        plt.savefig(self.output_dir / 'dissonance_parameter_sensitivity.png', 
                   dpi=300, bbox_inches='tight', facecolor='white')
        plt.close()
    
    def visualize_chord_results(self, results: Dict[str, pd.DataFrame]):
        """
        Create scientific visualization for chord analysis results.
        
        Args:
            results: Dictionary containing chord analysis results
        """
        print("Creating chord results visualization...")
        
        # Extract chord progression data
        chord_stats = []
        chord_progressions = {}
        
        for param_name, result_df in results.items():
            if result_df is None or result_df.empty:
                continue
            
            row = {'Parameter_Set': param_name}
            
            # Extract chord progression if available
            if 'hmm_chord' in result_df.columns:
                chord_data = result_df['hmm_chord'].dropna()
                if not chord_data.empty:
                    # Handle potential list values in chord column
                    chords = []
                    for item in chord_data:
                        if isinstance(item, list):
                            chords.extend([str(c) for c in item if c is not None])
                        else:
                            chords.append(str(item))
                    
                    if chords:
                        chord_progressions[param_name] = chords
                        
                        # Calculate statistics
                        unique_chords = len(set(chords))
                        row['Unique_Chords'] = unique_chords
                        row['Total_Chords'] = len(chords)
                        
                        # Calculate chord change frequency
                        changes = sum(1 for i in range(1, len(chords)) if chords[i] != chords[i-1])
                        row['Chord_Changes'] = changes
                        row['Change_Rate'] = changes / len(chords) if len(chords) > 0 else 0
            
            chord_stats.append(row)
        
        if not chord_stats:
            print("  No valid chord results to visualize")
            return
        
        df_chords = pd.DataFrame(chord_stats)
        
        # Create figure
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))
        fig.suptitle('Chord Analysis Parameter Sensitivity', fontsize=16, fontweight='bold')
        
        # Unique chords comparison
        if 'Unique_Chords' in df_chords.columns:
            ax1 = axes[0, 0]
            bars = ax1.bar(df_chords['Parameter_Set'], df_chords['Unique_Chords'],
                          alpha=0.7, edgecolor='black', linewidth=1, color='gold')
            ax1.set_title('Number of Unique Chords Detected', fontweight='bold')
            ax1.set_ylabel('Unique Chords')
            ax1.tick_params(axis='x', rotation=45, labelsize=9)
            ax1.grid(True, alpha=0.3)
            
            # Add value labels
            for bar in bars:
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height,
                        f'{int(height)}', ha='center', va='bottom', fontsize=8)
        
        # Chord change rate
        if 'Change_Rate' in df_chords.columns:
            ax2 = axes[0, 1]
            bars = ax2.bar(df_chords['Parameter_Set'], df_chords['Change_Rate'],
                          alpha=0.7, edgecolor='black', linewidth=1, color='lightgreen')
            ax2.set_title('Chord Change Rate', fontweight='bold')
            ax2.set_ylabel('Changes per Chord')
            ax2.tick_params(axis='x', rotation=45, labelsize=9)
            ax2.grid(True, alpha=0.3)
        
        # Chord distribution (for first parameter set)
        if chord_progressions:
            ax3 = axes[1, 0]
            first_param = list(chord_progressions.keys())[0]
            chords = chord_progressions[first_param]
            
            from collections import Counter
            chord_counts = Counter(chords)
            
            # Plot top 10 most common chords
            top_chords = chord_counts.most_common(10)
            if top_chords:
                chord_names, counts = zip(*top_chords)
                bars = ax3.bar(chord_names, counts, alpha=0.7, edgecolor='black', 
                              linewidth=1, color='lightcoral')
                ax3.set_title(f'Chord Distribution ({first_param})', fontweight='bold')
                ax3.set_ylabel('Frequency')
                ax3.tick_params(axis='x', rotation=45, labelsize=9)
                ax3.grid(True, alpha=0.3)
        
        # Parameter comparison table
        ax4 = axes[1, 1]
        ax4.axis('tight')
        ax4.axis('off')
        
        if len(df_chords) > 0:
            # Create summary table
            summary_data = []
            for _, row in df_chords.iterrows():
                summary_data.append([
                    row['Parameter_Set'],
                    f"{row.get('Unique_Chords', 0):.0f}",
                    f"{row.get('Change_Rate', 0):.3f}",
                    f"{row.get('Total_Chords', 0):.0f}"
                ])
            
            table = ax4.table(cellText=summary_data,
                             colLabels=['Parameter Set', 'Unique Chords', 'Change Rate', 'Total Chords'],
                             cellLoc='center',
                             loc='center')
            table.auto_set_font_size(False)
            table.set_fontsize(9)
            table.scale(1.2, 1.5)
            ax4.set_title('Chord Analysis Summary', fontweight='bold', pad=20)
        
        plt.tight_layout()
        plt.savefig(self.output_dir / 'chord_parameter_sensitivity.png', 
                   dpi=300, bbox_inches='tight', facecolor='white')
        plt.close()
    
    def visualize_yamnet_results(self, results: Dict[str, pd.DataFrame]):
        """
        Create scientific visualization for YamNet analysis results.
        
        Args:
            results: Dictionary containing YamNet analysis results
        """
        print("Creating YamNet results visualization...")
        
        # Extract top class information
        yamnet_stats = []
        top_classes_data = {}
        
        for param_name, result_df in results.items():
            if result_df is None or result_df.empty:
                continue
            
            row = {'Parameter_Set': param_name}
            
            # Extract top classes and confidences
            top_classes = []
            top_confidences = []
            
            for i in range(1, 11):  # Top 10 classes
                class_col = f'class_{i}'
                conf_col = f'confidence_voice_{i}'
                
                if class_col in result_df.columns and conf_col in result_df.columns:
                    class_name = result_df[class_col].iloc[0]
                    confidence = result_df[conf_col].iloc[0]
                    
                    if class_name is not None and confidence is not None:
                        top_classes.append(class_name)
                        top_confidences.append(confidence)
            
            if top_classes:
                top_classes_data[param_name] = {
                    'classes': top_classes,
                    'confidences': top_confidences
                }
                
                # Calculate statistics
                row['Top_Confidence'] = max(top_confidences) if top_confidences else 0
                row['Mean_Confidence'] = np.mean(top_confidences) if top_confidences else 0
                row['Confidence_Range'] = max(top_confidences) - min(top_confidences) if len(top_confidences) > 1 else 0
                row['Num_High_Conf'] = sum(1 for c in top_confidences if c > 0.5)
            
            yamnet_stats.append(row)
        
        if not yamnet_stats:
            print("  No valid YamNet results to visualize")
            return
        
        df_yamnet = pd.DataFrame(yamnet_stats)
        
        # Create figure
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))
        fig.suptitle('YamNet Analysis Parameter Sensitivity', fontsize=16, fontweight='bold')
        
        # Top confidence comparison
        if 'Top_Confidence' in df_yamnet.columns:
            ax1 = axes[0, 0]
            bars = ax1.bar(df_yamnet['Parameter_Set'], df_yamnet['Top_Confidence'],
                          alpha=0.7, edgecolor='black', linewidth=1, color='skyblue')
            ax1.set_title('Highest Classification Confidence', fontweight='bold')
            ax1.set_ylabel('Confidence Score')
            ax1.tick_params(axis='x', rotation=45, labelsize=9)
            ax1.grid(True, alpha=0.3)
            
            # Add value labels
            for bar in bars:
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height:.3f}', ha='center', va='bottom', fontsize=8)
        
        # Mean confidence comparison
        if 'Mean_Confidence' in df_yamnet.columns:
            ax2 = axes[0, 1]
            bars = ax2.bar(df_yamnet['Parameter_Set'], df_yamnet['Mean_Confidence'],
                          alpha=0.7, edgecolor='black', linewidth=1, color='lightgreen')
            ax2.set_title('Mean Top-10 Confidence', fontweight='bold')
            ax2.set_ylabel('Mean Confidence')
            ax2.tick_params(axis='x', rotation=45, labelsize=9)
            ax2.grid(True, alpha=0.3)
        
        # Top classes for each parameter set
        if top_classes_data:
            ax3 = axes[1, 0]
            
            # Show top 3 classes for each parameter set
            param_names = list(top_classes_data.keys())
            x_pos = np.arange(len(param_names))
            
            # Collect all unique classes
            all_classes = set()
            for data in top_classes_data.values():
                all_classes.update(data['classes'][:3])  # Top 3 only
            
            class_colors = dict(zip(all_classes, plt.cm.Set3(np.linspace(0, 1, len(all_classes)))))
            
            bottom = np.zeros(len(param_names))
            
            # Stack top 3 classes
            for class_rank in range(3):
                confidences = []
                colors = []
                
                for param_name in param_names:
                    data = top_classes_data[param_name]
                    if class_rank < len(data['confidences']):
                        conf = data['confidences'][class_rank]
                        class_name = data['classes'][class_rank]
                        confidences.append(conf)
                        colors.append(class_colors[class_name])
                    else:
                        confidences.append(0)
                        colors.append('gray')
                
                bars = ax3.bar(x_pos, confidences, bottom=bottom, 
                              color=colors, alpha=0.7, edgecolor='black', linewidth=0.5)
                bottom += confidences
            
            ax3.set_title('Top 3 Classes Confidence Stack', fontweight='bold')
            ax3.set_ylabel('Confidence Score')
            ax3.set_xticks(x_pos)
            ax3.set_xticklabels(param_names, rotation=45, fontsize=9)
            ax3.grid(True, alpha=0.3)
        
        # Confidence distribution
        if 'Confidence_Range' in df_yamnet.columns and 'Num_High_Conf' in df_yamnet.columns:
            ax4 = axes[1, 1]
            
            # Scatter plot: confidence range vs high confidence count
            scatter = ax4.scatter(df_yamnet['Confidence_Range'], df_yamnet['Num_High_Conf'],
                                 s=100, alpha=0.7, edgecolors='black', linewidth=1,
                                 c=df_yamnet['Mean_Confidence'], cmap='viridis')
            
            # Add parameter labels
            for i, param in enumerate(df_yamnet['Parameter_Set']):
                ax4.annotate(param, 
                           (df_yamnet['Confidence_Range'].iloc[i], df_yamnet['Num_High_Conf'].iloc[i]),
                           xytext=(5, 5), textcoords='offset points', fontsize=8)
            
            ax4.set_xlabel('Confidence Range')
            ax4.set_ylabel('Number of High Confidence Predictions (>0.5)')
            ax4.set_title('Confidence Distribution Analysis', fontweight='bold')
            ax4.grid(True, alpha=0.3)
            
            # Add colorbar
            cbar = plt.colorbar(scatter, ax=ax4)
            cbar.set_label('Mean Confidence', rotation=270, labelpad=15)
        
        plt.tight_layout()
        plt.savefig(self.output_dir / 'yamnet_parameter_sensitivity.png', 
                   dpi=300, bbox_inches='tight', facecolor='white')
        plt.close()
    
    def visualize_noise_robustness(self, results: Dict[str, Any]):
        """
        Create visualization for noise robustness analysis.
        
        Args:
            results: Dictionary containing noise robustness results
        """
        if not results or 'noise_robustness' not in results:
            print("  No noise robustness results to visualize")
            return
        
        print("Creating noise robustness visualization...")
        
        df = results['noise_robustness']
        selected_indices = self.get_selected_indices()
        
        # Get available numeric columns (indices)
        numeric_cols = [c for c in df.columns if c not in ['noise_type', 'snr_db', 'trial']]
        if selected_indices:
            numeric_cols = [c for c in numeric_cols if c in selected_indices]
        
        if not numeric_cols:
            print("  No numeric index columns found for visualization")
            return
        
        # Limit to most important indices for clarity
        key_indices = ['NDSI', 'ACI', 'ADI', 'BI', 'Hf', 'Ht']
        plot_indices = [c for c in key_indices if c in numeric_cols]
        if len(plot_indices) < 3:
            plot_indices = numeric_cols[:6]
        
        n_indices = len(plot_indices)
        n_cols = min(3, n_indices)
        n_rows = (n_indices + n_cols - 1) // n_cols
        
        fig, axes = plt.subplots(n_rows, n_cols, figsize=(5*n_cols, 4*n_rows))
        fig.suptitle('Acoustic Index Noise Robustness Analysis', fontsize=16, fontweight='bold')
        
        if n_rows == 1 and n_cols == 1:
            axes = np.array([[axes]])
        elif n_rows == 1:
            axes = axes.reshape(1, -1)
        elif n_cols == 1:
            axes = axes.reshape(-1, 1)
        axes_flat = axes.flatten()
        
        noise_types = df['noise_type'].unique()
        colors = {'white': '#E74C3C', 'pink': '#E91E63', 'brown': '#795548'}
        
        for i, idx_name in enumerate(plot_indices):
            if i >= len(axes_flat):
                break
            ax = axes_flat[i]
            
            for noise_type in noise_types:
                subset = df[df['noise_type'] == noise_type]
                # Group by SNR and calculate mean and std
                grouped = subset.groupby('snr_db')[idx_name].agg(['mean', 'std']).reset_index()
                
                color = colors.get(noise_type, '#333333')
                ax.errorbar(grouped['snr_db'], grouped['mean'], yerr=grouped['std'],
                           marker='o', label=noise_type.capitalize(), color=color,
                           capsize=3, capthick=1, linewidth=2, markersize=6)
            
            ax.set_xlabel('SNR (dB)', fontsize=10)
            ax.set_ylabel(idx_name, fontsize=10)
            ax.set_title(f'{idx_name} vs Noise Level', fontsize=11, fontweight='bold')
            ax.legend(loc='best', fontsize=8)
            ax.grid(True, alpha=0.3)
            ax.invert_xaxis()  # Higher SNR = cleaner signal (left side)
        
        # Hide unused subplots
        for j in range(len(plot_indices), len(axes_flat)):
            axes_flat[j].set_visible(False)
        
        plt.tight_layout()
        plt.savefig(self.output_dir / 'noise_robustness_sensitivity.png',
                   dpi=300, bbox_inches='tight', facecolor='white')
        plt.close()
        
        # Create heatmap of coefficient of variation
        print("  Creating noise sensitivity heatmap...")
        fig2, ax2 = plt.subplots(figsize=(10, 6))
        
        # Calculate coefficient of variation for each index at each SNR
        cv_data = []
        for idx_name in plot_indices:
            row = {'Index': idx_name}
            for snr in sorted(df['snr_db'].unique(), reverse=True):
                subset = df[df['snr_db'] == snr][idx_name]
                mean_val = subset.mean()
                std_val = subset.std()
                cv = (std_val / abs(mean_val) * 100) if mean_val != 0 else 0
                row[f'SNR_{snr}dB'] = cv
            cv_data.append(row)
        
        cv_df = pd.DataFrame(cv_data).set_index('Index')
        
        sns.heatmap(cv_df, annot=True, fmt='.1f', cmap='RdYlGn_r', ax=ax2,
                   cbar_kws={'label': 'Coefficient of Variation (%)'})
        ax2.set_title('Index Stability Across Noise Levels\n(Lower CV = More Stable)', 
                     fontsize=12, fontweight='bold')
        ax2.set_xlabel('Signal-to-Noise Ratio', fontsize=10)
        ax2.set_ylabel('Acoustic Index', fontsize=10)
        
        plt.tight_layout()
        plt.savefig(self.output_dir / 'noise_sensitivity_heatmap.png',
                   dpi=300, bbox_inches='tight', facecolor='white')
        plt.close()
        
        print(f"  Saved: noise_robustness_sensitivity.png, noise_sensitivity_heatmap.png")
    
    def run_comprehensive_analysis(self):
        """
        Run comprehensive parameter sensitivity analysis for all analyzers.
        """
        print("=" * 60)
        print("TETHYS SYSTEM - PARAMETER SENSITIVITY ANALYSIS")
        print("=" * 60)
        print(f"Audio file: {self.audio_file}")
        print(f"Output directory: {self.output_dir}")
        print()
        
        # Test all analyzers
        print("Running parameter sensitivity tests...")
        
        try:
            # Acoustic analyzer
            acoustic_results = self.test_acoustic_parameters()
            self.results['acoustic'] = acoustic_results
            self.visualize_acoustic_results(acoustic_results)
            
            # Dissonance analyzer
            dissonance_results = self.test_dissonance_parameters()
            self.results['dissonance'] = dissonance_results
            self.visualize_dissonance_results(dissonance_results)
            
            # Chord analyzer
            chord_results = self.test_chord_parameters()
            self.results['chord'] = chord_results
            self.visualize_chord_results(chord_results)
            
            # YamNet analyzer
            yamnet_results = self.test_yamnet_parameters()
            self.results['yamnet'] = yamnet_results
            self.visualize_yamnet_results(yamnet_results)
            
            # Noise robustness testing (if enabled in config)
            noise_results = self.test_noise_robustness()
            if noise_results:
                self.results['noise_robustness'] = noise_results
                self.visualize_noise_robustness(noise_results)
            
        except Exception as e:
            print(f"Error during analysis: {e}")
            import traceback
            traceback.print_exc()
        
        # Create summary report
        self.create_summary_report()
        
        print("\n" + "=" * 60)
        print("ANALYSIS COMPLETE")
        print("=" * 60)
        print(f"Results saved to: {self.output_dir}")
        print("Generated files:")
        for file in self.output_dir.glob("*.png"):
            print(f"  - {file.name}")
        print()
    
    def create_summary_report(self):
        """
        Create a summary report of the parameter sensitivity analysis.
        """
        report_path = self.output_dir / "parameter_sensitivity_report.txt"
        
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write("TETHYS SYSTEM - PARAMETER SENSITIVITY ANALYSIS REPORT\n")
            f.write("=" * 55 + "\n\n")
            f.write(f"Audio File: {self.audio_file}\n")
            f.write(f"Analysis Date: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            for analyzer_name, results in self.results.items():
                f.write(f"{analyzer_name.upper()} ANALYZER RESULTS:\n")
                f.write("-" * 30 + "\n")
                
                if results:
                    f.write(f"Parameter sets tested: {len(results)}\n")
                    successful = sum(1 for r in results.values() if r is not None)
                    f.write(f"Successful runs: {successful}/{len(results)}\n")
                    
                    if successful > 0:
                        f.write("Parameter sets:\n")
                        for param_name, result in results.items():
                            status = "PASS" if result is not None else "FAIL"
                            f.write(f"  {status} {param_name}\n")
                else:
                    f.write("No results generated\n")
                
                f.write("\n")
            
            f.write("GENERATED VISUALIZATIONS:\n")
            f.write("-" * 25 + "\n")
            for file in self.output_dir.glob("*.png"):
                f.write(f"  - {file.name}\n")


def main():
    """
    Main function to run the parameter sensitivity analysis example.
    """
    # Find audio file
    data_dir = Path(__file__).parent / "data"
    audio_files = list(data_dir.glob("*.wav"))
    
    if not audio_files:
        print("❌ No audio files found in data directory")
        print("Please ensure there are .wav files in the examples/data/ directory")
        return
    
    # Use the first audio file
    test_file = str(audio_files[0])


  # 1. Get the directory where this script is saved.
    script_directory = Path(__file__).parent/'output'
 
    # 2. Define the output path relative to that directory.
    #    You can change "analysis_results" to any folder name you like.
    output_path = script_directory / "analysis_results"
 
    # 3. Pass this new path when creating the analyzer.
    analyzer = ParameterSensitivityAnalyzer(test_file, output_dir=str(output_path))


    analyzer.run_comprehensive_analysis()


if __name__ == "__main__":
    main() 