<script setup lang="ts">
import { ref, computed, watch, nextTick } from "vue";
import { useJobsStore } from "@/stores/jobs";

const jobsStore = useJobsStore();
const logContainer = ref<HTMLElement | null>(null);
const autoCleanup = ref(false); // Checkbox for auto-hiding
const isCancelling = ref(false);

// Computed
const isVisible = computed(() => {
  // Show if running, or if we have logs/status from a recent run
  // But maybe user wants to hide it.
  // Let's assume parent controls visibility via v-if or we have a local toggle.
  // For now, always show content, let parent decide placement.
  return jobsStore.isRunning || jobsStore.executionLog.length > 0;
});

const progressPercent = computed(() => {
  if (!jobsStore.currentJob) return 0;
  if (jobsStore.currentJob.totalFiles === 0) return 0;
  return Math.min(
    100,
    Math.round(
      (jobsStore.currentJob.currentFile / jobsStore.currentJob.totalFiles) * 100
    )
  );
});

// Auto-scroll logs
watch(
  () => jobsStore.executionLog.length,
  async () => {
    await nextTick();
    if (logContainer.value) {
      logContainer.value.scrollTop = logContainer.value.scrollHeight;
    }
  }
);

// Auto-cleanup logic
watch(
  () => jobsStore.isRunning,
  (running) => {
    if (!running && autoCleanup.value && jobsStore.currentStatus.includes('completed')) {
      // Wait a bit then clear? Or just let user see it? 
      // User requirement: "can configure automatic cleaning"
      // Maybe clear log after 5 seconds?
      setTimeout(() => {
        if (!jobsStore.isRunning) {
            jobsStore.clearLog();
        }
      }, 5000);
    }
  }
);

function clearLogs() {
  jobsStore.clearLog();
}

// Log line severity classification
function logClass(msg: string): string {
  const lower = msg.toLowerCase()
  if (lower.includes('error') || lower.includes('failed') || lower.includes('exception')) return 'log-error'
  if (lower.includes('warn') || lower.includes('warning')) return 'log-warn'
  if (lower.includes('completed') || lower.includes('saved') || lower.includes('[ok]') || lower.includes('success')) return 'log-success'
  if (lower.includes('[sensitivity]') || lower.includes('[info]')) return 'log-info'
  return ''
}

async function cancelJob() {
  if (isCancelling.value) return;
  isCancelling.value = true;
  try {
    await jobsStore.cancelCurrentJob();
  } finally {
    isCancelling.value = false;
  }
}
</script>

<template>
  <div class="progress-panel clip-md" v-if="isVisible">
    <div class="panel-header">
      <div class="title-row">
        <span class="panel-title">Analysis Execution</span>
        <div class="actions">
            <label class="auto-cleanup" title="Clear logs automatically after success">
                <input type="checkbox" v-model="autoCleanup" />
                <span>Auto-clean</span>
            </label>
            <button class="icon-btn" @click="clearLogs" title="Clear logs">
                <svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
            </button>
        </div>
      </div>
    </div>

    <div class="panel-body">
      <!-- Status Bar -->
      <div class="status-bar">
        <div class="status-text">
          <span class="status-label">Status</span>
          <span class="status-val" :class="{ 'text-green': !jobsStore.isRunning, 'text-yellow': jobsStore.isRunning }">
            <span v-if="jobsStore.isRunning" class="pulse-dot"></span>
            {{ jobsStore.currentStatus }}
          </span>
        </div>
        <div class="progress-track" v-if="jobsStore.isRunning">
            <div class="progress-fill" :style="{ width: progressPercent + '%' }"></div>
        </div>
      </div>

      <!-- Log Output -->
      <div class="log-console" ref="logContainer">
        <div v-if="jobsStore.executionLog.length === 0" class="empty-log">
            Waiting for tasks...
        </div>
        <div 
            v-for="(log, i) in jobsStore.executionLog" 
            :key="i" 
            class="log-line"
            :class="logClass(log.message)"
        >
            <span class="log-time">[{{ log.time }}]</span>
            <span class="log-msg">{{ log.message }}</span>
        </div>
      </div>
      
      <!-- Footer Actions -->
      <div class="panel-footer" v-if="jobsStore.isRunning">
          <button class="cancel-btn" @click="cancelJob" :disabled="isCancelling">
            {{ isCancelling ? 'STOPPING...' : 'STOP EXECUTION' }}
          </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.progress-panel {
  background: var(--glass);
  border: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  margin-bottom: 16px;
  overflow: hidden;
}

.panel-header {
  padding: 8px 12px;
  background: rgba(0, 0, 0, 0.2);
  border-bottom: 1px solid var(--border);
}

.title-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.panel-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.actions {
    display: flex;
    align-items: center;
    gap: 12px;
}

.auto-cleanup {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 10px;
    color: var(--text-dim);
    cursor: pointer;
}

.icon-btn {
    background: transparent;
    border: none;
    color: var(--text-dim);
    cursor: pointer;
    padding: 0;
    display: flex;
}
.icon-btn:hover { color: var(--text); }
.icon-btn svg { width: 14px; height: 14px; stroke: currentColor; stroke-width: 2; fill: none; }

.panel-body {
  padding: 12px;
}

.status-bar {
    margin-bottom: 12px;
}

.status-text {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    margin-bottom: 6px;
}

.status-label { color: var(--text-dim); }
.status-val { font-weight: 600; font-family: 'Roboto Mono', monospace; }
.text-green { color: var(--green); }
.text-yellow { color: var(--yellow); }

.progress-track {
    height: 8px;
    background: rgba(255,255,255,0.08);
    border-radius: 4px;
    overflow: hidden;
}

.progress-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--yellow), #22c55e);
    border-radius: 4px;
    transition: width 0.4s ease;
    box-shadow: 0 0 8px rgba(250, 204, 21, 0.3);
}

.log-console {
    height: 150px;
    background: rgba(0, 0, 0, 0.5);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 8px;
    overflow-y: auto;
    font-family: 'Roboto Mono', monospace;
    font-size: 11px;
}

.empty-log {
    color: var(--text-dim);
    font-style: italic;
    text-align: center;
    padding-top: 60px;
}

.log-line {
    margin-bottom: 2px;
    word-break: break-all;
    line-height: 1.4;
}

.log-time {
    color: var(--blue);
    margin-right: 8px;
    opacity: 0.7;
}

.log-msg {
    color: var(--text-dim);
}

/* Log severity coloring */
.log-line.log-error .log-msg { color: #fca5a5; }
.log-line.log-warn .log-msg { color: #fde68a; }
.log-line.log-success .log-msg { color: #86efac; }
.log-line.log-info .log-msg { color: #93c5fd; }

/* Pulsing activity dot */
.pulse-dot {
    display: inline-block;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: currentColor;
    margin-right: 6px;
    vertical-align: middle;
    animation: pulse-dot-anim 1.2s infinite;
}

@keyframes pulse-dot-anim {
    0%, 100% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.4; transform: scale(0.7); }
}

.panel-footer {
    margin-top: 12px;
    display: flex;
    justify-content: flex-end;
}

.cancel-btn {
    background: rgba(239, 68, 68, 0.1);
    border: 1px solid var(--red);
    color: var(--red);
    font-size: 10px;
    font-weight: 700;
    padding: 6px 12px;
    border-radius: 4px;
    cursor: pointer;
    transition: all 0.2s;
}

.cancel-btn:hover {
    background: var(--red);
    color: #fff;
}
</style>
