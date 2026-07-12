<script setup lang="ts">
/**
 * RunHistorySelector - Select and view historical runs
 * 
 * Displays list of past runs for a site with configuration preview
 * and ability to load historical results.
 */
import { ref, computed, onMounted, watch } from 'vue'
import { api } from '@/api/client'

const props = defineProps<{
  siteId?: string
  projectId?: string
}>()

const emit = defineEmits<{
  selectRun: [runId: string, timestamp: string]
  loadResults: [data: any[], runId: string]
}>()

interface RunInfo {
  timestamp: string
  run_id: string
  config_hash?: string
  code_version?: string
  config_file: string
}

const runHistory = ref<RunInfo[]>([])
const isLoading = ref(false)
const selectedRun = ref<string | null>(null)
const error = ref<string | null>(null)

const hasHistory = computed(() => runHistory.value.length > 0)

async function loadRunHistory() {
  if (!props.siteId) return
  
  isLoading.value = true
  error.value = null
  
  try {
    const response = await api.getSiteRunHistory(props.siteId, props.projectId, 20)
    if (response.data) {
      runHistory.value = response.data.runs || []
    } else if (response.error) {
      error.value = response.error
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Failed to load run history'
  } finally {
    isLoading.value = false
  }
}

async function selectRun(run: RunInfo) {
  selectedRun.value = run.run_id
  
  // Load results from this run
  try {
    const response = await api.getRunResults(props.siteId!, run.timestamp, props.projectId)
    if (response.data && response.data.data) {
      emit('loadResults', response.data.data, run.run_id)
    }
  } catch (e) {
    console.error('Failed to load run results:', e)
  }
  
  emit('selectRun', run.run_id, run.timestamp)
}

function formatTimestamp(timestamp: string): string {
  // Format: 20260116_143022 -> 2026-01-16 14:30:22
  const match = timestamp.match(/(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})/)
  if (match) {
    const [, year, month, day, hour, min, sec] = match
    return `${year}-${month}-${day} ${hour}:${min}:${sec}`
  }
  return timestamp
}

function getRelativeTime(timestamp: string): string {
  const match = timestamp.match(/(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})/)
  if (!match) return ''
  
  const [, year, month, day, hour, min] = match
  const runDate = new Date(+year, +month - 1, +day, +hour, +min)
  const now = new Date()
  const diffMs = now.getTime() - runDate.getTime()
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMins / 60)
  const diffDays = Math.floor(diffHours / 24)
  
  if (diffMins < 60) return `${diffMins}m ago`
  if (diffHours < 24) return `${diffHours}h ago`
  return `${diffDays}d ago`
}

watch(() => props.siteId, () => {
  loadRunHistory()
})

onMounted(() => {
  loadRunHistory()
})
</script>

<template>
  <div class="run-history-selector">
    <div class="history-header">
      <h3>Run History</h3>
      <button 
        class="refresh-btn"
        @click="loadRunHistory"
        :disabled="isLoading"
      >
        {{ isLoading ? 'Loading...' : 'Refresh' }}
      </button>
    </div>
    
    <div v-if="error" class="error-state">
      <span>{{ error }}</span>
    </div>
    
    <div v-else-if="!hasHistory && !isLoading" class="empty-state">
      <span>No run history available</span>
      <span class="hint">Run analysis to create history</span>
    </div>
    
    <div v-else class="history-list">
      <div
        v-for="run in runHistory"
        :key="run.run_id"
        class="history-item"
        :class="{ selected: selectedRun === run.run_id }"
        @click="selectRun(run)"
      >
        <div class="run-header">
          <span class="run-id">{{ run.run_id.substring(0, 8) }}</span>
          <span class="run-time">{{ getRelativeTime(run.timestamp) }}</span>
        </div>
        
        <div class="run-details">
          <span class="run-timestamp">{{ formatTimestamp(run.timestamp) }}</span>
          <span v-if="run.config_hash" class="run-hash">{{ run.config_hash.substring(0, 8) }}</span>
        </div>
        
        <div v-if="run.code_version" class="run-version">
          <span class="version-label">v{{ run.code_version }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.run-history-selector {
  background: var(--glass);
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
}

.history-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.03);
}

.history-header h3 {
  margin: 0;
  font-size: 11px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.refresh-btn {
  padding: 4px 10px;
  background: transparent;
  border: 1px solid var(--border);
  color: var(--text-dim);
  border-radius: 4px;
  font-size: 10px;
  cursor: pointer;
  transition: all 0.2s;
}

.refresh-btn:hover:not(:disabled) {
  border-color: var(--yellow);
  color: var(--yellow);
}

.refresh-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.empty-state, .error-state {
  padding: 32px 16px;
  text-align: center;
  color: var(--text-dim);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.error-state {
  color: var(--red);
}

.hint {
  font-size: 10px;
  opacity: 0.6;
}

.history-list {
  max-height: 300px;
  overflow-y: auto;
}

.history-item {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  cursor: pointer;
  transition: all 0.2s;
}

.history-item:hover {
  background: var(--yellow-dim);
}

.history-item.selected {
  background: rgba(250, 204, 21, 0.15);
  border-left: 3px solid var(--yellow);
}

.run-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
}

.run-id {
  font-family: 'Roboto Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  color: var(--text);
}

.run-time {
  font-size: 10px;
  color: var(--text-dim);
}

.run-details {
  display: flex;
  gap: 12px;
  align-items: center;
}

.run-timestamp {
  font-size: 10px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
}

.run-hash {
  font-size: 9px;
  color: var(--blue);
  font-family: 'Roboto Mono', monospace;
  padding: 2px 6px;
  background: rgba(34, 211, 238, 0.1);
  border-radius: 3px;
}

.run-version {
  margin-top: 4px;
}

.version-label {
  font-size: 9px;
  color: var(--green);
  font-family: 'Roboto Mono', monospace;
}
</style>
