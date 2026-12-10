import numpy as np
import pandas as pd
import librosa
from tethys_system.analyzer.base import BaseAnalyzer


class DissonanceAnalyzer(BaseAnalyzer):
    def run(self) -> pd.DataFrame:
        """
        Calculates the sensity of dissonance of an audio file based on Helmholtz's theory.
        
        Implementation logic:
        1. Obtain spectrogram using FFT.
        2. For each time frame, find significant frequency peaks {(f₁, A₁), (f₂, A₂), ..., (fₖ, Aₖ)}.
        3. Calculate the beat frequency for all pairs of frequencies: δᵢⱼ = |fᵢ - fⱼ|.
        4. Use the dissonance function: D(δᵢⱼ) = exp(-(δᵢⱼ - 33)² / (2 * σ²)).
        5. Calculate the weighted total dissonance: S_d(t) = Σ (Aᵢ * Aⱼ) * D(|fᵢ - fⱼ|).
        """
        print("Running Dissonance Analyzer...")
        
        try:
            waveform, sample_rate = self.get_audio(
                denoising_enabled=self.config.global_.denoising.enabled
            )
            
            # Get dissonance analyzer configuration (optional)
            dissonance_config = getattr(self.config.analyzer, 'dissonance', None)
            
            # FFT parameters (configurable, with original defaults)
            fft_params = getattr(dissonance_config, 'fft', None) if dissonance_config else None
            hop_length = getattr(fft_params, 'hop_length', 2048) if fft_params else 2048
            n_fft = getattr(fft_params, 'n_fft', 4096) if fft_params else 4096
            
            # Dissonance function parameters (configurable, with original defaults)
            dissonance_params = getattr(dissonance_config, 'dissonance_function', None) if dissonance_config else None
            sigma = getattr(dissonance_params, 'sigma', 15) if dissonance_params else 15
            peak_freq = getattr(dissonance_params, 'peak_frequency', 33) if dissonance_params else 33
            
            # Peak detection parameters (configurable, with original defaults)
            peak_params = getattr(dissonance_config, 'peak_detection', None) if dissonance_config else None
            threshold_ratio = getattr(peak_params, 'threshold_ratio', 0.1) if peak_params else 0.1
            delta_ratio = getattr(peak_params, 'delta_ratio', 0.5) if peak_params else 0.5
            pre_max = getattr(peak_params, 'pre_max', 10) if peak_params else 10
            post_max = getattr(peak_params, 'post_max', 10) if peak_params else 10
            pre_avg = getattr(peak_params, 'pre_avg', 10) if peak_params else 10
            post_avg = getattr(peak_params, 'post_avg', 10) if peak_params else 10
            wait = getattr(peak_params, 'wait', 5) if peak_params else 5
            
            # Output control (optional)
            analysis_params = getattr(dissonance_config, 'analysis', None) if dissonance_config else None
            include_time_series = getattr(analysis_params, 'include_time_series', False) if analysis_params else False
            include_statistics = getattr(analysis_params, 'include_statistics', True) if analysis_params else True
            normalize_output = getattr(analysis_params, 'normalize_output', True) if analysis_params else True
            
            # 1. FFT for spectrogram (original logic)
            stft = librosa.stft(waveform, n_fft=n_fft, hop_length=hop_length)
            
            # Get power spectrum, then take the square root to get amplitude spectrum (original logic)
            power_spectrum = np.abs(stft) ** 2
            magnitude_spectrum = np.sqrt(power_spectrum)  # Amplitude spectrum
            
            # Frequency axis (original logic)
            frequencies = librosa.fft_frequencies(sr=sample_rate, n_fft=n_fft)
            
            # 2. Dissonance function D(δ) = exp(-(δ - peak_freq)² / (2 * σ²)) (original logic, but configurable)
            def dissonance_function(delta_f):
                """
                Helmholtz dissonance function
                delta_f: beat frequency (Hz)
                """
                return np.exp(-(delta_f - peak_freq)**2 / (2 * sigma**2))
            
            # The peak picker must be able to resolve two partials that are
            # close enough to actually beat. librosa's peak_pick enforces a
            # separation of (pre_max + post_max) FFT bins, so the smallest beat
            # frequency it can ever report is that many bins wide. The Helmholtz
            # kernel peaks at peak_freq with width sigma and is numerically zero
            # beyond roughly peak_freq + 3*sigma; if the picker's floor exceeds
            # that reach, every surviving pair lands in the kernel's tail and
            # the metric degenerates into numerical residue that still
            # normalizes to a plausible-looking 0-1 column.
            bin_hz = sample_rate / n_fft
            min_separation_hz = (pre_max + post_max) * bin_hz
            kernel_reach_hz = peak_freq + 3.0 * sigma
            if min_separation_hz > kernel_reach_hz:
                raise ValueError(
                    f"Dissonance peak detection cannot resolve the roughness kernel: "
                    f"pre_max+post_max={pre_max + post_max} bins at {bin_hz:.2f} Hz/bin "
                    f"forces beat frequencies >= {min_separation_hz:.1f} Hz, but the kernel "
                    f"(peak_frequency={peak_freq} Hz, sigma={sigma}) is negligible beyond "
                    f"{kernel_reach_hz:.1f} Hz. Reduce peak_detection.pre_max/post_max to "
                    f"<= {max(1, int(kernel_reach_hz / bin_hz / 2))}."
                )

            # 3. Calculate dissonance S_d(t) for each time frame (original logic)
            dissonance_over_time = []
            
            for t_idx in range(magnitude_spectrum.shape[1]):
                frame_magnitudes = magnitude_spectrum[:, t_idx]
                
                # Find significant frequency peaks (original logic, using original peak detection method)
                # Use dynamic threshold: threshold_ratio of the max value
                max_magnitude = np.max(frame_magnitudes)
                if max_magnitude == 0:
                    dissonance_over_time.append(0.0)
                    continue
                
                threshold = max_magnitude * threshold_ratio
                
                # Use the original librosa.util.peak_pick method (original logic)
                peaks = librosa.util.peak_pick(
                    frame_magnitudes, 
                    pre_max=pre_max, post_max=post_max, 
                    pre_avg=pre_avg, post_avg=post_avg, 
                    delta=threshold * delta_ratio, 
                    wait=wait
                )
                
                if len(peaks) < 2:
                    # If less than 2 peaks, beat frequency cannot be calculated, dissonance is 0 (original logic)
                    dissonance_over_time.append(0.0)
                    continue
                
                # Get peak frequencies and corresponding amplitudes {(f₁, A₁), (f₂, A₂), ..., (fₖ, Aₖ)} (original logic)
                peak_freqs = frequencies[peaks]
                peak_amps = frame_magnitudes[peaks]
                
                # 4. Calculate weighted total dissonance S_d(t) = Σ (Aᵢ * Aⱼ) * D(|fᵢ - fⱼ|) (original logic)
                total_dissonance = 0.0
                
                # Iterate over all frequency pairs (i < j) (original logic)
                for i in range(len(peak_freqs)):
                    for j in range(i + 1, len(peak_freqs)):
                        # Calculate beat frequency δᵢⱼ = |fᵢ - fⱼ| (original logic)
                        beat_frequency = abs(peak_freqs[i] - peak_freqs[j])
                        
                        # Weight: product of amplitudes Aᵢ * Aⱼ (original logic)
                        weight = peak_amps[i] * peak_amps[j]
                        
                        # Dissonance contribution: weight * dissonance function (original logic)
                        dissonance_contrib = weight * dissonance_function(beat_frequency)
                        total_dissonance += dissonance_contrib
                
                dissonance_over_time.append(total_dissonance)
            
            # Convert to numpy array (original logic)
            dissonance_over_time = np.array(dissonance_over_time)
            
            # Optional normalization to [0, 1] range (original logic, but configurable)
            if normalize_output and np.max(dissonance_over_time) > 0:
                dissonance_over_time = dissonance_over_time / np.max(dissonance_over_time)
            
            # Build results (maintain original format, but optionally include additional info)
            results = {}
            
            if include_statistics:
                # Calculate mean dissonance (original logic)
                mean_dissonance = np.mean(dissonance_over_time)
                results['sensity_of_dissonance'] = [mean_dissonance]
            
            if include_time_series:
                results['dissonance_over_time'] = [dissonance_over_time.tolist()]
                # Time axis information
                time_axis = librosa.frames_to_time(np.arange(len(dissonance_over_time)), 
                                                 sr=sample_rate, hop_length=hop_length)
                results['dissonance_time_axis'] = [time_axis.tolist()]
            else:
                # Maintain original format
                results['dissonance_over_time'] = [dissonance_over_time.tolist()]
            
            return pd.DataFrame(results)
            
        except Exception as e:
            print(f"Error in dissonance analysis: {e}")
            # Return error result in original format
            return pd.DataFrame({
                'sensity_of_dissonance': [np.NaN],
                'dissonance_over_time': [[]]
            })
