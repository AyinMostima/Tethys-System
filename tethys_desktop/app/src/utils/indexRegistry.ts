/**
 * Index Registry for Sensitivity Analysis UI
 * 
 * Mirrors the Python index_registry.py for frontend configuration.
 * Provides categorization of all acoustic/soundscape indices.
 */

// Complete index categories matching backend index_registry.py
export const INDEX_CATEGORIES: Record<string, string[]> = {
  // H-T Metrics (Tethys Core)
  harmonic_topology: [
    'F12_1_raw', 'F12_2_raw', 'F12_3_raw', 'F12_4_raw', 'F12_5_raw', 'F12_6_raw',
    'F12_1_norm', 'F12_2_norm', 'F12_3_norm', 'F12_4_norm', 'F12_5_norm', 'F12_6_norm',
    'H_delta_zscore', 'H_consonance_score',
    'H_F1_consonance', 'H_F2_consonance', 'H_F3_consonance',
    'H_F4_consonance', 'H_F5_consonance', 'H_F6_consonance'
  ],
  temporal_event: [
    'T_event_density', 'T_n_events', 'T_novelty_energy', 'T_novelty_energy2'
  ],

  // Soundscape Ecology (MAAD)
  soundscape_core: [
    'NDSI', 'BI', 'AnthroEnergy', 'BioEnergy', 'rBA'
  ],
  entropy: [
    'Hf', 'Ht', 'H_Havrda', 'H_Renyi', 'H_pairedShannon', 'H_gamma', 'H_GiniSimpson'
  ],
  complexity: [
    'ACI', 'TFSD', 'RAOQ', 'AGI'
  ],
  diversity: [
    'ADI', 'AEI'
  ],
  temporal: [
    'ZCR', 'MEANt', 'VARt', 'SKEWt', 'KURTt', 'ACTtFraction', 'ACTtCount', 'EVNtFraction'
  ],
  spectral: [
    'MEANf', 'VARf', 'SKEWf', 'KURTf', 'LEQf', 'SNRf', 'BGNf', 'ENRf'
  ],
  activity: [
    'ACTspFract', 'ACTspCount', 'EVNspFract', 'EVNspCount', 'nROI', 'aROI', 'NBPEAKS'
  ],

  // MIR Metrics
  chord: [
    'chord_tonic', 'chord_quality', 'chord_inscalar',
    'chord_entropy', 'chord_change_rate'
  ],
  tempo: [
    'bpm_mean', 'bpm_std', 'tempogram_stability',
    'plp_peak_count_spectrum', 'plp_peak_count_complex',
    'novelty_spectrum_mean', 'novelty_complex_mean'
  ],
  dissonance: [
    'sensity_of_dissonance', 'dissonance_std', 'dissonance_max', 'dissonance_range'
  ],
  musical: [
    'Key', 'key_confidence', 'Tempo_Estimates', 'Onsets', 'onset_count'
  ],

  // ML-based Classification
  birdnet: [
    'birdnet_species_count', 'birdnet_confidence_mean',
    'birdnet_confidence_std', 'birdnet_confidence_max',
    'bird_1', 'confidence_1', 'bird_2', 'confidence_2',
    'bird_3', 'confidence_3', 'bird_4', 'confidence_4',
    'bird_5', 'confidence_5'
  ],
  yamnet: [
    'yamnet_top_class', 'yamnet_top_score',
    'yamnet_class_1', 'yamnet_score_1',
    'yamnet_class_2', 'yamnet_score_2',
    'yamnet_class_3', 'yamnet_score_3'
  ],

  // Tonnetz
  tonnetz: [
    'harmonic_centroid_mean', 'harmonic_centroid_std',
    'harmonic_centroid_x', 'harmonic_centroid_y',
    'harmonic_stability', 'harmonic_path_length',
    'plr_count', 'rp_count', 'lp_count',
    'tonal_area_coverage', 'tonal_area_convex_hull'
  ]
};

// Category display names - use actual descriptive names, not H/T abbreviations
export const CATEGORY_DISPLAY_NAMES: Record<string, string> = {
  harmonic_topology: 'Fourier Balance (Harmonic)',
  temporal_event: 'Event Density (Temporal)',
  soundscape_core: 'Soundscape Ecology',
  entropy: 'Entropy Indices',
  complexity: 'Complexity Indices',
  diversity: 'Diversity Indices',
  temporal: 'Temporal Statistics',
  spectral: 'Spectral Statistics',
  activity: 'Activity Detection',
  chord: 'Chord Analysis',
  tempo: 'Tempo Analysis',
  dissonance: 'Dissonance Metrics',
  musical: 'Musical Features',
  birdnet: 'BirdNET Species',
  yamnet: 'YAMNet Classes',
  tonnetz: 'Tonnetz Topology'
};

// Helper functions
export function getAllIndices(): string[] {
  const allIndices: string[] = [];
  for (const indices of Object.values(INDEX_CATEGORIES)) {
    allIndices.push(...indices);
  }
  return [...new Set(allIndices)];
}

export function getIndicesByCategory(category: string): string[] {
  return INDEX_CATEGORIES[category] || [];
}

export function getCategoryForIndex(indexName: string): string {
  for (const [category, indices] of Object.entries(INDEX_CATEGORIES)) {
    if (indices.includes(indexName)) {
      return category;
    }
  }
  return 'unknown';
}

export function getAllCategories(): string[] {
  return Object.keys(INDEX_CATEGORIES);
}

export function getCategoryCount(category: string): number {
  return (INDEX_CATEGORIES[category] || []).length;
}

export function getTotalIndexCount(): number {
  return getAllIndices().length;
}
