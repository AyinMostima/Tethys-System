<script setup lang="ts">
/**
 * SpectrogramView - Spectrogram Visualization
 *
 * Displays mel-spectrogram visualization for selected audio files.
 * Integrates with /api/preview/spectrogram backend endpoint.
 */
import { ref, computed, watch, onMounted } from "vue";
import { useSitesStore } from "@/stores/sites";
import { api } from "@/api/client";

const sitesStore = useSitesStore();

// State
const audioFiles = ref<string[]>([]);
const selectedFile = ref<string | null>(null);
const isLoading = ref(false);
const error = ref<string | null>(null);

// Spectrogram data
const spectrogramImage = ref<string | null>(null);
const spectrogramInfo = ref<{
  sample_rate: number;
  duration_sec: number;
} | null>(null);

// STFT Parameters
const params = ref({
  n_fft: 2048,
  hop_length: 512,
  duration_sec: 30.0
});

// Preset options
const nfftOptions = [512, 1024, 2048, 4096, 8192];
const hopLengthOptions = [128, 256, 512, 1024, 2048];

// Load audio files from selected site
async function loadAudioFiles() {
  if (!sitesStore.selectedSite) {
    audioFiles.value = [];
    return;
  }

  isLoading.value = true;
  error.value = null;

  try {
    const audioDir = sitesStore.selectedSite.audio_dir;
    if (audioDir) {
      const response = await api.listAudioFiles(audioDir);
      if (response.data && response.data.files) {
        audioFiles.value = response.data.files.slice(0, 100);
      }
    }
  } catch (e) {
    error.value = "Failed to load audio files";
    console.error(e);
  } finally {
    isLoading.value = false;
  }
}

// Generate spectrogram
async function generateSpectrogram() {
  if (!selectedFile.value) return;

  isLoading.value = true;
  error.value = null;
  spectrogramImage.value = null;

  try {
    const response = await fetch("http://127.0.0.1:17890/api/preview/spectrogram", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        audio_path: selectedFile.value,
        n_fft: params.value.n_fft,
        hop_length: params.value.hop_length,
        duration_sec: params.value.duration_sec
      })
    });

    if (!response.ok) {
      const err = await response.json();
      throw new Error(err.detail || "Failed to generate spectrogram");
    }

    const data = await response.json();
    spectrogramImage.value = `data:image/${data.format};base64,${data.image_base64}`;
    spectrogramInfo.value = {
      sample_rate: data.sample_rate,
      duration_sec: data.duration_sec
    };

  } catch (e) {
    error.value = e instanceof Error ? e.message : "Failed to generate spectrogram";
    console.error(e);
  } finally {
    isLoading.value = false;
  }
}

// Computed frequency resolution
const frequencyResolution = computed(() => {
  if (!spectrogramInfo.value) return null;
  return (spectrogramInfo.value.sample_rate / params.value.n_fft).toFixed(2);
});

// Computed time resolution
const timeResolution = computed(() => {
  if (!spectrogramInfo.value) return null;
  return ((params.value.hop_length / spectrogramInfo.value.sample_rate) * 1000).toFixed(2);
});

// Watch for site changes
watch(() => sitesStore.selectedSiteId, () => {
  loadAudioFiles();
  selectedFile.value = null;
  spectrogramImage.value = null;
  spectrogramInfo.value = null;
});

// Watch for file selection
watch(selectedFile, (newFile) => {
  if (newFile) {
    generateSpectrogram();
  }
});

// Initialize
onMounted(() => {
  loadAudioFiles();
});
</script>

<template>
  <div class="spectrogram-view">
    <div class="view-header">
      <h1>Spectrogram Analysis</h1>
      <p class="view-subtitle">
        Mel-spectrogram visualization with adjustable STFT parameters
      </p>
    </div>

    <div class="content-grid">
      <!-- Left Panel: File Selector & Parameters -->
      <div class="control-panel">
        <!-- File Selector -->
        <div class="panel-section clip-md">
          <div class="section-header">
            <span class="section-title">Audio File</span>
            <span class="file-count" v-if="audioFiles.length > 0">
              {{ audioFiles.length }} files
            </span>
          </div>
          <div class="section-content">
            <div v-if="!sitesStore.selectedSite" class="empty-state">
              <span>Select a site first</span>
            </div>
            <select v-else v-model="selectedFile" class="file-select">
              <option :value="null">-- Select a file --</option>
              <option v-for="file in audioFiles" :key="file" :value="file">
                {{ file.split(/[/\\]/).pop() }}
              </option>
            </select>
          </div>
        </div>

        <!-- STFT Parameters -->
        <div class="panel-section clip-md">
          <div class="section-header">
            <span class="section-title">STFT Parameters</span>
          </div>
          <div class="section-content">
            <div class="param-row">
              <label>FFT Size (n_fft)</label>
              <select v-model="params.n_fft" @change="generateSpectrogram">
                <option v-for="opt in nfftOptions" :key="opt" :value="opt">
                  {{ opt }}
                </option>
              </select>
            </div>

            <div class="param-row">
              <label>Hop Length</label>
              <select v-model="params.hop_length" @change="generateSpectrogram">
                <option v-for="opt in hopLengthOptions" :key="opt" :value="opt">
                  {{ opt }}
                </option>
              </select>
            </div>

            <div class="param-row">
              <label>Duration (sec)</label>
              <input
                type="number"
                v-model.number="params.duration_sec"
                min="1"
                max="300"
                step="1"
                @change="generateSpectrogram"
              />
            </div>

            <button
              class="regenerate-btn"
              @click="generateSpectrogram"
              :disabled="!selectedFile || isLoading"
            >
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M23 4v6h-6M1 20v-6h6M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
              </svg>
              Regenerate
            </button>
          </div>
        </div>

        <!-- Resolution Info -->
        <div v-if="spectrogramInfo" class="panel-section clip-md">
          <div class="section-header">
            <span class="section-title">Resolution</span>
          </div>
          <div class="section-content">
            <div class="info-row">
              <span class="info-label">Sample Rate</span>
              <span class="info-value">{{ spectrogramInfo.sample_rate.toLocaleString() }} Hz</span>
            </div>
            <div class="info-row">
              <span class="info-label">Duration</span>
              <span class="info-value">{{ spectrogramInfo.duration_sec.toFixed(2) }} s</span>
            </div>
            <div class="info-row" v-if="frequencyResolution">
              <span class="info-label">Freq Resolution</span>
              <span class="info-value">{{ frequencyResolution }} Hz/bin</span>
            </div>
            <div class="info-row" v-if="timeResolution">
              <span class="info-label">Time Resolution</span>
              <span class="info-value">{{ timeResolution }} ms/frame</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Main Panel: Spectrogram Display -->
      <div class="spectrogram-panel clip-md">
        <div class="panel-header">
          <span class="panel-title">Mel-Spectrogram</span>
          <span v-if="selectedFile" class="file-name">
            {{ selectedFile.split(/[/\\]/).pop() }}
          </span>
        </div>

        <div class="spectrogram-container">
          <!-- Placeholder -->
          <div v-if="!spectrogramImage && !isLoading" class="placeholder">
            <svg viewBox="0 0 24 24" width="64" height="64" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
              <line x1="3" y1="9" x2="21" y2="9" />
              <line x1="3" y1="15" x2="21" y2="15" />
              <line x1="9" y1="3" x2="9" y2="21" />
              <line x1="15" y1="3" x2="15" y2="21" />
            </svg>
            <span>Select an audio file to generate spectrogram</span>
            <span class="hint">Adjust STFT parameters for different time-frequency resolutions</span>
          </div>

          <!-- Loading -->
          <div v-else-if="isLoading" class="loading-overlay">
            <div class="spinner"></div>
            <span>Generating spectrogram...</span>
          </div>

          <!-- Spectrogram Image -->
          <img
            v-else-if="spectrogramImage"
            :src="spectrogramImage"
            alt="Spectrogram"
            class="spectrogram-image"
          />
        </div>

        <!-- Color Scale Legend -->
        <div v-if="spectrogramImage" class="color-legend">
          <span class="legend-label">Power (dB)</span>
          <div class="legend-bar"></div>
          <div class="legend-values">
            <span>-80</span>
            <span>-40</span>
            <span>0</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Error Display -->
    <div v-if="error" class="error-panel clip-md">
      <span class="error-text">{{ error }}</span>
    </div>
  </div>
</template>

<style scoped>
.spectrogram-view {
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

/* Control Panel */
.control-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.panel-section {
  background: var(--glass);
  border: 1px solid var(--border);
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.03);
}

.section-title {
  font-size: 10px;
  font-weight: 700;
  color: var(--yellow);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.file-count {
  font-size: 9px;
  color: var(--text-dim);
  font-family: "Roboto Mono", monospace;
}

.section-content {
  padding: 12px 14px;
}

.file-select {
  width: 100%;
  padding: 8px 10px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text);
  font-size: 12px;
}

.file-select:focus {
  outline: none;
  border-color: var(--yellow);
}

.empty-state {
  padding: 16px;
  text-align: center;
  color: var(--text-dim);
  font-size: 11px;
}

.param-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.param-row label {
  font-size: 11px;
  color: var(--text-dim);
}

.param-row select,
.param-row input {
  width: 100px;
  padding: 6px 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text);
  font-size: 12px;
  font-family: "Roboto Mono", monospace;
}

.param-row select:focus,
.param-row input:focus {
  outline: none;
  border-color: var(--yellow);
}

.regenerate-btn {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px;
  margin-top: 8px;
  background: var(--yellow);
  border: none;
  border-radius: 4px;
  color: #000;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
}

.regenerate-btn:hover {
  opacity: 0.9;
}

.regenerate-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.info-row {
  display: flex;
  justify-content: space-between;
  padding: 6px 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.info-row:last-child {
  border-bottom: none;
}

.info-label {
  font-size: 10px;
  color: var(--text-dim);
}

.info-value {
  font-size: 11px;
  font-family: "Roboto Mono", monospace;
  color: var(--text);
}

/* Spectrogram Panel */
.spectrogram-panel {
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

.file-name {
  font-size: 10px;
  color: var(--text-dim);
  font-family: "Roboto Mono", monospace;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spectrogram-container {
  position: relative;
  min-height: 300px;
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
  text-align: center;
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

.loading-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  background: rgba(0, 0, 0, 0.6);
  color: var(--text-dim);
}

.spinner {
  width: 24px;
  height: 24px;
  border: 2px solid var(--border);
  border-top-color: var(--yellow);
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.spectrogram-image {
  max-width: 100%;
  height: auto;
  border-radius: 4px;
}

/* Color Legend */
.color-legend {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-top: 1px solid var(--border);
}

.legend-label {
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
}

.legend-bar {
  flex: 1;
  max-width: 200px;
  height: 8px;
  background: linear-gradient(to right, #440154, #3b528b, #21918c, #5ec962, #fde725);
  border-radius: 4px;
}

.legend-values {
  display: flex;
  gap: 16px;
  font-size: 9px;
  color: var(--text-dim);
  font-family: "Roboto Mono", monospace;
}

/* Error Panel */
.error-panel {
  margin-top: 16px;
  background: rgba(239, 68, 68, 0.1);
  border: 1px solid var(--red);
  padding: 16px;
  text-align: center;
}

.error-text {
  color: var(--red);
  font-size: 12px;
}
</style>
