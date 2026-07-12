<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useSitesStore } from "@/stores/sites";
import { useJobsStore } from "@/stores/jobs";
import { useConfigStore } from "@/stores/config";
import { useSystemStore } from "@/stores/system";

const { t } = useI18n();
const sitesStore = useSitesStore();
const jobsStore = useJobsStore();
const configStore = useConfigStore();
const systemStore = useSystemStore();

// Run options
const runMode = ref<
  "calculation" | "sensitivity" | "calculation_then_sensitivity"
>("calculation");
const checkpointGuardEnabled = computed({
  get: () => {
    const g: any = (configStore.config as any)?.global
    return g?.checkpoint_guard?.enabled !== false
  },
  set: (val: boolean) => {
    if (!(configStore.config as any).global) (configStore.config as any).global = {}
    const g: any = (configStore.config as any).global
    if (!g.checkpoint_guard) g.checkpoint_guard = { enabled: true }
    g.checkpoint_guard.enabled = val
    configStore.isDirty = true
  },
})

const emit = defineEmits<{
  (e: "openPanel", panel: string): void;
  (e: "runAnalysis", options?: { runMode: "calculation" | "sensitivity" | "calculation_then_sensitivity" }): void;
  (e: "addSite"): void;
  (e: "export"): void;
  (e: "exportResults"): void;
  (e: "clearOutputs"): void;
  (e: "importSites"): void;
  (e: "importResults"): void;
}>();

// Path validation - verify the selected site's audio_dir exists on disk.
const isPathValid = computed(() => {
  const site = sitesStore.selectedSite;
  if (!site || !site.audio_dir) return false;
  const v = sitesStore.selectedAudioDirValidation as any;
  if (!v) return false;
  return v.exists === true && v.is_directory === true;
});

const pathValidationLabel = computed(() => {
  const site = sitesStore.selectedSite;
  if (!site) return "[NO SITE]";
  if (!site.audio_dir) return "[NO AUDIO]";
  const v = sitesStore.selectedAudioDirValidation as any;
  if (!v) return "[CHECKING]";
  return v.exists === true && v.is_directory === true ? "[OK]" : "[MISSING]";
});

// Readiness logic
const isReady = computed(() => {
  // Allow run if a project is loaded (Audio Dir exists).
  return !!configStore.config?.input?.audio_dir;
});

const readinessStatus = computed(() => {
  return isReady.value ? "ready" : "notReady";
});

const handleRunAnalysis = () => {
  if (isReady.value) {
    emit("runAnalysis", { runMode: runMode.value });
  }
};

const handleClearOutputs = () => {
  emit("clearOutputs");
};
</script>

<template>
  <aside class="right-rail">
    <!-- Section 1: Command & Audit -->
    <div class="config-section">
      <div class="config-section-title">
        <svg viewBox="0 0 24 24">
          <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />
        </svg>
        {{ t("audit.title") }}
      </div>

      <div class="audit-card glass-panel clip-md">
        <div class="quick-row">
          <span class="quick-lbl">{{ t("audit.selectedSite") }}</span>
          <span class="quick-val text-yellow">{{
            sitesStore.selectedSite?.name || "--"
          }}</span>
        </div>
        <div class="quick-row">
          <span class="quick-lbl">{{ t("audit.activeProfile") }}</span>
          <span class="quick-val">{{
            configStore.currentPreset || "Default"
          }}</span>
        </div>
        <div class="quick-row">
          <span class="quick-lbl">{{ t("audit.dataVolume") }}</span>
          <span class="quick-val mono"
            >{{ sitesStore.selectedSite?.file_count || 0 }} files</span
          >
        </div>
      </div>
    </div>

    <!-- Section 2: System Readiness Checks -->
    <div class="config-section">
      <div class="config-section-title">
        <svg viewBox="0 0 24 24">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
          <polyline points="22 4 12 14.01 9 11.01" />
        </svg>
        {{ t("checks.title") }}
      </div>

      <div class="check-item">
        <div
          class="check-status"
          :class="{ ok: isPathValid }"
        ></div>
        <span>{{ t("checks.pathValidation") }}</span>
        <span
          class="check-indicator mono"
          :class="{
            'text-green': isPathValid,
            'text-yellow': !isPathValid && pathValidationLabel === '[CHECKING]',
            'text-red': !isPathValid && pathValidationLabel !== '[CHECKING]'
          }"
        >{{ pathValidationLabel }}</span>
      </div>
      <div class="check-item">
        <div class="check-status" :class="{ ok: isReady }"></div>
        <span>{{ t("checks.configVerification") }}</span>
        <span class="check-indicator mono" :class="{ 'text-green': isReady }">{{
          isReady ? "[OK]" : "[WAIT]"
        }}</span>
      </div>

      <!-- Resource Meters (Moved from LeftRail) -->
      <div class="resource-meters mt-10">
        <div class="resource-bar">
          <div class="resource-header">
            <span>CPU</span>
            <span class="mono">{{ systemStore.cpuPercent }}%</span>
          </div>
          <div class="resource-track clip-sm">
            <div
              class="resource-fill yellow"
              :style="{ width: `${systemStore.cpuPercent}%` }"
            ></div>
          </div>
        </div>
        <div class="resource-bar">
          <div class="resource-header">
            <span>VRAM</span>
            <span class="mono">{{ systemStore.vramPercent }}%</span>
          </div>
          <div class="resource-track clip-sm">
            <div
              class="resource-fill blue"
              :style="{ width: `${systemStore.vramPercent}%` }"
            ></div>
          </div>
        </div>
      </div>
    </div>

    <!-- Section 3: Quick Adjustments -->
    <div class="config-section">
      <div class="config-section-title">
        <svg viewBox="0 0 24 24">
          <circle cx="12" cy="12" r="3" />
          <path
            d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"
          />
        </svg>
        {{ t("adjustments.title") }}
      </div>

      <div class="adj-row clip-sm" @click="emit('openPanel', 'presets')">
        <span>{{ t("adjustments.profile") }}</span>
        <span class="text-blue mono">{{
          configStore.currentPreset || "Default"
        }}</span>
      </div>
    </div>

    <!-- Bottom Actions -->
    <div class="bottom-actions">
      <!-- Quick Actions Grid (Redesigned) -->
      <div class="quick-actions-section">
        <div class="quick-actions-title">Quick Actions</div>
        <div class="quick-actions-grid">
          <!-- Row 1: Import -->
          <button class="action-card" @click="emit('importSites')" title="Import Sites Definition">
            <svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="12" y1="18" x2="12" y2="12"/><line x1="9" y1="15" x2="15" y2="15"/></svg>
            <span>Import Sites</span>
          </button>
          <button class="action-card" @click="emit('export')" title="Export Configuration">
            <svg viewBox="0 0 24 24"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8M16 6l-4-4-4 4M12 2v13"/></svg>
            <span>Export Config</span>
          </button>
          <!-- Row 2: Data -->
          <button class="action-card" @click="emit('importResults')" title="Import Analyzed Data">
            <svg viewBox="0 0 24 24"><path d="M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/><path d="M12 12v9"/><path d="m16 16-4-4-4 4"/></svg>
            <span>Import Results</span>
          </button>
          <button class="action-card" @click="emit('exportResults')" title="Export All Sites Results">
            <svg viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="M8 13h8M8 17h5"/></svg>
            <span>Export Results</span>
          </button>
          <!-- Row 3: Actions -->
          <button class="action-card" @click="jobsStore.refresh()" title="Refresh Status">
            <svg viewBox="0 0 24 24"><path d="M23 4v6h-6M1 20v-6h6M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>
            <span>Refresh</span>
          </button>
          <button class="action-card danger" @click="handleClearOutputs" :disabled="!sitesStore.selectedSite" title="Clear Outputs">
            <svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
            <span>Clear Output</span>
          </button>
        </div>
      </div>

      <!-- Run Options -->
      <div class="run-options-container">
        <div class="run-options-header">
          <svg viewBox="0 0 24 24">
            <path d="M12 20V10M18 20V4M6 20v-4"/>
          </svg>
          <span>Run Configuration</span>
        </div>
        
        <div class="run-options-body">
          <!-- Run Mode Selector -->
          <div class="option-group run-mode-group">
            <div class="option-icon-wrapper">
              <svg viewBox="0 0 24 24">
                <circle cx="12" cy="12" r="3"/>
                <path d="M12 1v6M12 17v6M4.22 4.22l4.24 4.24M15.54 15.54l4.24 4.24M1 12h6M17 12h6M4.22 19.78l4.24-4.24M15.54 8.46l4.24-4.24"/>
              </svg>
            </div>
            <div class="option-content">
              <span class="option-title">Run Mode</span>
              <div class="custom-select-wrapper">
                <select class="custom-select" v-model="runMode">
                  <option value="calculation">Calculation</option>
                  <option value="sensitivity">Sensitivity Analysis</option>
                  <option value="calculation_then_sensitivity">Calculation + Sensitivity (After)</option>
                </select>
                <svg class="select-arrow" viewBox="0 0 24 24">
                  <polyline points="6 9 12 15 18 9"/>
                </svg>
              </div>
            </div>
          </div>

          <!-- Checkpoint Guard Toggle -->
          <div class="option-group">
            <div class="option-icon-wrapper orange">
              <svg viewBox="0 0 24 24">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
              </svg>
            </div>
            <label class="toggle-option">
              <div class="toggle-content">
                <span class="option-title">Checkpoint Guard</span>
                <span class="option-desc">Cancel if checkpoint exists</span>
              </div>
              <div class="toggle-switch" :class="{ active: checkpointGuardEnabled }">
                <input type="checkbox" v-model="checkpointGuardEnabled" />
                <span class="toggle-slider"></span>
              </div>
            </label>
          </div>
        </div>
      </div>

      <!-- Status Badge -->
      <div class="readiness-badge" :class="readinessStatus">
        <div class="pulse-dot"></div>
        {{ t(`execution.readiness.${readinessStatus}`) }}
      </div>

      <button
        class="btn btn-primary run-btn clip-md"
        :disabled="!isReady"
        @click="handleRunAnalysis"
      >
        <svg viewBox="0 0 24 24"><polygon points="5 3 19 12 5 21 5 3" /></svg>
        {{
          runMode === 'sensitivity'
            ? 'RUN SENSITIVITY'
            : runMode === 'calculation_then_sensitivity'
              ? 'RUN CALC + SENS'
              : t("execution.runAnalysis")
        }}
      </button>
    </div>
  </aside>
</template>

<style scoped>
.right-rail {
  display: flex;
  flex-direction: column;
  padding: 16px 12px;
  background: rgba(4, 4, 4, 0.85);
  border-left: 1px solid var(--border);
  backdrop-filter: blur(20px);
  overflow-y: auto;
  gap: 20px;
}

.audit-card {
  padding: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(250, 204, 21, 0.1);
}

.quick-row {
  display: flex;
  justify-content: space-between;
  padding: 6px 0;
  font-size: 14px;
}

.quick-lbl {
  color: var(--text-dim);
}

.quick-val {
  font-weight: 600;
}

.check-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  background: rgba(255, 255, 255, 0.02);
  margin-bottom: 6px;
  font-size: 13px;
}

.check-status {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--red);
}

.check-status.ok {
  background: var(--green);
  box-shadow: 0 0 8px var(--green);
}

.check-indicator {
  margin-left: auto;
  font-size: 11px;
  color: var(--text-dim);
}

.mt-10 {
  margin-top: 10px;
}

.adj-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 14px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  margin-bottom: 8px;
  cursor: pointer;
  font-size: 14px;
  transition: 0.2s;
}

.adj-row:hover {
  background: rgba(250, 204, 21, 0.05);
  border-color: var(--yellow);
}

.bottom-actions {
  margin-top: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: 20px;
  border-top: 1px solid var(--border);
}

.readiness-badge {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 8px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 2.5px;
  border: 1px solid var(--border);
  background: rgba(0, 0, 0, 0.4);
}

.readiness-badge.ready {
  color: var(--green);
  border-color: var(--green);
}
.readiness-badge.notReady {
  color: var(--red);
  border-color: var(--red);
}
.readiness-badge.waiting {
  color: var(--yellow);
  border-color: var(--yellow);
}

.pulse-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0% {
    transform: scale(1);
    opacity: 1;
  }
  50% {
    transform: scale(1.5);
    opacity: 0.5;
  }
  100% {
    transform: scale(1);
    opacity: 1;
  }
}

.run-btn {
  width: 100%;
  justify-content: center;
  padding: 16px;
  font-size: 16px;
  letter-spacing: 1.5px;
}

.run-btn:disabled {
  filter: grayscale(1) opacity(0.5);
  cursor: not-allowed;
}

/* Quick Actions Section */
.quick-actions-section {
  margin-bottom: 12px;
}

.quick-actions-title {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 1.5px;
  color: var(--text-dim);
  text-transform: uppercase;
  margin-bottom: 8px;
}

.quick-actions-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 6px;
}

.action-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 10px 8px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text-dim);
  font-size: 10px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.action-card:hover {
  background: rgba(59, 130, 246, 0.1);
  border-color: var(--blue);
  color: var(--text);
}

.action-card:hover svg {
  stroke: var(--blue);
}

.action-card.danger:hover {
  background: rgba(239, 68, 68, 0.1);
  border-color: var(--red);
}

.action-card.danger:hover svg {
  stroke: var(--red);
}

.action-card:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.action-card svg {
  width: 16px;
  height: 16px;
  stroke: currentColor;
  stroke-width: 2;
  fill: none;
  transition: stroke 0.2s ease;
}

.action-card span {
  white-space: nowrap;
}

/* Run Options Container - Glass Morphism Design */
.run-options-container {
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.03) 0%, rgba(255, 255, 255, 0.01) 100%);
  border: 1px solid rgba(250, 204, 21, 0.15);
  border-radius: 8px;
  overflow: hidden;
  backdrop-filter: blur(8px);
  box-shadow: 
    0 4px 16px rgba(0, 0, 0, 0.3),
    inset 0 1px 0 rgba(255, 255, 255, 0.05);
}

.run-options-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: linear-gradient(90deg, rgba(250, 204, 21, 0.08) 0%, transparent 100%);
  border-bottom: 1px solid rgba(250, 204, 21, 0.1);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  color: var(--yellow);
}

.run-options-header svg {
  width: 14px;
  height: 14px;
  stroke: var(--yellow);
  stroke-width: 2;
  fill: none;
}

.run-options-body {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* Option Group */
.option-group {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 10px 12px;
  background: rgba(0, 0, 0, 0.25);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 6px;
  transition: all 0.25s ease;
}

.option-group:hover {
  background: rgba(0, 0, 0, 0.35);
  border-color: rgba(255, 255, 255, 0.1);
  transform: translateX(2px);
}

/* Option Icon Wrapper */
.option-icon-wrapper {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, rgba(250, 204, 21, 0.15) 0%, rgba(250, 204, 21, 0.05) 100%);
  border: 1px solid rgba(250, 204, 21, 0.2);
  border-radius: 6px;
  flex-shrink: 0;
}

.option-icon-wrapper svg {
  width: 16px;
  height: 16px;
  stroke: var(--yellow);
  stroke-width: 2;
  fill: none;
}

.option-icon-wrapper.cyan {
  background: linear-gradient(135deg, rgba(34, 211, 238, 0.15) 0%, rgba(34, 211, 238, 0.05) 100%);
  border-color: rgba(34, 211, 238, 0.2);
}

.option-icon-wrapper.cyan svg {
  stroke: var(--blue);
}

.option-icon-wrapper.orange {
  background: linear-gradient(135deg, rgba(251, 146, 60, 0.15) 0%, rgba(251, 146, 60, 0.05) 100%);
  border-color: rgba(251, 146, 60, 0.2);
}

.option-icon-wrapper.orange svg {
  stroke: #fb923c;
}

/* Option Content */
.option-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.option-title {
  font-size: 11px;
  font-weight: 600;
  color: var(--text);
  letter-spacing: 0.3px;
}

.option-desc {
  font-size: 10px;
  color: var(--text-dim);
  line-height: 1.3;
}

/* Custom Select Dropdown */
.custom-select-wrapper {
  position: relative;
  width: 100%;
}

.custom-select {
  width: 100%;
  padding: 8px 32px 8px 12px;
  background: linear-gradient(135deg, rgba(0, 0, 0, 0.4) 0%, rgba(0, 0, 0, 0.3) 100%);
  border: 1px solid rgba(250, 204, 21, 0.25);
  border-radius: 4px;
  color: var(--yellow);
  font-family: "Roboto Mono", monospace;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  appearance: none;
  transition: all 0.2s ease;
}

.custom-select:hover {
  border-color: var(--yellow);
  background: linear-gradient(135deg, rgba(250, 204, 21, 0.1) 0%, rgba(0, 0, 0, 0.3) 100%);
  box-shadow: 0 0 12px rgba(250, 204, 21, 0.15);
}

.custom-select:focus {
  outline: none;
  border-color: var(--yellow);
  box-shadow: 0 0 0 2px rgba(250, 204, 21, 0.2);
}

.custom-select option {
  background: #1a1a1a;
  color: var(--text);
  padding: 8px;
}

.select-arrow {
  position: absolute;
  right: 10px;
  top: 50%;
  transform: translateY(-50%);
  width: 14px;
  height: 14px;
  stroke: var(--yellow);
  stroke-width: 2;
  fill: none;
  pointer-events: none;
  transition: transform 0.2s ease;
}

.custom-select:focus + .select-arrow {
  transform: translateY(-50%) rotate(180deg);
}

/* Toggle Option */
.toggle-option {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  cursor: pointer;
  user-select: none;
}

.toggle-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

/* Modern Toggle Switch */
.toggle-switch {
  position: relative;
  width: 44px;
  height: 24px;
  flex-shrink: 0;
}

.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.toggle-slider {
  position: absolute;
  cursor: pointer;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 12px;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.toggle-slider::before {
  position: absolute;
  content: "";
  height: 18px;
  width: 18px;
  left: 2px;
  bottom: 2px;
  background: linear-gradient(135deg, #666 0%, #555 100%);
  border-radius: 50%;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.3);
}

.toggle-switch.active .toggle-slider {
  background: linear-gradient(90deg, rgba(250, 204, 21, 0.3) 0%, rgba(250, 204, 21, 0.5) 100%);
  border-color: var(--yellow);
  box-shadow: 0 0 16px rgba(250, 204, 21, 0.3);
}

.toggle-switch.active .toggle-slider::before {
  transform: translateX(20px);
  background: linear-gradient(135deg, var(--yellow) 0%, #eab308 100%);
  box-shadow: 0 0 8px rgba(250, 204, 21, 0.6);
}

.toggle-option:hover .toggle-slider {
  border-color: rgba(255, 255, 255, 0.25);
}

.toggle-option:hover .option-title {
  color: var(--yellow);
}

/* Status indicator colors */
.text-green {
  color: var(--green);
}

.text-red {
  color: var(--red);
}
</style>
