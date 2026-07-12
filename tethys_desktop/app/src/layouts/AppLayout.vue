<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import TopBar from "@/components/TopBar.vue"
import LeftRail from "@/components/LeftRail.vue"
import RightRail from "@/components/RightRail.vue"
import BottomBar from "@/components/BottomBar.vue"
import ProjectManager from "@/components/ProjectManager.vue"
import SiteSelector from "@/components/SiteSelector.vue"
import AddSiteModal from "@/components/AddSiteModal.vue"
import ConfigPanel from "@/components/config/ConfigPanel.vue"
import ClearOutputsModal from "@/components/ClearOutputsModal.vue"
import { useJobsStore } from '@/stores/jobs'
import { useProjectsStore } from '@/stores/projects'
import { useSitesStore } from '@/stores/sites'
import { useConfigStore } from '@/stores/config'
import { api } from '@/api/client'

const router = useRouter()
const jobsStore = useJobsStore()
const projectsStore = useProjectsStore()
const sitesStore = useSitesStore()
const configStore = useConfigStore()

// Modal states
const showProjectManager = ref(false)
const showSiteSelector = ref(false)
const showConfigPanel = ref(false)
const showClearModal = ref(false)
const activePanel = ref<string | null>(null)

// Run options received from RightRail
const pendingRunOptions = ref<{
  runMode: "calculation" | "sensitivity" | "calculation_then_sensitivity";
} | null>(null)

// Sensitivity scheduling (run-after-calculation)
const pendingSensitivityAfter = ref<{ siteIds: string[]; method: string; projectId: string } | null>(null)

// Handle Run Analysis - show site selector first
function handleRunAnalysis(
  options?: {
    runMode: "calculation" | "sensitivity" | "calculation_then_sensitivity";
  },
) {
  if (!projectsStore.hasProject) {
    showProjectManager.value = true
    return
  }
  // Store options for use after site selection
  pendingRunOptions.value = options || null
  // Show site selector before running
  showSiteSelector.value = true
}

// When a calculation run finishes successfully, optionally start sensitivity runs.
watch(
  () => jobsStore.isAnalysisRunning,
  async (running, wasRunning) => {
    if (!wasRunning || running) return
    const pending = pendingSensitivityAfter.value
    if (!pending) return

    try {
      const relevant = jobsStore.jobs.filter(j => pending.siteIds.includes(j.siteId))
      const allCompleted = relevant.length > 0 && relevant.every(j => j.status === 'completed')
      if (!allCompleted) {
        jobsStore.appendLog('tethys_desktop: Skipping sensitivity-after run (calculation not fully completed).')
        pendingSensitivityAfter.value = null
        return
      }

      const project = projectsStore.currentProject
      if (!project) {
        jobsStore.appendLog('tethys_desktop: Skipping sensitivity-after run (no project).')
        pendingSensitivityAfter.value = null
        return
      }

      jobsStore.appendLog(`tethys_desktop: Starting sensitivity analysis after calculation (${pending.siteIds.length} site(s)).`)

      // Checkpoint info: log only, do not block.
      // The backend sensitivity_runner handles resume from checkpoint internally.
      jobsStore.appendLog(`tethys_desktop: Starting sensitivity analysis after calculation (${pending.siteIds.length} site(s)). Backend will resume from checkpoint if available.`)

      await jobsStore.runSensitivityBatch(pending.siteIds, {
        method: pending.method,
        projectId: pending.projectId
      })
    } finally {
      pendingSensitivityAfter.value = null
    }
  }
)

// Confirm analysis with selected sites
async function handleConfirmAnalysis(siteIds: string[]) {
  showSiteSelector.value = false
  
  if (siteIds.length === 0) {
    console.warn('No sites selected')
    return
  }
  
  const outputDir = projectsStore.currentProject?.output_dir || './output'

  // Run mode selection (RightRail): calculation vs sensitivity.
  // NOTE: Checkpoint auto-cancel is only applied to calculation runs by default.
  const runMode = pendingRunOptions.value?.runMode || 'calculation'
  const shouldChainSensitivity = runMode === 'calculation_then_sensitivity'
  
  // SAFETY: Force reset any stuck state before starting new analysis
  if (jobsStore.isAnalysisRunning) {
    console.warn('[AppLayout] Previous analysis state was stuck, forcing reset')
    jobsStore.forceReset()
  }
  
  // NOTE: Checkpoint guard removed. The backend orchestrator handles
  // checkpoint detection and resume internally. If checkpoints exist,
  // the backend will resume from where it left off.
  // === END CHECKPOINT NOTE ===
  if (runMode === 'sensitivity') {
    // NOTE: Checkpoint guard removed. The backend sensitivity_runner
    // handles checkpoint detection and resume internally.
    // If checkpoints exist, the backend will resume from where it left off.

    const method = configStore.config.analysis?.sensitivity?.method || 'grid'
    // Clear pending options before starting to avoid accidental reuse.
    pendingRunOptions.value = null
    await jobsStore.runSensitivityBatch(siteIds, {
      method,
      projectId: projectsStore.currentProject!.id
    })
    return
  }
  
  // Set running state BEFORE making API call
  jobsStore.isAnalysisRunning = true
  jobsStore.currentStatus = 'Starting batch analysis...'

  
  try {
    const response = await api.startMultiSiteBatch(
      siteIds,
      configStore.config,
      outputDir,
      projectsStore.currentProject!.id
    )
    
    if (response.data && response.data.jobs && response.data.jobs.length > 0) {
      console.log('Multi-site batch started:', response.data)
      
      // Track ALL jobs from multi-site batch response
      const allJobIds: string[] = []
      
      for (let i = 0; i < response.data.jobs.length; i++) {
        const jobData = response.data.jobs[i]
        const jobId = jobData.job_id || jobData.id
        const siteId = siteIds[i]
        const site = sitesStore.sites.find(s => s.id === siteId)
        
        // Add each job to store with site name
        jobsStore.jobs.push({
          id: jobId,
          siteId: siteId,
          siteName: site?.name || `Site ${i + 1}`,
          status: 'running',
          currentFile: 0,
          totalFiles: jobData.total_files || 0,
          currentBatch: 0,
          totalBatches: 1,
          startedAt: new Date().toISOString()
        })
        
        allJobIds.push(jobId)
      }
      
      // Set tracking for multi-job polling
      const firstJobId = allJobIds[0]
      jobsStore.currentJobId = firstJobId
      jobsStore.activeJobIds = allJobIds  // NEW: Track all jobs
      jobsStore.currentStatus = `Starting ${siteIds.length} site(s)...`
      
      // Start polling for status updates
      jobsStore.startPolling()

      // Schedule sensitivity AFTER calculation completes (do not run concurrently).
      if (shouldChainSensitivity) {
        const method = configStore.config.analysis?.sensitivity?.method || 'grid'
        pendingSensitivityAfter.value = {
          siteIds: [...siteIds],
          method,
          projectId: projectsStore.currentProject!.id
        }
        jobsStore.appendLog(`tethys_desktop: Sensitivity scheduled after calculation (method=${method}).`)
      }
      
      // Clear pending options
      pendingRunOptions.value = null
      
    } else if (response.error) {
      console.error('Failed to start batch:', response.error)
      jobsStore.currentStatus = `Error: ${response.error}`
      jobsStore.isAnalysisRunning = false
    } else if (response.data && response.data.jobs?.length === 0) {
      // No jobs created - sites may have no audio_dir configured
      console.warn('No jobs created - check if sites have audio directories')
      jobsStore.currentStatus = 'Error: No jobs started. Check site audio directories.'
      jobsStore.isAnalysisRunning = false
    } else {
      // Empty or unexpected response
      console.error('Unexpected response:', response)
      jobsStore.currentStatus = 'Error: Unexpected server response'
      jobsStore.isAnalysisRunning = false
    }
  } catch (e) {
    console.error('Batch start error:', e)
    const errorMsg = e instanceof Error ? e.message : 'Unknown error'
    // Check if it's a network error
    if (errorMsg.includes('fetch') || errorMsg.includes('network') || errorMsg === 'Failed to fetch') {
      jobsStore.currentStatus = 'Error: Cannot connect to backend. Is the API server running?'
    } else {
      jobsStore.currentStatus = `Error: ${errorMsg}`
    }
    jobsStore.isAnalysisRunning = false
  }
}


// Handle panel opening from LeftRail
function handleOpenPanel(panelId: string) {
  activePanel.value = panelId
  
  switch (panelId) {
    // Analysis views - navigate to routes (close config panel first)
    case 'dashboard':
      showConfigPanel.value = false
      router.push('/dashboard')
      break
    case 'acoustic':
      showConfigPanel.value = false
      router.push('/acoustic')
      break
    case 'species':
      showConfigPanel.value = false
      router.push('/species')
      break
    case 'events':
      showConfigPanel.value = false
      router.push('/events')
      break
    case 'ht':
      showConfigPanel.value = false
      router.push('/ht-metrics')
      break
    case 'sensitivity_viz':
      showConfigPanel.value = false
      router.push('/sensitivity-results')
      break
    
    // Config panels - show overlay
    case 'analyzers':
    case 'global':
    case 'presets':
    case 'sensitivity':
      showConfigPanel.value = true
      break
    
    // Batch process
    case 'batch':
      showConfigPanel.value = false
      router.push('/batch')
      break
    
    // I/O Manager
    case 'io-manager':
      showConfigPanel.value = false
      router.push('/io-manager')
      break
      
    default:
      console.log('Unknown panel:', panelId)
  }
}

// Close config panel
function handleCloseConfig() {
  showConfigPanel.value = false
  activePanel.value = null
}

// Handle right rail panel opening
function handleOpenRightPanel(panel: string) {
  switch (panel) {
    case 'results':
      router.push('/results')
      break
    default:
      console.log('Unknown right panel:', panel)
  }
}

// Handle export
function handleExport() {
  if (!projectsStore.hasProject) {
    alert('Please select a project first')
    return
  }
  // Open output directory in file explorer
  const outputDir = projectsStore.currentProject?.output_dir
  if (outputDir) {
    // For Tauri, we'd use shell.open. For web, just show the path
    alert(`Results are saved in:\n${outputDir}`)
  }
}

// Handle export results with metadata (lat/lon)
async function handleExportResults() {
  if (!projectsStore.hasProject || !projectsStore.currentProjectId) {
    alert('Please select a project first')
    return
  }
  
  try {
    // Default to pickle for speed and to avoid huge Excel writes on large projects.
    const response = await api.exportResultsWithMetadata(projectsStore.currentProjectId, 'pkl')
    if (response.data) {
      alert(`Exported successfully!\n\nFile: ${response.data.path}\nSites: ${response.data.site_count}\nRows: ${response.data.row_count}`)
    } else if (response.error) {
      alert(`Export failed: ${response.error}`)
    }
  } catch (e) {
    console.error('Export error:', e)
    alert(`Export failed: ${e instanceof Error ? e.message : 'Unknown error'}`)
  }
}

// Handle add site - can receive coordinates from map selection
function handleAddSite(lat?: number, lon?: number) {
  sitesStore.pendingLat = lat ?? 0
  sitesStore.pendingLon = lon ?? 0
  sitesStore.showAddSiteModal = true
}

// Handle site created
function handleSiteCreated(_siteId: string) {
  sitesStore.showAddSiteModal = false
  sitesStore.pendingLat = 0
  sitesStore.pendingLon = 0
}

// Handle site modal close
function handleSiteModalClose() {
  sitesStore.showAddSiteModal = false
  sitesStore.pendingLat = 0
  sitesStore.pendingLon = 0
}

// File Import Logic
const fileInputSites = ref<HTMLInputElement | null>(null)
const fileInputResults = ref<HTMLInputElement | null>(null)

function handleImportSites() {
  fileInputSites.value?.click()
}

function handleImportResults() {
  fileInputResults.value?.click()
}

async function onSiteFileSelected(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return

  if (!projectsStore.currentProject) {
    alert("Please select a project first")
    if (fileInputSites.value) fileInputSites.value.value = ''
    return
  }

  const fileType = file.name.endsWith('.xlsx') ? 'xlsx' : 'csv'
  const projectId = projectsStore.currentProject.id

  const reader = new FileReader()
  reader.onload = async (e) => {
    const content = e.target?.result as string
    if (!content) return
    const base64Content = content.split(",")[1]
    
    try {
      const response = await api.importSitesBatch(base64Content, fileType, projectId)
      if (response && response.data) {
         await sitesStore.loadSitesForProject(projectId)
         alert(`Imported ${response.data.imported || 0} sites successfully!`)
      } else {
         alert("Import failed or no sites found.")
      }
    } catch (err: any) {
      console.error(err)
      alert("Failed to import sites: " + (err.message || err))
    } finally {
      if (fileInputSites.value) fileInputSites.value.value = ''
    }
  }
  reader.readAsDataURL(file)
}

async function onResultFileSelected(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  
  if (!projectsStore.currentProject) {
    alert("Please select a project first")
    if (fileInputResults.value) fileInputResults.value.value = ''
    return
  }
  
  try {
    const projectId = projectsStore.currentProject.id
    await api.importProjectResults(projectId, file)
    await jobsStore.loadProjectResults(projectId)
    alert("Analysis results imported successfully!")
  } catch (err: any) {
    console.error(err)
    alert("Failed to import results: " + (err.message || err))
  } finally {
    if (fileInputResults.value) fileInputResults.value.value = ''
  }
}
</script>

<template>
  <!-- Background layers -->
  <div class="bg-layer bg-image"></div>
  <div class="bg-layer bg-gradient"></div>
  <div class="bg-layer bg-noise"></div>

  <!-- Main app grid -->
  <div class="app-layout">
    <TopBar />
    <LeftRail 
      @openPanel="handleOpenPanel"
      @openProjectManager="showProjectManager = true"
    />

    <main class="center-stage">
      <div class="mode-tabs">
        <RouterLink
          v-for="tab in ['/', '/dashboard', '/waveform', '/spectrogram', '/events', '/comparison']"
          :key="tab"
          :to="tab"
          class="mode-tab"
          :class="{ active: $route.path === tab }"
        >
          {{
            tab === "/"
              ? "World Map"
              : tab.slice(1).replace(/^\w/, (c) => c.toUpperCase())
          }}
        </RouterLink>
      </div>

      <div class="center-content">
        <!-- Config Panel overlay when active -->
        <ConfigPanel 
          v-if="showConfigPanel" 
          class="panel-overlay"
          :initial-tab="activePanel || undefined"
          @close="handleCloseConfig"
        />
        
        <!-- Normal router view -->
        <RouterView v-else />
      </div>
    </main>

    <RightRail 
      @runAnalysis="handleRunAnalysis"
      @openPanel="handleOpenRightPanel"
      @addSite="handleAddSite"
      @export="handleExport"
      @exportResults="handleExportResults"
      @clearOutputs="showClearModal = true"
      @importSites="handleImportSites"
      @importResults="handleImportResults"
    />
    <BottomBar />

    <!-- Hidden File Inputs -->
    <input
      ref="fileInputSites"
      type="file"
      accept=".csv,.xlsx"
      style="display: none"
      @change="onSiteFileSelected"
    />
    <input
      ref="fileInputResults"
      type="file"
      accept=".xlsx"
      style="display: none"
      @change="onResultFileSelected"
    />
  </div>
  
  <!-- Modals -->
  <ProjectManager
    :visible="showProjectManager"
    @close="showProjectManager = false"
    @project-created="showProjectManager = false"
    @project-selected="showProjectManager = false"
  />
  
  <SiteSelector
    :visible="showSiteSelector"
    @close="showSiteSelector = false"
    @confirm="handleConfirmAnalysis"
  />
  
  <AddSiteModal
    :visible="sitesStore.showAddSiteModal"
    :initial-lat="sitesStore.pendingLat"
    :initial-lon="sitesStore.pendingLon"
    @close="handleSiteModalClose"
    @site-created="handleSiteCreated"
  />
  
  <ClearOutputsModal
    :show="showClearModal"
    @close="showClearModal = false"
  />
</template>

<style scoped>
.app-layout {
  position: relative;
  z-index: 10;
  display: grid;
  grid-template-columns: var(--rail-width) 1fr var(--rail-width);
  grid-template-rows: var(--top-bar-height) 1fr var(--bottom-bar-height);
  height: 100vh;
}

.center-stage {
  position: relative;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.mode-tabs {
  display: flex;
  background: rgba(0, 0, 0, 0.7);
  border-bottom: 1px solid var(--border);
  padding: 0 12px;
}

.mode-tab {
  padding: 12px 24px;
  background: transparent;
  border: none;
  color: var(--text-dim);
  font-size: 13px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 1.5px;
  cursor: pointer;
  position: relative;
  transition: all 0.2s;
  text-decoration: none;
}

.mode-tab:hover {
  color: var(--text);
}

.mode-tab.active {
  color: var(--yellow);
}

.mode-tab.active::after {
  content: "";
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: var(--yellow);
}

.center-content {
  flex: 1;
  position: relative;
  overflow: hidden;
}

.panel-overlay {
  position: absolute;
  inset: 0;
  z-index: 50;
}
</style>
