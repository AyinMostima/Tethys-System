<script setup lang="ts">
/**
 * SiteSelector Component
 * 
 * Modal for selecting sites/directories before running analysis.
 * Allows users to pick specific audio directories within a project.
 */
import { ref, computed, onMounted } from 'vue'
import { useProjectsStore } from '@/stores/projects'
import { useSitesStore } from '@/stores/sites'

interface Props {
  visible?: boolean
}

withDefaults(defineProps<Props>(), {
  visible: false
})

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', siteIds: string[]): void
}>()

const projectsStore = useProjectsStore()
const sitesStore = useSitesStore()

// Local state - use global batch selection from sitesStore
const selectedSites = ref<string[]>([])
const selectAll = ref(true)

// Computed
const sites = computed(() => sitesStore.sites)
const hasSelection = computed(() => selectedSites.value.length > 0 || selectAll.value)

// Watch sites to update selection if selectAll is active (handles async loading)
import { watch } from 'vue'
watch(sites, (newSites) => {
  if (selectAll.value) {
    selectedSites.value = newSites.map(s => s.id)
  }
}, { deep: true })

// Actions
function toggleSelectAll() {
  selectAll.value = !selectAll.value
  if (selectAll.value) {
    selectedSites.value = sites.value.map(s => s.id)
  } else {
    selectedSites.value = []
  }
}

function toggleSite(siteId: string) {
  const index = selectedSites.value.indexOf(siteId)
  if (index >= 0) {
    selectedSites.value.splice(index, 1)
    selectAll.value = false
  } else {
    selectedSites.value.push(siteId)
  }
}

function handleConfirm() {
  // Save to global store first
  updateGlobalSelection()
  
  if (selectAll.value) {
    emit('confirm', sites.value.map(s => s.id))
  } else {
    emit('confirm', selectedSites.value)
  }
}

function handleClose() {
  // Save selection to global store before closing
  updateGlobalSelection()
  emit('close')
}

// Update global batch selection store
function updateGlobalSelection() {
  sitesStore.selectedForBatch.clear()
  selectedSites.value.forEach(id => sitesStore.selectedForBatch.add(id))
}

// Initialize - load from global batch selection
onMounted(() => {
  // Use global batch selection if available, otherwise select all
  if (sitesStore.selectedForBatch.size > 0) {
    selectedSites.value = Array.from(sitesStore.selectedForBatch)
    selectAll.value = selectedSites.value.length === sites.value.length
  } else {
    selectedSites.value = sites.value.map(s => s.id)
  }
})
</script>

<template>
  <Teleport to="body">
    <div v-if="visible" class="modal-overlay" @click.self="handleClose">
      <div class="modal-content">
        <div class="modal-header">
          <h2>Select Analysis Target</h2>
          <button class="close-btn" @click="handleClose">X</button>
        </div>

        <div class="modal-body">
          <!-- Current Project Info -->
          <div class="project-info" v-if="projectsStore.currentProject">
            <div class="info-row">
              <span class="label">Project:</span>
              <span class="value">{{ projectsStore.currentProject.name }}</span>
            </div>
            <div class="info-row">
              <span class="label">Audio Dir:</span>
              <span class="value path">{{ projectsStore.currentProject.audio_dir }}</span>
            </div>
            <div class="info-row">
              <span class="label">Total Files:</span>
              <span class="value">{{ projectsStore.currentProject.audio_file_count || '?' }}</span>
            </div>
          </div>

          <!-- Site Selection -->
          <div class="selection-section">
            <h3>Select Sites to Analyze</h3>
            
            <!-- Select All -->
            <div class="select-all-row" @click="toggleSelectAll">
              <input type="checkbox" :checked="selectAll" />
              <span>Select All ({{ sites.length }} sites)</span>
            </div>

            <!-- Sites List -->
            <div class="sites-list" v-if="sites.length > 0">
              <div 
                v-for="site in sites" 
                :key="site.id"
                class="site-item"
                :class="{ selected: selectedSites.includes(site.id) }"
                @click="toggleSite(site.id)"
              >
                <input type="checkbox" :checked="selectedSites.includes(site.id)" />
                <div class="site-info">
                  <span class="site-name">{{ site.name }}</span>
                  <span class="site-meta">{{ site.file_count }} files</span>
                </div>
              </div>
            </div>

            <!-- No Sites - Use Project Directory -->
            <div v-else class="no-sites">
              <p>No sites configured. Analysis will use the project's audio directory.</p>
              <div class="project-dir-info">
                <span class="label">Directory:</span>
                <span class="value">{{ projectsStore.currentProject?.audio_dir || 'Not set' }}</span>
              </div>
            </div>
          </div>
        </div>

        <div class="modal-footer">
          <button class="btn-secondary" @click="handleClose">Cancel</button>
          <button 
            class="btn-primary" 
            @click="handleConfirm"
            :disabled="!hasSelection && sites.length > 0"
          >
            Run Analysis
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.8);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-content {
  width: 90%;
  max-width: 500px;
  max-height: 80vh;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border-color, #334155);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 1.5rem;
  border-bottom: 1px solid var(--border-color, #334155);
}

.modal-header h2 {
  margin: 0;
  font-size: 1.1rem;
  color: var(--text-primary, #f1f5f9);
}

.close-btn {
  background: transparent;
  border: none;
  color: var(--text-secondary, #94a3b8);
  font-size: 1.2rem;
  cursor: pointer;
  padding: 0.25rem 0.5rem;
}

.close-btn:hover {
  color: var(--text-primary, #f1f5f9);
}

.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 1.5rem;
}

.project-info {
  background: rgba(0, 0, 0, 0.3);
  padding: 1rem;
  border-radius: 6px;
  margin-bottom: 1.5rem;
}

.info-row {
  display: flex;
  justify-content: space-between;
  padding: 0.5rem 0;
  font-size: 0.85rem;
}

.info-row .label {
  color: var(--text-secondary, #94a3b8);
}

.info-row .value {
  color: var(--text-primary, #f1f5f9);
  font-family: "Roboto Mono", monospace;
}

.info-row .value.path {
  font-size: 0.75rem;
  max-width: 60%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.selection-section h3 {
  font-size: 0.9rem;
  color: var(--text-secondary, #94a3b8);
  margin-bottom: 1rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.select-all-row {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem;
  background: rgba(250, 204, 21, 0.1);
  border: 1px solid var(--accent-primary, #facc15);
  border-radius: 6px;
  cursor: pointer;
  margin-bottom: 1rem;
}

.select-all-row span {
  font-size: 0.9rem;
  color: var(--text-primary, #f1f5f9);
}

.sites-list {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  max-height: 200px;
  overflow-y: auto;
}

.site-item {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  cursor: pointer;
  transition: border-color 0.2s;
}

.site-item:hover {
  border-color: var(--text-secondary, #94a3b8);
}

.site-item.selected {
  border-color: var(--accent-primary, #facc15);
  background: rgba(250, 204, 21, 0.05);
}

.site-info {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.site-name {
  font-size: 0.9rem;
  color: var(--text-primary, #f1f5f9);
}

.site-meta {
  font-size: 0.75rem;
  color: var(--text-secondary, #64748b);
}

.no-sites {
  padding: 1rem;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 6px;
  text-align: center;
}

.no-sites p {
  color: var(--text-secondary, #94a3b8);
  margin-bottom: 1rem;
}

.project-dir-info {
  font-size: 0.85rem;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
  padding: 1rem 1.5rem;
  border-top: 1px solid var(--border-color, #334155);
}

.btn-secondary {
  padding: 0.625rem 1.25rem;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 6px;
  cursor: pointer;
}

.btn-secondary:hover {
  border-color: var(--text-secondary, #94a3b8);
  color: var(--text-primary, #f1f5f9);
}

.btn-primary {
  padding: 0.625rem 1.25rem;
  background: var(--accent-primary, #facc15);
  color: var(--bg-primary, #0f172a);
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
