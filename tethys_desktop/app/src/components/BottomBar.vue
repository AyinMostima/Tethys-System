<script setup lang="ts">
import { ref, computed } from "vue";
import { useSitesStore } from "@/stores/sites";
import { useJobsStore } from "@/stores/jobs";

const sitesStore = useSitesStore();
const jobsStore = useJobsStore();

const isCancelling = ref(false);

async function cancelRunning() {
  if (isCancelling.value) return;
  isCancelling.value = true;
  try {
    await jobsStore.cancelCurrentJob();
  } finally {
    isCancelling.value = false;
  }
}

const progressPercent = computed(() => {
  if (!jobsStore.currentJob) return 0;
  return Math.round(
    (jobsStore.currentJob.currentFile / jobsStore.currentJob.totalFiles) * 100
  );
});
</script>

<template>
  <footer class="bottom-bar">
    <!-- Location Card -->
    <div class="location-card clip-md">
      <div class="location-icon clip-sm">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
        >
          <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
          <circle cx="12" cy="10" r="3" />
        </svg>
      </div>
      <div>
        <div class="location-name">
          {{ sitesStore.selectedSite?.name || "No Site Selected" }}
        </div>
        <div class="location-coords">
          {{
            sitesStore.selectedSite
              ? `${sitesStore.selectedSite.latitude.toFixed(
                  4
                )} N, ${sitesStore.selectedSite.longitude.toFixed(4)} E`
              : "--"
          }}
        </div>
      </div>
    </div>

    <!-- Progress Section -->
    <div class="progress-section">
      <div class="progress-info">
        <div class="progress-lbl">Batch Progress</div>
        <div class="progress-val" :class="{ active: jobsStore.isAnalysisRunning }">
          <template v-if="jobsStore.isAnalysisRunning">
            <span class="running-indicator"></span>
            {{ jobsStore.currentJob
              ? `${jobsStore.currentJob.currentFile} / ${jobsStore.currentJob.totalFiles}`
              : 'Starting...' }}
          </template>
          <template v-else>
            {{ jobsStore.currentJob?.status === 'completed' ? 'Completed' : 'Idle' }}
          </template>
        </div>
      </div>
      <div class="progress-track clip-sm">
        <div
          class="progress-fill"
          :class="{ animating: jobsStore.isAnalysisRunning }"
          :style="{ width: `${progressPercent}%` }"
        ></div>
      </div>
    </div>

    <!-- Status Text - Always visible -->
    <div class="status-section clip-md">
      <div class="status-header">
        <div class="status-dot" :class="{ active: jobsStore.isAnalysisRunning }"></div>
        <span class="status-lbl">Status</span>
      </div>
      <div class="status-text">{{ jobsStore.currentStatus || 'Ready' }}</div>
      <!-- Current file being processed -->
      <div v-if="jobsStore.isAnalysisRunning && jobsStore.currentJob?.currentFilename" class="current-file">
        {{ jobsStore.currentJob.currentFilename }}
      </div>
    </div>

    <!-- Stop Button - Only visible when running -->
    <button
      v-if="jobsStore.isAnalysisRunning"
      class="stop-btn clip-md"
      @click="cancelRunning"
      :disabled="isCancelling"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <rect x="6" y="6" width="12" height="12" rx="2" />
      </svg>
      <span>{{ isCancelling ? 'Stopping...' : 'Stop' }}</span>
    </button>
  </footer>
</template>

<style scoped>
.bottom-bar {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  padding: 0 20px;
  gap: 20px;
  background: rgba(0, 0, 0, 0.9);
  border-top: 1px solid var(--border);
  backdrop-filter: blur(16px);
}

.location-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  background: var(--glass);
  border: 1px solid var(--border);
}

.location-icon {
  width: 28px;
  height: 28px;
  background: var(--yellow-dim);
  border: 1px solid var(--yellow);
  display: flex;
  align-items: center;
  justify-content: center;
}

.location-icon svg {
  width: 14px;
  height: 14px;
  stroke: var(--yellow);
}

.location-name {
  font-size: 12px;
  font-weight: 700;
}

.location-coords {
  font-family: "Roboto Mono", monospace;
  font-size: 9px;
  color: var(--text-dim);
}

.progress-section {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 12px;
}

.progress-info {
  min-width: 100px;
}

.progress-lbl {
  font-size: 9px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.progress-val {
  font-family: "Roboto Mono", monospace;
  font-size: 12px;
  font-weight: 700;
  color: var(--yellow);
}

.live-feed {
  min-width: 280px;
  padding: 6px 12px;
  background: rgba(239, 68, 68, 0.1);
  border-left: 2px solid var(--red);
}

.live-header {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 2px;
}

.live-dot {
  width: 5px;
  height: 5px;
  background: var(--red);
  border-radius: 50%;
  animation: pulse 1s infinite;
}

.live-lbl {
  font-size: 8px;
  font-weight: 700;
  color: var(--red);
  text-transform: uppercase;
}

.live-text {
  font-family: "Roboto Mono", monospace;
  font-size: 10px;
  color: var(--text-dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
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

.status-section {
  min-width: 200px;
  padding: 8px 12px;
  background: var(--glass);
  border: 1px solid var(--border);
}

.status-header {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 3px;
}

.status-dot {
  width: 6px;
  height: 6px;
  background: var(--text-dim);
  border-radius: 50%;
  transition: background 0.3s;
}

.status-dot.active {
  background: var(--yellow);
  animation: pulse 1s infinite;
}

.status-lbl {
  font-size: 9px;
  font-weight: 700;
  color: var(--text-dim);
  text-transform: uppercase;
}

.status-text {
  font-family: "Roboto Mono", monospace;
  font-size: 11px;
  color: var(--text);
  max-width: 300px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.running-indicator {
  display: inline-block;
  width: 6px;
  height: 6px;
  background: var(--yellow);
  border-radius: 50%;
  margin-right: 6px;
  animation: pulse 1s infinite;
}

.progress-val.active {
  color: var(--yellow);
}

.progress-fill.animating {
  transition: width 0.5s ease-out;
}

.current-file {
  font-family: "Roboto Mono", monospace;
  font-size: 9px;
  color: var(--text-dim);
  margin-top: 2px;
  max-width: 200px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.stop-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: rgba(239, 68, 68, 0.15);
  border: 1px solid var(--red);
  color: var(--red);
  cursor: pointer;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  transition: all 0.2s;
}

.stop-btn:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.25);
}

.stop-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.stop-btn svg {
  width: 14px;
  height: 14px;
  stroke: currentColor;
}
</style>
