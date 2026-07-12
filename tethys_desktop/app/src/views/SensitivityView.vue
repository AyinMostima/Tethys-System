<script setup lang="ts">
/**
 * SensitivityView - Sensitivity Analysis Results View
 * 
 * Displays sensitivity analysis results including:
 * - Grid scan heatmaps
 * - Sobol/Morris sensitivity indices
 * - Bayesian optimization history
 */
import { ref, computed, onUnmounted, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/api/client'
import { useConfigStore } from '@/stores/config'
import { useProjectsStore } from '@/stores/projects'
import { useSitesStore } from '@/stores/sites'
import { resolveSiteOutputDir, resolveSiteAudioDir, joinPath } from '@/utils/paths'

const configStore = useConfigStore()
const projectsStore = useProjectsStore()
const sitesStore = useSitesStore()
const route = useRoute()
const router = useRouter()

// Multi-site selection for sensitivity analysis
const selectedSiteIds = ref<string[]>([])
const autoRunHandled = ref(false)

// Parallel execution settings
const maxParallelJobs = ref(1) // Desktop-safe default: avoid CPU/memory spikes

// Execution state
interface SiteJobStatus {
  siteId: string
  siteName: string
  jobId: string | null
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  error: string | null
  outputDir: string | null
  stage: string
  currentVariant: number
  totalVariants: number
  elapsedSeconds: number
  etaSeconds: number
}
const siteJobs = ref<SiteJobStatus[]>([])
const completedSiteResults = ref<Map<string, any>>(new Map())

// Show summary after completion
const showSummaryOption = ref(true)
const isSummaryReady = ref(false)

interface SensitivityResult {
  job_id: string
  method: string
  status: string
  summary: any[]
  categories: any[]
  timestamp: string
}

const sensitivityResults = ref<SensitivityResult[]>([])
const selectedMethod = ref<'grid' | 'sobol' | 'morris' | 'bayesian'>('grid')
const isRunning = ref(false)
const cancelRequested = ref(false)
const runError = ref<string | null>(null)
const hasRealData = ref(false)
let pollInterval: number | null = null

// Progress tracking (for overall multi-site progress)
const progressPercent = ref(0)
const overallStartTime = ref<number | null>(null)

// Computed: overall progress for multi-site
const overallProgress = computed(() => {
  if (siteJobs.value.length === 0) return 0
  const totalProgress = siteJobs.value.reduce((sum, j) => sum + j.progress, 0)
  return Math.round(totalProgress / siteJobs.value.length)
})

const completedCount = computed(() => 
  siteJobs.value.filter(j => j.status === 'completed').length
)

const failedCount = computed(() => 
  siteJobs.value.filter(j => j.status === 'failed').length
)

const runningCount = computed(() =>
  siteJobs.value.filter(j => j.status === 'running').length
)

const pendingCount = computed(() =>
  siteJobs.value.filter(j => j.status === 'pending').length
)

// Overall elapsed time (updated reactively via polling)
const overallElapsed = computed(() => {
  if (!overallStartTime.value) return '--'
  const running = siteJobs.value.find(j => j.status === 'running')
  const elapsed = running ? running.elapsedSeconds : 0
  return formatTime(elapsed)
})

// Overall ETA
const overallEta = computed(() => {
  const remaining = siteJobs.value
    .filter(j => j.status === 'running')
    .reduce((sum, j) => sum + j.etaSeconds, 0)
  const pending = pendingCount.value
  // Rough estimate: pending sites take similar time as average completed
  if (remaining <= 0 && pending === 0) return '--'
  if (remaining > 0) return formatTime(remaining)
  return '...'
})

// SVG circle progress ring properties
const ringRadius = 40
const ringCircumference = 2 * Math.PI * ringRadius
const ringOffset = computed(() => {
  const pct = overallProgress.value / 100
  return ringCircumference * (1 - pct)
})

function formatTime(seconds: number): string {
  if (seconds <= 0) return '0s'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  if (h > 0) return `${h}h ${m}m`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
}

function stageLabel(stage: string): string {
  switch (stage) {
    case 'processing': return 'Processing'
    case 'post_processing': return 'Post-Processing'
    case 'completed': return 'Complete'
    case 'preparing': return 'Preparing'
    default: return stage || 'Waiting'
  }
}

// Select/Deselect all sites
function selectAllSites() {
  selectedSiteIds.value = sitesStore.sites.map(s => s.id)
}

function deselectAllSites() {
  selectedSiteIds.value = []
}

function toggleSite(siteId: string) {
  const idx = selectedSiteIds.value.indexOf(siteId)
  if (idx >= 0) {
    selectedSiteIds.value.splice(idx, 1)
  } else {
    selectedSiteIds.value.push(siteId)
  }
}

// Clear results when project changes
watch(() => projectsStore.currentProjectId, (newId, oldId) => {
  if (newId !== oldId) {
    console.log('[SensitivityView] Project changed, clearing results')
    sensitivityResults.value = []
    hasRealData.value = false
    runError.value = null
    progressPercent.value = 0
    siteJobs.value = []
    selectedSiteIds.value = []
    autoRunHandled.value = false
    completedSiteResults.value.clear()
    isSummaryReady.value = false
    stopPolling()
  }
}, { immediate: false })

// Method descriptions
const methods = [
  { id: 'grid', name: 'Grid Scan', icon: '&#9632;' },
  { id: 'sobol', name: 'Sobol Indices', icon: 'S' },
  { id: 'morris', name: 'Morris', icon: 'M' },
  { id: 'bayesian', name: 'Bayesian', icon: 'B' }
]

// Optional: allow AppLayout "RUN SENSITIVITY" to preselect sites and auto-start.
watch(
  () => [route.query.autoRun, route.query.sites, route.query.method, sitesStore.sites.length],
  async ([autoRunRaw, sitesRaw, methodRaw, sitesLen]) => {
    if (autoRunHandled.value) return

    const autoRun = Array.isArray(autoRunRaw) ? autoRunRaw[0] : autoRunRaw
    if (autoRun !== '1') return
    if (!projectsStore.currentProject) return
    if (!sitesRaw) return
    if (sitesLen === 0) return
    if (isRunning.value) return

    const sitesStr = Array.isArray(sitesRaw) ? sitesRaw.join(',') : String(sitesRaw)
    const requestedIds = sitesStr
      .split(',')
      .map(s => s.trim())
      .filter(Boolean)

    const validIds = requestedIds.filter(id => sitesStore.sites.some(s => s.id === id))
    if (validIds.length === 0) return

    const method = Array.isArray(methodRaw) ? methodRaw[0] : methodRaw
    const m = String(method || '').toLowerCase()
    if (m === 'grid' || m === 'bayesian' || m === 'sobol' || m === 'morris') {
      selectedMethod.value = m as any
    }

    selectedSiteIds.value = validIds
    await nextTick()

    autoRunHandled.value = true
    // Clear query to prevent accidental re-run on reload/back.
    router.replace({ query: { ...route.query, autoRun: undefined, sites: undefined, method: undefined } })

    runSensitivityAnalysis()
  },
  { immediate: true }
)

async function runSensitivityAnalysis() {
  if (!projectsStore.currentProject) {
    runError.value = "Please select a project first"
    return
  }
  
  // Multi-site selection required
  if (selectedSiteIds.value.length === 0) {
    runError.value = "Please select at least one site for sensitivity analysis"
    return
  }

  isRunning.value = true
  cancelRequested.value = false
  runError.value = null
  progressPercent.value = 0
  isSummaryReady.value = false
  completedSiteResults.value.clear()
  
  const project = projectsStore.currentProject
  
  // Initialize job status for all selected sites
  overallStartTime.value = Date.now() / 1000
  siteJobs.value = selectedSiteIds.value.map(siteId => {
    const site = sitesStore.sites.find(s => s.id === siteId)
    return {
      siteId,
      siteName: site?.name || siteId,
      jobId: null,
      status: 'pending' as const,
      progress: 0,
      error: null,
      outputDir: null,
      stage: '',
      currentVariant: 0,
      totalVariants: 0,
      elapsedSeconds: 0,
      etaSeconds: 0
    }
  })
  
  // Process sites in parallel batches
  const pending = [...siteJobs.value]
  const running: Promise<void>[] = []
  
  async function processSite(job: SiteJobStatus) {
    const site = sitesStore.sites.find(s => s.id === job.siteId)
    if (!site) {
      job.status = 'failed'
      job.error = 'Site not found'
      return
    }
    
    job.status = 'running'
    
    try {
      // Determine input and output directories using unified path utilities
      const inputDir = resolveSiteAudioDir(site.audio_dir, project.audio_dir, project.project_dir)
      const siteOutputDir = resolveSiteOutputDir(site.output_dir, site.id, project.project_dir)
      const outputDir = joinPath(siteOutputDir, 'sensitivity')
      job.outputDir = outputDir
      
      // Start analysis for this site
      const response = await api.runSensitivityAnalysis(
        configStore.config,
        inputDir,
        outputDir,
        selectedMethod.value,
        site.id,
        project.id
      )
      
      if (response.data?.job_id) {
        job.jobId = response.data.job_id
        
        // Poll for this specific job until complete
        const finalStatus = await pollJobUntilComplete(job)

        // Load results for visualization (best-effort, non-blocking for overall run).
        if (finalStatus === 'completed' && job.jobId) {
          const resultsRes = await api.getSensitivityResults(job.jobId)
          if (resultsRes.data) {
            sensitivityResults.value.push({
              job_id: job.jobId,
              method: (resultsRes.data as any).method || selectedMethod.value,
              status: 'completed',
              summary: (resultsRes.data as any).summary || [],
              categories: (resultsRes.data as any).categories || [],
              timestamp: new Date().toISOString()
            })
            hasRealData.value = true
          }
        }
        
      } else if (response.error) {
        job.status = 'failed'
        job.error = response.error
      }
    } catch (e) {
      job.status = 'failed'
      job.error = e instanceof Error ? e.message : 'Unknown error'
    }
  }
  
  async function pollJobUntilComplete(job: SiteJobStatus): Promise<SiteJobStatus['status']> {
    if (!job.jobId) return job.status
    
    return new Promise((resolve) => {
      const interval = setInterval(async () => {
        try {
          const progressRes = await api.getSensitivityProgress(job.jobId!)
          if (progressRes.data) {
            const d = progressRes.data as any
            const p = typeof d.progress === 'number' ? d.progress : 0
            job.progress = Math.max(0, Math.min(100, p * 100))
            
            // Capture rich progress data from backend
            if (d.stage) job.stage = d.stage
            if (typeof d.current_variant === 'number') job.currentVariant = d.current_variant
            if (typeof d.total_variants === 'number') job.totalVariants = d.total_variants
            if (typeof d.elapsed_seconds === 'number') job.elapsedSeconds = d.elapsed_seconds
            if (typeof d.estimated_remaining_seconds === 'number') job.etaSeconds = d.estimated_remaining_seconds
            
            if (d.status === 'completed') {
              job.status = 'completed'
              job.stage = 'completed'
              job.progress = 100
              clearInterval(interval)
              
              // Store result for potential summary
              completedSiteResults.value.set(job.siteId, {
                outputDir: job.outputDir,
                method: selectedMethod.value
              })
              
              resolve('completed')
            } else if (d.status === 'failed') {
              job.status = 'failed'
              job.error = d.error || 'Analysis failed'
              clearInterval(interval)
              resolve('failed')
            } else if (d.status === 'cancelled') {
              job.status = 'cancelled'
              job.error = d.error || null
              clearInterval(interval)
              resolve('cancelled')
            }
          }
        } catch {
          // Continue polling on error
        }
      }, 2000)
    })
  }
  
  // Execute with parallel limit
  try {
    while (pending.length > 0 || running.length > 0) {
      if (cancelRequested.value) {
        break
      }
      // Start new jobs up to the parallel limit
      while (running.length < maxParallelJobs.value && pending.length > 0) {
        if (cancelRequested.value) {
          break
        }
        const job = pending.shift()!
        const promise = processSite(job).then(() => {
          const idx = running.indexOf(promise)
          if (idx >= 0) running.splice(idx, 1)
        })
        running.push(promise)
      }
      
      // Wait for at least one to complete
      if (running.length > 0) {
        await Promise.race(running)
      }
      
      // Update overall progress
      progressPercent.value = overallProgress.value
    }

    if (cancelRequested.value) {
      // Stop launching new work and mark remaining pending items as cancelled.
      for (const j of pending) {
        j.status = 'cancelled'
      }
      // Wait for any in-flight jobs to observe cancellation and settle.
      if (running.length > 0) {
        await Promise.allSettled(running)
      }
      isRunning.value = false
      runError.value = 'Analysis cancelled by user'
      return
    }
    
    // All jobs completed
    isRunning.value = false
    
    if (completedSiteResults.value.size > 0) {
      isSummaryReady.value = true
      hasRealData.value = true
    }
    
    // Summary message
    const completed = siteJobs.value.filter(j => j.status === 'completed').length
    const failed = siteJobs.value.filter(j => j.status === 'failed').length
    
    if (failed > 0) {
      runError.value = `Completed: ${completed}, Failed: ${failed}`
    }
    
  } catch (e) {
    runError.value = e instanceof Error ? e.message : 'Unknown error'
    isRunning.value = false
  }
}

async function cancelAnalysis() {
  try {
    cancelRequested.value = true

    // Cancel all running sensitivity jobs for this view.
    const runningIds = siteJobs.value
      .filter(j => j.jobId && j.status === 'running')
      .map(j => j.jobId!) 

    await Promise.allSettled(runningIds.map(id => api.cancelSensitivityAnalysis(id)))
  } catch (e) {
    console.error('Failed to cancel:', e)
  }
}

// Legacy single-site polling removed - using inline polling in runSensitivityAnalysis

function stopPolling() {
  if (pollInterval) {
    clearInterval(pollInterval)
    pollInterval = null
  }
}

onUnmounted(() => {
  stopPolling()
})

// ============================================================================
// Grid Data - Real data visualization
// ============================================================================
const gridData = computed(() => {
  const lastResult = sensitivityResults.value[sensitivityResults.value.length - 1]
  
  if (!lastResult || !lastResult.summary || lastResult.method !== 'grid') {
    return []
  }

  const firstRow = lastResult.summary[0]
  if (!firstRow) return []

  // Grid heatmap requires a scalar score per variant. The backend grid runner
  // currently outputs correlation/MAD tables (no "score" column), so avoid
  // attempting to build a heatmap from non-numeric keys (e.g., variant_id).
  if (!('score' in firstRow)) {
    return []
  }

  const allKeys = Object.keys(firstRow).filter(k => k !== 'score' && k !== 'job_id' && k !== 'trial')
  const varyingKeys: string[] = []

  for (const k of allKeys) {
    const distinctVals = new Set(lastResult.summary.map(r => r[k]))
    if (distinctVals.size > 1) {
      varyingKeys.push(k)
    }
  }

  if (varyingKeys.length < 2) {
    if (varyingKeys.length === 1) {
      const p1 = varyingKeys[0]
      const vals = Array.from(new Set(lastResult.summary.map(r => r[p1]))).sort((a:any,b:any) => a-b)
      const row: number[] = []
      for(const v of vals) {
        const match = lastResult.summary.find(r => r[p1] === v)
        row.push(match ? match.score : 0)
      }
      return normalizeGrid([row])
    }
    return []
  }

  const p1 = varyingKeys[0]
  const p2 = varyingKeys[1]
  const vals1 = Array.from(new Set(lastResult.summary.map(r => r[p1]))).sort((a:any,b:any) => a-b)
  const vals2 = Array.from(new Set(lastResult.summary.map(r => r[p2]))).sort((a:any,b:any) => a-b)

  const rawGrid: number[][] = []
  for (const v1 of vals1) {
    const row: number[] = []
    for (const v2 of vals2) {
      const match = lastResult.summary.find(r => r[p1] === v1 && r[p2] === v2)
      row.push(match ? match.score : 0)
    }
    rawGrid.push(row)
  }
  
  return normalizeGrid(rawGrid)
})

// ============================================================================
// Sobol Data - Real S1 and ST indices
// ============================================================================
const sobolS1Data = computed(() => {
  const lastResult = sensitivityResults.value[sensitivityResults.value.length - 1]
  if (!lastResult || !lastResult.summary || lastResult.method !== 'sobol') {
    return []
  }
  
  // Extract S1 indices from summary - expected format: { param: name, S1: value, ST: value }
  return lastResult.summary
    .filter(r => r.S1 !== undefined)
    .map(r => ({
      param: r.param || r.parameter || r.name,
      value: r.S1,
      width: Math.min(r.S1 * 100, 100)
    }))
    .sort((a, b) => b.value - a.value)
})

const sobolSTData = computed(() => {
  const lastResult = sensitivityResults.value[sensitivityResults.value.length - 1]
  if (!lastResult || !lastResult.summary || lastResult.method !== 'sobol') {
    return []
  }
  
  return lastResult.summary
    .filter(r => r.ST !== undefined)
    .map(r => ({
      param: r.param || r.parameter || r.name,
      value: r.ST,
      width: Math.min(r.ST * 100, 100)
    }))
    .sort((a, b) => b.value - a.value)
})

// ============================================================================
// Morris Data - Real mu* and sigma scatter
// ============================================================================
const morrisData = computed(() => {
  const lastResult = sensitivityResults.value[sensitivityResults.value.length - 1]
  if (!lastResult || !lastResult.summary || lastResult.method !== 'morris') {
    return []
  }
  
  // Normalize mu* and sigma for plotting
  const data = lastResult.summary.filter(r => r.mu_star !== undefined && r.sigma !== undefined)
  if (data.length === 0) return []
  
  const maxMuStar = Math.max(...data.map(r => r.mu_star))
  const maxSigma = Math.max(...data.map(r => r.sigma))
  
  return data.map(r => ({
    param: r.param || r.parameter || r.name,
    mu_star: r.mu_star,
    sigma: r.sigma,
    mu_star_norm: maxMuStar > 0 ? (r.mu_star / maxMuStar) * 0.9 : 0,
    sigma_norm: maxSigma > 0 ? (r.sigma / maxSigma) * 0.9 : 0
  }))
})

// ============================================================================
// Bayesian Data - Optimization history
// ============================================================================
const bayesianData = computed(() => {
  const lastResult = sensitivityResults.value[sensitivityResults.value.length - 1]
  if (!lastResult || !lastResult.summary || lastResult.method !== 'bayesian') {
    return { trials: [], bestValue: null, bestTrial: null }
  }
  
  // Expected format (API): bayesian_results.csv rows with objective_value (lower is better).
  const trials = lastResult.summary
    .map((r, i) => ({
      trial: r.trial ?? i + 1,
      score: r.objective_value ?? r.score ?? r.objective ?? r.value ?? 0
    }))
    .sort((a, b) => a.trial - b.trial)
  
  if (trials.length === 0) return { trials: [], bestValue: null, bestTrial: null }
  
  // Find best (min objective)
  let bestIdx = 0
  for (let i = 1; i < trials.length; i++) {
    if (trials[i].score < trials[bestIdx].score) bestIdx = i
  }
  
  // Normalize for plotting
  const minScore = Math.min(...trials.map(t => t.score))
  const maxScore = Math.max(...trials.map(t => t.score))
  const range = maxScore - minScore || 1
  
  return {
    trials: trials.map(t => ({
      ...t,
      // Invert so "better" (lower objective) appears higher in the plot.
      normalized: (maxScore - t.score) / range,
      left: (t.trial / trials.length) * 95,
      bottom: ((maxScore - t.score) / range) * 70 + 10
    })),
    bestValue: trials[bestIdx].score,
    bestTrial: trials[bestIdx].trial
  }
})

function normalizeGrid(grid: number[][]): number[][] {
  let min = Infinity, max = -Infinity
  for(const row of grid) {
    for(const v of row) {
      if(v < min) min = v
      if(v > max) max = v
    }
  }
  const range = max - min || 1
  return grid.map(row => row.map(v => (v - min) / range))
}

function getCellColor(value: number): string {
  const r = Math.round(250 * (1 - value))
  const g = Math.round(204 * (1 - value) + 50 * value)
  const b = Math.round(21 * (1 - value) + 238 * value)
  return `rgb(${r}, ${g}, ${b})`
}
</script>


<template>
  <div class="sensitivity-view">
    <div class="view-header">
      <!-- Demo Mode Banner -->
      <div class="demo-banner" v-if="!hasRealData">
        <span class="banner-icon">ℹ️</span>
        <span class="banner-text">Demo Mode: Showing example visualizations. Run a sensitivity analysis to see real data.</span>
      </div>
      <h1>Sensitivity Analysis</h1>
      <p class="view-subtitle">Parameter sensitivity and optimization results</p>
    </div>

    <!-- Method Selector -->
    <div class="method-tabs">
      <button
        v-for="method in methods"
        :key="method.id"
        class="method-tab"
        :class="{ active: selectedMethod === method.id }"
        @click="selectedMethod = method.id as any"
      >
        <span class="method-icon" v-html="method.icon"></span>
        {{ method.name }}
      </button>
    </div>

    <!-- Site Selector (Multi-Select) -->
    <div class="site-selector-section">
      <div class="site-selector-header">
        <label class="site-selector-label">Target Sites ({{ selectedSiteIds.length }} selected)</label>
        <div class="site-selector-actions">
          <button class="select-all-btn" @click="selectAllSites" :disabled="isRunning">Select All</button>
          <button class="deselect-all-btn" @click="deselectAllSites" :disabled="isRunning">Clear</button>
        </div>
      </div>
      <div class="site-checkbox-list" :class="{ disabled: isRunning }">
        <label 
          v-for="site in sitesStore.sites" 
          :key="site.id"
          class="site-checkbox-item"
          :class="{ checked: selectedSiteIds.includes(site.id) }"
        >
          <input 
            type="checkbox" 
            :checked="selectedSiteIds.includes(site.id)"
            @change="toggleSite(site.id)"
            :disabled="isRunning"
          />
          <span class="site-name">{{ site.name }}</span>
          <span class="site-status" :class="{ configured: site.audio_dir }">
            {{ site.audio_dir ? 'Ready' : 'No Audio' }}
          </span>
        </label>
        <div v-if="sitesStore.sites.length === 0" class="no-sites-hint">
          No sites available. Create a site first.
        </div>
      </div>
      <div class="parallel-config">
        <label>Parallel Jobs:</label>
        <input 
          type="number" 
          v-model.number="maxParallelJobs" 
          min="1" 
          max="8" 
          :disabled="isRunning"
        />
        <span class="parallel-hint">sites at a time</span>
      </div>
    </div>

    <!-- Run Button & Progress -->
    <div class="action-bar">
      <button
        class="run-btn"
        :disabled="isRunning || selectedSiteIds.length === 0"
        @click="runSensitivityAnalysis"
      >
        <span v-if="isRunning" class="spinner"></span>
        {{ isRunning ? `Running ${selectedSiteIds.length} sites...` : `Run Sensitivity Analysis (${selectedSiteIds.length} sites)` }}
      </button>
      <button v-if="isRunning" class="cancel-btn" @click="cancelAnalysis">Cancel</button>
      <span v-if="runError" class="error-text">{{ runError }}</span>
    </div>
    
    <!-- Enhanced Multi-Site Progress Dashboard -->
    <div v-if="siteJobs.length > 0" class="multi-site-progress">
      <!-- Progress Dashboard Header -->
      <div class="progress-dashboard-header">
        <!-- SVG Circular Progress Ring -->
        <div class="progress-ring-container">
          <svg class="progress-ring" :width="100" :height="100" viewBox="0 0 100 100">
            <!-- Background track -->
            <circle
              class="ring-track"
              cx="50" cy="50"
              :r="ringRadius"
              fill="none"
              stroke="rgba(255,255,255,0.08)"
              stroke-width="6"
            />
            <!-- Progress arc -->
            <circle
              class="ring-progress"
              cx="50" cy="50"
              :r="ringRadius"
              fill="none"
              stroke="url(#progressGradient)"
              stroke-width="6"
              stroke-linecap="round"
              :stroke-dasharray="ringCircumference"
              :stroke-dashoffset="ringOffset"
              transform="rotate(-90 50 50)"
            />
            <defs>
              <linearGradient id="progressGradient" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#facc15" />
                <stop offset="100%" stop-color="#22c55e" />
              </linearGradient>
            </defs>
            <!-- Center text -->
            <text x="50" y="46" text-anchor="middle" class="ring-percent">{{ overallProgress }}%</text>
            <text x="50" y="60" text-anchor="middle" class="ring-label">Overall</text>
          </svg>
        </div>

        <!-- Stats Column -->
        <div class="progress-stats">
          <div class="stat-row">
            <span class="stat-dot completed-dot"></span>
            <span class="stat-count">{{ completedCount }}</span>
            <span class="stat-text">Completed</span>
          </div>
          <div class="stat-row">
            <span class="stat-dot running-dot"></span>
            <span class="stat-count">{{ runningCount }}</span>
            <span class="stat-text">Running</span>
          </div>
          <div class="stat-row">
            <span class="stat-dot pending-dot"></span>
            <span class="stat-count">{{ pendingCount }}</span>
            <span class="stat-text">Pending</span>
          </div>
          <div class="stat-row" v-if="failedCount > 0">
            <span class="stat-dot failed-dot"></span>
            <span class="stat-count">{{ failedCount }}</span>
            <span class="stat-text">Failed</span>
          </div>
        </div>

        <!-- Time Info -->
        <div class="progress-time-info">
          <div class="time-item">
            <span class="time-label">Elapsed</span>
            <span class="time-value">{{ overallElapsed }}</span>
          </div>
          <div class="time-item">
            <span class="time-label">ETA</span>
            <span class="time-value eta">{{ overallEta }}</span>
          </div>
        </div>
      </div>

      <!-- Per-Site Progress Cards -->
      <div class="site-cards-grid">
        <div 
          v-for="job in siteJobs" 
          :key="job.siteId"
          class="site-progress-card"
          :class="[job.status]"
        >
          <!-- Card Header -->
          <div class="card-header-row">
            <span class="card-site-name">{{ job.siteName }}</span>
            <span class="stage-pill" :class="job.stage || job.status">
              {{ job.status === 'pending' ? 'Pending' : stageLabel(job.stage || job.status) }}
            </span>
          </div>
          <!-- Progress Bar -->
          <div class="card-progress-track">
            <div class="card-progress-fill" :class="[job.status]" :style="{ width: job.progress + '%' }"></div>
          </div>
          <!-- Details Row -->
          <div class="card-detail-row">
            <span class="card-variants" v-if="job.totalVariants > 0">
              {{ job.currentVariant }} / {{ job.totalVariants }} variants
            </span>
            <span class="card-variants" v-else-if="job.status === 'pending'">
              Waiting...
            </span>
            <span class="card-variants" v-else>
              {{ Math.round(job.progress) }}%
            </span>
            <span class="card-time" v-if="job.elapsedSeconds > 0">
              {{ formatTime(job.elapsedSeconds) }}
              <span class="card-eta" v-if="job.etaSeconds > 0"> | ETA {{ formatTime(job.etaSeconds) }}</span>
            </span>
          </div>
          <!-- Error message -->
          <div v-if="job.error" class="card-error">{{ job.error }}</div>
        </div>
      </div>
    </div>

    <!-- Summary Option (after completion) -->
    <div v-if="isSummaryReady" class="summary-panel">
      <div class="summary-header">
        <span class="summary-icon">✓</span>
        <span>Analysis Complete</span>
      </div>
      <div class="summary-content">
        <p>Completed {{ completedCount }} site(s). Results saved to each site's output directory.</p>
        <label class="summary-option">
          <input type="checkbox" v-model="showSummaryOption" />
          Generate cross-site summary report
        </label>
      </div>
    </div>

    <!-- Results Area -->
    <div class="results-area">
      <!-- Grid Scan Visualization -->
      <template v-if="selectedMethod === 'grid'">
        <div class="result-card">
          <h3>Parameter Grid Heatmap</h3>
          <div class="heatmap-container">
            <div class="heatmap">
              <div v-for="(row, i) in gridData" :key="i" class="heatmap-row">
                <div
                  v-for="(cell, j) in row"
                  :key="j"
                  class="heatmap-cell"
                  :style="{ backgroundColor: getCellColor(cell) }"
                  :title="`Value: ${cell.toFixed(3)}`"
                ></div>
              </div>
            </div>
            <div class="heatmap-legend">
              <span>Low</span>
              <div class="legend-gradient"></div>
              <span>High</span>
            </div>
          </div>
          <p class="placeholder-note" v-if="sensitivityResults.length === 0">Run analysis to see actual results</p>
        </div>
      </template>

      <!-- Sobol Indices Visualization -->
      <template v-else-if="selectedMethod === 'sobol'">
        <div class="result-card">
          <h3>Sobol Sensitivity Indices</h3>
          <div class="indices-chart">
            <!-- S1 (First-order) -->
            <h4 class="index-title">First-order (S1)</h4>
            <div class="index-bar-container" v-if="sobolS1Data.length > 0">
              <div v-for="item in sobolS1Data" :key="item.param" class="index-bar" :style="{ '--width': item.width + '%' }">
                <span class="index-name">{{ item.param }}</span>
                <span class="index-value">S1: {{ item.value.toFixed(3) }}</span>
              </div>
            </div>
            <!-- ST (Total-order) -->
            <h4 class="index-title">Total-order (ST)</h4>
            <div class="index-bar-container total-order" v-if="sobolSTData.length > 0">
              <div v-for="item in sobolSTData" :key="item.param" class="index-bar" :style="{ '--width': item.width + '%' }">
                <span class="index-name">{{ item.param }}</span>
                <span class="index-value">ST: {{ item.value.toFixed(3) }}</span>
              </div>
            </div>
          </div>
          <p class="placeholder-note" v-if="sobolS1Data.length === 0 && sensitivityResults.length === 0">Run analysis to see Sobol indices</p>
        </div>
      </template>

      <!-- Morris Visualization -->
      <template v-else-if="selectedMethod === 'morris'">
        <div class="result-card">
          <h3>Morris Elementary Effects</h3>
          <div class="morris-scatter">
            <div v-for="item in morrisData" :key="item.param" 
                 class="scatter-point" 
                 :style="{ left: (item.mu_star_norm * 90 + 5) + '%', bottom: (item.sigma_norm * 80 + 10) + '%' }"
                 :title="`mu*: ${item.mu_star.toFixed(3)}, sigma: ${item.sigma.toFixed(3)}`">
              <span class="point-label">{{ item.param }}</span>
            </div>
            <div class="axis-label x-axis">Mean (mu*)</div>
            <div class="axis-label y-axis">Std (sigma)</div>
          </div>
          <p class="placeholder-note" v-if="morrisData.length === 0 && sensitivityResults.length === 0">Run analysis to see Morris effects</p>
        </div>
      </template>

      <!-- Bayesian Optimization -->
      <template v-else-if="selectedMethod === 'bayesian'">
        <div class="result-card">
          <h3>Optimization History</h3>
          <div class="optimization-chart">
            <div class="chart-line"></div>
            <div class="chart-points" v-if="bayesianData.trials.length > 0">
              <div v-for="point in bayesianData.trials" :key="point.trial" 
                   class="chart-point"
                   :class="{ 'best-point': point.trial === bayesianData.bestTrial }"
                   :style="{ left: point.left + '%', bottom: point.bottom + '%' }"
                   :title="`Trial ${point.trial}: ${point.score.toFixed(4)}`"
              ></div>
            </div>
            <div class="best-value" v-if="bayesianData.bestValue !== null">
              Best: {{ bayesianData.bestValue.toFixed(4) }} @ trial {{ bayesianData.bestTrial }}
            </div>
          </div>
          <p class="placeholder-note" v-if="bayesianData.trials.length === 0 && sensitivityResults.length === 0">Run analysis to see optimization history</p>
        </div>
      </template>
    </div>

    <!-- History Table -->
    <div v-if="sensitivityResults.length > 0" class="result-card history-card">
      <h3>Analysis History</h3>
      <table class="data-table">
        <thead>
          <tr>
            <th>Time</th>
            <th>Method</th>
            <th>Status</th>
            <th>Files Processed</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="job in sensitivityResults" :key="job.job_id">
            <td>{{ new Date(job.timestamp).toLocaleString() }}</td>
            <td>{{ job.method }}</td>
            <td>
              <span :class="['status-badge', job.status]">{{ job.status }}</span>
            </td>
            <td>{{ job.summary?.length || 0 }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.sensitivity-view {
  padding: 2rem;
  max-width: 1200px;
  margin: 0 auto;
}

.demo-banner {
  background: rgba(59, 130, 246, 0.1);
  border: 1px solid rgba(59, 130, 246, 0.3);
  color: #93c5fd;
  padding: 10px 16px;
  border-radius: 6px;
  margin-bottom: 20px;
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
}

.banner-icon {
  font-size: 16px;
}

.view-header {
  margin-bottom: 2rem;
}

.view-header h1 {
  margin: 0;
  font-size: 1.75rem;
  font-weight: 700;
}

.view-subtitle {
  margin: 0.5rem 0 0;
  color: var(--text-dim, #64748b);
  font-size: 0.9rem;
}

.method-tabs {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 1.5rem;
}

.method-tab {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1.25rem;
  background: var(--glass, rgba(255, 255, 255, 0.05));
  border: 1px solid var(--border, #334155);
  border-radius: 8px;
  color: var(--text-dim, #94a3b8);
  cursor: pointer;
  transition: all 0.2s;
}

.method-tab:hover {
  border-color: var(--yellow, #facc15);
}

.method-tab.active {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--yellow, #facc15);
  color: var(--yellow, #facc15);
}

.method-icon {
  font-weight: 700;
}

/* Site Selector Section (Multi-Select) */
.site-selector-section {
  margin: 1.5rem 0;
  padding: 1rem;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 8px;
}

.site-selector-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.75rem;
}

.site-selector-label {
  font-size: 0.85rem;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.7);
}

.site-selector-actions {
  display: flex;
  gap: 0.5rem;
}

.select-all-btn,
.deselect-all-btn {
  padding: 0.3rem 0.6rem;
  font-size: 0.75rem;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.2s;
}

.select-all-btn {
  background: rgba(59, 130, 246, 0.2);
  border: 1px solid rgba(59, 130, 246, 0.4);
  color: #93c5fd;
}

.select-all-btn:hover:not(:disabled) {
  background: rgba(59, 130, 246, 0.3);
}

.deselect-all-btn {
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  color: #fca5a5;
}

.deselect-all-btn:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.2);
}

.select-all-btn:disabled,
.deselect-all-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.site-checkbox-list {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  max-height: 180px;
  overflow-y: auto;
  padding: 0.5rem;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 6px;
}

.site-checkbox-list.disabled {
  opacity: 0.6;
  pointer-events: none;
}

.site-checkbox-item {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 0.75rem;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
  font-size: 0.85rem;
}

.site-checkbox-item:hover {
  background: rgba(255, 255, 255, 0.06);
  border-color: rgba(255, 255, 255, 0.2);
}

.site-checkbox-item.checked {
  background: rgba(250, 204, 21, 0.1);
  border-color: rgba(250, 204, 21, 0.4);
}

.site-checkbox-item input[type="checkbox"] {
  accent-color: var(--yellow, #facc15);
}

.site-name {
  color: white;
}

.site-status {
  font-size: 0.7rem;
  padding: 0.15rem 0.4rem;
  border-radius: 3px;
  background: rgba(239, 68, 68, 0.2);
  color: #fca5a5;
}

.site-status.configured {
  background: rgba(34, 197, 94, 0.2);
  color: #86efac;
}

.parallel-config {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-top: 0.75rem;
  font-size: 0.85rem;
  color: rgba(255, 255, 255, 0.6);
}

.parallel-config input[type="number"] {
  width: 60px;
  padding: 0.3rem 0.5rem;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  color: white;
  text-align: center;
}

.parallel-hint {
  font-size: 0.8rem;
  color: rgba(255, 255, 255, 0.4);
}

.no-sites-hint {
  font-size: 0.85rem;
  color: rgba(255, 255, 255, 0.5);
  font-style: italic;
  padding: 1rem;
  text-align: center;
  width: 100%;
}

/* Enhanced Multi-Site Progress Dashboard */
.multi-site-progress {
  margin: 1rem 0;
  padding: 1.25rem;
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 12px;
  backdrop-filter: blur(8px);
}

.progress-dashboard-header {
  display: flex;
  align-items: center;
  gap: 2rem;
  margin-bottom: 1.25rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

/* SVG Ring */
.progress-ring-container {
  flex-shrink: 0;
}

.progress-ring {
  filter: drop-shadow(0 0 6px rgba(250, 204, 21, 0.2));
}

.ring-progress {
  transition: stroke-dashoffset 0.6s ease;
}

.ring-percent {
  fill: #fff;
  font-size: 16px;
  font-weight: 700;
  font-family: 'Roboto Mono', monospace;
}

.ring-label {
  fill: rgba(255, 255, 255, 0.4);
  font-size: 9px;
  text-transform: uppercase;
  letter-spacing: 1px;
}

/* Stats */
.progress-stats {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
}

.stat-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.stat-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.completed-dot { background: #22c55e; box-shadow: 0 0 4px rgba(34, 197, 94, 0.5); }
.running-dot { background: #3b82f6; animation: dot-pulse 1.5s infinite; box-shadow: 0 0 4px rgba(59, 130, 246, 0.5); }
.pending-dot { background: #64748b; }
.failed-dot { background: #ef4444; box-shadow: 0 0 4px rgba(239, 68, 68, 0.5); }

@keyframes dot-pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(0.8); }
}

.stat-count {
  font-family: 'Roboto Mono', monospace;
  font-weight: 700;
  font-size: 0.95rem;
  min-width: 16px;
}

.stat-text {
  font-size: 0.8rem;
  color: rgba(255, 255, 255, 0.5);
}

/* Time Info */
.progress-time-info {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-left: 1.5rem;
  border-left: 1px solid rgba(255, 255, 255, 0.06);
}

.time-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.time-label {
  font-size: 0.7rem;
  color: rgba(255, 255, 255, 0.4);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.time-value {
  font-family: 'Roboto Mono', monospace;
  font-size: 1.1rem;
  font-weight: 600;
  color: #fff;
}

.time-value.eta {
  color: #22c55e;
}

/* Per-Site Cards */
.site-cards-grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 320px;
  overflow-y: auto;
  padding-right: 4px;
}

.site-progress-card {
  padding: 12px 14px;
  background: rgba(0, 0, 0, 0.25);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 10px;
  transition: all 0.25s ease;
}

.site-progress-card.running {
  border-color: rgba(59, 130, 246, 0.4);
  box-shadow: 0 0 12px rgba(59, 130, 246, 0.08);
}

.site-progress-card.completed {
  border-color: rgba(34, 197, 94, 0.3);
}

.site-progress-card.failed {
  border-color: rgba(239, 68, 68, 0.3);
}

.card-header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.card-site-name {
  font-weight: 600;
  font-size: 0.9rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 65%;
}

/* Stage Pills */
.stage-pill {
  padding: 2px 10px;
  border-radius: 12px;
  font-size: 0.7rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.stage-pill.processing { background: rgba(59, 130, 246, 0.2); color: #93c5fd; }
.stage-pill.post_processing { background: rgba(168, 85, 247, 0.2); color: #c4b5fd; }
.stage-pill.completed { background: rgba(34, 197, 94, 0.2); color: #86efac; }
.stage-pill.pending { background: rgba(100, 116, 139, 0.2); color: #94a3b8; }
.stage-pill.running { background: rgba(59, 130, 246, 0.2); color: #93c5fd; }
.stage-pill.failed { background: rgba(239, 68, 68, 0.2); color: #fca5a5; }
.stage-pill.preparing { background: rgba(250, 204, 21, 0.2); color: #fde68a; }

/* Card Progress Bar */
.card-progress-track {
  height: 4px;
  background: rgba(255, 255, 255, 0.06);
  border-radius: 2px;
  overflow: hidden;
  margin-bottom: 6px;
}

.card-progress-fill {
  height: 100%;
  border-radius: 2px;
  transition: width 0.4s ease;
  background: linear-gradient(90deg, #3b82f6, #60a5fa);
}

.card-progress-fill.completed {
  background: linear-gradient(90deg, #22c55e, #4ade80);
}

.card-progress-fill.failed {
  background: #ef4444;
}

.card-progress-fill.pending {
  background: #64748b;
}

/* Card Details */
.card-detail-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 0.78rem;
}

.card-variants {
  color: rgba(255, 255, 255, 0.5);
  font-family: 'Roboto Mono', monospace;
}

.card-time {
  color: rgba(255, 255, 255, 0.4);
  font-family: 'Roboto Mono', monospace;
}

.card-eta {
  color: rgba(34, 197, 94, 0.7);
}

.card-error {
  margin-top: 6px;
  font-size: 0.75rem;
  color: #fca5a5;
  background: rgba(239, 68, 68, 0.08);
  padding: 4px 8px;
  border-radius: 4px;
}

/* Summary Panel */
.summary-panel {
  margin: 1rem 0;
  padding: 1rem;
  background: rgba(34, 197, 94, 0.1);
  border: 1px solid rgba(34, 197, 94, 0.3);
  border-radius: 8px;
}

.summary-header {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-weight: 600;
  color: #86efac;
  margin-bottom: 0.75rem;
}

.summary-icon {
  font-size: 1.2rem;
}

.summary-content p {
  margin: 0 0 0.75rem;
  font-size: 0.9rem;
  color: rgba(255, 255, 255, 0.8);
}

.summary-option {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.85rem;
  color: rgba(255, 255, 255, 0.7);
  cursor: pointer;
}

.summary-option input[type="checkbox"] {
  accent-color: var(--yellow, #facc15);
}

.action-bar {
  display: flex;
  align-items: center;
  gap: 1rem;
  margin-bottom: 1.5rem;
}

.run-btn {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.75rem 1.5rem;
  background: var(--yellow, #facc15);
  border: none;
  border-radius: 8px;
  color: #000;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
}

.run-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid transparent;
  border-top-color: currentColor;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.error-text {
  color: var(--red, #ef4444);
  font-size: 0.85rem;
}

.cancel-btn {
  padding: 0.75rem 1.25rem;
  background: transparent;
  border: 1px solid var(--red, #ef4444);
  border-radius: 8px;
  color: var(--red, #ef4444);
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.cancel-btn:hover {
  background: rgba(239, 68, 68, 0.1);
}

.progress-container {
  margin-bottom: 1.5rem;
}

.progress-bar {
  height: 8px;
  background: var(--glass, rgba(255, 255, 255, 0.1));
  border-radius: 4px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--yellow, #facc15), #22c55e);
  border-radius: 4px;
  transition: width 0.3s ease;
}

.progress-info {
  display: flex;
  justify-content: space-between;
  margin-top: 0.5rem;
  font-size: 0.8rem;
  color: var(--text-dim, #94a3b8);
}

.index-title {
  font-size: 0.9rem;
  color: var(--text-dim, #94a3b8);
  margin: 1rem 0 0.5rem;
  font-weight: 500;
}

.index-title:first-child {
  margin-top: 0;
}

.chart-point.best-point {
  background: var(--yellow, #facc15);
  box-shadow: 0 0 8px var(--yellow, #facc15);
  z-index: 10;
}

.result-card {
  background: var(--glass, rgba(255, 255, 255, 0.05));
  border: 1px solid var(--border, #334155);
  border-radius: 12px;
  padding: 1.5rem;
}

.result-card h3 {
  margin: 0 0 1rem;
  font-size: 1rem;
  font-weight: 600;
}

/* Heatmap */
.heatmap-container {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.heatmap {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.heatmap-row {
  display: flex;
  gap: 2px;
}

.heatmap-cell {
  width: 32px;
  height: 32px;
  border-radius: 4px;
  cursor: pointer;
  transition: transform 0.1s;
}

.heatmap-cell:hover {
  transform: scale(1.1);
}

.heatmap-legend {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.75rem;
  color: var(--text-dim, #64748b);
}

.legend-gradient {
  width: 100px;
  height: 12px;
  background: linear-gradient(to right, var(--yellow, #facc15), var(--blue, #22d3ee));
  border-radius: 4px;
}

/* Indices Chart */
.indices-chart {
  padding: 1rem 0;
}

.index-bar-container {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.index-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.5rem 0.75rem;
  background: linear-gradient(to right, rgba(250, 204, 21, 0.3) var(--width), transparent var(--width));
  border: 1px solid var(--border, #334155);
  border-radius: 6px;
}

.index-name {
  font-family: monospace;
  font-size: 0.85rem;
}

.index-value {
  font-family: monospace;
  font-size: 0.8rem;
  color: var(--yellow, #facc15);
}

/* Morris Scatter */
.morris-scatter {
  position: relative;
  height: 250px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid var(--border, #334155);
  border-radius: 8px;
}

.scatter-point {
  position: absolute;
  width: 12px;
  height: 12px;
  background: var(--yellow, #facc15);
  border-radius: 50%;
  transform: translate(-50%, 50%);
}

.point-label {
  position: absolute;
  left: 18px;
  top: -4px;
  font-size: 0.7rem;
  white-space: nowrap;
  color: var(--text-dim, #94a3b8);
}

.axis-label {
  position: absolute;
  font-size: 0.75rem;
  color: var(--text-dim, #64748b);
}

.x-axis {
  bottom: 8px;
  left: 50%;
  transform: translateX(-50%);
}

.y-axis {
  left: 8px;
  top: 50%;
  transform: rotate(-90deg) translateX(-50%);
  transform-origin: left center;
}

/* Optimization Chart */
.optimization-chart {
  position: relative;
  height: 200px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid var(--border, #334155);
  border-radius: 8px;
  padding: 1rem;
}

.chart-point {
  position: absolute;
  width: 8px;
  height: 8px;
  background: var(--yellow, #facc15);
  border-radius: 50%;
  transform: translate(-50%, 50%);
}

.best-value {
  position: absolute;
  top: 0.5rem;
  right: 0.5rem;
  font-size: 0.8rem;
  color: var(--green, #22c55e);
  font-family: monospace;
}

.placeholder-note {
  margin: 1rem 0 0;
  font-size: 0.8rem;
  color: var(--text-dim, #64748b);
  font-style: italic;
  text-align: center;
}

/* History Table */
.history-card {
  margin-top: 2rem;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}

.data-table th,
.data-table td {
  padding: 0.75rem;
  text-align: left;
  border-bottom: 1px solid var(--border, #334155);
}

.data-table th {
  color: var(--text-dim, #64748b);
  font-weight: 600;
}

.status-badge {
  display: inline-block;
  padding: 0.25rem 0.5rem;
  border-radius: 4px;
  font-size: 0.75rem;
  font-weight: 500;
  background: var(--glass, rgba(255,255,255,0.1));
}

.status-badge.completed {
  color: var(--green, #22c55e);
  background: rgba(34, 197, 94, 0.1);
}
</style>
