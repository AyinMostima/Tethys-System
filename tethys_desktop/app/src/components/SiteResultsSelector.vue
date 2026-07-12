<script setup lang="ts">
/**
 * SiteResultsSelector - Enhanced Component for Selecting Sites to Load Analysis Results
 * 
 * Features:
 * - Glassmorphism design with elegant animations
 * - Search filtering with instant feedback
 * - Site status indicators (Ready, No Data, Processing)
 * - Loading progress visualization
 * - Keyboard navigation support
 * - Multi-select with Shift+Click range selection
 * - Preview mode before loading
 */
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue';
import { useSitesStore, type Site } from '@/stores/sites';
import { useJobsStore } from '@/stores/jobs';
import { useProjectsStore } from '@/stores/projects';
import { api } from '@/api/client';

const sitesStore = useSitesStore();
const jobsStore = useJobsStore();
const projectsStore = useProjectsStore();

// Core state
const isLoading = ref(false);
const loadProgress = ref(0);
const loadingMessage = ref('');
const selectedIds = ref<Set<string>>(new Set());
const showDropdown = ref(false);
const searchQuery = ref('');
const lastClickedId = ref<string | null>(null);

// Hover and focus state
const hoveredSiteId = ref<string | null>(null);
const focusedIndex = ref(-1);
const dropdownRef = ref<HTMLElement | null>(null);
const searchInputRef = ref<HTMLInputElement | null>(null);

// Toast notification
const toastMessage = ref('');
const toastType = ref<'success' | 'error' | 'info'>('info');
const showToast = ref(false);

// Load sites on mount if not already loaded
onMounted(async () => {
  if (sitesStore.sites.length === 0 && projectsStore.currentProject?.id) {
    await sitesStore.loadSitesForProject(projectsStore.currentProject.id);
  }
  document.addEventListener('keydown', handleGlobalKeydown);
});

onUnmounted(() => {
  document.removeEventListener('keydown', handleGlobalKeydown);
});

// Initialize with current site if available
watch(() => sitesStore.selectedSite, (site) => {
  if (site && selectedIds.value.size === 0) {
    selectedIds.value = new Set([site.id]);
  }
}, { immediate: true });

// Focus search input when dropdown opens
watch(showDropdown, (open) => {
  if (open) {
    nextTick(() => {
      searchInputRef.value?.focus();
      focusedIndex.value = -1;
    });
  } else {
    searchQuery.value = '';
    focusedIndex.value = -1;
  }
});

const selectedCount = computed(() => selectedIds.value.size);

// Filter sites by project and search query
const filteredSites = computed(() => {
  let sites = sitesStore.sites;
  const currentProject = projectsStore.currentProject;
  
  // Filter by project
  if (currentProject?.audio_dir) {
    const projDir = currentProject.audio_dir.replace(/\\/g, '/').toLowerCase();
    sites = sites.filter(site => {
      if (!site.audio_dir) return false;
      const siteDir = site.audio_dir.replace(/\\/g, '/').toLowerCase();
      return siteDir.startsWith(projDir) || projDir.startsWith(siteDir);
    });
  }
  
  // Filter by search query
  if (searchQuery.value.trim()) {
    const query = searchQuery.value.toLowerCase();
    sites = sites.filter(site => 
      site.name.toLowerCase().includes(query) ||
      site.audio_dir?.toLowerCase().includes(query)
    );
  }
  
  return sites;
});

// Compute site status based on output_dir existence
function getSiteStatus(site: Site): 'ready' | 'no-data' | 'processing' {
  if (site.status === 'processing') return 'processing';
  // Check if site has results
  if (site.file_count && site.file_count > 0) {
    return 'ready';
  }
  return 'no-data';
}

const buttonLabel = computed(() => {
  if (selectedIds.value.size === 0) return 'Select Sites';
  if (selectedIds.value.size === 1) {
    const id = Array.from(selectedIds.value)[0];
    const site = sitesStore.sites.find(s => s.id === id);
    return site?.name || 'Unknown';
  }
  return `${selectedIds.value.size} sites selected`;
});

// Show toast notification
function notify(message: string, type: 'success' | 'error' | 'info' = 'info') {
  toastMessage.value = message;
  toastType.value = type;
  showToast.value = true;
  setTimeout(() => { showToast.value = false; }, 3000);
}

// Toggle single site selection
function toggleSite(siteId: string, event?: MouseEvent) {
  const newSet = new Set(selectedIds.value);
  
  // Shift+Click range selection
  if (event?.shiftKey && lastClickedId.value) {
    const siteIds = filteredSites.value.map(s => s.id);
    const startIdx = siteIds.indexOf(lastClickedId.value);
    const endIdx = siteIds.indexOf(siteId);
    
    if (startIdx !== -1 && endIdx !== -1) {
      const [from, to] = startIdx < endIdx ? [startIdx, endIdx] : [endIdx, startIdx];
      for (let i = from; i <= to; i++) {
        newSet.add(siteIds[i]);
      }
    }
  } else {
    // Normal toggle
    if (newSet.has(siteId)) {
      newSet.delete(siteId);
    } else {
      newSet.add(siteId);
    }
    lastClickedId.value = siteId;
  }
  
  selectedIds.value = newSet;
}

function selectAll() {
  const newSet = new Set<string>();
  filteredSites.value.forEach(s => newSet.add(s.id));
  selectedIds.value = newSet;
  notify(`Selected ${newSet.size} sites`, 'info');
}

function deselectAll() {
  selectedIds.value = new Set();
  notify('Selection cleared', 'info');
}

// Keyboard navigation
function handleGlobalKeydown(e: KeyboardEvent) {
  if (!showDropdown.value) return;
  
  const sites = filteredSites.value;
  
  switch (e.key) {
    case 'ArrowDown':
      e.preventDefault();
      focusedIndex.value = Math.min(focusedIndex.value + 1, sites.length - 1);
      scrollToFocused();
      break;
    case 'ArrowUp':
      e.preventDefault();
      focusedIndex.value = Math.max(focusedIndex.value - 1, -1);
      scrollToFocused();
      break;
    case 'Enter':
      e.preventDefault();
      if (focusedIndex.value >= 0 && focusedIndex.value < sites.length) {
        toggleSite(sites[focusedIndex.value].id);
      }
      break;
    case 'Escape':
      e.preventDefault();
      showDropdown.value = false;
      break;
    case 'a':
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        selectAll();
      }
      break;
  }
}

function scrollToFocused() {
  nextTick(() => {
    const container = dropdownRef.value?.querySelector('.dropdown-items');
    const focused = container?.querySelector('.dropdown-item.focused');
    if (focused) {
      focused.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  });
}

// Load results with progress tracking
async function loadResults() {
  if (selectedIds.value.size === 0 && !projectsStore.currentProject) {
    notify('Please select sites or ensure a project is loaded', 'error');
    return;
  }
  
  isLoading.value = true;
  loadProgress.value = 0;
  loadingMessage.value = 'Initializing...';
  showDropdown.value = false;
  
  try {
    let response;
    const selectedSites = Array.from(selectedIds.value);
    
    if (selectedSites.length === 0 && projectsStore.currentProject) {
      loadingMessage.value = 'Loading project results...';
      loadProgress.value = 30;
      response = await api.getProjectResults(projectsStore.currentProject.id);
      loadProgress.value = 80;
    } else if (selectedSites.length === 1) {
      const siteId = selectedSites[0];
      const site = sitesStore.sites.find(s => s.id === siteId);
      loadingMessage.value = `Loading ${site?.name || 'site'}...`;
      loadProgress.value = 30;
      response = await api.getSiteResults(siteId);
      loadProgress.value = 80;
    } else if (selectedSites.length > 1) {
      loadingMessage.value = `Loading ${selectedSites.length} sites...`;
      
      // Show progress for each site
      let loaded = 0;
      response = await api.getResultsBatch(selectedSites);
      loaded++;
      loadProgress.value = 30 + (loaded / selectedSites.length) * 50;
      
      loadProgress.value = 80;
    } else {
      if (projectsStore.currentProject) {
        loadingMessage.value = 'Loading project results...';
        response = await api.getProjectResults(projectsStore.currentProject.id);
      } else {
        notify('Please select sites or ensure a project is loaded', 'error');
        return;
      }
    }
    
    loadProgress.value = 90;
    loadingMessage.value = 'Processing data...';
    
    if (response.data) {
      // Update jobs store with loaded results
      jobsStore.resultsData = response.data.data;
      jobsStore.resultsColumns = response.data.columns;
      jobsStore.resultsRowCount = response.data.data.length;
      
      const count = response.data.data.length;
      const source = (response.data as any).project_name || `${selectedIds.value.size} site(s)`;
      jobsStore.currentStatus = `Loaded ${count} rows from ${source}`;
      
      loadProgress.value = 100;
      loadingMessage.value = 'Complete!';
      
      notify(`Successfully loaded ${count} rows`, 'success');
    } else {
      const err = response.error || 'Unknown error';
      if (err.includes('not found') || err.includes('No output')) {
        notify('No analysis results found. Run analysis first.', 'error');
      } else {
        notify(`Failed to load: ${err}`, 'error');
      }
    }
  } catch (e) {
    notify(`Error: ${e}`, 'error');
  } finally {
    // Small delay to show 100%
    setTimeout(() => {
      isLoading.value = false;
      loadProgress.value = 0;
      loadingMessage.value = '';
    }, 500);
  }
}


</script>

<template>
  <div class="site-results-selector">
    <!-- Toast Notification -->
    <Transition name="toast">
      <div v-if="showToast" class="toast" :class="toastType">
        <span class="toast-icon">
          <svg v-if="toastType === 'success'" viewBox="0 0 24 24" width="16" height="16">
            <polyline points="20 6 9 17 4 12" fill="none" stroke="currentColor" stroke-width="2"/>
          </svg>
          <svg v-else-if="toastType === 'error'" viewBox="0 0 24 24" width="16" height="16">
            <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2"/>
            <line x1="15" y1="9" x2="9" y2="15" stroke="currentColor" stroke-width="2"/>
            <line x1="9" y1="9" x2="15" y2="15" stroke="currentColor" stroke-width="2"/>
          </svg>
          <svg v-else viewBox="0 0 24 24" width="16" height="16">
            <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2"/>
            <line x1="12" y1="16" x2="12" y2="12" stroke="currentColor" stroke-width="2"/>
            <line x1="12" y1="8" x2="12.01" y2="8" stroke="currentColor" stroke-width="2"/>
          </svg>
        </span>
        {{ toastMessage }}
      </div>
    </Transition>

    <!-- Project Context Badge -->
    <div class="project-badge" v-if="projectsStore.currentProject">
      <span class="badge-icon">
        <svg viewBox="0 0 24 24" width="10" height="10">
          <path d="M3 3h18v18H3V3z" fill="none" stroke="currentColor" stroke-width="2"/>
        </svg>
      </span>
      <span class="badge-text">{{ projectsStore.currentProject.name }}</span>
    </div>

    <!-- Main Selector Row -->
    <div class="selector-row">
      <button 
        class="selector-btn glass-btn"
        @click="showDropdown = !showDropdown"
        :class="{ active: showDropdown, 'has-selection': selectedCount > 0 }"
      >
        <span class="btn-icon">
          <svg viewBox="0 0 24 24" width="16" height="16">
            <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6" fill="none" stroke="currentColor" stroke-width="2"/>
          </svg>
        </span>
        <span class="btn-label">{{ buttonLabel }}</span>
        <span v-if="selectedCount > 0" class="selection-badge">{{ selectedCount }}</span>
        <span class="chevron-icon" :class="{ open: showDropdown }">
          <svg viewBox="0 0 24 24" width="14" height="14">
            <polyline points="6 9 12 15 18 9" fill="none" stroke="currentColor" stroke-width="2"/>
          </svg>
        </span>
      </button>
      
      <button 
        class="load-btn primary-btn"
        :disabled="isLoading"
        @click="loadResults"
      >
        <span v-if="isLoading" class="btn-icon spin">
          <svg viewBox="0 0 24 24" width="16" height="16">
            <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="30 60"/>
          </svg>
        </span>
        <span v-else class="btn-icon">
          <svg viewBox="0 0 24 24" width="16" height="16">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3" fill="none" stroke="currentColor" stroke-width="2"/>
          </svg>
        </span>
        <span class="btn-text">Load</span>
      </button>
    </div>

    <!-- Loading Progress Bar -->
    <Transition name="progress">
      <div v-if="isLoading" class="progress-container">
        <div class="progress-bar">
          <div class="progress-fill" :style="{ width: loadProgress + '%' }"></div>
        </div>
        <span class="progress-text">{{ loadingMessage }} {{ loadProgress }}%</span>
      </div>
    </Transition>
    
    <!-- Dropdown Overlay -->
    <Teleport to="body">
      <Transition name="fade">
        <div v-if="showDropdown" class="dropdown-overlay" @click="showDropdown = false"></div>
      </Transition>
    </Teleport>
    
    <!-- Dropdown Menu -->
    <Transition name="dropdown">
      <div v-if="showDropdown" ref="dropdownRef" class="dropdown-menu glass-panel">
        <!-- Search Box -->
        <div class="search-container">
          <span class="search-icon">
            <svg viewBox="0 0 24 24" width="14" height="14">
              <circle cx="11" cy="11" r="8" fill="none" stroke="currentColor" stroke-width="2"/>
              <line x1="21" y1="21" x2="16.65" y2="16.65" stroke="currentColor" stroke-width="2"/>
            </svg>
          </span>
          <input 
            ref="searchInputRef"
            v-model="searchQuery"
            type="text"
            placeholder="Search sites..."
            class="search-input"
          />
          <span v-if="searchQuery" class="search-clear" @click="searchQuery = ''">
            <svg viewBox="0 0 24 24" width="12" height="12">
              <line x1="18" y1="6" x2="6" y2="18" stroke="currentColor" stroke-width="2"/>
              <line x1="6" y1="6" x2="18" y2="18" stroke="currentColor" stroke-width="2"/>
            </svg>
          </span>
        </div>

        <!-- Header with Actions -->
        <div class="dropdown-header">
          <span class="header-label">
            Select sites 
            <span class="count-badge">({{ selectedCount }}/{{ filteredSites.length }})</span>
          </span>
          <div class="header-actions">
            <button class="action-btn" @click="selectAll" title="Select All (Ctrl+A)">ALL</button>
            <button class="action-btn" @click="deselectAll" title="Deselect All">NONE</button>
          </div>
        </div>
        
        <!-- Sites List -->
        <div class="dropdown-items">
          <div 
            v-for="(site, index) in filteredSites" 
            :key="site.id"
            class="dropdown-item"
            :class="{ 
              checked: selectedIds.has(site.id),
              focused: focusedIndex === index,
              hovered: hoveredSiteId === site.id
            }"
            @click="toggleSite(site.id, $event)"
            @mouseenter="hoveredSiteId = site.id"
            @mouseleave="hoveredSiteId = null"
          >
            <!-- Custom Checkbox -->
            <span class="checkbox" :class="{ active: selectedIds.has(site.id) }">
              <svg viewBox="0 0 24 24" width="14" height="14">
                <polyline v-if="selectedIds.has(site.id)" points="20 6 9 17 4 12" fill="none" stroke="currentColor" stroke-width="3"/>
              </svg>
            </span>
            
            <!-- Site Info -->
            <div class="site-info">
              <span class="site-name">{{ site.name }}</span>
              <div class="site-meta">
                <!-- Status Indicator -->
                <span class="status-indicator" :class="getSiteStatus(site)">
                  <span class="status-dot"></span>
                  {{ getSiteStatus(site) === 'ready' ? 'Ready' : getSiteStatus(site) === 'processing' ? 'Running' : 'No Data' }}
                </span>
              </div>
            </div>
            
            <!-- File Count -->
            <span class="file-count mono">{{ site.file_count || 0 }}</span>
          </div>
          
          <!-- Empty State -->
          <div v-if="filteredSites.length === 0" class="empty-state">
            <svg viewBox="0 0 24 24" width="32" height="32">
              <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="1"/>
              <path d="M8 12h8M12 8v8" fill="none" stroke="currentColor" stroke-width="1"/>
            </svg>
            <span v-if="searchQuery">No sites match "{{ searchQuery }}"</span>
            <span v-else>No sites in this project</span>
          </div>
        </div>

        <!-- Footer with Load Button -->
        <div class="dropdown-footer">
          <span class="shortcut-hint">
            <kbd>Shift</kbd>+Click for range select
          </span>
          <button 
            class="footer-load-btn"
            :disabled="selectedCount === 0"
            @click="loadResults"
          >
            Load Selected ({{ selectedCount }})
          </button>
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
/* ===== CSS Variables ===== */
:root {
  --glass-bg: rgba(15, 23, 42, 0.8);
  --glass-border: rgba(250, 204, 21, 0.2);
  --glass-hover: rgba(250, 204, 21, 0.08);
  --yellow: #facc15;
  --yellow-dim: rgba(250, 204, 21, 0.1);
  --green: #22c55e;
  --red: #ef4444;
  --blue: #3b82f6;
}

/* ===== Container ===== */
.site-results-selector {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* ===== Toast Notification ===== */
.toast {
  position: fixed;
  top: 20px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 20px;
  background: rgba(15, 23, 42, 0.95);
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 13px;
  color: var(--text);
  z-index: 10000;
  backdrop-filter: blur(10px);
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.4);
}

.toast.success { border-color: var(--green); }
.toast.success .toast-icon { color: var(--green); }
.toast.error { border-color: var(--red); }
.toast.error .toast-icon { color: var(--red); }
.toast.info { border-color: var(--yellow); }
.toast.info .toast-icon { color: var(--yellow); }

.toast-enter-active, .toast-leave-active {
  transition: all 0.3s ease;
}
.toast-enter-from, .toast-leave-to {
  opacity: 0;
  transform: translate(-50%, -20px);
}

/* ===== Project Badge ===== */
.project-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  background: rgba(250, 204, 21, 0.08);
  border: 1px solid rgba(250, 204, 21, 0.2);
  border-radius: 20px;
  font-size: 10px;
  color: var(--yellow);
  align-self: flex-start;
}

.badge-icon {
  display: flex;
  opacity: 0.7;
}

.badge-text {
  font-weight: 600;
  letter-spacing: 0.02em;
}

/* ===== Selector Row ===== */
.selector-row {
  display: flex;
  gap: 8px;
}

/* ===== Glass Button ===== */
.glass-btn {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  border-radius: 8px;
  color: var(--text);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.25s ease;
  backdrop-filter: blur(4px);
}

.glass-btn:hover {
  background: rgba(250, 204, 21, 0.06);
  border-color: rgba(250, 204, 21, 0.3);
  transform: translateY(-1px);
}

.glass-btn.active {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--yellow);
}

.glass-btn.has-selection {
  border-color: rgba(250, 204, 21, 0.4);
}

.btn-icon {
  display: flex;
  color: var(--text-dim);
}

.glass-btn:hover .btn-icon {
  color: var(--yellow);
}

.btn-label {
  flex: 1;
  text-align: left;
}

.selection-badge {
  padding: 2px 8px;
  background: var(--yellow);
  color: #000;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 700;
}

.chevron-icon {
  display: flex;
  transition: transform 0.25s ease;
  color: var(--text-dim);
}

.chevron-icon.open {
  transform: rotate(180deg);
  color: var(--yellow);
}

/* ===== Primary Button ===== */
.primary-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  background: var(--yellow);
  border: none;
  border-radius: 8px;
  color: #000;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.25s ease;
}

.primary-btn:hover:not(:disabled) {
  background: #fde047;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(250, 204, 21, 0.3);
}

.primary-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.primary-btn .btn-icon {
  color: #000;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* ===== Progress Bar ===== */
.progress-container {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.progress-bar {
  height: 4px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 2px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--yellow), #fde047);
  border-radius: 2px;
  transition: width 0.3s ease;
}

.progress-text {
  font-size: 11px;
  color: var(--text-dim);
}

.progress-enter-active, .progress-leave-active {
  transition: all 0.3s ease;
}
.progress-enter-from, .progress-leave-to {
  opacity: 0;
  height: 0;
}

/* ===== Dropdown ===== */
.dropdown-overlay {
  position: fixed;
  inset: 0;
  z-index: 9998;
  background: rgba(0, 0, 0, 0.3);
}

.fade-enter-active, .fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from, .fade-leave-to {
  opacity: 0;
}

.dropdown-menu {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  right: 0;
  background: rgba(15, 23, 42, 0.95);
  border: 1px solid var(--border);
  border-radius: 12px;
  z-index: 9999;
  max-height: 400px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  backdrop-filter: blur(20px);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
}

.dropdown-enter-active {
  transition: all 0.25s ease;
}
.dropdown-leave-active {
  transition: all 0.15s ease;
}
.dropdown-enter-from, .dropdown-leave-to {
  opacity: 0;
  transform: translateY(-10px) scale(0.98);
}

/* ===== Search ===== */
.search-container {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
}

.search-icon {
  display: flex;
  color: var(--text-dim);
}

.search-input {
  flex: 1;
  background: transparent;
  border: none;
  outline: none;
  color: var(--text);
  font-size: 13px;
}

.search-input::placeholder {
  color: var(--text-dim);
}

.search-clear {
  display: flex;
  padding: 4px;
  cursor: pointer;
  color: var(--text-dim);
  transition: color 0.2s;
}

.search-clear:hover {
  color: var(--text);
}

/* ===== Header ===== */
.dropdown-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 16px;
  background: rgba(255, 255, 255, 0.02);
  border-bottom: 1px solid var(--border);
}

.header-label {
  font-size: 12px;
  color: var(--text-dim);
}

.count-badge {
  color: var(--yellow);
  font-weight: 600;
}

.header-actions {
  display: flex;
  gap: 12px;
}

.action-btn {
  background: none;
  border: none;
  color: var(--blue);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  cursor: pointer;
  transition: color 0.2s;
}

.action-btn:hover {
  color: var(--yellow);
}

/* ===== Items List ===== */
.dropdown-items {
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
}

.dropdown-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.dropdown-item:hover,
.dropdown-item.hovered {
  background: rgba(250, 204, 21, 0.05);
}

.dropdown-item.checked {
  background: rgba(250, 204, 21, 0.1);
}

.dropdown-item.focused {
  background: rgba(250, 204, 21, 0.15);
  outline: 1px solid rgba(250, 204, 21, 0.3);
  outline-offset: -1px;
}

/* Custom Checkbox */
.checkbox {
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(255, 255, 255, 0.05);
  border: 2px solid var(--border);
  border-radius: 4px;
  transition: all 0.2s ease;
}

.checkbox.active {
  background: var(--yellow);
  border-color: var(--yellow);
}

.checkbox svg {
  color: #000;
}

/* Site Info */
.site-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.site-name {
  font-size: 13px;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.site-meta {
  display: flex;
  gap: 8px;
}

.status-indicator {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.02em;
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.status-indicator.ready { color: var(--green); }
.status-indicator.ready .status-dot { background: var(--green); }
.status-indicator.processing { color: var(--yellow); }
.status-indicator.processing .status-dot { 
  background: var(--yellow);
  animation: pulse 1.5s infinite;
}
.status-indicator.no-data { color: var(--text-dim); }
.status-indicator.no-data .status-dot { background: var(--text-dim); }

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.file-count {
  font-size: 12px;
  color: var(--text-dim);
  padding: 2px 8px;
  background: rgba(255, 255, 255, 0.05);
  border-radius: 4px;
}

.mono {
  font-family: 'Roboto Mono', monospace;
}

/* Empty State */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 32px;
  color: var(--text-dim);
  font-size: 13px;
}

.empty-state svg {
  opacity: 0.3;
}

/* ===== Footer ===== */
.dropdown-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-top: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.02);
}

.shortcut-hint {
  font-size: 11px;
  color: var(--text-dim);
}

.shortcut-hint kbd {
  padding: 2px 6px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 3px;
  font-family: inherit;
  font-size: 10px;
}

.footer-load-btn {
  padding: 8px 16px;
  background: var(--yellow);
  border: none;
  border-radius: 6px;
  color: #000;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
}

.footer-load-btn:hover:not(:disabled) {
  background: #fde047;
}

.footer-load-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
