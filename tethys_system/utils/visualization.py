"""
Visualization Utilities for Tethys System

This module provides advanced plotting functions for visualizing the results
of rhythm and tempo analysis, including novelty functions, tempograms, and
Predominant Local Pulse (PLP) analysis.
"""

import numpy as np
import matplotlib.pyplot as plt
from typing import Optional, List, Union

def plot_tempogram_and_novelty(
    novelty_curve: np.ndarray,
    fs_novelty: float,
    tempogram: np.ndarray,
    time_coef: np.ndarray,
    tempo_coef_bpm: np.ndarray,
    title: str = 'Fourier Tempogram Analysis',
    figsize: tuple = (8, 5),
    dpi: int = 100,
    output_path: Optional[str] = None
):
    """
    Visualizes a novelty function and its corresponding Fourier-based tempogram.

    Args:
        novelty_curve (np.ndarray): The 1D novelty function array.
        fs_novelty (float): The sampling rate of the novelty function in Hz.
        tempogram (np.ndarray): The 2D tempogram matrix (Tempo x Time).
        time_coef (np.ndarray): The time axis for the tempogram in seconds.
        tempo_coef_bpm (np.ndarray): The tempo axis for the tempogram in BPM.
        title (str): The main title for the figure.
        figsize (tuple): The size of the figure.
        dpi (int): The resolution of the figure in dots per inch.
        output_path (Optional[str]): Path to save the figure. If None, the plot is shown interactively.
    """
    fig, ax = plt.subplots(2, 2, 
                           gridspec_kw={'width_ratios': [1, 0.05], 'height_ratios': [1, 2]},
                           figsize=figsize, dpi=dpi)

    # --- Plot 1: Novelty Function ---
    time_axis_novelty = np.arange(len(novelty_curve)) / fs_novelty
    ax[0, 0].plot(time_axis_novelty, novelty_curve, color='k')
    ax[0, 0].set_title('Novelty Function')
    ax[0, 0].set_xlabel('Time (s)')
    ax[0, 0].set_ylabel('Amplitude')
    ax[0, 0].set_xlim([time_axis_novelty[0], time_axis_novelty[-1]])
    ax[0, 1].set_axis_off()

    # --- Plot 2: Tempogram ---
    im = ax[1, 0].imshow(tempogram, aspect='auto', origin='lower',
                         extent=[time_coef[0], time_coef[-1], tempo_coef_bpm[0], tempo_coef_bpm[-1]])
    ax[1, 0].set_title('Fourier Tempogram')
    ax[1, 0].set_ylabel('Tempo (BPM)')
    ax[1, 0].set_xlabel('Time (s)')
    fig.colorbar(im, cax=ax[1, 1])

    fig.suptitle(title, fontsize=16)
    plt.tight_layout(rect=[0, 0, 1, 0.96])

    if output_path:
        plt.savefig(output_path, dpi=dpi)
        print(f"Plot saved to: {output_path}")
    else:
        plt.show()

    plt.close(fig) # Close the figure to free memory 


def plot_plp_analysis(
    novelty_curve: np.ndarray,
    plp_curve: np.ndarray,
    fs_novelty: float,
    tempogram: np.ndarray,
    time_coef: np.ndarray,
    tempo_coef_bpm: np.ndarray,
    title: str = 'Predominant Local Pulse (PLP) Analysis',
    peaks_novelty: Optional[np.ndarray] = None,
    peaks_plp: Optional[np.ndarray] = None,
    figsize: tuple = (10, 8),
    dpi: int = 100,
    output_path: Optional[str] = None
):
    """
    Creates a comprehensive multi-panel visualization of PLP analysis results.

    The plot includes:
    1. The original novelty function with its detected peaks.
    2. The calculated PLP function with its detected peaks.
    3. The Fourier tempogram with the dominant local tempo overlaid.

    Args:
        novelty_curve (np.ndarray): The original novelty function.
        plp_curve (np.ndarray): The calculated PLP curve.
        fs_novelty (float): The sampling rate of both novelty and PLP curves.
        tempogram (np.ndarray): The Fourier tempogram matrix.
        time_coef (np.ndarray): The time axis for the tempogram.
        tempo_coef_bpm (np.ndarray): The tempo axis for the tempogram.
        title (str): The main title for the figure.
        peaks_novelty (Optional[np.ndarray]): Indices of peaks in the novelty curve.
        peaks_plp (Optional[np.ndarray]): Indices of peaks in the PLP curve.
        figsize (tuple): The size of the figure.
        dpi (int): The resolution of the figure.
        output_path (Optional[str]): Path to save the figure. If None, shown interactively.
    """
    fig, ax = plt.subplots(3, 2,
                           gridspec_kw={'width_ratios': [1, 0.05], 'height_ratios': [1, 1, 2]},
                           figsize=figsize, dpi=dpi)
    
    time_axis_novelty = np.arange(len(novelty_curve)) / fs_novelty
    
    # --- Plot 1: Novelty Function with Peaks ---
    ax[0, 0].plot(time_axis_novelty, novelty_curve, color='k', label='Novelty')
    if peaks_novelty is not None:
        ax[0, 0].plot(time_axis_novelty[peaks_novelty], novelty_curve[peaks_novelty], 'ro', label='Peaks')
    ax[0, 0].set_title('Novelty Function with Detected Peaks')
    ax[0, 0].set_xlabel('Time (s)')
    ax[0, 0].set_ylabel('Amplitude')
    ax[0, 0].legend(loc='upper right')
    ax[0, 0].set_xlim([time_axis_novelty[0], time_axis_novelty[-1]])
    ax[0, 1].set_axis_off()
    
    # --- Plot 2: PLP Function with Peaks ---
    ax[1, 0].plot(time_axis_novelty, plp_curve, color='b', label='PLP')
    if peaks_plp is not None:
        ax[1, 0].plot(time_axis_novelty[peaks_plp], plp_curve[peaks_plp], 'go', label='Peaks')
    ax[1, 0].set_title('PLP Function with Detected Peaks')
    ax[1, 0].set_xlabel('Time (s)')
    ax[1, 0].set_ylabel('Amplitude')
    ax[1, 0].legend(loc='upper right')
    ax[1, 0].set_xlim([time_axis_novelty[0], time_axis_novelty[-1]])
    ax[1, 1].set_axis_off()
    
    # --- Plot 3: Tempogram with Dominant Local Tempo ---
    dominant_tempo_indices = np.argmax(tempogram, axis=0)
    dominant_tempo_bpm = tempo_coef_bpm[dominant_tempo_indices]
    
    im = ax[2, 0].imshow(tempogram, aspect='auto', origin='lower',
                         extent=[time_coef[0], time_coef[-1], tempo_coef_bpm[0], tempo_coef_bpm[-1]])
    ax[2, 0].plot(time_coef, dominant_tempo_bpm, 'r.', markersize=2, label='Dominant Tempo')
    ax[2, 0].set_title('Fourier Tempogram with Dominant Local Tempo')
    ax[2, 0].set_ylabel('Tempo (BPM)')
    ax[2, 0].set_xlabel('Time (s)')
    ax[2, 0].legend(loc='upper right')
    fig.colorbar(im, cax=ax[2, 1])

    fig.suptitle(title, fontsize=16)
    plt.tight_layout(rect=[0, 0, 1, 0.95])

    if output_path:
        plt.savefig(output_path, dpi=dpi)
        print(f"PLP analysis plot saved to: {output_path}")
    else:
        plt.show()

    plt.close(fig) 