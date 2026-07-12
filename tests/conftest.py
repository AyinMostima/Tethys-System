import pytest
import os
import shutil
import numpy as np
import soundfile as sf
from pathlib import Path

# Use project-local temp directory to avoid Windows permission issues
_TEST_TMP_ROOT = Path(__file__).parent.parent / ".test_tmp"

@pytest.fixture(scope="session")
def audio_dir():
    """Create a local temporary directory for audio files."""
    test_dir = _TEST_TMP_ROOT / "audio"
    # Clean up any previous test artifacts
    if test_dir.exists():
        shutil.rmtree(test_dir, ignore_errors=True)
    test_dir.mkdir(parents=True, exist_ok=True)
    yield test_dir
    # Cleanup after session (optional, can keep for debugging)
    # shutil.rmtree(test_dir, ignore_errors=True)

@pytest.fixture(scope="session")
def noisy_audio_file(audio_dir):
    """Create a dummy noisy audio file for testing."""
    sr = 22050
    duration = 5
    frequency = 440
    noise_factor = 0.5
    
    t = np.linspace(0., duration, int(sr * duration))
    amplitude = np.iinfo(np.int16).max * 0.5
    data = amplitude * np.sin(2. * np.pi * frequency * t)
    noise = noise_factor * np.random.normal(0, 1, len(t))
    noisy_data = data + noise
    
    filepath = audio_dir / "noisy_audio.wav"
    sf.write(filepath, noisy_data.astype(np.int16), sr)
    return filepath

@pytest.fixture(scope="session")
def silent_audio_file(audio_dir):
    """Create a dummy silent audio file for testing."""
    sr = 22050
    duration = 1
    data = np.zeros(sr * duration)
    filepath = audio_dir / "silent_audio.wav"
    sf.write(filepath, data.astype(np.int16), sr)
    return filepath 