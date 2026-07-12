<script setup lang="ts">
/**
 * ProjectSiteSelector - Hierarchical Project/Site Selection
 * 
 * Tree-style selector for navigating projects and their sites.
 * Used for cross-project analysis and batch operations.
 */
import { ref, computed, onMounted, watch } from 'vue'
import { api } from '@/api/client'
import { useProjectsStore } from '@/stores/projects'

const projectsStore = useProjectsStore()

interface Site {
  id: string
  name: string
  path?: string
  file_count?: number
}

interface ProjectNode {
  id: string
  name: string
  expanded: boolean
  sites: Site[]
}

const emit = defineEmits<{
  selectSite: [projectId: string, siteId: string, siteName: string]
  selectProject: [projectId: string, projectName: string]
}>()

const projects = ref<ProjectNode[]>([])
const isLoading = ref(false)
const searchQuery = ref('')
const selectedProjectId = ref<string | null>(null)
const selectedSiteId = ref<string | null>(null)

// Filtered projects based on search
const filteredProjects = computed(() => {
  if (!searchQuery.value.trim()) return projects.value
  
  const query = searchQuery.value.toLowerCase()
  return projects.value.filter(p => 
    p.name.toLowerCase().includes(query) ||
    p.sites.some(s => s.name.toLowerCase().includes(query))
  ).map(p => ({
    ...p,
    expanded: true, // Auto-expand when searching
    sites: p.sites.filter(s => 
      s.name.toLowerCase().includes(query) ||
      p.name.toLowerCase().includes(query)
    )
  }))
})

async function loadProjects() {
  isLoading.value = true
  try {
    const response = await api.getProjects()
    if (response.data) {
      projects.value = response.data.map(p => ({
        id: p.id || p.name,
        name: p.name,
        expanded: false,
        sites: (p.sites || []).map((s: any) => ({
          id: s.id || s.name,
          name: s.name,
          path: s.audio_dir || s.path,
          file_count: s.file_count
        }))
      }))
      
      // If store has current project, expand it
      if (projectsStore.currentProject) {
        const current = projects.value.find(p => p.id === projectsStore.currentProject?.id)
        if (current) current.expanded = true
      }
    }
  } catch (e) {
    console.error('Failed to load projects:', e)
  } finally {
    isLoading.value = false
  }
}

function toggleProject(project: ProjectNode) {
  project.expanded = !project.expanded
}

function selectProject(project: ProjectNode) {
  selectedProjectId.value = project.id
  selectedSiteId.value = null
  emit('selectProject', project.id, project.name)
}

function selectSite(project: ProjectNode, site: Site) {
  selectedProjectId.value = project.id
  selectedSiteId.value = site.id
  emit('selectSite', project.id, site.id, site.name)
}

onMounted(() => {
  loadProjects()
})

// Watch for store changes
watch(() => projectsStore.projects, () => {
  loadProjects()
}, { deep: true })
</script>

<template>
  <div class="project-site-selector">
    <div class="selector-header">
      <h3>Projects & Sites</h3>
      <button class="refresh-btn" @click="loadProjects" :disabled="isLoading">
        {{ isLoading ? '...' : 'Refresh' }}
      </button>
    </div>
    
    <!-- Search -->
    <div class="search-box">
      <input 
        v-model="searchQuery" 
        type="text" 
        placeholder="Search projects or sites..."
        class="search-input"
      />
    </div>
    
    <!-- Tree View -->
    <div class="tree-container">
      <div v-if="filteredProjects.length === 0" class="empty-state">
        <span v-if="isLoading">Loading...</span>
        <span v-else-if="searchQuery">No matches found</span>
        <span v-else>No projects available</span>
      </div>
      
      <div 
        v-for="project in filteredProjects" 
        :key="project.id"
        class="tree-node"
      >
        <!-- Project Row -->
        <div 
          class="project-row"
          :class="{ selected: selectedProjectId === project.id && !selectedSiteId }"
          @click="selectProject(project)"
        >
          <button 
            class="expand-btn"
            @click.stop="toggleProject(project)"
            :class="{ expanded: project.expanded }"
          >
            <svg viewBox="0 0 24 24" width="12" height="12">
              <polyline points="9 18 15 12 9 6" fill="none" stroke="currentColor" stroke-width="2"/>
            </svg>
          </button>
          
          <div class="node-icon project-icon">
            <svg viewBox="0 0 24 24" width="14" height="14">
              <path d="M3 3h18v18H3V3z" fill="none" stroke="currentColor" stroke-width="2"/>
              <path d="M3 9h18" stroke="currentColor" stroke-width="2"/>
            </svg>
          </div>
          
          <span class="node-name">{{ project.name }}</span>
          <span class="site-count">{{ project.sites.length }}</span>
        </div>
        
        <!-- Sites -->
        <div v-if="project.expanded" class="sites-container">
          <div 
            v-for="site in project.sites"
            :key="site.id"
            class="site-row"
            :class="{ selected: selectedSiteId === site.id }"
            @click="selectSite(project, site)"
          >
            <div class="node-icon site-icon">
              <svg viewBox="0 0 24 24" width="12" height="12">
                <circle cx="12" cy="12" r="3" fill="currentColor"/>
                <path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z" 
                  fill="none" stroke="currentColor" stroke-width="2"/>
              </svg>
            </div>
            <span class="node-name">{{ site.name }}</span>
            <span v-if="site.file_count" class="file-count">{{ site.file_count }} files</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.project-site-selector {
  background: var(--glass);
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
}

.selector-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.03);
}

.selector-header h3 {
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

.search-box {
  padding: 12px;
  border-bottom: 1px solid var(--border);
}

.search-input {
  width: 100%;
  padding: 8px 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text);
  font-size: 12px;
}

.search-input:focus {
  outline: none;
  border-color: var(--yellow);
}

.search-input::placeholder {
  color: var(--text-dim);
}

.tree-container {
  max-height: 400px;
  overflow-y: auto;
  padding: 8px 0;
}

.empty-state {
  padding: 32px;
  text-align: center;
  color: var(--text-dim);
  font-size: 12px;
}

.tree-node {
  margin-bottom: 2px;
}

.project-row, .site-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.project-row:hover, .site-row:hover {
  background: var(--yellow-dim);
}

.project-row.selected, .site-row.selected {
  background: rgba(250, 204, 21, 0.15);
  border-left: 3px solid var(--yellow);
}

.site-row {
  padding-left: 40px;
}

.expand-btn {
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: none;
  color: var(--text-dim);
  cursor: pointer;
  transition: transform 0.2s;
}

.expand-btn.expanded {
  transform: rotate(90deg);
}

.expand-btn:hover {
  color: var(--text);
}

.node-icon {
  display: flex;
  align-items: center;
  color: var(--text-dim);
}

.project-icon {
  color: var(--yellow);
}

.site-icon {
  color: var(--blue);
}

.node-name {
  flex: 1;
  font-size: 12px;
  color: var(--text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.site-count, .file-count {
  font-size: 10px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
  padding: 2px 6px;
  background: rgba(255, 255, 255, 0.05);
  border-radius: 3px;
}

.sites-container {
  animation: slideDown 0.2s ease;
}

@keyframes slideDown {
  from {
    opacity: 0;
    transform: translateY(-5px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
</style>
</script>
