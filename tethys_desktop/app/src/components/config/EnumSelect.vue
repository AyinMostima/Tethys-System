<script setup lang="ts">
/**
 * EnumSelect Component
 *
 * Provides dropdown selection for enum-type configuration parameters.
 * Supports common analyzer enums like aggregation, norm, window, etc.
 */
import { computed } from 'vue'

interface Props {
  modelValue: string | number
  paramPath: string  // Full parameter path for enum lookup
  label?: string
  disabled?: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  'update:modelValue': [value: string | number]
}>()

// Common enum definitions based on parameter paths
const enumDefinitions: Record<string, (string | number)[]> = {
  // Harmonic Topology enums
  'analyzer.harmonic_topology.aggregation': ['frame_robust', 'global_sum', 'frame_mean', 'global_max'],
  'analyzer.harmonic_topology.norm': ['l2', 'max', 'l1', 'sum'],
  'analyzer.harmonic_topology.pcset.rounding': ['nearest', 'floor', 'ceil'],

  // Eventfulness enums
  'analyzer.eventfulness.peaks.height_method': ['mean', 'median', 'p75', 'mad', 'std'],
  'analyzer.eventfulness.novelty.frontend': ['log', 'pcen'],

  // Acoustic enums
  'analyzer.acoustic.spectrogram.window': ['hann', 'hamming', 'blackman', 'bartlett', 'flattop'],
  'analyzer.acoustic.r_compatible': ['soundecology', 'maad'],

  // Chord enums
  'analyzer.chord.observation_method': ['softmax', 'normalize', 'raw'],
  'analyzer.chord.hmm.initial_distribution': ['uniform', 'stationary'],
  'analyzer.chord.chroma_backend': ['librosa_chroma_stft', 'librosa_cqt', 'librosa_cens'],

  // Chroma enums
  'analyzer.chroma.backend': ['librosa_chroma_stft', 'librosa_cqt', 'librosa_cens'],
  'analyzer.chroma.window': ['hann', 'hamming', 'blackman', 'bartlett'],

  // Musical enums (subset)
  'analyzer.musical.key_mode': ['major', 'minor'],

  // Sensitivity analysis enums
  'analysis.sensitivity.method': ['grid', 'bayesian', 'sobol', 'morris'],
  'analysis.sensitivity.subset.strategy': ['random', 'sequential', 'stratified'],
  'analysis.sensitivity.noise_robustness.noise_types': ['white', 'pink', 'brown', 'red'],
  'analysis.sensitivity.ts_statistics': ['none', 'basic', 'extended', 'full'],
  'analysis.sensitivity.t_threshold_scan.height_methods': ['mean', 'median', 'p75', 'mad', 'std'],
  'analysis.sensitivity.bayesian.objective': ['stability', 'correlation', 'variance'],
  'analysis.sensitivity.bayesian.acq_func': ['gp_hedge', 'EI', 'PI', 'UCB'],
  'analysis.sensitivity.dtw_comparison.method': ['fast', 'exact'],
  'analysis.sensitivity.dtw_comparison.normalization': ['zscore', 'minmax', 'none'],
  'analysis.sensitivity.visualization.output_format': ['png', 'svg', 'pdf'],

  // Segmented analyzer enums
  'analyzer.segmented.segmentation.method': ['fixed_window', 'birdnet_background_bird'],
  'analyzer.segmented.output.format': ['nested_dict', 'flat'],

  // General device enum
  'global.device': ['cpu', 'cuda'],
  'global.batch_output_format': ['pkl', 'xlsx'],
}

// Extract last segment of path for lookup
const lastSegment = computed(() => {
  return props.paramPath.split('.').pop() || props.paramPath
})

// Find matching enum options
const enumOptions = computed(() => {
  // Try exact path match first
  if (props.paramPath in enumDefinitions) {
    return enumDefinitions[props.paramPath]
  }

  // Try last segment match
  if (lastSegment.value in enumDefinitions) {
    return enumDefinitions[lastSegment.value]
  }

  // Try partial path match
  const partialKey = Object.keys(enumDefinitions).find(key =>
    props.paramPath.includes(key.split('.').pop() || '')
  )
  if (partialKey) {
    return enumDefinitions[partialKey]
  }

  // Return empty array if no match found
  return []
})

// Check if this parameter has predefined enum values
const hasEnumOptions = computed(() => enumOptions.value.length > 0)

const localValue = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val)
})

// Display label for the enum value
const displayLabel = (value: string | number): string => {
  return String(value)
}
</script>

<template>
  <div v-if="hasEnumOptions" class="enum-select">
    <label v-if="label" :for="`enum-${paramPath}`" class="enum-label">
      {{ label }}
    </label>

    <select
      :id="`enum-${paramPath}`"
      v-model="localValue"
      :disabled="disabled"
      class="enum-input"
    >
      <option
        v-for="option in enumOptions"
        :key="String(option)"
        :value="option"
      >
        {{ displayLabel(option) }}
      </option>
    </select>
  </div>

  <!-- Fallback to default input if no enum options found -->
  <div v-else class="enum-fallback">
    <slot />
  </div>
</template>

<style scoped>
.enum-select {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.enum-label {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.enum-input {
  padding: 0.5rem 0.75rem;
  background: var(--bg-primary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.85rem;
  cursor: pointer;
}

.enum-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.enum-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.enum-fallback {
  display: contents;
}
</style>
