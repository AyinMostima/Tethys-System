
import numpy as np
import pandas as pd
import soundfile as sf
import os
import sys
# Force local import
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from tethys_system.utils.config import ConfigBuilder
from tethys_system.analyzer.acoustic import AcousticAnalyzer
from types import SimpleNamespace
import tethys_system

def create_synthetic_audio(filename, duration=2.0, sr=22050):
    t = np.linspace(0, duration, int(duration*sr))
    # Sine wave + Noise
    y = 0.5 * np.sin(2 * np.pi * 440 * t) + 0.1 * np.random.randn(len(t))
    sf.write(filename, y, sr)
    return filename

def run_verification():
    filename = "test_pcen_audio.wav"
    create_synthetic_audio(filename)
    
    try:
        print(f"Loading tethys_system from: {tethys_system.__file__}")
        # 1. Config with PCEN Enabled
        config = ConfigBuilder()
        print("ConfigBuilder methods:", [m for m in dir(config) if 'pcen' in m])
        config.set_global_param('denoising', {'enabled': False})
        config.set_acoustic_param('include_per_bin_indices', False)
        config.set_pcen_param('enabled', True)
        config.set_pcen_param('gain', 0.98)
        
        # Mocking the analyzer config wrapper
        class MockAnalyzer:
            def __init__(self, config, audio_path):
                self.config = config.get_config()
                self.audio_path = audio_path
                
        # We need to instantiate AcousticAnalyzer properly
        # The BaseAnalyzer expects self.config to be set.
        analyzer = AcousticAnalyzer(config.get_config(), filename)
        
        print("Running Analyzer with PCEN...")
        result_pcen = analyzer.run()
        print("PCEN Result type:", type(result_pcen))
        if isinstance(result_pcen, pd.DataFrame):
            print("Columns:", result_pcen.columns.tolist())
            val = result_pcen.iloc[0]['ACI']
            print(f"ACI with PCEN: {val}")
            
        # 2. Config with PCEN Disabled (Control)
        config_no_pcen = ConfigBuilder()
        config_no_pcen.set_global_param('denoising', {'enabled': False})
        config_no_pcen.set_acoustic_param('include_per_bin_indices', False)
        config_no_pcen.set_pcen_param('enabled', False)
        
        analyzer_ctrl = AcousticAnalyzer(config_no_pcen.get_config(), filename)
        
        print("\nRunning Analyzer without PCEN...")
        result_ctrl = analyzer_ctrl.run()
        val_ctrl = result_ctrl.iloc[0]['ACI']
        print(f"ACI without PCEN: {val_ctrl}")
        
        if val != val_ctrl:
            print("\nSUCCESS: PCEN affected the result.")
        else:
            print("\nWARNING: PCEN result is identical to control (might be ineffective or params are subtle).")
            
    finally:
        if os.path.exists(filename):
            os.remove(filename)

if __name__ == "__main__":
    run_verification()
