<script setup lang="ts">
/**
 * ClearOutputsModal - Modal for clearing analysis outputs and checkpoints
 * 
 * Supports single site and batch clearing with site selection.
 * Styled to match existing EDS-Scientific UI pattern.
 */
import { ref, computed } from 'vue';
import { useSitesStore } from '@/stores/sites';
import { api } from '@/api/client';

const sitesStore = useSitesStore();

defineProps<{
  show: boolean;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
}>();

const isClearing = ref(false);
const clearMode = ref<'selected' | 'all'>('selected');
const selectedIds = ref<Set<string>>(new Set());

// Initialize with currently selected site
if (sitesStore.selectedSite) {
  selectedIds.value.add(sitesStore.selectedSite.id);
}

const canClear = computed(() => {
  if (clearMode.value === 'all') {
    return sitesStore.sites.length > 0;
  }
  return selectedIds.value.size > 0;
});

function toggleSite(siteId: string) {
  if (selectedIds.value.has(siteId)) {
    selectedIds.value.delete(siteId);
  } else {
    selectedIds.value.add(siteId);
  }
}

function selectAll() {
  sitesStore.sites.forEach(s => selectedIds.value.add(s.id));
}

function deselectAll() {
  selectedIds.value.clear();
}

async function handleClear() {
  isClearing.value = true;
  
  try {
    let result;
    
    if (clearMode.value === 'all') {
      const allIds = sitesStore.sites.map(s => s.id);
      result = await api.clearOutputsBatch(allIds);
    } else if (selectedIds.value.size === 1) {
      const siteId = Array.from(selectedIds.value)[0];
      result = await api.clearSiteOutputs(siteId);
    } else {
      result = await api.clearOutputsBatch(Array.from(selectedIds.value));
    }
    
    if (result.data) {
      // Reload sites to update statuses
      await sitesStore.loadSites();
      alert(result.data.message);
      emit('close');
    } else {
      alert('Failed to clear: ' + (result.error || 'Unknown error'));
    }
  } catch (e) {
    alert('Error clearing outputs: ' + e);
  } finally {
    isClearing.value = false;
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="show" class="modal-overlay" @click.self="emit('close')">
      <div class="modal-content clip-md">
        <div class="modal-header">
          <h2>Clear Outputs</h2>
          <button class="close-btn" @click="emit('close')">
            <svg viewBox="0 0 24 24" width="18" height="18">
              <line x1="18" y1="6" x2="6" y2="18" stroke="currentColor" stroke-width="2"/>
              <line x1="6" y1="6" x2="18" y2="18" stroke="currentColor" stroke-width="2"/>
            </svg>
          </button>
        </div>
        
        <div class="modal-body">
          <p class="description">
            Remove analysis output files and checkpoint files. This action cannot be undone.
          </p>
          
          <!-- Mode Selection -->
          <div class="mode-selector">
            <button 
              class="mode-btn clip-sm"
              :class="{ active: clearMode === 'selected' }"
              @click="clearMode = 'selected'"
            >
              <svg viewBox="0 0 24 24" width="16" height="16">
                <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2"/>
              </svg>
              Selected Sites
            </button>
            <button 
              class="mode-btn clip-sm"
              :class="{ active: clearMode === 'all' }"
              @click="clearMode = 'all'"
            >
              <svg viewBox="0 0 24 24" width="16" height="16">
                <rect x="3" y="3" width="18" height="18" rx="2" fill="none" stroke="currentColor" stroke-width="2"/>
              </svg>
              All Sites
            </button>
          </div>
          
          <!-- Site Selection List -->
          <div v-if="clearMode === 'selected'" class="site-list">
            <div class="list-header">
              <span>Select sites to clear ({{ selectedIds.size }} selected)</span>
              <div class="list-actions">
                <button @click="selectAll">All</button>
                <button @click="deselectAll">None</button>
              </div>
            </div>
            
            <div class="site-items">
              <label 
                v-for="site in sitesStore.sites" 
                :key="site.id"
                class="site-item clip-sm"
                :class="{ checked: selectedIds.has(site.id) }"
              >
                <input 
                  type="checkbox"
                  :checked="selectedIds.has(site.id)"
                  @change="toggleSite(site.id)"
                />
                <span class="site-name">{{ site.name }}</span>
                <span class="site-status" :class="site.status">{{ site.status || 'pending' }}</span>
                <span class="site-files mono">{{ site.file_count }} files</span>
              </label>
            </div>
          </div>
          
          <!-- All Sites Warning -->
          <div v-else class="all-warning glass-panel clip-sm">
            <svg viewBox="0 0 24 24" width="24" height="24">
              <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" fill="none" stroke="currentColor" stroke-width="2"/>
              <line x1="12" y1="9" x2="12" y2="13" stroke="currentColor" stroke-width="2"/>
              <line x1="12" y1="17" x2="12.01" y2="17" stroke="currentColor" stroke-width="2"/>
            </svg>
            <div>
              <strong>Clear all {{ sitesStore.sites.length }} sites</strong>
              <p>This will remove outputs from every site in the project.</p>
            </div>
          </div>
        </div>
        
        <div class="modal-footer">
          <button class="btn btn-secondary clip-sm" @click="emit('close')">Cancel</button>
          <button 
            class="btn btn-danger clip-sm"
            :disabled="!canClear || isClearing"
            @click="handleClear"
          >
            <svg v-if="isClearing" viewBox="0 0 24 24" width="14" height="14" class="spin">
              <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="30 60"/>
            </svg>
            <svg v-else viewBox="0 0 24 24" width="14" height="14">
              <polyline points="3 6 5 6 21 6"/>
              <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
            </svg>
            {{ isClearing ? 'Clearing...' : 'Clear Outputs' }}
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
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10000;
}

.modal-content {
  background: var(--bg-secondary, #1a1a2e);
  border: 1px solid var(--border);
  min-width: 480px;
  max-width: 600px;
  max-height: 80vh;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.05);
}

.modal-header h2 {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--yellow);
  letter-spacing: 1px;
}

.close-btn {
  background: none;
  border: none;
  color: var(--text-dim);
  cursor: pointer;
  padding: 4px;
}

.close-btn:hover {
  color: var(--text);
}

.modal-body {
  padding: 20px;
  overflow-y: auto;
  flex: 1;
}

.description {
  margin: 0 0 16px;
  color: var(--text-dim);
  font-size: 13px;
}

.mode-selector {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 16px;
}

.mode-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  color: var(--text-dim);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.mode-btn:hover {
  background: rgba(250, 204, 21, 0.05);
  border-color: rgba(250, 204, 21, 0.3);
}

.mode-btn.active {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--yellow);
  color: var(--yellow);
}

.mode-btn svg {
  stroke: currentColor;
  fill: none;
}

.site-list {
  border: 1px solid var(--border);
  border-radius: 6px;
  overflow: hidden;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 12px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid var(--border);
  font-size: 12px;
  color: var(--text-dim);
}

.list-actions {
  display: flex;
  gap: 8px;
}

.list-actions button {
  background: none;
  border: none;
  color: var(--blue);
  cursor: pointer;
  font-size: 11px;
  text-transform: uppercase;
}

.list-actions button:hover {
  color: var(--yellow);
}

.site-items {
  max-height: 200px;
  overflow-y: auto;
}

.site-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--border);
  cursor: pointer;
  transition: background 0.2s;
}

.site-item:last-child {
  border-bottom: none;
}

.site-item:hover {
  background: rgba(250, 204, 21, 0.03);
}

.site-item.checked {
  background: rgba(250, 204, 21, 0.08);
}

.site-item input {
  accent-color: var(--yellow);
}

.site-name {
  flex: 1;
  font-weight: 600;
  color: var(--text);
}

.site-status {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  padding: 2px 6px;
  border-radius: 3px;
}

.site-status.ready { color: var(--green); background: rgba(34, 197, 94, 0.15); }
.site-status.pending { color: var(--yellow); background: rgba(250, 204, 21, 0.15); }
.site-status.processing { color: var(--blue); background: rgba(34, 211, 238, 0.15); }
.site-status.error { color: var(--red); background: rgba(239, 68, 68, 0.15); }

.site-files {
  font-size: 11px;
  color: var(--text-dim);
}

.all-warning {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid rgba(239, 68, 68, 0.3);
}

.all-warning svg {
  stroke: var(--red);
  flex-shrink: 0;
}

.all-warning strong {
  color: var(--red);
  display: block;
}

.all-warning p {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--text-dim);
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 16px 20px;
  border-top: 1px solid var(--border);
  background: rgba(0, 0, 0, 0.2);
}

.btn {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 20px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.2s;
}

.btn svg {
  stroke: currentColor;
  fill: none;
}

.btn-secondary {
  background: rgba(255, 255, 255, 0.05);
  border-color: var(--border);
  color: var(--text-dim);
}

.btn-secondary:hover {
  background: rgba(255, 255, 255, 0.1);
  color: var(--text);
}

.btn-danger {
  background: rgba(239, 68, 68, 0.2);
  border-color: var(--red);
  color: var(--red);
}

.btn-danger:hover:not(:disabled) {
  background: var(--red);
  color: #fff;
}

.btn-danger:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.mono {
  font-family: 'Roboto Mono', monospace;
}
</style>
