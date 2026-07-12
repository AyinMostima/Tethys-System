
import pytest
import numpy as np
from tethys_system.core.pcen import apply_pcen

def test_apply_pcen_shape():
    """Test that output shape matches input shape."""
    # Create synthetic power spectrogram (frames=165, bins=1025)
    # Matches the failure case
    Sxx_power = np.abs(np.random.randn(1025, 165))**2
    sr = 22050
    hop_length = 512 + 1025 - 1025 # Just 512
    # hop_length usually n_fft/4 = 2048/4 = 512.
    
    output = apply_pcen(Sxx_power, sr, hop_length) # Uses defaults: bias=2.0 etc.
    
    assert output.shape == Sxx_power.shape
    assert np.all(output >= 0), "Output should be non-negative (power domain)"

def test_apply_pcen_constant_input():
    """Test behavior on constant input (should be suppressed)."""
    # Constant input over time
    Sxx_power = np.ones((10, 100)) * 10.0
    sr = 22050
    hop_length = 512
    
    # PCEN adapts to the background. With constant input, it should eventually settle.
    # We just check it runs without error and returns valid values
    output = apply_pcen(Sxx_power, sr, hop_length)
    
    assert not np.any(np.isnan(output))
    assert not np.any(np.isinf(output))

def test_apply_pcen_zero_input():
    """Test behavior on zero input."""
    Sxx_power = np.zeros((10, 100))
    sr = 22050
    hop_length = 512
    
    output = apply_pcen(Sxx_power, sr, hop_length)
    
    # Depending on eps, bias, gain, this should be small or zero
    assert not np.any(np.isnan(output))
