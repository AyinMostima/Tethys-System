"""
Tonnetz (Tone Network) Analysis Module for Tethys System

This module provides Neo-Riemannian harmonic analysis using the Tonnetz representation,
calculating harmonic metrics for soundscape ecology research.
"""

import numpy as np
import pandas as pd
import librosa
from typing import List, Tuple, Dict, Optional, Any
from pathlib import Path
import warnings

from .base import BaseAnalyzer


# HMM functions - use centralized implementation from core.hmm_utils
from tethys_system.core.hmm_utils import (
    uniform_transition_matrix_unsafe as uniform_transition_matrix,
    viterbi_decode as viterbi_log_likelihood,
)


class TonnetzAnalyzer(BaseAnalyzer):
    """
    Tonnetz analyzer for Neo-Riemannian harmonic analysis.
    
    Calculates harmonic metrics including:
    - Harmonic centroid and stability
    - Harmonic path length
    - PLR transformation frequencies
    - Tonal area coverage
    """
    
    def __init__(self, audio_path: str, config: Any, **kwargs):
        super().__init__(audio_path, config, **kwargs)
        tonnetz_cfg = config.analyzer.tonnetz
        
        # STFT parameters (support nested stft section or flat config)
        stft_cfg = getattr(tonnetz_cfg, 'stft', None)
        if stft_cfg:
            self.n_fft = getattr(stft_cfg, 'n_fft', 4096)
            self.hop_length = getattr(stft_cfg, 'hop_length', 1024)
            self.n_chroma = getattr(stft_cfg, 'n_chroma', 12)
        else:
            # Backward compatibility: flat config
            self.n_fft = getattr(tonnetz_cfg, 'n_fft', 4096)
            self.hop_length = getattr(tonnetz_cfg, 'hop_length', 1024)
            self.n_chroma = getattr(tonnetz_cfg, 'n_chroma', 12)
        
        # Semantic analysis parameters (support nested semantic section or flat config)
        semantic_cfg = getattr(tonnetz_cfg, 'semantic', None)
        if semantic_cfg:
            self.frame_rate = getattr(semantic_cfg, 'frame_rate', 10)
            self.centroid_window = getattr(semantic_cfg, 'centroid_window', 50)
            self.path_smoothing = getattr(semantic_cfg, 'path_smoothing', 3)
            self.hmm_transition_probability = getattr(semantic_cfg, 'hmm_transition_probability', 0.5)
            self.post_argmax_window = int(getattr(semantic_cfg, 'post_argmax_window', 21))
        else:
            # Backward compatibility: flat config
            self.frame_rate = getattr(tonnetz_cfg, 'frame_rate', 10)
            self.centroid_window = getattr(tonnetz_cfg, 'centroid_window', 50)
            self.path_smoothing = getattr(tonnetz_cfg, 'path_smoothing', 3)
            self.hmm_transition_probability = getattr(tonnetz_cfg, 'hmm_transition_probability', 0.5)
            self.post_argmax_window = 21
        
        # Dual-stream control switches
        # Semantic: HMM-based chord trajectory and PLR analysis (original implementation)
        # Signal: Librosa standard 6D tonal centroid features (Harte et al. 2006)
        self.enable_semantic = getattr(tonnetz_cfg, 'enable_semantic_analysis', True)
        self.enable_signal = getattr(tonnetz_cfg, 'enable_signal_analysis', True)
        
        # Output control (support nested output section)
        output_cfg = getattr(tonnetz_cfg, 'output', None)
        if output_cfg:
            self.include_triads = getattr(output_cfg, 'include_triads', True)
            self.include_similarities = getattr(output_cfg, 'include_similarities', False)
            self.include_transformations = getattr(output_cfg, 'include_transformations', True)
            self.include_weighted_metrics = getattr(output_cfg, 'include_weighted_metrics', True)
            self.include_signal_raw = getattr(output_cfg, 'include_signal_raw', False)
            self.include_dual_track_diagnostics = getattr(output_cfg, 'include_dual_track_diagnostics', False)
        else:
            # Defaults for backward compatibility
            self.include_triads = True
            self.include_similarities = True
            self.include_transformations = True
            self.include_weighted_metrics = True
            self.include_signal_raw = True
            self.include_dual_track_diagnostics = False
        
        # Setup coordinate system and mappings (note_names must be first)
        self._setup_note_names()
        self._setup_tonnetz_coordinates()
        self._setup_chord_mappings()

    def load_audio(self) -> Tuple[np.ndarray, int]:
        """Load audio, using preloaded cache if available."""
        if self._preloaded_audio is not None:
            return self._preloaded_audio
        try:
            y, sr = librosa.load(self.audio_path, sr=None)
            return y, sr
        except Exception as e:
            raise ValueError(f"Failed to load audio file {self.audio_path}: {e}")

    def _setup_note_names(self):
        """Setup English note names"""
        self.note_names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

    def _setup_tonnetz_coordinates(self):
        """
        Set up a consistent 2D coordinate system for the Tonnetz lattice.
        This mapping ensures that calculations in the analyzer match the diamond-style
        layout used in the visualizer.
        """
        u_vector = np.array([1.0, 0.0])  # Represents one axis (e.g., minor thirds)
        v_vector = np.array([0.5, np.sqrt(3) / 2])  # Represents another axis (e.g., major thirds)
        
        # Standard circle of fifths to map grid positions to pitch classes
        fifth_circle = [5, 0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10]
        
        self.pc_positions = {}
        
        # Generate a small grid to find a unique, canonical coordinate for each pitch class
        generated_pcs = set()
        # A 5x5 grid is sufficient to generate all 12 unique pitch classes
        for row in range(5):
            for col in range(5):
                if len(generated_pcs) == 12:
                    break
                
                # Center the grid for a more balanced layout
                row_offset = row - 2
                col_offset = col - 2
                
                # The formula (col * 7 + row * 4) maps grid coordinates to the circle of fifths
                pc_index = (col_offset * 7 + row_offset * 4) % 12
                pc = fifth_circle[pc_index]
                
                if pc not in self.pc_positions:
                    x = col_offset * u_vector[0] + row_offset * v_vector[0]
                    y = col_offset * u_vector[1] + row_offset * v_vector[1]
                    self.pc_positions[pc] = np.array([x, y])
                    generated_pcs.add(pc)
        
        if len(self.pc_positions) != 12:
            warnings.warn("Tonnetz coordinate generation failed to map all 12 pitch classes.")

    def _setup_chord_mappings(self):
        """Set up major and minor triad mappings"""
        self.major_triads = {}
        self.minor_triads = {}
        
        for root in range(12):
            # Major triad centroid calculation
            root_pos = self.pc_positions[root]
            third_pos = self.pc_positions[(root + 4) % 12]
            fifth_pos = self.pc_positions[(root + 7) % 12]
            
            major_centroid = (root_pos + third_pos + fifth_pos) / 3
            
            self.major_triads[root] = {
                'root': root,
                'notes': [root, (root + 4) % 12, (root + 7) % 12],
                'centroid': major_centroid,
                'symbol': self.note_names[root],
                'type': 'major'
            }
            
            # Minor triad centroid calculation
            minor_third_pos = self.pc_positions[(root + 3) % 12]
            minor_centroid = (root_pos + minor_third_pos + fifth_pos) / 3
            
            self.minor_triads[root] = {
                'root': root,
                'notes': [root, (root + 3) % 12, (root + 7) % 12],
                'centroid': minor_centroid,
                'symbol': self.note_names[root] + 'm',
                'type': 'minor'
            }

    def _pc_to_note(self, pc: int) -> str:
        """Convert pitch class to note name"""
        return self.note_names[pc % 12]

    def _note_to_pc(self, note: str) -> int:
        """Convert note name to pitch class"""
        note_map = {
            'C': 0, 'C#': 1, 'Db': 1, 'D': 2, 'D#': 3, 'Eb': 3, 'E': 4,
            'F': 5, 'F#': 6, 'Gb': 6, 'G': 7, 'G#': 8, 'Ab': 8, 'A': 9,
            'A#': 10, 'Bb': 10, 'B': 11
        }
        if note not in note_map:
            raise ValueError(f"Unknown note name: '{note}'. Valid names: {list(note_map.keys())}")
        return note_map[note]

    def _calculate_triad_centroid(self, notes: List[int]) -> np.ndarray:
        """Calculate centroid of a triad in Tonnetz space"""
        positions = [self.pc_positions[note % 12] for note in notes]
        return np.mean(positions, axis=0)

    def _extract_chroma_features(self, y: np.ndarray, sr: int) -> np.ndarray:
        """
        Extract chroma features from audio using unified backend.
        
        F2 FIX: Uses unified chroma_backend instead of direct librosa call.
        This ensures all analyzers use the same chroma computation.
        """
        from tethys_system.core.chroma_backend import (
            compute_chroma_unified, ChromaConfig
        )
        
        # Build config from analyzer settings
        cfg = ChromaConfig(
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            n_chroma=self.n_chroma,
            norm=None,  # Raw chroma, normalize downstream for cosine similarity
            backend="librosa_chroma_stft",  # Unified backend
        )
        
        chroma, _ = compute_chroma_unified(y, sr, cfg)
        
        # Note: L1 normalization removed to avoid double-normalization.
        # Cosine similarity in _calculate_triad_similarities uses L2 norm.
        return chroma

    def _calculate_triad_similarities(self, chroma: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Calculate similarities to major and minor triads using cosine similarity for robustness."""
        n_frames = chroma.shape[1]
        major_similarities = np.zeros((12, n_frames))
        minor_similarities = np.zeros((12, n_frames))
        
        # Normalize chroma frames for cosine similarity
        chroma_norm = np.linalg.norm(chroma, axis=0)
        chroma_normalized = chroma / (chroma_norm + 1e-8)
        
        for root in range(12):
            # Major triad template
            major_template = np.zeros(12)
            major_template[[root, (root + 4) % 12, (root + 7) % 12]] = 1
            major_template /= np.linalg.norm(major_template) # Already normalized, but good practice
            
            # Minor triad template
            minor_template = np.zeros(12)
            minor_template[[root, (root + 3) % 12, (root + 7) % 12]] = 1
            minor_template /= np.linalg.norm(minor_template) # Already normalized
            
            # Calculate cosine similarities (dot product of normalized vectors)
            major_similarities[root, :] = np.dot(major_template, chroma_normalized)
            minor_similarities[root, :] = np.dot(minor_template, chroma_normalized)
        
        return major_similarities, minor_similarities

    def _find_dominant_triads(self, major_sim: np.ndarray, minor_sim: np.ndarray) -> List[Dict]:
        """
        Find dominant triad sequence for each frame using an HMM for temporal smoothing.
        """
        # 1. Combine major and minor similarities into one observation matrix
        # Shape: (24, n_frames), where 0-11 are major, 12-23 are minor.
        observation_matrix = np.vstack([major_sim, minor_sim])

        # 2. Normalize to get observation probabilities (B_O)
        # Using softmax to convert similarity scores to probabilities
        def softmax(x, axis=0):
            e_x = np.exp(x - np.max(x, axis=axis, keepdims=True))
            return e_x / (e_x.sum(axis=axis, keepdims=True) + 1e-8)

        B_O = softmax(observation_matrix, axis=0)

        # Handle case with no frames
        if B_O.shape[1] == 0:
            return []

        # 3. Setup HMM parameters
        A = uniform_transition_matrix(p=self.hmm_transition_probability, n_states=24)
        C = np.ones(24) / 24  # Initial state probabilities

        # 4. Run Viterbi algorithm
        smoothed_indices = viterbi_log_likelihood(A, C, B_O)

        # 5. Map indices back to triad dictionaries
        triads = []
        for frame_idx, chord_idx in enumerate(smoothed_indices):
            if chord_idx < 12:  # Major triad
                triad_info = self.major_triads[chord_idx].copy()
                # Use original similarity for context, not probability
                triad_info['similarity'] = major_sim[chord_idx, frame_idx]
            else:  # Minor triad
                root = chord_idx - 12
                triad_info = self.minor_triads[root].copy()
                triad_info['similarity'] = minor_sim[root, frame_idx]
            triads.append(triad_info)
            
        return triads

    def _find_dominant_triads_median(self, major_sim: np.ndarray, minor_sim: np.ndarray) -> List[Dict]:
        """
        Find dominant triad sequence using argmax + post-argmax median filter.

        Reference:
            Cho, T. & Bello, J. P. (2014). On the Relative Importance of
            Individual Components of Chord Recognition Systems.
            IEEE/ACM Trans. Audio, Speech, Lang. Process., 22(2), 477-492.

        Mathematical formulation (post-argmax median filter):
            c_raw[t]    = argmax_k S(k, t),  k in {0..23}
            c_smooth[t] = median(c_raw[t-w : t+w+1])

        Parameters:
            major_sim: (12, T) major triad similarity matrix
            minor_sim: (12, T) minor triad similarity matrix

        Returns:
            List of triad dicts (same format as _find_dominant_triads)
        """
        from scipy.ndimage import median_filter

        # 1. Combine major and minor similarities
        # Shape: (24, T), indices 0-11 = major, 12-23 = minor
        observation_matrix = np.vstack([major_sim, minor_sim])

        if observation_matrix.shape[1] == 0:
            return []

        # 2. Frame-wise argmax (no probabilistic smoothing)
        raw_indices = np.argmax(observation_matrix, axis=0)

        # 3. Post-argmax median filter to remove spurious triad jumps
        # Ensure window is odd
        win = self.post_argmax_window
        if win > 1:
            if win % 2 == 0:
                win += 1
            smoothed_indices = median_filter(raw_indices, size=win, mode='nearest').astype(int)
        else:
            smoothed_indices = raw_indices

        # 4. Map indices back to triad dictionaries
        triads = []
        for frame_idx, chord_idx in enumerate(smoothed_indices):
            if chord_idx < 12:
                triad_info = self.major_triads[chord_idx].copy()
                triad_info['similarity'] = major_sim[chord_idx, frame_idx]
            else:
                root = chord_idx - 12
                triad_info = self.minor_triads[root].copy()
                triad_info['similarity'] = minor_sim[root, frame_idx]
            triads.append(triad_info)

        return triads

    def _calculate_plr_transformations(self, triads: List[Dict]) -> List[str]:
        """Calculate PLR transformations between consecutive, non-identical triads"""
        if len(triads) < 2:
            return []
        
        transformations = []
        
        for i in range(1, len(triads)):
            prev_triad = triads[i-1]
            curr_triad = triads[i]
            
            # Skip if triads are identical (same root and type)
            if prev_triad['root'] == curr_triad['root'] and prev_triad['type'] == curr_triad['type']:
                continue
            
            transformation = self._identify_plr_transformation(prev_triad, curr_triad)
            transformations.append(transformation)
        
        return transformations

    def _identify_plr_transformation(self, triad1: Dict, triad2: Dict) -> str:
        """Identify PLR transformation between two triads with comprehensive coverage"""
        root1, type1 = triad1['root'], triad1['type']
        root2, type2 = triad2['root'], triad2['type']
        
        # P transformation (Parallel): Same root, different quality
        if root1 == root2 and type1 != type2:
            return 'P'
        
        # L transformation (Leading-tone exchange)
        if type1 == 'major' and type2 == 'minor':
            # C major (C-E-G) -> E minor (E-G-B): third becomes root
            if (root1 + 4) % 12 == root2:
                return 'L'
            # C major (C-E-G) -> A minor (A-C-E): lowered sixth
            if (root1 + 9) % 12 == root2:
                return 'R'
        elif type1 == 'minor' and type2 == 'major':
            # A minor (A-C-E) -> C major (C-E-G): minor third becomes root
            if (root1 + 3) % 12 == root2:
                return 'L'
            # A minor (A-C-E) -> F major (F-A-C): fifth becomes root
            if (root1 + 8) % 12 == root2:
                return 'R'
        
        # Extended PLR relationships for major-major transitions
        if type1 == 'major' and type2 == 'major':
            interval = (root2 - root1) % 12
            if interval == 4:  # Major third up: C -> E (through Em intermediate)
                return 'L'
            elif interval == 8:  # Minor sixth up: C -> Ab (through Am intermediate)  
                return 'R'
            elif interval == 3:  # Minor third up: C -> Eb (through Cm intermediate)
                return 'P'
            elif interval == 9:  # Major sixth up: C -> A (direct relative relationship)
                return 'R'
            elif interval == 5:  # Fourth up: C -> F (through multiple steps)
                return 'L'
            elif interval == 7:  # Fifth up: C -> G (through multiple steps)
                return 'R'
        
        # Extended PLR relationships for minor-minor transitions  
        if type1 == 'minor' and type2 == 'minor':
            interval = (root2 - root1) % 12
            if interval == 3:  # Minor third up: Am -> Cm (through C intermediate)
                return 'L'
            elif interval == 9:  # Major sixth up: Am -> F#m (through F# intermediate)
                return 'R'
            elif interval == 4:  # Major third up: Am -> C#m (through C# intermediate)
                return 'P'
            elif interval == 8:  # Minor sixth up: Am -> Fm (through F intermediate)
                return 'L'
            elif interval == 5:  # Fourth up: Am -> Dm (through D intermediate)
                return 'R'
            elif interval == 7:  # Fifth up: Am -> Em (through E intermediate)
                return 'L'
        
        # Fallback: Use most direct transformation path
        # This should rarely happen with proper PLR coverage
        major_to_minor_distance = abs(root1 - root2) % 12
        if major_to_minor_distance <= 6:
            if major_to_minor_distance <= 2:
                return 'L'  # Close interval, likely leading-tone
            elif major_to_minor_distance <= 4:
                return 'P'  # Medium interval, parallel motion
            else:
                return 'R'  # Distant interval, relative motion
        else:
            # Use complement distance
            comp_distance = 12 - major_to_minor_distance
            if comp_distance <= 2:
                return 'L'
            elif comp_distance <= 4:
                return 'P' 
            else:
                return 'R'

    def _calculate_harmonic_metrics(self, triads: List[Dict], transformations: List[str]) -> Dict:
        """Calculate comprehensive harmonic metrics"""
        if not triads:
            return {}
        
        # Extract centroids in Tonnetz space
        centroids = np.array([t['centroid'] for t in triads])
        
        # 1. Overall harmonic center (geometric centroid)
        overall_centroid = np.mean(centroids, axis=0)
        
        # 2. Dominant key (most frequent root)
        roots = [t['root'] for t in triads]
        dominant_key = max(set(roots), key=roots.count)
        
        # 3. Centroid stability (offset standard deviation)
        distances_from_center = np.linalg.norm(centroids - overall_centroid, axis=1)
        centroid_stability = np.std(distances_from_center)
        
        # 4. Harmonic path length (total distance traveled)
        path_length = 0
        for i in range(1, len(centroids)):
            path_length += np.linalg.norm(centroids[i] - centroids[i-1])
        
        # 5. Tonal area (convex hull area or variance)
        if len(centroids) > 2:
            try:
                from scipy.spatial import ConvexHull
                hull = ConvexHull(centroids)
                tonal_area = hull.volume  # In 2D, volume is area
            except:
                # Fallback to variance-based area
                tonal_area = np.var(centroids, axis=0).sum()
        else:
            tonal_area = np.var(centroids, axis=0).sum()
        
        # 6. PLR transformation frequencies
        plr_counts = {'P': 0, 'L': 0, 'R': 0}
        for trans in transformations:
            if trans in plr_counts:
                plr_counts[trans] += 1
        
        return {
            'overall_centroid': overall_centroid.tolist(),
            'dominant_key': self.note_names[dominant_key],
            'centroid_stability': float(centroid_stability),
            'harmonic_path_length': float(path_length),
            'tonal_area': float(tonal_area),
            'plr_transformation_counts': plr_counts,
            'num_frames': len(triads)
        }

    def _calculate_weighted_harmonic_metrics(self, major_sim: np.ndarray, minor_sim: np.ndarray) -> Dict:
        """
        Calculate harmonic metrics weighted by triad similarity for audio analysis.

        Reference:
            Harte, C., Sandler, M., & Gasser, M. (2006).
            Detecting harmonic change in musical audio.

        Mathematical formulation:
            centroid_weighted[t] = sum_k( S(k,t) * pos(k) ) / sum_k( S(k,t) )
            where S(k,t) is similarity of triad k at frame t,
                  pos(k) is the 2D Tonnetz position of triad k.

        Parameters:
            major_sim: (12, T) major triad similarity matrix
            minor_sim: (12, T) minor triad similarity matrix
        """
        n_frames = major_sim.shape[1]
        if n_frames == 0:
            return {}

        # Build position matrix: (24, 2) for all major + minor triads
        positions = np.zeros((24, 2))
        for root in range(12):
            positions[root] = self.major_triads[root]['centroid']
            positions[12 + root] = self.minor_triads[root]['centroid']

        # Combine similarities: (24, T)
        all_sim = np.vstack([major_sim, minor_sim])

        # Vectorized weighted centroid: positions.T @ all_sim / sum(all_sim)
        # positions: (24, 2), all_sim: (24, T)
        # weighted_sum: (2, T) = positions.T @ all_sim
        weighted_sum = positions.T @ all_sim  # (2, T)
        total_weight = np.sum(all_sim, axis=0, keepdims=True)  # (1, T)
        total_weight = np.maximum(total_weight, 1e-8)  # avoid division by zero
        weighted_centroids = (weighted_sum / total_weight).T  # (T, 2)

        # 1. Overall harmonic center (weighted)
        overall_centroid = np.mean(weighted_centroids, axis=0)

        # 2. Centroid stability (weighted)
        distances_from_center = np.linalg.norm(weighted_centroids - overall_centroid, axis=1)
        centroid_stability = np.std(distances_from_center)

        # 3. Harmonic path length (weighted) - vectorized
        if n_frames > 1:
            diffs = np.diff(weighted_centroids, axis=0)
            path_length = float(np.sum(np.linalg.norm(diffs, axis=1)))
        else:
            path_length = 0.0

        # 4. Tonal area (weighted)
        if n_frames > 2:
            try:
                from scipy.spatial import ConvexHull
                hull = ConvexHull(weighted_centroids)
                tonal_area = hull.volume
            except:
                tonal_area = np.var(weighted_centroids, axis=0).sum()
        else:
            tonal_area = 0

        return {
            'weighted_overall_centroid': overall_centroid.tolist(),
            'weighted_centroid_stability': float(centroid_stability),
            'weighted_harmonic_path_length': float(path_length),
            'weighted_tonal_area': float(tonal_area),
        }

    def _compute_librosa_features(self, chroma: np.ndarray) -> Dict[str, Any]:
        """
        Compute standard 6D Tonal Centroids using librosa implementation.
        
        Reference:
            Harte, C., Sandler, M., & Gasser, M. (2006).
            Detecting harmonic change in musical audio.
            In Proceedings of the 1st ACM workshop on Audio and music
            computing multimedia (pp. 21-26).
        
        The 6D tonnetz space represents:
            Dim 0-1: Fifth axis (perfect fifth = 7 semitones)
            Dim 2-3: Minor third axis (3 semitones)
            Dim 4-5: Major third axis (4 semitones)
        
        Args:
            chroma: Raw chroma features (12, T)
            
        Returns:
            Dict containing raw time-series and summary statistics.
        """
        # 1. L1 normalization for probability distribution interpretation
        # This ensures the centroid falls within the tonal simplex
        chroma_norm = librosa.util.normalize(chroma, norm=1, axis=0)
        
        # 2. Compute 6D Tonnetz via librosa
        # librosa.feature.tonnetz projects chroma onto 6 sin/cos basis functions
        tonnetz_6d = librosa.feature.tonnetz(chroma=chroma_norm)
        # Shape: (6, T)
        
        # 3. Calculate summary statistics for tabular output
        # Global mean vector (tonal center)
        centroid_mean = np.mean(tonnetz_6d, axis=1)
        # Standard deviation (harmonic variability on each axis)
        centroid_std = np.std(tonnetz_6d, axis=1)
        
        # 4. Trajectory length in 6D space (total harmonic movement)
        if tonnetz_6d.shape[1] > 1:
            diffs = np.diff(tonnetz_6d, axis=1)
            frame_distances = np.linalg.norm(diffs, axis=0)
            trajectory_length = float(np.sum(frame_distances))
        else:
            trajectory_length = 0.0
        
        return {
            # Raw time-series (for advanced analysis)
            "tonnetz_signal_raw": tonnetz_6d,  # (6, T) array
            # Per-axis means (tonal center position)
            "tonnetz_signal_fifth_x": float(centroid_mean[0]),
            "tonnetz_signal_fifth_y": float(centroid_mean[1]),
            "tonnetz_signal_minor_x": float(centroid_mean[2]),
            "tonnetz_signal_minor_y": float(centroid_mean[3]),
            "tonnetz_signal_major_x": float(centroid_mean[4]),
            "tonnetz_signal_major_y": float(centroid_mean[5]),
            # Per-axis standard deviations
            "tonnetz_signal_fifth_std": float(centroid_std[0]),
            "tonnetz_signal_minor_std": float(centroid_std[2]),
            "tonnetz_signal_major_std": float(centroid_std[4]),
            # Aggregate complexity metrics
            "tonnetz_signal_complexity": float(np.mean(centroid_std)),
            "tonnetz_signal_trajectory_length": trajectory_length
        }

    def run(self) -> pd.DataFrame:
        """
        Run Tonnetz analysis based on configuration.

        Supports dual-stream analysis:
        - Semantic: Dual-track triad smoothing (median + HMM) with PLR transformations
        - Signal: Librosa standard 6D tonal centroid features

        Output controlled by include_* flags from config.output section.

        Dual-Track Architecture (mirrors ChordAnalyzer pattern):
            Track 1 (Median): similarity -> argmax -> median_filter -> PLR -> metrics
                Output prefix: tonnetz_med_*
            Track 2 (HMM):    similarity -> softmax -> Viterbi -> PLR -> metrics
                Output prefix: tonnetz_hmm_*

        Reference:
            Cho, T. & Bello, J. P. (2014). IEEE/ACM TASLP, 22(2), 477-492.
            Cohn, R. (1998). Journal of Music Theory, 42(2), 167-180.
        """
        try:
            # 1. Load audio and extract chroma (common step)
            y, sr = self.load_audio()
            chroma = self._extract_chroma_features(y, sr)

            n_frames = chroma.shape[1]

            result_dict = {
                'file_path': self.audio_path,
                'tonnetz_num_frames': n_frames
            }

            # 2. Semantic Analysis: Dual-Track (Median + HMM)
            if self.enable_semantic:
                major_sim, minor_sim = self._calculate_triad_similarities(chroma)

                # --- Track 1: Median-smoothed argmax ---
                med_triads = self._find_dominant_triads_median(major_sim, minor_sim)
                med_transformations = self._calculate_plr_transformations(med_triads)
                med_metrics = self._calculate_harmonic_metrics(med_triads, med_transformations)

                # --- Track 2: HMM Viterbi ---
                hmm_triads = self._find_dominant_triads(major_sim, minor_sim)
                hmm_transformations = self._calculate_plr_transformations(hmm_triads)
                hmm_metrics = self._calculate_harmonic_metrics(hmm_triads, hmm_transformations)

                # --- Weighted metrics (track-independent, based on raw similarities) ---
                weighted_metrics = self._calculate_weighted_harmonic_metrics(major_sim, minor_sim)

                # Format Track 1 (Median) outputs
                med_plr = med_metrics.get('plr_transformation_counts', {'P': 0, 'L': 0, 'R': 0})
                result_dict.update({
                    'tonnetz_med_dominant_key': med_metrics.get('dominant_key', 'C'),
                    'tonnetz_med_harmonic_path_length': med_metrics.get('harmonic_path_length', 0),
                    'tonnetz_med_centroid_stability': med_metrics.get('centroid_stability', 0),
                    'tonnetz_med_tonal_area': med_metrics.get('tonal_area', 0),
                    'tonnetz_med_plr_P': med_plr.get('P', 0),
                    'tonnetz_med_plr_L': med_plr.get('L', 0),
                    'tonnetz_med_plr_R': med_plr.get('R', 0),
                    'tonnetz_med_n_transformations': len(med_transformations),
                })

                # Format Track 2 (HMM) outputs
                hmm_plr = hmm_metrics.get('plr_transformation_counts', {'P': 0, 'L': 0, 'R': 0})
                result_dict.update({
                    'tonnetz_hmm_dominant_key': hmm_metrics.get('dominant_key', 'C'),
                    'tonnetz_hmm_harmonic_path_length': hmm_metrics.get('harmonic_path_length', 0),
                    'tonnetz_hmm_centroid_stability': hmm_metrics.get('centroid_stability', 0),
                    'tonnetz_hmm_tonal_area': hmm_metrics.get('tonal_area', 0),
                    'tonnetz_hmm_plr_P': hmm_plr.get('P', 0),
                    'tonnetz_hmm_plr_L': hmm_plr.get('L', 0),
                    'tonnetz_hmm_plr_R': hmm_plr.get('R', 0),
                    'tonnetz_hmm_n_transformations': len(hmm_transformations),
                })

                # Weighted metrics (shared, not track-specific)
                if self.include_weighted_metrics:
                    result_dict.update({
                        'tonnetz_weighted_path_length': weighted_metrics.get('weighted_harmonic_path_length', 0),
                        'tonnetz_weighted_centroid_stability': weighted_metrics.get('weighted_centroid_stability', 0),
                        'tonnetz_weighted_tonal_area': weighted_metrics.get('weighted_tonal_area', 0),
                    })

                # Triads (optional, can be large)
                if self.include_triads:
                    result_dict['tonnetz_med_triads'] = med_triads
                    result_dict['tonnetz_hmm_triads'] = hmm_triads

                # Similarity matrices (optional, very large)
                if self.include_similarities:
                    result_dict['tonnetz_major_similarities'] = major_sim
                    result_dict['tonnetz_minor_similarities'] = minor_sim

                # Transformations sequence (optional)
                if self.include_transformations:
                    result_dict['tonnetz_med_transformations'] = med_transformations
                    result_dict['tonnetz_hmm_transformations'] = hmm_transformations

                # Dual-track diagnostic logging
                if self.include_dual_track_diagnostics and n_frames > 1:
                    hop_length = self.hop_length
                    duration_sec = n_frames * hop_length / sr
                    med_changes = sum(
                        1 for i in range(1, len(med_triads))
                        if med_triads[i]['root'] != med_triads[i-1]['root']
                        or med_triads[i]['type'] != med_triads[i-1]['type']
                    )
                    hmm_changes = sum(
                        1 for i in range(1, len(hmm_triads))
                        if hmm_triads[i]['root'] != hmm_triads[i-1]['root']
                        or hmm_triads[i]['type'] != hmm_triads[i-1]['type']
                    )
                    med_rate = med_changes / duration_sec if duration_sec > 0 else 0.0
                    hmm_rate = hmm_changes / duration_sec if duration_sec > 0 else 0.0
                    print(f"[TonnetzAnalyzer Diagnostics - Dual Track]")
                    print(f"  frames={n_frames}, duration={duration_sec:.1f}s")
                    print(f"  med_change_rate_hz  = {med_rate:.4f} ({med_changes} changes)")
                    print(f"  hmm_change_rate_hz  = {hmm_rate:.4f} ({hmm_changes} changes)")
                    print(f"  med_unique_triads   = {len(set((t['root'], t['type']) for t in med_triads))}")
                    print(f"  hmm_unique_triads   = {len(set((t['root'], t['type']) for t in hmm_triads))}")

            else:
                # Provide empty placeholders for downstream compatibility
                for prefix in ['med', 'hmm']:
                    result_dict.update({
                        f'tonnetz_{prefix}_dominant_key': None,
                        f'tonnetz_{prefix}_harmonic_path_length': 0,
                        f'tonnetz_{prefix}_centroid_stability': 0,
                        f'tonnetz_{prefix}_tonal_area': 0,
                        f'tonnetz_{prefix}_plr_P': 0,
                        f'tonnetz_{prefix}_plr_L': 0,
                        f'tonnetz_{prefix}_plr_R': 0,
                        f'tonnetz_{prefix}_n_transformations': 0,
                    })
                if self.include_triads:
                    result_dict['tonnetz_med_triads'] = []
                    result_dict['tonnetz_hmm_triads'] = []
                if self.include_transformations:
                    result_dict['tonnetz_med_transformations'] = []
                    result_dict['tonnetz_hmm_transformations'] = []

            # 3. Signal Analysis (Librosa Standard 6D Tonnetz)
            if self.enable_signal:
                signal_features = self._compute_librosa_features(chroma)
                # Remove raw array if not requested
                if not self.include_signal_raw:
                    signal_features.pop('tonnetz_signal_raw', None)
                result_dict.update(signal_features)

            return pd.DataFrame([result_dict])

        except Exception as e:
            # Return error result with all expected columns
            error_result = {
                'file_path': self.audio_path,
                'error': str(e),
                'tonnetz_num_frames': 0,
            }

            # Add semantic placeholders if enabled
            if self.enable_semantic:
                for prefix in ['med', 'hmm']:
                    error_result.update({
                        f'tonnetz_{prefix}_dominant_key': 'C',
                        f'tonnetz_{prefix}_harmonic_path_length': 0,
                        f'tonnetz_{prefix}_centroid_stability': 0,
                        f'tonnetz_{prefix}_tonal_area': 0,
                        f'tonnetz_{prefix}_plr_P': 0,
                        f'tonnetz_{prefix}_plr_L': 0,
                        f'tonnetz_{prefix}_plr_R': 0,
                        f'tonnetz_{prefix}_n_transformations': 0,
                    })
                error_result.update({
                    'tonnetz_weighted_path_length': 0,
                    'tonnetz_weighted_centroid_stability': 0,
                    'tonnetz_weighted_tonal_area': 0,
                })
                if self.include_triads:
                    error_result['tonnetz_med_triads'] = []
                    error_result['tonnetz_hmm_triads'] = []
                if self.include_transformations:
                    error_result['tonnetz_med_transformations'] = []
                    error_result['tonnetz_hmm_transformations'] = []
                if self.include_similarities:
                    error_result['tonnetz_major_similarities'] = np.zeros((12, 1))
                    error_result['tonnetz_minor_similarities'] = np.zeros((12, 1))

            # Add signal placeholders if enabled
            if self.enable_signal:
                error_result.update({
                    'tonnetz_signal_fifth_x': 0.0,
                    'tonnetz_signal_fifth_y': 0.0,
                    'tonnetz_signal_minor_x': 0.0,
                    'tonnetz_signal_minor_y': 0.0,
                    'tonnetz_signal_major_x': 0.0,
                    'tonnetz_signal_major_y': 0.0,
                    'tonnetz_signal_fifth_std': 0.0,
                    'tonnetz_signal_minor_std': 0.0,
                    'tonnetz_signal_major_std': 0.0,
                    'tonnetz_signal_complexity': 0.0,
                    'tonnetz_signal_trajectory_length': 0.0,
                })
                if self.include_signal_raw:
                    error_result['tonnetz_signal_raw'] = np.zeros((6, 1))

            return pd.DataFrame([error_result]) 