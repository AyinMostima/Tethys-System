<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  PARAMETER_REGISTRY,
  ANALYZER_DISPLAY_NAMES,
  getParameterCount,
  getSensitivityCounts,
  PRESETS,
  type ParameterGridConfig
} from '@/utils/parameterRegistry'
import ArrayInput from '../../ArrayInput.vue'

const props = defineProps<{
  modelValue: ParameterGridConfig
  availableAnalyzers?: string[]
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: ParameterGridConfig): void
}>()

// Track which analyzers are expanded
const expandedAnalyzers = ref<Set<string>>(new Set())

// Available analyzers (all or filtered)
const analyzers = computed(() => {
  if (props.availableAnalyzers && props.availableAnalyzers.length > 0) {
    return props.availableAnalyzers.filter(a => PARAMETER_REGISTRY[a])
  }
  return Object.keys(PARAMETER_REGISTRY)
})

// Toggle analyzer expansion
function toggleAnalyzer(analyzer: string) {
  if (expandedAnalyzers.value.has(analyzer)) {
    expandedAnalyzers.value.delete(analyzer)
  } else {
    expandedAnalyzers.value.add(analyzer)
  }
  // Force reactivity
  expandedAnalyzers.value = new Set(expandedAnalyzers.value)
}

// Get current values for a parameter
function getParamValues(analyzer: string, paramPath: string): (number | string)[] {
  const analyzerConfig = props.modelValue[analyzer]
  if (!analyzerConfig) return []
  return analyzerConfig[paramPath] || []
}



// Update parameter values
function updateParamValues(analyzer: string, paramPath: string, values: (number | string)[]) {
  const newConfig = { ...props.modelValue }
  
  if (!newConfig[analyzer]) {
    newConfig[analyzer] = {}
  }
  
  if (values.length === 0) {
    delete newConfig[analyzer][paramPath]
    // Clean up empty analyzer configs
    if (Object.keys(newConfig[analyzer]).length === 0) {
      delete newConfig[analyzer]
    }
  } else {
    newConfig[analyzer][paramPath] = values
  }
  
  emit('update:modelValue', newConfig)
}

// Apply preset
function applyPreset(presetName: string) {
  if (presetName === '') {
    emit('update:modelValue', {})
    return
  }
  
  const preset = PRESETS[presetName as keyof typeof PRESETS]
  if (preset) {
    emit('update:modelValue', JSON.parse(JSON.stringify(preset)))
  }
}

// Get sensitivity badge class
function getSensitivityClass(level: string): string {
  return `sensitivity-badge sensitivity-${level.toLowerCase()}`
}

// Get analyzer display name
function getAnalyzerDisplayName(analyzer: string): string {
  return ANALYZER_DISPLAY_NAMES[analyzer] || analyzer
}

// Count enabled params for an analyzer
function getEnabledParamCount(analyzer: string): number {
  const config = props.modelValue[analyzer]
  if (!config) return 0
  return Object.keys(config).filter(k => config[k]?.length > 0).length
}
</script>

<template>
  <div class="parameter-grid-panel">
    <!-- Preset Selector -->
    <div class="preset-section">
      <label>Quick Preset</label>
      <select @change="applyPreset(($event.target as HTMLSelectElement).value)">
        <option value="">Custom</option>
        <option value="quick_test">Quick Test (minimal)</option>
        <option value="standard">Standard (recommended)</option>
        <option value="deep_analysis">Deep Analysis (comprehensive)</option>
      </select>
    </div>

    <!-- Analyzer Groups -->
    <div class="analyzer-groups">
      <div
        v-for="analyzer in analyzers"
        :key="analyzer"
        class="analyzer-group"
        :class="{ expanded: expandedAnalyzers.has(analyzer) }"
      >
        <!-- Analyzer Header -->
        <div class="analyzer-header" @click="toggleAnalyzer(analyzer)">
          <div class="analyzer-header-left">
            <span class="expand-icon">{{ expandedAnalyzers.has(analyzer) ? '▼' : '▶' }}</span>
            <span class="analyzer-name">{{ getAnalyzerDisplayName(analyzer) }}</span>
          </div>
          <div class="analyzer-header-right">
            <span class="param-count">
              {{ getEnabledParamCount(analyzer) }} / {{ getParameterCount(analyzer) }} params
            </span>
            <span
              v-if="getSensitivityCounts(analyzer).high > 0"
              class="sensitivity-indicator high"
              :title="`${getSensitivityCounts(analyzer).high} HIGH sensitivity params`"
            >
              H:{{ getSensitivityCounts(analyzer).high }}
            </span>
          </div>
        </div>

        <!-- Analyzer Parameters -->
        <div v-if="expandedAnalyzers.has(analyzer)" class="analyzer-params">
          <div
            v-for="(spec, paramPath) in PARAMETER_REGISTRY[analyzer]"
            :key="paramPath"
            class="param-item"
          >
            <div class="param-header">
              <span class="param-name">{{ paramPath }}</span>
              <span :class="getSensitivityClass(spec.sensitive)">
                {{ spec.sensitive }}
              </span>
            </div>
            <div class="param-description">{{ spec.description }}</div>
            <div class="param-editor">
              <div class="param-type">Type: {{ spec.type }} | Default: {{ spec.default }}</div>
              <ArrayInput
                :model-value="getParamValues(analyzer, paramPath as string)"
                :item-type="spec.type === 'str' ? 'string' : 'number'"
                :placeholder="`Available: ${spec.range.join(', ')}`"
                @update:model-value="updateParamValues(analyzer, paramPath as string, $event)"
              />
              <div class="param-range-hint">
                Range: {{ spec.range.join(', ') }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.parameter-grid-panel {
  padding: 0.5rem 0;
}

.preset-section {
  display: flex;
  align-items: center;
  gap: 1rem;
  margin-bottom: 1rem;
  padding: 0.75rem;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 6px;
}

.preset-section label {
  font-size: 0.85rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.preset-section select {
  flex: 1;
  padding: 0.5rem 0.75rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.85rem;
}

.analyzer-groups {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.analyzer-group {
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  overflow: hidden;
}

.analyzer-group.expanded {
  border-color: var(--accent-primary, #facc15);
}

.analyzer-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 1rem;
  background: rgba(255, 255, 255, 0.03);
  cursor: pointer;
  user-select: none;
}

.analyzer-header:hover {
  background: rgba(255, 255, 255, 0.06);
}

.analyzer-header-left {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.expand-icon {
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
}

.analyzer-name {
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
}

.analyzer-header-right {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.param-count {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
}

.sensitivity-indicator {
  font-size: 0.65rem;
  padding: 0.125rem 0.375rem;
  border-radius: 3px;
  font-weight: 600;
}

.sensitivity-indicator.high {
  background: rgba(239, 68, 68, 0.2);
  color: #fca5a5;
}

.analyzer-params {
  padding: 1rem;
  background: rgba(0, 0, 0, 0.2);
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.param-item {
  padding: 0.75rem;
  background: rgba(255, 255, 255, 0.02);
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.05);
}

.param-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.375rem;
}

.param-name {
  font-weight: 500;
  color: var(--text-primary, #f1f5f9);
  font-family: monospace;
  font-size: 0.85rem;
}

.sensitivity-badge {
  padding: 0.125rem 0.5rem;
  border-radius: 4px;
  font-size: 0.65rem;
  font-weight: 600;
  text-transform: uppercase;
}

.sensitivity-high {
  background: rgba(239, 68, 68, 0.2);
  color: #fca5a5;
}

.sensitivity-medium {
  background: rgba(234, 179, 8, 0.2);
  color: #fde047;
}

.sensitivity-low {
  background: rgba(34, 197, 94, 0.2);
  color: #86efac;
}

.param-description {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
  margin-bottom: 0.5rem;
}

.param-editor {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.param-type {
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
  opacity: 0.7;
}

.param-range-hint {
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
  opacity: 0.6;
  font-style: italic;
}
</style>
