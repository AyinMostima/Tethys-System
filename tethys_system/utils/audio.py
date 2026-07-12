import librosa
import numpy as np
from maad import sound

def load_audio(
    filepath: str, 
    config=None, 
    sr: int = None, 
    denoising_enabled: bool = False,
    normalize: bool = False,  # F4 FIX: Default OFF to preserve absolute amplitude
    **denoising_params
) -> tuple[np.ndarray, int]:
    """
    Load an audio file with optional denoising.

    Args:
        filepath (str): Path to the audio file.
        config: Optional config object. If provided, extracts sr and denoising settings from it.
        sr (int, optional): Target sampling rate. Defaults to None (native sampling rate).
        denoising_enabled (bool, optional): Whether to apply denoising. Defaults to False.
        normalize (bool, optional): Whether to normalize audio to [-1, 1] peak amplitude.
            Defaults to False (F4 fix). Set False for energy/threshold calculations.
            Set True only for structure analysis where gain variation should be removed.
        **denoising_params: Additional parameters for maad.sound functions.

    Returns:
        tuple[np.ndarray, int]: A tuple containing the audio waveform and the sampling rate.
        
    Notes:
        F4 FIX: normalize defaults to False to preserve absolute amplitude.
        For LEQf, SPL, band energy, or any threshold-based calculation, 
        normalize MUST be False. If normalize=True, results are not comparable
        across files/devices.
    """
    # Handle config object if passed
    if config is not None and not isinstance(config, (int, float, type(None))):
        # Config object passed - extract parameters
        try:
            if hasattr(config, 'global_'):
                denoising_cfg = getattr(config.global_, 'denoising', None)
                if denoising_cfg:
                    denoising_enabled = getattr(denoising_cfg, 'enabled', False)
        except Exception:
            pass
    elif isinstance(config, int):
        # Legacy: config is actually sr
        sr = config
        config = None

    # F4 FIX: librosa.load has normalized=True by default for floating point
    # We explicitly control normalization here
    waveform, sample_rate = librosa.load(filepath, sr=sr, mono=True)
    
    # Apply peak normalization if requested (NOT recommended for energy metrics)
    if normalize:
        peak = np.max(np.abs(waveform))
        if peak > 0:
            waveform = waveform / peak

    if denoising_enabled:
        # F3 FIX: Use phase-preserving denoiser from core module
        # NOTE: Denoising changes spectral energy distribution.
        # For LEQ/SPL/threshold metrics, keep denoising.enabled=false.
        # Enable only for pitch/chroma analysis where noise reduction is justified.
        from tethys_system.core.denoise import denoise_audio_phase_preserving, DenoiseConfig
        
        # Build denoise config from config object if available
        den_cfg = DenoiseConfig(enabled=True)  # Default minimal config
        if config is not None and hasattr(config, 'global_'):
            denoising_cfg = getattr(config.global_, 'denoising', None)
            if denoising_cfg:
                den_cfg = DenoiseConfig(
                    enabled=True,
                    method=str(getattr(denoising_cfg, 'method', 'spectral_subtraction')),
                    n_fft=int(getattr(denoising_cfg, 'n_fft', 2048)),
                    hop_length=int(getattr(denoising_cfg, 'hop_length', 512)),
                    noise_duration_sec=float(getattr(denoising_cfg, 'noise_duration_sec', 0.5)),
                    prop_decrease=float(getattr(denoising_cfg, 'prop_decrease', 1.0)),
                    floor_db=float(getattr(denoising_cfg, 'floor_db', -80.0)),
                )
        
        waveform = denoise_audio_phase_preserving(waveform, sample_rate, den_cfg)

    return waveform, sample_rate
