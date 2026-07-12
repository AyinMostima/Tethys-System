import pytest
import numpy as np
from tethys_system.analyzer.fourier_balance import FourierBalanceAnalyzer, analyze_fourier_balance


class TestFourierBalanceAnalyzer:
    """Test cases for Fourier Balance Analyzer"""
    
    def setup_method(self):
        """Setup test fixtures"""
        self.analyzer = FourierBalanceAnalyzer()
        
        # Create test chroma data (C major scale)
        self.test_frames = 5
        self.chroma_test = np.zeros((12, self.test_frames))
        c_major_pcs = [0, 2, 4, 5, 7, 9, 11]  # C major scale pitch classes
        
        for t in range(self.test_frames):
            for pc in c_major_pcs:
                self.chroma_test[pc, t] = 0.8 + 0.2 * np.random.random()
    
    def test_analyzer_initialization(self):
        """Test analyzer initialization"""
        assert self.analyzer.num_pitch_classes == 12
        assert self.analyzer.num_balances == 6
    
    def test_normalize_chroma_frame(self):
        """Test chroma frame normalization"""
        frame = np.array([1, 0, 2, 0, 1, 0, 0, 3, 0, 1, 0, 0])
        normalized = self.analyzer.normalize_chroma_frame(frame)
        
        # Check if maximum value is 1.0 (new normalization method)
        assert np.isclose(np.max(normalized), 1.0)
        
        # Check if proportions are maintained relative to max value
        expected = frame / np.max(frame)
        np.testing.assert_array_almost_equal(normalized, expected)
    
    def test_normalize_chroma_global(self):
        """Test global chroma normalization"""
        global_chroma = np.array([5, 0, 10, 0, 3, 0, 0, 15, 0, 8, 0, 0])
        normalized = self.analyzer.normalize_chroma_global(global_chroma)
        
        # Check if maximum value is 1.0
        assert np.isclose(np.max(normalized), 1.0)
        
        # Check if proportions are maintained relative to max value
        expected = global_chroma / np.max(global_chroma)
        np.testing.assert_array_almost_equal(normalized, expected)
    
    def test_normalize_zero_frame(self):
        """Test normalization of zero frame"""
        zero_frame = np.zeros(12)
        normalized = self.analyzer.normalize_chroma_frame(zero_frame)
        
        # Should return zero vector
        np.testing.assert_array_equal(normalized, np.zeros(12))
    
    def test_calculate_single_balance(self):
        """Test single balance calculation"""
        # Test with uniform distribution
        uniform_weights = np.ones(12) / 12
        
        for b in range(1, 7):
            balance_value = self.analyzer.calculate_single_balance(uniform_weights, b)
            assert isinstance(balance_value, float)
            assert balance_value >= 0
    
    def test_calculate_all_balances(self):
        """Test calculation of all balances"""
        weights = np.array([1, 0, 1, 0, 1, 0, 0, 1, 0, 1, 0, 1]) / 6.0 # C major chord (normalized)
        balances = self.analyzer.calculate_all_balances(weights)
        
        assert len(balances) == 6
        assert all(1 <= k <= 6 for k in balances.keys())
        assert all(isinstance(v, float) and v >= 0 for v in balances.values())
    
    def test_balance_number_validation(self):
        """Test balance number validation"""
        weights = np.ones(12) / 12
        
        # Valid balance numbers should work
        for b in range(1, 7):
            self.analyzer.calculate_single_balance(weights, b)
        
        # Invalid balance numbers should raise ValueError
        with pytest.raises(ValueError):
            self.analyzer.calculate_single_balance(weights, 0)
        
        with pytest.raises(ValueError):
            self.analyzer.calculate_single_balance(weights, 7)
    
    def test_pitch_weights_validation(self):
        """Test pitch weights validation"""
        # Wrong length should raise ValueError
        with pytest.raises(ValueError):
            wrong_weights = np.ones(11)  # Should be 12
            self.analyzer.calculate_single_balance(wrong_weights, 1)
    
    def test_analyze_sample_fourier_balance(self):
        """Test full sample analysis"""
        Fn_sample, Fn_sample_mean = self.analyzer.analyze_sample_fourier_balance(self.chroma_test)
        
        # Check Fn_sample structure
        assert len(Fn_sample) == self.test_frames
        assert all(len(frame_balances) == 6 for frame_balances in Fn_sample)
        assert all(all(1 <= k <= 6 for k in frame_balances.keys()) for frame_balances in Fn_sample)
        
        # Check Fn_sample_mean structure  
        assert len(Fn_sample_mean) == 6
        assert all(1 <= k <= 6 for k in Fn_sample_mean.keys())
        assert all(isinstance(v, float) and v >= 0 for v in Fn_sample_mean.values())

    def test_analyzer_run_equivalent(self):
        """ Test that the formatted analysis result is equivalent to direct calculation """
        Fn_sample, Fn_sample_mean = self.analyzer.analyze_sample_fourier_balance(self.chroma_test)
        results = self.analyzer.format_results(Fn_sample, Fn_sample_mean)

        global_chroma = np.sum(self.chroma_test, axis=1)
        global_normalized = self.analyzer.normalize_chroma_global(global_chroma)
        direct_mean_balances = self.analyzer.calculate_all_balances(global_normalized)

        for b in range(1, 7):
            assert np.isclose(results['Fn_sample_mean'][b], direct_mean_balances[b])

    def test_chroma_matrix_validation(self):
        """Test chroma matrix validation"""
        # Wrong shape should raise ValueError
        wrong_chroma = np.random.random((11, 5))  # Should be (12, T)
        
        with pytest.raises(ValueError):
            self.analyzer.analyze_sample_fourier_balance(wrong_chroma)
    
    def test_get_balance_interpretation(self):
        """Test balance interpretation"""
        for b in range(1, 7):
            interpretation = self.analyzer.get_balance_interpretation(b)
            assert isinstance(interpretation, str)
            assert len(interpretation) > 0
        
        # Unknown balance should return default message
        unknown = self.analyzer.get_balance_interpretation(99)
        assert unknown == "Unknown balance"
    
    def test_format_results(self):
        """Test results formatting"""
        Fn_sample, Fn_sample_mean = self.analyzer.analyze_sample_fourier_balance(self.chroma_test)
        results = self.analyzer.format_results(Fn_sample, Fn_sample_mean)
        
        # Check required fields
        required_fields = ['Fn_sample', 'Fn_sample_mean', 'num_frames', 
                          'balance_statistics', 'analysis_info']
        assert all(field in results for field in required_fields)
        
        # Check analysis info
        info = results['analysis_info']
        assert info['method'] == 'Ian Quinn Fourier Balance Theory'
        assert info['num_pitch_classes'] == 12
        assert info['num_balances'] == 6
        assert info['unit'] == 'dimensionless (normalized)'
        
        # Check statistics
        stats = results['balance_statistics']
        assert len(stats) == 6
        for b in range(1, 7):
            assert b in stats
            stat_fields = ['mean', 'std', 'min', 'max', 'interpretation']
            assert all(field in stats[b] for field in stat_fields)
    
    def test_convenience_function(self):
        """Test convenience function"""
        results = analyze_fourier_balance(self.chroma_test)
        
        # Should return formatted results
        assert isinstance(results, dict)
        assert 'Fn_sample' in results
        assert 'Fn_sample_mean' in results


class TestFourierBalanceSpecialCases:
    """Test special cases for Fourier Balance"""
    
    def setup_method(self):
        self.analyzer = FourierBalanceAnalyzer()
    
    def test_single_pitch_class(self):
        """Test with single pitch class active"""
        single_pc = np.zeros(12)
        single_pc[0] = 1.0  # Only C active
        
        # Normalization of a single active pitch class should result in the same vector
        normalized_pc = self.analyzer.normalize_chroma_frame(single_pc)
        balances = self.analyzer.calculate_all_balances(normalized_pc)
        
        # All balances should be 1.0 for a single pitch class
        for b in range(1, 7):
            assert np.isclose(balances[b], 1.0, atol=1e-4)
    
    def test_chromatic_scale(self):
        """Test with chromatic scale (all pitch classes equal)"""
        chromatic = np.ones(12)
        normalized_chromatic = self.analyzer.normalize_chroma_frame(chromatic)
        
        balances = self.analyzer.calculate_all_balances(normalized_chromatic)
        
        # All balances should be close to 0 for a fully balanced chromatic scale
        for b in range(1, 7):
            assert np.isclose(balances[b], 0.0, atol=1e-10)
    
    def test_whole_tone_scale(self):
        """Test with whole-tone scale"""
        whole_tone = np.zeros(12)
        whole_tone_pcs = [0, 2, 4, 6, 8, 10]  # C whole-tone scale
        for pc in whole_tone_pcs:
            whole_tone[pc] = 1.0  # All active pitches have equal weight
        
        # After normalization, active pitch classes will have value 1.0
        normalized = self.analyzer.normalize_chroma_frame(whole_tone)
        balances = self.analyzer.calculate_all_balances(normalized)
        
        # Balance 6 should be maximized for whole-tone scale
        assert balances[6] > 0.5
        
        # Balance 1 should be relatively small
        assert balances[1] < 0.3 