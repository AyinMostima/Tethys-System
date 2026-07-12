import { defineStore } from "pinia";
import { ref, computed, watch } from "vue";
import { api, type ClearScope } from "@/api/client";

export interface Site {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  file_count: number;
  status?: "ready" | "processing" | "error" | "pending" | "completed" | "no_data";
  audio_dir?: string;
  output_dir?: string; // Site-specific output directory
  description?: string;
  created_at: string;
  updated_at: string;
  metadata?: Record<string, any>;
  site_config?: Record<string, any>; // Site-specific config overrides
  preset_base?: string; // Preset config name for this site
}

// Site Selection Scheme for saving and loading multi-site selections
export interface SiteSelectionScheme {
  id: string;
  name: string;
  siteIds: string[];
  created_at: string;
  updated_at: string;
}

export const useSitesStore = defineStore("sites", () => {
  // State
  const sites = ref<Site[]>([]);
  const isLoading = ref(false);
  const error = ref<string | null>(null);
  const selectedSiteId = ref<string | null>(null);
  const audioDirValidation = ref<Record<string, any>>({});
  const pendingLat = ref(0);
  const pendingLon = ref(0);
  const showAddSiteModal = ref(false);
  const selectedForBatch = ref<Set<string>>(new Set()); // Sites selected for batch processing

  // Multi-select state
  const isMultiSelectMode = ref(false);
  const shiftStartSiteId = ref<string | null>(null); // For Shift+click range selection
  const siteSelectionSchemes = ref<SiteSelectionScheme[]>([]);
  const currentSelectionScheme = ref<SiteSelectionScheme | null>(null);

  // Computed
  const selectedSite = computed(() => {
    if (!selectedSiteId.value) return null;
    // Use loose equality to handle string/number ID mismatch
    return sites.value.find((s) => s.id == selectedSiteId.value) || null;
  });

  const selectedAudioDirValidation = computed(() => {
    if (!selectedSiteId.value) return null;
    return audioDirValidation.value[selectedSiteId.value] || null;
  });

  const totalFiles = computed(() => {
    return sites.value.reduce((sum, s) => sum + s.file_count, 0);
  });

  // Site location computed properties (Phase 2: replace global lat/lon)
  const currentLocation = computed(() => {
    if (!selectedSite.value) {
      return { latitude: null, longitude: null };
    }
    return {
      latitude: selectedSite.value.latitude,
      longitude: selectedSite.value.longitude,
    };
  });

  const locationString = computed(() => {
    // First check if multiple sites are selected for batch processing
    if (selectedForBatch.value.size > 0) {
      const batchSites = sites.value.filter((s) =>
        selectedForBatch.value.has(s.id),
      );
      if (batchSites.length > 1) {
        // Show count and coordinate range for multi-select
        const lats = batchSites.map((s) => s.latitude);
        const lons = batchSites.map((s) => s.longitude);
        const minLat = Math.min(...lats);
        const maxLat = Math.max(...lats);
        const minLon = Math.min(...lons);
        const maxLon = Math.max(...lons);
        return `${batchSites.length} sites | Lat: ${minLat.toFixed(2)}-${maxLat.toFixed(2)}, Lon: ${minLon.toFixed(2)}-${maxLon.toFixed(2)}`;
      } else if (batchSites.length === 1) {
        // Single batch selection
        const site = batchSites[0];
        return `${site.latitude.toFixed(4)} N, ${site.longitude.toFixed(4)} E`;
      }
    }

    // Fall back to single selected site
    const { latitude, longitude } = currentLocation.value;
    if (latitude === null || longitude === null) {
      return "No site selected";
    }
    return `${latitude.toFixed(4)} N, ${longitude.toFixed(4)} E`;
  });

  // Actions
  // DEPRECATED: Use loadSitesForProject instead
  // This function is kept for backward compatibility but logs a warning
  async function loadSites() {
    console.warn(
      "[SitesStore] loadSites() is deprecated. Use loadSitesForProject(projectId) instead.",
    );
    // No-op if no project - sites are now project-scoped
  }

  /**
   * Load sites filtered by project ID.
   * This ensures project isolation - each project sees only its sites.
   */
  async function loadSitesForProject(projectId: string) {
    console.log(
      "[SitesStore] loadSitesForProject called with projectId:",
      projectId,
    );
    isLoading.value = true;
    error.value = null;

    // Clear existing sites first
    sites.value = [];
    selectedSiteId.value = null;
    selectedForBatch.value = new Set();

    try {
      // Use project_id filter on API call
      const url = `http://127.0.0.1:17890/api/sites?project_id=${projectId}`;
      console.log("[SitesStore] Fetching from:", url);
      const response = await fetch(url);
      const data = await response.json();
      console.log("[SitesStore] API response:", data);

      if (data && "sites" in data) {
        sites.value = data.sites;
        console.log("[SitesStore] Loaded", data.sites.length, "sites from API");
        // Auto-select first site if available
        if (data.sites.length > 0) {
          selectedSiteId.value = data.sites[0].id;
          console.log("[SitesStore] Auto-selected first site:", data.sites[0].name);
        }
      } else if (Array.isArray(data)) {
        sites.value = data;
        console.log(
          "[SitesStore] Loaded",
          data.length,
          "sites from API (array format)",
        );
        // Auto-select first site if available
        if (data.length > 0) {
          selectedSiteId.value = data[0].id;
          console.log("[SitesStore] Auto-selected first site:", data[0].name);
        }
      }
    } catch (e) {
      error.value = "Failed to load sites for project";
      console.error("[SitesStore] Error loading sites:", e);
    } finally {
      isLoading.value = false;
    }
  }

  /**
   * Toggle site selection with Shift key support for range selection.
   * @param siteId - Site to toggle
   * @param shiftKey - Whether Shift key is held
   */
  function toggleSiteWithShift(siteId: string, shiftKey: boolean = false) {
    const newSelection = new Set(selectedForBatch.value);

    if (shiftKey && shiftStartSiteId.value) {
      // Range selection: select all sites between shiftStartSiteId and siteId
      const startIndex = sites.value.findIndex(
        (s) => s.id === shiftStartSiteId.value,
      );
      const endIndex = sites.value.findIndex((s) => s.id === siteId);

      if (startIndex !== -1 && endIndex !== -1) {
        const [from, to] =
          startIndex < endIndex
            ? [startIndex, endIndex]
            : [endIndex, startIndex];
        for (let i = from; i <= to; i++) {
          newSelection.add(sites.value[i].id);
        }
      }
    } else {
      // Single toggle
      if (newSelection.has(siteId)) {
        newSelection.delete(siteId);
      } else {
        newSelection.add(siteId);
      }
      // Set this as new shift start point
      shiftStartSiteId.value = siteId;
    }

    selectedForBatch.value = newSelection;
  }

  function selectSite(id: string | null) {
    console.log('[SitesStore] selectSite called with:', id);
    selectedSiteId.value = id;
  }

  async function validateSelectedAudioDir(siteId: string) {
    const site = sites.value.find((s) => s.id === siteId);
    if (!site) return null;

    if (!site.audio_dir) {
      audioDirValidation.value = { ...audioDirValidation.value, [siteId]: null };
      return null;
    }

    try {
      const resp = await api.validatePath(site.audio_dir);
      audioDirValidation.value = {
        ...audioDirValidation.value,
        [siteId]: resp.data || null,
      };
      return resp.data || null;
    } catch (e) {
      audioDirValidation.value = { ...audioDirValidation.value, [siteId]: null };
      return null;
    }
  }

  async function addSite(siteData: Partial<Site>, projectId: string) {
    try {
      const response = await api.createSite(siteData, projectId);
      if (response.data) {
        const newSite = response.data as Site;
        sites.value.push(newSite);
        return newSite;
      }
    } catch (e) {
      console.error("Failed to add site:", e);
    }
    return null;
  }

  async function updateSite(id: string, updates: Partial<Site>) {
    try {
      const response = await api.updateSite(id, updates);
      if (response.data) {
        const updatedSite = response.data as Site;
        const index = sites.value.findIndex((s) => s.id === id);
        if (index !== -1) {
          // Use splice to trigger Vue reactivity
          sites.value.splice(index, 1, updatedSite);
        }
        return updatedSite;
      }
    } catch (e) {
      console.error("Failed to update site:", e);
    }
    return null;
  }

  async function removeSite(id: string) {
    try {
      const response = await api.deleteSite(id);
      if (response.status === 204 || response.status === 200) {
        sites.value = sites.value.filter((s) => s.id !== id);
        if (selectedSiteId.value === id) {
          selectedSiteId.value = null;
        }
        return true;
      }
    } catch (e) {
      console.error("Failed to remove site:", e);
    }
    return false;
  }

  async function scanSite(id: string) {
    try {
      const response = await api.scanSite(id);
      if (response.data) {
        const updatedSite = response.data as Site;
        const index = sites.value.findIndex((s) => s.id === id);
        if (index !== -1) {
          // Use splice to trigger Vue reactivity (index assignment doesn't trigger updates)
          sites.value.splice(index, 1, updatedSite);
        }
        return updatedSite;
      }
    } catch (e) {
      console.error("Failed to scan site:", e);
    }
    return null;
  }

  // Auto-refresh validation + file count whenever selection changes.
  // This keeps RightRail "Path Validation" and "Data Volume" accurate after Map clicks.
  watch(
    () => selectedSiteId.value,
    (newId) => {
      if (!newId) return;
      // Best-effort; do not block UI selection on API calls.
      void validateSelectedAudioDir(newId);
      void scanSite(newId);
    }
  );

  // Scan all sites to refresh file counts
  const isRefreshing = ref(false);
  
  async function scanAllSites(): Promise<number> {
    if (isRefreshing.value) return 0;
    
    isRefreshing.value = true;
    let successCount = 0;
    
    try {
      for (const site of sites.value) {
        if (site.audio_dir) {
          const result = await scanSite(site.id);
          if (result) successCount++;
        }
      }
    } finally {
      isRefreshing.value = false;
    }
    
    return successCount;
  }


  // Batch selection helpers
  function toggleBatchSelection(siteId: string) {
    // Create new Set for Vue reactivity
    const newSelection = new Set(selectedForBatch.value);
    if (newSelection.has(siteId)) {
      newSelection.delete(siteId);
    } else {
      newSelection.add(siteId);
    }
    selectedForBatch.value = newSelection;
  }

  function clearBatchSelection() {
    selectedForBatch.value = new Set();
  }

  function selectAllForBatch() {
    const newSelection = new Set(sites.value.map((s) => s.id));
    selectedForBatch.value = newSelection;
  }

  const batchSelectedSites = computed(() => {
    return sites.value.filter((s) => selectedForBatch.value.has(s.id));
  });

  async function updateSiteConfig(id: string, config: Record<string, any>) {
    try {
      const response = await api.updateSiteConfig(id, config);
      if (response.data) {
        const updatedSite = response.data as Site;
        const index = sites.value.findIndex((s) => s.id === id);
        if (index !== -1) {
          // Use splice to trigger Vue reactivity
          sites.value.splice(index, 1, updatedSite);
        }
        return updatedSite;
      }
    } catch (e) {
      console.error("Failed to update site config:", e);
    }
    return null;
  }

  async function clearOutputs(id: string, scope: ClearScope = "all") {
    const response = await api.clearSiteOutputs(id, scope);
    if (response.error || !response.data) {
      throw new Error(response.error || "Failed to clear site outputs");
    }

    // Update site status in local store
    const index = sites.value.findIndex((s) => s.id === id);
    if (index !== -1) {
      const updated = { ...sites.value[index], status: "pending" as const };
      sites.value.splice(index, 1, updated);
    }

    return response.data;
  }

  // Checkpoint management
  async function getCheckpointStatus(id: string) {
    try {
      const response = await api.getSiteCheckpoint(id);
      return response.data;
    } catch (e) {
      console.error("Failed to get checkpoint status:", e);
    }
    return null;
  }

  async function resetCheckpoint(id: string) {
    const response = await api.resetSiteCheckpoint(id);
    if (response.error || !response.data) {
      throw new Error(response.error || "Failed to reset checkpoint");
    }

    // Update site status in local store
    const index = sites.value.findIndex((s) => s.id === id);
    if (index !== -1) {
      const updated = { ...sites.value[index], status: "pending" as const };
      sites.value.splice(index, 1, updated);
    }

    return response.data;
  }

  async function validateCheckpoint(id: string) {
    try {
      const response = await api.validateSiteCheckpoint(id);
      return response.data;
    } catch (e) {
      console.error("Failed to validate checkpoint:", e);
    }
    return null;
  }

  // ========== Multi-Select Site Selection Scheme Management ==========

  function loadSiteSelectionSchemes() {
    try {
      const stored = localStorage.getItem("tethys_site_selection_schemes");
      if (stored) {
        siteSelectionSchemes.value = JSON.parse(stored);
      }
    } catch (e) {
      console.error("Failed to load site selection schemes:", e);
    }
  }

  function saveSiteSelectionSchemes() {
    try {
      localStorage.setItem(
        "tethys_site_selection_schemes",
        JSON.stringify(siteSelectionSchemes.value),
      );
    } catch (e) {
      console.error("Failed to save site selection schemes:", e);
    }
  }

  function createSiteSelectionScheme(name: string): SiteSelectionScheme {
    const scheme: SiteSelectionScheme = {
      id: `site_scheme_${Date.now()}`,
      name,
      siteIds: Array.from(selectedForBatch.value),
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    siteSelectionSchemes.value.push(scheme);
    currentSelectionScheme.value = scheme;
    saveSiteSelectionSchemes();
    return scheme;
  }

  function loadSiteSelectionScheme(schemeId: string) {
    const scheme = siteSelectionSchemes.value.find((s) => s.id === schemeId);
    if (scheme) {
      currentSelectionScheme.value = scheme;
      selectedForBatch.value = new Set(scheme.siteIds);
    }
  }

  function deleteSiteSelectionScheme(schemeId: string) {
    siteSelectionSchemes.value = siteSelectionSchemes.value.filter(
      (s) => s.id !== schemeId,
    );
    if (currentSelectionScheme.value?.id === schemeId) {
      currentSelectionScheme.value = null;
    }
    saveSiteSelectionSchemes();
  }

  // Enhanced selection with keyboard modifiers (Shift+click for range)
  function toggleSiteWithRange(siteId: string, isRangeSelect = false) {
    // Create a new Set to ensure Vue reactivity (Vue doesn't detect Set mutations)
    const newSelection = new Set(selectedForBatch.value);

    if (!isRangeSelect) {
      // Normal toggle
      if (newSelection.has(siteId)) {
        newSelection.delete(siteId);
      } else {
        newSelection.add(siteId);
      }
      shiftStartSiteId.value = siteId;
    } else {
      // Range selection (Shift+click)
      if (shiftStartSiteId.value === null) {
        shiftStartSiteId.value = siteId;
        newSelection.add(siteId);
      } else {
        const siteIds = sites.value.map((s) => s.id);
        const startIndex = siteIds.indexOf(shiftStartSiteId.value);
        const endIndex = siteIds.indexOf(siteId);

        if (startIndex !== -1 && endIndex !== -1) {
          const [start, end] =
            startIndex < endIndex
              ? [startIndex, endIndex]
              : [endIndex, startIndex];
          for (let i = start; i <= end; i++) {
            newSelection.add(siteIds[i]);
          }
        }
      }
    }

    // Assign new Set to trigger Vue reactivity
    selectedForBatch.value = newSelection;
  }

  // Select sites within geographic bounding box (for map box selection)
  // Uses toggle logic: if all sites in bounds are selected, deselect them; otherwise select them
  function selectSitesInBounds(bounds: {
    minLat: number;
    maxLat: number;
    minLon: number;
    maxLon: number;
  }) {
    // Find sites within bounds
    const sitesInBounds = sites.value.filter(
      (site) =>
        site.latitude >= bounds.minLat &&
        site.latitude <= bounds.maxLat &&
        site.longitude >= bounds.minLon &&
        site.longitude <= bounds.maxLon,
    );

    if (sitesInBounds.length === 0) return;

    // Check if ALL sites in bounds are already selected
    const allSelected = sitesInBounds.every((site) =>
      selectedForBatch.value.has(site.id),
    );

    // Create new Set to ensure Vue reactivity
    const newSelection = new Set(selectedForBatch.value);

    if (allSelected) {
      // Deselect all sites in bounds (toggle off)
      sitesInBounds.forEach((site) => newSelection.delete(site.id));
    } else {
      // Select all sites in bounds (toggle on)
      sitesInBounds.forEach((site) => newSelection.add(site.id));
    }

    // Assign new Set to trigger Vue reactivity
    selectedForBatch.value = newSelection;
  }

  // Filter and select sites by name pattern
  function filterSelectedSitesByName(query: string) {
    if (!query.trim()) return;

    const lowerQuery = query.toLowerCase();
    selectedForBatch.value.clear();
    sites.value.forEach((site) => {
      if (site.name.toLowerCase().includes(lowerQuery)) {
        selectedForBatch.value.add(site.id);
      }
    });
  }

  // Get info about currently selected sites
  function getSelectedSitesInfo() {
    return sites.value.filter((s) => selectedForBatch.value.has(s.id));
  }

  // Clear multi-selection mode state
  function clearMultiSelectionMode() {
    isMultiSelectMode.value = false;
    selectedForBatch.value.clear();
    shiftStartSiteId.value = null;
    currentSelectionScheme.value = null;
  }

  /**
   * Clear all project-related sites data.
   * Called when switching to a new project.
   */
  function clearProjectData() {
    console.log("[SitesStore] Clearing project data...");
    sites.value = [];
    selectedSiteId.value = null;
    selectedForBatch.value.clear();
    error.value = null;
    pendingLat.value = 0;
    pendingLon.value = 0;
    showAddSiteModal.value = false;
  }

  // Register store globally for project isolation
  const storeExport = {
    // State
    sites,
    isLoading,
    isRefreshing, // NEW: Refresh loading state
    error,
    selectedSiteId,
    selectedForBatch,
    // Computed
    selectedSite,
    selectedAudioDirValidation,
    totalFiles,
    currentLocation,
    locationString,
    batchSelectedSites,
    // Actions
    loadSites,
    loadSitesForProject, // NEW: Project-filtered loading
    selectSite,
    addSite,
    updateSite,
    removeSite,
    scanSite,
    scanAllSites, // NEW: Refresh all sites file counts
    updateSiteConfig,
    clearOutputs,
    toggleBatchSelection,
    toggleSiteWithShift, // NEW: Shift+click range selection
    clearBatchSelection,
    selectAllForBatch,
    // Checkpoint management
    getCheckpointStatus,
    resetCheckpoint,
    validateCheckpoint,
    pendingLat,
    pendingLon,
    showAddSiteModal,
    clearProjectData,
    // Multi-select state and functions
    isMultiSelectMode,
    siteSelectionSchemes,
    currentSelectionScheme,
    loadSiteSelectionSchemes,
    createSiteSelectionScheme,
    loadSiteSelectionScheme,
    deleteSiteSelectionScheme,
    toggleSiteWithRange,
    selectSitesInBounds,
    filterSelectedSitesByName,
    getSelectedSitesInfo,
    clearMultiSelectionMode,
  };

  // Register globally for project isolation
  (window as any).__sitesStore = storeExport;

  return storeExport;
});
