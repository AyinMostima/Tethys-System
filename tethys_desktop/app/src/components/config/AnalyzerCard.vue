<script setup lang="ts">
/**
 * AnalyzerCard Component
 *
 * Individual analyzer configuration card with toggle and expandable parameters.
 * Now supports array and enum parameters with no limit on number of parameters.
 */
import { ref, computed } from 'vue'
import ArrayInput from './ArrayInput.vue'
import EnumSelect from './EnumSelect.vue'

interface Props {
  name: string
  displayName: string
  config: Record<string, any>
  schema?: Record<string, any>
}

const props = defineProps<Props>()

const emit = defineEmits<{
  'update': [key: string, value: any]
  'toggle': []
}>()

const isExpanded = ref(false)

const isEnabled = computed(() => props.config?.enabled ?? false)

// Get display name from analyzer name
const analyzerDisplayName = computed(() => {
  const names: Record<string, string> = {
    acoustic: 'Acoustic Indices',
    yamnet: 'YAMNet (Audio Classification)',
    birdnet: 'BirdNET (Bird Detection)',
    harmonic_topology: 'H Metrics (Harmonic Topology)',
    eventfulness: 'T Metrics (Temporal Events)',
    chord: 'Chord Recognition',
    dissonance: 'Dissonance Analysis',
    tempo: 'Tempo Analysis',
    musical: 'Musical Features',
    chroma: 'Chroma Features',
    tonnetz: 'Tonnetz Analysis',
    segmented: 'Segmented Analysis'
  }
  return names[props.name] || props.displayName || props.name
})

// Extract configurable parameters (exclude 'enabled' and internal fields)
const configurableParams = computed(() => {
  const params: Array<{ key: string; value: any; type: string }> = []
  
  function extractParams(obj: Record<string, any>, prefix: string = '') {
    for (const [key, value] of Object.entries(obj)) {
      if (key === 'enabled' || key.startsWith('_')) continue
      
      const fullKey = prefix ? `${prefix}.${key}` : key
      const type = typeof value
      
      if (type === 'object' && value !== null && !Array.isArray(value)) {
        extractParams(value, fullKey)
      } else {
        params.push({ key: fullKey, value, type })
      }
    }
  }
  
  extractParams(props.config)
  return params
})

function handleParamChange(key: string, value: any, type: string) {
  let parsed = value
  if (type === 'number') {
    parsed = parseFloat(value) || 0
  } else if (type === 'boolean') {
    parsed = value === 'true' || value === true
  }
  emit('update', key, parsed)
}

// Check if a parameter key matches known enum parameters
function isEnumParameter(key: string): boolean {
  const enumKeys = [
    'aggregation', 'norm', 'rounding',
    'height_method', 'method', 'strategy',
    'window', 'backend', 'r_compatible',
    'observation_method', 'chroma_backend',
    'device', 'batch_output_format',
    'output_format', 'normalization', 'acq_func', 'objective',
    'frontend', 'initial_distribution', 'format', 'aggregate_method'
  ]
  const lastSegment = key.split('.').pop() || key
  return enumKeys.includes(lastSegment)
}
</script>

<template>
  <div class="analyzer-card" :class="{ enabled: isEnabled, expanded: isExpanded }">
    <!-- Header -->
    <div class="card-header" @click="isExpanded = !isExpanded">
      <div class="header-left">
        <label class="toggle-switch" @click.stop>
          <input 
            type="checkbox" 
            :checked="isEnabled"
            @change="$emit('toggle')"
          />
          <span class="toggle-slider"></span>
        </label>
        <span class="analyzer-name">{{ analyzerDisplayName }}</span>
      </div>
      
      <button class="expand-btn" :class="{ rotated: isExpanded }">
        <span class="chevron">&#9660;</span>
      </button>
    </div>

    <!-- Parameters (expandable) -->
    <div v-show="isExpanded" class="card-params">
      <div v-if="configurableParams.length === 0" class="no-params">
        No configurable parameters
      </div>

      <div v-else class="params-grid">
        <div
          v-for="param in configurableParams"
          :key="param.key"
          class="param-item"
        >
          <label :for="`param-${name}-${param.key}`" class="param-label">
            {{ param.key.split('.').pop() }}
          </label>

          <!-- Array parameter -->
          <ArrayInput
            v-if="param.type === 'object' && Array.isArray(param.value)"
            :model-value="param.value"
            :item-type="Array.isArray(param.value) && param.value.length > 0 && typeof param.value[0] === 'number' ? 'number' : 'string'"
            :disabled="!isEnabled"
            @update:model-value="handleParamChange(param.key, $event, param.type)"
          />

          <!-- Enum parameter -->
          <EnumSelect
            v-else-if="param.type === 'string' && isEnumParameter(param.key)"
            :model-value="param.value"
            :param-path="`${name}.${param.key}`"
            :disabled="!isEnabled"
            @update:model-value="handleParamChange(param.key, $event, param.type)"
          />

          <!-- Boolean parameter -->
          <select
            v-else-if="param.type === 'boolean'"
            :id="`param-${name}-${param.key}`"
            class="param-input"
            :value="param.value"
            :disabled="!isEnabled"
            @change="handleParamChange(param.key, ($event.target as HTMLSelectElement).value, param.type)"
          >
            <option value="true">true</option>
            <option value="false">false</option>
          </select>

          <!-- Number parameter -->
          <input
            v-else-if="param.type === 'number'"
            :id="`param-${name}-${param.key}`"
            type="number"
            class="param-input"
            :value="param.value"
            :disabled="!isEnabled"
            @change="handleParamChange(param.key, ($event.target as HTMLInputElement).value, param.type)"
          />

          <!-- String / Other parameter -->
          <input
            v-else
            :id="`param-${name}-${param.key}`"
            type="text"
            class="param-input"
            :value="param.value"
            :disabled="!isEnabled"
            @change="handleParamChange(param.key, ($event.target as HTMLInputElement).value, param.type)"
          />
        </div>
      </div>

      <div class="param-count">
        {{ configurableParams.length }} parameter{{ configurableParams.length !== 1 ? 's' : '' }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.analyzer-card {
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 8px;
  overflow: hidden;
  transition: border-color 0.2s;
}

.analyzer-card.enabled {
  border-color: var(--accent-primary, #facc15);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.875rem 1rem;
  cursor: pointer;
  user-select: none;
}

.card-header:hover {
  background: rgba(255, 255, 255, 0.02);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

/* Toggle Switch */
.toggle-switch {
  position: relative;
  width: 40px;
  height: 22px;
  cursor: pointer;
}

.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.toggle-slider {
  position: absolute;
  inset: 0;
  background: var(--border-color, #334155);
  border-radius: 11px;
  transition: background 0.2s;
}

.toggle-slider::before {
  content: '';
  position: absolute;
  width: 16px;
  height: 16px;
  left: 3px;
  bottom: 3px;
  background: #fff;
  border-radius: 50%;
  transition: transform 0.2s;
}

.toggle-switch input:checked + .toggle-slider {
  background: var(--accent-primary, #facc15);
}

.toggle-switch input:checked + .toggle-slider::before {
  transform: translateX(18px);
}

.analyzer-name {
  font-weight: 500;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.95rem;
}

.analyzer-card:not(.enabled) .analyzer-name {
  color: var(--text-secondary, #64748b);
}

.expand-btn {
  background: none;
  border: none;
  color: var(--text-secondary, #64748b);
  cursor: pointer;
  padding: 0.25rem;
  transition: transform 0.2s;
}

.expand-btn.rotated {
  transform: rotate(180deg);
}

.chevron {
  font-size: 0.75rem;
}

/* Parameters Section */
.card-params {
  padding: 0.75rem 1rem 1rem;
  border-top: 1px solid var(--border-color, #334155);
  background: rgba(0, 0, 0, 0.2);
}

.no-params {
  color: var(--text-secondary, #64748b);
  font-size: 0.85rem;
  font-style: italic;
}

.params-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 0.75rem;
}

.param-item {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.param-label {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.param-input {
  padding: 0.5rem 0.75rem;
  background: var(--bg-primary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.85rem;
}

.param-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.param-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.param-count {
  margin-top: 0.75rem;
  padding-top: 0.5rem;
  border-top: 1px solid var(--border-color, #334155);
  font-size: 0.8rem;
  color: var(--text-secondary, #64748b);
  text-align: center;
}
</style>
