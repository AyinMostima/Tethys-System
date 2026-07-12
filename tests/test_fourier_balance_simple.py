#!/usr/bin/env python
"""
Simple test script for Fourier Balance analysis
Tests the functionality without complex dependencies
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from tethys_system.analyzer.fourier_balance import FourierBalanceAnalyzer, analyze_fourier_balance


def test_basic_functionality():
    """Test basic Fourier Balance functionality"""
    print("Testing basic Fourier Balance functionality...")
    
    # Create analyzer
    analyzer = FourierBalanceAnalyzer()
    
    # Test 1: Single pitch class (C major chord)
    print("\n1. Testing C major chord...")
    c_major = np.zeros(12)
    c_major[[0, 4, 7]] = 1.0  # C, E, G
    
    normalized_c_major = analyzer.normalize_chroma_frame(c_major)
    balances = analyzer.calculate_all_balances(normalized_c_major)
    print(f"C major chord balances: {balances}")
    
    # Test 2: Whole-tone scale
    print("\n2. Testing whole-tone scale...")
    whole_tone = np.zeros(12)
    whole_tone[[0, 2, 4, 6, 8, 10]] = 1.0  # C whole-tone scale
    
    normalized_wt = analyzer.normalize_chroma_frame(whole_tone)
    wt_balances = analyzer.calculate_all_balances(normalized_wt)
    print(f"Whole-tone scale balances: {wt_balances}")
    print(f"Balance 6 (whole-tone balance): {wt_balances[6]:.4f}")
    
    # Test 3: Chromatic scale (all equal)
    print("\n3. Testing chromatic scale...")
    chromatic = np.ones(12)
    normalized_chromatic = analyzer.normalize_chroma_frame(chromatic)
    chromatic_balances = analyzer.calculate_all_balances(normalized_chromatic)
    print(f"Chromatic scale balances: {chromatic_balances}")
    
    # Test 4: Sample analysis with time series
    print("\n4. Testing sample analysis...")
    num_frames = 5
    chroma_matrix = np.zeros((12, num_frames))
    
    # Fill with C major scale progression
    c_major_scale = [0, 2, 4, 5, 7, 9, 11]
    for t in range(num_frames):
        for pc in c_major_scale:
            chroma_matrix[pc, t] = 0.5 + 0.5 * np.random.random()
    
    # Analyze without the convenience function to test the class methods directly
    Fn_sample, Fn_sample_mean = analyzer.analyze_sample_fourier_balance(chroma_matrix)
    
    print(f"Sample frames analyzed: {len(Fn_sample)}")
    print(f"Sample mean balances: {Fn_sample_mean}")
    
    # Test 5: Full analysis with formatted results
    print("\n5. Testing formatted results...")
    results = analyzer.format_results(Fn_sample, Fn_sample_mean)
    
    print(f"Analysis method: {results['analysis_info']['method']}")
    print(f"Number of frames: {results['num_frames']}")
    print("Balance interpretations:")
    for b in range(1, 7):
        interpretation = results['balance_statistics'][b]['interpretation']
        mean_val = results['balance_statistics'][b]['mean']
        print(f"  F{b}: {mean_val:.4f} - {interpretation}")
    
    print("\n✅ All tests completed successfully!")
    return True


if __name__ == "__main__":
    try:
        test_basic_functionality()
        print("\n🎉 All Fourier Balance tests passed!")
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1) 