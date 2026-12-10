import pandas as pd
import warnings
from tethys_system.analyzer.base import BaseAnalyzer

from maad import features, sound

# Suppress runtime warnings from maad and numpy
warnings.filterwarnings("ignore", category=RuntimeWarning, module="maad")
warnings.filterwarnings("ignore", category=RuntimeWarning, module="numpy")
# Every key AcousticAnalyzer reads from analyzer.acoustic. Kept next to the
# reads themselves so it cannot drift from them.
_ACOUSTIC_CONFIG_KEYS = {
    "enabled",
    "include_per_bin_indices",
    "temporal",
    "spectrogram",
    "frequency_limits",
    "mask",
    "r_compatible",
    "verbose",
}

warnings.filterwarnings("ignore", message="Mean of empty slice", module="maad")
warnings.filterwarnings("ignore", message="invalid value encountered in divide", module="maad")

class AcousticAnalyzer(BaseAnalyzer):
    def run(self):
        """
        Run the acoustic analysis.
        Calculates a suite of acoustic indices using the maad library.
        
        Returns:
            pd.DataFrame or tuple: 
            - If include_per_bin_indices is False: single DataFrame with scalar indices
            - If include_per_bin_indices is True: tuple (df_indices, df_indices_per_bin)
            
        Note:
            The maad library already provides LEQf, NDSI, AnthroEnergy, BioEnergy
            in all_spectral_alpha_indices output. No separate calibration needed.
        """
        print("Running Acoustic Analyzer...")

        denoising_enabled = False
        try:
            denoising_enabled = bool(self.config.global_.denoising.enabled)
        except Exception:
            denoising_enabled = False

        waveform, sample_rate = self.get_audio(
            denoising_enabled=denoising_enabled
        )

        # Get acoustic analyzer configuration with defaults based on examplecode
        acoustic_config = getattr(self.config.analyzer, 'acoustic', None)
        
        # Temporal indices parameters
        temporal_params = getattr(acoustic_config, 'temporal', None) if acoustic_config else None
        db_threshold = getattr(temporal_params, 'db_threshold', 3) if temporal_params else 3
        reject_duration = getattr(temporal_params, 'reject_duration', 0.01) if temporal_params else 0.01
        
        # Spectrogram parameters - matching examplecode values
        spectrogram_params = getattr(acoustic_config, 'spectrogram', None) if acoustic_config else None
        window_type = getattr(spectrogram_params, 'window', 'hann') if spectrogram_params else 'hann'
        nperseg = getattr(spectrogram_params, 'nperseg', 1024) if spectrogram_params else 1024
        noverlap_ratio = getattr(spectrogram_params, 'noverlap_ratio', 0.5) if spectrogram_params else 0.5
        noverlap = int(nperseg * noverlap_ratio)
        
        # Frequency limits - based on examplecode values
        freq_params = getattr(acoustic_config, 'frequency_limits', None) if acoustic_config else None

        # A misspelled key here is silent and consequential: frequency_limits
        # maps onto maad's flim_antroPh / flim_bioPh, so writing
        # "frequency_limit" fell back to different bands and flipped the sign of
        # NDSI with no error. Reject keys nothing reads instead. (A section that
        # simply omits optional keys is fine -- the documented defaults apply.)
        if acoustic_config is not None:
            unknown = {
                k for k in acoustic_config.keys() if not k.startswith("_")
            } - _ACOUSTIC_CONFIG_KEYS
            if unknown:
                raise ValueError(
                    f"[config] Unknown key(s) in analyzer.acoustic: {sorted(unknown)}. "
                    f"Recognized keys: {sorted(_ACOUSTIC_CONFIG_KEYS)}"
                )

        if freq_params:
            flim_low = getattr(freq_params, 'low', [0, 1500])
            flim_mid = getattr(freq_params, 'mid', [1500, 8000])
            flim_hi = getattr(freq_params, 'high', [8000, 20000])
        else:
            # No analyzer.acoustic section at all: library defaults.
            flim_low = [0, 1500]
            flim_mid = [1500, 8000]
            flim_hi = [8000, 20000]
        
        # Mask parameters - based on examplecode values  
        mask_params = getattr(acoustic_config, 'mask', None) if acoustic_config else None
        mask_param1 = getattr(mask_params, 'param1', 6) if mask_params else 6
        mask_param2 = getattr(mask_params, 'param2', 0.5) if mask_params else 0.5
        
        # R compatibility mode
        r_compatible = getattr(acoustic_config, 'r_compatible', 'soundecology') if acoustic_config else 'soundecology'
        
        # Output control
        include_per_bin = getattr(acoustic_config, 'include_per_bin_indices', True) if acoustic_config else True
        verbose_output = getattr(acoustic_config, 'verbose', False) if acoustic_config else False

        # 1. Temporal alpha indices
        temporal_indices = features.all_temporal_alpha_indices(
            s=waveform,
            fs=sample_rate,
            gain=self.config.global_.gain,
            vadc=self.config.global_.vadc,
            sensibility=self.config.global_.sensitivity,
            dB_threshold=db_threshold,
            rejectDuration=reject_duration,
            verbose=verbose_output,
            display=False
        )

        # 2. Spectral alpha indices
        # Note: maad already computes LEQf, NDSI, AnthroEnergy, BioEnergy
        Sxx_power, tn, fn, ext = sound.spectrogram(
            x=waveform,
            fs=sample_rate,
            window=window_type,
            nperseg=nperseg,
            noverlap=noverlap,
            verbose=verbose_output,
            display=False
        )
        
        # Get spectral indices and spectral indices per frequency bin
        spectral_indices, spectral_indices_per_bin = features.all_spectral_alpha_indices(
            Sxx_power=Sxx_power,
            tn=tn,
            fn=fn,
            flim_low=flim_low,
            flim_mid=flim_mid,
            flim_hi=flim_hi,
            gain=self.config.global_.gain,
            sensitivity=self.config.global_.sensitivity,
            vadc=self.config.global_.vadc,
            verbose=verbose_output,
            R_compatible=r_compatible,
            mask_param1=mask_param1,
            mask_param2=mask_param2,
            display=False
        )

        # Combine scalar results
        # Note: spectral_indices already includes LEQf, NDSI, AnthroEnergy, BioEnergy from maad
        df_indices = pd.concat([temporal_indices, spectral_indices], axis=1)
        
        if include_per_bin:
            # df_indices_per_bin is already in the correct format
            df_indices_per_bin = spectral_indices_per_bin
            return df_indices, df_indices_per_bin
        else:
            # Only return scalar indices
            return df_indices

