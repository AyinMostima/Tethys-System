
import numpy as np
import librosa

def apply_pcen(Sxx_power, sr, hop_length=512, gain=0.98, bias=2.0, power=0.5, time_constant=0.400, eps=1e-6):
    """
    Apply Per-Channel Energy Normalization (PCEN) to a power spectrogram.
    
    This function:
    1. Converts Power Spectrogram (Sxx_power) to Magnitude Spectrogram (S_mag).
    2. Applies librosa.pcen.
    3. Converts the result back to a "Power" domain (squaring) to be compatible 
       with downstream acoustic indices that expect power inputs.
       
    Args:
        Sxx_power (np.ndarray): Input power spectrogram (bins x frames).
        sr (int): Sampling rate.
        hop_length (int): Hop length used for STFT.
        gain (float): The gain parameter (alpha). Mean subtraction.
        bias (float): The bias parameter (delta).
        power (float): The power parameter (r). Compression.
        time_constant (float): The time constant for IIR filtering.
        eps (float): Small epsilon for numerical stability.

    Returns:
        np.ndarray: PCEN-transformed power spectrogram.
    """
    # 1. Convert Power to Magnitude
    # 1. Convert Power to Magnitude
    # Sxx_power is |STFT|^2, so S_mag is sqrt(Sxx_power)
    S_mag = np.sqrt(Sxx_power)

    # 2. Apply PCEN
    # librosa.pcen expects magnitude
    # Use max_size=S_mag.shape[1] to prevent internal chunking which causes shape issues in librosa 0.11
    # when processing 2D inputs with default chunking.
    S_pcen = librosa.pcen(
        S_mag, 
        sr=sr, 
        hop_length=hop_length, 
        gain=gain, 
        bias=bias, 
        power=power, 
        time_constant=time_constant, 
        eps=eps,
        max_size=S_mag.shape[1]
    )
    
    # 3. Convert back to Power-like domain
    # Since acoustic indices often operate on energy, we square the PCEN output.
    # Note: PCEN output is already compressed/normalized, so this 'power' is relative 
    # to the PCEN domain, not original Pascal units.
    S_pcen_power = S_pcen**2
    
    return S_pcen_power
