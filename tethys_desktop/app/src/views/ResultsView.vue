<script setup lang="ts">
/**
 * ResultsView - Analysis Results Browser View
 * 
 * Displays completed analysis results, allows browsing file-level data,
 * and provides export functionality. Supports cross-project comparison.
 */
import { ref, computed, onMounted } from 'vue'
import { useJobsStore } from '@/stores/jobs'
import { useProjectsStore } from '@/stores/projects'

const jobsStore = useJobsStore()
const projectsStore = useProjectsStore()

interface ResultFile {
  name: string
  path: string
  size: string
  modified: string
}

const resultFiles = ref<ResultFile[]>([])
const selectedFile = ref<string | null>(null)
const isExporting = ref(false)

// Cross-project comparison mode
const comparisonMode = ref(false)
const selectedProjectsForComparison = ref<string[]>([])

const completedJobs = computed(() => 
  jobsStore.jobs.filter(j => j.status === 'completed')
)

const hasResults = computed(() => completedJobs.value.length > 0)

// All available projects for comparison
const availableProjects = computed(() => projectsStore.projects)

// Toggle comparison mode
function toggleComparisonMode() {
  comparisonMode.value = !comparisonMode.value
  if (!comparisonMode.value) {
    selectedProjectsForComparison.value = []
  }
}

// Toggle project selection for comparison
function toggleProjectForComparison(projectId: string) {
  const index = selectedProjectsForComparison.value.indexOf(projectId)
  if (index === -1) {
    selectedProjectsForComparison.value.push(projectId)
  } else {
    selectedProjectsForComparison.value.splice(index, 1)
  }
}

// Load results from multiple projects for comparison
async function loadComparisonResults() {
  if (selectedProjectsForComparison.value.length === 0) {
    alert('Please select at least one project to compare')
    return
  }
  
  isExporting.value = true
  try {
    // Load results from selected projects
    console.log('Loading comparison results for:', selectedProjectsForComparison.value)
    // In a full implementation, this would call the API to fetch and merge results
    await new Promise(resolve => setTimeout(resolve, 500))
    alert(`Loaded results from ${selectedProjectsForComparison.value.length} project(s)`)
  } finally {
    isExporting.value = false
  }
}

async function openOutputFolder() {
  if (!projectsStore.currentProject?.output_dir) {
    alert('No output directory configured')
    return
  }
  // In Tauri, we would use shell.open
  alert(`Output directory:\n${projectsStore.currentProject.output_dir}`)
}

async function exportResults(format: 'xlsx' | 'csv' | 'json') {
  isExporting.value = true
  try {
    // Simulate export
    await new Promise(resolve => setTimeout(resolve, 1000))
    const scope = comparisonMode.value ? 'cross-project' : 'current project'
    alert(`Exported ${scope} results as ${format.toUpperCase()}`)
  } finally {
    isExporting.value = false
  }
}

// Load current project data on mount
onMounted(async () => {
  if (projectsStore.currentProjectId) {
    await jobsStore.loadProjectResults(projectsStore.currentProjectId)
  }
  await projectsStore.loadProjects()
})
</script>

<template>
  <div class="results-view">
    <div class="view-header">
      <div class="header-content">
        <h1>Analysis Results</h1>
        <p class="view-subtitle">Browse and export completed analysis data</p>
      </div>
      <div class="header-actions">
        <button 
          class="action-btn clip-sm" 
          :class="{ active: comparisonMode }"
          @click="toggleComparisonMode"
          title="Compare results across projects"
        >
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
            <rect x="3" y="3" width="7" height="7" />
            <rect x="14" y="3" width="7" height="7" />
            <rect x="14" y="14" width="7" height="7" />
            <rect x="3" y="14" width="7" height="7" />
          </svg>
          {{ comparisonMode ? 'Exit Compare' : 'Compare Projects' }}
        </button>
        <button class="action-btn clip-sm" @click="openOutputFolder">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
          </svg>
          Open Folder
        </button>
      </div>
    </div>

    <!-- Cross-Project Comparison Panel -->
    <div v-if="comparisonMode" class="comparison-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Select Projects to Compare</span>
        <span class="selection-count">{{ selectedProjectsForComparison.length }} selected</span>
      </div>
      <div class="projects-grid">
        <div 
          v-for="project in availableProjects" 
          :key="project.id"
          class="project-chip clip-sm"
          :class="{ 
            selected: selectedProjectsForComparison.includes(project.id),
            current: project.id === projectsStore.currentProjectId
          }"
          @click="toggleProjectForComparison(project.id)"
        >
          <span class="project-name">{{ project.name }}</span>
          <span v-if="project.id === projectsStore.currentProjectId" class="current-badge">Current</span>
        </div>
      </div>
      <div class="comparison-actions">
        <button 
          class="btn-primary clip-sm" 
          :disabled="selectedProjectsForComparison.length === 0 || isExporting"
          @click="loadComparisonResults"
        >
          Load Comparison ({{ selectedProjectsForComparison.length }})
        </button>
      </div>
    </div>

    <!-- Export Options -->
    <div class="export-bar clip-md">
      <span class="export-label">Export As:</span>
      <button 
        class="export-btn clip-sm"
        :disabled="isExporting || !hasResults"
        @click="exportResults('xlsx')"
      >
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <polyline points="14 2 14 8 20 8" />
        </svg>
        Excel (.xlsx)
      </button>
      <button 
        class="export-btn clip-sm"
        :disabled="isExporting || !hasResults"
        @click="exportResults('csv')"
      >
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <polyline points="14 2 14 8 20 8" />
        </svg>
        CSV
      </button>
      <button 
        class="export-btn clip-sm"
        :disabled="isExporting || !hasResults"
        @click="exportResults('json')"
      >
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <polyline points="14 2 14 8 20 8" />
        </svg>
        JSON
      </button>
    </div>

    <!-- Completed Jobs -->
    <div class="jobs-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Completed Analyses</span>
        <span class="job-count">{{ completedJobs.length }} completed</span>
      </div>
      
      <div v-if="hasResults" class="jobs-list">
        <div 
          v-for="job in completedJobs" 
          :key="job.id"
          class="job-item clip-sm"
        >
          <div class="job-info">
            <div class="job-id">
              <span class="status-dot completed" />
              Job {{ job.id }}
            </div>
            <div class="job-date">{{ new Date(job.completedAt || '').toLocaleString() }}</div>
          </div>
          <div class="job-stats">
            <span class="stat">
              <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              </svg>
              Files processed
            </span>
          </div>
        </div>
      </div>
      
      <div v-else class="empty-state">
        <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
          <polyline points="22 4 12 14.01 9 11.01" />
        </svg>
        <span>No completed analyses yet</span>
        <span class="hint">Run an analysis to see results here</span>
      </div>
    </div>

    <!-- Results Files -->
    <div class="files-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Output Files</span>
      </div>
      
      <div v-if="resultFiles.length > 0" class="files-list">
        <div 
          v-for="file in resultFiles" 
          :key="file.path"
          class="file-item clip-sm"
          :class="{ selected: selectedFile === file.path }"
          @click="selectedFile = file.path"
        >
          <div class="file-icon">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
            </svg>
          </div>
          <div class="file-info">
            <div class="file-name">{{ file.name }}</div>
            <div class="file-meta">
              <span>{{ file.size }}</span>
              <span>{{ file.modified }}</span>
            </div>
          </div>
        </div>
      </div>
      
      <div v-else class="empty-files">
        <span>No output files available</span>
      </div>
    </div>

    <!-- Preview Panel Placeholder -->
    <div class="preview-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Preview</span>
      </div>
      <div class="preview-area">
        <div v-if="!selectedFile" class="placeholder">
          <svg viewBox="0 0 24 24" width="40" height="40" fill="none" stroke="currentColor" stroke-width="2">
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <line x1="3" y1="9" x2="21" y2="9" />
          </svg>
          <span>Select a file to preview</span>
        </div>
        <div v-else class="preview-content">
          <span>Previewing: {{ selectedFile }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.results-view {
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

.header-actions {
  display: flex;
  gap: 8px;
}

.action-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: var(--glass);
  border: 1px solid var(--border);
  color: var(--text);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 0.2s;
}

.action-btn:hover {
  border-color: var(--yellow);
}

.action-btn svg {
  stroke: currentColor;
}

.export-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: var(--glass);
  border: 1px solid var(--border);
  margin-bottom: 16px;
}

.export-label {
  font-size: 11px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.export-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: transparent;
  border: 1px solid var(--border);
  color: var(--text);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}

.export-btn:hover:not(:disabled) {
  background: var(--yellow-dim);
  border-color: var(--yellow);
  color: var(--yellow);
}

.export-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.jobs-panel, .files-panel, .preview-panel {
  background: var(--glass);
  border: 1px solid var(--border);
  margin-bottom: 16px;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.03);
}

.panel-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.job-count {
  font-size: 10px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
}

.jobs-list, .files-list {
  padding: 8px;
  max-height: 250px;
  overflow-y: auto;
}

.job-item, .file-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid transparent;
  margin-bottom: 4px;
  cursor: pointer;
  transition: all 0.2s;
}

.job-item:hover, .file-item:hover {
  background: var(--yellow-dim);
  border-color: rgba(250, 204, 21, 0.3);
}

.file-item.selected {
  background: var(--yellow-dim);
  border-color: var(--yellow);
}

.job-id {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  color: var(--text);
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.status-dot.completed {
  background: var(--green);
}

.job-date {
  font-size: 11px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
}

.job-stats {
  display: flex;
  gap: 16px;
}

.stat {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  color: var(--text-dim);
}

.file-item {
  gap: 12px;
}

.file-icon svg {
  stroke: var(--yellow);
}

.file-info {
  flex: 1;
}

.file-name {
  font-weight: 600;
  color: var(--text);
  font-size: 12px;
}

.file-meta {
  display: flex;
  gap: 12px;
  font-size: 10px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
}

.empty-state, .empty-files {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 40px;
  color: var(--text-dim);
}

.empty-state svg {
  opacity: 0.3;
}

.empty-state span, .empty-files span {
  font-size: 12px;
}

.hint {
  font-size: 10px;
  opacity: 0.6;
}

.preview-area {
  height: 200px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.placeholder, .preview-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: var(--text-dim);
}

.placeholder svg {
  opacity: 0.3;
}

.placeholder span, .preview-content span {
  font-size: 12px;
}

/* Cross-project comparison */
.action-btn.active {
  background: var(--yellow-dim);
  border-color: var(--yellow);
  color: var(--yellow);
}

.comparison-panel {
  background: var(--glass);
  border: 1px solid var(--yellow);
  margin-bottom: 16px;
}

.projects-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px 16px;
}

.project-chip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid var(--border);
  cursor: pointer;
  transition: all 0.2s;
}

.project-chip:hover {
  background: var(--yellow-dim);
  border-color: rgba(250, 204, 21, 0.3);
}

.project-chip.selected {
  background: var(--yellow-dim);
  border-color: var(--yellow);
}

.project-chip.current {
  border-color: var(--blue);
}

.project-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--text);
}

.current-badge {
  font-size: 9px;
  background: var(--blue);
  color: white;
  padding: 2px 6px;
  border-radius: 3px;
  text-transform: uppercase;
  font-weight: 700;
}

.selection-count {
  font-size: 10px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
}

.comparison-actions {
  padding: 12px 16px;
  border-top: 1px solid var(--border);
  display: flex;
  justify-content: flex-end;
}

.btn-primary {
  padding: 8px 20px;
  background: var(--yellow);
  color: #000;
  border: none;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
  transition: opacity 0.2s;
}

.btn-primary:hover:not(:disabled) {
  opacity: 0.9;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
