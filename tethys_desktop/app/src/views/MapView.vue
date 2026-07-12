<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from "vue";
import L from "leaflet";
import { useSitesStore } from "@/stores/sites";
import { useProjectsStore } from "@/stores/projects";
import { useI18n } from "vue-i18n";
import MapMultiSelectPanel from "@/components/MapMultiSelectPanel.vue";

// Box selection state (drag-to-select)
const isBoxSelecting = ref(false);
const boxSelectionStart = ref<{ x: number; y: number } | null>(null);
const boxSelectionEnd = ref<{ x: number; y: number } | null>(null);

// Multi-select panel toggle
const showMultiSelectPanel = ref(false);

function toggleMultiSelectMode() {
  showMultiSelectPanel.value = !showMultiSelectPanel.value;
  sitesStore.isMultiSelectMode = showMultiSelectPanel.value;

  // Close site info panel when multi-select opens to prevent overlap
  if (showMultiSelectPanel.value) {
    sitesStore.selectSite(null);
  }

  if (!showMultiSelectPanel.value) {
    sitesStore.clearMultiSelectionMode();
  }
}

function handleMultiSiteApply(siteIds: string[]) {
  console.log(
    "[MapView] Applied multi-site selection:",
    siteIds.length,
    "sites",
  );
  showMultiSelectPanel.value = false;
}

const { t } = useI18n();

const sitesStore = useSitesStore();
const projectsStore = useProjectsStore();

const mapContainer = ref<HTMLDivElement | null>(null);
let map: L.Map | null = null;
// Use L.CircleMarker for reliable positioning (no CSS transform issues with divIcon)
// Store multiple markers per site/selection for world copies (horizontal map repeat)
let selectionMarkers: L.CircleMarker[] = [];
const siteMarkers = new Map<string, L.CircleMarker[]>();

// Longitude offsets for world copies (covers 5 world copies: -2, -1, 0, +1, +2)
// This ensures markers are visible even when zoomed out to see multiple world copies
const WORLD_COPY_OFFSETS = [0, -360, 360, -720, 720];

// Normalize longitude to -180 ~ 180 range
// This ensures coordinates are always in the standard range regardless of which world copy was clicked
function normalizeLongitude(lon: number): number {
  // Shift to 0-360 range, then shift back to -180-180
  return ((((lon + 180) % 360) + 360) % 360) - 180;
}

const cursorLat = ref(31.2304);
const cursorLon = ref(121.4737);
const selectedLat = ref<number | null>(null);
const selectedLon = ref<number | null>(null);
const showAddSitePrompt = ref(false);

// Manual lat/lon input mode
const showManualInput = ref(false);
const manualLat = ref("");
const manualLon = ref("");

// Context menu state
const showContextMenu = ref(false);
const contextMenuX = ref(0);
const contextMenuY = ref(0);

// Site info panel dragging state (reserved for future feature)
// const panelPosition = ref({ x: -1, y: 12 }); // -1 means use right:12px
// const isDragging = ref(false);
// const dragOffset = ref({ x: 0, y: 0 });

// Animated popover position tracking
const markerScreenPos = ref<{ x: number; y: number } | null>(null);
const popoverStyle = ref<{ left: string; top: string }>({
  left: "0px",
  top: "0px",
});

// Update marker screen position when selection changes or map moves
function updateMarkerScreenPosition() {
  if (!map || !sitesStore.selectedSite) {
    markerScreenPos.value = null;
    return;
  }

  const { latitude, longitude } = sitesStore.selectedSite;
  const containerPoint = map.latLngToContainerPoint([latitude, longitude]);

  markerScreenPos.value = {
    x: containerPoint.x,
    y: containerPoint.y,
  };

  // Position popover to the right of the marker with offset
  const containerRect = mapContainer.value?.getBoundingClientRect();
  if (containerRect) {
    const popoverWidth = 280;
    const popoverHeight = 200;
    const offsetX = 30;
    const offsetY = -popoverHeight / 2;

    // Calculate position, ensuring it stays within bounds
    let left = containerPoint.x + offsetX;
    let top = containerPoint.y + offsetY;

    // If popover would go off right edge, place it on the left
    if (left + popoverWidth > containerRect.width - 10) {
      left = containerPoint.x - popoverWidth - offsetX;
    }

    // Constrain top/bottom
    top = Math.max(
      10,
      Math.min(top, containerRect.height - popoverHeight - 10),
    );

    popoverStyle.value = {
      left: `${left}px`,
      top: `${top}px`,
    };
  }
}

// NOTE: Commented out - reserved for future panel dragging feature
// function _startPanelDrag(e: MouseEvent) {
//   isDragging.value = true;
//   const panel = e.currentTarget as HTMLElement;
//   const rect = panel.parentElement?.getBoundingClientRect();
//   if (rect) {
//     dragOffset.value = {
//       x: e.clientX - (rect.right - panel.offsetWidth - 12),
//       y: e.clientY - panelPosition.value.y,
//     };
//   }
//   document.addEventListener("mousemove", onPanelDrag);
//   document.addEventListener("mouseup", stopPanelDrag);
// }

// function onPanelDrag(e: MouseEvent) {
//   if (!isDragging.value) return;
//   const container = mapContainer.value?.parentElement;
//   if (!container) return;
//   const rect = container.getBoundingClientRect();

//   let newX = rect.right - e.clientX - dragOffset.value.x;
//   let newY = e.clientY - dragOffset.value.y;

//   // Constrain within bounds
//   newX = Math.max(0, Math.min(newX, rect.width - 320));
//   newY = Math.max(0, Math.min(newY, rect.height - 200));

//   panelPosition.value = { x: newX, y: newY };
// }

// function stopPanelDrag() {
//   isDragging.value = false;
//   document.removeEventListener("mousemove", onPanelDrag);
//   document.removeEventListener("mouseup", stopPanelDrag);
// }
const contextMenuSiteId = ref<string | null>(null);

// Site config modal state
const showSiteConfigModal = ref(false);
const configSite = ref<any>(null);
const configAudioDir = ref("");
const configOutputDir = ref("");

// Clear all markers from map
function clearAllMarkers() {
  if (!map) return;

  // Clear site markers (each site has multiple world copy markers)
  siteMarkers.forEach((markers) => {
    markers.forEach((m) => map!.removeLayer(m));
  });
  siteMarkers.clear();

  // Clear selection markers
  clearSelectionMarker();
}

// Helper function to create markers for all world copies
function createMarkersForWorldCopies(
  lat: number,
  lon: number,
  options: L.CircleMarkerOptions,
  onClick?: (e: L.LeafletMouseEvent) => void,
  onContextMenu?: (e: L.LeafletMouseEvent) => void,
  popupContent?: string,
): L.CircleMarker[] {
  if (!map) return [];

  const markers: L.CircleMarker[] = [];

  WORLD_COPY_OFFSETS.forEach((offset) => {
    const marker = L.circleMarker([lat, lon + offset], options).addTo(map!);

    if (popupContent) {
      marker.bindPopup(popupContent);
    }

    if (onClick) {
      marker.on("click", onClick);
    }

    if (onContextMenu) {
      marker.on("contextmenu", onContextMenu);
    }

    markers.push(marker);
  });

  return markers;
}

function updateMarkers() {
  if (!map) return;

  // Clear existing site markers (each site has multiple world copy markers)
  siteMarkers.forEach((markers) => {
    markers.forEach((m) => map!.removeLayer(m));
  });
  siteMarkers.clear();

  // Only add markers if a project is selected
  if (!projectsStore.currentProjectId) {
    return;
  }

  // Add site markers using CircleMarker for all world copies
  sitesStore.sites.forEach((site) => {
    const isSelected = sitesStore.selectedSiteId === site.id;

    const markerOptions: L.CircleMarkerOptions = {
      radius: 10,
      // Prevent marker click from bubbling to the map click handler (which is used for "Add Site")
      // Without this, clicking a site marker can also trigger the map click handler and immediately clear selection.
      bubblingMouseEvents: false,
      fillColor: "#facc15",
      color: isSelected ? "#000" : "rgba(0,0,0,0.5)",
      weight: isSelected ? 3 : 2,
      opacity: 1,
      fillOpacity: 0.9,
    };

    const popupContent = `<b>${site.name}</b><br>${t("site.files")}: ${site.file_count}`;

    // Click handler with Shift support for multi-select
    const handleClick = (e: L.LeafletMouseEvent) => {
      const shiftKey = e.originalEvent?.shiftKey || false;
      const ctrlKey =
        e.originalEvent?.ctrlKey || e.originalEvent?.metaKey || false;

      if (shiftKey) {
        // Shift+click: range selection (always works, no mode required)
        sitesStore.toggleSiteWithShift(site.id, true);
      } else if (ctrlKey) {
        // Ctrl/Cmd+click: toggle individual selection
        sitesStore.toggleBatchSelection(site.id);
      } else {
        // Normal click: select as single site and set as range start point
        sitesStore.selectSite(site.id);
        // Set as shift start point for potential range selection
        sitesStore.toggleSiteWithShift(site.id, false);
      }
    };

    // Right-click for context menu
    const handleContextMenu = (e: L.LeafletMouseEvent) => {
      e.originalEvent.preventDefault();
      contextMenuX.value = e.originalEvent.clientX;
      contextMenuY.value = e.originalEvent.clientY;
      contextMenuSiteId.value = site.id;
      showContextMenu.value = true;
    };

    const markers = createMarkersForWorldCopies(
      site.latitude,
      site.longitude,
      markerOptions,
      handleClick,
      handleContextMenu,
      popupContent,
    );

    siteMarkers.set(site.id, markers);
  });
}

// Clear selection markers only (all world copies)
function clearSelectionMarker() {
  if (selectionMarkers.length > 0 && map) {
    selectionMarkers.forEach((m) => map!.removeLayer(m));
    selectionMarkers = [];
  }
  selectedLat.value = null;
  selectedLon.value = null;
  showAddSitePrompt.value = false;
}

// Watch for project changes to clear/update markers
watch(
  () => projectsStore.currentProjectId,
  (newId, oldId) => {
    // Skip if map not initialized yet
    if (!map) return;

    if (newId !== oldId) {
      clearAllMarkers();
      if (newId) {
        // Project switched, markers will be updated when sites load
        updateMarkers();
      }
    }
  },
);

// Watch for site changes to update map (only if project is selected)
watch(
  () => sitesStore.sites,
  () => {
    // Skip if map not initialized yet
    if (!map) return;

    if (projectsStore.currentProjectId) {
      updateMarkers();
    }
  },
  { deep: true },
);
watch(
  () => sitesStore.selectedSiteId,
  (newId) => {
    // Update marker styles for selection (all world copies)
    siteMarkers.forEach((markers, siteId) => {
      const style =
        siteId === newId
          ? { color: "#000", weight: 3 }
          : { color: "rgba(0,0,0,0.5)", weight: 2 };
      markers.forEach((marker) => marker.setStyle(style));
    });

    // Update popover position for new selection
    if (newId) {
      // Small delay to ensure marker is rendered
      setTimeout(() => updateMarkerScreenPosition(), 50);
    } else {
      markerScreenPos.value = null;
    }
  },
);

onMounted(() => {
  if (!mapContainer.value) return;

  // Clear sites if no project is selected on mount
  if (!projectsStore.currentProjectId) {
    sitesStore.sites = [];
    sitesStore.selectedSiteId = null;
  }

  // Initialize Leaflet map with zoom constraints
  map = L.map(mapContainer.value, {
    center: [31.23, 121.47],
    zoom: 3,
    minZoom: 2, // Limit minimum zoom to prevent seeing too many world copies
    maxZoom: 18, // Standard max zoom
    zoomControl: true,
    worldCopyJump: true, // Seamlessly jump between world copies when panning
  });

  // Light/frosted tile layer
  L.tileLayer(
    "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png",
    {
      attribution: "",
    },
  ).addTo(map);

  // Only show markers if there's a project
  if (projectsStore.currentProjectId) {
    updateMarkers();
  }

  // Track cursor position (normalize longitude for display)
  map.on("mousemove", (e: L.LeafletMouseEvent) => {
    cursorLat.value = e.latlng.lat;
    cursorLon.value = normalizeLongitude(e.latlng.lng);
  });

  // Update popover position when map moves or zooms
  map.on("move", updateMarkerScreenPosition);
  map.on("zoom", updateMarkerScreenPosition);

  // Click to select point for new site (only if project is selected)
  map.on("click", (e: L.LeafletMouseEvent) => {
    // Don't allow adding sites if no project
    if (!projectsStore.currentProjectId) {
      return;
    }

    // If clicking an interactive layer (e.g., a CircleMarker site), don't trigger "Add Site" selection.
    const clickTarget = e.originalEvent?.target as HTMLElement | null;
    if (
      clickTarget?.closest?.(".leaflet-popup") ||
      clickTarget?.closest?.(".leaflet-marker-icon") ||
      clickTarget?.closest?.(".leaflet-interactive")
    ) {
      return;
    }

    // Validate latlng
    if (
      !e.latlng ||
      typeof e.latlng.lat !== "number" ||
      typeof e.latlng.lng !== "number"
    ) {
      console.error("[MapView] Invalid latlng from click event:", e.latlng);
      return;
    }

    const clickedLat = e.latlng.lat;
    // Normalize longitude to -180 ~ 180 range (handles clicks on any world copy)
    const clickedLon = normalizeLongitude(e.latlng.lng);

    console.log(
      "[MapView] Map clicked at:",
      clickedLat,
      clickedLon,
      "(original lng:",
      e.latlng.lng,
      ")",
    );

    // Clear existing selection marker
    clearSelectionMarker();

    // Store selected coordinates (normalized)
    selectedLat.value = clickedLat;
    selectedLon.value = clickedLon;

    // Add selection markers for all world copies
    selectionMarkers = createMarkersForWorldCopies(clickedLat, clickedLon, {
      radius: 14,
      fillColor: "#facc15",
      color: "#facc15",
      weight: 3,
      opacity: 1,
      fillOpacity: 0.4,
    });

    showAddSitePrompt.value = true;
    sitesStore.selectSite(null); // Deselect existing site
  });
});

function handleScan() {
  if (sitesStore.selectedSiteId) {
    sitesStore.scanSite(sitesStore.selectedSiteId);
  }
}

async function handleDelete() {
  if (sitesStore.selectedSiteId && confirm(t("messages.confirmDeleteSource"))) {
    await sitesStore.removeSite(sitesStore.selectedSiteId);
  }
}

function confirmAddSite() {
  if (selectedLat.value !== null && selectedLon.value !== null) {
    // Set pending coordinates and show the modal via store
    sitesStore.pendingLat = selectedLat.value;
    sitesStore.pendingLon = selectedLon.value;
    sitesStore.showAddSiteModal = true;

    // Clear selection marker
    clearSelectionMarker();
  }
  showAddSitePrompt.value = false;
  showManualInput.value = false;
}

function cancelSelection() {
  clearSelectionMarker();
  showManualInput.value = false;
  manualLat.value = "";
  manualLon.value = "";
}

// Toggle manual input mode
function toggleManualInput() {
  showManualInput.value = !showManualInput.value;
  if (showManualInput.value) {
    // Pre-fill with cursor position if available
    manualLat.value = cursorLat.value.toFixed(6);
    manualLon.value = cursorLon.value.toFixed(6);
  }
}

// Apply manual lat/lon input
function applyManualInput() {
  const lat = parseFloat(manualLat.value);
  const lon = parseFloat(manualLon.value);

  if (
    isNaN(lat) ||
    isNaN(lon) ||
    lat < -90 ||
    lat > 90 ||
    lon < -180 ||
    lon > 180
  ) {
    alert("Invalid coordinates. Latitude: -90 to 90, Longitude: -180 to 180");
    return;
  }

  // Clear existing selection marker
  clearSelectionMarker();

  // Store and create new marker
  selectedLat.value = lat;
  selectedLon.value = lon;

  if (map) {
    // Add selection markers for all world copies
    selectionMarkers = createMarkersForWorldCopies(lat, lon, {
      radius: 14,
      fillColor: "#facc15",
      color: "#facc15",
      weight: 3,
      opacity: 1,
      fillOpacity: 0.4,
    });

    // Pan to the location
    map.setView([lat, lon], Math.max(map.getZoom() || 3, 8));
  }

  showAddSitePrompt.value = true;
  showManualInput.value = false;
}

// Box selection handlers (drag-to-select on map)
function startBoxSelection(e: MouseEvent) {
  // Only start box selection with Ctrl/Cmd key held
  if (!e.ctrlKey && !e.metaKey) return;
  if (!projectsStore.currentProjectId) return;

  e.preventDefault();
  isBoxSelecting.value = true;
  boxSelectionStart.value = { x: e.clientX, y: e.clientY };
  boxSelectionEnd.value = { x: e.clientX, y: e.clientY };

  // Prevent map from dragging during box selection
  if (map) {
    map.dragging.disable();
  }
}

function updateBoxSelection(e: MouseEvent) {
  if (!isBoxSelecting.value || !boxSelectionStart.value) return;

  boxSelectionEnd.value = { x: e.clientX, y: e.clientY };
}

function endBoxSelection(_e: MouseEvent) {
  if (
    !isBoxSelecting.value ||
    !boxSelectionStart.value ||
    !boxSelectionEnd.value ||
    !map
  ) {
    resetBoxSelection();
    return;
  }

  // Convert screen coordinates to map coordinates
  const containerEl = mapContainer.value;
  if (!containerEl) {
    resetBoxSelection();
    return;
  }

  const containerRect = containerEl.getBoundingClientRect();

  // Get corner points in container-relative pixels
  const startX = boxSelectionStart.value.x - containerRect.left;
  const startY = boxSelectionStart.value.y - containerRect.top;
  const endX = boxSelectionEnd.value.x - containerRect.left;
  const endY = boxSelectionEnd.value.y - containerRect.top;

  // Convert to lat/lng using Leaflet's containerPointToLatLng
  const startLatLng = map.containerPointToLatLng([startX, startY]);
  const endLatLng = map.containerPointToLatLng([endX, endY]);

  const bounds = {
    minLat: Math.min(startLatLng.lat, endLatLng.lat),
    maxLat: Math.max(startLatLng.lat, endLatLng.lat),
    minLon: Math.min(startLatLng.lng, endLatLng.lng),
    maxLon: Math.max(startLatLng.lng, endLatLng.lng),
  };

  // Select sites within bounds
  sitesStore.selectSitesInBounds(bounds);

  resetBoxSelection();
}

function resetBoxSelection() {
  isBoxSelecting.value = false;
  boxSelectionStart.value = null;
  boxSelectionEnd.value = null;

  // Re-enable map dragging
  if (map) {
    map.dragging.enable();
  }
}

// Compute selection box CSS styles
function getBoxSelectionStyle() {
  if (!boxSelectionStart.value || !boxSelectionEnd.value) return {};

  const minX = Math.min(boxSelectionStart.value.x, boxSelectionEnd.value.x);
  const minY = Math.min(boxSelectionStart.value.y, boxSelectionEnd.value.y);
  const width = Math.abs(boxSelectionEnd.value.x - boxSelectionStart.value.x);
  const height = Math.abs(boxSelectionEnd.value.y - boxSelectionStart.value.y);

  const containerEl = mapContainer.value;
  if (!containerEl) return {};

  const containerRect = containerEl.getBoundingClientRect();

  return {
    left: minX - containerRect.left + "px",
    top: minY - containerRect.top + "px",
    width: width + "px",
    height: height + "px",
  };
}

// Keyboard shortcuts
function handleKeydown(e: KeyboardEvent) {
  // Escape to cancel point selection or box selection
  if (e.key === "Escape") {
    if (isBoxSelecting.value) {
      resetBoxSelection();
    } else if (showAddSitePrompt.value) {
      cancelSelection();
    }
  }
  // Enter to confirm point selection
  if (
    e.key === "Enter" &&
    showAddSitePrompt.value &&
    selectedLat.value !== null
  ) {
    confirmAddSite();
  }
}

onMounted(() => {
  window.addEventListener("keydown", handleKeydown);
});

onUnmounted(() => {
  window.removeEventListener("keydown", handleKeydown);

  // Clean up ALL markers before removing map (all world copies)
  if (selectionMarkers.length > 0 && map) {
    selectionMarkers.forEach((m) => map!.removeLayer(m));
    selectionMarkers = [];
  }

  siteMarkers.forEach((markers) => {
    if (map) markers.forEach((m) => map!.removeLayer(m));
  });
  siteMarkers.clear();

  if (map) {
    map.remove();
    map = null;
  }
});

// Context menu actions
function hideContextMenu() {
  showContextMenu.value = false;
  contextMenuSiteId.value = null;
}

function openSiteConfig() {
  const site = sitesStore.sites.find((s) => s.id === contextMenuSiteId.value);
  if (site) {
    configSite.value = site;
    configAudioDir.value = site.audio_dir || "";
    configOutputDir.value = site.output_dir || "";
    showSiteConfigModal.value = true;
  }
  hideContextMenu();
}

function runAnalysisForSite() {
  if (contextMenuSiteId.value) {
    sitesStore.selectSite(contextMenuSiteId.value);
    // Trigger analysis via store
  }
  hideContextMenu();
}

async function saveSiteConfig() {
  if (!configSite.value) return;

  try {
    // Update site with new paths
    await sitesStore.updateSite(configSite.value.id, {
      audio_dir: configAudioDir.value || undefined,
      output_dir: configOutputDir.value || undefined,
      site_config: {
        ...(configSite.value.site_config || {}),
        audio_dir: configAudioDir.value || undefined,
        output_dir: configOutputDir.value || undefined,
      },
    });

    // Auto-scan to count audio files in the new directory
    if (configAudioDir.value) {
      await sitesStore.scanSite(configSite.value.id);
    }
  } catch (e) {
    console.error("Failed to update site config:", e);
  }

  showSiteConfigModal.value = false;
  configSite.value = null;
}

// Native folder picker via backend API
async function browseAudioDir() {
  try {
    const response = await fetch(
      "http://127.0.0.1:17890/api/config/browse-folder?title=Select%20Audio%20Directory",
    );
    const data = await response.json();
    if (data.path) {
      configAudioDir.value = data.path;
    }
  } catch (e) {
    console.error("Browse audio dir failed:", e);
  }
}

async function browseOutputDir() {
  try {
    const response = await fetch(
      "http://127.0.0.1:17890/api/config/browse-folder?title=Select%20Output%20Directory",
    );
    const data = await response.json();
    if (data.path) {
      configOutputDir.value = data.path;
    }
  } catch (e) {
    console.error("Browse output dir failed:", e);
  }
}
</script>

<template>
  <div
    class="map-view"
    @mousedown="startBoxSelection"
    @mousemove="updateBoxSelection"
    @mouseup="endBoxSelection"
    @mouseleave="resetBoxSelection"
  >
    <div ref="mapContainer" class="map-container"></div>

    <!-- Box Selection Overlay -->
    <div
      v-if="isBoxSelecting && boxSelectionStart && boxSelectionEnd"
      class="box-selection-overlay"
      :style="getBoxSelectionStyle()"
    ></div>

    <!-- Map overlay coords -->
    <div class="map-overlay">
      <div class="map-coords clip-sm">
        LAT: <span>{{ cursorLat.toFixed(4) }}</span> | LON:
        <span>{{ cursorLon.toFixed(4) }}</span>
      </div>
    </div>

    <!-- Multi-Select Toolbar -->
    <div class="map-toolbar">
      <button
        class="toolbar-btn"
        :class="{ active: showMultiSelectPanel }"
        @click="toggleMultiSelectMode"
        title="Multi-select sites"
      >
        <span class="toolbar-icon">[M]</span>
        <span class="toolbar-label">Multi-Select</span>
        <span v-if="sitesStore.selectedForBatch.size > 0" class="toolbar-badge">
          {{ sitesStore.selectedForBatch.size }}
        </span>
      </button>
    </div>

    <!-- Multi-Select Panel -->
    <MapMultiSelectPanel
      v-if="showMultiSelectPanel"
      @close="toggleMultiSelectMode"
      @applySelection="handleMultiSiteApply"
    />

    <!-- SVG Connector Line from Marker to Popover -->
    <svg
      v-if="sitesStore.selectedSite && markerScreenPos"
      class="popover-connector"
      :style="{ pointerEvents: 'none' }"
    >
      <line
        :x1="markerScreenPos.x"
        :y1="markerScreenPos.y"
        :x2="parseInt(popoverStyle.left) + 10"
        :y2="parseInt(popoverStyle.top) + 100"
        stroke="var(--yellow)"
        stroke-width="2"
        stroke-dasharray="4 2"
        opacity="0.7"
      />
      <circle
        :cx="markerScreenPos.x"
        :cy="markerScreenPos.y"
        r="6"
        fill="var(--yellow)"
        opacity="0.5"
      />
    </svg>

    <!-- Animated Site Information Popover -->
    <Transition name="popover-slide">
      <div
        v-if="sitesStore.selectedSite && markerScreenPos"
        class="site-popover"
        :style="popoverStyle"
      >
        <div class="popover-header">
          <div class="header-title">
            <svg
              class="site-icon"
              viewBox="0 0 24 24"
              width="16"
              height="16"
              fill="none"
              stroke="var(--yellow)"
              stroke-width="2"
            >
              <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
              <circle cx="12" cy="10" r="3" />
            </svg>
            <h3>{{ sitesStore.selectedSite.name }}</h3>
          </div>
          <button class="close-btn" @click.stop="sitesStore.selectSite(null)">
            &times;
          </button>
        </div>

        <div class="popover-content">
          <div class="info-row">
            <span class="info-label">{{ t("map.coordinates") }}</span>
            <span class="info-value mono">
              {{ sitesStore.selectedSite.latitude.toFixed(4) }},
              {{ sitesStore.selectedSite.longitude.toFixed(4) }}
            </span>
          </div>
          <div class="info-row">
            <span class="info-label">{{ t("site.files") }}</span>
            <span class="info-badge">{{
              sitesStore.selectedSite.file_count
            }}</span>
          </div>
          <div
            v-if="sitesStore.selectedSite.audio_dir"
            class="info-row audio-path"
          >
            <span class="info-label">{{ t("project.audioDirectory") }}</span>
            <span
              class="info-value path"
              :title="sitesStore.selectedSite.audio_dir"
            >
              {{ sitesStore.selectedSite.audio_dir }}
            </span>
          </div>
        </div>

        <div class="popover-actions">
          <button
            class="btn-popover"
            @click="handleScan"
            :title="t('actions.refresh')"
          >
            <svg
              viewBox="0 0 24 24"
              width="12"
              height="12"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <polyline points="23 4 23 10 17 10" />
              <polyline points="1 20 1 14 7 14" />
              <path
                d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"
              />
            </svg>
            {{ t("actions.refresh") }}
          </button>
          <button
            class="btn-popover danger"
            @click="handleDelete"
            :title="t('actions.delete')"
          >
            <svg
              viewBox="0 0 24 24"
              width="12"
              height="12"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <polyline points="3 6 5 6 21 6" />
              <path
                d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"
              />
            </svg>
            {{ t("actions.delete") }}
          </button>
        </div>
      </div>
    </Transition>

    <!-- Add site prompt -->
    <div
      v-if="showAddSitePrompt && selectedLat !== null"
      class="add-site-prompt clip-md"
    >
      <div class="prompt-header">{{ t("site.addNewSite") }}</div>
      <div class="prompt-coords">
        <span>LAT: {{ selectedLat?.toFixed(6) }}</span>
        <span>LON: {{ selectedLon?.toFixed(6) }}</span>
      </div>
      <div class="prompt-actions">
        <button class="btn-confirm" @click="confirmAddSite" title="Enter">
          {{ t("actions.addSite") }}
        </button>
        <button class="btn-cancel" @click="cancelSelection" title="Escape">
          {{ t("actions.cancel") }}
        </button>
      </div>
      <div class="prompt-hint">
        Press <kbd>Enter</kbd> to confirm, <kbd>Esc</kbd> to cancel
      </div>
    </div>

    <!-- Manual input panel (shown when clicking "Enter Coordinates" button) -->
    <div v-if="showManualInput" class="manual-input-panel clip-md">
      <div class="prompt-header">Enter Coordinates</div>
      <div class="input-group">
        <label>Latitude (-90 to 90):</label>
        <input
          v-model="manualLat"
          type="text"
          placeholder="e.g., 31.2304"
          class="coord-input"
        />
      </div>
      <div class="input-group">
        <label>Longitude (-180 to 180):</label>
        <input
          v-model="manualLon"
          type="text"
          placeholder="e.g., 121.4737"
          class="coord-input"
        />
      </div>
      <div class="prompt-actions">
        <button class="btn-confirm" @click="applyManualInput">
          Go to Location
        </button>
        <button class="btn-cancel" @click="showManualInput = false">
          Cancel
        </button>
      </div>
    </div>

    <!-- No project selected overlay -->
    <div v-if="!projectsStore.currentProjectId" class="no-project-overlay">
      <div class="no-project-content">
        <svg
          viewBox="0 0 24 24"
          width="48"
          height="48"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
        >
          <path d="M3 3h7l2 3h9v14H3z" />
          <line x1="12" y1="11" x2="12" y2="17" />
          <line x1="9" y1="14" x2="15" y2="14" />
        </svg>
        <h3>No Project Selected</h3>
        <p>Select or create a project to manage sites</p>
      </div>
    </div>

    <!-- Floating action button for manual input -->
    <button
      v-if="
        projectsStore.currentProjectId && !showAddSitePrompt && !showManualInput
      "
      class="fab-manual-input"
      @click="toggleManualInput"
      title="Enter coordinates manually"
    >
      <svg
        viewBox="0 0 24 24"
        width="20"
        height="20"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
      >
        <circle cx="12" cy="12" r="10" />
        <line x1="12" y1="8" x2="12" y2="16" />
        <line x1="8" y1="12" x2="16" y2="12" />
      </svg>
    </button>

    <!-- Context Menu -->
    <Teleport to="body">
      <div
        v-if="showContextMenu"
        class="context-menu"
        :style="{ left: contextMenuX + 'px', top: contextMenuY + 'px' }"
        @click.stop
      >
        <button class="menu-item" @click="openSiteConfig">
          <svg
            class="menu-icon"
            viewBox="0 0 24 24"
            width="14"
            height="14"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <circle cx="12" cy="12" r="3" />
            <path
              d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"
            />
          </svg>
          Configure I/O Paths
        </button>
        <button class="menu-item" @click="runAnalysisForSite">
          <svg
            class="menu-icon"
            viewBox="0 0 24 24"
            width="14"
            height="14"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <polygon points="5 3 19 12 5 21 5 3" />
          </svg>
          Run Analysis
        </button>
        <div class="menu-divider"></div>
        <button
          class="menu-item danger"
          @click="
            handleDelete;
            hideContextMenu();
          "
        >
          <svg
            class="menu-icon"
            viewBox="0 0 24 24"
            width="14"
            height="14"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <polyline points="3 6 5 6 21 6" />
            <path
              d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"
            />
          </svg>
          Delete Site
        </button>
      </div>
      <div
        v-if="showContextMenu"
        class="context-menu-backdrop"
        @click="hideContextMenu"
      ></div>
    </Teleport>

    <!-- Site Config Modal -->
    <Teleport to="body">
      <div
        v-if="showSiteConfigModal"
        class="modal-overlay"
        @click.self="showSiteConfigModal = false"
      >
        <div class="modal-container">
          <div class="modal-header">
            <h2>{{ configSite?.name }} - I/O Configuration</h2>
            <button class="close-btn" @click="showSiteConfigModal = false">
              &times;
            </button>
          </div>
          <div class="modal-content">
            <div class="form-group">
              <label>Audio Input Directory</label>
              <div class="input-with-btn">
                <input
                  v-model="configAudioDir"
                  type="text"
                  class="text-input"
                  placeholder="Path to audio files..."
                />
                <button
                  class="browse-btn"
                  @click="browseAudioDir"
                  title="Browse"
                >
                  <svg
                    viewBox="0 0 24 24"
                    width="16"
                    height="16"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2"
                  >
                    <path
                      d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"
                    />
                  </svg>
                </button>
              </div>
              <p class="hint">Leave empty if using project default</p>
            </div>
            <div class="form-group">
              <label>Output Directory</label>
              <div class="input-with-btn">
                <input
                  v-model="configOutputDir"
                  type="text"
                  class="text-input"
                  placeholder="Path for analysis results..."
                />
                <button
                  class="browse-btn"
                  @click="browseOutputDir"
                  title="Browse"
                >
                  <svg
                    viewBox="0 0 24 24"
                    width="16"
                    height="16"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="2"
                  >
                    <path
                      d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"
                    />
                  </svg>
                </button>
              </div>
              <p class="hint">
                Checkpoint files will be saved here. Defaults to project output
                subfolder.
              </p>
            </div>
          </div>
          <div class="modal-footer">
            <button class="btn-secondary" @click="showSiteConfigModal = false">
              Cancel
            </button>
            <button class="btn-primary" @click="saveSiteConfig">
              Save Configuration
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.map-view {
  width: 100%;
  height: 100%;
  position: relative;
}

/* Box Selection Overlay */
.box-selection-overlay {
  position: absolute;
  background: rgba(59, 130, 246, 0.2);
  border: 2px dashed #3b82f6;
  pointer-events: none;
  z-index: 1001;
}

.map-container {
  width: 100%;
  height: 100%;
  background: rgba(240, 240, 235, 0.03);
  cursor: crosshair;
}

/* Override leaflet default cursor */
.map-container :deep(.leaflet-container) {
  cursor: crosshair !important;
}

.map-container :deep(.leaflet-grab) {
  cursor: crosshair !important;
}

.map-container :deep(.leaflet-dragging .leaflet-grab) {
  cursor: grabbing !important;
}

.map-overlay {
  position: absolute;
  bottom: 60px;
  left: 12px;
  z-index: 1000;
}

.map-coords {
  padding: 6px 10px;
  background: rgba(0, 0, 0, 0.7);
  border: 1px solid var(--border);
  backdrop-filter: blur(8px);
  font-family: "Roboto Mono", monospace;
  font-size: 9px;
  color: var(--text-dim);
}

.map-coords span {
  color: var(--yellow);
}

/* Leaflet Marker Fixes */
/* Hide any orphaned or improperly positioned markers */
:deep(.leaflet-marker-icon) {
  /* Ensure markers are positioned correctly */
  position: absolute !important;
  left: 0 !important;
  top: 0 !important;
}

/* Selection marker should be on top */
:deep(.selection-marker) {
  z-index: 1000 !important;
}

/* Temporary marker for visual feedback */
:deep(.leaflet-marker-pane .selection-marker) {
  opacity: 1 !important;
}

/* Pulse ring animation for selection marker */
:deep(.pulse-ring) {
  display: block;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--yellow, #facc15);
  animation: pulse 1.5s ease-out infinite;
}

@keyframes pulse {
  0% {
    transform: scale(0.6);
    opacity: 1;
  }
  100% {
    transform: scale(1.5);
    opacity: 0;
  }
}

/* Site marker styles */
:deep(.site-marker) {
  display: flex;
  align-items: center;
  justify-content: center;
}

:deep(.site-marker::before) {
  content: "";
  width: 12px;
  height: 12px;
  background: var(--blue, #3b82f6);
  border: 2px solid white;
  border-radius: 50%;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.3);
}

:deep(.site-marker.active::before) {
  background: var(--yellow, #facc15);
  transform: scale(1.2);
}

/* Add site prompt */
.add-site-prompt {
  position: absolute;
  bottom: 20px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 1001;
  background: rgba(15, 23, 42, 0.95);
  border: 1px solid var(--yellow);
  padding: 16px 20px;
  min-width: 280px;
  backdrop-filter: blur(12px);
}

.prompt-header {
  font-size: 12px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
  margin-bottom: 10px;
}

.prompt-coords {
  display: flex;
  gap: 16px;
  font-family: "Roboto Mono", monospace;
  font-size: 11px;
  color: var(--text);
  margin-bottom: 12px;
}

.prompt-actions {
  display: flex;
  gap: 8px;
}

.btn-confirm {
  flex: 1;
  padding: 8px 16px;
  background: var(--yellow);
  color: #000;
  border: none;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
  transition: opacity 0.2s;
}

.btn-confirm:hover {
  opacity: 0.9;
}

.btn-cancel {
  padding: 8px 16px;
  background: transparent;
  color: var(--text-dim);
  border: 1px solid var(--border);
  font-size: 11px;
  cursor: pointer;
}

.btn-cancel:hover {
  border-color: var(--text-dim);
  color: var(--text);
}

.prompt-hint {
  margin-top: 8px;
  font-size: 10px;
  color: var(--text-dim);
  text-align: center;
}

.prompt-hint kbd {
  background: rgba(255, 255, 255, 0.1);
  padding: 2px 6px;
  border-radius: 3px;
  font-family: "Roboto Mono", monospace;
  font-size: 9px;
  border: 1px solid var(--border);
}

/* Manual input panel */
.manual-input-panel {
  position: absolute;
  bottom: 60px;
  left: 50%;
  transform: translateX(-50%);
  padding: 16px;
  background: rgba(15, 23, 42, 0.95);
  backdrop-filter: blur(16px);
  border: 1px solid var(--yellow);
  z-index: 1000;
  min-width: 280px;
}

.input-group {
  margin-bottom: 12px;
}

.input-group label {
  display: block;
  font-size: 11px;
  color: var(--text-dim);
  margin-bottom: 4px;
}

.coord-input {
  width: 100%;
  padding: 8px 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid var(--border);
  color: var(--text);
  font-family: "Roboto Mono", monospace;
  font-size: 12px;
  border-radius: 4px;
}

.coord-input:focus {
  outline: none;
  border-color: var(--yellow);
}

/* No project overlay */
.no-project-overlay {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(15, 23, 42, 0.85);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 500;
}

.no-project-content {
  text-align: center;
  color: var(--text-dim);
}

.no-project-content svg {
  margin-bottom: 16px;
  opacity: 0.5;
}

.no-project-content h3 {
  font-size: 1.2rem;
  color: var(--text);
  margin: 0 0 8px;
}

.no-project-content p {
  font-size: 0.85rem;
  margin: 0;
}

/* Floating action button for manual input */
.fab-manual-input {
  position: absolute;
  bottom: 24px;
  right: 24px;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: var(--yellow);
  border: none;
  color: #000;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(250, 204, 21, 0.3);
  transition:
    transform 0.2s,
    box-shadow 0.2s;
  z-index: 400;
}

.fab-manual-input:hover {
  transform: scale(1.1);
  box-shadow: 0 6px 16px rgba(250, 204, 21, 0.4);
}

/* Site Info Panel */
.site-info-panel {
  position: absolute;
  top: 12px;
  right: 12px;
  width: 320px;
  max-height: calc(100% - 24px);
  background: rgba(15, 23, 42, 0.9);
  backdrop-filter: blur(16px);
  border: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  z-index: 1000;
  box-shadow: -8px 0 24px rgba(0, 0, 0, 0.4);
}

.panel-header {
  padding: 16px;
  border-bottom: 1px solid var(--border);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.header-title h3 {
  margin: 0;
  font-size: 14px;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.close-btn {
  background: none;
  border: none;
  color: var(--text-dim);
  font-size: 20px;
  cursor: pointer;
  padding: 4px;
}

.close-btn:hover {
  color: var(--text);
}

.panel-content {
  padding: 16px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.info-group label {
  display: block;
  font-size: 9px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
  margin-bottom: 4px;
}

.info-group p {
  margin: 0;
  font-size: 13px;
  color: var(--text);
}

.path-text {
  font-family: "Roboto Mono", monospace;
  font-size: 11px !important;
  word-break: break-all;
  background: rgba(255, 255, 255, 0.05);
  padding: 6px;
  border-radius: 4px;
}

.stat-badge {
  display: inline-block;
  padding: 4px 10px;
  background: rgba(250, 204, 21, 0.1);
  border: 1px solid rgba(250, 204, 21, 0.3);
  color: var(--yellow);
  border-radius: 12px;
  font-size: 12px;
  font-weight: 700;
}

.panel-actions {
  padding: 16px;
  border-top: 1px solid var(--border);
  display: flex;
  gap: 8px;
}

.btn-action {
  flex: 1;
  padding: 10px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.05);
  color: var(--text-dim);
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  transition: all 0.2s;
  border-radius: 4px;
}

.btn-action:hover {
  background: rgba(250, 204, 21, 0.1);
  border-color: var(--yellow);
  color: var(--yellow);
}

.btn-action.danger:hover {
  background: rgba(239, 68, 68, 0.1);
  border-color: #ef4444;
  color: #ef4444;
}

/* Transitions */
.slide-right-enter-active,
.slide-right-leave-active {
  transition: all 0.3s ease-out;
}

.slide-right-enter-from,
.slide-right-leave-to {
  transform: translateX(100%);
  opacity: 0;
}

/* Context Menu */
.context-menu {
  position: fixed;
  z-index: 10000;
  background: rgba(15, 23, 42, 0.98);
  border: 1px solid var(--border, #334155);
  border-radius: 8px;
  min-width: 180px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
  overflow: hidden;
}

.menu-item {
  width: 100%;
  padding: 10px 14px;
  background: transparent;
  border: none;
  color: var(--text, #f1f5f9);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 10px;
  transition: background 0.15s;
}

.menu-item:hover {
  background: rgba(250, 204, 21, 0.1);
}

.menu-item.danger:hover {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}

.menu-icon {
  font-size: 14px;
}

.menu-divider {
  height: 1px;
  background: var(--border, #334155);
  margin: 4px 0;
}

.context-menu-backdrop {
  position: fixed;
  inset: 0;
  z-index: 9999;
}

/* Site Config Modal */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10001;
}

.modal-container {
  width: 90%;
  max-width: 500px;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border, #334155);
  border-radius: 12px;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 1.5rem;
  border-bottom: 1px solid var(--border, #334155);
}

.modal-header h2 {
  margin: 0;
  font-size: 1rem;
  color: var(--yellow, #facc15);
}

.modal-content {
  padding: 1.5rem;
}

.form-group {
  margin-bottom: 1.25rem;
}

.form-group label {
  display: block;
  margin-bottom: 0.5rem;
  font-size: 0.85rem;
  color: var(--text-dim, #94a3b8);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.text-input {
  width: 100%;
  padding: 0.75rem 1rem;
  background: var(--bg-primary, #0f172a);
  border: 1px solid var(--border, #334155);
  border-radius: 6px;
  color: var(--text, #f1f5f9);
  font-size: 0.9rem;
}

.text-input:focus {
  outline: none;
  border-color: var(--yellow, #facc15);
}

.input-with-btn {
  display: flex;
  gap: 8px;
}

.input-with-btn .text-input {
  flex: 1;
}

.browse-btn {
  padding: 0 12px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid var(--border, #334155);
  border-radius: 6px;
  color: var(--text-dim, #94a3b8);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
}

.browse-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  border-color: var(--yellow, #facc15);
  color: var(--yellow, #facc15);
}

.hint {
  margin: 0.5rem 0 0;
  font-size: 0.75rem;
  color: var(--text-dim, #64748b);
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
  padding: 1rem 1.5rem;
  border-top: 1px solid var(--border, #334155);
}

.btn-secondary {
  padding: 0.625rem 1.25rem;
  background: transparent;
  border: 1px solid var(--border, #334155);
  color: var(--text-dim, #94a3b8);
  border-radius: 6px;
  cursor: pointer;
}

.btn-secondary:hover {
  border-color: var(--text-dim, #94a3b8);
  color: var(--text, #f1f5f9);
}

.btn-primary {
  padding: 0.625rem 1.25rem;
  background: var(--yellow, #facc15);
  color: #000;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
}

.btn-primary:hover {
  opacity: 0.9;
}

/* Map Multi-Select Toolbar */
.map-toolbar {
  position: absolute;
  top: 10px;
  right: 10px;
  display: flex;
  gap: 0.5rem;
  z-index: 999;
}

.toolbar-btn {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.5rem 0.75rem;
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  font-size: 0.8rem;
}

.toolbar-btn:hover {
  border-color: var(--accent-primary, #facc15);
  color: var(--accent-primary, #facc15);
}

.toolbar-btn.active {
  background: rgba(250, 204, 21, 0.15);
  border-color: var(--accent-primary, #facc15);
  color: var(--accent-primary, #facc15);
}

.toolbar-icon {
  font-weight: 700;
}

.toolbar-badge {
  background: var(--accent-primary, #facc15);
  color: #000;
  font-size: 0.65rem;
  font-weight: 700;
  padding: 0.125rem 0.375rem;
  border-radius: 10px;
  min-width: 18px;
  text-align: center;
}

/* SVG Connector for Popover */
.popover-connector {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 1001;
}

/* Animated Site Popover */
.site-popover {
  position: absolute;
  width: 280px;
  background: rgba(15, 23, 42, 0.95);
  border: 1px solid var(--border-color, #334155);
  border-left: 3px solid var(--yellow, #facc15);
  border-radius: 8px;
  box-shadow:
    0 10px 40px rgba(0, 0, 0, 0.4),
    0 0 15px rgba(250, 204, 21, 0.1);
  backdrop-filter: blur(12px);
  z-index: 1002;
  overflow: hidden;
}

.popover-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 1rem;
  background: rgba(0, 0, 0, 0.3);
  border-bottom: 1px solid var(--border-color, #334155);
}

.popover-header .header-title {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.popover-header h3 {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--text-primary, #f1f5f9);
}

.popover-header .close-btn {
  background: transparent;
  border: none;
  color: var(--text-secondary, #64748b);
  font-size: 1.25rem;
  cursor: pointer;
  padding: 0.125rem 0.375rem;
  line-height: 1;
  border-radius: 4px;
  transition: all 0.2s;
}

.popover-header .close-btn:hover {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
}

.popover-content {
  padding: 0.75rem 1rem;
}

.info-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.375rem 0;
  font-size: 0.8rem;
}

.info-row + .info-row {
  border-top: 1px solid rgba(51, 65, 85, 0.5);
}

.info-row.audio-path {
  flex-direction: column;
  align-items: flex-start;
  gap: 0.25rem;
}

.info-label {
  color: var(--text-secondary, #94a3b8);
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.02em;
}

.info-value {
  color: var(--text-primary, #f1f5f9);
}

.info-value.mono {
  font-family: "Roboto Mono", monospace;
  font-size: 0.75rem;
}

.info-value.path {
  font-family: "Roboto Mono", monospace;
  font-size: 0.65rem;
  color: var(--text-secondary, #94a3b8);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.info-badge {
  background: rgba(250, 204, 21, 0.15);
  border: 1px solid rgba(250, 204, 21, 0.3);
  color: var(--yellow, #facc15);
  padding: 0.125rem 0.5rem;
  border-radius: 4px;
  font-size: 0.75rem;
  font-weight: 600;
}

.popover-actions {
  display: flex;
  gap: 0.5rem;
  padding: 0.75rem 1rem;
  background: rgba(0, 0, 0, 0.2);
  border-top: 1px solid var(--border-color, #334155);
}

.btn-popover {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.375rem;
  padding: 0.5rem;
  background: transparent;
  border: 1px solid var(--border-color, #334155);
  color: var(--text-secondary, #94a3b8);
  border-radius: 4px;
  font-size: 0.7rem;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-popover:hover {
  border-color: var(--yellow, #facc15);
  color: var(--yellow, #facc15);
}

.btn-popover.danger:hover {
  border-color: #ef4444;
  color: #ef4444;
}

/* Popover Animation */
.popover-slide-enter-active {
  animation: popover-in 0.3s cubic-bezier(0.25, 0.8, 0.25, 1);
}

.popover-slide-leave-active {
  animation: popover-out 0.2s cubic-bezier(0.25, 0.8, 0.25, 1);
}

@keyframes popover-in {
  from {
    opacity: 0;
    transform: translateX(20px) scale(0.95);
  }
  to {
    opacity: 1;
    transform: translateX(0) scale(1);
  }
}

@keyframes popover-out {
  from {
    opacity: 1;
    transform: translateX(0) scale(1);
  }
  to {
    opacity: 0;
    transform: translateX(10px) scale(0.98);
  }
}
</style>
