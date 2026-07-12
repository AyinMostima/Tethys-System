<script setup lang="ts">
/**
 * ProjectManager Component
 * 
 * Modal dialog for creating and managing Tethys projects.
 * Allows creating new projects with audio/output paths and selecting existing ones.
 */
import { ref, computed, onMounted } from 'vue'
import { useProjectsStore, type ProjectSummary } from '@/stores/projects'
import { useConfigStore } from '@/stores/config'
import { useI18n } from 'vue-i18n'
import DirectoryPicker from './DirectoryPicker.vue'
import { api } from '@/api/client'

const { t } = useI18n()

const props = withDefaults(defineProps<{
  visible: boolean
}>(), {
  visible: false
})

const emit = defineEmits<{
  'close': []
  'project-selected': [projectId: string]
}>()

const projectsStore = useProjectsStore()
const configStore = useConfigStore()

// Form state
const activeTab = ref<'create' | 'select'>('select')
const newProjectName = ref('')
const newAudioDir = ref('')
const newOutputDir = ref('')
const newProjectDir = ref('')
const audioValid = ref(false)
const outputValid = ref(false)
const projectValid = ref(false)
const isCreating = ref(false)
const importAudioFiles = ref(false) // Option to copy audio files to project folder
const isImporting = ref(false)

// Delete/Clear state
const showDeleteConfirm = ref(false)
const deleteProjectId = ref<string | null>(null)
const deleteProjectName = ref('')
const deleteFilesOption = ref(false)
const isClearingAll = ref(false)

// Computed
const canCreate = computed(() => {
  const nameOk = newProjectName.value.trim().length > 0
  const projectDirOk = newProjectDir.value.trim().length > 0 && projectValid.value
  
  // Audio and Output are optional. If they have text, they must be valid.
  const audioOk = !newAudioDir.value.trim() || audioValid.value
  const outputOk = !newOutputDir.value.trim() || outputValid.value
  
  return nameOk && projectDirOk && audioOk && outputOk
})

const hasProjects = computed(() => projectsStore.projects.length > 0)

// Load projects on mount
onMounted(async () => {
  await projectsStore.loadProjects()
  // If no projects, switch to create tab
  if (!hasProjects.value) {
    activeTab.value = 'create'
  }
})

// Actions
async function handleCreate() {
  if (!canCreate.value) return
  
  isCreating.value = true
  
  // Construct full project path: parentDir + projectName as subfolder
  const projectPath = `${newProjectDir.value.trim()}\\${newProjectName.value.trim()}`
  
  const project = await projectsStore.createProject({
    name: newProjectName.value.trim(),
    project_dir: projectPath,
    audio_dir: newAudioDir.value.trim() || undefined,
    output_dir: newOutputDir.value.trim() || undefined,
    config: configStore.config,  // Use current config as starting point
    preset_base: configStore.currentPreset || undefined
  })
  
  isCreating.value = false
  
  if (project) {
    emit('project-selected', project.id)
    emit('close')
    resetForm()
  }
}

async function handleSelect(project: ProjectSummary) {
  // Check for unsaved config changes before switching
  if (configStore.isDirty) {
    const confirmed = confirm('You have unsaved configuration changes. Discard and switch project?')
    if (!confirmed) return
  }
  
  // Use switchProject for proper state cleanup (prevents data leakage between projects)
  const success = await projectsStore.switchProject(project.id)
  if (success) {
    // Load project config into config store
    if (projectsStore.currentProject?.config) {
      configStore.config = projectsStore.currentProject.config as any
      configStore.isDirty = false  // Reset dirty flag after loading
    }
    emit('project-selected', project.id)
    emit('close')
  }
}

async function handleImport() {
  isImporting.value = true
  try {
    const response = await api.browseFolder()
    if (response.data?.selected && response.data.path) {
      const project = await projectsStore.importProject(response.data.path)
      if (project) {
        emit('project-selected', project.id)
        emit('close')
      }
    }
  } catch (e) {
    console.error('Import failed:', e)
  } finally {
    isImporting.value = false
  }
}

function promptDelete(projectId: string, projectName: string, event: Event) {
  event.stopPropagation()
  deleteProjectId.value = projectId
  deleteProjectName.value = projectName
  deleteFilesOption.value = false
  isClearingAll.value = false
  showDeleteConfirm.value = true
}

function promptClearAll() {
  deleteProjectId.value = null
  deleteProjectName.value = t('project.allProjects') || 'All Projects'
  deleteFilesOption.value = false
  isClearingAll.value = true
  showDeleteConfirm.value = true
}

async function confirmDelete() {
  if (isClearingAll.value) {
    // Clear All Logic
    // We iterate backwards or just loop through all IDs
    const projects = [...projectsStore.projects]
    for (const p of projects) {
        await projectsStore.deleteProject(p.id, deleteFilesOption.value)
    }
    showDeleteConfirm.value = false
    isClearingAll.value = false
  } else if (deleteProjectId.value) {
    await projectsStore.deleteProject(deleteProjectId.value, deleteFilesOption.value)
    showDeleteConfirm.value = false
    deleteProjectId.value = null
  }
}

function cancelDelete() {
  showDeleteConfirm.value = false
  deleteProjectId.value = null
  isClearingAll.value = false
}

// Auto-generate output dir when project name changes
function updateOutputDir() {
  // Auto-generation disabled for clean UI preference
}

function resetForm() {
  newProjectName.value = ''
  newAudioDir.value = ''
  newOutputDir.value = ''
  newProjectDir.value = ''
  audioValid.value = false
  outputValid.value = false
  projectValid.value = false
  importAudioFiles.value = false
}

function handleAudioValidated(result: any) {
  audioValid.value = result.valid
}

function handleOutputValidated(result: any) {
  outputValid.value = result.valid
}

function handleProjectValidated(result: any) {
  projectValid.value = result.valid
}

function formatDate(isoString: string): string {
  try {
    return new Date(isoString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    })
  } catch {
    return isoString
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="props.visible" class="modal-overlay" @click.self="$emit('close')">
      <div class="modal-container">
        <!-- Header -->
        <div class="modal-header">
          <h2>Project Manager</h2>
          <button class="close-btn" @click="$emit('close')">&times;</button>
        </div>

        <!-- Tabs -->
        <div class="tabs">
          <button 
            class="tab" 
            :class="{ active: activeTab === 'select' }"
            @click="activeTab = 'select'"
          >
            {{ t('project.openProject') }}
          </button>
          <button 
            class="tab" 
            :class="{ active: activeTab === 'create' }"
            @click="activeTab = 'create'"
          >
            {{ t('project.newProject') }}
          </button>
        </div>

        <!-- Content -->
        <div class="modal-content">
          <!-- Create Tab -->
          <div v-if="activeTab === 'create'" class="create-form">
            <!-- 1. Parent folder - where to create the project -->
            <DirectoryPicker
              v-model="newProjectDir"
              :label="t('project.projectLocation')"
              placeholder="e.g., C:\Projects"
              type="output"
              @validated="handleProjectValidated"
            />
            <small class="hint" style="margin-top: -1rem; margin-bottom: 0.5rem; opacity: 0.8;">
              {{ t('project.locationHint') }}
            </small>

            <!-- 2. Project name - will create subfolder with this name -->
            <div class="form-group">
              <label>{{ t('project.projectName') }}</label>
              <input 
                v-model="newProjectName"
                type="text"
                placeholder="e.g., Forest_Dawn_Study"
                class="text-input"
                @blur="updateOutputDir"
              />
              <small v-if="newProjectDir && newProjectName" class="hint path-preview">
                Project folder: {{ newProjectDir }}\{{ newProjectName }}
              </small>
            </div>

            <!-- 3. Audio source (optional) -->
            <DirectoryPicker
              v-model="newAudioDir"
              :label="t('project.audioDirectory')"
              placeholder="e.g., D:\Raw_Audio_Data"
              type="audio"
              @validated="handleAudioValidated"
            />

            <!-- 4. Results output (optional) -->
            <DirectoryPicker
              v-model="newOutputDir"
              :label="t('project.outputDirectory')"
              placeholder="e.g., E:\Analysis_Results"
              type="output"
              @validated="handleOutputValidated"
            />
            <small class="hint" style="margin-top: -1rem; margin-bottom: 0.5rem; opacity: 0.8;">
              {{ t('project.outputHint') }}
            </small>

            <div class="form-actions">
              <button 
                class="btn-primary"
                :disabled="!canCreate || isCreating"
                @click="handleCreate"
              >
                {{ isCreating ? t('project.creating') : t('project.createProject') }}
              </button>
            </div>

            <div v-if="projectsStore.error" class="error-message">
              {{ projectsStore.error }}
            </div>
          </div>

          <!-- Select Tab -->
          <div v-else class="project-list">
            <!-- Loading State -->
            <div v-if="projectsStore.isLoading" class="loading">
              {{ t('messages.loading') }}
            </div>
            
            <!-- Content (Valid when not loading) -->
            <template v-else>
              <!-- Global Actions (Always visible when loaded) -->
              <div class="list-actions">
                <button class="btn-clear" @click="promptClearAll" v-if="hasProjects">
                   {{ t('project.clearAll') || 'Clear List' }}
                </button>
                <button class="btn-import" @click="handleImport" :disabled="isImporting">
                   {{ isImporting ? t('messages.loading') : t('project.browseAndOpen') }}
                </button>
              </div>

              <!-- Error Message (If any) -->
              <div v-if="projectsStore.error" class="error-message" style="margin-bottom: 1rem;">
                {{ projectsStore.error }}
                <button class="btn-link" style="margin-left: 0.5rem;" @click="projectsStore.loadProjects">Retry</button>
              </div>
              
              <!-- Empty State -->
              <div v-if="!hasProjects" class="empty-state">
                <p>{{ t('project.noProjectsFound') }}</p>
                <button class="btn-link" @click="activeTab = 'create'">
                  {{ t('project.createFirstProject') }}
                </button>
              </div>

              <!-- Project Grid -->
              <div v-else class="projects-grid">
                <div 
                  v-for="project in projectsStore.projects"
                  :key="project.id"
                  class="project-card"
                  :class="{ selected: projectsStore.currentProjectId === project.id }"
                  @click="handleSelect(project)"
                >
                  <div class="project-header">
                    <h3 class="project-name">{{ project.name }}</h3>
                    <button 
                      class="delete-btn" 
                      title="Delete project"
                      @click="promptDelete(project.id, project.name, $event)"
                    >
                      &times;
                    </button>
                  </div>
                  
                  <div class="project-meta">
                    <div class="meta-item">
                      <span class="meta-label">Path:</span>
                      <span class="meta-value path" :title="project.project_dir">{{ project.project_dir }}</span>
                    </div>
                    <div class="meta-item" v-if="project.audio_dir">
                      <span class="meta-label">Audio:</span>
                      <span class="meta-value path">{{ project.audio_dir }}</span>
                    </div>
                    <div class="meta-row">
                      <div class="meta-item">
                        <span class="meta-label">Sites:</span>
                        <span class="meta-value" :class="{ 'has-data': (project.site_count ?? 0) > 0 }">{{ project.site_count ?? 0 }}</span>
                      </div>
                      <div class="meta-item">
                        <span class="meta-label">Files:</span>
                        <span class="meta-value" :class="{ 'has-data': (project.audio_file_count ?? 0) > 0 }">{{ project.audio_file_count ?? 0 }}</span>
                      </div>
                      <div class="meta-item" v-if="project.preset_base">
                        <span class="meta-label">Preset:</span>
                        <span class="meta-value">{{ project.preset_base }}</span>
                      </div>
                    </div>
                  </div>
                  
                  <div class="project-footer">
                    <span class="updated">Updated: {{ formatDate(project.updated_at) }}</span>
                    <span v-if="project.has_results" class="results-badge">[Results]</span>
                  </div>
                </div>
              </div>
            </template>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
  
  <!-- Delete Confirmation Modal -->
  <Teleport to="body">
    <div v-if="showDeleteConfirm" class="delete-overlay">
      <div class="delete-dialog">
        <h3>Delete Project</h3>
        <p>Are you sure you want to delete <strong>{{ deleteProjectName }}</strong>?</p>
        
        <div class="delete-option">
          <label>
            <input type="checkbox" v-model="deleteFilesOption" />
            Also delete output files
          </label>
          <small class="warning">This will permanently remove all analysis results!</small>
        </div>
        
        <div class="delete-actions">
          <button class="btn-cancel" @click="cancelDelete">Cancel</button>
          <button class="btn-delete" @click="confirmDelete">{{ isClearingAll ? t('project.deleteAll') : t('project.delete') }}</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
/* Modal Overlay */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.7);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-container {
  width: 90%;
  max-width: 700px;
  max-height: 80vh;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border-color, #334155);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1.25rem 1.5rem;
  border-bottom: 1px solid var(--border-color, #334155);
}

.modal-header h2 {
  margin: 0;
  font-size: 1.25rem;
  color: var(--text-primary, #f1f5f9);
}

.close-btn {
  background: none;
  border: none;
  font-size: 1.5rem;
  color: var(--text-secondary, #94a3b8);
  cursor: pointer;
  padding: 0;
  line-height: 1;
}

.close-btn:hover {
  color: var(--text-primary, #f1f5f9);
}

.tabs {
  display: flex;
  border-bottom: 1px solid var(--border-color, #334155);
}

.tab {
  flex: 1;
  padding: 1rem;
  background: none;
  border: none;
  color: var(--text-secondary, #94a3b8);
  font-size: 0.95rem;
  font-weight: 500;
  cursor: pointer;
  transition: color 0.2s, background 0.2s;
}

.tab:hover {
  background: rgba(255, 255, 255, 0.05);
}

.tab.active {
  color: var(--accent-primary, #facc15);
  border-bottom: 2px solid var(--accent-primary, #facc15);
  margin-bottom: -1px;
}

.modal-content {
  padding: 1.5rem;
  overflow-y: auto;
  flex: 1;
}

/* Create Form */
.create-form {
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.form-group label {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.text-input {
  padding: 0.75rem 1rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.95rem;
}

.text-input:focus {
  outline: none;
  border-color: var(--accent-primary, #facc15);
}

.form-actions {
  margin-top: 1rem;
}

.btn-primary {
  width: 100%;
  padding: 0.875rem;
  background: var(--accent-primary, #facc15);
  color: var(--bg-primary, #0f172a);
  border: none;
  border-radius: 8px;
  font-size: 1rem;
  font-weight: 600;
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

.error-message {
  padding: 0.75rem 1rem;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 6px;
  color: #ef4444;
  font-size: 0.9rem;
}

/* Project List */
.project-list {
  min-height: 200px;
  display: flex;
  flex-direction: column;
}

.list-actions {
  padding-bottom: 1rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.btn-import {
  padding: 0.625rem 1rem;
  background: var(--glass-light, rgba(255, 255, 255, 0.1));
  border: 1px dashed var(--accent-primary, #facc15);
  color: var(--accent-primary, #facc15);
  border-radius: 6px;
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-import:hover:not(:disabled) {
  background: rgba(250, 204, 21, 0.1);
  transform: translateY(-1px);
}

.btn-clear {
  padding: 0.625rem 1rem;
  background: transparent;
  color: var(--text-secondary, #94a3b8);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  font-size: 0.85rem;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-clear:hover {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
  border-color: #ef4444;
}

.loading, .empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 3rem;
  color: var(--text-secondary, #94a3b8);
}

.btn-link {
  background: none;
  border: none;
  color: var(--accent-primary, #facc15);
  cursor: pointer;
  font-size: 0.95rem;
  text-decoration: underline;
  margin-top: 0.5rem;
}

.projects-grid {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.project-card {
  padding: 1rem 1.25rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.2s, transform 0.1s;
}

.project-card:hover {
  border-color: var(--accent-primary, #facc15);
}

.project-card.selected {
  border-color: var(--accent-primary, #facc15);
  background: rgba(250, 204, 21, 0.05);
}

.project-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 0.75rem;
}

.project-name {
  margin: 0;
  font-size: 1.05rem;
  color: var(--text-primary, #f1f5f9);
}

.delete-btn {
  background: none;
  border: none;
  color: var(--text-secondary, #64748b);
  font-size: 1.25rem;
  cursor: pointer;
  padding: 0 0.25rem;
  line-height: 1;
}

.delete-btn:hover {
  color: #ef4444;
}

.project-meta {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  margin-bottom: 0.75rem;
}

.meta-item {
  display: flex;
  gap: 0.5rem;
  font-size: 0.85rem;
}

.meta-label {
  color: var(--text-secondary, #64748b);
  min-width: 50px;
}

.meta-value {
  color: var(--text-primary, #94a3b8);
}

.meta-value.has-data {
  color: #22c55e;
  font-weight: 600;
}

.meta-value.path {
  font-family: 'Consolas', monospace;
  font-size: 0.8rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 350px;
}

.meta-row {
  display: flex;
  gap: 1.5rem;
  flex-wrap: wrap;
}

.project-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: 0.5rem;
  border-top: 1px solid var(--border-color, #334155);
}

.updated {
  font-size: 0.8rem;
  color: var(--text-secondary, #64748b);
}

.results-badge {
  font-size: 0.75rem;
  color: #22c55e;
  font-weight: 600;
}

/* Hint text */
.hint {
  font-size: 0.75rem;
  color: var(--text-secondary, #64748b);
  margin-top: 0.25rem;
}

.path-preview {
  font-family: 'Consolas', monospace;
  color: var(--accent-primary, #facc15);
  background: rgba(250, 204, 21, 0.1);
  padding: 0.25rem 0.5rem;
  border-radius: 4px;
  display: inline-block;
  margin-top: 0.5rem;
}

/* Delete confirmation dialog */
.delete-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.85);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1100;
}

.delete-dialog {
  width: 90%;
  max-width: 400px;
  padding: 1.5rem;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid #ef4444;
  border-radius: 10px;
}

.delete-dialog h3 {
  margin: 0 0 1rem 0;
  color: #ef4444;
  font-size: 1.1rem;
}

.delete-dialog p {
  margin: 0 0 1rem 0;
  color: var(--text-primary, #f1f5f9);
}

.delete-option {
  margin: 1rem 0;
  padding: 0.75rem;
  background: rgba(239, 68, 68, 0.1);
  border-radius: 6px;
}

.delete-option label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.9rem;
  cursor: pointer;
}

.delete-option .warning {
  display: block;
  margin-top: 0.5rem;
  color: #ef4444;
  font-size: 0.75rem;
}

.delete-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
  margin-top: 1.5rem;
}

.btn-cancel {
  padding: 0.625rem 1.25rem;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 6px;
  cursor: pointer;
}

.btn-cancel:hover {
  border-color: var(--text-secondary, #94a3b8);
}

.btn-delete {
  padding: 0.625rem 1.25rem;
  background: #ef4444;
  color: white;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
}

.btn-delete:hover {
  background: #dc2626;
}
</style>
