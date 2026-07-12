"""
Tests for Pitch Profile Analyzer features in ChordAnalyzer.
"""
import numpy as np
import pytest
from unittest.mock import MagicMock, patch
from tethys_system.analyzer.chord import ChordAnalyzer, calculate_frame_threshold, _otsu_threshold_numpy, CHROMA_LABELS

class TestThresholding:
    def test_otsu_threshold_bimodal(self):
        """Test Otsu threshold on a clear bimodal distribution."""
        # Class 1: mean 20, var small
        # Class 2: mean 80, var small
        np.random.seed(42)
        data = np.concatenate([np.random.normal(20, 2, 50), np.random.normal(80, 2, 50)])
        thresh = _otsu_threshold_numpy(data)
        # Threshold should be between the distributions (roughly > 22 and < 78)
        # Note: argmax might pick the start of the plateau (valley), which is fine as long as it separates.
        assert 22 <= thresh <= 78
        
    def test_otsu_threshold_flat(self):
        """Test Otsu on flat data (should fallback gracefully)."""
        data = np.ones(20) * 10
        thresh = _otsu_threshold_numpy(data)
        # Should likely return the unique value or mean
        assert thresh == 10

    def test_adaptive_std(self):
        """Test adaptive standard deviation threshold."""
        frame = np.array([10, 10, 10, 10, 20])
        # mean=12, std=4
        # thresh = 12 + 1.0 * 4 = 16
        thresh = calculate_frame_threshold(frame, method='adaptive_std', param=1.0)
        assert abs(thresh - 16.0) < 0.01

    def test_top_k(self):
        """Test Top-K thresholding."""
        frame = np.array([1, 2, 3, 4, 10, 9, 8, 5, 6, 7, 11, 12])
        # Top 3 are 12, 11, 10.
        # Threshold should be 10 (the 3rd largest value).
        thresh = calculate_frame_threshold(frame, method='top_k', param=3)
        assert thresh == 10

class TestPitchProfileIntegration:
    @pytest.fixture
    def mock_config(self):
        config = MagicMock()
        # Mock recursive structure properly
        # Using a helper to allow .chaining access
        
        # Base input/global/analyzer structure
        config.input.audio_dir = "data"
        config.input.file_extension = ".wav"
        config.global_.denoising.enabled = False
        
        # Chord analyzer config
        chord_cfg = MagicMock()
        chord_cfg.enabled = True
        
        # Pitch tracking specific config
        pitch_cfg = MagicMock()
        pitch_cfg.enabled = True
        pitch_cfg.threshold_method = 'top_k' 
        pitch_cfg.threshold_value = 1
        pitch_cfg.smoothing_method = 'median'
        pitch_cfg.smoothing_window = 3
        chord_cfg.pitch_tracking = pitch_cfg
        
        # Other chord config sections
        chord_cfg.stft = None
        chord_cfg.pcset = None
        chord_cfg.chroma_backend = "librosa_chroma_stft"
        chord_cfg.template.harmonic_decay = 0.9
        chord_cfg.template.include_nonchord = False
        
        # FIX: Explicitly set HMM values to avoid MagicMock being passed as string
        hmm_cfg = MagicMock()
        hmm_cfg.enabled = False
        hmm_cfg.observation_method = 'softmax'
        hmm_cfg.observation_temperature = 1.0
        chord_cfg.hmm = hmm_cfg
        
        chord_cfg.filtering.enabled = False
        chord_cfg.compute_fourier_balance = False
        
        config.analyzer.chord = chord_cfg
        
        return config

    @patch('tethys_system.utils.audio.load_audio')
    @patch('tethys_system.core.chroma_backend.compute_chroma_unified')
    def test_run_with_pitch_tracking(self, mock_chroma, mock_load, mock_config):
        # Setup mocks
        mock_load.return_value = (np.zeros(1000), 22050)
        
        # Create a synthetic chromagram (12 bins, 10 frames)
        # Frame 0: bin 0 active (C=0)
        # Frame 1: bin 0, 7 active (C, G)
        chroma = np.zeros((12, 10))
        # Add some noise
        chroma += 0.01
        
        # Strong signals
        chroma[0, 0] = 1.0 
        chroma[0, 1] = 1.0; chroma[7, 1] = 1.0
        
        # With smoothing window 3 (median), peaks might be eroded if not persistent?
        # Median of [0.01, 1.0, 1.0] is 1.0. 
        # Let's make the signal persistent enough to survive median(3)
        # Signal at frame 0,1,2 for C
        chroma[0, 0:3] = 1.0
        
        mock_chroma.return_value = (chroma, None)
        
        analyzer = ChordAnalyzer(config=mock_config, audio_path="dummy.wav")
        result = analyzer.run()
        
        # Verify output columns exist
        assert 'dominant_pitches' in result.columns
        assert 'active_pitch_count' in result.columns
        assert 'chroma_smoothed' in result.columns # Should return smoothed if calculated
        
        # Verify content type
        pitches = result['dominant_pitches'].iloc[0]
        counts = result['active_pitch_count'].iloc[0]
        
        assert isinstance(pitches, list)
        assert len(pitches) == 10
        
        # Check that we detected 'C' in the first few frames
        # Frame 1 (middle of 0,1,2 window) should definitely have C
        # Note: top_k=1, so we expect exactly 1 pitch if logic works
        # (Though if multiple bins equal max, we assume logic picks all >= thresh)
        # If top_k returns value of Kth, checks >= thresh.
        
        # Verify frame 1 has 'C'
        frame_1_pitches = pitches[1]
        assert 'C' in frame_1_pitches
