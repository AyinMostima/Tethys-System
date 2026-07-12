<script setup lang="ts">
/**
 * SpeciesView - Species Recognition Results View
 * 
 * Displays species detection results from BirdNET and YAMNet analyzers.
 * Connected to jobsStore.resultsData for live data loading.
 */
import { ref, computed } from 'vue'
import { useJobsStore } from '@/stores/jobs'

const jobsStore = useJobsStore()

interface Detection {
  species: string
  scientific_name: string
  confidence: number
  count: number
  source: 'birdnet' | 'yamnet'
}

const selectedSource = ref<'all' | 'birdnet' | 'yamnet'>('all')
const selectedCategory = ref<'all' | 'bio' | 'anthro'>('all')
const sortBy = ref<'confidence' | 'count'>('confidence')

function getCategory(species: string, source: string): 'bio' | 'anthro' | 'other' {
  const s = species.toLowerCase()
  // Biophony keywords
  if (source === 'birdnet') return 'bio' // BirdNET is always bio
  if (s.includes('bird') || s.includes('frog') || s.includes('insect') || s.includes('animal') || 
      s.includes('dog') || s.includes('cat') || s.includes('chicken') || s.includes('cricket')) {
    return 'bio'
  }
  // Anthrophony keywords
  if (s.includes('vehicle') || s.includes('car') || s.includes('engine') || s.includes('siren') || 
      s.includes('horn') || s.includes('music') || s.includes('speech') || s.includes('alarm')) {
    return 'anthro'
  }
  return 'other'
}

// Parse detections from resultsData
// Supports multiple column formats:
// - BirdNET: bird_1..bird_5, confidence_1..confidence_5
// - YAMNet format 1: yamnet_class_1..N, yamnet_score_1..N
// - YAMNet format 2 (actual): class_1..N, confidence_voice_1..N (or confidence_1..N)
const detections = computed<Detection[]>(() => {
  if (!jobsStore.resultsData || jobsStore.resultsData.length === 0) return []
  
  const detectionMap = new Map<string, Detection>()
  
  // Debug: Log first row's columns to help identify format
  let birdnetCount = 0
  let yamnetCount = 0
  
  if (jobsStore.resultsData.length > 0) {
    const sampleRow = jobsStore.resultsData[0]
    const cols = Object.keys(sampleRow)
    const relevantCols = cols.filter(c => 
      c.includes('class') || c.includes('bird') || c.includes('confidence') || c.includes('score')
    )
    console.log('[SpeciesView] Available columns:', relevantCols)
    
    // Check if BirdNET columns exist
    const birdCols = cols.filter(c => c.startsWith('bird_'))
    console.log('[SpeciesView] BirdNET columns found:', birdCols)
    if (birdCols.length > 0) {
      console.log('[SpeciesView] Sample bird_1 value:', sampleRow['bird_1'])
      console.log('[SpeciesView] Sample confidence_1 value:', sampleRow['confidence_1'])
    }
    
    // Check YAMNet columns
    const yamnetCols = cols.filter(c => c.startsWith('class_') || c.startsWith('yamnet_'))
    console.log('[SpeciesView] YAMNet columns found:', yamnetCols)
  }
  
  for (const row of jobsStore.resultsData) {
    // BirdNET detections: bird_1..bird_10, confidence_1..confidence_10
    for (let i = 1; i <= 10; i++) {
      const speciesKey = `bird_${i}`
      const confKey = `confidence_${i}`
      const species = row[speciesKey]
      const confidence = row[confKey]
      
      // Skip null/empty species
      if (!species || species === null || species === '' || species === 'None') continue
      
      const key = `${species}-birdnet`
      const existing = detectionMap.get(key)
      if (existing) {
        existing.count++
        existing.confidence = Math.max(existing.confidence, confidence || 0)
      } else {
        detectionMap.set(key, {
          species: String(species),
          scientific_name: '',
          confidence: confidence || 0,
          count: 1,
          source: 'birdnet'
        })
      }
      birdnetCount++
    }
    
    // YAMNet detections - multiple format support
    // Format 1: class_1..class_N with confidence_voice_1 or confidence_1
    // Format 2: yamnet_class_1..yamnet_class_N with yamnet_score_1..N
    for (let i = 1; i <= 10; i++) {
      // Try multiple column name patterns
      const classPatterns = [`class_${i}`, `yamnet_class_${i}`, `Class_${i}`]
      const confPatterns = [
        `confidence_voice_${i}`, `confidence_${i}`, 
        `yamnet_score_${i}`, `score_${i}`,
        `Confidence_${i}`, `Confidence_voice_${i}`
      ]
      
      let species = null
      let confidence = 0
      
      // Find class column
      for (const pattern of classPatterns) {
        if (row[pattern] && row[pattern] !== '' && row[pattern] !== 'None') {
          species = row[pattern]
          break
        }
      }
      
      // Find confidence column
      for (const pattern of confPatterns) {
        if (row[pattern] !== undefined && row[pattern] !== null) {
          confidence = parseFloat(row[pattern]) || 0
          break
        }
      }
      
      if (!species) continue
      
      const key = `${species}-yamnet`
      const existing = detectionMap.get(key)
      if (existing) {
        existing.count++
        existing.confidence = Math.max(existing.confidence, confidence)
      } else {
        detectionMap.set(key, {
          species: String(species),
          scientific_name: '',
          confidence,
          count: 1,
          source: 'yamnet'
        })
      }
      yamnetCount++
    }
    
    // Also check single-value format: yamnet_class, yamnet_confidence
    if (row.yamnet_class || row.YAMNet_class) {
      const species = row.yamnet_class || row.YAMNet_class || ''
      const confidence = row.yamnet_confidence || row.YAMNet_confidence || row.yamnet_score || 0
      if (species && species !== 'None') {
        const key = `${species}-yamnet`
        const existing = detectionMap.get(key)
        if (existing) {
          existing.count++
          existing.confidence = Math.max(existing.confidence, confidence)
        } else {
          detectionMap.set(key, {
            species: String(species),
            scientific_name: '',
            confidence,
            count: 1,
            source: 'yamnet'
          })
        }
        yamnetCount++
      }
    }
  }
  
  const result = Array.from(detectionMap.values()).filter(d => d.species && d.species.length > 0)
  
  // Final debug summary
  console.log('[SpeciesView] Detection parsing complete:')
  console.log(`  - BirdNET raw detections: ${birdnetCount}`)
  console.log(`  - YAMNet raw detections: ${yamnetCount}`)
  console.log(`  - Unique species total: ${result.length}`)
  
  // Debug: Check source distribution
  const birdnetSpecies = result.filter(d => d.source === 'birdnet')
  const yamnetSpecies = result.filter(d => d.source === 'yamnet')
  console.log(`  - BirdNET species: ${birdnetSpecies.length}`)
  console.log(`  - YAMNet species: ${yamnetSpecies.length}`)
  
  if (birdnetSpecies.length === 0 && birdnetCount > 0) {
    console.warn('[SpeciesView] WARNING: BirdNET detections found but no species parsed!')
  }
  
  return result
})

const filteredDetections = computed(() => {
  // Create a fresh copy to avoid mutation issues
  const data = [...detections.value]
  
  // Debug: Log filtering process
  console.log('[SpeciesView] Total detections before filter:', data.length)
  
  let filtered = data
  
  if (selectedSource.value !== 'all') {
    filtered = filtered.filter(d => d.source === selectedSource.value)
    console.log('[SpeciesView] After source filter:', filtered.length)
  }

  if (selectedCategory.value !== 'all') {
    filtered = filtered.filter(d => {
      const cat = getCategory(d.species, d.source)
      if (selectedCategory.value === 'bio') return cat === 'bio'
      if (selectedCategory.value === 'anthro') return cat === 'anthro'
      return true
    })
    console.log('[SpeciesView] After category filter:', filtered.length)
  }
  
  // Create new sorted array (don't mutate in-place)
  const sorted = [...filtered].sort((a, b) => {
    if (sortBy.value === 'confidence') return b.confidence - a.confidence
    return b.count - a.count
  })
  
  console.log('[SpeciesView] Final filtered results:', sorted.length, 'items')
  if (sorted.length > 0) {
    console.log('[SpeciesView] First 3 items:', sorted.slice(0, 3))
  }
  
  return sorted
})

const totalSpecies = computed(() => new Set(detections.value.map(d => d.species)).size)
const totalDetections = computed(() => detections.value.reduce((sum, d) => sum + d.count, 0))

const hasData = computed(() => detections.value.length > 0)

function getConfidenceColor(confidence: number): string {
  if (confidence >= 0.8) return 'var(--green)'
  if (confidence >= 0.5) return 'var(--yellow)'
  return 'var(--red)'
}
</script>

<template>
  <div class="species-view">
    <div class="view-header">
      <h1>Species Recognition</h1>
      <p class="view-subtitle">Automated species detection from BirdNET and YAMNet</p>
    </div>

    <!-- Summary Cards -->
    <div class="summary-row">
      <div class="summary-card clip-md">
        <div class="summary-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="12" cy="12" r="10" />
            <path d="M8 14s1.5 2 4 2 4-2 4-2" />
          </svg>
        </div>
        <div class="summary-content">
          <div class="summary-value">{{ totalSpecies }}</div>
          <div class="summary-label">Species Detected</div>
        </div>
      </div>
      
      <div class="summary-card clip-md">
        <div class="summary-icon blue">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <path d="M3 9h18" />
          </svg>
        </div>
        <div class="summary-content">
          <div class="summary-value">{{ totalDetections }}</div>
          <div class="summary-label">Total Detections</div>
        </div>
      </div>
    </div>

    <!-- Filters -->
    <div class="filter-row">
      <div class="filter-group">
        <span class="filter-label">Source:</span>
        <select v-model="selectedSource" class="filter-select">
          <option value="all">All Sources</option>
          <option value="birdnet">BirdNET</option>
          <option value="yamnet">YAMNet</option>
        </select>
      </div>
      <div class="filter-group">
        <span class="filter-label">Category:</span>
        <select v-model="selectedCategory" class="filter-select">
          <option value="all">All Categories</option>
          <option value="bio">Biophony Only</option>
          <option value="anthro">Anthrophony Only</option>
        </select>
      </div>
      <div class="filter-group">
        <span class="filter-label">Sort by:</span>
        <select v-model="sortBy" class="filter-select">
          <option value="confidence">Confidence</option>
          <option value="count">Count</option>
        </select>
      </div>
    </div>

    <!-- Detection List -->
    <div class="detections-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Detected Species</span>
        <span class="detection-count">{{ filteredDetections.length }} species</span>
      </div>
      
      <div v-if="hasData" class="detections-list">
        <div 
          v-for="detection in filteredDetections" 
          :key="`${detection.species}-${detection.source}`"
          class="detection-item clip-sm"
        >
          <div class="species-info">
            <div class="species-name">{{ detection.species }}</div>
            <div class="scientific-name">{{ detection.scientific_name }}</div>
          </div>
          <div class="detection-meta">
            <span class="source-badge" :class="detection.source">{{ detection.source }}</span>
            <span class="detection-count-badge">{{ detection.count }}x</span>
            <div class="confidence-bar">
              <div 
                class="confidence-fill"
                :style="{ 
                  width: `${detection.confidence * 100}%`,
                  background: getConfidenceColor(detection.confidence)
                }"
              />
            </div>
            <span class="confidence-value">{{ (detection.confidence * 100).toFixed(0) }}%</span>
          </div>
        </div>
      </div>
      
      <div v-else class="empty-state">
        <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="12" cy="12" r="10" />
          <path d="M8 14s1.5 2 4 2 4-2 4-2" />
          <line x1="9" y1="9" x2="9.01" y2="9" />
          <line x1="15" y1="9" x2="15.01" y2="9" />
        </svg>
        <span>No species detections yet</span>
        <span class="hint">Run analysis with BirdNET or YAMNet enabled</span>
      </div>
    </div>

    <!-- Timeline Placeholder -->
    <div class="timeline-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Detection Timeline</span>
      </div>
      <div class="timeline-area">
        <div class="placeholder">
          <svg viewBox="0 0 24 24" width="40" height="40" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="3" y1="12" x2="21" y2="12" />
            <polyline points="8 7 3 12 8 17" />
            <polyline points="16 7 21 12 16 17" />
          </svg>
          <span>Detection timeline visualization</span>
          <span class="hint">Shows species occurrences over recording duration</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.species-view {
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

.summary-row {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}

.summary-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 20px;
  background: var(--glass);
  border: 1px solid var(--border);
}

.summary-icon {
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--yellow-dim);
  border: 1px solid var(--yellow);
  border-radius: 8px;
}

.summary-icon svg {
  width: 24px;
  height: 24px;
  stroke: var(--yellow);
}

.summary-icon.blue {
  background: rgba(34, 211, 238, 0.15);
  border-color: var(--blue);
}

.summary-icon.blue svg {
  stroke: var(--blue);
}

.summary-value {
  font-family: 'Roboto Mono', monospace;
  font-size: 2rem;
  font-weight: 700;
  color: var(--text);
}

.summary-label {
  font-size: 11px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.filter-row {
  display: flex;
  gap: 20px;
  margin-bottom: 16px;
}

.filter-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.filter-label {
  font-size: 11px;
  color: var(--text-dim);
  text-transform: uppercase;
}

.filter-select {
  padding: 6px 12px;
  background: var(--glass);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text);
  font-size: 12px;
}

.detections-panel, .timeline-panel {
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

.detection-count {
  font-size: 10px;
  color: var(--text-dim);
  font-family: 'Roboto Mono', monospace;
}

.detections-list {
  max-height: 400px;
  overflow-y: auto;
  padding: 8px;
}

.detection-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid transparent;
  margin-bottom: 4px;
  transition: all 0.2s;
}

.detection-item:hover {
  background: var(--yellow-dim);
  border-color: rgba(250, 204, 21, 0.3);
}

.species-name {
  font-weight: 600;
  color: var(--text);
  font-size: 13px;
}

.scientific-name {
  font-style: italic;
  color: var(--text-dim);
  font-size: 11px;
}

.detection-meta {
  display: flex;
  align-items: center;
  gap: 12px;
}

.source-badge {
  padding: 3px 8px;
  font-size: 9px;
  font-weight: 700;
  text-transform: uppercase;
  border-radius: 3px;
}

.source-badge.birdnet {
  background: rgba(34, 197, 94, 0.2);
  color: var(--green);
}

.source-badge.yamnet {
  background: rgba(168, 85, 247, 0.2);
  color: #a855f7;
}

.detection-count-badge {
  font-family: 'Roboto Mono', monospace;
  font-size: 11px;
  color: var(--text-dim);
}

.confidence-bar {
  width: 60px;
  height: 6px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 3px;
  overflow: hidden;
}

.confidence-fill {
  height: 100%;
  transition: width 0.3s;
}

.confidence-value {
  font-family: 'Roboto Mono', monospace;
  font-size: 11px;
  color: var(--text);
  min-width: 36px;
  text-align: right;
}

.timeline-area {
  height: 150px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-state, .placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: var(--text-dim);
  padding: 40px;
}

.empty-state svg, .placeholder svg {
  opacity: 0.3;
}

.empty-state span, .placeholder span {
  font-size: 12px;
}

.hint {
  font-size: 10px;
  opacity: 0.6;
}
</style>
