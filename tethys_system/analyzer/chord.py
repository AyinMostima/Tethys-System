import pandas as pd
import numpy as np
import librosa
from collections import Counter
from scipy.stats import entropy as scipy_entropy
from scipy.linalg import circulant
from scipy.signal import butter, filtfilt, medfilt2d
from scipy.ndimage import grey_closing
from tethys_system.analyzer.base import BaseAnalyzer

from tethys_system.analyzer.fourier_balance import FourierBalanceAnalyzer

# Constants and helper functions from the original script
CHROMA_LABELS = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
CHORD_LABELS = CHROMA_LABELS + [s + 'm' for s in CHROMA_LABELS]

# Mapping for pitch class parsing (C=0, C#=1, ..., B=11)
_PC_MAP = {name: idx for idx, name in enumerate(CHROMA_LABELS)}


def parse_chord_label(label: str):
    """
    Parse a chord label into root pitch class (0-11) and quality.
    
    References:
      - Harte et al. (2005) "Symbolic Representation of Musical Chords"
      - Standard chord notation: root note + quality suffix
    
    Mathematical mapping:
      root_pc = index(root_name) where C=0, C#=1, D=2, ..., B=11
      quality = "major" | "minor" | "other"
    
    Parameters:
      label: Chord label string, e.g. "C", "Am", "F#m", "G"
    
    Returns:
      (root_pc, quality): Tuple of (int 0-11, str)
    """
    if not label:
        return (None, "other")
    
    # Check if minor chord (ends with 'm' but not just 'm')
    if label.endswith('m') and len(label) > 1:
        root_name = label[:-1]
        quality = "minor"
    else:
        root_name = label
        quality = "major"
    
    root_pc = _PC_MAP.get(root_name, None)
    if root_pc is None:
        return (None, "other")
    
    return (root_pc, quality)


def generate_chord_templates(a=0.6, nonchord=False):
    """
    Generates chord templates with harmonic decay per Oudre et al. (2009).
    
    Standard parameters updated Jan 2026:
    - a=0.6 (was 0.9): Faster decay to reduce spectral noise.
    - harmonics: Excludes 7th harmonic (minor 7th) to prevent Maj/Dom7 confusion.
    
    References:
      - Oudre et al. (2009): "Template-based chord recognition..."
      - M{\"u}ller (2015): FMP, p. 248.
    """
    
    def create_harmonic_template(a_val):
        """Creates a harmonic template for a base note (e.g., C)."""
        th = np.zeros(12)
        # Harmonics based on C: 
        # H1(C,0), H2(C,0), H3(G,7), H4(C,0), H5(E,4), H6(G,7)
        # 7th harmonic (Bb, 10) is EXCLUDED to ensure clean Triad templates.
        harmonics = [0, 0, 7, 0, 4, 7] 
        # Energy decay exponents for each harmonic (0-based index)
        decay_exponents = [0, 1, 2, 3, 4, 5]
        
        # Add energy for root note
        th[0] += a_val ** 0
        
        # Add energy for other harmonics
        for i in range(1, len(harmonics)):
            pitch = harmonics[i]
            exp = decay_exponents[i]
            th[pitch % 12] += a_val ** exp
        return th

    def create_chord_template(base_chroma, mode='major', a_val=0.6):
        """Creates a full chord template by combining harmonic templates of its constituent notes."""
        chord_th = np.zeros(12)
        harmonic_template = create_harmonic_template(a_val)
        
        # Root note
        chord_th += np.roll(harmonic_template, base_chroma)
        
        # Third
        if mode == 'major':
            third = (base_chroma + 4) % 12
        elif mode == 'minor':
            third = (base_chroma + 3) % 12
        else:
            raise ValueError(f"Unknown mode: {mode}")
        chord_th += np.roll(harmonic_template, third)
        
        # Fifth (Perfect 5th = 7 semitones)
        fifth = (base_chroma + 7) % 12
        chord_th += np.roll(harmonic_template, fifth)
        
        return chord_th

    num_chord = 24
    if nonchord:
        num_chord += 1
    
    chord_templates = np.zeros((12, num_chord))

    for root in range(12):
        # Major chords
        major_template = create_chord_template(root, mode='major', a_val=a)
        chord_templates[:, root] = major_template
        # Minor chords
        minor_template = create_chord_template(root, mode='minor', a_val=a)
        chord_templates[:, root + 12] = minor_template

    if nonchord:
        chord_templates[:, -1] = 1.0  # Simple non-chord template

    # Normalize templates
    norm_values = np.linalg.norm(chord_templates, axis=0)
    # Avoid division by zero for empty templates
    norm_values[norm_values == 0] = 1
    chord_templates_normalized = chord_templates / norm_values
    
    return chord_templates_normalized

# HMM functions moved to core.hmm_utils - import from there
from tethys_system.core.hmm_utils import (
    apply_observation_smoothing,
    create_initial_distribution,
    uniform_transition_matrix,
    viterbi_decode,
)







def highpass_filter(x, cutoff, fs, order=4):
    """High-pass filter - from process_calculate.py"""
    nyquist = 0.5 * fs  # Nyquist frequency
    normal_cutoff = cutoff / nyquist  # Normalized cutoff frequency

    # Design the highpass filter
    b, a = butter(order, normal_cutoff, btype='high', analog=False)

    # Apply the filter to the signal
    y = filtfilt(b, a, x)
    return y

def lowpass_filter(x, cutoff, fs, order=4):
    """Low-pass filter - from process_calculate.py"""
    nyquist = 0.5 * fs  # Nyquist frequency
    normal_cutoff = cutoff / nyquist  # Normalized cutoff frequency

    # Design the lowpass filter
    b, a = butter(order, normal_cutoff, btype='low', analog=False)

    # Apply the filter to the signal
    y = filtfilt(b, a, x)
    return y

def _otsu_threshold_numpy(data, nbins=64):
    """
    Compute Otsu threshold for a 1D array using numpy.
    Suitable for small arrays like chroma frames (12 bins).
    """
    if len(data) == 0:
        return 0.0
        
    min_val, max_val = np.min(data), np.max(data)
    if min_val == max_val:
        return float(min_val)
        
    hist, bin_edges = np.histogram(data, bins=nbins, range=(min_val, max_val))
    bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2.0
    
    # Normalize histogram to probability
    hist = hist.astype(float)
    total = hist.sum()
    if total == 0: return float(np.mean(data))
    prob = hist / total
    
    # Cumulative sums
    omega = np.cumsum(prob)
    mu = np.cumsum(prob * bin_centers)
    mu_t = mu[-1]
    
    # Compute inter-class variance: sigma_b^2 = (mu_t * omega - mu)^2 / (omega * (1 - omega))
    # We use a mask to avoid division by zero or invalid weights
    denominator = omega * (1.0 - omega)
    
    # Avoid division by zero
    valid_mask = denominator > 1e-6
    
    sigma_b_squared = np.zeros_like(prob)
    sigma_b_squared[valid_mask] = (mu_t * omega[valid_mask] - mu[valid_mask]) ** 2 / denominator[valid_mask]
    
    # Find max variance
    idx = np.argmax(sigma_b_squared)
    return bin_centers[idx]

def calculate_frame_threshold(frame, method='adaptive_std', param=1.0):
    """
    Calculate pitch activation threshold for a single chroma frame.
    """
    if method == 'adaptive_std':
        return np.mean(frame) + param * np.std(frame)
    elif method == 'otsu':
        # Otsu needs a reasonable range, works best if we have contrast
        return _otsu_threshold_numpy(frame)
    elif method == 'top_k':
        k = int(param)
        if k < 1: k = 1
        if k > 12: k = 12
        # Use the k-th largest value as threshold (inclusive)
        # We want to keep Top K, so threshold should be slightly below Kth largest or exactly Kth
        # To be safe, we return the value of the K-th largest.
        # Any value >= this threshold is active.
        return np.partition(frame, -k)[-k]
    elif method == 'fixed':
        return float(param)
    else:
        return 0.1

class ChordAnalyzer(BaseAnalyzer):
    def run_from_waveform(self, waveform: np.ndarray, sample_rate: int) -> pd.DataFrame:
        """
        Run chord analysis on preloaded audio without re-reading from disk.

        References:
          - Fujishima (1999) Realtime chord recognition of musical sound.
          - Muller (2015) Fundamentals of Music Processing, template matching + HMM smoothing.

        Equations (ASCII):
          - Chord template matching: sim(c, t) = <c, t> / (||c||_2 * ||t||_2)
          - Chord transition smoothing: Viterbi over transition matrix A and observations B.

        Parameter meanings:
          - waveform: mono audio samples for one segment/full record.
          - sample_rate: sampling rate in Hz.
          - self.config.analyzer.chord.*: same chord parameters used by run().
        """
        # Reuse the canonical run() implementation through BaseAnalyzer's
        # preloaded-audio path. This avoids duplicate I/O and chord logic.
        original_preloaded_audio = self._preloaded_audio
        try:
            self._preloaded_audio = (waveform, sample_rate)
            return self.run()
        finally:
            self._preloaded_audio = original_preloaded_audio


    @staticmethod
    def _track_chord_recognition(
        chromagram, chord_templates, hop_length, sample_rate,
        use_hmm=False, hmm_params=None, post_smooth_window=0
    ):
        """
        Run a single chord recognition track (template matching + decoding).

        References:
            - Fujishima (1999): Template-based chord recognition
            - Muller (2015) FMP Ch. 5: Chord recognition via chroma
            - Rabiner (1989): HMM + Viterbi decoding
            - Cho & Bello (2014): post-argmax median filtering

        Parameters:
            chromagram: (12, T) chroma matrix (raw or smoothed)
            chord_templates: (12, N_chords) template matrix
            hop_length: STFT hop length in samples
            sample_rate: Audio sample rate in Hz
            use_hmm: If True, use HMM Viterbi decoding; else use argmax
            hmm_params: dict with keys: self_transition_prob, observation_method,
                        observation_temperature, initial_distribution
            post_smooth_window: If > 0 and use_hmm=False, apply median filter
                on the argmax chord index sequence to remove spurious jumps.
                Must be an odd integer. 0 = disabled.

        Mathematical formulation (post-argmax median filter):
            c_smooth[t] = median(c_raw[t-k : t+k+1])
            where k = (post_smooth_window - 1) / 2
            This removes isolated chord excursions shorter than k frames.

        Returns:
            chord_indices: (T,) array of chord indices
            chord_sim_norm: (N_chords, T) normalized similarity/probability matrix
        """
        # Frame-wise L2 normalization (cosine similarity prep)
        # Ref: Muller (2015) FMP, Ch. 5.2
        chroma_norm = np.linalg.norm(chromagram, axis=0, keepdims=True)
        epsilon = 1e-6
        chroma_norm = np.maximum(chroma_norm, epsilon)
        chroma_unit = chromagram / chroma_norm

        # Silent frame detection
        silence_threshold = 1e-3
        silent_frames = (chroma_norm.squeeze() < silence_threshold)

        # Template matching: cosine similarity
        chord_sim = np.dot(chord_templates.T, chroma_unit)

        # Uniform observation for silent frames
        if np.any(silent_frames):
            chord_sim[:, silent_frames] = 1.0 / chord_templates.shape[1]

        if use_hmm and hmm_params is not None:
            # HMM Viterbi decoding track
            obs_method = hmm_params.get('observation_method', 'softmax')
            obs_temp = hmm_params.get('observation_temperature', 1.0)
            self_prob = hmm_params.get('self_transition_prob', 0.9)
            init_mode = hmm_params.get('initial_distribution', 'uniform')

            chord_sim_norm = apply_observation_smoothing(
                chord_sim, method=obs_method, temperature=obs_temp
            )

            num_states = chord_templates.shape[1]
            A = uniform_transition_matrix(
                self_transition_prob=self_prob, n_states=num_states
            )
            C = create_initial_distribution(
                n_states=num_states, mode=init_mode,
                first_frame_obs=chord_sim_norm[:, 0] if init_mode == 'weighted' else None
            )
            chord_indices = viterbi_decode(A, C, chord_sim_norm)
        else:
            # Argmax track (no HMM)
            chord_sim_norm = chord_sim.copy()
            # Simple max-normalization for consistency
            col_max = chord_sim_norm.max(axis=0, keepdims=True)
            col_max = np.maximum(col_max, epsilon)
            chord_sim_norm = chord_sim_norm / col_max
            chord_indices = np.argmax(chord_sim, axis=0)

            # Post-argmax median filter to remove spurious chord jumps
            # Ref: Cho & Bello (2014) "On the relative importance of
            #      individual components of chord recognition systems"
            # medfilt operates on the integer index sequence, treating
            # each chord label as a categorical value smoothed by majority.
            if post_smooth_window and post_smooth_window > 1:
                from scipy.signal import medfilt
                kern = int(post_smooth_window)
                if kern % 2 == 0:
                    kern += 1  # medfilt requires odd kernel
                chord_indices = medfilt(
                    chord_indices.astype(float), kernel_size=kern
                ).astype(int)

        return chord_indices, chord_sim_norm

    def _calculate_statistics(self, chord_indices, duration_sec, hop_length, sample_rate):
        """
        Calculate harmonic statistics summary.
        
        References:
            - Shannon (1948): "A Mathematical Theory of Communication"
            - Entropy: H = -sum(p_i * log(p_i))
        
        Parameters:
            chord_indices: Array of chord index per frame (0-23)
            duration_sec: Total audio duration in seconds
            hop_length: STFT hop length in samples
            sample_rate: Audio sample rate in Hz
        
        Returns:
            dict: Statistics including change_rate, entropy, dominant_chord
        """
        if len(chord_indices) == 0:
            return {}
        
        # 1. Change rate (Hz): number of chord changes per second
        changes = np.sum(np.diff(chord_indices) != 0)
        change_rate = changes / duration_sec if duration_sec > 0 else 0.0
        
        # 2. Dominant chord and entropy
        counts = Counter(chord_indices)
        if not counts:
            return {}
        
        most_common = counts.most_common(1)[0]
        dom_chord = CHORD_LABELS[most_common[0]] if most_common[0] < len(CHORD_LABELS) else "Unknown"
        dom_ratio = most_common[1] / len(chord_indices)
        
        # Shannon entropy of chord distribution
        probs = np.array(list(counts.values())) / len(chord_indices)
        harm_entropy = float(scipy_entropy(probs))
        
        # 3. Overall quality: Major vs Minor frame count
        major_frames = sum(c for i, c in counts.items() if i < 12)
        minor_frames = sum(c for i, c in counts.items() if 12 <= i < 24)
        overall_quality = "Major" if major_frames >= minor_frames else "Minor"
        
        return {
            "change_rate_hz": round(change_rate, 4),
            "harmonic_entropy": round(harm_entropy, 3),
            "dominant_chord": dom_chord,
            "dominant_ratio": round(dom_ratio, 3),
            "overall_quality": overall_quality
        }

    def run(self) -> pd.DataFrame:
        """
        Run the Chord Recognition analysis with Fourier Balance analysis.
        """
        print("Running Chord Analyzer...")
        
        waveform, sample_rate = self.get_audio(
            denoising_enabled=self.config.global_.denoising.enabled
        )
        
        # Optional filtering processing
        if self.config.analyzer.chord.filtering.enabled:
            # Apply high-pass filter
            waveform = highpass_filter(
                waveform, 
                cutoff=self.config.analyzer.chord.filtering.highpass_cutoff,
                fs=sample_rate,
                order=self.config.analyzer.chord.filtering.filter_order
            )
            # Apply low-pass filter (if configured)
            if hasattr(self.config.analyzer.chord.filtering, 'lowpass_cutoff'):
                waveform = lowpass_filter(
                    waveform,
                    cutoff=self.config.analyzer.chord.filtering.lowpass_cutoff,
                    fs=sample_rate,
                    order=self.config.analyzer.chord.filtering.filter_order
                )
        
        # 1. Compute Chromagram using UNIFIED BACKEND (F2 fix)
        # All chroma computation goes through core.chroma_backend for consistency.
        from tethys_system.core.chroma_backend import (
            compute_chroma_unified, ChromaConfig, get_chroma_config_from_analyzer_config
        )
        
        # Build config from analyzer settings
        stft_cfg = getattr(self.config.analyzer.chord, "stft", None)
        n_fft = int(getattr(stft_cfg, "n_fft", 4096)) if stft_cfg else 4096
        hop_length = int(getattr(stft_cfg, "hop_length", 512)) if stft_cfg else 512
        win_length = int(getattr(stft_cfg, "win_length", n_fft)) if stft_cfg else n_fft
        window = str(getattr(stft_cfg, "window", "hann")) if stft_cfg else "hann"
        center = bool(getattr(stft_cfg, "center", True)) if stft_cfg else True
        
        tuning_freq = self.config.analyzer.chord.tuning.reference_frequency
        
        # P0-2 FIX: Backend is now CONFIGURABLE (not hardcoded to librosa)
        # Default remains librosa_chroma_stft for backward compatibility
        chroma_backend = str(getattr(self.config.analyzer.chord, "chroma_backend", "librosa_chroma_stft"))
        
        # Get pcset-specific params if backend is pcset_backend
        pcset_cfg = getattr(self.config.analyzer.chord, "pcset", None)
        pcset_f_min = float(getattr(pcset_cfg, "f_min", 55.0)) if pcset_cfg else 55.0
        pcset_f_max = float(getattr(pcset_cfg, "f_max", 1760.0)) if pcset_cfg else 1760.0
        pcset_rounding = str(getattr(pcset_cfg, "rounding", "nearest")) if pcset_cfg else "nearest"
        
        chroma_cfg = ChromaConfig(
            n_fft=n_fft,
            hop_length=hop_length,
            win_length=win_length,
            window=window,
            center=center,
            f_ref=tuning_freq,
            norm=None,  # Raw chroma, no normalization at this stage
            backend=chroma_backend,
            pcset_f_min=pcset_f_min,
            pcset_f_max=pcset_f_max,
            pcset_rounding=pcset_rounding,
        )
        
        chromagram, _ = compute_chroma_unified(waveform, sample_rate, chroma_cfg)
        
        # Ensure chromagram shape is (12, T)
        if chromagram.shape[0] != 12:
            raise ValueError(f"Chromagram should have 12 pitch classes, but got shape: {chromagram.shape}")
            
        # --- Upgrade: Chroma Smoothing (DECOUPLED from pitch_tracking) ---
        # FIX 2026-01-21: Smoothing is now controlled by its own config section,
        # independent of pitch_tracking.enabled. This allows users to enable
        # chroma smoothing for chord stability without requiring pitch output.
        
        # Read smoothing config (independent section)
        smoothing_config = getattr(self.config.analyzer.chord, "smoothing", None)
        
        # Backward compatibility: fall back to pitch_tracking settings if smoothing not present
        if smoothing_config is None:
            pitch_config = getattr(self.config.analyzer.chord, "pitch_tracking", None)
            enable_smoothing = getattr(pitch_config, "enabled", True) if pitch_config else False
            smoothing_method = getattr(pitch_config, "smoothing_method", "median") if pitch_config else "median"
            smoothing_window = int(getattr(pitch_config, "smoothing_window", 5)) if pitch_config else 5
            enable_bridging = getattr(pitch_config, "enable_gap_bridging", True) if pitch_config else True
        else:
            enable_smoothing = getattr(smoothing_config, "enabled", True)
            smoothing_method = getattr(smoothing_config, "method", "median")
            # 43 frames ~ 1.0 s at hop=512/sr=22050 (Muller 2021, FMP Ch.5),
            # matching every shipped config.
            smoothing_window = int(getattr(smoothing_config, "window", 43))
            enable_bridging = getattr(smoothing_config, "enable_gap_bridging", True)
        
        # Pitch tracking config (for pitch output only, not for smoothing)
        pitch_config = getattr(self.config.analyzer.chord, "pitch_tracking", None)
        enable_pitch = getattr(pitch_config, "enabled", True) if pitch_config else False
        
        chroma_for_analysis = chromagram
        chroma_smoothed = None
        
        if enable_smoothing:
            # =================================================================
            # Chroma Smoothing Methods (configurable via smoothing.method)
            # =================================================================
            # All methods operate along the TIME axis per chroma bin.
            # Input: chromagram (12, T); Output: chroma_smoothed (12, T)
            #
            # Supported methods:
            #   "median"      - Median filter (preserves edges, removes impulse noise)
            #                   Ref: Muller (2015) FMP Ch.5.2
            #   "gaussian"    - Gaussian kernel (smooth gradual noise)
            #                   Ref: Peeters (2006) "A large set of audio features"
            #   "mean"        - Uniform moving average (simple temporal averaging)
            #                   Ref: Cho & Bello (2014) "On the relative importance
            #                         of individual components of chord recognition"
            #   "exponential" - Exponential weighted moving average (recent-biased)
            #                   Ref: Mauch & Dixon (2010) "Simultaneous estimation
            #                         of chords and musical context"
            #
            # Parameters:
            #   smoothing_window (int): kernel/window size in frames
            #     - median/mean: direct window width (odd for median)
            #     - gaussian: sigma = window / 4 (99.7% of energy within window)
            #     - exponential: alpha = 2 / (window + 1)
            # =================================================================
            if smoothing_method == "median" and smoothing_window > 1:
                # Median filter: robust to impulse noise, preserves sharp transitions
                # kernel_size must be odd for medfilt2d
                if smoothing_window % 2 == 0:
                    smoothing_window += 1
                chroma_smoothed = medfilt2d(chromagram, kernel_size=(1, smoothing_window))
            
            elif smoothing_method == "gaussian" and smoothing_window > 1:
                # Gaussian smoothing: sigma = window / 4
                # gaussian_filter1d applies along specified axis
                from scipy.ndimage import gaussian_filter1d
                sigma = smoothing_window / 4.0
                chroma_smoothed = gaussian_filter1d(chromagram, sigma=sigma, axis=1)
            
            elif smoothing_method == "mean" and smoothing_window > 1:
                # Uniform moving average: equal weight within window
                from scipy.ndimage import uniform_filter1d
                chroma_smoothed = uniform_filter1d(
                    chromagram, size=smoothing_window, axis=1, mode='nearest'
                )
            
            elif smoothing_method == "exponential" and smoothing_window > 1:
                # Exponential weighted moving average (causal, forward pass)
                # alpha = 2 / (window + 1), standard EWM span formula
                # y[t] = alpha * x[t] + (1 - alpha) * y[t-1]
                alpha = 2.0 / (smoothing_window + 1)
                chroma_smoothed = np.empty_like(chromagram)
                chroma_smoothed[:, 0] = chromagram[:, 0]
                for t in range(1, chromagram.shape[1]):
                    chroma_smoothed[:, t] = (
                        alpha * chromagram[:, t]
                        + (1 - alpha) * chroma_smoothed[:, t - 1]
                    )
            
            else:
                chroma_smoothed = chromagram.copy()
            
            # 2. Morphological Closing (Gap Bridging)
            # Simulates physical continuity of biophony, bridging gaps caused by masking
            if enable_bridging:
                # size=(1, 3) means closing gaps up to 3 frames in time axis
                chroma_smoothed = grey_closing(chroma_smoothed, size=(1, 3))

            chroma_for_analysis = chroma_smoothed
        
        # --- Upgrade: Explicit Pitch Extraction (Module A) ---
        dominant_pitches = []
        active_pitch_counts = []
        
        if enable_pitch:
            thresh_method = getattr(pitch_config, "threshold_method", "adaptive_std")
            thresh_val = float(getattr(pitch_config, "threshold_value", 1.0))
            
            # Vectorized thresholding integration?
            # Per-frame adaptive requires iteration or smart broadcasting
            # For simplicity/readability, we iterate, but can optimize later if slow (chroma is small)
            
            for t in range(chroma_for_analysis.shape[1]):
                frame = chroma_for_analysis[:, t]
                thresh = calculate_frame_threshold(frame, method=thresh_method, param=thresh_val)
                
                # Active indices
                # For top_k, we use >= threshold. For others > might be safer to avoid noise floor if equal?
                # Let's use >= to be inclusive especially for quantization methods
                active_mask = frame >= thresh
                
                # Special case: if standard deviation is super low (silence/flat), maybe no pitches?
                # But adaptive_std (mean + std) handles that.
                
                active_indices = np.where(active_mask)[0]
                
                # Store labels
                active_labels = [CHROMA_LABELS[idx] for idx in active_indices]
                dominant_pitches.append(active_labels)
                active_pitch_counts.append(len(active_labels))
                
        # Fourier Balance analysis (Module B)
        # Use smoothed chroma if available for cleaner topology
        # The dedicated HarmonicTopologyAnalyzer/FourierBalanceAnalyzer should be used
        # for canonical Fourier balance calculation
        compute_fourier = getattr(self.config.analyzer.chord, "compute_fourier_balance", False)
        fourier_results = None
        if compute_fourier:
            fourier_analyzer = FourierBalanceAnalyzer()
            # Use smoothed chroma for analysis if we smoothed it, otherwise raw
            f_input = chroma_smoothed if chroma_smoothed is not None else chromagram
            Fn_sample, Fn_sample_mean = fourier_analyzer.analyze_sample_fourier_balance(f_input)
            fourier_results = fourier_analyzer.format_results(Fn_sample, Fn_sample_mean)
        
        # 2. Chord Recognition with Harmonic Template Matching
        chord_config = self.config.analyzer.chord
        
        # Template configuration
        template_config = getattr(chord_config, 'template', None)
        # 0.6 per Oudre et al. (2009); the shipped configs all use it. The old
        # 0.9 fallback meant a misspelled template block changed the chord
        # templates without any notice.
        harmonic_decay = getattr(template_config, 'harmonic_decay', 0.6) if template_config else 0.6
        include_nonchord = getattr(template_config, 'include_nonchord', False) if template_config else False
        
        chord_templates = generate_chord_templates(a=harmonic_decay, nonchord=include_nonchord)
        
        # HMM configuration
        hmm_config = getattr(chord_config, 'hmm', None)
        enable_diagnostics = getattr(hmm_config, "enable_diagnostics", False) if hmm_config else False
        enable_hmm = getattr(hmm_config, 'enabled', True) if hmm_config else True
        
        # =======================================================================
        # HMM self_transition_prob: Auto-derivation from STFT parameters
        # =======================================================================
        # References:
        #   - Rabiner (1989) "A Tutorial on Hidden Markov Models"
        #   - Muller (2015) FMP, Ch. 5.4 on chord smoothing
        #
        # Mathematical formulation:
        #   dt = hop_length / sr                      (frame duration in seconds)
        #   E[L] = 1 / (1 - p)                        (expected stay length in frames)
        #   E[T] = dt * E[L] = dt / (1 - p)           (expected duration in seconds)
        #   Solving for p: p = 1 - dt / target_duration
        #
        # Priority:
        #   1. If 'self_transition_prob' is explicitly set, use it
        #   2. If 'target_chord_duration_sec' is set, auto-derive from STFT params
        #   3. Fall back to 'transition_probability' (deprecated) for backward compat
        #   4. Final fallback: default 0.9
        # =======================================================================
        frame_duration_sec = hop_length / sample_rate
        
        explicit_prob = getattr(hmm_config, 'self_transition_prob', None) if hmm_config else None
        target_duration = getattr(hmm_config, 'target_chord_duration_sec', None) if hmm_config else None
        
        if explicit_prob is not None:
            self_transition_prob = float(explicit_prob)
            if enable_diagnostics:
                expected_duration = frame_duration_sec / (1 - self_transition_prob + 1e-12)
                print(f"[ChordAnalyzer] Using explicit self_transition_prob={self_transition_prob:.6f}")
                print(f"               Implied avg chord duration={expected_duration:.2f}s")
        elif target_duration is not None:
            target_duration = float(target_duration)
            if target_duration <= frame_duration_sec:
                import warnings
                warnings.warn(
                    f"target_chord_duration_sec={target_duration}s is <= frame_duration={frame_duration_sec:.4f}s. "
                    "Using minimum valid value."
                )
                target_duration = frame_duration_sec * 2
            self_transition_prob = 1.0 - (frame_duration_sec / target_duration)
            self_transition_prob = max(0.5, min(0.9999, self_transition_prob))
            if enable_diagnostics:
                print(f"[ChordAnalyzer] Auto-derived from target_chord_duration_sec={target_duration:.2f}s")
                print(f"               hop_length={hop_length}, sr={sample_rate}")
                print(f"               frame_duration={frame_duration_sec:.4f}s")
                print(f"               Computed self_transition_prob={self_transition_prob:.6f}")
        else:
            old_prob = getattr(hmm_config, 'transition_probability', None) if hmm_config else None
            if old_prob is not None:
                old_prob = float(old_prob)
                if old_prob < 0.5:
                    import warnings
                    warnings.warn(
                        f"transition_probability={old_prob} is too low. Using 0.9 instead. "
                        "Please update config to use 'self_transition_prob' or 'target_chord_duration_sec'."
                    )
                    self_transition_prob = 0.9
                else:
                    self_transition_prob = old_prob
            else:
                self_transition_prob = 0.9
        
        self_transition_prob = float(self_transition_prob)
        
        observation_method = getattr(hmm_config, 'observation_method', 'softmax') if hmm_config else 'softmax'
        observation_temperature = getattr(hmm_config, 'observation_temperature', 1.0) if hmm_config else 1.0
        initial_distribution_mode = getattr(hmm_config, 'initial_distribution', 'uniform') if hmm_config else 'uniform'
        
        hmm_params = {
            'self_transition_prob': self_transition_prob,
            'observation_method': observation_method,
            'observation_temperature': observation_temperature,
            'initial_distribution': initial_distribution_mode,
        }
        
        # =======================================================================
        # DUAL-TRACK CHORD RECOGNITION
        # =======================================================================
        # Track 1 (Median): chromagram -> median smooth -> template match -> argmax
        #   Signal-level denoising; captures instantaneous chord decisions.
        # Track 2 (HMM):    chromagram -> template match -> softmax -> Viterbi
        #   Probabilistic global optimization; temporally coherent sequence.
        #
        # Both tracks start from the RAW chromagram independently.
        # =======================================================================
        
        # --- Track 1: Median-smoothed argmax ---
        # Post-argmax median filter on chord index sequence
        # Ref: Cho & Bello (2014) - removes spurious chord jumps
        # post_argmax_window: odd integer, number of frames for median filter
        #   default 21 frames ~ 0.49s at hop=512/sr=22050
        post_argmax_win = int(getattr(
            getattr(chord_config, 'smoothing', None),
            'post_argmax_window', 21
        ) if getattr(chord_config, 'smoothing', None) else 21)
        chroma_for_median = chroma_smoothed if chroma_smoothed is not None else chromagram
        med_indices, _ = self._track_chord_recognition(
            chroma_for_median, chord_templates, hop_length, sample_rate,
            use_hmm=False, hmm_params=None,
            post_smooth_window=post_argmax_win
        )
        
        # --- Track 2: HMM Viterbi on raw chromagram ---
        if enable_hmm:
            hmm_indices, hmm_sim_norm = self._track_chord_recognition(
                chromagram, chord_templates, hop_length, sample_rate,
                use_hmm=True, hmm_params=hmm_params
            )
        else:
            # If HMM disabled, HMM track falls back to argmax on raw chroma
            hmm_indices, hmm_sim_norm = self._track_chord_recognition(
                chromagram, chord_templates, hop_length, sample_rate,
                use_hmm=False, hmm_params=None
            )
        
        # --- Diagnostic Logging ---
        if enable_diagnostics:
            raw_norm = np.linalg.norm(chromagram, axis=0)
            median_norm = float(np.median(raw_norm))
            if enable_hmm:
                max_probs = np.max(hmm_sim_norm, axis=0)
                median_max_prob = float(np.median(max_probs))
                entropies = -np.sum(hmm_sim_norm * np.log(hmm_sim_norm + 1e-12), axis=0)
                median_entropy = float(np.median(entropies))
            else:
                median_max_prob = 0.0
                median_entropy = 0.0
            
            duration_sec = len(hmm_indices) * hop_length / sample_rate
            hmm_changes = np.sum(np.diff(hmm_indices) != 0)
            med_changes = np.sum(np.diff(med_indices) != 0)
            hmm_rate = hmm_changes / duration_sec if duration_sec > 0 else 0.0
            med_rate = med_changes / duration_sec if duration_sec > 0 else 0.0
            print(f"[ChordAnalyzer Diagnostics - Dual Track]")
            print(f"  median(||chroma||_2) = {median_norm:.4f}")
            print(f"  median(max_prob)     = {median_max_prob:.4f} (HMM track)")
            print(f"  median(entropy)      = {median_entropy:.4f} (HMM track)")
            print(f"  med_change_rate_hz   = {med_rate:.4f}")
            print(f"  hmm_change_rate_hz   = {hmm_rate:.4f}")
        
        # =======================================================================
        # FORMAT OUTPUT - Dual-track with prefixed columns
        # =======================================================================
        
        # Helper: format a single track's sequence outputs
        def _format_track(indices, prefix):
            """Format chord sequence, chordtime, and reduced sequence for one track."""
            seq = [CHORD_LABELS[i] for i in indices]
            t_frames = np.arange(len(seq)) * hop_length / sample_rate
            
            # Time-range chord labels
            ct = []
            if seq:
                st = t_frames[0]
                cur = seq[0]
                for i in range(1, len(seq)):
                    if seq[i] != cur:
                        ct.append(f"{{{round(st, 2)}-{round(t_frames[i], 2)}: {cur}}}")
                        st = t_frames[i]
                        cur = seq[i]
                if len(seq) > 0:
                    ct.append(f"{{{round(st, 2)}-{round(t_frames[-1], 2)}: {cur}}}")
            
            # Deduplicated sequence
            reduced = []
            if seq:
                reduced = [seq[0]]
                for c in seq[1:]:
                    if c != reduced[-1]:
                        reduced.append(c)
            
            # Transposition-invariant representation
            parsed = [parse_chord_label(c) for c in reduced]
            root_pcs = [pc for pc, _ in parsed]
            qualities = [q for _, q in parsed]
            
            return {
                f'{prefix}_chord': [reduced],
                f'{prefix}_chordtime': [ct],
                f'{prefix}_chord_root_pc': [root_pcs],
                f'{prefix}_chord_quality': [qualities],
            }
        
        # Read output configuration
        outputs_config = getattr(chord_config, 'outputs', None)
        if outputs_config is None:
            include_matrices = True
            include_details = True
            include_summary = True
            include_sequence = False
        else:
            include_matrices = getattr(outputs_config, 'include_matrices', False)
            include_details = getattr(outputs_config, 'include_details', False)
            include_summary = getattr(outputs_config, 'include_summary', True)
            include_sequence = getattr(outputs_config, 'include_sequence', False)
        
        # Build result with both tracks
        result_data = {}
        
        # Median track outputs
        result_data.update(_format_track(med_indices, 'med'))
        
        # HMM track outputs
        result_data.update(_format_track(hmm_indices, 'hmm'))

        
        # Optional: Statistics summary (both tracks)
        if include_summary:
            duration_sec = len(hmm_indices) * hop_length / sample_rate
            
            # Median track stats
            med_stats = self._calculate_statistics(
                med_indices, duration_sec, hop_length, sample_rate
            )
            for k, v in med_stats.items():
                result_data[f'med_{k}'] = [v]
            
            # HMM track stats
            hmm_stats = self._calculate_statistics(
                hmm_indices, duration_sec, hop_length, sample_rate
            )
            for k, v in hmm_stats.items():
                result_data[f'hmm_{k}'] = [v]

        
        # Optional: Detail lists (pitch tracking, shared between tracks)
        if include_details:
            result_data['dominant_pitches'] = [dominant_pitches] if enable_pitch else [[]]
            result_data['active_pitch_count'] = [active_pitch_counts] if enable_pitch else [[]]
        
        # Optional: Large matrices
        if include_matrices:
            result_data['chordhmm'] = [hmm_indices.tolist()]
            result_data['chordmed'] = [med_indices.tolist()]
            result_data['chroma'] = [chromagram.tolist()]
            if chroma_smoothed is not None:
                result_data['chroma_smoothed'] = [chroma_smoothed.tolist()]
        
        # Optional: JSON-encoded chord sequences for visualization (both tracks)
        if include_sequence:
            import json
            for prefix, indices in [('hmm', hmm_indices), ('med', med_indices)]:
                seq_data = []
                for i, chord_idx in enumerate(indices):
                    time_sec = round(i * hop_length / sample_rate, 3)
                    chord_label = CHORD_LABELS[chord_idx] if chord_idx < len(CHORD_LABELS) else "N"
                    root_pc, quality = parse_chord_label(chord_label)
                    seq_data.append({
                        "t": time_sec,
                        "c": chord_label,
                        "pc": root_pc if root_pc is not None else -1,
                        "q": quality[0]
                    })
                result_data[f'{prefix}_chord_sequence_json'] = [json.dumps(seq_data)]

        
        # Optional Fourier balance analysis results
        if fourier_results is not None:
            result_data.update({
                'fourier_balance_sample': [fourier_results['Fn_sample']],
                'fourier_balance_mean': [fourier_results['Fn_sample_mean']],
                'fourier_balance_stats': [fourier_results['balance_statistics']],
                'fourier_balance_info': [fourier_results['analysis_info']]
            })
        
        return pd.DataFrame(result_data)

