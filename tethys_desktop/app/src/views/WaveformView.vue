<script setup lang="ts">
/**
 * WaveformView - Audio Waveform Visualization
 *
 * Displays waveform visualization for selected audio files.
 * Features: file selection, waveform rendering, playback controls.
 */
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from "vue";
import { useSitesStore } from "@/stores/sites";
import { api } from "@/api/client";

const sitesStore = useSitesStore();

// State
const audioFiles = ref<string[]>([]);
const selectedFile = ref<string | null>(null);
const isLoading = ref(false);
const error = ref<string | null>(null);

// Audio state
const audioContext = ref<AudioContext | null>(null);
const audioBuffer = ref<AudioBuffer | null>(null);
const audioSource = ref<AudioBufferSourceNode | null>(null);
const isPlaying = ref(false);
const currentTime = ref(0);
const duration = ref(0);
const playbackInterval = ref<number | null>(null);

// Canvas ref
const canvasRef = ref<HTMLCanvasElement | null>(null);

// Audio info
const audioInfo = computed(() => {
  if (!audioBuffer.value) return null;
  return {
    sampleRate: audioBuffer.value.sampleRate,
    channels: audioBuffer.value.numberOfChannels,
    duration: audioBuffer.value.duration.toFixed(2),
    samples: audioBuffer.value.length.toLocaleString()
  };
});

// Progress percentage
const progress = computed(() => {
  if (duration.value === 0) return 0;
  return (currentTime.value / duration.value) * 100;
});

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

// Load and decode audio file
async function loadAudio(filePath: string) {
  isLoading.value = true;
  error.value = null;
  stopPlayback();

  try {
    if (!audioContext.value) {
      audioContext.value = new (window.AudioContext || (window as any).webkitAudioContext)();
    }

    const response = await fetch(`http://127.0.0.1:17890/api/filesystem/audio-file?path=${encodeURIComponent(filePath)}`);
    
    if (!response.ok) {
      throw new Error("Failed to fetch audio file");
    }

    const arrayBuffer = await response.arrayBuffer();
    audioBuffer.value = await audioContext.value.decodeAudioData(arrayBuffer);
    duration.value = audioBuffer.value.duration;
    currentTime.value = 0;

    await nextTick();
    drawWaveform();

  } catch (e) {
    error.value = "Failed to load audio: " + (e instanceof Error ? e.message : String(e));
    console.error(e);
  } finally {
    isLoading.value = false;
  }
}

// Draw waveform on canvas
function drawWaveform() {
  if (!canvasRef.value || !audioBuffer.value) return;

  const canvas = canvasRef.value;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const width = canvas.width;
  const height = canvas.height;
  const data = audioBuffer.value.getChannelData(0);
  const step = Math.ceil(data.length / width);

  ctx.fillStyle = "#0f172a";
  ctx.fillRect(0, 0, width, height);

  ctx.beginPath();
  ctx.strokeStyle = "#facc15";
  ctx.lineWidth = 1;

  const middle = height / 2;

  for (let i = 0; i < width; i++) {
    let min = 1.0;
    let max = -1.0;

    for (let j = 0; j < step; j++) {
      const idx = i * step + j;
      if (idx < data.length) {
        const value = data[idx];
        if (value < min) min = value;
        if (value > max) max = value;
      }
    }

    const yMin = middle + min * middle * 0.9;
    const yMax = middle + max * middle * 0.9;

    ctx.moveTo(i, yMin);
    ctx.lineTo(i, yMax);
  }

  ctx.stroke();

  ctx.strokeStyle = "rgba(250, 204, 21, 0.3)";
  ctx.beginPath();
  ctx.moveTo(0, middle);
  ctx.lineTo(width, middle);
  ctx.stroke();
}

// Playback controls
function togglePlayback() {
  if (isPlaying.value) {
    stopPlayback();
  } else {
    startPlayback();
  }
}

function startPlayback() {
  if (!audioContext.value || !audioBuffer.value) return;

  if (audioContext.value.state === "suspended") {
    audioContext.value.resume();
  }

  audioSource.value = audioContext.value.createBufferSource();
  audioSource.value.buffer = audioBuffer.value;
  audioSource.value.connect(audioContext.value.destination);

  const startOffset = currentTime.value;
  const startTime = audioContext.value.currentTime;
  audioSource.value.start(0, startOffset);

  isPlaying.value = true;

  playbackInterval.value = window.setInterval(() => {
    if (audioContext.value) {
      currentTime.value = startOffset + (audioContext.value.currentTime - startTime);
      if (currentTime.value >= duration.value) {
        stopPlayback();
        currentTime.value = 0;
      }
    }
  }, 50);

  audioSource.value.onended = () => {
    if (isPlaying.value) {
      stopPlayback();
      currentTime.value = 0;
    }
  };
}

function stopPlayback() {
  if (audioSource.value) {
    try {
      audioSource.value.stop();
    } catch (e) {
      // Ignore if already stopped
    }
    audioSource.value = null;
  }

  if (playbackInterval.value) {
    clearInterval(playbackInterval.value);
    playbackInterval.value = null;
  }

  isPlaying.value = false;
}

function seek(event: MouseEvent) {
  if (!canvasRef.value || !audioBuffer.value) return;

  const rect = canvasRef.value.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const ratio = x / rect.width;

  const wasPlaying = isPlaying.value;
  stopPlayback();
  currentTime.value = ratio * duration.value;

  if (wasPlaying) {
    startPlayback();
  }
}

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

watch(() => sitesStore.selectedSiteId, () => {
  loadAudioFiles();
  selectedFile.value = null;
  audioBuffer.value = null;
});

watch(selectedFile, (newFile) => {
  if (newFile) {
    loadAudio(newFile);
  }
});

onMounted(() => {
  loadAudioFiles();
});

onUnmounted(() => {
  stopPlayback();
  if (audioContext.value) {
    audioContext.value.close();
  }
});
</script>

<template>
  <div class="waveform-view">
    <div class="view-header">
      <h1>Waveform Visualization</h1>
      <p class="view-subtitle">Audio waveform analysis and playback</p>
    </div>

    <!-- File Selector -->
    <div class="file-selector clip-md">
      <div class="selector-header">
        <span class="selector-title">Select Audio File</span>
        <span class="file-count" v-if="audioFiles.length > 0">{{ audioFiles.length }} files</span>
      </div>
      <div class="selector-content">
        <div v-if="!sitesStore.selectedSite" class="empty-state">
          <span>Select a site to view audio files</span>
        </div>
        <div v-else-if="isLoading && !audioBuffer" class="loading-state">
          <span>Loading files...</span>
        </div>
        <div v-else-if="audioFiles.length === 0" class="empty-state">
          <span>No audio files found</span>
        </div>
        <select v-else v-model="selectedFile" class="file-select">
          <option :value="null">-- Select a file --</option>
          <option v-for="file in audioFiles" :key="file" :value="file">
            {{ file.split(/[/\\]/).pop() }}
          </option>
        </select>
      </div>
    </div>

    <!-- Waveform Display -->
    <div class="waveform-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Waveform</span>
        <span v-if="audioInfo" class="audio-meta">
          {{ audioInfo.sampleRate }} Hz | {{ audioInfo.channels }}ch | {{ audioInfo.duration }}s
        </span>
      </div>

      <div class="waveform-container">
        <div v-if="!audioBuffer && !isLoading" class="placeholder">
          <svg viewBox="0 0 24 24" width="48" height="48" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M22 12h-4l-3 9L9 3l-3 9H2" />
          </svg>
          <span>Select an audio file to view its waveform</span>
        </div>

        <div v-else-if="isLoading" class="loading-overlay">
          <div class="spinner"></div>
          <span>Loading audio...</span>
        </div>

        <template v-else>
          <canvas ref="canvasRef" class="waveform-canvas" width="1200" height="200" @click="seek"></canvas>
          <div class="progress-line" :style="{ left: `${progress}%` }"></div>
        </template>
      </div>

      <!-- Playback Controls -->
      <div v-if="audioBuffer" class="playback-controls">
        <button class="play-btn" @click="togglePlayback">
          <svg v-if="!isPlaying" viewBox="0 0 24 24" width="24" height="24">
            <polygon points="5 3 19 12 5 21 5 3" fill="currentColor" />
          </svg>
          <svg v-else viewBox="0 0 24 24" width="24" height="24">
            <rect x="6" y="4" width="4" height="16" fill="currentColor" />
            <rect x="14" y="4" width="4" height="16" fill="currentColor" />
          </svg>
        </button>
        <div class="time-display">
          <span class="current-time">{{ formatTime(currentTime) }}</span>
          <span class="separator">/</span>
          <span class="total-time">{{ formatTime(duration) }}</span>
        </div>
        <div class="progress-bar" @click="seek">
          <div class="progress-fill" :style="{ width: `${progress}%` }"></div>
        </div>
      </div>
    </div>

    <!-- Audio Info Panel -->
    <div v-if="audioInfo" class="info-panel clip-md">
      <div class="panel-header">
        <span class="panel-title">Audio Information</span>
      </div>
      <div class="info-grid">
        <div class="info-item">
          <span class="info-label">Sample Rate</span>
          <span class="info-value">{{ audioInfo.sampleRate.toLocaleString() }} Hz</span>
        </div>
        <div class="info-item">
          <span class="info-label">Channels</span>
          <span class="info-value">{{ audioInfo.channels }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">Duration</span>
          <span class="info-value">{{ audioInfo.duration }} s</span>
        </div>
        <div class="info-item">
          <span class="info-label">Samples</span>
          <span class="info-value">{{ audioInfo.samples }}</span>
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
.waveform-view {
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

.file-selector {
  background: var(--glass);
  border: 1px solid var(--border);
  margin-bottom: 16px;
}

.selector-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: rgba(250, 204, 21, 0.03);
}

.selector-title {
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

.selector-content {
  padding: 12px 16px;
}

.file-select {
  width: 100%;
  padding: 10px 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid var(--border);
  border-radius: 4px;
  color: var(--text);
  font-size: 13px;
  cursor: pointer;
}

.file-select:focus {
  outline: none;
  border-color: var(--yellow);
}

.empty-state, .loading-state {
  padding: 20px;
  text-align: center;
  color: var(--text-dim);
  font-size: 12px;
}

.waveform-panel {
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

.audio-meta {
  font-size: 10px;
  color: var(--text-dim);
  font-family: "Roboto Mono", monospace;
}

.waveform-container {
  position: relative;
  min-height: 200px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.waveform-canvas {
  width: 100%;
  height: 200px;
  cursor: pointer;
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

.progress-line {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: var(--green);
  pointer-events: none;
}

.playback-controls {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 16px;
  border-top: 1px solid var(--border);
  background: rgba(0, 0, 0, 0.2);
}

.play-btn {
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--yellow);
  border: none;
  border-radius: 50%;
  color: #000;
  cursor: pointer;
  transition: transform 0.2s;
}

.play-btn:hover {
  transform: scale(1.1);
}

.time-display {
  font-family: "Roboto Mono", monospace;
  font-size: 12px;
  color: var(--text);
  min-width: 80px;
}

.separator {
  color: var(--text-dim);
  margin: 0 4px;
}

.progress-bar {
  flex: 1;
  height: 6px;
  background: var(--border);
  border-radius: 3px;
  cursor: pointer;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: var(--yellow);
  transition: width 0.1s;
}

.info-panel {
  background: var(--glass);
  border: 1px solid var(--border);
  margin-bottom: 16px;
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  padding: 16px;
}

.info-item {
  text-align: center;
}

.info-label {
  display: block;
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1px;
  margin-bottom: 4px;
}

.info-value {
  font-family: "Roboto Mono", monospace;
  font-size: 14px;
  font-weight: 600;
  color: var(--yellow);
}

.error-panel {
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
