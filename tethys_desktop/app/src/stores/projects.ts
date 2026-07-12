/**
 * Projects Store
 * Manages Tethys project state including current selection, CRUD operations,
 * and synchronization with the backend API.
 */
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { api } from '@/api/client'

export interface Project {
  id: string
  name: string
  project_dir: string
  audio_dir?: string
  output_dir: string
  audio_sources: string[]
  config: Record<string, any>
  preset_base?: string
  created_at: string
  updated_at: string
  audio_file_count?: number
  has_results?: boolean
}

export interface ProjectSummary {
  id: string
  name: string
  project_dir: string
  audio_dir?: string
  output_dir: string
  audio_sources: string[]
  preset_base?: string
  created_at: string
  updated_at: string
  audio_file_count?: number
  has_results?: boolean
  site_count?: number
}

export const useProjectsStore = defineStore('projects', () => {
  // =========================================================================
  // State
  // =========================================================================
  
  const projects = ref<ProjectSummary[]>([])
  const currentProjectId = ref<string | null>(null)
  const currentProject = ref<Project | null>(null)
  const isLoading = ref(false)
  const error = ref<string | null>(null)

  // =========================================================================
  // Computed
  // =========================================================================

  const hasProject = computed(() => currentProject.value !== null)
  
  const projectCount = computed(() => projects.value.length)

  const recentProjects = computed(() => {
    return projects.value.slice(0, 5)
  })

  // =========================================================================
  // Actions
  // =========================================================================

  async function loadProjects() {
    isLoading.value = true
    error.value = null
    
    try {
      const response = await api.getProjects()
      if (response.data) {
        projects.value = response.data
      } else {
        error.value = response.error || 'Failed to load projects'
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
    } finally {
      isLoading.value = false
    }
  }

  async function createProject(data: {
    name: string
    project_dir: string
    audio_dir?: string
    output_dir?: string
    config?: Record<string, any>
    preset_base?: string
  }): Promise<Project | null> {
    isLoading.value = true
    error.value = null
    
    try {
      const response = await api.createProject(data)
      if (response.data) {
        // Refresh project list
        await loadProjects()
        // Select the new project
        await selectProject(response.data.id)
        return response.data
      } else {
        error.value = response.error || 'Failed to create project'
        return null
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return null
    } finally {
      isLoading.value = false
    }
  }

  async function importProject(projectDir: string): Promise<Project | null> {
    isLoading.value = true
    error.value = null
    
    try {
      const response = await api.importProject(projectDir)
      if (response.data) {
        await loadProjects()
        await selectProject(response.data.id)
        return response.data
      } else {
        error.value = response.error || 'Failed to import project'
        return null
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return null
    } finally {
      isLoading.value = false
    }
  }

  async function addAudioSource(path: string): Promise<boolean> {
    if (!currentProjectId.value) return false
    isLoading.value = true
    try {
      const response = await api.addAudioSource(currentProjectId.value, path)
      if (response.data) {
        currentProject.value = response.data
        return true
      }
      return false
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return false
    } finally {
      isLoading.value = false
    }
  }

  async function removeAudioSource(path: string): Promise<boolean> {
    if (!currentProjectId.value) return false
    isLoading.value = true
    try {
      const response = await api.removeAudioSource(currentProjectId.value, path)
      if (response.data) {
        currentProject.value = response.data
        return true
      }
      return false
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return false
    } finally {
      isLoading.value = false
    }
  }

  async function selectProject(projectId: string): Promise<boolean> {
    isLoading.value = true
    error.value = null
    
    try {
      // IMPORTANT: Clear all old project state before loading new project
      // This ensures projects don't share data
      _clearProjectState()
      
      const response = await api.getProject(projectId)
      if (response.data) {
        currentProjectId.value = projectId
        currentProject.value = response.data
        
        // Refresh project-specific data
        await _loadProjectSpecificData(projectId)
        
        return true
      } else {
        error.value = response.error || 'Failed to load project'
        return false
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return false
    } finally {
      isLoading.value = false
    }
  }

  /**
   * Clear all project-specific state.
   * Called before switching projects to ensure isolation.
   */
  function _clearProjectState() {
    console.log('[ProjectsStore] Clearing project state...')
    
    // Import stores lazily to avoid circular dependency
    const sitesStore = (window as any).__sitesStore
    const configStore = (window as any).__configStore
    const jobsStore = (window as any).__jobsStore
    
    // Clear sites using the proper method
    if (sitesStore && sitesStore.clearProjectData) {
      sitesStore.clearProjectData()
    }
    
    // Clear config (will be reloaded from project)
    if (configStore && configStore.resetConfig) {
      configStore.resetConfig()
    }
    
    // Clear jobs
    if (jobsStore && jobsStore.clearProjectData) {
      jobsStore.clearProjectData()
    }
  }

  /**
   * Load project-specific data after selecting a project.
   */
  async function _loadProjectSpecificData(projectId: string) {
    console.log('[ProjectsStore] _loadProjectSpecificData called with projectId:', projectId)
    // Import sites store
    const sitesStore = (window as any).__sitesStore
    console.log('[ProjectsStore] __sitesStore available:', !!sitesStore)
    console.log('[ProjectsStore] loadSitesForProject function available:', !!(sitesStore && sitesStore.loadSitesForProject))
    if (sitesStore && sitesStore.loadSitesForProject) {
      console.log('[ProjectsStore] Calling loadSitesForProject...')
      await sitesStore.loadSitesForProject(projectId)
      console.log('[ProjectsStore] loadSitesForProject completed')
    } else {
      console.warn('[ProjectsStore] Cannot load sites - store not available')
    }
  }

  async function updateProject(updates: Partial<Project>): Promise<boolean> {
    if (!currentProjectId.value) {
      error.value = 'No project selected'
      return false
    }
    
    isLoading.value = true
    error.value = null
    
    try {
      const response = await api.updateProject(currentProjectId.value, updates)
      if (response.data) {
        currentProject.value = response.data
        await loadProjects()
        return true
      } else {
        error.value = response.error || 'Failed to update project'
        return false
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return false
    } finally {
      isLoading.value = false
    }
  }

  async function deleteProject(projectId: string, deleteFiles: boolean = false): Promise<boolean> {
    isLoading.value = true
    error.value = null
    
    try {
      const response = await api.deleteProject(projectId, deleteFiles)
      if (response.status === 200 || !response.error) {
        // Clear current if deleted
        if (currentProjectId.value === projectId) {
          currentProjectId.value = null
          currentProject.value = null
        }
        await loadProjects()
        return true
      } else {
        error.value = response.error || 'Failed to delete project'
        return false
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return false
    } finally {
      isLoading.value = false
    }
  }

  async function saveConfig(config: Record<string, any>): Promise<boolean> {
    if (!currentProjectId.value) {
      error.value = 'No project selected'
      return false
    }
    
    try {
      const response = await api.saveProjectConfig(currentProjectId.value, config)
      if (response.data) {
        currentProject.value = response.data
        return true
      } else {
        error.value = response.error || 'Failed to save config'
        return false
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return false
    }
  }

  function clearSelection() {
    currentProjectId.value = null
    currentProject.value = null
  }

  /**
   * Clear all project-related state across all stores.
   * Call this when switching projects or creating a new project.
   */
  async function clearAllProjectState() {
    console.log('[ProjectsStore] Clearing all project state...')
    
    // Clear local state
    currentProjectId.value = null
    currentProject.value = null
    error.value = null
    
    // Clear other stores (lazy import to avoid circular dependencies)
    try {
      const { useJobsStore } = await import('./jobs')
      const jobsStore = useJobsStore()
      jobsStore.clearProjectData()
    } catch (e) {
      console.warn('[ProjectsStore] Could not clear jobs store:', e)
    }
    
    try {
      const { useSitesStore } = await import('./sites')
      const sitesStore = useSitesStore()
      sitesStore.clearProjectData()
    } catch (e) {
      console.warn('[ProjectsStore] Could not clear sites store:', e)
    }
    
    try {
      const { useConfigStore } = await import('./config')
      const configStore = useConfigStore()
      configStore.resetToDefault()
    } catch (e) {
      console.warn('[ProjectsStore] Could not reset config store:', e)
    }
    
    console.log('[ProjectsStore] All project state cleared')
  }

  /**
   * Switch to a different project with full state cleanup.
   * This ensures no data leaks between projects.
   */
  async function switchProject(projectId: string): Promise<boolean> {
    isLoading.value = true
    error.value = null
    
    try {
      // 1. Clear all existing state first
      await clearAllProjectState()
      
      // 2. Load the new project
      const response = await api.getProject(projectId)
      if (response.data) {
        currentProjectId.value = projectId
        currentProject.value = response.data
        
        // 3. Load project-specific data
        try {
          const { useSitesStore } = await import('./sites')
          const sitesStore = useSitesStore()
          // CRITICAL FIX: Use loadSitesForProject with projectId, not loadSites!
          await sitesStore.loadSitesForProject(projectId)
        } catch (e) {
          console.warn('[ProjectsStore] Could not load sites:', e)
        }
        
        console.log(`[ProjectsStore] Switched to project: ${response.data.name}`)
        return true
      } else {
        error.value = response.error || 'Failed to load project'
        return false
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Unknown error'
      return false
    } finally {
      isLoading.value = false
    }
  }

  function clearError() {
    error.value = null
  }

  // =========================================================================
  // Export
  // =========================================================================

  return {
    // State
    projects,
    currentProjectId,
    currentProject,
    isLoading,
    error,
    // Computed
    hasProject,
    projectCount,
    recentProjects,
    // Actions
    loadProjects,
    createProject,
    importProject,
    selectProject,
    updateProject,
    deleteProject,
    saveConfig,
    addAudioSource,
    removeAudioSource,
    clearSelection,
    clearAllProjectState,
    switchProject,
    clearError
  }
})
