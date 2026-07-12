<script setup lang="ts">
import { computed, watch, onMounted } from "vue";
import { useJobsStore } from "@/stores/jobs";
import { useSitesStore } from "@/stores/sites";
import { useProjectsStore } from "@/stores/projects";
import SourceManager from "@/components/SourceManager.vue";
import SiteResultsSelector from "@/components/SiteResultsSelector.vue";
import ProgressPanel from "@/components/ProgressPanel.vue";

const jobsStore = useJobsStore();
const sitesStore = useSitesStore();
const projectsStore = useProjectsStore();

// Enhanced computed stats
const sitesWithData = computed(() => 
  sitesStore.sites.filter(s => s.status === 'ready').length
);

const runningJobs = computed(() => 
  jobsStore.jobs.filter(j => j.status === 'running').length
);

const completedJobs = computed(() =>
  jobsStore.jobs.filter(j => j.status === 'completed').length
);

const failedJobs = computed(() =>
  jobsStore.jobs.filter(j => j.status === 'failed').length
);

const successRate = computed(() => {
  const total = completedJobs.value + failedJobs.value;
  if (total === 0) return 100;
  return Math.round((completedJobs.value / total) * 100);
});

// Enhanced job details
const currentJobProgress = computed(() => {
  const job = jobsStore.currentJob;
  if (!job) return null;
  return {
    currentFile: job.currentFile || 0,
    totalFiles: job.totalFiles || 0,
    percentage: job.totalFiles > 0 ? Math.round((job.currentFile / job.totalFiles) * 100) : 0,
    currentFilename: job.currentFilename || '',
    status: job.status,
    startedAt: job.startedAt,
    elapsedTime: job.startedAt ? formatElapsed(new Date(job.startedAt)) : '--'
  };
});

// Format elapsed time
function formatElapsed(startTime: Date): string {
  const now = new Date();
  const diffMs = now.getTime() - startTime.getTime();
  const diffSec = Math.floor(diffMs / 1000);
  const mins = Math.floor(diffSec / 60);
  const secs = diffSec % 60;
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

// Processing speed (files per minute)
const processingSpeed = computed(() => {
  const progress = currentJobProgress.value;
  if (!progress || !progress.startedAt || progress.currentFile === 0) return '--';
  const startTime = new Date(progress.startedAt);
  const elapsedMin = (Date.now() - startTime.getTime()) / 60000;
  if (elapsedMin < 0.1) return '--';
  return (progress.currentFile / elapsedMin).toFixed(1);
});

// Estimated time remaining
const estimatedRemaining = computed(() => {
  const progress = currentJobProgress.value;
  const speed = parseFloat(processingSpeed.value);
  if (!progress || isNaN(speed) || speed === 0) return '--';
  const remaining = progress.totalFiles - progress.currentFile;
  const mins = remaining / speed;
  if (mins < 1) return '< 1 min';
  return `~${Math.ceil(mins)} min`;
});

// Watch for project changes and reload data
watch(() => projectsStore.currentProjectId, async (newProjectId, oldProjectId) => {
  if (newProjectId && newProjectId !== oldProjectId) {
    console.log('[DashboardView] Project changed, reloading data...');
    // Sites are already loaded by switchProject, but reload job results
    if (projectsStore.currentProjectId) {
      await jobsStore.loadProjectResults(projectsStore.currentProjectId);
    }
  }
}, { immediate: false });

// Load initial data on mount
onMounted(async () => {
  if (projectsStore.currentProjectId) {
    await sitesStore.loadSitesForProject(projectsStore.currentProjectId);
    await jobsStore.loadProjectResults(projectsStore.currentProjectId);
  }
});

</script>

<template>
  <div class="dashboard-view">
    <div class="dashboard-grid">
      <!-- Stats Cards -->
      <div class="stats-row">
        <!-- Files / Storage -->
        <div class="stat-card clip-md">
          <div class="stat-icon">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <path
                d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"
              />
              <polyline points="14 2 14 8 20 8" />
            </svg>
          </div>
          <div class="stat-content">
            <div class="stat-value">
              {{ sitesStore.totalFiles.toLocaleString() }}
            </div>
            <div class="stat-label">
                {{ ((sitesStore.totalFiles * 25) / 1024).toFixed(1) }} GB
            </div>
          </div>
        </div>

        <!-- Active Sites / Ready Status -->
        <div class="stat-card clip-md">
          <div class="stat-icon blue">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6" />
            </svg>
          </div>
          <div class="stat-content">
            <div class="stat-value">{{ sitesWithData }} / {{ sitesStore.sites.length }}</div>
            <div class="stat-label">Ready / Total Sites</div>
          </div>
        </div>

        <!-- Missing Data / Attention Needed -->
        <div class="stat-card clip-md">
          <div class="stat-icon yellow" :class="{ 'pulse': (sitesStore.sites.length - sitesWithData) > 0 }">
             <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
              <line x1="12" y1="9" x2="12" y2="13"/>
              <line x1="12" y1="17" x2="12.01" y2="17"/>
            </svg>
          </div>
          <div class="stat-content">
            <div class="stat-value">
              {{ sitesStore.sites.length - sitesWithData }}
            </div>
            <div class="stat-label">
                Warning: No Data
            </div>
          </div>
        </div>

        <!-- Jobs / Success Rate -->
        <div class="stat-card clip-md">
          <div class="stat-icon green">
             <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
            </svg>
          </div>
          <div class="stat-content">
            <div class="stat-value">
              {{ completedJobs }} <span class="success-rate">({{ successRate }}%)</span>
            </div>
            <div class="stat-label">
                Jobs Done ({{ runningJobs }} run)
            </div>
          </div>
        </div>

        <!-- System Status -->
        <div class="stat-card clip-md">
          <div class="stat-icon red">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="10" />
              <polyline points="12 6 12 12 16 14" />
            </svg>
          </div>
          <div class="stat-content">
            <div class="stat-value text-sm">
                {{ jobsStore.isRunning ? 'RUNNING' : 'IDLE' }}
            </div>
            <div class="stat-label">System State</div>
          </div>
        </div>
      </div>

      <!-- Enhanced Job Info Panel (visible when running) -->
      <div v-if="jobsStore.isRunning" class="job-info-panel full-width clip-md">
        <div class="panel-header">
          <span class="panel-title">Current Analysis</span>
          <span class="status-badge running">RUNNING</span>
        </div>
        <div class="job-info-grid">
          <div class="info-item">
            <span class="info-label">Progress</span>
            <span class="info-value mono">{{ currentJobProgress?.currentFile || 0 }} / {{ currentJobProgress?.totalFiles || 0 }} files</span>
          </div>
          <div class="info-item">
            <span class="info-label">Percentage</span>
            <span class="info-value mono text-yellow">{{ currentJobProgress?.percentage || 0 }}%</span>
          </div>
          <div class="info-item">
            <span class="info-label">Elapsed</span>
            <span class="info-value mono">{{ currentJobProgress?.elapsedTime || '--' }}</span>
          </div>
          <div class="info-item">
            <span class="info-label">Speed</span>
            <span class="info-value mono">{{ processingSpeed }} files/min</span>
          </div>
          <div class="info-item">
            <span class="info-label">ETA</span>
            <span class="info-value mono text-green">{{ estimatedRemaining }}</span>
          </div>
          <div class="info-item" v-if="currentJobProgress?.currentFilename">
            <span class="info-label">Current File</span>
            <span class="info-value mono file-name">{{ currentJobProgress.currentFilename }}</span>
          </div>
        </div>
        <!-- Progress bar -->
        <div class="job-progress-bar">
          <div class="progress-fill" :style="{ width: (currentJobProgress?.percentage || 0) + '%' }"></div>
        </div>
      </div>

      <!-- Real-time Progress Panel -->
      <div class="progress-section full-width">
        <ProgressPanel />
      </div>

      <!-- Audio Sources Management -->
      <div class="source-panel full-width">
        <SourceManager />
      </div>

      <!-- Results Panel with Site Selector -->
      <div class="results-panel clip-md">
        <div class="panel-header">
          <span class="panel-title">Analysis Results</span>
          <SiteResultsSelector />
        </div>
        <div class="chart-area">
          <!-- Show results if available -->
          <div v-if="jobsStore.resultsData.length > 0" class="results-summary">
            <div class="summary-stat">
              <span class="stat-num">{{ jobsStore.resultsData.length }}</span>
              <span class="stat-label">Files Analyzed</span>
            </div>
            <div class="summary-stat">
              <span class="stat-num">{{ jobsStore.resultsColumns.length }}</span>
              <span class="stat-label">Metrics</span>
            </div>
            <div class="chart-bars">
              <div 
                v-for="(row, i) in jobsStore.resultsData.slice(0, 30)" 
                :key="i"
                class="chart-bar"
                :style="{ height: `${Math.min(100, Math.max(10, (row.NDSI || row.ndsi || 0.5) * 100))}%` }"
                :title="row.filename || row.file || ''"
              />
            </div>
          </div>
          <!-- Empty state -->
          <div v-else class="placeholder-text">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              width="48"
              height="48"
            >
              <line x1="12" y1="20" x2="12" y2="10" />
              <line x1="18" y1="20" x2="18" y2="4" />
              <line x1="6" y1="20" x2="6" y2="16" />
            </svg>
            <span>Analysis Results Chart</span>
            <span class="hint">Select sites above and click Load to view results</span>
          </div>
        </div>
      </div>

      <!-- Sites List -->
      <div class="sites-panel clip-md">
        <div class="panel-header">
          <span class="panel-title">Sites</span>
        </div>
        <div class="sites-list">
          <!-- Empty state when no sites -->
          <div v-if="sitesStore.sites.length === 0" class="empty-state">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="32" height="32">
              <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6" />
            </svg>
            <span>No sites configured</span>
            <span class="hint">Add a site from the World Map</span>
          </div>
          <!-- Sites list -->
          <div
            v-for="site in sitesStore.sites"
            :key="site.id"
            class="site-item clip-sm"
            :class="{ selected: sitesStore.selectedSiteId === site.id }"
            @click="sitesStore.selectSite(site.id)"
          >
            <div class="site-name">{{ site.name }}</div>
            <div class="site-meta">
              <span class="site-files">{{ site.file_count }} files</span>
              <span class="site-status" :class="site.status">{{
                site.status
              }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dashboard-view {
  width: 100%;
  height: 100%;
  padding: 16px;
  overflow-y: auto;
}

.dashboard-grid {
  display: grid;
  gap: 16px;
}

.full-width {
  grid-column: 1 / -1;
}

.source-panel {
  margin-bottom: 8px;
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  background: var(--glass);
  border: 1px solid var(--border);
}

.stat-icon {
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--yellow-dim);
  border: 1px solid var(--yellow);
}

.stat-icon svg {
  width: 20px;
  height: 20px;
  stroke: var(--yellow);
}

.stat-icon.blue {
  background: rgba(34, 211, 238, 0.15);
  border-color: var(--blue);
}

.stat-icon.blue svg {
  stroke: var(--blue);
}

.stat-icon.green {
  background: rgba(34, 197, 94, 0.15);
  border-color: var(--green);
}

.stat-icon.green svg {
  stroke: var(--green);
}

.stat-icon.red {
  background: rgba(239, 68, 68, 0.15);
  border-color: var(--red);
}

.stat-icon.red svg {
  stroke: var(--red);
}

.stat-icon.yellow {
  background: rgba(250, 204, 21, 0.15);
  border-color: var(--yellow);
}

.stat-icon.yellow svg {
  stroke: var(--yellow);
}

.stat-icon.pulse {
  animation: pulse-border 2s infinite;
}

@keyframes pulse-border {
  0% { box-shadow: 0 0 0 0 rgba(250, 204, 21, 0.4); }
  70% { box-shadow: 0 0 0 6px rgba(250, 204, 21, 0); }
  100% { box-shadow: 0 0 0 0 rgba(250, 204, 21, 0); }
}

.stat-value {
  font-family: "Roboto Mono", monospace;
  font-size: 24px;
  font-weight: 700;
  color: var(--text);
}

.stat-label {
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.chart-placeholder {
  height: 300px;
  background: var(--glass);
  border: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: center;
}

.placeholder-text {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: var(--text-dim);
}

.placeholder-text svg {
  opacity: 0.3;
}

.placeholder-text span {
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 1px;
}

.placeholder-text .hint {
  font-size: 10px;
  opacity: 0.5;
}

.sites-panel {
  background: var(--glass);
  border: 1px solid var(--border);
}

.sites-panel .panel-header {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.03);
}

.sites-panel .panel-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.sites-list {
  padding: 8px;
  max-height: 200px;
  overflow-y: auto;
}

.site-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 12px;
  margin-bottom: 4px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid transparent;
  cursor: pointer;
  transition: all 0.2s;
}

.site-item:hover {
  background: var(--yellow-dim);
  border-color: rgba(250, 204, 21, 0.3);
}

.site-item.selected {
  background: var(--yellow-dim);
  border-color: var(--yellow);
}

.site-name {
  font-weight: 600;
}

.site-meta {
  display: flex;
  gap: 12px;
  font-size: 10px;
}

.site-files {
  color: var(--text-dim);
  font-family: "Roboto Mono", monospace;
}

.site-status {
  text-transform: uppercase;
  font-weight: 700;
}

.site-status.ready {
  color: var(--green);
}

.site-status.processing {
  color: var(--blue);
}

.site-status.pending {
  color: var(--yellow);
}

.site-status.error {
  color: var(--red);
}

/* Empty states */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 32px 16px;
  color: var(--text-dim);
  text-align: center;
}

.empty-state svg {
  stroke: var(--text-dim);
  opacity: 0.5;
}

.empty-state span:first-of-type {
  font-size: 12px;
  font-weight: 600;
}

.empty-state .hint {
  font-size: 10px;
  opacity: 0.7;
}

/* Results Panel */
.results-panel {
  background: var(--glass);
  border: 1px solid var(--border);
}

.results-panel .panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.03);
}

.results-panel .panel-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.chart-area {
  min-height: 200px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.results-summary {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.results-summary .summary-stat {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.results-summary .stat-num {
  font-family: 'Roboto Mono', monospace;
  font-size: 24px;
  font-weight: 700;
  color: var(--yellow);
}

.results-summary .stat-label {
  font-size: 11px;
  color: var(--text-dim);
  text-transform: uppercase;
}

.chart-bars {
  display: flex;
  align-items: flex-end;
  gap: 2px;
  height: 100px;
  width: 100%;
  padding: 8px 0;
  border-top: 1px solid var(--border);
}

.chart-bar {
  flex: 1;
  background: linear-gradient(to top, var(--yellow), rgba(250, 204, 21, 0.3));
  border-radius: 2px 2px 0 0;
  min-width: 4px;
  transition: all 0.2s;
}

.chart-bar:hover {
  background: var(--yellow);
}

/* Enhanced Job Info Panel */
.job-info-panel {
  background: var(--glass);
  border: 1px solid var(--yellow);
  padding: 16px;
  animation: fadeIn 0.3s ease;
  box-shadow: 0 0 16px rgba(250, 204, 21, 0.12);
  transition: box-shadow 0.3s ease;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(-10px); }
  to { opacity: 1; transform: translateY(0); }
}

.job-info-panel .panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.status-badge {
  font-size: 10px;
  font-weight: 700;
  padding: 4px 8px;
  border-radius: 4px;
  text-transform: uppercase;
}

.status-badge.running {
  background: rgba(250, 204, 21, 0.2);
  color: var(--yellow);
  border: 1px solid var(--yellow);
  animation: pulse 1.5s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.6; }
}

.job-info-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.info-label {
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.info-value {
  font-size: 14px;
  font-weight: 600;
}

.info-value.file-name {
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 300px;
}

.job-progress-bar {
  height: 8px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 4px;
  overflow: hidden;
}

.job-progress-bar .progress-fill {
  height: 100%;
  background: linear-gradient(
    90deg,
    var(--yellow),
    var(--green)
  );
  background-size: 200% 100%;
  transition: width 0.4s ease;
  border-radius: 4px;
  position: relative;
  overflow: hidden;
}

.job-progress-bar .progress-fill::after {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: repeating-linear-gradient(
    -45deg,
    transparent,
    transparent 6px,
    rgba(255, 255, 255, 0.1) 6px,
    rgba(255, 255, 255, 0.1) 12px
  );
  animation: stripe-move 1s linear infinite;
}

@keyframes stripe-move {
  0% { background-position: 0 0; }
  100% { background-position: 24px 0; }
}
</style>
