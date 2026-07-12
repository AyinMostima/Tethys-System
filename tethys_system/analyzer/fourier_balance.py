"""
Fourier Balance Analysis Module

Based on Ian Quinn's Fourier Balance theory, treats the 12 pitch classes (PCs) 
of equal temperament as 12 equally spaced points on a unit circle, 
and calculates the balance degree of pitch distribution through Discrete Fourier Transform (DFT).

This module implements sample Fourier balance calculations, including:
- Fn_sample: Fourier balance values for each time window (list)
- Fn_sample_mean: Average Fourier balance values for the entire sample (scalar)

Mathematical principle:
For a given pitch class distribution vector w = [w_0, w_1, ..., w_11],
the b-th Fourier balance is calculated as:
F_b(w) = sqrt(X_b^2 + Y_b^2)

Where:
X_b = sum(w_p * sin(π * p * b / 6)) for p in 0..11
Y_b = sum(w_p * cos(π * p * b / 6)) for p in 0..11

References:
- Quinn, I. (2007). General Equal-Tempered Harmony Parts 2 and 3
- Amiot, E. (2016). Music Through Fourier Space, Discrete Fourier Transform in Music Theory
"""

import numpy as np
import math
from typing import Dict, List, Tuple, Optional
import logging

# Setup logging
logger = logging.getLogger(__name__)


class FourierBalanceAnalyzer:
    """
    Fourier Balance Analyzer
    
    Implements Ian Quinn's Fourier Balance theory for analyzing symmetry and balance 
    degree of pitch distributions.
    """
    
    def __init__(self):
        """Initialize Fourier balance analyzer"""
        self.num_pitch_classes = 12  # Twelve-tone equal temperament
        self.num_balances = 6  # Number of Fourier balances (F1 to F6)
        
        logger.debug("Fourier balance analyzer initialized")
    
    def calculate_single_balance(self, pitch_weights: np.ndarray, balance_num: int) -> float:
        """
        Calculate single Fourier balance value
        
        Args:
            pitch_weights: 12-dimensional pitch weight vector, each element corresponds to a pitch class weight
            balance_num: Balance number (1-6)
        
        Returns:
            Force value for this balance (dimensionless, normalized by theoretical max)
        
        Raises:
            ValueError: When balance number is not in range 1-6
        """
        if not 1 <= balance_num <= 6:
            raise ValueError(f"Balance number must be between 1-6, current value: {balance_num}")
        
        if len(pitch_weights) != self.num_pitch_classes:
            raise ValueError(f"Pitch weight vector length must be {self.num_pitch_classes}, current length: {len(pitch_weights)}")
        
        # Calculate x-axis resultant force (sine component)
        sum_x = 0.0
        # Calculate y-axis resultant force (cosine component)  
        sum_y = 0.0
        
        for pc in range(self.num_pitch_classes):
            weight = pitch_weights[pc]
            # Calculate angle: π * pc * balance_num / 6
            angle = (math.pi * pc * balance_num) / 6.0
            
            # Calculate vector components (note: coordinate system rotation used in Quinn's theory)
            sum_x += weight * math.sin(angle)
            sum_y += weight * math.cos(angle)
        
        # Calculate resultant force magnitude (Euclidean distance)
        force = math.sqrt(sum_x ** 2 + sum_y ** 2)
        
        return round(force, 4)
    
    def calculate_all_balances(self, pitch_weights: np.ndarray) -> Dict[int, float]:
        """
        Calculate all 6 Fourier balance values
        
        Args:
            pitch_weights: 12-dimensional pitch weight vector
        
        Returns:
            Dictionary containing 6 balance values {1: F1, 2: F2, ..., 6: F6}
        """
        balances = {}
        
        for b in range(1, self.num_balances + 1):
            balances[b] = self.calculate_single_balance(pitch_weights, b)
        
        return balances
    
    def normalize_chroma_frame(self, chroma_frame: np.ndarray) -> np.ndarray:
        """
        Normalize single time frame chroma vector to relative weights (max value = 1)
        Following the reference code normalization method
        
        Args:
            chroma_frame: 12-dimensional chroma vector
        
        Returns:
            Normalized weight vector (max value = 1, maintaining relative proportions)
        """
        if len(chroma_frame) != self.num_pitch_classes:
            raise ValueError(f"Chroma frame length must be {self.num_pitch_classes}, current length: {len(chroma_frame)}")
        
        # Find maximum value
        max_value = np.max(chroma_frame)
        
        if max_value > 0:
            # Normalize by dividing by maximum value (following reference code)
            normalized = chroma_frame / max_value
        else:
            # If all values are 0, return zero vector
            normalized = np.zeros(self.num_pitch_classes)
        
        return normalized
    
    def normalize_chroma_global(self, global_chroma: np.ndarray) -> np.ndarray:
        """
        Normalize global chroma vector (sum across all time frames) to relative weights
        
        Args:
            global_chroma: 12-dimensional global chroma vector (sum across time)
        
        Returns:
            Normalized weight vector (max value = 1, maintaining relative proportions)
        """
        if len(global_chroma) != self.num_pitch_classes:
            raise ValueError(f"Global chroma length must be {self.num_pitch_classes}, current length: {len(global_chroma)}")
        
        # Find maximum value across all pitch classes
        max_value = np.max(global_chroma)
        
        if max_value > 0:
            # Normalize by dividing by maximum value
            normalized = global_chroma / max_value
        else:
            # If all values are 0, return zero vector
            normalized = np.zeros(self.num_pitch_classes)
        
        return normalized
    
    def analyze_sample_fourier_balance(self, chroma_matrix: np.ndarray) -> Tuple[List[Dict[int, float]], Dict[int, float]]:
        """
        Analyze sample Fourier balance
        
        Args:
            chroma_matrix: chroma matrix with shape (12, T), where T is number of time frames
        
        Returns:
            Tuple containing:
            - Fn_sample: List of Fourier balance values for each time window
            - Fn_sample_mean: Average Fourier balance values for the entire sample (global normalization)
        """
        if chroma_matrix.shape[0] != self.num_pitch_classes:
            raise ValueError(f"Chroma matrix first dimension must be {self.num_pitch_classes}, current shape: {chroma_matrix.shape}")
        
        num_frames = chroma_matrix.shape[1]
        
        logger.debug(f"Starting Fourier balance analysis with {num_frames} time frames")
        
        # Step 1: Calculate Fourier balance values for each time frame (frame-wise normalization)
        Fn_sample = []
        
        for t in range(num_frames):
            # Get current frame and normalize by max value in this frame
            frame_chroma = chroma_matrix[:, t]
            normalized_weights = self.normalize_chroma_frame(frame_chroma)
            
            # Calculate all Fourier balance values for this frame
            frame_balances = self.calculate_all_balances(normalized_weights)
            Fn_sample.append(frame_balances)
        
        # Step 2: Calculate global average weights for entire sample (global normalization)
        global_chroma = np.sum(chroma_matrix, axis=1)  # Sum along time axis
        global_normalized = self.normalize_chroma_global(global_chroma)
        
        # Step 3: Calculate Fourier balance values based on global weights
        Fn_sample_mean = self.calculate_all_balances(global_normalized)
        
        logger.debug("Fourier balance analysis completed")
        
        return Fn_sample, Fn_sample_mean
    
    def get_balance_interpretation(self, balance_num: int) -> str:
        """
        Get music theory interpretation for specific Fourier balance.

        IMPORTANT: Mapping MUST match manuscript:
        b=1 Chromaticness, b=2 Minor-second, b=3 Augmented,
        b=4 Diminished-Octatonic, b=5 Diatonicness, b=6 Whole-tone.
        
        Args:
            balance_num: Balance number (1-6)
        
        Returns:
            Music theory meaning of this balance
        """
        from tethys_system.constants.fourier_balances import FOURIER_BALANCES
        meta = FOURIER_BALANCES.get(int(balance_num))
        if meta is None:
            return "Unknown balance"
        return f"{meta.full_name}: {meta.description}"
    
    def format_results(self, Fn_sample: List[Dict[int, float]], 
                      Fn_sample_mean: Dict[int, float]) -> Dict:
        """
        Format analysis results
        
        Args:
            Fn_sample: Fourier balance values for each time window
            Fn_sample_mean: Sample average Fourier balance values
        
        Returns:
            Formatted results dictionary
        """
        # Calculate statistics
        num_frames = len(Fn_sample)
        
        # Calculate time series statistics for each balance
        balance_stats = {}
        for b in range(1, self.num_balances + 1):
            values = [frame[b] for frame in Fn_sample]
            balance_stats[b] = {
                'mean': np.mean(values),
                'std': np.std(values),
                'min': np.min(values),
                'max': np.max(values),
                'interpretation': self.get_balance_interpretation(b)
            }
        
        results = {
            'Fn_sample': Fn_sample,
            'Fn_sample_mean': Fn_sample_mean,
            'num_frames': num_frames,
            'balance_statistics': balance_stats,
            'analysis_info': {
                'method': 'Ian Quinn Fourier Balance Theory',
                'num_pitch_classes': self.num_pitch_classes,
                'num_balances': self.num_balances,
                'unit': 'dimensionless (normalized)',
                'normalization': 'divide_by_theoretical_max_force'
            }
        }
        
        return results


def analyze_fourier_balance(chroma_matrix: np.ndarray) -> Dict:
    """
    Convenience function: analyze Fourier balance of chroma matrix
    
    Args:
        chroma_matrix: chroma feature matrix with shape (12, T)
    
    Returns:
        Dictionary containing Fourier balance analysis results
    """
    analyzer = FourierBalanceAnalyzer()
    Fn_sample, Fn_sample_mean = analyzer.analyze_sample_fourier_balance(chroma_matrix)
    return analyzer.format_results(Fn_sample, Fn_sample_mean)


# Example usage and test functions
if __name__ == "__main__":
    # Set logging level
    logging.basicConfig(level=logging.INFO)
    
    # Create example chroma data (simulate C major scale)
    # C major scale corresponding pitch classes: [0, 2, 4, 5, 7, 9, 11] (C, D, E, F, G, A, B)
    num_frames = 10
    chroma_example = np.zeros((12, num_frames))
    
    # Fill C major scale pitches
    for t in range(num_frames):
        # Simulate different time frame pitch distributions
        c_major_pcs = [0, 2, 4, 5, 7, 9, 11]  # C major scale
        for pc in c_major_pcs:
            chroma_example[pc, t] = np.random.uniform(0.5, 1.0)  # Random intensity
    
    print("Fourier Balance Analysis Example")
    print("=" * 50)
    
    # Execute analysis
    results = analyze_fourier_balance(chroma_example)
    
    # Display results
    print(f"Analyzed frames: {results['num_frames']}")
    print(f"Analysis method: {results['analysis_info']['method']}")
    print(f"Force unit: {results['analysis_info']['unit']}")
    print()
    
    print("Sample average Fourier balance values (Fn_sample_mean):")
    for b, value in results['Fn_sample_mean'].items():
        interpretation = results['balance_statistics'][b]['interpretation']
        print(f"  F{b}: {value:.4f} Lw - {interpretation}")
    print()
    
    print("Time series statistics for each balance:")
    for b, stats in results['balance_statistics'].items():
        print(f"  F{b}: mean={stats['mean']:.4f}, std={stats['std']:.4f}, "
              f"range=[{stats['min']:.4f}, {stats['max']:.4f}]") 