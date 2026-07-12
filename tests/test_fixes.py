
import pytest
import numpy as np
import tempfile
import soundfile as sf
import os
from tethys_system.analyzer.tempo import TempoAnalyzer

# Mock configuration object to simulate the real configuration structure
class MockConfig:
    class MockGlobal:
        def __init__(self):
            self.denoising = type('obj', (object,), {'enabled': False})()

    class MockAnalyzer:
        def __init__(self):
            self.tempo = type('obj', (object,), {
                'n_fft': 1024,
                'hop_length': 256,
                'gamma_spectral': 100.0,
                'gamma_complex': 10.0,
                'local_average_frames_spectral': 10,
                'local_average_frames_complex': 40,
                'normalize': True,
                'tempogram_window_length': 500,
                'tempogram_hop_length': 10,
                'tempo_min': 30,
                'tempo_max': 600,
                'tempogram_autocorr_norm': False,
                'plp_peak_prominence': 0.02,
                'plp_peak_distance': None,
                'plp_tempo_constrained': False,
                'plp_tempo_constrained_min': 60,
                'plp_tempo_constrained_max': 200
            })()

    def __init__(self):
        self.global_ = self.MockGlobal()
        self.analyzer = self.MockAnalyzer()

def create_test_signal(duration=5.0, sample_rate=22050):
    """
    Creates a synthetic test signal with distinct transient events.
    """
    t = np.linspace(0, duration, int(duration * sample_rate), endpoint=False)
    signal = 0.1 * np.sin(2 * np.pi * 440 * t)  # Background tone

    # Add impulses at 1, 2, 3, 4 seconds
    for impulse_time in [1.0, 2.0, 3.0, 4.0]:
        impulse_idx = int(impulse_time * sample_rate)
        decay_samples = int(0.1 * sample_rate)
        decay_envelope = np.exp(-np.arange(decay_samples) / (0.02 * sample_rate))
        signal[impulse_idx : impulse_idx + decay_samples] += 0.5 * decay_envelope

    return signal, sample_rate

@pytest.fixture
def tempo_analyzer_instance():
    """
    Provides a configured TempoAnalyzer instance with a temporary audio file.
    """
    signal, sr = create_test_signal()
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        sf.write(tmp.name, signal, sr)
        audio_path = tmp.name

    config = MockConfig()
    analyzer = TempoAnalyzer(audio_path, config)
    
    yield analyzer
    
    os.unlink(audio_path)

def test_tempo_analyzer_run_method(tempo_analyzer_instance):
    """
    Tests the main `run` method of the TempoAnalyzer.
    """
    results_df = tempo_analyzer_instance.run()

    assert not results_df.empty, "The results DataFrame should not be empty."
    
    # Check for essential novelty curve outputs
    assert 'novelty_spectrum' in results_df.columns
    assert 'novelty_complex' in results_df.columns
    assert 'plp_spectrum_fourier' in results_df.columns
    
    # Verify that the outputs are lists/arrays and have content
    assert isinstance(results_df['novelty_spectrum'].iloc[0], list)
    assert len(results_df['novelty_spectrum'].iloc[0]) > 0
    assert len(results_df['plp_spectrum_fourier_peak_times'].iloc[0]) > 0 