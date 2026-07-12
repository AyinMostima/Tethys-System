<script setup lang="ts">
import { ref, computed } from "vue";
import { useProjectsStore } from "@/stores/projects";
import { useI18n } from "vue-i18n";

const { t } = useI18n();
const projectsStore = useProjectsStore();

const emit = defineEmits<{
  (e: "openPanel", panel: string): void;
  (e: "openProjectManager"): void;
}>();

interface NavItem {
  id: string;
  labelKey: string;
  icon: string;
  badge?: number;
}

// Use computed properties for nav items to enable reactive i18n
const analysisNavItems: NavItem[] = [
  { id: "dashboard", labelKey: "nav.dashboard", icon: "M22 12h-4l-3 9L9 3l-3 9H2" },
  { id: "acoustic", labelKey: "nav.acousticIndices", icon: "M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z M19 10v2a7 7 0 0 1-14 0v-2" },
  { id: "species", labelKey: "nav.species", icon: "M12 12m-10 0a10 10 0 1 0 20 0 M8 14s1.5 2 4 2 4-2 4-2" },
  { id: "events", labelKey: "nav.events", icon: "M12 2v4 M12 18v4 M4.93 4.93l2.83 2.83 M16.24 16.24l2.83 2.83 M2 12h4 M18 12h4 M4.93 19.07l2.83-2.83 M16.24 7.76l2.83-2.83" },
  { id: "ht", labelKey: "nav.htMetrics", icon: "M12 2L2 7l10 5 10-5-10-5 M2 17l10 5 10-5" },
  { id: "sensitivity_viz", labelKey: "nav.sensitivityResults", icon: "M3 3v18h18 M18 9l-5 5-4-4-3 3" },
];

const configNavItems: NavItem[] = [
  { id: "global", labelKey: "nav.globalSettings", icon: "M12 12m-3 0a3 3 0 1 0 6 0" },
  { id: "analyzers", labelKey: "nav.analyzerConfig", icon: "M4 21V14 M4 10V3 M12 21V12 M20 21V16" },
  { id: "sensitivity", labelKey: "nav.sensitivity", icon: "M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" },
  { id: "presets", labelKey: "nav.presets", icon: "M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" },
];

const toolsNavItems: NavItem[] = [
  { id: "batch", labelKey: "nav.batchProcess", icon: "M3 3h18v18H3z M3 9h18" },
  { id: "io-manager", labelKey: "nav.ioManager", icon: "M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z M9 13h6 M12 10v6" },
];

// Computed to get translated labels
const analysisNav = computed(() => analysisNavItems.map(item => ({
  ...item,
  label: t(item.labelKey)
})));

const configNav = computed(() => configNavItems.map(item => ({
  ...item,
  label: t(item.labelKey)
})));

const toolsNav = computed(() => toolsNavItems.map(item => ({
  ...item,
  label: t(item.labelKey)
})));

const activePanel = ref<string | null>(null);

function openPanel(panelId: string) {
  activePanel.value = panelId;
  emit("openPanel", panelId);
}

function openProjectManager() {
  emit("openProjectManager");
}
</script>

<template>
  <nav class="left-rail">
    <!-- Project Selector -->
    <div class="project-section">
      <button class="project-btn clip-sm" @click="openProjectManager">
        <svg viewBox="0 0 24 24">
          <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
        </svg>
        <span class="project-name">
          {{ projectsStore.currentProject?.name || t('project.noProject') }}
        </span>
        <span class="project-chevron">&#9660;</span>
      </button>
      <div v-if="projectsStore.currentProject" class="project-info">
        <span class="file-count">{{ projectsStore.currentProject.audio_file_count || '?' }} {{ t('stats.files') }}</span>
      </div>
    </div>

    <!-- Analysis Group -->
    <div class="nav-group">
      <div class="nav-group-title">{{ t('nav.analysisGroup') }}</div>
      <button
        v-for="item in analysisNav"
        :key="item.id"
        class="nav-btn clip-sm"
        :class="{ active: activePanel === item.id }"
        @click="openPanel(item.id)"
      >
        <svg viewBox="0 0 24 24">
          <path :d="item.icon" />
        </svg>
        {{ item.label }}
        <span v-if="item.badge" class="badge clip-sm">{{ item.badge }}</span>
      </button>
    </div>

    <!-- Configuration Group -->
    <div class="nav-group">
      <div class="nav-group-title">{{ t('nav.configGroup') }}</div>
      <button
        v-for="item in configNav"
        :key="item.id"
        class="nav-btn clip-sm"
        :class="{ active: activePanel === item.id }"
        @click="openPanel(item.id)"
      >
        <svg viewBox="0 0 24 24">
          <path :d="item.icon" />
        </svg>
        {{ item.label }}
      </button>
    </div>

    <!-- Tools Group -->
    <div class="nav-group">
      <div class="nav-group-title">{{ t('nav.toolsGroup') }}</div>
      <button
        v-for="item in toolsNav"
        :key="item.id"
        class="nav-btn clip-sm"
        :class="{ active: activePanel === item.id }"
        @click="openPanel(item.id)"
      >
        <svg viewBox="0 0 24 24">
          <path :d="item.icon" />
        </svg>
        {{ item.label }}
      </button>
    </div>
  </nav>
</template>

<style scoped>
.left-rail {
  display: flex;
  flex-direction: column;
  padding: 12px 10px;
  background: rgba(0, 0, 0, 0.7);
  border-right: 1px solid var(--border);
  backdrop-filter: blur(12px);
  overflow-y: auto;
}

.nav-group {
  margin-bottom: 16px;
}

.nav-group-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 2.5px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--border);
  margin-bottom: 8px;
}

.nav-btn {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
  background: transparent;
  border: 1px solid transparent;
  color: var(--text-dim);
  font-size: 14px;
  text-align: left;
  cursor: pointer;
  transition: all 0.2s;
}

.nav-btn:hover {
  background: var(--glass);
  border-color: var(--border);
  color: var(--text);
}

.nav-btn.active {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--yellow);
  color: var(--yellow);
}

.nav-btn svg {
  width: 18px;
  height: 18px;
  stroke: currentColor;
  stroke-width: 2.2;
  fill: none;
}

.badge {
  margin-left: auto;
  padding: 2px 6px;
  background: var(--yellow);
  color: #000;
  font-size: 9px;
  font-weight: 700;
}

/* Project Section Styles */
.project-section {
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border);
}

.project-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 10px;
  background: var(--glass);
  border: 1px solid var(--border);
  border-radius: 6px;
  cursor: pointer;
  transition: border-color 0.2s;
}

.project-btn:hover {
  border-color: var(--accent, #facc15);
}

.project-btn svg {
  width: 16px;
  height: 16px;
  stroke: var(--accent, #facc15);
  stroke-width: 2;
  fill: none;
}

.project-name {
  flex: 1;
  text-align: left;
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-chevron {
  font-size: 12px;
  color: var(--text-dim);
}

.project-info {
  margin-top: 6px;
  padding: 0 10px;
}

.file-count {
  font-size: 12px;
  color: var(--text-dim);
}
</style>
