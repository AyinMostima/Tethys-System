<script setup lang="ts">
/**
 * PresetsTab - Preset Management Interface
 *
 * Load, save, and manage configuration presets.
 */
import { ref, computed, onMounted, watch } from "vue";
import { storeToRefs } from "pinia";
import { useConfigStore } from "@/stores/config";
import { useProjectsStore } from "@/stores/projects";
import { api } from "@/api/client";
import PresetOrderPanel from "../PresetOrderPanel.vue";
import PresetSummaryPanel from "../PresetSummaryPanel.vue";

// Priority Manager modal state
const showPriorityManager = ref(false);

const configStore = useConfigStore();
const projectsStore = useProjectsStore();

// ... existing interfaces ...

// Save current config as preset
async function saveAsPreset() {
  if (!newPresetName.value.trim()) return;
  isSaving.value = true;
  try {
    const configToSave = JSON.parse(JSON.stringify(configStore.config));
    const presetName = newPresetName.value.trim().replace(/[^a-zA-Z0-9_-]/g, '_');
    const currentProjectId = projectsStore.currentProjectId;
    
    await api.savePreset(
      presetName,
      {
        display_name: newPresetName.value.trim(),
        description: 'Custom preset',
        config: configToSave,
        category: currentProjectId ? 'project' : 'user'
      },
      currentProjectId || undefined
    );
    showMessage("success", `Preset '${newPresetName.value}' saved`);
    newPresetName.value = "";
    await loadPresets();
  } catch (e) {
    showMessage("error", "Failed to save preset");
  } finally {
    isSaving.value = false;
  }
}

// ... existing deepMerge and loadMergedPresets ...

interface Preset {
  name: string;
  description?: string;
  analyzers_enabled?: number;
  isCustom?: boolean;
  isProject?: boolean;  // Mark as project-specific preset
  created_at?: string;
}

const presets = ref<Preset[]>([]);
const isLoading = ref(false);
const newPresetName = ref("");
const isSaving = ref(false);
const message = ref<{ type: "success" | "error"; text: string } | null>(null);

onMounted(async () => {
  await loadPresets();
});

async function loadPresets() {
  isLoading.value = true;
  try {
    // Use projectId for 3-level priority preset loading
    const currentProjectId = projectsStore.currentProjectId;
    const response = await api.getPresets(currentProjectId || undefined);
    const loadedPresets: Preset[] = [];
    
    if (response.data) {
      response.data.forEach((p: any) => {
        loadedPresets.push({
          name: p.name,
          description: p.description || '',
          analyzers_enabled: p.analyzers_enabled || 0,
          isCustom: p.category === 'user',
          isProject: p.category === 'project',
          created_at: p.created_at || new Date().toISOString(),
        });
      });
    }
    
    presets.value = loadedPresets;
  } catch (e) {
    console.error("Failed to load presets:", e);
  } finally {
    isLoading.value = false;
  }
}

// Use store state for persistence across tab switches
const { selectedPresets, manualPresetOrder: manualOrder } = storeToRefs(configStore);
const sortBy = ref<'name' | 'custom' | 'analyzers' | 'date' | 'manual'>('name');
const sortOrder = ref<'asc' | 'desc'>('asc');
const searchQuery = ref('');

// Compare mode
const compareMode = ref(false);
const comparedPresets = ref<{ name: string; config: any }[]>([]);

// Expand mode - view analyzer details
const expandedPreset = ref<string | null>(null);
const presetDetails = ref<Record<string, any>>({});
const isLoadingDetails = ref(false);

async function toggleExpand(presetName: string) {
  if (expandedPreset.value === presetName) {
    // Collapse if already expanded
    expandedPreset.value = null;
    return;
  }
  
  expandedPreset.value = presetName;
  
  // Load details if not cached
  if (!presetDetails.value[presetName]) {
    isLoadingDetails.value = true;
    try {
      const response = await api.getPreset(presetName);
      if (response.data) {
        // API returns { name, config, description, ... } so extract config specifically
        const config = (response.data as any).config || response.data;
        presetDetails.value[presetName] = config;
      }
    } catch (e) {
      console.warn(`Failed to load details for ${presetName}:`, e);
    } finally {
      isLoadingDetails.value = false;
    }
  }
}

// Get detailed analyzer info from preset config
interface AnalyzerDetail {
  name: string;
  enabled: boolean;
  params: { key: string; value: string }[];
}

function getEnabledAnalyzers(config: any): AnalyzerDetail[] {
  if (!config || !config.analyzer) return [];
  return Object.entries(config.analyzer).map(([name, cfg]: [string, any]) => {
    const params: { key: string; value: string }[] = [];
    if (cfg && typeof cfg === 'object') {
      // Extract key parameters (skip 'enabled' and nested objects)
      Object.entries(cfg).forEach(([k, v]) => {
        if (k === 'enabled') return;
        if (typeof v === 'object' && v !== null) {
          // For nested objects, show a summary
          const keys = Object.keys(v);
          if (keys.length <= 3) {
            params.push({ key: k, value: keys.map(kk => `${kk}: ${(v as any)[kk]}`).join(', ') });
          } else {
            params.push({ key: k, value: `[${keys.length} params]` });
          }
        } else if (v !== null && v !== undefined) {
          params.push({ key: k, value: String(v) });
        }
      });
    }
    return {
      name,
      enabled: cfg && cfg.enabled === true,
      params: params.slice(0, 6) // Limit to 6 key params
    };
  });
}

// Get global settings summary
function getGlobalSettings(config: any): { key: string; value: string }[] {
  if (!config || !config.global) return [];
  const global = config.global;
  const settings: { key: string; value: string }[] = [];
  
  if (global.device) settings.push({ key: 'Device', value: global.device });
  if (global.batch_size) settings.push({ key: 'Batch Size', value: String(global.batch_size) });
  if (global.batch_output_format) settings.push({ key: 'Output', value: global.batch_output_format });
  if (global.denoising?.enabled !== undefined) {
    settings.push({ key: 'Denoising', value: global.denoising.enabled ? 'On' : 'Off' });
  }
  
  return settings;
}

// ===== Compare Mode Enhancement Functions =====

// Get all unique analyzer names across compared presets
const compareAnalyzerNames = computed(() => {
  const names = new Set<string>();
  for (const preset of comparedPresets.value) {
    if (preset.config?.analyzer) {
      Object.keys(preset.config.analyzer).forEach(n => names.add(n));
    }
  }
  return Array.from(names).sort();
});

// Get all unique global setting keys across compared presets
const compareGlobalKeys = computed(() => {
  const keys = new Set<string>();
  for (const preset of comparedPresets.value) {
    if (preset.config?.global) {
      Object.keys(preset.config.global).forEach(k => {
        if (k !== 'lat' && k !== 'lon') keys.add(k);
      });
    }
  }
  return Array.from(keys).sort();
});

// Get value for a specific config path across presets
function getCompareValue(config: any, path: string): string {
  if (!config) return '-';
  const parts = path.split('.');
  let value: any = config;
  for (const part of parts) {
    if (value === undefined || value === null) return '-';
    value = value[part];
  }
  if (value === undefined || value === null) return '-';
  if (typeof value === 'boolean') return value ? 'ON' : 'OFF';
  if (typeof value === 'object') return JSON.stringify(value).substring(0, 50);
  return String(value);
}

// Check if values differ across presets for a specific path
function hasDifference(path: string): boolean {
  const values = comparedPresets.value.map(p => getCompareValue(p.config, path));
  const uniqueValues = new Set(values.filter(v => v !== '-'));
  return uniqueValues.size > 1;
}

// Get analyzer parameter keys for comparison
function getAnalyzerParamKeys(analyzerName: string): string[] {
  const keys = new Set<string>();
  for (const preset of comparedPresets.value) {
    const analyzer = preset.config?.analyzer?.[analyzerName];
    if (analyzer && typeof analyzer === 'object') {
      Object.keys(analyzer).forEach(k => {
        if (k !== 'enabled') keys.add(k);
      });
    }
  }
  return Array.from(keys).sort();
}

// Toggle sort order
function toggleSortOrder() {
  sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc';
}

// Reset to default sort
function resetSort() {
  sortBy.value = 'name';
  sortOrder.value = 'asc';
}

// Move preset up/down in manual order
function movePreset(presetName: string, direction: 'up' | 'down') {
  // Initialize manual order from current presets if empty
  if (manualOrder.value.length === 0) {
    manualOrder.value = presets.value.map(p => p.name);
  }
  
  const index = manualOrder.value.indexOf(presetName);
  if (index === -1) return;
  
  const newIndex = direction === 'up' ? index - 1 : index + 1;
  if (newIndex < 0 || newIndex >= manualOrder.value.length) return;
  
  // Swap positions
  const temp = manualOrder.value[newIndex];
  manualOrder.value[newIndex] = manualOrder.value[index];
  manualOrder.value[index] = temp;
  
  // Switch to manual sort mode
  sortBy.value = 'manual';
}

// Handle move from PresetSummaryPanel (via emit)
function handleMoveInOrder(presetName: string, direction: 'up' | 'down') {
  // Initialize manual order from selected presets if empty
  if (manualOrder.value.length === 0) {
    manualOrder.value = [...selectedPresets.value];
  }
  
  const index = manualOrder.value.indexOf(presetName);
  if (index === -1) {
    // Preset not in order - add it
    manualOrder.value.push(presetName);
    return;
  }
  
  const newIndex = direction === 'up' ? index - 1 : index + 1;
  if (newIndex < 0 || newIndex >= manualOrder.value.length) return;
  
  // Swap positions (ensure reactivity by creating new array)
  const newOrder = [...manualOrder.value];
  [newOrder[index], newOrder[newIndex]] = [newOrder[newIndex], newOrder[index]];
  manualOrder.value = newOrder;
}

// Load and apply selected presets in order
async function loadSelectedPresets() {
  if (selectedPresets.value.length === 0) {
    message.value = { type: 'error', text: 'No presets selected' };
    return;
  }
  
  isLoading.value = true;
  try {
    // Get ordered list of selected presets
    const orderedNames = manualOrder.value.length > 0
      ? manualOrder.value.filter(name => selectedPresets.value.includes(name))
      : [...selectedPresets.value];
    
    console.log('[LoadPresets] Applying in order:', orderedNames);
    
    // Load and merge presets sequentially (later overrides earlier)
    for (const name of orderedNames) {
      await configStore.loadPreset(name);
    }
    
    message.value = { 
      type: 'success', 
      text: `Applied ${orderedNames.length} presets: ${orderedNames.join(' -> ')}` 
    };
  } catch (e) {
    console.error('Failed to load presets:', e);
    message.value = { type: 'error', text: 'Failed to apply presets' };
  } finally {
    isLoading.value = false;
  }
}

// Auto-switch to descending when sorting by date (newest first)
watch(() => sortBy.value, (newSort) => {
  if (newSort === 'date' && sortOrder.value === 'asc') {
    sortOrder.value = 'desc';
  }
});

// Lazy load analyzer counts (only when needed for sorting)
const isLoadingAnalyzerCounts = ref(false);

async function ensureAnalyzerCounts() {
  const needsLoading = presets.value.filter(p => p.analyzers_enabled === undefined || p.analyzers_enabled === null);
  if (needsLoading.length === 0) return;
  
  isLoadingAnalyzerCounts.value = true;
  try {
    const countPromises = needsLoading.map(async (preset) => {
      try {
        const response = await api.getPreset(preset.name);
        const config = response.data;
        if (config && config.analyzer) {
          const count = Object.values(config.analyzer).filter((a: any) => a && a.enabled).length;
          preset.analyzers_enabled = count;
        } else {
          preset.analyzers_enabled = 0;
        }
      } catch (e) {
        console.warn(`Failed to load analyzer count for ${preset.name}:`, e);
        preset.analyzers_enabled = 0;
      }
    });
    await Promise.all(countPromises);
  } finally {
    isLoadingAnalyzerCounts.value = false;
  }
}

// Auto-load analyzer counts when sorting by analyzers
watch(() => sortBy.value, async (newSort) => {
  if (newSort === 'analyzers') {
    await ensureAnalyzerCounts();
  }
});

// Toggle compare mode
function toggleCompareMode() {
  compareMode.value = !compareMode.value;
  if (!compareMode.value) {
    comparedPresets.value = [];
  }
}

// Load presets for comparison
async function loadComparePresets() {
  if (selectedPresets.value.length < 2) {
    showMessage('error', 'Select at least 2 presets to compare');
    return;
  }
  
  isLoading.value = true;
  try {
    const presetsToLoad = [...selectedPresets.value];
    console.log('[Compare] Loading presets:', presetsToLoad);
    
    const loadedConfigs = await Promise.all(
      presetsToLoad.map(async name => {
        const r = await api.getPreset(name);
        console.log(`[Compare] Raw response for ${name}:`, r.data);
        // API returns { name, config, description, ... } so extract config specifically
        const config = (r.data as any)?.config || r.data;
        console.log(`[Compare] Extracted config for ${name}:`, config);
        console.log(`[Compare] Config has global?`, !!config?.global);
        console.log(`[Compare] Config has analyzer?`, !!config?.analyzer);
        return { name, config };
      })
    );
    
    console.log('[Compare] All loaded configs:', loadedConfigs);
    comparedPresets.value = loadedConfigs;
    compareMode.value = true;
    showMessage('success', `Comparing ${loadedConfigs.length} presets`);
  } catch (e) {
    console.error('[Compare] Error:', e);
    showMessage('error', 'Failed to load presets for comparison');
  } finally {
    isLoading.value = false;
  }
}

const filteredAndSortedPresets = computed(() => {
  let result = presets.value;
  
  // Filter by search query
  if (searchQuery.value.trim()) {
    const query = searchQuery.value.toLowerCase();
    result = result.filter(p => 
      p.name.toLowerCase().includes(query) ||
      (p.description && p.description.toLowerCase().includes(query))
    );
  }
  
  // Sort
  const sorted = [...result].sort((a, b) => {
    let comparison = 0;
    
    switch (sortBy.value) {
      case 'name':
        comparison = a.name.localeCompare(b.name);
        break;
      case 'custom':
        // Custom presets first, then by name
        if (a.isCustom === b.isCustom) {
          comparison = a.name.localeCompare(b.name);
        } else {
          comparison = a.isCustom ? -1 : 1;
        }
        break;
      case 'analyzers':
        comparison = (a.analyzers_enabled || 0) - (b.analyzers_enabled || 0);
        break;
      case 'date':
        const dateA = new Date(a.created_at || 0).getTime();
        const dateB = new Date(b.created_at || 0).getTime();
        comparison = dateA - dateB;
        break;
      case 'manual':
        // Use manual order (lower index = earlier in list)
        const orderA = manualOrder.value.indexOf(a.name);
        const orderB = manualOrder.value.indexOf(b.name);
        // If not in manual order, put at end
        comparison = (orderA === -1 ? 9999 : orderA) - (orderB === -1 ? 9999 : orderB);
        break;
    }
    
    // Apply sort order
    return sortOrder.value === 'asc' ? comparison : -comparison;
  });
  
  return sorted;
});

// Sort status text for visual feedback (Phase 1.2)
const sortStatusText = computed(() => {
  const sortLabels: Record<string, string> = {
    'name': 'Name',
    'custom': 'Type',
    'analyzers': 'Analyzers',
    'date': 'Date',
    'manual': 'Manual'
  };
  const sortLabel = sortLabels[sortBy.value] || sortBy.value;
  const orderLabel = sortBy.value === 'manual' ? '' : (sortOrder.value === 'asc' ? '(A-Z)' : '(Z-A)');
  return `${sortLabel} ${orderLabel}`.trim();
});

function togglePresetSelection(presetName: string) {
  if (selectedPresets.value.includes(presetName)) {
    selectedPresets.value = selectedPresets.value.filter(n => n !== presetName);
  } else {
    selectedPresets.value = [...selectedPresets.value, presetName];
  }
}

// Deep merge utility removed (unused top-level, loadMergedPresets uses internal implementation)

async function loadMergedPresets() {
  if (selectedPresets.value.length === 0) return;
  
  isLoading.value = true;
  try {
    const presetsToLoad = [...selectedPresets.value];
    const loadedConfigs = await Promise.all(
      // API returns { name, config, description, ... } so extract config specifically
      presetsToLoad.map(name => api.getPreset(name).then(r => ({ 
        name, 
        config: r.data?.config || r.data // Handle both wrapped and unwrapped responses
      })))
    );

    // Start with a base clean config or the first preset?
    // Let's assume we want to merge ON TOP of current config? 
    // Or merge them together into a fresh object?
    // Usually Presets replace configuration. 
    // Let's pull the FIRST selected as base, then merge others.
    
    // Sort logic? User might want specific order. For now, insertion order (set iteration order).
    
    let mergedConfig = loadedConfigs[0].config;
    for (let i = 1; i < loadedConfigs.length; i++) {
      // Simple deep merge implementation
      // Use a custom merge or just careful object spread?
      // Since configs are deep (analyzer.birdnet.min_conf), need deep merge.
      // A simple recursive merge:
      const mergeDeep = (target: any, source: any) => {
        const isObject = (obj: any) => obj && typeof obj === 'object';
        
        if (!isObject(target) || !isObject(source)) {
          return source;
        }

        Object.keys(source).forEach(key => {
          const targetValue = target[key];
          const sourceValue = source[key];

          if (Array.isArray(targetValue) && Array.isArray(sourceValue)) {
            target[key] = Array.from(new Set([...targetValue, ...sourceValue])); // Union arrays
          } else if (isObject(targetValue) && isObject(sourceValue)) {
            target[key] = mergeDeep(Object.assign({}, targetValue), sourceValue);
          } else {
            target[key] = sourceValue;
          }
        });

        return target;
      };
      
      mergedConfig = mergeDeep(mergedConfig, loadedConfigs[i].config);
    }
    
    configStore.config = mergedConfig;
    
    // Phase 2 Fix: Remove location fields from preset (use site-specific values)
    if (mergedConfig.global) {
      if ('lat' in mergedConfig.global) delete mergedConfig.global.lat;
      if ('lon' in mergedConfig.global) delete mergedConfig.global.lon;
      console.log('[PresetsTab] Location fields removed from merged config, use site-specific values');
    }
    
    configStore.currentPreset = presetsToLoad.join(' + ');
    configStore.isDirty = true;
    showMessage("success", `Loaded merged: ${configStore.currentPreset}`);
    
    // Reset selection after load? Or keep it? Keep it.
  } catch (e) {
    showMessage("error", "Failed to merge presets");
  } finally {
    isLoading.value = false;
  }
}

// Keep single select for backward compat/direct click
async function selectPreset(presetName: string) {
  selectedPresets.value = [presetName];
  await loadMergedPresets();
}

function showMessage(type: "success" | "error", text: string) {
  message.value = { type, text };
  setTimeout(() => (message.value = null), 3000);
}
</script>

<template>
  <div class="presets-tab">
    <!-- Message -->
    <div v-if="message" class="message" :class="message.type">
      {{ message.text }}
    </div>

    <!-- Current Preset -->
    <div class="section">
      <h4 class="section-title">Current Configuration</h4>
      <div class="current-preset">
        <span v-if="configStore.currentPreset" class="preset-name">
          {{ configStore.currentPreset }}
        </span>
        <span v-else class="no-preset">Custom Configuration</span>
        <span v-if="configStore.isDirty" class="modified-badge">Modified</span>
      </div>
    </div>

    <!-- Merged Preset Preview Panel -->
    <PresetSummaryPanel 
      :selected-presets="selectedPresets"
      :presets="presets"
      :preset-order="manualOrder"
      @movePreset="handleMoveInOrder"
      @loadMerged="loadSelectedPresets"
    />

    <!-- Save As Preset -->
    <div class="section">
      <h4 class="section-title">Save Current Configuration</h4>
      <div class="save-row">
        <input
          v-model="newPresetName"
          type="text"
          placeholder="Enter preset name..."
          class="preset-input"
          @keyup.enter="saveAsPreset"
        />
        <button
          class="save-btn"
          :disabled="isSaving || !newPresetName.trim()"
          @click="saveAsPreset"
        >
          {{ isSaving ? "Saving..." : "Save Preset" }}
        </button>
      </div>
    </div>

    <!-- Available Presets -->
    <div class="section">
      <div class="section-header">
        <div class="section-title-row">
          <h4 class="section-title">Available Presets</h4>
          <span class="sort-status-text">Sorted: {{ sortStatusText }}</span>
        </div>
        <div class="section-controls">
          <button 
            class="btn-priority-manager"
            @click="showPriorityManager = true"
            title="Open Priority Manager"
          >
            Priority Manager
          </button>
          <input 
            v-model="searchQuery"
            type="text"
            placeholder="Search presets..."
            class="search-input"
          />
          <select v-model="sortBy" class="sort-select">
            <option value="name">Name</option>
            <option value="custom">Type</option>
            <option value="analyzers">Analyzers</option>
            <option value="date">Date</option>
            <option value="manual">Manual</option>
          </select>
          <button 
            class="sort-order-btn" 
            @click="toggleSortOrder"
            :title="sortOrder === 'asc' ? 'Ascending' : 'Descending'"
            :disabled="sortBy === 'manual'"
          >
            {{ sortOrder === 'asc' ? '&#x2191;' : '&#x2193;' }}
          </button>
          <button 
            v-if="sortBy !== 'name' || sortOrder !== 'asc'"
            class="btn-reset-sort"
            @click="resetSort"
            title="Reset to default"
          >
            &#x21bb;
          </button>
        </div>
      </div>

      <div v-if="isLoading" class="loading">Loading presets...</div>

      <div v-else-if="presets.length === 0" class="empty">
        No presets available
      </div>

      <div v-else-if="filteredAndSortedPresets.length === 0" class="empty">
        No presets match "{{ searchQuery }}"
      </div>

      <!-- Compare Mode Panel (Enhanced) -->
      <div v-if="compareMode && comparedPresets.length > 0" class="compare-panel">
        <div class="compare-header">
          <span class="panel-title">Preset Comparison ({{ comparedPresets.length }} presets)</span>
          <div class="compare-actions">
            <span class="compare-tip">Different values are highlighted</span>
            <button class="btn-close-compare" @click="toggleCompareMode">Close</button>
          </div>
        </div>
        
        <!-- Comparison Table -->
        <div class="compare-table-wrapper">
          <table class="compare-table">
            <thead>
              <tr>
                <th class="param-col">Parameter</th>
                <th v-for="preset in comparedPresets" :key="preset.name" class="preset-col">
                  {{ preset.name }}
                </th>
              </tr>
            </thead>
            <tbody>
              <!-- Global Settings Section -->
              <tr class="section-header-row">
                <td colspan="100%">Global Settings</td>
              </tr>
              <tr v-for="key in compareGlobalKeys" :key="'g-' + key" 
                  :class="{ 'has-diff': hasDifference('global.' + key) }">
                <td class="param-col">{{ key }}</td>
                <td v-for="preset in comparedPresets" :key="preset.name + '-g-' + key" class="value-col">
                  {{ getCompareValue(preset.config, 'global.' + key) }}
                </td>
              </tr>
              
              <!-- Analyzers Section -->
              <tr class="section-header-row">
                <td colspan="100%">Analyzers</td>
              </tr>
              <template v-for="analyzer in compareAnalyzerNames" :key="'a-' + analyzer">
                <!-- Analyzer enabled status -->
                <tr :class="{ 'has-diff': hasDifference('analyzer.' + analyzer + '.enabled') }">
                  <td class="param-col analyzer-name">{{ analyzer }} (enabled)</td>
                  <td v-for="preset in comparedPresets" :key="preset.name + '-a-' + analyzer" class="value-col">
                    <span :class="{ 
                      'enabled-badge': getCompareValue(preset.config, 'analyzer.' + analyzer + '.enabled') === 'ON',
                      'disabled-badge': getCompareValue(preset.config, 'analyzer.' + analyzer + '.enabled') === 'OFF'
                    }">
                      {{ getCompareValue(preset.config, 'analyzer.' + analyzer + '.enabled') }}
                    </span>
                  </td>
                </tr>
                <!-- Analyzer parameters (only show if any preset has this analyzer enabled) -->
                <tr v-for="paramKey in getAnalyzerParamKeys(analyzer)" 
                    :key="'a-' + analyzer + '-' + paramKey"
                    :class="{ 'has-diff': hasDifference('analyzer.' + analyzer + '.' + paramKey), 'param-row': true }">
                  <td class="param-col param-indent">{{ paramKey }}</td>
                  <td v-for="preset in comparedPresets" :key="preset.name + '-a-' + analyzer + '-' + paramKey" class="value-col">
                    {{ getCompareValue(preset.config, 'analyzer.' + analyzer + '.' + paramKey) }}
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        
        <!-- Priority Order Legend -->
        <div class="compare-legend">
          <span class="legend-item"><span class="legend-marker diff"></span> Values differ</span>
          <span class="legend-item"><span class="legend-marker same"></span> Values match</span>
          <span class="legend-tip">When merged with priority, later presets override earlier ones</span>
        </div>
      </div>

      <div v-else class="presets-list">
        <div class="list-controls" v-if="selectedPresets.length > 1">
            <button class="btn-compare" @click="loadComparePresets">
                Compare ({{ selectedPresets.length }})
            </button>
            <button class="btn-merge" @click="loadMergedPresets">
                Merge & Load ({{ selectedPresets.length }})
            </button>
            <button class="btn-clear" @click="selectedPresets = []">Clear</button>
        </div>

        <div
          v-for="preset in filteredAndSortedPresets"
          :key="preset.name"
          class="preset-item"
          :class="{
            active: configStore.currentPreset === preset.name,
            selected: selectedPresets.includes(preset.name),
          }"
        >
          <!-- Left: Checkbox + Load Only -->
          <div class="preset-left">
            <input 
              type="checkbox" 
              class="preset-checkbox"
              :checked="selectedPresets.includes(preset.name)"
              @click.stop="togglePresetSelection(preset.name)"
            />
            <button 
              class="btn-load-only" 
              @click.stop="selectPreset(preset.name)"
              title="Load this preset only"
            >
              LOAD ONLY
            </button>
          </div>
          
          <!-- Right: Name + Analyzer Count -->
          <div class="preset-right" @click.stop="togglePresetSelection(preset.name)">
            <span class="preset-name">
              {{ preset.name }}
              <span v-if="preset.isCustom" class="custom-badge">CUSTOM</span>
            </span>
            <div class="preset-actions">
              <span v-if="preset.analyzers_enabled" class="analyzer-badge">
                {{ preset.analyzers_enabled }}
              </span>
              <button 
                class="btn-expand"
                :class="{ expanded: expandedPreset === preset.name }"
                @click.stop="toggleExpand(preset.name)"
                title="View analyzer details"
              >
                <span class="chevron">&#x25BC;</span>
              </button>
            </div>
          </div>
          
          <!-- Manual Sort Buttons (visible when sortBy === 'manual') -->
          <div v-if="sortBy === 'manual'" class="preset-move-btns">
            <button 
              class="btn-move" 
              @click.stop="movePreset(preset.name, 'up')"
              title="Move up"
            >↑</button>
            <button 
              class="btn-move" 
              @click.stop="movePreset(preset.name, 'down')"
              title="Move down"
            >↓</button>
          </div>
          
          <!-- Expandable Analyzer Details Panel -->
          <div 
            v-if="expandedPreset === preset.name" 
            class="preset-details-panel"
            @click.stop
          >
            <div v-if="isLoadingDetails" class="details-loading">
              Loading configuration...
            </div>
            <div v-else-if="presetDetails[preset.name]" class="details-content">
              <!-- Global Settings Section -->
              <div class="details-section" v-if="getGlobalSettings(presetDetails[preset.name]).length > 0">
                <div class="details-section-header">
                  <span class="section-label">Global Settings</span>
                </div>
                <div class="global-settings-grid">
                  <div 
                    v-for="setting in getGlobalSettings(presetDetails[preset.name])"
                    :key="setting.key"
                    class="setting-item-mini"
                  >
                    <span class="setting-key">{{ setting.key }}</span>
                    <span class="setting-value">{{ setting.value }}</span>
                  </div>
                </div>
              </div>
              
              <!-- Analyzers Section -->
              <div class="details-section">
                <div class="details-section-header">
                  <span class="section-label">Analyzers</span>
                  <span class="section-count">
                    {{ getEnabledAnalyzers(presetDetails[preset.name]).filter(a => a.enabled).length }} enabled
                  </span>
                </div>
                <div class="analyzers-grid">
                  <div 
                    v-for="analyzer in getEnabledAnalyzers(presetDetails[preset.name])"
                    :key="analyzer.name"
                    class="analyzer-card"
                    :class="{ enabled: analyzer.enabled, disabled: !analyzer.enabled }"
                  >
                    <div class="analyzer-card-header">
                      <span class="analyzer-name">{{ analyzer.name }}</span>
                      <span class="analyzer-status">{{ analyzer.enabled ? 'ON' : 'OFF' }}</span>
                    </div>
                    <div v-if="analyzer.enabled && analyzer.params.length > 0" class="analyzer-params">
                      <div 
                        v-for="param in analyzer.params"
                        :key="param.key"
                        class="param-row"
                      >
                        <span class="param-key">{{ param.key }}</span>
                        <span class="param-value">{{ param.value }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Preset Descriptions -->
    <div class="section">
      <h4 class="section-title">Research Profiles</h4>
      <div class="profiles-grid">
        <div class="profile-card" @click="selectPreset('soundscape_research')">
          <span class="profile-name">Soundscape Research</span>
          <span class="profile-desc"
            >Full acoustic indices + species detection</span
          >
        </div>
        <div class="profile-card" @click="selectPreset('bird_diversity')">
          <span class="profile-name">Bird Diversity</span>
          <span class="profile-desc">BirdNET-focused species analysis</span>
        </div>
        <div class="profile-card" @click="selectPreset('ht_validation')">
          <span class="profile-name">H-T Validation</span>
          <span class="profile-desc">Harmonic + Temporal metrics only</span>
        </div>
        <div class="profile-card" @click="selectPreset('quick_scan')">
          <span class="profile-name">Quick Scan</span>
          <span class="profile-desc">Minimal analysis for rapid preview</span>
        </div>
      </div>
    </div>

    <!-- Priority Manager Modal -->
    <div v-if="showPriorityManager" class="modal-overlay" @click.self="showPriorityManager = false">
      <div class="priority-modal-content">
        <PresetOrderPanel @close="showPriorityManager = false" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.presets-tab {
  padding: 1rem;
}

.section {
  margin-bottom: 1.5rem;
}

.section-title {
  margin: 0;
  font-size: 0.9rem;
  color: var(--text-primary, #f1f5f9);
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.75rem;
}

.section-controls {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}

.search-input {
  padding: 0.25rem 0.5rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-primary, #f1f5f9);
  font-size: 0.8rem;
  border-radius: 4px;
  width: 140px;
}

.search-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.search-input::placeholder {
  color: var(--text-secondary, #64748b);
}

.sort-select {
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  font-size: 0.8rem;
  padding: 0.25rem 0.5rem;
  border-radius: 4px;
}

.sort-order-btn {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  font-size: 14px;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.2s;
}

.sort-order-btn:hover {
  border-color: var(--accent-primary, #facc15);
  color: var(--accent-primary, #facc15);
}

.message {
  padding: 0.75rem 1rem;
  margin-bottom: 1rem;
  border-radius: 6px;
  font-size: 0.85rem;
}

.message.success {
  background: rgba(34, 197, 94, 0.1);
  color: #22c55e;
  border: 1px solid rgba(34, 197, 94, 0.3);
}

.message.error {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
  border: 1px solid rgba(239, 68, 68, 0.3);
}

.current-preset {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem 1rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
}

.current-preset .preset-name {
  font-weight: 600;
  color: var(--accent-primary, #facc15);
}

.no-preset {
  color: var(--text-secondary, #64748b);
}

.modified-badge {
  padding: 0.25rem 0.5rem;
  background: rgba(250, 204, 21, 0.2);
  color: var(--accent-primary, #facc15);
  border-radius: 4px;
  font-size: 0.7rem;
  font-weight: 600;
}

/* Section title with sort status (Phase 1.2) */
.section-title-row {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.sort-status-text {
  font-size: 0.75rem;
  color: var(--text-secondary, #64748b);
  padding: 0.25rem 0.5rem;
  background: rgba(100, 116, 139, 0.15);
  border-radius: 4px;
  font-weight: 500;
}

.save-row {
  display: flex;
  gap: 0.75rem;
}

.preset-input {
  flex: 1;
  padding: 0.625rem 1rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.85rem;
}

.preset-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.save-btn {
  padding: 0.625rem 1.25rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 6px;
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
}

.save-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.loading,
.empty {
  padding: 2rem;
  text-align: center;
  color: var(--text-secondary, #64748b);
  font-size: 0.85rem;
}

.presets-list {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.preset-item {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
  padding: 0.5rem 0.75rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  transition: border-color 0.2s;
}

.preset-item:hover {
  border-color: var(--accent-primary, #facc15);
}

.preset-item.active {
  border-color: var(--accent-primary, #facc15);
  background: rgba(250, 204, 21, 0.1);
}

.preset-item.selected {
  border-color: var(--blue, #3b82f6);
  background: rgba(59, 130, 246, 0.08);
}

/* Left section: Checkbox + Load button */
.preset-left {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-shrink: 0;
}

.preset-checkbox {
  width: 16px;
  height: 16px;
  cursor: pointer;
  accent-color: var(--accent-primary);
}

.btn-load-only {
  padding: 0.25rem 0.5rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 4px;
  font-size: 0.65rem;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.15s;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  white-space: nowrap;
}

.btn-load-only:hover {
  background: #fde047;
  transform: scale(1.05);
}

/* Right section: Name + Analyzer badge */
.preset-right {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex: 1;
  min-width: 0;
  cursor: pointer;
}

.preset-name {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-weight: 500;
  font-size: 0.85rem;
  color: var(--text-primary, #f1f5f9);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.custom-badge {
  padding: 0.125rem 0.375rem;
  background: linear-gradient(135deg, #3b82f6, #2563eb);
  color: white;
  border-radius: 4px;
  font-size: 0.55rem;
  font-weight: 700;
  letter-spacing: 0.05em;
  flex-shrink: 0;
}

.analyzer-badge {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 24px;
  padding: 0 0.5rem;
  background: rgba(250, 204, 21, 0.15);
  border: 1px solid rgba(250, 204, 21, 0.3);
  border-radius: 12px;
  font-size: 0.7rem;
  font-weight: 700;
  color: var(--accent-primary, #facc15);
  flex-shrink: 0;
}

/* Preset actions container */
.preset-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-shrink: 0;
}

/* Expand button */
.btn-expand {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(59, 130, 246, 0.1);
  border: 1px solid rgba(59, 130, 246, 0.3);
  color: var(--blue, #3b82f6);
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 700;
  transition: all 0.2s;
}

.btn-expand:hover {
  background: rgba(59, 130, 246, 0.2);
  border-color: var(--blue, #3b82f6);
}

.btn-expand.expanded {
  background: var(--blue, #3b82f6);
  color: white;
  border-color: var(--blue, #3b82f6);
}

/* Expandable details panel */
.preset-details-panel {
  width: 100%;
  margin-top: 0.75rem;
  padding: 0.75rem;
  background: rgba(15, 23, 42, 0.8);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  animation: slideDown 0.2s ease-out;
}

@keyframes slideDown {
  from {
    opacity: 0;
    transform: translateY(-8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.details-loading {
  text-align: center;
  color: var(--text-secondary, #64748b);
  font-size: 0.8rem;
  padding: 1rem;
}

.details-content {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

/* Chevron rotation */
.chevron {
  display: inline-block;
  font-size: 10px;
  transition: transform 0.25s ease;
}

.btn-expand.expanded .chevron {
  transform: rotate(180deg);
}

/* Details sections */
.details-section {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.details-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 0.375rem;
  border-bottom: 1px solid rgba(100, 116, 139, 0.2);
}

.section-label {
  font-size: 0.7rem;
  font-weight: 600;
  color: var(--text-secondary, #64748b);
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.section-count {
  font-size: 0.65rem;
  color: #22c55e;
  font-weight: 500;
}

/* Global settings grid */
.global-settings-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.setting-item-mini {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.25rem 0.5rem;
  background: rgba(59, 130, 246, 0.08);
  border: 1px solid rgba(59, 130, 246, 0.2);
  border-radius: 4px;
}

.setting-key {
  font-size: 0.65rem;
  color: var(--text-secondary, #94a3b8);
  font-weight: 500;
}

.setting-value {
  font-size: 0.7rem;
  color: var(--text-primary, #f1f5f9);
  font-weight: 600;
}

/* Analyzers grid */
.analyzers-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 0.5rem;
}

/* Analyzer card */
.analyzer-card {
  background: rgba(15, 23, 42, 0.6);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  padding: 0.5rem;
  transition: all 0.2s;
}

.analyzer-card.enabled {
  border-left: 3px solid #22c55e;
  background: rgba(34, 197, 94, 0.05);
}

.analyzer-card.disabled {
  opacity: 0.5;
  border-left: 3px solid var(--text-secondary, #64748b);
}

.analyzer-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.375rem;
}

.analyzer-name {
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
}

.analyzer-status {
  font-size: 0.6rem;
  font-weight: 700;
  padding: 0.125rem 0.375rem;
  border-radius: 3px;
}

.analyzer-card.enabled .analyzer-status {
  background: rgba(34, 197, 94, 0.2);
  color: #22c55e;
}

.analyzer-card.disabled .analyzer-status {
  background: rgba(100, 116, 139, 0.2);
  color: var(--text-secondary, #64748b);
}

/* Analyzer params */
.analyzer-params {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding-top: 0.375rem;
  border-top: 1px solid rgba(100, 116, 139, 0.15);
}

.param-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
}

.param-key {
  font-size: 0.6rem;
  color: var(--text-secondary, #94a3b8);
  font-weight: 500;
}

.param-value {
  font-size: 0.65rem;
  color: var(--text-primary, #e2e8f0);
  font-family: 'Consolas', monospace;
  text-align: right;
  max-width: 100px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Reset sort button */
.btn-reset-sort {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(239, 68, 68, 0.15);
  border: 1px solid rgba(239, 68, 68, 0.3);
  color: #ef4444;
  border-radius: 4px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.15s;
}

.btn-reset-sort:hover {
  background: rgba(239, 68, 68, 0.25);
  border-color: #ef4444;
}

/* Manual sort move buttons */
.preset-move-btns {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex-shrink: 0;
}

.btn-move {
  width: 22px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(59, 130, 246, 0.15);
  border: 1px solid rgba(59, 130, 246, 0.3);
  color: var(--blue, #3b82f6);
  border-radius: 3px;
  cursor: pointer;
  font-size: 10px;
  font-weight: 700;
  transition: all 0.15s;
  padding: 0;
}

.btn-move:hover {
  background: rgba(59, 130, 246, 0.3);
  border-color: var(--blue, #3b82f6);
  transform: scale(1.1);
}

.btn-move:active {
  transform: scale(0.95);
}

.preset-desc {
  font-size: 0.75rem;
  color: var(--text-secondary, #64748b);
}

.preset-meta {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.analyzer-count {
  font-size: 0.75rem;
  color: var(--text-secondary, #64748b);
  background: rgba(255, 255, 255, 0.05);
  padding: 0.25rem 0.5rem;
  border-radius: 4px;
}

.expand-icon {
  stroke: var(--text-secondary, #64748b);
  transition: transform 0.2s;
}

.expand-icon.rotated {
  transform: rotate(180deg);
}

/* Inline load button in preset header */
.btn-load-inline {
  padding: 0.25rem 0.75rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 4px;
  font-size: 0.7rem;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.15s;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.btn-load-inline:hover {
  background: #fde047;
  transform: scale(1.05);
}

.preset-details {
  padding: 1rem;
  background: rgba(0, 0, 0, 0.2);
  border-top: 1px solid var(--border-color, #334155);
  overflow: hidden;
}

/* Slide down transition */
.slide-down-enter-active,
.slide-down-leave-active {
  transition: all 0.25s ease-out;
  max-height: 200px;
  opacity: 1;
}

.slide-down-enter-from,
.slide-down-leave-to {
  max-height: 0;
  opacity: 0;
  padding-top: 0;
  padding-bottom: 0;
}

.details-text {
  margin: 0 0 1rem;
  font-size: 0.85rem;
  color: var(--text-secondary, #94a3b8);
  line-height: 1.5;
}

.preset-actions-row {
  display: flex;
  gap: 0.75rem;
}

.btn-select {
  padding: 0.5rem 1.25rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 6px;
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-select:hover {
  background: #fcd34d;
}

.btn-delete {
  padding: 0.5rem 1rem;
  background: transparent;
  border: 1px solid var(--red, #ef4444);
  color: var(--red, #ef4444);
  border-radius: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-delete:hover {
  background: rgba(239, 68, 68, 0.1);
}

/* Analyzer Config Preview Styles */
.loading-preview {
  font-size: 0.8rem;
  color: var(--text-secondary, #64748b);
  font-style: italic;
}

.config-preview {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.analyzers-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.analyzer-chip {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.6rem;
  background: rgba(100, 116, 139, 0.15);
  border: 1px solid rgba(100, 116, 139, 0.3);
  border-radius: 12px;
  font-size: 0.7rem;
}

.analyzer-chip.enabled {
  background: rgba(34, 197, 94, 0.15);
  border-color: rgba(34, 197, 94, 0.4);
}

.analyzer-name {
  color: var(--text-primary, #e2e8f0);
  font-weight: 500;
}

.analyzer-status {
  font-size: 0.6rem;
  font-weight: 700;
  padding: 0.1rem 0.3rem;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.2);
}

.analyzer-chip.enabled .analyzer-status {
  color: var(--green, #22c55e);
}

.analyzer-chip:not(.enabled) .analyzer-status {
  color: var(--text-secondary, #64748b);
}

.global-preview {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding-top: 0.5rem;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  font-size: 0.75rem;
}

.preview-label {
  color: var(--text-secondary, #64748b);
}

.preview-value {
  color: var(--text-primary, #e2e8f0);
  font-weight: 500;
  background: rgba(255, 255, 255, 0.05);
  padding: 0.15rem 0.4rem;
  border-radius: 4px;
  margin-right: 0.75rem;
}

.action-btn {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.2s;
}

.action-btn.load:hover {
  border-color: var(--accent-primary, #facc15);
  background: rgba(250, 204, 21, 0.1);
}

.action-btn.load svg {
  stroke: var(--accent-primary, #facc15);
}

.action-btn.delete:hover {
  border-color: var(--red, #ef4444);
  background: rgba(239, 68, 68, 0.1);
}

.action-btn.delete svg {
  stroke: var(--red, #ef4444);
}

.profiles-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 0.75rem;
}

.profile-card {
  padding: 1rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.profile-card:hover {
  border-color: var(--accent-primary, #facc15);
  background: rgba(250, 204, 21, 0.05);
}

.profile-name {
  display: block;
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
  margin-bottom: 0.25rem;
}

.profile-desc {
  font-size: 0.75rem;
  color: var(--text-secondary, #64748b);
}

.list-controls {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  padding: 8px;
  background: rgba(250, 204, 21, 0.05);
  border-radius: 4px;
}

.btn-merge {
  background: var(--accent-primary);
  border: none;
  border-radius: 4px;
  padding: 4px 12px;
  font-weight: 600;
  cursor: pointer;
  font-size: 11px;
}

.btn-clear {
  background: transparent;
  border: 1px solid var(--border-color);
  color: var(--text-dim);
  border-radius: 4px;
  padding: 4px 12px;
  cursor: pointer;
  font-size: 11px;
}

.preset-checkbox {
  padding: 0 8px;
  display: flex;
  align-items: center;
}

.preset-checkbox input {
  width: 16px;
  height: 16px;
  cursor: pointer;
  accent-color: var(--accent-primary);
}

.preset-item.selected {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--accent-primary, #facc15);
  border-left: 3px solid var(--accent-primary, #facc15);
}

.preset-item.selected .preset-name {
  color: var(--accent-primary, #facc15);
}

/* Compare Mode */
.compare-panel {
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--accent-primary, #facc15);
  border-radius: 6px;
  margin-bottom: 1rem;
}

.compare-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-color, #334155);
  background: rgba(250, 204, 21, 0.05);
}

.btn-close-compare {
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  padding: 0.25rem 0.75rem;
  border-radius: 4px;
  cursor: pointer;
  font-size: 0.75rem;
}

.btn-close-compare:hover {
  border-color: var(--red, #ef4444);
  color: var(--red, #ef4444);
}

.compare-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 1px;
  background: var(--border-color, #334155);
}

.compare-column {
  background: var(--surface-secondary, #0f172a);
  padding: 0.75rem;
}

.compare-column-header {
  font-weight: 700;
  color: var(--accent-primary, #facc15);
  margin-bottom: 0.5rem;
  font-size: 0.85rem;
}

.compare-config {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
}

.config-section {
  margin-bottom: 0.5rem;
}

.config-section strong {
  color: var(--text-primary, #f1f5f9);
}

.analyzer-item {
  margin-left: 0.5rem;
  font-family: 'Roboto Mono', monospace;
  font-size: 0.7rem;
}

.btn-compare {
  background: linear-gradient(135deg, #3b82f6 0%, #2563eb 50%, #1d4ed8 100%);
  border: none;
  border-radius: 6px;
  padding: 8px 16px;
  color: white;
  font-weight: 700;
  cursor: pointer;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  box-shadow: 0 4px 15px rgba(59, 130, 246, 0.4), inset 0 1px 0 rgba(255,255,255,0.2);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  position: relative;
  overflow: hidden;
}

.btn-compare::before {
  content: '';
  position: absolute;
  top: 0;
  left: -100%;
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.2), transparent);
  transition: left 0.5s;
}

.btn-compare:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 25px rgba(59, 130, 246, 0.5), inset 0 1px 0 rgba(255,255,255,0.3);
}

.btn-compare:hover::before {
  left: 100%;
}

.btn-compare:active {
  transform: translateY(0);
  box-shadow: 0 2px 10px rgba(59, 130, 246, 0.3);
}

/* Merge & Load Button - Prominent Green */
.btn-merge {
  background: linear-gradient(135deg, #10b981 0%, #059669 50%, #047857 100%);
  border: none;
  border-radius: 6px;
  padding: 8px 16px;
  color: white;
  font-weight: 700;
  cursor: pointer;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  box-shadow: 0 4px 15px rgba(16, 185, 129, 0.4), inset 0 1px 0 rgba(255,255,255,0.2);
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  position: relative;
  overflow: hidden;
}

.btn-merge::before {
  content: '';
  position: absolute;
  top: 0;
  left: -100%;
  width: 100%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.2), transparent);
  transition: left 0.5s;
}

.btn-merge:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 25px rgba(16, 185, 129, 0.5), inset 0 1px 0 rgba(255,255,255,0.3);
}

.btn-merge:hover::before {
  left: 100%;
}

.btn-merge:active {
  transform: translateY(0);
  box-shadow: 0 2px 10px rgba(16, 185, 129, 0.3);
}

/* Clear Button - Subtle but Visible */
.btn-clear {
  background: linear-gradient(135deg, #475569 0%, #334155 100%);
  border: 1px solid rgba(148, 163, 184, 0.3);
  border-radius: 6px;
  padding: 8px 16px;
  color: #e2e8f0;
  font-weight: 600;
  cursor: pointer;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}

.btn-clear:hover {
  background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%);
  border-color: transparent;
  color: white;
  transform: translateY(-2px);
  box-shadow: 0 4px 15px rgba(239, 68, 68, 0.4);
}

.btn-clear:active {
  transform: translateY(0);
}

/* List Controls - Flex Layout */
.list-controls {
  display: flex;
  gap: 10px;
  padding: 12px 16px;
  background: rgba(15, 23, 42, 0.6);
  border-bottom: 1px solid rgba(148, 163, 184, 0.1);
  align-items: center;
  justify-content: center;
}

/* Priority Manager Button */
.btn-priority-manager {
  padding: 0.375rem 0.75rem;
  background: linear-gradient(135deg, #3b82f6, #2563eb);
  border: none;
  border-radius: 4px;
  color: white;
  font-weight: 600;
  cursor: pointer;
  font-size: 0.75rem;
  transition: opacity 0.2s;
}

.btn-priority-manager:hover {
  opacity: 0.9;
}

/* Priority Manager Modal */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
}

.priority-modal-content {
  max-width: 700px;
  max-height: 80vh;
  overflow-y: auto;
  border-radius: 8px;
}

/* ===== Enhanced Compare Panel Styles ===== */
.compare-panel {
  margin-bottom: 1rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 8px;
  overflow: hidden;
}

.compare-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 1rem;
  background: rgba(59, 130, 246, 0.15);
  border-bottom: 1px solid var(--border-color, #334155);
}

.compare-actions {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.compare-tip {
  font-size: 0.7rem;
  color: var(--text-secondary, #64748b);
  font-style: italic;
}

.compare-table-wrapper {
  max-height: 400px;
  overflow: auto;
}

.compare-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.75rem;
}

.compare-table th,
.compare-table td {
  padding: 0.5rem 0.75rem;
  text-align: left;
  border-bottom: 1px solid var(--border-color, #334155);
}

.compare-table th {
  background: var(--surface-primary, #1e293b);
  color: var(--text-primary, #f1f5f9);
  font-weight: 600;
  position: sticky;
  top: 0;
  z-index: 10;
}

.param-col {
  min-width: 160px;
  max-width: 200px;
  color: var(--text-secondary, #94a3b8);
}

.preset-col,
.value-col {
  min-width: 120px;
  max-width: 180px;
  word-break: break-word;
}

.section-header-row td {
  background: rgba(59, 130, 246, 0.1);
  color: var(--accent-primary, #facc15);
  font-weight: 600;
  font-size: 0.8rem;
  padding: 0.625rem 0.75rem;
}

.has-diff {
  background: rgba(250, 204, 21, 0.08);
}

.has-diff td {
  color: var(--accent-primary, #facc15);
}

.analyzer-name {
  font-weight: 500;
  color: var(--text-primary, #f1f5f9);
}

.param-indent {
  padding-left: 1.5rem;
  font-size: 0.7rem;
}

.param-row td {
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
}

.enabled-badge {
  display: inline-block;
  padding: 0.125rem 0.375rem;
  background: rgba(34, 197, 94, 0.2);
  color: #22c55e;
  border-radius: 3px;
  font-weight: 600;
  font-size: 0.65rem;
}

.disabled-badge {
  display: inline-block;
  padding: 0.125rem 0.375rem;
  background: rgba(239, 68, 68, 0.2);
  color: #ef4444;
  border-radius: 3px;
  font-weight: 600;
  font-size: 0.65rem;
}

.compare-legend {
  display: flex;
  align-items: center;
  gap: 1.5rem;
  padding: 0.5rem 1rem;
  background: var(--surface-primary, #1e293b);
  border-top: 1px solid var(--border-color, #334155);
  font-size: 0.7rem;
  color: var(--text-secondary, #94a3b8);
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 0.375rem;
}

.legend-marker {
  display: inline-block;
  width: 12px;
  height: 12px;
  border-radius: 2px;
}

.legend-marker.diff {
  background: rgba(250, 204, 21, 0.3);
  border: 1px solid var(--accent-primary, #facc15);
}

.legend-marker.same {
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
}

.legend-tip {
  margin-left: auto;
  font-style: italic;
  color: var(--text-secondary, #64748b);
}
</style>
