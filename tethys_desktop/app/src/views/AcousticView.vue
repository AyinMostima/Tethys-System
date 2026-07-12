<script setup lang="ts">
/**
 * AcousticView - Acoustic Indices Analysis View
 *
 * Displays acoustic index results: NDSI, ACI, ADI, AEI, BI, NDSI, etc.
 */
import { ref, computed } from "vue";
import { useJobsStore } from "@/stores/jobs";

const jobsStore = useJobsStore();

// Sample acoustic indices data structure (for type reference)
interface AcousticData {
  file: string;
  ndsi: number;
  aci: number;
  adi: number;
  aei: number;
  bi: number;
  sh: number;
  [key: string]: any;
}

// Helper function to get column value with case-insensitive and variant matching
function getColumnValue(row: any, ...variants: string[]): number {
  for (const v of variants) {
    // Try exact match
    if (row[v] !== undefined && row[v] !== null) return parseFloat(row[v]) || 0
    // Try lowercase
    if (row[v.toLowerCase()] !== undefined && row[v.toLowerCase()] !== null) return parseFloat(row[v.toLowerCase()]) || 0
    // Try uppercase
    if (row[v.toUpperCase()] !== undefined && row[v.toUpperCase()] !== null) return parseFloat(row[v.toUpperCase()]) || 0
  }
  return 0
}

// Map jobs store results to acoustic data format
const acousticData = computed<AcousticData[]>(() => {
  // Debug: Log available columns on first render
  if (jobsStore.resultsData.length > 0) {
    const sampleRow = jobsStore.resultsData[0]
    console.log('[AcousticView] Available columns:', Object.keys(sampleRow))
  }
  
  return jobsStore.resultsData.map((row: any) => ({
    file: row.filename || row.file || row.audio_path || '',
    // Core Indices (prioritize SCALAR values, not per-bin arrays if they leak)
    ndsi: getColumnValue(row, 'NDSI', 'ndsi', 'Ndsi', 'ndsi_left', 'ndsi_right'),
    aci: getColumnValue(row, 'ACI', 'aci', 'Aci', 'ACIft', 'ACItf'),
    adi: getColumnValue(row, 'ADI', 'adi', 'Adi'),
    aei: getColumnValue(row, 'AEI', 'aei', 'Aei'),
    bi: getColumnValue(row, 'BI', 'bi', 'Bi', 'BIO', 'bioacoustic_index', 'Bio'),
    sh: getColumnValue(row, 'Ht', 'SH', 'sh', 'spectral_entropy', 'H', 'Hf'),
    
    // Extra indices
    leqf: getColumnValue(row, 'LEQf', 'leqf', 'LEQF', 'leq'),
    anthro_energy: getColumnValue(row, 'AnthroEnergy', 'anthro_energy', 'ANTHRO', 'anthrophony'),
    bio_energy: getColumnValue(row, 'BioEnergy', 'bio_energy', 'BIO_ENERGY', 'biophony'),
    temporal_entropy: getColumnValue(row, 'Ht', 'temporal_entropy', 'Ht_temporal'),
    events_per_min: getColumnValue(row, 'events_per_min', 'EPM', 'epm', 'T_event_density'),
    
    // H-T
    h_metric: getColumnValue(row, 'H_consonance_score', 'H_F5_raw', 'H_metric', 'h_metric'),
    t_metric: getColumnValue(row, 'T_event_density', 'T_metric', 't_metric', 'T_n_events'),
    
    // Include raw row
    ...row
  }));
});

const selectedMetric = ref("ndsi");

// Multi-select for visible metrics in table/chart
const visibleMetrics = ref<Set<string>>(
  new Set(["ndsi", "aci", "adi", "aei", "bi", "sh"])
);

function toggleMetricVisibility(metricId: string) {
  if (visibleMetrics.value.has(metricId)) {
    if (visibleMetrics.value.size > 1) {
      visibleMetrics.value.delete(metricId);
    }
  } else {
    visibleMetrics.value.add(metricId);
  }
  // Persist to localStorage
  localStorage.setItem(
    "tethys_visible_metrics",
    JSON.stringify([...visibleMetrics.value])
  );
}

// Load from localStorage on init
const savedMetrics = localStorage.getItem("tethys_visible_metrics");
if (savedMetrics) {
  try {
    visibleMetrics.value = new Set(JSON.parse(savedMetrics));
  } catch (e) {
    // Use default
  }
}

const metrics = ref([
  // Core soundscape indices
  { id: "ndsi", name: "NDSI", description: "Normalized Difference Soundscape Index", color: "#facc15", category: "soundscape" },
  { id: "aci", name: "ACI", description: "Acoustic Complexity Index", color: "#3b82f6", category: "complexity" },
  { id: "adi", name: "ADI", description: "Acoustic Diversity Index", color: "#22c55e", category: "diversity" },
  { id: "aei", name: "AEI", description: "Acoustic Evenness Index", color: "#a855f7", category: "diversity" },
  { id: "bi", name: "BI", description: "Bioacoustic Index", color: "#f97316", category: "biophony" },
  { id: "sh", name: "SH", description: "Spectral Entropy", color: "#ef4444", category: "entropy" },
  // Energy indices
  { id: "leqf", name: "LEQf", description: "Frequency-weighted Sound Level", color: "#06b6d4", category: "energy" },
  { id: "anthro_energy", name: "Anthro", description: "Anthrophony Energy", color: "#6366f1", category: "anthrophony" },
  { id: "bio_energy", name: "Bio", description: "Biophony Energy", color: "#10b981", category: "biophony" },
  // Temporal indices
  { id: "temporal_entropy", name: "Ht", description: "Temporal Entropy", color: "#ec4899", category: "entropy" },
  { id: "events_per_min", name: "EPM", description: "Acoustic Events per Minute", color: "#8b5cf6", category: "temporal" },
  // Alpha diversity
  { id: "alpha_indices", name: "Alpha", description: "Alpha Diversity Indices", color: "#14b8a6", category: "diversity" },
  // H-T Metrics - use actual computed metric names from backend
  { id: "h_metric", name: "H_consonance", description: "Harmonic Consonance Score (Fourier Balance)", color: "#f59e0b", category: "ht" },
  { id: "t_metric", name: "T_density", description: "Temporal Event Density", color: "#84cc16", category: "ht" },
]);

// Add custom metric
const showAddMetric = ref(false);
const newMetricId = ref('');
const newMetricName = ref('');

function addCustomMetric() {
  if (!newMetricId.value || !newMetricName.value) return;
  
  metrics.value.push({
    id: newMetricId.value.toLowerCase(),
    name: newMetricName.value.toUpperCase(),
    description: `Custom metric: ${newMetricName.value}`,
    color: '#94a3b8',
    category: 'custom'
  });
  
  // Auto-enable the new metric
  visibleMetrics.value.add(newMetricId.value.toLowerCase());
  
  newMetricId.value = '';
  newMetricName.value = '';
  showAddMetric.value = false;
}

const visibleMetricsList = computed(() =>
  metrics.value.filter((m) => visibleMetrics.value.has(m.id))
);

const summaryStats = computed(() => {
  if (acousticData.value.length === 0) return null;

  const values = acousticData.value.map(
    (d: AcousticData) => (d as any)[selectedMetric.value]
  );
  return {
    mean: (
      values.reduce((a: number, b: number) => a + b, 0) / values.length
    ).toFixed(3),
    min: Math.min(...values).toFixed(3),
    max: Math.max(...values).toFixed(3),
    std: calculateStd(values).toFixed(3),
  };
});

function calculateStd(arr: number[]): number {
  const mean = arr.reduce((a, b) => a + b, 0) / arr.length;
  const squareDiffs = arr.map((v) => Math.pow(v - mean, 2));
  return Math.sqrt(squareDiffs.reduce((a, b) => a + b, 0) / arr.length);
}

const hasData = computed(() => acousticData.value.length > 0);
</script>

<template>
  <div class="acoustic-view">
    <div class="view-header">
      <h1>Acoustic Indices</h1>
      <p class="view-subtitle">
        Soundscape-level acoustic metrics from MAAD analysis
      </p>
    </div>

    <!-- Metric Selector with Visibility Checkboxes -->
    <div class="metric-selector">
      <div
        v-for="metric in metrics"
        :key="metric.id"
        class="metric-item"
        :class="{
          active: selectedMetric === metric.id,
          visible: visibleMetrics.has(metric.id),
        }"
      >
        <label class="metric-checkbox">
          <input
            type="checkbox"
            :checked="visibleMetrics.has(metric.id)"
            @change="toggleMetricVisibility(metric.id)"
          />
          <span
            class="checkmark"
            :style="{ '--metric-color': metric.color }"
          ></span>
        </label>
        <button
          class="metric-btn clip-sm"
          :class="{ active: selectedMetric === metric.id }"
          :style="{ '--metric-color': metric.color }"
          @click="selectedMetric = metric.id"
        >
          <span class="metric-name">{{ metric.name }}</span>
        </button>
      </div>
      
      <!-- Add Custom Index Button -->
      <button class="add-metric-btn" @click="showAddMetric = true" title="Add Custom Index">
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
          <line x1="12" y1="5" x2="12" y2="19"/>
          <line x1="5" y1="12" x2="19" y2="12"/>
        </svg>
        Add
      </button>
    </div>
    
    <!-- Add Metric Modal -->
    <Teleport to="body">
      <div v-if="showAddMetric" class="add-modal-overlay" @click.self="showAddMetric = false">
        <div class="add-modal">
          <h3>Add Custom Index</h3>
          <input v-model="newMetricId" placeholder="ID (e.g. my_index)" class="modal-input" />
          <input v-model="newMetricName" placeholder="Display Name (e.g. MI)" class="modal-input" />
          <div class="modal-actions">
            <button @click="showAddMetric = false">Cancel</button>
            <button class="primary" @click="addCustomMetric">Add</button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Summary Stats Cards -->
    <div v-if="summaryStats" class="stats-grid">
      <div class="stat-card clip-md">
        <div class="stat-label">Mean</div>
        <div class="stat-value">{{ summaryStats.mean }}</div>
      </div>
      <div class="stat-card clip-md">
        <div class="stat-label">Min</div>
        <div class="stat-value">{{ summaryStats.min }}</div>
      </div>
      <div class="stat-card clip-md">
        <div class="stat-label">Max</div>
        <div class="stat-value">{{ summaryStats.max }}</div>
      </div>
      <div class="stat-card clip-md">
        <div class="stat-label">Std Dev</div>
        <div class="stat-value">{{ summaryStats.std }}</div>
      </div>
    </div>

    <!-- Chart Placeholder -->
    <div class="chart-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Temporal Distribution</span>
      </div>
      <div class="chart-area">
        <div v-if="!hasData" class="placeholder">
          <svg
            viewBox="0 0 24 24"
            width="48"
            height="48"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <line x1="12" y1="20" x2="12" y2="10" />
            <line x1="18" y1="20" x2="18" y2="4" />
            <line x1="6" y1="20" x2="6" y2="16" />
          </svg>
          <span>Run acoustic analysis to see results</span>
          <span class="hint"
            >Results will display temporal trends of selected metric</span
          >
        </div>
        <div v-else class="chart-placeholder-bars">
          <!-- Simulated bar chart visualization -->
          <div
            v-for="(d, i) in acousticData.slice(0, 20)"
            :key="i"
            class="bar"
            :style="{ height: `${Math.abs((d as any)[selectedMetric] * 100)}%` }"
          />
        </div>
      </div>
    </div>

    <!-- Data Table -->
    <div class="data-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">File-Level Results</span>
        <span class="file-count">{{ acousticData.length }} files</span>
      </div>
      <div class="table-container">
        <table v-if="hasData">
          <thead>
            <tr>
              <th>File</th>
              <th
                v-for="m in visibleMetricsList"
                :key="m.id"
                :style="{ color: m.color }"
              >
                {{ m.name }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in acousticData" :key="row.file">
              <td class="file-cell">{{ row.file }}</td>
              <td
                v-for="m in visibleMetricsList"
                :key="m.id"
                class="value-cell"
              >
                {{ ((row as any)[m.id] || 0).toFixed(3) }}
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty-table">
          <span>No acoustic analysis data available</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.acoustic-view {
  padding: 20px;
  overflow-y: auto;
  height: 100%;
}

.view-header {
  margin-bottom: 20px;
}

.view-header h1 {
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

.metric-selector {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.metric-item {
  display: flex;
  align-items: center;
  gap: 4px;
}

.metric-checkbox {
  position: relative;
  display: flex;
  align-items: center;
  cursor: pointer;
}

.metric-checkbox input {
  position: absolute;
  opacity: 0;
  cursor: pointer;
}

.checkmark {
  width: 16px;
  height: 16px;
  border: 2px solid var(--border);
  border-radius: 3px;
  background: transparent;
  transition: all 0.2s;
}

.metric-checkbox input:checked + .checkmark {
  background: var(--metric-color);
  border-color: var(--metric-color);
}

.metric-checkbox input:checked + .checkmark::after {
  content: "";
  position: absolute;
  left: 5px;
  top: 2px;
  width: 4px;
  height: 8px;
  border: solid #000;
  border-width: 0 2px 2px 0;
  transform: rotate(45deg);
}

.metric-btn {
  padding: 8px 16px;
  background: var(--glass);
  border: 1px solid var(--border);
  color: var(--text-dim);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.metric-btn:hover {
  border-color: var(--metric-color, var(--yellow));
  color: var(--text);
}

.metric-btn.active {
  background: rgba(250, 204, 21, 0.15);
  border-color: var(--metric-color, var(--yellow));
  color: var(--metric-color, var(--yellow));
}

/* Add Metric Button */
.add-metric-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  background: transparent;
  border: 1px dashed var(--border);
  color: var(--text-dim);
  font-size: 11px;
  cursor: pointer;
  border-radius: 4px;
  transition: all 0.2s;
}

.add-metric-btn:hover {
  border-color: var(--yellow);
  color: var(--yellow);
}

/* Add Metric Modal */
.add-modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10000;
}

.add-modal {
  background: var(--bg-secondary, #1e293b);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 20px;
  min-width: 300px;
}

.add-modal h3 {
  margin: 0 0 16px;
  color: var(--yellow);
  font-size: 14px;
}

.modal-input {
  width: 100%;
  padding: 10px 12px;
  margin-bottom: 12px;
  background: var(--bg-primary, #0f172a);
  border: 1px solid var(--border);
  border-radius: 6px;
  color: var(--text);
  font-size: 13px;
}

.modal-input:focus {
  outline: none;
  border-color: var(--yellow);
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 16px;
}

.modal-actions button {
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 12px;
  cursor: pointer;
}

.modal-actions button:not(.primary) {
  background: transparent;
  border: 1px solid var(--border);
  color: var(--text-dim);
}

.modal-actions button.primary {
  background: var(--yellow);
  border: none;
  color: #000;
  font-weight: 600;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}

.stat-card {
  padding: 16px;
  background: var(--glass);
  border: 1px solid var(--border);
  text-align: center;
}

.stat-label {
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
  margin-bottom: 4px;
}

.stat-value {
  font-family: "Roboto Mono", monospace;
  font-size: 1.5rem;
  font-weight: 700;
  color: var(--yellow);
}

.chart-panel,
.data-panel {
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

.file-count {
  font-size: 10px;
  color: var(--text-dim);
  font-family: "Roboto Mono", monospace;
}

.chart-area {
  height: 200px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: var(--text-dim);
}

.placeholder svg {
  opacity: 0.3;
}

.placeholder span {
  font-size: 12px;
}

.placeholder .hint {
  font-size: 10px;
  opacity: 0.6;
}

.chart-placeholder-bars {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  height: 100%;
  width: 100%;
}

.bar {
  flex: 1;
  background: var(--yellow);
  opacity: 0.7;
  min-height: 4px;
  transition: height 0.3s;
}

.table-container {
  max-height: 300px;
  overflow-y: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th,
td {
  padding: 10px 12px;
  text-align: left;
  border-bottom: 1px solid var(--border);
}

th {
  font-size: 10px;
  font-weight: 700;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
  position: sticky;
  top: 0;
  background: var(--glass);
}

.file-cell {
  font-family: "Roboto Mono", monospace;
  font-size: 11px;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.value-cell {
  font-family: "Roboto Mono", monospace;
  font-size: 12px;
  color: var(--text);
}

.empty-table {
  padding: 40px;
  text-align: center;
  color: var(--text-dim);
  font-size: 12px;
}
</style>
