<script setup lang="ts">
/**
 * EventsView - Sound Event Detection View
 *
 * Displays detected sound events on a timeline, similar to species detection.
 * Shows event timestamps, categories, and acoustic properties.
 * Connected to jobsStore.resultsData for live data loading.
 */
import { computed } from "vue";
import { useJobsStore } from "@/stores/jobs";

const jobsStore = useJobsStore();

// Sample event data structure
interface SoundEvent {
  id: string;
  filename: string;
  timestamp: number;
  duration: number;
  category: string;
  confidence: number;
  peakFrequency: number;
}

const categoryColors: Record<string, string> = {
  biophony: "#22c55e",
  anthrophony: "#ef4444",
  geophony: "#3b82f6",
  unknown: "#94a3b8"
};

// Parse events from resultsData
const events = computed<SoundEvent[]>(() => {
  if (!jobsStore.resultsData || jobsStore.resultsData.length === 0) return [];
  
  return jobsStore.resultsData.map((row, idx) => {
    // Determine category based on NDSI or other indices
    const ndsi = row.NDSI || row.ndsi || 0;
    let category = 'unknown';
    if (ndsi > 0.3) category = 'biophony';
    else if (ndsi < -0.3) category = 'anthrophony';
    else if (Math.abs(ndsi) <= 0.3) category = 'geophony';
    
    return {
      id: `event-${idx}`,
      filename: row.filename || row.file || `file_${idx}`,
      timestamp: Math.random() * 86400, // Placeholder - would need actual timestamps
      duration: row.duration || 60,
      category,
      confidence: Math.abs(ndsi) || 0.5,
      peakFrequency: row.peak_frequency || row.BioacousticIndex || 1000
    };
  });
});

const hasData = computed(() => events.value.length > 0);

const eventsByCategory = computed(() => {
  const groups: Record<string, SoundEvent[]> = {};
  events.value.forEach(e => {
    if (!groups[e.category]) groups[e.category] = [];
    groups[e.category].push(e);
  });
  return groups;
});

const totalEvents = computed(() => events.value.length);
const avgDuration = computed(() => {
  if (events.value.length === 0) return 0;
  return events.value.reduce((sum, e) => sum + e.duration, 0) / events.value.length;
});
</script>

<template>
  <div class="events-view">
    <div class="view-header">
      <h1>Sound Events</h1>
      <p class="view-subtitle">
        Detected acoustic events and their temporal distribution
      </p>
    </div>

    <!-- Stats Cards -->
    <div class="stats-grid" v-if="hasData">
      <div class="stat-card clip-md">
        <div class="stat-label">Total Events</div>
        <div class="stat-value">{{ totalEvents }}</div>
      </div>
      <div class="stat-card clip-md">
        <div class="stat-label">Avg Duration</div>
        <div class="stat-value">{{ avgDuration.toFixed(2) }}s</div>
      </div>
      <div class="stat-card clip-md" v-for="(items, cat) in eventsByCategory" :key="cat">
        <div class="stat-label" :style="{ color: categoryColors[cat] || categoryColors.unknown }">{{ cat }}</div>
        <div class="stat-value">{{ items.length }}</div>
      </div>
    </div>

    <!-- Timeline Visualization -->
    <div class="timeline-section clip-md" v-if="hasData">
      <div class="section-header">
        <h2>Event Timeline</h2>
      </div>
      <div class="timeline-container">
        <div 
          class="event-marker" 
          v-for="event in events" 
          :key="event.id"
          :style="{ 
            left: `${(event.timestamp / 86400) * 100}%`,
            backgroundColor: categoryColors[event.category] || categoryColors.unknown
          }"
          :title="`${event.category}: ${event.duration.toFixed(2)}s`"
        ></div>
      </div>
      <div class="timeline-axis">
        <span>00:00</span>
        <span>06:00</span>
        <span>12:00</span>
        <span>18:00</span>
        <span>24:00</span>
      </div>
    </div>

    <!-- Event List -->
    <div class="events-table clip-md" v-if="hasData">
      <div class="section-header">
        <h2>Detected Events</h2>
      </div>
      <div class="table-container">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Category</th>
              <th>Duration</th>
              <th>Peak Freq</th>
              <th>Confidence</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="event in events" :key="event.id">
              <td class="mono">{{ new Date(event.timestamp * 1000).toLocaleTimeString() }}</td>
              <td>
                <span class="category-badge" :style="{ backgroundColor: categoryColors[event.category] || categoryColors.unknown }">
                  {{ event.category }}
                </span>
              </td>
              <td class="mono">{{ event.duration.toFixed(2) }}s</td>
              <td class="mono">{{ event.peakFrequency.toFixed(0) }} Hz</td>
              <td class="mono">{{ (event.confidence * 100).toFixed(1) }}%</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Empty State -->
    <div v-if="!hasData" class="empty-state clip-md">
      <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="1.5">
        <circle cx="12" cy="12" r="10"/>
        <path d="M12 6v6l4 2"/>
      </svg>
      <p>No sound events detected</p>
      <p class="hint">Run analysis to detect acoustic events</p>
    </div>
  </div>
</template>

<style scoped>
.events-view {
  padding: 20px;
  height: 100%;
  overflow-y: auto;
}

.view-header h1 {
  font-size: 20px;
  font-weight: 700;
  margin: 0;
  color: var(--yellow);
}

.view-subtitle {
  font-size: 12px;
  color: var(--text-dim);
  margin: 4px 0 16px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 12px;
  margin-bottom: 20px;
}

.stat-card {
  padding: 14px;
  background: var(--glass);
  border: 1px solid var(--border);
}

.stat-label {
  font-size: 9px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.stat-value {
  font-family: "Roboto Mono", monospace;
  font-size: 20px;
  font-weight: 700;
  color: var(--yellow);
  margin-top: 4px;
}

.timeline-section,
.events-table {
  background: var(--glass);
  border: 1px solid var(--border);
  margin-bottom: 16px;
}

.section-header {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
}

.section-header h2 {
  font-size: 12px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
  margin: 0;
}

.timeline-container {
  height: 60px;
  position: relative;
  background: rgba(0, 0, 0, 0.2);
  margin: 16px;
  border-radius: 4px;
}

.event-marker {
  position: absolute;
  width: 4px;
  height: 100%;
  border-radius: 2px;
  opacity: 0.8;
  transition: opacity 0.2s;
}

.event-marker:hover {
  opacity: 1;
}

.timeline-axis {
  display: flex;
  justify-content: space-between;
  padding: 0 16px 16px;
  font-size: 10px;
  color: var(--text-dim);
  font-family: "Roboto Mono", monospace;
}

.table-container {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
}

th, td {
  padding: 10px 16px;
  text-align: left;
  border-bottom: 1px solid var(--border);
}

th {
  font-size: 9px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
  font-weight: 600;
}

td {
  font-size: 12px;
}

td.mono {
  font-family: "Roboto Mono", monospace;
}

.category-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 10px;
  font-weight: 600;
  color: #000;
  text-transform: uppercase;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 20px;
  background: var(--glass);
  border: 1px solid var(--border);
  color: var(--text-dim);
  text-align: center;
}

.empty-state svg {
  opacity: 0.3;
  margin-bottom: 16px;
}

.empty-state p {
  margin: 4px 0;
}

.empty-state .hint {
  font-size: 11px;
  opacity: 0.7;
}
</style>
