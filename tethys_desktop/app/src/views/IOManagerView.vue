<script setup lang="ts">
/**
 * IOManagerView - Unified Input/Output Management Interface
 * 
 * Features:
 * - View all sites with their input/output directories
 * - Checkpoint status display and management
 * - Quick actions: open folders, reset checkpoint, clear outputs
 * - Batch operations support
 */
import { ref, computed, watch } from 'vue'
import { useSitesStore } from '@/stores/sites'
import { useProjectsStore } from '@/stores/projects'
import { api, type ClearScope } from '@/api/client'
import { joinPath, normalizePath, toWindowsPath, resolveSiteOutputDir } from '@/utils/paths'

const sitesStore = useSitesStore()
const projectsStore = useProjectsStore()

// Search and filter
const searchQuery = ref('')
const statusFilter = ref<'all' | 'ready' | 'nodata' | 'processing'>('all')
const clearScope = ref<ClearScope>('all')

const clearScopeLabelMap: Record<ClearScope, string> = {
  calculation: 'calculation outputs',
  sensitivity: 'sensitivity outputs',
  all: 'all outputs',
}

function getClearScopeLabel(scope: ClearScope): string {
  return clearScopeLabelMap[scope]
}

// Checkpoint data cache
interface CheckpointInfo {
  version: number
  processed_files: number
  last_batch_num: number
  completed_batches: number[]
  is_valid: boolean
}
const checkpointCache = ref<Record<string, CheckpointInfo>>({})
const loadingCheckpoints = ref<Set<string>>(new Set())

// Sensitivity checkpoint data cache (variant/iteration-level checkpoints)
interface SensitivityCheckpointInfo {
  exists: boolean
  completed_count: number
  total_evals?: number
  results_file?: string
  error?: string
}
const sensitivityCheckpointCache = ref<Record<string, SensitivityCheckpointInfo>>({})
const loadingSensitivityCheckpoints = ref<Set<string>>(new Set())

// Selected sites for batch operations
const selectedSites = ref<Set<string>>(new Set())
const selectAll = ref(false)

// Action states
const actionLoading = ref<Record<string, boolean>>({})
const actionMessage = ref<{ type: 'success' | 'error'; text: string } | null>(null)

// Filtered and sorted sites
const filteredSites = computed(() => {
  let sites = sitesStore.sites

  // Apply search filter
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    sites = sites.filter(s => 
      s.name.toLowerCase().includes(query) ||
      (s.audio_dir && s.audio_dir.toLowerCase().includes(query)) ||
      (s.output_dir && s.output_dir.toLowerCase().includes(query))
    )
  }

  // Apply status filter
  if (statusFilter.value !== 'all') {
    sites = sites.filter(s => {
      const status = s.status as string
      if (statusFilter.value === 'ready') return status === 'ready'
      if (statusFilter.value === 'nodata') return status === 'no_data'
      if (statusFilter.value === 'processing') return status === 'processing'
      return true
    })
  }

  return sites
})

// Toggle site selection
function toggleSiteSelection(siteId: string) {
  if (selectedSites.value.has(siteId)) {
    selectedSites.value.delete(siteId)
  } else {
    selectedSites.value.add(siteId)
  }
  selectedSites.value = new Set(selectedSites.value)
}

// Toggle all sites selection
function toggleSelectAll() {
  if (selectAll.value) {
    selectedSites.value = new Set()
    selectAll.value = false
  } else {
    selectedSites.value = new Set(filteredSites.value.map(s => s.id))
    selectAll.value = true
  }
}

// Load checkpoint status for a site
async function loadCheckpointStatus(siteId: string) {
  if (loadingCheckpoints.value.has(siteId)) return
  
  loadingCheckpoints.value.add(siteId)
  try {
    const response = await api.getSiteCheckpoint(siteId)
    if (response.error || !response.data) {
      throw new Error(response.error || 'Failed to load checkpoint status')
    }
    const data = response.data as Record<string, unknown>
    checkpointCache.value[siteId] = {
      version: (data.version as number) || 1,
      processed_files: (data.processed_files_count as number) || 0,
      last_batch_num: (data.last_batch_num as number) || 0,
      completed_batches: (data.completed_batches as number[]) || [],
      is_valid: data.exists !== false
    }
  } catch (e) {
    checkpointCache.value[siteId] = {
      version: 0,
      processed_files: 0,
      last_batch_num: 0,
      completed_batches: [],
      is_valid: false
    }
  } finally {
    loadingCheckpoints.value.delete(siteId)
    loadingCheckpoints.value = new Set(loadingCheckpoints.value)
  }
}

// Load sensitivity checkpoint status for a site
async function loadSensitivityCheckpointStatus(siteId: string) {
  if (loadingSensitivityCheckpoints.value.has(siteId)) return

  loadingSensitivityCheckpoints.value.add(siteId)
  try {
    const projectId = projectsStore.currentProject?.id
    const response = await api.getSensitivityCheckpoint(siteId, projectId)
    if (response.error || !response.data) {
      throw new Error(response.error || 'Failed to load sensitivity checkpoint')
    }
    const data = response.data as any
    sensitivityCheckpointCache.value[siteId] = {
      exists: data?.exists === true,
      completed_count: typeof data?.completed_count === 'number' ? data.completed_count : 0,
      total_evals: typeof data?.total_evals === 'number' ? data.total_evals : undefined,
      results_file: typeof data?.results_file === 'string' ? data.results_file : undefined,
      error: typeof data?.error === 'string' ? data.error : undefined,
    }
  } catch (e) {
    sensitivityCheckpointCache.value[siteId] = {
      exists: false,
      completed_count: 0,
      error: e instanceof Error ? e.message : String(e),
    }
  } finally {
    loadingSensitivityCheckpoints.value.delete(siteId)
    loadingSensitivityCheckpoints.value = new Set(loadingSensitivityCheckpoints.value)
  }
}

// Open folder in system explorer
// For output directories, create the folder if it doesn't exist
async function openFolder(path: string | undefined, type: 'input' | 'output') {
  const targetPath = path?.trim() || ''
  if (!targetPath) {
    showMessage('error', `No ${type} directory configured`)
    return
  }

  const loadingKey = `open-${type}`
  if (actionLoading.value[loadingKey]) return
  
  actionLoading.value[loadingKey] = true
  try {
    // For output folders, try to create the directory first if it doesn't exist
    if (type === 'output') {
      try {
        const createResponse = await api.createDirectory(targetPath)
        if (createResponse.error) {
          console.warn(`[IOManager] Failed to create ${type} folder before opening:`, createResponse.error)
        }
      } catch {
        // Ignore creation errors, the open call will report if path truly doesn't exist
      }
    }

    const validateResponse = await api.validatePath(targetPath)
    if (validateResponse.error || !validateResponse.data) {
      throw new Error(validateResponse.error || 'Failed to validate path')
    }
    const pathInfo = validateResponse.data
    if (!pathInfo.exists || !pathInfo.is_directory) {
      throw new Error(`${type} directory does not exist or is not a folder`)
    }
    
    const response = await api.openFolderInExplorer(targetPath)
    if (response.error || !response.data?.success) {
      throw new Error(response.error || 'Unknown error')
    }
    showMessage('success', `Opened ${type} folder`)
  } catch (e) {
    showMessage('error', `Error opening folder: ${e}`)
  } finally {
    actionLoading.value[loadingKey] = false
  }
}

// Reset checkpoint for a site
async function resetCheckpoint(siteId: string) {
  if (!confirm('Reset checkpoint for this site? This will mark all files as unprocessed.')) {
    return
  }
  
  actionLoading.value[`reset-${siteId}`] = true
  try {
    const result = await sitesStore.resetCheckpoint(siteId)
    if (!result) {
      throw new Error('Reset API returned empty response')
    }
    await loadCheckpointStatus(siteId)
    showMessage('success', 'Checkpoint reset successfully')
  } catch (e) {
    showMessage('error', `Failed to reset checkpoint: ${e}`)
  } finally {
    actionLoading.value[`reset-${siteId}`] = false
  }
}

// Reset sensitivity checkpoint for a site
async function resetSensitivityCheckpoint(siteId: string) {
  if (!confirm('Reset sensitivity checkpoint for this site? This will clear sensitivity progress and results.')) {
    return
  }

  actionLoading.value[`reset-sens-${siteId}`] = true
  try {
    const projectId = projectsStore.currentProject?.id
    await api.resetSensitivityCheckpoint(siteId, projectId)
    await loadSensitivityCheckpointStatus(siteId)
    showMessage('success', 'Sensitivity checkpoint reset successfully')
  } catch (e) {
    showMessage('error', `Failed to reset sensitivity checkpoint: ${e}`)
  } finally {
    actionLoading.value[`reset-sens-${siteId}`] = false
  }
}

// Clear outputs for a site
async function clearOutputs(siteId: string) {
  const scope = clearScope.value
  if (!confirm(`Clear ${getClearScopeLabel(scope)} for this site? This action cannot be undone.`)) {
    return
  }
  
  actionLoading.value[`clear-${siteId}`] = true
  try {
    const result = await sitesStore.clearOutputs(siteId, scope)
    if (!result) {
      throw new Error('Clear outputs API returned empty response')
    }
    if (result.errors && result.errors.length > 0) {
      throw new Error(result.errors.join('; '))
    }
    await verifyOutputDirectoryCleared(siteId, scope)
    await loadCheckpointStatus(siteId)
    await loadSensitivityCheckpointStatus(siteId)
    if ((result.files_removed || 0) === 0 && (result.dirs_removed || 0) === 0) {
      showMessage('success', `${getClearScopeLabel(scope)} already empty`)
    } else {
      showMessage('success', `Cleared ${getClearScopeLabel(scope)}: ${result.files_removed} files, ${result.dirs_removed} directories`)
    }
  } catch (e) {
    showMessage('error', `Failed to clear outputs: ${e}`)
  } finally {
    actionLoading.value[`clear-${siteId}`] = false
  }
}

// Batch operations
async function batchResetCheckpoints() {
  if (selectedSites.value.size === 0) {
    showMessage('error', 'No sites selected')
    return
  }
  
  if (!confirm(`Reset checkpoints for ${selectedSites.value.size} sites?`)) {
    return
  }
  
  actionLoading.value['batch-reset'] = true
  let successCount = 0
  let errorCount = 0
  
  try {
    for (const siteId of selectedSites.value) {
      try {
        const result = await sitesStore.resetCheckpoint(siteId)
        if (!result) {
          throw new Error('Reset API returned empty response')
        }
        successCount++
      } catch (e) {
        errorCount++
      }
    }
  } finally {
    actionLoading.value['batch-reset'] = false
  }
  
  showMessage(errorCount > 0 ? 'error' : 'success', `Reset: ${successCount} succeeded, ${errorCount} failed`)
  
  // Reload checkpoint status
  for (const siteId of selectedSites.value) {
    loadCheckpointStatus(siteId)
  }
}

async function batchClearOutputs() {
  if (selectedSites.value.size === 0) {
    showMessage('error', 'No sites selected')
    return
  }
  
  const scope = clearScope.value
  if (!confirm(`Clear ${getClearScopeLabel(scope)} for ${selectedSites.value.size} sites? This cannot be undone.`)) {
    return
  }
  
  actionLoading.value['batch-clear'] = true
  let successCount = 0
  let errorCount = 0
  
  try {
    for (const siteId of selectedSites.value) {
      try {
        const result = await sitesStore.clearOutputs(siteId, scope)
        if (!result) {
          throw new Error('Clear outputs API returned empty response')
        }
        if (result.errors && result.errors.length > 0) {
          throw new Error(result.errors.join('; '))
        }
        await verifyOutputDirectoryCleared(siteId, scope)
        await loadCheckpointStatus(siteId)
        await loadSensitivityCheckpointStatus(siteId)
        successCount++
      } catch (e) {
        errorCount++
      }
    }
  } finally {
    actionLoading.value['batch-clear'] = false
  }
  
  showMessage(
    errorCount > 0 ? 'error' : 'success',
    `Cleared ${getClearScopeLabel(scope)}: ${successCount} succeeded, ${errorCount} failed`
  )
}

// Show temporary message
function showMessage(type: 'success' | 'error', text: string) {
  actionMessage.value = { type, text }
  setTimeout(() => {
    actionMessage.value = null
  }, 3000)
}

// Get status color
function getStatusColor(status: string | undefined): string {
  switch (status) {
    case 'ready': return 'var(--green)'
    case 'completed': return 'var(--green)'
    case 'processing': return 'var(--blue)'
    case 'pending': return 'var(--yellow)'
    case 'no_data': return 'var(--yellow)'
    case 'error': return 'var(--red, #ef4444)'
    default: return 'var(--text-dim)'
  }
}

// Get status label
function getStatusLabel(status: string | undefined): string {
  switch (status) {
    case 'ready': return 'Ready'
    case 'completed': return 'Completed'
    case 'processing': return 'Processing'
    case 'pending': return 'Pending'
    case 'no_data': return 'No Data'
    case 'error': return 'Error'
    default: return status ? status.charAt(0).toUpperCase() + status.slice(1) : 'Pending'
  }
}

// Format file count
function formatFileCount(count: number | undefined): string {
  if (count === undefined || count === null) return '--'
  if (count >= 1000) return `${(count / 1000).toFixed(1)}k`
  return count.toString()
}

// Get full site output directory path - display in Windows style
function getSiteOutputDirPath(site: typeof sitesStore.sites[0]): string {
  const project = projectsStore.currentProject
  if (!project) {
    return site.output_dir ? normalizePath(site.output_dir) : ''
  }
  return resolveSiteOutputDir(site.output_dir, site.id, project.project_dir)
}

function getSiteOutputDir(site: typeof sitesStore.sites[0]): string {
  const outputPath = getSiteOutputDirPath(site)
  if (!outputPath) return projectsStore.currentProject ? '(not set)' : '(no project)'
  return toWindowsPath(outputPath)
}

function getSiteById(siteId: string) {
  return sitesStore.sites.find((site) => site.id === siteId)
}

// Get display path for audio directory (already absolute, just normalize to Windows style)
function getSiteAudioDirPath(site: typeof sitesStore.sites[0]): string {
  if (!site.audio_dir) return ''
  return normalizePath(site.audio_dir)
}

function getSiteAudioDir(site: typeof sitesStore.sites[0]): string {
  const audioPath = getSiteAudioDirPath(site)
  if (!audioPath) return '(not set)'
  return toWindowsPath(audioPath)
}

async function verifyOutputDirectoryCleared(siteId: string, scope: ClearScope): Promise<void> {
  const site = getSiteById(siteId)
  if (!site) {
    throw new Error('Site not found after clear operation')
  }

  const outputPath = getSiteOutputDirPath(site)
  if (!outputPath) {
    throw new Error('Output directory path is empty')
  }

  const listResponse = await api.listDirectory(outputPath, { recursive: false })
  if (listResponse.error) {
    throw new Error(`Failed to verify cleared output directory: ${listResponse.error}`)
  }

  const listData = listResponse.data as any
  // If directory is missing after clear, treat it as cleared.
  if (!listData?.exists) return
  if (listData?.is_directory !== true) {
    throw new Error('Output path exists but is not a directory')
  }

  if (scope === 'all') {
    const totalCount = typeof listData?.total_count === 'number' ? listData.total_count : 0
    if (totalCount > 0) {
      const items = Array.isArray(listData?.items) ? listData.items : []
      const preview = items.slice(0, 3).map((item: any) => item?.name || '(unknown)').join(', ')
      throw new Error(`Output directory is not empty after clear. Remaining items: ${preview}`)
    }
    return
  }

  const targetSubDir = scope === 'calculation' ? 'calculation' : 'sensitivity'
  const scopedPath = joinPath(outputPath, targetSubDir)
  const scopedListResponse = await api.listDirectory(scopedPath, { recursive: false })
  if (scopedListResponse.error) {
    throw new Error(`Failed to verify ${targetSubDir} output clear: ${scopedListResponse.error}`)
  }
  const scopedData = scopedListResponse.data as any
  if (!scopedData?.exists) {
    return
  }
  if (scopedData?.is_directory !== true) {
    throw new Error(`${targetSubDir} path exists but is not a directory`)
  }

  const scopedTotalCount = typeof scopedData?.total_count === 'number' ? scopedData.total_count : 0
  if (scopedTotalCount > 0) {
    const scopedItems = Array.isArray(scopedData?.items) ? scopedData.items : []
    const preview = scopedItems.slice(0, 3).map((item: any) => item?.name || '(unknown)').join(', ')
    throw new Error(`${targetSubDir} output is not empty after clear. Remaining items: ${preview}`)
  }
}

// Reload checkpoints when site IDs change (avoid deep watch loops on status updates).
watch(
  () => sitesStore.sites.map((site) => site.id),
  (siteIds) => {
    for (const siteId of siteIds) {
      if (!checkpointCache.value[siteId]) {
        void loadCheckpointStatus(siteId)
      }
      if (!sensitivityCheckpointCache.value[siteId]) {
        void loadSensitivityCheckpointStatus(siteId)
      }
    }
  },
  { immediate: true }
)
</script>

<template>
  <div class="io-manager-view">
    <!-- Header -->
    <div class="view-header">
      <div class="header-content">
        <h1>I/O Manager</h1>
        <p class="view-subtitle">Manage site inputs, outputs, and checkpoints</p>
      </div>
      <div class="header-stats">
        <div class="stat-item">
          <span class="stat-value">{{ sitesStore.sites.length }}</span>
          <span class="stat-label">Sites</span>
        </div>
        <div class="stat-item">
          <span class="stat-value">{{ selectedSites.size }}</span>
          <span class="stat-label">Selected</span>
        </div>
      </div>
    </div>

    <!-- Action Message Toast -->
    <Transition name="toast">
      <div v-if="actionMessage" class="toast-message" :class="actionMessage.type">
        {{ actionMessage.text }}
      </div>
    </Transition>

    <!-- Toolbar -->
    <div class="toolbar clip-md">
      <div class="toolbar-left">
        <div class="search-box">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="11" cy="11" r="8"/>
            <path d="M21 21l-4.35-4.35"/>
          </svg>
          <input 
            v-model="searchQuery" 
            type="text" 
            placeholder="Search sites..."
            class="search-input"
          />
        </div>
        
        <select v-model="statusFilter" class="status-filter">
          <option value="all">All Status</option>
          <option value="ready">Ready</option>
          <option value="nodata">No Data</option>
          <option value="processing">Processing</option>
        </select>

        <select v-model="clearScope" class="status-filter" title="Clear scope">
          <option value="calculation">Clear Scope: Calculation</option>
          <option value="sensitivity">Clear Scope: Sensitivity</option>
          <option value="all">Clear Scope: All</option>
        </select>
      </div>

      <div class="toolbar-right">
        <!-- Batch Actions -->
        <button 
          class="batch-btn" 
          :disabled="selectedSites.size === 0 || actionLoading['batch-reset']"
          @click="batchResetCheckpoints"
        >
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>
            <path d="M3 3v5h5"/>
          </svg>
          Reset Selected
        </button>
        <button 
          class="batch-btn danger" 
          :title="`Clear ${getClearScopeLabel(clearScope)} for selected sites`"
          :disabled="selectedSites.size === 0 || actionLoading['batch-clear']"
          @click="batchClearOutputs"
        >
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
            <polyline points="3 6 5 6 21 6"/>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
          </svg>
          Clear Selected
        </button>
      </div>
    </div>

    <!-- Sites Table -->
    <div class="sites-table-container clip-md">
      <table class="sites-table">
        <thead>
          <tr>
            <th class="col-checkbox">
              <input 
                type="checkbox" 
                :checked="selectAll" 
                @change="toggleSelectAll"
              />
            </th>
            <th class="col-site">Site</th>
            <th class="col-status">Status</th>
            <th class="col-input">Input Directory</th>
            <th class="col-output">Output Directory</th>
            <th class="col-checkpoint">Checkpoint</th>
            <th class="col-actions">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr 
            v-for="site in filteredSites" 
            :key="site.id"
            :class="{ selected: selectedSites.has(site.id) }"
          >
            <td class="col-checkbox">
              <input 
                type="checkbox" 
                :checked="selectedSites.has(site.id)"
                @change="toggleSiteSelection(site.id)"
              />
            </td>
            <td class="col-site">
              <div class="site-name">{{ site.name }}</div>
              <div class="site-id">{{ site.id }}</div>
            </td>
            <td class="col-status">
              <span class="status-badge" :style="{ color: getStatusColor(site.status) }">
                <span class="status-dot" :style="{ background: getStatusColor(site.status) }"></span>
                {{ getStatusLabel(site.status) }}
              </span>
            </td>
            <td class="col-input">
              <div class="dir-cell">
                <span class="dir-path" :title="getSiteAudioDir(site)">
                  {{ getSiteAudioDir(site) }}
                </span>
                <div class="dir-info">
                  <span class="file-count">{{ formatFileCount(site.file_count) }} files</span>
                  <button 
                    class="icon-btn" 
                    title="Open input folder"
                    @click="openFolder(getSiteAudioDirPath(site), 'input')"
                    :disabled="!site.audio_dir || actionLoading['open-input']"
                  >
                    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
                    </svg>
                  </button>
                </div>
              </div>
            </td>
            <td class="col-output">
              <div class="dir-cell">
                <span class="dir-path" :title="getSiteOutputDir(site)">
                  {{ getSiteOutputDir(site) }}
                </span>
                <div class="dir-info">
                  <button 
                    class="icon-btn" 
                    title="Open output folder"
                    @click="openFolder(getSiteOutputDirPath(site), 'output')"
                    :disabled="!projectsStore.currentProject || !getSiteOutputDirPath(site) || actionLoading['open-output']"
                  >
                    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
                    </svg>
                  </button>
                </div>
              </div>
            </td>
            <td class="col-checkpoint">
              <div class="checkpoint-cell">
                <template v-if="loadingCheckpoints.has(site.id) || loadingSensitivityCheckpoints.has(site.id)">
                  <span class="loading-spinner"></span>
                </template>
                <template v-else>
                  <div class="checkpoint-info">
                    <span v-if="checkpointCache[site.id]" class="checkpoint-files">
                      Analysis: {{ checkpointCache[site.id].processed_files }} processed
                    </span>
                    <span v-else class="no-checkpoint">Analysis: none</span>
                    <span v-if="checkpointCache[site.id]" class="checkpoint-batches">
                      Batch {{ checkpointCache[site.id].last_batch_num }}
                    </span>

                    <span v-if="sensitivityCheckpointCache[site.id]?.exists" class="checkpoint-files">
                      Sensitivity: {{ sensitivityCheckpointCache[site.id].completed_count }}<span v-if="typeof sensitivityCheckpointCache[site.id].total_evals === 'number'">/{{ sensitivityCheckpointCache[site.id].total_evals }}</span>
                    </span>
                    <span v-else class="no-checkpoint">Sensitivity: none</span>
                  </div>
                </template>
              </div>
            </td>
            <td class="col-actions">
              <div class="action-buttons">
                <button 
                  class="action-btn reset"
                  title="Reset checkpoint"
                  :disabled="actionLoading[`reset-${site.id}`]"
                  @click="resetCheckpoint(site.id)"
                >
                  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>
                    <path d="M3 3v5h5"/>
                  </svg>
                </button>
                <button 
                  class="action-btn reset sens"
                  title="Reset sensitivity checkpoint"
                  :disabled="actionLoading[`reset-sens-${site.id}`]"
                  @click="resetSensitivityCheckpoint(site.id)"
                >
                  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M21 12a9 9 0 1 1-3.1-6.8"/>
                    <path d="M21 3v6h-6"/>
                  </svg>
                </button>
                <button 
                  class="action-btn clear"
                  :title="`Clear ${getClearScopeLabel(clearScope)}`"
                  :disabled="actionLoading[`clear-${site.id}`]"
                  @click="clearOutputs(site.id)"
                >
                  <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                    <polyline points="3 6 5 6 21 6"/>
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                  </svg>
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>

      <!-- Empty State -->
      <div v-if="filteredSites.length === 0" class="empty-state">
        <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
        </svg>
        <span v-if="searchQuery || statusFilter !== 'all'">
          No sites match the current filters
        </span>
        <span v-else>
          No sites configured. Add sites from the project settings.
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.io-manager-view {
  padding: 20px;
  overflow-y: auto;
  height: 100%;
}

.view-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 20px;
}

.header-content h1 {
  font-size: 1.5rem;
  font-weight: 700;
  color: var(--text);
  margin: 0 0 4px;
}

.view-subtitle {
  font-size: 0.85rem;
  color: var(--text-dim);
  margin: 0;
}

.header-stats {
  display: flex;
  gap: 24px;
}

.stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.stat-value {
  font-family: 'Roboto Mono', monospace;
  font-size: 1.5rem;
  font-weight: 700;
  color: var(--yellow);
}

.stat-label {
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

/* Toast Message */
.toast-message {
  position: fixed;
  top: 20px;
  right: 20px;
  padding: 12px 20px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  z-index: 1000;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
}

.toast-message.success {
  background: var(--green);
  color: #000;
}

.toast-message.error {
  background: var(--red);
  color: #fff;
}

.toast-enter-active,
.toast-leave-active {
  transition: all 0.3s ease;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(-20px);
}

/* Toolbar */
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: var(--glass);
  border: 1px solid var(--border);
  margin-bottom: 16px;
}

.toolbar-left {
  display: flex;
  gap: 12px;
  align-items: center;
}

.toolbar-right {
  display: flex;
  gap: 8px;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid var(--border);
  border-radius: 6px;
}

.search-box svg {
  color: var(--text-dim);
}

.search-input {
  background: transparent;
  border: none;
  color: var(--text);
  font-size: 13px;
  outline: none;
  width: 200px;
}

.search-input::placeholder {
  color: var(--text-dim);
}

.status-filter {
  padding: 8px 12px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text);
  font-size: 13px;
  cursor: pointer;
}

.batch-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.batch-btn:hover:not(:disabled) {
  border-color: var(--yellow);
  color: var(--yellow);
}

.batch-btn.danger:hover:not(:disabled) {
  border-color: var(--red);
  color: var(--red);
}

.batch-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Table */
.sites-table-container {
  background: var(--glass);
  border: 1px solid var(--border);
  overflow: hidden;
}

.sites-table {
  width: 100%;
  border-collapse: collapse;
}

.sites-table thead {
  background: rgba(250, 204, 21, 0.05);
}

.sites-table th {
  padding: 12px 16px;
  text-align: left;
  font-size: 10px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  border-bottom: 1px solid var(--border);
}

.sites-table td {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  font-size: 13px;
  color: var(--text);
}

.sites-table tbody tr:hover {
  background: rgba(255, 255, 255, 0.02);
}

.sites-table tbody tr.selected {
  background: rgba(250, 204, 21, 0.1);
}

/* Column widths */
.col-checkbox { width: 40px; }
.col-site { width: 180px; }
.col-status { width: 100px; }
.col-input { width: 22%; }
.col-output { width: 22%; }
.col-checkpoint { width: 140px; }
.col-actions { width: 100px; }

/* Checkbox styling */
.sites-table input[type="checkbox"] {
  width: 16px;
  height: 16px;
  cursor: pointer;
  accent-color: var(--yellow);
}

/* Site cell */
.site-name {
  font-weight: 600;
  color: var(--text);
}

.site-id {
  font-size: 10px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
}

/* Status badge */
.status-badge {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 600;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

/* Directory cell */
.dir-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.dir-path {
  font-family: 'Roboto Mono', monospace;
  font-size: 11px;
  color: var(--text-dim);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 200px;
}

.dir-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.file-count {
  font-size: 10px;
  color: var(--text-dim);
}

.icon-btn {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text-dim);
  cursor: pointer;
  transition: all 0.2s;
}

.icon-btn:hover:not(:disabled) {
  border-color: var(--yellow);
  color: var(--yellow);
}

.icon-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

/* Checkpoint cell */
.checkpoint-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.checkpoint-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.checkpoint-files {
  font-size: 12px;
  color: var(--green);
}

.checkpoint-batches {
  font-size: 10px;
  color: var(--text-dim);
}

.no-checkpoint {
  font-size: 11px;
  color: var(--text-dim);
  font-style: italic;
}

.loading-spinner {
  width: 16px;
  height: 16px;
  border: 2px solid var(--border);
  border-top-color: var(--yellow);
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

/* Action buttons */
.action-buttons {
  display: flex;
  gap: 6px;
}

.action-btn {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text-dim);
  cursor: pointer;
  transition: all 0.2s;
}

.action-btn.reset:hover:not(:disabled) {
  border-color: var(--blue);
  color: var(--blue);
  background: rgba(34, 211, 238, 0.1);
}

.action-btn.clear:hover:not(:disabled) {
  border-color: var(--red);
  color: var(--red);
  background: rgba(239, 68, 68, 0.1);
}

.action-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Empty state */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 60px 20px;
  color: var(--text-dim);
}

.empty-state svg {
  opacity: 0.3;
}

.empty-state span {
  font-size: 13px;
}
</style>
