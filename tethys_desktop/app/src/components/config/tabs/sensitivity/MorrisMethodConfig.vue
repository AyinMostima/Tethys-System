<script setup lang="ts">
import { computed } from 'vue'

interface MorrisConfig {
  n_trajectories?: number
  num_levels?: number
  target_metric?: string
  seed?: number
  param_space?: Record<string, [number, number]>
}

const props = defineProps<{
  modelValue: MorrisConfig
  availableMetrics?: string[]
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: MorrisConfig): void
}>()

// Default metrics
const defaultMetrics = [
  'T_event_density', 'T_n_events', 'T_novelty_energy',
  'H_F5_raw', 'H_consonance_score', 'H_delta_zscore',
  'NDSI', 'ACI', 'BI', 'ADI'
]

const metrics = computed(() => props.availableMetrics || defaultMetrics)

// Default param space
const defaultParamSpace: Record<string, [number, number]> = {
  'eventfulness.peaks.height_scale': [0.3, 3.0],
  'eventfulness.peaks.min_distance_sec': [0.02, 0.5],
  'eventfulness.novelty.log_gamma': [1.0, 100.0],
  'chroma.power': [0.5, 4.0],
  'chord.template.harmonic_decay': [0.3, 0.95]
}

const config = computed(() => ({
  n_trajectories: props.modelValue.n_trajectories ?? 15,
  num_levels: props.modelValue.num_levels ?? 4,
  target_metric: props.modelValue.target_metric ?? 'T_event_density',
  seed: props.modelValue.seed ?? 42,
  param_space: props.modelValue.param_space ?? defaultParamSpace
}))

function update(key: keyof MorrisConfig, value: any) {
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}

function updateParamBound(param: string, index: 0 | 1, value: number) {
  const newSpace = { ...config.value.param_space }
  if (!newSpace[param]) {
    newSpace[param] = [0, 1]
  }
  newSpace[param][index] = value
  update('param_space', newSpace)
}

function addParam() {
  const newSpace = { ...config.value.param_space }
  const newName = `new_param_${Object.keys(newSpace).length + 1}`
  newSpace[newName] = [0, 1]
  update('param_space', newSpace)
}

function removeParam(param: string) {
  const newSpace = { ...config.value.param_space }
  delete newSpace[param]
  update('param_space', newSpace)
}

// Compute estimated evaluations (Morris: (d+1) * r)
const estimatedEvaluations = computed(() => {
  const r = config.value.n_trajectories
  const d = Object.keys(config.value.param_space).length
  return (d + 1) * r
})
</script>

<template>
  <div class="morris-config">
    <div class="config-info">
      <span class="info-badge">Morris Screening</span>
      <span class="info-text">Elementary effects method for parameter screening</span>
    </div>

    <div class="settings-grid">
      <div class="setting-item">
        <label>Trajectories (r)</label>
        <input
          type="number"
          :value="config.n_trajectories"
          @change="update('n_trajectories', parseInt(($event.target as HTMLInputElement).value))"
          min="1" max="300"
          step="1"
        />
        <span class="hint">Evaluations: ~{{ estimatedEvaluations.toLocaleString() }}</span>
      </div>

      <div class="setting-item">
        <label>Grid Levels (p)</label>
        <select
          :value="config.num_levels"
          @change="update('num_levels', parseInt(($event.target as HTMLSelectElement).value))"
        >
          <option :value="4">4 levels</option>
          <option :value="6">6 levels</option>
          <option :value="8">8 levels</option>
          <option :value="10">10 levels</option>
        </select>
      </div>

      <div class="setting-item">
        <label>Target Metric</label>
        <select
          :value="config.target_metric"
          @change="update('target_metric', ($event.target as HTMLSelectElement).value)"
        >
          <option v-for="m in metrics" :key="m" :value="m">{{ m }}</option>
        </select>
      </div>

      <div class="setting-item">
        <label>Random Seed</label>
        <input
          type="number"
          :value="config.seed"
          @change="update('seed', parseInt(($event.target as HTMLInputElement).value))"
        />
      </div>
    </div>

    <!-- Parameter Space Editor -->
    <div class="param-space-section">
      <div class="section-header">
        <h5>Parameter Space</h5>
        <button class="add-btn" @click="addParam">+ Add</button>
      </div>
      
      <table class="param-table">
        <thead>
          <tr>
            <th>Parameter</th>
            <th>Lower Bound</th>
            <th>Upper Bound</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(bounds, param) in config.param_space" :key="param">
            <td class="param-name-cell">{{ param }}</td>
            <td>
              <input
                type="number"
                :value="bounds[0]"
                step="0.01"
                @change="updateParamBound(param as string, 0, parseFloat(($event.target as HTMLInputElement).value))"
              />
            </td>
            <td>
              <input
                type="number"
                :value="bounds[1]"
                step="0.01"
                @change="updateParamBound(param as string, 1, parseFloat(($event.target as HTMLInputElement).value))"
              />
            </td>
            <td>
              <button class="remove-btn" @click="removeParam(param as string)">X</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Morris-specific info -->
    <div class="morris-info">
      <div class="info-item">
        <span class="label">mu*</span>
        <span class="desc">Mean of absolute effects (importance)</span>
      </div>
      <div class="info-item">
        <span class="label">sigma</span>
        <span class="desc">Std of effects (non-linearity/interaction)</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.morris-config {
  padding: 0.5rem 0;
}

.config-info {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-bottom: 1rem;
}

.info-badge {
  padding: 0.25rem 0.75rem;
  background: rgba(168, 85, 247, 0.2);
  color: #d8b4fe;
  border-radius: 4px;
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
}

.info-text {
  font-size: 0.8rem;
  color: var(--text-secondary, #94a3b8);
}

.settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
}

.setting-item {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.setting-item label {
  font-size: 0.8rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.setting-item input,
.setting-item select {
  padding: 0.5rem 0.75rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.85rem;
}

.setting-item .hint {
  font-size: 0.7rem;
  color: var(--accent-primary, #facc15);
  opacity: 0.8;
}

.param-space-section {
  background: rgba(0, 0, 0, 0.2);
  padding: 1rem;
  border-radius: 6px;
  margin-bottom: 1rem;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.75rem;
}

.section-header h5 {
  margin: 0;
  font-size: 0.85rem;
  color: var(--text-primary, #f1f5f9);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.add-btn {
  padding: 0.25rem 0.75rem;
  background: rgba(34, 197, 94, 0.2);
  color: #86efac;
  border: 1px solid rgba(34, 197, 94, 0.3);
  border-radius: 4px;
  font-size: 0.75rem;
  cursor: pointer;
}

.add-btn:hover {
  background: rgba(34, 197, 94, 0.3);
}

.param-table {
  width: 100%;
  border-collapse: collapse;
}

.param-table th,
.param-table td {
  padding: 0.5rem;
  text-align: left;
  border-bottom: 1px solid var(--border-color, #334155);
}

.param-table th {
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.param-name-cell {
  font-family: monospace;
  font-size: 0.8rem;
  color: var(--text-primary, #f1f5f9);
}

.param-table input {
  width: 100%;
  padding: 0.375rem 0.5rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.8rem;
}

.remove-btn {
  padding: 0.25rem 0.5rem;
  background: rgba(239, 68, 68, 0.2);
  color: #fca5a5;
  border: none;
  border-radius: 4px;
  font-size: 0.7rem;
  cursor: pointer;
}

.remove-btn:hover {
  background: rgba(239, 68, 68, 0.3);
}

.morris-info {
  display: flex;
  gap: 1.5rem;
  padding: 0.75rem;
  background: rgba(168, 85, 247, 0.1);
  border-radius: 6px;
  border: 1px solid rgba(168, 85, 247, 0.2);
}

.info-item {
  display: flex;
  gap: 0.5rem;
  align-items: baseline;
}

.info-item .label {
  font-family: monospace;
  font-weight: 600;
  color: #d8b4fe;
  font-size: 0.85rem;
}

.info-item .desc {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
}
</style>
