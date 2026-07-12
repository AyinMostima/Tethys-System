<script setup lang="ts">
/**
 * ComparisonView - Multi-file Analysis Comparison
 *
 * Compare analysis results across multiple audio files.
 */
import { ref, computed } from "vue";
import { useJobsStore } from "@/stores/jobs";

const jobsStore = useJobsStore();

const selectedFiles = ref<string[]>([]);
const selectedMetric = ref("NDSI");

const metrics = ["NDSI", "ACI", "ADI", "AEI", "BI", "H_F5_raw", "T_event_density"];

const comparisonData = computed(() => {
  if (selectedFiles.value.length === 0 || !jobsStore.resultsData.length) return [];
  
  return jobsStore.resultsData
    .filter((row: any) => selectedFiles.value.includes(row.filename || row.file))
    .map((row: any) => ({
      file: (row.filename || row.file || "").split(/[/\\]/).pop(),
      ...metrics.reduce((acc: any, m) => {
        acc[m] = parseFloat(row[m] || row[m.toLowerCase()] || 0).toFixed(3);
        return acc;
      }, {})
    }));
});

const availableFiles = computed(() => {
  return jobsStore.resultsData.map((row: any) => row.filename || row.file || "").filter(Boolean);
});

function toggleFile(file: string) {
  const idx = selectedFiles.value.indexOf(file);
  if (idx === -1) {
    selectedFiles.value.push(file);
  } else {
    selectedFiles.value.splice(idx, 1);
  }
}
</script>

<template>
  <div class="comparison-view">
    <div class="view-header">
      <h1>Analysis Comparison</h1>
      <p class="view-subtitle">Compare metrics across multiple audio files</p>
    </div>

    <div class="content-grid">
      <!-- File Selection -->
      <div class="selection-panel clip-md">
        <div class="panel-header">
          <span class="panel-title">Select Files</span>
          <span class="file-count">{{ selectedFiles.length }} selected</span>
        </div>
        <div class="file-list">
          <div v-if="availableFiles.length === 0" class="empty-state">
            <span>No analysis results available</span>
            <span class="hint">Run analysis first to compare results</span>
          </div>
          <label 
            v-for="file in availableFiles.slice(0, 50)" 
            :key="file" 
            class="file-item"
            :class="{ selected: selectedFiles.includes(file) }"
          >
            <input type="checkbox" :checked="selectedFiles.includes(file)" @change="toggleFile(file)" />
            <span>{{ file.split(/[/\\]/).pop() }}</span>
          </label>
        </div>
      </div>

      <!-- Comparison Table -->
      <div class="comparison-panel clip-md">
        <div class="panel-header">
          <span class="panel-title">Comparison</span>
          <select v-model="selectedMetric" class="metric-select">
            <option v-for="m in metrics" :key="m" :value="m">{{ m }}</option>
          </select>
        </div>
        <div class="table-container">
          <table v-if="comparisonData.length > 0">
            <thead>
              <tr>
                <th>File</th>
                <th v-for="m in metrics" :key="m" :class="{ active: selectedMetric === m }">{{ m }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in comparisonData" :key="row.file">
                <td class="file-cell">{{ row.file }}</td>
                <td v-for="m in metrics" :key="m" :class="{ active: selectedMetric === m }">
                  {{ row[m] }}
                </td>
              </tr>
            </tbody>
          </table>
          <div v-else class="empty-table">
            <span>Select files to compare</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.comparison-view {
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

.content-grid {
  display: grid;
  grid-template-columns: 280px 1fr;
  gap: 16px;
}

.selection-panel, .comparison-panel {
  background: var(--glass);
  border: 1px solid var(--border);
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

.file-list {
  max-height: 400px;
  overflow-y: auto;
  padding: 8px;
}

.file-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  margin-bottom: 4px;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 4px;
  cursor: pointer;
  font-size: 11px;
  color: var(--text-dim);
  transition: all 0.2s;
}

.file-item:hover, .file-item.selected {
  background: rgba(250, 204, 21, 0.1);
  color: var(--text);
}

.file-item input { accent-color: var(--yellow); }

.empty-state {
  padding: 24px;
  text-align: center;
  color: var(--text-dim);
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.empty-state .hint { font-size: 10px; opacity: 0.7; }

.metric-select {
  padding: 4px 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text);
  font-size: 11px;
}

.table-container {
  overflow-x: auto;
  max-height: 500px;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th, td {
  padding: 10px 12px;
  text-align: left;
  border-bottom: 1px solid var(--border);
  font-size: 11px;
}

th {
  font-weight: 700;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  position: sticky;
  top: 0;
  background: var(--glass);
}

th.active, td.active {
  background: rgba(250, 204, 21, 0.1);
  color: var(--yellow);
}

.file-cell {
  font-family: "Roboto Mono", monospace;
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

td { font-family: "Roboto Mono", monospace; color: var(--text); }

.empty-table {
  padding: 40px;
  text-align: center;
  color: var(--text-dim);
  font-size: 12px;
}
</style>
