import { defineStore } from "pinia";
import { ref, computed } from "vue";
import { api } from "@/api/client";

export interface AnalyzerConfig {
  enabled: boolean;
  [key: string]: any;
}

export interface TethysConfig {
  input: {
    audio_dir: string;
    file_extension: string;
  };
  global: {
    device: "cpu" | "cuda";
    seed: number;
    gain: number;
    vadc: number;
    sensitivity: number;
    // lat/lon removed - now site-specific in Site.latitude/Site.longitude
    denoising: {
      enabled: boolean;
    };
    checkpoint_path: string;
    failed_files_checkpoint: string;
    checkpoint_guard?: {
      enabled: boolean;
    };
    batch_size: number;
    batch_output_format: "pkl" | "xlsx";
    processing: {
      num_workers: number;
    };
  };
  analyzer: {
    acoustic: AnalyzerConfig;
    yamnet: AnalyzerConfig;
    chord: AnalyzerConfig;
    birdnet: AnalyzerConfig;
    musical: AnalyzerConfig;
    dissonance: AnalyzerConfig;
    tempo: AnalyzerConfig;
    harmonic_topology: AnalyzerConfig;
    eventfulness: AnalyzerConfig;
    chroma: AnalyzerConfig;
    tonnetz: AnalyzerConfig;
    segmented: AnalyzerConfig;
  };
  analysis?: {
    sensitivity?: {
      enabled: boolean;
      method?: string;
      parallel_sites?: number;
      desktop_safe_mode?: {
        enabled?: boolean;
        max_tasks?: number;
      };
      compute_ci?: boolean;
      output_dir?: string;
      max_variants?: number;
      use_unified?: boolean;
      ts_statistics?: string;
      include_duration?: boolean;
      validate?: boolean;
      fail_on_validation_error?: boolean;
      subset?: {
        n_files: number;
        seed?: number;
        strategy?: string;
      };
      grid?: Record<string, any>;
      parameter_grid?: Record<string, any>;
      indices?: {
        include_all?: boolean;
        include?: string[];
        categories?: Record<string, string[]>;  // Supports any category including H-T, ML, MIR indices
        use_categories?: string[];
      };
      noise_robustness?: {
        enabled?: boolean;
        snr_levels_db?: number[];
        noise_types?: string[];
        n_trials?: number;
        seed?: number;
      };
      t_threshold_scan?: {
        enabled?: boolean;
        height_methods?: string[];
        min_distances_sec?: number[];
      };
      bayesian?: {
        n_calls?: number;
        n_initial_points?: number;
        objective?: string;
        acq_func?: string;
      };
      sobol?: {
        n_samples?: number;
        calc_second_order?: boolean;
        target_metric?: string;
        seed?: number;
        param_space?: Record<string, [number, number]>;
      };
      morris?: {
        n_trajectories?: number;
        num_levels?: number;
        target_metric?: string;
        seed?: number;
        param_space?: Record<string, [number, number]>;
      };
      defined_scenarios?: Record<string, any>;
      ml_comparison?: {
        enabled?: boolean;
        analyzers?: string[];
        metrics?: string[];
      };
      dtw_comparison?: {
        enabled?: boolean;
        method?: string;
        window_ratio?: number;
        normalization?: string;
        ts_columns?: string[];
      };
      stability_rating?: {
        enabled?: boolean;
        primary_metrics?: string[];
        thresholds?: {
          excellent_corr?: number;
          good_corr?: number;
          marginal_corr?: number;
        };
      };
      visualization?: {
        enabled?: boolean;
        generate_dashboard?: boolean;
        generate_detail_plots?: boolean;
        output_format?: string;
        dpi?: number;
        plot_types?: string[];
      };
      report?: {
        enabled?: boolean;
        format?: string;
        generate_si_table?: boolean;
        include_plots?: boolean;
        export_formats?: string[];
      };
    };
    collinearity?: {
      enabled: boolean;
      h_col?: string;
      t_col?: string;
      control_cols?: string[];
      extended_controls?: {
        enabled?: boolean;
        cols?: string[];
      };
      n_cv_folds?: number;
    };
    [key: string]: any;
  };
}

// Preset Order Management for Manual Sorting and Priority-Based Loading
export interface PresetOrderItem {
  id: string;
  name: string;
  priority: number;
  enabled: boolean;
}

export interface PresetOrderScheme {
  id: string;
  name: string;
  description: string;
  items: PresetOrderItem[];
  created_at: string;
  updated_at: string;
}

export interface PresetInfo {
  name: string;
  description: string;
  analyzers_enabled: number;
}

// Default config matching tethys_system.utils.config.ConfigBuilder._create_default_config()
// and all analyzer sub-configurations matching tethys_system.analyzer.* implementations
const defaultConfig: TethysConfig = {
  input: {
    audio_dir: "data",
    file_extension: ".wav",
  },
  global: {
    device: "cpu",
    seed: 42,
    gain: 1.0,
    vadc: 5.0,
    sensitivity: -35.0,
    // lat/lon removed - use Site.latitude/Site.longitude
    denoising: {
      enabled: false,
    },
    checkpoint_path: "",  // Let backend determine based on output_dir
    failed_files_checkpoint: "",  // Let backend determine based on output_dir
    checkpoint_guard: {
      enabled: true,
    },
    batch_size: 2,
    batch_output_format: "pkl",
    processing: {
      num_workers: 1,
    },
  },
  analyzer: {
    acoustic: {
      enabled: true,
      include_per_bin_indices: true,
      temporal: {
        db_threshold: 3,
        reject_duration: 0.01,
      },
      spectrogram: {
        window: "hann",
        nperseg: 1024,
        noverlap_ratio: 0.5,
      },
      frequency_limits: {
        low: [0, 1500],
        mid: [1500, 8000],
        high: [8000, 20000],
      },
      mask: {
        param1: 6,
        param2: 0.5,
      },
      r_compatible: "soundecology",
      verbose: false,
    },
    yamnet: {
      enabled: true,
      include_top_classes: true,
      include_all_scores: false,
      include_embeddings: false,
      parameters: {
        top_k: 5,
        confidence_threshold: 0.1,
        max_segments: 30,
      },
    },
    chord: {
      enabled: true,
      stft: {
        n_fft: 4096,
        hop_length: 512,
        win_length: 2048,
        window: "hann",
        center: true,
      },
      filtering: {
        enabled: false,
        highpass_cutoff: 100,
        lowpass_cutoff: 10000,
        filter_order: 4,
      },
      tuning: {
        reference_frequency: 440.0,
        enable_tuning: true,
      },
      template: {
        harmonic_decay: 0.6,
        include_nonchord: false,
      },
      hmm: {
        enabled: true,
        target_chord_duration_sec: 2.0,
        self_transition_prob: null,
        observation_method: "softmax",
        observation_temperature: 2.0,
        initial_distribution: "uniform",
      },
      chroma_backend: "librosa_chroma_stft",
      pcset: {
        f_min: 55.0,
        f_max: 1760.0,
        rounding: "nearest",
      },
      compute_fourier_balance: false,
    },
    birdnet: {
      enabled: true,
      parameters: {
        min_confidence: 0.1,
        max_detections: 5,
        overlap: 0,
      },
      include_time_info: false,
      include_all_detections: false,
      aggregate_method: "confidence",
    },
    musical: {
      enabled: true,
      include_key: true,
      include_tempo: true,
      include_onsets: true,
      parameters: {
        fps_tempo: 100,
        fps_onset: 100,
        onset_peak_threshold: 0.5,
        onset_pre_avg: 0.1,
        onset_post_avg: 0.1,
      },
    },
    dissonance: {
      enabled: true,
      fft: {
        hop_length: 2048,
        n_fft: 4096,
      },
      dissonance_function: {
        sigma: 15,
        peak_frequency: 33,
      },
      peak_detection: {
        threshold_ratio: 0.1,
        delta_ratio: 0.5,
        pre_max: 10,
        post_max: 10,
        pre_avg: 10,
        post_avg: 10,
        wait: 5,
      },
      analysis: {
        include_time_series: false,
        include_statistics: true,
        normalize_output: true,
      },
    },
    tempo: {
      enabled: true,
      n_fft: 1024,
      hop_length: 256,
      gamma_spectral: 100.0,
      gamma_complex: 10.0,
      local_average_frames_spectral: 10,
      local_average_frames_complex: 40,
      normalize: true,
      tempogram_window_length: 500,
      tempogram_hop_length: 10,
      tempo_min: 30,
      tempo_max: 600,
      tempogram_autocorr_norm: false,
      plp_peak_prominence: 0.02,
      plp_peak_distance: null,
      plp_tempo_constrained: false,
      plp_tempo_constrained_min: 60,
      plp_tempo_constrained_max: 200,
    },
    harmonic_topology: {
      enabled: true,
      stft: {
        n_fft: 4096,
        hop_length: 2048,
        window: "hann",
        center: false,
      },
      pcset: {
        f_ref: 440.0,
        f_min: 55.0,
        f_max: null,
        rounding: "nearest",
      },
      chroma: {
        power: 2.0,
        log_gamma: null,
      },
      // Changed from "global_sum" to "frame_robust" per sensitivity report (global_sum causes instability)
      aggregation: "frame_robust",
      // Changed from "max" to "l2" per sensitivity report (max causes +326% drift)
      norm: "l2",
      semitone_shift: 0,
      h_delta_zscore: false,
      // Robust aggregation: trimmed mean ratio for frame_robust mode
      trim_ratio: 0.1,
      // Generalized F(N,b) parameters: N in F(N,b), default 12-TET
      n_pitch_classes: 12,
      balances: [1, 2, 3, 4, 5, 6],
      // Quality gating for THP output reliability
      quality_gating: {
        enabled: true,
        spectral_flatness_threshold: 0.8,
        topK_mass_threshold: 0.4,
        topK: 3,
      },
      output: {
        include_raw: true,
        include_normalized: true,
        include_h_metrics: true,
        include_thp_tmi: true,
        include_reliability_flag: true,
        include_qc_metrics: true,
        include_stability_metrics: true,
      },
    },
    eventfulness: {
      enabled: true,
      novelty: {
        stft: {
          n_fft: 2048,
          hop_length: 256,
          window: "hann",
          center: false,
        },
        // Frontend selection: "log" (default) or "pcen"
        frontend: "log",
        // PCEN parameters (used when frontend="pcen")
        pcen: {
          gain: 0.98,
          bias: 2.0,
          power: 0.5,
          time_constant: 0.4,
          eps: 1e-6,
        },
        power: 2.0,
        log_gamma: 10.0,
        smooth_frames: 3,
        normalize: true,
        coverage_eps: 0.001,
      },
      peaks: {
        height_method: "mean",
        height_fixed: null,
        height_scale: 1.0,
        min_distance_sec: 0.1,
        prominence: null,
      },
    },
    chroma: {
      enabled: false,
      backend: "librosa_chroma_stft",
      n_fft: 4096,
      hop_length: 2048,
      window: "hann",
      center: true,
      f_ref: 440.0,
      norm: null,
    },
    tonnetz: {
      enabled: false,
      stft: {
        n_fft: 4096,
        hop_length: 1024,
        n_chroma: 12,
      },
      semantic: {
        frame_rate: 10,
        centroid_window: 50,
        path_smoothing: 3,
        hmm_transition_probability: 0.5,
      },
      enable_semantic_analysis: true,
      enable_signal_analysis: true,
      output: {
        include_triads: false,
        include_similarities: false,
        include_transformations: false,
        include_weighted_metrics: true,
        include_persistence: false,
        include_signal_analysis: true,
      },
    },
    segmented: {
      enabled: false,
      compute: {
        full_record: true,
        per_segment: true,
      },
      segmentation: {
        method: "fixed_window",
        fixed_window_sec: 60.0,
        fixed_hop_sec: 60.0,
        min_segment_sec: 5.0,
        max_segments: 100,
      },
      segment_analyzers: ["harmonic_topology", "acoustic", "eventfulness"],
      metric_overrides: {},
      output: {
        format: "nested_dict",
        include_segment_boundaries: true,
      },
    },
  },
  analysis: {
    sensitivity: {
      enabled: false,
      method: "grid",
      parallel_sites: 1,
      desktop_safe_mode: { enabled: true, max_tasks: 30 },
      compute_ci: true,
      output_dir: "outputs/sensitivity",
      max_variants: 30,
      use_unified: true,
      ts_statistics: "basic",
      include_duration: false,
      validate: false,
      fail_on_validation_error: false,
      subset: {
        n_files: 10,
        seed: 42,
        strategy: "random",
      },
      grid: {
        "analyzer.eventfulness.peaks.height_method": [
          "mean",
          "median",
          "p75",
          "mad",
        ],
        "analyzer.eventfulness.peaks.min_distance_sec": [0.05, 0.1, 0.2],
        "analyzer.harmonic_topology.norm": ["l2", "max", "l1"],
        "analyzer.harmonic_topology.aggregation": ["frame_robust", "global_sum", "frame_mean"],
        "analyzer.harmonic_topology.semitone_shift": [0, 1, -1],
      },
      parameter_grid: {
        acoustic: {
          "spectrogram.nperseg": [512, 1024, 2048, 4096],
          "spectrogram.noverlap_ratio": [0.25, 0.5, 0.75],
          "temporal.db_threshold": [-30, -20, -10, -3],
        },
        harmonic_topology: {
          "stft.n_fft": [2048, 4096, 8192],
          "chroma.power": [1.0, 2.0, 3.0],
          norm: ["l2", "max", "l1"],
          aggregation: ["frame_robust", "global_sum", "frame_mean"],
        },
        eventfulness: {
          "peaks.height_method": ["mean", "median", "p75", "mad"],
          "peaks.min_distance_sec": [0.05, 0.1, 0.2],
          "novelty.log_gamma": [5.0, 10.0, 20.0, 50.0],
        },
      },
      indices: {
        include_all: false,
        include: ["NDSI", "ACI", "ADI"],
        categories: {
          soundscape_core: ["NDSI", "BI", "AnthroEnergy", "BioEnergy", "rBA"],
          entropy: ["Hf", "Ht", "H_Havrda", "H_Renyi", "H_pairedShannon"],
          complexity: ["ACI", "TFSD", "RAOQ", "AGI"],
          diversity: ["ADI", "AEI"],
          temporal: ["ZCR", "MEANt", "VARt", "SKEWt", "KURTt"],
          spectral: ["MEANf", "VARf", "SKEWf", "KURTf", "LEQf", "SNRf"],
          activity: ["ACTspFract", "ACTspCount", "EVNspFract", "EVNspCount"],
        },
        use_categories: [],
      },
      noise_robustness: {
        enabled: false,
        snr_levels_db: [40, 30, 20, 10, 5],
        noise_types: ["white", "pink", "brown"],
        n_trials: 3,
        seed: 42,
      },
      t_threshold_scan: {
        enabled: false,
        height_methods: ["mean", "median", "p75", "mad"],
        min_distances_sec: [0.05, 0.1, 0.2],
      },
      bayesian: {
        n_calls: 20,
        n_initial_points: 5,
        objective: "stability",
        acq_func: "gp_hedge",
      },
      ml_comparison: {
        enabled: false,
        analyzers: ["birdnet", "yamnet"],
        metrics: [
          "species_jaccard",
          "top_species_match",
          "confidence_mean_delta",
        ],
      },
      dtw_comparison: {
        enabled: false,
        method: "fast",
        window_ratio: 0.1,
        normalization: "zscore",
        ts_columns: ["tempogram", "dissonance", "novelty"],
      },
      stability_rating: {
        enabled: true,
        primary_metrics: ["T_event_density", "F12_5_raw", "NDSI", "ACI"],
        thresholds: {
          excellent_corr: 0.98,
          good_corr: 0.95,
          marginal_corr: 0.9,
        },
      },
      visualization: {
        enabled: true,
        generate_dashboard: true,
        generate_detail_plots: false,
        output_format: "png",
        dpi: 150,
      },
      defined_scenarios: {},
    },
    collinearity: {
      enabled: false,
      h_col: "F12_5_raw",
      t_col: "T_event_density",
      control_cols: ["duration_s"],
      extended_controls: {
        enabled: false,
        cols: ["LEQf", "MEANf", "VARf"],
      },
      n_cv_folds: 5,
    },
  },
};

export const useConfigStore = defineStore("config", () => {
  // State
  const config = ref<TethysConfig>(JSON.parse(JSON.stringify(defaultConfig)));
  const isDirty = ref(false);
  const presets = ref<PresetInfo[]>([]);
  const presetsLoading = ref(false);
  const currentPreset = ref<string | null>(null);
  const presetOrderSchemes = ref<PresetOrderScheme[]>([]);
  const currentPresetOrderScheme = ref<string | null>(null);

  // Preset selection state (persisted across tab switches)
  // Using Array instead of Set for better Vue reactivity
  const selectedPresets = ref<string[]>([]);
  const manualPresetOrder = ref<string[]>([]);

  // Computed
  const enabledAnalyzers = computed(() => {
    return Object.entries(config.value.analyzer)
      .filter(([_, cfg]) => cfg.enabled)
      .map(([name]) => name);
  });

  // Actions
  // Deep merge utility for priority-based preset loading
  function mergeDeep(target: any, source: any): any {
    const output = { ...target };
    if (isObject(target) && isObject(source)) {
      Object.keys(source).forEach((key) => {
        if (isObject(source[key])) {
          if (!(key in target)) {
            Object.assign(output, { [key]: source[key] });
          } else {
            output[key] = mergeDeep(target[key], source[key]);
          }
        } else {
          Object.assign(output, { [key]: source[key] });
        }
      });
    }
    return output;
  }

  function isObject(item: any): boolean {
    return item && typeof item === "object" && !Array.isArray(item);
  }

  // Priority-based preset loading
  // Presets are loaded in priority order (0 = highest priority)
  // Higher priority presets override lower priority settings
  async function loadPresetsByPriority(schemeId: string): Promise<void> {
    const scheme = presetOrderSchemes.value.find((s) => s.id === schemeId);
    if (!scheme) {
      console.error(`Preset order scheme ${schemeId} not found`);
      return;
    }

    // Filter enabled items and sort by priority (lowest number = highest priority)
    const enabledItems = scheme.items
      .filter((item) => item.enabled)
      .sort((a, b) => a.priority - b.priority);

    if (enabledItems.length === 0) {
      console.warn("No enabled presets in scheme");
      return;
    }

    console.log(
      "[Priority Loading] Starting with items:",
      enabledItems.map((i) => i.name),
    );

    try {
      // Load all presets in priority order
      const loadedConfigs: Array<{ name: string; config: TethysConfig }> = [];
      for (const item of enabledItems) {
        const response = await api.getPreset(item.name);
        if (response.data) {
          // API returns { name, config, description, ... } so extract config specifically
          const presetConfig = (response.data as any).config || response.data;
          loadedConfigs.push({
            name: item.name,
            config: presetConfig as TethysConfig,
          });
        }
      }

      if (loadedConfigs.length === 0) {
        console.error("[Priority Loading] No presets could be loaded");
        return;
      }

      // Start with the LOWEST priority preset (last in sorted order)
      // Then merge higher priority ones on top, so highest priority (priority 0) wins
      let mergedConfig = JSON.parse(JSON.stringify(loadedConfigs[loadedConfigs.length - 1].config));

      // Merge from second-to-last back to first (highest priority overrides)
      for (let i = loadedConfigs.length - 2; i >= 0; i--) {
        mergedConfig = mergeDeep(mergedConfig, loadedConfigs[i].config);
      }

      // Remove location fields from global config (site-specific)
      if (mergedConfig.global) {
        delete (mergedConfig.global as any).lat;
        delete (mergedConfig.global as any).lon;
      }

      // Apply the merged config
      config.value = mergedConfig;
      currentPresetOrderScheme.value = schemeId;
      isDirty.value = false;

      console.log(
        `[Priority Loading] Loaded ${loadedConfigs.length} presets by priority order:`,
        loadedConfigs.map((p) => p.name).join(" -> "),
      );
    } catch (e) {
      console.error("Failed to load presets by priority:", e);
    }
  }

  // Preset order scheme management
  function loadPresetOrderSchemes(): void {
    try {
      const stored = localStorage.getItem("tethys_preset_order_schemes");
      if (stored) {
        presetOrderSchemes.value = JSON.parse(stored);
      }
    } catch (e) {
      console.error("Failed to load preset order schemes:", e);
    }
  }

  function savePresetOrderSchemes(): void {
    try {
      localStorage.setItem(
        "tethys_preset_order_schemes",
        JSON.stringify(presetOrderSchemes.value),
      );
    } catch (e) {
      console.error("Failed to save preset order schemes:", e);
    }
  }

  function createPresetOrderScheme(
    name: string,
    description: string,
  ): PresetOrderScheme {
    const newScheme: PresetOrderScheme = {
      id: `scheme_${Date.now()}`,
      name,
      description,
      items: [],
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    presetOrderSchemes.value.push(newScheme);
    savePresetOrderSchemes();
    return newScheme;
  }

  function updatePresetOrderScheme(
    schemeId: string,
    updates: Partial<PresetOrderScheme>,
  ): void {
    const index = presetOrderSchemes.value.findIndex((s) => s.id === schemeId);
    if (index !== -1) {
      presetOrderSchemes.value[index] = {
        ...presetOrderSchemes.value[index],
        ...updates,
        updated_at: new Date().toISOString(),
      };
      savePresetOrderSchemes();
    }
  }

  function deletePresetOrderScheme(schemeId: string): void {
    const index = presetOrderSchemes.value.findIndex((s) => s.id === schemeId);
    if (index !== -1) {
      presetOrderSchemes.value.splice(index, 1);
      if (currentPresetOrderScheme.value === schemeId) {
        currentPresetOrderScheme.value = null;
      }
      savePresetOrderSchemes();
    }
  }

  async function fetchPresets() {
    presetsLoading.value = true;
    try {
      const response = await api.getPresets();
      if (response.data) {
        presets.value = (response.data as any[]).map((p: any) => ({
          name: p.name || p,
          description: p.description || "",
          analyzers_enabled: p.analyzers_enabled || 0,
        }));
      }
    } catch (e) {
      console.error("Failed to fetch presets:", e);
    } finally {
      presetsLoading.value = false;
    }
  }

  function updateConfig<K extends keyof TethysConfig>(
    section: K,
    key: string,
    value: any,
  ) {
    const sectionData = config.value[section] as any;
    if (sectionData && key in sectionData) {
      sectionData[key] = value;
      isDirty.value = true;
    }
  }

  function updateAnalyzer(
    analyzer: keyof TethysConfig["analyzer"],
    updates: Partial<AnalyzerConfig>,
  ) {
    config.value.analyzer[analyzer] = {
      ...config.value.analyzer[analyzer],
      ...updates,
    };
    isDirty.value = true;
  }

  function toggleAnalyzer(analyzer: keyof TethysConfig["analyzer"]) {
    config.value.analyzer[analyzer].enabled =
      !config.value.analyzer[analyzer].enabled;
    isDirty.value = true;
  }

  function resetToDefault() {
    config.value = JSON.parse(JSON.stringify(defaultConfig));
    isDirty.value = false;
    currentPreset.value = null;
  }

  async function loadPreset(presetName: string) {
    try {
      const response = await api.getPreset(presetName);
      if (response.data) {
        // API returns { name, config, description, ... } so extract config specifically
        const presetConfig = (response.data as any).config || response.data;
        config.value = presetConfig as TethysConfig;
        currentPreset.value = presetName;
        isDirty.value = false;
      }
    } catch (e) {
      console.error(`Failed to load preset ${presetName}:`, e);
    }
  }

  function loadFromProject(projectConfig: TethysConfig) {
    config.value = JSON.parse(JSON.stringify(projectConfig));
    isDirty.value = false;
    currentPreset.value = null;
  }

  function saveConfig() {
    isDirty.value = false;
    console.log("Saving config:", config.value);
  }

  // Alias for project isolation
  const resetConfig = resetToDefault;

  // Register store globally for project isolation
  const storeExport = {
    // State
    config,
    isDirty,
    presets,
    presetsLoading,
    currentPreset,
    presetOrderSchemes,
    currentPresetOrderScheme,
    selectedPresets,
    manualPresetOrder,
    // Computed
    enabledAnalyzers,
    // Actions
    fetchPresets,
    updateConfig,
    updateAnalyzer,
    toggleAnalyzer,
    resetToDefault,
    resetConfig, // Alias for project isolation
    loadPreset,
    loadFromProject,
    saveConfig,
    loadPresetsByPriority,
    loadPresetOrderSchemes,
    savePresetOrderSchemes,
    createPresetOrderScheme,
    updatePresetOrderScheme,
    deletePresetOrderScheme,
  };

  // Register globally for project isolation
  (window as any).__configStore = storeExport;

  return storeExport;
});
