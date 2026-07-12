<script setup lang="ts">
/**
 * EffectiveConfigPreview - Shows the final merged configuration with source indicators
 * Displays: Default -> Preset(s) -> Project -> Site overrides
 */
import { ref, computed } from 'vue';
import { useConfigStore } from '@/stores/config';
import { useProjectsStore } from '@/stores/projects';
import { useSitesStore } from '@/stores/sites';

defineProps<{
  visible?: boolean;
}>();

const emit = defineEmits<{
  close: [];
}>();

const configStore = useConfigStore();
const projectsStore = useProjectsStore();
const sitesStore = useSitesStore();

// UI state
const expandedSections = ref<Set<string>>(new Set(['global', 'analyzer']));
const searchQuery = ref('');
const showOnlyChanges = ref(false);

// Priority order (later overrides earlier)
const priorityOrder = ['default', 'preset', 'project', 'site'] as const;

// Current effective config
const effectiveConfig = computed(() => configStore.config);

// Source label display
function getSourceLabel(source: string): string {
  const labels: Record<string, string> = {
    default: 'Default',
    preset: configStore.currentPreset || 'Preset',
    project: projectsStore.currentProject?.name || 'Project',
    site: sitesStore.selectedSite?.name || 'Site'
  };
  return labels[source] || source;
}

// Source badge color
function getSourceColor(source: string): string {
  const colors: Record<string, string> = {
    default: '#64748b',
    preset: '#8b5cf6',
    project: '#3b82f6',
    site: '#22c55e'
  };
  return colors[source] || '#94a3b8';
}

// Toggle section expansion
function toggleSection(section: string) {
  if (expandedSections.value.has(section)) {
    expandedSections.value.delete(section);
  } else {
    expandedSections.value.add(section);
  }
}

// Format value for display
function formatValue(value: any): string {
  if (value === null || value === undefined) return 'null';
  if (typeof value === 'boolean') return value ? 'true' : 'false';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

// Filter entries by search
function filterEntries(obj: Record<string, any>, path = ''): Array<{key: string, value: any, fullPath: string}> {
  const entries: Array<{key: string, value: any, fullPath: string}> = [];
  
  for (const [key, value] of Object.entries(obj)) {
    const fullPath = path ? `${path}.${key}` : key;
    
    if (searchQuery.value) {
      const query = searchQuery.value.toLowerCase();
      if (!fullPath.toLowerCase().includes(query) && 
          !formatValue(value).toLowerCase().includes(query)) {
        continue;
      }
    }
    
    entries.push({ key, value, fullPath });
  }
  
  return entries;
}

// Copy config to clipboard
async function copyConfig() {
  try {
    await navigator.clipboard.writeText(JSON.stringify(effectiveConfig.value, null, 2));
    alert('Configuration copied to clipboard!');
  } catch (e) {
    console.error('Failed to copy:', e);
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="visible" class="preview-overlay" @click.self="emit('close')">
      <div class="preview-modal">
        <!-- Header -->
        <div class="modal-header">
          <div class="header-left">
            <h2>Effective Configuration</h2>
            <span class="subtitle">Final merged config with priority sources</span>
          </div>
          <button class="close-btn" @click="emit('close')">X</button>
        </div>

        <!-- Priority Legend -->
        <div class="priority-legend">
          <span class="legend-title">Priority:</span>
          <div class="legend-items">
            <span class="legend-item" v-for="source in priorityOrder" :key="source"
                  :style="{ '--source-color': getSourceColor(source) }">
              <span class="legend-dot"></span>
              {{ getSourceLabel(source) }}
            </span>
          </div>
          <span class="legend-note">(Later overrides earlier)</span>
        </div>

        <!-- Toolbar -->
        <div class="toolbar">
          <input 
            v-model="searchQuery"
            type="text"
            placeholder="Search config keys..."
            class="search-input"
          />
          <label class="checkbox-label">
            <input type="checkbox" v-model="showOnlyChanges" />
            Show only overrides
          </label>
          <button class="btn-copy" @click="copyConfig">
            Copy JSON
          </button>
        </div>

        <!-- Config Tree -->
        <div class="config-tree">
          <!-- Global Section -->
          <div class="config-section">
            <div class="section-header" @click="toggleSection('global')">
              <span class="expand-icon">{{ expandedSections.has('global') ? '[-]' : '[+]' }}</span>
              <span class="section-name">global</span>
            </div>
            <div v-if="expandedSections.has('global')" class="section-content">
              <div 
                v-for="entry in filterEntries(effectiveConfig.global || {})" 
                :key="entry.fullPath"
                class="config-item"
              >
                <span class="item-key">{{ entry.key }}</span>
                <span class="item-value" :class="{ object: typeof entry.value === 'object' }">
                  {{ formatValue(entry.value) }}
                </span>
                <span class="source-badge" :style="{ background: getSourceColor('default') }">
                  Default
                </span>
              </div>
            </div>
          </div>

          <!-- Analyzer Section -->
          <div class="config-section">
            <div class="section-header" @click="toggleSection('analyzer')">
              <span class="expand-icon">{{ expandedSections.has('analyzer') ? '[-]' : '[+]' }}</span>
              <span class="section-name">analyzer</span>
              <span class="section-count">
                {{ configStore.enabledAnalyzers.length }} enabled
              </span>
            </div>
            <div v-if="expandedSections.has('analyzer')" class="section-content">
              <div 
                v-for="(analyzerConfig, analyzerName) in effectiveConfig.analyzer" 
                :key="analyzerName"
                class="analyzer-block"
              >
                <div class="analyzer-header">
                  <span class="analyzer-name">{{ analyzerName }}</span>
                  <span 
                    class="enabled-badge" 
                    :class="{ enabled: analyzerConfig.enabled, disabled: !analyzerConfig.enabled }"
                  >
                    {{ analyzerConfig.enabled ? 'ENABLED' : 'DISABLED' }}
                  </span>
                </div>
                <div class="analyzer-params">
                  <div 
                    v-for="entry in filterEntries(analyzerConfig, `analyzer.${analyzerName}`).filter(e => e.key !== 'enabled')" 
                    :key="entry.fullPath"
                    class="config-item compact"
                  >
                    <span class="item-key">{{ entry.key }}</span>
                    <span class="item-value" :class="{ object: typeof entry.value === 'object' }">
                      {{ formatValue(entry.value) }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Analysis Section -->
          <div v-if="effectiveConfig.analysis" class="config-section">
            <div class="section-header" @click="toggleSection('analysis')">
              <span class="expand-icon">{{ expandedSections.has('analysis') ? '[-]' : '[+]' }}</span>
              <span class="section-name">analysis</span>
            </div>
            <div v-if="expandedSections.has('analysis')" class="section-content">
              <div 
                v-for="entry in filterEntries(effectiveConfig.analysis || {})" 
                :key="entry.fullPath"
                class="config-item"
              >
                <span class="item-key">{{ entry.key }}</span>
                <span class="item-value object">{{ formatValue(entry.value) }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Footer -->
        <div class="modal-footer">
          <div class="footer-info">
            <span v-if="configStore.currentPreset">
              Preset: <strong>{{ configStore.currentPreset }}</strong>
            </span>
            <span v-if="configStore.currentPresetOrderScheme">
              Scheme: <strong>{{ configStore.currentPresetOrderScheme }}</strong>
            </span>
          </div>
          <button class="btn-close" @click="emit('close')">Close</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.preview-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.85);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
}

.preview-modal {
  width: 90%;
  max-width: 800px;
  max-height: 85vh;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border-color, #334155);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  padding: 1.25rem 1.5rem;
  border-bottom: 1px solid var(--border-color, #334155);
  background: rgba(0, 0, 0, 0.2);
}

.header-left h2 {
  margin: 0 0 0.25rem;
  font-size: 1.1rem;
  color: var(--text-primary, #f1f5f9);
}

.subtitle {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
}

.close-btn {
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  width: 28px;
  height: 28px;
  border-radius: 4px;
  cursor: pointer;
  font-weight: 700;
}

.close-btn:hover {
  border-color: #ef4444;
  color: #ef4444;
}

.priority-legend {
  display: flex;
  align-items: center;
  gap: 1rem;
  padding: 0.75rem 1.5rem;
  background: rgba(0, 0, 0, 0.15);
  border-bottom: 1px solid var(--border-color, #334155);
  font-size: 0.75rem;
}

.legend-title {
  color: var(--text-secondary, #94a3b8);
  font-weight: 600;
}

.legend-items {
  display: flex;
  gap: 1rem;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  color: var(--text-primary, #f1f5f9);
}

.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--source-color);
}

.legend-note {
  color: var(--text-secondary, #64748b);
  font-style: italic;
  margin-left: auto;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 1rem;
  padding: 0.75rem 1.5rem;
  border-bottom: 1px solid var(--border-color, #334155);
}

.search-input {
  flex: 1;
  padding: 0.5rem 0.75rem;
  background: var(--bg-primary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-primary, #f1f5f9);
  border-radius: 6px;
  font-size: 0.85rem;
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  color: var(--text-secondary, #94a3b8);
  font-size: 0.8rem;
  cursor: pointer;
}

.btn-copy {
  padding: 0.5rem 1rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  font-size: 0.8rem;
  cursor: pointer;
}

.config-tree {
  flex: 1;
  overflow-y: auto;
  padding: 1rem 1.5rem;
}

.config-section {
  margin-bottom: 1rem;
  border: 1px solid var(--border-color, #334155);
  border-radius: 8px;
  overflow: hidden;
}

.section-header {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1rem;
  background: rgba(0, 0, 0, 0.3);
  cursor: pointer;
  transition: background 0.2s;
}

.section-header:hover {
  background: rgba(0, 0, 0, 0.4);
}

.expand-icon {
  font-family: monospace;
  font-weight: 700;
  color: var(--accent-primary, #facc15);
  width: 24px;
}

.section-name {
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
}

.section-count {
  margin-left: auto;
  font-size: 0.7rem;
  padding: 0.125rem 0.5rem;
  background: rgba(250, 204, 21, 0.15);
  color: var(--accent-primary, #facc15);
  border-radius: 4px;
}

.section-content {
  padding: 0.75rem 1rem;
  background: rgba(0, 0, 0, 0.1);
}

.config-item {
  display: flex;
  align-items: flex-start;
  gap: 1rem;
  padding: 0.5rem 0;
  border-bottom: 1px solid rgba(51, 65, 85, 0.3);
}

.config-item:last-child {
  border-bottom: none;
}

.config-item.compact {
  padding: 0.25rem 0;
  font-size: 0.75rem;
}

.item-key {
  min-width: 150px;
  font-family: 'Roboto Mono', monospace;
  font-size: 0.8rem;
  color: var(--text-secondary, #94a3b8);
}

.item-value {
  flex: 1;
  font-family: 'Roboto Mono', monospace;
  font-size: 0.8rem;
  color: var(--text-primary, #f1f5f9);
  word-break: break-all;
}

.item-value.object {
  font-size: 0.7rem;
  color: var(--text-secondary, #64748b);
  max-width: 400px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-badge {
  padding: 0.125rem 0.5rem;
  border-radius: 4px;
  font-size: 0.65rem;
  font-weight: 600;
  color: white;
  text-transform: uppercase;
}

.analyzer-block {
  margin-bottom: 0.75rem;
  padding: 0.75rem;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 6px;
}

.analyzer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.5rem;
}

.analyzer-name {
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
  text-transform: capitalize;
}

.enabled-badge {
  padding: 0.125rem 0.5rem;
  border-radius: 4px;
  font-size: 0.65rem;
  font-weight: 700;
}

.enabled-badge.enabled {
  background: rgba(34, 197, 94, 0.2);
  color: #22c55e;
  border: 1px solid rgba(34, 197, 94, 0.3);
}

.enabled-badge.disabled {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
  border: 1px solid rgba(239, 68, 68, 0.2);
}

.analyzer-params {
  padding-left: 1rem;
  border-left: 2px solid var(--border-color, #334155);
}

.modal-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 1.5rem;
  border-top: 1px solid var(--border-color, #334155);
  background: rgba(0, 0, 0, 0.2);
}

.footer-info {
  display: flex;
  gap: 1.5rem;
  font-size: 0.8rem;
  color: var(--text-secondary, #94a3b8);
}

.footer-info strong {
  color: var(--accent-primary, #facc15);
}

.btn-close {
  padding: 0.5rem 1.5rem;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 6px;
  cursor: pointer;
}

.btn-close:hover {
  border-color: var(--text-primary, #f1f5f9);
  color: var(--text-primary, #f1f5f9);
}
</style>
