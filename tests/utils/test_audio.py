import pytest
from tethys_system.utils.audio import load_audio
import numpy as np

def test_load_audio_loads_file(silent_audio_file):
    waveform, sr = load_audio(str(silent_audio_file))
    assert isinstance(waveform, np.ndarray)
    assert sr > 0

def test_load_audio_denoising_disabled(noisy_audio_file):
    waveform_no_denoising, _ = load_audio(str(noisy_audio_file), denoising_enabled=False)
    # This is a basic check. A more robust test would compare spectral properties.
    assert np.std(waveform_no_denoising) > 0.01 # Check that there is some noise

def test_load_audio_denoising_enabled(noisy_audio_file):
    waveform_no_denoising, sr1 = load_audio(str(noisy_audio_file), denoising_enabled=False)
    waveform_denoised, sr2 = load_audio(str(noisy_audio_file), denoising_enabled=True)
    
    assert sr1 == sr2
    # Denoising should reduce the standard deviation (a proxy for noise level)
    assert np.std(waveform_denoised) < np.std(waveform_no_denoising) 