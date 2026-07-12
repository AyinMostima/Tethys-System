<script setup lang="ts">
import { computed } from "vue";
import { useProjectsStore } from "@/stores/projects";
import { useJobsStore } from "@/stores/jobs";
import { useSystemStore } from "@/stores/system";
import { useSitesStore } from "@/stores/sites";
import { useI18n } from "vue-i18n";
import LanguageSwitcher from "@/components/LanguageSwitcher.vue";

const { t } = useI18n();
const projectsStore = useProjectsStore();
const jobsStore = useJobsStore();
const systemStore = useSystemStore();
const sitesStore = useSitesStore();

// Dynamic computed stats
const totalFiles = computed(() => {
  // Sum files from all sites or from current project
  if (sitesStore.sites.length > 0) {
    return sitesStore.sites.reduce((sum, s) => sum + (s.file_count || 0), 0);
  }
  return projectsStore.currentProject?.audio_file_count || 0;
});

const sitesCount = computed(() => sitesStore.sites.length);

const runningJobs = computed(() => 
  jobsStore.jobs.filter(j => j.status === 'running').length
);

const completedJobs = computed(() => 
  jobsStore.jobs.filter(j => j.status === 'completed').length
);

const pendingJobs = computed(() => 
  jobsStore.jobs.filter(j => j.status === 'pending').length
);

// Refresh all sites file counts
async function handleRefresh() {
  const count = await sitesStore.scanAllSites();
  console.log(`Refreshed file counts for ${count} sites`);
}
</script>

<template>
  <header class="top-bar">
    <!-- Logo -->
    <div class="logo">
      <div class="logo-icon clip-md">T</div>
      <div>
        <div class="logo-title">Tethys <span>OS</span></div>
        <div class="logo-sub">{{ t('app.subtitle') }}</div>
      </div>
    </div>

    <!-- Project Stats - Enhanced dynamic display -->
    <div class="top-stats">
      <div class="stat">
        <div class="stat-val">{{ sitesCount }}</div>
        <div class="stat-lbl">SITES</div>
      </div>
      <div class="stat">
        <div class="stat-val">{{ totalFiles }}</div>
        <div class="stat-lbl">{{ t('stats.files') }}</div>
      </div>
      <div class="stat">
        <div class="stat-val" :class="{ 'text-green': runningJobs > 0 }">
          {{ runningJobs }} / {{ jobsStore.jobs.length }}
        </div>
        <div class="stat-lbl">RUNNING</div>
      </div>
      <div class="stat">
        <div class="stat-val text-green">{{ completedJobs }}</div>
        <div class="stat-lbl">DONE</div>
      </div>
      <div class="stat" v-if="pendingJobs > 0">
        <div class="stat-val text-yellow">{{ pendingJobs }}</div>
        <div class="stat-lbl">PENDING</div>
      </div>
      <div class="stat" v-if="projectsStore.hasProject">
        <div class="stat-val status" :class="projectsStore.currentProject?.has_results ? 'ready' : 'pending'">
          {{ projectsStore.currentProject?.has_results ? t('status.ready') : t('status.pending') }}
        </div>
        <div class="stat-lbl">{{ t('stats.status') }}</div>
      </div>
      <!-- Refresh Button -->
      <button 
        class="refresh-btn" 
        @click="handleRefresh" 
        :disabled="sitesStore.isRefreshing"
        :title="t('actions.refreshCounts') || 'Refresh file counts'"
      >
        <svg 
          :class="{ spinning: sitesStore.isRefreshing }"
          width="14" 
          height="14" 
          viewBox="0 0 24 24" 
          fill="none" 
          stroke="currentColor" 
          stroke-width="2"
        >
          <path d="M23 4v6h-6M1 20v-6h6"/>
          <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>
        </svg>
      </button>
    </div>

    <!-- Status and Language -->
    <div class="top-status">
      <div class="status-item">
        <div
          class="status-dot"
          :class="{ offline: !systemStore.isOnline }"
        ></div>
        NET: {{ systemStore.isOnline ? t('status.online') : t('status.offline') }}
      </div>
      <div class="status-item">
        <svg
          width="10"
          height="10"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
        >
          <ellipse cx="12" cy="5" rx="9" ry="3" />
          <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
        </svg>
        DB: {{ systemStore.dbStatus }}
      </div>
      <LanguageSwitcher />
    </div>
  </header>
</template>

<style scoped>
.top-bar {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  background: rgba(0, 0, 0, 0.85);
  border-bottom: 1px solid var(--border);
  backdrop-filter: blur(16px);
  z-index: 100;
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
}

.logo-icon {
  width: 32px;
  height: 32px;
  background: var(--yellow);
  color: #000;
  font-weight: 900;
  font-size: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.logo-title {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 2px;
}

.logo-title span {
  color: var(--yellow);
}

.logo-sub {
  font-family: "Roboto Mono", monospace;
  font-size: 9px;
  color: var(--text-dim);
  letter-spacing: 1px;
}

.top-stats {
  display: flex;
  gap: 28px;
}

.stat {
  text-align: center;
}

.stat-val {
  font-family: "Roboto Mono", monospace;
  font-size: 18px;
  font-weight: 700;
  color: var(--yellow);
}

.stat-val.status {
  font-size: 12px;
}

.stat-val.ready {
  color: var(--green);
}

.stat-val.pending {
  color: var(--text-dim);
}

.text-green { color: var(--green) !important; }
.text-yellow { color: var(--yellow) !important; }

.stat-lbl {
  font-size: 9px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.top-status {
  display: flex;
  gap: 16px;
}

.status-item {
  display: flex;
  align-items: center;
  gap: 5px;
  font-family: "Roboto Mono", monospace;
  font-size: 9px;
  color: var(--text-dim);
}

.status-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--green);
  animation: pulse 2s infinite;
}

.status-dot.offline {
  background: var(--red);
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.4;
  }
}

/* Refresh button styles */
.refresh-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text-dim);
  cursor: pointer;
  transition: all 0.2s;
  margin-left: 8px;
}

.refresh-btn:hover:not(:disabled) {
  background: var(--glass);
  color: var(--yellow);
  border-color: var(--yellow);
}

.refresh-btn:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.refresh-btn svg.spinning {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
