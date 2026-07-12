<script setup lang="ts">
import { computed } from 'vue'
import { useConfigStore } from '@/stores/config'
import ArrayInput from '../ArrayInput.vue'
import ParameterGridPanel from './sensitivity/ParameterGridPanel.vue'
import SobolMethodConfig from './sensitivity/SobolMethodConfig.vue'
import MorrisMethodConfig from './sensitivity/MorrisMethodConfig.vue'
import { INDEX_CATEGORIES } from '@/utils/indexRegistry'


const configStore = useConfigStore()

// Accessors for safe nested property access
const sensitivityConfig = computed(() => {
  if (!configStore.config.analysis) configStore.config.analysis = {}
  if (!configStore.config.analysis.sensitivity) {
    configStore.config.analysis.sensitivity = {
      enabled: false,
      method: 'grid',
      compute_ci: true,
      output_dir: 'outputs/sensitivity',
      desktop_safe_mode: { enabled: true, max_tasks: 30 },
      parallel_sites: 1,
      // Desktop-safe defaults: keep sensitivity runs small to avoid UI freezes.
      max_variants: 30,
      use_unified: true,
      ts_statistics: 'basic',
      include_duration: false,
      validate: false,
      fail_on_validation_error: false,
      subset: { n_files: 10, seed: 42, strategy: 'random' },
      parameter_grid: {},
      grid: {},
      indices: {
        include_all: false,
        include: [],
        categories: {},
        use_categories: []
      },
      noise_robustness: { enabled: false },
      t_threshold_scan: { enabled: false },
      bayesian: { n_calls: 20, n_initial_points: 5 },
      sobol: { n_samples: 8, calc_second_order: false, target_metric: 'T_event_density', seed: 42 },
      morris: { n_trajectories: 15, num_levels: 4, target_metric: 'T_event_density', seed: 42 },
      ml_comparison: { enabled: false },
      dtw_comparison: { enabled: false },
      stability_rating: { enabled: false },
      visualization: { enabled: false },
      defined_scenarios: {}
    }
  }

  // Ensure newly added desktop controls exist even for older configs.
  const scfg: any = configStore.config.analysis.sensitivity as any
  if (!scfg.desktop_safe_mode || typeof scfg.desktop_safe_mode !== 'object') {
    scfg.desktop_safe_mode = { enabled: true, max_tasks: 30 }
  }
  const safeMax = Number(scfg.desktop_safe_mode.max_tasks)
  if (!Number.isFinite(safeMax) || safeMax < 1) scfg.desktop_safe_mode.max_tasks = 30
  if (scfg.desktop_safe_mode.max_tasks > 300) scfg.desktop_safe_mode.max_tasks = 300

  if (scfg.parallel_sites === undefined || scfg.parallel_sites === null) scfg.parallel_sites = 1
  const ps = Number(scfg.parallel_sites)
  if (!Number.isFinite(ps) || ps < 1) scfg.parallel_sites = 1
  if (scfg.parallel_sites > 10) scfg.parallel_sites = 10

  return configStore.config.analysis.sensitivity
})

const collinearityConfig = computed(() => {
  if (!configStore.config.analysis) configStore.config.analysis = {}
  if (!configStore.config.analysis.collinearity) {
    configStore.config.analysis.collinearity = {
      enabled: false,
      h_col: "H_F5_raw",
      t_col: "T_event_density",
      control_cols: ["duration_s"],
      n_cv_folds: 5
    }
  }
  return configStore.config.analysis.collinearity
})

function updateSensitivity(key: string, value: any) {
  const target = sensitivityConfig.value as any
  const keys = key.split('.')
  if (keys.length === 1) {
    target[key] = value
  } else {
    let obj = target
    for (let i = 0; i < keys.length - 1; i++) {
      if (!obj[keys[i]]) obj[keys[i]] = {}
      obj = obj[keys[i]]
    }
    obj[keys[keys.length - 1]] = value
  }
  configStore.isDirty = true
}

function updateCollinearity(key: string, value: any) {
  const target = collinearityConfig.value as any
  const keys = key.split('.')
  if (keys.length === 1) {
    target[key] = value
  } else {
    let obj = target
    for (let i = 0; i < keys.length - 1; i++) {
      if (!obj[keys[i]]) obj[keys[i]] = {}
      obj = obj[keys[i]]
    }
    obj[keys[keys.length - 1]] = value
  }
  configStore.isDirty = true
}

const methods = [
  { id: 'grid', name: 'Grid Scan', description: 'Exhaustive parameter grid search' },
  { id: 'bayesian', name: 'Bayesian', description: 'Optuna-based Bayesian optimization' },
  { id: 'sobol', name: 'Sobol Indices', description: 'Global sensitivity via Sobol method' },
  { id: 'morris', name: 'Morris', description: 'Elementary effects screening' }
]

const tsStatisticsOptions = ['none', 'basic', 'extended', 'full']
const subsetStrategies = ['random', 'sequential', 'stratified']
const bayesianObjectives = ['stability', 'correlation', 'variance']
const bayesianAcqFuncs = ['gp_hedge', 'EI', 'PI', 'UCB']
const dtwMethods = ['fast', 'exact']
const dtwNormalization = ['zscore', 'minmax', 'none']
const outputFormats = ['png', 'svg', 'pdf']

// Use complete index categories from registry (16 categories)
const indexCategories = INDEX_CATEGORIES

// ML comparison options
const mlAnalyzers = [
  { id: 'birdnet', name: 'BirdNET', description: 'Bird species identification' },
  { id: 'yamnet', name: 'YAMNet', description: 'Audio event classification (521 classes)' }
]
const mlMetrics = [
  { id: 'species_jaccard', name: 'Species Jaccard', description: 'Jaccard similarity of detected species' },
  { id: 'top_species_match', name: 'Top Species Match', description: 'Top-K species overlap rate' },
  { id: 'confidence_mean_delta', name: 'Confidence Delta', description: 'Mean confidence score difference' }
]

// DTW time series columns
const dtwTsColumns = ['tempogram', 'dissonance', 'novelty', 'chroma', 'spectral_contrast']

// P3: Visualization plot types
const plotTypes = [
  { id: 'tornado', name: 'Tornado Plot' },
  { id: 'heatmap', name: 'Heatmap' },
  { id: 'convergence', name: 'Convergence' },
  { id: 'violin', name: 'Violin Plot' },
  { id: 'ranking_bar', name: 'Ranking Bar' }
]

// P3: Report export formats
const exportFormats = ['csv', 'parquet', 'xlsx', 'json']

// Index category helper functions
function isIndexSelected(category: string, index: string): boolean {
  const categories = sensitivityConfig.value.indices?.categories
  if (!categories) return false
  return categories[category]?.includes(index) || false
}

function getCategorySelectionCount(category: string): number {
  const categories = sensitivityConfig.value.indices?.categories
  if (!categories || !categories[category]) return 0
  return categories[category].length
}

function toggleIndex(category: string, index: string, checked: boolean) {
  const existingCategories = sensitivityConfig.value.indices?.categories || {}
  const categories = { ...existingCategories }
  if (!categories[category]) {
    categories[category] = []
  }
  
  if (checked) {
    if (!categories[category].includes(index)) {
      categories[category] = [...categories[category], index]
    }
  } else {
    categories[category] = categories[category].filter((i: string) => i !== index)
  }
  
  updateSensitivity('indices.categories', categories)
}

function selectAllIndices() {
  const categories: Record<string, string[]> = {}
  for (const [category, indices] of Object.entries(indexCategories)) {
    categories[category] = [...indices]
  }
  updateSensitivity('indices.categories', categories)
}

function clearAllIndices() {
  updateSensitivity('indices.categories', {})
}

// P3: Predefined Scenarios
const SCENARIOS: Record<string, Record<string, any>> = {
  quick_test: {
    method: 'grid',
    subset: { n_files: 10, seed: 42, strategy: 'random' },
    max_variants: 20,
    parameter_grid: { acoustic: { 'spectrogram.nperseg': [512, 1024] } }
  },
  standard: {
    method: 'bayesian',
    subset: { n_files: 10, seed: 42, strategy: 'random' },
    max_variants: 30,
    bayesian: { n_calls: 20, n_initial_points: 5, objective: 'stability' }
  },
  deep_analysis: {
    method: 'sobol',
    subset: { n_files: 10, seed: 42, strategy: 'random' },
    max_variants: 30,
    sobol: { n_samples: 16, calc_second_order: false }
  }
}

function applyScenario(scenarioName: string) {
  const scenario = SCENARIOS[scenarioName]
  if (scenario) {
    for (const [key, value] of Object.entries(scenario)) {
      updateSensitivity(key, value)
    }
  }
}
</script>

<template>
  <div class="sensitivity-tab">
    <!-- Main Sensitivity Toggle -->
    <div class="section">
      <div class="section-header-row">
        <h4 class="section-title">Sensitivity Analysis</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.enabled"
            @change="updateSensitivity('enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.enabled" class="methods-list">
        <label
          v-for="method in methods"
          :key="method.id"
          class="method-item"
          :class="{ selected: sensitivityConfig.method === method.id }"
        >
          <input
            type="radio"
            name="sensitivity-method"
            :value="method.id"
            :checked="sensitivityConfig.method === method.id"
            @change="updateSensitivity('method', method.id)"
          />
          <div class="method-info">
            <span class="method-name">{{ method.name }}</span>
            <span class="method-desc">{{ method.description }}</span>
          </div>
        </label>
      </div>
    </div>

    <!-- Basic Settings -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <h4 class="section-title">Basic Settings</h4>
      <div class="settings-grid">
        <div class="setting-item">
          <label>Output Directory</label>
          <input
            type="text"
            :value="sensitivityConfig.output_dir || 'outputs/sensitivity'"
            @change="updateSensitivity('output_dir', ($event.target as HTMLInputElement).value)"
          />
        </div>
        <div class="setting-item">
          <label>Max Variants</label>
          <input
            type="number"
            :value="sensitivityConfig.max_variants ?? (sensitivityConfig.desktop_safe_mode?.max_tasks ?? 30)"
            @change="updateSensitivity('max_variants', parseInt(($event.target as HTMLInputElement).value))"
            min="1" max="300"
          />
        </div>
        <div class="setting-item">
          <label>Use Unified</label>
          <select
            :value="sensitivityConfig.use_unified ? 'true' : 'false'"
            @change="updateSensitivity('use_unified', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Compute CI</label>
          <select
            :value="sensitivityConfig.compute_ci ? 'true' : 'false'"
            @change="updateSensitivity('compute_ci', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Time-Series Statistics</label>
          <select
            :value="sensitivityConfig.ts_statistics || 'basic'"
            @change="updateSensitivity('ts_statistics', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="opt in tsStatisticsOptions" :key="opt" :value="opt">{{ opt }}</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Include Duration</label>
          <select
            :value="sensitivityConfig.include_duration ? 'true' : 'false'"
            @change="updateSensitivity('include_duration', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Validate Config</label>
          <select
            :value="sensitivityConfig.validate ? 'true' : 'false'"
            @change="updateSensitivity('validate', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Fail on Validation Error</label>
          <select
            :value="sensitivityConfig.fail_on_validation_error ? 'true' : 'false'"
            @change="updateSensitivity('fail_on_validation_error', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
      </div>
    </div>

    <!-- Desktop Safety -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <h4 class="section-title">Desktop Safety</h4>
      <div class="settings-grid">
        <div class="setting-item">
          <label>Desktop Safe Mode</label>
          <select
            :value="(sensitivityConfig.desktop_safe_mode?.enabled ?? true) ? 'true' : 'false'"
            @change="updateSensitivity('desktop_safe_mode.enabled', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Enabled (recommended)</option>
            <option value="false">Disabled</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Safe Max Tasks (1-300)</label>
          <input
            type="number"
            :value="sensitivityConfig.desktop_safe_mode?.max_tasks ?? 30"
            @change="updateSensitivity('desktop_safe_mode.max_tasks', parseInt(($event.target as HTMLInputElement).value))"
            min="1" max="300"
            :disabled="!(sensitivityConfig.desktop_safe_mode?.enabled ?? true)"
          />
          <span class="hint">Caps method budgets per site. Max 300.</span>
        </div>
        <div class="setting-item">
          <label>Parallel Sites (1-10)</label>
          <input
            type="number"
            :value="sensitivityConfig.parallel_sites ?? 1"
            @change="updateSensitivity('parallel_sites', parseInt(($event.target as HTMLInputElement).value))"
            min="1" max="10"
          />
          <span class="hint">Limits how many sites run concurrently.</span>
        </div>
      </div>
    </div>

    <!-- Subset Settings -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <h4 class="section-title">Subset Settings</h4>
      <div class="settings-grid">
        <div class="setting-item">
          <label>Number of Files</label>
          <input
            type="number"
            :value="sensitivityConfig.subset?.n_files ?? 10"
            @change="updateSensitivity('subset.n_files', parseInt(($event.target as HTMLInputElement).value))"
            min="1"
          />
        </div>
        <div class="setting-item">
          <label>Random Seed</label>
          <input
            type="number"
            :value="sensitivityConfig.subset?.seed || 42"
            @change="updateSensitivity('subset.seed', parseInt(($event.target as HTMLInputElement).value))"
          />
        </div>
        <div class="setting-item">
          <label>Strategy</label>
          <select
            :value="sensitivityConfig.subset?.strategy || 'random'"
            @change="updateSensitivity('subset.strategy', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="strat in subsetStrategies" :key="strat" :value="strat">{{ strat }}</option>
          </select>
        </div>
      </div>
    </div>

    <!-- Parameter Grid Configuration (P0) -->
    <div v-if="sensitivityConfig.enabled && (sensitivityConfig.method === 'grid' || sensitivityConfig.method === 'bayesian')" class="section">
      <h4 class="section-title">Parameter Grid Configuration</h4>
      <ParameterGridPanel
        :model-value="sensitivityConfig.parameter_grid || {}"
        @update:model-value="updateSensitivity('parameter_grid', $event)"
      />
    </div>

    <!-- Indices Configuration -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <h4 class="section-title">Indices Configuration</h4>
      <div class="settings-grid">
        <div class="setting-item">
          <label>Include All Indices</label>
          <select
            :value="sensitivityConfig.indices?.include_all ? 'true' : 'false'"
            @change="updateSensitivity('indices.include_all', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
      </div>

      <!-- Index Categories -->
      <div class="subsection">
        <div class="subsection-header">
          <h5 class="subsection-title">Index Categories</h5>
          <div class="category-controls">
            <button class="control-btn" @click="selectAllIndices" title="Select all indices">Select All</button>
            <button class="control-btn" @click="clearAllIndices" title="Clear all indices">Clear All</button>
          </div>
        </div>
        <div class="categories-grid">
          <div v-for="(indices, category) in indexCategories" :key="category" class="category-section">
            <div class="category-header">
              <h6 class="category-title">{{ category }}</h6>
              <span class="category-count">{{ getCategorySelectionCount(category as string) }}/{{ indices.length }}</span>
            </div>
            <div class="category-indices">
              <label v-for="idx in indices" :key="idx" class="index-checkbox">
                <input
                  type="checkbox"
                  :checked="isIndexSelected(category as string, idx)"
                  @change="toggleIndex(category as string, idx, ($event.target as HTMLInputElement).checked)"
                />
                {{ idx }}
              </label>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Noise Robustness -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">Noise Robustness Testing</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.noise_robustness?.enabled || false"
            @change="updateSensitivity('noise_robustness.enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.noise_robustness?.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.noise_robustness?.enabled" class="settings-grid">
        <div class="setting-item full-width">
          <label>SNR Levels (dB)</label>
          <ArrayInput
            :model-value="sensitivityConfig.noise_robustness?.snr_levels_db || [40, 30, 20, 10, 5]"
            item-type="number"
            @update:model-value="updateSensitivity('noise_robustness.snr_levels_db', $event)"
          />
        </div>
        <div class="setting-item full-width">
          <label>Noise Types</label>
          <ArrayInput
            :model-value="sensitivityConfig.noise_robustness?.noise_types || ['white', 'pink', 'brown']"
            item-type="string"
            @update:model-value="updateSensitivity('noise_robustness.noise_types', $event)"
          />
        </div>
        <div class="setting-item">
          <label>Number of Trials</label>
          <input
            type="number"
            :value="sensitivityConfig.noise_robustness?.n_trials || 3"
            @change="updateSensitivity('noise_robustness.n_trials', parseInt(($event.target as HTMLInputElement).value))"
            min="1"
          />
        </div>
        <div class="setting-item">
          <label>Seed</label>
          <input
            type="number"
            :value="sensitivityConfig.noise_robustness?.seed || 42"
            @change="updateSensitivity('noise_robustness.seed', parseInt(($event.target as HTMLInputElement).value))"
          />
        </div>
      </div>
    </div>

    <!-- T-Threshold Scan -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">T-Threshold Scan</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.t_threshold_scan?.enabled || false"
            @change="updateSensitivity('t_threshold_scan.enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.t_threshold_scan?.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.t_threshold_scan?.enabled" class="settings-grid">
        <div class="setting-item full-width">
          <label>Height Methods</label>
          <ArrayInput
            :model-value="sensitivityConfig.t_threshold_scan?.height_methods || ['mean', 'median', 'p75', 'mad']"
            item-type="string"
            @update:model-value="updateSensitivity('t_threshold_scan.height_methods', $event)"
          />
        </div>
        <div class="setting-item full-width">
          <label>Min Distances (sec)</label>
          <ArrayInput
            :model-value="sensitivityConfig.t_threshold_scan?.min_distances_sec || [0.05, 0.1, 0.2]"
            item-type="number"
            @update:model-value="updateSensitivity('t_threshold_scan.min_distances_sec', $event)"
          />
        </div>
      </div>
    </div>

    <!-- Bayesian Optimization Settings -->
    <div v-if="sensitivityConfig.enabled && sensitivityConfig.method === 'bayesian'" class="section">
      <h4 class="section-title">Bayesian Optimization Settings</h4>
      <div class="settings-grid">
        <div class="setting-item">
          <label>Number of Calls</label>
          <input
            type="number"
            :value="sensitivityConfig.bayesian?.n_calls ?? 20"
            @change="updateSensitivity('bayesian.n_calls', parseInt(($event.target as HTMLInputElement).value))"
            min="1" max="300"
          />
        </div>
        <div class="setting-item">
          <label>Initial Points</label>
          <input
            type="number"
            :value="sensitivityConfig.bayesian?.n_initial_points || 10"
            @change="updateSensitivity('bayesian.n_initial_points', parseInt(($event.target as HTMLInputElement).value))"
            min="1"
          />
        </div>
        <div class="setting-item">
          <label>Objective</label>
          <select
            :value="sensitivityConfig.bayesian?.objective || 'stability'"
            @change="updateSensitivity('bayesian.objective', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="obj in bayesianObjectives" :key="obj" :value="obj">{{ obj }}</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Acquisition Function</label>
          <select
            :value="sensitivityConfig.bayesian?.acq_func || 'gp_hedge'"
            @change="updateSensitivity('bayesian.acq_func', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="func in bayesianAcqFuncs" :key="func" :value="func">{{ func }}</option>
          </select>
        </div>
      </div>
    </div>

    <!-- Sobol Global Sensitivity (P0) -->
    <div v-if="sensitivityConfig.enabled && sensitivityConfig.method === 'sobol'" class="section">
      <h4 class="section-title">Sobol Analysis Settings</h4>
      <SobolMethodConfig
        :model-value="sensitivityConfig.sobol || {}"
        @update:model-value="updateSensitivity('sobol', $event)"
      />
    </div>

    <!-- Morris Screening (P0) -->
    <div v-if="sensitivityConfig.enabled && sensitivityConfig.method === 'morris'" class="section">
      <h4 class="section-title">Morris Screening Settings</h4>
      <MorrisMethodConfig
        :model-value="sensitivityConfig.morris || {}"
        @update:model-value="updateSensitivity('morris', $event)"
      />
    </div>

    <!-- ML Comparison -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">ML Comparison</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.ml_comparison?.enabled || false"
            @change="updateSensitivity('ml_comparison.enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.ml_comparison?.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.ml_comparison?.enabled" class="settings-grid">
        <div class="setting-item">
          <label>ML Analyzers</label>
          <div class="checkbox-group">
            <label v-for="analyzer in mlAnalyzers" :key="analyzer.id" class="checkbox-item">
              <input
                type="checkbox"
                :checked="sensitivityConfig.ml_comparison?.analyzers?.includes(analyzer.id)"
                @change="updateSensitivity('ml_comparison.analyzers', 
                  ($event.target as HTMLInputElement).checked 
                    ? [...(sensitivityConfig.ml_comparison?.analyzers || []), analyzer.id]
                    : (sensitivityConfig.ml_comparison?.analyzers || []).filter((a: string) => a !== analyzer.id))"
              />
              <span>{{ analyzer.name }}</span>
            </label>
          </div>
        </div>
        <div class="setting-item">
          <label>Comparison Metrics</label>
          <div class="checkbox-group">
            <label v-for="metric in mlMetrics" :key="metric.id" class="checkbox-item">
              <input
                type="checkbox"
                :checked="sensitivityConfig.ml_comparison?.metrics?.includes(metric.id)"
                @change="updateSensitivity('ml_comparison.metrics',
                  ($event.target as HTMLInputElement).checked
                    ? [...(sensitivityConfig.ml_comparison?.metrics || []), metric.id]
                    : (sensitivityConfig.ml_comparison?.metrics || []).filter((m: string) => m !== metric.id))"
              />
              <span>{{ metric.name }}</span>
            </label>
          </div>
        </div>
      </div>
    </div>

    <!-- DTW Comparison -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">DTW Comparison</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.dtw_comparison?.enabled || false"
            @change="updateSensitivity('dtw_comparison.enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.dtw_comparison?.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.dtw_comparison?.enabled" class="settings-grid">
        <div class="setting-item">
          <label>Method</label>
          <select
            :value="sensitivityConfig.dtw_comparison?.method || 'fast'"
            @change="updateSensitivity('dtw_comparison.method', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="m in dtwMethods" :key="m" :value="m">{{ m }}</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Window Ratio</label>
          <input
            type="number"
            step="0.01"
            :value="sensitivityConfig.dtw_comparison?.window_ratio || 0.1"
            @change="updateSensitivity('dtw_comparison.window_ratio', parseFloat(($event.target as HTMLInputElement).value))"
            min="0" max="1"
          />
        </div>
        <div class="setting-item">
          <label>Normalization</label>
          <select
            :value="sensitivityConfig.dtw_comparison?.normalization || 'zscore'"
            @change="updateSensitivity('dtw_comparison.normalization', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="norm in dtwNormalization" :key="norm" :value="norm">{{ norm }}</option>
          </select>
        </div>
        <div class="setting-item full-width">
          <label>Time Series Columns</label>
          <div class="checkbox-group">
            <label v-for="col in dtwTsColumns" :key="col" class="checkbox-item">
              <input
                type="checkbox"
                :checked="sensitivityConfig.dtw_comparison?.ts_columns?.includes(col)"
                @change="updateSensitivity('dtw_comparison.ts_columns',
                  ($event.target as HTMLInputElement).checked
                    ? [...(sensitivityConfig.dtw_comparison?.ts_columns || []), col]
                    : (sensitivityConfig.dtw_comparison?.ts_columns || []).filter((c: string) => c !== col))"
              />
              <span>{{ col }}</span>
            </label>
          </div>
        </div>
      </div>
    </div>

    <!-- Stability Rating -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">Stability Rating</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.stability_rating?.enabled || false"
            @change="updateSensitivity('stability_rating.enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.stability_rating?.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.stability_rating?.enabled" class="settings-grid">
        <div class="setting-item full-width">
          <label>Primary Metrics</label>
          <ArrayInput
            :model-value="sensitivityConfig.stability_rating?.primary_metrics || ['T_event_density', 'H_F5_raw', 'NDSI', 'ACI']"
            item-type="string"
            @update:model-value="updateSensitivity('stability_rating.primary_metrics', $event)"
          />
        </div>
        
        <!-- Threshold Sliders with Preview -->
        <div class="setting-item full-width threshold-section">
          <label>Rating Thresholds</label>
          <div class="threshold-sliders">
            <div class="threshold-row">
              <span class="threshold-label excellent">Excellent</span>
              <input
                type="range"
                min="0.9"
                max="1"
                step="0.01"
                :value="sensitivityConfig.stability_rating?.thresholds?.excellent_corr || 0.98"
                @input="updateSensitivity('stability_rating.thresholds.excellent_corr', parseFloat(($event.target as HTMLInputElement).value))"
              />
              <span class="threshold-value">{{ (sensitivityConfig.stability_rating?.thresholds?.excellent_corr || 0.98).toFixed(2) }}</span>
            </div>
            <div class="threshold-row">
              <span class="threshold-label good">Good</span>
              <input
                type="range"
                min="0.85"
                max="0.99"
                step="0.01"
                :value="sensitivityConfig.stability_rating?.thresholds?.good_corr || 0.95"
                @input="updateSensitivity('stability_rating.thresholds.good_corr', parseFloat(($event.target as HTMLInputElement).value))"
              />
              <span class="threshold-value">{{ (sensitivityConfig.stability_rating?.thresholds?.good_corr || 0.95).toFixed(2) }}</span>
            </div>
            <div class="threshold-row">
              <span class="threshold-label marginal">Marginal</span>
              <input
                type="range"
                min="0.8"
                max="0.95"
                step="0.01"
                :value="sensitivityConfig.stability_rating?.thresholds?.marginal_corr || 0.90"
                @input="updateSensitivity('stability_rating.thresholds.marginal_corr', parseFloat(($event.target as HTMLInputElement).value))"
              />
              <span class="threshold-value">{{ (sensitivityConfig.stability_rating?.thresholds?.marginal_corr || 0.90).toFixed(2) }}</span>
            </div>
          </div>
        </div>
        
        <!-- Rating Preview Table -->
        <div class="setting-item full-width">
          <label>Rating Preview</label>
          <table class="rating-preview-table">
            <thead>
              <tr>
                <th>Rating</th>
                <th>Correlation Range</th>
                <th>Interpretation</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><span class="rating-badge excellent">Excellent</span></td>
                <td>corr >= {{ (sensitivityConfig.stability_rating?.thresholds?.excellent_corr || 0.98).toFixed(2) }}</td>
                <td>Highly stable, publication-ready</td>
              </tr>
              <tr>
                <td><span class="rating-badge good">Good</span></td>
                <td>{{ (sensitivityConfig.stability_rating?.thresholds?.good_corr || 0.95).toFixed(2) }} <= corr < {{ (sensitivityConfig.stability_rating?.thresholds?.excellent_corr || 0.98).toFixed(2) }}</td>
                <td>Stable, minor parameter sensitivity</td>
              </tr>
              <tr>
                <td><span class="rating-badge marginal">Marginal</span></td>
                <td>{{ (sensitivityConfig.stability_rating?.thresholds?.marginal_corr || 0.90).toFixed(2) }} <= corr < {{ (sensitivityConfig.stability_rating?.thresholds?.good_corr || 0.95).toFixed(2) }}</td>
                <td>Moderate stability, use with caution</td>
              </tr>
              <tr>
                <td><span class="rating-badge poor">Poor</span></td>
                <td>corr < {{ (sensitivityConfig.stability_rating?.thresholds?.marginal_corr || 0.90).toFixed(2) }}</td>
                <td>Unstable, not recommended</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Visualization -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">Visualization</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.visualization?.enabled || false"
            @change="updateSensitivity('visualization.enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.visualization?.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.visualization?.enabled" class="settings-grid">
        <div class="setting-item">
          <label>Generate Dashboard</label>
          <select
            :value="sensitivityConfig.visualization?.generate_dashboard ? 'true' : 'false'"
            @change="updateSensitivity('visualization.generate_dashboard', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Generate Detail Plots</label>
          <select
            :value="sensitivityConfig.visualization?.generate_detail_plots ? 'true' : 'false'"
            @change="updateSensitivity('visualization.generate_detail_plots', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Output Format</label>
          <select
            :value="sensitivityConfig.visualization?.output_format || 'png'"
            @change="updateSensitivity('visualization.output_format', ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="fmt in outputFormats" :key="fmt" :value="fmt">{{ fmt.toUpperCase() }}</option>
          </select>
        </div>
        <div class="setting-item">
          <label>DPI</label>
          <input
            type="number"
            :value="sensitivityConfig.visualization?.dpi || 150"
            @change="updateSensitivity('visualization.dpi', parseInt(($event.target as HTMLInputElement).value))"
            min="50" max="600"
          />
        </div>
        
        <!-- Plot Types (P3) -->
        <div class="setting-item full-width">
          <label>Plot Types</label>
          <div class="checkbox-group">
            <label v-for="plotType in plotTypes" :key="plotType.id" class="checkbox-item" :class="{ selected: sensitivityConfig.visualization?.plot_types?.includes(plotType.id) }">
              <input
                type="checkbox"
                :checked="sensitivityConfig.visualization?.plot_types?.includes(plotType.id)"
                @change="updateSensitivity('visualization.plot_types',
                  ($event.target as HTMLInputElement).checked
                    ? [...(sensitivityConfig.visualization?.plot_types || []), plotType.id]
                    : (sensitivityConfig.visualization?.plot_types || []).filter((p: string) => p !== plotType.id))"
              />
              <span>{{ plotType.name }}</span>
            </label>
          </div>
        </div>
      </div>
    </div>

    <!-- Report Generation (P3) -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">Report Generation</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="sensitivityConfig.report?.enabled || false"
            @change="updateSensitivity('report.enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ sensitivityConfig.report?.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="sensitivityConfig.report?.enabled" class="settings-grid">
        <div class="setting-item">
          <label>Report Format</label>
          <select
            :value="sensitivityConfig.report?.format || 'markdown'"
            @change="updateSensitivity('report.format', ($event.target as HTMLSelectElement).value)"
          >
            <option value="markdown">Markdown</option>
            <option value="html">HTML</option>
            <option value="latex">LaTeX</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Generate SI Table</label>
          <select
            :value="sensitivityConfig.report?.generate_si_table ? 'true' : 'false'"
            @change="updateSensitivity('report.generate_si_table', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item">
          <label>Include Plots</label>
          <select
            :value="sensitivityConfig.report?.include_plots ? 'true' : 'false'"
            @change="updateSensitivity('report.include_plots', ($event.target as HTMLSelectElement).value === 'true')"
          >
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        </div>
        <div class="setting-item full-width">
          <label>Export Formats</label>
          <div class="checkbox-group">
            <label v-for="fmt in exportFormats" :key="fmt" class="checkbox-item" :class="{ selected: sensitivityConfig.report?.export_formats?.includes(fmt) }">
              <input
                type="checkbox"
                :checked="sensitivityConfig.report?.export_formats?.includes(fmt)"
                @change="updateSensitivity('report.export_formats',
                  ($event.target as HTMLInputElement).checked
                    ? [...(sensitivityConfig.report?.export_formats || []), fmt]
                    : (sensitivityConfig.report?.export_formats || []).filter((f: string) => f !== fmt))"
              />
              <span>{{ fmt.toUpperCase() }}</span>
            </label>
          </div>
        </div>
      </div>
    </div>

    <!-- Collinearity / H-T Validation -->
    <div class="section">
      <div class="section-header-row">
        <h4 class="section-title">H-T Collinearity Audit</h4>
        <label class="toggle-switch">
          <input
            type="checkbox"
            :checked="collinearityConfig.enabled"
            @change="updateCollinearity('enabled', ($event.target as HTMLInputElement).checked)"
          />
          <span class="toggle-label">{{ collinearityConfig.enabled ? 'Enabled' : 'Disabled' }}</span>
        </label>
      </div>

      <div v-if="collinearityConfig.enabled" class="settings-grid">
        <div class="setting-item">
          <label>H Metric Column</label>
          <input
            type="text"
            :value="collinearityConfig.h_col"
            @change="updateCollinearity('h_col', ($event.target as HTMLInputElement).value)"
          />
        </div>
        <div class="setting-item">
          <label>T Metric Column</label>
          <input
            type="text"
            :value="collinearityConfig.t_col"
            @change="updateCollinearity('t_col', ($event.target as HTMLInputElement).value)"
          />
        </div>
        <div class="setting-item full-width">
          <label>Control Columns</label>
          <ArrayInput
            :model-value="collinearityConfig.control_cols || ['duration_s']"
            item-type="string"
            @update:model-value="updateCollinearity('control_cols', $event)"
          />
        </div>
        <div class="setting-item">
          <label>CV Folds</label>
          <input
            type="number"
            :value="collinearityConfig.n_cv_folds"
            @change="updateCollinearity('n_cv_folds', parseInt(($event.target as HTMLInputElement).value))"
            min="2" max="10"
          />
        </div>
        
        <!-- Extended Controls -->
        <div class="setting-item full-width extended-controls-section">
          <div class="extended-controls-header">
            <label>Extended Controls</label>
            <label class="toggle-switch small">
              <input
                type="checkbox"
                :checked="collinearityConfig.extended_controls?.enabled || false"
                @change="updateCollinearity('extended_controls.enabled', ($event.target as HTMLInputElement).checked)"
              />
              <span class="toggle-label">{{ collinearityConfig.extended_controls?.enabled ? 'On' : 'Off' }}</span>
            </label>
          </div>
          <div v-if="collinearityConfig.extended_controls?.enabled" class="extended-controls-content">
            <label>Additional Control Columns</label>
            <ArrayInput
              :model-value="collinearityConfig.extended_controls?.cols || ['LEQf', 'MEANf', 'VARf']"
              item-type="string"
              placeholder="Add spectral indices like LEQf, MEANf, VARf"
              @update:model-value="updateCollinearity('extended_controls.cols', $event)"
            />
            <span class="hint">Partial out additional spectral and acoustic indices</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Predefined Scenarios (P3) -->
    <div v-if="sensitivityConfig.enabled" class="section">
      <div class="section-header-row">
        <h4 class="section-title">Predefined Scenarios</h4>
      </div>
      
      <div class="scenarios-info">
        <span class="info-badge">Quick Setup</span>
        <span class="info-text">Apply predefined analysis configurations with one click</span>
      </div>
      
      <div class="scenarios-grid">
        <div class="scenario-card" @click="applyScenario('quick_test')">
          <div class="scenario-header">
            <span class="scenario-icon">&#9889;</span>
            <h5 class="scenario-title">Quick Test</h5>
          </div>
          <p class="scenario-desc">Minimal parameter grid for fast validation. 3 core params, 100 files.</p>
          <span class="scenario-time">Est. 2-5 min</span>
        </div>
        
        <div class="scenario-card" @click="applyScenario('standard')">
          <div class="scenario-header">
            <span class="scenario-icon">&#9733;</span>
            <h5 class="scenario-title">Standard</h5>
          </div>
          <p class="scenario-desc">Recommended for most analyses. 8 key params, 200 files, Bayesian opt.</p>
          <span class="scenario-time">Est. 15-30 min</span>
        </div>
        
        <div class="scenario-card" @click="applyScenario('deep_analysis')">
          <div class="scenario-header">
            <span class="scenario-icon">&#128269;</span>
            <h5 class="scenario-title">Deep Analysis</h5>
          </div>
          <p class="scenario-desc">Comprehensive sweep. All params, all indices, Sobol 2nd-order.</p>
          <span class="scenario-time">Est. 1-2 hours</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* ========================================
   SENSITIVITY TAB - PREMIUM DESIGN SYSTEM
   ======================================== */

.sensitivity-tab {
  padding: 1.5rem;
  animation: fadeIn 0.4s ease-out;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(10px); }
  to { opacity: 1; transform: translateY(0); }
}

@keyframes pulseGlow {
  0%, 100% { box-shadow: 0 0 15px rgba(0, 212, 255, 0.3); }
  50% { box-shadow: 0 0 25px rgba(0, 212, 255, 0.5); }
}

@keyframes slideIn {
  from { opacity: 0; transform: translateX(-20px); }
  to { opacity: 1; transform: translateX(0); }
}

/* Glass-morphism Section Base */
.section {
  position: relative;
  margin-bottom: 1.5rem;
  background: linear-gradient(135deg, rgba(30, 35, 60, 0.8) 0%, rgba(20, 25, 45, 0.9) 100%);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  padding: 1.5rem 1.5rem 1.5rem 2rem;
  border-radius: 16px;
  border: 1px solid rgba(100, 150, 255, 0.12);
  box-shadow: 
    0 8px 32px rgba(0, 0, 0, 0.25),
    inset 0 1px 0 rgba(255, 255, 255, 0.05);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}

/* Gradient Accent Bar */
.section::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 4px;
  background: linear-gradient(180deg, #00d4ff, #a855f7, #ec4899);
  border-radius: 4px 0 0 4px;
  opacity: 0.9;
}

.section:hover {
  border-color: rgba(0, 212, 255, 0.25);
  box-shadow: 
    0 12px 40px rgba(0, 0, 0, 0.3),
    0 0 30px rgba(0, 212, 255, 0.08),
    inset 0 1px 0 rgba(255, 255, 255, 0.08);
  transform: translateY(-2px);
}

/* Section Header */
.section-header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1.25rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid rgba(100, 150, 255, 0.08);
}

.section-title {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 700;
  color: #ffffff;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  text-shadow: 0 2px 4px rgba(0, 0, 0, 0.3);
}

/* Subsection Styling */
.subsection {
  margin-top: 1.75rem;
  padding-top: 1.5rem;
  border-top: 1px solid rgba(100, 150, 255, 0.06);
  animation: slideIn 0.3s ease-out;
}

.subsection-title {
  font-size: 0.85rem;
  font-weight: 600;
  color: #e2e8f0;
  margin-bottom: 1rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.subsection-title::before {
  content: '';
  width: 8px;
  height: 8px;
  background: linear-gradient(45deg, #00d4ff, #a855f7);
  border-radius: 2px;
}

/* Method Selection Cards */
.methods-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 0.875rem;
  margin-bottom: 1.5rem;
}

.method-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 1rem;
  padding: 1.25rem;
  background: linear-gradient(135deg, rgba(15, 23, 42, 0.9) 0%, rgba(20, 30, 55, 0.8) 100%);
  border: 1px solid rgba(100, 150, 255, 0.1);
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}

.method-item::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(135deg, rgba(0, 212, 255, 0.05) 0%, transparent 50%);
  opacity: 0;
  transition: opacity 0.3s;
}

.method-item:hover {
  transform: translateY(-4px) scale(1.01);
  border-color: rgba(0, 212, 255, 0.4);
  box-shadow: 
    0 12px 28px rgba(0, 0, 0, 0.25),
    0 0 20px rgba(0, 212, 255, 0.15);
}

.method-item:hover::after {
  opacity: 1;
}

.method-item.selected {
  border-color: #00d4ff;
  background: linear-gradient(135deg, rgba(0, 212, 255, 0.12) 0%, rgba(168, 85, 247, 0.08) 100%);
  box-shadow: 
    0 0 25px rgba(0, 212, 255, 0.2),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
}

.method-item input[type="radio"] {
  appearance: none;
  width: 20px;
  height: 20px;
  border: 2px solid rgba(100, 150, 255, 0.3);
  border-radius: 50%;
  background: transparent;
  transition: all 0.25s;
  cursor: pointer;
  flex-shrink: 0;
}

.method-item input[type="radio"]:checked {
  border-color: #00d4ff;
  background: radial-gradient(circle at center, #00d4ff 40%, transparent 45%);
  box-shadow: 0 0 12px rgba(0, 212, 255, 0.5);
}

.method-info {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  z-index: 1;
}

.method-name {
  font-weight: 600;
  font-size: 0.95rem;
  color: #f1f5f9;
  letter-spacing: 0.02em;
}

.method-desc {
  font-size: 0.8rem;
  color: #94a3b8;
  line-height: 1.4;
  white-space: pre-line;
}

/* Premium Toggle Switch */
.toggle-switch {
  position: relative;
  display: flex;
  align-items: center;
  gap: 0.75rem;
  cursor: pointer;
}

.toggle-switch input {
  appearance: none;
  position: relative;
  width: 52px;
  height: 28px;
  background: rgba(100, 116, 139, 0.4);
  border-radius: 28px;
  cursor: pointer;
  transition: all 0.35s cubic-bezier(0.4, 0, 0.2, 1);
  border: 1px solid rgba(100, 150, 255, 0.15);
}

.toggle-switch input::before {
  content: '';
  position: absolute;
  top: 3px;
  left: 3px;
  width: 20px;
  height: 20px;
  background: linear-gradient(135deg, #e2e8f0, #cbd5e1);
  border-radius: 50%;
  transition: all 0.35s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
}

.toggle-switch input:checked {
  background: linear-gradient(135deg, #00d4ff, #0891b2);
  border-color: rgba(0, 212, 255, 0.5);
  box-shadow: 0 0 20px rgba(0, 212, 255, 0.4);
}

.toggle-switch input:checked::before {
  left: calc(100% - 23px);
  background: linear-gradient(135deg, #ffffff, #f0f9ff);
}

.toggle-label {
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: #94a3b8;
  transition: color 0.3s;
}

.toggle-switch input:checked + .toggle-label {
  color: #00d4ff;
  text-shadow: 0 0 8px rgba(0, 212, 255, 0.5);
}

/* Settings Grid */
.settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 1.25rem;
}

.setting-item {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.setting-item.full-width {
  grid-column: 1 / -1;
}

.setting-item label {
  font-size: 0.75rem;
  font-weight: 600;
  color: #a1a1aa;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  transition: color 0.2s;
}

.setting-item:focus-within label {
  color: #00d4ff;
}

.setting-item input,
.setting-item select {
  padding: 0.75rem 1rem;
  background: linear-gradient(135deg, rgba(15, 23, 42, 0.9) 0%, rgba(30, 41, 59, 0.8) 100%);
  border: 1px solid rgba(100, 150, 255, 0.12);
  border-radius: 10px;
  color: #f1f5f9;
  font-size: 0.9rem;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.1);
}

.setting-item input:hover,
.setting-item select:hover {
  border-color: rgba(0, 212, 255, 0.3);
}

.setting-item input:focus,
.setting-item select:focus {
  outline: none;
  border-color: #00d4ff;
  box-shadow: 
    0 0 0 3px rgba(0, 212, 255, 0.15),
    inset 0 2px 4px rgba(0, 0, 0, 0.1);
}

.setting-item select {
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' fill='%2394a3b8' viewBox='0 0 16 16'%3E%3Cpath d='M8 11L3 6h10l-5 5z'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 1rem center;
  padding-right: 2.5rem;
  cursor: pointer;
}

.categories-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 1rem;
  margin-top: 1rem;
}

/* Category Controls */
.subsection-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1rem;
}

.category-controls {
  display: flex;
  gap: 0.5rem;
}

.control-btn {
  padding: 0.375rem 0.75rem;
  font-size: 0.75rem;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  color: var(--text-primary, #f1f5f9);
  cursor: pointer;
  transition: all 0.15s;
}

.control-btn:hover {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--accent-primary, #facc15);
}

.category-section {
  background: rgba(0, 0, 0, 0.2);
  padding: 1rem;
  border-radius: 6px;
  border: 1px solid var(--border-color, #334155);
}

.category-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.75rem;
}

.category-title {
  font-size: 0.85rem;
  color: var(--accent-primary, #facc15);
  margin: 0;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.category-count {
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
  background: rgba(0, 0, 0, 0.3);
  padding: 0.125rem 0.5rem;
  border-radius: 10px;
}

.category-indices {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.index-checkbox {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.8rem;
  color: var(--text-primary, #f1f5f9);
  cursor: pointer;
}

.index-checkbox input {
  accent-color: var(--accent-primary, #facc15);
}

/* Threshold Sliders */
.threshold-section {
  background: rgba(0, 0, 0, 0.15);
  padding: 1rem;
  border-radius: 6px;
}

.threshold-sliders {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  margin-top: 0.5rem;
}

.threshold-row {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.threshold-label {
  width: 80px;
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  padding: 0.25rem 0.5rem;
  border-radius: 4px;
  text-align: center;
}

.threshold-label.excellent { background: rgba(34, 197, 94, 0.2); color: #86efac; }
.threshold-label.good { background: rgba(59, 130, 246, 0.2); color: #93c5fd; }
.threshold-label.marginal { background: rgba(234, 179, 8, 0.2); color: #fde047; }

.threshold-row input[type="range"] {
  flex: 1;
  height: 6px;
  background: var(--surface-secondary, #1e293b);
  border-radius: 3px;
  accent-color: var(--accent-primary, #facc15);
}

.threshold-value {
  width: 45px;
  font-family: monospace;
  font-size: 0.85rem;
  color: var(--text-primary, #f1f5f9);
  text-align: right;
}

/* Rating Preview Table */
.rating-preview-table {
  width: 100%;
  border-collapse: collapse;
  margin-top: 0.5rem;
  font-size: 0.8rem;
}

.rating-preview-table th,
.rating-preview-table td {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid var(--border-color, #334155);
  text-align: left;
}

.rating-preview-table th {
  color: var(--text-secondary, #94a3b8);
  font-size: 0.7rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.rating-preview-table td {
  color: var(--text-primary, #f1f5f9);
}

.rating-badge {
  display: inline-block;
  padding: 0.2rem 0.5rem;
  border-radius: 4px;
  font-size: 0.65rem;
  font-weight: 600;
  text-transform: uppercase;
}

.rating-badge.excellent { background: rgba(34, 197, 94, 0.2); color: #86efac; }
.rating-badge.good { background: rgba(59, 130, 246, 0.2); color: #93c5fd; }
.rating-badge.marginal { background: rgba(234, 179, 8, 0.2); color: #fde047; }
.rating-badge.poor { background: rgba(239, 68, 68, 0.2); color: #fca5a5; }

/* Extended Controls */
.extended-controls-section {
  background: rgba(0, 0, 0, 0.15);
  padding: 1rem;
  border-radius: 6px;
  margin-top: 0.5rem;
}

.extended-controls-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.75rem;
}

.extended-controls-content {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  margin-top: 0.5rem;
}

.toggle-switch.small {
  font-size: 0.75rem;
}

/* Checkbox Groups */
.checkbox-group {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 0.5rem;
}

.checkbox-item {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.375rem 0.75rem;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  font-size: 0.8rem;
  color: var(--text-primary, #f1f5f9);
  cursor: pointer;
  transition: all 0.15s;
}

.checkbox-item:hover {
  background: rgba(255, 255, 255, 0.06);
  border-color: var(--accent-primary, #facc15);
}

.checkbox-item.selected {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--accent-primary, #facc15);
}

.checkbox-item input {
  accent-color: var(--accent-primary, #facc15);
}

/* Scenarios Grid */
.scenarios-info {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-bottom: 1rem;
}

.info-badge {
  padding: 0.25rem 0.75rem;
  background: rgba(59, 130, 246, 0.2);
  color: #93c5fd;
  border-radius: 4px;
  font-size: 0.7rem;
  font-weight: 600;
  text-transform: uppercase;
}

.info-text {
  font-size: 0.8rem;
  color: var(--text-secondary, #94a3b8);
}

.scenarios-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 1.25rem;
}

.scenario-card {
  position: relative;
  padding: 1.5rem;
  background: linear-gradient(135deg, rgba(20, 25, 50, 0.85) 0%, rgba(30, 35, 60, 0.75) 100%);
  border: 1px solid rgba(100, 150, 255, 0.12);
  border-radius: 14px;
  cursor: pointer;
  transition: all 0.35s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}

.scenario-card::before {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(135deg, rgba(0, 212, 255, 0.08) 0%, rgba(168, 85, 247, 0.05) 50%, transparent 100%);
  opacity: 0;
  transition: opacity 0.35s;
}

.scenario-card:hover {
  transform: translateY(-6px) scale(1.02);
  border-color: rgba(0, 212, 255, 0.4);
  box-shadow: 
    0 16px 40px rgba(0, 0, 0, 0.25),
    0 0 30px rgba(0, 212, 255, 0.15);
}

.scenario-card:hover::before {
  opacity: 1;
}

.scenario-card:active {
  transform: translateY(-2px) scale(0.98);
}

.scenario-header {
  display: flex;
  align-items: center;
  gap: 0.875rem;
  margin-bottom: 0.875rem;
  position: relative;
  z-index: 1;
}

.scenario-icon {
  font-size: 1.5rem;
  filter: drop-shadow(0 2px 4px rgba(0, 0, 0, 0.3));
}

.scenario-title {
  margin: 0;
  font-size: 1rem;
  font-weight: 700;
  color: #ffffff;
  letter-spacing: 0.02em;
}

.scenario-desc {
  margin: 0 0 1rem 0;
  font-size: 0.8rem;
  color: #a1a1aa;
  line-height: 1.5;
  position: relative;
  z-index: 1;
}

.scenario-time {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.375rem 0.75rem;
  background: rgba(0, 212, 255, 0.12);
  border-radius: 20px;
  font-size: 0.7rem;
  font-weight: 700;
  color: #00d4ff;
  letter-spacing: 0.05em;
  position: relative;
  z-index: 1;
}
</style>
