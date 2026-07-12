<script setup lang="ts">
/**
 * HTMetricsView - Harmonic Topology & Temporal Event Metrics View
 * 
 * Displays H (Harmonic) and T (Temporal) metrics from the tethys_system
 * analysis pipeline. Connected to jobsStore.resultsData for live data loading.
 */
import { ref, computed } from 'vue'
import { useJobsStore } from '@/stores/jobs'

const jobsStore = useJobsStore()

interface HTData {
  file: string
  // H metrics (Harmonic Topology - Quinn 2006)
  H_F5_raw: number          // Primary consonance force (Diatonic)
  H_consonance_score: number // F12_5_norm
  H_delta_norm: number       // F5_norm - F4_norm differential
  // T metrics (Temporal Eventfulness)
  T_event_density: number    // PRIMARY: events per second
  T_n_events: number
  T_novelty_energy: number
}

const selectedMetricType = ref<'H' | 'T'>('H')

// Helper function to get column value with case-insensitive matching
function getHTColumnValue(row: any, ...variants: string[]): number {
  for (const v of variants) {
    if (row[v] !== undefined && row[v] !== null) return parseFloat(row[v]) || 0
    if (row[v.toLowerCase()] !== undefined) return parseFloat(row[v.toLowerCase()]) || 0
    if (row[v.toUpperCase()] !== undefined) return parseFloat(row[v.toUpperCase()]) || 0
  }
  return 0
}

// Parse H-T data from resultsData
// Matches columns from harmonic_topology_analyzer.py and eventfulness_analyzer.py
const htData = computed<HTData[]>(() => {
  if (!jobsStore.resultsData || jobsStore.resultsData.length === 0) return []
  
  // Debug: Log available columns on first render
  if (jobsStore.resultsData.length > 0) {
    const sampleRow = jobsStore.resultsData[0]
    const htCols = Object.keys(sampleRow).filter(c => 
      c.toLowerCase().includes('h_') || c.toLowerCase().includes('t_') ||
      c.toLowerCase().includes('event') || c.toLowerCase().includes('consonance') ||
      c.toLowerCase().includes('novelty') || c.toLowerCase().includes('f12') || c.toLowerCase().includes('f5')
    )
    console.log('[HTMetricsView] Available H-T columns:', htCols)
  }
  
  return jobsStore.resultsData.map(row => ({
    file: row.filename || row.file || row.audio_path || '',
    // H metrics - try multiple possible column names
    H_F5_raw: getHTColumnValue(row, 'H_F5_raw', 'F12_5_raw', 'F5_raw', 'H_raw'),
    H_consonance_score: getHTColumnValue(row, 'H_consonance_score', 'F12_5_norm', 'consonance_score', 'H_norm'),
    H_delta_norm: getHTColumnValue(row, 'H_delta_norm', 'delta_norm', 'H_delta'),
    // T metrics
    T_event_density: getHTColumnValue(row, 'T_event_density', 'event_density', 'events_per_sec', 'T_density'),
    T_n_events: getHTColumnValue(row, 'T_n_events', 'n_events', 'event_count', 'T_count'),
    T_novelty_energy: getHTColumnValue(row, 'T_novelty_energy', 'novelty_energy', 'novelty', 'T_energy')
  }))
})

const hMetrics = [
  { id: 'H_F5_raw', name: 'F5 (Diatonic)', description: 'Primary consonance force (Quinn 2006)' },
  { id: 'H_consonance_score', name: 'Consonance', description: 'Normalized diatonic consonance score' },
  { id: 'H_delta_norm', name: 'H Delta', description: 'Consonance - Dissonance differential' }
]

const tMetrics = [
  { id: 'T_event_density', name: 'Event Density', description: 'Events per second (primary T metric)' },
  { id: 'T_n_events', name: 'Event Count', description: 'Total detected temporal events' },
  { id: 'T_novelty_energy', name: 'Novelty Energy', description: 'Continuous spectral flux measure' }
]

const currentMetrics = computed(() => selectedMetricType.value === 'H' ? hMetrics : tMetrics)

const hasData = computed(() => htData.value.length > 0)

const stats = computed(() => {
  if (!hasData.value) return null
  
  const result: Record<string, { mean: string; std: string }> = {}
  const metrics = [...hMetrics, ...tMetrics]
  
  for (const m of metrics) {
    const values = htData.value.map((d: HTData) => (d as any)[m.id]).filter((v: any) => v !== undefined && v !== 0 && !isNaN(v))
    if (values.length > 0) {
      const mean = values.reduce((a: number, b: number) => a + b, 0) / values.length
      const std = Math.sqrt(values.map((v: number) => Math.pow(v - mean, 2)).reduce((a: number, b: number) => a + b, 0) / values.length)
      result[m.id] = { mean: mean.toFixed(4), std: std.toFixed(4) }
    }
  }
  
  return result
})

const plotPoints = computed(() => {
  if (!htData.value.length) return []
  
  // Find ranges for normalization
  const hValues = htData.value.map(d => d.H_consonance_score)
  const tValues = htData.value.map(d => d.T_event_density)
  
  const hMin = Math.min(...hValues)
  const hMax = Math.max(...hValues) || 1
  const tMin = Math.min(...tValues)
  const tMax = Math.max(...tValues) || 1
  
  return htData.value.map(d => ({
    file: d.file,
    rawH: d.H_consonance_score,
    rawT: d.T_event_density,
    // Map to 10-90% range to avoid edge clipping
    // Y-axis is inverted (0 at top), so (1 - norm) 
    x: 10 + ((d.T_event_density - tMin) / (tMax - tMin || 1)) * 80,
    y: 90 - ((d.H_consonance_score - hMin) / (hMax - hMin || 1)) * 80
  }))
})
</script>

<template>
  <div class="ht-view">
    <div class="view-header">
      <h1>H-T Metrics</h1>
      <p class="view-subtitle">Harmonic Topology (H) and Temporal Event Structure (T) analysis</p>
    </div>

    <!-- Metric Type Toggle -->
    <div class="type-toggle">
      <button 
        class="toggle-btn clip-sm"
        :class="{ active: selectedMetricType === 'H' }"
        @click="selectedMetricType = 'H'"
      >
        <span class="toggle-letter">H</span>
        <span class="toggle-label">Harmonic</span>
      </button>
      <button 
        class="toggle-btn clip-sm"
        :class="{ active: selectedMetricType === 'T' }"
        @click="selectedMetricType = 'T'"
      >
        <span class="toggle-letter">T</span>
        <span class="toggle-label">Temporal</span>
      </button>
    </div>

    <!-- Metric Cards -->
    <div class="metrics-grid">
      <div 
        v-for="metric in currentMetrics" 
        :key="metric.id"
        class="metric-card clip-md"
      >
        <div class="metric-header">
          <span class="metric-name">{{ metric.name }}</span>
          <span class="metric-type" :class="selectedMetricType.toLowerCase()">{{ selectedMetricType }}</span>
        </div>
        <div class="metric-value">
          {{ stats?.[metric.id]?.mean || '--' }}
        </div>
        <div class="metric-std" v-if="stats?.[metric.id]">
          +/- {{ stats[metric.id].std }}
        </div>
        <div class="metric-desc">{{ metric.description }}</div>
      </div>
    </div>

    <!-- H-T Scatter Plot Placeholder -->
    <div class="scatter-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">H-T Space Visualization</span>
      </div>
      <div class="scatter-area">
        <div v-if="hasData" class="scatter-plot">
          <svg viewBox="0 0 100 100" class="chart-svg">
            <!-- Grid -->
            <line v-for="i in 5" :key="`gh-${i}`" x1="0" :y1="i*20" x2="100" :y2="i*20" stroke="var(--border)" stroke-width="0.5" />
            <line v-for="i in 5" :key="`gv-${i}`" x1="i*20" y1="0" x2="i*20" y2="100" stroke="var(--border)" stroke-width="0.5" />
            
            <!-- Axes Labels -->
            <text x="50" y="98" font-size="3" fill="var(--blue)" text-anchor="middle">T (Event Density)</text>
            <text x="2" y="50" font-size="3" fill="var(--yellow)" text-anchor="middle" transform="rotate(-90 2,50)">H (Consonance)</text>

            <!-- Data Points -->
            <circle 
              v-for="p in plotPoints" 
              :key="p.file"
              :cx="p.x" 
              :cy="p.y" 
              r="1.5"
              fill="var(--accent-primary)" 
              opacity="0.8"
              class="data-point"
            >
              <title>{{ p.file }}\nH: {{ p.rawH.toFixed(3) }}\nT: {{ p.rawT.toFixed(3) }}</title>
            </circle>
          </svg>
        </div>

        <div v-else class="placeholder">
          <!-- ... keep existing placeholder (abbreviated here for replace) ... -->
          <div class="axis-labels">
            <span class="y-label">H (Harmonic)</span>
            <span class="x-label">T (Temporal)</span>
          </div>
          <div class="scatter-grid">
             <div class="grid-line horizontal" v-for="i in 5" :key="`h${i}`" :style="{ top: `${i * 20}%` }" />
             <div class="grid-line vertical" v-for="i in 5" :key="`v${i}`" :style="{ left: `${i * 20}%` }" />
          </div>
          <div class="placeholder-text">
            <span>No data for Scatter Plot</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Data Table -->
    <div class="data-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">File-Level H-T Metrics</span>
        <span class="file-count">{{ htData.length }} files</span>
      </div>
      <div class="table-container">
        <table v-if="hasData">
          <thead>
            <tr>
              <th>File</th>
              <th v-for="m in [...hMetrics, ...tMetrics]" :key="m.id">
                {{ m.name.replace('H ', '').replace('T ', '') }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in htData" :key="row.file">
              <td class="file-cell">{{ row.file }}</td>
              <td v-for="m in [...hMetrics, ...tMetrics]" :key="m.id" class="value-cell">
                {{ ((row as any)[m.id] || 0).toFixed(4) }}
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty-table">
          <span>No H-T metrics data available</span>
          <span class="hint">Enable HarmonicTopology and Eventfulness analyzers</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ht-view {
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

.type-toggle {
  display: flex;
  gap: 8px;
  margin-bottom: 20px;
}

.toggle-btn {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 24px;
  background: var(--glass);
  border: 1px solid var(--border);
  color: var(--text-dim);
  cursor: pointer;
  transition: all 0.2s;
}

.toggle-btn:hover {
  border-color: var(--yellow);
}

.toggle-btn.active {
  background: var(--yellow-dim);
  border-color: var(--yellow);
  color: var(--text);
}

.toggle-letter {
  font-size: 1.5rem;
  font-weight: 700;
  font-family: 'Roboto Mono', monospace;
}

.toggle-btn.active .toggle-letter {
  color: var(--yellow);
}

.toggle-label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 1px;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-bottom: 20px;
}

.metric-card {
  padding: 20px;
  background: var(--glass);
  border: 1px solid var(--border);
}

.metric-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.metric-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--text);
}

.metric-type {
  padding: 3px 8px;
  font-size: 10px;
  font-weight: 700;
  border-radius: 3px;
}

.metric-type.h {
  background: rgba(250, 204, 21, 0.2);
  color: var(--yellow);
}

.metric-type.t {
  background: rgba(34, 211, 238, 0.2);
  color: var(--blue);
}

.metric-value {
  font-family: 'Roboto Mono', monospace;
  font-size: 1.75rem;
  font-weight: 700;
  color: var(--text);
  margin-bottom: 4px;
}

.metric-std {
  font-family: 'Roboto Mono', monospace;
  font-size: 11px;
  color: var(--text-dim);
  margin-bottom: 12px;
}

.metric-desc {
  font-size: 10px;
  color: var(--text-dim);
  line-height: 1.4;
}

.chart-svg {
  width: 100%;
  height: 100%;
  background: rgba(0,0,0,0.1);
  border-radius: 4px;
}

.data-point {
  transition: r 0.2s, opacity 0.2s;
  cursor: pointer;
}

.data-point:hover {
  r: 3;
  opacity: 1;
  fill: var(--yellow);
}

.scatter-panel, .data-panel {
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
  font-family: 'Roboto Mono', monospace;
}

.scatter-area {
  height: 250px;
  position: relative;
  padding: 20px;
}

.placeholder {
  width: 100%;
  height: 100%;
  position: relative;
}

.axis-labels {
  position: absolute;
  inset: 0;
}

.y-label {
  position: absolute;
  left: 0;
  top: 50%;
  transform: rotate(-90deg) translateX(-50%);
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.x-label {
  position: absolute;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.scatter-grid {
  position: absolute;
  inset: 30px;
}

.grid-line {
  position: absolute;
  background: var(--border);
}

.grid-line.horizontal {
  left: 0;
  right: 0;
  height: 1px;
}

.grid-line.vertical {
  top: 0;
  bottom: 0;
  width: 1px;
}

.placeholder-text {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: var(--text-dim);
}

.placeholder-text svg {
  opacity: 0.3;
}

.placeholder-text span {
  font-size: 12px;
}

.hint {
  font-size: 10px;
  opacity: 0.6;
}

.table-container {
  max-height: 300px;
  overflow-y: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th, td {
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
  font-family: 'Roboto Mono', monospace;
  font-size: 11px;
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.value-cell {
  font-family: 'Roboto Mono', monospace;
  font-size: 11px;
  color: var(--text);
}

.empty-table {
  padding: 40px;
  text-align: center;
  color: var(--text-dim);
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
</style>
