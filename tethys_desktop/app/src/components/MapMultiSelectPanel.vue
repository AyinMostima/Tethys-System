<script setup lang="ts">
/**
 * MapMultiSelectPanel - Multi-site selection panel for map view
 * Features: list selection, search filter, Shift+click range, scheme save/load
 */
import { ref, computed, onMounted } from 'vue';
import { useSitesStore } from '@/stores/sites';

const emit = defineEmits<{
  close: [];
  applySelection: [siteIds: string[]];
}>();

const sitesStore = useSitesStore();

// Local state
const searchQuery = ref('');
const showSchemeManager = ref(false);
const schemeName = ref('');

// Sites with selection state
const sitesWithSelection = computed(() => {
  return sitesStore.sites.map(site => ({
    ...site,
    isSelected: sitesStore.selectedForBatch.has(site.id)
  }));
});

// Filtered sites
const filteredSites = computed(() => {
  if (!searchQuery.value.trim()) return sitesWithSelection.value;
  
  const query = searchQuery.value.toLowerCase();
  return sitesWithSelection.value.filter(site =>
    site.name.toLowerCase().includes(query) ||
    (site.description && site.description.toLowerCase().includes(query))
  );
});

// Selection counts
const selectionCount = computed(() => sitesStore.selectedForBatch.size);
const totalCount = computed(() => sitesStore.sites.length);

// Toggle single site (with keyboard modifier support)
function toggleSite(siteId: string, event?: MouseEvent) {
  const isShift = event?.shiftKey;
  sitesStore.toggleSiteWithRange(siteId, isShift);
}

// Select/deselect all
function toggleSelectAll() {
  if (selectionCount.value === totalCount.value) {
    sitesStore.clearBatchSelection();
  } else {
    sitesStore.selectAllForBatch();
  }
}

// Clear selection
function clearSelection() {
  sitesStore.clearBatchSelection();
}

// Apply selection
function applySelection() {
  const selectedIds = Array.from(sitesStore.selectedForBatch);
  emit('applySelection', selectedIds);
  emit('close');
}

// Save current selection as scheme
function saveAsScheme() {
  if (!schemeName.value.trim()) {
    alert('Please enter a scheme name');
    return;
  }
  
  if (selectionCount.value === 0) {
    alert('Please select at least one site');
    return;
  }
  
  sitesStore.createSiteSelectionScheme(schemeName.value);
  schemeName.value = '';
  showSchemeManager.value = false;
}

// Load scheme
function loadScheme(schemeId: string) {
  sitesStore.loadSiteSelectionScheme(schemeId);
}

// Delete scheme
function deleteScheme(schemeId: string) {
  if (confirm('Delete this selection scheme?')) {
    sitesStore.deleteSiteSelectionScheme(schemeId);
  }
}

// Apply site filter to selection
function applySiteFilter() {
  if (searchQuery.value.trim()) {
    sitesStore.filterSelectedSitesByName(searchQuery.value);
  }
}

onMounted(() => {
  sitesStore.loadSiteSelectionSchemes();
});
</script>

<template>
  <div class="multiselect-panel">
    <!-- Header -->
    <div class="panel-header">
      <div class="header-left">
        <h2>Multi-Site Selection</h2>
        <span class="selection-count">
          {{ selectionCount }} / {{ totalCount }} selected
        </span>
      </div>
      <button class="btn-close" @click="emit('close')">X</button>
    </div>

    <!-- Toolbar -->
    <div class="toolbar">
      <div class="toolbar-left">
        <button 
          class="btn-select" 
          :class="{ active: selectionCount === totalCount }"
          @click="toggleSelectAll"
        >
          {{ selectionCount === totalCount ? '[x] All' : '[ ] All' }}
        </button>
        
        <button 
          class="btn-clear" 
          @click="clearSelection"
          :disabled="selectionCount === 0"
        >
          Clear
        </button>
      </div>
      
      <button class="btn-scheme" @click="showSchemeManager = !showSchemeManager">
        Schemes
      </button>
    </div>

    <!-- Search -->
    <div class="search-section">
      <input
        v-model="searchQuery"
        type="text"
        placeholder="Search sites by name..."
        class="search-input"
        @keyup.enter="applySiteFilter"
      />
      <button class="btn-filter" @click="applySiteFilter">Filter</button>
    </div>

    <!-- Site List -->
    <div class="sites-list">
      <div
        v-for="site in filteredSites"
        :key="site.id"
        class="site-item"
        :class="{ selected: site.isSelected }"
        @click="toggleSite(site.id, $event)"
      >
        <div class="site-checkbox">
          <input 
            type="checkbox" 
            :checked="site.isSelected"
            @click.stop="toggleSite(site.id)"
          />
        </div>
        <div class="site-info">
          <div class="site-name">{{ site.name }}</div>
          <div class="site-coords">
            {{ site.latitude.toFixed(4) }}, {{ site.longitude.toFixed(4) }}
          </div>
          <span class="file-count">{{ site.file_count }} files</span>
        </div>
      </div>
      
      <div v-if="filteredSites.length === 0" class="empty-state">
        No sites found
      </div>
    </div>

    <!-- Scheme Manager -->
    <div v-if="showSchemeManager" class="scheme-manager">
      <h3>Selection Schemes</h3>
      
      <div class="save-scheme-section">
        <input
          v-model="schemeName"
          type="text"
          placeholder="Scheme name..."
          class="scheme-name-input"
        />
        <button 
          class="btn-save"
          @click="saveAsScheme"
          :disabled="!schemeName.trim() || selectionCount === 0"
        >
          Save
        </button>
      </div>
      
      <div class="schemes-list">
        <div
          v-for="scheme in sitesStore.siteSelectionSchemes"
          :key="scheme.id"
          class="scheme-item"
        >
          <div class="scheme-info">
            <span class="scheme-name">{{ scheme.name }}</span>
            <span class="scheme-meta">{{ scheme.siteIds.length }} sites</span>
          </div>
          <div class="scheme-actions">
            <button class="btn-load" @click="loadScheme(scheme.id)">Load</button>
            <button class="btn-delete" @click="deleteScheme(scheme.id)">X</button>
          </div>
        </div>
        
        <div v-if="sitesStore.siteSelectionSchemes.length === 0" class="empty-state">
          No saved schemes
        </div>
      </div>
    </div>

    <!-- Footer -->
    <div class="panel-footer">
      <button 
        class="btn-apply"
        @click="applySelection"
        :disabled="selectionCount === 0"
      >
        Apply Selection ({{ selectionCount }})
      </button>
    </div>
  </div>
</template>

<style scoped>
.multiselect-panel {
  position: absolute;
  top: 60px;
  right: 10px;
  width: 340px;
  max-height: calc(100vh - 80px);
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border-color, #334155);
  border-radius: 8px;
  box-shadow: 0 10px 25px rgba(0, 0, 0, 0.5);
  display: flex;
  flex-direction: column;
  z-index: 1000;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem;
  border-bottom: 1px solid var(--border-color, #334155);
  background: rgba(0, 0, 0, 0.2);
}

.header-left h2 {
  margin: 0;
  font-size: 1rem;
  color: var(--text-primary, #f1f5f9);
}

.selection-count {
  font-size: 0.75rem;
  color: var(--accent-primary, #facc15);
  font-weight: 600;
}

.btn-close {
  width: 28px;
  height: 28px;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  cursor: pointer;
  border-radius: 4px;
  font-weight: 700;
}

.btn-close:hover {
  background: rgba(239, 68, 68, 0.1);
  color: var(--red, #ef4444);
  border-color: var(--red, #ef4444);
}

.toolbar {
  display: flex;
  justify-content: space-between;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-color, #334155);
}

.toolbar-left {
  display: flex;
  gap: 0.5rem;
}

.btn-select,
.btn-clear,
.btn-scheme {
  padding: 0.4rem 0.75rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 4px;
  font-size: 0.8rem;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-select:hover,
.btn-scheme:hover {
  border-color: var(--accent-primary, #facc15);
  color: var(--accent-primary, #facc15);
}

.btn-select.active {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--accent-primary, #facc15);
  color: var(--accent-primary, #facc15);
}

.btn-clear:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.search-section {
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-color, #334155);
  display: flex;
  gap: 0.5rem;
}

.search-input {
  flex: 1;
  padding: 0.5rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-primary, #f1f5f9);
  border-radius: 4px;
  font-size: 0.85rem;
}

.btn-filter {
  padding: 0.5rem 0.75rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 4px;
  font-weight: 600;
  cursor: pointer;
}

.sites-list {
  flex: 1;
  overflow-y: auto;
  padding: 0.5rem;
  max-height: 300px;
}

.site-item {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 6px;
  margin-bottom: 0.5rem;
  cursor: pointer;
  transition: all 0.2s;
}

.site-item:hover {
  border-color: var(--accent-primary, #facc15);
}

.site-item.selected {
  background: rgba(59, 130, 246, 0.15);
  border-color: var(--blue, #3b82f6);
  border-left: 3px solid var(--blue, #3b82f6);
}

.site-checkbox input {
  width: 16px;
  height: 16px;
  cursor: pointer;
  accent-color: var(--accent-primary);
}

.site-info {
  flex: 1;
  min-width: 0;
}

.site-name {
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
  margin-bottom: 0.25rem;
}

.site-coords {
  font-size: 0.75rem;
  color: var(--text-secondary, #94a3b8);
  font-family: monospace;
}

.file-count {
  font-size: 0.65rem;
  padding: 0.15rem 0.4rem;
  background: rgba(250, 204, 21, 0.1);
  border: 1px solid rgba(250, 204, 21, 0.3);
  border-radius: 4px;
  color: var(--accent-primary, #facc15);
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: var(--text-secondary, #64748b);
  font-style: italic;
}

.scheme-manager {
  padding: 1rem;
  border-top: 1px solid var(--border-color, #334155);
  border-bottom: 1px solid var(--border-color, #334155);
  background: rgba(0, 0, 0, 0.2);
}

.scheme-manager h3 {
  margin: 0 0 0.75rem;
  font-size: 0.85rem;
  color: var(--text-secondary, #94a3b8);
  text-transform: uppercase;
}

.save-scheme-section {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 0.75rem;
}

.scheme-name-input {
  flex: 1;
  padding: 0.5rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-primary, #f1f5f9);
  border-radius: 4px;
}

.btn-save {
  padding: 0.5rem 0.75rem;
  background: #22c55e;
  color: white;
  border: none;
  border-radius: 4px;
  font-weight: 600;
  cursor: pointer;
}

.btn-save:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.schemes-list {
  max-height: 120px;
  overflow-y: auto;
}

.scheme-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.5rem;
  background: var(--surface-secondary, #0f172a);
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  margin-bottom: 0.5rem;
}

.scheme-info {
  display: flex;
  flex-direction: column;
  gap: 0.125rem;
}

.scheme-name {
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
  font-size: 0.8rem;
}

.scheme-meta {
  font-size: 0.65rem;
  color: var(--text-secondary, #94a3b8);
}

.scheme-actions {
  display: flex;
  gap: 0.25rem;
}

.btn-load,
.btn-delete {
  padding: 0.25rem 0.5rem;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  border-radius: 4px;
  font-size: 0.7rem;
  cursor: pointer;
  color: var(--text-secondary, #94a3b8);
}

.btn-load:hover {
  border-color: var(--blue, #3b82f6);
  color: var(--blue, #3b82f6);
}

.btn-delete:hover {
  border-color: var(--red, #ef4444);
  color: var(--red, #ef4444);
}

.panel-footer {
  padding: 1rem;
  border-top: 1px solid var(--border-color, #334155);
}

.btn-apply {
  width: 100%;
  padding: 0.75rem;
  background: var(--accent-primary, #facc15);
  color: #000;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
  font-size: 0.95rem;
}

.btn-apply:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
