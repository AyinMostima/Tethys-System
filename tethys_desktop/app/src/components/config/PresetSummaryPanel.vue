<script setup lang="ts">
import { ref, computed, watch } from 'vue';
import { api } from '@/api/client';
import { useConfigStore } from '@/stores/config';
// PresetInfo type removed - using any[] for presets prop flexibility

interface Props {
  selectedPresets: string[];  // Array for better Vue reactivity
  presets?: any[];  // Accept any preset-like objects (Preset from PresetsTab or PresetInfo)
  presetOrder?: string[];  // Optional priority order from PresetOrderPanel (list of preset names)
}

const props = defineProps<Props>();

const emit = defineEmits<{
  movePreset: [name: string, direction: 'up' | 'down'];
  loadMerged: [];
}>();

// Handle move button click
function handleMove(presetName: string, direction: 'up' | 'down') {
  emit('movePreset', presetName, direction);
}

interface GlobalSettings {
  device: string;
  batchSize: number;
  denoising: boolean;
  outputFormat: string;
}

interface AnalyzerInfo {
  name: string;
  enabled: boolean;
  sourcePreset: string;
}

interface ConfigConflict {
  param: string;
  sources: string[];
  values: any[];
}

// Enhanced: Track preset info with priority number
interface OrderedPresetInfo {
  name: string;
  priority: number;
  loaded: boolean;
}

interface MergedPreview {
  globalSettings: GlobalSettings;
  enabledAnalyzers: AnalyzerInfo[];
  disabledAnalyzers: string[];
  conflicts: ConfigConflict[];
  // Enhanced: Track preset loading order
  presetLoadOrder: OrderedPresetInfo[];
}

const isLoading = ref(false);
const configStore = useConfigStore();

const mergedPreview = ref<MergedPreview>({
  globalSettings: {
    device: 'cpu',
    batchSize: 2,
    denoising: false,
    outputFormat: 'pkl'
  },
  enabledAnalyzers: [],
  disabledAnalyzers: [],
  conflicts: [],
  presetLoadOrder: []
});

// Computed for reactive selection count
const selectedCount = computed(() => props.selectedPresets?.length || 0);

// Watch for selection changes using computed length (more reliable for arrays)
watch([selectedCount, () => props.presetOrder?.length, () => configStore.config], async () => {
  console.log('[PresetSummaryPanel] Watch triggered - selectedCount:', selectedCount.value);
  await computeMergedPreview();
}, { immediate: true });

// Also watch the actual array content (for reordering)
watch(() => [...(props.selectedPresets || [])], async (newVal, oldVal) => {
  if (JSON.stringify(newVal) !== JSON.stringify(oldVal)) {
    console.log('[PresetSummaryPanel] Selection content changed:', newVal);
    await computeMergedPreview();
  }
}, { deep: true });

async function computeMergedPreview() {
  const currentGlobal = configStore.config.global;
  const currentAnalyzer = configStore.config.analyzer;

  // Build analyzer info from current configStore (always shows effective config)
  const enabledAnalyzers: AnalyzerInfo[] = [];
  const disabledAnalyzers: string[] = [];
  if (currentAnalyzer) {
    Object.entries(currentAnalyzer).forEach(([name, cfg]: [string, any]) => {
      if (cfg && cfg.enabled) {
        enabledAnalyzers.push({ name, enabled: true, sourcePreset: 'current config' });
      } else {
        disabledAnalyzers.push(name);
      }
    });
  }

  // Defensive: get selected presets as array
  const selectedArray = Array.from(props.selectedPresets || []);
  const selectedCount = selectedArray.length;
  
  console.log('[PresetSummaryPanel] Selected presets:', selectedCount, selectedArray);

  if (selectedCount === 0) {
    // Show current configStore config even when no presets selected
    mergedPreview.value = {
      globalSettings: {
        device: currentGlobal?.device || 'cpu',
        batchSize: currentGlobal?.batch_size || 2,
        denoising: currentGlobal?.denoising?.enabled || false,
        outputFormat: currentGlobal?.batch_output_format || 'pkl'
      },
      enabledAnalyzers,
      disabledAnalyzers,
      conflicts: [],
      presetLoadOrder: []
    };
    return;
  }

  isLoading.value = true;
  try {
    // Sort selected presets by priority order if provided
    let selectedPresetNames = [...selectedArray];
    if (props.presetOrder && props.presetOrder.length > 0) {
      selectedPresetNames.sort((a, b) => {
        const indexA = props.presetOrder!.indexOf(a);
        const indexB = props.presetOrder!.indexOf(b);
        const priorityA = indexA === -1 ? 9999 : indexA;
        const priorityB = indexB === -1 ? 9999 : indexB;
        return priorityA - priorityB;
      });
    }

    // Load all selected presets
    const loadedConfigs = await Promise.all(
      selectedPresetNames.map(async (name) => {
        try {
          const response = await api.getPreset(name);
          return { name, config: response.data };
        } catch (e) {
          console.warn(`Failed to load preset ${name}:`, e);
          return null;
        }
      })
    );

    const validConfigs = loadedConfigs.filter(c => c !== null) as Array<{ name: string; config: any }>;

    // Always build presetLoadOrder from selected names, even if API calls fail
    // This ensures users can always see and reorder their selections
    const presetLoadOrder: OrderedPresetInfo[] = selectedPresetNames.map((name, index) => ({
      name,
      priority: index,
      loaded: validConfigs.some(c => c.name === name)
    }));
    
    console.log('[PresetSummaryPanel] Built presetLoadOrder:', presetLoadOrder);

    if (validConfigs.length === 0) {
      // Even if no configs loaded successfully, show the selection order
      mergedPreview.value = {
        globalSettings: {
          device: currentGlobal?.device || 'cpu',
          batchSize: currentGlobal?.batch_size || 2,
          denoising: currentGlobal?.denoising?.enabled || false,
          outputFormat: currentGlobal?.batch_output_format || 'pkl'
        },
        enabledAnalyzers,
        disabledAnalyzers: [],
        conflicts: [],
        presetLoadOrder
      };
      isLoading.value = false;
      return;
    }

    // Deep merge configs (same logic as config store)
    // Start with LOWEST priority (last in array), then merge higher priority on top
    let mergedConfig = validConfigs[validConfigs.length - 1].config;
    const analyzerSources: Record<string, string> = {};

    // Merge from second-to-last back to first (highest priority wins)
    for (let i = validConfigs.length - 2; i >= 0; i--) {
      mergedConfig = mergeDeep(mergedConfig, validConfigs[i].config);
    }

    // Track which preset enabled which analyzer
    // Go through configs in priority order (reverse to see final source)
    for (let i = validConfigs.length - 1; i >= 0; i--) {
      const cfg = validConfigs[i].config;
      if (cfg.analyzer) {
        Object.entries(cfg.analyzer).forEach(([name, analyzerCfg]: [string, any]) => {
          if (analyzerCfg && analyzerCfg.enabled && !analyzerSources[name]) {
            analyzerSources[name] = validConfigs[i].name;
          }
        });
      }
    }
    // Build globalSettings from the first variable declarations at function top
    // Note: currentGlobal and enabledAnalyzers/disabledAnalyzers are already declared above

    // Update analyzer sources based on loaded configs
    const finalEnabledAnalyzers: AnalyzerInfo[] = [];
    const finalDisabledAnalyzers: string[] = [];

    const finalAnalyzerConfig = configStore.config.analyzer;
    if (finalAnalyzerConfig) {
      Object.entries(finalAnalyzerConfig).forEach(([name, cfg]: [string, any]) => {
        if (cfg && cfg.enabled) {
          finalEnabledAnalyzers.push({
            name,
            enabled: true,
            sourcePreset: analyzerSources[name] || 'current config'
          });
        } else {
          finalDisabledAnalyzers.push(name);
        }
      });
    }

    // Get fresh global settings from configStore
    const finalGlobal = configStore.config.global;
    const globalSettings: GlobalSettings = {
      device: finalGlobal?.device || 'cpu',
      batchSize: finalGlobal?.batch_size || 2,
      denoising: finalGlobal?.denoising?.enabled || false,
      outputFormat: finalGlobal?.batch_output_format || 'pkl'
    };

    // Detect conflicts (simplified - check if same param has different values)
    const conflicts = detectConflicts(validConfigs);

    // presetLoadOrder is already built above (before validConfigs check)

    mergedPreview.value = {
      globalSettings,
      enabledAnalyzers: finalEnabledAnalyzers,
      disabledAnalyzers: finalDisabledAnalyzers,
      conflicts,
      presetLoadOrder
    };
  } catch (e) {
    console.error('Failed to compute merged preview:', e);
  } finally {
    isLoading.value = false;
  }
}

function mergeDeep(target: any, source: any): any {
  const output = { ...target };
  if (isObject(target) && isObject(source)) {
    Object.keys(source).forEach(key => {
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
  return item && typeof item === 'object' && !Array.isArray(item);
}

function detectConflicts(configs: Array<{ name: string; config: any }>): ConfigConflict[] {
  const conflicts: ConfigConflict[] = [];
  
  // Check for common global parameter conflicts
  const globalParams = ['device', 'batch_size', 'batch_output_format'];
  
  globalParams.forEach(param => {
    const values: any[] = [];
    const sources: string[] = [];
    
    configs.forEach(({ name, config }) => {
      const value = config.global?.[param];
      if (value !== undefined) {
        const existingIndex = values.findIndex(v => JSON.stringify(v) === JSON.stringify(value));
        if (existingIndex === -1) {
          values.push(value);
          sources.push(name);
        }
      }
    });
    
    if (values.length > 1) {
      conflicts.push({
        param: `global.${param}`,
        sources,
        values
      });
    }
  });
  
  return conflicts;
}

const enabledAnalyzerCount = computed(() => mergedPreview.value.enabledAnalyzers.length);
const totalPresetCount = computed(() => props.selectedPresets.length);
const hasConflicts = computed(() => mergedPreview.value.conflicts.length > 0);

// Direct order list from selectedPresets - always reflects current selection
const orderList = computed(() => {
  // Use presetOrder if available, otherwise selectedPresets order
  const order = props.presetOrder?.length 
    ? props.presetOrder.filter(name => props.selectedPresets.includes(name))
    : [...props.selectedPresets];
  
  return order.map((name, index) => ({
    name,
    priority: index,
    loaded: true  // Always true since we're showing selection, not API result
  }));
});
</script>

<template>
  <div class="preset-summary-panel">
    <!-- Header -->
    <div class="panel-header">
      <div class="header-left">
        <h4 class="panel-title">Merged Preset Preview</h4>
        <span class="preset-count-badge">
          {{ totalPresetCount }} preset{{ totalPresetCount !== 1 ? 's' : '' }} selected
        </span>
      </div>
      <div class="header-right">
        <span v-if="hasConflicts" class="conflict-warning">
          [!] {{ mergedPreview.conflicts.length }} conflict{{ mergedPreview.conflicts.length > 1 ? 's' : '' }}
        </span>
      </div>
    </div>

    <!-- Loading State -->
    <div v-if="isLoading" class="loading-state">
      <span class="spinner"></span>
      Computing merged configuration...
    </div>

    <!-- Empty State -->
    <div v-else-if="totalPresetCount === 0" class="empty-state">
      <p>Select presets to see merged configuration preview</p>
    </div>

    <!-- Content -->
    <div v-else class="panel-content">
      <!-- Preset Load Order - Always show when presets are selected -->
      <div class="section load-order-section" v-if="totalPresetCount > 0">
        <div class="section-header">
          <span class="section-title">Load Order (Priority)</span>
          <span class="priority-note">Higher priority overrides lower</span>
        </div>
        <div class="load-order-list">
          <div 
            v-for="(preset, index) in orderList"
            :key="preset.name"
            class="load-order-item"
            :class="{ 'not-loaded': !preset.loaded }"
          >
            <!-- Sort Buttons -->
            <div class="sort-buttons">
              <button 
                class="btn-sort btn-up" 
                :disabled="index === 0"
                @click="handleMove(preset.name, 'up')"
                title="Move up (higher priority)"
              >
                <svg width="12" height="12" viewBox="0 0 12 12"><path d="M6 2L2 7h8L6 2z" fill="currentColor"/></svg>
              </button>
              <button 
                class="btn-sort btn-down"
                :disabled="index === orderList.length - 1"
                @click="handleMove(preset.name, 'down')"
                title="Move down (lower priority)"
              >
                <svg width="12" height="12" viewBox="0 0 12 12"><path d="M6 10L2 5h8L6 10z" fill="currentColor"/></svg>
              </button>
            </div>
            <span class="priority-number">#{{ index }}</span>
            <span class="preset-name">{{ preset.name }}</span>
            <span v-if="index === 0" class="override-badge">
              FINAL
            </span>
            <span v-else-if="!preset.loaded" class="failed-badge">
              FAILED
            </span>
          </div>
        </div>
        <!-- Action Button -->
        <div class="load-order-actions">
          <button class="btn-apply-load" @click="emit('loadMerged')">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M8 1v10M4 7l4 4 4-4M2 14h12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            </svg>
            Apply Order & Load
          </button>
        </div>
      </div>

      <!-- Global Settings -->
      <div class="section">
        <div class="section-header">
          <span class="section-title">Global Settings</span>
        </div>
        <div class="settings-grid">
          <div class="setting-item">
            <span class="setting-key">Device</span>
            <span class="setting-value">{{ mergedPreview.globalSettings.device }}</span>
          </div>
          <div class="setting-item">
            <span class="setting-key">Batch Size</span>
            <span class="setting-value">{{ mergedPreview.globalSettings.batchSize }}</span>
          </div>
          <div class="setting-item">
            <span class="setting-key">Denoising</span>
            <span class="setting-value" :class="{ enabled: mergedPreview.globalSettings.denoising }">
              {{ mergedPreview.globalSettings.denoising ? 'ON' : 'OFF' }}
            </span>
          </div>
          <div class="setting-item">
            <span class="setting-key">Output Format</span>
            <span class="setting-value">{{ mergedPreview.globalSettings.outputFormat }}</span>
          </div>
        </div>
      </div>

      <!-- Analyzers -->
      <div class="section">
        <div class="section-header">
          <span class="section-title">Analyzers</span>
          <span class="analyzer-count">{{ enabledAnalyzerCount }} enabled</span>
        </div>
        
        <div v-if="mergedPreview.enabledAnalyzers.length > 0" class="analyzers-list">
          <div 
            v-for="analyzer in mergedPreview.enabledAnalyzers" 
            :key="analyzer.name"
            class="analyzer-chip enabled"
          >
            <span class="analyzer-name">{{ analyzer.name }}</span>
            <span class="analyzer-source">{{ analyzer.sourcePreset }}</span>
          </div>
        </div>
        <div v-else class="no-analyzers">
          No analyzers enabled
        </div>

        <!-- Show disabled analyzers collapsed -->
        <details v-if="mergedPreview.disabledAnalyzers.length > 0" class="disabled-analyzers">
          <summary>
            Disabled ({{ mergedPreview.disabledAnalyzers.length }})
          </summary>
          <div class="analyzers-list">
            <div 
              v-for="analyzer in mergedPreview.disabledAnalyzers" 
              :key="analyzer"
              class="analyzer-chip disabled"
            >
              {{ analyzer }}
            </div>
          </div>
        </details>
      </div>

      <!-- Conflicts Warning -->
      <div v-if="hasConflicts" class="section conflicts-section">
        <div class="section-header">
          <span class="section-title warning">Configuration Conflicts</span>
        </div>
        <div class="conflicts-list">
          <div v-for="(conflict, idx) in mergedPreview.conflicts" :key="idx" class="conflict-item">
            <span class="conflict-param">{{ conflict.param }}</span>
            <div class="conflict-details">
              <span v-for="(source, sIdx) in conflict.sources" :key="sIdx" class="conflict-source">
                {{ source }}: {{ JSON.stringify(conflict.values[sIdx]) }}
              </span>
            </div>
          </div>
        </div>
        <p class="conflict-note">
          Higher priority presets will override lower priority values
        </p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.preset-summary-panel {
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 8px;
  margin-bottom: 1rem;
  overflow: hidden;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 1rem;
  background: rgba(59, 130, 246, 0.1);
  border-bottom: 1px solid var(--border-color, #334155);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.panel-title {
  margin: 0;
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--accent-primary, #facc15);
}

.preset-count-badge {
  padding: 0.2rem 0.5rem;
  background: rgba(59, 130, 246, 0.2);
  border: 1px solid rgba(59, 130, 246, 0.4);
  border-radius: 4px;
  font-size: 0.7rem;
  color: var(--blue, #3b82f6);
  font-weight: 600;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.conflict-warning {
  padding: 0.25rem 0.5rem;
  background: rgba(239, 68, 68, 0.15);
  border: 1px solid rgba(239, 68, 68, 0.4);
  border-radius: 4px;
  font-size: 0.7rem;
  color: var(--red, #ef4444);
  font-weight: 600;
}

.loading-state,
.empty-state {
  padding: 2rem;
  text-align: center;
  color: var(--text-secondary, #64748b);
  font-size: 0.85rem;
}

.spinner {
  display: inline-block;
  width: 16px;
  height: 16px;
  border: 2px solid rgba(100, 116, 139, 0.3);
  border-top-color: var(--accent-primary, #facc15);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  margin-right: 0.5rem;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.panel-content {
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.section {
  background: rgba(15, 23, 42, 0.5);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  padding: 0.75rem;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.5rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid rgba(100, 116, 139, 0.2);
}

.section-title {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.section-title.warning {
  color: var(--red, #ef4444);
}

.analyzer-count {
  font-size: 0.7rem;
  color: #22c55e;
  font-weight: 600;
}

/* Settings Grid */
.settings-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 0.5rem;
}

.setting-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.4rem 0.5rem;
  background: rgba(59, 130, 246, 0.08);
  border-radius: 4px;
}

.setting-key {
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
  font-weight: 500;
}

.setting-value {
  font-size: 0.75rem;
  color: var(--text-primary, #f1f5f9);
  font-weight: 600;
  font-family: 'Consolas', monospace;
}

.setting-value.enabled {
  color: #22c55e;
}

/* Analyzers List */
.analyzers-list {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.analyzer-chip {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.3rem 0.5rem;
  border-radius: 4px;
  font-size: 0.7rem;
}

.analyzer-chip.enabled {
  background: rgba(34, 197, 94, 0.15);
  border: 1px solid rgba(34, 197, 94, 0.3);
}

.analyzer-chip.enabled .analyzer-name {
  color: #22c55e;
  font-weight: 600;
}

.analyzer-chip.enabled .analyzer-source {
  color: var(--text-secondary, #94a3b8);
  font-size: 0.6rem;
  opacity: 0.8;
}

.analyzer-chip.disabled {
  background: rgba(100, 116, 139, 0.1);
  border: 1px solid rgba(100, 116, 139, 0.2);
  color: var(--text-secondary, #64748b);
}

.no-analyzers {
  padding: 0.75rem;
  text-align: center;
  color: var(--text-secondary, #64748b);
  font-size: 0.75rem;
  font-style: italic;
}

/* Disabled Analyzers Details */
.disabled-analyzers {
  margin-top: 0.5rem;
}

.disabled-analyzers summary {
  cursor: pointer;
  font-size: 0.7rem;
  color: var(--text-secondary, #64748b);
  padding: 0.25rem 0.5rem;
  background: rgba(100, 116, 139, 0.1);
  border-radius: 4px;
  user-select: none;
}

.disabled-analyzers summary:hover {
  background: rgba(100, 116, 139, 0.2);
}

/* Conflicts Section */
.conflicts-section {
  background: rgba(239, 68, 68, 0.08);
  border-color: rgba(239, 68, 68, 0.3);
}

.conflicts-list {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.conflict-item {
  padding: 0.5rem;
  background: rgba(15, 23, 42, 0.6);
  border-radius: 4px;
}

.conflict-param {
  display: block;
  font-size: 0.7rem;
  font-weight: 600;
  color: var(--red, #ef4444);
  margin-bottom: 0.3rem;
}

.conflict-details {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.conflict-source {
  font-size: 0.65rem;
  color: var(--text-secondary, #94a3b8);
  font-family: 'Consolas', monospace;
}

.conflict-note {
  margin: 0.5rem 0 0 0;
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
  font-style: italic;
}

/* Responsive */
@media (max-width: 600px) {
  .settings-grid {
    grid-template-columns: 1fr;
  }
}

/* Preset Load Order Section */
.load-order-list {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}

.load-order-item {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.4rem 0.6rem;
  background: rgba(59, 130, 246, 0.08);
  border-radius: 4px;
  border-left: 3px solid rgba(59, 130, 246, 0.4);
  transition: background 0.15s ease;
}

.load-order-item:hover {
  background: rgba(59, 130, 246, 0.12);
}

.load-order-item.not-loaded {
  opacity: 0.5;
  border-left-color: rgba(239, 68, 68, 0.4);
  background: rgba(239, 68, 68, 0.05);
}

.priority-number {
  font-size: 0.7rem;
  font-weight: 700;
  color: var(--blue, #3b82f6);
  background: rgba(59, 130, 246, 0.2);
  padding: 0.15rem 0.35rem;
  border-radius: 3px;
  min-width: 1.5rem;
  text-align: center;
}

.load-order-item .preset-name {
  flex: 1;
  font-size: 0.75rem;
  font-weight: 500;
  color: var(--text-primary, #f1f5f9);
}

.override-badge {
  font-size: 0.6rem;
  font-weight: 700;
  color: #22c55e;
  background: rgba(34, 197, 94, 0.15);
  padding: 0.15rem 0.4rem;
  border-radius: 3px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.failed-badge {
  font-size: 0.6rem;
  font-weight: 600;
  color: var(--red, #ef4444);
  background: rgba(239, 68, 68, 0.15);
  padding: 0.15rem 0.4rem;
  border-radius: 3px;
}

.priority-note {
  font-size: 0.65rem;
  color: var(--text-secondary, #94a3b8);
  font-style: italic;
}

.override-arrow {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  justify-content: center;
  padding: 0.3rem 0;
  color: #22c55e;
  font-size: 0.65rem;
  opacity: 0.7;
}

.override-arrow svg {
  transform: rotate(180deg);
}

/* Sort Buttons */
.sort-buttons {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.btn-sort {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 16px;
  padding: 0;
  border: none;
  border-radius: 3px;
  background: rgba(139, 92, 246, 0.25);
  color: #a78bfa;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-sort:hover:not(:disabled) {
  background: rgba(139, 92, 246, 0.5);
  color: #fff;
  transform: scale(1.1);
}

.btn-sort:active:not(:disabled) {
  transform: scale(0.95);
  background: #8b5cf6;
}

.btn-sort:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.btn-sort svg {
  width: 10px;
  height: 10px;
}

/* Load Order Actions */
.load-order-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 0.75rem;
  padding-top: 0.75rem;
  border-top: 1px solid rgba(148, 163, 184, 0.15);
}

.btn-apply-load {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.6rem 1.2rem;
  border: none;
  border-radius: 6px;
  background: linear-gradient(135deg, #8b5cf6 0%, #6366f1 100%);
  color: #fff;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 4px 15px rgba(139, 92, 246, 0.35);
  transition: all 0.2s ease;
}

.btn-apply-load:hover {
  background: linear-gradient(135deg, #a78bfa 0%, #818cf8 100%);
  box-shadow: 0 6px 20px rgba(139, 92, 246, 0.5);
  transform: translateY(-2px);
}

.btn-apply-load:active {
  transform: translateY(0);
  box-shadow: 0 2px 10px rgba(139, 92, 246, 0.3);
}

.btn-apply-load svg {
  width: 14px;
  height: 14px;
}

/* Load Order Section Styling */
.load-order-section {
  background: rgba(139, 92, 246, 0.03);
  border: 1px solid rgba(139, 92, 246, 0.15);
  border-radius: 8px;
  padding: 0.75rem;
}
</style>
