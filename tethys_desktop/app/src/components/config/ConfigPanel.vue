<script setup lang="ts">
/**
 * ConfigPanel Component
 *
 * Tabbed configuration editor panel with Global, Analyzers, Sensitivity, and Presets tabs.
 * Supports opening to a specific tab via initialTab prop.
 */
import { ref, computed, onMounted, watch } from "vue";
import { useConfigStore } from "@/stores/config";
import { useProjectsStore } from "@/stores/projects";
import { useSitesStore } from "@/stores/sites";
import { api } from "@/api/client";
import AnalyzerCard from "./AnalyzerCard.vue";
import SensitivityTab from "./tabs/SensitivityTab.vue";
import PresetsTab from "./tabs/PresetsTab.vue";
import EffectiveConfigPreview from "./EffectiveConfigPreview.vue";

const props = defineProps<{
  initialTab?: string;
}>();

const emit = defineEmits<{
  close: [];
}>();

const configStore = useConfigStore();
const projectsStore = useProjectsStore();
const sitesStore = useSitesStore();

// Site location (Phase 2.4: display site coordinates)
// Also consider batch-selected sites for multi-selection display
const hasSelectedSite = computed(() => !!sitesStore.selectedSite || sitesStore.selectedForBatch.size > 0);
const siteLocationString = computed(() => sitesStore.locationString);

// Tab system
type TabId = "global" | "analyzers" | "sensitivity" | "presets";
const tabs: Array<{ id: TabId; label: string }> = [
  { id: "global", label: "Global" },
  { id: "analyzers", label: "Analyzers" },
  { id: "sensitivity", label: "Sensitivity" },
  { id: "presets", label: "Presets" },
];

const activeTab = ref<TabId>("global");

// Map panel ids to tabs
function mapPanelToTab(panel: string): TabId {
  switch (panel) {
    case "global":
      return "global";
    case "analyzers":
      return "analyzers";
    case "sensitivity":
      return "sensitivity";
    case "presets":
    case "preset-order":
      return "presets";
    default:
      return "global";
  }
}

// Set initial tab from prop
onMounted(() => {
  if (props.initialTab) {
    activeTab.value = mapPanelToTab(props.initialTab);
  }
});

// Watch for prop changes
watch(
  () => props.initialTab,
  (newTab) => {
    if (newTab) {
      activeTab.value = mapPanelToTab(newTab);
    }
  }
);

// State
const presets = ref<Array<{ name: string; description?: string }>>([]);
const isLoadingPresets = ref(false);
const isSaving = ref(false);
const showPreview = ref(false);
const saveMessage = ref<{ type: "success" | "error"; text: string } | null>(
  null
);

// Computed
const config = computed(() => configStore.config);
const isDirty = computed(() => configStore.isDirty);

const analyzerNames = computed(() => {
  return Object.keys(config.value.analyzer || {});
});

// Load presets on mount
onMounted(async () => {
  isLoadingPresets.value = true;
  try {
    const response = await api.getPresets();
    if (response.data) {
      if (Array.isArray(response.data)) {
        presets.value = response.data.map((p: any) =>
          typeof p === "string"
            ? { name: p }
            : { name: p.name, description: p.description }
        );
      }
    }
  } catch (e) {
    console.error("Failed to load presets:", e);
  } finally {
    isLoadingPresets.value = false;
  }
});

// Actions
async function loadPreset(presetName: string) {
  try {
    const response = await api.getPreset(presetName);
    if (response.data) {
      configStore.config = response.data;
      configStore.currentPreset = presetName;
      configStore.isDirty = true;

      saveMessage.value = {
        type: "success",
        text: `Loaded preset: ${presetName}`,
      };
      setTimeout(() => (saveMessage.value = null), 3000);
    }
  } catch (e) {
    saveMessage.value = { type: "error", text: "Failed to load preset" };
  }
}

async function saveConfig() {
  if (!projectsStore.hasProject) {
    saveMessage.value = { type: "error", text: "No project selected" };
    return;
  }

  isSaving.value = true;
  saveMessage.value = null;

  try {
    const success = await projectsStore.saveConfig(configStore.config);
    if (success) {
      configStore.isDirty = false;
      saveMessage.value = { type: "success", text: "Configuration saved" };
      setTimeout(() => (saveMessage.value = null), 3000);
    } else {
      saveMessage.value = {
        type: "error",
        text: projectsStore.error || "Save failed",
      };
    }
  } catch (e) {
    saveMessage.value = { type: "error", text: "Failed to save configuration" };
  } finally {
    isSaving.value = false;
  }
}

function resetConfig() {
  if (
    confirm("Reset to default configuration? Unsaved changes will be lost.")
  ) {
    configStore.resetToDefault();
    saveMessage.value = { type: "success", text: "Reset to defaults" };
    setTimeout(() => (saveMessage.value = null), 3000);
  }
}

function handleAnalyzerToggle(analyzerName: string) {
  configStore.toggleAnalyzer(analyzerName as any);
}

function handleAnalyzerUpdate(analyzerName: string, key: string, value: any) {
  const keys = key.split(".");
  const analyzer =
    configStore.config.analyzer[
      analyzerName as keyof typeof configStore.config.analyzer
    ];

  if (keys.length === 1) {
    (analyzer as any)[key] = value;
  } else {
    let obj = analyzer as any;
    for (let i = 0; i < keys.length - 1; i++) {
      obj = obj[keys[i]];
    }
    obj[keys[keys.length - 1]] = value;
  }

  configStore.isDirty = true;
}

function updateGlobalSetting(key: string, value: any) {
  const keys = key.split(".");
  if (keys.length === 1) {
    (configStore.config.global as any)[key] = value;
  } else {
    let obj = configStore.config.global as any;
    for (let i = 0; i < keys.length - 1; i++) {
      obj = obj[keys[i]];
    }
    obj[keys[keys.length - 1]] = value;
  }
  configStore.isDirty = true;
}

function updateInputSetting(key: string, value: any) {
  (configStore.config.input as any)[key] = value;
  configStore.isDirty = true;
}
</script>

<template>
  <div class="config-panel">
    <!-- Header -->
    <div class="panel-header">
      <h2>Configuration</h2>
      <div class="header-actions">
        <span v-if="isDirty" class="unsaved-badge">Unsaved</span>
        <button class="btn-preview" @click="showPreview = true" title="Preview effective config">
          Preview
        </button>
        <button class="btn-secondary" @click="resetConfig" :disabled="isSaving">
          Reset
        </button>
        <button
          class="btn-primary"
          @click="saveConfig"
          :disabled="isSaving || !projectsStore.hasProject"
        >
          {{ isSaving ? "Saving..." : "Save" }}
        </button>
        <button class="btn-close" @click="emit('close')" title="Close panel">
          &times;
        </button>
      </div>
    </div>

    <!-- Tab Navigation -->
    <div class="tab-nav">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        class="tab-btn"
        :class="{ active: activeTab === tab.id }"
        @click="activeTab = tab.id"
      >
        {{ tab.label }}
      </button>
    </div>

    <!-- Save Message -->
    <div v-if="saveMessage" class="save-message" :class="saveMessage.type">
      {{ saveMessage.text }}
    </div>

    <div class="panel-content">
      <!-- Global Settings Tab -->
      <template v-if="activeTab === 'global'">
        <!-- Preset Selector -->
        <section class="config-section">
          <h3>Preset</h3>
          <div class="preset-row">
            <select
              class="preset-select"
              :value="configStore.currentPreset || ''"
              @change="loadPreset(($event.target as HTMLSelectElement).value)"
            >
              <option value="" disabled>Select a preset...</option>
              <option
                v-for="preset in presets"
                :key="preset.name"
                :value="preset.name"
              >
                {{ preset.name }}
              </option>
            </select>
            <span v-if="isLoadingPresets" class="loading-text">Loading...</span>
          </div>
        </section>

        <!-- Input Settings -->
        <section class="config-section">
          <h3>Input</h3>
          <div class="settings-grid">
            <div class="setting-item">
              <label>File Extension</label>
              <select
                :value="config.input.file_extension"
                @change="
                  updateInputSetting(
                    'file_extension',
                    ($event.target as HTMLSelectElement).value
                  )
                "
              >
                <option value=".wav">.wav</option>
                <option value=".mp3">.mp3</option>
                <option value=".flac">.flac</option>
                <option value=".ogg">.ogg</option>
              </select>
            </div>
          </div>
        </section>

        <!-- Global Settings -->
        <section class="config-section">
          <h3>Global</h3>
          <div class="settings-grid">
            <div class="setting-item">
              <label>Device</label>
              <select
                :value="config.global.device"
                @change="
                  updateGlobalSetting(
                    'device',
                    ($event.target as HTMLSelectElement).value
                  )
                "
              >
                <option value="cpu">CPU</option>
                <option value="cuda">CUDA (GPU)</option>
              </select>
            </div>

            <div class="setting-item">
              <label>Batch Size</label>
              <input
                type="number"
                :value="config.global.batch_size"
                min="1"
                max="100"
                @change="
                  updateGlobalSetting(
                    'batch_size',
                    parseInt(($event.target as HTMLInputElement).value)
                  )
                "
              />
            </div>

            <div class="setting-item">
              <label>Output Format</label>
              <select
                :value="config.global.batch_output_format"
                @change="
                  updateGlobalSetting(
                    'batch_output_format',
                    ($event.target as HTMLSelectElement).value
                  )
                "
              >
                <option value="xlsx">Excel (.xlsx)</option>
                <option value="pkl">Pickle (.pkl)</option>
              </select>
            </div>

            <div class="setting-item">
              <label>Denoising</label>
              <select
                :value="config.global.denoising?.enabled"
                @change="
                  updateGlobalSetting(
                    'denoising.enabled',
                    ($event.target as HTMLSelectElement).value === 'true'
                  )
                "
              >
                <option :value="true">Enabled</option>
                <option :value="false">Disabled</option>
              </select>
            </div>
          </div>
        </section>

        <!-- Site Location (Phase 2.4) -->
        <section class="config-section site-location-section">
          <h3>Analysis Location</h3>
          <div class="site-location-info">
            <div class="location-display">
              <span class="location-icon">[LOC]</span>
              <span class="location-value" :class="{ 'no-site': !hasSelectedSite }">
                {{ siteLocationString }}
              </span>
            </div>
            <p v-if="!hasSelectedSite" class="location-warning">
              Select site(s) in the Map view to set analysis coordinates
            </p>
            <p v-else class="location-hint">
              Use Ctrl+Drag on the map to box-select multiple sites.
            </p>
          </div>
        </section>

        <!-- Hardware Calibration -->
        <section class="config-section">
          <h3>Hardware Calibration</h3>
          <p class="section-desc">
            Microphone and recorder calibration parameters.
          </p>
          <div class="settings-grid">
            <div class="setting-item">
              <label>Gain (dB)</label>
              <input
                type="number"
                :value="config.global.gain || 1.0"
                step="0.1"
                @change="
                  updateGlobalSetting(
                    'gain',
                    parseFloat(($event.target as HTMLInputElement).value)
                  )
                "
              />
            </div>

            <div class="setting-item">
              <label>VADC (Voltage)</label>
              <input
                type="number"
                :value="config.global.vadc || 5.0"
                step="0.1"
                @change="
                  updateGlobalSetting(
                    'vadc',
                    parseFloat(($event.target as HTMLInputElement).value)
                  )
                "
              />
            </div>

            <div class="setting-item">
              <label>Sensitivity (dB re 1V/Pa)</label>
              <input
                type="number"
                :value="config.global.sensitivity || -35.0"
                step="0.5"
                @change="
                  updateGlobalSetting(
                    'sensitivity',
                    parseFloat(($event.target as HTMLInputElement).value)
                  )
                "
              />
            </div>
          </div>
        </section>

        <!-- Processing -->
        <section class="config-section">
          <h3>Processing</h3>
          <div class="settings-grid">
            <div class="setting-item">
              <label>Seed (Reproducibility)</label>
              <input
                type="number"
                :value="config.global.seed || 42"
                @change="
                  updateGlobalSetting(
                    'seed',
                    parseInt(($event.target as HTMLInputElement).value)
                  )
                "
              />
            </div>

            <div class="setting-item">
              <label>Num Workers</label>
              <input
                type="number"
                :value="config.global.processing?.num_workers || 1"
                min="1"
                max="32"
                @change="
                  updateGlobalSetting(
                    'processing.num_workers',
                    parseInt(($event.target as HTMLInputElement).value)
                  )
                "
              />
            </div>
          </div>
          <p class="section-desc" style="margin-top: 0.5rem; font-style: italic;">
            Note: Latitude/Longitude are configured per-site in the Map view.
          </p>
        </section>
      </template>

      <!-- Analyzers Tab -->
      <template v-else-if="activeTab === 'analyzers'">
        <section class="config-section">
          <h3>Analyzers</h3>
          <p class="section-desc">
            Enable/disable analyzers and configure their parameters.
          </p>

          <div class="analyzers-list">
            <AnalyzerCard
              v-for="name in analyzerNames"
              :key="name"
              :name="name"
              :display-name="name"
              :config="(config.analyzer as Record<string, any>)[name]"
              @toggle="handleAnalyzerToggle(name)"
              @update="(key, value) => handleAnalyzerUpdate(name, key, value)"
            />
          </div>
        </section>
      </template>

      <!-- Sensitivity Tab -->
      <template v-else-if="activeTab === 'sensitivity'">
        <SensitivityTab />
      </template>

      <!-- Presets Tab -->
      <template v-else-if="activeTab === 'presets'">
        <PresetsTab />
      </template>

      <!-- Preset Order is now integrated into PresetsTab -->
    </div>

    <!-- Effective Config Preview Modal -->
    <EffectiveConfigPreview 
      :visible="showPreview" 
      @close="showPreview = false"
    />
  </div>
</template>

<style scoped>
.config-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg-secondary, #1e293b);
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 1.25rem;
  border-bottom: 1px solid var(--border-color, #334155);
}

.panel-header h2 {
  margin: 0;
  font-size: 1.1rem;
  color: var(--text-primary, #f1f5f9);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.unsaved-badge {
  padding: 0.25rem 0.5rem;
  background: rgba(250, 204, 21, 0.2);
  color: var(--accent-primary, #facc15);
  border-radius: 4px;
  font-size: 0.75rem;
  font-weight: 600;
}

.btn-secondary {
  padding: 0.5rem 1rem;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  transition: border-color 0.2s, color 0.2s;
}

.btn-secondary:hover:not(:disabled) {
  border-color: var(--text-secondary, #94a3b8);
  color: var(--text-primary, #f1f5f9);
}

.btn-preview {
  padding: 0.5rem 0.75rem;
  background: rgba(139, 92, 246, 0.15);
  border: 1px solid rgba(139, 92, 246, 0.4);
  color: #a78bfa;
  border-radius: 6px;
  font-size: 0.8rem;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-preview:hover {
  background: rgba(139, 92, 246, 0.25);
  border-color: #a78bfa;
}

.btn-primary {
  padding: 0.5rem 1rem;
  background: var(--accent-primary, #facc15);
  color: var(--bg-primary, #0f172a);
  border: none;
  border-radius: 6px;
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-close {
  width: 32px;
  height: 32px;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 6px;
  font-size: 1.25rem;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
}

.btn-close:hover {
  border-color: var(--text-secondary, #94a3b8);
  color: var(--text-primary, #f1f5f9);
}

/* Tab Navigation */
.tab-nav {
  display: flex;
  border-bottom: 1px solid var(--border-color, #334155);
  padding: 0 1.25rem;
  background: rgba(0, 0, 0, 0.2);
}

.tab-btn {
  padding: 0.75rem 1.25rem;
  background: transparent;
  border: none;
  color: var(--text-secondary, #94a3b8);
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  position: relative;
  transition: color 0.2s;
}

.tab-btn:hover {
  color: var(--text-primary, #f1f5f9);
}

.tab-btn.active {
  color: var(--accent-primary, #facc15);
}

.tab-btn.active::after {
  content: "";
  position: absolute;
  bottom: -1px;
  left: 0;
  right: 0;
  height: 2px;
  background: var(--accent-primary, #facc15);
}

.save-message {
  padding: 0.75rem 1.25rem;
  font-size: 0.9rem;
  text-align: center;
}

.save-message.success {
  background: rgba(34, 197, 94, 0.1);
  color: #22c55e;
}

.save-message.error {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}

.panel-content {
  flex: 1;
  overflow-y: auto;
  padding: 1rem 1.25rem 2rem;
}

.config-section {
  margin-bottom: 1.5rem;
}

.config-section h3 {
  margin: 0 0 0.75rem;
  font-size: 0.9rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.section-desc {
  margin: -0.5rem 0 0.75rem;
  font-size: 0.85rem;
  color: var(--text-secondary, #64748b);
}

.preset-row {
  display: flex;
  gap: 0.75rem;
  align-items: center;
}

.preset-select {
  flex: 1;
  padding: 0.625rem 1rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.9rem;
}

.loading-text {
  font-size: 0.85rem;
  color: var(--text-secondary, #64748b);
}

.settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 1rem;
}

.setting-item {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
}

.setting-item label {
  font-size: 0.8rem;
  color: var(--text-secondary, #94a3b8);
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

.setting-item input:focus,
.setting-item select:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.analyzers-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

/* Site Location Section (Phase 2.4) */
.site-location-section {
  border: 1px solid rgba(59, 130, 246, 0.2);
  background: rgba(59, 130, 246, 0.05);
  border-radius: 8px;
}

.site-location-info {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.location-display {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
}

.location-icon {
  font-size: 1.25rem;
}

.location-value {
  font-size: 0.95rem;
  font-weight: 500;
  color: var(--text-primary, #f1f5f9);
  font-family: monospace;
}

.location-value.no-site {
  color: var(--text-secondary, #94a3b8);
  font-style: italic;
  font-family: inherit;
}

.location-warning {
  margin: 0;
  padding: 0.5rem 0.75rem;
  background: rgba(250, 204, 21, 0.1);
  border: 1px solid rgba(250, 204, 21, 0.3);
  border-radius: 4px;
  color: var(--accent-primary, #facc15);
  font-size: 0.8rem;
}

.location-hint {
  margin: 0;
  font-size: 0.8rem;
  color: var(--text-secondary, #64748b);
  font-style: italic;
}
</style>
