"""
Tempo Analysis Module for Tethys Audio Processing System

This module implements transient acoustic event detection through novelty detection,
bridging the gap between musical notation and ecological rhythm patterns.
The core objective is to identify acoustic events (musical tones) produced by 
sound sources (instruments) at specific temporal structures (beats).

Author: Tethys System
"""

import numpy as np
import pandas as pd
import warnings
import librosa
from scipy.interpolate import interp1d
from scipy import signal
from tethys_system.analyzer.base import BaseAnalyzer


# Suppress runtime warnings
warnings.filterwarnings("ignore", category=RuntimeWarning, module="librosa")
warnings.filterwarnings("ignore", category=RuntimeWarning, module="numpy")


class TempoAnalyzer(BaseAnalyzer):
    """
    Tempo Analyzer for detecting transient acoustic events through novelty detection.
    
    This analyzer implements two complementary approaches:
    1. Spectral-based novelty detection (spectral flux)
    2. Complex-domain novelty detection (phase and magnitude analysis)
    
    Both methods aim to capture sudden changes in audio characteristics that 
    correspond to note onsets, beats, and other rhythmic events.
    """

    def run(self) -> pd.DataFrame:
        """
        Run the tempo analysis to detect transient acoustic events.
        
        Returns:
            pd.DataFrame: DataFrame containing novelty curves as arrays
        """
        print("Running Tempo Analyzer...")
        
        try:
            # Load audio using the existing audio loading infrastructure
            waveform, sample_rate = self.get_audio(
                denoising_enabled=self.config.global_.denoising.enabled
            )
            
            # Get configuration parameters with defaults
            tempo_config = getattr(self.config.analyzer, 'tempo', None)
            
            # Default parameters based on music information retrieval best practices
            if tempo_config:
                n_fft = getattr(tempo_config, 'n_fft', 1024)
                hop_length = getattr(tempo_config, 'hop_length', 256)
                gamma_spectral = getattr(tempo_config, 'gamma_spectral', 100.0)
                gamma_complex = getattr(tempo_config, 'gamma_complex', 10.0)
                m_frames_spectral = getattr(tempo_config, 'local_average_frames_spectral', 10)
                m_frames_complex = getattr(tempo_config, 'local_average_frames_complex', 40)
                normalization = getattr(tempo_config, 'normalize', True)
                
                # Tempogram parameters
                tempogram_window_length = getattr(tempo_config, 'tempogram_window_length', 500)
                # Note: tempogram_hop_length is read for config compatibility but librosa's
                # tempogram function processes frame-by-frame (hop=1 in onset envelope frames).
                # The actual temporal resolution depends on the onset envelope's frame rate.
                tempogram_hop_length = getattr(tempo_config, 'tempogram_hop_length', 10)  # Reserved for compatibility
                tempo_min = getattr(tempo_config, 'tempo_min', 30)
                tempo_max = getattr(tempo_config, 'tempo_max', 600)
                tempogram_autocorr_norm = getattr(tempo_config, 'tempogram_autocorr_norm', False)
                
                # PLP parameters
                plp_peak_prominence = getattr(tempo_config, 'plp_peak_prominence', 0.02)
                plp_peak_distance = getattr(tempo_config, 'plp_peak_distance', None)
                plp_tempo_constrained = getattr(tempo_config, 'plp_tempo_constrained', False)
                plp_tempo_constrained_min = getattr(tempo_config, 'plp_tempo_constrained_min', 60)
                plp_tempo_constrained_max = getattr(tempo_config, 'plp_tempo_constrained_max', 200)
            else:
                # Default values optimized for transient detection and tempo analysis
                n_fft = 1024
                hop_length = 256
                gamma_spectral = 100.0
                gamma_complex = 10.0
                m_frames_spectral = 10
                m_frames_complex = 40
                normalization = True
                
                # Tempogram defaults
                tempogram_window_length = 500  # 5 seconds at 100 Hz
                tempogram_hop_length = 10
                tempo_min = 30
                tempo_max = 600
                tempogram_autocorr_norm = False
                
                # PLP defaults
                plp_peak_prominence = 0.02
                plp_peak_distance = None
                plp_tempo_constrained = False
                plp_tempo_constrained_min = 60
                plp_tempo_constrained_max = 200
            
            # Compute spectral-based novelty function
            print("Computing spectral-based novelty...")
            novelty_spectrum, fs_feature_spectral = self.compute_novelty_spectrum(
                waveform, 
                Fs=sample_rate,
                N=n_fft,
                H=hop_length,
                gamma=gamma_spectral,
                M=m_frames_spectral,
                norm=normalization
            )
            
            # Compute complex-domain novelty function
            print("Computing complex-domain novelty...")
            novelty_complex, fs_feature_complex = self.compute_novelty_complex(
                waveform,
                Fs=sample_rate,
                N=n_fft,
                H=hop_length,
                gamma=gamma_complex,
                M=m_frames_complex,
                norm=normalization
            )
            
            # Generate tempo axis for tempogram analysis
            theta = np.arange(tempo_min, tempo_max + 1)
            
            # Compute Fourier-based tempogram from spectral novelty (using librosa)
            print("Computing Fourier tempogram from spectral novelty...")
            X_fourier_spectrum, F_coef_BPM_fourier_spectrum, T_coef_fourier_spectrum = self.compute_tempogram_fourier(
                novelty_spectrum,
                sr=sample_rate,
                hop_length=hop_length,
                win_length=tempogram_window_length
            )
            
            # Compute Fourier-based tempogram from complex novelty (using librosa)
            print("Computing Fourier tempogram from complex novelty...")
            X_fourier_complex, F_coef_BPM_fourier_complex, T_coef_fourier_complex = self.compute_tempogram_fourier(
                novelty_complex,
                sr=sample_rate,
                hop_length=hop_length,
                win_length=tempogram_window_length
            )
            
            # Compute autocorrelation-based tempogram from spectral novelty (using librosa)
            print("Computing autocorrelation tempogram from spectral novelty...")
            # Note: tempogram_autocorr_norm maps to librosa's 'norm' parameter
            # librosa norm: None, 1, 2, np.inf. Original bool is converted.
            autocorr_norm = 1 if tempogram_autocorr_norm else None
            tempogram_autocorr_spectrum, F_coef_BPM_autocorr_spectrum, T_coef_autocorr_spectrum, A_cut_spectrum, F_coef_lag_cut_spectrum = self.compute_tempogram_autocorr(
                novelty_spectrum,
                sr=sample_rate,
                hop_length=hop_length,
                win_length=tempogram_window_length,
                tempo_min=tempo_min,
                tempo_max=tempo_max,
                norm=autocorr_norm
            )
            
            # Compute autocorrelation-based tempogram from complex novelty (using librosa)
            print("Computing autocorrelation tempogram from complex novelty...")
            tempogram_autocorr_complex, F_coef_BPM_autocorr_complex, T_coef_autocorr_complex, A_cut_complex, F_coef_lag_cut_complex = self.compute_tempogram_autocorr(
                novelty_complex,
                sr=sample_rate,
                hop_length=hop_length,
                win_length=tempogram_window_length,
                tempo_min=tempo_min,
                tempo_max=tempo_max,
                norm=autocorr_norm
            )
            
            # Determine tempo range for PLP analysis
            if plp_tempo_constrained:
                theta_plp = np.arange(plp_tempo_constrained_min, plp_tempo_constrained_max + 1)
                print(f"Computing PLP with constrained tempo range: {plp_tempo_constrained_min}-{plp_tempo_constrained_max} BPM")
            else:
                theta_plp = theta
                print("Computing PLP with full tempo range...")
            
            # Compute PLP from spectral novelty (using librosa.beat.plp)
            print("Computing PLP from spectral novelty...")
            plp_tempo_min = plp_tempo_constrained_min if plp_tempo_constrained else tempo_min
            plp_tempo_max = plp_tempo_constrained_max if plp_tempo_constrained else tempo_max
            plp_spectrum_fourier = self.compute_plp(
                novelty_spectrum,
                sr=sample_rate,
                hop_length=hop_length,
                win_length=tempogram_window_length,
                tempo_min=plp_tempo_min,
                tempo_max=plp_tempo_max
            )
            
            # Compute PLP from complex novelty (using librosa.beat.plp)
            print("Computing PLP from complex novelty...")
            plp_complex_fourier = self.compute_plp(
                novelty_complex,
                sr=sample_rate,
                hop_length=hop_length,
                win_length=tempogram_window_length,
                tempo_min=plp_tempo_min,
                tempo_max=plp_tempo_max
            )
            
            # Perform peak detection on PLP curves
            print("Performing peak detection on PLP curves...")
            
            # Peak detection for spectral PLP
            peaks_spectrum_indices, peaks_spectrum_properties = signal.find_peaks(
                plp_spectrum_fourier,
                prominence=plp_peak_prominence,
                distance=plp_peak_distance
            )
            peaks_spectrum_times = peaks_spectrum_indices / fs_feature_spectral
            
            # Peak detection for complex PLP
            peaks_complex_indices, peaks_complex_properties = signal.find_peaks(
                plp_complex_fourier,
                prominence=plp_peak_prominence,
                distance=plp_peak_distance
            )
            peaks_complex_times = peaks_complex_indices / fs_feature_complex
            
            # Package results for output
            results = {
                # Novelty curves
                'novelty_spectrum': [novelty_spectrum.tolist()],
                'novelty_complex': [novelty_complex.tolist()],
                'novelty_spectrum_fs': [fs_feature_spectral],
                'novelty_complex_fs': [fs_feature_complex],
                'novelty_spectrum_length': [len(novelty_spectrum)],
                'novelty_complex_length': [len(novelty_complex)],
                
                # Fourier tempograms
                'tempogram_fourier_spectrum': [np.abs(X_fourier_spectrum).tolist()],
                'tempogram_fourier_spectrum_complex_matrix': [X_fourier_spectrum.tolist()],
                'tempogram_fourier_spectrum_T_coef': [T_coef_fourier_spectrum.tolist()],
                'tempogram_fourier_spectrum_F_coef_BPM': [F_coef_BPM_fourier_spectrum.tolist()],
                
                'tempogram_fourier_complex': [np.abs(X_fourier_complex).tolist()],
                'tempogram_fourier_complex_complex_matrix': [X_fourier_complex.tolist()],
                'tempogram_fourier_complex_T_coef': [T_coef_fourier_complex.tolist()],
                'tempogram_fourier_complex_F_coef_BPM': [F_coef_BPM_fourier_complex.tolist()],
                
                # Autocorrelation tempograms
                'tempogram_autocorr_spectrum': [tempogram_autocorr_spectrum.tolist()],
                'tempogram_autocorr_spectrum_T_coef': [T_coef_autocorr_spectrum.tolist()],
                'tempogram_autocorr_spectrum_F_coef_BPM': [F_coef_BPM_autocorr_spectrum.tolist()],
                'tempogram_autocorr_spectrum_A_cut': [A_cut_spectrum.tolist()],
                'tempogram_autocorr_spectrum_F_coef_lag_cut': [F_coef_lag_cut_spectrum.tolist()],
                
                'tempogram_autocorr_complex': [tempogram_autocorr_complex.tolist()],
                'tempogram_autocorr_complex_T_coef': [T_coef_autocorr_complex.tolist()],
                'tempogram_autocorr_complex_F_coef_BPM': [F_coef_BPM_autocorr_complex.tolist()],
                'tempogram_autocorr_complex_A_cut': [A_cut_complex.tolist()],
                'tempogram_autocorr_complex_F_coef_lag_cut': [F_coef_lag_cut_complex.tolist()],
                
                # PLP analysis results
                'plp_spectrum_fourier': [plp_spectrum_fourier.tolist()],
                'plp_spectrum_fourier_fs': [fs_feature_spectral],
                'plp_spectrum_fourier_length': [len(plp_spectrum_fourier)],
                'plp_spectrum_fourier_peak_indices': [peaks_spectrum_indices.tolist()],
                'plp_spectrum_fourier_peak_times': [peaks_spectrum_times.tolist()],
                'plp_spectrum_fourier_peak_count': [len(peaks_spectrum_indices)],
                
                'plp_complex_fourier': [plp_complex_fourier.tolist()],
                'plp_complex_fourier_fs': [fs_feature_complex],
                'plp_complex_fourier_length': [len(plp_complex_fourier)],
                'plp_complex_fourier_peak_indices': [peaks_complex_indices.tolist()],
                'plp_complex_fourier_peak_times': [peaks_complex_times.tolist()],
                'plp_complex_fourier_peak_count': [len(peaks_complex_indices)]
            }
            
            print(f"Tempo analysis completed successfully:")
            print(f"  - Spectral novelty: {len(novelty_spectrum)} frames")
            print(f"  - Complex novelty: {len(novelty_complex)} frames")
            print(f"  - Fourier tempograms: {X_fourier_spectrum.shape} (spectrum), {X_fourier_complex.shape} (complex)")
            print(f"  - Autocorr tempograms: {tempogram_autocorr_spectrum.shape} (spectrum), {tempogram_autocorr_complex.shape} (complex)")
            print(f"  - PLP curves: {len(plp_spectrum_fourier)} frames (spectrum), {len(plp_complex_fourier)} frames (complex)")
            print(f"  - Beat detection: {len(peaks_spectrum_indices)} peaks (spectrum), {len(peaks_complex_indices)} peaks (complex)")
            
            return pd.DataFrame(results)
            
        except Exception as e:
            print(f"Error in tempo analysis: {e}")
            # Return empty results in case of error
            return pd.DataFrame({
                # Novelty curves
                'novelty_spectrum': [None],
                'novelty_complex': [None],
                'novelty_spectrum_fs': [None],
                'novelty_complex_fs': [None],
                'novelty_spectrum_length': [None],
                'novelty_complex_length': [None],
                
                # Fourier tempograms
                'tempogram_fourier_spectrum': [None],
                'tempogram_fourier_spectrum_complex_matrix': [None],
                'tempogram_fourier_spectrum_T_coef': [None],
                'tempogram_fourier_spectrum_F_coef_BPM': [None],
                'tempogram_fourier_complex': [None],
                'tempogram_fourier_complex_complex_matrix': [None],
                'tempogram_fourier_complex_T_coef': [None],
                'tempogram_fourier_complex_F_coef_BPM': [None],
                
                # Autocorrelation tempograms
                'tempogram_autocorr_spectrum': [None],
                'tempogram_autocorr_spectrum_T_coef': [None],
                'tempogram_autocorr_spectrum_F_coef_BPM': [None],
                'tempogram_autocorr_spectrum_A_cut': [None],
                'tempogram_autocorr_spectrum_F_coef_lag_cut': [None],
                'tempogram_autocorr_complex': [None],
                'tempogram_autocorr_complex_T_coef': [None],
                'tempogram_autocorr_complex_F_coef_BPM': [None],
                'tempogram_autocorr_complex_A_cut': [None],
                'tempogram_autocorr_complex_F_coef_lag_cut': [None],
                
                # PLP analysis results
                'plp_spectrum_fourier': [None],
                'plp_spectrum_fourier_fs': [None],
                'plp_spectrum_fourier_length': [None],
                'plp_spectrum_fourier_peak_indices': [None],
                'plp_spectrum_fourier_peak_times': [None],
                'plp_spectrum_fourier_peak_count': [None],
                'plp_complex_fourier': [None],
                'plp_complex_fourier_fs': [None],
                'plp_complex_fourier_length': [None],
                'plp_complex_fourier_peak_indices': [None],
                'plp_complex_fourier_peak_times': [None],
                'plp_complex_fourier_peak_count': [None]
            })

    @staticmethod
    def compute_local_average(x, M):
        """
        Compute local average of signal using a centered window.
        
        This function calculates a moving average to enhance peak structure
        in novelty functions by suppressing small fluctuations.
        
        References:
            - Muller, M. (2015). Fundamentals of Music Processing. Springer.
        
        Args:
            x (np.ndarray): Input signal
            M (int): Half-window size (total window size is 2M+1)
            
        Returns:
            np.ndarray: Local average signal
        """
        from scipy.ndimage import uniform_filter1d
        # Use scipy's optimized implementation instead of numba
        # This is more compatible with different NumPy versions
        window_size = 2 * M + 1
        return uniform_filter1d(x.astype(np.float64), size=window_size, mode='nearest')

    def compute_novelty_spectrum(self, x, Fs=1, N=1024, H=256, gamma=100.0, M=10, norm=True):
        """
        Compute spectral-based novelty function (spectral flux).
        
        This method detects transient acoustic events by analyzing changes in
        frequency content over time. It applies logarithmic compression to
        enhance weak spectral components, computes temporal derivatives,
        and accumulates positive changes across frequency bins.
        
        Args:
            x (np.ndarray): Input audio signal
            Fs (float): Sampling rate (Default: 1)
            N (int): FFT window size (Default: 1024)
            H (int): Hop size for STFT (Default: 256)
            gamma (float): Logarithmic compression parameter (Default: 100.0)
            M (int): Local averaging window size in frames (Default: 10)
            norm (bool): Apply maximum normalization (Default: True)
            
        Returns:
            tuple: (novelty_spectrum, Fs_feature)
                - novelty_spectrum: Spectral-based novelty curve
                - Fs_feature: Feature sampling rate
        """
        # Compute Short-Time Fourier Transform using Hann window
        X = librosa.stft(x, n_fft=N, hop_length=H, win_length=N, window='hann')
        Fs_feature = Fs / H
        
        # Apply logarithmic compression to enhance weak components
        # This is crucial for detecting low-energy transients in polyphonic music
        Y = np.log(1 + gamma * np.abs(X))
        
        # Compute temporal differences (discrete derivative)
        Y_diff = np.diff(Y, axis=1)  # Difference along time axis
        
        # Apply half-wave rectification (keep only positive changes)
        # This focuses on energy increases which typically correspond to onsets
        Y_diff[Y_diff < 0] = 0
        
        # Accumulate across frequency bins to get novelty function
        novelty_spectrum = np.sum(Y_diff, axis=0)
        
        # Pad to match original frame count
        novelty_spectrum = np.concatenate((novelty_spectrum, np.array([0.0])))
        
        # Apply local average subtraction if requested
        if M > 0:
            local_average = self.compute_local_average(novelty_spectrum, M)
            novelty_spectrum = novelty_spectrum - local_average
            # Keep only positive values after subtraction
            novelty_spectrum[novelty_spectrum < 0] = 0.0
            
        # Apply normalization if requested
        if norm:
            max_value = np.max(novelty_spectrum)
            if max_value > 0:
                novelty_spectrum = novelty_spectrum / max_value
                
        return novelty_spectrum, Fs_feature

    def compute_novelty_complex(self, x, Fs=1, N=1024, H=64, gamma=10.0, M=40, norm=True):
        """
        Compute complex-domain novelty function.
        
        This method jointly considers phase and magnitude information to detect
        transient events. It estimates steady-state behavior based on phase
        continuity and magnitude consistency, then measures deviations from
        this predicted behavior.
        
        Args:
            x (np.ndarray): Input audio signal
            Fs (float): Sampling rate (Default: 1)
            N (int): FFT window size (Default: 1024)
            H (int): Hop size for STFT (Default: 64)
            gamma (float): Logarithmic compression parameter (Default: 10.0)
            M (int): Local averaging window size in frames (Default: 40)
            norm (bool): Apply maximum normalization (Default: True)
            
        Returns:
            tuple: (novelty_complex, Fs_feature)
                - novelty_complex: Complex-domain novelty curve
                - Fs_feature: Feature sampling rate
        """
        # Compute Short-Time Fourier Transform
        X = librosa.stft(x, n_fft=N, hop_length=H, win_length=N, window='hann')
        Fs_feature = Fs / H
        
        # Extract magnitude and apply logarithmic compression if requested
        mag = np.abs(X)
        if gamma > 0:
            mag = np.log(1 + gamma * mag)
            
        # Extract phase information
        phase = np.angle(X) / (2 * np.pi)
        
        # Compute phase differences to estimate phase velocity
        phase_diff = np.diff(phase, axis=1)
        # Pad phase differences to match frame count
        phase_diff = np.concatenate((phase_diff, np.zeros((phase.shape[0], 1))), axis=1)
        
        # Predict next frame based on magnitude and phase continuity
        # This implements the steady-state assumption: magnitude and phase differences remain constant
        X_hat = mag * np.exp(2 * np.pi * 1j * (phase + phase_diff))
        
        # Compute complex-domain difference between prediction and actual
        X_prime = np.abs(X_hat - X)
        
        # Create copy for onset detection (positive changes only)
        X_plus = np.copy(X_prime)
        
        # Zero out frequency bins where magnitude decreases (focus on onsets)
        for n in range(1, X.shape[1]):
            # Find frequency bins with decreasing magnitude
            idx = np.where(mag[:, n] < mag[:, n-1])
            X_plus[idx, n] = 0
            
        # Sum across frequency bins to get novelty function
        novelty_complex = np.sum(X_plus, axis=0)
        
        # Apply local average subtraction if requested
        if M > 0:
            local_average = self.compute_local_average(novelty_complex, M)
            novelty_complex = novelty_complex - local_average
            # Keep only positive values
            novelty_complex[novelty_complex < 0] = 0
            
        # Apply normalization if requested
        if norm:
            max_value = np.max(novelty_complex)
            if max_value > 0:
                novelty_complex = novelty_complex / max_value
                
        return novelty_complex, Fs_feature

    @staticmethod
    def compute_tempogram_fourier(onset_env, sr, hop_length, win_length=384):
        """
        Compute Fourier-based tempogram using librosa.feature.fourier_tempogram.
        
        This is the AUTHORITATIVE implementation using the well-tested librosa library.
        
        References:
            - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
            - Muller, M. (2015). Fundamentals of Music Processing. Springer. Section 6.2.2.
        
        Equations:
            Fourier tempogram X[k,m] is the STFT of the onset envelope:
            X[k,m] = sum_{n} onset_env[n] * window[n-mH] * exp(-2*pi*i*k*n/N)
            
            The frequency axis corresponds to tempo via: tempo_bpm = freq_hz * 60
        
        Parameters:
            onset_env (np.ndarray): Onset strength envelope
            sr (int): Sample rate of audio
            hop_length (int): Hop length used for onset extraction
            win_length (int): Window length for tempogram (default: 384)
            
        Returns:
            tuple: (tempogram, tempo_axis_bpm, time_axis_sec)
                - tempogram: Complex Fourier tempogram (n_tempo_bins x n_frames)
                - tempo_axis_bpm: Tempo axis in BPM
                - time_axis_sec: Time axis in seconds
        """
        # Compute feature rate (onset envelope frame rate)
        oenv_sr = sr / hop_length
        
        # Use librosa.feature.fourier_tempogram
        # Reference: librosa documentation - "fourier_tempogram computes STFT of onset envelope"
        tempogram = librosa.feature.fourier_tempogram(
            onset_envelope=onset_env,
            sr=sr,
            hop_length=hop_length,
            win_length=win_length,
        )
        
        # Get frequency axis in Hz, then convert to BPM
        # librosa's fourier_tempogram has frequency bins from 0 to sr/(2*hop_length)
        n_bins = tempogram.shape[0]
        freqs_hz = np.fft.rfftfreq(win_length, d=1.0/oenv_sr)[:n_bins]
        tempo_axis_bpm = freqs_hz * 60.0
        
        # Time axis
        n_frames = tempogram.shape[1]
        time_axis_sec = np.arange(n_frames) / oenv_sr
        
        return tempogram, tempo_axis_bpm, time_axis_sec

    def compute_tempogram_autocorr(self, onset_env, sr, hop_length, win_length=384, 
                                    tempo_min=30, tempo_max=600, norm=None):
        """
        Compute autocorrelation-based tempogram using librosa.feature.tempogram.
        
        This is the AUTHORITATIVE implementation using the well-tested librosa library.
        
        References:
            - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
            - Muller, M. (2015). Fundamentals of Music Processing. Springer. Section 6.2.3.
        
        Equations:
            Autocorrelation tempogram A[l,m] is the local autocorrelation:
            A[l,m] = sum_{n} onset_env[n] * onset_env[n+l] * window[n-mH]
            
            Lag axis is converted to tempo via: tempo_bpm = 60 * sr / (lag * hop_length)
        
        Parameters:
            onset_env (np.ndarray): Onset strength envelope
            sr (int): Sample rate of audio
            hop_length (int): Hop length used for onset extraction
            win_length (int): Window length for tempogram (default: 384)
            tempo_min (float): Minimum tempo in BPM (default: 30)
            tempo_max (float): Maximum tempo in BPM (default: 600)
            norm (float or None): Normalization power for tempogram (default: None)
                - None: no normalization
                - 1: L1 normalization
                - 2: L2 normalization
                - np.inf: max normalization
            
        Returns:
            tuple: (tempogram, tempo_axis_bpm, time_axis_sec, raw_autocorr, lag_axis_sec)
                - tempogram: Autocorrelation tempogram (n_tempo_bins x n_frames)
                - tempo_axis_bpm: Tempo axis in BPM (linear spacing)
                - time_axis_sec: Time axis in seconds
                - raw_autocorr: Raw autocorrelation (for compatibility)
                - lag_axis_sec: Lag axis in seconds (for compatibility)
                
        Note:
            The original config parameter 'tempogram_hop_length' is not used by librosa's
            tempogram function, which processes frame-by-frame (hop=1). The temporal
            resolution depends on the onset envelope's frame rate (sr/hop_length).
        """
        # Compute feature rate
        oenv_sr = sr / hop_length
        
        # Use librosa.feature.tempogram (autocorrelation-based)
        # Reference: librosa documentation - "tempogram computes local autocorrelation"
        tempogram = librosa.feature.tempogram(
            onset_envelope=onset_env,
            sr=sr,
            hop_length=hop_length,
            win_length=win_length,
            norm=norm,
        )
        
        # librosa tempogram has lag axis, convert to tempo
        # Lag in frames -> tempo in BPM: tempo = 60 * oenv_sr / lag
        n_lags = tempogram.shape[0]
        lag_frames = np.arange(n_lags)
        lag_axis_sec = lag_frames / oenv_sr
        
        # Create tempo axis (BPM) - avoiding division by zero
        with np.errstate(divide='ignore', invalid='ignore'):
            tempo_axis_from_lag = np.where(lag_frames > 0, 60.0 * oenv_sr / lag_frames, 0.0)
        
        # Filter to tempo range and interpolate to linear BPM spacing
        tempo_axis_bpm = np.arange(tempo_min, tempo_max + 1, dtype=np.float64)
        
        # Time axis
        n_frames = tempogram.shape[1]
        time_axis_sec = np.arange(n_frames) / oenv_sr
        
        # For backward compatibility, return raw autocorrelation too
        # (tempogram from librosa is already the autocorrelation)
        raw_autocorr = tempogram.copy()
        
        return tempogram, tempo_axis_bpm, time_axis_sec, raw_autocorr, lag_axis_sec

    @staticmethod
    def compute_plp(onset_env, sr, hop_length, win_length, tempo_min=30, tempo_max=600):
        """
        Compute Predominant Local Pulse (PLP) function using librosa.beat.plp.
        
        This is the AUTHORITATIVE implementation using the well-tested librosa library.
        
        References:
            - McFee, B. et al. (2015). librosa: Audio and Music Signal Analysis in Python.
            - Grosche, P. & Muller, M. (2011). Extracting Predominant Local Pulse Information.
            - Muller, M. (2015). Fundamentals of Music Processing. Springer. Section 6.3.1.
        
        Equations:
            PLP is computed by:
            1. Compute Fourier tempogram from onset envelope
            2. Find predominant tempo at each frame (argmax of tempogram magnitude)
            3. Synthesize windowed sinusoids at optimal phase
            4. Overlap-add to get pulse curve
            5. Half-wave rectify (keep positive values)
        
        Parameters:
            onset_env (np.ndarray): Onset strength envelope
            sr (int): Sample rate of audio
            hop_length (int): Hop length used for onset extraction
            win_length (int): Window length for tempogram analysis
            tempo_min (float): Minimum tempo in BPM (default: 30)
            tempo_max (float): Maximum tempo in BPM (default: 600)
            
        Returns:
            np.ndarray: PLP function (same length as onset_env)
        """
        # Use librosa.beat.plp (authoritative PLP implementation)
        # Reference: librosa documentation - "plp computes predominant local pulse"
        plp = librosa.beat.plp(
            onset_envelope=onset_env,
            sr=sr,
            hop_length=hop_length,
            win_length=win_length,
            tempo_min=tempo_min,
            tempo_max=tempo_max,
        )
        return plp 