
import numpy as np
import pandas as pd
import soundfile as sf
import os
import sys
# Force local import
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from tethys_system.utils.config import ConfigBuilder
from tethys_system.analyzer.eventfulness_analyzer import EventfulnessAnalyzer
import librosa

def create_synthetic_audio(filename, duration=2.0, sr=22050):
    print(f"Librosa version: {librosa.__version__}")
    t = np.linspace(0, duration, int(duration*sr))
    t = np.linspace(0, duration, int(duration*sr))
    # Bursts of noise (events) + Constant Background
    # Background: Constant sine
    y = 0.5 * np.sin(2 * np.pi * 440 * t) 
    # Bursts: Every 0.5s
    for start in [0.5, 1.0, 1.5]:
        idx = int(start * sr)
        width = int(0.1 * sr)
        y[idx:idx+width] += 0.5 * np.random.randn(width)
        
    sf.write(filename, y, sr)
    return filename

def run_verification():
    filename = "test_pcen_eventfulness.wav"
    create_synthetic_audio(filename)
    
    try:
        # 1. Config with PCEN Enabled (Targeting Eventfulness)
        config_pcen = ConfigBuilder()
        config_pcen.set_eventfulness_param('frontend', 'pcen', section='novelty')
        config_pcen.set_eventfulness_param('gain', 0.98, section='novelty.pcen')
        
        analyzer_pcen = EventfulnessAnalyzer(filename, config_pcen.get_config())
        
        print("Running Eventfulness with PCEN...")
        res_pcen = analyzer_pcen.run()
        dens_pcen = res_pcen.iloc[0]['T_event_density']
        print(f"Event Density (PCEN): {dens_pcen}")
        
        # 2. Config with Log (Control)
        config_log = ConfigBuilder()
        config_log.set_eventfulness_param('frontend', 'log', section='novelty')
        
        analyzer_log = EventfulnessAnalyzer(filename, config_log.get_config())
        
        print("\nRunning Eventfulness with Log...")
        res_log = analyzer_log.run()
        dens_log = res_log.iloc[0]['T_event_density']
        print(f"Event Density (Log): {dens_log}")
        
        if dens_pcen != dens_log:
            print("\nSUCCESS: PCEN frontend produced different event density.")
        else:
            print("\nWARNING: PCEN result is identical to Log (check params or signal).")
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("ConfigBuilder dir:", dir(ConfigBuilder))
            
    finally:
        if os.path.exists(filename):
            os.remove(filename)

if __name__ == "__main__":
    run_verification()
