<script setup lang="ts">
/**
 * BatchView - Analysis Management View (Analysis Center)
 * 
 * Supports two analysis modes with QUEUE functionality:
 * 1. Metrics Analysis - Full batch processing
 * 2. Sensitivity Analysis - Parameter variation study
 * 
 * Queue Mode: Add multiple tasks (any combination) and execute sequentially
 */
import { ref, computed, watch, onMounted } from 'vue'
import { useJobsStore } from '@/stores/jobs'
import { useProjectsStore } from '@/stores/projects'
import { useConfigStore } from '@/stores/config'
import { useSitesStore } from '@/stores/sites'
import { api } from '@/api/client'
import { resolveSiteOutputDir, resolveSiteAudioDir, joinPath } from '@/utils/paths'

const jobsStore = useJobsStore()
const projectsStore = useProjectsStore()
const configStore = useConfigStore()
const sitesStore = useSitesStore()

// Analysis mode for config display
const analysisMode = ref<'metrics' | 'sensitivity'>('metrics')
const isProcessingQueue = ref(false)

// Sensitivity config
const sensitivityMethod = ref<'grid' | 'bayesian' | 'sobol' | 'morris'>('grid')
const subsetPercent = ref(20)
const selectedSiteId = ref<string | null>(null)

// Task Queue (local pending tasks before submission)
interface QueuedTask {
  id: string
  type: 'metrics' | 'sensitivity'
  config: any
  addedAt: Date
  siteId?: string      // For site-level sensitivity analysis
  siteName?: string    // Display name for UI
}
const taskQueue = ref<QueuedTask[]>([])

// Presets management
const showPresetSelector = ref(false)
const selectedPreset = ref<string | null>(null)
const availablePresets = ref<string[]>([])
const presetsPath = ref<string>('')
const customPresetsPath = ref<string>('')

const runningJobs = computed(() => jobsStore.jobs.filter(j => j.status === 'running'))
const pendingJobs = computed(() => jobsStore.jobs.filter(j => j.status === 'pending'))
const completedJobs = computed(() => jobsStore.jobs.filter(j => j.status === 'completed'))
const failedJobs = computed(() => jobsStore.jobs.filter(j => j.status === 'failed'))

// Mode descriptions
const modeInfo = computed(() => {
  if (analysisMode.value === 'metrics') {
    return {
      title: 'Metrics Analysis',
      description: 'Process all audio files and compute full index suite (NDSI, ACI, H-T metrics, etc.)',
      icon: 'M',
      output: 'master_analysis_results.xlsx',
      configEnabled: true
    }
  } else {
    const sensitivityEnabled = configStore.config.analysis?.sensitivity?.enabled ?? false
    return {
      title: 'Sensitivity Analysis',
      description: 'Explore how parameter variations affect metric outputs on a file subset',
      icon: 'S',
      output: 'sensitivity_results.parquet + reports',
      configEnabled: sensitivityEnabled
    }
  }
})

// Watch for sensitivity mode - auto-enable config
watch(analysisMode, async (newMode) => {
  if (newMode === 'sensitivity') {
    if (!configStore.config.analysis?.sensitivity?.enabled) {
      await enableSensitivityConfig()
    }
    const configMethod = configStore.config.analysis?.sensitivity?.method
    if (configMethod && ['grid', 'bayesian', 'sobol', 'morris'].includes(configMethod)) {
      sensitivityMethod.value = configMethod as typeof sensitivityMethod.value
    }
  }
})

async function enableSensitivityConfig() {
  if (!configStore.config.analysis) {
    (configStore.config as any).analysis = {}
  }
  if (!configStore.config.analysis!.sensitivity) {
    (configStore.config.analysis as any).sensitivity = {}
  }
  configStore.config.analysis!.sensitivity!.enabled = true
  configStore.config.analysis!.sensitivity!.method = sensitivityMethod.value
  if (!configStore.config.analysis!.sensitivity!.subset) {
    (configStore.config.analysis!.sensitivity as any).subset = {
      n_files: 200,
      seed: 42,
      strategy: 'random'
    }
  }
  if (!configStore.config.analysis!.sensitivity!.output_dir) {
    configStore.config.analysis!.sensitivity!.output_dir = 'outputs/sensitivity'
  }
}

// Queue Management Functions
function addToQueue() {
  if (!projectsStore.hasProject) {
    alert('Please select a project first')
    return
  }

  const taskId = `task_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
  
  if (analysisMode.value === 'metrics') {
    taskQueue.value.push({
      id: taskId,
      type: 'metrics',
      config: JSON.parse(JSON.stringify(configStore.config)),
      addedAt: new Date()
    })
  } else {
    // Sensitivity analysis requires a site selection
    if (!selectedSiteId.value) {
      alert('Please select a site for sensitivity analysis')
      return
    }
    
    // Get selected site info
    const site = sitesStore.sites.find(s => s.id === selectedSiteId.value)
    if (!site) {
      alert('Selected site not found')
      return
    }
    
    // Ensure sensitivity config is set
    enableSensitivityConfig()
    configStore.config.analysis!.sensitivity!.method = sensitivityMethod.value
    
    taskQueue.value.push({
      id: taskId,
      type: 'sensitivity',
      siteId: site.id,
      siteName: site.name,
      config: {
        ...JSON.parse(JSON.stringify(configStore.config)),
        analysis: {
          ...configStore.config.analysis,
          sensitivity: {
            ...configStore.config.analysis?.sensitivity,
            enabled: true,
            method: sensitivityMethod.value,
            subset: {
              ...configStore.config.analysis?.sensitivity?.subset,
              percent: subsetPercent.value
            }
          }
        }
      },
      addedAt: new Date()
    })
  }
}

function removeFromQueue(taskId: string) {
  const index = taskQueue.value.findIndex(t => t.id === taskId)
  if (index !== -1) {
    taskQueue.value.splice(index, 1)
  }
}

function clearQueue() {
  taskQueue.value = []
}

function moveTaskUp(index: number) {
  if (index > 0) {
    const temp = taskQueue.value[index]
    taskQueue.value[index] = taskQueue.value[index - 1]
    taskQueue.value[index - 1] = temp
  }
}

function moveTaskDown(index: number) {
  if (index < taskQueue.value.length - 1) {
    const temp = taskQueue.value[index]
    taskQueue.value[index] = taskQueue.value[index + 1]
    taskQueue.value[index + 1] = temp
  }
}

async function startQueue() {
  if (taskQueue.value.length === 0) {
    alert('Queue is empty. Add tasks first.')
    return
  }
  
  isProcessingQueue.value = true
  
  // Process tasks sequentially
  for (const task of taskQueue.value) {
    try {
      if (task.type === 'metrics') {
        await executeMetricsTask(task.config)
      } else {
        await executeSensitivityTask(task)
      }
    } catch (e) {
      console.error(`Failed to execute task ${task.id}:`, e)
    }
  }
  
  // Clear queue after completion
  taskQueue.value = []
  isProcessingQueue.value = false
}

async function executeMetricsTask(config: any) {
  const project = projectsStore.currentProject
  if (!project) return

  const inputDir = project.audio_dir || project.project_dir
  const outputDir = project.output_dir || `${project.project_dir}/outputs`

  await api.startAnalysis({
    config,
    input_dir: inputDir,
    output_dir: outputDir
  })
}

async function executeSensitivityTask(task: QueuedTask) {
  const project = projectsStore.currentProject
  if (!project) return
  
  // Get site info for input/output directories
  const site = task.siteId ? sitesStore.sites.find(s => s.id === task.siteId) : null
  if (!site) {
    console.error('No site found for sensitivity task')
    return
  }
  
  // Use unified path utilities for site directories
  const inputDir = resolveSiteAudioDir(site.audio_dir, project.audio_dir, project.project_dir)
  const siteOutputDir = resolveSiteOutputDir(site.output_dir, site.id, project.project_dir)
  const outputDir = joinPath(siteOutputDir, 'sensitivity')
  
  const method = task.config.analysis?.sensitivity?.method || 'grid'

  const response = await api.runSensitivityAnalysis(task.config, inputDir, outputDir, method, site.id)
  if (response.data?.job_id) {
    // Job tracking is handled by the backend
  }
}

// Quick start (add + start immediately)
async function quickStart() {
  addToQueue()
  await startQueue()
}

// Preset functions
async function loadSensitivityPreset() {
  try {
    await configStore.loadPreset('sensitivity_analysis')
    const configMethod = configStore.config.analysis?.sensitivity?.method
    if (configMethod && ['grid', 'bayesian', 'sobol', 'morris'].includes(configMethod)) {
      sensitivityMethod.value = configMethod as typeof sensitivityMethod.value
    }
  } catch (e) {
    console.error('Failed to load sensitivity preset:', e)
    await enableSensitivityConfig()
  }
}

async function fetchAvailablePresets() {
  try {
    await configStore.fetchPresets()
    availablePresets.value = configStore.presets.map(p => p.name)
  } catch (e) {
    console.error('Failed to fetch presets:', e)
  }
}

async function loadSelectedPreset() {
  if (selectedPreset.value) {
    await configStore.loadPreset(selectedPreset.value)
    showPresetSelector.value = false
    const sensitivityEnabled = configStore.config.analysis?.sensitivity?.enabled
    if (sensitivityEnabled) {
      analysisMode.value = 'sensitivity'
      const configMethod = configStore.config.analysis?.sensitivity?.method
      if (configMethod && ['grid', 'bayesian', 'sobol', 'morris'].includes(configMethod)) {
        sensitivityMethod.value = configMethod as typeof sensitivityMethod.value
      }
    }
  }
}

function setCustomPresetsPath() {
  if (customPresetsPath.value) {
    presetsPath.value = customPresetsPath.value
    localStorage.setItem('tethys_presets_path', customPresetsPath.value)
    fetchAvailablePresets()
  }
}

async function cancelJob(jobId: string) {
  if (confirm('Cancel this job?')) {
    await jobsStore.cancelJob(jobId)
  }
}

function getStatusColor(status: string): string {
  switch (status) {
    case 'running': return 'var(--blue)'
    case 'completed': return 'var(--green)'
    case 'failed': return 'var(--red)'
    case 'pending': return 'var(--yellow)'
    default: return 'var(--text-dim)'
  }
}

function formatDuration(startedAt: string | undefined, completedAt: string | undefined): string {
  if (!startedAt) return '--'
  const start = new Date(startedAt).getTime()
  const end = completedAt ? new Date(completedAt).getTime() : Date.now()
  const seconds = Math.floor((end - start) / 1000)
  const minutes = Math.floor(seconds / 60)
  const remainingSeconds = seconds % 60
  return `${minutes}:${remainingSeconds.toString().padStart(2, '0')}`
}

function getProgress(job: { currentFile: number; totalFiles: number }): number {
  if (job.totalFiles === 0) return 0
  return job.currentFile / job.totalFiles
}

onMounted(async () => {
  await fetchAvailablePresets()
  const savedPath = localStorage.getItem('tethys_presets_path')
  if (savedPath) {
    presetsPath.value = savedPath
    customPresetsPath.value = savedPath
  }
})
</script>

<template>
  <div class="batch-view">
    <div class="view-header">
      <div class="header-content">
        <h1>Analysis Center</h1>
        <p class="view-subtitle">Configure and queue analysis tasks</p>
      </div>
      <button class="preset-btn clip-sm" @click="showPresetSelector = !showPresetSelector">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 3v18M3 12h18"/>
        </svg>
        Load Preset
      </button>
    </div>

    <!-- Preset Selector Modal -->
    <div v-if="showPresetSelector" class="preset-modal">
      <div class="preset-modal-content clip-md">
        <div class="modal-header">
          <h3>Load Configuration Preset</h3>
          <button class="close-btn" @click="showPresetSelector = false">&times;</button>
        </div>
        <div class="preset-list">
          <div 
            v-for="preset in availablePresets" 
            :key="preset"
            class="preset-item"
            :class="{ selected: selectedPreset === preset }"
            @click="selectedPreset = preset"
          >
            <span class="preset-name">{{ preset }}</span>
            <span v-if="preset === 'sensitivity_analysis'" class="preset-tag sensitivity">SENS</span>
          </div>
        </div>
        <div class="presets-path-section">
          <label>Custom Presets Path</label>
          <div class="path-input-row">
            <input type="text" v-model="customPresetsPath" placeholder="e.g., F:\configs\presets" />
            <button class="apply-path-btn" @click="setCustomPresetsPath">Apply</button>
          </div>
          <span class="path-hint">Current: {{ presetsPath || 'defaultconfig/' }}</span>
        </div>
        <div class="modal-actions">
          <button class="cancel-btn" @click="showPresetSelector = false">Cancel</button>
          <button class="load-btn" :disabled="!selectedPreset" @click="loadSelectedPreset">Load Preset</button>
        </div>
      </div>
    </div>

    <!-- Mode Selection Tabs -->
    <div class="mode-tabs">
      <button class="mode-tab" :class="{ active: analysisMode === 'metrics' }" @click="analysisMode = 'metrics'">
        <span class="mode-icon metrics">M</span>
        <div class="mode-text">
          <span class="mode-title">Metrics Analysis</span>
          <span class="mode-desc">Full batch processing</span>
        </div>
      </button>
      <button class="mode-tab" :class="{ active: analysisMode === 'sensitivity' }" @click="analysisMode = 'sensitivity'">
        <span class="mode-icon sensitivity">S</span>
        <div class="mode-text">
          <span class="mode-title">Sensitivity Analysis</span>
          <span class="mode-desc">Parameter exploration</span>
        </div>
      </button>
    </div>

    <!-- Mode Info Card -->
    <div class="mode-info-card clip-md">
      <div class="info-header">
        <span class="info-icon" :class="analysisMode">{{ modeInfo.icon }}</span>
        <div class="info-content">
          <h3>{{ modeInfo.title }}</h3>
          <p>{{ modeInfo.description }}</p>
        </div>
        <div class="config-status" :class="{ enabled: modeInfo.configEnabled }">
          <span class="status-indicator"></span>
          {{ modeInfo.configEnabled ? 'Ready' : 'Auto-Enable' }}
        </div>
      </div>
      <div class="info-footer">
        <span class="output-label">Output:</span>
        <code>{{ modeInfo.output }}</code>
      </div>

      <!-- Sensitivity Config -->
      <div v-if="analysisMode === 'sensitivity'" class="sensitivity-config">
        <div class="config-header">
          <span class="config-title">Sensitivity Configuration</span>
          <button class="load-preset-link" @click="loadSensitivityPreset">Load preset</button>
        </div>
        <div class="config-grid">
          <div class="config-row">
            <label>Target Site</label>
            <select 
              v-model="selectedSiteId"
              :disabled="sitesStore.sites.length === 0"
            >
              <option :value="null" disabled>Select site...</option>
              <option 
                v-for="site in sitesStore.sites" 
                :key="site.id" 
                :value="site.id"
              >
                {{ site.name }}
              </option>
            </select>
          </div>
          <div class="config-row">
            <label>Method</label>
            <select v-model="sensitivityMethod">
              <option value="grid">Grid Search</option>
              <option value="bayesian">Bayesian</option>
              <option value="sobol">Sobol</option>
              <option value="morris">Morris</option>
            </select>
          </div>
          <div class="config-row">
            <label>Subset %</label>
            <input type="number" v-model.number="subsetPercent" min="5" max="100" />
          </div>
        </div>
      </div>

      <!-- Action Buttons -->
      <div class="action-buttons">
        <button 
          class="add-queue-btn clip-sm"
          :disabled="!projectsStore.hasProject"
          @click="addToQueue"
        >
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 5v14M5 12h14"/>
          </svg>
          Add to Queue
        </button>
        <button 
          class="quick-start-btn clip-sm"
          :disabled="!projectsStore.hasProject || isProcessingQueue"
          @click="quickStart"
        >
          <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
            <polygon points="5 3 19 12 5 21 5 3" />
          </svg>
          Quick Start
        </button>
      </div>
    </div>

    <!-- Task Queue Panel -->
    <div class="queue-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Task Queue</span>
        <div class="panel-actions">
          <span class="queue-count">{{ taskQueue.length }} pending</span>
          <button 
            v-if="taskQueue.length > 0" 
            class="clear-queue-btn" 
            @click="clearQueue"
          >
            Clear
          </button>
        </div>
      </div>

      <div v-if="taskQueue.length > 0" class="queue-list">
        <div 
          v-for="(task, index) in taskQueue" 
          :key="task.id"
          class="queue-item clip-sm"
        >
          <div class="queue-item-main">
            <span class="queue-order">#{{ index + 1 }}</span>
            <span class="queue-type-badge" :class="task.type">
              {{ task.type === 'sensitivity' ? 'SENSITIVITY' : 'METRICS' }}
            </span>
            <span v-if="task.siteName" class="queue-site-badge">
              {{ task.siteName }}
            </span>
            <span class="queue-time">
              {{ new Date(task.addedAt).toLocaleTimeString() }}
            </span>
          </div>
          <div class="queue-item-actions">
            <button 
              class="move-btn" 
              :disabled="index === 0"
              @click="moveTaskUp(index)"
              title="Move up"
            >↑</button>
            <button 
              class="move-btn" 
              :disabled="index === taskQueue.length - 1"
              @click="moveTaskDown(index)"
              title="Move down"
            >↓</button>
            <button 
              class="remove-btn" 
              @click="removeFromQueue(task.id)"
              title="Remove"
            >×</button>
          </div>
        </div>
      </div>

      <div v-else class="empty-queue-msg">
        <span>No tasks queued. Use "Add to Queue" to add tasks.</span>
      </div>

      <button 
        v-if="taskQueue.length > 0"
        class="start-queue-btn clip-md"
        :disabled="isProcessingQueue"
        @click="startQueue"
      >
        <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
          <polygon points="5 3 19 12 5 21 5 3" />
        </svg>
        {{ isProcessingQueue ? 'Processing...' : `Start Queue (${taskQueue.length} tasks)` }}
      </button>
    </div>

    <!-- Status Summary -->
    <div class="status-grid">
      <div class="status-card clip-md running">
        <div class="status-count">{{ runningJobs.length }}</div>
        <div class="status-label">Running</div>
      </div>
      <div class="status-card clip-md pending">
        <div class="status-count">{{ pendingJobs.length }}</div>
        <div class="status-label">Pending</div>
      </div>
      <div class="status-card clip-md completed">
        <div class="status-count">{{ completedJobs.length }}</div>
        <div class="status-label">Completed</div>
      </div>
      <div class="status-card clip-md failed">
        <div class="status-count">{{ failedJobs.length }}</div>
        <div class="status-label">Failed</div>
      </div>
    </div>

    <!-- Running Jobs Panel -->
    <div class="jobs-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Active Jobs</span>
        <span class="job-count">{{ jobsStore.jobs.length }} jobs</span>
      </div>
      
      <div v-if="jobsStore.jobs.length > 0" class="job-list">
        <div v-for="job in jobsStore.jobs" :key="job.id" class="job-item clip-sm">
          <div class="job-info">
            <div class="job-id">
              <span class="status-dot" :style="{ background: getStatusColor(job.status) }" />
              Job {{ job.id.slice(0, 8) }}
              <span class="job-type-badge" :class="job.type || 'metrics'">
                {{ job.type === 'sensitivity' ? 'SENS' : 'METRICS' }}
              </span>
            </div>
            <div class="job-meta">
              <span class="job-status">{{ job.status }}</span>
              <span class="job-duration">{{ formatDuration(job.startedAt, job.completedAt) }}</span>
            </div>
          </div>
          <div class="job-progress" v-if="job.status === 'running'">
            <div class="progress-bar">
              <div class="progress-fill" :style="{ width: `${getProgress(job) * 100}%` }" />
            </div>
            <span class="progress-text">{{ (getProgress(job) * 100).toFixed(0) }}%</span>
          </div>
          <div class="job-current" v-if="job.currentFilename">
            <span class="current-label">Processing:</span>
            <span class="current-file">{{ job.currentFilename }}</span>
          </div>
          <div class="job-actions">
            <button v-if="job.status === 'running' || job.status === 'pending'" class="cancel-btn" @click="cancelJob(job.id)">Cancel</button>
          </div>
        </div>
      </div>
      
      <div v-else class="empty-queue">
        <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="2">
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <line x1="3" y1="9" x2="21" y2="9" />
          <line x1="9" y1="21" x2="9" y2="9" />
        </svg>
        <span>No active jobs</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.batch-view { padding: 20px; overflow-y: auto; height: 100%; }
.view-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 20px; }
.header-content h1 { font-size: 1.5rem; font-weight: 700; color: var(--text); margin: 0 0 4px; }
.view-subtitle { font-size: 0.85rem; color: var(--text-dim); margin: 0; }

.preset-btn { display: flex; align-items: center; gap: 6px; padding: 8px 16px; background: var(--glass); border: 1px solid var(--border); color: var(--text); font-size: 12px; cursor: pointer; transition: all 0.2s; }
.preset-btn:hover { border-color: var(--yellow); background: rgba(250, 204, 21, 0.1); }

.preset-modal { position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0, 0, 0, 0.7); display: flex; align-items: center; justify-content: center; z-index: 1000; }
.preset-modal-content { background: var(--bg); border: 1px solid var(--border); width: 480px; max-height: 80vh; overflow: hidden; display: flex; flex-direction: column; }
.modal-header { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px; border-bottom: 1px solid var(--border); }
.modal-header h3 { margin: 0; font-size: 14px; color: var(--text); }
.close-btn { background: transparent; border: none; color: var(--text-dim); font-size: 24px; cursor: pointer; }

.preset-list { flex: 1; overflow-y: auto; padding: 12px; max-height: 300px; }
.preset-item { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; margin-bottom: 8px; background: rgba(0, 0, 0, 0.2); border: 1px solid var(--border); border-radius: 6px; cursor: pointer; transition: all 0.2s; }
.preset-item:hover { border-color: var(--yellow); }
.preset-item.selected { background: rgba(250, 204, 21, 0.15); border-color: var(--yellow); }
.preset-name { font-size: 13px; color: var(--text); }
.preset-tag { font-size: 9px; padding: 2px 6px; border-radius: 4px; font-weight: 600; }
.preset-tag.sensitivity { background: rgba(250, 204, 21, 0.2); color: var(--yellow); }

.presets-path-section { padding: 16px 20px; border-top: 1px solid var(--border); }
.presets-path-section label { display: block; font-size: 11px; color: var(--text-dim); text-transform: uppercase; margin-bottom: 8px; }
.path-input-row { display: flex; gap: 8px; }
.path-input-row input { flex: 1; padding: 8px 12px; background: rgba(0, 0, 0, 0.3); border: 1px solid var(--border); border-radius: 6px; color: var(--text); font-size: 12px; }
.apply-path-btn { padding: 8px 16px; background: var(--blue); border: none; border-radius: 6px; color: #000; font-size: 11px; font-weight: 600; cursor: pointer; }
.path-hint { display: block; font-size: 10px; color: var(--text-dim); margin-top: 6px; }

.modal-actions { display: flex; gap: 12px; padding: 16px 20px; border-top: 1px solid var(--border); justify-content: flex-end; }
.modal-actions .cancel-btn { padding: 10px 20px; background: transparent; border: 1px solid var(--border); color: var(--text); font-size: 12px; cursor: pointer; border-radius: 6px; }
.modal-actions .load-btn { padding: 10px 24px; background: var(--yellow); border: none; color: #000; font-size: 12px; font-weight: 600; cursor: pointer; border-radius: 6px; }
.modal-actions .load-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.mode-tabs { display: flex; gap: 12px; margin-bottom: 20px; }
.mode-tab { flex: 1; display: flex; align-items: center; gap: 12px; padding: 16px 20px; background: var(--glass); border: 2px solid var(--border); border-radius: 12px; cursor: pointer; transition: all 0.2s; }
.mode-tab:hover { border-color: var(--yellow); }
.mode-tab.active { background: rgba(250, 204, 21, 0.1); border-color: var(--yellow); }

.mode-icon { width: 40px; height: 40px; display: flex; align-items: center; justify-content: center; border-radius: 8px; font-size: 18px; font-weight: 700; }
.mode-icon.metrics { background: rgba(34, 211, 238, 0.2); color: var(--blue); }
.mode-icon.sensitivity { background: rgba(250, 204, 21, 0.2); color: var(--yellow); }

.mode-text { display: flex; flex-direction: column; align-items: flex-start; text-align: left; }
.mode-title { font-size: 14px; font-weight: 600; color: var(--text); }
.mode-desc { font-size: 11px; color: var(--text-dim); }

.mode-info-card { background: var(--glass); border: 1px solid var(--border); padding: 20px; margin-bottom: 20px; }
.info-header { display: flex; gap: 16px; margin-bottom: 16px; align-items: flex-start; }
.info-icon { width: 48px; height: 48px; display: flex; align-items: center; justify-content: center; border-radius: 10px; font-size: 24px; font-weight: 700; flex-shrink: 0; }
.info-icon.metrics { background: rgba(34, 211, 238, 0.2); color: var(--blue); }
.info-icon.sensitivity { background: rgba(250, 204, 21, 0.2); color: var(--yellow); }

.info-content { flex: 1; }
.info-content h3 { margin: 0 0 4px; font-size: 16px; color: var(--text); }
.info-content p { margin: 0; font-size: 13px; color: var(--text-dim); }

.config-status { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--text-dim); padding: 4px 10px; background: rgba(0, 0, 0, 0.2); border-radius: 12px; }
.config-status .status-indicator { width: 8px; height: 8px; border-radius: 50%; background: var(--red); }
.config-status.enabled .status-indicator { background: var(--green); }

.info-footer { display: flex; align-items: center; gap: 8px; padding: 12px; background: rgba(0,0,0,0.2); border-radius: 6px; margin-bottom: 16px; }
.output-label { font-size: 11px; color: var(--text-dim); text-transform: uppercase; }
.info-footer code { font-family: 'Roboto Mono', monospace; font-size: 12px; color: var(--yellow); }

.sensitivity-config { padding: 16px; background: rgba(250, 204, 21, 0.05); border: 1px solid rgba(250, 204, 21, 0.2); border-radius: 8px; margin-bottom: 16px; }
.config-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.config-title { font-size: 12px; font-weight: 600; color: var(--yellow); text-transform: uppercase; letter-spacing: 0.5px; }
.load-preset-link { background: transparent; border: none; color: var(--blue); font-size: 11px; cursor: pointer; text-decoration: underline; }
.config-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
.config-row { display: flex; flex-direction: column; gap: 4px; }
.config-row label { font-size: 11px; color: var(--text-dim); text-transform: uppercase; }
.config-row select, .config-row input { padding: 8px 12px; background: rgba(0,0,0,0.3); border: 1px solid var(--border); border-radius: 6px; color: var(--text); font-size: 13px; }

.action-buttons { display: flex; gap: 12px; }
.add-queue-btn, .quick-start-btn { flex: 1; display: flex; align-items: center; justify-content: center; gap: 8px; padding: 12px 16px; border: none; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.5px; cursor: pointer; transition: opacity 0.2s; }
.add-queue-btn { background: var(--glass); border: 2px solid var(--yellow); color: var(--yellow); }
.add-queue-btn:hover:not(:disabled) { background: rgba(250, 204, 21, 0.1); }
.quick-start-btn { background: var(--yellow); color: #000; }
.quick-start-btn:hover:not(:disabled) { opacity: 0.9; }
.add-queue-btn:disabled, .quick-start-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.queue-panel, .jobs-panel { background: var(--glass); border: 1px solid var(--border); margin-bottom: 16px; }
.panel-header { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; border-bottom: 1px solid var(--border); background: rgba(250, 204, 21, 0.03); }
.panel-title { font-size: 11px; font-weight: 700; color: var(--yellow); text-transform: uppercase; letter-spacing: 1px; }
.panel-actions { display: flex; align-items: center; gap: 12px; }
.queue-count, .job-count { font-size: 10px; color: var(--text-dim); font-family: 'Roboto Mono', monospace; }
.clear-queue-btn { padding: 4px 10px; background: transparent; border: 1px solid var(--red); color: var(--red); font-size: 10px; cursor: pointer; border-radius: 4px; }

.queue-list { padding: 8px; max-height: 200px; overflow-y: auto; }
.queue-item { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; background: rgba(0, 0, 0, 0.2); border: 1px solid var(--border); margin-bottom: 8px; }
.queue-item-main { display: flex; align-items: center; gap: 12px; }
.queue-order { font-family: 'Roboto Mono', monospace; font-size: 12px; color: var(--text-dim); min-width: 24px; }
.queue-type-badge { font-size: 10px; padding: 3px 8px; border-radius: 4px; font-weight: 600; }
.queue-type-badge.metrics { background: rgba(34, 211, 238, 0.2); color: var(--blue); }
.queue-type-badge.sensitivity { background: rgba(250, 204, 21, 0.2); color: var(--yellow); }
.queue-site-badge { font-size: 10px; padding: 3px 8px; border-radius: 4px; background: rgba(168, 85, 247, 0.2); color: #a855f7; font-weight: 500; }
.queue-time { font-size: 10px; color: var(--text-dim); font-family: 'Roboto Mono', monospace; }

.queue-item-actions { display: flex; gap: 6px; }
.move-btn, .remove-btn { width: 24px; height: 24px; border: 1px solid var(--border); background: transparent; color: var(--text-dim); font-size: 14px; cursor: pointer; border-radius: 4px; display: flex; align-items: center; justify-content: center; }
.move-btn:hover:not(:disabled) { border-color: var(--blue); color: var(--blue); }
.remove-btn:hover { border-color: var(--red); color: var(--red); }
.move-btn:disabled { opacity: 0.3; cursor: not-allowed; }

.empty-queue-msg { padding: 24px; text-align: center; color: var(--text-dim); font-size: 12px; }

.start-queue-btn { display: flex; align-items: center; justify-content: center; gap: 8px; width: calc(100% - 16px); margin: 8px; padding: 14px 24px; background: var(--green); border: none; color: #000; font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: 1px; cursor: pointer; transition: opacity 0.2s; }
.start-queue-btn:hover:not(:disabled) { opacity: 0.9; }
.start-queue-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.status-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 20px; }
.status-card { padding: 16px; background: var(--glass); border: 1px solid var(--border); text-align: center; }
.status-card.running { border-color: var(--blue); background: rgba(34, 211, 238, 0.1); }
.status-card.pending { border-color: var(--yellow); background: var(--yellow-dim); }
.status-card.completed { border-color: var(--green); background: rgba(34, 197, 94, 0.1); }
.status-card.failed { border-color: var(--red); background: rgba(239, 68, 68, 0.1); }
.status-count { font-family: 'Roboto Mono', monospace; font-size: 2rem; font-weight: 700; color: var(--text); }
.status-label { font-size: 10px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 1px; }

.job-list { padding: 8px; max-height: 400px; overflow-y: auto; }
.job-item { padding: 16px; background: rgba(0, 0, 0, 0.2); border: 1px solid var(--border); margin-bottom: 8px; }
.job-info { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.job-id { display: flex; align-items: center; gap: 8px; font-weight: 600; color: var(--text); }
.status-dot { width: 8px; height: 8px; border-radius: 50%; }
.job-type-badge { font-size: 9px; padding: 2px 6px; border-radius: 4px; font-weight: 600; }
.job-type-badge.metrics { background: rgba(34, 211, 238, 0.2); color: var(--blue); }
.job-type-badge.sensitivity { background: rgba(250, 204, 21, 0.2); color: var(--yellow); }

.job-meta { display: flex; gap: 16px; font-size: 11px; }
.job-status { text-transform: uppercase; font-weight: 600; color: var(--text-dim); }
.job-duration { font-family: 'Roboto Mono', monospace; color: var(--text-dim); }

.job-progress { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
.progress-bar { flex: 1; height: 6px; background: rgba(255, 255, 255, 0.1); border-radius: 3px; overflow: hidden; }
.progress-fill { height: 100%; background: var(--blue); transition: width 0.3s; }
.progress-text { font-family: 'Roboto Mono', monospace; font-size: 11px; color: var(--text); min-width: 36px; }

.job-current { font-size: 11px; color: var(--text-dim); margin-bottom: 8px; }
.current-label { margin-right: 8px; }
.current-file { font-family: 'Roboto Mono', monospace; color: var(--text); }

.job-actions { display: flex; justify-content: flex-end; }
.job-actions .cancel-btn { padding: 6px 12px; background: transparent; border: 1px solid var(--red); color: var(--red); font-size: 10px; font-weight: 600; text-transform: uppercase; cursor: pointer; border-radius: 4px; }

.empty-queue { display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 40px; color: var(--text-dim); }
.empty-queue svg { opacity: 0.3; }
.empty-queue span { font-size: 12px; }
</style>
