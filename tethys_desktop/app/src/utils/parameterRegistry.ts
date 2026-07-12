/**
 * Parameter Registry for Sensitivity Analysis UI
 * 
 * Mirrors the Python parameter_registry.py for frontend configuration.
 * Defines all tunable parameters for each analyzer with types, ranges,
 * defaults, and descriptions.
 */

export type ParameterType = 'int' | 'float' | 'str';
export type SensitivityLevel = 'HIGH' | 'MEDIUM' | 'LOW';

export interface ParameterSpec {
  type: ParameterType;
  range: (number | string)[];
  default: number | string;
  sensitive: SensitivityLevel;
  description: string;
}

export type AnalyzerParams = Record<string, ParameterSpec>;

// Full parameter registry matching backend parameter_registry.py
export const PARAMETER_REGISTRY: Record<string, AnalyzerParams> = {
  // Acoustic Analyzer (MAAD-based indices)
  acoustic: {
    'spectrogram.nperseg': {
      type: 'int',
      range: [256, 512, 1024, 2048, 4096],
      default: 1024,
      sensitive: 'HIGH',
      description: 'STFT window size (samples). Affects frequency resolution.'
    },
    'spectrogram.noverlap_ratio': {
      type: 'float',
      range: [0.0, 0.25, 0.5, 0.75, 0.875],
      default: 0.5,
      sensitive: 'MEDIUM',
      description: 'Overlap ratio (noverlap = nperseg * ratio). Affects time resolution.'
    },
    'spectrogram.window': {
      type: 'str',
      range: ['hann', 'hamming', 'blackman', 'flattop', 'boxcar'],
      default: 'hann',
      sensitive: 'LOW',
      description: 'Window function. Affects spectral leakage.'
    },
    'temporal.db_threshold': {
      type: 'float',
      range: [-30, -20, -10, -3, 0],
      default: -20,
      sensitive: 'MEDIUM',
      description: 'Activity detection threshold in dB.'
    }
  },

  // Harmonic Topology Analyzer (H metrics)
  harmonic_topology: {
    'stft.n_fft': {
      type: 'int',
      range: [2048, 4096, 8192],
      default: 4096,
      sensitive: 'MEDIUM',
      description: 'FFT size for chroma computation.'
    },
    'stft.hop_length': {
      type: 'int',
      range: [1024, 2048, 4096],
      default: 2048,
      sensitive: 'MEDIUM',
      description: 'Hop length for STFT.'
    },
    'chroma.power': {
      type: 'float',
      range: [0.5, 1.0, 2.0, 3.0, 4.0],
      default: 2.0,
      sensitive: 'MEDIUM',
      description: 'Power exponent for chroma energy weighting.'
    },
    'norm': {
      type: 'str',
      range: ['max', 'sum'],
      default: 'max',
      sensitive: 'LOW',
      description: 'Pitch-class vector normalization method.'
    },
    'aggregation': {
      type: 'str',
      range: ['global_sum', 'frame_mean'],
      default: 'global_sum',
      sensitive: 'MEDIUM',
      description: 'Chroma aggregation strategy.'
    }
  },

  // Eventfulness Analyzer (T metrics)
  eventfulness: {
    'peaks.height_method': {
      type: 'str',
      range: ['mean', 'median', 'p75', 'mad'],
      default: 'mean',
      sensitive: 'HIGH',
      description: 'Method for computing peak detection threshold.'
    },
    'peaks.height_scale': {
      type: 'float',
      range: [0.5, 1.0, 1.5, 2.0],
      default: 1.0,
      sensitive: 'MEDIUM',
      description: 'Multiplier for height threshold.'
    },
    'peaks.min_distance_sec': {
      type: 'float',
      range: [0.05, 0.1, 0.15, 0.2],
      default: 0.1,
      sensitive: 'MEDIUM',
      description: 'Minimum time between detected peaks (seconds).'
    },
    'novelty.log_gamma': {
      type: 'float',
      range: [5.0, 10.0, 20.0, 50.0],
      default: 10.0,
      sensitive: 'MEDIUM',
      description: 'Log compression parameter for novelty.'
    },
    'novelty.smooth_frames': {
      type: 'int',
      range: [1, 3, 5, 7],
      default: 3,
      sensitive: 'LOW',
      description: 'Smoothing window size (frames).'
    }
  },

  // Chord Analyzer
  chord: {
    'stft.n_fft': {
      type: 'int',
      range: [2048, 4096, 8192, 16384],
      default: 4096,
      sensitive: 'MEDIUM',
      description: 'FFT size for chord analysis.'
    },
    'stft.hop_length': {
      type: 'int',
      range: [256, 512, 1024, 2048, 4096],
      default: 512,
      sensitive: 'MEDIUM',
      description: 'Hop length for chord STFT (Muller FMP: 10+ Hz feature rate).'
    },
    'template.harmonic_decay': {
      type: 'float',
      range: [0.5, 0.7, 0.9, 0.95],
      default: 0.9,
      sensitive: 'MEDIUM',
      description: 'Harmonic template decay factor.'
    },
    'hmm.self_transition_prob': {
      type: 'float',
      range: [0.85, 0.90, 0.95, 0.99, 0.999],
      default: 0.9,
      sensitive: 'HIGH',
      description: 'HMM self-transition probability (Cho & Bello 2014: 0.85 default).'
    }
  },

  // Tempo Analyzer
  tempo: {
    'n_fft': {
      type: 'int',
      range: [512, 1024, 2048],
      default: 1024,
      sensitive: 'MEDIUM',
      description: 'FFT size for tempo analysis.'
    },
    'hop_length': {
      type: 'int',
      range: [128, 256, 512],
      default: 256,
      sensitive: 'MEDIUM',
      description: 'Hop length for novelty computation.'
    },
    'plp_peak_prominence': {
      type: 'float',
      range: [0.01, 0.02, 0.05, 0.1],
      default: 0.02,
      sensitive: 'HIGH',
      description: 'Peak prominence threshold for PLP.'
    },
    'tempo_min': {
      type: 'int',
      range: [20, 30, 40, 60],
      default: 30,
      sensitive: 'HIGH',
      description: 'Minimum tempo (BPM) for detection.'
    },
    'tempo_max': {
      type: 'int',
      range: [200, 300, 400, 600],
      default: 600,
      sensitive: 'HIGH',
      description: 'Maximum tempo (BPM) for detection.'
    }
  },

  // Dissonance Analyzer
  dissonance: {
    'fft.n_fft': {
      type: 'int',
      range: [2048, 4096, 8192, 16384],
      default: 4096,
      sensitive: 'HIGH',
      description: 'FFT size for dissonance computation.'
    },
    'fft.hop_length': {
      type: 'int',
      range: [1024, 2048, 4096],
      default: 2048,
      sensitive: 'MEDIUM',
      description: 'Hop length for STFT.'
    },
    'dissonance_function.sigma': {
      type: 'float',
      range: [5, 10, 15, 20, 30],
      default: 15,
      sensitive: 'HIGH',
      description: 'Critical band width parameter.'
    },
    'dissonance_function.peak_frequency': {
      type: 'int',
      range: [20, 33, 40, 50],
      default: 33,
      sensitive: 'MEDIUM',
      description: 'Peak dissonance frequency (Hz).'
    }
  },

  // BirdNET Analyzer
  birdnet: {
    'parameters.min_confidence': {
      type: 'float',
      range: [0.01, 0.05, 0.1, 0.3, 0.5],
      default: 0.1,
      sensitive: 'HIGH',
      description: 'Minimum confidence threshold for detections.'
    },
    'parameters.max_detections': {
      type: 'int',
      range: [1, 3, 5, 10],
      default: 5,
      sensitive: 'LOW',
      description: 'Maximum number of species to return.'
    }
  },

  // YAMNet Analyzer
  yamnet: {
    'parameters.top_k': {
      type: 'int',
      range: [1, 3, 5, 10],
      default: 5,
      sensitive: 'LOW',
      description: 'Number of top classes to return.'
    },
    'parameters.confidence_threshold': {
      type: 'float',
      range: [0.0, 0.1, 0.3, 0.5],
      default: 0.1,
      sensitive: 'HIGH',
      description: 'Minimum confidence for predictions.'
    }
  },

  // Tonnetz Analyzer
  tonnetz: {
    'n_fft': {
      type: 'int',
      range: [2048, 4096, 8192],
      default: 4096,
      sensitive: 'MEDIUM',
      description: 'FFT size for Tonnetz computation.'
    },
    'hop_length': {
      type: 'int',
      range: [512, 1024, 2048],
      default: 1024,
      sensitive: 'MEDIUM',
      description: 'Hop length for chroma.'
    }
  }
};

// Analyzer display names
export const ANALYZER_DISPLAY_NAMES: Record<string, string> = {
  acoustic: 'Acoustic (MAAD)',
  harmonic_topology: 'Harmonic Topology (H)',
  eventfulness: 'Eventfulness (T)',
  chord: 'Chord Analysis',
  tempo: 'Tempo Analysis',
  dissonance: 'Dissonance',
  birdnet: 'BirdNET',
  yamnet: 'YAMNet',
  tonnetz: 'Tonnetz'
};

// Helper functions
export function getParameterSpec(analyzer: string, paramPath: string): ParameterSpec | null {
  const params = PARAMETER_REGISTRY[analyzer];
  if (!params) return null;
  return params[paramPath] || null;
}

export function getAllParameters(analyzer: string): AnalyzerParams {
  return PARAMETER_REGISTRY[analyzer] || {};
}

export function getAvailableAnalyzers(): string[] {
  return Object.keys(PARAMETER_REGISTRY);
}

export function getParameterCount(analyzer: string): number {
  const params = PARAMETER_REGISTRY[analyzer];
  return params ? Object.keys(params).length : 0;
}

export function getSensitivityCounts(analyzer: string): { high: number; medium: number; low: number } {
  const params = PARAMETER_REGISTRY[analyzer] || {};
  let high = 0, medium = 0, low = 0;
  for (const spec of Object.values(params)) {
    if (spec.sensitive === 'HIGH') high++;
    else if (spec.sensitive === 'MEDIUM') medium++;
    else low++;
  }
  return { high, medium, low };
}

// Preset configurations
export type ParameterGridConfig = Record<string, Record<string, (number | string)[]>>;

export const QUICK_TEST_PRESET: ParameterGridConfig = {
  acoustic: {
    'spectrogram.nperseg': [1024, 2048]
  },
  harmonic_topology: {
    'chroma.power': [2.0]
  },
  eventfulness: {
    'peaks.height_method': ['mean', 'median'],
    'peaks.height_scale': [1.0]
  }
};

export const STANDARD_PRESET: ParameterGridConfig = {
  acoustic: {
    'spectrogram.nperseg': [512, 1024, 2048],
    'spectrogram.noverlap_ratio': [0.25, 0.5, 0.75]
  },
  harmonic_topology: {
    'stft.n_fft': [2048, 4096],
    'chroma.power': [1.0, 2.0, 3.0]
  },
  eventfulness: {
    'peaks.height_method': ['mean', 'median', 'p75'],
    'peaks.height_scale': [0.5, 1.0, 1.5],
    'peaks.min_distance_sec': [0.05, 0.1, 0.15]
  },
  chord: {
    'hmm.self_transition_prob': [0.85, 0.90, 0.95, 0.99]
  }
};

export const DEEP_ANALYSIS_PRESET: ParameterGridConfig = {
  acoustic: {
    'spectrogram.nperseg': [256, 512, 1024, 2048, 4096],
    'spectrogram.noverlap_ratio': [0.0, 0.25, 0.5, 0.75, 0.875],
    'spectrogram.window': ['hann', 'hamming', 'blackman'],
    'temporal.db_threshold': [-30, -20, -10, -3]
  },
  harmonic_topology: {
    'stft.n_fft': [2048, 4096, 8192],
    'stft.hop_length': [1024, 2048, 4096],
    'chroma.power': [0.5, 1.0, 2.0, 3.0, 4.0],
    'norm': ['max', 'sum'],
    'aggregation': ['global_sum', 'frame_mean']
  },
  eventfulness: {
    'peaks.height_method': ['mean', 'median', 'p75', 'mad'],
    'peaks.height_scale': [0.5, 1.0, 1.5, 2.0],
    'peaks.min_distance_sec': [0.05, 0.1, 0.15, 0.2],
    'novelty.log_gamma': [5.0, 10.0, 20.0, 50.0],
    'novelty.smooth_frames': [1, 3, 5, 7]
  },
  chord: {
    'stft.n_fft': [2048, 4096, 8192],
    'template.harmonic_decay': [0.5, 0.7, 0.9, 0.95],
    'hmm.self_transition_prob': [0.85, 0.90, 0.95, 0.99, 0.999]
  },
  tempo: {
    'n_fft': [512, 1024, 2048],
    'plp_peak_prominence': [0.01, 0.02, 0.05, 0.1],
    'tempo_min': [20, 30, 40],
    'tempo_max': [300, 400, 600]
  },
  dissonance: {
    'fft.n_fft': [2048, 4096, 8192],
    'dissonance_function.sigma': [5, 10, 15, 20, 30]
  },
  birdnet: {
    'parameters.min_confidence': [0.01, 0.05, 0.1, 0.3, 0.5]
  },
  yamnet: {
    'parameters.confidence_threshold': [0.0, 0.1, 0.3, 0.5]
  }
};

export const PRESETS = {
  quick_test: QUICK_TEST_PRESET,
  standard: STANDARD_PRESET,
  deep_analysis: DEEP_ANALYSIS_PRESET
} as const;
